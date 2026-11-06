"""The lag monitors: event lag with its clock estimate, and the loop lag of a 100 ms ticker task."""

import asyncio
import contextlib
from typing import Any

import pytest

from tests.unit.marketdata.support import (
    EVENT_MS,
    MS,
    ManualWaiter,
    S,
    estimate,
    make_clock,
    make_policy,
    run_async,
)
from trader.marketdata.loopmon import LOOP_TICK_NS, LagMonitor, LoopLagMonitor
from trader_domain.market_quality import (
    DataState,
    InputKind,
    Reason,
    evaluate_latency,
    evaluate_loop_lag,
)

POLICY = make_policy()
WINDOW_NS = POLICY.lag_window_s * S


# --- the event lag -----------------------------------------------------------------------------


def test_lag_is_the_exchange_time_of_receipt_minus_the_event_time() -> None:
    monitor = LagMonitor(POLICY)
    monitor.set_estimate(estimate(offset_ms=100))  # the exchange clock is 100 ms ahead of the PC
    # received 250 ms after E on the PC clock = 350 ms after E on the exchange clock
    assert monitor.lag_ms((EVENT_MS + 250) * MS, EVENT_MS) == pytest.approx(350.0)
    monitor.set_estimate(estimate(offset_ms=-120))
    assert monitor.lag_ms((EVENT_MS + 250) * MS, EVENT_MS) == pytest.approx(130.0)


def is_usable(monitor: LagMonitor) -> bool:
    return monitor.usable


def test_a_monitor_without_an_estimate_cannot_say_and_counts_what_it_could_not_measure() -> None:
    monitor = LagMonitor(POLICY)
    assert not is_usable(monitor)
    assert monitor.uncertainty_ms is None
    assert monitor.lag_ms(EVENT_MS * MS, EVENT_MS) is None
    assert monitor.observe(1, EVENT_MS * MS, EVENT_MS) is None
    assert monitor.unmeasured == 1
    assert monitor.stats(1).n == 0


def test_an_unusable_estimate_clears_the_offset() -> None:
    monitor = LagMonitor(POLICY)
    monitor.set_estimate(estimate())
    assert is_usable(monitor)
    assert monitor.uncertainty_ms == pytest.approx(147.0)
    monitor.set_estimate(estimate(usable=False))
    assert not is_usable(monitor)
    assert monitor.uncertainty_ms is None
    assert monitor.lag_ms(EVENT_MS * MS, EVENT_MS) is None
    monitor.set_estimate(estimate())
    monitor.set_estimate(None)
    assert not is_usable(monitor)


def feed(monitor: LagMonitor, count: int, lag_ms: int, start_ns: int = 100 * S) -> int:
    """Observe ``count`` elements one per 100 ms, each ``lag_ms`` late; return the last reading."""
    reading = start_ns
    for number in range(count):
        reading = start_ns + number * 100 * MS
        monitor.observe(reading, (EVENT_MS + lag_ms) * MS, EVENT_MS)
    return reading


def test_observed_lags_give_the_percentiles_of_the_window() -> None:
    monitor = LagMonitor(POLICY)
    monitor.set_estimate(estimate())
    reading = feed(monitor, 100, 200)
    stats = monitor.stats(reading)
    assert stats.n == 100
    assert (stats.p50, stats.p95, stats.p99) == (200.0, 200.0, 200.0)
    assert stats.excess_p50 == 0.0


def test_samples_older_than_the_window_are_forgotten() -> None:
    monitor = LagMonitor(POLICY)
    monitor.set_estimate(estimate())
    reading = feed(monitor, 100, 200)
    assert monitor.stats(reading + WINDOW_NS + 11 * S).n == 0


def test_a_lag_far_below_the_limit_is_not_changed_by_the_clock_uncertainty() -> None:
    monitor = LagMonitor(POLICY)
    monitor.set_estimate(estimate(uncertainty_ms=147))
    reading = feed(monitor, 100, 200)
    verdict = evaluate_latency(monitor.stats(reading), monitor.uncertainty_ms, POLICY)
    assert verdict.kind is InputKind.LATENCY
    assert verdict.state is DataState.FRESH


def test_a_lag_above_the_limit_is_seen() -> None:
    monitor = LagMonitor(POLICY)
    monitor.set_estimate(estimate(uncertainty_ms=147))
    reading = feed(monitor, 100, 1500)  # p95 + uncertainty = 1647 ms > data.lag_warn_ms
    verdict = evaluate_latency(monitor.stats(reading), monitor.uncertainty_ms, POLICY)
    assert verdict.state is DataState.LAGGING
    assert Reason.LAG_ABOVE_WARN in verdict.reasons


def test_an_estimate_with_an_offset_but_too_much_uncertainty_is_not_used() -> None:
    monitor = LagMonitor(POLICY)
    monitor.set_estimate(estimate(offset_ms=50, uncertainty_ms=5000, too_uncertain=True))
    assert not is_usable(monitor)
    assert monitor.uncertainty_ms is None
    assert monitor.lag_ms((EVENT_MS + 250) * MS, EVENT_MS) is None


def test_when_the_clock_becomes_unusable_the_latency_is_unknown_and_never_a_pass() -> None:
    monitor = LagMonitor(POLICY)
    monitor.set_estimate(estimate())
    reading = feed(monitor, 100, 100)
    monitor.set_estimate(None)
    verdict = evaluate_latency(monitor.stats(reading), monitor.uncertainty_ms, POLICY)
    assert verdict.state is DataState.UNKNOWN
    assert Reason.CLOCK_UNUSABLE in verdict.reasons


def test_the_latency_of_a_monitor_that_never_measured_is_unknown() -> None:
    monitor = LagMonitor(POLICY)
    verdict = evaluate_latency(monitor.stats(1), monitor.uncertainty_ms, POLICY)
    assert verdict.state is DataState.UNKNOWN
    assert Reason.LAG_SAMPLES_INSUFFICIENT in verdict.reasons


def test_the_window_and_the_baseline_come_from_the_policy() -> None:
    short = LagMonitor(make_policy(lag_window_s=5, lag_baseline_s=10))
    short.set_estimate(estimate())
    reading = feed(short, 100, 100)
    assert short.stats(reading).n == 51  # 5 s of samples at 10 per second, boundary inclusive
    assert short.stats(reading + 6 * S).n == 0


# --- the loop lag ------------------------------------------------------------------------------


def test_the_tick_is_one_hundred_milliseconds() -> None:
    assert LOOP_TICK_NS == 100 * MS


@pytest.mark.parametrize("bad", [0, -1, True, 1.5, None])
def test_the_period_must_be_a_positive_int(bad: Any) -> None:
    clock = make_clock()
    with pytest.raises(ValueError, match="period_ns"):
        LoopLagMonitor(clock, ManualWaiter(clock), window_ns=WINDOW_NS, period_ns=bad)


def test_a_wakeup_is_measured_against_the_moment_it_was_due() -> None:
    clock = make_clock()
    monitor = LoopLagMonitor(clock, ManualWaiter(clock), window_ns=WINDOW_NS)
    assert monitor.record(1_000 * MS, 1_250 * MS) == 250.0
    assert monitor.record(2_000 * MS, 1_990 * MS) == 0.0  # an early wake-up is never negative
    assert monitor.ticks == 2
    assert monitor.period_ns == LOOP_TICK_NS


def run_ticks(
    ticks: int, *, overshoots: list[int] | None = None, overshoot_ns: int = 0
) -> tuple[LoopLagMonitor, ManualWaiter, int]:
    """Run the ticker for ``ticks`` waits; return it, its waiter and the final clock reading."""
    clock = make_clock()
    stop = asyncio.Event()

    def on_wait(count: int) -> None:
        if count >= ticks:
            stop.set()

    waiter = ManualWaiter(clock, overshoots=overshoots, overshoot_ns=overshoot_ns, on_wait=on_wait)
    monitor = LoopLagMonitor(clock, waiter, window_ns=WINDOW_NS)

    async def scenario() -> None:
        await monitor.run(stop)

    run_async(scenario())
    return monitor, waiter, clock.monotonic_ns()


def test_a_healthy_loop_shows_no_delay() -> None:
    monitor, _, end = run_ticks(50)
    assert monitor.ticks == 50
    stats = monitor.stats(end)
    assert (stats.n, stats.p50, stats.p99) == (50, 0.0, 0.0)


def test_the_ticker_asks_the_waiter_for_one_period_after_it_woke() -> None:
    _, waiter, _ = run_ticks(4, overshoots=[0, 30 * MS, 0, 0])
    deadlines = waiter.deadlines
    assert deadlines[1] - deadlines[0] == LOOP_TICK_NS
    assert deadlines[2] - deadlines[1] == LOOP_TICK_NS + 30 * MS  # woke 30 ms late, next 100 ms on
    assert deadlines[3] - deadlines[2] == LOOP_TICK_NS


def test_a_stall_is_one_sample_and_not_a_ramp_of_catch_up_samples() -> None:
    monitor, _, end = run_ticks(10, overshoots=[0, 0, 2000 * MS] + [0] * 7)
    stats = monitor.stats(end)
    assert stats.n == 10
    assert stats.p99 == 2000.0
    assert stats.p50 == 0.0  # only one slow sample, the others were on time


def test_the_p99_of_the_delays_feeds_the_loop_lag_rule() -> None:
    healthy, _, end = run_ticks(100, overshoot_ns=16 * MS)  # the Windows timer quantum
    assert evaluate_loop_lag(healthy.stats(end), POLICY).state is DataState.FRESH
    slow, _, slow_end = run_ticks(100, overshoots=[0] * 90 + [700 * MS] * 10)
    verdict = evaluate_loop_lag(slow.stats(slow_end), POLICY)
    assert verdict.state is DataState.LAGGING  # p99 700 ms is above 500 ms
    assert Reason.LOOP_LAG_WARN in verdict.reasons
    stalled, _, stalled_end = run_ticks(100, overshoots=[0] * 90 + [2500 * MS] * 10)
    assert evaluate_loop_lag(stalled.stats(stalled_end), POLICY).state is DataState.STALE


def test_too_few_ticks_prove_nothing() -> None:
    monitor, _, end = run_ticks(3)
    assert evaluate_loop_lag(monitor.stats(end), POLICY).state is DataState.UNKNOWN


def test_a_stop_event_that_is_already_set_ends_the_loop_before_the_first_tick() -> None:
    clock = make_clock()
    waiter = ManualWaiter(clock)
    monitor = LoopLagMonitor(clock, waiter, window_ns=WINDOW_NS)
    stop = asyncio.Event()
    stop.set()

    async def scenario() -> None:
        await monitor.run(stop)

    run_async(scenario())
    assert monitor.ticks == 0
    assert waiter.deadlines == []
    assert not monitor.running


def test_a_second_run_is_refused_while_the_first_is_running() -> None:
    clock = make_clock()
    monitor = LoopLagMonitor(clock, ManualWaiter(clock), window_ns=WINDOW_NS)

    async def scenario() -> tuple[bool, bool]:
        stop = asyncio.Event()
        first = asyncio.create_task(monitor.run(stop))
        await asyncio.sleep(0)
        running = monitor.running
        with pytest.raises(RuntimeError, match="already running"):
            async with asyncio.timeout(2):  # a missing guard must fail the test, not hang it
                await monitor.run(stop)
        stop.set()
        await first
        return running, monitor.running

    assert run_async(scenario()) == (True, False)


def test_a_cancelled_ticker_ends_with_cancellation_and_is_not_running_afterwards() -> None:
    clock = make_clock()
    monitor = LoopLagMonitor(clock, ManualWaiter(clock), window_ns=WINDOW_NS)

    async def scenario() -> bool:
        task = asyncio.create_task(monitor.run(asyncio.Event()))
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
        return task.cancelled()

    assert run_async(scenario()) is True
    assert not monitor.running
    assert monitor.ticks >= 1


def test_the_same_monitor_can_be_run_again_after_it_stopped() -> None:
    clock = make_clock()
    stops: list[asyncio.Event] = []

    def on_wait(count: int) -> None:
        if count in (3, 7):  # the third wait of the first run, the seventh wait in all
            stops[-1].set()

    monitor = LoopLagMonitor(clock, ManualWaiter(clock, on_wait=on_wait), window_ns=WINDOW_NS)

    async def one_run() -> None:
        stops.append(asyncio.Event())
        await monitor.run(stops[-1])

    run_async(one_run())
    assert (monitor.ticks, monitor.running) == (3, False)
    run_async(one_run())
    assert (monitor.ticks, monitor.running) == (7, False)
