"""Sentence splitting for judgments: never split after legal or Latin abbreviations."""

import re

# Abbreviations after which a full stop does NOT end a sentence (case-insensitive).
ABBREVIATIONS = {
    "i.e", "e.g", "viz", "s", "ss", "sec", "secs", "art", "arts", "no", "nos", "u/s", "j", "c.j", "jj", "etc",
    "mr", "mrs", "ms", "dr", "md", "mst", "ltd", "co", "govt", "vs", "v", "ors", "anr", "hon'ble", "para", "paras",
    "ref", "cl", "sub", "ext", "exts", "p", "pp", "vol", "ord", "r", "rr", "cr", "crl", "misc", "div", "h.c.d", "a.d",
    "dlr", "bld", "blc", "mlr", "al", "ibid", "cf", "approx", "dist", "p.s", "u.p", "s.i", "a.s.i", "o.c",
}
_CANDIDATE = re.compile(r"[.?!।]\s+(?=[A-Z“\"(ঀ-৿])")
_TOKEN_BEFORE = re.compile(r"([A-Za-z'/.]+)\.$")


def _is_abbreviation(text: str, dot_index: int) -> bool:
    if text[dot_index] != ".":
        return False
    match = _TOKEN_BEFORE.search(text[max(0, dot_index - 12): dot_index + 1])
    if not match:
        return False
    token = match.group(1).lower().strip(".")
    initials = re.fullmatch(r"(?:[a-z]\.){0,4}[a-z]", token) is not None  # "A.K.M. Rahman", "S. Ali"
    return token in ABBREVIATIONS or initials


def split_sentences(text: str) -> list[str]:
    sentences, start = [], 0
    for match in _CANDIDATE.finditer(text):
        if _is_abbreviation(text, match.start()):
            continue
        sentences.append(text[start: match.start() + 1].strip())
        start = match.end()
    tail = text[start:].strip()
    return [s for s in [*sentences, tail] if s]


def sentence_ends(text: str) -> list[int]:
    """Offsets just after each sentence end (for trimming at a boundary)."""
    return [m.start() + 1 for m in _CANDIDATE.finditer(text) if not _is_abbreviation(text, m.start())]


_CONTINUATION = re.compile(r"[a-z(,;]")
PAGE_MARK = re.compile(r"^\s*(?:[-–—_=*]{2,}|=\s*\d{1,3}\s*=|\d{1,3}\s*[-–]|\[\d{1,3}\])\s*")
_TERMINAL = re.compile(r"[.?!।][\"”’')]*\s*$")


def expand_to_sentences(text: str, start: int, end: int) -> tuple[int, int] | None:
    """Widen [start, end) to whole sentences inside its paragraph of the judgment text.

    Returns None when the span does not end in a real sentence end within the paragraph
    (e.g. the paragraph is cut off), so the caller never quotes a fragment."""
    start = start + len(text[start:end]) - len(text[start:end].lstrip())
    end = start + len(text[start:end].rstrip())  # a segment may end after its paragraph break
    para_start = text.rfind("\n\n", 0, start)
    para_start = 0 if para_start < 0 else para_start + 2
    # A paragraph split by a page break continues the previous one: join them back.
    while para_start > 0 and _CONTINUATION.match(text[para_start:]) and not _TERMINAL.search(text[:para_start - 2]):
        previous = text.rfind("\n\n", 0, para_start - 2)
        para_start = 0 if previous < 0 else previous + 2
    para_end = text.find("\n\n", end)
    para_end = len(text) if para_end < 0 else para_end
    para = text[para_start:para_end]
    ends = [para_start + e for e in sentence_ends(para)]
    if _TERMINAL.search(para) and not _is_abbreviation(para.rstrip("\"”’') \n"), len(para.rstrip("\"”’') \n")) - 1):
        ends.append(para_start + len(para.rstrip()))
    para_start += len(PAGE_MARK.match(text[para_start:]).group(0)) if PAGE_MARK.match(text[para_start:]) else 0
    starts = [para_start] + [e + len(text[e:]) - len(text[e:].lstrip()) for e in ends if e < para_end]
    new_start = max(s for s in starts if s <= max(start, para_start))
    after = [e for e in ends if e >= end - 1 and e > new_start]
    if not after:
        return None
    return new_start, min(after)
