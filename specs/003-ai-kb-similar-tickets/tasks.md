# Tasks: Suggest Similar Resolved Tickets (AI Knowledge-Base Search)

**Input**: Design documents from `/specs/003-ai-kb-similar-tickets/`
**Prerequisites**: plan.md (required), spec.md (required), research.md, data-model.md, contracts/kb-api.md, quickstart.md

**Tests**: Included. The feature spec requires automated backend tests with deterministic mocked embeddings (FR-026), a 10-query relevance evaluation (FR-027), and a local latency measurement (FR-028).

**Organization**: Tasks are grouped by user story so each story can be implemented and verified independently.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: User story for this phase (`[US1]`, `[US2]`, `[US3]`)
- Every task includes an exact file path

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Add feature configuration and local runtime scaffolding used by all stories.

- [x] T001 Add Gemini/KB settings (`gemini_api_key`, `gemini_embedding_model`, `gemini_embedding_dimensions`, `chroma_path`, `kb_collection_name`, `kb_top_k`, `kb_autoindex`, `kb_embed_batch_size`) in `backend/app/config.py`
- [x] T002 [P] Add GEMINI/KB environment variables and defaults to `backend/.env.example`
- [x] T003 [P] Add the local `backend/chroma_data/` runtime directory to ignore rules in `.gitignore`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core KB backend/frontend infrastructure that MUST be complete before user story work.

**⚠️ CRITICAL**: No user story work can begin until this phase is complete.

- [x] T004 Create the KB package exports in `backend/app/kb/__init__.py`
- [x] T005 Implement KB settings/client/collection bootstrap and document composition helpers (PII-masked document, resolution-text derivation, content hash, snippet capping) in `backend/app/kb/store.py` using `data-model.md` Knowledge-Base Entry constrained fields (`id` deterministic `kb-ticket-{ticket_id}`, `embedding` float[768], `document` PII-masked, `ticket_id` >=1, `title` required non-empty, `category` existing enum, `status` resolved/closed only, `resolution_snippet` <=500 chars masked/ellipsis-truncated, `content_hash` SHA-256, `indexed_at` UTC ISO-8601)
- [x] T006 [P] Define request/response schemas in `backend/app/kb/schemas.py` citing `data-model.md` constrained fields `SimilarTicketsRequest.query` (trimmed 1-2000 chars, required) and `SimilarTicketsRequest.exclude_ticket_id` (optional, >=1), `SimilarTicketMatch.ticket_id` (>=1), `SimilarTicketMatch.title` (non-empty), `SimilarTicketMatch.category` (existing enum), `SimilarTicketMatch.status` (resolved/closed), `SimilarTicketMatch.resolution_snippet` (<=500 chars, masked), `SimilarTicketMatch.similarity` (0.0-1.0), `SimilarTicketMatch.navigable` (boolean, server-computed), `SimilarTicketsResponse.items` (0-3, ordered by descending similarity then ascending ticket_id), and `KbReindexResponse.indexed/skipped/removed/total` (integers >= 0, total = indexed+skipped)
- [x] T007 [P] Add the `503 Service Unavailable` Problem Details mapping in `backend/app/exceptions.py`
- [x] T008 Create the KB router module and register it in `backend/app/main.py` (include router wiring only; endpoint behavior added in story phases) in `backend/app/kb/router.py` and `backend/app/main.py`
- [x] T009 [P] Add KB TypeScript request/response types mirroring the contract in `frontend/src/types/api.ts`
- [x] T010 [P] Add typed KB API wrappers using `apiRequest` (no ad-hoc fetch) in `frontend/src/api/kbApi.ts`
- [x] T011 Add pytest KB test scaffolding with `KB_AUTOINDEX=false`, `tmp_path` SQLite/Chroma isolation, and a deterministic fake embedding provider fixture in `backend/tests/conftest.py` and `backend/tests/test_kb.py`

**Checkpoint**: Foundation ready - user story implementation can now begin.

---

## Phase 3: User Story 1 - Find an existing answer before submitting a ticket (Priority: P1) 🎯 MVP

**Goal**: Show up to three semantically similar resolved/closed tickets with percentage and resolution snippet in the create-ticket form before submission.

**Independent Test**: Start the app with seeded data, open **New ticket**, enter a VPN-disconnect title/description, and confirm up to three resolved/closed matches appear (best match is the VPN seeded ticket) with percentage + snippet; selecting a navigable match opens the ticket, and search failure/empty results do not block submission.

### Tests for User Story 1

- [x] T012 [P] [US1] Add `POST /kb/similar` API tests for auth (401), query validation (422 for empty/whitespace/oversized), empty result, top-3 ordering, score bounds, and resolved/closed-only scope in `backend/tests/test_kb.py` (covers `data-model.md` `SimilarTicketsRequest.query`, `SimilarTicketMatch.similarity`, `SimilarTicketMatch.status`, `SimilarTicketsResponse.items`)
- [x] T013 [P] [US1] Add `POST /kb/similar` API tests for `exclude_ticket_id` handling, unknown exclusion no-op, PII-masked snippets, and 503 Problem Details degradation in `backend/tests/test_kb.py` (covers `data-model.md` `SimilarTicketsRequest.exclude_ticket_id`, `SimilarTicketMatch.resolution_snippet`)

### Implementation for User Story 1

- [x] T014 [US1] Implement query embedding, cosine-similarity search, exclusion, deterministic ordering, SQLite metadata reconciliation, and `navigable` computation in `backend/app/kb/store.py` (enforces `data-model.md` Knowledge-Base Entry invariants and constrained fields `SimilarTicketMatch.similarity`, `SimilarTicketMatch.ticket_id`, `SimilarTicketMatch.navigable`, `SimilarTicketsResponse.items`)
- [x] T015 [US1] Implement `POST /kb/similar` authenticated endpoint with validation and 503 Problem Details mapping in `backend/app/kb/router.py` (uses `data-model.md` `SimilarTicketsRequest.query`, `SimilarTicketsRequest.exclude_ticket_id`, `SimilarTicketsResponse.items`)
- [x] T016 [P] [US1] Create debounced, abortable similar-ticket search hook with loading/error/empty/retry state and minimum-content gate in `frontend/src/hooks/useSimilarTickets.ts`
- [x] T017 [P] [US1] Create the shared similar-tickets panel (percentage badge, title/category/status, snippet, navigable action, loading/empty/error states) in `frontend/src/components/ai/SimilarTicketsPanel.tsx`; for non-navigable matches show no navigation action and display a clear read-only explanation that the ticket belongs to another requester (no reporter identity)
- [x] T018 [US1] Integrate `SimilarTicketsPanel` into the create-ticket flow with draft query wiring and non-blocking behavior in `frontend/src/components/tickets/CreateTicketForm.tsx`
- [x] T019 [US1] Wire create-form match selection to close the modal and open the selected ticket in `frontend/src/components/tickets/TicketWorkspace.tsx`
- [x] T020 [US1] Add SimilarTicketsPanel styling for loading/empty/error/match states in `frontend/src/App.css`

**Checkpoint**: User Story 1 is independently functional and testable (MVP).

---

## Phase 4: User Story 2 - Reference past resolutions while working a ticket (Priority: P2)

**Goal**: Show similar resolved/closed tickets in the ticket detail view, excluding the current ticket and respecting navigation permissions.

**Independent Test**: Open a ticket whose content matches a seeded issue, confirm up to three matches appear excluding the viewed ticket, click a permitted match to navigate, and confirm a non-permitted match is readable but not navigable.

### Tests for User Story 2

- [x] T021 [P] [US2] Add API tests proving the current viewed ticket is excluded from detail-view-style searches and results remain permission-safe/deterministic (including `navigable` correctness and no reporter identity leakage) in `backend/tests/test_kb.py` (covers `data-model.md` `SimilarTicketsRequest.exclude_ticket_id`, `SimilarTicketMatch.ticket_id`, `SimilarTicketMatch.title`, `SimilarTicketMatch.category`, `SimilarTicketMatch.navigable`; do not duplicate T013 unknown-exclusion/PII-masking/503 cases)

### Implementation for User Story 2

- [x] T022 [US2] Integrate `SimilarTicketsPanel` into the ticket detail view with current-ticket exclusion and refresh on ticket change in `frontend/src/components/tickets/TicketDetailView.tsx`
- [x] T023 [US2] Wire ticket-detail match selection to open the selected ticket in the existing workspace selection flow in `frontend/src/components/tickets/TicketWorkspace.tsx`
- [x] T024 [US2] Harden non-navigable match rendering/behavior in the ticket-detail context (read-only explanation, no navigation action, no reporter identity) in `frontend/src/components/ai/SimilarTicketsPanel.tsx`

**Checkpoint**: User Stories 1 and 2 both work independently.

---

## Phase 5: User Story 3 - Keep the knowledge base current (Priority: P3)

**Goal**: Keep the index fresh across ticket/comment transitions, support agent-only rebuild, and ship seeded/evaluable knowledge-base data.

**Independent Test**: Resolve/update a ticket and confirm search reflects the new resolution; delete or reopen a ticket and confirm it disappears; run `POST /kb/reindex` twice as an agent to confirm idempotent counts; run the seed and eval scripts to confirm 18 topic tickets and >=7/10 relevance.

### Tests for User Story 3

- [x] T025 [P] [US3] Add reindex API tests for agent success, employee 403, and unauthenticated 401 in `backend/tests/test_kb.py` (covers `data-model.md` `KbReindexResponse.indexed`, `KbReindexResponse.skipped`, `KbReindexResponse.removed`, `KbReindexResponse.total`)
- [x] T026 [P] [US3] Add store/index lifecycle tests for idempotent rebuild counts, content-hash skip, delete/removal, status-transition removal/upsert, and resolution-comment refresh in `backend/tests/test_kb.py` (covers `data-model.md` Knowledge-Base Entry `id`, `content_hash`, `indexed_at`, `document`)
- [x] T027 [P] [US3] Add a seed coverage test asserting 18 eligible resolved/closed tickets with three per required topic and agent resolution comments in `backend/tests/test_kb.py`

### Implementation for User Story 3

- [x] T028 [US3] Implement full idempotent reindex (load eligible tickets, hash-skip unchanged, batch embed, upsert, remove stale ids) in `backend/app/kb/store.py` (covers `data-model.md` `KbReindexResponse.indexed/skipped/removed/total` and Knowledge-Base Entry `content_hash`, `indexed_at`)
- [x] T029 [US3] Implement `POST /kb/reindex` agent-only endpoint returning rebuild counts and 503-safe failure behavior in `backend/app/kb/router.py` (uses `data-model.md` `KbReindexResponse.indexed`, `KbReindexResponse.skipped`, `KbReindexResponse.removed`, `KbReindexResponse.total`)
- [x] T030 [US3] Add best-effort ticket/comment transition sync hooks (upsert resolved/closed, remove on delete/reopen/in-progress) in `backend/app/main.py`
- [x] T031 [US3] Add startup embedding-client warmup and empty-collection auto-index gated by `kb_autoindex` and configured key in `backend/app/main.py` and `backend/app/kb/store.py`
- [x] T032 [US3] Extend the idempotent seed with 18 resolved/closed tickets (3 per topic: Authentication/SSO, Network/VPN, Hardware, Billing, Email, Software Access), agent resolution comments, and best-effort KB sync after commit in `backend/app/seed.py`
- [x] T033 [P] [US3] Create the 10 fixed evaluation queries with expected seeded ticket and topic metadata in `backend/eval/kb_queries.json` (covers `data-model.md` `EvalQuery.id`, `EvalQuery.query`, `EvalQuery.expected_title`, `EvalQuery.topic`)
- [x] T034 [US3] Implement the relevance + warm-latency evaluation script that writes the report and enforces >=7/10 relevance and p95 < 1.5 s over 30 requests in `backend/eval/kb_eval.py` and `backend/eval/kb_eval_report.md` (covers `data-model.md` `EvalReport` run timestamp, provider/model/dimensions, collection size, per-query results, relevant count, 30-sample latency, p50, p95, pass/fail)

**Checkpoint**: All user stories are independently functional; knowledge base stays fresh and measurable.

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: Contract/docs alignment and final verification across stories.

- [x] T035 [P] Update KB endpoint/behavior documentation in `backend/SPEC.md`
- [x] T036 [P] Regenerate the OpenAPI contract to include KB routes/schemas in `backend/openapi.json`
- [x] T037 [P] Record the KB wiring and runtime index location in `docs/architecture.md`
- [x] T038 Run backend/frontend verification commands and capture results (`pytest`, `ruff`, `bandit`, `pip_audit`, `npm run lint`, `npm run build`, `npm run test:e2e` Playwright on Microsoft Edge channel per `frontend/playwright.config.ts`) using `specs/003-ai-kb-similar-tickets/quickstart.md`

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup)**: No dependencies - start immediately.
- **Phase 2 (Foundational)**: Depends on Phase 1 - BLOCKS all user stories.
- **Phase 3 (US1)**: Depends on Phase 2 - MVP delivery.
- **Phase 4 (US2)**: Depends on Phase 2 and reuses US1 panel/hook/workspace wiring (`T016`-`T019`); independently testable once detail integration is complete.
- **Phase 5 (US3)**: Depends on Phase 2; can proceed after US1 search path exists but remains independently testable through API/tests/eval.
- **Phase 6 (Polish)**: Depends on completion of desired user stories.

### User Story Dependencies

- **US1 (P1)**: No dependency on other stories after Foundational.
- **US2 (P2)**: Depends on shared panel/hook from US1; adds no dependency back to US1 behavior.
- **US3 (P3)**: Depends on Foundational store/router; integrates with ticket/comment flows but is verifiable independently via reindex/sync tests and eval script.

### Within Each User Story

- Tests first (ensure they fail before implementation).
- Schemas/store before router behavior.
- Backend behavior before frontend integration that depends on it.
- Core implementation before cross-story polish.

### Parallel Opportunities

- Phase 1: `T002` and `T003` in parallel after `T001`.
- Phase 2: `T006`, `T007`, `T009`, `T010` in parallel after `T004`/`T005` interfaces settle; `T011` can start once package paths exist.
- US1: `T012` and `T013` in parallel; `T016` and `T017` in parallel after `T010`/types.
- US2: `T021` in parallel with `T024`; `T022`/`T023` follow US1 wiring.
- US3: `T025`, `T026`, `T027`, `T033` in parallel; `T035`-`T037` in parallel during polish.

---

## Parallel Example: User Story 1

```bash
# Launch US1 tests together:
Task: "T012 [US1] Add POST /kb/similar API tests in backend/tests/test_kb.py"
Task: "T013 [US1] Add POST /kb/similar exclusion/PII/503 tests in backend/tests/test_kb.py"

# Launch US1 frontend pieces together after API contract/types are ready:
Task: "T016 [US1] Create useSimilarTickets hook in frontend/src/hooks/useSimilarTickets.ts"
Task: "T017 [US1] Create SimilarTicketsPanel in frontend/src/components/ai/SimilarTicketsPanel.tsx"
```

## Parallel Example: User Story 3

```bash
# Launch US3 verification artifacts together:
Task: "T025 [US3] Reindex auth tests in backend/tests/test_kb.py"
Task: "T026 [US3] Index lifecycle tests in backend/tests/test_kb.py"
Task: "T027 [US3] Seed coverage test in backend/tests/test_kb.py"
Task: "T033 [US3] Evaluation queries in backend/eval/kb_queries.json"
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1: Setup.
2. Complete Phase 2: Foundational.
3. Complete Phase 3: User Story 1.
4. **Stop and validate**: run `T012`-`T013` and the quickstart US1 flow.
5. Demo draft-time similar-ticket suggestions.

### Incremental Delivery

1. Setup + Foundational → KB plumbing ready.
2. Add US1 → validate draft suggestions → demo/deploy (MVP).
3. Add US2 → validate detail-view reuse and exclusion → demo.
4. Add US3 → validate freshness, rebuild, seed, and eval report → demo.
5. Finish with contract/docs/quality gates.

### Parallel Team Strategy

1. Team completes Phase 1 and Phase 2 together.
2. After Phase 2:
   - Developer A: US1 backend search (`T012`-`T015`)
   - Developer B: US1 frontend panel/hook (`T016`-`T020`)
   - Developer C: US3 seed/eval artifacts (`T032`-`T034`) after store interfaces stabilize
3. US2 follows US1 panel/workspace wiring; US3 completes lifecycle/reindex hardening.

---

## Notes

- [P] tasks use different files and have no incomplete-task dependency.
- `[US#]` labels map tasks to spec user stories for traceability.
- No SQL schema/Alembic migration is required; Chroma is a local runtime index (`backend/chroma_data/`).
- All automated tests must use deterministic fake embeddings and must not touch real `backend/tickets.db`, real `backend/chroma_data/`, or the live Gemini API.
- Keep ticket/comment/auth/SLA/triage behavior unchanged; KB failures must be non-blocking (RFC 9457 503 for KB endpoints only).
- Commit after each task or logical group and stop at each checkpoint to validate independently.

