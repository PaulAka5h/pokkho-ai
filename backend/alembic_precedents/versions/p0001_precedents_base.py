"""precedents base schema: judgments, segments, chunks, statute refs, review batches

Separate database (second Neon project), tables in its `public` schema (the setup guide grants
prec_owner CREATE there). Run as prec_owner. Access model:
- prec_reader (the app): SELECT only, and only rows of APPROVED judgments (row level
  security, forced). It cannot read the full judgment text column: lawyers get segments,
  display quotes and the court's link, never the whole judgment.
- prec_loader (your computer): inserts and updates rows and records review batches.
  No DELETE anywhere (history is kept; a judgment is withdrawn, not removed).
- prec_owner: owns the schema and runs migrations.

Revision ID: p0001_precedents_base
Revises:
Create Date: 2026-12-15
"""

from collections.abc import Sequence

from alembic import op

revision: str = "p0001_precedents_base"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = ("review_batches", "judgments", "segments", "statute_refs", "chunks")

_SCHEMA = """
        CREATE TABLE public.review_batches (
          id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
          action        text NOT NULL CHECK (action IN ('approve', 'reject', 'withdraw')),
          judgment_count integer NOT NULL CHECK (judgment_count >= 0),
          sample_checked integer NOT NULL CHECK (sample_checked >= 0),
          note          text NOT NULL CHECK (length(note) BETWEEN 10 AND 4000),
          reviewer      text NOT NULL CHECK (length(reviewer) BETWEEN 2 AND 200),
          created_at    timestamptz NOT NULL DEFAULT now()
        );

        CREATE TABLE public.judgments (
          id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
          sha256           text NOT NULL UNIQUE CHECK (sha256 ~ '^[0-9a-f]{64}$'),
          source_url       text NOT NULL UNIQUE CHECK (source_url LIKE 'https://www.supremecourt.gov.bd/resources/documents/%'),
          court            text NOT NULL DEFAULT 'Supreme Court of Bangladesh',
          division         text NOT NULL CHECK (division IN ('AD', 'HCD')),
          case_number      text NOT NULL CHECK (length(case_number) BETWEEN 1 AND 300),
          judgment_date    date,
          date_source      text CHECK (date_source IN ('judgment', 'signed', 'hearing')),
          bench            text[] NOT NULL DEFAULT '{}',
          parties_published text NOT NULL,
          parties_display  text NOT NULL,
          is_family        boolean NOT NULL DEFAULT false,
          areas            text[] NOT NULL CHECK (cardinality(areas) >= 1 AND areas <@ ARRAY[
                             'ni_act_138', 'cheating_breach_of_trust', 'crpc_bail_quashing', 'family', 'land']::text[]),
          language         text NOT NULL CHECK (language IN ('en', 'bn')),
          citations        text[] NOT NULL DEFAULT '{}',
          structuring      text NOT NULL CHECK (structuring IN ('rule', 'rule_llm')),
          needs_llm        boolean NOT NULL DEFAULT false,
          full_text        text NOT NULL,
          text_sha256      text NOT NULL CHECK (text_sha256 ~ '^[0-9a-f]{64}$'),
          review_status    text NOT NULL DEFAULT 'pending'
                             CHECK (review_status IN ('pending', 'approved', 'rejected', 'withdrawn')),
          review_batch_id  uuid REFERENCES public.review_batches(id),
          status_note      text NOT NULL DEFAULT 'Precedent status not verified (may be overruled) — check before relying',
          imported_at      timestamptz NOT NULL DEFAULT now(),
          updated_at       timestamptz NOT NULL DEFAULT now(),
          CHECK (review_status = 'pending' OR review_batch_id IS NOT NULL)
        );

        CREATE TABLE public.segments (
          id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
          judgment_id   uuid NOT NULL REFERENCES public.judgments(id),
          kind          text NOT NULL CHECK (kind IN ('facts', 'issues', 'held', 'ratio', 'order')),
          method        text NOT NULL CHECK (method IN ('listing_match', 'rule', 'llm')),
          start_offset  integer NOT NULL CHECK (start_offset >= 0),
          end_offset    integer NOT NULL CHECK (end_offset > start_offset),
          text          text NOT NULL,
          display_text  text,
          redacted      boolean NOT NULL DEFAULT false,
          citable       boolean GENERATED ALWAYS AS (kind IN ('held', 'ratio')) STORED,
          UNIQUE (judgment_id, kind, start_offset),
          CHECK (display_text IS NULL OR kind IN ('held', 'ratio')),
          CHECK (display_text IS NULL OR length(display_text) <= 800)
        );

        CREATE TABLE public.statute_refs (
          judgment_id   uuid NOT NULL REFERENCES public.judgments(id),
          act           text NOT NULL,
          act_year      integer,
          section       text NOT NULL CHECK (section ~ '^[0-9]{1,3}[A-Z]{0,2}$'),
          mention_count integer NOT NULL CHECK (mention_count >= 1),
          PRIMARY KEY (judgment_id, act, section)
        );

        CREATE TABLE public.chunks (
          id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
          judgment_id       uuid NOT NULL REFERENCES public.judgments(id),
          chunk_index       integer NOT NULL CHECK (chunk_index >= 0),
          text              text NOT NULL,
          token_count       integer NOT NULL CHECK (token_count BETWEEN 1 AND 512),
          tsv               tsvector GENERATED ALWAYS AS (to_tsvector('simple', text)) STORED,
          embedding         vector(384),
          embedding_model   text,
          embedding_version integer,
          UNIQUE (judgment_id, chunk_index),
          CHECK ((embedding IS NULL) = (embedding_model IS NULL))
        );

        CREATE INDEX ix_judgments_review ON public.judgments (review_status);
        CREATE INDEX ix_judgments_areas ON public.judgments USING gin (areas);
        CREATE INDEX ix_segments_judgment ON public.segments (judgment_id, kind);
        CREATE INDEX ix_statute_refs_section ON public.statute_refs (act, section);
        CREATE INDEX ix_chunks_judgment ON public.chunks (judgment_id);
        CREATE INDEX ix_chunks_tsv ON public.chunks USING gin (tsv);
        CREATE INDEX ix_chunks_embedding ON public.chunks USING hnsw (embedding vector_cosine_ops);
"""


def upgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
          IF NOT EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'vector') THEN
            RAISE EXCEPTION 'extension vector is missing: run CREATE EXTENSION vector as neondb_owner (deploy/neon_precedents_setup.md step 2)';
          END IF;
          IF (SELECT count(*) FROM pg_roles WHERE rolname IN ('prec_owner', 'prec_loader', 'prec_reader')) <> 3 THEN
            RAISE EXCEPTION 'roles prec_owner, prec_loader and prec_reader must exist (deploy/neon_precedents_setup.md step 3)';
          END IF;
          IF current_user <> 'prec_owner' THEN
            RAISE EXCEPTION 'run the precedents migrations as prec_owner, not %', current_user;
          END IF;
        END $$;
        """
    )
    # asyncpg runs one statement per execute
    for statement in _SCHEMA.split(";\n"):
        if statement.strip():
            op.execute(statement)
    # Row level security, forced (the owner too). Loader and owner: everything but DELETE.
    # Reader: only rows that belong to an approved judgment.
    approved = "EXISTS (SELECT 1 FROM public.judgments j WHERE j.id = judgment_id AND j.review_status = 'approved')"
    for table in TABLES:
        op.execute(f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE public.{table} FORCE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY writers_all ON public.{table} TO prec_owner, prec_loader USING (true) WITH CHECK (true)")
    op.execute("CREATE POLICY reader_approved ON public.judgments FOR SELECT TO prec_reader USING (review_status = 'approved')")
    for table in ("segments", "statute_refs", "chunks"):
        op.execute(f"CREATE POLICY reader_approved ON public.{table} FOR SELECT TO prec_reader USING ({approved})")

    op.execute("GRANT SELECT, INSERT, UPDATE ON public.review_batches, public.judgments, public.segments, "
               "public.statute_refs, public.chunks TO prec_loader")
    op.execute("REVOKE UPDATE ON public.review_batches FROM prec_loader")  # batches are append-only
    op.execute("GRANT SELECT ON public.segments, public.statute_refs, public.chunks TO prec_reader")
    # Every judgment column except full_text and the batch link: the app never gets the whole judgment.
    op.execute(
        """
        GRANT SELECT (id, sha256, source_url, court, division, case_number, judgment_date, date_source, bench,
                      parties_display, is_family, areas, language, citations, structuring, review_status,
                      status_note, imported_at, updated_at)
        ON public.judgments TO prec_reader
        """
    )


def downgrade() -> None:
    for table in reversed(TABLES):
        op.execute(f"DROP TABLE public.{table}")
