# Implementation Plan: AI Triage and Streaming Support Assistant

**Branch**: `002-ai-triage-streaming` | **Date**: 2026-12-08 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/002-ai-triage-streaming/spec.md`

## Summary

Add privacy-safe AI triage and a streaming support assistant to the existing FastAPI + React
ticket application. Ticket and chat text is PII-masked before any external call, triage uses a
versioned prompt plus a strict Pydantic contract, and every AI route degrades to a usable
fallback instead of erroring. Tickets gain a `category` (default `general`) and an immutable
AI-vs-human audit trail written at creation time. The React ticket form gains an "AI Suggest
Triage" flow with accept/override for category, priority, and suggested reply, and the
workspace gains a token-streaming assistant panel. An offline evaluation script scores 20
synthetic tickets, and a new pytest module covers masking, validation/retry, fallback, audit
logging, and streaming while the existing 88 tests remain untouched.

## Technical Context

**Language/Version**: Python 3.14+ (backend); TypeScript ~6.0 / React 19 (frontend)

**Primary Dependencies**: FastAPI, SQLAlchemy 2.x (`Mapped`, `mapped_column`), Alembic
(`render_as_batch=True`), Pydantic v2, `pydantic-settings`, `openai` Python SDK configured for
Groq, React 19, Vite 8

**Storage**: SQLite (`backend/tickets.db`); schema changes only through Alembic

**Testing**: pytest + httpx via FastAPI `TestClient`; the existing Playwright `npm run test:e2e`
suite must pass as a regression gate (no new E2E specs required unless a new UI interaction is
not covered); `ruff`, `bandit`, `pip-audit` as quality gates

**Target Platform**: Local Windows development (PowerShell) on a Python 3.14 ASGI server;
Linux-compatible; browser frontend served by Vite

**Project Type**: Web application monorepo (`backend/` + `frontend/`)

**Performance Goals**: Triage returns a suggestion or fallback within 12 seconds total,
including the single retry. Chat streams provider chunks immediately and terminates within the
same provider budget. Masking is linear in input size.

**Constraints**: Raw email addresses and phone numbers must never leave the process toward the
provider. AI routes require the existing JWT/RBAC dependency. Secrets (`GROQ_API_KEY`) live
only in `backend/.env`. Existing 88 tests must pass unchanged. No server-side chat history is
persisted. No wildcard CORS, no `create_all()` in application code.

**Scale/Scope**: Single-node deployment, low ticket volume; 20 synthetic evaluation samples;
one new AI module and two new frontend panels.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Gate | Status |
| --- | --- | --- |
| I. Spec-Driven Delivery | Feature has an approved spec artifact under `specs/002-ai-triage-streaming/`; plan precedes tasks/implementation | PASS |
| II. Backend Standards | FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic-only schema change, RFC 9457 errors via existing handlers, `ruff` clean | PASS |
| III. Frontend Standards | React 19 + TS strict + Vite; all calls through the typed `src/api/client.ts` boundary (including a new stream helper); no ad-hoc `fetch` | PASS |
| IV. Security & Access Control | JWT bearer + DB-verified `CurrentUser` on both AI routes; secrets in `.env`; PII masked before egress; no content logging | PASS |
| V. Quality Gates & Merge Discipline | New pytest coverage plus unchanged legacy suite; existing Playwright `npm run test:e2e` regression gate; lint/type/build gates; PR-based delivery | PASS |

No violations. Complexity Tracking is intentionally empty.

## Project Structure

### Documentation (this feature)

```text
specs/002-ai-triage-streaming/
├── plan.md              # This file
├── research.md          # Phase 0 output
├── data-model.md        # Phase 1 output
├── quickstart.md        # Phase 1 output
├── contracts/
│   ├── ai-api.md        # /ai/triage and /ai/chat contract
│   └── tickets.md       # Ticket create/response delta
├── checklists/
│   └── requirements.md  # Spec quality checklist
└── tasks.md             # Phase 2 output (/speckit.tasks - not created here)
```

### Source Code (repository root)

```text
backend/
├── app/
│   ├── ai/
│   │   ├── __init__.py
│   │   ├── client.py       # AsyncOpenAI (Groq base URL) factory
│   │   ├── pii.py          # mask_pii()
│   │   ├── prompt.py       # versioned prompt loader + version constant
│   │   ├── triage.py       # schema-validated call, retry, fallback
│   │   ├── chat.py         # async streaming generator + fallback
│   │   └── router.py       # POST /ai/triage, POST /ai/chat
│   ├── config.py           # GROQ_API_KEY / GROQ_MODEL / AI timeout settings
│   ├── main.py             # include AI router, register tag
│   ├── models.py           # Ticket category + AI audit columns
│   └── schemas.py          # enums, triage/chat schemas, ticket fields
├── prompts/
│   ├── triage_v1.txt       # versioned triage system prompt
│   └── support_chat_v1.txt # versioned assistant system prompt
├── eval/
│   ├── __init__.py
│   ├── synthetic_tickets.json  # 20 tickets incl. PII rows
│   └── run_eval.py             # validity/accuracy/tokens/latency report
├── alembic/versions/
│   └── <rev>_add_ai_triage_fields.py
├── tests/
│   └── test_ai.py          # new coverage; legacy tests untouched
├── .env.example            # GROQ_API_KEY, GROQ_MODEL
├── SPEC.md                 # contract update
├── openapi.json            # re-exported
├── THREATS.md              # PII/egress/prompt-injection notes
└── README.md               # AI setup + eval instructions

frontend/
├── src/
│   ├── api/
│   │   ├── client.ts       # add apiStream() shared helper
│   │   └── aiApi.ts        # requestTriage(), streamChat()
│   ├── hooks/
│   │   ├── useTriageSuggestion.ts
│   │   └── useSupportChat.ts
│   ├── components/
│   │   ├── ai/
│   │   │   ├── TriageSuggestionPanel.tsx
│   │   │   └── SupportAssistantPanel.tsx
│   │   ├── common/AppHeader.tsx        # assistant entry point
│   │   └── tickets/
│   │       ├── CreateTicketForm.tsx    # category, AI suggest, reply, audit payload
│   │       └── TicketWorkspace.tsx     # assistant panel host
│   ├── types/api.ts        # category, triage, chat, audit types
│   ├── App.css / components/common/common.css  # panel styling
│   └── App.tsx             # unchanged layout shell
```

**Structure Decision**: Existing web-application layout is preserved. Backend AI concerns are
isolated in `app/ai/` so PII masking, prompt loading, provider access, and fallbacks are unit
testable without HTTP. Frontend AI UI lives in `src/components/ai/` with async/abort state in
`src/hooks/`, matching the mandatory folder rules.

## Design Highlights

- **PII masking** (`app/ai/pii.py`): mask emails first, then phone candidates with 7–15 digits,
  skipping date-like strings; placeholders are literal `[EMAIL]` / `[PHONE]`.
- **Versioned prompt** (`backend/prompts/triage_v1.txt`): loaded once via `lru_cache`; the
  module exposes `TRIAGE_PROMPT_VERSION = "triage_v1"`.
- **Provider access** (`app/ai/client.py`): `AsyncOpenAI(base_url="https://api.groq.com/openai/v1",
  api_key=settings.groq_api_key)`, model from `settings.groq_model`; no user-controlled URLs.
  Returns `None` when no key is configured so callers fall back without network access.
- **Triage** (`app/ai/triage.py`): one 12-second overall deadline, at most two attempts, strict
  `extra="forbid"` validation of `category`/`priority`/`suggested_reply`, JSON-fence stripping,
  retry on malformed JSON or transient provider errors, then the `manual triage` fallback
  (`general`, `medium`, non-empty reply). Returns a metadata-bearing outcome for evaluation.
- **Chat** (`app/ai/chat.py`): masks every message, streams provider deltas as async text,
  rejects client-supplied `system` roles (the system prompt is server-owned), emits a readable
  fallback when the key/provider/stream fails, and never raises after headers.
- **Audit** (`Ticket` columns): `category`, `suggested_reply`, `ai_category`, `ai_priority`,
  `final_category`, `final_priority`, `overridden`, `triage_source`. The server derives
  `final_*` and `overridden` from the saved ticket; clients only supply the suggestion they saw.
  The audit compares category and priority only; `suggested_reply` stores the final (possibly
  edited) text, so no original AI reply is retained.
- **Streaming transport**: plain `text/plain; charset=utf-8` `StreamingResponse` (simplest
  token-by-token contract; no event framing needed for a single answer).
- **Evaluation** (`backend/eval/run_eval.py`): sequential calls to avoid rate limits, reports
  validity, category accuracy, total tokens, per-call and p95 latency, and exits non-zero when
  thresholds or provider access fail.

## Post-Design Constitution Re-Check

| Gate | Re-check |
| --- | --- |
| Backend standards | PASS — new routes use existing Problem Details handlers; ticket fields ship via one Alembic revision; no `create_all()` in app code |
| Frontend standards | PASS — `aiApi.ts` uses the shared `client.ts` helpers; hooks own loading/abort; strict types updated |
| Security | PASS — both AI routes depend on `CurrentUser`; masking precedes provider access; no PII/content logging; key stays in `.env` |
| Quality gates | PASS — `tests/test_ai.py` covers every requested behavior; legacy fixtures/assertions remain valid because changes are additive and `category` defaults to `general`; the existing Playwright suite is rerun as a regression gate |
| Spec-driven | PASS — artifacts generated here precede `tasks.md` and implementation |

## Complexity Tracking

> No constitution violations were required to deliver this feature.

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| _(none)_ | — | — |

## Phase Handoff

- **Phase 0**: [research.md](./research.md) resolves provider, masking, validation, timeout,
  audit-storage, and streaming decisions.
- **Phase 1**: [data-model.md](./data-model.md), [contracts/ai-api.md](./contracts/ai-api.md),
  [contracts/tickets.md](./contracts/tickets.md), and [quickstart.md](./quickstart.md).
- **Phase 2**: `/speckit.tasks` will derive ordered, independently testable tasks from these
  artifacts.
