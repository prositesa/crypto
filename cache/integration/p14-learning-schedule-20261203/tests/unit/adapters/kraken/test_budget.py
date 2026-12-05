"""Injected-clock public REST admission; DOC/policy cases do not make network calls."""

from dataclasses import dataclass
from datetime import datetime
from typing import Any

import pytest

from trader.adapters.kraken.budget import BudgetRefusal, RefusalReason, RequestBudget
from trader.adapters.kraken.outcomes import (
    RULE_API_LIMIT,
    RULE_CLOUDFLARE_1015,
    classify_kraken_read,
)
from trader_domain.clock import NS_PER_S, ManualClock
from trader_domain.outcomes import ClassifiedOutcome, OutcomeClass


def test_two_admissions_may_burst_but_third_waits_for_the_exact_second() -> None:
    clock = ManualClock(start_utc_ns=0)
    budget = RequestBudget(clock)
    budget.admit()
    budget.admit()
    with pytest.raises(BudgetRefusal) as caught:
        budget.admit()
    assert caught.value.reason is RefusalReason.POOL_FULL
    assert caught.value.retry_after_ns == NS_PER_S
    clock.advance_ns(NS_PER_S - 1)
    with pytest.raises(BudgetRefusal) as caught:
        budget.admit()
    assert caught.value.retry_after_ns == 1
    clock.advance_ns(1)
    budget.admit()
    budget.admit()
    assert budget.snapshot().used_in_window == 2


def test_pool_is_rolling_not_a_wall_second_counter() -> None:
    clock = ManualClock(start_utc_ns=0)
    budget = RequestBudget(clock)
    budget.admit()
    clock.advance_ns(NS_PER_S // 2)
    budget.admit()
    clock.advance_ns(NS_PER_S // 2)
    budget.admit()
    with pytest.raises(BudgetRefusal) as caught:
        budget.admit()
    assert caught.value.reason is RefusalReason.POOL_FULL
    assert caught.value.retry_after_ns == NS_PER_S // 2
    clock.advance_ns(NS_PER_S // 2)
    budget.admit()


def test_downward_policy_limit_one_is_a_shared_pool() -> None:
    clock = ManualClock(start_utc_ns=0)
    budget = RequestBudget(clock, public_rps=1)
    budget.admit()
    with pytest.raises(BudgetRefusal) as caught:
        budget.admit()
    assert caught.value.reason is RefusalReason.POOL_FULL
    assert budget.snapshot().public_rps == 1


@pytest.mark.parametrize("value", [True, False, 0, -1, 3, 2.0, "2", None])
def test_constructor_refuses_values_outside_planned_integer_one_to_two(value: Any) -> None:
    with pytest.raises(ValueError, match="integer from 1 to 2"):
        RequestBudget(ManualClock(start_utc_ns=0), public_rps=value)


def test_http_429_stops_the_shared_public_pool_for_600_seconds() -> None:
    """K6-5: discarding the native 429 outcome must make this real assertion fail."""
    clock = ManualClock(start_utc_ns=0)
    budget = RequestBudget(clock)
    budget.record_outcome(classify_kraken_read(http_status=429, body="Too Many Requests"))
    with pytest.raises(BudgetRefusal) as caught:
        budget.admit()
    assert caught.value.reason is RefusalReason.VENUE_DOWN
    assert caught.value.retry_after_ns == 600 * NS_PER_S
    assert budget.snapshot().venue_down
    clock.advance_ns(600 * NS_PER_S - 1)
    with pytest.raises(BudgetRefusal) as caught:
        budget.admit()
    assert caught.value.retry_after_ns == 1
    clock.advance_ns(1)
    budget.admit()
    assert not budget.snapshot().venue_down


@pytest.mark.parametrize(
    ("status", "body"),
    [(403, None), (200, "Cloudflare Error 1015: You are being rate limited")],
)
def test_other_documented_stops_cover_every_consumer_of_the_same_pool(
    status: int, body: object
) -> None:
    clock = ManualClock(start_utc_ns=0)
    shared = RequestBudget(clock)
    caller_a, caller_b = shared, shared
    separate_pool = RequestBudget(clock)
    caller_a.record_outcome(classify_kraken_read(http_status=status, body=body))
    for caller in (caller_a, caller_b):
        with pytest.raises(BudgetRefusal) as caught:
            caller.admit()
        assert caught.value.reason is RefusalReason.VENUE_DOWN
        assert caught.value.retry_after_ns == 600 * NS_PER_S
    separate_pool.admit()
    clock.advance_ns(600 * NS_PER_S)
    caller_b.admit()


def test_history_seconds_extend_600_and_later_shorter_stop_never_shortens_it() -> None:
    clock = ManualClock(start_utc_ns=0)
    budget = RequestBudget(clock)
    budget.record_outcome(
        classify_kraken_read(http_status=429, body="Too Many Requests", rate_limit_reset="1200")
    )
    assert budget.snapshot().venue_down_until_mono_ns == 1200 * NS_PER_S
    clock.advance_ns(100 * NS_PER_S)
    budget.record_outcome(classify_kraken_read(http_status=429, rate_limit_reset="1"))
    assert budget.snapshot().venue_down_until_mono_ns == 1200 * NS_PER_S
    with pytest.raises(BudgetRefusal) as caught:
        budget.admit()
    assert caught.value.retry_after_ns == 1100 * NS_PER_S
    clock.advance_ns(1100 * NS_PER_S)
    budget.admit()


@pytest.mark.parametrize("reset", [None, "0", "17", "-1", "1.5", "bad", "\uff11\uff12"])
def test_missing_short_or_malformed_reset_cannot_shorten_the_600_second_stop(
    reset: str | None,
) -> None:
    clock = ManualClock(start_utc_ns=0)
    budget = RequestBudget(clock)
    budget.record_outcome(classify_kraken_read(http_status=429, rate_limit_reset=reset))
    assert budget.snapshot().venue_down_until_mono_ns == 600 * NS_PER_S


def test_http_200_api_limit_without_reset_keeps_only_the_ordinary_shared_pool() -> None:
    clock = ManualClock(start_utc_ns=0)
    budget = RequestBudget(clock)
    budget.record_outcome(
        classify_kraken_read(http_status=200, body={"result": "error", "error": "apiLimitExceeded"})
    )
    snapshot = budget.snapshot()
    assert not snapshot.venue_down
    assert snapshot.retry_until_mono_ns is None
    budget.admit()
    budget.admit()
    with pytest.raises(BudgetRefusal) as caught:
        budget.admit()
    assert caught.value.reason is RefusalReason.POOL_FULL


def test_http_200_api_limit_honors_explicit_seconds_without_inventing_600() -> None:
    clock = ManualClock(start_utc_ns=0)
    budget = RequestBudget(clock)
    budget.record_outcome(
        classify_kraken_read(
            http_status=200,
            body={"result": "error", "error": "apiLimitExceeded"},
            rate_limit_reset="17",
        )
    )
    assert not budget.snapshot().venue_down
    assert budget.snapshot().retry_until_mono_ns == 17 * NS_PER_S
    clock.advance_ns(NS_PER_S)
    budget.record_outcome(
        ClassifiedOutcome(OutcomeClass.RATE_LIMITED, RULE_API_LIMIT, 200, None, 1)
    )
    with pytest.raises(BudgetRefusal) as caught:
        budget.admit()
    assert caught.value.reason is RefusalReason.RETRY_AFTER
    assert caught.value.retry_after_ns == 16 * NS_PER_S
    clock.advance_ns(16 * NS_PER_S)
    budget.admit()


@pytest.mark.parametrize(
    "outcome",
    [
        ClassifiedOutcome(OutcomeClass.INDETERMINATE, "contains:1015", 200),
        ClassifiedOutcome(OutcomeClass.RATE_LIMITED, "unknown-rate-outcome", 200),
        ClassifiedOutcome(OutcomeClass.REJECTED, RULE_CLOUDFLARE_1015, 200),
        ClassifiedOutcome(OutcomeClass.ACCEPTED, "kraken:v3_success", 200),
    ],
)
def test_unrelated_outcome_does_not_create_a_600_second_stop(outcome: ClassifiedOutcome) -> None:
    budget = RequestBudget(ManualClock(start_utc_ns=0))
    budget.record_outcome(outcome)
    assert not budget.snapshot().venue_down
    budget.admit()


def test_utc_jumps_do_not_clear_a_monotonic_public_stop() -> None:
    clock = ManualClock(start_utc_ns=0)
    budget = RequestBudget(clock)
    budget.record_outcome(classify_kraken_read(http_status=429))
    clock.step_utc_ns(10000 * NS_PER_S)
    clock.step_utc_ns(-20000 * NS_PER_S)
    assert budget.snapshot().venue_down_until_mono_ns == 600 * NS_PER_S
    with pytest.raises(BudgetRefusal) as caught:
        budget.admit()
    assert caught.value.retry_after_ns == 600 * NS_PER_S


@dataclass
class MonotonicOnlyClock:
    mono: int = 0

    def monotonic_ns(self) -> int:
        return self.mono

    def now_utc_ns(self) -> int:
        raise AssertionError("the request pool must never consult UTC")

    def now_utc(self) -> datetime:
        raise AssertionError("the request pool must never consult UTC")


def test_only_injected_monotonic_time_is_read_and_backwards_time_is_refused() -> None:
    clock = MonotonicOnlyClock(mono=-NS_PER_S)
    budget = RequestBudget(clock)
    budget.admit()
    clock.mono -= 1
    with pytest.raises(ValueError, match="nondecreasing integer nanoseconds"):
        budget.snapshot()
    clock.mono += NS_PER_S + 1
    budget.admit()
    assert budget.snapshot().used_in_window == 1


@pytest.mark.parametrize("value", [True, 1.0, None])
def test_malformed_clock_reading_is_refused_before_an_admission(value: Any) -> None:
    clock = MonotonicOnlyClock(mono=value)
    budget = RequestBudget(clock)
    with pytest.raises(ValueError, match="nondecreasing integer nanoseconds"):
        budget.admit()


@pytest.mark.parametrize("outcome", [None, {}, "429"])
def test_budget_requires_the_native_classified_outcome(outcome: Any) -> None:
    with pytest.raises(TypeError, match="native ClassifiedOutcome"):
        RequestBudget(ManualClock(start_utc_ns=0)).record_outcome(outcome)
