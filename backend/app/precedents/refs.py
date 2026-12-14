"""References inside a judgment: law-report citations and Act/section mentions. Rules only.

Commercial law reports (DLR, BLD, MLR, BLC, ...) are kept ONLY as citation strings found in
the public judgment; their text is never fetched or stored.
"""

import re
from collections import Counter
from dataclasses import dataclass

_REPORTS = r"DLR|BLD|MLR|BLC|ALR|BLT|LNJ|CLR|ADC|SCOB|LM|BSCD|BCR|SCR|AIR|SCC|PLD"
_CITATIONS = [
    # 33 DLR (AD) 13 / 14 BLD (AD)254 / 56 DLR 264
    re.compile(rf"\b\d{{1,3}}\s*(?:{_REPORTS})\s*(?:\((?:AD|HCD|HC|SC|PC)\)|\[(?:AD|HCD)\])?\s*\d{{1,4}}\b"),
    # 2008 BLD (AD) 39 / (2008) 28 BLD (AD) 39
    re.compile(rf"\(?\b(?:19|20)\d{{2}}\)?\s*(?:\d{{1,3}}\s*)?(?:{_REPORTS})\s*\((?:AD|HCD|HC|SC)\)\s*\d{{1,4}}\b"),
    # 19 SCOB [2024] AD 1
    re.compile(r"\b\d{1,3}\s*SCOB\s*\[(?:19|20)\d{2}\]\s*(?:AD|HCD)\s*\d{1,4}\b"),
]

ACTS: list[tuple[str, int | None, re.Pattern[str]]] = [
    ("Negotiable Instruments Act", 1881, re.compile(r"negotiable\s+instruments?\s+act|\bN\.?\s?I\.?\s+Act\b", re.I)),
    ("Code of Criminal Procedure", 1898, re.compile(r"code\s+of\s+criminal\s+procedure|\bCr\.?\s?P\.?\s?C\b|ফৌজদারী\s+কার্যবিধি", re.I)),
    ("Penal Code", 1860, re.compile(r"penal\s+code|(?<![A-Za-z.])P\.\s?C\.?(?![A-Za-z])|দণ্ডবিধি", re.I)),
    ("Code of Civil Procedure", 1908, re.compile(r"code\s+of\s+civil\s+procedure|\bC\.?\s?P\.?\s?C\b|দেওয়ানী\s+কার্যবিধি", re.I)),
    ("Specific Relief Act", 1877, re.compile(r"specific\s+relief\s+act|\bS\.?\s?R\.?\s+Act\b", re.I)),
    ("State Acquisition and Tenancy Act", 1950, re.compile(r"state\s+acquisition\s+and\s+tenancy\s+act|\bS\.?\s?A\.?\s?(?:&|and)?\s?T\.?\s+Act\b", re.I)),
    ("Family Courts Ordinance", 1985, re.compile(r"family\s+courts?\s+(?:ordinance|act)", re.I)),
    ("Muslim Family Laws Ordinance", 1961, re.compile(r"muslim\s+family\s+laws?\s+ordinance|\bM\.?\s?F\.?\s?L\.?\s?O\b", re.I)),
    ("Evidence Act", 1872, re.compile(r"evidence\s+act", re.I)),
    ("Limitation Act", 1908, re.compile(r"limitation\s+act", re.I)),
    ("Transfer of Property Act", 1882, re.compile(r"transfer\s+of\s+property\s+act|\bT\.?\s?P\.?\s+Act\b", re.I)),
    ("Registration Act", 1908, re.compile(r"\bregistration\s+act", re.I)),
    ("Artha Rin Adalat Ain", 2003, re.compile(r"artha\s+rin\s+adalat\s+ain", re.I)),
    ("Constitution of the People's Republic of Bangladesh", 1972, re.compile(r"\bconstitution\b", re.I)),
]
# A marker word is required; "s." / "ss." only as standalone words ("u/s 138" too).
_SECTION = re.compile(
    r"(?:\b(?:sections?|articles?|arts?\.|secs?\.)|(?<![A-Za-z])ss?\.|\bu/s\.?|ধারা)\s*"
    r"((?:\d{1,3}[A-Z]{0,2}(?:\([0-9A-Za-z]{1,4}\))*(?:\s*(?:,|and|&|/|or)\s*(?=\d))?){1,6})",
    re.I,
)
# One reference: the number with its sub-sections kept together ("426(2A)", "9(1)").
_TOKEN = re.compile(r"(\d{1,3}[A-Z]{0,2})((?:\([0-9A-Za-z]{1,4}\))*)")
_ACT_WINDOW = 110
_FIRST_LAW = re.compile(
    r"\b(?:Rules?|Regulations?|Ordinance|Act|Ain|Code|Constitution|Order)\b|\bCr\.?\s?P\.?\s?C\b|\bC\.?\s?P\.?\s?C\b|\bP\.\s?C\b",
    re.I,
)


@dataclass(frozen=True)
class StatuteRef:
    act: str
    year: int | None
    section: str  # e.g. "426(2A)"
    unit: str  # "section" | "article"
    count: int

    @property
    def label(self) -> str:
        return f"{'art.' if self.unit == 'article' else 's.'}{self.section}"

    def to_dict(self) -> dict:
        return {"act": self.act, "year": self.year, "section": self.section, "unit": self.unit,
                "label": self.label, "count": self.count}


def citations(text: str) -> list[str]:
    found: list[str] = []
    for pattern in _CITATIONS:
        for match in pattern.finditer(text):
            value = re.sub(r"\s+", " ", match.group(0)).strip(" ()")
            if value not in found:
                found.append(value)
    return found


def statute_refs(text: str) -> list[StatuteRef]:
    """Section/article mentions tied to a known Act named within the next ~110 characters."""
    counts: Counter[tuple[str, int | None, str, str]] = Counter()
    for match in _SECTION.finditer(text):
        window = text[match.end(): match.end() + _ACT_WINDOW]
        cut = re.search(r"[.;]\s+[A-Z]", window)
        window = window[: cut.start()] if cut else window
        # The Act must be named before the next section/article marker, which starts its own reference.
        nxt = _SECTION.search(window)
        window = window[: nxt.start()] if nxt else window
        # Attach only to the FIRST law named: "section 26(2) of the Emergency Power Rules, 2007 ... Penal Code"
        # belongs to the Rules (not a known Act), never to the Penal Code further on.
        hits = [(m.start(), m.end(), name, year) for name, year, pattern in ACTS for m in [pattern.search(window)] if m]
        act = None
        if hits:
            start, end, name, year = min(hits)
            other = next((o for o in _FIRST_LAW.finditer(window)
                          if not any(h[0] <= o.start() < h[1] for h in hits)), None)
            act = None if other is not None and other.start() < start else (name, year)
        if act is None:
            continue
        is_article = match.group(0).lower().startswith("art")
        is_constitution = act[0].startswith("Constitution")
        if is_article != is_constitution:
            continue
        unit = "article" if is_constitution else "section"
        for number, subs in _TOKEN.findall(match.group(1)):
            counts[(act[0], act[1], (number.upper() + subs), unit)] += 1
    return [StatuteRef(a, y, s, u, n) for (a, y, s, u), n in counts.most_common()]
