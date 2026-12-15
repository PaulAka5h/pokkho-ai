"""superseded child rows: re-structuring never deletes, it supersedes

prec_loader has no DELETE (history is kept). When a judgment is re-structured, segments,
statute refs and chunks that are no longer produced get superseded_at set; prec_reader never
sees superseded rows.

Revision ID: p0003_superseded_rows
Revises: p0002_refs_subsections
Create Date: 2026-12-15
"""

from collections.abc import Sequence

from alembic import op

revision: str = "p0003_superseded_rows"
down_revision: str | None = "p0002_refs_subsections"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CHILDREN = ("segments", "statute_refs", "chunks")
APPROVED = "EXISTS (SELECT 1 FROM public.judgments j WHERE j.id = judgment_id AND j.review_status = 'approved')"


def upgrade() -> None:
    for table in CHILDREN:
        op.execute(f"ALTER TABLE public.{table} ADD COLUMN superseded_at timestamptz")
        op.execute(f"DROP POLICY reader_approved ON public.{table}")
        op.execute(
            f"CREATE POLICY reader_approved ON public.{table} FOR SELECT TO prec_reader "
            f"USING (superseded_at IS NULL AND {APPROVED})"
        )


def downgrade() -> None:
    for table in CHILDREN:
        op.execute(f"DROP POLICY reader_approved ON public.{table}")
        op.execute(f"CREATE POLICY reader_approved ON public.{table} FOR SELECT TO prec_reader USING ({APPROVED})")
        op.execute(f"ALTER TABLE public.{table} DROP COLUMN superseded_at")
