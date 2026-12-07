# Phase 0 Research: SLA Tracking for Support Tickets

**Feature**: `specs/001-sla-tracking/spec.md`  
**Date**: 2026-12-07  
**Status**: Complete (all clarifications resolved)

## 1. Business-hours SLA calculation (weekdays only)

- **Decision**: Calculate `sla_due_at` by adding a priority-based number of *clock hours* while counting only weekday time (Monday–Friday, UTC). Saturdays and Sundays are skipped entirely. The due date is computed once at ticket creation and stored as UTC.
- **Rationale**: Matches the spec assumption ("elapsed clock hours counted only on weekdays… a full weekday counts as 24 business hours") and the explicit priority mapping (critical 4h, high 8h, medium 24h, low 72h). A pure function makes edge cases (weekend boundaries, Friday rollover) deterministic and unit-testable.
- **Algorithm (deterministic)**:
  1. Normalize `created_at` to timezone-aware UTC.
  2. If `created_at` falls on Saturday/Sunday, advance to the next Monday 00:00:00 UTC before counting (no weekend time counts).
  3. Let `remaining = priority_hours`.
  4. While `remaining > 0`:
     - If current time is on a weekend, advance to next Monday 00:00:00 UTC (defensive; step 2 normally prevents this).
     - Compute `end_of_weekday = next Monday 00:00:00 UTC` boundary in effect? (Simpler: count in chunks but skip weekend days.) Practical approach: walk forward by the minimum of `remaining` hours and time until Saturday 00:00:00 UTC; if landing on weekend, jump over weekend.
  5. Return resulting UTC datetime.
- **Equivalent simpler implementation**: advance in 1-hour? No (inefficient). Use chunk arithmetic: add remaining hours; while result lands on Sat/Sun or crosses a weekend, add the 48-hour weekend gap. Also handle start-on-weekend.
- **Alternatives considered**:
  - *Calendar hours (no weekend skip)*: rejected; contradicts spec.
  - *Business working windows (e.g., 09:00–17:00 Mon–Fri)*: rejected; not specified and would conflict with "24 business hours = full weekday" assumption.
  - *Recalculate on priority/status change*: rejected; spec assumes due date calculated once at creation.

## 2. Priority-to-hours mapping

- **Decision**: `critical=4, high=8, medium=24, low=72` (business hours).
- **Rationale**: Directly mandated by FR-002.
- **Alternatives considered**: Configurable mapping — deferred (no requirement; hardcoded constant in `app/sla.py` is clear and testable).

## 3. Overdue / due-soon / on-track classification

- **Decision**:
  - `is_overdue = (status not in {"resolved","closed"}) AND (now_utc > sla_due_at)` (strictly greater than).
  - `due_soon = (not is_overdue) AND (status not in {"resolved","closed"}) AND (0 < sla_due_at - now_utc <= 4 hours)`.
  - `on_track = not is_overdue AND not due_soon` (includes resolved/closed, and active tickets with >4h remaining).
  - Summary counts partition scoped tickets exactly: `total = overdue + due_soon + on_track`.
- **Rationale**: Matches FR-005/FR-008/FR-009 and edge cases (resolved/closed never overdue/due_soon; already-overdue not due_soon; exact-boundary uses strict `>` for overdue per spec edge case).
- **Alternatives considered**:
  - *Treat due_soon as a subset that can overlap overdue*: rejected; would break partition/count consistency.
  - *Mark resolved-after-due as overdue*: rejected; spec explicitly says not overdue.

## 4. Storage & migration strategy

- **Decision**: Add `sla_due_at` as `DateTime(timezone=True), nullable=False` on `tickets` via a new Alembic migration. Migration backfills existing rows using the same weekday-only rule based on each row's `created_at` and `priority`. New rows set `sla_due_at` in application code at creation.
- **Rationale**: Constitution requires Alembic for schema changes and forbids `create_all()`. Non-null column needs backfill for existing data; computing from stored `created_at`/`priority` is deterministic and preserves historical meaning.
- **Implementation note**: The migration will contain a small, self-contained Python helper mirroring the SLA rule (migrations should not depend on app internals that may drift). The app uses `app/sla.py` as the single source of truth for runtime behavior; a unit test will assert migration-helper parity for representative cases (or share the rule via a stable import if acceptable).
- **Alternatives considered**:
  - *Nullable column with lazy backfill*: rejected; adds ambiguity and complicates `NOT NULL` invariant.
  - *Compute on read only (no column)*: rejected; spec states "store the calculated SLA due date on the ticket" (FR-004) and user asked for migration.

## 5. API surface

- **Decision**:
  - Extend `TicketResponse` / `TicketDetailResponse` with `sla_due_at` (UTC datetime) and `is_overdue` (bool).
  - Add `GET /tickets/sla-summary` returning `{total, overdue, due_soon, on_track}`.
  - Both require authentication (`CurrentUser`); summary/list/detail scoped by role/ownership (employee = own tickets; agent = all).
- **Rationale**: Minimal additive contract; keeps existing endpoints stable. `is_overdue` is derived (not stored) so it reflects current time at response time.
- **Alternatives considered**:
  - *Embed summary in list response*: rejected; changes existing contract shape and couples concerns.
  - *Separate `/sla/summary` path*: acceptable but `/tickets/sla-summary` keeps resource grouping clear.

## 6. Frontend auth wiring

- **Decision**: Add a typed `authApi` (`POST /auth/token` as form-encoded, `GET /auth/me`) and extend `api/client.ts` to attach `Authorization: Bearer <token>` from an in-memory/localStorage token store. Add `useAuth` hook and a minimal login form/gate. On 401 responses, clear session and return to login.
- **Rationale**: Backend already implements OAuth2 password flow + JWT + `/auth/me`; frontend currently lacks token wiring and will fail against protected endpoints. Wiring through the existing typed wrapper satisfies the constitution (no ad-hoc fetch).
- **Alternatives considered**:
  - *Cookie-based auth*: rejected; backend uses Bearer tokens.
  - *Skip auth UI and hardcode token*: rejected; insecure and fails acceptance criteria.

## 7. Frontend SLA UI

- **Decision**: Add `SlaSummaryBar` (dashboard counts) and `SlaBadge` (Overdue/On track) plus formatted `sla_due_at` on ticket card/detail. Add `useSlaSummary` hook. Refresh summary when tickets refresh/mutate.
- **Rationale**: Directly satisfies FR-013/FR-014/SC-002/SC-006 with small, isolated components.
- **Alternatives considered**:
  - *Client-side-only summary calculation*: would diverge from API; backend summary is the source of truth (also required by FR-007/FR-010).

## 8. Testing strategy

- **Decision**:
  - Backend unit tests (`test_sla.py`): priority mapping, weekday rollover, weekend start, Fri->Mon carryover, exact-boundary overdue, resolved/closed not overdue, due-soon window.
  - Backend API tests (extend `test_api.py`): `sla_due_at`/`is_overdue` present on create/list/detail; summary counts and role scoping; 401/403 behavior.
  - Frontend: typecheck/lint/build; Playwright E2E (Edge channel) for login + SLA badge + summary bar.
- **Rationale**: Constitution mandates pytest/httpx, E2E, ruff, TS strict checks. Pure SLA module enables high-confidence edge-case coverage.

## Resolved clarifications

No unresolved `NEEDS CLARIFICATION` items remain. All technical context items are concrete and aligned with the existing codebase and constitution.
