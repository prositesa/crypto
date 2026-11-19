"""DIAGNOSTIC ONLY (repair 4 before/after timing), removed again before qualification.

Wall time of unmonitored repeats on the owner thread, collector off for the best-of samples.
Supplies no publication, permission or acceptance.
"""

from __future__ import annotations

import gc
from time import perf_counter_ns
from typing import TYPE_CHECKING

from tests.unit.ctl.market_source_support import BTC, native_world
from tests.unit.marketdata.candlekit import candle_of, cheap_bar, make_history_settings
from tests.unit.marketdata.support import mark_event, receipt_at, tick, top_event
from tests.unit.risk.test_market_source_quality_copy import _captured_world
from trader.marketdata.state import ApplyResult, SourceClass
from trader_domain.candles import Timeframe
from trader_domain.contract_family import ContractVenue

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.unit.ctl.market_source_support import NativeWorld

HOUR_MS = Timeframe.H1.milliseconds


def _timed(action: Callable[[], None], repeats: int) -> float:
    started = perf_counter_ns()
    for _ in range(repeats):
        action()
    return (perf_counter_ns() - started) / repeats / 1000


def _top_action(world: NativeWorld) -> Callable[[], None]:
    state = {"update": 100}

    def run() -> None:
        state["update"] += 1
        event = top_event(update_id=state["update"], event_ms=world.clock.now_utc_ns() // 1_000_000)
        result = world.hub._store.apply_book_top(
            event, receipt_at(world.clock), source_class=SourceClass.REALTIME, connection="m"
        )
        assert result is ApplyResult.APPLIED

    return run


def _mark_action(world: NativeWorld) -> Callable[[], None]:
    symbols = tuple(
        sorted(
            snapshot.record.symbol
            for snapshot in world.hub._store.snapshots()
            if snapshot.record.venue is ContractVenue.USD_M
        )[:3]
    )

    def run() -> None:
        now_ms = world.clock.now_utc_ns() // 1_000_000
        event = mark_event(*(tick(symbol, event_ms=now_ms) for symbol in symbols))
        result = world.hub._store.apply_mark(event, receipt_at(world.clock), connection="m")
        assert result.applied == len(symbols)

    return run


def _quality_action(world: NativeWorld) -> Callable[[], None]:
    def run() -> None:
        before = world.bundle.repository._capture_root()
        world.hub._publisher.run_pass()
        assert world.bundle.repository._capture_root() is not before

    return run


def _series_world(held: int) -> tuple[NativeWorld, Callable[[], None]]:
    world = native_world(history=make_history_settings())
    world.load()
    world.hub.watch((BTC,))
    store = world.hub._candle_store
    assert store is not None
    now_ms = world.clock.now_utc_ns() // 1_000_000
    newest = now_ms // HOUR_MS * HOUR_MS - 40 * HOUR_MS
    first = newest - (held - 1) * HOUR_MS
    bars = tuple(
        candle_of(cheap_bar(Timeframe.H1, opened), Timeframe.H1, symbol=BTC)
        for opened in range(first, newest + 1, HOUR_MS)
    )
    store.add_history(BTC, Timeframe.H1, bars)
    state = {"next": newest + HOUR_MS}

    def run() -> None:
        opened = state["next"]
        state["next"] += HOUR_MS
        before = world.bundle.repository._capture_root()
        bar = candle_of(cheap_bar(Timeframe.H1, opened), Timeframe.H1, symbol=BTC)
        store.add_history(BTC, Timeframe.H1, (bar,))
        after = world.bundle.repository._capture_root()
        assert after is not before
        assert after.market is not None

    return world, run


def _best_us(action: Callable[[], object], repeats: int, trials: int = 9) -> float:
    """Minimum per-call wall time over trials, collector off: the least disturbed sample."""
    collecting = gc.isenabled()
    gc.collect()
    gc.disable()
    try:
        best = None
        for _ in range(trials):
            started = perf_counter_ns()
            for _ in range(repeats):
                action()
            elapsed = perf_counter_ns() - started
            best = elapsed if best is None else min(best, elapsed)
    finally:
        if collecting:
            gc.enable()
    assert best is not None
    return best / repeats / 1000


def test_measure_repair4_timings() -> None:
    world = _captured_world()
    top = _top_action(world)
    marks = _mark_action(world)
    passes = _quality_action(world)
    for action in (top, marks, passes):
        action()
    timings: dict[str, float | int] = {
        "book_top_us": _timed(top, 200),
        "mark_frame_3_us": _timed(marks, 100),
        "quality_pass_us": _timed(passes, 10),
        "book_top_best_us": _best_us(top, 50),
        "mark_frame_3_best_us": _best_us(marks, 20),
        "quality_pass_best_us": _best_us(passes, 3, 5),
        "quality_rows": len(world.hub._store.snapshots()),
    }
    for held in (100, 400):
        _series_world_obj, series = _series_world(held)
        series()
        timings[f"series_bar_held_{held}_us"] = _timed(series, 10)
    raise AssertionError("MEASURED_R4 " + repr(timings))
