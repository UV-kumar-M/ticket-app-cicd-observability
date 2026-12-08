# Quickstart Validation: AI Triage and Streaming Support Assistant

**Feature**: `002-ai-triage-streaming` | **Date**: 2026-12-08

This guide proves the feature end to end. Contract details live in
[contracts/ai-api.md](./contracts/ai-api.md) and
[contracts/tickets.md](./contracts/tickets.md); field rules live in
[data-model.md](./data-model.md).

## Prerequisites

- Python 3.14+ with `uv`; Node.js/npm for the frontend.
- A Groq API key and a JSON-capable model name.
- Commands run from the repository root in PowerShell unless a step changes directory.

## 1. Configure secrets

```powershell
cd backend
Copy-Item .env.example .env -ErrorAction SilentlyContinue
```

Edit `backend/.env`:

```dotenv
SECRET_KEY=<existing 64-char hex secret>
GROQ_API_KEY=<your Groq key>
GROQ_MODEL=llama-3.3-70b-versatile
```

`SECRET_KEY` remains mandatory. `GROQ_API_KEY` is optional at runtime: without it, AI endpoints
return the `manual triage` / assistant-unavailable fallbacks instead of failing to start. Never
commit `.env`.

## 2. Install, migrate, seed, run

```powershell
cd backend
uv sync
uv run python -m alembic upgrade head
uv run python -m app.seed
uv run python -m uvicorn app.main:app --reload
```

Verify the migration applied:

```powershell
uv run python -c "import sqlite3; c=sqlite3.connect('tickets.db'); print([r[1] for r in c.execute('PRAGMA table_info(tickets)')])"
```

Expected: the list includes `category`, `suggested_reply`, `ai_category`, `ai_priority`,
`final_category`, `final_priority`, `overridden`, and `triage_source`.

## 3. Get a bearer token

Seeded credentials are documented in `backend/README.md`. With the seeded agent account:

```powershell
$token = (Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/auth/token `
  -Body @{ username = 'grace@example.com'; password = '<seed password>' }).access_token
$headers = @{ Authorization = "Bearer $token" }
```

## 4. Validate PII masking + triage

Send a draft containing an email and phone. The response must be schema-valid and must **not**
echo the raw values.

```powershell
$body = @{
  title = 'Locked out after phone change'
  description = 'MFA rejects my code. Email ada@example.com or call +1 (555) 010-2030.'
} | ConvertTo-Json

Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/ai/triage `
  -Headers $headers -ContentType 'application/json' -Body $body
```

Expected shape:

```json
{
  "category": "access",
  "priority": "high",
  "suggested_reply": "…",
  "source": "ai"
}
```

Provider outage check (temporarily rename `GROQ_API_KEY` or use an invalid value, restart):

```json
{
  "category": "general",
  "priority": "medium",
  "suggested_reply": "Thanks for contacting support. A team member will review your request and follow up with you shortly.",
  "source": "manual triage"
}
```

The endpoint must return `200`, not an error page.

## 5. Validate ticket creation + audit override

Accept the suggestion:

```powershell
$ticket = @{
  title = 'Locked out after phone change'
  description = 'MFA rejects my code.'
  category = 'access'
  priority = 'high'
  suggested_reply = 'We have reset your MFA enrollment.'
  ai_category = 'access'
  ai_priority = 'high'
  triage_source = 'ai'
} | ConvertTo-Json

Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/tickets `
  -Headers $headers -ContentType 'application/json' -Body $ticket
```

Override check: resend with `category = 'it'` while keeping `ai_category = 'access'`. Both
requests succeed; the response shows the final values. Inspect the audit row:

```powershell
uv run python -c "import sqlite3; c=sqlite3.connect('tickets.db'); print(c.execute('SELECT category, ai_category, final_category, overridden, triage_source FROM tickets ORDER BY id DESC LIMIT 1').fetchone())"
```

Expected for the override: `('it', 'access', 'it', 1, 'ai')` (SQLite stores booleans as 0/1).
A ticket created without AI fields must store `category='general'` and `NULL` audit values.

## 6. Validate streaming chat

```powershell
$chat = @{ messages = @(@{ role = 'user'; content = 'How do I dispute an invoice? Reach me at ada@example.com.' }) } | ConvertTo-Json -Depth 5
curl.exe -N -X POST http://127.0.0.1:8000/ai/chat -H "Authorization: Bearer $token" -H "Content-Type: application/json" -d $chat
```

Expected: `Content-Type: text/plain; charset=utf-8`, text arriving in multiple chunks, and a
clean end. With no provider access, the body is the readable assistant-unavailable fallback.
Unauthenticated calls must return `401` Problem Details with `WWW-Authenticate: Bearer`.

## 7. Validate the frontend

```powershell
cd ..\frontend
npm install
npm run dev
```

At `http://localhost:5173`:

1. Sign in, click **New Ticket**, enter a title and description, click **AI Suggest Triage**.
2. Confirm category, priority, and suggested reply are populated; edit each one.
3. Create the ticket and confirm the saved category/priority/reply match your edits.
4. Open the **Support assistant**, send a question, and confirm text appears incrementally and
   the send control re-enables at completion.
5. Turn off the backend or remove the Groq key and confirm both flows show readable fallbacks.

## 8. Run the automated tests

```powershell
cd ..\backend
uv run python -m pytest -v
uv run python -m ruff check .
uv run python -m bandit -r app
uv run python -m pip_audit
```

Expected: all legacy tests (88) plus the new AI tests pass; no lint/security findings. Tests
mock the provider and never call Groq.

## 9. Run the offline evaluation

```powershell
cd backend
uv run python -m eval.run_eval
```

Expected: a JSON report covering all 20 synthetic tickets with `structured_output_validity`,
`category_accuracy`, token totals, and latency aggregates. The process exits `0` only when
validity is at least 95% and category accuracy is at least 80%; it exits non-zero when the
provider is unreachable instead of reporting misleading scores.

Optional flags:

```powershell
uv run python -m eval.run_eval --input eval/synthetic_tickets.json --output eval/report.json
```

## 10. Frontend build gate

```powershell
cd ..\frontend
npm run lint
npm run build
```

Expected: ESLint clean and `tsc -b` + Vite build succeed.
