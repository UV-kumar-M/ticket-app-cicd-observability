# Data Model: SLA Tracking for Support Tickets

**Feature**: `specs/001-sla-tracking/spec.md`  
**Date**: 2026-12-07

## Entities

### Ticket (existing, extended)

| Field | Type | Required | Notes |
|-------|------|----------|-------|
| id | integer | yes | PK, existing |
| title | string(120) | yes | existing |
| description | string(2000) | yes | existing |
| status | enum(`open`,`in_progress`,`resolved`,`closed`) | yes | existing |
| priority | enum(`low`,`medium`,`high`,`critical`) | yes | existing; drives SLA hours |
| reporter_id | integer FK -> users.id | yes | existing; ownership scope |
| created_at | datetime (UTC, tz-aware) | yes | existing; SLA clock start |
| updated_at | datetime (UTC, tz-aware) | yes | existing |
| **sla_due_at** | **datetime (UTC, tz-aware)** | **yes** | **NEW. Calculated once at creation from `created_at` + `priority` using weekday-only business hours. Never recalculated on update.** |

**Derived (not stored):**
- `is_overdue: boolean` — `status not in {"resolved","closed"} AND now_utc > sla_due_at`.
- `sla_state: enum("overdue","due_soon","on_track")` — result of `classify_sla(status, sla_due_at, now_utc)`; drives the per-ticket badge and MUST equal the SLA Summary bucket for the same ticket and `now_utc`.

**Validation / invariants:**
- `sla_due_at` is non-null and timezone-aware UTC.
- `sla_due_at >= created_at` (equals only in degenerate zero-hour case, which does not occur with defined mapping).
- For a given `created_at` + `priority`, `sla_due_at` is deterministic.
- `sla_state` MUST use the same `classify_sla` rules as the SLA Summary; for any evaluation instant, a ticket's `sla_state` equals the summary bucket it would be counted in. Each API response derives its values from a single `now_utc`.

**State transitions affecting SLA display (status only; due date unchanged):**
- `open|in_progress -> resolved|closed`: ticket becomes not overdue regardless of due date.
- `resolved|closed -> open|in_progress` (if allowed by API): `sla_state` (and derived `is_overdue`) recomputed against the same `sla_due_at`.

### SLA Summary (derived, not stored)

| Field | Type | Notes |
|-------|------|-------|
| total | integer >= 0 | Count of tickets in caller scope |
| overdue | integer >= 0 | Active (not resolved/closed) and `now_utc > sla_due_at` |
| due_soon | integer >= 0 | Active, not overdue, and `0 < sla_due_at - now_utc <= 4 hours` |
| on_track | integer >= 0 | `total - overdue - due_soon` (includes resolved/closed; never overdue) |

**Invariant:** `total == overdue + due_soon + on_track`.

### User (existing, unchanged)

| Field | Type | Notes |
|-------|------|-------|
| id | integer | PK |
| role | enum(`employee`,`agent`) | Determines scope |
| ... | ... | name/email/password_hash/created_at unchanged |

## Relationships

- User (1) -> (many) Ticket via `tickets.reporter_id` (existing).
- SLA Summary is computed over Tickets filtered by caller role/ownership.

## Migration Plan

- **New Alembic revision**: `add_sla_due_at_to_tickets` (down_revision = `9df23985367c`).
- **Upgrade**:
  1. Add `sla_due_at` column to `tickets` as nullable `DateTime(timezone=True)` (SQLite batch-safe).
  2. Backfill every existing row: `sla_due_at = business_hours_due_at(created_at, priority)` using self-contained migration helper implementing the same rule.
  3. Alter column to non-nullable.
- **Downgrade**:
  1. Drop `sla_due_at` column.
- **No other schema changes.** No `create_all()`.

## SLA Calculation Rules (canonical)

| Priority | Business hours |
|----------|----------------|
| critical | 4 |
| high | 8 |
| medium | 24 |
| low | 72 |

- Business hours = elapsed clock hours counted only on weekdays (Mon–Fri, UTC). Sat/Sun excluded entirely.
- If `created_at` is on Sat/Sun, advance to next Monday 00:00:00 UTC before counting.
- If counting crosses a weekend, skip Sat/Sun (add 48h jump over weekend).
- Reference time for overdue comparison: current UTC time (`now_utc`).
- `due_soon` window: next 4 hours (`<= 4h` and not overdue and active).
