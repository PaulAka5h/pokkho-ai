"""Export the pending precedents as a CSV review list for the domain expert (role prec_loader only).

    uv run python -m app.precedents.review_export --out ../data-scrapper/data/processed/precedents_review/pending.csv

One row per pending judgment: id, case number, division, date ("Date not stated in judgment" when the
judgment has none; never guessed), date source, review flags, areas, held summary (the short
display quotes of live held/ratio segments, already redacted) and the court PDF link. The full
text is not exported.
"""

import argparse
import asyncio
import csv
import sys
from pathlib import Path

import asyncpg

from app.precedents.load import _dsn

NO_DATE = "Date not stated in judgment"
HELD_CHARS = 900
COLUMNS = ["id", "case_number", "division", "judgment_date", "date_source", "review_flags", "areas",
           "needs_llm", "held_summary", "source_url", "decision (approve/reject)", "reviewer note"]


async def export(out: Path) -> int:
    conn = await asyncpg.connect(_dsn())
    try:
        rows = await conn.fetch(
            """SELECT j.id, j.case_number, j.division, j.judgment_date, j.date_source, j.review_flags, j.areas,
                      j.needs_llm, j.source_url,
                      (SELECT string_agg(s.display_text, ' … ' ORDER BY (s.kind = 'ratio'), s.start_offset)
                         FROM public.segments s WHERE s.judgment_id = j.id AND s.superseded_at IS NULL
                          AND s.display_text IS NOT NULL) AS held
               FROM public.judgments j WHERE j.review_status = 'pending'
               ORDER BY j.areas[1], j.division, j.judgment_date NULLS LAST"""
        )
    finally:
        await conn.close()
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8-sig", newline="") as handle:  # BOM: Excel opens Bangla correctly
        writer = csv.writer(handle)
        writer.writerow(COLUMNS)
        for r in rows:
            held = (r["held"] or "").replace("\n", " ")
            writer.writerow([
                r["id"], r["case_number"], r["division"],
                r["judgment_date"].isoformat() if r["judgment_date"] else NO_DATE, r["date_source"] or "",
                "; ".join(r["review_flags"]), ", ".join(r["areas"]), "yes" if r["needs_llm"] else "",
                held[:HELD_CHARS] + (" …" if len(held) > HELD_CHARS else ""), r["source_url"], "", "",
            ])
    return len(rows)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    print(f"{asyncio.run(export(args.out))} pending judgments -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
