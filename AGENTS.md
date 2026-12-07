# AGENTS.md

## Repo map
- Monorepo: `backend/` (FastAPI, Python 3.14+, uv) and `frontend/` (React 19, TypeScript strict, Vite, npm). No root package manager; run backend commands from `backend/`, frontend commands from `frontend/`.
- Source-of-truth docs: `docs/architecture.md` (system wiring), `.specify/memory/constitution.md` (non-negotiable delivery/security rules), `specs/<feature>/` (feature artifacts). Backend contract is `backend/SPEC.md` + `backend/openapi.json` (keep in sync).
- Read package-specific rules before editing: `backend/AGENTS.md` and `frontend/AGENTS.md`.

## Commands (PowerShell, Windows)
- Backend (`cd backend`): `uv sync`; copy `.env.example` -> `.env` and set `SECRET_KEY` (required; app fails without it). `uv run python -m alembic upgrade head` (required before serving on a fresh/changed DB). `uv run python -m uvicorn app.main:app --reload`. `uv run python -m app.seed` (idempotent).
- Backend checks (`cd backend`): `uv run python -m pytest -v` (integration/AuthZ tests; uses `tmp_path` SQLite and sets a test `SECRET_KEY` automatically). `uv run python -m ruff check .`. Security gates used by this repo: `uv run python -m bandit -r app`, `uv run python -m pip_audit`.
- Frontend (`cd frontend`): `npm install`. `npm run dev` (Vite, default `http://localhost:5173`). `npm run lint`. `npm run build` (runs `tsc -b` then `vite build`). `npm run test:e2e` (`playwright test`; docs/constitution require Microsoft Edge channel on Windows).

## Cross-cutting gotchas
- Backend is the behavior source of truth. Errors are RFC 9457 `application/problem+json` (see `backend/app/exceptions.py`); frontend parses them in `frontend/src/api/client.ts`.
- Auth/RBAC (backend): JWT HS256 bearer (`PyJWT`), Argon2id passwords (`pwdlib`), DB-verified current user. `employee` sees own tickets only / cannot delete or change status; `agent` manages all tickets and `/users`. `reporter_id`/comment `author_id` are derived from the token, not request body; public register forces `employee`.
- Schema changes go through Alembic only (`backend/alembic/`, `render_as_batch=True`); never use `create_all()` in app code. Local DB is `backend/tickets.db`; tests must never touch it.
- Frontend API calls must go through `frontend/src/api/client.ts` + endpoint wrappers; hooks own async/abort state. `VITE_API_BASE_URL` comes from `frontend/.env` (see `.env.example`); backend CORS allows `http://localhost:5173` / `http://127.0.0.1:5173` only.
- Known drift to watch: frontend types/UI still reflect earlier requester-id-based flows (`frontend/src/types/api.ts`, ticket/comment forms) while backend enforces token-derived identity/RBAC. When changing API contracts, update `backend/SPEC.md`, `backend/openapi.json`, backend schemas/routes/tests, and frontend `src/types/api.ts` + API/hooks/UI together.
- Follow spec-driven flow for features (`.specify/` templates; artifacts under `specs/`). Keep changes minimal and consistent with existing patterns.
