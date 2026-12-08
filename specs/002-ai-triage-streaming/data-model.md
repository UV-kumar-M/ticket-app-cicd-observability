# Phase 1 Data Model: AI Triage and Streaming Support Assistant

**Feature**: `002-ai-triage-streaming` | **Date**: 2026-12-08

The feature adds columns to the existing `tickets` table. No new tables, foreign keys, or
relationships are introduced. Chat conversations are ephemeral browser state and are not
persisted.

## Enumerations

### `TicketCategory` (stored + API)

| Value | Meaning |
| --- | --- |
| `general` | Default/uncategorized; also the manual-triage fallback category |
| `it` | Software, hardware, accounts, connectivity |
| `access` | Login, permissions, grants, lockouts |
| `billing` | Invoices, payments, refunds, plan changes |
| `hr` | People operations, leave, benefits, onboarding |
| `facilities` | Building, equipment, workspace, maintenance |

### `TriageCategory` (AI suggestion only)

`it | access | billing | hr | facilities`. Excludes `general` so the provider cannot propose
the fallback bucket.

### `TicketPriority`

Reuses the existing `low | medium | high | critical` enum.

### `TriageSource`

| Value | Meaning |
| --- | --- |
| `ai` | Suggestion came from a successfully validated provider response |
| `manual triage` | Suggestion came from the graceful fallback path |

## Ticket entity (extended)

Existing fields (`id`, `title`, `description`, `status`, `priority`, `reporter_id`,
`created_at`, `sla_due_at`, `updated_at`) are unchanged.

| Column | Type | Null | Default | Rules |
| --- | --- | --- | --- | --- |
| `category` | `String(20)` | No | `general` (server default) | `TicketCategory`; indexed; existing rows backfilled to `general` |
| `suggested_reply` | `String(2000)` | Yes | `NULL` | Final, possibly user-edited reply text; only stored when AI help was used |
| `ai_category` | `String(20)` | Yes | `NULL` | `TicketCategory` value the user was shown (may be `general` for fallback) |
| `ai_priority` | `String(20)` | Yes | `NULL` | `TicketPriority` value the user was shown |
| `final_category` | `String(20)` | Yes | `NULL` | Server-copied `category` at creation when AI metadata was supplied |
| `final_priority` | `String(20)` | Yes | `NULL` | Server-copied `priority` at creation when AI metadata was supplied |
| `overridden` | `Boolean` | Yes | `NULL` | `true` when an AI suggestion exists and either final value differs; `false` when accepted unchanged |
| `triage_source` | `String(30)` | Yes | `NULL` | `TriageSource` value or `NULL` when no AI help |

### Audit semantics

- **No AI help**: `ai_*`, `final_*`, `overridden`, `triage_source`, and `suggested_reply` remain
  `NULL`. `category` defaults to `general`.
- **Accepted suggestion**: `ai_category == final_category` and `ai_priority == final_priority`;
  `overridden = false`.
- **Overridden suggestion**: at least one final value differs from the suggestion;
  `overridden = true`. Both suggestion and final values are retained.
- **Manual fallback**: `triage_source = "manual triage"`, `ai_category` may be `general`,
  `ai_priority = "medium"`, and override is computed the same way.
- **Reply text**: `suggested_reply` stores the final, possibly user-edited reply. It is not part
  of the override comparison and no original AI reply is retained.
- Server authority: the API derives `final_category`, `final_priority`, and `overridden` from
  the persisted ticket values. Clients cannot submit `final_*` or `overridden`.
- Audit fields are written once at creation and are not patchable. Later `PATCH /tickets/{id}`
  edits change `category`/`suggested_reply` only; the creation-time audit pair remains intact.

## Pydantic schemas

### Triage

```text
TriageRequest
  title: str            (3..120)
  description: str      (1..2000)

TriageLLMOutput          # provider-facing, extra="forbid"
  category: TriageCategory
  priority: TicketPriority
  suggested_reply: str  (min_length=1, max_length=2000)

TriageResponse
  category: TicketCategory     # includes "general" for fallback
  priority: TicketPriority
  suggested_reply: str         (min_length=1)
  source: TriageSource
```

### Chat

```text
ChatMessage
  role: Literal["user", "assistant"]
  content: str          (1..4000)

ChatRequest
  messages: list[ChatMessage]   (1..20 items)
```

The support system prompt is server-owned. Client-supplied `system` turns are rejected with
`422` rather than forwarded to the provider.

### Ticket create/update/response additions

```text
TicketCreate
  category: TicketCategory = general
  suggested_reply: str | None   (max 2000)
  ai_category: TicketCategory | None
  ai_priority: TicketPriority | None
  triage_source: TriageSource | None

TicketPatch
  category: TicketCategory | None
  suggested_reply: str | None   (max 2000)

TicketResponse / TicketDetailResponse
  category: TicketCategory
  suggested_reply: str | None
```

`TicketCreate` keeps every existing field and default. Existing clients that omit the new fields
produce exactly the previous behavior plus `category="general"`.

## Migration

One Alembic revision (down_revision `c4a1f0b7e2d9`) using `render_as_batch=True`:

1. Add `category` as nullable, backfill every row to `general`, then alter to `NOT NULL` with a
   server default of `general` and create an index.
2. Add nullable `suggested_reply`, `ai_category`, `ai_priority`, `final_category`,
   `final_priority`, `overridden`, and `triage_source`.

Downgrade drops the new columns (batch mode for SQLite). Legacy rows survive because all new
audit columns are nullable and `category` is backfilled.

## Validation and failure rules

| Situation | Outcome |
| --- | --- |
| Unknown `category`/`priority` in a request | `422` Problem Details via existing handler |
| Unknown AI category/priority or missing reply | Retry once, then `manual triage` fallback |
| Provider timeout / transient error | Retry once within the 12s deadline, then fallback |
| No `GROQ_API_KEY` | Immediate `manual triage` fallback; no outbound call |
| Empty chat message list or over-long content | `422` Problem Details |
| Unauthenticated AI request | `401` Problem Details with `WWW-Authenticate: Bearer` |
| Provider fails mid-stream | Stream a readable fallback/interruption notice and close cleanly |
