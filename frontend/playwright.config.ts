import { defineConfig, devices } from '@playwright/test'

const backendDatabaseUrl = 'sqlite:///./e2e_tickets.db'

export default defineConfig({
  testDir: './tests/e2e',
  fullyParallel: false,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  workers: 1,
  reporter: 'list',
  use: {
    baseURL: 'http://127.0.0.1:5173',
    trace: 'on-first-retry',
  },
  projects: [
    {
      name: 'msedge',
      use: { ...devices['Desktop Edge'], channel: 'msedge' },
    },
  ],
  webServer: [
    {
      command:
        "uv run python -c \"from pathlib import Path; [Path(p).unlink(missing_ok=True) for p in ('e2e_tickets.db','e2e_tickets.db-wal','e2e_tickets.db-shm')]\" && uv run python -m alembic upgrade head && uv run python -m app.seed && uv run python -m uvicorn app.main:app --host 127.0.0.1 --port 8000",
      cwd: '../backend',
      env: {
        ...process.env,
        DATABASE_URL: backendDatabaseUrl,
      },
      url: 'http://127.0.0.1:8000/health',
      reuseExistingServer: !process.env.CI,
      timeout: 120_000,
    },
    {
      command: 'npm run dev -- --host 127.0.0.1 --port 5173',
      cwd: '.',
      env: {
        ...process.env,
        VITE_API_BASE_URL: 'http://127.0.0.1:8000',
      },
      url: 'http://127.0.0.1:5173',
      reuseExistingServer: !process.env.CI,
      timeout: 120_000,
    },
  ],
})
