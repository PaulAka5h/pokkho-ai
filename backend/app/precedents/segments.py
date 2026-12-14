"""Split a judgment body into facts / issues / held / ratio / order. Rules first.

"held" comes first from the court's own short description on the listing page: each of its
paragraphs that can be found in the judgment (app.rag.quote_locator) becomes a held segment
with the exact span of the judgment text. Otherwise marker phrases pick the paragraphs.
When the rules find no held/ratio or no order, the judgment is flagged for LLM segmenting.
"""

import re
from dataclasses import dataclass

from app.rag.quote_locator import locate_normalized

MIN_LISTING_QUOTE = 60
# Listing descriptions sometimes repeat the cause title or case history, not the holding.
_PROCEDURAL = re.compile(
    r"^\(?(?:from|against|arising\s+out\s+of)\b|\b(?:judg(?:e)?ment\s+and\s+order|order)\s+dated\b.{0,80}\bpassed\s+by\b|"
    r"^(?:criminal|civil)\s+(?:appeal|petition|revision|misc)\w*\s+nos?\b|\b(?:is|are)\s+directed\s+against\b|"
    r"^(?:\w+\s+){0,3}(?:appeal|petition|revision|rule)s?\s+nos?\.?\s*\d",
    re.I,
)
_QUOTED = re.compile(r"^\s*[“\"‘']")
_HEADING_PREFIX = re.compile(r"^(?:J\s*U\s*D\s*G\s*(?:E\s*)?M\s*E\s*N\s*T|O\s*R\s*D\s*E\s*R)\s*[:.]?\s*(?:[A-Z][\w.\s]{2,60}?,\s*C?\.?J\s*[:.]\s*)?")
_NUM = r"(?:\(?\d{1,3}\)?[.)]\s*)?"
_GARBLED = re.compile(r"[\u0180-\u02af\u0300-\u036f\u2c60-\u2c7f]")
# SutonnyMJ and similar legacy Bangla fonts map letters onto Latin-1 symbols (‡ † ª © ¯ ¨ ...).
_LEGACY_LATIN1 = re.compile(r"[‡†ª©¯¨ÒÎÿ¯¶¸¹º¼½¾×÷]")
_BANGLA = re.compile(r"[\u0980-\u09ff]")


def garbled(para: str) -> bool:
    """Text that did not extract as real words: never quote it.

    - legacy-font Bangla extracted as Latin-Extended or Latin-1 symbol soup;
    - Bangla with lost glyphs ("৯৷ (১) এ , , , , গ"): few Bangla letters per comma/space.
    """
    if len(_GARBLED.findall(para)) >= max(3, len(para) // 60):
        return True
    if len(_LEGACY_LATIN1.findall(para)) >= max(3, len(para) // 80):
        return True
    bangla = len(_BANGLA.findall(para))
    return bangla >= 5 and bangla < para.count(",") * 2


_ORDER = re.compile(
    r"^" + _NUM + r"(?:in\s+the\s+result|accordingly|in\s+view\s+of\s+the\s+(?:above|foregoing)|in\s+the\s+premises|"
    r"consequently|resultantly|in\s+the\s+circumstances|hence,?\s+the\s+(?:appeal|rule|petition|application|revision)|"
    r"the\s+(?:appeal|rule|petition|reference|application|revision|leave\s+petition)s?\b[^.]{0,80}\b(?:is|are|be|stands?)\s+"
    r"(?:hereby\s+)?(?:allowed|dismissed|made\s+absolute|discharged|disposed|accepted|rejected|granted|refused)|"
    r"অতএব|সুতরাং|ফলে)",
    re.I,
)
_DISPOSAL = re.compile(
    r"\b(?:appeal|petition|rule|application|revision|reference)s?\b[^.]{0,80}?\b(?:is|are|be|stands?)\s+(?:hereby\s+)?"
    r"(?:allowed|dismissed|made\s+absolute|discharged|disposed\s+of|accepted|rejected|granted|refused)",
    re.I,
)
_SIGNATURE = re.compile(r"^(?:(?:C\.?\s?J\.?|J\.)[\s,]*)+(?:the\s+\d.*)?$|words?\s*-|^the\s+\d{1,2}(?:st|nd|rd|th)\s+\w+,?\s+\d{4}", re.I)
_BOILERPLATE = re.compile(
    r"^" + _NUM + r"(?:communicate|there\s+(?:will|shall)\s+be\s+no\s+order\s+as\s+to\s+costs|no\s+order\s+as\s+to\s+costs|let\s+(?:a\s+)?copy|send\s+down|the\s+office\s+is\s+directed|office\s+is\s+directed|"
    r"let\s+the\s+lower\s+court|.{0,60}\bJ\.?$|I\s+agree)",
    re.I,
)
_DISCUSSION = re.compile(
    r"^" + _NUM + r"(?:we\s+have\s+(?:heard|considered|gone\s+through|perused|examined)|heard\s+the\s+learned|having\s+heard|"
    r"(?:mr|ms|mrs|dr)\.?\s.{0,80}learned\s+(?:senior\s+)?(?:advocate|counsel|deputy|assistant|attorney)|"
    r"the\s+learned\s+(?:advocate|counsel|deputy|assistant|attorney))",
    re.I,
)
_COURT_REASONING = re.compile(
    r"^" + _NUM + r"(?:we\s+have\s+(?:heard|considered|gone\s+through|perused|examined|carefully)|having\s+heard|"
    r"heard\s+the\s+learned\s.{0,160}(?:perused|considered|gone\s+through)|i\s+have\s+(?:heard|considered|perused)|"
    r"we\s+have\s+given\s+our|on\s+a\s+careful\s+(?:perusal|consideration)|now\s+let\s+us|let\s+us\s+(?:now\s+)?examine)",
    re.I,
)
_SUBMISSION = re.compile(
    r"learned\s+(?:senior\s+)?(?:advocate|counsel|deputy|assistant|additional|attorney)|\b(?:submits?|submitted|contends?|contended|argues?|argued)\b",
    re.I,
)
MAX_FACTS_CHARS = 2500
_FACTS = re.compile(
    r"\b(?:facts?\s+(?:of\s+the\s+case|leading|giving\s+rise|in\s+brief|relevant)|(?:short|brief|relevant)\s+facts|"
    r"succinctly|in\s+brief|prosecution\s+case|case\s+of\s+the\s+(?:plaintiff|prosecution|petitioner|complainant)|"
    r"(?:the\s+)?complainant['’]?s?\s+case)\b",
    re.I,
)
_ISSUES = re.compile(
    r"(?:points?\s+(?:for|of)\s+determination|questions?\s+(?:for|of)\s+(?:our\s+)?(?:consideration|determination)|"
    r"the\s+(?:only|moot|core|pivotal|sole|main|short)\s+(?:question|issue|point)|issues?\s+(?:involved|before\s+us|to\s+be\s+decided)|"
    r"the\s+question\s+(?:that|which)\s+(?:arises|falls))",
    re.I,
)
_HELD = re.compile(
    r"\b(?:we\s+(?:hold|find|are\s+of\s+the\s+(?:view|opinion)|are\s+inclined|have\s+no\s+hesitation|do\s+not\s+find|"
    r"are\s+constrained|are\s+satisfied)|in\s+our\s+(?:view|opinion|considered\s+(?:view|opinion))|it\s+is\s+held)\b",
    re.I,
)
_RATIO = re.compile(
    r"(?:well[\s-]settled|settled\s+(?:principle|law|proposition)|it\s+is\s+(?:now\s+)?(?:well\s+)?settled|the\s+law\s+is|"
    r"principle\s+of\s+law|it\s+is\s+(?:a\s+)?trite|the\s+(?:legal\s+)?position\s+(?:is|of\s+law)|the\s+test\s+is)",
    re.I,
)
@dataclass(frozen=True)
class Segment:
    kind: str  # facts | issues | held | ratio | order
    start: int
    end: int
    method: str  # listing_match | rule

    def to_dict(self, text: str) -> dict:
        return {"kind": self.kind, "start": self.start, "end": self.end, "method": self.method,
                "text": text[self.start: self.end]}


def join(paras: list[str]) -> tuple[str, list[tuple[int, int]]]:
    """Full text with paragraphs separated by a blank line, and each paragraph's span."""
    spans, parts, offset = [], [], 0
    for para in paras:
        spans.append((offset, offset + len(para)))
        parts.append(para)
        offset += len(para) + 2
    return "\n\n".join(parts), spans


_SENTENCE_END = re.compile(r"(?<=[.?!।])\s+(?=[A-Z“\"(\u0980-\u09ff])")


def _listing_held(text: str, short_description: str) -> list[Segment]:
    """The court's own listing summary, sentence by sentence, located in the judgment.

    The summary is hard-wrapped on the site, so lines are joined first; located sentences that
    sit next to each other in the judgment are merged into one held span.
    """
    joined = re.sub(r"\s+", " ", short_description).strip()
    spans: list[tuple[int, int]] = []
    for sentence in _SENTENCE_END.split(joined):
        if len(sentence) < MIN_LISTING_QUOTE or _PROCEDURAL.search(sentence):
            continue
        located = locate_normalized(sentence, text)
        if located is not None:
            spans.append((located.start, located.end))
    merged: list[list[int]] = []
    for start, end in sorted(spans):
        if merged and start - merged[-1][1] <= 3:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return [Segment("held", start, end, "listing_match") for start, end in merged]


def _is_order(para: str) -> bool:
    return bool(_ORDER.match(para) or _DISPOSAL.search(para))


def _order_index(paras: list[str], body_start: int) -> int | None:
    floor = body_start + max(1, (len(paras) - body_start) // 2)
    for i in range(len(paras) - 1, floor - 1, -1):
        if _SIGNATURE.search(paras[i]) and len(paras[i]) < 120:
            continue
        if _is_order(paras[i]):
            # walk back to the first of a run of order paragraphs
            while i - 1 >= floor and _is_order(paras[i - 1]):
                i -= 1
            return i
    return None


def segment(paras: list[str], body_start: int, short_description: str = "") -> tuple[str, list[Segment], list[str]]:
    text, spans = join(paras)
    segments: list[Segment] = []
    missing: list[str] = []
    n = len(paras)

    order_at = _order_index(paras, body_start)
    end_of_reasons = order_at if order_at is not None else n
    if order_at is None:
        missing.append("order")
    else:
        last = order_at
        while (last + 1 < n and last - order_at < 2 and not _BOILERPLATE.match(paras[last + 1])
               and not (_SIGNATURE.search(paras[last + 1]) and len(paras[last + 1]) < 120)):
            last += 1
        order_start = spans[order_at][0]
        if not _ORDER.match(paras[order_at]):
            hit = _DISPOSAL.search(paras[order_at])
            sentence = max(paras[order_at].rfind(". ", 0, hit.start()) + 2, 0) if hit else 0
            order_start += sentence if sentence > 1 else 0
        segments.append(Segment("order", order_start, spans[last][1], "rule"))

    discussion_at = next((i for i in range(body_start, end_of_reasons) if _DISCUSSION.match(paras[i])), None)
    facts_at = next((i for i in range(body_start, discussion_at or end_of_reasons) if _FACTS.search(paras[i])), None)
    facts_from = facts_at if facts_at is not None else body_start
    facts_to = min(discussion_at if discussion_at is not None else end_of_reasons, facts_from + 6)
    while facts_from < facts_to and garbled(paras[facts_from]):
        facts_from += 1
    last_fact = facts_from
    while last_fact + 1 < facts_to and not garbled(paras[last_fact + 1]) \
            and spans[last_fact + 1][1] - spans[facts_from][0] <= MAX_FACTS_CHARS:
        last_fact += 1
    if facts_from < facts_to:
        begin = spans[facts_from][0] + len(_HEADING_PREFIX.match(paras[facts_from]).group(0)) \
            if _HEADING_PREFIX.match(paras[facts_from]) else spans[facts_from][0]
        end = min(spans[last_fact][1], begin + MAX_FACTS_CHARS)
        segments.append(Segment("facts", begin, end, "rule"))
    else:
        missing.append("facts")

    for i in [i for i in range(body_start, end_of_reasons) if _ISSUES.search(paras[i])][:3]:
        segments.append(Segment("issues", *spans[i], "rule"))

    held = _listing_held(text, short_description)
    reasoning_at = next((i for i in range(body_start, end_of_reasons) if _COURT_REASONING.match(paras[i])), None)
    reasons_from = reasoning_at if reasoning_at is not None else (discussion_at if discussion_at is not None else body_start)

    def court_voice(i: int) -> bool:
        """The court's own words: not counsel's submission, not a quotation of another judgment."""
        return not garbled(paras[i]) and not _SUBMISSION.search(paras[i][:250]) and not _QUOTED.match(paras[i])

    if not held:
        picks = [i for i in range(reasons_from, end_of_reasons) if _HELD.search(paras[i]) and court_voice(i)][-2:]
        held = [Segment("held", *spans[i], "rule") for i in picks]
    held_ranges = [(s.start, s.end) for s in held]
    ratio = [
        Segment("ratio", *spans[i], "rule")
        for i in range(reasons_from, end_of_reasons)
        if _RATIO.search(paras[i]) and court_voice(i) and not any(a <= spans[i][0] < b or spans[i][0] <= a < spans[i][1] for a, b in held_ranges)
    ][:3]
    segments.extend(held)
    segments.extend(ratio)
    if not held and not ratio:
        missing.append("held_or_ratio")
    segments.sort(key=lambda s: s.start)
    return text, segments, missing
