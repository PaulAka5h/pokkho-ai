"""statute refs keep sub-sections and section/article unit; judgments get review flags

- statute_refs.section accepts sub-sections ("426(2A)"); new column unit = section | article
  (the Constitution is cited by article).
- judgments.review_flags: reasons a field was not trusted (e.g. a date earlier than the case
  number's year); such a date is not saved, it is flagged for review.

Revision ID: p0002_refs_subsections
Revises: p0001_precedents_base
Create Date: 2026-12-15
"""

from collections.abc import Sequence

from alembic import op

revision: str = "p0002_refs_subsections"
down_revision: str | None = "p0001_precedents_base"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TABLE public.statute_refs DROP CONSTRAINT statute_refs_section_check")
    op.execute(
        "ALTER TABLE public.statute_refs ADD CONSTRAINT statute_refs_section_check "
        "CHECK (section ~ '^[0-9]{1,3}[A-Z]{0,2}(\\([0-9A-Za-z]{1,4}\\)){0,3}$')"
    )
    op.execute(
        "ALTER TABLE public.statute_refs ADD COLUMN unit text NOT NULL DEFAULT 'section' "
        "CHECK (unit IN ('section', 'article'))"
    )
    op.execute("ALTER TABLE public.judgments ADD COLUMN review_flags text[] NOT NULL DEFAULT '{}'")
    op.execute("GRANT SELECT (review_flags) ON public.judgments TO prec_reader")


def downgrade() -> None:
    op.execute("ALTER TABLE public.judgments DROP COLUMN review_flags")
    op.execute("ALTER TABLE public.statute_refs DROP COLUMN unit")
    op.execute("ALTER TABLE public.statute_refs DROP CONSTRAINT statute_refs_section_check")
    op.execute(
        "ALTER TABLE public.statute_refs ADD CONSTRAINT statute_refs_section_check CHECK (section ~ '^[0-9]{1,3}[A-Z]{0,2}$')"
    )
