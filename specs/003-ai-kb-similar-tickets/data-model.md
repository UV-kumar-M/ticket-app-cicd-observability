# Data Model: Suggest Similar Resolved Tickets (AI Knowledge-Base Search)

**Feature**: `003-ai-kb-similar-tickets` | **Date**: 2026-12-09

This feature adds no SQL tables and no Alembic migration. It derives a searchable knowledge-base entry from existing `tickets`, `comments`, and `users` rows and persists vectors in ChromaDB.

## 1. Existing entities consumed

### Ticket (`tickets`)
Source of indexed identity and content.

| Field | Type | KB usage |
|-------|------|----------|
| `id` | integer, PK | Chroma id `kb-ticket-{id}`, response `ticket_id` |
| `title` | string(120) | Embedded, metadata, response |
| `description` | string(2000) | Embedded, resolution fallback |
| `status` | `open \| in_progress \| resolved \| closed` | Eligibility gate (only `resolved`/`closed`) and response `status` |
| `category` | `general \| it \| access \| billing \| hr \| facilities` | Embedded and response `category` |
| `suggested_reply` | string(2000), nullable | Resolution fallback text when no agent comment exists |
| `reporter_id` | integer, FK users | Server-side `navigable` computation only; never embedded |
| `updated_at` | UTC datetime | Change detection support; not embedded |

### Comment (`comments`)
Source of resolution text for eligible tickets.

| Field | Type | KB usage |
|-------|------|----------|
| `id` | integer, PK | Ordering tie-break within a ticket |
| `ticket_id` | integer, FK tickets | Grouping |
| `author_id` | integer, FK users | Joined to `users.role`; only `agent` comments count as resolution |
| `body` | string(1000) | Concatenated into resolution text, then masked/capped |
| `created_at` | UTC datetime | Resolution ordering (ascending) |

### User (`users`)
Read-only join to classify comment authors and evaluate navigation permission.

| Field | Type | KB usage |
|-------|------|----------|
| `id` | integer | Join with `comments.author_id`; compare with `reporter_id` for `navigable` |
| `role` | `employee \| agent` | Resolution comment filter and permission check |

## 2. Knowledge-base entry (derived, persisted in Chroma)

Logical entity assembled at index time. One entry per eligible ticket.

| Field | Type | Source | Validation / rule |
|-------|------|--------|-------------------|
| `id` | string | `kb-ticket-{ticket_id}` | Unique, deterministic, upsert-safe |
| `embedding` | float[768] | Gemini `gemini-embedding-001` | L2-normalized provider output, cosine space |
| `document` | string | Composed text | Title + category + description + resolution; PII-masked |
| `ticket_id` | integer metadata | `tickets.id` | ≥ 1 |
| `title` | string metadata | `tickets.title` | Required, non-empty |
| `category` | string metadata | `tickets.category` | Existing enum value |
| `status` | string metadata | `tickets.status` | `resolved` or `closed` at index time |
| `resolution_snippet` | string metadata | Resolution text | ≤ 500 chars, ends with `…` when truncated, PII-masked |
| `content_hash` | string metadata | SHA-256 of composed, masked content | Used to skip unchanged entries on rebuild |
| `indexed_at` | string metadata | UTC ISO-8601 | Rewritten on every upsert |

Collection configuration: `name=settings.kb_collection_name` (default `resolved_tickets`), `metadata={"hnsw:space": "cosine"}`, local persistence at `settings.chroma_path` (default `backend/chroma_data`).

### Document composition

```text
Title: <title>
Category: <category>
Description: <description>
Resolution: <agent comments joined by newline | suggested_reply | description>
```

- Masks emails and phones using `app.ai.pii.mask_pii` over the whole composed text.
- Embeds at most 2,000 characters of resolution text; the document may be capped at ~4,000 characters.
- Excludes reporter/additional personal identifiers by construction.

### Resolution text derivation (precedence)

1. Agent-authored comments on the ticket, ascending by `created_at`/`id`, joined by newlines.
2. If none, a non-empty `tickets.suggested_reply`.
3. If neither, `tickets.description`.

The snippet always derives from the chosen resolution text; when the third fallback is used and no resolution exists, the response snippet is the description excerpt (the API may prepend “No resolution recorded:” only if it fits the 500-character budget — otherwise it returns the description excerpt).

## 3. API data transfer objects (`app/kb/schemas.py`)

### `SimilarTicketsRequest`
| Field | Type | Constraints |
|-------|------|-------------|
| `query` | string | Trimmed; 1–2,000 characters; required |
| `exclude_ticket_id` | integer \| null | Optional; ≥ 1 when present |

Validation failures use the existing RFC 9457 `422 Validation Error` shape via FastAPI/Pydantic.

### `SimilarTicketMatch`
| Field | Type | Constraints |
|-------|------|-------------|
| `ticket_id` | integer | ≥ 1 |
| `title` | string | Non-empty |
| `category` | `TicketCategory` | Existing enum |
| `status` | `TicketStatus` | `resolved` or `closed` |
| `resolution_snippet` | string | ≤ 500 chars, masked |
| `similarity` | float | `0.0 ≤ similarity ≤ 1.0`, rounded to 4 decimals |
| `navigable` | boolean | True for agents or the ticket's reporter |

### `SimilarTicketsResponse`
| Field | Type | Constraints |
|-------|------|-------------|
| `items` | `SimilarTicketMatch[]` | 0–3 items, ordered by descending similarity then ascending `ticket_id` |

### `KbReindexResponse`
| Field | Type | Meaning |
|-------|------|---------|
| `indexed` | integer ≥ 0 | New or changed tickets embedded and upserted |
| `skipped` | integer ≥ 0 | Eligible tickets whose content hash matched |
| `removed` | integer ≥ 0 | Stale ids deleted from the collection |
| `total` | integer ≥ 0 | Eligible tickets considered in this run (`indexed + skipped`) |

## 4. Evaluation entities (`backend/eval/`)

### `EvalQuery` (`eval/kb_queries.json`)
| Field | Type | Meaning |
|-------|------|---------|
| `id` | string | Stable query key, `q01`–`q10` |
| `query` | string | Natural-language text sent to `/kb/similar` |
| `expected_title` | string | Seeded ticket title that should appear in the top 3 |
| `topic` | string | One of the six required topic areas |

### `EvalReport` (`eval/kb_eval_report.md`)
Records: run timestamp, provider/model/dimensions, collection size, per-query top-3 titles and best similarity, relevant count (`≥ 7` required), latency samples (`30`), p50, p95 (`< 1.5 s` required), and overall pass/fail.

## 5. State transitions and index actions

| Trigger | Ticket state | Index action |
|---------|--------------|--------------|
| Ticket created | `resolved`/`closed` | Upsert (best effort) |
| Ticket created | `open`/`in_progress` | None |
| Ticket PATCH changes content | `resolved`/`closed` | Upsert with new content (best effort) |
| Ticket PATCH status | → `resolved`/`closed` | Upsert |
| Ticket PATCH status | → `open`/`in_progress` | Remove id from collection (best effort) |
| Agent comment added | `resolved`/`closed` | Upsert because resolution text changed |
| Comment added | `open`/`in_progress` | None |
| Ticket deleted | any | Remove id (best effort) |
| Startup | collection count 0 and eligible tickets > 0 | Full reindex if provider configured and `kb_autoindex` |
| `POST /kb/reindex` | any | Full idempotent rebuild with counts |

All write-path actions are best effort: failures are logged, never propagated into the ticket request. Search reads only successfully indexed state.

## 6. Invariants

1. Only tickets with status `resolved` or `closed` exist in the collection and can be returned.
2. Collection ids are unique per ticket; repeated indexing never duplicates an entry.
3. `resolution_snippet` and `document` contain no unmasked email address, phone number, reporter name, or reporter email.
4. `similarity` is always finite and within 0.0–1.0; ordering is deterministic.
5. `exclude_ticket_id`, when present and matching an entry, never appears in the response.
6. `navigable` is true exactly when the caller is an agent or the ticket's reporter; it never grants access on its own.
7. The collection survives process restarts and can be rebuilt from SQLite alone.
8. A missing/empty provider key, provider outage, or malformed embedding response never breaks ticket CRUD, comments, auth, SLA, triage, or chat.
