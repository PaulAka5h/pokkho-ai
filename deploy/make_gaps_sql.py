"""Write deploy/legal_corpus_gaps.sql: which scraped Acts are missing or incomplete in the live legal corpus.

    python deploy/make_gaps_sql.py            # reads data-scrapper/data/processed/sections.jsonl
    psql "$LEGAL_INGEST_DATABASE_URL_PSQL" -f deploy/legal_corpus_gaps.sql   # or paste it in the Neon SQL editor

The SQL is read-only. One row per problem: no_source, no_version, not_approved, no_sections, no_chunks,
chunks_not_embedded (only chunks of the approved version count). Only ids and titles, no legal text.
"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SECTIONS = ROOT / "data-scrapper" / "data" / "processed" / "sections.jsonl"
OUT = Path(__file__).with_name("legal_corpus_gaps.sql")

QUERY = """
WITH scraped(external_id, language, title) AS (VALUES
{values}
), latest AS (
  SELECT DISTINCT ON (legal_source_id) legal_source_id, id AS version_id, review_status, version_no
  FROM public.legal_source_versions
  ORDER BY legal_source_id, (review_status = 'approved') DESC, version_no DESC
), stats AS (
  SELECT l.legal_source_id, l.version_id, l.review_status,
         (SELECT count(*) FROM public.legal_sections x WHERE x.legal_source_version_id = l.version_id) AS sections,
         (SELECT count(*) FROM public.legal_chunks c WHERE c.legal_source_version_id = l.version_id AND c.is_active) AS chunks,
         (SELECT count(*) FROM public.legal_chunks c
           WHERE c.legal_source_version_id = l.version_id AND c.is_active AND c.embedding IS NULL) AS not_embedded
  FROM latest l
)
SELECT s.external_id, s.language, s.title,
       CASE WHEN src.id IS NULL THEN 'no_source'
            WHEN st.version_id IS NULL THEN 'no_version'
            WHEN st.review_status <> 'approved' THEN 'not_approved'
            WHEN st.sections = 0 THEN 'no_sections'
            WHEN st.chunks = 0 THEN 'no_chunks'
            WHEN st.not_embedded > 0 THEN 'chunks_not_embedded' END AS problem,
       st.sections, st.chunks, st.not_embedded
FROM scraped s
LEFT JOIN public.legal_sources src ON src.external_id = s.external_id AND src.language = s.language
LEFT JOIN stats st ON st.legal_source_id = src.id
WHERE src.id IS NULL OR st.version_id IS NULL OR st.review_status <> 'approved'
   OR st.sections = 0 OR st.chunks = 0 OR st.not_embedded > 0
ORDER BY problem, s.external_id::int, s.language;
"""


def main() -> None:
    acts: dict[tuple[str, str], str] = {}
    for line in SECTIONS.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        acts[(str(row["act_id"]), row["language"])] = row["act_name"]
    quote = lambda value: "'" + value.replace("'", "''") + "'"  # noqa: E731
    values = ",\n".join(f"  ({quote(a)}, {quote(lang)}, {quote(title)})" for (a, lang), title in sorted(acts.items()))
    OUT.write_text(QUERY.format(values=values).lstrip(), encoding="utf-8")
    print(f"{OUT.name}: {len(acts)} scraped (Act, language) pairs")


if __name__ == "__main__":
    main()
