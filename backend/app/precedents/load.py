"""Load structured judgments into the precedents DB as PENDING (role prec_loader only).

    uv run python -m app.precedents.load --processed ../data-scrapper/data/processed/precedents

Only status=structured judgments (full-text filters already applied by app.precedents.structure:
five pilot areas, sexual-offence and child cases excluded, family parties as initials) are
inserted. Idempotent: a judgment already loaded (same sha256) is skipped. Chunks are stored
without embeddings; embedding is a separate step. Never deletes.
"""

import argparse
import asyncio
import hashlib
import json
import os
import sys
from collections import Counter
from datetime import date
from pathlib import Path

import asyncpg
from dotenv import load_dotenv

from app.database import asyncpg_url
from app.rag.ingest.chunking import chunk_section, load_counter

VARIABLE = "PRECEDENTS_LOADER_DATABASE_URL"


def _dsn() -> str:
    load_dotenv(Path(__file__).resolve().parents[2] / ".env")
    url = os.getenv(VARIABLE)
    if not url:
        raise SystemExit(f"{VARIABLE} is not set")
    parsed = asyncpg_url(url)
    if parsed.username != "prec_loader":
        raise SystemExit(f"{VARIABLE} must connect as prec_loader")
    return parsed.set(drivername="postgresql").render_as_string(hide_password=False)


async def load(processed: Path) -> dict:
    counter = load_counter()
    conn = await asyncpg.connect(_dsn())
    stats: Counter[str] = Counter()
    try:
        for path in sorted(processed.glob("*.json")):
            doc = json.loads(path.read_text(encoding="utf-8"))
            if doc.get("status") != "structured":
                stats[f"skipped_{doc.get('status')}"] += 1
                continue
            async with conn.transaction():
                judgment_id = await conn.fetchval(
                    """
                    INSERT INTO public.judgments (sha256, source_url, division, case_number, judgment_date, date_source,
                      bench, parties_published, parties_display, is_family, areas, language, citations, structuring,
                      needs_llm, full_text, text_sha256)
                    VALUES ($1,$2,$3,$4,$5::date,$6,$7,$8,$9,$10,$11,$12,$13,'rule',$14,$15,$16)
                    ON CONFLICT (sha256) DO NOTHING RETURNING id
                    """,
                    doc["sha256"], doc["source_url"], doc["division"], doc["case_number"][:300],
                    date.fromisoformat(doc["judgment_date"]) if doc["judgment_date"] else None, doc["date_source"], doc["bench"], doc["parties_published"],
                    doc["parties_display"], "family" in doc["areas"], doc["areas"], doc["language"],
                    doc["citations"], doc["needs_llm"], doc["text"], hashlib.sha256(doc["text"].encode()).hexdigest(),
                )
                if judgment_id is None:
                    stats["already_loaded"] += 1
                    continue
                quotes = {(q["start"], q["kind"]): q for q in doc["display_quotes"]}
                for seg in doc["segments"]:
                    quote = quotes.get((seg["start"], seg["kind"]))
                    await conn.execute(
                        """INSERT INTO public.segments (judgment_id, kind, method, start_offset, end_offset, text,
                             display_text, redacted) VALUES ($1,$2,$3,$4,$5,$6,$7,$8)
                           ON CONFLICT (judgment_id, kind, start_offset) DO NOTHING""",
                        judgment_id, seg["kind"], seg["method"], seg["start"], seg["end"], seg["text"],
                        quote["display"] if quote else None, bool(quote and quote["redacted"]),
                    )
                for ref in doc["statutes"]:
                    await conn.execute(
                        "INSERT INTO public.statute_refs VALUES ($1,$2,$3,$4,$5) ON CONFLICT DO NOTHING",
                        judgment_id, ref["act"], ref["year"], ref["section"], ref["count"],
                    )
                head = f"{doc['case_number']} ({doc['division_name']})\n"
                for chunk in chunk_section(head, doc["text"], counter):
                    await conn.execute(
                        "INSERT INTO public.chunks (judgment_id, chunk_index, text, token_count) VALUES ($1,$2,$3,$4)",
                        judgment_id, chunk.index, chunk.text, chunk.token_count,
                    )
                stats["loaded"] += 1
        stats["db_bytes"] = await conn.fetchval("SELECT pg_database_size(current_database())")
    finally:
        await conn.close()
    return dict(stats)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--processed", type=Path, required=True)
    args = parser.parse_args(argv)
    print(json.dumps(asyncio.run(load(args.processed)), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
