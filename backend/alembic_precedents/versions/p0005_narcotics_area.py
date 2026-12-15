"""allow the narcotics_2018 area (Narcotics Control Act 2018 bail/trial judgments)

Run with the precedents OWNER login (prec_owner), never the loader:
    uv run alembic -c alembic_precedents.ini upgrade head
The areas CHECK of public.judgments is replaced by one that also allows 'narcotics_2018'.
The app does not show the area until PRECEDENTS_AREAS lists it.

Revision ID: p0005_narcotics_area
Revises: p0004_ref_kinds
Create Date: 2026-12-15
"""

from collections.abc import Sequence

from alembic import op

revision: str = "p0005_narcotics_area"
down_revision: str | None = "p0004_ref_kinds"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD = "'ni_act_138', 'cheating_breach_of_trust', 'crpc_bail_quashing', 'family', 'land'"
NEW = OLD + ", 'narcotics_2018'"
_DROP = """
DO $$ DECLARE c text; BEGIN
  FOR c IN SELECT conname FROM pg_constraint
           WHERE conrelid = 'public.judgments'::regclass AND contype = 'c'
             AND pg_get_constraintdef(oid) LIKE '%cardinality(areas)%' LOOP
    EXECUTE format('ALTER TABLE public.judgments DROP CONSTRAINT %I', c);
  END LOOP; END $$;
"""


def _add(values: str) -> None:
    op.execute(
        "ALTER TABLE public.judgments ADD CONSTRAINT judgments_areas_check CHECK "
        f"(cardinality(areas) >= 1 AND areas <@ ARRAY[{values}]::text[])"
    )


def upgrade() -> None:
    op.execute(_DROP)
    _add(NEW)


def downgrade() -> None:
    op.execute("DO $$ BEGIN IF EXISTS (SELECT 1 FROM public.judgments WHERE 'narcotics_2018' = ANY(areas)) THEN "
               "RAISE EXCEPTION 'narcotics_2018 judgments exist; withdraw them first'; END IF; END $$;")
    op.execute(_DROP)
    _add(OLD)
