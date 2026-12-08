# Phase 0 Research: AI Triage and Streaming Support Assistant

**Feature**: `002-ai-triage-streaming` | **Date**: 2026-12-08

All Technical Context unknowns are resolved below. No `NEEDS CLARIFICATION` items remain.

## R-001 — Groq access through the OpenAI Python SDK

**Decision**: Use the official `openai` package with `AsyncOpenAI(base_url="https://api.groq.com/openai/v1",
api_key=settings.groq_api_key)` and `settings.groq_model` (from `GROQ_MODEL` in `backend/.env`).

**Rationale**: The OpenAI-compatible surface gives us one client for chat completions, streaming
deltas, JSON mode, usage accounting, and typed provider errors (`APITimeoutError`,
`RateLimitError`, `APIConnectionError`, `InternalServerError`). The base URL is a code constant,
not environment-controlled, so a misconfiguration cannot redirect prompts to an arbitrary host.
Returning `None` from the client factory when no key is set lets every caller fall back without
attempting a request.

**Alternatives considered**:
- Groq-native SDK: fewer shared types and no benefit for an OpenAI-compatible contract.
- Raw `httpx`: reimplements streaming, retries, and error classification for no gain.
- Configurable base URL: rejected as an SSRF/supply-chain footgun.

## R-002 — PII masking strategy

**Decision**: Implement a pure `mask_pii(text) -> str` helper. Mask email addresses first with an
RFC-practical pattern, then scan phone candidates with a boundary-aware pattern and a callback
that keeps only candidates with 7–15 digits and rejects date-like strings. Replace with literal
`[EMAIL]` and `[PHONE]`.

**Rationale**: Deterministic regex masking is fast, dependency-free, easy to unit test, and
covers the required formats (spaces, dashes, parentheses, country prefixes). Masking emails
first prevents digits inside an address from being reconsidered as a phone. A digit-count gate
avoids masking short IDs, while the date guard avoids mangling ISO timestamps.

**Alternatives considered**:
- Microsoft Presidio: heavy NLP/spaCy dependency, slower, overkill for two entity types.
- Provider-side redaction: too late; the raw text would already have left the process.
- Masking only in the UI: bypassable and violates the backend source-of-truth rule.

**Known limits**: Free-form names/addresses are out of scope; masking is best-effort and
documented in `THREATS.md`.

## R-003 — Versioned prompt and strict output schema

**Decision**: Store the triage system prompt in `backend/prompts/triage_v1.txt`, load it once
with `functools.lru_cache`, and export `TRIAGE_PROMPT_VERSION = "triage_v1"`. Ask the provider
for JSON mode (`response_format={"type": "json_object"}`) and validate with a dedicated
`TriageLLMOutput` Pydantic model using `extra="forbid"` and enums:
`category ∈ {it, access, billing, hr, facilities}`,
`priority ∈ {low, medium, high, critical}`,
`suggested_reply` non-empty.

**Rationale**: Keeping the prompt in a file makes revisions reviewable and traceable. JSON mode
plus strict Pydantic validation turns provider drift into a controlled retry instead of a
runtime error. Fence/prose stripping tolerates models that wrap JSON despite the instruction.

**Alternatives considered**:
- Inline prompt strings: hard to review and version.
- JSON Schema/grammar enforcement: not guaranteed across Groq models; Pydantic remains the
  authoritative gate.
- `extra="ignore"`: would silently accept unexpected fields, contrary to the spec edge case.

## R-004 — Timeout, one retry, and graceful fallback

**Decision**: Wrap the triage attempt loop in one monotonic deadline of
`settings.ai_timeout_seconds` (default 12). Allow at most two attempts. Retry once on malformed
JSON, schema validation failure, provider timeout, connection error, rate limit, and 5xx.
Do not retry on missing configuration or non-transient auth errors. On exhaustion return a
`TriageResponse` with `category="general"`, `priority="medium"`, a constant non-empty reply, and
`source="manual triage"`; never raise to the route.

**Rationale**: A single overall deadline preserves the user-facing 12-second guarantee even if
the first attempt stalls. Fast failures (bad JSON) leave time for the retry. The fallback keeps
ticket creation usable during outages, and the source label feeds audit logging.

**Alternatives considered**:
- 12 seconds per attempt (worst case 24s+): violates the spec's response-time success criterion.
- Exponential backoff with more retries: exceeds the requested retry budget and worsens latency.
- Returning HTTP 502: breaks the "ticket creation still succeeds" requirement.

## R-005 — Audit storage for AI suggestion vs final choice

**Decision**: Add audit columns directly to `tickets`: `category` (default `general`),
`suggested_reply`, `ai_category`, `ai_priority`, `final_category`, `final_priority`,
`overridden`, `triage_source`. `POST /tickets` accepts the suggestion fields the client saw plus
the final category/priority/reply; the server always derives `final_*` from the persisted row
and computes `overridden` as a value comparison. Audit fields stay `NULL` when no AI metadata is
supplied. Audit columns are not exposed through `TicketPatch`.

**Rationale**: Writing one row keeps ticket creation atomic, preserves the existing response
builder, and avoids a join. The literal field names match the requirement. Server-derived
`final_*`/`overridden` prevents a client from lying about whether it overrode the suggestion.
Only columns are added, so the existing migration smoke assertion (table name subset) and
legacy ticket fixtures remain valid.

**Alternatives considered**:
- Separate `triage_audits` table: cleaner normalization but adds a join, a second write, and
  more surface area for no functional gain in this scope.
- Trusting client-supplied `overridden`: weaker audit integrity.
- Deferring audit to a background job: risks losing records and complicates tests.

## R-006 — Streaming transport for `/ai/chat`

**Decision**: Return a FastAPI `StreamingResponse` with `media_type="text/plain; charset=utf-8"`
and no buffering headers; yield provider delta text chunks, then stop. Prepend a versioned
support-assistant system prompt, mask every message, and on failure yield a readable fallback
(or append a short interruption notice if tokens already streamed).

**Rationale**: The UI needs one continuous answer, not named events. Plain text keeps the
frontend reader trivial, makes `TestClient` streaming assertions direct, and still satisfies
"token by token". The fallback is inside the body because headers may already be sent.

**Alternatives considered**:
- SSE (`text/event-stream`) with `token`/`done` events: useful for multipart tool events, but
  unnecessary framing here.
- WebSockets: bidirectional complexity not required for request/response chat.
- Buffering the full answer: defeats the streaming requirement.

## R-007 — Frontend integration pattern

**Decision**: Extend `src/api/client.ts` with a shared `apiStream()` that resolves the base URL,
attaches the bearer token, and parses Problem Details on non-2xx. Add `src/api/aiApi.ts` with
`requestTriage()` (JSON through `apiRequest`) and `streamChat()` (reads the streamed body).
Add `useTriageSuggestion` and `useSupportChat` hooks that own loading/streaming/error state and
`AbortController` cleanup. Render `TriageSuggestionPanel` inside the create form and
`SupportAssistantPanel` from the workspace, opened from the header.

**Rationale**: Keeps the constitution's single typed API boundary (no raw `fetch` in feature
code), matches the mandatory `types` / `api` / `hooks` / `components` split, and ensures aborts
on unmount/close. The form sends the suggestion snapshot for auditing and lets the user edit all
three values before submit.

**Alternatives considered**:
- `EventSource`: cannot POST or attach an Authorization header.
- Local component `fetch`: violates the frontend constitution.
- Storing chat history server-side: out of scope; panel session state is sufficient.

## R-008 — Offline evaluation methodology

**Decision**: Ship `backend/eval/synthetic_tickets.json` with 20 samples (`id`, `title`,
`description`, `expected_category`), including email and phone PII rows. `run_eval.py`
invokes the triage service sequentially, records per-ticket structured validity, category match,
prompt/completion tokens, and latency, then prints JSON with validity rate, category accuracy,
total tokens, mean and p95 latency, and threshold status. Exit 0 only when validity ≥ 95% and
accuracy ≥ 80%; exit non-zero on missing provider access or unreachable provider.

**Rationale**: Reusing the service (not HTTP) measures the real prompt/validation path while
avoiding auth and server orchestration. Sequential calls respect rate limits and make latency
comparable. Failing loudly on provider issues avoids misleading zero-token "success" reports.

**Alternatives considered**:
- Running through the HTTP endpoint: adds auth/session noise without testing different logic.
- Parallel calls: faster but rate-limit-prone and distorts latency.
- Hard-gating tokens/latency: the spec treats them as reported measurements, not release gates.

## R-009 — Test strategy and isolation

**Decision**: Add `backend/tests/test_ai.py` using the existing `TestClient`/`tmp_path` fixture
pattern. Test PII masking as a pure function; inject fake provider clients through
`app.ai.client.get_ai_client` to exercise valid output, malformed-first-then-valid retry,
timeout, transient error, and both-invalid fallback; verify audit columns by querying the
isolated session; and consume `/ai/chat` with `client.stream(...)` to assert incremental chunks
and fallback text. Run retry/stream unit cases with `asyncio.run` to avoid new test
dependencies. Never call the real provider.

**Rationale**: No network in CI, deterministic timing, and no new packages. Monkeypatching the
client factory keeps service logic under test while leaving FastAPI auth/validation intact.

**Alternatives considered**:
- `respx`/`pytest-httpx`: extra dependency for behavior already reachable via the factory seam.
- `pytest-asyncio`: unnecessary for these cases.
- Live Groq calls in CI: flaky, costly, and secret-dependent.

## Resolved Technical Context

| Topic | Resolution |
| --- | --- |
| Language / runtime | Python 3.14+, TypeScript strict, React 19, Vite 8 |
| AI provider | Groq via `openai` SDK, fixed base URL, `GROQ_API_KEY` / `GROQ_MODEL` from `.env` |
| Storage | SQLite + one Alembic revision adding ticket AI columns |
| Performance | 12s triage deadline, immediate streamed chunks, linear masking |
| Scale | Single node, low volume, 20 evaluation samples |
| Testing | pytest/httpx, fake provider seam, existing suite unchanged, Playwright optional |
