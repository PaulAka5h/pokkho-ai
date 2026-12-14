# Neon setup: precedents database (pilot)

A **second, separate** Neon project holds the public Supreme Court judgments for the precedents
pilot. It is not the app database: no case, client or user data ever goes in it, and the app
only reads from it with its own read-only role.

> Internal pilot (owner decision 2026-12-14): lawyers only, short held/ratio quotes plus a link
> to the court's PDF. Not visible to clients or the public until permission from the Supreme
> Court is confirmed. Never put credentials in code or in git: they go in `backend/.env`
> (git-ignored) and, later, in Render's environment settings.

## 1. Create the project

1. In the Neon console (same account as the app database) click **New project**.
2. Name `pokkhoai-precedents`, Postgres **17**, region **AWS Asia Pacific (Singapore)** (same as
   the app database and Render).
3. On the project dashboard click **Connect**, keep database `neondb` and role `neondb_owner`,
   and **turn "Connection pooling" OFF** (asyncpg needs the direct host, no `-pooler`).
   Copy the connection string; below `<PHOST>` is its `ep-....neon.tech` host and
   `<P_OWNER_PW>` the `neondb_owner` password. Keep both in your password manager.

## 2. Enable extensions

Neon **SQL Editor**, database `neondb`:

```sql
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
SELECT extname, extversion FROM pg_extension ORDER BY 1;  -- vector must be >= 0.8
```

## 3. Create the three roles

Make three random URL-safe passwords on your computer:

```bash
for r in prec_owner prec_loader prec_reader; do echo "$r: $(python3 -c 'import secrets; print(secrets.token_urlsafe(24))')"; done
```

Then in the **SQL Editor** (paste the passwords; nothing here is stored in the repo):

```sql
CREATE ROLE prec_owner  LOGIN PASSWORD '<PREC_OWNER_PW>';   -- owns the schema, runs migrations
CREATE ROLE prec_loader LOGIN PASSWORD '<PREC_LOADER_PW>';  -- loads judgments, records approvals
CREATE ROLE prec_reader LOGIN PASSWORD '<PREC_READER_PW>';  -- the app: SELECT on approved rows only
GRANT CREATE, USAGE ON SCHEMA public TO prec_owner;
GRANT USAGE ON SCHEMA public TO prec_loader, prec_reader;
SELECT rolname, rolsuper, rolbypassrls FROM pg_roles WHERE rolname LIKE 'prec_%' ORDER BY 1;
-- all three: rolsuper f, rolbypassrls f
```

The table grants and the reader's row restriction (approved judgments only, never the full text
column) are created by the precedents migrations (step 5 below), not by hand.

## 4. Add the environment variables

In `backend/.env` on your computer (git-ignored), add:

```
# Precedents pilot DB (second Neon project). Reader = the app; loader and owner = your computer only.
PRECEDENTS_DATABASE_URL=postgresql+asyncpg://prec_reader:<PREC_READER_PW>@<PHOST>/neondb?sslmode=require
PRECEDENTS_LOADER_DATABASE_URL=postgresql+asyncpg://prec_loader:<PREC_LOADER_PW>@<PHOST>/neondb?sslmode=require
PRECEDENTS_ALEMBIC_DATABASE_URL=postgresql+asyncpg://prec_owner:<PREC_OWNER_PW>@<PHOST>/neondb?sslmode=require
PRECEDENTS_ENABLED=false
```

- `PRECEDENTS_ENABLED` stays `false` until the pilot is loaded, spot-checked and approved; even
  then precedents are shown to lawyers only.
- On Render, add **only** `PRECEDENTS_DATABASE_URL` (the read-only role) and
  `PRECEDENTS_ENABLED`, and only when you decide to switch the pilot on there. The loader and
  owner URLs never leave your computer.

## 5. Run the precedents migrations

From `backend/`, with `PRECEDENTS_ALEMBIC_DATABASE_URL` set in `backend/.env` (the config reads that
file itself and uses no other database variable):

```bash
uv run alembic -c alembic_precedents.ini upgrade head
uv run alembic -c alembic_precedents.ini current   # -> p0001_precedents_base (head)
```

- `alembic_precedents.ini` is a separate Alembic setup (`alembic_precedents/`, version table
  `precedents_alembic_version`) with its own single head. Plain `uv run alembic ...` is still the
  app database.
- It refuses to run unless it connects as `prec_owner`, and refuses any database that holds the
  app schema. It also stops with a clear message if the `vector` extension or one of the three
  roles is missing.
- To preview the SQL without connecting: `uv run alembic -c alembic_precedents.ini upgrade head --sql`.

Tables (in `public`): `judgments`, `segments`, `statute_refs`, `chunks` (vector(384) + HNSW,
`simple` tsvector + GIN), `review_batches`. Row level security is forced on all of them.
`prec_reader` sees only approved judgments and cannot select `judgments.full_text`. `prec_loader`
can insert and update but never delete, and `review_batches` is append-only. Approving a judgment
requires a review batch.

## 6. Check the free-plan budget

The Neon free plan gives 1 GB per project (Neon docs, October 2026). The pilot is sized before
loading (`app.precedents.sizing`) and loading stops if the projection passes 500 MB. To see the
real size later:

```sql
SELECT pg_size_pretty(pg_database_size('neondb'));
```
