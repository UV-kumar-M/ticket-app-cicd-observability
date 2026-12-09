# Support Ticket App

A support ticket system with end-to-end SLA tracking and AI assistance, built with **Spec-Driven
Development** (constitution → specify → plan → tasks → implement). Employees file and follow their
own tickets; agents manage every ticket and user. Tickets get an SLA due date at creation from
priority (`critical` 4h, `high` 8h, `medium` 24h, `low` 72h, weekday-only business hours), plus
`is_overdue`/`sla_state` indicators and a role-scoped `GET /tickets/sla-summary`.

**AI features (Day 14):** `POST /ai/triage` suggests a category, priority, and draft reply with a
safe manual fallback; `POST /ai/chat` streams a plain-text support assistant response. Emails and
phone numbers are PII-masked (`[EMAIL]`/`[PHONE]`) before any external provider call, and transient
AI failures degrade gracefully. A 20-ticket offline evaluation scores structured-output validity,
category accuracy, token usage, and latency (`backend/eval/run_eval.py` → `backend/eval/report.json`).

**Stack:** FastAPI + SQLAlchemy 2.0 + Alembic + SQLite (`backend/`), React 19 + TypeScript strict +
Vite (`frontend/`). JWT bearer auth (HS256), Argon2id passwords, RFC 9457 Problem Details errors.
AI uses Groq's OpenAI-compatible API (`openai` SDK, configurable via `GROQ_API_KEY`/`GROQ_MODEL`).
Knowledge-base search uses Gemini embeddings (`GEMINI_API_KEY`) plus a local ChromaDB collection.

**AI Knowledge-Base Search (Day 17):** Resolved and closed tickets are embedded with Gemini
`gemini-embedding-001` (768 dimensions) and stored in a persistent local ChromaDB collection
queried by cosine similarity. `CreateTicketForm` and `TicketDetailView` show the top 3 similar
resolved tickets with percentage scores and PII-masked resolution snippets; matches belonging to
other requesters stay readable but non-navigable for employees. Search is exposed as authenticated
`POST /kb/similar`; rebuild is agent-only `POST /kb/reindex`. Missing credentials or provider/index
failures degrade to a non-blocking notice and never block ticket workflows.

## Directory layout

```text
ticket-app-sdd/
├── backend/                  # FastAPI API, Alembic migrations, pytest suite, SPEC.md/openapi.json
│   ├── app/ai/               # Triage, streaming support chat, PII masking
│   ├── app/kb/               # Gemini embeddings, ChromaDB store, /kb router and schemas
│   └── eval/                 # AI triage set (run_eval.py) and KB relevance/latency eval (kb_eval.py)
├── frontend/                 # React SPA, typed API client, hooks, Playwright E2E tests
├── specs/001-sla-tracking/   # SLA feature spec, plan, tasks, data model, quickstart, contract
├── specs/002-ai-triage-streaming/ # AI triage/chat feature artifacts and contracts
├── specs/003-ai-kb-similar-tickets/ # Knowledge-base similarity search spec, plan, tasks, contracts
├── docs/                     # architecture.md (system wiring and conventions)
├── .cursor/rules/            # Cursor rules: backend-fastapi, frontend-react, project-conventions
└── AGENTS.md                 # Repo map, commands, and cross-cutting gotchas
```

Package-specific rules live in `backend/AGENTS.md` and `frontend/AGENTS.md`. The API contract is
`backend/SPEC.md` + `backend/openapi.json`; the non-negotiable delivery/security rules are in
`.specify/memory/constitution.md`.

## Local setup & run

### Backend (`backend/`)

Requires Python 3.14+ and [uv](https://docs.astral.sh/uv/).

```powershell
cd backend
uv sync
Copy-Item .env.example .env        # then set SECRET_KEY (required; app fails without it)
uv run python -m alembic upgrade head   # create/upgrade tickets.db
uv run python -m app.seed               # idempotent demo data
uv run python -m uvicorn app.main:app --reload
```

Set `GROQ_API_KEY` in `.env` to enable AI features; `GROQ_MODEL` defaults to
`llama-3.3-70b-versatile`. Without a key, `/ai/triage` returns the manual fallback and `/ai/chat`
returns a friendly unavailable message.

Set `GEMINI_API_KEY` to enable knowledge-base search. `CHROMA_PATH` defaults to
`backend/chroma_data` (git-ignored, rebuildable), and `KB_AUTOINDEX` (default `true`) indexes
eligible resolved/closed tickets on startup when the collection is empty. Without a key,
`/kb/similar` returns a `503` Problem Details response and the UI shows a non-blocking notice.
Agents can rebuild the index explicitly with `POST /kb/reindex`.

```dotenv
# backend/.env
GEMINI_API_KEY=your-gemini-api-key
CHROMA_PATH=            # blank -> backend/chroma_data
KB_AUTOINDEX=true
```

After configuring the key, apply migrations, seed the resolved-ticket knowledge base, and
optionally validate relevance and latency:

```powershell
uv run python -m alembic upgrade head
uv run python -m app.seed
uv run python -m eval.kb_eval   # optional: writes eval/kb_eval_report.md
```

API: <http://127.0.0.1:8000> · Swagger UI: <http://127.0.0.1:8000/docs> · Health: `/health`

### Frontend (`frontend/`)

Requires Node.js 20+ and npm.

```powershell
cd frontend
npm install
Copy-Item .env.example .env        # VITE_API_BASE_URL=http://127.0.0.1:8000
npm run dev
```

App: <http://127.0.0.1:5173>

## Seeded demo accounts

Development-only credentials; never reuse them in a deployed environment.

| Email | Password | Role |
| --- | --- | --- |
| `ada@example.com` | `employee-ada-2026` | `employee` |
| `grace@example.com` | `agent-grace-2026` | `agent` |

## Verification

```powershell
# Backend (from backend/)
uv run python -m pytest -v        # integration, AuthZ matrix, SLA, AI, KB, eval, seed
uv run python -m ruff check .
uv run python -m bandit -r app
uv run python -m pip_audit
# 20-ticket AI evaluation (requires GROQ_API_KEY; writes the scored report)
uv run python -m eval.run_eval --input eval/synthetic_tickets.json --output eval/report.json
# KB relevance + warm latency evaluation (requires GEMINI_API_KEY; writes eval/kb_eval_report.md)
uv run python -m eval.kb_eval

# Frontend (from frontend/)
npm run lint                      # ESLint
npm run build                     # tsc -b + vite build
npm run test:e2e                  # Playwright, Microsoft Edge channel, 4 auth/SLA tests
```

E2E tests start the backend and frontend automatically and use an isolated `e2e_tickets.db`.
The AI evaluation scores all 20 synthetic tickets and fails the command if structured-output
validity drops below 95%, category accuracy below 80%, or any ticket errors; it also reports token
usage and mean/p95 latency in `eval/report.json`.

The KB evaluation runs 10 fixed relevance queries and 30 warm searches, writes
`backend/eval/kb_eval_report.md`, and fails if fewer than 7/10 queries are relevant or p95 latency
is 1.5 s or more.

**Latest verified results (2026-12-09):** 122 backend pytest tests passed; 4 Playwright Edge E2E
tests passed; KB relevance 10/10; warm latency p50 **504.97 ms** / p95 **737.24 ms** (threshold
< 1500 ms).

## Pull request

Feature delivery for SLA tracking: [PR #1](https://github.com/UV-kumar-M/ticket-app-sdd/pull/1)
