"""The one clock module (GLOSSARY.md 0.5, Step 1b code rules)."""

from datetime import UTC, datetime, timedelta, timezone

import pytest

from trader_domain.clock import (
    NS_PER_S,
    Clock,
    ManualClock,
    SystemClock,
    ns_from_utc_datetime,
    utc_datetime_from_ns,
)

# 2026-01-01T00:00:00Z. The host clock of any machine running these tests is later than this.
EPOCH_2026_NS = 1_767_225_600 * NS_PER_S
START_NS = EPOCH_2026_NS + 123_456_789


def test_conversion_round_trip_is_exact_at_microsecond_resolution() -> None:
    moment = datetime(2026, 10, 9, 12, 30, 45, 123456, tzinfo=UTC)
    assert utc_datetime_from_ns(ns_from_utc_datetime(moment)) == moment


def test_conversion_truncates_sub_microsecond_part() -> None:
    assert ns_from_utc_datetime(utc_datetime_from_ns(START_NS)) == START_NS // 1_000 * 1_000


def test_naive_datetime_is_refused() -> None:
    with pytest.raises(ValueError, match="naive"):
        ns_from_utc_datetime(datetime(2026, 10, 9, 12, 0, 0))  # noqa: DTZ001


def test_non_utc_offset_is_converted_to_the_same_instant() -> None:
    plus_three = timezone(timedelta(hours=3))
    local = datetime(2026, 10, 9, 15, 0, 0, tzinfo=plus_three)
    assert ns_from_utc_datetime(local) == ns_from_utc_datetime(
        datetime(2026, 10, 9, 12, tzinfo=UTC)
    )


def test_datetime_from_ns_is_aware_utc() -> None:
    assert utc_datetime_from_ns(START_NS).tzinfo is UTC


def test_manual_clock_only_moves_when_advanced() -> None:
    clock = ManualClock(START_NS, start_monotonic_ns=5)
    assert (clock.now_utc_ns(), clock.monotonic_ns()) == (START_NS, 5)
    assert clock.now_utc_ns() == START_NS
    clock.advance_ns(NS_PER_S)
    assert clock.now_utc_ns() == START_NS + NS_PER_S
    assert clock.monotonic_ns() == 5 + NS_PER_S
    assert clock.now_utc() == utc_datetime_from_ns(START_NS + NS_PER_S)


def test_manual_clock_refuses_to_go_backwards() -> None:
    clock = ManualClock(START_NS)
    with pytest.raises(ValueError, match="negative"):
        clock.advance_ns(-1)
    assert clock.now_utc_ns() == START_NS


def test_system_clock_is_utc_aware_and_consistent() -> None:
    clock: Clock = SystemClock()
    before = clock.now_utc_ns()
    moment = clock.now_utc()
    after = clock.now_utc_ns()
    assert moment.tzinfo is UTC
    assert before >= EPOCH_2026_NS
    # now_utc() is truncated to microseconds, so it may sit just below `before`.
    assert before // 1_000 * 1_000 <= ns_from_utc_datetime(moment) <= after


def test_system_clock_monotonic_never_decreases() -> None:
    clock = SystemClock()
    readings = [clock.monotonic_ns() for _ in range(1_000)]
    assert readings == sorted(readings)
