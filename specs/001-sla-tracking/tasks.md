---
description: "Task list for SLA Tracking for Support Tickets"
---

# Tasks: SLA Tracking for Support Tickets

**Input**: Design documents from `/specs/001-sla-tracking/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/openapi-sla.yaml, quickstart.md

**Tests**: Included. Although the feature spec does not request TDD, the project constitution (Principles II, III, V) and plan.md make pytest/httpx unit+API tests and Playwright Edge E2E tests mandatory merge gates.

**Organization**: Tasks are grouped by user story so each story can be implemented and validated independently after the shared foundation is in place.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: User story this task belongs to (`US1`, `US2`, `US3`)
- Every task includes an exact file path

## Path Conventions

Web application: `backend/` (FastAPI) and `frontend/` (React/Vite) at repository root.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Install the E2E toolchain required by the constitution and prepare reproducible E2E prerequisites.

- [X] T001 [P] Add `@playwright/test` to `devDependencies` and a `"test:e2e": "playwright test"` script in `frontend/package.json`
- [X] T002 [P] Create `frontend/playwright.config.ts` with `testDir: './tests/e2e'`, a Microsoft Edge project (`channel: 'msedge'`), `baseURL: 'http://127.0.0.1:5173'`, and `webServer` entries for the backend (`uv run uvicorn app.main:app`) and frontend (`npm run dev`)
- [X] T003 [P] Create `frontend/tests/e2e/README.md` documenting E2E prerequisites: `uv run alembic upgrade head`, `uv run python -m app.seed`, seeded credentials (`ada@example.com` / `employee-ada-2026`, `grace@example.com` / `agent-grace-2026`), and the Edge channel requirement

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: SLA calculation, schema/migration, seeding, and frontend authentication plumbing that every user story needs.

**âš ï¸ CRITICAL**: No user story work can begin until this phase is complete.

- [X] T004 [P] Implement `backend/app/sla.py` as a pure module with `BUSINESS_HOURS_BY_PRIORITY`, `calculate_sla_due_at(created_at, priority)`, `is_overdue(*, status, sla_due_at, now)`, and `classify_sla(*, status, sla_due_at, now)` returning `overdue | due_soon | on_track`; honor `data-model.md` `Ticket.priority`, `Ticket.status`, and `Ticket.created_at`, plus the 4-hour due-soon window from `data-model.md` `SLA Summary.due_soon`
- [X] T005 [P] Add `Ticket.sla_due_at` to `backend/app/models.py` as `DateTime(timezone=True)`, `nullable=False`, immutable after creation, matching `data-model.md` `Ticket.sla_due_at`
- [X] T006 Create `backend/alembic/versions/<new_revision>_add_sla_due_at_to_tickets.py` with `down_revision = "9df23985367c"`: add a nullable column, backfill every row from `created_at` + `priority` using a self-contained weekday-only helper, then alter to `NOT NULL`; downgrade drops the column, preserving `data-model.md` `Ticket.sla_due_at`
- [X] T007 Update `backend/app/seed.py` to set `sla_due_at` on every seeded ticket via `calculate_sla_due_at(created_at, priority)`, satisfying `data-model.md` `Ticket.sla_due_at` (depends on T004)
- [X] T008 [P] Create `frontend/src/api/tokenStore.ts` with in-memory + `localStorage` token get/set/clear helpers and a stable storage key
- [X] T009 [P] Update `frontend/src/types/api.ts` to change `UserRole` to `'employee' | 'agent'` per `data-model.md` `User.role` and add `TokenResponse` and login credential types matching `backend/app/schemas.py`
- [X] T010 [P] Create `frontend/src/api/authApi.ts` with typed `login(email, password)` (`application/x-www-form-urlencoded` to `POST /auth/token`) and `me()` (`GET /auth/me`) through `apiRequest`
- [X] T011 Update `frontend/src/api/client.ts` to support form-encoded bodies, attach `Authorization: Bearer <token>` from `frontend/src/api/tokenStore.ts`, and expose an unauthorized-handler registration used on `401` responses
- [X] T012 Create `frontend/src/hooks/useAuth.ts` holding token + current user, exposing `login`, `logout`, and session state, using `frontend/src/api/authApi.ts`
- [X] T013 Create `frontend/src/components/auth/LoginForm.tsx` (email/password form with labels, `ApiError` field mapping, submit state) and matching auth styles
- [X] T014 Update `frontend/src/App.tsx` to gate the existing workspace behind `useAuth` and render `LoginForm` when unauthenticated

**Checkpoint**: SLA module, database column/migration, seeded data, and authenticated frontend shell are ready.

---

## Phase 3: User Story 1 - See SLA Due Date and Overdue Status on Tickets (Priority: P1) ðŸŽ¯ MVP

**Goal**: Every ticket response and view exposes a stored SLA due date and a correct overdue/due-soon/on-track badge.

**Independent Test**: Create tickets of each priority and confirm `POST /tickets`, `GET /tickets`, and `GET /tickets/{id}` return the expected `sla_due_at`/`is_overdue`/`sla_state`, and the list/detail UI shows the due date with an accurate badge; resolve a past-due ticket and confirm it is no longer overdue.

### Tests for User Story 1

- [X] T015 [P] [US1] Create `backend/tests/test_sla.py` covering the 4/8/24/72 mapping, Friday 22:00 + high â†’ Monday 06:00, Saturday start â†’ Monday 00:00, strict `>` overdue boundary, resolved/closed never overdue, and `0 < remaining <= 4h` due-soon classification
- [X] T016 [P] [US1] Extend `backend/tests/test_api.py` with create/list/detail SLA assertions (`sla_due_at`, `is_overdue`, `sla_state`) for every priority, a resolved past-due ticket not overdue, and a migration test asserting `tickets.sla_due_at` exists, is non-null, and is backfilled; run tests and confirm they fail before T017â€“T019

### Implementation for User Story 1

- [X] T017 [US1] Extend `TicketResponse` in `backend/app/schemas.py` with `sla_due_at: UTCDatetime`, `is_overdue: bool`, and `sla_state: Literal["overdue","due_soon","on_track"]` per `data-model.md` `Ticket.sla_due_at`, `Ticket.is_overdue`, and `Ticket.sla_state`
- [X] T018 [US1] Update `create_ticket` in `backend/app/main.py` to capture one `utc_now()`, persist it as `created_at`, and set `sla_due_at = calculate_sla_due_at(now, payload.priority.value)` from that same value per `data-model.md` `Ticket.created_at` and `Ticket.sla_due_at`; never recompute on PATCH
- [X] T019 [US1] Add a `_ticket_response(ticket, now)` helper in `backend/app/main.py` that computes `sla_state` via `app.sla.classify_sla` and derives `is_overdue = sla_state == "overdue"`, using the same `now` for `POST /tickets`, `GET /tickets` items, and `GET /tickets/{ticket_id}` detail, honoring `data-model.md` `Ticket.sla_state`, `Ticket.is_overdue`, and `Ticket.status`
- [X] T020 [P] [US1] Add `sla_due_at: string`, `is_overdue: boolean`, and `sla_state: 'overdue' | 'due_soon' | 'on_track'` to the `Ticket` interface in `frontend/src/types/api.ts` per `data-model.md` `Ticket.sla_state`
- [X] T021 [P] [US1] Create `frontend/src/components/common/SlaBadge.tsx` rendering an accessible `Overdue`, `Due soon`, or `On track` badge from a `slaState: 'overdue' | 'due_soon' | 'on_track'` prop per `data-model.md` `Ticket.sla_state` (do not duplicate classification rules in the component)
- [X] T022 [US1] Add formatted `sla_due_at` (`<time dateTime=...>`) and `SlaBadge` (with `slaState={ticket.sla_state}`) to `frontend/src/components/tickets/TicketCard.tsx`
- [X] T023 [US1] Add formatted `sla_due_at` and `SlaBadge` (with `slaState={ticket.sla_state}`) to the ticket metadata section of `frontend/src/components/tickets/TicketDetailView.tsx`
- [X] T024 [US1] Add sla badge/due-date styles (including WCAG AA contrast) to `frontend/src/components/common/common.css`
- [X] T025 [US1] Create `frontend/tests/e2e/sla-ticket.spec.ts` that signs in as an employee, creates `critical` and `high` tickets, asserts list + detail show a due date and the correct badge, and measures view-render-to-badge-visible elapsed time with `performance.now()` asserting it is under 2 seconds (SC-002)

**Checkpoint**: User Story 1 is fully functional and independently testable (MVP).

---

## Phase 4: User Story 2 - View an SLA Summary Dashboard (Priority: P2)

**Goal**: A role-scoped `{total, overdue, due_soon, on_track}` summary is returned by the API and displayed in a dashboard bar.

**Independent Test**: Seed/adjust tickets into known SLA states, call `GET /tickets/sla-summary` as an agent and as two employees, and confirm counts partition correctly (`total == overdue + due_soon + on_track`) and respect role scope; confirm the dashboard bar shows the same counts.

### Tests for User Story 2

- [X] T026 [P] [US2] Extend `backend/tests/test_api.py` with summary tests: agent sees all, employee sees only own, zero-ticket scope returns zeros, resolved/closed are on_track, due-soon excludes overdue/resolved/closed, and the partition invariant holds; set deterministic `sla_due_at` values through the DB session fixture

### Implementation for User Story 2

- [X] T027 [US2] Add `SlaSummaryResponse` to `backend/app/schemas.py` with `total`, `overdue`, `due_soon`, and `on_track` as integers `>= 0`, matching `data-model.md` `SLA Summary.total`, `SLA Summary.overdue`, `SLA Summary.due_soon`, and `SLA Summary.on_track`
- [X] T028 [US2] Implement `GET /tickets/sla-summary` in `backend/app/main.py` (registered before `GET /tickets/{ticket_id}`) requiring `CurrentUser`, applying the employee `Ticket.reporter_id == current_user.id` filter per `data-model.md` `Ticket.reporter_id`, classifying all scoped tickets at one `now`, and returning `SlaSummaryResponse` per `data-model.md` `SLA Summary.total`, `SLA Summary.overdue`, `SLA Summary.due_soon`, and `SLA Summary.on_track`
- [X] T029 [P] [US2] Add the `SlaSummary` interface to `frontend/src/types/api.ts`
- [X] T030 [US2] Add `getSlaSummary(signal?)` to `frontend/src/api/ticketsApi.ts` calling `GET /tickets/sla-summary` through `apiRequest`
- [X] T031 [US2] Create `frontend/src/hooks/useSlaSummary.ts` with abortable loading, error, and refresh behavior (depends on T030)
- [X] T032 [P] [US2] Create `frontend/src/components/common/SlaSummaryBar.tsx` showing total/overdue/due soon/on track with accessible labels and non-color-only meaning
- [X] T033 [US2] Integrate `useSlaSummary` and `SlaSummaryBar` into `frontend/src/App.tsx`, and refresh the summary whenever tickets are created, updated, or deleted
- [X] T034 [US2] Create `frontend/tests/e2e/sla-summary.spec.ts` asserting an employee sees own-ticket counts and an agent sees all-ticket counts, with the bar visible and partition-consistent with ticket badges (`total == overdue + due_soon + on_track`; each badge count equals its summary bucket)

**Checkpoint**: User Stories 1 and 2 work independently and the summary matches per-ticket classifications.

---

## Phase 5: User Story 3 - Authenticated Access to SLA Information (Priority: P3)

**Goal**: SLA data requires a valid session, expired sessions return users to login, and role/ownership scoping is visible and enforced.

**Independent Test**: Call all ticket/SLA endpoints without a token (expect `401` Problem Details), request another employee's ticket (expect `403`), and verify employee views/listings/summary contain only their own tickets while agent views contain all.

### Tests for User Story 3

- [X] T035 [P] [US3] Extend `backend/tests/test_api.py` with `401` tests for `GET /tickets`, `GET /tickets/{id}`, and `GET /tickets/sla-summary` without `Authorization`, plus employee-B `403` on employee-A's ticket and role-scoped summary/list assertions

### Implementation for User Story 3

- [X] T036 [US3] Wire the `401` unauthorized handler in `frontend/src/hooks/useAuth.ts` and `frontend/src/api/client.ts` to clear the token, reset session state, and return the user to `LoginForm` with a session-expired message
- [X] T037 [US3] Add signed-in user name/role display and a logout control to `frontend/src/components/common/AppHeader.tsx` and its `App.tsx` usage
- [X] T038 [US3] Make the user directory role-aware per `data-model.md` `User.role`: skip agent-only `GET /users` for employees in `frontend/src/hooks/useUsers.ts`, fall back to the current user for reporter names in `frontend/src/App.tsx`, and remove `reporter_id` selection/submission from `frontend/src/components/tickets/CreateTicketForm.tsx` (identity is server-derived)
- [X] T039 [US3] Create `frontend/tests/e2e/auth-scope.spec.ts` verifying an unauthenticated visit shows only the login form, an employee sees only their own tickets/SLA data, and logout clears the session

**Checkpoint**: All three user stories are independently functional and access-controlled.

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: Contract/docs sync, cleanup, and full quality-gate validation.

- [X] T040 [P] Export the updated OpenAPI document to `backend/openapi.json` and confirm SLA fields/endpoint match `specs/001-sla-tracking/contracts/openapi-sla.yaml`
- [X] T041 [P] Update `backend/README.md` with the SLA migration/backfill, seed behavior, and SLA endpoint usage
- [X] T042 [P] Update `frontend/.env.example` and `frontend/tests/e2e/README.md` with authenticated API/E2E configuration notes
- [X] T043 [P] Refactor `frontend/src/App.tsx` so auth-gating/workspace coordination stays readable (extract subcomponents if needed), confirm zero raw `fetch` calls, and remove unused imports across changed files
- [X] T044 Run the full merge gates from `specs/001-sla-tracking/quickstart.md`: `uv run ruff check .`, `uv run pytest -q`, `npm run lint`, `npm run build`, and `npx playwright test --project=msedge`; fix all failures and verify quickstart scenarios Aâ€“E
- [X] T045 Run `uv run python -m bandit -r app` and `uv run python -m pip_audit`, and manually re-check `backend/app/auth.py` + `backend/app/main.py` for DB-verified JWT, summary RBAC/ownership, RFC 9457 error shapes, and no committed secrets

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies; can start immediately.
- **Foundational (Phase 2)**: Depends on Setup for E2E tooling; blocks every user story.
- **User Stories (Phases 3â€“5)**: All depend on Foundational completion.
  - US1 can start immediately after Foundational.
  - US2 depends on Foundational (`app/sla.py`, `sla_due_at`, auth shell) and benefits from US1's seeded/created tickets but does not require US1 code.
  - US3 depends on Foundational auth plumbing and verifies/enforces scoping across US1/US2 endpoints.
- **Polish (Phase 6)**: Depends on all desired user stories being complete.

### User Story Dependencies

- **US1 (P1)**: Start after Foundational; no dependency on US2/US3.
- **US2 (P2)**: Start after Foundational; uses the same pure SLA module and `sla_due_at` column, not US1's serialization code.
- **US3 (P3)**: Start after Foundational; its auth/ownership checks apply to US1/US2 endpoints but can be tested independently.

### Within Each User Story

- Tests are written first and must fail before implementation.
- Backend schema â†’ creation/serialization â†’ endpoint.
- Frontend types â†’ API wrapper/hook â†’ component â†’ integration.
- E2E task runs after the story's implementation tasks.

### Parallel Opportunities

- All Setup tasks marked `[P]` can run in parallel.
- Foundational: T004, T005, T008, T009, and T010 can run in parallel; T006 follows T005, T007 follows T004, and T011â€“T014 form the auth plumbing chain.
- US1: T015 and T016 (different test files), then T020 and T021 can run in parallel.
- US2: T026, T029, and T032 can run in parallel once T027/T028 contracts exist; T031 follows T030.
- US3: T035 is parallel with frontend work T036â€“T038.
- Polish: T040â€“T043 run in parallel; T044/T045 follow all changes.

---

## Parallel Example: User Story 1

```text
# Backend tests can be authored together:
Task: "Create backend/tests/test_sla.py ..."
Task: "Extend backend/tests/test_api.py ..."

# Frontend primitives can be authored together:
Task: "Add SLA fields to frontend/src/types/api.ts"
Task: "Create frontend/src/components/common/SlaBadge.tsx"
```

## Parallel Example: User Story 2

```text
Task: "Extend backend/tests/test_api.py with summary tests"
Task: "Add SlaSummary to frontend/src/types/api.ts"
Task: "Create frontend/src/hooks/useSlaSummary.ts"
Task: "Create frontend/src/components/common/SlaSummaryBar.tsx"
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1: Setup.
2. Complete Phase 2: Foundational (SLA module, migration, seed, auth shell).
3. Complete Phase 3: US1.
4. **STOP and VALIDATE**: run US1 unit/API tests and the `sla-ticket` E2E; verify due dates and badges in list/detail.

### Incremental Delivery

1. Setup + Foundational â†’ foundation ready.
2. US1 â†’ validate and demo (MVP: per-ticket SLA visibility).
3. US2 â†’ validate role-scoped dashboard summary.
4. US3 â†’ validate authentication/session expiry and ownership scoping.
5. Polish â†’ contract/docs sync and full quality-gate run.

### Parallel Team Strategy

1. Team completes Setup + Foundational together.
2. After Foundational: Developer A owns US1 backend/frontend, Developer B owns US2 endpoint/summary UI, Developer C owns US3 auth/scope tests and session behavior.
3. Integrate, then run the complete quickstart gate suite before the PR.

---

## Notes

- `[P]` marks tasks that touch different files and have no incomplete dependency.
- `[USn]` labels provide traceability to `spec.md`; Setup/Foundational/Polish tasks intentionally have no label.
- All schema/constraint references use the canonical `Entity.field` names from `data-model.md`.
- Tests are mandatory merge gates per the project constitution, even though the spec did not explicitly request TDD.
- Commit after each task or logical group; stop at each checkpoint to validate the story independently.
