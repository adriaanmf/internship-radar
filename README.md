# Internship Radar

An open-source full-stack platform that aggregates **internships, co-ops, and junior tech roles** across **Europe (priority) and North America (US & Canada)**, compares them against your CV/profile with a **privacy-first hybrid AI matching engine**, highlights exact skill gaps, and tracks every application and deadline in a Kanban board with `.ics` calendar export.

## Live Demo

- **Web App (Vercel):** https://internship-radar-kappa-nine.vercel.app *(Click **Enter as Demo Candidate** for a 5-second preview with 105 preloaded EU & North America jobs)*
- **REST API & Swagger Docs (Render EU Frankfurt):** https://internship-radar-api-4aqi.onrender.com/docs

> *Note: Hosted on Render & Neon free tiers — after idle periods, the first request can take ~20–50s to wake up the backend.*

> **Privacy by Design:** Original PDF resumes are parsed strictly in memory (`io.BytesIO`) and immediately discarded—never saved to disk or object storage. Before persisting `sanitized_cv_text` or calling any remote AI provider, a deterministic **PII Scrubber** masks names (`[CANDIDATE]`), emails (`[EMAIL]`), phone numbers (`[PHONE]`), personal links (`[LINK]`), and postal addresses (`[ADDRESS]`). Run 100% locally with **Ollama** (`AI_PROVIDER=ollama`) or deploy a cloud demo with **Gemini** (`AI_PROVIDER=gemini`).

---

## Core Features

- **EU & North America Job Aggregation:** Clean adapter pipeline for **Arbeitnow** (EU), **Remotive** (EU/NA remote), **Greenhouse**, and **Lever** public JSON boards, plus an SSRF-protected **Quick Import** (`POST /api/v1/jobs/import`) for pasted descriptions or public URLs.
- **Hybrid Explainable Matching (`0–100%`):** Combines deterministic skill taxonomy coverage, `pgvector` semantic cosine similarity (`768` dimensions), and seniority/region/language/work-authorization rules.
- **Actionable AI Gap Analysis (`EN` / `ES`):** Structured JSON output (Strengths, Critical Gaps, Nice-to-Have Gaps, Action Plan) cached per `(user_id, job_id, cv_version_hash)`.
- **Application Kanban & Calendar Export:** Track roles across `Saved → Preparing CV → Applied → Interview → Offer / Rejected` with CRM-style `application_events` audit history and RFC 5545 `.ics` export.
- **One-Click Demo Mode & Bilingual UI:** Instant **"Enter as Demo Candidate"** preview with preloaded EU/NA internships and live `EN | ES` language toggle (`react-i18next`).

---

## System Architecture

```mermaid
flowchart LR
    U["User / Browser"] -->|"HTTPS"| FE["Frontend (React + TypeScript + Vite)"]
    FE -->|"REST JSON + JWT Bearer"| API["FastAPI Backend (/api/v1)"]

    API --> RL["Rate Limiter & Security Headers"]
    API --> AUTH["Auth (Argon2 + JWT Access/Refresh + Optional Email OTP)"]
    API --> TRACK["Kanban Tracker & .ics Export"]
    API --> ING["Ingestion Adapters (Arbeitnow, Remotive, Greenhouse, Lever)"]
    API --> MATCH["Hybrid Matcher & Skill Taxonomy"]

    MATCH -->|"RAM-only PDF + Scrubbed Text"| PII["Privacy Layer (PII Scrubber)"]
    PII -->|"768d Embeddings + Structured JSON"| AI["AIProvider (Ollama Local / Gemini API / Mock)"]
    API --> DB["PostgreSQL 16 + pgvector"]
```

---

## Technical Decisions (Portfolio Notes)

1. **Why PostgreSQL + `pgvector` instead of a dedicated vector database?**
   Keeping relational entities (`users`, `job_offers`, `applications`) and `vector(768)` embeddings with an HNSW index inside a single PostgreSQL database gives transactional consistency, simpler local & cloud setup, and zero extra infrastructure cost on Neon/Render free tiers.
2. **Why Hybrid Scoring instead of asking an LLM for a `0–100` score?**
   Asking an LLM to score raw CVs directly is slow, expensive, non-deterministic, and prone to false negatives. Our transparent formula:
   $$\text{Total Score} = 0.50 \cdot S_{\text{required}} + 0.20 \cdot S_{\text{nice}} + 0.20 \cdot S_{\text{semantic}} + 0.10 \cdot S_{\text{fit}}$$
   computes deterministic skill & eligibility scores first, caches `job_matches` by `cv_version_hash`, and invokes the LLM only to generate concise, actionable gap feedback.
3. **Why Official ATS APIs + Quick Import instead of scraping LinkedIn/Indeed?**
   Scraping portals protected by anti-bot walls violates Terms of Service and breaks unpredictably. Using official JSON boards (`boards-api.greenhouse.io`, `api.lever.co`, `arbeitnow.com`, `remotive.com`) alongside an SSRF-validated Quick Import modal keeps ingestion legal, fast, and reliable.
4. **Why unified `768`-dimensional embeddings across Ollama and Gemini?**
   Both `nomic-embed-text` (Ollama) and `gemini-embedding-2` (`output_dimensionality=768` via MRL) share a `VECTOR(768)` column and HNSW index, allowing you to switch providers via `.env` without altering the database schema.

---

## Tech Stack

| Layer | Technology |
| :--- | :--- |
| **Backend** | Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.0 (async), Alembic |
| **Database** | PostgreSQL 16 + `pgvector` |
| **Auth & Security** | Argon2 (`argon2-cffi`), JWT Access/Refresh (`PyJWT`), optional 6-digit Email OTP (`Brevo` \| `Resend` \| `SMTP`), per-IP rate limiter, SSRF URL guard |
| **Privacy & AI** | In-memory PDF parsing (`pypdf`), deterministic PII Scrubber, pluggable `AIProvider` (`ollama` \| `gemini` \| `mock`) |
| **Frontend** | React 19, TypeScript, Vite, Tailwind CSS v4, TanStack Query, `react-i18next` (`EN` / `ES`) |
| **CI & Quality** | GitHub Actions (`pgvector` service), Ruff (`check` + `format`), Pytest (unit + integration), ESLint, `tsc`, Vitest |

---

## Quick Start (Local Development with Neon / PostgreSQL)

1. **Create `.env` and configure your database (e.g., [Neon](https://neon.tech/) EU Frankfurt):**
   ```bash
   cp .env.example .env
   ```
   Set `DATABASE_URL` in `.env` (PostgreSQL 16 + `pgvector`).

2. **Install backend dependencies, run migrations, seed demo data, and start FastAPI:**
   ```bash
   cd backend
   pip install -e ".[dev]"
   alembic upgrade head
   python -m app.db.seed_demo
   python -m app.db.ingest_jobs
   uvicorn app.main:app --reload --port 8000
   ```

3. **Start the React frontend (in another terminal):**
   ```bash
   cd frontend
   npm install
   npm run dev
   ```

4. **Open the app:**
   - **Frontend:** `http://localhost:5173`
   - **Swagger / OpenAPI Docs:** `http://localhost:8000/docs`
   - **Health Check:** `http://localhost:8000/api/v1/health`

### Running 100% Privately with Local Ollama

1. Install [Ollama](https://ollama.com/) and pull the models configured in `.env.example`:
   ```bash
   ollama pull qwen2.5:7b
   ollama pull nomic-embed-text
   ```
2. Ensure `AI_PROVIDER=ollama` in `.env` — zero CV bytes leave your machine.

---

## REST API Overview (`/api/v1`)

| Resource | Endpoints | Purpose |
| :--- | :--- | :--- |
| **Health** | `GET /health` · `GET /health/ready` | API liveness and PostgreSQL/`pgvector` readiness |
| **Auth** | `POST /auth/register` · `POST /auth/verify-email` · `POST /auth/resend-verification` · `POST /auth/login` · `POST /auth/refresh` · `POST /auth/demo` · `GET /auth/me` | Argon2 auth, optional 6-digit email OTP verification, JWT rotation, and Demo Candidate |
| **Profile & CV** | `GET /profile` · `PUT /profile` · `POST /profile/cv` | Manage normalized skills/preferences and RAM-only PDF CV upload with PII scrubbing |
| **Jobs** | `GET /jobs` · `GET /jobs/{id}` · `POST /jobs` · `PATCH /jobs/{id}` · `DELETE /jobs/{id}` · `POST /jobs/import` | Paginated EU/NA job explorer with match scores, filters, and Quick Import |
| **Matching & AI** | `POST /jobs/{id}/analyze` · `POST /matches/recompute` | Cached AI Gap Analysis (`en`/`es`) and full match recalculation |
| **Ingestion** | `POST /ingest/run` | Cron-protected (`X-Ingest-Token`) multi-adapter ingestion with deduplication |
| **Tracker** | `GET /applications` · `POST /applications` · `PATCH /applications/{id}` · `DELETE /applications/{id}` · `GET /applications/calendar.ics` | Kanban pipeline, `application_events` audit trail, and iCalendar export |

---

## Cloud Deployment Guide (HTTPS Free Tier)

Deployment manifests are included for a **100% HTTPS EU-hosted setup**:

1. **Database ([Neon](https://neon.tech/)):** Create a PostgreSQL 16 project in an EU region (e.g., Frankfurt) with `pgvector` enabled (`CREATE EXTENSION IF NOT EXISTS vector;`) and copy the `postgresql://...` connection string (automatically normalized to `asyncpg` with TLS by the backend).
2. **Backend ([render.yaml](render.yaml) or [fly.toml](backend/fly.toml)):**
   - Deploy to **Render (Frankfurt EU region)** or **Fly.io (`fra`)** so Gemini API calls stay within the EEA.
   - Set `DATABASE_URL`, `CORS_ORIGINS=https://your-app.vercel.app`, `AI_PROVIDER=gemini`, and `GEMINI_API_KEY`. For optional 6-digit email verification on Render Free tier (which blocks outbound SMTP ports `25`/`465`/`587`), set `EMAIL_VERIFICATION_ENABLED=true`, `EMAIL_PROVIDER=brevo` (or `resend`), `EMAIL_FROM`, and the corresponding API key.
   - For the Render Free tier (which does not run `preDeployCommand`), run `alembic upgrade head`, `python -m app.db.seed_demo`, and `python -m app.db.ingest_jobs` once against your Neon `DATABASE_URL`.
3. **Frontend ([vercel.json](frontend/vercel.json)):**
   - Import the repo in **Vercel** with Root Directory set to `frontend`.
   - Set `VITE_API_BASE_URL=https://your-backend-url/api/v1`.

---

## Running Tests Locally

```bash
# Backend lint, format check & tests
cd backend
ruff check .
ruff format --check .
# Unit tests (no local Postgres required)
AI_PROVIDER=mock pytest tests/unit -v

# Full suite including integration tests (requires local PostgreSQL + pgvector)
AI_PROVIDER=mock pytest -v

# Frontend lint, typecheck, unit tests & build
cd frontend
npm run lint
npm run typecheck
npm test -- --run
npm run build
```

---

## Roadmap

- [x] **Phase 0 — Foundations:** Repository structure, PostgreSQL + `pgvector` foundations, FastAPI health endpoint, React/TS + i18n skeleton, GitHub Actions CI.
- [x] **Phase 1 — Core API, DB & Auth:** SQLAlchemy async models, Alembic migrations, Argon2 + JWT auth, `/profile` and `/jobs` CRUD.
- [x] **Phase 2 — Ingestion (EU/NA) & Tracker:** Arbeitnow, Remotive, Greenhouse/Lever adapters, deduplication, `POST /jobs/import`, Kanban `/applications` and `.ics` export.
- [x] **Phase 3 — Privacy, AI Matching & Frontend:** In-memory PDF parser + PII Scrubber, `AIProvider` implementations, hybrid scoring formula, cached gap analysis, full UI.
- [x] **Phase 4 — Deployment & Portfolio:** Rate limiting, security headers, demo seed script, EU cloud deployment manifests (Render/Fly.io + Neon + Vercel), architecture docs.

## License

MIT
