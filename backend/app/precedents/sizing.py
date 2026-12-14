"""Measure what N structured judgments cost in Postgres, then project to the pilot target.

    SIZING_DATABASE_URL=postgresql://... uv run python -m app.precedents.sizing \
        --processed ../data-scrapper/data/processed/precedents --target 400

Chunks each judgment the way statutes are chunked (e5 tokenizer, <=512 tokens, 15% overlap),
loads the chunks with RANDOM unit vectors (size is what matters, not meaning) into a
throwaway schema, builds the same indexes the precedents DB will have (HNSW cosine on
vector(384), GIN on a 'simple' tsvector), measures pg_total_relation_size, and drops the
schema. Run it against a local or scratch database, never production.
"""

import argparse
import asyncio
import json
import os
import random
import sys
from pathlib import Path

import asyncpg

from app.rag.ingest.chunking import chunk_section, load_counter

SCHEMA = "precedents_sizing_tmp"
DIM = 384
FREE_PLAN_BYTES = 1024**3  # Neon free plan: 1 GB per project (checked 2026-12-14)
STOP_AT_BYTES = 500 * 1024**2


def _vector() -> str:
    values = [random.gauss(0, 1) for _ in range(DIM)]
    norm = sum(v * v for v in values) ** 0.5
    return "[" + ",".join(f"{v / norm:.6f}" for v in values) + "]"


def load_chunks(processed: Path) -> tuple[list[dict], list[tuple[str, str, str]]]:
    counter = load_counter()
    judgments, chunks = [], []
    for path in sorted(processed.glob("*.json")):
        if path.name == "summary.json":
            continue
        doc = json.loads(path.read_text(encoding="utf-8"))
        if doc.get("status") != "structured":
            continue
        judgments.append(doc)
        head = f"{doc['case_number']} ({doc['division_name']})\n"
        for chunk in chunk_section(head, doc["text"], counter):
            chunks.append((doc["sha256"], "body", chunk.text))
    return judgments, chunks


async def measure(dsn: str, judgments: list[dict], chunks: list[tuple[str, str, str]]) -> dict[str, int]:
    conn = await asyncpg.connect(dsn)
    try:
        await conn.execute(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE; CREATE SCHEMA {SCHEMA}")
        await conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
        await conn.execute(
            f"""
            CREATE TABLE {SCHEMA}.judgments (sha256 text PRIMARY KEY, meta jsonb NOT NULL, text text NOT NULL);
            CREATE TABLE {SCHEMA}.chunks (
              id bigserial PRIMARY KEY, sha256 text NOT NULL, kind text NOT NULL, text text NOT NULL,
              tsv tsvector GENERATED ALWAYS AS (to_tsvector('simple', text)) STORED,
              embedding vector({DIM}) NOT NULL);
            """
        )
        await conn.executemany(
            f"INSERT INTO {SCHEMA}.judgments VALUES ($1, $2::jsonb, $3)",
            [(j["sha256"], json.dumps({k: v for k, v in j.items() if k != "text"}, ensure_ascii=False), j["text"]) for j in judgments],
        )
        await conn.executemany(
            f"INSERT INTO {SCHEMA}.chunks (sha256, kind, text, embedding) VALUES ($1, $2, $3, $4::vector)",
            [(sha, kind, text, _vector()) for sha, kind, text in chunks],
        )
        await conn.execute(
            f"""
            CREATE INDEX ON {SCHEMA}.chunks USING hnsw (embedding vector_cosine_ops);
            CREATE INDEX ON {SCHEMA}.chunks USING gin (tsv);
            CREATE INDEX ON {SCHEMA}.chunks (sha256);
            ANALYZE {SCHEMA}.judgments; ANALYZE {SCHEMA}.chunks;
            """
        )
        sizes = {}
        for table in ("judgments", "chunks"):
            sizes[table] = await conn.fetchval(f"SELECT pg_total_relation_size('{SCHEMA}.{table}')")
        return sizes
    finally:
        await conn.execute(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE")
        await conn.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--processed", type=Path, required=True)
    parser.add_argument("--target", type=int, default=400)
    args = parser.parse_args(argv)
    dsn = os.environ.get("SIZING_DATABASE_URL")
    if not dsn:
        print("SIZING_DATABASE_URL is not set", file=sys.stderr)
        return 2
    judgments, chunks = load_chunks(args.processed)
    if not judgments:
        print("no structured judgments found", file=sys.stderr)
        return 2
    sizes = asyncio.run(measure(dsn, judgments, chunks))
    total = sum(sizes.values())
    factor = args.target / len(judgments)
    projected = int(total * factor)
    report = {
        "judgments_measured": len(judgments),
        "chunks": len(chunks),
        "chunks_per_judgment": round(len(chunks) / len(judgments), 1),
        "text_chars_per_judgment": int(sum(j["text_chars"] for j in judgments) / len(judgments)),
        "bytes_measured": sizes,
        "bytes_measured_total": total,
        "target_judgments": args.target,
        "projected_bytes": projected,
        "projected_mb": round(projected / 1024**2, 1),
        "free_plan_share": round(projected / FREE_PLAN_BYTES, 3),
        "over_stop_line": projected > STOP_AT_BYTES,
    }
    print(json.dumps(report, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
