# Tasks: AI Triage and Streaming Support Assistant

**Input**: Design documents from `/specs/002-ai-triage-streaming/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/, quickstart.md

**Tests**: Included because the feature specification explicitly requires automated coverage
(FR-025, SC-008) and an offline evaluation.

**Organization**: Tasks are grouped by user story so each can be implemented and tested
independently. The field constraints for every task below are defined canonically in
`data-model.md`; tasks cite the relevant `Entity.field` entries instead of duplicating rules.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependency on an incomplete task)
- **[Story]**: `US1`–`US6`, matching the prioritized stories in `spec.md`
- Every task includes an exact repository-relative file path

## Path Conventions

Web application: backend code under `backend/`, frontend code under `frontend/`, tests under
`backend/tests/`, feature docs under `specs/002-ai-triage-streaming/`.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Add the provider dependency, prompt assets, package skeletons, and environment keys.

- [x] T001 Add the `openai` dependency to `backend/pyproject.toml` and add `groq_api_key: SecretStr | None = None`, `groq_model`, and `ai_timeout_seconds` (default 12) settings to `backend/app/config.py`.
- [x] T002 [P] Create the versioned prompts `backend/prompts/triage_v1.txt` (JSON-only triage instructions with the five AI categories and four priorities) and `backend/prompts/support_chat_v1.txt` (support-assistant system prompt).
- [x] T003 [P] Create package markers `backend/app/ai/__init__.py` and `backend/eval/__init__.py`.
- [x] T004 [P] Add `GROQ_API_KEY=` and `GROQ_MODEL=llama-3.3-70b-versatile` to `backend/.env.example`; confirm `.env` remains ignored by git.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Shared schemas, database columns, migration, provider client, and prompt loader.
No user story can start until this phase is complete.

**⚠️ CRITICAL**: Complete T005–T011 before Phase 3.

- [x] T005 Add `TicketCategory`, `TriageCategory`, and `TriageSource` enums plus `TriageRequest`, `TriageLLMOutput` (`extra="forbid"`), `TriageResponse`, `ChatMessage`, and `ChatRequest` models in `backend/app/schemas.py`; implement the constraints cited from `data-model.md` `TriageRequest.title`, `TriageRequest.description`, `TriageLLMOutput.category`, `TriageLLMOutput.priority`, `TriageLLMOutput.suggested_reply`, `TriageResponse.category`, `TriageResponse.priority`, `TriageResponse.suggested_reply`, `TriageResponse.source`, `ChatMessage.role`, `ChatMessage.content`, and `ChatRequest.messages`; constrain `ChatMessage.role` to `user | assistant` so client-supplied `system` turns are rejected with `422`.
- [x] T006 [P] Add the Ticket columns in `backend/app/models.py` with defaults/indexes nullability exactly as specified by `data-model.md` `Ticket.category`, `Ticket.suggested_reply`, `Ticket.ai_category`, `Ticket.ai_priority`, `Ticket.final_category`, `Ticket.final_priority`, `Ticket.overridden`, and `Ticket.triage_source`.
- [x] T007 Create one Alembic revision under `backend/alembic/versions/` (down_revision `c4a1f0b7e2d9`) that adds/backfills the fields in `data-model.md` `Ticket.category` through `Ticket.triage_source` using `batch_alter_table`, with a reversible downgrade.
- [x] T008 Extend `TicketCreate` (category, suggested_reply, ai_category, ai_priority, triage_source), `TicketPatch` (category, suggested_reply), `TicketResponse`, and `TicketDetailResponse` in `backend/app/schemas.py` per `data-model.md` `TicketCreate.category`, `TicketCreate.suggested_reply`, `TicketCreate.ai_category`, `TicketCreate.ai_priority`, `TicketCreate.triage_source`, `TicketPatch.category`, `TicketPatch.suggested_reply`, `TicketResponse.category`, and `TicketResponse.suggested_reply`; keep all existing fields and defaults unchanged.
- [x] T009 [P] Implement `get_ai_client()` in `backend/app/ai/client.py` returning an `AsyncOpenAI` with the fixed Groq base URL and `settings.groq_model`, or `None` when `settings.groq_api_key` is unset; never accept a client-supplied base URL.
- [x] T010 [P] Implement the cached prompt loader and `TRIAGE_PROMPT_VERSION = "triage_v1"` in `backend/app/ai/prompt.py`, resolving files from `backend/prompts/`.
- [x] T011 [P] Create `backend/app/ai/router.py` with an `APIRouter(prefix="/ai", tags=["AI"])` and register it plus the `AI` OpenAPI tag in `backend/app/main.py`.

**Checkpoint**: Shared schemas, migration, client seam, and prompt loader are ready.

---

## Phase 3: User Story 1 - Protect personal data in every AI request (Priority: P1)

**Goal**: Mask emails and phone numbers before any external AI call.

**Independent Test**: Run `mask_pii()` over content with emails, several phone formats, mixed
text, and no PII; confirm `[EMAIL]`/`[PHONE]` replacements and unchanged ordinary text.

### Tests for User Story 1

- [x] T012 [P] [US1] Write failing masking tests in `backend/tests/test_ai.py`: multiple emails, phone formats with spaces/dashes/parentheses/`+` prefixes, mixed content, no-PII passthrough, PII-only input, and date strings that must not be masked as phones.

### Implementation for User Story 1

- [x] T013 [US1] Implement `mask_pii(text: str) -> str` in `backend/app/ai/pii.py` (emails first, then 7–15 digit phone candidates, date guard; literal `[EMAIL]`/`[PHONE]`) and make T012 pass.

**Checkpoint**: Masking is independently verifiable without any provider access.

---

## Phase 4: User Story 2 - Get an AI triage suggestion while creating a ticket (Priority: P1)

**Goal**: Authenticated users request a schema-valid suggestion and accept or override category,
priority, and reply on the create form.

**Independent Test**: Call `POST /ai/triage` with a valid draft and confirm the three fields and
`source="ai"`; in the UI, request, accept, then edit all three values and confirm the created
ticket stores the edits.

### Tests for User Story 2

- [x] T014 [P] [US2] Write failing tests in `backend/tests/test_ai.py` for authenticated triage success (all three fields plus `source`), enum enforcement, invalid request `422`, and unauthenticated `401` Problem Details, using a fake provider client injected through `app.ai.client.get_ai_client`.

### Implementation for User Story 2

- [x] T015 [US2] Implement the happy-path `suggest_triage()` in `backend/app/ai/triage.py`: load the versioned prompt, mask title/description, call the provider in JSON mode, strip prose/code fences, validate against `data-model.md` `TriageLLMOutput.category`, `TriageLLMOutput.priority`, and `TriageLLMOutput.suggested_reply`, and return a `TriageResponse` with `TriageResponse.source="ai"`.
- [x] T016 [US2] Add `POST /ai/triage` to `backend/app/ai/router.py` with the existing `CurrentUser` dependency, `TriageRequest` validation, and `TriageResponse` output; rely on existing RFC 9457 handlers for `401`/`422`.
- [x] T017 [P] [US2] Add `TicketCategory`, `TriageCategory`, `TriageSource`, `TriageSuggestion`, `TriageRequest`, `ChatMessage`, and `ChatRequest` types plus `category`/`suggested_reply` on `Ticket` and `category`/`suggested_reply`/`ai_category`/`ai_priority`/`triage_source` on `TicketCreateInput` in `frontend/src/types/api.ts`, citing `data-model.md` `Ticket.category`, `Ticket.suggested_reply`, `TicketCreate.category`, `TicketCreate.suggested_reply`, `TicketCreate.ai_category`, `TicketCreate.ai_priority`, `TicketCreate.triage_source`, `ChatMessage.role`, `ChatMessage.content`, and `ChatRequest.messages`.
- [x] T018 [P] [US2] Implement `requestTriage()` in `frontend/src/api/aiApi.ts` using the shared `apiRequest()` from `frontend/src/api/client.ts`.
- [x] T019 [P] [US2] Implement `frontend/src/hooks/useTriageSuggestion.ts` with loading/error/suggestion state, `AbortController` cleanup, and stale-response protection.
- [x] T020 [P] [US2] Create `frontend/src/components/ai/TriageSuggestionPanel.tsx` to display the suggested category, priority, and reply with accept and clear controls and accessible labels/live regions.
- [x] T021 [US2] Integrate the panel into `frontend/src/components/tickets/CreateTicketForm.tsx`: add a category select, an "AI Suggest Triage" button gated on valid title/description, editable suggested-reply textarea, and submit `category`/`suggested_reply` per `data-model.md` `TicketCreate.category` and `TicketCreate.suggested_reply`; aborted/late responses must not overwrite user edits.
- [x] T022 [US2] Update `create_ticket()` and `_ticket_response()` in `backend/app/main.py` to persist `payload.category`/`payload.suggested_reply` and return `TicketResponse.category`/`TicketResponse.suggested_reply` per `data-model.md` `Ticket.category`, `Ticket.suggested_reply`, `TicketResponse.category`, and `TicketResponse.suggested_reply`.

**Checkpoint**: A user can receive, accept, and edit a triage suggestion; tickets store the final category and reply.

---

## Phase 5: User Story 3 - Ask the streaming support assistant (Priority: P2)

**Goal**: Authenticated users receive assistant answers incrementally in a chat panel.

**Independent Test**: Send a chat message, observe multiple chunks before the body ends, and
confirm follow-up turns include prior context; unauthenticated requests return `401`.

### Tests for User Story 3

- [x] T023 [P] [US3] Write failing tests in `backend/tests/test_ai.py` for `/ai/chat` streaming (multiple text chunks, clean termination), conversation context forwarding, PII masking before provider access, empty/invalid payload `422`, client-supplied `system` role rejected with `422`, and unauthenticated `401`, using a fake async streaming client.

### Implementation for User Story 3

- [x] T024 [US3] Implement the streaming generator in `backend/app/ai/chat.py`: prepend the support system prompt, mask every message per `data-model.md` `ChatMessage.content`, forward `ChatRequest.messages` as context, and yield provider deltas as text.
- [x] T025 [US3] Add `POST /ai/chat` to `backend/app/ai/router.py` returning `StreamingResponse(..., media_type="text/plain; charset=utf-8")` with no-buffering headers, authenticated by `CurrentUser`.
- [x] T026 [P] [US3] Add a shared `apiStream()` helper to `frontend/src/api/client.ts` (base URL, bearer token, Problem Details on non-2xx) and a `streamChat()` body reader in `frontend/src/api/aiApi.ts`; do not use raw `fetch` in components.
- [x] T027 [P] [US3] Implement `frontend/src/hooks/useSupportChat.ts` with message history, incremental assistant updates, streaming/error state, send, cancel, and abort cleanup.
- [x] T028 [P] [US3] Create `frontend/src/components/ai/SupportAssistantPanel.tsx` with a labelled message input, message list, send/cancel controls, and an `aria-live` region for streamed text.
- [x] T029 [US3] Integrate the assistant entry point in `frontend/src/components/common/AppHeader.tsx` and host the panel in `frontend/src/components/tickets/TicketWorkspace.tsx` with styles in `frontend/src/App.css` (or `frontend/src/components/common/common.css`).

**Checkpoint**: Streaming chat works independently of triage and audit behavior.

---

## Phase 6: User Story 4 - Keep working when the AI service misbehaves (Priority: P2)

**Goal**: Timeouts, malformed output, and provider errors degrade to usable fallbacks.

**Independent Test**: Simulate timeout, malformed JSON, and transient errors; triage returns
`general`/`medium`/`source="manual triage"` in `200` responses and chat ends with readable text.

### Tests for User Story 4

- [x] T030 [P] [US4] Write failing tests in `backend/tests/test_ai.py` for: malformed-first-then-valid retry succeeds; both-malformed returns manual fallback; timeout returns manual fallback within the deadline; transient error retries once; missing key skips network and falls back; chat provider failure yields fallback/interruption text and closes cleanly.

### Implementation for User Story 4

- [x] T031 [US4] Add the overall 12-second deadline, single retry for malformed JSON/transient provider errors, and manual-triage fallback to `backend/app/ai/triage.py`, returning `data-model.md` `TriageResponse.category="general"`, `TriageResponse.priority="medium"`, a non-empty reply, and `TriageResponse.source="manual triage"`; never raise to the route.
- [x] T032 [US4] Add pre-stream and mid-stream fallback handling to `backend/app/ai/chat.py` so missing keys/provider failures yield a readable message, append an interruption notice after partial output, and close normally.

**Checkpoint**: Both AI features remain usable during provider outages.

---

## Phase 7: User Story 5 - Audit AI advice versus human decisions (Priority: P3)

**Goal**: Persist the AI suggestion, final values, override flag, and source on ticket creation.

**Independent Test**: Create one accepted and one overridden ticket; inspect the isolated DB and
confirm `overridden` is `false`/`true` with both suggested and final values retained.

### Tests for User Story 5

- [x] T033 [P] [US5] Write failing audit tests in `backend/tests/test_ai.py`: accepted suggestion (`overridden=false`), category/priority override (`overridden=true`), no-AI ticket (`category="general"` and null audit fields), and manual-triage source persistence.

### Implementation for User Story 5

- [x] T034 [US5] Derive and persist audit values inside `create_ticket()` in `backend/app/main.py`: copy final category/priority from the saved ticket, compare against the supplied suggestion, infer the source, and write `data-model.md` `Ticket.ai_category`, `Ticket.ai_priority`, `Ticket.final_category`, `Ticket.final_priority`, `Ticket.overridden`, and `Ticket.triage_source`; store `suggested_reply` as the final (possibly edited) text, exclude it from the override comparison, and never accept `final_*`/`overridden` from clients.
- [x] T035 [US5] Send the suggestion snapshot from `frontend/src/components/tickets/CreateTicketForm.tsx` on submit (`ai_category`, `ai_priority`, `triage_source`) per `data-model.md` `TicketCreate.ai_category`, `TicketCreate.ai_priority`, and `TicketCreate.triage_source`, including the manual-triage source when the fallback was used.

**Checkpoint**: Every AI-assisted ticket has a correct, server-derived audit record.

---

## Phase 8: User Story 6 - Evaluate AI triage quality offline (Priority: P3)

**Goal**: Score 20 synthetic tickets for validity, category accuracy, token usage, and latency.

**Independent Test**: Run the evaluation with provider access and confirm all 20 tickets are
reported with the four measures and threshold status; an unreachable provider exits non-zero.

### Tests for User Story 6

- [x] T036 [P] [US6] Add a unit test in `backend/tests/test_eval.py` for the pure scoring helper (validity/accuracy/threshold/p95 calculations) so evaluation math is verified without network access.

### Implementation for User Story 6

- [x] T037 [P] [US6] Create `backend/eval/synthetic_tickets.json` with exactly 20 tickets (`id`, `title`, `description`, `expected_category`), covering all five AI categories and including at least one email and one phone PII sample.
- [x] T038 [US6] Implement `backend/eval/run_eval.py` (`python -m eval.run_eval`) to invoke the triage service sequentially, compare against `data-model.md` `TriageLLMOutput.category`, record structured validity, category accuracy, prompt/completion tokens, mean/p95 latency, print a JSON report, exit `0` only when validity ≥ 95% and accuracy ≥ 80%, and exit non-zero when provider access is unavailable.

**Checkpoint**: The feature has a repeatable, objective quality baseline.

---

## Phase 9: Polish & Cross-Cutting Concerns

**Purpose**: Contract docs, security documentation, full validation (including the existing E2E regression gate).

- [x] T039 [P] Update `backend/SPEC.md` with ticket category/audit fields, `/ai/triage`, `/ai/chat`, auth rules, fallback values, and streaming media type.
- [x] T040 [P] Update `backend/THREATS.md` with PII-egress masking, provider-key handling, prompt-injection boundaries, and fallback behavior.
- [x] T041 [P] Update `backend/README.md` with Groq configuration, AI endpoint usage, and the offline evaluation command.
- [x] T042 Regenerate `backend/openapi.json` after T016 and T025 (use the documented export command) and confirm it matches `backend/SPEC.md`.
- [x] T043 [P] Run `uv run python -m pytest -v` from `backend/`; confirm all 88 legacy tests plus the new AI/eval tests pass.
- [x] T044 [P] Run `uv run python -m ruff check .`, `uv run python -m bandit -r app`, and `uv run python -m pip_audit` from `backend/`; resolve every finding.
- [x] T045 [P] Run `npm run lint` and `npm run build` from `frontend/`; resolve TypeScript strict or lint failures.
- [x] T046 Execute the scenarios in `specs/002-ai-triage-streaming/quickstart.md` (masking, triage fallback, audit override, streaming chat, evaluation) and record any deviations.
- [x] T047 Run the existing Playwright regression suite with `npm run test:e2e` from `frontend/` (Microsoft Edge channel per the constitution); add a new E2E spec only if a changed UI interaction is not already covered. Resolve regressions without weakening existing assertions.

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: Starts immediately.
- **Foundational (Phase 2)**: Depends on Setup; blocks all user stories.
- **User Stories (Phases 3–8)**: Depend on Foundational.
  - US1 (masking) blocks US2 and US3 because both call `mask_pii()`.
  - US2 (triage) blocks US4 (fallback extends triage) and US5 (audit consumes suggestions).
  - US3 (chat) blocks US4's chat-fallback work.
  - US6 depends on US2 + US4 for a scored triage path.
- **Polish (Phase 9)**: Depends on all selected stories.

### User Story Dependency Graph

```text
Setup → Foundational → US1 ─┬→ US2 ─┬→ US4 ─→ US6
                            │       └→ US5
                            └→ US3 ──→ US4
```

### Within Each Story

- Tests are written first and must fail before implementation.
- Backend schemas/services precede routes; frontend types/API precede hooks, which precede UI.
- Each story ends at its checkpoint before the next priority starts.

### Parallel Opportunities

- Setup: T002, T003, T004 in parallel after T001's dependency decision.
- Foundational: T006, T009, T010, T011 in parallel; T007 after T006; T008 after T005.
- US2: T017–T020 in parallel; T022 independently of frontend; T021 after T017–T020.
- US3: T026–T028 in parallel; T029 after them; T024/T025 backend chain.
- Polish: T039–T041 and T043–T045 in parallel; T042/T046 after their dependencies; T047 after T045.

---

## Parallel Example: User Story 2

```text
# Backend and frontend work can proceed concurrently after T016's shape is agreed:
T017  Add category/triage types in frontend/src/types/api.ts
T018  Implement requestTriage in frontend/src/api/aiApi.ts
T019  Implement useTriageSuggestion in frontend/src/hooks/useTriageSuggestion.ts
T020  Create TriageSuggestionPanel in frontend/src/components/ai/TriageSuggestionPanel.tsx
T022  Persist category/suggested_reply in backend/app/main.py
```

## Parallel Example: User Story 3

```text
T026  Add apiStream/streamChat in frontend/src/api/client.ts + aiApi.ts
T027  Implement useSupportChat in frontend/src/hooks/useSupportChat.ts
T028  Create SupportAssistantPanel in frontend/src/components/ai/SupportAssistantPanel.tsx
```

---

## Implementation Strategy

### MVP First

1. Complete Phase 1 and Phase 2.
2. Complete Phase 3 (US1) and validate masking independently.
3. Complete Phase 4 (US2) and validate the triage form flow.
4. Stop and demo: the smallest user-visible MVP is **US1 + US2** (safe, schema-valid triage with
   accept/override). US1 alone is the first independently testable safety slice.

### Incremental Delivery

1. Foundation ready → US1 (privacy) → demo.
2. US2 (triage) → demo.
3. US3 (streaming assistant) → demo.
4. US4 (resilience) and US5 (audit) → hardening demo.
5. US6 (evaluation) → quality report.
6. Polish gates → merge.

### Notes

- `[P]` tasks touch different files and have no incomplete dependencies.
- Legacy tests must not be edited to accommodate new behavior; changes are additive and
  `Ticket.category` defaults to `general`.
- Never call the real provider from pytest; always inject the fake client seam.
- Commit after each task or logical group and stop at checkpoints to validate independently.
