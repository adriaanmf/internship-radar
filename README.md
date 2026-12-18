# Internship Radar

An open-source web platform that aggregates **internships and junior tech roles** across **Europe (priority) and North America (US & Canada)**, compares them against your profile/CV with a **privacy-first hybrid AI matching engine**, highlights exact skill gaps, and tracks your applications and deadlines.

> **Privacy by Design:** Original PDF resumes are parsed in memory and immediately discarded. Before any external AI call, a deterministic **PII Scrubber** strips names, emails, phone numbers, addresses, and personal links. You can run 100% locally with **Ollama** (`AI_PROVIDER=ollama`) or use **Gemini API** (`AI_PROVIDER=gemini`) for cloud demos.

## Planned Architecture

- **Backend:** Python, FastAPI, Pydantic v2, SQLAlchemy 2.0 (async), Alembic
- **Database:** PostgreSQL 16 + `pgvector` (unified 768-dimensional embeddings)
- **Frontend:** React, TypeScript, Vite, Tailwind CSS, TanStack Query, `react-i18next` (`EN` default / `ES`)
- **AI Providers:** Pluggable `AIProvider` (`ollama` | `gemini` | `mock`)
- **Auth:** Argon2 password hashing + JWT Access & Refresh tokens
- **Ingestion:** Clean adapter pattern (Arbeitnow, Remotive, Greenhouse, Lever + manual quick import)
- **DevOps:** Docker Compose, GitHub Actions CI (Ruff, Pytest, ESLint, TypeScript, Vitest)

## Quick Start

1. Copy environment variables:
   ```bash
   cp .env.example .env
   ```
2. Start PostgreSQL (`pgvector`), Backend, and Frontend:
   ```bash
   docker compose up --build
   ```
3. Run database migrations (once PostgreSQL is running):
   ```bash
   docker compose exec backend alembic upgrade head
   ```
4. Open:
   - **Frontend:** `http://localhost:5173`
   - **Backend API Docs (OpenAPI):** `http://localhost:8000/docs`
   - **Health Check:** `http://localhost:8000/api/v1/health`

## Roadmap

- [x] **Phase 0 — Foundations:** Repository structure, Docker Compose (`pgvector`), FastAPI health endpoint, React/TS + i18n skeleton, GitHub Actions CI.
- [x] **Phase 1 — Core API, DB & Auth:** SQLAlchemy async models, Alembic migrations, Argon2 + JWT auth, `/profile` and `/jobs` CRUD.
- [x] **Phase 2 — Ingestion (EU/NA) & Tracker:** Arbeitnow, Remotive, Greenhouse/Lever adapters, deduplication, `POST /jobs/import`, Kanban `/applications` and `.ics` export.
- [x] **Phase 3 — Privacy, AI Matching & Frontend:** In-memory PDF parser + PII Scrubber, `AIProvider` implementations, hybrid scoring formula, cached gap analysis, full UI.
- [ ] **Phase 4 — Deployment & Portfolio:** Rate limiting, public demo seed, cloud deployment, architecture docs & screenshots.

## License

MIT
