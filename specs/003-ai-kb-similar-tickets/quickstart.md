# Quickstart & Validation: Suggest Similar Resolved Tickets

**Feature**: `003-ai-kb-similar-tickets` | **Date**: 2026-12-09

This guide proves the feature end-to-end after implementation. It assumes Windows PowerShell, the repository at `D:\Day17\ticket-app-kb-search`, and commands run from the stated directory.

## 1. Prerequisites

- Python 3.14+ and `uv`; Node 20+ and npm.
- A Gemini API key with access to `gemini-embedding-001`.
- Existing backend setup completed (`.env` with a strong `SECRET_KEY`, migrations applied).

Configure `backend/.env`:

```dotenv
SECRET_KEY=<your-existing-secret>
GEMINI_API_KEY=<your-gemini-api-key>

# Optional overrides (defaults shown)
GEMINI_EMBEDDING_MODEL=gemini-embedding-001
GEMINI_EMBEDDING_DIMENSIONS=768
CHROMA_PATH=chroma_data
KB_COLLECTION_NAME=resolved_tickets
KB_TOP_K=3
KB_AUTOINDEX=true
```

`backend/chroma_data/` is a runtime directory and must be git-ignored. No new SQL migration is required; still run the existing migrations so the ticket tables are current.

## 2. Install and prepare

```powershell
cd backend
uv sync
uv run python -m alembic upgrade head
uv run python -m app.seed
```

Expected: the seeder reports user/ticket/comment creation counts and, when a key is configured, a best-effort knowledge-base sync summary. Re-running it creates nothing new (idempotent) and now yields at least 18 additional eligible resolved/closed tickets: three each for Authentication/SSO, Network/VPN, Hardware, Billing, Email, and Software Access. Every seeded eligible ticket has an agent-authored resolution comment.

## 3. Start the services

Terminal A:

```powershell
cd backend
uv run python -m uvicorn app.main:app --reload
```

Terminal B:

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`. Startup warms the embedding client and, when the Chroma collection is empty, indexes eligible tickets automatically (gated by `GEMINI_API_KEY` and `KB_AUTOINDEX`). A missing key or offline provider must not prevent the API from starting.

## 4. Verify the API directly

Log in as a seeded agent (agents can reindex and can open every ticket):

```powershell
$login = Invoke-RestMethod -Method Post `
  -Uri http://127.0.0.1:8000/auth/token `
  -Body @{ username = "grace@example.com"; password = "agent-grace-2026" }
$headers = @{ Authorization = "Bearer $($login.access_token)" }
```

Rebuild the index (agent only):

```powershell
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/kb/reindex -Headers $headers |
  ConvertTo-Json
```

Expected: `indexed + skipped == total`, `total` equals the number of resolved/closed tickets (at least 21 including the pre-existing ones), and a second run shows `indexed = 0` with the same `total` (idempotent). An employee token must receive `403`.

Search:

```powershell
$body = @{
  query = "VPN disconnects every few minutes on hotel Wi-Fi"
} | ConvertTo-Json

Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/kb/similar `
  -Headers $headers -ContentType "application/json" -Body $body |
  ConvertTo-Json -Depth 5
```

Expected:

- At most three items, ordered by descending `similarity`.
- Each item has `ticket_id`, `title`, `category`, `status`, `resolution_snippet`, `similarity` (0.0–1.0), `navigable`.
- The Network/VPN seeded ticket appears at or near the top.
- No `open`/`in_progress` tickets, no reporter identity in snippets, and masked emails/phones.

Exclusion and validation checks:

```powershell
# Exclude the best match; it must disappear and up to three others remain.
$excluded = (Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/kb/similar `
  -Headers $headers -ContentType "application/json" -Body $body).items[0].ticket_id
$body2 = @{ query = "VPN disconnects every few minutes on hotel Wi-Fi"; exclude_ticket_id = $excluded } | ConvertTo-Json
(Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/kb/similar `
  -Headers $headers -ContentType "application/json" -Body $body2).items.ticket_id -notcontains $excluded

# Whitespace-only query -> 422 Problem Details.
try {
  Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/kb/similar `
    -Headers $headers -ContentType "application/json" -Body (@{ query = "   " } | ConvertTo-Json)
} catch { $_.Exception.Response.StatusCode.value__ }   # expect 422

# Unauthenticated -> 401.
try {
  Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/kb/similar `
    -ContentType "application/json" -Body $body
} catch { $_.Exception.Response.StatusCode.value__ }   # expect 401
```

## 5. Verify the UI

1. **Create form (P1)**: Click **New ticket**. Enter title `VPN keeps disconnecting every few minutes` and a matching description (at least 10 characters). After the debounce, a **Similar resolved tickets** panel shows up to three matches with a percentage badge, category/status, and resolution snippet. No submission is required, and the **Create ticket** button remains usable.
2. **Navigate from draft**: Click a navigable match. The modal closes and the matched ticket opens in the workspace.
3. **Ticket detail (P2)**: Open a resolved ticket. The same panel appears excluding the currently viewed ticket. Open another ticket and confirm the suggestions refresh and the new ticket is excluded.
4. **Permissions (FR-023)**: Log in as `ada@example.com` / `employee-ada-2026`. Matches belonging to other requesters are readable but marked non-navigable; the user's own matches remain clickable. As `grace` (agent), all matches are clickable.
5. **Empty/error states**: A nonsense draft should show an empty state (or low-score matches without crashing). With the backend stopped, submitting the ticket still works once the API returns; the panel shows a non-blocking error with retry.

## 6. Automated tests

```powershell
cd backend
uv run python -m pytest tests/test_kb.py -v
uv run python -m pytest -v
uv run python -m ruff check .
uv run python -m bandit -r app
uv run python -m pip_audit
```

Expected: `test_kb.py` covers eligibility, top-3 ordering, field shape, score bounds, exclusion, unknown exclusion, empty collection, query validation, 401, employee 403 on reindex, agent reindex counts, idempotency, removal on status change/delete, re-embed after resolution comments, PII masking, 503 degradation, and 18 seeded eligible tickets (three per topic). The pre-existing `test_api.py` seed test must be updated for the 18 new tickets/comments (first run: 4 users, 26 tickets, 24 comments). The full suite passes without network access; tests use a `tmp_path` SQLite DB and `tmp_path` Chroma directory with fake deterministic embeddings.

Frontend gates:

```powershell
cd frontend
npm run lint
npm run build
npm run test:e2e
```

Expected: Playwright E2E tests pass on the Microsoft Edge channel (Windows) as configured in `frontend/playwright.config.ts`.

## 7. Relevance and latency evaluation

With `GEMINI_API_KEY` configured and the index built:

```powershell
cd backend
uv run python -m eval.kb_eval
```

Expected output file: `backend/eval/kb_eval_report.md`, containing:

- Environment: model, dimensions, collection size, timestamp.
- 10 queries from `backend/eval/kb_queries.json`, each with top-3 titles, best similarity, and an `Relevant` verdict (`expected_title` present in top 3), plus snippets for human confirmation.
- Relevance total: must be **≥ 7 / 10**.
- 30 warm requests (round-robin over the fixed queries) with p50 and p95; p95 must be **< 1.5 s**.
- Overall PASS/FAIL and non-zero exit code on failure.

The benchmark excludes cold start: the script warms the client and collection with at least three requests before measuring.

## 8. Acceptance mapping

| Spec area | Validation |
|-----------|------------|
| US1 draft suggestions | Steps 5.1–5.2, 5.5 |
| US2 detail reference + exclusion | Steps 5.3–5.4 |
| US3 freshness + agent rebuild | Steps 2, 4 (reindex/idempotency), 6 (transition tests) |
| FR-001–FR-006 eligibility/content/masking/persistence | Step 4, `test_kb.py`, inspect Chroma metadata |
| FR-007–FR-015 search behavior/auth/failure isolation | Step 4, Step 6, restart check in Step 9 |
| FR-019–FR-020 seed coverage | Step 2 + `test_kb.py` seed assertions |
| FR-021–FR-025 UI | Step 5 |
| FR-026–FR-028 tests/eval/latency | Steps 6–7 |
| SC-001–SC-011 | Step 7 report + Step 6 suite + Step 5 manual checks |

## 9. Restart persistence check

Stop and restart the backend, then repeat the search from Step 4 without reindexing. Results must still return and startup must not re-embed unchanged tickets (collection count unchanged; logs show no full rebuild).

## 10. Troubleshooting

| Symptom | Likely cause | Resolution |
|---------|--------------|------------|
| Search returns 503 | Missing/invalid `GEMINI_API_KEY`, provider outage, or rate limit | Set the key in `backend/.env`, restart, retry |
| Search returns `items: []` | Collection empty or no eligible tickets seeded | Run `python -m app.seed`, then `POST /kb/reindex` |
| Reindex returns 403 | Caller is an employee | Use an agent account (`grace` / `alan`) |
| Tests hit the network or real Chroma path | Auto-index not disabled | Ensure `backend/tests/conftest.py` sets `KB_AUTOINDEX=false` |
| p95 above 1.5 s | Cold client, provider throttling, or machine contention | Re-run after warm-up on an idle machine; confirm singleton client reuse |
| Index looks stale after manual DB edits | Write hooks only run through the API | Call `POST /kb/reindex` as an agent |
| Need a clean index | Corrupt or schema-changed collection | Stop backend, delete `backend/chroma_data/`, restart (auto-indexes when empty) or reindex |
