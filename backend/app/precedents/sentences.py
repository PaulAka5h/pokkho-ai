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
