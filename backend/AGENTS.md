# AGENTS.md — Secure Ticket API (Day 12)

## 1. Project Overview
A persistent, spec-driven, security-hardened REST API for managing support tickets, users, and comments, built with FastAPI, SQLAlchemy 2.0, Alembic, `pwdlib[argon2]`, and `PyJWT`.

## 2. Tech Stack & Layout
- **Runtime**: Python 3.14+, FastAPI, Uvicorn, SQLAlchemy 2.0 (`DeclarativeBase`, `Mapped`, `mapped_column`), Alembic, SQLite (`sqlite:///./tickets.db`), Pydantic v2, `pydantic-settings`, `pwdlib[argon2]`, `PyJWT`
- **Testing & Security**: `pytest`, `httpx`, `ruff`, `bandit`, `pip-audit`
- **Directory Structure**:
  - `app/__init__.py`
  - `app/config.py` — Typed `pydantic-settings` config (`SecretStr` for `SECRET_KEY`, CORS origins)
  - `app/database.py` — SQLAlchemy engine, `SessionLocal`, `Base`, `get_db()` dependency
  - `app/models.py` — ORM models (`User` with `password_hash` and `employee|agent` role, `Ticket`, `Comment`)
  - `app/schemas.py` — Pydantic v2 schemas, enums, `UserRegister`, `TokenResponse`, pagination wrapper
  - `app/auth.py` — Argon2id hashing/verification, PyJWT encode/decode, `CurrentUser` and `AgentUser` dependencies
  - `app/exceptions.py` — Domain exceptions + RFC 7807 `application/problem+json` handlers (forwarding `WWW-Authenticate` headers)
  - `app/main.py` — FastAPI app, explicit-origin CORS, auth/user/ticket/comment routes, exception handlers
  - `app/seed.py` — Idempotent synthetic data seeder (Argon2id-hashed passwords)
  - `alembic/` — Migration environment (`render_as_batch=True` for SQLite) & versioned scripts
  - `tests/test_api.py` — Integration + positive/negative AuthZ matrix tests on an isolated `tmp_path` SQLite DB
  - `openapi.json` — Exported OpenAPI 3.1 contract matching `SPEC.md`
  - `THREATS.md` — 5-threat security model and mitigations
  - `README.md` — Setup, auth, migration, seed, run, security scan, and test instructions

## 3. Commands (`uv`)
- **Run migrations**: `uv run python -m alembic upgrade head`
- **Seed synthetic data**: `uv run python -m app.seed`
- **Start dev server**: `uv run python -m uvicorn app.main:app --reload`
- **Export OpenAPI JSON**: `uv run python -c "import json; from app.main import app; open('openapi.json', 'w').write(json.dumps(app.openapi(), indent=2))"`
- **Run integration & AuthZ tests**: `uv run python -m pytest -v`
- **Lint check**: `uv run python -m ruff check .`
- **SAST scan**: `uv run python -m bandit -r app`
- **Dependency audit**: `uv run python -m pip_audit`

## 4. Non-Negotiable Engineering & Security Rules
1. **Spec-First**: `SPEC.md` and `openapi.json` are the contract. Keep both in sync with routes and schemas.
2. **Password & Secret Hygiene**: Hash passwords with Argon2id (`pwdlib`); never store, log, or return plaintext passwords or hashes. Load `SECRET_KEY` from `.env` via `pydantic-settings` (`SecretStr`), never hardcode secrets, and keep `.env` in `.gitignore`.
3. **Server-Derived Identity**: Always derive `reporter_id` and `author_id` from `CurrentUser` (JWT `sub`), never from client request bodies. Force `role="employee"` on public `/auth/register`.
4. **RBAC Enforcement**: Enforce `employee` (own tickets only; cannot delete tickets or change `status`) vs. `agent` (all tickets and `/users`). Return `401` (`WWW-Authenticate: Bearer`) for unauthenticated requests and `403` for unauthorized requests via Problem Details.
5. **Explicit CORS**: Configure `CORSMiddleware` using `settings.cors_origins` (never wildcard `*` with credentials).
6. **Zero SQL Injection**: Use SQLAlchemy 2.0 ORM (`select()`, `.where()`, `.limit()`, `.offset()`, `db.get()`) exclusively. Never build SQL strings with f-strings, `%`, or `+`.
7. **Migration Discipline**: Manage all schema changes with Alembic (`render_as_batch=True`). Never call `Base.metadata.create_all()` in `app/main.py`.
8. **Isolated Testing**: Override `get_db` in `tests/test_api.py` to use `tmp_path` SQLite, and set a test `SECRET_KEY` env var before importing `app.main`. Never mutate `tickets.db`.
9. **Zero Critical/High Findings**: `ruff check .`, `bandit -r app`, and `pip_audit` must pass with zero errors and zero open critical/high findings.