"""``exchange_now_from_estimator`` (Phase 3, task T8): the exchange clock the klines are cut with.

It reads the clock estimator that the rest of the program uses: host UTC plus the estimated offset
(``OffsetEstimate.offset_ns`` is exchange minus host), the uncertainty rounded UP to whole
milliseconds, and no reading at all when the estimator has no usable sample. The tests run on a
``ManualClock`` and the scripted exchange clock of ``trader_domain.clock`` (no network).
"""

import pytest

from trader.adapters.binance.market_client import ExchangeNow, exchange_now_from_estimator
from trader_domain.clock import (
    NS_PER_MS,
    NS_PER_S,
    ClockOffsetEstimator,
    ClockOffsetUnavailableError,
    FakeProbe,
    FakeTimeSource,
    ManualClock,
    OffsetSample,
)

START_NS = 1_791_619_231 * NS_PER_S
START_MONO_NS = 100 * NS_PER_S
OFFSET_NS = -120 * NS_PER_MS  # LIVE 2026-10-10: the exchange is 90 to 149 ms behind the PC
RTT_NS = 293 * NS_PER_MS


def measured(offset_ns: int = OFFSET_NS) -> tuple[ManualClock, ClockOffsetEstimator]:
    clock = ManualClock(START_NS, start_monotonic_ns=START_MONO_NS)
    probe = FakeProbe(uplink_ns=RTT_NS // 2, downlink_ns=RTT_NS - RTT_NS // 2)
    source = FakeTimeSource(clock, true_offset_ns=offset_ns, probes=(probe,))
    estimator = ClockOffsetEstimator(clock)
    assert estimator.measure_round(source).accepted > 0
    return clock, estimator


def test_an_estimator_that_was_never_measured_gives_no_reading() -> None:
    clock = ManualClock(START_NS, start_monotonic_ns=START_MONO_NS)
    read = exchange_now_from_estimator(clock, ClockOffsetEstimator(clock))
    with pytest.raises(ClockOffsetUnavailableError):
        read()


def test_the_reading_is_host_utc_plus_the_offset_and_the_uncertainty_rounded_up() -> None:
    clock, estimator = measured()
    read = exchange_now_from_estimator(clock, estimator)
    estimate = estimator.estimate()
    assert estimate.offset_ns is not None
    assert estimate.uncertainty_ns is not None
    reading = read()
    assert reading.now_ms == (clock.now_utc_ns() + estimate.offset_ns) // NS_PER_MS
    assert reading.uncertainty_ms * NS_PER_MS >= estimate.uncertainty_ns
    assert (reading.uncertainty_ms - 1) * NS_PER_MS < estimate.uncertainty_ns
    assert reading.uncertainty_ms >= 147  # about half the 293 ms round trip


def test_the_reading_follows_the_clock() -> None:
    clock, estimator = measured()
    read = exchange_now_from_estimator(clock, estimator)
    first = read()
    clock.advance_ns(2 * NS_PER_S)
    second = read()
    assert second.now_ms - first.now_ms == 2_000
    assert second.uncertainty_ms >= first.uncertainty_ms  # the drift bound only widens it


def test_an_invalidated_estimator_gives_no_reading() -> None:
    clock, estimator = measured()
    read = exchange_now_from_estimator(clock, estimator)
    assert isinstance(read(), ExchangeNow)
    estimator.invalidate()  # what the read pipeline does when the exchange refused the clock
    with pytest.raises(ClockOffsetUnavailableError):
        read()


def test_samples_that_are_too_old_give_no_reading() -> None:
    clock, estimator = measured()
    read = exchange_now_from_estimator(clock, estimator)
    clock.advance_ns(estimator.policy.max_sample_age_s * NS_PER_S + NS_PER_S)
    with pytest.raises(ClockOffsetUnavailableError):
        read()


def test_an_uncertainty_at_its_cap_gives_no_reading() -> None:
    clock = ManualClock(START_NS, start_monotonic_ns=START_MONO_NS)
    estimator = ClockOffsetEstimator(clock)
    cap_ns = estimator.policy.max_uncertainty_ms * NS_PER_MS
    estimator.record(
        OffsetSample(
            offset_ns=0,
            rtt_ns=2 * cap_ns,
            uncertainty_ns=cap_ns,
            anchor_utc_ns=clock.now_utc_ns(),
            anchor_mono_ns=clock.monotonic_ns(),
            server_time_ms=clock.now_utc_ns() // NS_PER_MS,
        )
    )
    with pytest.raises(ClockOffsetUnavailableError):
        exchange_now_from_estimator(clock, estimator)()


def test_a_large_offset_is_still_a_reading_because_the_correction_absorbs_it() -> None:
    """An alarm stops trading but not a read: the corrected time is what the klines need."""
    clock, estimator = measured(offset_ns=2 * NS_PER_S)
    reading = exchange_now_from_estimator(clock, estimator)()
    assert reading.now_ms == clock.now_utc_ns() // NS_PER_MS + 2_000


@pytest.mark.parametrize(
    ("uncertainty_ns", "expected_ms"),
    [(1, 1), (NS_PER_MS - 1, 1), (NS_PER_MS, 1), (NS_PER_MS + 1, 2), (147 * NS_PER_MS - 1, 147)],
)
def test_an_uncertainty_is_rounded_up_never_down(uncertainty_ns: int, expected_ms: int) -> None:
    """T8 review F4 (mutant C23): 1 ns of uncertainty is 1 ms, not 0 ms."""
    clock = ManualClock(START_NS, start_monotonic_ns=START_MONO_NS)
    estimator = ClockOffsetEstimator(clock)
    estimator.record(
        OffsetSample(
            offset_ns=0,
            rtt_ns=2 * uncertainty_ns,
            uncertainty_ns=uncertainty_ns,
            anchor_utc_ns=clock.now_utc_ns(),
            anchor_mono_ns=clock.monotonic_ns(),
            server_time_ms=clock.now_utc_ns() // NS_PER_MS,
        )
    )
    assert exchange_now_from_estimator(clock, estimator)().uncertainty_ms == expected_ms
