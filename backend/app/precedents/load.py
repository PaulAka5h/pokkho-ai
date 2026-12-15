"""Load structured judgments into the precedents DB as PENDING (role prec_loader only).

    uv run python -m app.precedents.load --processed ../data-scrapper/data/processed/precedents

Only status=structured judgments (full-text filters already applied by app.precedents.structure:
five pilot areas, sexual-offence and child cases excluded, family parties as initials) are
inserted. Idempotent: a judgment already loaded (same sha256) is skipped. Chunks are stored
without embeddings; embedding is a separate step. Never deletes.

    uv run python -m app.precedents.load --processed ... --refresh

--refresh re-applies re-structured output to judgments that are already loaded and still PENDING
(approved ones are never changed): judgment fields are updated in place, segments / statute refs /
chunks are upserted, rows no longer produced are superseded (superseded_at), and a judgment that
is now out of scope is withdrawn with a note. Nothing is deleted.
"""

import argparse
import asyncio
import hashlib
import json
import os
import re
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


MAX_DB_BYTES = 300 * 1024 * 1024  # the owner's stop line for the precedents database


async def allowed_areas(conn: asyncpg.Connection) -> set[str]:
    """The areas the judgments.areas CHECK allows (a new area needs its migration first)."""
    definition = await conn.fetchval(
        "SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conrelid = 'public.judgments'::regclass "
        "AND contype = 'c' AND pg_get_constraintdef(oid) LIKE '%cardinality(areas)%'")
    return set(re.findall(r"'([a-z_0-9]+)'::text", definition or ""))


async def load(processed: Path, max_db_bytes: int = MAX_DB_BYTES) -> dict:
    counter = load_counter()
    conn = await asyncpg.connect(_dsn())
    stats: Counter[str] = Counter()
    try:
        allowed = await allowed_areas(conn)
        for index, path in enumerate(sorted(processed.glob("*.json"))):
            doc = json.loads(path.read_text(encoding="utf-8"))
            if doc.get("status") != "structured":
                stats[f"skipped_{doc.get('status')}"] += 1
                continue
            doc["areas"] = [a for a in doc["areas"] if a in allowed]
            if not doc["areas"]:  # e.g. narcotics_2018 only, before migration p0005 is applied
                stats["held_area_not_allowed_in_db"] += 1
                continue
            if index % 50 == 0 and await conn.fetchval(
                    "SELECT pg_database_size(current_database())") >= max_db_bytes:
                stats["stopped_db_size_limit"] = 1
                break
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
                await conn.execute("UPDATE public.judgments SET review_flags = $2 WHERE id = $1", judgment_id, _flags(doc))
                await _upsert_children(conn, judgment_id, doc, counter)
                stats["loaded"] += 1
        stats["db_bytes"] = await conn.fetchval("SELECT pg_database_size(current_database())")
    finally:
        await conn.close()
    return dict(stats)


def _flags(doc: dict) -> list[str]:
    return [doc["date_flag"]] if doc.get("date_flag") else []


async def _upsert_children(conn: asyncpg.Connection, judgment_id, doc: dict, counter) -> None:
    """Insert or update every child row the document produces; supersede the ones it no longer does."""
    quotes = {(q["start"], q["kind"]): q for q in doc["display_quotes"]}
    for seg in doc["segments"]:
        quote = quotes.get((seg["start"], seg["kind"]))
        await conn.execute(
            """INSERT INTO public.segments (judgment_id, kind, method, start_offset, end_offset, text, display_text, redacted)
               VALUES ($1,$2,$3,$4,$5,$6,$7,$8)
               ON CONFLICT (judgment_id, kind, start_offset) DO UPDATE SET method = EXCLUDED.method,
                 end_offset = EXCLUDED.end_offset, text = EXCLUDED.text, display_text = EXCLUDED.display_text,
                 redacted = EXCLUDED.redacted, superseded_at = NULL""",
            judgment_id, seg["kind"], seg["method"], seg["start"], seg["end"], seg["text"],
            quote["display"] if quote else None, bool(quote and quote["redacted"]),
        )
    await conn.execute(
        """UPDATE public.segments SET superseded_at = now() WHERE judgment_id = $1 AND superseded_at IS NULL
           AND (kind, start_offset) NOT IN (SELECT * FROM unnest($2::text[], $3::int[]))""",
        judgment_id, [x["kind"] for x in doc["segments"]], [x["start"] for x in doc["segments"]],
    )
    for ref in doc["statutes"]:
        await conn.execute(
            """INSERT INTO public.statute_refs (judgment_id, act, act_year, section, mention_count, unit)
               VALUES ($1,$2,$3,$4,$5,$6) ON CONFLICT (judgment_id, act, section) DO UPDATE SET
                 mention_count = EXCLUDED.mention_count, unit = EXCLUDED.unit, superseded_at = NULL""",
            judgment_id, ref["act"], ref["year"], ref["section"], ref["count"], ref["unit"],
        )
    await conn.execute(
        """UPDATE public.statute_refs SET superseded_at = now() WHERE judgment_id = $1 AND superseded_at IS NULL
           AND (act, section) NOT IN (SELECT * FROM unnest($2::text[], $3::text[]))""",
        judgment_id, [r["act"] for r in doc["statutes"]], [r["section"] for r in doc["statutes"]],
    )
    head = f"{doc['case_number']} ({doc['division_name']})\n"
    chunks = chunk_section(head, doc["text"], counter)
    for chunk in chunks:
        # A changed text drops its embedding (it no longer matches); an unchanged one keeps it.
        await conn.execute(
            """INSERT INTO public.chunks (judgment_id, chunk_index, text, token_count) VALUES ($1,$2,$3,$4)
               ON CONFLICT (judgment_id, chunk_index) DO UPDATE SET text = EXCLUDED.text,
                 token_count = EXCLUDED.token_count, superseded_at = NULL,
                 embedding = CASE WHEN chunks.text = EXCLUDED.text THEN chunks.embedding END,
                 embedding_model = CASE WHEN chunks.text = EXCLUDED.text THEN chunks.embedding_model END,
                 embedding_version = CASE WHEN chunks.text = EXCLUDED.text THEN chunks.embedding_version END""",
            judgment_id, chunk.index, chunk.text, chunk.token_count,
        )
    await conn.execute(
        "UPDATE public.chunks SET superseded_at = now() WHERE judgment_id = $1 AND chunk_index >= $2 AND superseded_at IS NULL",
        judgment_id, len(chunks),
    )


async def _withdraw(conn: asyncpg.Connection, withdrawals: list[tuple], reviewer: str | None) -> None:
    """A withdrawal is a review action, so it is recorded in an (append-only) review batch."""
    if not reviewer:
        raise SystemExit("withdrawals need --reviewer")
    async with conn.transaction():
        batch_id = await conn.fetchval(
            """INSERT INTO public.review_batches (action, judgment_count, sample_checked, note, reviewer)
               VALUES ('withdraw', $1, $1, $2, $3) RETURNING id""",
            len(withdrawals), "Re-check after structuring fixes: judgment now outside the five pilot areas.", reviewer,
        )
        for judgment_id, doc in withdrawals:
            await conn.execute(
                """UPDATE public.judgments SET review_status = 'withdrawn', review_batch_id = $3, status_note = $2,
                     updated_at = now() WHERE id = $1 AND review_status = 'pending'""",
                judgment_id, f"Withdrawn {date.today().isoformat()}: {doc.get('status')} after re-check "
                f"({doc.get('reason') or 'outside the five pilot areas'}). Not shown anywhere.", batch_id,
            )


async def refresh(processed: Path, reviewer: str | None = None) -> dict:
    counter = load_counter()
    withdrawals: list[tuple] = []
    conn = await asyncpg.connect(_dsn())
    stats: Counter[str] = Counter()
    try:
        for path in sorted(processed.glob("*.json")):
            doc = json.loads(path.read_text(encoding="utf-8"))
            row = await conn.fetchrow("SELECT id, review_status FROM public.judgments WHERE sha256 = $1", doc["sha256"])
            if row is None:
                stats[f"not_loaded_{doc.get('status')}"] += 1
                continue
            if row["review_status"] != "pending":
                stats[f"kept_{row['review_status']}"] += 1  # never change a reviewed judgment
                continue
            async with conn.transaction():
                if doc.get("status") != "structured":
                    withdrawals.append((row["id"], doc))
                    continue
                await conn.execute(
                    """UPDATE public.judgments SET case_number = $2, judgment_date = $3::date, date_source = $4, bench = $5,
                         parties_display = $6, is_family = $7, areas = $8, citations = $9, needs_llm = $10,
                         review_flags = $11, updated_at = now() WHERE id = $1""",
                    row["id"], doc["case_number"][:300],
                    date.fromisoformat(doc["judgment_date"]) if doc["judgment_date"] else None, doc["date_source"],
                    doc["bench"], doc["parties_display"], "family" in doc["areas"], doc["areas"], doc["citations"],
                    doc["needs_llm"], _flags(doc),
                )
                await _upsert_children(conn, row["id"], doc, counter)
                stats["refreshed"] += 1
        if withdrawals:
            await _withdraw(conn, withdrawals, reviewer)
            stats["withdrawn"] = len(withdrawals)
        stats["db_bytes"] = await conn.fetchval("SELECT pg_database_size(current_database())")
    finally:
        await conn.close()
    return dict(stats)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--processed", type=Path, required=True)
    parser.add_argument("--refresh", action="store_true", help="re-apply re-structured output to pending judgments")
    parser.add_argument("--reviewer", help="who authorised withdrawals made by --refresh (recorded in review_batches)")
    args = parser.parse_args(argv)
    result = refresh(args.processed, args.reviewer) if args.refresh else load(args.processed)
    print(json.dumps(asyncio.run(result), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
