"""Precedent search in the case analysis (DOCS/precedents_step6_plan.md). SAMPLE_DATA_NOT_REAL_LAW.

The DB tests run only against a migrated local precedents TEST database:
    PRECEDENTS_TEST_LOADER_URL=postgresql://prec_loader:...@localhost:5433/precedents_test
    PRECEDENTS_TEST_READER_URL=postgresql://prec_reader:...@localhost:5433/precedents_test
Never point these at Neon: the tests write sample rows.
"""

import asyncio
import hashlib
import os
import uuid
from types import SimpleNamespace

import asyncpg
import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.case_analysis import service
from app.case_analysis.analyzer import FactInput
from app.client_summaries import service as summaries
from app.precedents.db import create_precedents_engine, precedents_factory
from app.precedents.search import (
    MODEL_MISMATCH_WARNING, NO_DATE, UNAVAILABLE_WARNING, Precedent, fuse, search_precedents, verify_precedents,
)

LOADER = os.environ.get("PRECEDENTS_TEST_LOADER_URL")
READER = os.environ.get("PRECEDENTS_TEST_READER_URL")
needs_db = pytest.mark.skipif(not (LOADER and READER), reason="precedents test DB not configured")
MODEL, VERSION = "intfloat/multilingual-e5-small", 1


def _axis(i: int) -> list[float]:
    return [1.0 if k == i else 0.0 for k in range(384)]


# --- no database -------------------------------------------------------------------------------

def test_engine_only_accepts_the_reader_role():
    with pytest.raises(ValueError):
        create_precedents_engine("postgresql+asyncpg://prec_loader:x@localhost/p")
    with pytest.raises(ValueError):
        create_precedents_engine("postgresql+asyncpg://app_user:x@localhost/p")
    assert create_precedents_engine("postgresql+asyncpg://prec_reader:x@localhost/p").url.username == "prec_reader"


def test_flag_off_or_no_url_means_no_precedents():
    off = SimpleNamespace(precedents_enabled=False, precedents_database_url="postgresql+asyncpg://prec_reader:x@h/p")
    no_url = SimpleNamespace(precedents_enabled=True, precedents_database_url=None)
    assert precedents_factory(off) == (None, None) and precedents_factory(no_url) == (None, None)


def test_fuse_groups_chunks_per_judgment():
    j1, j2, c1, c2, c3 = (uuid.uuid4() for _ in range(5))
    fused = fuse([(c1, j1, 0.9), (c2, j2, 0.7)], [(c3, j1), (c2, j2)])
    assert set(fused) == {j1, j2} and fused[j1]["similarity"] == 0.9
    assert fused[j2]["score"] > 1.5 / 32  # dense + sparse on the same chunk


class _Embedder:
    model_name, embedding_version = MODEL, VERSION

    def embed_query(self, query: str) -> list[float]:
        return _axis(0)


def test_precedents_never_fail_an_analysis():
    class Broken:
        def __call__(self):
            raise OSError("db down")

    facts = [FactInput(uuid.uuid4(), "SAMPLE_DATA_NOT_REAL_LAW fact", "event", "lawyer_entered", "confirmed")]
    thresholds = service.Thresholds(0.8, 0.0)
    assert asyncio.run(service._related_precedents(None, facts, _Embedder(), thresholds)) == ([], [])
    assert asyncio.run(service._related_precedents(Broken(), facts, _Embedder(), thresholds)) == ([], [UNAVAILABLE_WARNING])


def test_client_summary_input_never_carries_precedents():
    """The client summary is built from findings only; precedents live in a separate result key."""
    result = {"findings": [], "missing_information": [], "precedents": [{"quote": "SAMPLE held", "case_number": "X"}]}

    class Rows:
        def __init__(self, rows):
            self.rows = rows

        def mappings(self):
            return self

        def one(self):
            return self.rows[0]

        def first(self):
            return self.rows[0] if self.rows else None

    class Session:
        def __init__(self):
            self.calls = 0

        async def execute(self, *_args, **_kwargs):
            self.calls += 1
            return Rows([
                {"title": "SAMPLE", "court": None, "court_case_no": None, "case_type": None,
                 "organization_id": uuid.uuid4(), "status": "active"},
                {"id": uuid.uuid4(), "result": result}, None, None,
            ][self.calls - 1:self.calls] if self.calls <= 2 else [])

        async def scalar(self, *_args, **_kwargs):
            return None

    case_input, _ = asyncio.run(summaries.build_input(Session(), uuid.uuid4()))
    assert "precedents" not in case_input and "SAMPLE held" not in repr(case_input)


def test_analysis_output_returns_precedents_and_defaults_to_empty():
    row = {k: None for k in ("id", "case_id", "version", "supersedes_id", "trigger", "status", "fact_set_hash",
                             "fact_ids", "incident_date", "provider", "origin", "created_by", "created_at")}
    base = {"findings": [], "missing_information": [], "retrieved_sources": [], "abstain_reason": None,
            "precedent_note": "", "verification_summary": {}, "warnings": []}
    assert service.to_out({**row, "result": base})["precedents"] == []  # rows from before step 6
    assert service.to_out({**row, "result": {**base, "precedents": [{"x": 1}]}})["precedents"] == [{"x": 1}]


# --- local precedents test DB --------------------------------------------------------------------

async def _sample(loader: asyncpg.Connection, tag: str, approved: bool, quote: str, vector: list[float],
                  dated: bool = True) -> uuid.UUID:
    sha = hashlib.sha256(tag.encode()).hexdigest()
    judgment = await loader.fetchval(
        """INSERT INTO public.judgments (sha256, source_url, division, case_number, judgment_date, date_source, bench,
             parties_published, parties_display, areas, language, structuring, full_text, text_sha256)
           VALUES ($1, $2, 'AD', $3, $4, $5, ARRAY['A Sample'], 'A vs B', 'A v. B', ARRAY['land'], 'en', 'rule',
                   'SAMPLE_DATA_NOT_REAL_LAW', $1) RETURNING id""",
        sha, f"https://www.supremecourt.gov.bd/resources/documents/{tag}.pdf", f"SAMPLE {tag}",
        __import__("datetime").date(2020, 1, 1) if dated else None, "judgment" if dated else None)
    # An older superseded quote that must never be shown, then the live one.
    await loader.execute(
        """INSERT INTO public.segments (judgment_id, kind, method, start_offset, end_offset, text, display_text, superseded_at)
           VALUES ($1, 'held', 'rule', 0, 5, 'SAMPLE old.', 'SAMPLE old.', now())""", judgment)
    await loader.execute(
        """INSERT INTO public.segments (judgment_id, kind, method, start_offset, end_offset, text, display_text)
           VALUES ($1, 'held', 'rule', 10, 20, $2, $2)""", judgment, quote)
    await loader.execute(
        """INSERT INTO public.chunks (judgment_id, chunk_index, text, token_count, embedding, embedding_model, embedding_version)
           VALUES ($1, 0, $2, 5, $3::vector, $4, $5)""",
        judgment, f"SAMPLE_DATA_NOT_REAL_LAW zqx{tag}", "[" + ",".join(map(str, vector)) + "]", MODEL, VERSION)
    if approved:
        batch = await loader.fetchval(
            "INSERT INTO public.review_batches (action, judgment_count, sample_checked, note, reviewer) "
            "VALUES ('approve', 1, 1, 'SAMPLE_DATA_NOT_REAL_LAW search test', 'test') RETURNING id")
        await loader.execute(
            "UPDATE public.judgments SET review_status = 'approved', review_batch_id = $2 WHERE id = $1", judgment, batch)
    return judgment


async def _run_search_scenario() -> dict:
    tag = uuid.uuid4().hex[:12]
    axis = 100 + int(tag[:2], 16)  # an axis no other sample uses with high probability
    loader = await asyncpg.connect(LOADER)
    try:
        approved = await _sample(loader, f"ok{tag}", True, "SAMPLE held quote.", _axis(axis), dated=False)
        pending = await _sample(loader, f"pe{tag}", False, "SAMPLE pending quote.", _axis(axis))
    finally:
        await loader.close()
    engine = create_precedents_engine(READER.replace("postgresql://", "postgresql+asyncpg://"))
    try:
        async with async_sessionmaker(engine)() as session:
            found, warnings = await search_precedents(session, "unrelated words", _axis(axis), MODEL, VERSION, 0.99)
            mismatch = await search_precedents(session, "x", _axis(axis), "other-model", 1, 0.0)
            tampered = [Precedent(**{**p.__dict__, "quote": p.quote + " extra"}) for p in found]
            verified = await verify_precedents(session, found)
            rejected = await verify_precedents(session, tampered)
    finally:
        await engine.dispose()
    return {"approved": approved, "pending": pending, "found": found, "warnings": warnings, "mismatch": mismatch,
            "verified": verified, "rejected": rejected}


@needs_db
def test_reader_search_returns_only_approved_live_quotes():
    r = asyncio.run(_run_search_scenario())
    ids = [p.judgment_id for p in r["found"]]
    assert r["approved"] in ids and r["pending"] not in ids and len(ids) <= 3 and r["warnings"] == []
    hit = next(p for p in r["found"] if p.judgment_id == r["approved"])
    assert hit.quote == "SAMPLE held quote." and hit.judgment_date == NO_DATE
    assert "may be overruled" in hit.status_note
    assert [p.judgment_id for p in r["verified"]] == ids and all(p.verified for p in r["verified"])
    assert r["rejected"] == []
    assert r["mismatch"] == ([], [MODEL_MISMATCH_WARNING])
