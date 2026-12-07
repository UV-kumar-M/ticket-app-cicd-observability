# Quickstart Validation: SLA Tracking for Support Tickets

**Feature**: `specs/001-sla-tracking/spec.md`  
**Date**: 2026-12-07  
**Purpose**: Runnable validation scenarios to prove the SLA feature works end-to-end. This is a validation guide (no implementation code).

## Prerequisites

- Python 3.14+ with `uv` available (backend)
- Node.js/npm available (frontend)
- Microsoft Edge installed (Playwright E2E, Windows)
- Repo at `D:\Day13\ticket-app-sdd` on branch `001-sla-tracking`

## Setup

### Backend

```powershell
cd D:\Day13\ticket-app-sdd\backend
# ensure .env exists with SECRET_KEY (see .env.example)
uv sync
uv run alembic upgrade head
uv run python -m app.seed   # optional: seed demo users/tickets
uv run uvicorn app.main:app --reload
```

### Frontend

```powershell
cd D:\Day13\ticket-app-sdd\frontend
npm install
# ensure VITE_API_BASE_URL points to backend (e.g. http://127.0.0.1:8000)
npm run dev
```

## Automated validation (merge gates)

Run from the indicated directory.

```powershell
# Backend lint
cd D:\Day13\ticket-app-sdd\backend
uv run ruff check .

# Backend tests (pytest + httpx/TestClient)
uv run pytest -q

# Frontend typecheck/build/lint
cd D:\Day13\ticket-app-sdd\frontend
npm run lint
npm run build

# E2E (Playwright, Microsoft Edge channel on Windows) - after backend+frontend running
npx playwright test --project="msedge"
```

**Expected**: all commands exit 0; no ruff violations; pytest includes SLA unit + API tests passing; Playwright SLA/auth scenarios pass.

## Manual end-to-end scenarios

### Scenario A — SLA due date set on creation (US1, FR-001..FR-004)

1. Sign in as an employee (or register then sign in).
2. Create a ticket with priority `critical`.
3. Call/observe `POST /tickets` response (or ticket detail in UI).
4. **Expected**: response includes `sla_due_at` (UTC) = creation time + 4 business hours (weekdays only) and `is_overdue` boolean. Ticket detail/list shows the same due date.

Repeat for `high` (8h), `medium` (24h), `low` (72h).

### Scenario B — Overdue/on-track indicator (US1, FR-005..FR-006, FR-014)

1. Create/open a ticket whose `sla_due_at` is in the past (or simulate by creating a critical ticket and advancing time in tests; manual check via a seeded/adjusted record only in dev DB).
2. View ticket list and detail.
3. **Expected**: active ticket past due shows Overdue badge and `is_overdue: true`.
4. Change status to `resolved` (agent) or use a resolved ticket past due.
5. **Expected**: resolved/closed ticket is NOT marked overdue.

### Scenario C — Role-scoped SLA summary (US2, FR-007..FR-011, FR-013, FR-015)

1. As agent, call `GET /tickets/sla-summary` with Bearer token.
2. **Expected**: JSON `{total, overdue, due_soon, on_track}` counts include all tickets; `total == overdue + due_soon + on_track`.
3. As employee A, call `GET /tickets/sla-summary`.
4. **Expected**: counts include only employee A's tickets.
5. Open dashboard UI.
6. **Expected**: SLA summary bar shows the same four counts for the signed-in user's scope; the number
   of tickets showing each badge (Overdue / Due soon / On track) matches the corresponding summary
   count, and `total == overdue + due_soon + on_track`.

### Scenario D — Auth required / ownership enforced (US3, FR-012)

1. Call `GET /tickets`, `GET /tickets/{id}`, `GET /tickets/sla-summary` without `Authorization`.
2. **Expected**: `401` Problem Details (`application/problem+json`) with Bearer challenge semantics per existing API.
3. As employee A, request employee B's ticket.
4. **Expected**: `403` Problem Details (ownership denied).

### Scenario E — Weekend boundary (edge case)

1. (Unit-tested) Create/compute SLA for a ticket created on Friday 22:00:00 UTC with priority `high` (8h).
2. **Expected**: due date rolls over weekend to Monday 06:00:00 UTC (skips Sat/Sun). A Saturday-created ticket starts counting from Monday 00:00:00 UTC.

## Evidence to capture for PR

- `uv run ruff check .` output (clean)
- `uv run pytest -q` output (all passing, including new SLA tests)
- `npm run lint` + `npm run build` output
- Playwright run output (Edge channel)
- Screenshot or recording of dashboard showing SLA summary bar + ticket badges (optional but helpful)

## References

- Spec: `specs/001-sla-tracking/spec.md`
- Plan: `specs/001-sla-tracking/plan.md`
- Data model: `specs/001-sla-tracking/data-model.md`
- Contract: `specs/001-sla-tracking/contracts/openapi-sla.yaml`
