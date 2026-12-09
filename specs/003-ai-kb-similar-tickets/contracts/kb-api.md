# API Contract: Knowledge-Base Similarity Search

**Feature**: `003-ai-kb-similar-tickets` | **Version**: 1.0 | **Date**: 2026-12-09

Base URL: `http://127.0.0.1:8000` (local). All routes require `Authorization: Bearer <JWT>`. Requests and successful responses use `application/json`; errors use `application/problem+json` (RFC 9457). These endpoints must also be reflected in `backend/SPEC.md` and the regenerated `backend/openapi.json`.

---

## POST /kb/similar

Return up to three previously resolved or closed tickets that are semantically closest to the supplied query.

### Authentication

Any authenticated user (`employee` or `agent`). The caller is resolved from the bearer token against the database, per existing auth behavior.

### Request body

```json
{
  "query": "VPN disconnects every few minutes on hotel Wi-Fi",
  "exclude_ticket_id": 42
}
```

| Field | Type | Required | Constraints |
|-------|------|----------|-------------|
| `query` | string | yes | Trimmed length 1–2,000 characters; empty/whitespace rejected |
| `exclude_ticket_id` | integer \| null | no | ≥ 1; unknown or unindexed ids are ignored |

### Success response — `200 OK`

```json
{
  "items": [
    {
      "ticket_id": 7,
      "title": "VPN drops every few minutes on hotel Wi-Fi",
      "category": "it",
      "status": "resolved",
      "resolution_snippet": "The corporate VPN profile was pinned to UDP 500/4500. Switching the client to TCP 443 and re-importing the profile kept the tunnel stable on captive-portal networks.…",
      "similarity": 0.8734,
      "navigable": false
    }
  ]
}
```

| Field | Type | Guarantees |
|-------|------|------------|
| `items` | array | 0–3 elements; descending `similarity`, then ascending `ticket_id` on ties |
| `items[].ticket_id` | integer | Matched ticket id |
| `items[].title` | string | Current ticket title (authoritative from the database) |
| `items[].category` | enum | `general \| it \| access \| billing \| hr \| facilities` |
| `items[].status` | enum | Always `resolved` or `closed` |
| `items[].resolution_snippet` | string | ≤ 500 chars, PII-masked, ellipsis when truncated |
| `items[].similarity` | number | Cosine similarity clamped to `0.0–1.0`, rounded to 4 decimals |
| `items[].navigable` | boolean | `true` when the caller is an agent or the ticket's reporter; otherwise `false` |

An empty knowledge base or no comparable ticket returns `200` with `{"items": []}`. Low similarity does not produce an error.

### Error responses

| Status | When | Body |
|--------|------|------|
| `401 Unauthorized` | Missing/invalid/expired token | Problem Details, `WWW-Authenticate: Bearer` |
| `422 Validation Error` | Empty/whitespace/oversized query or invalid exclusion | Problem Details with `errors[]` |
| `503 Service Unavailable` | Embedding provider unavailable, times out, or returns malformed data | Problem Details, `type` suffix `service-unavailable` |

All errors follow the existing shape:

```json
{
  "type": "https://example.com/problems/service-unavailable",
  "title": "Service Unavailable",
  "status": 503,
  "detail": "Similar-ticket search is temporarily unavailable. Please try again.",
  "instance": "/kb/similar"
}
```

### Behavioral guarantees

- Never returns `open` or `in_progress` tickets, deleted tickets, or the excluded ticket.
- Never echoes raw provider errors, stack traces, reporter identities, or reporter emails.
- Failure does not mutate the knowledge base and does not block ticket workflows.
- Repeated identical queries over unchanged data return stable ordering.

---

## POST /kb/reindex

Rebuild the knowledge base from all currently eligible tickets. Idempotent.

### Authentication

Agent role required. Employees receive `403 Forbidden`.

### Request body

None. (An empty body or `{}` is accepted.)

### Success response — `200 OK`

```json
{
  "indexed": 20,
  "skipped": 16,
  "removed": 2,
  "total": 36
}
```

| Field | Type | Meaning |
|-------|------|---------|
| `indexed` | integer ≥ 0 | Tickets newly embedded or re-embedded because content changed |
| `skipped` | integer ≥ 0 | Eligible tickets unchanged since last index (content hash match) |
| `removed` | integer ≥ 0 | Index entries deleted because the ticket became ineligible or was deleted |
| `total` | integer ≥ 0 | Eligible tickets considered this run (`indexed + skipped`) |

A run with no eligible tickets returns zeros and `200`, not an error.

### Error responses

| Status | When | Body |
|--------|------|------|
| `401 Unauthorized` | Missing/invalid/expired token | Problem Details |
| `403 Forbidden` | Caller is not an agent | Problem Details |
| `503 Service Unavailable` | Provider/index unavailable mid-run | Problem Details; previously indexed entries remain searchable |

### Behavioral guarantees

- One entry per eligible ticket; repeated runs never duplicate ids.
- Only changed content is re-embedded.
- Ids for tickets that are deleted, reopened, or moved to `in_progress` are removed.
- Failures do not erase the previous working index.

---

## Internal index contract (non-public)

Collection `resolved_tickets`, local `chromadb.PersistentClient`, `hnsw:space="cosine"`. One record per eligible ticket:

| Element | Value |
|---------|-------|
| id | `kb-ticket-{ticket_id}` |
| document | `Title / Category / Description / Resolution`, PII-masked |
| embedding | `gemini-embedding-001`, 768 dimensions, document task type |
| metadata | `ticket_id`, `title`, `category`, `status`, `resolution_snippet`, `content_hash`, `indexed_at` |

Query embeddings use the same model with the query task type. Similarity is `clamp(1 - cosine_distance, 0, 1)`.

---

## Contract sync checklist

- [ ] `backend/SPEC.md` gains a “Knowledge Base (Authenticated)” section with both endpoints and RBAC.
- [ ] `backend/openapi.json` regenerated with `uv run python -c "import json; from app.main import app; open('openapi.json', 'w').write(json.dumps(app.openapi(), indent=2))"`.
- [ ] `frontend/src/types/api.ts` mirrors `SimilarTicketMatch`, `SimilarTicketsRequest`, `SimilarTicketsResponse`, and `KbReindexResponse`.
- [ ] `frontend/src/api/kbApi.ts` uses the shared `apiRequest` wrapper only.
