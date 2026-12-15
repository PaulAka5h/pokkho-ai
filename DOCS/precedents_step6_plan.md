# Precedents pilot, step 6: precedent search in the case analysis

Status: plan, 2026-12-15. Built and tested locally only; nothing deployed.

## Goal

When `PRECEDENTS_ENABLED=true`, a lawyer's case analysis also shows up to 3 related
Supreme Court judgments. Each one has a short "held" quote, its case number, division,
date and bench, and a link to the court's PDF. Each judgment carries the label
"Precedent status not verified (may be overruled) — check before relying". The flag is off
by default. When it is off, or the precedents DB is unreachable, the analysis behaves exactly as it does today.

## Rules this must keep

- Only `PRECEDENTS_DATABASE_URL` is used, as `prec_reader`. The engine refuses any other
  role. Row-level security already limits it to approved judgments and live rows. It has
  no access to `full_text` and cannot write.
- Lawyer only. Precedents are a separate `precedents` key on the analysis result. They
  are never part of `findings`, so the client-summary builder (which reads `findings`)
  and every `/client` route never see them. A test checks this.
- No source, no claim. A precedent is shown only if its quote is, character for
  character, the `display_text` of a live held/ratio segment that the reader role can
  see. It is verified again after retrieval. Otherwise it is dropped.
- The LLM does not write about precedents in this step. The analysis prompt is
  unchanged ("Never cite cases"), and so is the scrub of case citations in model output.
  Precedents are attached next to the findings as retrieved sources, labelled
  `statement_type = "retrieved_source"`. Letting the model reason over them is a later
  step that needs its own review.
- A missing date shows "Date not stated in judgment" and is never guessed.
- Never log query text or judgment text.

## Design

1. **Config** (`app/config.py`): `precedents_enabled: bool = False` and
   `precedents_database_url: str | None`.
2. **Engine** (`app/precedents/db.py`): `create_precedents_engine(url)`:
   - asyncpg, username must be `prec_reader`, small pool (2), short timeouts;
   - created in the app lifespan only when the flag is on and the URL is set;
   - stored as `app.state.precedents_session_factory`, otherwise `None`.
3. **Search** (`app/precedents/search.py`): `search_precedents(session, query, vector, limit=3)`:
   - hybrid search over `chunks`: pgvector cosine plus `simple` full text, combined with
     the same RRF weights as legal search (k=30, dense 1.5);
   - only chunks embedded with the query embedder's model and version are used;
     anything else gives no results and a warning, not a crash;
   - chunk hits are grouped per judgment and must reach the dense similarity threshold
     (`Thresholds.min_similarity`);
   - each returned judgment carries its best live held/ratio `display_text`, held
     first, with at most 1 quote per judgment and at most 3 judgments.
4. **Verify** (`verify_precedents`): re-read each chosen segment by id with the reader
   role. Keep it only if it is still visible (approved, live) and its `display_text`
   equals the quote. Then attach the status note.
5. **Analysis** (`case_analysis/service.py`):
   - after legal retrieval, if the precedents factory exists, embed one query built
     from the confirmed facts (the first ~1,500 characters);
   - search, verify, and store `result["precedents"]`;
   - any error means `[]` plus the warning `precedents_unavailable`.
   - `to_out` returns `precedents` (default `[]` for old rows).
   - `AnalysisOut.precedents: list[PrecedentOut]`.
6. **Frontend**: a `PrecedentCard` list in `AnalysisPanel`, shown only when
   `precedents` is not empty. It shows the case number, division, date or "Date not
   stated in judgment", the held quote, a "Court PDF" link, and the status label.
   Types are regenerated from OpenAPI.

## Tests (local)

- The engine refuses a non-`prec_reader` URL; the flag off means no factory.
- Search runs against the local `precedents_test` DB with sample rows labelled
  `SAMPLE_DATA_NOT_REAL_LAW`: approved rows are returned, pending ones are not,
  superseded segments are not quoted, there are at most 3 results, and a model
  mismatch gives no results.
- Verify drops a quote that differs from the stored `display_text`.
- Analysis with a fake precedents search: precedents are stored and returned on the
  lawyer API; the flag off gives `[]`; a search error gives `[]` plus a warning; the
  client-summary input has no precedent text.
- Frontend: type check and lint.

## Not in this step

Render settings, the app DB, the LLM reasoning over precedents, the eval (20 fact patterns),
and the client dashboard.
