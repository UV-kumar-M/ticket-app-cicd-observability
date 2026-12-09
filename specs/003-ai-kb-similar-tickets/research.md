# Research: Suggest Similar Resolved Tickets (AI Knowledge-Base Search)

**Feature**: `003-ai-kb-similar-tickets` | **Date**: 2026-12-09

All Technical Context unknowns from the plan are resolved below. No `NEEDS CLARIFICATION` items remain.

## R1. Vector store: ChromaDB PersistentClient and collection configuration

**Decision**: Use a module-level singleton `KBStore` that lazily creates `chromadb.PersistentClient(path=<chroma_path>)` and a single `get_or_create_collection(name=settings.kb_collection_name, metadata={"hnsw:space": "cosine"})`. Default path resolves to `<repo>/backend/chroma_data` via `Path(__file__).resolve().parents[2]`, overridable with `CHROMA_PATH`. Store one entry per ticket with id `kb-ticket-{ticket_id}`. Metadata is flat and scalar (`ticket_id`, `title`, `category`, `status`, `resolution_snippet`, `content_hash`, `indexed_at`); `None` values are replaced with empty strings or omitted because Chroma metadata does not accept nulls.

**Rationale**: A single persistent local collection matches the deployment model, survives restarts without re-embedding, and `hnsw:space="cosine"` gives distance semantics that map cleanly to a 0–1 similarity. Deterministic ids make upserts idempotent. Flat metadata keeps filtering and updates simple and avoids Chroma serialization issues.

**Alternatives considered**:
- Chroma server mode or a hosted vector database: operational overhead with no benefit for a local, single-process app.
- In-memory collection: violates persistence/restart requirements.
- SQLite full-text search: no semantic paraphrase matching, which is the core requirement.
- One collection per category/topic: more collections and queries, no accuracy gain at this scale.

## R2. Embeddings: google-genai, `gemini-embedding-001`, warm singleton

**Decision**: Use the synchronous `google.genai.Client` created once through a cached accessor, warmed during FastAPI lifespan (only when `GEMINI_API_KEY` is configured). Call `client.models.embed_content` with `model="gemini-embedding-001"`, `output_dimensionality=768`, and `task_type="RETRIEVAL_DOCUMENT"` for indexing or `"RETRIEVAL_QUERY"` for queries. Reindex batches up to 100 texts per call; search embeds one query. Construct the client with a bounded HTTP timeout (~8 s) via `types.HttpOptions`; if the installed google-genai version rejects that option, wrap calls in a bounded timeout helper so a hung provider cannot pin a worker.

**Rationale**: A single warm client avoids per-request TLS/connection setup, the dominant cold-start cost, and is required to hold search p95 under 1.5 s. 768 dimensions is a documented, recommended size for `gemini-embedding-001`; it keeps vectors and distance computations small while preserving retrieval quality. Task-type separation improves asymmetric query→document retrieval. Batching keeps a full rebuild inside a handful of provider calls.

**Alternatives considered**:
- 3072-dimension default vectors: higher accuracy but ~4× storage/compute and more payload, unnecessary for 18-ish to a few thousand short tickets.
- Creating a client per request: destroys the latency budget.
- Local sentence-transformers embeddings: avoids provider dependency but contradicts the requested Gemini model and adds a heavy model download.
- Async client: FastAPI sync routes already run in a worker thread; the sync client keeps the store simple and testable.

## R3. Document composition, resolution text, and PII masking

**Decision**: Compose one document per eligible ticket as `Title · Category · Description · Resolution`. Resolution text comes from comments authored by users with role `agent`, ordered by creation time, joined into a single string; if no agent comment exists, append a non-empty `suggested_reply` when present; if neither exists, fall back to the description. Cap resolution text used for embedding at 2,000 characters and the stored/displayed snippet at 500 characters with an ellipsis. Mask emails and phones with the existing `app.ai.pii.mask_pii` before embedding and before storing the snippet. Do not include reporter names or emails in documents.

**Rationale**: Agent-authored comments approximate a resolution field in a schema that has none, and the description fallback guarantees every eligible ticket is indexable. One vector per ticket fits the short-text domain and avoids chunk aggregation complexity. Reusing the established masking function keeps compliance behavior consistent across AI features.

**Alternatives considered**:
- Treat every comment as resolution: employee chatter and clarifying questions add noise.
- Index only `suggested_reply`: many tickets do not have one.
- Chunk each ticket into passage embeddings: overkill for ≤2,000-character tickets and complicates top-3 aggregation.
- Store raw text and mask only at display: leaks PII into the persisted vector store and provider payloads.

## R4. Similarity, ranking, exclusion, and response fields

**Decision**: Query Chroma for `min(top_k + 1, count)` results, convert each cosine distance `d` to `similarity = clamp(1 - d, 0.0, 1.0)`, drop the excluded ticket id in Python, then sort by `(-similarity, ticket_id)` and take three. Resolve title/category/status/reporter from SQLite for the returned ids (the index supplies score and snippet) and drop ids that are no longer eligible. `navigable` is computed server-side as `caller.role == "agent" or ticket.reporter_id == caller.id`. Unknown `exclude_ticket_id` values are harmless no-ops.

**Rationale**: Fetching one extra result sidesteps Chroma `where` edge cases and guarantees three results when the excluded ticket was the top hit. Re-reading metadata from SQLite makes responses authoritative if the index is momentarily stale and lets the server decide navigation permissions without exposing reporter identity in the vector store. Clamping handles cosine distances above 1 for unrelated vectors and satisfies the 0.0–1.0 contract.

**Alternatives considered**:
- Chroma `where={"ticket_id": {"$ne": ...}}`: fewer-than-three results when the exclusion matched, plus type/filter compatibility risk.
- Trusting index metadata for title/status: stale after edits and deletion.
- Returning reporter ids and deciding navigation client-side: leaks identity and duplicates authorization logic.

## R5. Index lifecycle: startup, transitions, deletes, and rebuilds

**Decision**: Add a FastAPI lifespan that warms the store/client and calls `ensure_indexed` when `kb_autoindex` is true, a provider key exists, and the collection count is zero. After ticket creation, PATCH, DELETE, and comment creation, call a best-effort `sync_ticket`/`remove_ticket` helper that swallows and logs failures; upsert when the ticket is resolved/closed, remove when it leaves those statuses or is deleted, and upsert when an agent comment lands on an eligible ticket. `POST /kb/reindex` loads all eligible tickets with comments in one query, compares a SHA-256 content hash against stored metadata, embeds only changed/new documents in batches, upserts, removes stale ids, and returns `indexed`/`skipped`/`removed`/`total`. Transition sync is synchronous but bounded; failures never fail the ticket request.

**Rationale**: Startup auto-index makes a freshly seeded environment useful immediately. Hash-based skipping makes rebuilds idempotent and cheap. Hooking writes keeps results fresh without a scheduler. Best-effort syncing protects the primary ticket workflows (FR-015, FR-018).

**Alternatives considered**:
- BackgroundTasks/queue for writes: eventual consistency, extra session handling, and harder deterministic tests.
- Re-embed everything on every rebuild: slow and provider-costly.
- Cron/background poller: out of scope and unnecessary with write hooks.
- Blocking ticket writes on embedding success: violates graceful-degradation requirements.

## R6. Failure handling and error contract

**Decision**: Surface provider/index failures as `503 Service Unavailable` Problem Details with a stable `type`/`title` and a user-safe detail (no provider internals). Add `503: ("service-unavailable", "Service Unavailable")` to `app/exceptions.py`. Startup auto-index catches every exception and logs a warning, leaving the app serving. The UI panel treats errors as non-blocking and offers retry. If the collection is empty, search returns `200` with `items: []`.

**Rationale**: RFC 9457 is mandatory in this repo, and 503 communicates a transient dependency failure correctly. Keeping startup non-fatal prevents a missing key or offline laptop from breaking ticket work.

**Alternatives considered**:
- Fall back to keyword-only results: silently changes semantics and can mislead users.
- Return `500`: implies a bug rather than an unavailable dependency.
- Fail startup: violates the requirement that ticket workflows keep working.

## R7. API shape, validation, and authorization

**Decision**:
- `POST /kb/similar` (any authenticated user) accepts `{ "query": string, "exclude_ticket_id": int | null }`; `query` is trimmed, 1–2,000 characters; `exclude_ticket_id` is optional and ≥ 1. Returns `{ "items": [ { "ticket_id", "title", "category", "status", "resolution_snippet", "similarity", "navigable" } ] }` with at most three items. Unauthenticated callers get the existing 401 Problem Details.
- `POST /kb/reindex` (agent only) returns `{ "indexed", "skipped", "removed", "total" }`; employees get the existing 403 Problem Details.
- Pydantic v2 models live in `app/kb/schemas.py`; status/category reuse existing enums.

**Rationale**: A single response envelope leaves room for future metadata and matches list-style responses elsewhere. `navigable` preserves RBAC without widening access. Reusing existing auth dependencies and validation handlers keeps behavior consistent and testable.

**Alternatives considered**:
- A bare array response: less extensible and inconsistent with the codebase.
- Query params instead of a body: `exclude_ticket_id` and long query text are awkward in a URL.
- Letting the client decide navigation: duplicates authorization and risks broken clicks.

## R8. Frontend integration and state model

**Decision**: Add `findSimilarTickets`/`reindexKnowledgeBase` wrappers in `api/kbApi.ts` using `apiRequest`. Implement `useSimilarTickets({ title, description, excludeTicketId, enabled })` with a ~450 ms debounce, a minimum-content gate (title ≥ 3 characters, description ≥ 10 characters), abort of the previous request, a request-id guard, `loading`/`error`/`items` state, and `refresh()`. Render one `SimilarTicketsPanel` component in both surfaces: percent badge (`Math.round(similarity * 100)`), title, category/status, snippet, and a button when `navigable`; empty/error/loading states are explicit. Integrate through a new `onOpenTicket(ticketId)` callback: `TicketWorkspace` closes the create modal or switches `selectedTicketId`, so the existing detail view loads the match. Employees see non-navigable cross-requester matches with an explanatory label. Cancel in-flight work on unmount/ticket change.

**Rationale**: Debouncing plus abort avoids request storms and stale responses. Reusing workspace selection matches the app's existing navigation model (no router). A single shared panel keeps behavior and styling consistent across both locations.

**Alternatives considered**:
- A new routing dependency: invasive for one interaction.
- Search on every keystroke without debounce: provider cost and race conditions.
- Always-clickable matches: produces 403s for employees on other requesters' tickets.
- Separate panels per surface: duplicated state logic and divergent UI.

## R9. Deterministic testing strategy

**Decision**: Add `tests/conftest.py` that sets `KB_AUTOINDEX=false` before app import (the suite already sets a test `SECRET_KEY`). In `tests/test_kb.py`, build a `KBStore` against `tmp_path` with a fake embedding provider that maps text tokens to a fixed 64-dimension hashed bag-of-words vector (MD5 token → index, L2-normalized). Override the router's `get_kb_store` dependency. Tests cover: only resolved/closed indexed; response fields and score bounds; ordering and top-3 limit; exclusion and unknown exclusion; empty collection; empty/whitespace/oversized query validation; 401 unauthenticated; 403 employee reindex; agent reindex counts; hash-based idempotency; removal on status change/delete; re-embed on resolution comment; PII masked in snippet and document; provider failure → 503 Problem Details; seed contains 18 eligible tickets with three per topic. No test touches `tickets.db`, `backend/chroma_data`, or the network.

**Rationale**: Hashed bag-of-words is deterministic, dependency-free, and produces meaningful cosine ordering for overlapping vocabulary, unlike constant or random vectors. Dependency override plus a tmp Chroma path isolates state. Setting the auto-index flag in `conftest.py` protects the suite from a developer's real `.env` key.

**Alternatives considered**:
- Monkeypatching provider HTTP calls: brittle and version-coupled.
- Constant vectors: cannot test ranking.
- Real Gemini calls in CI: non-deterministic, slow, and requires a secret.
- Reusing the real Chroma path: pollutes developer state and breaks isolation.

## R10. Relevance evaluation and latency benchmark

**Decision**: Add `eval/kb_queries.json` with 10 fixed queries, each naming an expected seeded ticket (title and/or id) and topic. `eval/kb_eval.py` ensures the index is built, runs each query, marks a query relevant when the expected ticket appears in the top 3 (printing snippets for human confirmation), records latency per request, then runs 30 requests round-robin over the same queries (after warm-up) and computes nearest-rank p50/p95. It writes `backend/eval/kb_eval_report.md` with environment, per-query results, relevance count, pass/fail thresholds (≥ 7/10, p95 < 1.5 s), and exits non-zero on failure. The script requires `GEMINI_API_KEY` and real embeddings; mocked runs are not presented as relevance evidence.

**Rationale**: A fixed query set with expected tickets makes the 7/10 target reproducible and reviewable. A warm 30-request run matches the spec's measurement and avoids cold-start contamination. Writing Markdown leaves an auditable artifact in the repo.

**Alternatives considered**:
- Automatic LLM-as-judge relevance: extra cost and variability; human confirmation is the requested mode.
- Measuring inside pytest: mixes functional tests with performance and needs a live key.
- Using Chroma-reported distances for relevance: doesn't prove the right ticket was retrieved.

## R11. Seed data design

**Decision**: Extend `app/seed.py` with 18 additional tickets, all `resolved` or `closed`, three per required topic: Authentication/SSO (category `access`), Network/VPN (`it`), Hardware (`it`), Billing (`billing`), Email (`it`), and Software Access (`access`). Each ticket gets a realistic title/description plus one agent-authored resolution comment that names the concrete fix. Existing idempotent `title + reporter` lookups are reused; new resolution comments use the existing comment idempotency check. After the DB commit, attempt a best-effort KB sync when a provider key is configured and `kb_autoindex` is enabled, printing the outcome without failing the seed.

**Rationale**: Three examples per topic give the evaluator and search meaningful coverage while staying within the requested 18. Mapping topics onto the existing category enum avoids a schema/contract change. Reusing lookup keys keeps repeated `python -m app.seed` runs safe.

**Alternatives considered**:
- Inventing new category values: would require schema, validation, UI, and contract changes.
- Creating a separate KB-only table: diverges from "index resolved tickets" and duplicates data.
- Hard-failing seed when embeddings fail: seeding should work offline; indexing can be retried via `/kb/reindex` or startup.

## R12. Performance approach

**Decision**: Keep a warm google-genai client, a cached Chroma client/collection, 768-dimension vectors, and a single query embedding per search. Avoid loading documents or metadata beyond the top `k+1`. Use SQLite only for the returned ids. Run the 30-request benchmark after at least three warm-up calls; report p50/p95 and the threshold outcome. Do not include provider cold start, reindex, or the first request after boot in the percentiles.

**Rationale**: Query embedding is the dominant cost; everything else is milliseconds at this scale. Warm singletons and small vectors are the levers that make p95 < 1.5 s achievable on a local machine.

**Alternatives considered**:
- Caching query→results: masks real latency and complicates invalidation.
- Parallel multi-query embedding: unnecessary for one query.
- Approximate shortcuts (keyword prefilter): adds complexity and can miss paraphrases.
