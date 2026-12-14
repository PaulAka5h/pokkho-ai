"""Parse one judgments listing page of supremecourt.gov.bd into rows (no network)."""

import re
from dataclasses import asdict, dataclass
from urllib.parse import urljoin

from bs4 import BeautifulSoup, Comment

SITE = "https://www.supremecourt.gov.bd/"
LISTING_BASE = SITE + "web/"
PAGE_SIZE = 50
DIVISIONS = {"AD": 1, "HCD": 2}
JUDGMENTS_TYPE = 5  # 5 = Judgments, 4 = Orders (not crawled)

_PDF = re.compile(r"resources/documents/[^\"'#?]+\.pdf$", re.I)
_UPLOADED = re.compile(r"Uploaded on\s*:\s*(\d{2}-[A-Z]{3}-\d{2})", re.I)
_COURT = re.compile(r"((?:Main|Annex)\s+Building\s+Court\s+No\.?\s*\d+|COURT\s+NO\.?\s*\d+)", re.I)
_PAGE_START = re.compile(r"start=(\d+)")
_PAGE_OPTION = re.compile(r"<option\s[^>]*id=\"(\d+)\"")


@dataclass(frozen=True)
class ListingRow:
    division: str
    pdf_url: str
    case_label: str
    case_detail: str
    uploaded_on: str | None
    court: str | None
    parties: str
    short_description: str

    def to_dict(self) -> dict:
        return asdict(self)


def listing_url(division: str, start: int) -> str:
    div = DIVISIONS[division]
    return f"{LISTING_BASE}?page=judgments.php&menu=00&div_id={div}&type_id={JUDGMENTS_TYPE}&start={start}"


def _text(node) -> str:
    for br in node.find_all("br"):
        br.replace_with("\n")
    lines = [re.sub(r"[ \t\r\f\v]+", " ", line).strip() for line in node.get_text().split("\n")]
    return "\n".join(line for line in lines if line)


def parse_rows(html: str, division: str) -> list[ListingRow]:
    soup = BeautifulSoup(html, "lxml")
    rows: list[ListingRow] = []
    for tr in soup.find_all("tr"):
        cells = tr.find_all("td", recursive=False)
        if len(cells) != 4:
            continue
        link = cells[1].find("a", href=_PDF)
        if link is None:
            continue
        label_lines = _text(link).split("\n")
        comments = " ".join(str(c) for c in cells[1].find_all(string=lambda s: isinstance(s, Comment)))
        meta = cells[1].get_text(" ") + " " + comments
        uploaded = _UPLOADED.search(meta)
        court = _COURT.search(meta)
        rows.append(
            ListingRow(
                division=division,
                pdf_url=urljoin(SITE + "web/", link["href"].strip()),
                case_label=label_lines[0],
                case_detail=" ".join(label_lines[1:]).strip("() ./"),
                uploaded_on=uploaded.group(1).upper() if uploaded else None,
                court=re.sub(r"\s+", " ", court.group(1)) if court else None,
                parties=_text(cells[2]),
                short_description=_text(cells[3]),
            )
        )
    return rows


def last_start(html: str) -> int:
    """Highest page offset in the pager: AD links every page, HCD uses a page-number dropdown."""
    starts = [int(s) for s in _PAGE_START.findall(html)]
    pages = [int(p) for p in _PAGE_OPTION.findall(html)]
    return max([*starts, *((p - 1) * PAGE_SIZE for p in pages)], default=0)
