# Day 18 Operations Runbook

## Prerequisites

- Docker Engine or Docker Desktop with Compose v2
- Git
- A root `.env` file copied from `.env.example`
- Optional Groq and Gemini API keys

## Required Environment Variables

Set these values in `.env`:

- `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`
- `SECRET_KEY`: use a long random value, never the example value in production
- `GROQ_API_KEY`: optional for Groq triage/chat
- `GEMINI_API_KEY`: optional for knowledge-base embeddings
- `KB_AUTOINDEX`: normally `false` for local development
- `OTEL_EXPORTER_OTLP_ENDPOINT`: leave empty locally or use `http://jaeger:4318/v1/traces` with Compose

Never commit `.env`.

## Start the Stack

```powershell
Copy-Item .env.example .env
docker compose up --build -d
docker compose ps
```

The services are:

- Web: http://localhost:3000
- API: http://localhost:8000
- Jaeger UI: http://localhost:16686

## Restart and Stop

```powershell
docker compose restart
docker compose up --build -d
docker compose down
```

Use `docker compose down -v` only when PostgreSQL and Chroma data should also be removed.

## Health and Metrics

- Liveness and database check: `http://localhost:8000/health`
- Daily UTC metrics summary: `http://localhost:8000/metrics/summary`

`/metrics/summary` is stored in memory in the `api` container. All counters,
latencies, and LLM cost metrics reset when the `api` container restarts.

Example:

```powershell
curl http://localhost:8000/health
curl http://localhost:8000/metrics/summary
```

The API returns HTTP 503 with `"Database unreachable"` when database connectivity fails.

## Logs

Follow API logs:

```powershell
docker compose logs -f api
```

The API emits JSON log records with timestamp, level, logger, message, trace ID, and span ID. Follow all services with `docker compose logs -f`.

## Traces

Open http://localhost:16686, select `ticket-api` as the service, and inspect HTTP, SQLAlchemy, and `llm.triage` or `llm.chat` spans.
