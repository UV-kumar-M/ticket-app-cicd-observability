# Contract: AI Triage and Streaming Chat API

**Feature**: `002-ai-triage-streaming` | **Date**: 2026-12-08

All endpoints are JSON unless noted, require `Authorization: Bearer <JWT>`, and validate the
token against the database using the existing `CurrentUser` dependency. Errors use RFC 9457
`application/problem+json` through the existing handlers.

---

## `POST /ai/triage`

Returns an AI triage suggestion for a draft ticket. Always returns a usable body: provider
failure is represented as a `manual triage` suggestion, not an HTTP error.

### Request

```http
POST /ai/triage
Authorization: Bearer <token>
Content-Type: application/json
```

```json
{
  "title": "Cannot access payroll portal",
  "description": "I changed phones and now my MFA code is not accepted. Call me at +1 (555) 010-2030 or email ada@example.com."
}
```

| Field | Type | Rules |
| --- | --- | --- |
| `title` | string | 3–120 characters |
| `description` | string | 1–2000 characters |

PII in either field is masked (`[EMAIL]`, `[PHONE]`) before the provider call. The response
never echoes the masked request.

### Success response — `200 OK`

```json
{
  "category": "access",
  "priority": "high",
  "suggested_reply": "Thanks for reaching out. We have reset your MFA enrollment and will confirm once access is restored.",
  "source": "ai"
}
```

| Field | Type | Values |
| --- | --- | --- |
| `category` | string | `it \| access \| billing \| hr \| facilities \| general` |
| `priority` | string | `low \| medium \| high \| critical` |
| `suggested_reply` | string | non-empty |
| `source` | string | `ai \| manual triage` |

### Fallback response — `200 OK`

Returned after a timeout, malformed/invalid provider output that fails the single retry, a
transient provider error, or missing provider configuration.

```json
{
  "category": "general",
  "priority": "medium",
  "suggested_reply": "Thanks for contacting support. A team member will review your request and follow up with you shortly.",
  "source": "manual triage"
}
```

### Errors

| Status | When | Body |
| --- | --- | --- |
| `401` | Missing/invalid/expired token | Problem Details, `WWW-Authenticate: Bearer` |
| `422` | Invalid title/description | Problem Details with `errors[]` |

### Timing / retry contract

- One overall deadline of `AI_TIMEOUT_SECONDS`, default **12 seconds**.
- At most **2 attempts** (initial + one retry).
- Retry triggers: malformed JSON, schema/enum/reply validation failure, provider timeout,
  connection failure, rate limit, provider 5xx.
- No retry on missing configuration or non-transient auth errors; fall back immediately.
- The server never returns `5xx` for provider failures.

---

## `POST /ai/chat`

Streams an assistant answer token by token. Request content is PII-masked before egress. The
response is a single long-lived body; headers are sent before provider output begins, so failures
are reported as text inside the stream.

### Request

```http
POST /ai/chat
Authorization: Bearer <token>
Content-Type: application/json
Accept: text/plain
```

```json
{
  "messages": [
    { "role": "user", "content": "How do I dispute an invoice? My email is ada@example.com." }
  ]
}
```

| Field | Type | Rules |
| --- | --- | --- |
| `messages` | array | 1–20 items |
| `messages[].role` | string | `user \| assistant` (client-supplied `system` is rejected) |
| `messages[].content` | string | 1–4000 characters |

The backend prepends a versioned support-assistant system prompt and forwards prior turns as
conversation context. The system prompt is server-owned, so client-supplied `system` turns are
rejected with `422`. It does not persist the conversation.

### Success response — `200 OK`

```http
Content-Type: text/plain; charset=utf-8
Cache-Control: no-cache
X-Accel-Buffering: no
```

```text
You can dispute an invoice from Billing → Invoices → Dispute.
```
Chunks arrive incrementally (possibly splitting words); the body ends when the provider stream
ends. No JSON envelope wraps the text.

### Fallback response — `200 OK`

If provider access is missing or the provider fails before yielding tokens:

```text
I’m sorry, but the support assistant is temporarily unavailable. Please try again shortly or create a ticket so a team member can help.
```

If the provider fails after some tokens have already streamed, the answer is followed by a short
interruption notice, e.g.:

```text
…partial answer...

[The assistant was interrupted. Please try again or create a ticket.]
```

### Errors

| Status | When | Body |
| --- | --- | --- |
| `401` | Missing/invalid/expired token | Problem Details, `WWW-Authenticate: Bearer` |
| `422` | Empty message list, bad role, or content out of bounds | Problem Details with `errors[]` |

---

## Shared privacy contract

- Masking runs in the backend before constructing provider messages, for both endpoints and for
  every chat turn (user and assistant content).
- Outbound content must never contain the original email/phone values.
- Raw content and the API key are never logged.
- The provider base URL is a fixed code constant; it is not accepted from clients or arbitrary
  environment overrides.
