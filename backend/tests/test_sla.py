"""Unit tests for the pure weekday-only SLA calculation module."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.sla import (
    BUSINESS_HOURS_BY_PRIORITY,
    calculate_sla_due_at,
    classify_sla,
    is_overdue,
)

# 2026-12-07 is a Monday; 2026-12-05/06 are the preceding weekend.
MONDAY = datetime(2026, 12, 7, 0, 0, tzinfo=UTC)
FRIDAY = datetime(2026, 12, 11, 0, 0, tzinfo=UTC)
SATURDAY = datetime(2026, 12, 5, 0, 0, tzinfo=UTC)
SUNDAY = datetime(2026, 12, 6, 0, 0, tzinfo=UTC)


def test_business_hours_mapping_is_the_specified_priority_matrix() -> None:
    assert BUSINESS_HOURS_BY_PRIORITY == {
        "critical": 4,
        "high": 8,
        "medium": 24,
        "low": 72,
    }


@pytest.mark.parametrize(
    ("priority", "expected"),
    [
        ("critical", datetime(2026, 12, 7, 13, 0, tzinfo=UTC)),
        ("high", datetime(2026, 12, 7, 17, 0, tzinfo=UTC)),
        ("medium", datetime(2026, 12, 8, 9, 0, tzinfo=UTC)),
        ("low", datetime(2026, 12, 10, 9, 0, tzinfo=UTC)),
    ],
)
def test_priority_mapping_adds_business_hours(
    priority: str,
    expected: datetime,
) -> None:
    created_at = datetime(2026, 12, 7, 9, 0, tzinfo=UTC)

    assert calculate_sla_due_at(created_at, priority) == expected


def test_friday_evening_rolls_over_the_weekend_to_monday() -> None:
    friday_evening = datetime(2026, 12, 11, 22, 0, tzinfo=UTC)

    due_at = calculate_sla_due_at(friday_evening, "high")

    assert due_at == datetime(2026, 12, 14, 6, 0, tzinfo=UTC)


@pytest.mark.parametrize("weekend_start", [SATURDAY, SUNDAY])
def test_weekend_start_begins_counting_on_monday(
    weekend_start: datetime,
) -> None:
    saturday_afternoon = weekend_start.replace(hour=15, minute=30)

    # The clock starts at Monday 00:00 UTC, so 24 business hours becomes Tuesday.
    assert calculate_sla_due_at(saturday_afternoon, "medium") == datetime(
        2026, 12, 8, 0, 0, tzinfo=UTC
    )
    assert calculate_sla_due_at(saturday_afternoon, "critical") == datetime(
        2026, 12, 7, 4, 0, tzinfo=UTC
    )


def test_low_priority_skips_a_weekend_and_never_returns_weekend_time() -> None:
    thursday_morning = datetime(2026, 12, 10, 9, 0, tzinfo=UTC)

    due_at = calculate_sla_due_at(thursday_morning, "low")

    # 72 business hours from Thursday 09:00 is Tuesday 09:00 (weekend skipped).
    assert due_at == datetime(2026, 12, 15, 9, 0, tzinfo=UTC)
    assert due_at.weekday() < 5


def test_naive_created_at_is_treated_as_utc() -> None:
    naive = datetime(2026, 12, 7, 9, 0)

    due_at = calculate_sla_due_at(naive, "critical")

    assert due_at == datetime(2026, 12, 7, 13, 0, tzinfo=UTC)
    assert due_at.tzinfo is UTC


def test_unknown_priority_raises_value_error() -> None:
    with pytest.raises(ValueError, match="Unknown ticket priority"):
        calculate_sla_due_at(MONDAY, "urgent")


def test_due_date_is_never_before_creation_time() -> None:
    created_at = FRIDAY.replace(hour=22, minute=15)

    for priority in BUSINESS_HOURS_BY_PRIORITY:
        assert calculate_sla_due_at(created_at, priority) >= created_at


def test_overdue_uses_a_strict_greater_than_boundary() -> None:
    due_at = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)

    assert (
        is_overdue(status="open", sla_due_at=due_at, now=due_at) is False
    )
    assert (
        is_overdue(
            status="open",
            sla_due_at=due_at,
            now=due_at + timedelta(microseconds=1),
        )
        is True
    )


@pytest.mark.parametrize("status", ["resolved", "closed"])
def test_resolved_and_closed_tickets_are_never_overdue(status: str) -> None:
    due_at = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)
    now = due_at + timedelta(days=3)

    assert is_overdue(status=status, sla_due_at=due_at, now=now) is False
    assert classify_sla(status=status, sla_due_at=due_at, now=now) == "on_track"


@pytest.mark.parametrize(
    ("remaining", "expected"),
    [
        (timedelta(hours=4), "due_soon"),
        (timedelta(hours=1), "due_soon"),
        (timedelta(seconds=1), "due_soon"),
        (timedelta(hours=4, seconds=1), "on_track"),
        (timedelta(hours=48), "on_track"),
        (timedelta(0), "on_track"),
        (-timedelta(seconds=1), "overdue"),
        (-timedelta(hours=1), "overdue"),
    ],
)
def test_due_soon_window_and_overdue_partition(
    remaining: timedelta,
    expected: str,
) -> None:
    now = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)
    due_at = now + remaining

    assert classify_sla(status="open", sla_due_at=due_at, now=now) == expected


def test_due_soon_requires_an_active_status() -> None:
    now = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)
    due_at = now + timedelta(hours=2)

    for status in ("open", "in_progress"):
        assert classify_sla(status=status, sla_due_at=due_at, now=now) == "due_soon"
    for status in ("resolved", "closed"):
        assert classify_sla(status=status, sla_due_at=due_at, now=now) == "on_track"


def test_classification_and_overdue_flag_stay_consistent() -> None:
    now = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)
    due_at = now - timedelta(minutes=1)

    state = classify_sla(status="in_progress", sla_due_at=due_at, now=now)

    assert state == "overdue"
    assert is_overdue(status="in_progress", sla_due_at=due_at, now=now) is True

def test_ci_blocks_merge():
    assert False

