"""Precedents pilot crawler CLI.

    python -m scraper.precedents.crawl listings            # pass 1: judgment lists -> manifest
    python -m scraper.precedents.crawl select --target 400 # pick pilot candidates (no network)
    python -m scraper.precedents.crawl download --limit 50 # pass 2: PDFs, AD first

Everything is resumable: listing pages and PDFs already on disk are never fetched again.
Raw files live under data/raw/precedents/ (git-ignored).
"""

import argparse
import hashlib
import json
import logging
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from scraper.precedents.client import PoliteClient, StopCrawl
from scraper.precedents.listing import DIVISIONS, PAGE_SIZE, last_start, listing_url, parse_rows
from scraper.precedents.select import AREAS, areas_for, type_hint

ROOT = Path(__file__).resolve().parents[2] / "data" / "raw" / "precedents"
LISTINGS = ROOT / "listings"
PDFS = ROOT / "pdf"
MANIFEST = ROOT / "manifest.jsonl"
CANDIDATES = ROOT / "candidates.jsonl"
DOWNLOADS = ROOT / "downloads.jsonl"

log = logging.getLogger("precedents")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _append(path: Path, record: dict) -> None:
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def _listing_file(division: str, start: int) -> Path:
    return LISTINGS / f"{division}_{start:06d}.html"


def crawl_listings(client: PoliteClient) -> None:
    LISTINGS.mkdir(parents=True, exist_ok=True)
    for division in DIVISIONS:  # AD first
        start, last = 0, None
        while last is None or start <= last:
            path = _listing_file(division, start)
            if path.exists():
                html = path.read_text(encoding="utf-8")
            else:
                response = client.get(listing_url(division, start))
                if response is None:
                    continue  # counted failure; the same page is tried again after the pause
                html = response.content.decode("utf-8", errors="replace")
                if not parse_rows(html, division):
                    if start == 0:
                        raise StopCrawl(f"{division}: first page has no judgment rows; layout changed?")
                    log.info("listing %s start=%s is empty: end of the list", division, start)
                    break  # the pager can overstate the last page
                path.write_text(html, encoding="utf-8")
                log.info("listing %s start=%s saved", division, start)
            last = last_start(html) if last is None else last
            start += PAGE_SIZE
    build_manifest()


def build_manifest() -> None:
    seen: dict[str, dict] = {}
    for path in sorted(LISTINGS.glob("*.html")):
        division = path.name.split("_")[0]
        for row in parse_rows(path.read_text(encoding="utf-8"), division):
            seen.setdefault(row.pdf_url, row.to_dict())
    MANIFEST.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in seen.values()), encoding="utf-8")
    log.info("manifest: %s judgments (%s)", len(seen), dict(Counter(r["division"] for r in seen.values())))


def select_candidates(target: int) -> None:
    """Tier 1: every row whose listing text names an area. Tier 2 fills the rest with likely
    case types (area decided from the full text later), AD first. Downloads run AD first."""
    rows = _read_jsonl(MANIFEST)
    picked: dict[str, dict] = {}

    def take(pools: dict[str, list[dict]]) -> None:
        while len(picked) < target and any(pools.values()):
            for name in list(pools):
                while pools[name] and pools[name][0]["pdf_url"] in picked:
                    pools[name].pop(0)
                if pools[name] and len(picked) < target:
                    row = pools[name].pop(0)
                    picked[row["pdf_url"]] = row

    tier1: dict[str, dict[str, list[dict]]] = {d: {area: [] for area in AREAS} for d in DIVISIONS}
    tier2: dict[str, dict[str, list[dict]]] = {d: {} for d in DIVISIONS}
    for row in rows:
        division = row["division"]
        areas = areas_for(row["case_label"], row["parties"], row["short_description"])
        if areas:
            tier1[division][areas[0]].append({**row, "areas": areas, "tier": 1})
            continue
        hint = type_hint(row["case_label"], row["parties"], row["short_description"])
        if hint:
            tier2[division].setdefault(hint, []).append({**row, "areas": [], "type_hint": hint, "tier": 2})
    for division in DIVISIONS:  # every named match first (AD, then HCD) ...
        take(tier1[division])
    for division in DIVISIONS:  # ... then likely case types, AD first
        take(tier2[division])
    order = list(DIVISIONS)
    ordered = sorted(picked.values(), key=lambda r: (order.index(r["division"]), r["tier"]))  # download AD first
    CANDIDATES.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in ordered), encoding="utf-8")
    log.info(
        "candidates: %s (division %s, tier %s, area/hint %s)",
        len(ordered),
        dict(Counter(r["division"] for r in ordered)),
        dict(Counter(r["tier"] for r in ordered)),
        dict(Counter((r["areas"] or [r.get("type_hint")])[0] for r in ordered)),
    )


def download(client: PoliteClient, limit: int, queue: Path = CANDIDATES) -> None:
    PDFS.mkdir(parents=True, exist_ok=True)
    done = {d["pdf_url"] for d in _read_jsonl(DOWNLOADS)}
    fetched = 0
    for row in _read_jsonl(queue):
        if fetched >= limit:
            break
        if row["pdf_url"] in done:
            continue
        name = Path(row["pdf_url"]).name
        response = client.get(row["pdf_url"], pdf=True)
        if response is None:
            continue
        body = response.content
        sha = hashlib.sha256(body).hexdigest()
        (PDFS / f"{sha}.pdf").write_bytes(body)
        _append(
            DOWNLOADS,
            {
                "pdf_url": row["pdf_url"],
                "file": f"{sha}.pdf",
                "source_name": name,
                "sha256": sha,
                "bytes": len(body),
                "last_modified": response.headers.get("Last-Modified"),
                "fetched_at": _now(),
            },
        )
        done.add(row["pdf_url"])
        fetched += 1
        log.info("pdf %s/%s %s (%s KB)", fetched, limit, name, len(body) // 1024)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["listings", "manifest", "select", "download"])
    parser.add_argument("--limit", type=int, default=50, help="PDFs to fetch in this run (download)")
    parser.add_argument("--target", type=int, default=400, help="candidates to select (select)")
    parser.add_argument("--queue", type=Path, default=None, help="download from this JSONL of listing rows instead of candidates.jsonl")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    ROOT.mkdir(parents=True, exist_ok=True)
    try:
        if args.command == "manifest":
            build_manifest()
        elif args.command == "select":
            select_candidates(args.target)
        else:
            client = PoliteClient()
            try:
                crawl_listings(client) if args.command == "listings" else download(client, args.limit, args.queue or CANDIDATES)
            finally:
                log.info("requests made: %s", client.requests_made)
    except StopCrawl as stop:
        log.warning("stopped: %s", stop)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
