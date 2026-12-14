"""Embed precedent chunks with the app's e5-small ONNX model (role prec_loader only).

    uv run python -m app.precedents.embed

Embeds live (not superseded) chunks of pending and approved judgments that have no embedding yet,
with the same model, "passage: " prefix and version as the app's legal chunks. The model name and
version are stored on every chunk. Never logs chunk text.
"""

import asyncio
import json
import sys

import asyncpg

from app.precedents.load import _dsn
from app.rag.search.e5_small_onnx import PASSAGE_PREFIX, E5SmallOnnx

BATCH = 32


def _vector(values) -> str:
    return "[" + ",".join(f"{v:.7f}" for v in values) + "]"


async def embed() -> dict:
    model = E5SmallOnnx()
    conn = await asyncpg.connect(_dsn())
    try:
        before = await conn.fetchval("SELECT pg_database_size(current_database())")
        rows = await conn.fetch(
            """SELECT c.id, c.text FROM public.chunks c JOIN public.judgments j ON j.id = c.judgment_id
               WHERE c.superseded_at IS NULL AND c.embedding IS NULL AND j.review_status IN ('pending', 'approved')
               ORDER BY c.judgment_id, c.chunk_index"""
        )
        for start in range(0, len(rows), BATCH):
            batch = rows[start: start + BATCH]
            vectors = model.encode([r["text"] for r in batch], PASSAGE_PREFIX)
            async with conn.transaction():
                for row, vector in zip(batch, vectors, strict=True):
                    await conn.execute(
                        """UPDATE public.chunks SET embedding = $2::vector, embedding_model = $3, embedding_version = $4
                           WHERE id = $1 AND embedding IS NULL""",
                        row["id"], _vector(vector), model.model_name, model.embedding_version,
                    )
        after = await conn.fetchval("SELECT pg_database_size(current_database())")
        return {"embedded": len(rows), "dimensions": int(vectors.shape[1]) if rows else None,
                "db_bytes_before": before, "db_bytes_after": after}
    finally:
        await conn.close()


def main() -> int:
    print(json.dumps(asyncio.run(embed()), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
