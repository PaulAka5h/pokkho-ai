"""statute refs: CPC orders/rules, chapters, and Acts cited without a provision

unit gains 'order' ("39 r.1"), 'chapter' ("14") and 'act' (empty section: the Act is cited
without a section). A reference still always names a known Act; bare numbers are never stored.

Revision ID: p0004_ref_kinds
Revises: p0003_superseded_rows
Create Date: 2026-12-15
"""

from collections.abc import Sequence

from alembic import op

revision: str = "p0004_ref_kinds"
down_revision: str | None = "p0003_superseded_rows"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SECTION = r"[0-9]{1,3}[A-Z]{0,2}(\([0-9A-Za-z]{1,4}\)){0,3}"
ORDER = r"[0-9]{1,2} r\.[0-9]{1,3}[A-Z]?"


def upgrade() -> None:
    op.execute("ALTER TABLE public.statute_refs DROP CONSTRAINT statute_refs_section_check")
    op.execute("ALTER TABLE public.statute_refs DROP CONSTRAINT statute_refs_unit_check")
    op.execute(
        "ALTER TABLE public.statute_refs ADD CONSTRAINT statute_refs_unit_check "
        "CHECK (unit IN ('section', 'article', 'order', 'chapter', 'act'))"
    )
    op.execute(
        "ALTER TABLE public.statute_refs ADD CONSTRAINT statute_refs_section_check CHECK ("
        f"(unit IN ('section', 'article') AND section ~ '^{SECTION}$') OR "
        f"(unit = 'order' AND section ~ '^{ORDER}$') OR "
        "(unit = 'chapter' AND section ~ '^[0-9]{1,2}[A-Z]?$') OR "
        "(unit = 'act' AND section = ''))"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE public.statute_refs DROP CONSTRAINT statute_refs_section_check")
    op.execute("ALTER TABLE public.statute_refs DROP CONSTRAINT statute_refs_unit_check")
    op.execute("ALTER TABLE public.statute_refs ADD CONSTRAINT statute_refs_unit_check CHECK (unit IN ('section', 'article'))")
    op.execute(
        "ALTER TABLE public.statute_refs ADD CONSTRAINT statute_refs_section_check "
        f"CHECK (section ~ '^{SECTION}$')"
    )
