# Implementation Plan: Suggest Similar Resolved Tickets (AI Knowledge-Base Search)

**Branch**: `003-ai-kb-similar-tickets` | **Date**: 2026-12-09 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `specs/003-ai-kb-similar-tickets/spec.md` plus the user's technical direction: FastAPI + ChromaDB `PersistentClient` (`hnsw:space="cosine"`, `backend/chroma_data`) + `google-genai` `gemini-embedding-001` through a warm singleton client, `backend/app/kb/{store,schemas,router}.py`, idempotent KB seeds in `app/seed.py`, startup auto-index, transition re-indexing, the React API/hook/panel trio, `backend/tests/test_kb.py`, and `backend/eval/kb_eval.py`.

## Summary

Add a semantic "similar resolved tickets" knowledge base to the existing support desk. Resolved and closed tickets are embedded from their title, description, category, and agent resolution comments into a persistent local ChromaDB collection using Gemini embeddings. An authenticated `POST /kb/similar` returns the top three eligible matches with a masked resolution snippet and a clamped cosine similarity; agents can rebuild the index with `POST /kb/reindex`. The knowledge base auto-populates on startup when empty, refreshes as tickets transition or gain resolution comments, and is seeded with 18 realistic resolved/closed tickets across six support topics. React surfaces appear in the create-ticket modal and ticket detail view with percentage scores, snippets, and permission-aware navigation. Verification is a mocked-embedding pytest suite plus a 10-query relevance and 30-request latency report.

## Technical Context

**Language/Version**: Python 3.14+ (backend), TypeScript strict + React 19 (frontend), PowerShell on Windows for local commands.

**Primary Dependencies**: Existing FastAPI, Pydantic v2, SQLAlchemy 2.0, PyJWT, pwdlib; new `chromadb>=1.5.9` and `google-genai>=3.8.0` (already declared in `backend/pyproject.toml`); existing typed frontend fetch wrapper.

**Storage**: Relational data stays in SQLite/`tickets.db` with no schema change. Semantic index uses ChromaDB `PersistentClient` at `backend/chroma_data` (configurable), one collection configured with `hnsw:space="cosine"`. `backend/chroma_data/` is git-ignored. No Alembic migration is required because no SQL tables change.

**Testing**: `pytest` + FastAPI `TestClient`/httpx against a `tmp_path` SQLite database and a `tmp_path` Chroma directory, with a deterministic fake embedding provider (no network). Frontend verified by `npm run lint` / `npm run build`; existing Playwright suite remains green.

**Target Platform**: Local Windows development server (`uvicorn`) plus the Vite frontend at `http://localhost:5173`; single-process deployment assumption for the local index.

**Project Type**: Monorepo web application (`backend/` FastAPI + `frontend/` React).

**Performance Goals**: Warm `POST /kb/similar` p95 < 1.5 s and p50 reported over a 30-request local benchmark. Indexing is background-tolerant but not latency-gated. Startup auto-index must not prevent the API from serving when the provider is unavailable.

**Constraints**: `GEMINI_API_KEY` is a secret supplied only via `.env`; embedding model `gemini-embedding-001` at 768 dimensions; top-3 results only; similarity clamped to 0.0–1.0; tickets excluded by `exclude_ticket_id`; PII masked in indexed content and snippets; search/rebuild failures return RFC 9457 Problem Details and never break ticket workflows; all automated tests run without a live provider.

**Scale/Scope**: 18 seeded resolved/closed tickets plus the existing ticket corpus, sized for a few thousand tickets and one collection; ~1 new API router, 1 store service, 1 hook, 1 panel, 2 integration points.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Gate | Status |
|-----------|------|--------|
| I. Spec-Driven Delivery | Spec exists at `specs/003-ai-kb-similar-tickets/spec.md`; plan, research, data model, contracts, quickstart produced before implementation | PASS |
| II. Backend Standards | Python 3.14+/FastAPI/Pydantic v2/SQLAlchemy 2.0 preserved; no SQL schema change, so no Alembic migration is needed; Chroma is a non-relational vector index; errors use RFC 9457; `ruff` gate retained | PASS |
| III. Frontend Standards | React 19 + TypeScript strict + Vite; all calls go through `apiRequest` via a new `kbApi.ts`; no ad-hoc `fetch`; existing Playwright Edge suite unaffected | PASS |
| IV. Security & Access Control | Search requires the DB-verified `CurrentUser`; reindex requires `AgentUser`; secrets stay in `.env`; indexed text and snippets pass existing PII masking; cross-requester snippets are read-only and navigation is server-flagged | PASS |
| V. Quality Gates & Merge Discipline | Mocked-embedding unit/API tests, existing suite, ruff, bandit, pip-audit, frontend lint/build, and the relevance/latency report are required before merge; work belongs on `003-ai-kb-similar-tickets` and a PR | PASS |

**Gate result**: PASS — no violations, no Complexity Tracking entries required. One justified deviation: the vector index is not managed by Alembic because it is not relational application data; its lifecycle is handled idempotently by the store service.

## Project Structure

### Documentation (this feature)

```text
specs/003-ai-kb-similar-tickets/
├── plan.md              # This file
├── research.md          # Phase 0 decisions and alternatives
├── data-model.md        # Phase 1 entities, schemas, transitions
├── quickstart.md        # Phase 1 end-to-end validation guide
├── contracts/
│   └── kb-api.md        # POST /kb/similar and POST /kb/reindex contract
├── checklists/
│   └── requirements.md  # Spec quality checklist
├── spec.md
└── tasks.md             # Produced later by /speckit.tasks
```

### Source Code (repository root)

```text
backend/
├── app/
│   ├── config.py                 # MODIFY: Gemini/KB settings
│   ├── exceptions.py             # MODIFY: 503 Problem Details title
│   ├── main.py                   # MODIFY: lifespan warm/auto-index, router, transition hooks
│   ├── seed.py                   # MODIFY: 18 KB tickets + resolution comments + best-effort sync
│   └── kb/
│       ├── __init__.py           # NEW: package exports
│       ├── store.py              # NEW: embedding provider, Chroma store, indexing/search/reindex
│       ├── schemas.py            # NEW: request/response/reindex Pydantic models
│       └── router.py             # NEW: /kb/similar and /kb/reindex
├── tests/
│   ├── conftest.py               # NEW: disable auto-index for the suite
│   ├── test_api.py               # MODIFY: seed-count assertions for 18 new tickets
│   └── test_kb.py                # NEW: mocked-embedding unit/API tests
├── eval/
│   ├── kb_queries.json           # NEW: 10 fixed evaluation queries
│   └── kb_eval.py                # NEW: relevance + 30-request p50/p95 report
├── chroma_data/                  # RUNTIME, git-ignored
├── .env.example                  # MODIFY: GEMINI/KB settings
├── SPEC.md                       # MODIFY: KB endpoints and behavior
└── openapi.json                  # MODIFY: regenerate from app.openapi()

frontend/
├── src/
│   ├── api/kbApi.ts              # NEW: typed wrappers
│   ├── hooks/useSimilarTickets.ts# NEW: debounced, abortable search state
│   ├── components/ai/SimilarTicketsPanel.tsx # NEW: shared panel
│   ├── components/tickets/CreateTicketForm.tsx   # MODIFY: panel + open-ticket callback
│   ├── components/tickets/TicketDetailView.tsx   # MODIFY: panel + open-ticket callback
│   ├── components/tickets/TicketWorkspace.tsx    # MODIFY: selection callback wiring
│   ├── types/api.ts              # MODIFY: KB types
│   └── App.css                   # MODIFY: panel styles
└── package.json                  # unchanged (no new dependency)
```

**Structure Decision**: Keep the existing monorepo layout. The backend gains one self-contained `app/kb/` package exactly as requested (`store.py`, `schemas.py`, `router.py`) and hooks into the existing `main.py`, `seed.py`, and exception handling. The frontend follows the established `api/` → `hooks/` → `components/` layering and reuses the workspace selection state instead of adding a router. No new services, containers, or SQL migrations.

## Implementation Phases

### Phase A — Backend foundation

1. Add settings: `gemini_api_key` (`SecretStr | None`), `gemini_embedding_model="gemini-embedding-001"`, `gemini_embedding_dimensions=768`, `chroma_path` (default `<backend>/chroma_data`), `kb_collection_name="resolved_tickets"`, `kb_top_k=3`, `kb_autoindex=True`, `kb_embed_batch_size=100`; update `.env.example` and `.gitignore`.
2. Implement `app/kb/store.py`: warm `google-genai` client singleton, `EmbeddingProvider` seam, lazy Chroma `PersistentClient`/collection singleton (cosine HNSW), document composition + PII masking, resolution-text assembly, idempotent upsert via `kb-ticket-{id}`, removal, search with cosine→similarity clamping and exclusion, full reindex with counts, startup `ensure_indexed`, and best-effort transition sync.
3. Implement `app/kb/schemas.py`: `SimilarTicketsRequest` (query 1–2000 trimmed, `exclude_ticket_id >= 1` optional), `SimilarTicketMatch` (ticket_id, title, category, status, resolution_snippet, similarity, navigable), `SimilarTicketsResponse`, `KbReindexResponse`.
4. Implement `app/kb/router.py`: `POST /kb/similar` (`CurrentUser`) and `POST /kb/reindex` (`AgentUser`); map store/provider failures to 503 Problem Details and never leak provider details.
5. Wire `main.py`: add lifespan warm/auto-index gated by key + `kb_autoindex`, include router, and call best-effort sync after ticket create/update/delete and comment create. Extend `exceptions.py` for 503.

### Phase B — Seed and contract

1. Extend `app/seed.py` with 18 resolved/closed tickets (3 each: Authentication/SSO, Network/VPN, Hardware, Billing, Email, Software Access), category mapping, agent-authored resolution comments, idempotent lookups, and best-effort KB sync after commit. Expected first-run counts become 26 tickets / 24 comments; the seed-count assertions in `tests/test_api.py` must be updated in the same change.
2. Update `backend/SPEC.md` and regenerate `backend/openapi.json`; note KB behavior in `docs/architecture.md` if wiring changes.

### Phase C — Frontend

1. Add KB types to `types/api.ts` and `kbApi.ts` wrappers.
2. Add `useSimilarTickets.ts` with debounce (~450 ms), minimum content gate, abort/request-id guards, retry, and exclusion support.
3. Add `SimilarTicketsPanel.tsx` (loading/empty/error/list states, percent badge, category/status, snippet, navigable link).
4. Integrate with `CreateTicketForm.tsx` (draft query, close-and-open on select), `TicketDetailView.tsx` (exclude current, open on select), and `TicketWorkspace.tsx` (selection callback). Add styles in `App.css`.

### Phase D — Verification

1. Add `tests/conftest.py` (`KB_AUTOINDEX=false`) and `tests/test_kb.py` covering scope, fields/ordering/score bounds, exclusion, empty/validation, auth/RBAC, idempotent reindex/removal, transition sync, PII masking, degradation, and seed coverage.
2. Update `tests/test_api.py` seed expectations for the 18 added tickets and 18 resolution comments (first run becomes `{"users": 4, "tickets": 26, "comments": 24}`; DB totals match) so the pre-existing suite still passes; adjust any other exact-count assertions the new seed rows touch.
3. Add `eval/kb_queries.json` and `eval/kb_eval.py`; run against real embeddings, write `eval/kb_eval_report.md`, and confirm ≥7/10 relevance and p95 < 1.5 s over 30 requests.
4. Run backend `pytest`, `ruff`, `bandit`, `pip-audit`; frontend `npm run lint` and `npm run build`; update task checkboxes only after results are captured.

## Post-Design Constitution Check

Re-evaluated after research and design: all five principles still PASS. The design keeps SQL schema untouched (no Alembic), routes all frontend traffic through the typed wrapper, enforces DB-verified authentication and agent-only reindex, keeps secrets in `.env`, masks PII, preserves RFC 9457 errors, and treats tests/lint/audit plus the relevance and latency report as merge gates.

## Complexity Tracking

No constitution violations. No additional projects, repositories, or abstractions beyond the requested `app/kb/` package and its frontend counterparts.
