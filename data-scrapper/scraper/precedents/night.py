"""One crawl night: wait for 22:00 Dhaka, download by area need, stop at 06:00, then structure, load, embed, review, report.

    python -m scraper.precedents.night run            # the whole night (sleeps until 22:00 Dhaka if it is earlier)
    python -m scraper.precedents.night queue          # print the queue per area (no network)

Rules (owner): one request per 5 s counted from the end of the previous download (PoliteClient), only 22:00-06:00
Asia/Dhaka, public supremecourt.gov.bd only, High Court Division first and then Appellate Division, sexual-offence and
child cases excluded (listing text, then full text), stop when the precedents DB reaches 300 MB. A target counts
judgments whose FULL TEXT confirms the area (listing summaries are mostly one line); an area stops at its target or
at MAX_DOWNLOADS_FACTOR x target downloads. Re-run every night: state and downloads are resumable.
"""

import argparse
import json
import logging
import re
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

from scraper.precedents import crawl
from scraper.precedents.client import DHAKA, NIGHT_START_HOUR, PoliteClient, StopCrawl, in_night_window
from scraper.precedents.select import AREAS, is_excluded, areas_for

log = logging.getLogger("precedents.night")
REPO = Path(__file__).resolve().parents[3]
BACKEND = REPO / "backend"
PROCESSED = REPO / "data-scrapper" / "data" / "processed" / "precedents"
STATE = crawl.ROOT / "night_state.json"
QUEUE = crawl.ROOT / "night_queue.jsonl"
TARGETS = {"family": 150, "cheating_breach_of_trust": 100, "land": 100, "crpc_bail_quashing": 100,
           "ni_act_138": 100, "narcotics_2018": 80}
MAX_DOWNLOADS_FACTOR = 6
CHUNK = 50  # downloads between two structuring passes (needs are recomputed after each)
# Listing summaries are one-liners, so the case type is the hint (the full text decides the area afterwards).
LABELS = {
    "family": ("Civil Revision", "Writ Petition", "First Appeal", "First Misc Appeal"),
    "cheating_breach_of_trust": ("Criminal Misc", "Criminal Revision", "Criminal Appeal(H)"),
    "land": ("Civil Revision", "First Appeal", "First Misc Appeal"),
    "crpc_bail_quashing": ("Criminal Misc",),
    "ni_act_138": ("Criminal Revision", "Criminal Appeal(H)"),
    "narcotics_2018": ("Criminal Appeal(H)", "Criminal Misc", "Criminal Revision"),
}
_SKIP = re.compile(r"contempt|tender|review\s+petition|no\s+number|death\s+reference", re.I)
_UPLOADED = re.compile(r"(\d{1,2})-([A-Za-z]{3})-(\d{2})")


def uploaded_key(row: dict) -> tuple:
    """Newest first (the law changed: Family Courts Act 2023); unknown dates last."""
    match = _UPLOADED.search(row.get("uploaded_on") or "")
    if not match:
        return (1, 0)
    stamp = datetime.strptime(f"{match[1]} {match[2].title()} {match[3]}", "%d %b %y")
    return (0, -int(stamp.timestamp()))


def candidates_for(area: str, rows: list[dict], skip: set[str]) -> list[dict]:
    """Rows worth downloading for one area: listing text naming it first, then the case-type hints; HCD before AD."""
    named, hinted = [], []
    for row in rows:
        if row["pdf_url"] in skip or _SKIP.search(row["case_label"]):
            continue
        if is_excluded(f"{row['case_label']}\n{row['parties']}\n{row['short_description']}"):
            continue
        if area in areas_for(row["case_label"], row["parties"], row["short_description"]):
            named.append(row)
        elif row["case_label"].startswith(LABELS[area]):
            hinted.append(row)
    order = lambda r: (r["division"] != "HCD", uploaded_key(r))  # noqa: E731
    return sorted(named, key=order) + sorted(hinted, key=order)


def build_queue(rows: list[dict], skip: set[str], need: dict[str, int], used: dict[str, int]) -> list[dict]:
    """Interleave the areas, the one with the largest unmet share of its target first, one row each time."""
    pools = {a: candidates_for(a, rows, skip) for a, n in need.items() if n > 0
             and used.get(a, 0) < MAX_DOWNLOADS_FACTOR * TARGETS[a]}
    picked, taken = [], set(skip)
    while any(pools.values()):
        for area in sorted(pools, key=lambda a: -need[a] / TARGETS[a]):
            while pools[area] and pools[area][0]["pdf_url"] in taken:
                pools[area].pop(0)
            if pools[area]:
                row = pools[area].pop(0)
                taken.add(row["pdf_url"])
                picked.append({**row, "queued_for": area})
    return picked


def confirmed(processed: Path = PROCESSED) -> dict[str, set[str]]:
    """area -> sha256 of judgments whose full text confirms it."""
    found: dict[str, set[str]] = {a: set() for a in TARGETS}
    for path in processed.glob("*.json"):
        doc = json.loads(path.read_text(encoding="utf-8"))
        if doc.get("status") == "structured":
            for area in doc.get("areas", []):
                if area in found:
                    found[area].add(doc["sha256"])
    return found


def _state() -> dict:
    return json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {
        "baseline": {a: len(s) for a, s in confirmed().items()}, "used": {}, "run_downloads": {}}


def _save(state: dict) -> None:
    STATE.write_text(json.dumps(state, indent=1), encoding="utf-8")


def needs(state: dict) -> dict[str, int]:
    now = {a: len(s) for a, s in confirmed().items()}
    return {a: max(0, TARGETS[a] - (now[a] - state["baseline"].get(a, 0))) for a in TARGETS}


def backend(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["uv", "run", "python", "-m", *args], cwd=BACKEND, text=True, capture_output=True)


def structure() -> None:
    result = backend("app.precedents.structure", "--raw", str(crawl.ROOT), "--out", str(PROCESSED), "--skip-existing")
    if result.returncode:
        raise RuntimeError("structure failed: " + result.stderr[-300:])


def wait_for_window() -> None:
    while not in_night_window():
        now = datetime.now(DHAKA)
        start = now.replace(hour=NIGHT_START_HOUR, minute=0, second=0, microsecond=0)
        log.info("outside the night window; sleeping until %s Dhaka", start.isoformat(timespec="minutes"))
        time.sleep(max(30.0, min(1800.0, (start - now).total_seconds())))


def crawl_night(state: dict) -> str:
    rows = crawl._read_jsonl(crawl.MANIFEST)
    client = PoliteClient()
    try:
        while True:
            done = {d["pdf_url"] for d in crawl._read_jsonl(crawl.DOWNLOADS)}
            need = needs(state)
            queue = build_queue(rows, done, need, state["used"])
            if not queue:
                return "targets met or queues exhausted"
            QUEUE.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in queue), encoding="utf-8")
            before = {d["pdf_url"] for d in crawl._read_jsonl(crawl.DOWNLOADS)}
            try:
                crawl.download(client, CHUNK, QUEUE)
            finally:  # also after StopCrawl: what arrived is counted and structured
                queued = {r["pdf_url"]: r["queued_for"] for r in queue}
                for d in crawl._read_jsonl(crawl.DOWNLOADS):
                    if d["pdf_url"] not in before:
                        area = queued.get(d["pdf_url"], "unknown")
                        state["run_downloads"][d["sha256"]] = area
                        state["used"][area] = state["used"].get(area, 0) + 1
                _save(state)
                structure()
    except StopCrawl as stop:
        return str(stop)
    finally:
        log.info("requests made: %s", client.requests_made)


def finish(state: dict) -> None:
    """After the crawl (any time of day, no site requests): load as pending, embed, automated review, report."""
    for step in (["app.precedents.load", "--processed", str(PROCESSED)], ["app.precedents.embed"],
                 ["app.precedents.auto_review", "--reviewer",
                  "automated checks, approved by project owner (not lawyer-reviewed)"]):
        result = backend(*step)
        print(f"== {step[0]} exit {result.returncode}\n{result.stdout[-1500:]}{result.stderr[-500:] if result.returncode else ''}")
        if result.returncode:
            return
    report = backend("app.precedents.night_report", "--state", str(STATE), "--processed", str(PROCESSED))
    print(report.stdout or report.stderr)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["run", "queue"])
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    state = _state()
    if args.command == "queue":
        done = {d["pdf_url"] for d in crawl._read_jsonl(crawl.DOWNLOADS)}
        queue = build_queue(crawl._read_jsonl(crawl.MANIFEST), done, needs(state), state["used"])
        from collections import Counter
        print("needs", needs(state), "\nqueued", dict(Counter(r["queued_for"] for r in queue)),
              dict(Counter((r["queued_for"], r["division"]) for r in queue)))
        return 0
    size = backend("app.precedents.night_report", "--size")
    print(size.stdout.strip() or size.stderr[-300:])
    if size.returncode == 3:
        print("precedents DB is at the 300 MB stop line: not crawling")
        return 3
    wait_for_window()
    state["run_downloads"] = {}  # this night's downloads (the report is per night)
    print("crawl ended:", crawl_night(state))
    finish(state)
    return 0


if __name__ == "__main__":
    sys.exit(main())
