# PokkhoAI

PokkhoAI is an AI decision-support platform for lawyers in Bangladesh. A lawyer uploads case documents, and the platform extracts text, retrieves relevant Bangladesh law, and runs a chess-inspired strategy engine that proposes legal strategies and anticipates opposing responses.

The platform provides separate lawyer and client dashboards. Clients see only updates, documents, hearings, and summaries that the lawyer has approved. The AI supports lawyer review and does not decide cases or guarantee outcomes.

[![Live demo](https://img.shields.io/badge/live-demo-darkgreen)](https://pokkhoai.vercel.app)
[![Next.js](https://img.shields.io/badge/Next.js-16-black)](https://nextjs.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.x-009688)](https://fastapi.tiangolo.com)
[![Python](https://img.shields.io/badge/Python-3.12+-3776ab)](https://www.python.org)

## Table of contents

- [Features](#features)
- [Tech stack](#tech-stack)
- [Screenshots](#Screenshots)
- [Project structure](#project-structure)
- [Getting started](#getting-started)
- [Usage](#usage)
- [Deployment](#deployment)
- [Contributing](#contributors)
- [License](#license)
- [Author](#author)

## Features

- Lawyer and client authentication with role-specific dashboards.
- Case creation, matter management, member invitations, case closure, and reopening.
- PDF, PNG, JPEG, and TIFF uploads with a 20 MB limit, magic-byte validation, duplicate detection, and page-level text review.
- PDF text extraction and optional Bengali and English OCR with Tesseract.
- Object storage for original documents through MinIO or an S3-compatible service.
- Legal knowledge ingestion for hierarchical Bangladesh Acts, sections, subsections, and source provenance URLs.
- Hybrid statute search combining vector search, full-text search, reciprocal rank fusion, and reranking.
- Case fact extraction, timelines, contradiction checks, evidence gaps, and cited analysis.
- Two-ply to three-ply strategy trees with opposing arguments, counterarguments, residual risks, and qualitative ratings.
- Immutable strategy and hearing reassessment versions.
- Lawyer approval gates for client-visible updates and shared documents.
- PostgreSQL row-level security and case membership checks for tenant isolation.
- Bangla and English interface text.
- OpenAPI documentation at `/docs` and `/redoc`.

## Tech stack

| Layer | Technology |
| --- | --- |
| Frontend | Next.js 16.4 App Router, React 19.3, TypeScript, Tailwind CSS 4 |
| Backend | Python 3.12+, FastAPI, Pydantic, Uvicorn |
| Database | PostgreSQL 16 with pgvector, SQLAlchemy, asyncpg, Alembic |
| Authentication | Argon2id passwords, opaque hashed sessions, TOTP MFA |
| Retrieval | pgvector HNSW, PostgreSQL full-text search, ONNX e5-small embeddings |
| AI providers | Mock provider by default, Ollama, Gemini, Groq, OpenRouter; providers require configuration and approval |
| OCR | Tesseract OCR for Bengali and English |
| Object storage | MinIO locally or S3-compatible storage |
| Infrastructure | Docker Compose |
| Deployment | Render Blueprint for the API |
| Data scraper | Python, Requests, BeautifulSoup4, lxml, tqdm |
| Tests | Pytest, Testcontainers, Node.js test runner |

<a id="Screenshots"></a>
<h2 align="Left">Application Screenshots</h2>

<p align="center">
  <img src="DOCS/screenshot1.png" width="48%">
  <img src="DOCS/screenshot2.png" width="48%">
</p>

<p align="center">
  <img src="DOCS/screenshot3.png" width="48%">
  <img src="DOCS/screenshot4.png" width="48%">
</p>

<p align="center">
  <img src="DOCS/screenshot5.png" width="48%">
  <img src="DOCS/screenshot6.png" width="48%">
</p>

<p align="center">
  <img src="DOCS/screenshot7.png" width="48%">
  <img src="DOCS/screenshot8.png" width="48%">
</p>

## Project structure

```text
Legal-copilot/
├── backend/                 # FastAPI API, migrations, AI, RAG, and background-style workers
│   ├── app/                 # Main application package and API routers
│   ├── src/                 # Alternative prototype modules, separate from the primary app package
│   ├── alembic/             # Database migration environment and revisions
│   ├── tests/               # Backend unit, integration, isolation, and security tests
│   ├── scripts/             # Embedding export, ingestion, backup, and demo utilities
│   └── Dockerfile.render    # 512 MB Render container build
├── frontend/                # Next.js lawyer and client dashboards
│   ├── src/app/             # App Router pages, role layouts, and server actions
│   ├── src/lib/             # API, session, authentication, and UI utilities
│   └── tests/               # Node.js frontend tests
├── data-scrapper/           # Bangladesh law discovery, extraction, validation, and JSON/JSONL export
├── deploy/                  # Database, corpus, embedding, backup, and smoke-test scripts
├── infra/                   # Additional infrastructure files
├── DOCS/                    # Product, architecture, database, security, provider, and deployment documentation
├── design-reference/        # Vite React design reference application
├── compose.yaml             # Local PostgreSQL, Redis, and MinIO services
├── render.yaml              # Render API deployment blueprint
└── Makefile                 # Development, test, build, ingestion, and scraper commands
```

## Getting started

### Prerequisites

- Python 3.12 or newer
- uv
- Node.js 20.9 or newer
- npm
- Docker with Docker Compose
- PostgreSQL roles and credentials for migrations
- Optional: Tesseract OCR with Bengali and English language data for scanned documents

### Installation

1. Clone the repository and enter it:

```bash
git clone https://github.com/PaulAka5h/Legal-copilot.git
cd Legal-copilot
```

2. Create local environment files:

```bash
Copy-Item .env.example .env
Copy-Item backend/.env.example backend/.env
Copy-Item frontend/.env.example frontend/.env
```

3. Replace placeholder database and object-storage credentials in `.env` and `backend/.env`.

4. Start the local infrastructure:

```bash
docker compose -f compose.yaml up -d db redis minio
```

The default Compose mappings are PostgreSQL on `127.0.0.1:5433`, Redis on `127.0.0.1:6379`, and MinIO on `127.0.0.1:9000` with the console on `127.0.0.1:9001`.

5. Install backend dependencies:

```bash
cd backend
uv sync
```

6. Apply database migrations:

```bash
uv run alembic -x bootstrap=true upgrade head
```

Use `ALEMBIC_BOOTSTRAP_DATABASE_URL` for the first migration. Later migrations use `ALEMBIC_DATABASE_URL`. The application itself requires `DATABASE_URL` with the `app_user` role.

7. Install frontend dependencies:

```bash
cd ../frontend
npm install
```

### Environment variables

The repository provides `.env.example`, `backend/.env.example`, and `frontend/.env.example`.

| Variable | Description | Example |
| --- | --- | --- |
| `POSTGRES_DB` | Local Compose database name | `legal_copilot` |
| `POSTGRES_USER` | Local Compose PostgreSQL user | `postgres` |
| `POSTGRES_PASSWORD` | Local Compose PostgreSQL password | `REPLACE_ME` |
| `POSTGRES_PORT` | Host port for PostgreSQL | `5433` |
| `DATABASE_URL` | Runtime database URL using `app_user` | `postgresql+asyncpg://app_user:REPLACE_ME@localhost:5433/legal_copilot` |
| `ALEMBIC_DATABASE_URL` | Migration URL using `app_owner` | `postgresql+asyncpg://app_owner:REPLACE_ME@localhost:5433/legal_copilot` |
| `ALEMBIC_BOOTSTRAP_DATABASE_URL` | First-migration bootstrap URL | `postgresql+asyncpg://postgres:REPLACE_ME@localhost:5433/legal_copilot` |
| `APP_ORIGIN` | Trusted frontend origin for backend CSRF checks | `http://localhost:3000` |
| `SESSION_COOKIE_SECURE` | Whether session cookies require HTTPS | `false` |
| `MFA_ENCRYPTION_KEY` | Encryption key for MFA secrets | `REPLACE_ME` |
| `LLM_PROVIDER` | LLM provider | `mock` |
| `LLM_APPROVED_PROVIDERS` | Provider allowlist | `mock` |
| `GEMINI_API_KEY` | Gemini API key for synthetic demo data only | `REPLACE_ME` |
| `EMBEDDING_PROVIDER` | Legal search embedding provider | `e5_small_onnx` |
| `MINIO_ENDPOINT` | Object-storage host and optional port | `localhost:9000` |
| `MINIO_ACCESS_KEY` | Object-storage access key | `REPLACE_ME` |
| `MINIO_SECRET_KEY` | Object-storage secret key | `REPLACE_ME` |
| `MINIO_BUCKET` | Object-storage bucket | `legal-copilot-dev` |
| `MINIO_SECURE` | Use HTTPS for object storage | `false` |
| `OCR_LANGUAGES` | Tesseract language configuration | `ben+eng` |
| `BACKEND_URL` | Backend origin used by Next.js rewrites | `http://127.0.0.1:8000` |
| `BACKEND_API_URL` | Server-side backend API origin | `http://127.0.0.1:8000` |
| `MOCK_AUTH` | Enable development-only mock sign-in | `true` |

Do not put real secrets or client documents in committed environment files or external demo providers.

### Running locally

Start the backend from the repository root:

```bash
cd backend
uv run uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

The API health endpoint is `http://localhost:8000/health`.

Start the frontend in a second terminal:

```bash
cd frontend
npm run dev
```

Open `http://localhost:3000`.

The primary backend entry point is `backend/app/main.py`; FastAPI metadata and interactive API documentation are available at `http://localhost:8000/docs`.

### Running tests

Run the backend test suite:

```bash
cd backend
uv run pytest tests/ -v
```

Run the frontend tests:

```bash
cd frontend
npm test
```

Run the frontend linter and production build:

```bash
cd frontend
npm run lint
npm run build
```

Run scraper tests:

```bash
cd data-scrapper
python -m pip install -r requirements.txt
python -m pytest -v
```

## Usage

Check API liveness:

```bash
curl http://localhost:8000/health
```

Expected response:

```json
{
  "status": "ok"
}
```

Check database readiness:

```bash
curl http://localhost:8000/health/ready
```

Register a lawyer:

```bash
curl.exe -X POST http://localhost:8000/api/v1/auth/register -H "Content-Type: application/json" -d "{\"email\":\"lawyer@example.com\",\"password\":\"REPLACE_WITH_12_CHARS\",\"full_name\":\"Demo Lawyer\",\"preferred_language\":\"en\"}"
```

The expected response shape is:

```json
{
  "id": "00000000-0000-0000-0000-000000000000",
  "email": "lawyer@example.com",
  "role": "lawyer",
  "full_name": "Demo Lawyer",
  "preferred_language": "en",
  "must_change_password": false
}
```

The authenticated API exposes case, document, research, fact, analysis, strategy, hearing, and client-visibility endpoints. Search for a protected case requires an active session and an existing case ID:

```bash
curl.exe -X POST http://localhost:8000/api/v1/lawyer/cases/CASE_ID/research/search -H "Content-Type: application/json" -H "Cookie: pokkhoai_session=REPLACE_ME" -d "{\"query\":\"cheque dishonour\",\"language\":\"en\",\"k\":10}"
```

Use the interactive API documentation at `http://localhost:8000/docs` for endpoint schemas and authenticated requests.

## Deployment

The repository includes a Render Blueprint in `render.yaml`. It deploys `backend/Dockerfile.render` as the `pokkhoai-api` web service and expects Neon PostgreSQL, S3-compatible object storage, and configured provider values.

The blueprint uses the free Render plan, one Uvicorn worker, the pinned ONNX e5-small embedding model, and the `/health` health check.

Follow `DOCS/deploy_render_free.md` and the provider restrictions in `DOCS/providers.md` before deploying. External providers must not receive real client case documents unless a separate approval exists.

The live demo is available at [PokkhoAI](https://pokkhoai.vercel.app).

## Contributors

[![GitHub Contributors Image](https://contrib.rocks/image?repo=PaulAka5h/Legal-copilot)](https://github.com/PaulAka5h/Legal-copilot/graphs/contributors)

## License

No license file or license grant was found in this repository. No license is claimed.

## Author

Team (`Alu.exe`)

- GitHub: [Paulaka5h](https://github.com/PaulAka5h)
- LinkedIn: [Paul Akash](https://linkedin.com/in/paulAka5h)

## Star History

<p align="center">
  <a href="https://star-history.com/#paulaka5h/legal-copilot&Date"><img src="https://api.star-history.com/svg?repos=paulaka5h/legal-copilot&type=Date" alt="Star history" width="600"></a>
</p>
