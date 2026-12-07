# Support Ticket App

A support ticket system with end-to-end SLA tracking, built with **Spec-Driven Development**
(constitution → specify → plan → tasks → implement). Employees file and follow their own tickets;
agents manage every ticket and user. Tickets get an SLA due date at creation from priority
(`critical` 4h, `high` 8h, `medium` 24h, `low` 72h, weekday-only business hours), plus
`is_overdue`/`sla_state` indicators and a role-scoped `GET /tickets/sla-summary`.

**Stack:** FastAPI + SQLAlchemy 2.0 + Alembic + SQLite (`backend/`), React 19 + TypeScript strict +
Vite (`frontend/`). JWT bearer auth (HS256), Argon2id passwords, RFC 9457 Problem Details errors.

## Directory layout

```text
ticket-app-sdd/
├── backend/                  # FastAPI API, Alembic migrations, pytest suite, SPEC.md/openapi.json
├── frontend/                 # React SPA, typed API client, hooks, Playwright E2E tests
├── specs/001-sla-tracking/   # Feature spec, plan, tasks, data model, quickstart, OpenAPI contract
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
uv run python -m pytest -v        # 88 tests: integration, AuthZ matrix, SLA unit + API, seed
uv run python -m ruff check .
uv run python -m bandit -r app
uv run python -m pip_audit

# Frontend (from frontend/)
npm run lint                      # ESLint
npm run build                     # tsc -b + vite build
npm run test:e2e                  # Playwright, Microsoft Edge channel, 4 SLA/auth tests
```

E2E tests start the backend and frontend automatically and use an isolated `e2e_tickets.db`.

## Pull request

Feature delivery for SLA tracking: [PR #1](https://github.com/UV-kumar-M/ticket-app-sdd/pull/1)
