"""Privacy for displayed precedents (owner decision 2026-12-14).

- Family cases: parties are shown as initials only.
- Any name that follows a child/victim word in a quote is replaced, e.g.
  "the victim Rina Akter" -> "the victim [name withheld]".
- Family cases: the parties' own names are replaced by their initials inside quotes too.
Sexual-offence and child cases are excluded before this point (structure.area_check).
"""

import re

_HONORIFIC = r"(?:(?:Md|Mst|Mosammat|Mohammad|Muhammad|Sheikh|Syed|Sk|Mrs?|Ms|Most|Miss)\.?\s+)"
_NAME = rf"{_HONORIFIC}?[A-Z][a-z'’]+(?:\s+(?:@\s*)?[A-Z][a-z'’]+){{0,3}}"
_ROLE = re.compile(
    rf"\b((?:the\s+)?(?:victim|minor|child|girl|boy|daughter|son|baby|infant|ward|survivor|deceased\s+girl)s?"
    rf"(?:\s+(?:named|namely|viz\.?|called))?[\s,:-]+)({_NAME})",
)
_VERSUS = re.compile(r"\s*(?:-?\s*v(?:er)?s(?:us)?\.?-?|-versus-|-vs-)\s*", re.I)
_DROP = re.compile(r"\b(?:and\s+(?:others?|another)|represented\s+by.*|\.{2,}.*)$", re.I)


def initials(name: str) -> str:
    words = [w for w in re.findall(r"[A-Za-z][A-Za-z'’]*", name)
             if w.lower() not in {"md", "mst", "mosammat", "mohammad", "muhammad", "mr", "mrs", "ms", "most", "sk", "and"}]
    return ".".join(w[0].upper() for w in words[:4]) + "." if words else "[party]"


def split_parties(parties: str) -> list[str]:
    one_line = re.sub(r"\s+", " ", re.sub(r"\s*=\s*", " ", parties)).strip()
    return [_DROP.sub("", side).strip(" ,.") for side in _VERSUS.split(one_line) if side.strip(" ,.")]


def display_parties(parties: str, family: bool) -> str:
    sides = split_parties(parties)
    if not family:
        return " v. ".join(sides) if sides else parties
    return " v. ".join(initials(side) for side in sides) or "[parties withheld]"


def redact_quote(text: str, party_names: list[str] | None = None) -> tuple[str, bool]:
    """Returns (text, changed)."""
    out = _ROLE.sub(lambda m: f"{m.group(1)}[name withheld]", text)
    for name in party_names or []:
        core = re.sub(rf"^{_HONORIFIC}", "", name).strip()
        if len(core) >= 4:
            out = re.sub(re.escape(core), initials(core), out)
    return out, out != text
