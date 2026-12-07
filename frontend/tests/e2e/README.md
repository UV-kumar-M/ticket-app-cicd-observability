# Playwright E2E (SLA Tracking)

These tests run against the local backend and frontend using the **Microsoft Edge** channel on Windows.

## Prerequisites

1. Backend dependencies installed and `.env` configured with `SECRET_KEY`.
2. Frontend dependencies installed (`npm install`).
3. Microsoft Edge installed (Playwright uses `channel: 'msedge'`).
4. A fresh/seeded local database:

```powershell
cd ..\backend
uv run alembic upgrade head
uv run python -m app.seed
```

## Seeded credentials

- Employee: `ada@example.com` / `employee-ada-2026`
- Agent: `grace@example.com` / `agent-grace-2026`

## Run

From `frontend/`:

```powershell
npx playwright install msedge
npx playwright test --project=msedge
```

The Playwright config starts the backend (`uvicorn` on `127.0.0.1:8000`) and frontend (Vite on `127.0.0.1:5173`) automatically unless they are already running.
