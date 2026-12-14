"""Precedent search for the lawyer's case analysis (role prec_reader; DOCS/precedents_step6_plan.md).

Hybrid search over precedent chunks (pgvector cosine + 'simple' full text, weighted RRF as in
legal search), grouped per judgment. Row level security limits the reader to approved
judgments and live rows. Each judgment returned carries one short held/ratio quote (already
redacted at load) that is re-verified before display, plus the "not verified (may be
overruled)" status note. Query and judgment text are never logged.
"""

import logging
from dataclasses import asdict, dataclass
from datetime import date
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.rag.embed.worker import vector_literal

logger = logging.getLogger(__name__)

RRF_K = 30
DENSE_WEIGHT = 1.5
CANDIDATES = 50
MAX_PRECEDENTS = 3
NO_DATE = "Date not stated in judgment"
MODEL_MISMATCH_WARNING = "precedents_model_mismatch: precedent chunks are embedded with another model; none shown"
UNAVAILABLE_WARNING = "precedents_unavailable: the precedents database could not be searched; none shown"

_MODELS = text("SELECT DISTINCT embedding_model, embedding_version FROM public.chunks WHERE embedding IS NOT NULL")
_DENSE = text(
    """SELECT id, judgment_id, 1 - (embedding <=> CAST(:v AS vector)) AS similarity FROM public.chunks
       WHERE embedding IS NOT NULL AND embedding_model = :m AND embedding_version = :ver
       ORDER BY embedding <=> CAST(:v AS vector) LIMIT :k"""
)
_SPARSE = text(
    """WITH q AS (SELECT CAST(replace(CAST(plainto_tsquery('simple', :q) AS text), '&', '|') AS tsquery) AS query)
       SELECT c.id, c.judgment_id FROM public.chunks c, q
       WHERE CAST(q.query AS text) <> '' AND c.tsv @@ q.query
       ORDER BY ts_rank_cd(c.tsv, q.query, 32) DESC LIMIT :k"""
)
_JUDGMENTS = text(
    """SELECT j.id, j.case_number, j.division, j.judgment_date, j.bench, j.parties_display, j.areas, j.source_url,
              j.status_note, s.id AS segment_id, s.kind, s.display_text
       FROM public.judgments j
       JOIN LATERAL (SELECT id, kind, display_text FROM public.segments
                     WHERE judgment_id = j.id AND citable AND display_text IS NOT NULL AND superseded_at IS NULL
                     ORDER BY (kind = 'ratio'), start_offset LIMIT 1) s ON true
       WHERE j.id = ANY(CAST(:ids AS uuid[]))"""
)
_RECHECK = text(
    """SELECT s.id, s.display_text, j.status_note FROM public.segments s JOIN public.judgments j ON j.id = s.judgment_id
       WHERE s.id = ANY(CAST(:ids AS uuid[])) AND s.superseded_at IS NULL AND j.review_status = 'approved'"""
)


@dataclass(frozen=True)
class Precedent:
    judgment_id: UUID
    case_number: str
    division: str
    judgment_date: str  # ISO date, or NO_DATE: never guessed
    bench: list[str]
    parties: str
    areas: list[str]
    segment_id: UUID
    quote_kind: str
    quote: str
    source_url: str
    status_note: str
    score: float
    similarity: float
    verified: bool = False
    statement_type: str = "retrieved_source"

    def to_dict(self) -> dict:
        return {**asdict(self), "judgment_id": str(self.judgment_id), "segment_id": str(self.segment_id)}


def fuse(dense: list[tuple[UUID, UUID, float]], sparse: list[tuple[UUID, UUID]]) -> dict[UUID, dict]:
    """Weighted RRF over chunk ranks, grouped per judgment: best fused score and best similarity."""
    scores: dict[UUID, float] = {}
    owner: dict[UUID, UUID] = {}
    similarity: dict[UUID, float] = {}
    for rank, (chunk, judgment, sim) in enumerate(dense, 1):
        scores[chunk] = scores.get(chunk, 0) + DENSE_WEIGHT / (RRF_K + rank)
        owner[chunk], similarity[chunk] = judgment, sim
    for rank, (chunk, judgment) in enumerate(sparse, 1):
        scores[chunk] = scores.get(chunk, 0) + 1.0 / (RRF_K + rank)
        owner[chunk] = judgment
    per_judgment: dict[UUID, dict] = {}
    for chunk, score in scores.items():
        entry = per_judgment.setdefault(owner[chunk], {"score": 0.0, "similarity": 0.0})
        entry["score"] = max(entry["score"], score)
        entry["similarity"] = max(entry["similarity"], similarity.get(chunk, 0.0))
    return per_judgment


async def search_precedents(session: AsyncSession, query: str, vector: list[float], model: str, version: int,
                            min_similarity: float, limit: int = MAX_PRECEDENTS) -> tuple[list[Precedent], list[str]]:
    models = {(r[0], r[1]) for r in (await session.execute(_MODELS)).all()}
    if models and models != {(model, version)}:
        return [], [MODEL_MISMATCH_WARNING]
    dense = [(r.id, r.judgment_id, float(r.similarity)) for r in (await session.execute(
        _DENSE, {"v": vector_literal(vector), "m": model, "ver": version, "k": CANDIDATES})).all()]
    sparse = [(r.id, r.judgment_id) for r in (await session.execute(_SPARSE, {"q": query, "k": CANDIDATES})).all()]
    # Relevance needs semantic support: a keyword-only match never brings a judgment in.
    ranked = sorted(((j, e) for j, e in fuse(dense, sparse).items() if e["similarity"] >= min_similarity),
                    key=lambda item: item[1]["score"], reverse=True)[:limit]
    if not ranked:
        return [], []
    rows = {r.id: r for r in (await session.execute(_JUDGMENTS, {"ids": [j for j, _ in ranked]})).all()}
    found = []
    for judgment_id, entry in ranked:
        row = rows.get(judgment_id)
        if row is None:
            continue  # no citable quote: never shown without one
        found.append(Precedent(
            judgment_id=row.id, case_number=row.case_number, division=row.division,
            judgment_date=row.judgment_date.isoformat() if isinstance(row.judgment_date, date) else NO_DATE,
            bench=list(row.bench), parties=row.parties_display, areas=list(row.areas), segment_id=row.segment_id,
            quote_kind=row.kind, quote=row.display_text, source_url=row.source_url, status_note=row.status_note,
            score=round(entry["score"], 5), similarity=round(entry["similarity"], 4),
        ))
    return found, []


async def verify_precedents(session: AsyncSession, found: list[Precedent]) -> list[Precedent]:
    """Keep a precedent only if its quote is still, exactly, a live approved segment's display text."""
    if not found:
        return []
    current = {r.id: r for r in (await session.execute(_RECHECK, {"ids": [p.segment_id for p in found]})).all()}
    verified = []
    for p in found:
        row = current.get(p.segment_id)
        if row is not None and row.display_text == p.quote and row.status_note:
            verified.append(Precedent(**{**asdict(p), "status_note": row.status_note, "verified": True}))
    return verified
