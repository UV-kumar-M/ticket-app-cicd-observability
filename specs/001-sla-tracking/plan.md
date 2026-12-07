# Implementation Plan: SLA Tracking for Support Tickets

**Branch**: `001-sla-tracking` | **Date**: 2026-12-07 | **Spec**: `specs/001-sla-tracking/spec.md`
**Input**: Feature specification from `specs/001-sla-tracking/spec.md`

## Summary

Add end-to-end SLA tracking to the existing Support Ticket App. The backend will store a UTC `sla_due_at` on each ticket (calculated once at creation from priority using weekday-only business hours), expose derived `is_overdue` and `sla_state` (overdue/due_soon/on_track) on ticket responses, and provide a role-scoped `GET /tickets/sla-summary` endpoint. The frontend will add JWT Bearer auth wiring (token storage + authenticated API client + login/session handling) and display per-ticket SLA due date/badges plus a dashboard SLA summary bar. Delivery follows the constitution: spec-driven artifacts, Alembic migration (no `create_all()`), RFC 9457 errors, strict RBAC/ownership, and required test gates.

## Technical Context

**Language/Version**: Python 3.14+ (backend), TypeScript ~5.x strict (frontend)  
**Primary Dependencies**: FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic, PyJWT (HS256), pwdlib[argon2] (backend); React 19, Vite, typed fetch API wrapper (frontend)  
**Storage**: SQLite file DB (`backend/tickets.db`) via SQLAlchemy; schema changes via Alembic only  
**Testing**: pytest + httpx/FastAPI TestClient (backend); Playwright (Microsoft Edge channel, Windows) for E2E; frontend typecheck/lint/build gates  
**Target Platform**: Local Windows development (PowerShell), browser-based SPA + local FastAPI server  
**Project Type**: Web application (`backend/` + `frontend/`)  
**Performance Goals**: SLA summary computed per request with simple aggregate counts; p95 < 200ms for list/summary on local dataset; no background jobs  
**Constraints**: No `create_all()`; RFC 9457 error shape for all errors; JWT verified against DB on every protected request; strict RBAC + ownership; secrets only in `.env`; no ad-hoc untyped fetch in feature code; preserve existing API behavior except additive SLA fields/endpoint  
**Scale/Scope**: Small support desk (hundreds to low-thousands tickets); single-tenant; 1 new endpoint, 1 new column, 1 pure backend module, frontend auth wiring + SLA UI additions

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Gate | Status | Notes |
|------|--------|-------|
| I. Spec-Driven Delivery | PASS | Work is on feature branch `001-sla-tracking` with spec/plan/tasks artifacts; no implementation before artifacts. |
| II. Backend Standards | PASS | Changes confined to `backend/`; Python/FastAPI/Pydantic v2/SQLAlchemy 2.0; schema change via Alembic migration; RFC 9457 preserved; ruff required before merge. |
| III. Frontend Standards | PASS | Changes confined to `frontend/`; React 19 + TS strict + Vite; all API calls remain through typed `src/api/client.ts` wrapper; Playwright Edge-channel E2E planned. |
| IV. Security & Access Control | PASS | Reuses existing Argon2id + HS256 JWT + DB-verified `get_current_user`; new SLA summary/ticket SLA data protected and role/ownership-scoped; no secrets hardcoded. |
| V. Quality Gates & Merge Discipline | PASS | Plan includes pytest/httpx, frontend lint/type/build, and Playwright E2E acceptance; work delivered via feature branch/PR. |

**Pre-Phase-0 gate result**: PASS (no violations).

## Project Structure

### Documentation (this feature)

```text
specs/001-sla-tracking/
├── plan.md              # This file
├── research.md          # Phase 0 output
├── data-model.md        # Phase 1 output
├── quickstart.md        # Phase 1 output (validation guide)
├── contracts/
│   └── openapi-sla.yaml # Phase 1 output (SLA API contract delta)
└── tasks.md             # Phase 2 output (/speckit.tasks - NOT created here)
```

### Source Code (repository root)

```text
backend/
├── alembic/
│   └── versions/
│       └── <new>_add_sla_due_at_to_tickets.py   # Alembic migration (adds/backfills sla_due_at)
├── app/
│   ├── main.py          # add GET /tickets/sla-summary; include sla_due_at/is_overdue in ticket payloads
│   ├── models.py        # add Ticket.sla_due_at (UTC DateTime, non-null)
│   ├── schemas.py       # add sla_due_at + is_overdue to ticket responses; add SlaSummaryResponse
│   ├── sla.py           # NEW pure SLA calculation module (business-hours due date + overdue/due-soon logic)
│   ├── auth.py          # reuse as-is (DB-verified JWT)
│   └── ...              # config/database/exceptions unchanged unless needed
└── tests/
    ├── test_api.py     # extend with SLA/auth-scoped API tests
    └── test_sla.py      # NEW unit tests for pure SLA calculation edge cases

frontend/
├── src/
│   ├── api/
│   │   ├── client.ts    # extend to attach Bearer token (auth-aware typed wrapper)
│   │   ├── ticketsApi.ts# add getSlaSummary(); keep typed ticket calls
│   │   └── authApi.ts   # NEW login/me calls (typed)
│   ├── types/
│   │   └── api.ts       # add sla_due_at/is_overdue + SlaSummary types; align auth types
│   ├── hooks/
│   │   ├── useAuth.ts   # NEW auth/session state (token, current user)
│   │   ├── useTickets.ts# include auth-aware refresh; preserve filters/paging
│   │   └── useSlaSummary.ts # NEW dashboard summary state
│   ├── components/
│   │   ├── auth/        # NEW LoginForm / auth gate (minimal)
│   │   ├── tickets/     # show SLA due date + overdue/on-track badge in card/detail
│   │   └── common/      # SlaSummaryBar / SlaBadge
│   ├── App.tsx          # gate on auth; render SLA summary bar + existing workspace
│   └── App.css/index.css# styles for badges/summary bar
└── tests/e2e/           # Playwright (Edge channel) SLA/auth flows
```

**Structure Decision**: Web application using the existing `backend/` and `frontend/` roots. No new top-level projects. Backend SLA logic is isolated in a pure `app/sla.py` module for deterministic unit testing; API surface changes are additive.

## Phase 0: Research (output: `research.md`)

Research tasks dispatched (all resolved; no NEEDS CLARIFICATION remained):

| Unknown / Decision | Research Task | Outcome |
|--------------------|---------------|---------|
| "Business hours excluding Sat/Sun" with hour targets | Define exact clock-hour weekday counting rule and boundary behavior | Count elapsed clock hours, advancing only Mon-Fri UTC; skip Sat/Sun entirely; weekend start rolls forward to next Monday 00:00 UTC before counting (documented). |
| SLA due date storage & existing rows | How to add non-null `sla_due_at` safely with Alembic/SQLite | Add column with Alembic migration; backfill existing rows from `created_at`+priority using same pure function; enforce non-null after backfill. |
| Overdue/due-soon classification | Confirm exact boolean rules and partitioning | `is_overdue = status not in {resolved,closed} AND now_utc > sla_due_at`; `due_soon = not overdue AND status active AND sla_due_at - now_utc <= 4h AND > 0`; `on_track = remainder` so total = overdue+due_soon+on_track. |
| Role scoping for summary | How to scope counts consistently with list/detail | Reuse existing ownership rule: employee => `reporter_id == current_user.id`; agent => no owner filter. Same predicate for list/detail/summary. |
| Frontend auth wiring | Minimal JWT wiring compatible with existing backend | Typed `authApi` (POST /auth/token form-encoded, GET /auth/me); client injects `Authorization: Bearer <token>`; 401 clears session/prompts login; keep wrapper as sole fetch boundary. |
| Endpoint shape | Contract for SLA summary | `GET /tickets/sla-summary` returns `{total, overdue, due_soon, on_track}`; scoped by role; RFC 9457 errors/401/403 as existing. |

See `specs/001-sla-tracking/research.md` for full decisions/rationale/alternatives.

## Phase 1: Design & Contracts (outputs: data-model.md, contracts/, quickstart.md)

### Design decisions

1. **Pure SLA module (`backend/app/sla.py`)**
   - `BUSINESS_HOURS_BY_PRIORITY = {"critical":4, "high":8, "medium":24, "low":72}`
   - `calculate_sla_due_at(created_at: datetime, priority: str) -> datetime` (UTC, weekday-only clock hours; skips Sat/Sun; deterministic)
   - `is_overdue(*, status: str, sla_due_at: datetime, now: datetime) -> bool`
   - `classify_sla(*, status: str, sla_due_at: datetime, now: datetime) -> Literal["overdue","due_soon","on_track"]` (4-hour due-soon window; active statuses only for due_soon)
   - No DB/FastAPI imports => unit-testable in isolation.

2. **Data model change (Alembic)**
   - Add `tickets.sla_due_at` `DateTime(timezone=True)` NOT NULL.
   - Migration backfills per row: compute from `created_at` + `priority` using the same business-hours rule (implemented in migration as a small pure helper to avoid app import fragility, or via shared logic copied conservatively; prefer a self-contained migration helper mirroring the rule).
   - Downgrade drops `sla_due_at`.

3. **Schema/API changes (additive)**
   - `TicketResponse` / `TicketDetailResponse`: add `sla_due_at: UTCDatetime`, `is_overdue: bool`, and `sla_state: Literal["overdue","due_soon","on_track"]` (computed at serialization/service layer from the same `now`; not DB columns).
   - New `SlaSummaryResponse { total, overdue, due_soon, on_track }` (all ints >= 0).
   - New endpoint `GET /tickets/sla-summary` (auth required; role-scoped). Place before `/{ticket_id}` or keep explicit path (already a literal segment - safe but register before dynamic route for clarity).
   - `POST /tickets` sets `sla_due_at = calculate_sla_due_at(utc_now(), payload.priority)` at creation; never recomputed on PATCH.

4. **Role/ownership scoping**
   - Reuse `_ensure_ticket_access` for detail/patch/comment paths.
   - List and summary apply identical base filter: agent => all; employee => `Ticket.reporter_id == current_user.id`.

5. **Frontend auth wiring**
   - `api/client.ts`: add token provider/header injection (`Authorization: Bearer`); keep RFC 9457 parsing. On 401, emit/handle session-cleared signal.
   - `api/authApi.ts`: `login(username,password)` (form-encoded `OAuth2PasswordRequestForm`), `me()`.
   - `hooks/useAuth.ts`: holds token (memory + localStorage) and current user; exposes login/logout; gates app.
   - Update `App.tsx` to render login when unauthenticated; once authenticated load tickets/users/summary.
   - Update create-ticket flow to not require reporter selection for employees (backend derives reporter); keep UX coherent with role (agents may still act as current user; align with existing API contract).

6. **Frontend SLA UI**
   - `SlaSummaryBar` component shows total/overdue/due_soon/on_track for signed-in scope.
   - `SlaBadge` (Overdue / Due soon / On track) driven by `sla_state` on `TicketCard` and `TicketDetailView`, using the same classification as the summary; display `sla_due_at` formatted with existing date formatter (local display, UTC-sourced value).
   - `useSlaSummary` hook fetches `/tickets/sla-summary` (abortable, refreshable).

7. **Error handling & security**
   - No new error shapes; reuse Problem Details handlers.
   - Summary endpoint requires `CurrentUser` (401/403 handled by existing deps).
   - No secrets added; `.env` remains source for JWT secret.

### Contracts

- `specs/001-sla-tracking/contracts/openapi-sla.yaml` documents the additive contract: `TicketResponse` SLA fields, `TicketDetailResponse` inheritance, `SlaSummaryResponse`, and `GET /tickets/sla-summary` (including 401 Problem Details).

### Quickstart (validation)

- `specs/001-sla-tracking/quickstart.md` provides runnable validation scenarios (migration, backend tests, manual API checks, frontend run) mapped to acceptance criteria. It references contracts/data-model; no implementation code.

## Post-Design Constitution Check

| Gate | Status | Notes |
|------|--------|-------|
| I. Spec-Driven Delivery | PASS | Plan + research + data-model + contract + quickstart produced before implementation/tasks. |
| II. Backend Standards | PASS | Alembic migration planned; no `create_all()`; RFC 9457 unchanged; pure module + typed schemas. |
| III. Frontend Standards | PASS | Typed wrapper remains sole API boundary; React 19/TS strict/Vite; Playwright Edge E2E in validation. |
| IV. Security & Access Control | PASS | JWT DB-verified; role/ownership enforced on summary and ticket views; no secrets committed. |
| V. Quality Gates & Merge Discipline | PASS | pytest/httpx, ruff, tsc/eslint/build, Playwright Edge defined as merge gates. |

**Post-Phase-1 gate result**: PASS. No violations; Complexity Tracking not required.

## Complexity Tracking

> No constitution violations. Table intentionally empty.

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| (none) | — | — |
