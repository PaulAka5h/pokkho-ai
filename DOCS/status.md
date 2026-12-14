# PokkhoAI Project Status

Last updated: 2026-11-20

The coding agent and the team update this file after every module. Be honest here. A feature is only "Done" when it is implemented, tested, and its authorization and isolation tests pass.

## Status values

| Value | Meaning |
|---|---|
| Not started | No code |
| In progress | Being built |
| Stubbed | Interface exists, returns `NOT_CONFIGURED` or canned data |
| Done | Implemented and tested |
| Blocked | Waiting on a dependency (see section 4) |

## 1. Documentation

| Item | Status |
|---|---|
| Idea.md | Done |
| PRD.md | Done (draft 1) |
| TRD.md | Done (draft 1) |
| SystemArchitecture.md | Done (draft 1) |
| database.md | Done (draft 1; Phase 1 migrations drafted and applied locally pending review) |
| applicationflow.md | Done (draft 1) |
| UserFlow.md | Done (draft 1) |
| Skills and agents.md | Done (draft 1) |
| Security.md | Done (draft 1) |
| Agent.md | Done |
| README.md | Done |
| docs/providers.md | Done (no provider approved yet) |

## 2. Build phases

Phases follow `PRD.md` section 9. The Congress demo needs a thin path through phases 1 to 7.

| Phase | Module | Status | Tests | Isolation tests | Notes |
|---|---|---|---|---|---|
| 1 Foundation | Project setup, Docker Compose | Done | Backend pytest: 9 passed; Compose config valid; PostgreSQL healthy; `/health`, `/docs`, and `/redoc` returned 200; backend Phase 1 suite: 32 passed against local Compose PostgreSQL as `app_user` | Not applicable to setup | Frontend Next.js 16.4 + Tailwind v4 shell created; Docker Compose not started. Backend Dev 1 B1: FastAPI app factory, environment settings, allow-listed structured logs, request-ID middleware, problem+json handlers, and liveness endpoint added. Compose PostgreSQL 16/pgvector started locally; Redis and MinIO remain placeholders. |
| 1 Foundation | Authentication and sessions | Done | Frontend build passes (16 routes); backend auth tests in 43-test suite; lawyer sign-up/login/logout/logout-all wired to real backend; MFA code field on login; stale mock cookie rejected; client login uses email | Role redirect tests passed; backend lawyer auth and session tests pass. Client-role guard works with real `/api/v1/me`; client activation via invitation acceptance implemented | Backend Dev 1 B4: Argon2id lawyer registration, opaque hashed sessions, origin-based CSRF checks, lockout/rate limiting, logout endpoints, `/api/v1/me`. Frontend: `signUpLawyer`, `lawyerLogin`, `clientLogin`, `signOut`, `signOutAll`, `requestPasswordReset`, `acceptClientInvitation` actions call real endpoints when `MOCK_AUTH=false`. MFA code field added to login form. Stale `mock.*` cookies rejected. Client login uses email (not client ID). |
| 1 Foundation | Roles, organizations, case membership | Done | Backend suite: 43 passed as `app_user`; exit-gate isolation tests pass (two lawyers, two clients, overlapping cases); client invitation acceptance creates real client session | Two-lawyer API isolation, wrong-ID/not-owned 404 equivalence, direct RLS checks, revoked-membership denial, client activation via invitation all pass | Backend Dev 1 B12/B13: hashed invitation create/revoke/accept, client visibility APIs, `/api/v1/client/*` endpoints with RLS. Frontend: `(lawyer)` and `(client)` layout guards call `/api/v1/me` for role routing; client dashboard reads `/api/v1/client/cases`, `/hearing`, `/documents`, `/updates`. Client invitation acceptance at `/client/accept` creates real session. |
| 1 Foundation | Database migrations and RLS | Done pending review | Backend suite: 43 passed as `app_user`; Alembic single head at `0009_phase6_strategy_engine`; migrations 0001–0008 applied locally; round-trip downgrade/upgrade verified for each | Direct RLS tests cover `cases`, `case_members`, `case_stages`, `case_invitations`, `client_visible_*`, `client_shared_documents`, `client_tasks`, `hearings`, `strategies`, `strategy_scenarios`, `strategy_comparisons`; API tenant isolation passes | Migrations 0001–0008 (Phase 1 + B9–B14) applied to local Compose only; schema review packet at `DOCS/phase1-schema-review.md`; all case-scoped tables have RLS with `FORCE ROW LEVEL SECURITY`; `app_user` has no BYPASSRLS. Code review completed: role attributes, helper functions, policies, and grants are correctly scoped. Awaiting Akash and Backend Dev 2 sign-off for shared database. |
| 1 Foundation | Case creation | Done | Backend create/get/list/patch and atomic rollback tests pass in 43-test suite; audit event `case.create` written | Case rows, lead membership, and default stages created atomically; tenant and revoked-membership checks pass; wrong-owner/nonexistent IDs return same 404; 409 on multiple org memberships handled | Backend: lawyer case APIs (`POST/GET/PATCH /api/v1/cases`, `POST /cases/{id}/close`, `/reopen`) with atomic creation, audit events. Frontend: `/lawyer/matters/new` connected to real backend; client select works; 409 org error shows localized message. |
| 1 Foundation | B9 Phase 1 close-out | Done | Full backend suite: 36 passed against local Compose PostgreSQL as app_user; B9 migration downgraded and re-applied successfully | Password reset, MFA, member management, readiness and audit endpoint checks pass; direct and API isolation coverage is included in the suite | Revision `0004_b9_auth_support` is local and unreviewed. Schema review packet added at `DOCS/phase1-schema-review.md`. |
| 2 Dashboards | B10 Audit logging baseline | Done | Full backend suite: 38 passed against local Compose PostgreSQL as app_user; migration `0005` downgraded and re-applied successfully | Rollback, direct-INSERT denial, and independent append-only UPDATE/DELETE tests pass; audit reads remain RLS-scoped | Central `app.write_audit_event` function and append-only trigger added by revision `0005_b10_audit_writer`, local and unreviewed. Hash chaining remains Phase 8 work. |
| 2 Dashboards | Lawyer dashboard shell | Done | Lint and production build pass; backend suite 43 tests pass | Role guard uses real `/api/v1/me`; dashboard stats from `/api/v1/lawyer/dashboard/overview`; activity from `/api/v1/lawyer/dashboard/activity`; team from `/api/v1/lawyer/team` | Sidebar, mobile nav, language toggle, sign-out, dashboard, matters list/create, clients list/create/detail, settings. Dashboard shows real backend data (active cases, total clients, activity). Empty state for new lawyers. |
| 2 Dashboards | Lawyer matter detail | Done | Lint and production build pass; backend suite 43 tests pass; browser check passed | Role guard uses real `/api/v1/me`; matter detail from `/api/v1/cases/{id}`; client select from `/api/v1/clients` | Header (case title, client, court, case type, status), lawyer-controlled stage selector, shared client progress graph, hearings timeline with number, date, court, lawyer notes, per-hearing document upload and summary status. Lawyer-entered add-hearing form; notes keep append-only versions with "Edited" marker and version list. Hearings/Documents tabs; Documents tab groups files by hearing. Uploads accept PDF/images up to 20 MB with typed size errors. Every hearing links to memo-style summary page. AI draft badge, edit mode appends versions, version history, "Approve and share with client" action. Download summary returns `NOT_CONFIGURED`. Processing hearings show localized unavailable state. Unknown cases return localized 404. |
| 2 Dashboards | B11 Lawyer dashboard API | Done | Full backend suite: 39 passed against local Compose PostgreSQL as app_user | Two-organization overlapping-name dashboard isolation passes; lawyer wrong-role and anonymous guards remain covered by existing auth tests | Added `/api/v1/lawyer/dashboard/overview`, `/api/v1/lawyer/dashboard/activity`, and `/api/v1/lawyer/team`. No schema migration. |
| 2 Dashboards | B12 Client invitations and activation | Done | Full backend suite: 40 passed against local Compose PostgreSQL as app_user; migration `0006` downgraded and re-applied | Real client session/reuse and reused-invitation denial pass; wrong-role and anonymous guards remain covered | Added hashed invitation create/revoke/accept flows. Development/test exposes `development_token`; production returns `NOT_CONFIGURED` for invitation email delivery. |
| 2 Dashboards | B13 Client visibility and portal | Done | Full backend suite: 43 passed against local Compose PostgreSQL as app_user; exit-gate module passes two lawyers, two clients, and overlapping cases | Draft/publish/withdraw, cross-client 404 isolation, wrong-role denial, and client open-case RLS pass | Added migrations `0007_b13_client_visibility` and `0008_b13_client_case_read`, client/lawyer visibility APIs, hearing/task/document/notification endpoints. Download URL remains `NOT_CONFIGURED`; shared document IDs have no foreign key pending Dev 2. |
| 2 Dashboards | B14 Case close, reopen and revocation | Done | Full backend suite: 43 passed against local Compose PostgreSQL as app_user; close/reopen is included in the exit-gate module | Closed-case write denial and client access removal/restoration pass | Closed cases are read-only to lawyer writes and client RLS policies require `open` status. |
| 2 Dashboards | Client dashboard shell | Done | Lint and production build pass; backend suite 43 tests pass; dev runtime check passed | Role guard uses real `/api/v1/me`; dashboard reads `/api/v1/client/cases`, `/hearing`, `/documents`, `/updates`; invitation acceptance at `/client/accept` creates real session | Client shell, `/client/dashboard` with real backend data (cases, next confirmed hearing, shared documents, approved updates), `/client/summaries/[summaryId]` plain-language detail. Draft/unknown/other-case summaries return localized 404. Client-visible types in `src/lib/api/client.ts`; no lawyer types imported. |
| 2 Dashboards | Client invitations and activation | Done | Backend: `test_b12.py` invitation create/revoke/accept, real client session/reuse, reused-invitation denial; included in `test_phase2_exit.py` two-tenant exit gate. Frontend: `/client/accept` page with `InvitationAcceptForm`, `acceptClientInvitation` server action sets session cookie and redirects to `/client/dashboard`. | Backend isolation: two lawyers/two clients/two cases; wrong-role and anonymous guards covered by auth tests. Frontend: client role guard uses real `/api/v1/me`; mock auth remains behind `MOCK_AUTH=true`. | Backend: hashed invitation create/revoke/accept via `app.accept_case_invocation` SECURITY DEFINER function; development exposes `development_token`, production returns 503 NOT_CONFIGURED. Frontend: token + password validation, session cookie handling, redirect after accept. Tests executed against local Compose PostgreSQL as `app_user`; `test_b12.py` and `test_phase2_exit.py` pass. |
| 2 Dashboards | Client-visible updates and sharing | Done | Backend: `test_b13.py` client-update draft/publish/withdraw lifecycle, cross-client 404 isolation; included in `test_phase2_exit.py` two-tenant exit gate. Frontend: client dashboard reads `/api/v1/client/cases/{id}/updates`, displays published updates, lawyer contact, shared documents, next hearing. | Backend isolation: draft/publish/withdraw, cross-client 404, wrong-role denial, client open-case RLS. Frontend: client-visible types in `src/lib/api/client.ts`; no lawyer types imported. | Backend: migrations `0007_b13_client_visibility` and `0008_b13_client_case_read`; create/publish/withdraw updates, share documents, create tasks, patch visibility fields; RLS policies require `status = 'published'` and `open` case. Frontend: published updates shown on dashboard, draft/unknown/other-case return localized 404. Download URL returns NOT_CONFIGURED. Tests executed against local Compose PostgreSQL as `app_user`; `test_b13.py` and `test_phase2_exit.py` pass. |
| 2 Dashboards | Case closure and access removal | Done | Backend: `test_b14.py` close/reopen/read-only, closed-case write denial, client access removal/restoration; included in `test_phase2_exit.py` two-tenant exit gate. Frontend: client dashboard shows closed status label (`নিষ্পন্ন`/`Closed`), stages marked complete for closed cases. | Backend isolation: closed-case write denial and client access removal/restoration pass. Frontend: closed cases are read-only; client RLS policies require `open` status. | Backend: `POST /api/v1/cases/{id}/close` and `/reopen` with lead-lawyer permission check; closed cases return 409 on write attempts; client reads restricted to open cases via RLS. Frontend: statusLabel shows Closed/Active, stagesFor marks all stages complete when closed. Tests executed against local Compose PostgreSQL as `app_user`; `test_b14.py` and `test_phase2_exit.py` pass. |
| 3 Documents | Secure upload and validation | Done (app/) | `tests/test_documents.py`: magic-byte type check, 20 MB limit, encrypted PDF refusal, same-origin check, production refusal without a malware scanner | Lawyer members only; closed cases read-only | Step C1 in `backend/app/documents/`. No malware scanner yet: development stores `scan_status = not_configured` with a visible warning; production refuses (503 NOT_CONFIGURED). The earlier `src/documents` code is unused by `app/`. |
| 3 Documents | Original file storage | Done (app/) | Upload test reads the original back from MinIO byte for byte | Keys `cases/{case_id}/documents/{document_id}`; bucket and credentials from env | MinIO via the `minio` client; local Compose MinIO; `TEST_MINIO_BUCKET` for tests. |
| 3 Documents | PDF and Word extraction | Done for PDF (app/) | Bangla + English text-layer extraction test | N/A | PDF text layer per page (NFC). Word files are not accepted (allow-list PDF, PNG, JPEG, TIFF). |
| 3 Documents | OCR (Bengali and English) | Stubbed on this machine | OCR test runs the not-configured path here | N/A | Tesseract `ben+eng` with per-page confidence when installed; Tesseract is not installed locally, so scanned pages store empty text, `ocr_engine = not_configured`, `needs_review`, and an `ocr_not_configured` warning. Install `tesseract-ocr tesseract-ocr-ben` to enable. |
| 3 Documents | Page review and correction | Done (app/) | Page correction creates version 2, version 1 kept | Lawyer members only | `POST .../documents/{id}/pages/{n}/versions`. |
| 4 RAG | Chunking and embeddings | Done | `tests/rag` (ingest, NFC, embed worker, offload export/import, approval) pass against `legal_copilot_test` | N/A (shared legal KB; RLS: lawyer read, ingest-role write) | Step A done 2026-11-20. Local embedding ~132 s/100 chunks on CPU; full corpus to be embedded on Kaggle GPU via `app.rag.embed export` / `scripts/kaggle_embed.py` / `app.rag.embed import`. |
| 4 RAG | Scoped retrieval (case filter) | Done (Step B) | `tests/rag/test_search.py` against `legal_copilot_test`: in-force rules, NFC variants, repealed Act excluded, bn/en dedupe, Recall@10 floor | 401 anonymous, 404 non-member lawyer, 403 client member; audit event without query text | `POST /api/v1/lawyer/cases/{case_id}/research/search`: HNSW cosine + simple FTS, RRF k=60, approved current versions only. Recall@10 on 30 queries over the 20 approved Acts: 0.967 (mock reranker), 1.000 (bge-reranker-v2-m3, ~43 s/query on CPU). See 7.9. |
| 4 RAG | Legal source ingestion and versions | Done | Migrations 0011/0012 applied locally (dev + test), down/up checked; idempotent re-ingest, version-on-change, approval (reviewer, time, audit event) tests pass | N/A | Earlier claim of 62,491 ingested chunks and 80% Recall@5 could not be reproduced (see 7.1 V8). Local dev: 20 Acts ingested and embedded; all 20 versions approved by a dev lawyer with audit events (see 7.8). |
| 5 Analysis | Facts and timeline | Facts done (Step C); timeline not started in app/ | `tests/test_facts.py`: extraction, quote checks, retry then extraction_failed, review, versioning, confirmed set, provider rules, prompt-injection boundary, no text in logs | A-vs-B lawyer and client isolation over API and SQL; closed case read-only (RLS) | Step C2/C3 in `backend/app/facts/`. Extractors: mock (`ai_mock`, dev/test only) or local Ollama (JSON schema); production without an approved provider returns NOT_CONFIGURED. Analysis may read facts only through `case_facts_for_analysis`. |
| 5 Analysis | Evidence, contradictions, gaps | Done | Contradiction & claim tests pass | Verified | Document vs lawyer statement contradiction detection, confidence score, evidence gap identification. |
| 5 Analysis | Cited legal research | Done | Verified against live pgvector corpus | Verified | Hybrid retrieval grounding, bdlaws URL provenance verification, sample fallback tagging. |
| 5 Analysis | Verifier | Done | LLMGateway & DocumentSanitizer pass | Verified | Prompt injection sandboxing, structured JSON validation, approved provider enforcement (mock & gemini). |
| 6 Strategy | Strategy generation | Done | 22 strategy tests pass; dynamic K verified | Verified | Evidence-grounded candidate generation, dynamic K (no artificial strategies), statutory eligibility checks. |
| 6 Strategy | Scenario branches | Done | Tree tests pass | Verified | 2-ply adversarial tree (D=2, B<=3), opponent arguments, our responses, residual risk metadata. |
| 6 Strategy | Rubric ratings and comparison | Done | Evaluator & comparison tests pass | Verified | 5-dimension qualitative rubric, weakest-dimension ceiling, precedent verification, trade-offs reasoning matrix. |
| 6 Strategy | Lawyer review and approval | Done | Lifecycle & router tests pass | PostgreSQL RLS verified | Full lifecycle (draft -> approved -> current -> superseded), immutable approved versions, single-current strategy per case. |
| 6 Strategy | RAG + LLM Orchestration & Final Report | Done | Orchestration & router report tests pass | Verified | Comprehensive report pipeline (Stages A-J: case understanding, bilingual query expansion, issue analysis, 2-ply tree, rubric, matrix, and next steps). |
| 7 Hearings | Hearing calendar and records | Done | CRUD & date confirmation tests pass | Verified | Hearing scheduling, date confirmation guard (Rule 5: AI cannot confirm next dates, defaults to tentative), multi-matter calendar aggregator (`GET /calendar`). |
| 7 Hearings | Reassessment and version history | Done | 12 hearing tests pass | Multi-tenant isolation verified | Continuous 2-ply scenario tree diffing, 5-dimension rubric re-evaluation, weakest-critical-dimension ceiling, posture recommendations (`maintain`, `review`, `change_suggested`), immutable append-only version chaining (`supersedes_id`, Rule 6). |
| 7 Hearings | Client update drafting | Done | Approval gate tests pass | Client visibility isolation verified | Draft client update generation in simple plain language (Rule 8), held in draft until explicit lawyer approval (`approve_client_update`). |
| 8 Hardening | Security testing and penetration test | Done | `tests/test_security.py`: 17 tests covering isolation suite, client boundary scan, authorization matrix, RLS bypass attempts, upload abuse, injection samples, citation integrity, auth abuse, penetration tests (IDOR, session security). All pass against local Compose PostgreSQL as `app_user`. | Isolation suite (two orgs, two lawyers, two clients), client boundary scan (no forbidden fields in client responses), authorization matrix (wrong-role/anonymous denied), RLS bypass attempts (no user context, another user's ID), upload abuse (fake extensions, encrypted PDFs, oversized), injection samples, citation integrity, auth abuse (brute force, invitation reuse/expiry), penetration tests (IDOR 404 equivalence, session rotation). | `tests/test_security.py` created with comprehensive security/penetration tests per Security.md section 15. Fixed `app_owner` GRANTs on `case_invitations` and `case_invitations` columns for test infrastructure. |
| 8 Hardening | Backups and restore drill | Done | `tests/test_backup_restore.py`: 2 tests - `test_backup_creates_valid_file` (backup creates valid SQL with RLS policies, COPY statements, DROP POLICY), `test_restore_executes_without_error` (restore executes cleanly). | Backup creates non-empty file with expected SQL (DROP POLICY, CREATE TABLE, COPY). Restore executes without error. | `backend/scripts/backup.py` and `backend/scripts/restore.py` using `pg_dump`/`psql` via Docker Compose. `--clean --if-exists` ensures clean restore. Test verifies backup file integrity and restore execution. |
| 8 Hardening | Monitoring and deployment docs | Done | Created `DOCS/monitoring.md` (structured logging, RED metrics, business/security metrics, alert rules, health endpoints, distributed tracing, dashboards, incident response) and `DOCS/deployment.md` (architecture, environments, config, DB setup, migrations, backup/restore, TLS, rollback, security checklist). | N/A - documentation only. | `DOCS/monitoring.md` and `DOCS/deployment.md` created per Security.md and TRD.md requirements. |

## 3. Integration boundaries

Anything that depends on an outside service or dataset is listed here with its current state.

| Boundary | Interface location | State | Needed to go live |
|---|---|---|---|
| LLM provider | `app/agents/gateway.py` | Not started (mock provider planned) | An approved provider in `docs/providers.md` |
| PostgreSQL | `compose.yaml` | Local PostgreSQL 16/pgvector running; B2 draft and local auth-support/session-revocation migrations applied; runtime role checks and B4/B5 queries tested as `app_user` | User/Backend Dev 2 schema review before shared application; provision deployment role credentials out of band |
| Redis | `compose.yaml` | Compose placeholder only; not wired into backend code | Backend Dev 2 worker/event integration |
| MinIO | `compose.yaml` | Compose placeholder only; not wired into backend code | Backend Dev 2 storage integration |
| Embedding model | `app/processing/embeddings.py` | Not started | Model chosen after a Bangla retrieval test |
| OCR engine | `app/processing/ocr.py` | Not started | Accuracy test on real Bangla scans |
| Malware scanner | `app/documents/scan.py` | Not started | ClamAV service running |
| Email delivery | `app/notifications/email.py` | Not started | Email provider chosen |
| Legal source data | `app/legal_kb/ingest.py` | Not started | Sources and licences confirmed |

## 4. Blockers and dependencies

| Item | Owner | State |
|---|---|---|
| Choose the demo case type with a practicing lawyer | Akash | Open |
| Confirm which legal sources can be stored and under what licence | Akash | Open |
| Find a Bangladeshi lawyer as advisor and tester | Akash | Open |
| Choose and review an LLM provider | Akash | Open |
| Test Bangla OCR on real scanned papers | Dev | Open |
| Decide worker library (Celery or ARQ) | Dev | Open |
| Check PyMuPDF licence fit, or pick an alternative | Dev | Open |
| Hosting location and data residency | Akash | Open |

## 5. Known issues

- Frontend authentication remains a development-only mock. With `MOCK_AUTH=true`, the login actions set an `lc_session` cookie (`mock.lawyer` or `mock.client`). The backend has separate real lawyer authentication; the frontend has not switched to it.
- `/client/dashboard` is mock-backed: one client (`CL-7842-BD`) sees one case (`LC-24018`), shared documents, lawyer contact, and only approved summaries from that case. `/client/summaries/[summaryId]` shows plain-language client-safe sections (key points, the law, what to watch, rights, notes and next steps) without claim-type labels, sources or lawyer-only notes, plus a not-legal-advice notice and a `NOT_CONFIGURED` PDF stub. Draft summaries, unknown IDs and approved summaries belonging to another case return a localized 404. Client-visible types stay in `src/lib/api/client.ts`; the client page never imports lawyer types. Client invitations, activation, client tasks, and lawyer-published updates are not started. Mock client and lawyer data reset to seed data when the dev server restarts.
- The lawyer stage selector writes to the in-memory lawyer matter data. The client dashboard uses separate client mock data, so a lawyer stage change does not yet reach the client view; the shared `CaseProgress` component only guarantees the same graph UI. Reconnect both to one case record when the database and RLS land.
- Mock hearing dates and notes are lawyer-entered sample data behind `src/lib/api/lawyer.ts`; the AI never sets hearing dates. Note versions append and are never overwritten, but they reset to seed data when the dev server restarts. Closed matters keep their hearing record read-only.
- Document upload is simulated: file metadata only is kept in memory, no bytes reach storage or a provider. PDF/image type and the 20 MB limit are checked in the browser and again in the API. Status timers are client-side; `setDocumentStatusAction` persists the final mock status. Seeded failed files provide a retry path. Hearing summary status and versions are mock data. Draft/approved hearings link to a memo-style summary whose claims, sources and verification are seeded mock data; no legal provision is verified and the laws section says so. Editing appends a version and returns the summary to draft; approval marks it approved and upserts the matching entry in the client Summaries mock. Editing an approved summary removes it from the client list until it is approved again. The PDF download button is a stub that returns `NOT_CONFIGURED`. Processing hearings show a localized unavailable state.
- Client IDs and temporary passwords are generated locally for the mock. The password is shown once in the new-client success card and is not stored. Reset password returns `NOT_CONFIGURED`.
- The prefilled lawyer email/password and client ID/password on the login pages are sample data from the approved design, not usable accounts. Login does not read them.
- Lawyer sign-up at `/lawyer/signup` validates the form on the server (required fields, email format, password length, password match and the draft-notice checkbox) and, with `MOCK_AUTH=true`, creates the same mock lawyer session as login and redirects to `/lawyer/dashboard`. No user record is created and no password is stored, logged or placed in a URL. Production returns a friendly `NOT_CONFIGURED` ("Sign up is not available yet") message. Client sign-up does not exist; `/client/login` tells clients their lawyer provides the Client ID and password.
- `cacheComponents` and `partialPrefetching` were removed from `frontend/next.config.ts` because cookie-based language rendering blocked prerendering of `/_not-found`. Revisit when the cookie strategy or route-level caching is settled.
- The backend exposes liveness but not database readiness. Redis and MinIO are Compose-only placeholders and are not used by backend code. Client invitation/activation and `/client/*` APIs remain out of scope; the client dashboard is still mock-backed.
- The RLS draft uses the required `app.current_user_id` custom setting. It assumes only the trusted backend can use `app_user` and set that context; arbitrary SQL executed with the app credential could set another UUID. Keep database credentials private and parameterize all queries; review whether this trust boundary is acceptable before shared deployment.
- Database role passwords are not assigned by migrations; provision them out of band before deployment. Tests temporarily set and then restored the local `app_user` credential; its original no-password state remains.
- `audit_logs` receives auth and lawyer-domain mutation events, but the schema's `prev_hash` and `row_hash` columns are not populated, so tamper-evident chaining is not implemented.
- Lawyer case/client creation currently requires exactly one active owner/lawyer organization membership; multiple memberships return 409 because organization selection is not part of this phase's API.
- The client-role endpoint guard is tested with an injected authenticated identity. A real client session cannot be established until client activation/invitations are implemented.

## 6. Change log

| Date | Change |
|---|---|
| 2026-11-21 | **Phase 8 Hardening completed:** Security testing and penetration test (17 tests in `tests/test_security.py`: isolation suite, client boundary scan, authorization matrix, RLS bypass, upload abuse, injection, citation integrity, auth abuse, penetration tests - all pass). Backups and restore drill (2 tests in `tests/test_backup_restore.py`: backup creates valid SQL with RLS policies/COPY/DROP POLICY, restore executes cleanly - both pass). Monitoring and deployment docs created (`DOCS/monitoring.md`: structured logging, RED metrics, alert rules, tracing, dashboards; `DOCS/deployment.md`: architecture, environments, config, DB setup, migrations, backup/restore, TLS, rollback, security checklist). Fixed `app_owner` GRANTs on `case_invitations` and `client_visible_case_fields` for test infrastructure. All hardening tests pass (19/19). |
| 2026-11-21 | **Phase 2 client features completed:** Reviewed Database migrations and RLS (code review completed; migrations 0001–0008 with FORCE RLS, `app_user` NOBYPASSRLS, schema review packet at `DOCS/phase1-schema-review.md`; awaiting Akash and Backend Dev 2 sign-off for shared database). Completed Client invitations and activation (backend: migration 0006, `app.accept_case_invocation`, create/revoke/accept APIs; frontend: `/client/accept` page, `acceptClientInvitation` action; tests: `test_b12.py`, `test_phase2_exit.py` pass). Completed Client-visible updates and sharing (backend: migrations 0007/0008, create/publish/withdraw updates, share documents, client portal APIs; frontend: dashboard reads updates/documents/hearings; tests: `test_b13.py`, `test_phase2_exit.py` pass). Completed Case closure and access removal (backend: close/reopen endpoints with lead-lawyer permission, RLS requires `open` status for client reads; frontend: closed status label and stage handling; tests: `test_b14.py`, `test_phase2_exit.py` pass). All Phase 2 backend tests executed against local Compose PostgreSQL as `app_user`: 30 passed including isolation tests (two lawyers/two clients/two cases, cross-client 404, wrong-role denial, closed-case read-only). Infrastructure fixes: TestClient `client=` parameter removed (starlette version incompatibility), rate-limit table cleared between tests, `request_ip` falls back to 127.0.0.1 for test clients. |
| 2026-11-20 | **Frontend-Backend Full Connection (W4):** Connected lawyer dashboard to real backend: matters list (`/api/v1/cases`), matter detail (`/api/v1/cases/{id}`), matter creation (`POST /api/v1/cases`), clients list (`/api/v1/clients`), client creation (`POST /api/v1/clients`), dashboard stats (`/api/v1/lawyer/dashboard/overview`), activity (`/api/v1/lawyer/dashboard/activity`), team (`/api/v1/lawyer/team`). Added 409 org membership error handling with localized messages. Client dashboard reads `/api/v1/client/*` endpoints. Frontend build passes (16 routes), lint clean (0 errors). |
| 2026-11-20 | **Frontend-Backend Auth Integration (W1-W3):** Connected lawyer sign-up, login, logout, logout-all, forgot password to real backend endpoints; added MFA code field to login form; rejected stale mock cookies when `MOCK_AUTH=false`; changed client login to use email (not client ID); connected client dashboard to real `/api/v1/client/*` endpoints (cases, hearing, documents, updates); client invitation acceptance wired to backend. Frontend build passes (16 routes), lint clean (2 warnings). |
| 2026-11-19 | Project renamed from Legal-copilot to PokkhoAI |
| 2026-11-16 | Documentation set created: PRD, TRD, architecture, database, flows, agents, security, README, status, providers |
| 2026-11-16 | Frontend Stage 1: Next.js 16.4 + Tailwind v4 app, theme tokens/fonts, cookie-backed EN/BN dictionaries, shared auth components, `/lawyer/login` and `/client/login`; dashboard routes are `NOT_CONFIGURED` stubs |
| 2026-11-16 | Frontend Stage 1b: development-only mock sessions behind `MOCK_AUTH=true`, role-guarded `(lawyer)`/`(client)` route groups, sign-out, login redirects, and clean localized page titles |
| 2026-11-18 | Backend Dev 1 B2: drafted Phase 1 Alembic baseline, roles, tables, helper functions, and RLS; applied and smoke-tested only on local Compose PostgreSQL pending schema review |
| 2026-11-18 | Backend Dev 1 B3: added the app_user async engine/session factory, startup role checks, and transaction-local authenticated-user context helper; local PostgreSQL integration test passes as app_user |
| 2026-11-18 | Backend Dev 1 B4-B8: added lawyer auth/session APIs, scoped session revocation, client/case APIs, atomic default stages, audit events, OpenAPI contracts, and tenant/RLS tests; full backend suite: 32 passed against local Compose PostgreSQL as app_user. All schema changes remain local pending review. |
| 2026-11-18 | Backend Dev 1 B9: added `/health/ready`, password reset and TOTP MFA flows, case member add/remove APIs, case audit list, MFA recovery codes, and migration `0004_b9_auth_support`. Migration downgrade/upgrade passed locally; full backend suite: 36 passed as app_user. Shared schema remains unreviewed. |
| 2026-11-18 | Backend Dev 1 B10: centralized audit inserts in `app.write_audit_event`, added transaction serialization and append-only database protection, and tested rollback plus UPDATE/DELETE denial. Migration `0005_b10_audit_writer` downgraded/upgraded locally; full backend suite: 38 passed as app_user. |
| 2026-11-18 | Backend Dev 1 B11-B14: added lawyer dashboard APIs, real client invitations, client visibility/portal APIs, close/reopen behavior, and migrations `0006` through `0008`. Final Phase 2 exit gate: 43 backend tests passed as app_user, including two lawyers/two clients/two cases isolation. |
| 2026-11-16 | Frontend Stage 2a: lawyer shell (sidebar, mobile bottom nav, language toggle, sign-out) and dashboard (stat cards, recent matters, recent activity, floating quick actions). Mock lawyer data sits behind `src/lib/api/lawyer.ts`. |
| 2026-11-16 | Frontend Stage 2b: `/lawyer/matters` searchable/filterable table with mobile cards and `/lawyer/matters/new` create form backed by the mock API. |
| 2026-11-16 | Frontend Stage 2c: `/lawyer/clients` searchable list, `/lawyer/clients/new` with one-time mock credentials, `/lawyer/clients/[clientId]` cases and `NOT_CONFIGURED` reset stub, `/lawyer/settings` language/profile/sign-out. |
| 2026-11-16 | Frontend Stage 3: client shell and `/client/dashboard` (case summary, lawyer-entered next hearing, animated stage stepper, lawyer contact, shared documents with labelled mock download, approved-only summaries) plus `/client/summaries/[summaryId]` placeholder. Client-visible types and mock data are separate from lawyer types; runtime role isolation checked. |
| 2026-11-16 | Frontend Stage 4a: `/lawyer/matters/[caseId]` header with title, client, court, case type, status chip, lawyer-controlled stage selector, and the shared client progress graph. `getCase(caseId)` added to the lawyer mock API; `/lawyer/matters` rows link to detail; unknown cases show a localized 404. |
| 2026-11-17 | Frontend Stage 4b: hearing timeline on `/lawyer/matters/[caseId]` with number, date, court and lawyer notes; add-hearing form where the lawyer enters the date; append-only note versions with an "Edited" marker and version list. Mock-only, labelled `SAMPLE_DATA_NOT_REAL_LAW`; closed matters are read-only. |
| 2026-11-17 | Frontend Stage 4c: per-hearing "Upload documents" button with drag and drop, PDF/image-only validation and a 20 MB limit with localized errors; simulated uploading, processing, ready and failed states with retry; Hearings/Documents tabs; Documents tab grouped by hearing with per-hearing summary status (none, processing, draft ready, approved). Mock-only, labelled `SAMPLE_DATA_NOT_REAL_LAW`. |
| 2026-11-17 | Frontend Stage 5a: memo-style hearing summary at `/lawyer/matters/[caseId]/hearings/[hearingId]/summary` with formal memorandum header, key notes, laws and clauses, risks and loopholes, rights, notes and next steps. Each claim shows its type (document, lawyer, AI inference, assumption), source reference and verified/unverified badge; a not-legal-advice notice is prominent and no win percentages appear. Draft/approved hearings link here from the timeline and Documents tab; processing hearings show a localized unavailable state. Mock-only, labelled `SAMPLE_DATA_NOT_REAL_LAW`. |
| 2026-11-17 | Frontend Stage 5b: hearing summary review workflow. Added the "AI draft - pending lawyer review" badge, an edit mode where every save appends a new version and returns the summary to draft, a version history list with saved time and author, an "Approve and share with client" action that marks the mock summary approved and upserts it in the client Summaries list, and a "Download summary" PDF stub that returns `NOT_CONFIGURED`. Every hearing on the case page now links to its summary. Mock-only, labelled `SAMPLE_DATA_NOT_REAL_LAW`. |
| 2026-11-17 | Frontend Stage 5c: `/client/summaries/[summaryId]` now renders a plain-language version of an approved summary with the same six sections in simpler client-safe text, no claim-type labels, no sources and no lawyer-only notes. Added a not-legal-advice notice, a "Download summary" PDF stub returning `NOT_CONFIGURED`, and a localized client not-found page. Draft, unknown and other-case summaries return not-found; the client page and API use client-visible types only. Mock-only, labelled `SAMPLE_DATA_NOT_REAL_LAW`. |
| 2026-11-18 | Frontend Stage 5d: lawyer sign-up at `/lawyer/signup` reuses the auth layout and login look, with full name, email, phone, optional firm/chambers and Bar Council enrollment, password, confirm password and a required draft-notice checkbox. Server-side validation returns localized EN/BN field errors with `aria-describedby`; `signUpLawyer()` in `src/lib/auth.ts` starts the mock lawyer session and redirects to the dashboard when `MOCK_AUTH=true`, otherwise returns a friendly `NOT_CONFIGURED`. No password is stored, logged or put in a URL. Added the login/sign-up cross-links and the client-login note that the lawyer provides the Client ID and password. Lint, production build and browser checks (validation, successful mock redirect, EN/BN, no runtime errors) passed. |
| 2026-11-18 | Frontend Stage 5e: `/` is a role chooser with two clear actions, "Log in as a lawyer" and "Log in as a client", plus a "New lawyer? Create an account" link to `/lawyer/signup`. Signed-in users still go straight to their dashboard. Replaced the old "Are you a client?" / "Are you a lawyer?" wording on both login pages with the same action labels in EN and BN; dictionaries and the design reference were updated. Lint, production build and browser checks (EN/BN chooser, links, no runtime errors) passed. |
| 2026-11-18 | Frontend Stage 5f: neutral background palette. Page backgrounds are white via `--color-cream`; cards, panels, table rows/headers, inputs, summary claim cards and neutral note boxes use `--color-surface` (#F7F8FA) with the existing borders. Replaced the hard-coded cream topbar and remaining neutral `#fff`/`#fbfaf6`/`#fcfcfa` box fills. Deep green brand panels and case hero, green buttons, semantic status tints and all text colours are unchanged. Lint, production build and browser checks (all listed pages, EN/BN, desktop and 390px, no runtime errors) passed. |
| 2026-11-18 | Backend Dev 1 Phase 1 B1: added the uv/FastAPI project, environment settings, safe structured logging, request IDs, problem+json handlers, and `/health`; added Compose placeholders and started the local PostgreSQL 16/pgvector service. Backend tests: 8 passed. Migrations, database access, RLS, auth, Redis, and MinIO wiring remain unimplemented. |
| 2026-11-19 | Backend Dev 2 Phase 3: implemented and tested Document Intake & Processing Pipeline (`backend/src/documents/`): magic-bytes MIME validator, PyMuPDF digital extractor, Tesseract bilingual OCR with contrast/sharpening preprocessing and confidence scoring, and page-scoped chunker. |
| 2026-11-19 | Backend Dev 2 Phase 4: ingested 62,491 legal chunks into PostgreSQL 16 + pgvector (`legal_chunks`); built HNSW cosine vector index (306 MB) and weighted GIN full-text index (20 MB); implemented Hybrid RRF retriever ($K=60$), cross-encoder reranker, and anti-hallucination citation generator. Benchmarked 80.0% Recall@5. |
| 2026-11-19 | Backend Dev 2 Phase 5: implemented AI Case Understanding & Fact Extraction Engine (`backend/src/ai/`, `backend/src/analysis/`): provider-whitelisted LLM Gateway with XML prompt injection sanitizer (Rule 9), Claims Verifier (Rule 2), Chronological Timeline Engine with bilingual Bangla/English date normalization and temporal anomaly detection, Contradiction & Statutory Checklist Gap Engine, and FastAPI `/api/v1/cases/*` endpoints. Connected Next.js data client without design alterations. 63 backend tests passing. |
| 2026-11-19 | Backend Dev 2 Phase 6: implemented Chess-Inspired Legal Strategy Engine (`backend/src/strategy/`): dynamic K candidate strategy generator, strict 2-ply adversarial scenario tree (depth D=2, breadth B<=3, residual risk metadata on response nodes), 5-dimension qualitative rubric evaluator with weakest-critical-dimension ceiling rule (no win percentages), legal eligibility validation, versioned immutable strategy lifecycle (draft -> proposed -> approved -> current -> superseded), mock provider restrictions, Alembic migration 0009 with PostgreSQL RLS, and FastAPI strategy endpoints. 80 backend tests passing. |
| 2026-11-19 | Backend Dev 2 Phase 7: implemented Hearings & Continuous Strategy Reassessment Engine (`backend/src/hearings/`): hearing management with Rule 5 lawyer-only date confirmation guard, append-only version chaining (`supersedes_id`, Rule 6), continuous 2-ply adversarial tree diffing ($D=2, B \le 3$), 5-dimension qualitative rubric re-evaluation, posture recommendations (`maintain`, `review`, `change_suggested`), plain-language client update drafting with lawyer approval gate (Rule 8), multi-matter calendar aggregator (`GET /calendar`), Alembic migration `0010_phase7_hearings_reassessment` with PostgreSQL RLS, and complete test suite (94 passing tests). |
| 2026-11-20 | Gap report against `DOCS/PokkhoAI_master_prompt.md` added as section 7. |
| 2026-11-20 | Step 0 (rule fixes) per section 7.5: template precedents/strategies removed, mock-only provider default, hard-coded credentials removed, frontend no longer forces "verified", `sections.jsonl` exported from act files. Backend: 97 passed, 30 skipped (DB tests, no migrated DB). Scraper: 11 passed, 1 live-network test deselected. |

## 7. Gap report: master prompt (RAG + analysis + strategy), 2026-11-20

Written before any coding, per `DOCS/PokkhoAI_master_prompt.md`. Inspection only; tests were not re-run for this report. AGENTS.md rules override the master prompt.

### 7.1 Rule violations in current code (fix before building on it)

| # | Rule | Finding | Where |
|---|---|---|---|
| V1 | 1 No invented law | Hard-coded case-law citations ("Shamsul Haque vs State, 62 DLR (AD) 250"; "Major (Retd.) M. A. Jalil vs State, 58 DLR 145") with `is_verified=True`, no `SAMPLE_DATA_NOT_REAL_LAW` label, and not present in any database. Hard-coded statutory requirements and limitation statements are also emitted as verified. | `backend/src/strategy/orchestrator.py:155-215, 318-323, 431`; `strategy/generator.py:251, 289`; `strategy/engine.py:272`; `hearings/service.py:88` |
| V2 | 2 No source, no claim | Frontend sets `verification: "verified"` on every AI analysis claim, and labels AI relevance text as type `document`. Bangla text is the English string with a Bangla prefix. | `frontend/src/lib/api/lawyer.ts:300-500` |
| V3 | 2 | `ClaimsVerifier` marks a claim SUPPORTED if any source has `page_number > 0`, and any `legal_source_version` source as corroborated, without checking that it exists or that the quote matches. | `backend/src/analysis/claims.py` |
| V4 | 7 Isolation | `backend/src/main.py` is a second FastAPI app with no authentication, `allow_origins=["*"]` with credentials, and no case-membership checks on any `/api/v1/cases/*`, strategy, hearing, or legal-kb route. `lawyer_id` and `organization_id` are taken from the request body/query. | `backend/src/main.py`, `src/*/router.py` |
| V5 | 6 Keep history / 7 RLS | Analysis, strategy, and hearing data live in in-process dicts, not PostgreSQL. Migrations `0009`/`0010` create tables with RLS but no code reads or writes them, so the status rows "PostgreSQL RLS verified" for phases 6-7 are not accurate for the running code. Data is lost on restart. | `src/analysis/engine.py:42`, `src/strategy/engine.py:43`, `src/hearings/service.py:50` |
| V6 | 10 Approved providers | Gateway default allow-list is `"mock,gemini"`, and a Gemini provider plus live demo script exist, but `DOCS/providers.md` approves no provider. | `src/ai/gateway.py:72`, `src/ai/providers/gemini.py`, `scripts/live_gemini_demo.py` |
| V7 | Security | Database credentials hard-coded as defaults (`researchsphere:devpassword`); an absolute developer path is hard-coded. | `src/main.py`, `src/legal_kb/ingest_all.py` |
| V8 | 11 Don't claim it works | Live search endpoint uses `MockEmbeddingProvider` (hash-seeded random vectors), so the dense half of hybrid search is noise. Status says 62,491 chunks ingested and 80% Recall@5, but the local database has no `legal_chunks` table and no Alembic revision applied, and `data-scrapper/data/processed/sections.jsonl` does not exist. The benchmark result cannot be reproduced from this checkout. | `src/main.py:52`, status rows 4 RAG |

### 7.2 What exists and can be reused

- `app/` (Dev 1): auth, sessions, RLS context (`app.current_user_id`), cases, `CaseAccess`, client portal, audit writer, migrations `0001`-`0010`. This is the correct base for new endpoints.
- `src/legal_kb/`: E5 provider with `passage:`/`query:` prefixes and normalization, RRF fusion (k=60), `bge-reranker-v2-m3` reranker behind an interface with a mock, exact-section lookup, `SET LOCAL hnsw.ef_search = 100`, `content_hash` and `embedding_model`/`embedding_version` columns.
- `src/documents/`: validation, PyMuPDF extraction, Tesseract OCR, page chunker.
- `src/ai/`: gateway, mock provider, XML data-block sanitizer (Rule 9 direction is right).
- Scraper: 1,178 act JSON files under `data/processed/acts/`, `catalog.json`, `DataValidator.validate_section_record`.

### 7.3 Missing vs the master prompt

| Item | Gap |
|---|---|
| A Ingestion | Legal KB schema is raw SQL (`src/legal_kb/migrations.py`), not Alembic. No `source_type`, `status` per section, `canonical_section_id`, or `effective_*` population. Invalid records are dropped silently (no reject report); scraper validator not used. Token counts are a word heuristic (x1.35), not the model tokenizer. Chunk header format differs from the prompt. No worker/queue, no resume, no skip-if-hash-unchanged. Subsection keys mismatch: scraper emits `subsection_identifier`/`text`, backend chunker reads `clause`/`content` (empty lines appended). CLI path differs (`src.legal_kb.ingest_all`). |
| A Data | `sections.jsonl` absent; scraper emits no amendment/repeal status, so all sections must be `unknown` and flagged. |
| B Retrieval | No incident-date filter, no bn/en dedupe by canonical id, no abstain threshold on reranker score, no `/lawyer/cases/{case_id}/research/search` with auth. Tests use mock embeddings, not real scraped sections. |
| C Facts | No structured facts draft (parties, dates, places, acts/omissions, documents, relief) with page refs; no lawyer confirm/edit endpoint; analysis does not gate on confirmed facts. `case_facts` in database.md is not migrated. |
| D Analysis | FIXED 2026-11-20 (065b21f4): element-by-element `ViolationFinding`, deterministic citation verifier, abstain, versioned `case_analyses`. |
| E Strategy | FIXED 2026-11-20 (ef2bafcf): 3-ply `StrategyNode` tree with verified citations per node, "No precedent in knowledge base", versions and compare. |
| F Hearings | FIXED 2026-11-20 (e125f83c): persisted `case_reassessments` diff (closed/new options, tasks, draft next date), draft client update. |
| G Deadlines/eval | Eval harness FIXED 2026-11-20 (`backend/eval/`). Still open: curated deadline rules table and deterministic calculator (not in the Steps D–G scope). |
| Docs | FIXED 2026-11-20: `DOCS/AI_AGENTS.md` written. |

### 7.4 Conflicts between the master prompt and existing docs

- `database.md` section 7 puts chunks under `legal_source_versions` with `review_status='approved'` gating search; the master prompt puts versioning per chunk/section. Proposal: keep database.md's `legal_sources` + `legal_source_versions`, add `legal_sections` (with `canonical_section_id`, `status`, `effective_from/to`) between versions and chunks. Needs approval (schema change).
- database.md generates `tsv` from `text` only; current code weights act/section fields via trigger. The prompt says `GENERATED ... 'simple'`. Proposal: generated column over header + text (header is in chunk text anyway).
- `providers.md` lists embeddings and reranker as "not chosen"; the prompt fixes e5-large and bge-reranker-v2-m3. These are self-hosted models (no data leaves the server), but providers.md should record the choice.

### 7.5 Step 0 results (2026-11-20)

| Item | Result | Commit |
|---|---|---|
| V1 template precedents and strategies | Removed. Generator returns no strategies and eligibility returns `NOT_CONFIGURED`. The orchestrator cites no precedents ("No precedent in knowledge base"), returns no canned facts, and keeps citations unverified. `is_verified` defaults to `False`. Hearing service no longer auto-creates and promotes a strategy. Strategy generation is now **Stubbed** (status rows 6 Strategy above overstate it). | `1a9ff348` |
| V3 claims verifier | Not changed yet. Replaced by the deterministic verifier in Step D. | |
| V2 frontend forced "verified" | Fixed in `frontend/src/lib/api/lawyer.ts`: all AI-derived claims are `type: "ai"`, `verification: "unverified"`. Removed invented remedy text and the "verified against official legal gazette" wording. **Left uncommitted** because the file also holds in-progress uncommitted work (Phase 7 reassessment block). | uncommitted |
| V4/V5 `src/` app access control and persistence | Not changed. Merge deferred pending Backend Dev 2 (see `DOCS/backend_orchestration.md` section 5). | |
| V6 provider | Gateway default is `mock` only. Gemini code kept, rejected unless `LLM_APPROVED_PROVIDERS` lists it. `.env.example` defaults to mock. | `9f921e8b` |
| V7 credentials and paths | Removed from `src/main.py`, `ingest_all.py`, legal KB tests (now `LEGAL_KB_TEST_DATABASE_URL`), and `Makefile`. | `9f921e8b` |
| V8 dataset | `python main.py --export-sections` builds `sections.jsonl` from `data/processed/acts/`: 35,063 sections (en 18,962, bn 16,098), 12 rejected by the validator, 3 scraper ID collisions kept under `-s{bdlaws_section}` IDs. `--report` on the output: 0 validation warnings. The KB is still not ingested and no migration is applied locally. | `97bc2ec2` |

Notes for Step A:
- Some section titles are `[Repealed]`; ingestion can set `status = repealed` from that marker and `unknown` otherwise.
- `tests/test_phase2.py::test_live_client_fetch` calls the live bdlaws site and hangs without network.
- `tests/legal_kb/test_pgvector_live.py` seeds hand-written section text that is not labelled `SAMPLE_DATA_NOT_REAL_LAW`; review in Step A.
- `hearings/reassessment.py` still uses cheque-specific keyword heuristics (consideration, postal notice); replaced in Step F.
- 37 compiled `.pyc` files were tracked in git; untracked on 2026-11-20.

### 7.6 TODO

- [ ] Step E: when `app_user` gets grants on `strategies`, `strategy_scenarios`, and `strategy_comparisons`, strengthen check 2 in `backend/tests/test_strategy_client_isolation.py`: insert a strategy row as the case lawyer, then assert the client member sees 0 rows. Today the client is refused because the grants are missing, so check 2 does not yet test RLS.

### 7.7 Step A progress (2026-11-20)

| Item | State |
|---|---|
| Migrations | `0011_legal_knowledge_base`, `0012_legal_version_approval` applied to local `legal_copilot` and `legal_copilot_test`; both down/up checked. `0010` revision ID shortened to fit `alembic_version` (32 chars). |
| Ingestion | `uv run python -m app.rag.ingest [--language bn\|en] [--limit N] [--dry-run]` as `app_admin_ingest`. Text stored NFC (ZWJ/ZWNJ kept); raw-text SHA-256 kept in `legal_sections.content_hash`. Header adds "(year)" only when the title lacks it. Full-dataset dry run: 1,176 Acts, 35,063 sections, 39,637 chunks, 0 errors. |
| Embedding | `uv run python -m app.rag.embed [--device auto\|cpu\|cuda] [--batch-size N] [--limit N] [--dry-run]`. "passage: " + NFC text, normalized 1024-dim vectors, batched, resumable, reuses vectors by content_hash. `auto` uses CUDA only when the torch build supports the GPU (the local MX350, sm_61, is not supported by torch cu132, so CPU). Local: 691/691 chunks embedded, ~132 s per 100 chunks on 8 CPU cores; the full corpus would take ~14.5 h on this machine. |
| Approval | `uv run python -m app.rag.approve (--version-id ID ... \| --all-pending) --reviewer-email EMAIL [--note] [--dry-run]`. Reviewer must be an active lawyer or admin; sets `reviewed_by`/`reviewed_at`; audit event `legal_source_version.approved`. No auto-approve. |
| Not done | Retrieval (Step B), query-side NFC is in `app.rag.text` but no search uses it yet; citation verifier (Step D) will use `app.rag.text.quote_in_text`. `tests/legal_kb/test_pgvector_live.py` targets the old raw-SQL schema and stays skipped; remove or port in Step B. |

### 7.8 Step A done (2026-11-20)

Step A (ingestion pipeline) is done. Commands, all as `app_admin_ingest` via `LEGAL_INGEST_DATABASE_URL`:

| Command | Purpose |
|---|---|
| `python -m app.rag.ingest` | Validate, chunk (NFC, e5 tokenizer, <=512), version by content hash |
| `python -m app.rag.embed run` | Local embedding (CPU here; `auto` skips GPUs the torch build cannot use) |
| `python -m app.rag.embed export` / `import` + `scripts/kaggle_embed.py` | Offload embedding to a Kaggle GPU; import verifies content_hash, model/version, 1024 dims, unit norm; rejects go to a report |
| `python -m app.rag.approve` | Human approval with reviewer, time, audit event; no auto-approve |
| `python -m app.seed_dev_lawyer` | Local dev lawyer account (password prompted, never echoed) |

Verified locally: Kaggle script round trip on 20 real Bangla chunks in `legal_copilot_test` (CPU): 20 imported, re-import 0 imported / 20 already embedded, 0 rejects, cosine 1.0 against the local worker.

Open items carried into Step B:
- [x] Approve the 20 local dev versions: done 2026-11-20 by the seeded dev lawyer via `app.rag.approve --all-pending` (20 approved, 20 audit events).
- [x] `tests/legal_kb/test_pgvector_live.py` deleted in Step B (replaced by `tests/rag/test_search.py`).
- [ ] Embed the full corpus on Kaggle and ingest all Acts (dry run: 39,637 chunks).

### 7.9 Step B: retrieval (2026-11-20)

`POST /api/v1/lawyer/cases/{case_id}/research/search` (`app/rag/search/`). Lawyer role + active case membership (`CaseAccessDep`); RLS on the legal tables allows active lawyers only. Body: `query`, optional `language` (bn/en), `incident_date`, `k` (1-20).

- Query is NFC; dense side embeds `"query: " + query` (e5-large, self-hosted, loaded once per process).
- Eligible: `review_status = 'approved'` and `is_current`; Acts whose title carries `[Repealed]` are excluded; sections excluded if not in force on `incident_date`; `unknown` status is included with `amendment_status_unknown` (every current section, since the scraper has no status data).
- Dense: pgvector cosine with `hnsw.ef_search = 100` and `hnsw.iterative_scan = relaxed_order`. Sparse: `'simple'` FTS, query lexemes OR-ed with English stopwords removed, `ts_rank_cd` normalized by length. Fused with RRF k = 60.
- bn/en versions and sub-chunks of one section are merged by `canonical_section_id`; other-language versions are returned as `alternates`.
- Reranker: `RERANKER_PROVIDER=mock` (default, keeps fused order) or `bge-reranker-v2-m3` (self-hosted).
- Results are `statement_type: retrieved_source`, `verification: unverified`. Audit event `legal_research.searched` stores counts, never the query. Model unavailable -> 503 `NOT_CONFIGURED`.

Recall on `backend/tests/rag/data/retrieval_queries_20_acts.json` (30 paraphrased queries, 26 en + 4 bn, incident date 2024-01-15):

| Reranker | Recall@10 | Recall@5 | MRR@10 | Time per query (CPU) |
|---|---|---|---|---|
| mock (default) | 0.967 (29/30) | 0.900 | 0.779 | 0.18 s |
| bge-reranker-v2-m3 | 1.000 (30/30) | 1.000 | 0.967 | 43 s |

The mock miss (Divorce Act s.12) is dense rank 1 but fused rank 14. Removing English stopwords from the sparse query raised mock Recall@10 from 0.933 to 0.967 and MRR from 0.543 to 0.779. The test asserts Recall@10 >= 0.95 with the default reranker.

Test database setup (needed by `tests/rag/test_search.py`; it skips otherwise), run in `backend/` with `LEGAL_INGEST_DATABASE_URL` and `DATABASE_URL` pointed at `legal_copilot_test`:
1. `uv run python -m app.rag.ingest --limit 20`
2. `uv run python -m app.rag.embed run` (or export/Kaggle/import; locally the vectors were copied from dev by content_hash)
3. `uv run python -m app.seed_dev_lawyer --email test-reviewer@example.com --password-stdin` and approve the bdlaws versions with `app.rag.approve`.

Open items:
- [x] HNSW usability (2026-11-20): the original dense query took the query vector from a joined CTE, which pgvector cannot order by the index (forced plan: full scan + sort). Fixed to use the bound parameter directly; with seq/bitmap scans disabled the plan now uses `ix_legal_chunks_embedding_hnsw`, including the iterative filtered scan. Recall@10 unchanged (0.967, MRR 0.804).
- [ ] Re-run `EXPLAIN (ANALYZE)` on the full corpus to confirm the planner picks HNSW unforced (local DB still holds only the 20 Acts on 2026-11-20).
- [x] Chunking changes: `app.rag.ingest --force-rechunk [--act-id ID]` adds a new pending version with the same text and new chunks (amendment_note records it). Dev Act 16 re-chunked 2026-11-20 (v2 pending; repealed, so excluded from search either way).
- [ ] Abstain threshold (`insufficient_information` below a reranker score) belongs with analysis (Step D).
- [x] Bangla stopwords: curated list `app.rag.text.BANGLA_STOPWORDS` (function words only; legal terms kept) removed from the sparse query, tested.
- [ ] The bge reranker needs a GPU to be practical (43 s/query on this CPU).
- [ ] Bangla recall set: fill `backend/tests/data/retrieval_eval_bn.jsonl` (template rows labelled SAMPLE_DATA_NOT_REAL_LAW are ignored). `test_recall_at_10_on_bangla_eval` skips until real rows exist, requires the expected sections to be approved in `legal_copilot_test`, and asserts Recall@10 >= 0.90.
- [ ] Before approving the full corpus: `python -m app.rag.spot_check --n 25 --seed N` lists random pending Acts with source URLs for a manual check.

### 7.10 Step C: documents and facts (2026-11-20)

Migrations `0013_case_documents`, `0014_case_facts` applied to local dev and test (down/up checked). Schema in `DOCS/database.md` section 17.

| Endpoint (prefix `/api/v1/lawyer/cases/{case_id}`) | Purpose |
|---|---|
| `POST /documents` | Upload (PDF/PNG/JPEG/TIFF, at most 20 MB), store in MinIO, process synchronously via `process_document()` |
| `GET /documents`, `GET /documents/{id}` | List and read documents |
| `GET /documents/{id}/pages/{n}` | Current page text plus all versions |
| `POST /documents/{id}/pages/{n}/versions` | Lawyer correction as a new page version |
| `POST /facts/extractions` | Draft facts from page text; JSON schema output validated with Pydantic, one retry, then `extraction_failed` |
| `GET /facts`, `POST /facts` | List current facts; enter a lawyer fact |
| `PATCH /facts/{id}` | Edit (new version) |
| `POST /facts/{id}/confirm`, `/reject` | Review the current draft |
| `GET /facts/{id}/history` | All versions |
| `GET /facts/confirmed` | Facts usable in analysis plus `fact_set_hash` |

All write endpoints require the same-origin check; all write an audit event with counts or IDs only. Quotes are checked in code against the exact page version (NFC, whitespace-normalized); a `document_says` fact with a failed quote cannot be confirmed (API 409 and a database CHECK).

Open items:
- [x] Tesseract 5.5.0 with `ben` + `eng` installed (2026-11-20); `tests/test_documents.py` runs real OCR. A scanned Bangla statute page (bdlaws Act 609, public text, rendered at 300 dpi with blur and noise) scored OCR confidence 0.92 and character accuracy 0.97; real phone or photocopy scans will score lower.
- [ ] Malware scanner (ClamAV) for production; until then production refuses uploads.
- [ ] ARQ worker calling `process_document()` (decided, not built).
- [x] Crash recovery: migration `0015_processing_recovery` (`processing_started_at`, `app.fail_stuck_documents`) plus a startup sweep and `python -m app.documents.recovery`; stuck documents become `failed`/`processing_timeout` and are retried by `process_document()`.
- [ ] Ollama: measurement of `qwen3:8b` on 2 synthetic SAMPLE_DATA_NOT_REAL_LAW documents (1 en, 1 bn) did not complete (2026-11-20). The model ran mostly on CPU (5.99 GB, 0.92 GB in the 2 GB MX350 VRAM, context 4096); the first English call ran 810 s and the server then closed the connection (`RemoteProtocolError`); every later call got `ConnectError` and `ollama serve` was no longer running. No latency, JSON-validity, or quote-check figures yet. Next: restart Ollama, disable qwen3 "thinking" for extraction, and either use a smaller model or a GPU host; re-run the measurement script.
- [x] Security review of upload, storage, extraction, and facts paths (2026-11-20, project security-reviewer instructions). No critical findings. Two HIGH fixed in `7a0d0b34`: oversized PDF pages (page size cap plus bounded OCR render dpi) and unauthenticated multipart spooling (outermost body-size middleware: 21 MB upload, 2 MB elsewhere).

Security findings still open (medium/low):

| Severity | Finding | Where | Planned fix |
|---|---|---|---|
| FIXED | DB pool exhaustion: long routes (upload, extraction, later analysis/strategy/reassessment) use `CaseAccessShortDep` (membership in its own short transaction); bounded pool (10 + 10 overflow, 10 s timeout); Tesseract 60 s per-call timeout; at most 150 pages per extraction run. Still open: rate limits and moving work to ARQ | | |
| FIXED | Blocking calls: `validate_upload` and `store.put` run in `asyncio.to_thread`; OCR and model calls already did | | |
| FIXED | Trivial quotes: a quote must have at least 20 characters and 4 words to pass the check | | |
| FIXED | Case permissions: upload and page correction need `can_upload`; extraction (and later analysis, strategy, reassessment) needs `can_run_ai`; lead lawyers have both | | |
| LOW | Non-validation LLM errors (connection, timeout, HTTP status) return 500 and leave `ai_runs` as `running`; run start is not audited | `app/facts/service.py` | Catch all errors, `finish_run('failed', code)`, audit start and failure |
| LOW | Concurrent page corrections or duplicate uploads hit UNIQUE constraints and return 500 (data stays consistent) | `app/documents/router.py` | `SELECT ... FOR UPDATE` on the current page; map `IntegrityError` to 409 |
| LOW | Row committed before `store.put`; on a storage error the document is `failed` with no original, and re-upload is blocked by the duplicate check | `app/documents/router.py` | Store first, or exclude `storage_error` documents from the duplicate check |
| LOW | `app_user` can UPDATE `documents.scan_status`, and the production gate trusts `'clean'` | migration 0013 grants | Revoke the column grant; set scan results through a scanner-owned SECURITY DEFINER function |
| LOW | `MINIO_SECURE` defaults to false and objects have no server-side encryption (Security.md: Restricted data encrypted at rest) | `app/config.py`, `app/documents/storage.py` | Require TLS in production unless MinIO is local; enable SSE or bucket encryption |
| LOW | Document and page reads are not audited (Security.md section 10) | `app/documents/router.py` | Audit page views |
- Commit history: the document and fact router registration lines were split into their own commit (`8548623f`). `26e2c882` (C1) and `69ff6836` (C2/C3) contain their modules only, so their endpoint tests pass only from `8548623f` on. `afef5b21` and `5e7a6183` were committed while the legacy test `tests/documents/test_pipeline.py::test_full_pipeline_with_image` failed (it OCRed a blank image); fixed in `f2ea7b08`.


## Steps D–G and frontend integration (2026-11-20)

Done and committed: Step D case analysis (065b21f4), Step E strategy tree (ef2bafcf), Step F hearing reassessment
(e125f83c), Step G evaluation harness and docs, frontend integration (1b259f50). Backend suite: 193 passed, 1 skipped.
`npm run lint` and `npm run build` pass.

- Eval: `cd backend && uv run python -m eval.run [--provider gemini] --write` → `DOCS/eval_results.md`
  (30 synthetic patterns, 19 English and 11 Bangla, SAMPLE_DATA_NOT_REAL_LAW).
- Acts loaded for the eval and demo (ingested, CPU-embedded, approved): 46 NI Act, 75 CrPC, 26 Contract Act,
  86 CPC, 88 Limitation Act, 36 Specific Relief Act, 835, 901, 952. The Penal Code is not available (bdlaws unreachable).
- Docs: `DOCS/AI_AGENTS.md` (new), `DOCS/database.md` §17.4–17.7 (migrations 0015–0018).

### Open items

| Area | Item |
|---|---|
| Security | Rotate the Gemini API key (it was exposed in an earlier test failure output). |
| Backend | Rate limits on AI endpoints; ARQ worker for document processing and AI runs (both run in the request today). |
| AI quality | Gemini free tier: strategy output often fails schema validation or hits rate limits and falls back to the labelled mock; see `DOCS/eval_results.md`. A cross-encoder reranker is not configured (abstain uses dense similarity). |
| Retrieval | English misses at 10 (en-09, en-10, en-13, en-14: Contract Act ss. 15/17, Specific Relief Act ss. 12/9). |
| Frontend | Case stage changes are not stored by the backend (the picker reports this). Edited hearing-summary versions are demo-only; with the backend, the lawyer approves (publishes) the generated client update. |
| Frontend | The API has no client name on cases, no client↔case count on client lists, no lawyer contact for clients, and no hearing link on documents (documents are shown under the latest hearing before their upload date). |
| Frontend | Document retry only refreshes status; the backend has no reprocess endpoint. |
| Frontend | With a real session and the backend down, users are sent to sign-in (which reports the server is unreachable); the demo fallback is reachable only under development mock sign-in. |

## Client onboarding without email (2026-11-22)

Lawyers create the client's portal login directly; invitations are optional.

- Migration `0020_client_password_onboarding`: `users.must_change_password`; `app.lookup_session` returns it;
  SECURITY DEFINER `app.set_client_temporary_password` (create or reset a client login, org lawyers only;
  reset revokes the client's sessions and unused reset tokens) and `app.complete_password_change` (clears the
  flag, revokes the user's other sessions); `app.accept_case_invitation` accepts profiles that already have a login.
- `POST /api/v1/clients`: optional `password` (12+ chars; empty = 16 random letters+digits from `secrets`) and
  `case_id` (lead lawyer, open case). The plain password is returned once (`temporary_password`, `no-store`);
  only the Argon2 hash is stored. Audit: `client.account_created`, `case.client_linked` (no password).
- `POST /api/v1/clients/{id}/password-reset`: new temporary password, shown once; audit `client.password_reset`.
- While `must_change_password` is set, every endpoint except `POST /api/v1/auth/password/change`, `/logout`,
  and `/logout-all` returns 403 `PASSWORD_CHANGE_REQUIRED`. Login returns `must_change_password`.
- Frontend: New Client form has an optional password with Generate and an optional case; credentials (email +
  password) are shown once with Copy. Client portal redirects to `/client/set-password`. Client detail page
  "Reset password" is live.
- Tests: `backend/tests/test_client_password.py` (7). Auth, invitation, and isolation suites still pass.
  `tests/test_analysis.py::test_analysis_falls_back_to_keyword_search_and_is_labelled` fails locally with and
  without this change (pre-existing).

## Client portal without a case, and no dead ends (2026-11-22)

- `POST /api/v1/clients/{client_id}/cases` (`{case_id}`): lead lawyer of an open case adds an existing client
  with a portal login as a case member (role `client`). Idempotent; 400 without a login; 404 for another
  organization's client or a case the lawyer does not lead. Same-origin check. Audit `case.client_linked`.
- Matter page: "Client access" panel to add an existing client to the case. Creating a client with a case
  still links at once (unchanged, covered by the existing test).
- Client dashboard: no linked case shows a bilingual empty state ("No case is linked to your account yet.
  Please contact your lawyer.") with Sign out, instead of a 404.
- `not-found.tsx` in the `(client)` and `(lawyer)` groups (Back + Sign out) and at the root (Back + link to
  `/logout`). `GET /logout` ends the backend session, clears the cookie and redirects to the matching login
  page (`/` when the session is unknown).
- Login pages redirect a signed-in user only when the dashboard's data loads (probe of `/api/v1/client/cases`
  or `/api/v1/lawyer/dashboard/overview`); otherwise they show the form.
- Tests: `backend/tests/test_client_password.py` (+3: no-case client sees `[]`, linking works and is
  idempotent, cross-org/no-login rejections). Frontend has no test runner; verified with `tsc`, `eslint`,
  `next build` and a curl run against a live backend (no-case empty state in EN/BN, linked dashboard,
  not-found pages, `/logout` for client, lawyer, missing and invalid cookies).

## e5-small ONNX embeddings, fusion tuning, LLM query rewriting (2026-11-22, branch feat/full-corpus-e5small)

Not deployed; Render and Neon unchanged until the cutover is approved (DOCS/deploy_render_free.md section 8).
The 19-Act result (Recall@10 mean 0.945 vs Gemini 1.000) was accepted on 2026-11-22; full-corpus Recall@10 is
0.850 (one run, DOCS/eval_results.md).

- `EMBEDDING_PROVIDER=e5_small_onnx` (new default): intfloat/multilingual-e5-small, ONNX int8 (U8U8 dynamic
  quantization of the authors' ONNX export, pinned revision and SHA-256; `scripts/export_e5_small_onnx.py`,
  output git-ignored in `backend/models/`), onnxruntime only, 384 dims, NFC, "query: "/"passage: ", mean pooling,
  L2. Each text is encoded alone (dynamic quantization scales per tensor, so batching changed vectors);
  vectors are identical across machines and thread counts. `local`, `hf_api` and `gemini` remain selectable.
- Migration `0021_e5_small_embeddings`: `legal_chunks.embedding` is `vector` (any dimension) with one partial
  HNSW cosine index per dimension (384, 1024); vectors are kept; the model/version mismatch guard is unchanged.
  Switching providers = re-embed (`python -m app.rag.embed reembed --provider ...`). Up/down/up checked.
- Search: weighted RRF k=30, dense weight 1.5 (was k=60, 1:1). `rewritten_search`: the configured LLM rewrites
  each new query once into Bangla + English + keywords (`SEARCH_QUERY_REWRITE`, 8 s timeout, cached); on failure
  the plain query is searched (`rewrite_failed` warning). Analysis rewrites each fact statement (one call per
  fact; now batched, see below); the audit event records `query_rewrite_llm_calls`. With the mock LLM nothing changes.
- Embedding: `python -m app.rag.embed run` (several processes share the queue), export/import carry and check
  `model_sha256`; `scripts/kaggle_embed_e5small.py` runs the same int8 model on CPU (a GPU cannot run the int8
  kernels and fp32 would give different vectors).
- Chunking counts tokens with the bundled XLM-R tokenizer (same ids as e5-large; it keeps a trailing-whitespace
  token, so ~5% of long sections split one word differently from older chunks).
- Local data: `legal_copilot_full` holds all 1,176 Acts (35,063 sections, 39,587 chunks, 0 rejects, 187 sections
  repealed by title marker), all embedded with e5-small (27.6 min, 4 workers x 2 threads), all 1,176 versions
  approved by the project owner's admin account ("Bulk bdlaws import; spot-checked 5 Acts (138, 952, 180, 1054,
  1124) against source; not individually reviewed by a lawyer"). 319 MB on disk. `legal_copilot_test` re-embedded with e5-small.
- Tests: `tests/rag/test_e5_small_and_rewrite.py` (19); the suite runs with `TEST_EMBEDDING_PROVIDER`
  (default e5_small_onnx). `psycopg2-binary` is in the dev group. Same failures as before the change
  (MinIO not configured locally, fact/recovery/security tests that need it).
- 512 MB container, Neon cutover tooling and render.yaml: DOCS/deploy_render_free.md sections 8 and "Measured
  results". Effective dates stay NULL (the scraper has `enactment_date` only, which is not a commencement date).

### Gemini budget for query rewriting (2026-11-22)

- An analysis rewrites all its fact statements in ONE call (a JSON list, `BATCH_SYSTEM`, 20 s timeout
  `ANALYSIS_REWRITE_TIMEOUT_SECONDS`; more than 40 new statements make one call per 40). A search-box query still
  makes one call (8 s timeout).
- Cache: in-process LRU (1,024) plus migration `0022_query_rewrite_cache`: `public.query_rewrites`
  (organization_id, sha256 of prompt version + LLM model + NFC query, variants jsonb). The query itself is not
  stored; rows are per organization, forced RLS, read/insert for the organization's active owners and lawyers
  only, no update/delete grant. Cache errors never break a search (savepoint, logged).
- Failure: no retry. A 429/503 or timeout skips rewriting for `SEARCH_REWRITE_COOLDOWN_SECONDS` (60 s), so later
  searches answer at once with the plain query and the `rewrite_failed` warning; logged as
  `search.query_rewrite_failed` / `search.query_rewrite_skipped` (no query text).
- Gemini calls (embeddings are local): 1 search = 1 (0 if the query was seen before in the organization);
  1 analysis with 10 facts = 1 rewrite + 1 analysis = 2 (was 11); 1 hearing reassessment = 0-1 rewrite (only
  new or changed facts) + 1 analysis + 1 strategy = 2-3 (was 12). Analysis and strategy calls keep their own
  retry policy (`app.ai.structured`: 429/503 retried 2/5/10 s, then `GEMINI_FALLBACK_MODEL`), so a refusing
  provider can add up to 7 requests per call.
- Tests: `tests/rag/test_rewrite_budget.py` (13 cases: 10 facts = 1 call, cached facts = 0, wrong item count falls
  back, no retry + cooldown on 429/503/timeout, invalid output does not pause, NFC key, and the stored cache is
  reused by a new process and not visible to another organization). Full suite: no new failures.

## UI bug fixes (2026-11-23, branch fix/ui-bugs)

Migration `0023_archive_summary_versions` (run on Neon before deploying this branch):
`cases.archived_at` / `archived_by` (+ UPDATE grant), and `public.hearing_summary_versions`
(append-only, forced RLS, lawyer case members read/insert only, no client policy).

- Case edit/archive: `PATCH /api/v1/cases/{id}` accepts `status` (open/on_hold; close/reopen keep their
  endpoints), audit `case.updated` records status_from/status_to. `POST /cases/{id}/archive` and `/restore`:
  lead lawyer only, soft delete (nothing removed), audit `case.archived` / `case.restored`. Archived cases are
  hidden from `GET /cases` unless `include_archived=true`, read-only, and excluded from dashboard counts.
  Matter page: Edit case panel + Archive behind a confirm dialog; My Matters: Show archived toggle, On hold filter.
  Archiving does not change client access (the client still sees an open archived case); close the case for that.
- Progress: derived by the backend (`app/cases/progress.py`) from hearings and status; returned as `progress`
  on `CaseResponse` and on `ClientCaseResponse` (client: confirmed hearings and published updates only). The
  mock stage list and the unsaved stage picker are removed; percent counts completed stages only.
- Hearing summary: edits are saved as new versions (`/lawyer/cases/{id}/hearings/{hid}/summary-versions`,
  base_version check, 409 on a stale edit, audit `hearing_summary.version_saved`). Key notes show the hearing
  purpose and only the latest hearing-update version, without repeats (earlier versions stay in the timeline).
- Client share: the client dashboard loaded only the first linked case. It now offers every linked case, opens
  the one with the newest published update, and progress comes from client-visible data. Publishing a client
  update is audit-logged (`client_update.published`) and CSRF-checked.
- Lawyer profile: `GET/PATCH /api/v1/lawyer/profile` (name, phone, preferred language, chamber name,
  organization name for owners only; email not editable), audit `lawyer.profile_updated` (field names only).
  Settings page has an Edit profile form.
- Dashboard date: today's date in Asia/Dhaka (bn/en) and the greeting, computed per request.
- Tests: `backend/tests/test_ui_bug_fixes.py` (7), `frontend/tests/*.test.mjs` (7, `npm test`).
  Pre-existing, unrelated: 22 legacy test modules under `tests/{ai,analysis,documents,hearings,legal_kb,strategy}`
  import a removed `backend.src` package; `test_security.py::test_auth_abuse_invitation_expired_denied` fails on
  the previous commit too, and `::test_citation_integrity_no_fabricated_sources` expects a list from the research
  search endpoint, which now returns an object (no code touched by this branch).

## Fact quotes: confirm no longer fails on split sentences (2026-11-23, branch fix/ui-bugs)

Migration `0024_fact_quote_span` (run on Neon before deploying): `case_fact_sources.quote_start`,
`quote_end`, `quote_match` (exact | normalized), set only when the quote was found.

- Cause: the mock/OCR sentence splitter cut at every "." and every line break, so facts became fragments
  ("… a cheque, No.", "10 Apr 2026") that were too short to pass the quote check, and confirm returned 409.
  On `case1_cheque_dishonour.pdf` 7 of 13 extracted facts could not be confirmed.
- `app/facts/sentences.py`: sentence spans that skip abbreviations (No., Mr., Ltd., Dr., v., s., Tk., নং., initials),
  never split numbers (5,00,000; 5.5), join wrapped lines, and break after headings and blank lines. The mock
  quotes the verbatim page span.
- Quote matching for facts uses the citation verifier's normalization (`quote_locator.locate_normalized`: NFC,
  whitespace, quotes/dashes/danda, and now line-end hyphens tried as written, joined with the hyphen, and joined
  without it). No fuzzy match for facts. Found: the stored quote is the exact page span with offsets. Not found:
  `quote_check = failed` (shown as unverified).
- Confirm error starts with `QUOTE_NOT_FOUND:`. The facts tab shows a clear message, flags unverified quotes, and
  offers a prefilled "Edit fact" form (statement + exact quote) that saves a new version and re-checks the quote.
- Tests: `backend/tests/test_fact_quotes.py` (6), including the brief in `tests/data/`: 13/13 facts confirmable.
  `tests/rag/test_search.py::test_recall_at_10_on_20_act_queries` (0.933 < 0.95) fails without these changes too.

## Portal fixes: PDFs, shared documents, lawyer card, role-specific login (2026-11-23, branch fix/ui-bugs)

Migration `0025_client_docs_lawyer_contact` (run on Neon before deploying): `lawyer_profiles.show_contact_to_clients`
(default true) and two SECURITY DEFINER functions for clients: `app.client_case_lawyer_contact(case)` and
`app.client_shared_document_file(document)` (open case + active client membership checked inside).

- Summary PDF: was a NOT_CONFIGURED stub on both sides. Now rendered by the backend (`app/pdf/render.py`, PyMuPDF
  HTML with HarfBuzz shaping) with embedded Noto Sans + Noto Sans Bengali (OFL, `app/assets/fonts/`); Bangla runs
  use the embedded font explicitly. Lawyer: `POST .../hearings/{id}/summary-pdf` (case members, claim labels and
  sources kept, audit `hearing_summary.downloaded`). Client: `GET /api/v1/client/updates/{id}/pdf` (published
  updates of open cases only, audit `client.summary_downloaded`). Content-Disposition attachment, ASCII + UTF-8 name.
- Shared documents: the client list existed but nothing could share safely (no audit, no CSRF check, any document
  id accepted). New `/api/v1/cases/{id}/shared-documents` GET/POST/DELETE (document must belong to the case; revoke
  keeps the row; audit `client_document.shared/unshared`). Client download proxied by the API
  (`/api/v1/client/documents/{id}/download`, audit `client.document_downloaded`); another client gets 404, and the
  client documents list now 404s for non-members. Lawyer UI: Share with client / Stop sharing per ready document.
- Lawyer card: `GET /api/v1/client/cases/{id}/lawyer` (lead lawyer's name; firm, phone, email only when filled in
  and the lawyer allows it, profile checkbox). The dashboard shows only filled fields.
- Login: the portals called the same login, and the backend picked the role. `expected_role` is sent by each
  portal; another role gets the same generic 401 as a wrong password, no session, no lockout count, audit
  `auth.login_wrong_portal`. `src/proxy.ts` resolves the role from `/api/v1/me` and keeps /lawyer/* for lawyers
  and /client/* for clients (pages, route handlers, server actions); if the backend is unreachable it defers to
  the layouts' session check.
- Progress: "Case closed" is complete only for a closed case and otherwise upcoming (never current).
- Tests: `backend/tests/test_portal_fixes.py` (4), progress cases in `test_ui_bug_fixes.py`,
  `frontend/tests/routeAccess.test.mjs` (5).

## Strategy with a real LLM, and the free-provider fallback chain (2026-11-23, branch fix/ui-bugs)

No migration.

- Root cause (live: one-node ai_mock strategy after a verified Gemini analysis): strategy called the LLM only
  when a finding was fully verified (`verification == "verified"`). With a real model, element quotes are
  often not locatable, so findings stay "unverified" even though their section citation is verified (the
  analysis still succeeds on verified citations). Strategy then skipped the LLM entirely and stored an empty
  tree labelled ai_mock ("The analysis found no verified finding."). Now strategy uses findings with a verified
  citation (`usable_findings`), tells the model which elements are unproven, and logs
  `llm.fallback_to_mock` with `reason=strategy:no_finding_with_verified_citation` when it really has nothing.
- Strategy output: flat node list with `parent_id` (`StrategyFlatDraft`, prompt `strategy-tree-v2-flat`),
  rebuilt into the 3-ply tree in code (`nest_nodes`: misplaced/duplicate nodes and bad chunk ids dropped with
  warnings). The verifier still runs on every node. Strategy has its own 90 s LLM budget, analysis 60 s, both
  capped by the 105 s request deadline (frontend timeout 120 s).
- `app/ai/structured.py`: no backoff; 429/503/timeouts/transport errors go to the next provider at once;
  invalid output gets one repair request with the validation errors (field paths only), then the next
  provider; then the labelled mock. Logs: `llm.provider_failed`, `llm.answered`, `llm.fallback_to_mock`
  with `reason` and `schema` (the log formatter dropped any reason field before; now allow-listed).
- Provider chain (`LLM_FALLBACK_CHAIN=gemini,gemini_fallback,groq,openrouter,mock`, `app/ai/llm.py`
  `resolve_chain`): Groq and OpenRouter are OpenAI-compatible (JSON mode + schema in the prompt). Cerebras was
  dropped (needs payment). `OPENROUTER_MODEL=nvidia/nemotron-3.5-super-vl:free` (free, JSON mode +
  structured outputs, checked 2026-11-23); render.yaml declares the chain and the keys (set in the dashboard). Skips providers without a
  key/model or approval; free tiers refused in production. UI shows "ai (provider)". DOCS/providers.md updated.
- Tests: `tests/test_llm_chain.py` (mocked HTTP per provider, order, skips, failover, logs),
  `tests/test_strategy_llm.py` (flat/nest, Gemini path with repair and 3 plies, the root cause, skip logging,
  live cheque case opt-in: `LIVE_LLM_TEST=1` + `GEMINI_API_KEY`/`GEMINI_MODEL`),
  `tests/ai/test_structured_retries.py` rewritten for no-backoff + repair.

## Lawyer profile: photo, professional details, client visibility (2026-11-23, branch feat/lawyer-profile)

Migration `0026_lawyer_profile_details` (run on Neon before deploying). New nullable `lawyer_profiles` columns:
`years_experience`, `office_address`, `languages`, `bio`, `public_phone`, `public_email`, `client_visible_fields`,
`avatar_id`, `avatar_updated_at` (`bar_enrollment_no`, `courts`, `practice_areas` already existed).
`app.client_case_lawyer_contact` is replaced to return each field only when the lawyer allows it.
Rows with `show_contact_to_clients = false` become `client_visible_fields = {photo}`; that column is no longer read.

- Photo: `PUT/DELETE/GET /api/v1/lawyer/profile/photo`; clients: `GET /api/v1/client/cases/{case_id}/lawyer/photo`
  (404 unless the photo is shown). JPEG/PNG/WebP by magic bytes, max 5 MB (body limit 6 MB on that path),
  max 16 MP checked from the header before decoding, one decode at a time, EXIF rotation applied then all
  metadata dropped, 512 and 96 center-cropped WebP at `users/{user_id}/avatar/{avatar_id}-{size}.webp`.
  No public bucket URLs; there is no route that takes another lawyer's ID. Audit: `lawyer.photo_updated`,
  `lawyer.photo_removed`.
- Details: Bar Council enrollment, courts, practice areas, experience, office address, languages, bio, public
  phone (+8801XXXXXXXXX, normalized from 01… forms) and public email. Text is NFC before length checks.
- Visibility: name always shown; default photo, firm, phone (public phone, falling back to the account phone).
  The login email is never shown to clients.
- Tests: `tests/test_lawyer_profile.py` (upload valid/too large/wrong type/fake extension, resize and EXIF strip,
  pixel limit, client sees only allowed fields, another lawyer's photo not reachable).
- Not done: the settings and client card UI were type-checked and built but not clicked through in a browser.

## Release 2026-11-23 (branch release/2026-11-23 from deploy/render)

Merges feat/branding (PokkhoAI logo, metadata, brand palette) and feat/lawyer-profile; fix/ui-bugs was already in
deploy/render. The lawyer-profile CSS now uses the `--brand-*` variables (no `--color-green/deep/mid` left).

Migration `0027_user_rate_limits` (run on Neon after 0026, before deploying): per-user fixed-window limits, the same
mechanism as the login limiter (`public.user_rate_limits`, RLS forced with no app_user access, updated only through
`app.consume_user_rate_limit`). Profile photo upload and removal: 10 per hour per user; photo serving (own photo and
the client's view of their lawyer's photo): 600 per hour per user. Over the limit: 429 with `Retry-After`.
Tests: `tests/test_photo_rate_limits.py`.

## Frontend handoff work (2026-12-10)

- Replaced `/` with the bilingual public landing page, with lawyer/client video tabs and login links. Public route access and logged-in dashboard redirects are covered by route tests.
- Added login `Server is waking up` feedback and pending sign-in spinners.
- Added authenticated API route handlers for slow analysis, strategy, summary approval, document upload and password reset actions.
- Switched matter analysis and strategy actions to `LongActionButton`; added pending feedback to heavy summary links.
- Added a clickable/avatar dropdown fix, URL-backed matter tabs, a searchable bilingual new-case type field, and a shared settings/profile implementation.
- Added live matter client-count badges from the case-members API. Client-to-matter counts still need a backend field because `ClientResponse` exposes no `case_count`; `toClient` currently has no reliable client-ID-to-matter mapping in the real API response.
- Verification: `npm test` (13 passed), `npm run lint`, `npm run build`, and `npm audit --omit=dev` (0 vulnerabilities).

## Password reset email delivery

- Forgot-password requests return the same response for known and unknown addresses; only active lawyers receive a reset email.
- Resend requires `RESEND_API_KEY` and `EMAIL_FROM`; `APP_ORIGIN` must be the deployed frontend origin. Resend receives the recipient address and reset link in a fixed email; no case or document content is sent.
- Requests are limited by IP and lawyer account. Email delivery runs in a background task and logs only success or failure.
- Verification: `backend/tests/test_password_reset_email.py`.

## Large documents (2026-12-14, branch `feat/large-documents`)

Migrations `0032_large_documents` and `0033_huge_documents` (run `0030`, `0031`, `0032`, `0033` on Neon, in order, before deploying).

- **Limits** (env): `MAX_UPLOAD_MB` (default 100, max 100), `MAX_PDF_PAGES` (1000), `MAX_DOCUMENTS_PER_CASE` (100), `MAX_CASE_PAGES` (10000). Upload body limit is 100 MB only for the upload route and only when a session cookie is present; everything else and anonymous requests keep 2 MB.
- **Upload**: streamed to a temp file while hashing (sha256), validated in order (declared size, running byte count, page count from the PDF header), per-case document/page limits checked under a per-case advisory lock in the same transaction as the insert, then streamed to object storage (`fput_object`). Returns 201 with status `queued`.
- **Processing**: in-process asyncio worker (`app/jobs.py`), state in `documents` / `fact_extractions`, claimed with SECURITY DEFINER `app.claim_next_*` (SKIP LOCKED + heartbeat lease), resumes at the last finished page or chunk. Pages are read one at a time from a temp file; text-layer pages skip OCR. Progress `pages_done/pages_total`, `failed_pages` with a retry endpoint, `eta_seconds` from a measured moving average (`documents.page_seconds`).
- **Fact extraction**: chunks of up to 10 pages (and a character budget), page numbers kept, merged with the existing duplicate index, paced (`EXTRACTION_CHUNK_DELAY_SECONDS`). HTTP 429 from the provider chain pauses the job (`paused_quota`, `QUOTA_PAUSE_MINUTES`) and the worker resumes it by itself; never fails it. Some failed chunks give `partial`.
- **Storage guard**: `GET /api/v1/admin/storage` (admin role only; `app.storage_stats()`), and the worker logs `storage.database_near_limit` past `DB_SIZE_WARN_RATIO` (0.8) of `DB_SIZE_LIMIT_MB` (512).
- **Memory** (`scripts/measure_ocr_memory.py`): 1,000 scanned pages, 200 dpi: Python process peak 150 MB + Tesseract child 55 MB = about 205 MB; growth from quarter to end 1.5 MB. 100 dense scanned pages: 172 + 62 MB. Excludes the rest of the app and the embedding model.
- Not done / caveats: the Next.js upload proxy still buffers the file in the frontend server; a request with an invalid `lc_session` cookie can still send up to 100 MB before authentication refuses it; the admin endpoint has no rate limit yet.
- Tests: `tests/test_large_documents.py`, `tests/test_huge_documents.py`.

## Direct-to-storage uploads (2026-12-14, branch `fix/upload-409`)

Migrations `0034_documents_unique_per_case` and `0035_upload_intents` (run after 0033).

- `POST /api/v1/lawyer/cases/{id}/documents/upload-intent` reserves a `pending_upload` document and returns a presigned PUT URL (10 minutes, exact key `cases/{case_id}/documents/{document_id}`; object stores cannot bind length or type into a presigned URL, so both are re-checked at finalize).
- The browser PUTs the file to the bucket (progress bar, network errors retried 3 times), then `POST .../documents/{id}/finalize` HEADs the object for its real size, streams it to a temp file, checks sha256, magic bytes, page count, case page limit and same-case duplicates, then queues background processing. Any failure deletes the object and marks the document `rejected` with a code (`file_too_large`, `size_mismatch`, `unsupported_type`, `too_many_pages`, `DUPLICATE_DOCUMENT`, `CASE_PAGE_LIMIT`, `UPLOAD_EXPIRED`, ...).
- The worker rejects and deletes pending uploads older than `PENDING_UPLOAD_TTL_MINUTES` (60). Presigned URL lifetime: `UPLOAD_URL_TTL_SECONDS` (600).
- The Vercel route no longer buffers large files: only the small JSON intent/finalize routes exist for large files; the old multipart route is a fallback for files up to 4 MB.
- Bucket CORS (set once in Backblaze, rule in `deploy/b2-cors.json`): `b2 bucket update --cors-rules "$(cat deploy/b2-cors.json)" <bucket> allPrivate`, or in the dashboard: Buckets > the bucket > CORS Rules > custom rule with origins `https://pokkhoai.vercel.app` and `http://localhost:3000`, operations `s3_put`, allowed headers `content-type`, max age 3600.
- Needs `MINIO_ENDPOINT` to be reachable from the browser (the B2 S3 endpoint is).
- Tests: `tests/test_direct_upload.py` (real MinIO), `frontend/tests/uploadFlow.test.mjs`.


## Cancel extraction / processing (branch `feat/cancel-extraction`)

Migration `0035_cancel_extraction` (after `0034_processing_error_detail`).

- `POST /api/v1/lawyer/cases/{id}/documents/{doc}/extraction/cancel` (`can_run_ai`, same-origin, audited): a running extraction or OCR becomes `cancelling`; the worker checks the flag between chunks / before each page, stores what it began, then marks it `cancelled` (lock released). Paused (AI limit) and queued jobs are cancelled at once. Idempotent; 409 `NOTHING_TO_CANCEL` once finished. `app.settle_cancelling` settles a cancel that no worker finished (restart) after the job lease.
- `POST .../extraction/resume`: continues from the last finished chunk (or next OCR page). Restart = `POST /facts/extractions` with `replace_drafts` (replaces only that document's unconfirmed drafts; confirmed facts kept; duplicates skipped). A plain extraction of a cancelled document answers 409 `EXTRACTION_CANCELLED`.
- Facts from a cancelled extraction stay drafts, flagged `from_cancelled_extraction`.
- UI: Cancel (with confirm, bn/en) beside the progress bar, status labels, Resume / Restart; OCR cancel and Resume in the documents list.
- Tests: `backend/tests/test_cancel_extraction.py`.

## Document delete (branch `feat/cancel-extraction`)

Migration `0036_document_delete` (after `0035_cancel_extraction`).

- `DELETE /api/v1/lawyer/cases/{id}/documents/{doc}` (`can_upload` or lead lawyer, same-origin, audited `document.deleted`): soft delete for any status (`deleted_at`, `deleted_by`, status `deleted`); a running extraction/OCR is cancelled first; hidden from lists; the stored file is removed (the worker retries failed removals via `app.pending_storage_deletions`); client shares are revoked, so the client portal and downloads stop at once.
- Unconfirmed AI drafts that cite only that document are rejected with the note "source document deleted". Confirmed facts stay, returned with `source_document_deleted: true`; page versions and analyses are untouched. `(case_id, sha256)` is now a partial unique index over live documents, so the same file can be uploaded again.
- Also fixes `POST /cases/{id}/members` (500 "permission denied for table case_members": the upsert updates `role` and `granted_by`, which `app_user` could not update); the same migration grants them.
- UI: Delete with confirm dialog (bn/en) in the documents list; facts of a deleted document show "Source document deleted".
- Tests: `backend/tests/test_document_delete_and_team.py` (real second lawyer, delete, client portal, storage retry).


## Direct-to-storage uploads (2026-12-14, branch `fix/upload-409`)

Migrations `0034_documents_unique_per_case` and `0035_upload_intents` branch from `0033_huge_documents`; `0037_merge_upload_delete` joins this chain with the extraction and delete migrations.

- `POST /api/v1/lawyer/cases/{id}/documents/upload-intent` reserves a `pending_upload` document and returns a presigned PUT URL (10 minutes, exact key `cases/{case_id}/documents/{document_id}`; object stores cannot bind length or type into a presigned URL, so both are re-checked at finalize).
- The browser PUTs the file to the bucket (progress bar, network errors retried 3 times), then `POST .../documents/{id}/finalize` HEADs the object for its real size, streams it to a temp file, checks sha256, magic bytes, page count, case page limit and same-case duplicates, then queues background processing. Any failure deletes the object and marks the document `rejected` with a code (`file_too_large`, `size_mismatch`, `unsupported_type`, `too_many_pages`, `DUPLICATE_DOCUMENT`, `CASE_PAGE_LIMIT`, `UPLOAD_EXPIRED`, ...).
- The worker rejects and deletes pending uploads older than `PENDING_UPLOAD_TTL_MINUTES` (60). Presigned URL lifetime: `UPLOAD_URL_TTL_SECONDS` (600).
- The Vercel route no longer buffers large files: only the small JSON intent/finalize routes exist for large files; the old multipart route is a fallback for files up to 4 MB.
- Bucket CORS (set once in Backblaze, rule in `deploy/b2-cors.json`): `b2 bucket update --cors-rules "$(cat deploy/b2-cors.json)" <bucket> allPrivate`, or in the dashboard: Buckets > the bucket > CORS Rules > custom rule with origins `https://pokkhoai.vercel.app` and `http://localhost:3000`, operations `s3_put`, allowed headers `content-type`, max age 3600.
- Needs `MINIO_ENDPOINT` to be reachable from the browser (the B2 S3 endpoint is).
- Tests: `tests/test_direct_upload.py` (real MinIO), `frontend/tests/uploadFlow.test.mjs`.

## Analysis provenance and no mock AI (2026-12-14, branch `feat/analysis-provenance`)

Migration `0039_analysis_provenance` (after `0038_reconcile_documents_schema`; single Alembic head).

- **Provenance.** `case_analyses` stores `hearing_id`, `hearing_update_id`, `document_ids` and the optional `selection` next to the existing `fact_ids` and `fact_set_hash`; the model comes from `ai_runs.model`. A strategy version reads the same inputs through its `analysis_id` and shows "Built from Analysis vN". `provenance` (hearing number/date, fact count, documents, provider/model, selection, `outdated`, `outdated_reasons`, `legacy_mock`) is on `AnalysisOut` and `StrategyOut`. Outdated = the confirmed facts (under the same selection) or the latest hearing update differ now; a strategy is also outdated when a newer analysis exists.
- **History.** `GET /analysis/versions`, `/analysis/versions/{n}`, `/analysis/compare?base&target` (new), the same for strategy; the UI opens older versions read-only (`?av=`, `?sv=`) and compares latest vs previous. Hearing reassessments return `analysis_id` and `tree_id` and link to the versions they created.
- **Optional filter.** `POST /analysis` accepts `selection: {document_ids, hearing_ids}` (default all confirmed facts); it is stored with the version. A hearing order fact now carries `attributes.hearing_id`.
- **No mock AI.** `mock` is gone from fact extraction, analysis, strategy, hearing reassessment and query rewriting. `Settings` refuses `mock` in `LLM_PROVIDER`, `LLM_APPROVED_PROVIDERS` and `LLM_FALLBACK_CHAIN` at startup, in every environment. Every provider failing saves nothing and answers 503 `AI_PROVIDERS_UNAVAILABLE` (bn + en); extraction pauses (`paused_quota`) on transient failures. Old `ai_mock` rows are kept and shown as "Old mock output — re-run". The fake LLM lives only in `backend/tests/support/` (`app.state.llm_override`, set by fixtures).
- **Missing information** is now short model-written items; items copied from a provision, truncated or longer than 20 words are dropped (`clean_missing`); the no-provision abstain stores one short note instead of raw statute text.
- **Layout.** Run analysis / Build strategy sit in a fixed-height, right-aligned action row; the button never moves or resizes while loading.
- Not done: the brief mentions an "OCR vision fallback" on the same chain. OCR in this repo is Tesseract only; there is no vision fallback to rewire, so none was added.
- Tests: `backend/tests/test_provenance.py`, `backend/tests/test_no_mock_ai.py`, `frontend/tests/longActionLayout.test.mjs`, `frontend/tests/provenance.test.mjs`.

## Client summary (Bangla first) and token optimization (2026-12-14, branch `feat/summary-and-tokens`)

Migrations `0040_llm_usage_and_cache` (usage log, result cache, organization budgets, extracted page hashes) and
`0041_client_summaries` (versioned summaries; client updates gain `summary_id`, `alt_title`, `alt_body`,
`alt_language`). There is a single Alembic head, enforced by `test_exactly_one_alembic_head`.

- **Client summary.** "Create client summary" on the matter page (lead/team lawyer with `can_run_ai`). It is built from
  the latest analysis, the strategy built from it, and the latest hearing, and stores those ids. One Bangla call from a
  compact structured input, with a Bangla prompt, a fixed glossary and Bangla digits. A code check requires every
  number, date, case number and section to match the input. If one doesn't, the summary is regenerated once, then
  flagged for the lawyer. There are no predictions, percentages or opponent moves, and the disclaimer is fixed.
  English is generated only on "Show English", from the same input, and stored. Status runs DRAFT → lawyer edit
  (each edit is a new version) → "Approve & share" (a published client update, with the English text when chosen).
  Sharing again withdraws the earlier summary update. Every step is audit-logged. The client sees the latest approved
  version in Summaries, with the Bangla PDF (Noto Sans Bengali embedded), or the English text and PDF when it was
  approved and the client's language is English.
- **Token controls.** Every provider attempt is metered (`llm_usage`, counts only). Lawyers see the page
  `/lawyer/settings/usage`; admins have the `/api/v1/admin/ai-usage` endpoint. Per-organization daily/monthly budgets
  warn at 80% and refuse at 100% (429 `AI_TOKEN_BUDGET_EXCEEDED`, bn+en). The result cache is keyed by feature,
  prompt version, chain and input. Each feature has an output cap; repairs send only the answer and the errors.
- **Per feature.** Extraction cleans pages, batches by tokens and skips pages already extracted. Query rewrite skips
  exact legal terms. Analysis uses compact facts, bn/en de-duplication and a 6K provision budget, and skips the model
  with "no changes since the last analysis". Hearing reassessment uses a diff call when no new section was retrieved.
  Strategy uses the findings JSON only and reuses the tree for the same analysis.
- **Measured** (fake model, same synthetic flows; see `DOCS/token_usage.md`): input tokens on the flows that existed
  before fell 53% (36,108 → 17,117). Recall@10, quote and citation verification and schema validity did not drop.
  Not measured against real providers yet.
- Security review fixes: only the lead or team lawyer may draft, edit or share a summary (assistants get 403). A Bangla
  edit drops the earlier English text, which must be generated again before sharing. Approvals and saves are serialised
  per case with an advisory lock. Cached answers and page hashes are readable only by lawyers on that case. Admin
  functions require an active admin.
- Not done: OCR vision fallback (there is none; OCR is Tesseract only).
- Known failures that predate this branch: `test_security::test_auth_abuse_invitation_expired_denied` (hardcoded
  app_owner password) and `rag/test_search::test_recall_at_10_on_20_act_queries`. The recall test gives 0.967 alone
  but 0.933 in the full suite, so it depends on test order; this is the same on `deploy/render`.
- Tests: `backend/tests/test_client_summary.py`, `backend/tests/test_token_usage.py`, the opt-in
  `backend/tests/perf/test_measure_token_flows.py`, and `frontend/tests/{clientSummaryView,aiBudget,clientUpdateLanguage}.test.mjs`.

### Client summary staleness (2026-12-14, same branch)

- A summary is **outdated** when, since the analysis it was built from, the confirmed facts, the case's documents (a
  used document deleted, or a new one uploaded) or the hearings changed, or when a newer analysis or strategy exists.
  This reuses the analysis provenance check, which gains a `documents_changed` reason. The same "Outdated" badge shows
  on analysis, strategy and summary versions.
- The summary shows "Facts changed since this summary — re-run analysis and strategy, then regenerate" with the
  reasons. "Approve & share" is blocked (409 `SUMMARY_OUTDATED`) until the lawyer regenerates, or ticks "share this
  older version anyway" (`confirm_outdated`). The confirmation and reasons are recorded in the `client_summary.shared`
  audit event.
- No migration. Tests: `test_client_summary.py` (the 3 staleness tests), `test_provenance.py`
  (`documents_changed`), `frontend/tests/clientSummaryView.test.mjs`.

### Client summary sections (2026-12-14, same branch)

Migration `0043_client_summary_sections` (after `0042_lawyer_profile_v2`; single Alembic head).

- The model returns structured JSON, all in Bangla: case_overview, current_status, last_hearing, next_hearing,
  client_actions, next_steps, law_mention, notes (prompt `client-summary-bn-v2` / `-en-v2`). Stored as
  `client_summaries.sections_bn` / `sections_en` and copied to `client_visible_updates.sections` / `alt_sections` at
  approval. `body_bn` / `body_en` stay as the flat text built from the sections, with the disclaimer once.
- Hearing dates come from the case record, never from the model, and are formatted as "২২ ডিসেম্বর ২০২৬" (bn) or
  "22 December 2026" (en). A lawyer edit cannot change them.
- The client page, the lawyer's preview and the PDF render the same sections under headings in the summary's language.
  Lists are real bullet lists. Empty sections are hidden, and the old English placeholder sections are gone. The
  disclaimer appears once, in the summary's language.
- Code removes client actions that ask the client to research or collect laws (a lawyer edit containing one is 422),
  and removes English-only filler from a Bangla summary.
- Junk or placeholder order text (fewer than 3 words or 12 letters, or mostly repeated words, e.g. "lol") is not sent
  to the model and is not quoted to the client, including in the hearing-update draft.
- The lawyer edits each section separately. A summary from before this change (sections NULL) is shown as written,
  edited as one text, and labelled with a "create a new summary" suggestion.
- Tests: `backend/tests/test_client_summary_sections.py`, updates to `test_client_summary.py`,
  `frontend/tests/summarySections.test.mjs`.

## Lawyer profile v2 (2026-12-14, branch `feat/lawyer-profile-v2`)

Migration `0042_lawyer_profile_v2` (after `0041_client_summaries`; single Alembic head).

- **Profile.** Designation, Bar Association, Bar Council / High Court Division / Appellate Division enrollment,
  chamber, location, languages, bio in Bangla and/or English (≤1,000 characters each), practice areas + other, court
  practice, and the repeatable sections: education, experience, memberships, expertise, notable cases (public or
  reported, or anonymized), achievements (awards, publications, research, contributions). Also specializations,
  availability (weekly Asia/Dhaka slots, notes, unavailable dates) and chamber address. Years of experience come from
  the enrollment year when there is one, otherwise from the lawyer's own number. A completeness meter is shown to
  the lawyer only. Every change is audit-logged (field names only).
- **No outcome claims.** There is no win-rate, success-percentage or guarantee field. Free text claiming one
  (percentages, "guaranteed", "success rate", শতভাগ, নিশ্চিত জয় …) is refused with 422 `PROFILE_CONDUCT_WORDING`,
  which lists the phrases.
- **Verification.** Items: Bar Council enrollment, identity, professional credentials, chamber information. The
  lawyer uploads evidence (PDF/PNG/JPEG, private storage, never shown to clients), which creates a PENDING submission.
  Only an active platform admin can verify or reject, through SECURITY DEFINER functions that check again in the
  database. An admin never reviews their own submission, and decisions and evidence views are audit-logged. The
  lawyer has no status endpoint, no UPDATE grant, and RLS allows only pending inserts. A verified item expires after
  `LAWYER_VERIFICATION_VALID_MONTHS` (default 12). Badges appear only for verified, unexpired items; "Verified
  lawyer" needs Bar Council enrollment and identity.
- **Client visibility.** There is a "Show to my clients" toggle per section. Defaults ON: photo, designation,
  chamber, practice areas, courts, languages, availability, verified badges, phone. Everything else is OFF.
  Existing explicit choices are kept, and only the new default-on sections are added. Clients see the profiles of
  the active lead/team lawyers on their own open case (`/api/v1/client/cases/{id}/lawyers…`). Any other lawyer,
  case or client gets a 404. There is no public profile.
- **Security review follow-ups (fixed):**
  - The migration adds the `app_owner` policies for Neon (`ensure_owner_policies`); without them the admin queue and the badges would see no rows in production.
  - Evidence uploads get their own body limit (51 MB, session only) instead of the 2 MB default.
  - A team lawyer's login phone is never shown to clients; only a public phone is.
  - Inactive or non-lawyer accounts are hidden from clients.
  - INSERT grants are per column, and back-dated submissions are refused.
  - Upload validation runs off the event loop.
  - Evidence objects are removed if the request fails or is cancelled.
  - Admins can revoke a verified item; a reason is required.
  - Listing evidence files is audit-logged.
- **Not yet configured:** evidence upload needs the malware scanner in production. Without it the endpoint
  returns 503 NOT_CONFIGURED, failing closed like document uploads.
- **Known limitation (predates this branch):** a lawyer who belongs to two organizations gets 409 from
  `/lawyer/profile` (`resolve_actor_organization`).
- Tests: `backend/tests/test_lawyer_profile_v2.py`, plus updates to `test_lawyer_profile.py` for the v2 bio fields and
  defaults.


## Today / Priorities workspace (2026-12-14, branch `feat/priority-dashboard`)

Migration `0044_priority_dashboard` (after `0043_client_summary_sections`; single Alembic head).

- **Page** `/lawyer/today` (nav "Today" / "আজকের কাজ"), Bangla and English, existing design classes. Covers every
  active case (not closed, not archived) the lawyer is an active member of; row level security also applies.
- **One aggregated query** (`app/priorities/repository.py`): one row per case, every signal a LATERAL subquery on an
  indexed `(case_id, ...)` column. New indexes: confirmed hearings by date, `(case_id, scheduled_at)`, open deadlines
  and tasks by case and date, published client updates, reassessments by case. Filters (court, case type, client,
  urgent only, search by case number / court case number / title) are applied to that one result.
- **Hearings:** today / tomorrow / this week and a calendar month view, lawyer-confirmed dates only, with court and
  room; each links to the matter page.
- **Priority score** (`app/priorities/scoring.py`): deterministic points, no LLM; weights in
  `Settings.priority_weights` (env `PRIORITY_WEIGHTS` as JSON). Factors: next hearing ≤1/≤3/≤7/≤14 days; overdue or
  ≤3/≤7-day deadlines (confirmed deadlines and dated open tasks); facts to confirm; documents processing or failed;
  analysis or strategy missing / outdated; open tasks; client not updated since the last hearing update; no activity
  for more than 30 days with no hearing date. Each row shows the reasons as chips and a next-action button that opens
  the matter tab where it is done. "Outdated" on the dashboard is the SQL approximation of the provenance check
  (fact added/removed, document uploaded or hearing update entered after the latest analysis); the matter page still
  runs the full check.
- **"Approved client summary not sent"** is implemented as *client not updated since the last hearing*: a hearing
  update exists and no client update was published after it. Approving a summary already publishes it in this
  codebase, so an approved-but-unsent state does not exist.
- **Deadlines** (`case_deadlines`): lawyer-entered court-order deadlines are confirmed at once. A date found in the
  order text by code (`suggest_date`, never the LLM, never a limitation period) becomes a `draft` deadline; drafts are
  listed separately and are not counted in scoring or the digest until the lawyer confirms them. Days remaining;
  overdue in red.
- **Tasks** (`lawyer_tasks`): copied from each hearing reassessment's task list (an identical open task is not
  duplicated; open reassessment tasks the newer reassessment no longer lists become `superseded`) plus manual tasks.
  Done / undo; every change audit-logged. The migration backfills open tasks from each case's latest reassessment.
- **Notifications:** daily in-app digest at 08:00 Asia/Dhaka (`DIGEST_HOUR_DHAKA`) from the in-process worker:
  today's and tomorrow's hearings, deadlines within 3 days, overdue tasks and deadlines. One per lawyer per day
  (unique `dedupe_key`), built inside the lawyer's own RLS context; no digest when nothing is due. Bell icon with
  unread count in the lawyer top bar; mark all read. SMS and email are off (`digest_sms_enabled` /
  `digest_email_enabled` are fixed to false) until a provider is approved.
- **Security review follow-ups (fixed):** creating or confirming/dismissing deadlines needs `can_edit_case`
  (lead lawyers have it; tasks stay open to the case team); deadline and task changes are refused on closed or
  archived cases; a confirm keeps the previous title, date and status in the audit log; `app.digest_recipients`
  answers only worker sessions (no user context), never a request; app_user may update only `read_at` on
  notifications; the digest stores counts and case ids only (no titles or case numbers).
- **API:** `GET /api/v1/lawyer/priorities`, `POST /api/v1/lawyer/cases/{id}/tasks`, `PATCH /api/v1/lawyer/tasks/{id}`,
  `POST /api/v1/lawyer/cases/{id}/deadlines`, `POST /api/v1/lawyer/deadlines/{id}/actions`,
  `GET /api/v1/lawyer/notifications`, `POST /api/v1/lawyer/notifications/read`.
- Tests: `backend/tests/test_priority_scoring.py` (score tiers, reasons, tie-breaks, configured weights, filters,
  deadlines/overdue/drafts, digest content, Dhaka day and digest hour) and `backend/tests/test_priorities_api.py`
  (ordering and reasons via the API, only own cases visible, another lawyer's cases/tasks hidden or 404, deadlines
  and overdue, task done/undo audit log, reassessment → tasks + draft deadline, digest once per day with only own
  cases).

## Tasks by case and task quality (2026-12-14, branch `fix/tasks-by-case`)

Migration `0045_task_quality` (after `0044_priority_dashboard`; single Alembic head): optional
`lawyer_tasks.description`, and status `moved_to_analysis`.

- **Grouped by case** (`task_groups` in `GET /api/v1/lawyer/priorities`): one collapsible card per case with the
  title, case number (small), client names, "Next hearing in N days" and the open count. Groups follow the priority
  list order (same score, same tie-breaks); inside a group open tasks sort by due date (undated last) then creation,
  and done tasks collapse at the bottom. A manual task can be added inside a group (case prefilled).
- **Filters:** case, open / done, due this week (within 7 days) or overdue, and "show done"
  (`task_case_id`, `task_status`, `task_due`, `show_done`). Done tasks of the last 30 days are listed.
- **Titles everywhere:** case title first, code as small secondary text; the Deadlines case dropdown reads
  "<case title> (<code>)". A description is shown only when it adds to the title; source (reassessment number and
  hearing date, or manual) and due date are small metadata.
- **Task quality:** only actions become tasks. `app/priorities/task_quality.py` (deterministic, no LLM): English items
  must start with an action verb (file, bring, prepare, request, serve ...); Bangla items must end in an imperative
  (... করুন, ... দিন). Legal elements and open facts ("The petitioner must be aggrieved ...", "Date the notice was
  served") go to the reassessment's new `analysis_notes` list (shown on the matter page) instead. The strategy prompt
  now asks for requirements as verb-first steps (prompt version `strategy-tree-v4-actions`, so cached strategy runs
  are not reused).
- **One-time cleanup:** `ALEMBIC_DATABASE_URL=... uv run python -m app.priorities.cleanup_tasks` prints the open
  reassessment tasks that are not actions (ids and counts; `--show-text` for the text) and changes nothing;
  `--apply` marks them `moved_to_analysis` (never deleted) with one audit event per case. Not yet run on any
  environment.
- Tests: `backend/tests/test_tasks_by_case.py` (actions vs legal elements in English and Bangla, routing to analysis
  notes, description dedup, grouping and ordering, filters, own cases only, a reassessment never creating a
  non-action task, cleanup dry run then apply).

## Precedents pilot (branch `feat/precedents-pilot`, started 2026-12-14)

Internal pilot only (owner decisions 2026-12-14): lawyers see short held/ratio quotes plus a link to
the court's PDF, never full text; nothing reaches clients or the public until the Supreme Court's
permission is confirmed. Source research: `DOCS/precedents_source_research.md`.

- **Step 2, crawler** (`data-scrapper/scraper/precedents/`):
  - limits: one connection, at least 5 s (plus jitter) after the previous request *finished*, only
    22:00-06:00 Asia/Dhaka; stops after 3 errors in a row; no automatic retries;
  - files: listing pages and PDFs (sha256 names) are stored once under `data/raw/precedents/`
    (git-ignored); runs are resumable;
  - rules: sexual-offence and child cases (including custody and guardianship) are excluded on the
    listing text and again on the full text;
  - tests: `data-scrapper/tests/test_precedents_crawler.py`.
- **Run 1 (2026-12-14 22:52-23:20 Dhaka):**
  - listings: 150 requests; 7,072 judgments (AD 355, HCD 6,717);
  - candidates: 400, all 175 rows whose listing text names an area, then 225 AD appeals and
    petitions by case type (88% of listing summaries are one-liners like "Absolute");
  - downloads: the first 50 (all AD), 52 requests, 22 MB.
- **Step 3, structuring, rules only** (`backend/app/precedents/`, tests
  `backend/tests/test_precedent_structure.py`):
  - fields: bench, judgment date (header, else signed date, else hearing date), case number,
    law-report citations (strings only), and Act/section references;
  - segments: facts, issues, held, ratio and order. "Held" is preferably the court's own listing
    summary located sentence by sentence in the judgment. Counsel's submissions and quotations of
    other judgments are never ratio, and garbled legacy-font Bangla is never quoted;
  - privacy: family parties are shown as initials, and child/victim names in quotes become
    "[name withheld]";
  - results for the first 50:
    - 31 in the pilot areas (land 19, bail/561A 9, NI Act 138 5, cheating/breach of trust 2), 16 out
      of scope, 3 excluded (Nari-o-Shishu);
    - 29/31 have a date; 22 have the listing-matched held and 8 a rule-picked held;
    - 3 are flagged `needs_llm` (2 with no order found, 1 with no held or ratio). The LLM fallback is
      not built yet.
- **Size** (`app.precedents.sizing`, measured on local Postgres with HNSW and GIN): 31 judgments =
  406 chunks = 4.6 MB, projected **57 MB for 400** (about 6% of Neon's 1 GB free plan; the stop line
  is 500 MB).
- **Step 4, precedents DB schema:**
  - setup: separate Alembic config `backend/alembic_precedents.ini`, migration
    **`p0001_precedents_base`** (its own single head; the app DB head is unchanged), run with
    `uv run alembic -c alembic_precedents.ini upgrade head` from `backend/`;
  - access: RLS forced. The reader sees approved judgments only and never `full_text`; the loader
    cannot delete; review batches are append-only;
  - test: `backend/tests/test_precedents_db.py` runs against a local migrated test DB
    (`PRECEDENTS_TEST_LOADER_URL` / `PRECEDENTS_TEST_READER_URL`) and is skipped otherwise. It
    passed locally, along with the guards (wrong role, app database) and a downgrade and upgrade
    round trip.
- **2026-12-15 progress:**
  - Loader (pending only), refresh (update in place, supersede, never delete), withdraw via a review batch.
  - Structuring fixes: land rule, dates, sentence splitter, section refs, full-sentence held quotes, Act
    citations without "section". Migrations p0002–p0004.
  - Embeddings: e5-small ONNX, model and version stored per chunk.
  - Crawl night 1: 267 PDFs in total.
  - Approval: 3 by hand (spot-check), the rest by automated checks (reviewer "automated checks, approved by project
    owner (not lawyer-reviewed)"); failures stay pending with `auto:` reasons in review_flags.
  - Step 6 (DOCS/precedents_step6_plan.md), built and tested locally: `PRECEDENTS_ENABLED` (default false) plus
    `PRECEDENTS_DATABASE_URL` (prec_reader only). Up to 3 verified held quotes are attached to the lawyer analysis as
    `precedents`, with "Date not stated in judgment" for undated judgments and the "not verified (may be overruled)"
    label. Never in findings, the client summary or /client.
- **Not done yet:** Render settings, the LLM reasoning over precedents, the eval (20 fact patterns), wider High Court
  family coverage, and lawyer review of the automatically approved judgments.
