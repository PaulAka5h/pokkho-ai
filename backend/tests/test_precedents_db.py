"""Precedents database isolation (separate DB; migration p0001_precedents_base).

Runs only when a migrated precedents TEST database is configured:
    PRECEDENTS_TEST_LOADER_URL=postgresql://prec_loader:...@localhost:5433/precedents_test
    PRECEDENTS_TEST_READER_URL=postgresql://prec_reader:...@localhost:5433/precedents_test
Never point these at the real Neon project: the test writes SAMPLE_DATA_NOT_REAL_LAW rows.
"""

import asyncio
import hashlib
import os
import uuid

import asyncpg
import pytest

LOADER = os.environ.get("PRECEDENTS_TEST_LOADER_URL")
READER = os.environ.get("PRECEDENTS_TEST_READER_URL")
pytestmark = pytest.mark.skipif(not (LOADER and READER), reason="precedents test DB not configured")


def _sha(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


async def _insert_judgment(conn: asyncpg.Connection, tag: str) -> uuid.UUID:
    return await conn.fetchval(
        """
        INSERT INTO public.judgments (sha256, source_url, division, case_number, parties_published, parties_display,
                                      areas, language, structuring, full_text, text_sha256)
        VALUES ($1, $2, 'AD', 'CIVIL APPEAL No. 1 of 2020 (SAMPLE_DATA_NOT_REAL_LAW)', 'A vs B', 'A v. B',
                ARRAY['land'], 'en', 'rule', 'SAMPLE_DATA_NOT_REAL_LAW full text', $1)
        RETURNING id
        """,
        _sha(tag),
        f"https://www.supremecourt.gov.bd/resources/documents/{tag}.pdf",
    )


async def _scenario() -> dict:
    tag = uuid.uuid4().hex
    loader = await asyncpg.connect(LOADER)
    reader = await asyncpg.connect(READER)
    try:
        pending = await _insert_judgment(loader, f"pending-{tag}")
        approved = await _insert_judgment(loader, f"approved-{tag}")
        for judgment in (pending, approved):
            await loader.execute(
                "INSERT INTO public.segments (judgment_id, kind, method, start_offset, end_offset, text, display_text) "
                "VALUES ($1, 'held', 'rule', 0, 10, 'SAMPLE held', 'SAMPLE held')",
                judgment,
            )
        batch = await loader.fetchval(
            "INSERT INTO public.review_batches (action, judgment_count, sample_checked, note, reviewer) "
            "VALUES ('approve', 1, 1, 'SAMPLE_DATA_NOT_REAL_LAW spot check', 'test') RETURNING id"
        )
        await loader.execute(
            "UPDATE public.judgments SET review_status = 'approved', review_batch_id = $2 WHERE id = $1", approved, batch
        )
        result = {
            "reader_judgments": set(await reader.fetch("SELECT id FROM public.judgments WHERE id = ANY($1)", [pending, approved])),
            "reader_segments": await reader.fetchval(
                "SELECT count(*) FROM public.segments WHERE judgment_id = ANY($1)", [pending, approved]
            ),
            "approved": approved,
        }
        for label, conn, sql, args in [
            ("reader_full_text", reader, "SELECT full_text FROM public.judgments WHERE id = $1", (approved,)),
            ("reader_insert", reader, "INSERT INTO public.review_batches (action, judgment_count, sample_checked, note, reviewer) "
             "VALUES ('approve', 0, 0, 'xxxxxxxxxxxx', 'xx')", ()),
            ("loader_delete", loader, "DELETE FROM public.judgments WHERE id = $1", (pending,)),
            ("loader_batch_update", loader, "UPDATE public.review_batches SET note = 'changed later' WHERE id = $1", (batch,)),
            ("approve_without_batch", loader, "UPDATE public.judgments SET review_status = 'approved' WHERE id = $1", (pending,)),
        ]:
            try:
                await conn.execute(sql, *args)
                result[label] = "allowed"
            except (asyncpg.InsufficientPrivilegeError, asyncpg.CheckViolationError) as exc:
                result[label] = type(exc).__name__
        return result
    finally:
        await loader.close()
        await reader.close()


def test_reader_sees_only_approved_never_full_text_and_writers_never_delete():
    result = asyncio.run(_scenario())
    assert [r["id"] for r in result["reader_judgments"]] == [result["approved"]]
    assert result["reader_segments"] == 1
    assert result["reader_full_text"] == "InsufficientPrivilegeError"
    assert result["reader_insert"] == "InsufficientPrivilegeError"
    assert result["loader_delete"] == "InsufficientPrivilegeError"
    assert result["loader_batch_update"] == "InsufficientPrivilegeError"
    assert result["approve_without_batch"] == "CheckViolationError"
