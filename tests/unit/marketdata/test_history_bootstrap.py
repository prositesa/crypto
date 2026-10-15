"""The history bootstrap (Phase 3, task T14): the plan of the pure planner, run in the budget.

The exchange is the synthetic one of ``candlekit`` on virtual time: a read takes a scripted number
of virtual milliseconds, a script can fail the Nth read, and every read is logged with its limit,
its end time and its weight. What is checked is what the plan promised: pages of 499 bars at 2
weight, the weight charged equal to the weight planned, the pages of one series chained end to
start, never more series at once than ``intel.history.concurrency``, never more than
``intel.history.weight_per_min`` in any sliding minute, a 429 that stops the run, a local refusal
that is waited out, a short history that is complete, and a second run that changes nothing.
"""

import asyncio
from collections.abc import Callable, Coroutine
from dataclasses import dataclass
from itertools import pairwise
from typing import Any

import pytest

from tests.unit.marketdata.candlekit import (
    DAY_START_MS,
    HOUR,
    MINUTE,
    SYMBOL,
    UNCERTAINTY_MS,
    KlineExchange,
    Rig,
    make_history_settings,
    make_rig,
)
from tests.unit.marketdata.hubkit import Driver, VirtualWaiter
from tests.unit.marketdata.support import run_async
from trader.marketdata.history import (
    BAN_DEFAULT_NS,
    MAX_ATTEMPTS_PER_PAGE,
    MAX_REFUSALS_PER_PAGE,
    POOL_RELIEF_NS,
    REFUSAL_DEFAULT_NS,
    REFUSAL_FLOOR_NS,
    RETRY_INITIAL_NS,
    THROTTLE_DEFAULT_NS,
    WINDOW_NS,
    HistoryBootstrap,
    HistoryProgress,
    HistoryReport,
    HistorySettings,
    SeriesState,
    StopReason,
    WeightPacer,
    _refusal_wait_ns,
    split_plan,
    tier_of,
    watch_tier,
)
from trader_domain.candles import (
    PAGE_LIMIT,
    TIMEFRAMES,
    HistoryFrame,
    HistoryPlan,
    HistoryScope,
    HistoryTier,
    Timeframe,
    bar_close_ms,
    kline_weight,
    plan_history,
)
from trader_domain.clock import NS_PER_MS, NS_PER_S
from trader_domain.contract_family import ContractVenue
from trader_domain.market_ports import MarketRestError, MarketRestFault

T0 = DAY_START_MS + 12 * HOUR + 7 * MINUTE + 30_000  # 12:07:30 UTC
S = NS_PER_S
MS = NS_PER_MS
SYMBOLS = ("AAAUSDT", "BBBUSDT", "CCCUSDT", "DDDUSDT")


@dataclass
class Boot:
    """A bootstrap over a store and the synthetic exchange, on virtual time."""

    rig: Rig
    waiter: VirtualWaiter
    driver: Driver
    runner: HistoryBootstrap
    symbols: tuple[str, ...]

    @property
    def exchange(self) -> KlineExchange:
        return self.rig.exchange

    @property
    def venues(self) -> dict[str, ContractVenue]:
        return dict.fromkeys(self.symbols, ContractVenue.USD_M)

    def plan(self, *tiers: HistoryTier, minutes_ago: int = 0) -> HistoryPlan:
        now = self.exchange.now_ms - minutes_ago * MINUTE
        return plan_history(list(tiers), now, uncertainty_ms=UNCERTAINTY_MS)

    def run(
        self,
        plan: HistoryPlan,
        *,
        progress: Callable[[HistoryProgress], None] | None = None,
        limit_s: int = 7_200,
    ) -> HistoryReport:
        return run_async(
            finish(self.driver, self.runner.run(plan, self.venues, progress=progress), limit_s)
        )


async def finish[T](driver: Driver, awaitable: Coroutine[Any, Any, T], limit_s: int) -> T:
    """Run ``awaitable`` as a task and move virtual time until it ends."""
    task = asyncio.ensure_future(awaitable)
    spent = 0
    while not task.done() and spent < limit_s:
        await driver.seconds(1)
        spent += 1
    assert task.done(), "the run did not end within the virtual time given"
    return task.result()


def make_boot(
    *,
    symbols: tuple[str, ...] = (SYMBOL,),
    concurrency: int = 4,
    weight_per_min: int = 600,
    delay_ms: int = 200,
    first_open_ms: int = 0,
    tracked: tuple[str, ...] | None = None,
) -> Boot:
    rig = make_rig(symbols=symbols if tracked is None else tracked, start_ms=T0)
    rig.exchange.first_open_ms = first_open_ms
    waiter = VirtualWaiter(rig.clock)
    rig.exchange.waiter = waiter
    rig.exchange.delay_ns = delay_ms * MS
    settings = make_history_settings(concurrency=concurrency, weight_per_min=weight_per_min)
    runner = HistoryBootstrap(rig.exchange, rig.store, rig.clock, waiter, settings)
    return Boot(rig, waiter, Driver(rig.clock, waiter), runner, symbols)


def error(fault: MarketRestFault, retry_after_ns: int | None = None) -> MarketRestError:
    return MarketRestError(fault, "scripted", retry_after_ns=retry_after_ns)


# --- the settings and the tiers ------------------------------------------------------------------


def test_the_settings_are_the_registry_values_and_nothing_is_defaulted() -> None:
    settings = make_history_settings()
    assert (settings.min_days, settings.weight_per_min, settings.concurrency) == (30, 600, 4)
    with pytest.raises(ValueError, match="missing"):
        HistorySettings.from_values({"intel.history.min_days": 30})
    with pytest.raises(ValueError, match=r"intel\.history\.concurrency"):
        HistorySettings.from_values(
            {"intel.history.min_days": 30, "intel.history.weight_per_min": 600}
        )


@pytest.mark.parametrize(
    "bad",
    [
        {"min_days": 0},
        {"min_days": 91},
        {"weight_per_min": 0},
        {"weight_per_min": 2_401},
        {"concurrency": 0},
        {"concurrency": 17},
        {"concurrency": True},
        {"concurrency": "4"},
        {"min_days": 30.0},
    ],
)
def test_a_setting_out_of_range_or_of_the_wrong_type_is_refused(bad: dict[str, object]) -> None:
    values: dict[str, object] = {"min_days": 30, "weight_per_min": 600, "concurrency": 4}
    values.update(bad)
    with pytest.raises(ValueError, match="validation"):
        HistorySettings.model_validate(values)


def test_the_watch_tier_reads_all_eight_frames_and_the_decision_frames_thirty_days_deep() -> None:
    tier = watch_tier(("A", "B"), 30)
    depth = {frame.timeframe: frame.pages for frame in tier.frames}
    assert depth == {
        Timeframe.M1: 1,
        Timeframe.M3: 1,
        Timeframe.M5: 1,
        Timeframe.M15: 6,
        Timeframe.M30: 1,
        Timeframe.H1: 2,
        Timeframe.H4: 1,
        Timeframe.D1: 1,
    }
    plan = plan_history([tier], T0, uncertainty_ms=UNCERTAINTY_MS)
    assert len(plan.pages) == 2 * 14
    assert plan.total_weight == 2 * 14 * 2 == 56
    assert plan.per_symbol_weight == {"A": 28, "B": 28}


def test_the_other_scopes_read_one_page_per_frame() -> None:
    universe = plan_history(
        [tier_of(HistoryScope.UNIVERSE, [f"S{n}" for n in range(10)], 30)],
        T0,
        uncertainty_ms=UNCERTAINTY_MS,
    )
    assert (len(universe.pages), universe.total_weight) == (30, 60)  # 1h, 4h and 1d
    full = plan_history(
        [tier_of(HistoryScope.UNIVERSE_FULL, ["S0", "S1"], 30)], T0, uncertainty_ms=UNCERTAINTY_MS
    )
    assert (len(full.pages), full.total_weight) == (16, 32)
    watch = tier_of(HistoryScope.WATCH, ["S0"], 1)  # one day: one page of every frame
    assert {f.pages for f in watch.frames} == {1}


# --- the plan, page by page ----------------------------------------------------------------------


def test_the_weight_charged_equals_the_weight_planned_and_every_page_has_499_bars() -> None:
    boot = make_boot(symbols=SYMBOLS[:3])
    plan = boot.plan(watch_tier(SYMBOLS[:3], 30))
    assert (len(plan.pages), plan.total_weight) == (42, 84)
    report = boot.run(plan)
    assert report.complete
    assert (report.pages_planned, report.pages_fetched, report.pages_skipped) == (42, 42, 0)
    assert (report.weight_planned, report.weight_charged) == (84, 84)
    calls = boot.exchange.calls
    assert len(calls) == 42
    assert {call.limit for call in calls} == {PAGE_LIMIT}
    assert sum(call.weight for call in calls) == 84
    assert {call.weight for call in calls} == {kline_weight(PAGE_LIMIT)} == {2}
    assert report.bars_added == 42 * PAGE_LIMIT
    assert (report.bars_unchanged, report.bars_replaced, report.bars_refused) == (0, 0, 0)
    assert all(item.state is SeriesState.COMPLETE for item in report.series)
    assert len(report.series) == 24


def test_the_pages_of_a_series_are_chained_each_ending_before_the_one_it_follows() -> None:
    boot = make_boot(concurrency=1)
    plan = boot.plan(watch_tier((SYMBOL,), 30))
    boot.run(plan)
    for frame in TIMEFRAMES:
        newest = next(p for p in plan.pages if p.timeframe is frame and p.page_index == 0)
        ends = [c.end_ms for c in boot.exchange.calls if c.timeframe == frame.value]
        step = PAGE_LIMIT * frame.milliseconds
        assert newest.end_ms is not None
        assert ends[0] == newest.end_ms
        assert ends == [newest.end_ms - n * step for n in range(len(ends))]


def test_thirty_days_of_15m_are_six_pages_with_no_hole_and_no_overlap() -> None:
    boot = make_boot(concurrency=1)
    tier = HistoryTier("decision", (SYMBOL,), (HistoryFrame(Timeframe.M15, 6),))
    plan = boot.plan(tier)
    assert plan.total_weight == 12  # MARKET_INTELLIGENCE: 6 pages, 12 weight
    report = boot.run(plan)
    assert report.complete
    coverage = boot.rig.store.coverage(SYMBOL, Timeframe.M15)
    assert coverage is not None
    assert (coverage.count, coverage.gaps, coverage.incomplete) == (2_994, (), False)
    assert coverage.count * Timeframe.M15.milliseconds >= 30 * 24 * HOUR  # 30 days and a bit
    newest = plan.pages[0].end_ms
    assert newest is not None
    assert coverage.last_open_ms == newest - Timeframe.M15.milliseconds + 1
    assert coverage.first_open_ms is not None
    assert (
        coverage.last_open_ms - coverage.first_open_ms + Timeframe.M15.milliseconds
        >= 30 * 24 * HOUR
    )
    bars = boot.rig.store.closed(SYMBOL, Timeframe.M15)
    assert all(b.close_time_ms <= newest for b in bars)
    assert all(
        later.open_time_ms - earlier.open_time_ms == Timeframe.M15.milliseconds
        for earlier, later in pairwise(bars)
    )


def test_the_newest_page_ends_with_the_last_bar_that_was_closed_when_the_plan_was_made() -> None:
    boot = make_boot(concurrency=1)
    tier = HistoryTier("one", (SYMBOL,), (HistoryFrame(Timeframe.M1, 1),))
    plan = boot.plan(tier)
    report = boot.run(plan)
    assert report.complete
    newest_close = boot.rig.store.latest(SYMBOL, Timeframe.M1)
    assert newest_close is not None
    # 12:07:30 minus the uncertainty: the minute of 12:06 is the last one closed
    assert newest_close.open_time_ms == T0 - MINUTE - 30_000
    assert newest_close.close_time_ms == bar_close_ms(newest_close.open_time_ms, Timeframe.M1)


# --- concurrency ---------------------------------------------------------------------------------


def run_concurrent(concurrency: int) -> tuple[Boot, HistoryReport]:
    boot = make_boot(symbols=SYMBOLS, concurrency=concurrency, delay_ms=1_000)
    plan = boot.plan(tier_of(HistoryScope.UNIVERSE, SYMBOLS, 30))
    return boot, boot.run(plan)


def test_at_most_concurrency_series_are_read_at_the_same_time() -> None:
    boot, report = run_concurrent(3)
    assert report.complete
    assert boot.exchange.high_water == report.max_in_flight == 3
    assert report.elapsed_ns <= 5 * S  # 12 series of one second, three at a time: about four


def test_one_worker_reads_one_series_at_a_time() -> None:
    boot, report = run_concurrent(1)
    assert boot.exchange.high_water == report.max_in_flight == 1
    assert report.elapsed_ns >= 12 * S


# --- the pace ------------------------------------------------------------------------------------


def paced(weight_per_min: int) -> tuple[Boot, HistoryReport]:
    symbols = tuple(f"S{n:02d}USDT" for n in range(14))
    boot = make_boot(
        symbols=symbols, weight_per_min=weight_per_min, first_open_ms=T0 - 2 * 24 * HOUR
    )
    plan = boot.plan(tier_of(HistoryScope.UNIVERSE, symbols, 30))
    assert plan.total_weight == 84
    return boot, boot.run(plan, limit_s=3_600)


def test_no_sliding_minute_holds_more_weight_than_the_pace_allows() -> None:
    boot, report = paced(20)
    assert report.complete
    assert boot.exchange.peak_weight_in(WINDOW_NS) <= 20
    assert report.peak_weight_per_min <= 20
    first, last = boot.exchange.calls[0], boot.exchange.calls[-1]
    assert last.at_mono_ns - first.at_mono_ns >= 3 * WINDOW_NS  # 84 weight at 20 a minute
    assert report.weight_charged == 84


def test_a_pace_above_the_plan_does_not_slow_the_run() -> None:
    boot, report = paced(600)
    assert report.complete
    assert report.elapsed_ns < WINDOW_NS
    assert boot.exchange.peak_weight_in(WINDOW_NS) == 84


def test_the_universe_in_three_frames_fits_the_documented_minutes_at_600_a_minute() -> None:
    plan = plan_history(
        [tier_of(HistoryScope.UNIVERSE, [f"S{n}" for n in range(819)], 30)],
        T0,
        uncertainty_ms=UNCERTAINTY_MS,
    )
    assert plan.total_weight == 4_914
    assert plan.seconds_at(600) == 492  # 8.2 minutes


# --- the budget says no --------------------------------------------------------------------------


def test_a_refusal_of_the_local_budget_is_waited_out_and_the_page_is_asked_again() -> None:
    boot = make_boot(concurrency=1)
    boot.exchange.fail_at = {
        1: error(MarketRestFault.BUDGET_REFUSED, 7 * S),
        2: error(MarketRestFault.BUDGET_REFUSED, 7 * S),
    }
    tier = HistoryTier("one", (SYMBOL,), (HistoryFrame(Timeframe.H1, 1),))
    plan = boot.plan(tier)
    report = boot.run(plan)
    calls = boot.exchange.calls
    assert len(calls) == 3
    assert calls[1].at_mono_ns - calls[0].at_mono_ns >= 7 * S
    assert calls[2].at_mono_ns - calls[1].at_mono_ns >= 7 * S
    assert report.refusals_waited == 2
    assert report.complete
    assert report.weight_charged == plan.total_weight == 2  # nothing was sent, nothing is charged
    assert report.series[0].state is SeriesState.COMPLETE


def test_a_refusal_without_a_wait_still_waits_at_least_a_second() -> None:
    boot = make_boot(concurrency=1)
    boot.exchange.fail_at = {1: error(MarketRestFault.BUDGET_REFUSED, None)}
    tier = HistoryTier("one", (SYMBOL,), (HistoryFrame(Timeframe.H1, 1),))
    boot.run(boot.plan(tier))
    calls = boot.exchange.calls
    assert calls[1].at_mono_ns - calls[0].at_mono_ns >= S


def test_a_budget_that_never_gives_room_ends_the_run_after_a_bounded_number_of_waits() -> None:
    boot = make_boot(concurrency=1)
    boot.exchange.broken = error(MarketRestFault.BUDGET_REFUSED, 7 * S)
    tier = HistoryTier(
        "one", (SYMBOL,), (HistoryFrame(Timeframe.H1, 1), HistoryFrame(Timeframe.H4, 1))
    )
    report = boot.run(boot.plan(tier))
    assert report.stop is StopReason.BUDGET_EXHAUSTED
    assert report.refusals_waited == MAX_REFUSALS_PER_PAGE
    assert len(boot.exchange.calls) == MAX_REFUSALS_PER_PAGE
    assert report.retry_after_ns == 7 * S
    assert not report.complete
    assert report.weight_charged == 0


# --- a 429 or a 418 stops the run ----------------------------------------------------------------


def test_a_429_stops_the_run_and_reports_why_and_for_how_long() -> None:
    boot = make_boot(symbols=SYMBOLS, concurrency=4)
    boot.exchange.fail_at = {3: error(MarketRestFault.THROTTLED, 45 * S)}
    plan = boot.plan(tier_of(HistoryScope.UNIVERSE, SYMBOLS, 30))
    report = boot.run(plan)
    assert report.stop is StopReason.THROTTLED
    assert report.retry_after_ns == 45 * S
    assert not report.complete
    # the pages on their way finish, but no read starts after the 429 was heard
    failed_at = boot.exchange.calls[0].at_mono_ns + 200 * MS
    assert all(call.at_mono_ns <= failed_at for call in boot.exchange.calls)
    assert len(boot.exchange.calls) < 12
    states = [item.state for item in report.series]
    assert states.count(SeriesState.NOT_STARTED) >= 6
    assert report.pages_fetched == len(boot.exchange.calls) - 1  # the failed read has no page
    store = boot.rig.store
    for item in report.series:
        coverage = store.coverage(item.symbol, item.timeframe)
        assert coverage is not None
        assert coverage.count in (0, item.bars)  # whole pages only
        assert coverage.gaps == ()


def test_a_429_without_a_wait_reports_the_default_and_a_418_a_longer_one() -> None:
    for fault, expected, stop in (
        (MarketRestFault.THROTTLED, THROTTLE_DEFAULT_NS, StopReason.THROTTLED),
        (MarketRestFault.BANNED, BAN_DEFAULT_NS, StopReason.BANNED),
    ):
        boot = make_boot(concurrency=1)
        boot.exchange.fail_at = {2: error(fault, None)}
        tier = HistoryTier(
            "two", (SYMBOL,), (HistoryFrame(Timeframe.H1, 1), HistoryFrame(Timeframe.H4, 1))
        )
        report = boot.run(boot.plan(tier))
        assert report.stop is stop
        assert report.retry_after_ns == expected
        assert len(boot.exchange.calls) == 2


def test_a_429_in_the_middle_of_a_series_leaves_the_pages_it_has() -> None:
    boot = make_boot(concurrency=1)
    boot.exchange.fail_at = {3: error(MarketRestFault.THROTTLED, 30 * S)}
    tier = HistoryTier("decision", (SYMBOL,), (HistoryFrame(Timeframe.M15, 6),))
    report = boot.run(boot.plan(tier))
    assert report.series[0].state is SeriesState.PARTIAL
    assert report.series[0].pages == 2
    coverage = boot.rig.store.coverage(SYMBOL, Timeframe.M15)
    assert coverage is not None
    assert (coverage.count, coverage.gaps) == (2 * PAGE_LIMIT, ())


# --- the other failures --------------------------------------------------------------------------


def test_a_page_is_tried_again_after_two_seconds_then_four() -> None:
    boot = make_boot(concurrency=1)
    boot.exchange.fail_at = {
        1: error(MarketRestFault.SERVER_ERROR),
        2: error(MarketRestFault.TIMEOUT),
    }
    tier = HistoryTier("one", (SYMBOL,), (HistoryFrame(Timeframe.H1, 1),))
    report = boot.run(boot.plan(tier))
    calls = boot.exchange.calls
    trip = 200 * MS  # a failed read answers after the round trip, then the wait begins
    assert [c.at_mono_ns - calls[0].at_mono_ns for c in calls] == [
        0,
        trip + RETRY_INITIAL_NS,
        trip + RETRY_INITIAL_NS + trip + 2 * RETRY_INITIAL_NS,
    ]
    assert report.retries == 2
    assert report.complete
    assert report.weight_charged == 6  # a failed call is charged, like the exchange does


def test_a_page_that_keeps_failing_fails_its_series_and_only_its_series() -> None:
    boot = make_boot(concurrency=1)
    boot.exchange.fail_at = {
        n: error(MarketRestFault.SERVER_ERROR) for n in range(1, MAX_ATTEMPTS_PER_PAGE + 1)
    }
    tier = HistoryTier(
        "two", (SYMBOL,), (HistoryFrame(Timeframe.H1, 1), HistoryFrame(Timeframe.H4, 1))
    )
    report = boot.run(boot.plan(tier))
    by_frame = {item.timeframe: item for item in report.series}
    assert by_frame[Timeframe.H1].state is SeriesState.FAILED
    assert by_frame[Timeframe.H1].reason == "SERVER_ERROR"
    assert by_frame[Timeframe.H4].state is SeriesState.COMPLETE
    assert report.stop is None
    assert not report.complete
    assert boot.rig.store.count(SYMBOL, Timeframe.H1) == 0
    assert boot.rig.store.count(SYMBOL, Timeframe.H4) == PAGE_LIMIT


def test_a_rejected_request_fails_its_series_without_a_second_try() -> None:
    boot = make_boot(concurrency=1)
    boot.exchange.fail_at = {1: error(MarketRestFault.REJECTED)}
    tier = HistoryTier("one", (SYMBOL,), (HistoryFrame(Timeframe.H1, 1),))
    report = boot.run(boot.plan(tier))
    assert len(boot.exchange.calls) == 1
    assert report.series[0].state is SeriesState.FAILED
    assert report.series[0].reason == "rejected"


def test_a_failure_in_the_middle_of_a_series_leaves_a_store_without_holes() -> None:
    boot = make_boot(concurrency=1)
    # the third page of the 15m series fails three times
    boot.exchange.fail_at = {n: error(MarketRestFault.SERVER_ERROR) for n in (3, 4, 5)}
    tier = HistoryTier("decision", (SYMBOL,), (HistoryFrame(Timeframe.M15, 6),))
    plan = boot.plan(tier)
    report = boot.run(plan)
    outcome = report.series[0]
    assert (outcome.state, outcome.pages, outcome.bars) == (SeriesState.PARTIAL, 2, 2 * PAGE_LIMIT)
    coverage = boot.rig.store.coverage(SYMBOL, Timeframe.M15)
    assert coverage is not None
    assert (coverage.count, coverage.gaps, coverage.incomplete) == (2 * PAGE_LIMIT, (), False)
    assert plan.pages[0].end_ms is not None
    assert coverage.last_open_ms == plan.pages[0].end_ms - Timeframe.M15.milliseconds + 1


def test_a_symbol_the_store_does_not_track_fails_its_series_and_nothing_else() -> None:
    boot = make_boot(symbols=("AAAUSDT", "BBBUSDT"), tracked=("AAAUSDT",), concurrency=1)
    tier = HistoryTier("two", ("AAAUSDT", "BBBUSDT"), (HistoryFrame(Timeframe.H1, 1),))
    report = boot.run(boot.plan(tier))
    states = {item.symbol: item.state for item in report.series}
    assert states == {"AAAUSDT": SeriesState.COMPLETE, "BBBUSDT": SeriesState.FAILED}
    assert report.symbols_done() == frozenset({"AAAUSDT"})


def test_a_symbol_without_a_venue_is_not_read() -> None:
    boot = make_boot(concurrency=1)
    tier = HistoryTier("one", (SYMBOL,), (HistoryFrame(Timeframe.H1, 1),))
    plan = boot.plan(tier)
    jobs = split_plan(plan, {})
    assert [(j.symbol, j.venue) for j in jobs] == [(SYMBOL, None)]
    report = run_async(finish(boot.driver, boot.runner.run(plan, {}), 60))
    assert report.series[0].state is SeriesState.FAILED
    assert report.series[0].reason == "no venue"
    assert boot.exchange.calls == []


# --- a short history is complete -----------------------------------------------------------------


def test_a_new_listing_has_a_short_history_and_that_is_complete_not_an_error() -> None:
    boot = make_boot(concurrency=1, first_open_ms=T0 - 300 * MINUTE)
    plan = boot.plan(watch_tier((SYMBOL,), 30))
    report = boot.run(plan)
    assert report.complete
    assert report.stop is None
    assert all(item.state is SeriesState.SHORT for item in report.series)
    assert len(boot.exchange.calls) == 8  # one page per frame: the later pages are not asked for
    assert report.pages_planned == 14
    assert report.pages_skipped == 6
    assert report.weight_charged == 16 < report.weight_planned == 28
    listed_from = T0 - 300 * MINUTE
    for frame in TIMEFRAMES:
        length = frame.milliseconds
        newest_closed = (T0 - UNCERTAINTY_MS + 1) // length * length - length
        first = -(-listed_from // length) * length
        expected = (newest_closed - first) // length + 1
        assert boot.rig.store.count(SYMBOL, frame) == max(expected, 0), frame


def test_a_listing_with_no_bar_at_all_is_a_short_history_of_nothing() -> None:
    boot = make_boot(concurrency=1, first_open_ms=T0 + HOUR)
    tier = HistoryTier("one", (SYMBOL,), (HistoryFrame(Timeframe.H1, 1),))
    report = boot.run(boot.plan(tier))
    assert report.series[0].state is SeriesState.SHORT
    assert report.series[0].bars == 0
    assert report.complete


# --- the forming bar -----------------------------------------------------------------------------


def test_a_bar_that_closes_after_the_end_of_its_page_is_dropped_and_counted() -> None:
    boot = make_boot(concurrency=1)
    boot.exchange.bad_forming = True  # the answer ends in the forming bar
    boot.exchange.ignore_end = True  # and it ignores the end time of the request
    tier = HistoryTier("one", (SYMBOL,), (HistoryFrame(Timeframe.M1, 1),))
    plan = boot.plan(tier, minutes_ago=3)  # the plan is three minutes older than the exchange
    end = plan.pages[0].end_ms
    assert end is not None
    report = boot.run(plan)
    assert report.beyond_end == 4  # three closed minutes after the plan, and the forming one
    latest = boot.rig.store.latest(SYMBOL, Timeframe.M1)
    assert latest is not None
    assert latest.close_time_ms <= end
    assert boot.rig.store.count(SYMBOL, Timeframe.M1) == PAGE_LIMIT - 4


def test_an_exchange_that_ignores_the_end_time_cannot_put_other_bars_in_the_store() -> None:
    boot = make_boot(concurrency=1)
    boot.exchange.ignore_end = True
    tier = HistoryTier("decision", (SYMBOL,), (HistoryFrame(Timeframe.M15, 3),))
    report = boot.run(boot.plan(tier))
    outcome = report.series[0]
    assert outcome.state is SeriesState.FAILED  # the second page is the first one again
    assert outcome.reason == "bars rejected"
    assert report.beyond_end == PAGE_LIMIT - 1  # the newest bar of the answer is the forming one
    assert (
        boot.rig.store.count(SYMBOL, Timeframe.M15) == PAGE_LIMIT - 1
    )  # the closed bars of page 1


# --- idempotence ---------------------------------------------------------------------------------


def test_running_the_same_plan_twice_leaves_the_series_as_running_it_once() -> None:
    boot = make_boot(concurrency=2)
    plan = boot.plan(watch_tier((SYMBOL,), 30))
    first = boot.run(plan)
    snapshot = {frame: boot.rig.store.closed(SYMBOL, frame) for frame in TIMEFRAMES}
    second = boot.run(plan)
    assert first.bars_added == 14 * PAGE_LIMIT
    assert (second.bars_added, second.bars_replaced, second.bars_refused) == (0, 0, 0)
    assert second.bars_unchanged == 14 * PAGE_LIMIT
    assert second.complete
    for frame in TIMEFRAMES:
        assert boot.rig.store.closed(SYMBOL, frame) == snapshot[frame], frame


def test_history_after_live_bars_joins_them_and_the_seam_is_a_hole_to_repair() -> None:
    boot = make_boot(concurrency=1)
    tier = HistoryTier("one", (SYMBOL,), (HistoryFrame(Timeframe.M1, 1),))
    plan = boot.plan(tier)
    end = plan.pages[0].end_ms
    assert end is not None
    # the stream delivered two minutes AFTER the plan's end, with one minute missing in between
    live = (end + 1 + MINUTE, end + 1 + 2 * MINUTE)
    for opened in live:
        boot.rig.exchange.clock.advance_ns(0)
        boot.rig.feed(opened)
    boot.run(plan)
    coverage = boot.rig.store.coverage(SYMBOL, Timeframe.M1)
    assert coverage is not None
    assert len(coverage.gaps) == 1
    assert coverage.gaps[0].first_missing_open_ms == end + 1  # the minute between: to be read


# --- progress ------------------------------------------------------------------------------------


def test_the_progress_callback_hears_every_page_and_the_end() -> None:
    boot = make_boot(symbols=SYMBOLS[:2])
    seen: list[HistoryProgress] = []
    plan = boot.plan(watch_tier(SYMBOLS[:2], 30))
    report = boot.run(plan, progress=seen.append)
    assert len(seen) == report.pages_fetched + 1
    assert [p.pages_done for p in seen[:-1]] == sorted(p.pages_done for p in seen[:-1])
    assert all(p.pages_planned == 28 and p.weight_planned == 56 for p in seen)
    assert (seen[-1].pages_done, seen[-1].series_done, seen[-1].series_planned) == (28, 16, 16)
    assert seen[-1].weight_charged == 56
    assert seen[-1].bars_added == 28 * PAGE_LIMIT
    assert seen[-1].elapsed_ns == report.elapsed_ns


def test_a_progress_callback_that_raises_is_counted_and_the_run_goes_on() -> None:
    boot = make_boot()

    def broken(progress: HistoryProgress) -> None:
        raise RuntimeError(progress.pages_done)

    tier = HistoryTier(
        "one", (SYMBOL,), (HistoryFrame(Timeframe.H1, 1), HistoryFrame(Timeframe.H4, 1))
    )
    report = boot.run(boot.plan(tier), progress=broken)
    assert report.complete
    assert report.progress_errors == 3  # two pages and the end
    assert boot.rig.store.count(SYMBOL, Timeframe.H4) == PAGE_LIMIT


# --- cancellation --------------------------------------------------------------------------------


def test_a_cancelled_run_leaves_no_task_and_no_read_on_its_way() -> None:
    boot = make_boot(symbols=SYMBOLS, concurrency=4, delay_ms=5_000)
    plan = boot.plan(tier_of(HistoryScope.UNIVERSE, SYMBOLS, 30))

    async def main() -> None:
        task = asyncio.ensure_future(boot.runner.run(plan, boot.venues))
        await boot.driver.seconds(1)
        assert boot.exchange.in_flight == 4
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        await boot.driver.settle()
        assert boot.exchange.in_flight == 0
        assert len(asyncio.all_tasks()) == 1  # only this one

    run_async(main())


# --- the pacer -----------------------------------------------------------------------------------


def pacer_world(per_minute: int) -> tuple[WeightPacer, Driver, Rig]:
    rig = make_rig(start_ms=T0)
    waiter = VirtualWaiter(rig.clock)
    return WeightPacer(rig.clock, waiter, per_minute), Driver(rig.clock, waiter), rig


def test_the_pacer_admits_up_to_the_limit_at_once_and_makes_the_rest_wait_for_the_window() -> None:
    pacer, driver, rig = pacer_world(10)
    started = rig.clock.monotonic_ns()
    stamps: list[int] = []

    async def take(weight: int) -> None:
        await pacer.acquire(weight)
        stamps.append(rig.clock.monotonic_ns() - started)

    async def main() -> None:
        tasks = [asyncio.ensure_future(take(4)) for _ in range(3)]
        await driver.seconds(1)
        assert stamps == [0, 0]  # 8 of 10 admitted, the third (4) has to wait
        await driver.advance(WINDOW_NS - S - 1)
        assert stamps == [0, 0]  # one nanosecond short of a full minute
        await driver.advance(1)
        assert stamps == [0, 0, WINDOW_NS]  # the oldest charge left the window exactly now
        await asyncio.gather(*tasks)

    run_async(main())
    assert pacer.charged == 12
    assert pacer.peak_per_minute == 8  # the first two charges left the window together


def test_the_waits_of_the_bootstrap_are_the_planned_numbers() -> None:
    """Review B-17 (T14-52 to T14-57): the tests above derive their expectations from these."""
    assert WINDOW_NS == 60 * S
    assert REFUSAL_FLOOR_NS == 1 * S
    assert REFUSAL_DEFAULT_NS == 5 * S
    assert RETRY_INITIAL_NS == 2 * S
    assert THROTTLE_DEFAULT_NS == 30 * S
    assert BAN_DEFAULT_NS == 120 * S


def test_a_429_without_a_wait_reports_thirty_seconds_and_a_418_two_minutes() -> None:
    for fault, expected_ns in (
        (MarketRestFault.THROTTLED, 30 * S),
        (MarketRestFault.BANNED, 120 * S),
    ):
        boot = make_boot(concurrency=1)
        boot.exchange.fail_at = {1: error(fault, None)}
        tier = HistoryTier("one", (SYMBOL,), (HistoryFrame(Timeframe.H1, 1),))
        report = boot.run(boot.plan(tier))
        assert report.retry_after_ns == expected_ns


def test_the_weight_of_a_whole_minute_is_paid_again_only_after_a_whole_minute() -> None:
    """Review B-17 (T14-57): a window of six seconds would make the limit ten times too wide."""
    pacer, driver, rig = pacer_world(100)
    started = rig.clock.monotonic_ns()
    stamps: list[int] = []

    async def take() -> None:
        await pacer.acquire(100)
        stamps.append(rig.clock.monotonic_ns() - started)

    async def main() -> None:
        tasks = [asyncio.ensure_future(take()) for _ in range(2)]
        await driver.seconds(59)
        assert stamps == [0]
        await driver.seconds(1)
        assert stamps == [0, 60 * S]
        await asyncio.gather(*tasks)

    run_async(main())


def test_a_refusal_waits_what_it_names_with_a_floor_of_a_second_and_a_default() -> None:
    """Review B-17 (T14-52, T14-53, T14-69): a refusal that names 1 ms must not become a spin."""
    refused = MarketRestFault.BUDGET_REFUSED
    assert _refusal_wait_ns(error(refused, 1_000_000)) == 1 * S  # a millisecond: the floor
    assert _refusal_wait_ns(error(refused, 999_999_999)) == 1 * S
    assert _refusal_wait_ns(error(refused, 3 * S)) == 3 * S
    assert _refusal_wait_ns(error(refused, None)) == 5 * S
    assert _refusal_wait_ns(error(refused, 0)) == 5 * S


def test_a_request_heavier_than_the_whole_limit_is_admitted_alone() -> None:
    pacer, driver, rig = pacer_world(1)
    started = rig.clock.monotonic_ns()
    stamps: list[int] = []

    async def take() -> None:
        await pacer.acquire(2)
        stamps.append(rig.clock.monotonic_ns() - started)

    async def main() -> None:
        tasks = [asyncio.ensure_future(take()) for _ in range(2)]
        await driver.seconds(1)
        assert stamps == [0]
        await driver.advance(WINDOW_NS)
        assert stamps == [0, WINDOW_NS]
        await asyncio.gather(*tasks)

    run_async(main())


def test_a_page_waits_while_the_shared_pool_has_no_room_beside_the_reserve() -> None:
    """Hardening finding H6-F1: the pace alone admitted a whole minute at once, and the book
    snapshots of a reconnect were then the reads the pool refused. The pacer asks the pool."""
    rig = make_rig(start_ms=T0)
    waiter = VirtualWaiter(rig.clock)
    room = {"free": False}
    asked: list[int] = []

    def has_room(weight: int) -> bool:
        asked.append(weight)
        return room["free"]

    pacer = WeightPacer(rig.clock, waiter, 600, has_room)
    driver = Driver(rig.clock, waiter)
    started = rig.clock.monotonic_ns()
    stamps: list[int] = []

    async def take() -> None:
        await pacer.acquire(2)
        stamps.append(rig.clock.monotonic_ns() - started)

    async def main() -> None:
        task = asyncio.ensure_future(take())
        await driver.advance(3 * POOL_RELIEF_NS - 1)
        assert stamps == []  # the pool has no room: it asks again once a second
        room["free"] = True
        await driver.advance(1)
        assert stamps == [3 * POOL_RELIEF_NS]
        await task

    run_async(main())
    assert asked == [2, 2, 2, 2]
    assert pacer.pool_waits == 3
    assert pacer.charged == 2
    assert POOL_RELIEF_NS == S


def test_a_pool_without_room_does_not_hold_back_a_page_the_minute_has_no_room_for_either() -> None:
    """The minute of the pace is asked first: the pool is asked only for a page that fits it."""
    rig = make_rig(start_ms=T0)
    waiter = VirtualWaiter(rig.clock)
    asked: list[int] = []

    def has_room(weight: int) -> bool:
        asked.append(weight)
        return True

    pacer = WeightPacer(rig.clock, waiter, 2, has_room)
    driver = Driver(rig.clock, waiter)

    async def main() -> None:
        await pacer.acquire(2)
        task = asyncio.ensure_future(pacer.acquire(2))
        await driver.seconds(30)
        assert asked == [2]  # the second page waits for the minute, not for the pool
        await driver.advance(WINDOW_NS)
        await task

    run_async(main())
    assert asked == [2, 2]


def test_a_refund_gives_the_weight_back() -> None:
    pacer, _, _ = pacer_world(10)

    async def main() -> None:
        first = await pacer.acquire(10)
        pacer.refund(first)
        await asyncio.wait_for(pacer.acquire(10), timeout=1)  # no wait: the window is empty again

    run_async(main())
    assert pacer.charged == 10
    assert pacer.peak_per_minute == 10


@pytest.mark.parametrize("bad", [0, -1, True, 1.5, "1"])
def test_the_pacer_needs_a_positive_limit_and_a_positive_weight(bad: object) -> None:
    rig = make_rig(start_ms=T0)
    with pytest.raises(ValueError, match="per_minute"):
        WeightPacer(rig.clock, VirtualWaiter(rig.clock), bad)  # type: ignore[arg-type]
    pacer, _, _ = pacer_world(10)

    async def main() -> None:
        with pytest.raises(ValueError, match="weight"):
            await pacer.acquire(bad)  # type: ignore[arg-type]

    run_async(main())
