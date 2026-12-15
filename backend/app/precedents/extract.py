"""PDF -> paragraphs, and header fields (bench, judgment date, case number). Rules only."""

import re
import unicodedata
from dataclasses import dataclass
from datetime import date

import pymupdf

_PAGE_NUMBER = re.compile(r"^\s*(?:page\s*)?[-–(]?\s*\d{1,3}\s*[-–)]?\s*(?:of\s+\d{1,3})?\s*$", re.I)
_SPACES = re.compile(r"[ \t ]+")
_HYPHEN_BREAK = re.compile(r"(\w)-\s*\n\s*(\w)")

MONTHS = {m: i for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july", "august", "september",
     "october", "november", "december"], start=1)}
_NUMERIC_DATE = r"(\d{1,2})[./-](\d{1,2})[./-](\d{4})"
_WORD_DATE = r"(\d{1,2})(?:st|nd|rd|th)?\s+(?:day\s+of\s+)?([A-Za-z]+),?\s*(\d{4})"
_JUDGMENT_DATE = re.compile(
    r"(?:date\s+of\s+(?:hearing\s+and\s+)?(?:judg(?:e)?ment|order)|(?<!and\s)(?<!dated\s)judg(?:e)?ment\s+(?:was\s+)?"
    r"(?:delivered\s+|pronounced\s+)?on|heard\s+and\s+judg(?:e)?ment\s+on)"
    r"[\s.]*[:\-–]?\s*(?:the\s+)?(" + _NUMERIC_DATE + "|" + _WORD_DATE + ")",
    re.I,
)
_HEARING_DATE = re.compile(r"(?:date\s+of\s+hearing|heard\s+on)[\s.]*[:\-–]?\s*(?:the\s+)?(" + _NUMERIC_DATE + "|" + _WORD_DATE + ")", re.I)
_BODY_START = re.compile(r"^(?:J\s*U\s*D\s*G\s*(?:E\s*)?M\s*E\s*N\s*T|O\s*R\s*D\s*E\s*R)\s*[:.]?\s*$|^\s*(?:রায়|আদেশ)\s*$", re.I)
_JUSTICE = re.compile(
    r"Justice[ ]+((?!(?:Mr|Mrs|Ms|Madam|Justice|Chief|And)\b)[A-Z][A-Za-z.'’\-]*"
    r"(?:[ ]+(?!(?:Mr|Mrs|Ms|Madam|Justice|Chief|And|First|Civil|Criminal|Writ|Appeal)\b)(?![A-Z]{3,}\b)[A-Z][A-Za-z.'’\-]*){0,5})",
)
_CASE_NO = re.compile(
    r"\b((?:civil|criminal|writ|first|second|family|jail)\s+[a-z()\s.]{0,45}?)\s*no(?:s)?\s*\.?\s*"
    r"([\d](?:[\d,\s\-–&]|and|with)*?)\s+of\s+(\d{2,4})\b",
    re.I,
)


# AD style: the signed date follows the judges' signatures at the end ("J. J. The 18th May, 2022").
_SIGNED_DATE = re.compile(r"(?:^|\bJ\.\s+|^\s*)(?:the\s+)?(" + _NUMERIC_DATE + "|" + _WORD_DATE + r")\s*[./]*", re.I)


@dataclass(frozen=True)
class Header:
    bench: list[str]
    judgment_date: date | None
    date_source: str | None
    date_flag: str | None  # set when a date was found but not trusted (kept for review, not saved)
    case_number: str | None
    body_start: int  # index of the first body paragraph


def nfc(value: str) -> str:
    return unicodedata.normalize("NFC", value)


_TERMINAL = re.compile(r"[.:?!;\u0964\"”’)]\s*$")
_NUMBERED = re.compile(r"^(?:\(?\d{1,3}\)?[.)]|\(?[ivx]{1,5}\)|[A-Z]\.)\s")


def _lines(doc) -> list[tuple[int, float, float, float, float, str]]:
    out = []
    for number, page in enumerate(doc):
        for block in page.get_text("blocks", sort=True):
            if block[6] != 0:  # image block
                continue
            raw = _HYPHEN_BREAK.sub(r"\1-\2", block[4])
            text = nfc(_SPACES.sub(" ", " ".join(line.strip() for line in raw.splitlines())).strip())
            if text and not _PAGE_NUMBER.match(text):
                out.append((number, block[0], block[1], block[2], block[3], text))
    return out


def _median(values: list[float], default: float) -> float:
    values = sorted(values)
    return values[len(values) // 2] if values else default


def paragraphs(pdf_bytes: bytes) -> list[str]:
    """Text in reading order, lines merged into paragraphs, page numbers dropped.

    Word exports often give one block per line. A new paragraph starts when the previous
    line ended a sentence well short of the right margin, when a numbered paragraph starts,
    or when the vertical gap is clearly larger than the usual line spacing.
    """
    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as doc:
        lines = _lines(doc)
    if not lines:
        return []
    right = _median([l[3] for l in lines if len(l[5]) > 40], max(l[3] for l in lines))
    gaps = [b[2] - a[4] for a, b in zip(lines, lines[1:]) if a[0] == b[0] and b[2] > a[4]]
    usual_gap = _median(gaps, 10.0)
    out: list[str] = [lines[0][5]]
    for prev, line in zip(lines, lines[1:]):
        same_page = prev[0] == line[0]
        short_end = prev[3] < right - 40 and _TERMINAL.search(prev[5]) is not None
        wide_gap = same_page and (line[2] - prev[4]) > usual_gap * 1.25 + 2
        new_para = (
            short_end
            or _NUMBERED.match(line[5]) is not None
            or (wide_gap and _TERMINAL.search(prev[5]) is not None)
            or (same_page and line[2] < prev[2] - 1)  # column or layout jump
        )
        if new_para:
            out.append(line[5])
        else:
            out[-1] = f"{out[-1]} {line[5]}"
    return [re.sub(r"\s{2,}", " ", p).strip() for p in out]


def parse_date(raw: str) -> date | None:
    numeric = re.fullmatch(_NUMERIC_DATE, raw.strip())
    try:
        if numeric:
            day, month, year = (int(g) for g in numeric.groups())
            return date(year, month, day)
        worded = re.fullmatch(_WORD_DATE, raw.strip(), re.I)
        if worded and worded.group(2).lower() in MONTHS:
            return date(int(worded.group(3)), MONTHS[worded.group(2).lower()], int(worded.group(1)))
    except ValueError:
        return None
    return None


def _first_date(pattern: re.Pattern[str], text: str) -> date | None:
    for match in pattern.finditer(text):
        parsed = parse_date(match.group(1))
        if parsed:
            return parsed
    return None


def header(paras: list[str]) -> Header:
    head_end = min(len(paras), 60)
    start = None
    for i, para in enumerate(paras[:head_end]):
        if _BODY_START.match(para):
            start = i + 1
            break
        if _JUDGMENT_DATE.search(para) or _HEARING_DATE.search(para):
            start = i + 1
    start = start if start is not None else 0
    head_window = "\n".join(paras[: max(start, 12)])
    # Only the header's "Date of judgment"/"Judgment on" line, else the signed date at the end.
    # Never a date of an earlier proceeding, never the hearing date.
    judgment = _first_date(_JUDGMENT_DATE, "\n".join(paras[:start]) if start else head_window)
    signed = None
    if judgment is None:
        for para in reversed(paras[-6:]):
            match = _SIGNED_DATE.search(para) if len(para) < 160 else None
            signed = parse_date(match.group(1)) if match else None
            if signed:
                break
    bench: list[str] = []
    present = head_window.lower().find("present")
    for match in _JUSTICE.finditer(head_window[present if present >= 0 else 0:]):
        name = re.sub(r"\s+(?:Chief|And|J)\.?$", "", match.group(1).strip(" ,.")).strip()
        if name and name not in bench:
            bench.append(name)
    case = _CASE_NO.search(head_window)
    case_number = None
    if case:
        case_number = re.sub(r"\s+", " ", f"{case.group(1).strip()} No. {case.group(2).strip(' ,')} of {case.group(3)}")
    found = judgment or signed
    flag = None
    if found is not None and case is not None:
        year = int(case.group(3))
        year = year if year > 99 else (2000 + year if year <= found.year % 100 + 1 else 1900 + year)
        if found.year < year:
            flag = f"date_before_case_year:{found.isoformat()}<{year}"
    if found is not None and found > date.today():
        flag = f"date_in_future:{found.isoformat()}"
    return Header(
        bench=bench[:7],
        judgment_date=None if flag else found,
        date_source=None if flag or found is None else ("judgment" if judgment else "signed"),
        date_flag=flag,
        case_number=case_number,
        body_start=start,
    )
