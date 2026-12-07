"""Pure SLA calculation and classification helpers.

This module intentionally has no database or web-framework imports so the
business-hour arithmetic and overdue/due-soon rules can be unit tested in
isolation and reused by the API layer.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Literal

# Priority-to-business-hours mapping mandated by the feature specification.
BUSINESS_HOURS_BY_PRIORITY: dict[str, int] = {
    "critical": 4,
    "high": 8,
    "medium": 24,
    "low": 72,
}

# A ticket is "due soon" when it is due within this window (and not overdue).
DUE_SOON_WINDOW = timedelta(hours=4)

# Statuses that are never overdue or due soon.
INACTIVE_STATUSES = frozenset({"resolved", "closed"})

SlaState = Literal["overdue", "due_soon", "on_track"]


def _as_utc(moment: datetime) -> datetime:
    """Return ``moment`` as a timezone-aware UTC datetime."""
    if moment.tzinfo is None:
        return moment.replace(tzinfo=UTC)
    return moment.astimezone(UTC)


def _roll_to_next_weekday(moment: datetime) -> datetime:
    """Advance a weekend timestamp to the following Monday at 00:00 UTC."""
    while moment.weekday() >= 5:  # Saturday = 5, Sunday = 6
        moment = (moment + timedelta(days=1)).replace(
            hour=0,
            minute=0,
            second=0,
            microsecond=0,
        )
    return moment


def calculate_sla_due_at(created_at: datetime, priority: str) -> datetime:
    """Return the stored SLA due date for a ticket.

    Business hours are elapsed clock hours counted only Monday-Friday (UTC).
    Saturday and Sunday are skipped entirely; a weekend start is rolled
    forward to the following Monday at 00:00 UTC before counting begins.
    """
    try:
        business_hours = BUSINESS_HOURS_BY_PRIORITY[priority]
    except KeyError as exc:
        raise ValueError(f"Unknown ticket priority: {priority!r}") from exc

    current = _roll_to_next_weekday(_as_utc(created_at))
    remaining = timedelta(hours=business_hours)

    while remaining > timedelta(0):
        # Hours still available before the upcoming Saturday 00:00 UTC.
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
        current = weekend_start + timedelta(days=2)  # next Monday 00:00 UTC

    return current


def is_overdue(*, status: str, sla_due_at: datetime, now: datetime) -> bool:
    """Return whether an active ticket is strictly past its SLA due date."""
    if status in INACTIVE_STATUSES:
        return False
    return _as_utc(now) > _as_utc(sla_due_at)


def classify_sla(
    *,
    status: str,
    sla_due_at: datetime,
    now: datetime,
) -> SlaState:
    """Classify a ticket as ``overdue``, ``due_soon``, or ``on_track``.

    ``due_soon`` applies only to active tickets whose remaining time is
    strictly positive and at most four hours. Resolved/closed tickets are
    always ``on_track`` so summary counts partition cleanly.
    """
    if is_overdue(status=status, sla_due_at=sla_due_at, now=now):
        return "overdue"

    if status not in INACTIVE_STATUSES:
        remaining = _as_utc(sla_due_at) - _as_utc(now)
        if timedelta(0) < remaining <= DUE_SOON_WINDOW:
            return "due_soon"

    return "on_track"
