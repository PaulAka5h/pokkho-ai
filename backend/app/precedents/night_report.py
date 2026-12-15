"""Per-night report of the precedents crawl (role prec_loader only; counts only, never judgment text).

    uv run python -m app.precedents.night_report --size                     # database size, exit 3 at the stop line
    uv run python -m app.precedents.night_report --state ../data-scrapper/data/raw/precedents/night_state.json \
        --processed ../data-scrapper/data/processed/precedents

Per area: downloaded / loaded / dropped (out of scope) / excluded / approved / pending (with the auto: reasons),
the judgments whose date is flagged, the database size, and how many approved judgments the cheating/breach of
trust area has (the owner re-enables it in PRECEDENTS_AREAS at 5).
"""

import argparse
import asyncio
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import asyncpg

from app.precedents.load import MAX_DB_BYTES, _dsn

ON_POINT_TO_REENABLE = 5


def tally(state: dict, docs: dict[str, dict], db_rows: dict[str, dict]) -> dict:
    """Pure: the per-area table from the night's state (sha -> queued area), the structured docs and the DB rows."""
    table: dict[str, Counter] = defaultdict(Counter)
    reasons: dict[str, Counter] = defaultdict(Counter)
    for sha, queued in state["run_downloads"].items():
        doc = docs.get(sha, {})
        areas = doc.get("areas") or [queued]
        for area in areas if doc.get("status") == "structured" else [queued]:
            row = table[area]
            row["downloaded"] += 1
            status = doc.get("status")
            if status == "out_of_scope":
                row["dropped"] += 1
            elif status == "excluded":
                row["excluded"] += 1
            elif status == "structured":
                stored = db_rows.get(sha)
                if stored is None:
                    row["not_loaded"] += 1
                else:
                    row["loaded"] += 1
                    row["approved" if stored["review_status"] == "approved" else "pending"] += 1
                    if stored["review_status"] != "approved":
                        for flag in stored["review_flags"] or ["no_flag"]:
                            reasons[area][flag] += 1
    return {"areas": {a: dict(c) for a, c in sorted(table.items())},
            "pending_reasons": {a: dict(c) for a, c in sorted(reasons.items())}}


async def size() -> int:
    conn = await asyncpg.connect(_dsn())
    try:
        return await conn.fetchval("SELECT pg_database_size(current_database())")
    finally:
        await conn.close()


async def report(state_path: Path, processed: Path) -> dict:
    state = json.loads(state_path.read_text(encoding="utf-8"))
    docs = {}
    for sha in state["run_downloads"]:
        path = processed / f"{sha}.json"
        if path.exists():
            docs[sha] = json.loads(path.read_text(encoding="utf-8"))
    conn = await asyncpg.connect(_dsn())
    try:
        rows = await conn.fetch(
            "SELECT sha256, review_status, review_flags, judgment_date, date_source FROM public.judgments "
            "WHERE sha256 = ANY($1::text[])", list(state["run_downloads"]))
        db_rows = {r["sha256"]: dict(r) for r in rows}
        flagged_dates = [r["sha256"][:12] for r in rows if r["judgment_date"] is None or r["date_source"] == "hearing"
                         or any("date" in f for f in (r["review_flags"] or []))]
        by_area = await conn.fetch(
            "SELECT a AS area, review_status, count(*) AS n FROM public.judgments, unnest(areas) a "
            "WHERE review_status IN ('approved','pending') GROUP BY 1, 2 ORDER BY 1, 2")
        db_bytes = await conn.fetchval("SELECT pg_database_size(current_database())")
    finally:
        await conn.close()
    result = tally(state, docs, db_rows)
    totals: dict[str, dict] = defaultdict(dict)
    for r in by_area:
        totals[r["area"]][r["review_status"]] = r["n"]
    approved_cheating = totals.get("cheating_breach_of_trust", {}).get("approved", 0)
    return {**result, "flagged_dates_sha_prefix": flagged_dates, "database_totals_by_area": dict(totals),
            "db_mb": round(db_bytes / 1048576, 1), "db_limit_mb": MAX_DB_BYTES // 1048576,
            "cheating_approved_on_point": approved_cheating,
            "cheating_can_be_re_enabled": approved_cheating >= ON_POINT_TO_REENABLE}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--size", action="store_true")
    parser.add_argument("--state", type=Path)
    parser.add_argument("--processed", type=Path)
    args = parser.parse_args(argv)
    if args.size:
        used = asyncio.run(size())
        print(json.dumps({"db_mb": round(used / 1048576, 1), "limit_mb": MAX_DB_BYTES // 1048576}))
        return 3 if used >= MAX_DB_BYTES else 0
    if not (args.state and args.processed):
        parser.error("--state and --processed are required")
    print(json.dumps(asyncio.run(report(args.state, args.processed)), indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
