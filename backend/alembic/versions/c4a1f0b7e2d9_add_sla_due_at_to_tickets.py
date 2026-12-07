"""add sla due at to tickets

Revision ID: c4a1f0b7e2d9
Revises: 9df23985367c
Create Date: 2026-12-07 00:00:00.000000

"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c4a1f0b7e2d9"
down_revision: str | Sequence[str] | None = "9df23985367c"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Self-contained copy of the weekday-only business-hour rule. Migrations must
# not depend on application modules that may drift from historical behavior.
_BUSINESS_HOURS_BY_PRIORITY = {
    "critical": 4,
    "high": 8,
    "medium": 24,
    "low": 72,
}


def _as_utc(moment: datetime) -> datetime:
    if moment.tzinfo is None:
        return moment.replace(tzinfo=UTC)
    return moment.astimezone(UTC)


def _business_hours_due_at(created_at: datetime, priority: str) -> datetime:
    """Mirror ``app.sla.calculate_sla_due_at`` for historical backfills."""
    business_hours = _BUSINESS_HOURS_BY_PRIORITY[priority]
    current = _as_utc(created_at)

    while current.weekday() >= 5:
        current = (current + timedelta(days=1)).replace(
            hour=0,
            minute=0,
            second=0,
            microsecond=0,
        )

    remaining = timedelta(hours=business_hours)
    while remaining > timedelta(0):
        days_until_saturday = (5 - current.weekday()) % 7
        weekend_start = (current + timedelta(days=days_until_saturday)).replace(
            hour=0,
            minute=0,
            second=0,
            microsecond=0,
        )
        available = weekend_start - current

        if remaining <= available:
            return current + remaining

        remaining -= available
        current = weekend_start + timedelta(days=2)

    return current


def _tickets_table() -> sa.TableClause:
    """Minimal typed table definition used for the backfill statements."""
    return sa.table(
        "tickets",
        sa.column("id", sa.Integer),
        sa.column("created_at", sa.DateTime(timezone=True)),
        sa.column("priority", sa.String(length=20)),
        sa.column("sla_due_at", sa.DateTime(timezone=True)),
    )


def upgrade() -> None:
    """Add ``tickets.sla_due_at``, backfill existing rows, then enforce NOT NULL."""
    with op.batch_alter_table("tickets", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("sla_due_at", sa.DateTime(timezone=True), nullable=True)
        )

    tickets = _tickets_table()
    connection = op.get_bind()
    rows = connection.execute(
        sa.select(tickets.c.id, tickets.c.created_at, tickets.c.priority)
    ).all()
    for ticket_id, created_at, priority in rows:
        due_at = _business_hours_due_at(created_at, priority)
        connection.execute(
            tickets.update()
            .where(tickets.c.id == ticket_id)
            .values(sla_due_at=due_at)
        )

    with op.batch_alter_table("tickets", schema=None) as batch_op:
        batch_op.alter_column(
            "sla_due_at",
            existing_type=sa.DateTime(timezone=True),
            existing_nullable=True,
            nullable=False,
        )


def downgrade() -> None:
    """Drop the SLA due-at column."""
    with op.batch_alter_table("tickets", schema=None) as batch_op:
        batch_op.drop_column("sla_due_at")
