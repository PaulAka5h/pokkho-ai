"""Deterministic pilot selection: which listed judgments belong to the five pilot areas.

Rows are matched on case label, parties and short description before download; the
structurer confirms the area on the full text afterwards. Sexual-offence and child cases
are excluded entirely (owner decision, 2026-12-14), including custody and guardianship.
"""

import re

AREAS: dict[str, re.Pattern[str]] = {
    "ni_act_138": re.compile(
        r"negotiable\s+instruments?|\bN\.\s?I\.?\s+Act|\bNI\s+Act|dishono(?:u)?r(?:ed)?\s+(?:of\s+)?(?:the\s+)?cheques?",
        re.I,
    ),
    "cheating_breach_of_trust": re.compile(
        r"criminal\s+breach\s+of\s+trust|\bcheating\b|sections?\s+(?:406|420)\b|\b(?:406|420)\s*(?:/|and)\s*(?:406|420)\b",
        re.I,
    ),
    "crpc_bail_quashing": re.compile(
        r"561\s*-?\s*A|\bquash(?:ed|ing)?\b|\bbail\b|sections?\s+49[78]\b|anticipatory",
        re.I,
    ),
    "family": re.compile(
        r"family\s+courts?|\bdower\b|den\s*mohr|\bmaintenance\b|\bkhula\b|\btalaq\b|\bdivorce\b|"
        r"muslim\s+family\s+laws|restitution\s+of\s+conjugal",
        re.I,
    ),
    "narcotics_2018": re.compile(
        r"narcotics?\s+control|madak|\bnarcotics\b|\bheroin\b|\bphensedyl\b|\byaba\b|\bganja\b|"
        r"\bcannabis\b|মাদক", re.I),
    "land": re.compile(
        r"specific\s+relief|state\s+acquisition|\bS\.?\s?A\.?\s?T\.?\s+Act|title\s+suit|\bpartition\b|"
        r"pre-?emption|\bkhas\b|record\s+of\s+rights|\bkhatian\b|transfer\s+of\s+property|"
        r"declaration\s+of\s+title|recovery\s+of\s+(?:khas\s+)?possession|\bmutation\b",
        re.I,
    ),
}

EXCLUDE = re.compile(
    r"\brap(?:e|ed|ing)\b|sexual|nari\s*-?\s*o\s*-?\s*shishu|women\s+and\s+children|\bshishu\b|"
    r"children\s+act|\bjuvenile|\bchild(?:ren)?\b|\bminor\b|pornograph|\bacid\b|trafficking|abduct|"
    r"\b37[56]\b|custody|guardian(?:ship)?|ধর্ষণ|নারী\s*ও\s*শিশু|শিশু",
    re.I,
)

# Case types that cannot be a reasoned precedent for these areas (administrative or procedural).
_SKIP_LABEL = re.compile(r"contempt|tender|review\s+petition|no\s+number|death\s+reference", re.I)


def areas_for(case_label: str, parties: str, short_description: str) -> list[str]:
    text = f"{case_label}\n{parties}\n{short_description}"
    if EXCLUDE.search(text) or _SKIP_LABEL.search(case_label):
        return []
    return [name for name, pattern in AREAS.items() if pattern.search(text)]


def is_excluded(text: str) -> bool:
    return bool(EXCLUDE.search(text))


# Tier 2: most listing descriptions are one word ("Absolute"), so the case type is the only hint.
# The area is confirmed (or the judgment dropped) from the full text after download.
TYPE_HINTS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"^Criminal\s+(?:Appeal\(A\)|Petition)", re.I), "criminal_ad"),
    (re.compile(r"^Civil\s+(?:Appeal|Petition)(?!.*review)", re.I), "civil_ad"),
    (re.compile(r"^Criminal\s+Misc", re.I), "crpc_bail_quashing"),
    (re.compile(r"^Criminal\s+Revision", re.I), "ni_act_138"),
    (re.compile(r"^(?:Civil\s+Revision|First\s+Appeal)", re.I), "land"),
]


def type_hint(case_label: str, parties: str, short_description: str) -> str | None:
    """A likely area from the case type alone, or None (never for excluded or procedural rows)."""
    if EXCLUDE.search(f"{case_label}\n{parties}\n{short_description}") or _SKIP_LABEL.search(case_label):
        return None
    return next((hint for pattern, hint in TYPE_HINTS if pattern.search(case_label)), None)
