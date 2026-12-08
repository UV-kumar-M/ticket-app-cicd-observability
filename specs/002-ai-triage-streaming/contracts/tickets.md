# Contract: Ticket API Delta (Category and Triage Audit)

**Feature**: `002-ai-triage-streaming` | **Date**: 2026-12-08

This document describes only the additive changes to the existing ticket contract. All previous
fields, defaults, RBAC rules, pagination, SLA behavior, and Problem Details shapes remain in
force.

## `POST /tickets` — request additions

```json
{
  "title": "Cannot access payroll portal",
  "description": "MFA codes are rejected after changing phones.",
  "priority": "high",
  "status": "open",
  "category": "access",
  "suggested_reply": "We have reset your MFA enrollment and will confirm shortly.",
  "ai_category": "access",
  "ai_priority": "high",
  "triage_source": "ai"
}
```

| Field | Type | Required | Default | Notes |
| --- | --- | --- | --- | --- |
| `category` | string | No | `general` | `general \| it \| access \| billing \| hr \| facilities` |
| `suggested_reply` | string \| null | No | `null` | Final reply text (max 2000) |
| `ai_category` | string \| null | No | `null` | Suggestion the user saw; may be `general` for fallback |
| `ai_priority` | string \| null | No | `null` | `low \| medium \| high \| critical` |
| `triage_source` | string \| null | No | inferred | `ai` or `manual triage`; inferred as `ai` when AI fields are present |

Server-derived fields (must **not** be sent; unknown fields are ignored by the existing schema
behavior):

- `final_category` = persisted `category`
- `final_priority` = persisted `priority`
- `overridden` = `true` iff AI metadata exists and `ai_category != category` or
  `ai_priority != priority`, otherwise `false` when AI metadata exists, `null` when none does.
- `reporter_id` remains derived from the token.
- `sla_due_at` continues to be computed once from `created_at` + final `priority`.

Existing clients that send only `title`, `description`, `priority`, `status` keep working and
receive `category = "general"` with null audit fields.

## `POST /tickets` — response additions

```json
{
  "id": 42,
  "title": "Cannot access payroll portal",
  "description": "MFA codes are rejected after changing phones.",
  "status": "open",
  "priority": "high",
  "category": "access",
  "suggested_reply": "We have reset your MFA enrollment and will confirm shortly.",
  "reporter_id": 7,
  "created_at": "2026-12-08T10:00:00Z",
  "updated_at": "2026-12-08T10:00:00Z",
  "sla_due_at": "2026-12-08T18:00:00Z",
  "is_overdue": false,
  "sla_state": "on_track"
}
```

- `category` is always present.
- `suggested_reply` is `null` when no AI help was used.
- Audit comparison columns are persisted but not exposed in the ticket response. The audit
  compares category and priority only; `suggested_reply` stores the final (possibly edited) text,
  so no original AI reply is retained.

## `GET /tickets` and `GET /tickets/{id}`

Each ticket item/detail gains `category` (always) and `suggested_reply` (nullable). Filters and
RBAC scope are unchanged; `category` is not a filter in this feature.

## `PATCH /tickets/{id}` — request additions

| Field | Type | Notes |
| --- | --- | --- |
| `category` | string \| null | Existing RBAC applies (employee own ticket; agent any). Supplying `null` still returns `422`. |
| `suggested_reply` | string \| null | Same ownership rules. |

Patching these fields does **not** rewrite the creation-time audit columns (`ai_*`, `final_*`,
`overridden`, `triage_source`).

## Error and authorization invariants

- Unauthenticated ticket requests: `401` Problem Details + `WWW-Authenticate: Bearer`.
- Invalid `category`/`priority`: `422` Problem Details with field-level `errors[]`.
- Employees still cannot create non-`open` tickets, delete tickets, change `status`, or access
  another user's ticket.
- `final_*`/`overridden` are never accepted from clients.
