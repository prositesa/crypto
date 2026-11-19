"""DIAGNOSTIC ONLY, removed again before qualification: wall time of one market event.

Measures perf_counter wall time of unprofiled repeats and the cProfile cumulative top of one
profiled repeat, for one new series bar at several held lengths, one quality pass and one
book top. It always fails with the MEASURED record; it supplies no publication, permission
or acceptance.
"""

from __future__ import annotations

import cProfile
import gc
import pstats
from statistics import median
from time import perf_counter_ns
from typing import TYPE_CHECKING, Any

from tests.unit.ctl.market_source_support import BTC, native_world
from tests.unit.marketdata.candlekit import candle_of, cheap_bar, make_history_settings
from tests.unit.marketdata.support import receipt_at, top_event
from tests.unit.risk.test_market_source_quality_copy import _captured_world
from trader.marketdata.state import ApplyResult, SourceClass
from trader_domain.candles import Timeframe

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.unit.ctl.market_source_support import NativeWorld

TOP_ROWS = 28
SERIES_CASES = (
    ("series_h1_held_400", Timeframe.H1, 400),
    ("series_m15_held_1500", Timeframe.M15, 1500),
    ("series_m15_full_2994", Timeframe.M15, 2994),
)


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


def _quality_action(world: NativeWorld) -> Callable[[], None]:
    def run() -> None:
        before = world.bundle.repository._capture_root()
        world.hub._publisher.run_pass()
        assert world.bundle.repository._capture_root() is not before

    return run


def _series_action(timeframe: Timeframe, held: int) -> tuple[NativeWorld, Callable[[], None]]:
    world = native_world(history=make_history_settings())
    world.load()
    world.hub.watch((BTC,))
    store = world.hub._candle_store
    assert store is not None
    length = timeframe.milliseconds
    now_ms = world.clock.now_utc_ns() // 1_000_000
    newest = now_ms // length * length - 60 * length
    first = newest - (held - 1) * length
    bars = tuple(
        candle_of(cheap_bar(timeframe, opened), timeframe, symbol=BTC)
        for opened in range(first, newest + 1, length)
    )
    store.add_history(BTC, timeframe, bars)
    assert store.count(BTC, timeframe) == held
    state = {"next": newest + length}

    def run() -> None:
        opened = state["next"]
        state["next"] += length
        before = world.bundle.repository._capture_root()
        bar = candle_of(cheap_bar(timeframe, opened), timeframe, symbol=BTC)
        store.add_history(BTC, timeframe, (bar,))
        after = world.bundle.repository._capture_root()
        assert after is not before
        assert after.market is not None
        published = after.market.observations.series[next(iter(after.market.observations.series))]
        assert published.closed[-1].open_time_ms == opened

    return world, run


def _label(key: tuple[str, int, str]) -> str:
    filename, line, name = key
    return f"{filename.replace(chr(92), '/').rsplit('/', 1)[-1]}:{line}:{name}"


def _profile(action: Callable[[], None]) -> list[tuple[str, int, int, int]]:
    profile = cProfile.Profile()
    gc.collect()
    profile.enable()
    try:
        action()
    finally:
        profile.disable()
    raw: dict[Any, Any] = pstats.Stats(profile).stats  # type: ignore[attr-defined]
    rows = sorted(raw.items(), key=lambda item: -item[1][3])
    return [
        (_label(key), int(calls), round(tottime * 1e6), round(cumtime * 1e6))
        for key, (_primitive, calls, tottime, cumtime, _callers) in rows[:TOP_ROWS]
    ]


def _wall(action: Callable[[], None], repeats: int) -> dict[str, float]:
    samples = []
    for _ in range(repeats):
        gc.collect()
        started = perf_counter_ns()
        action()
        samples.append((perf_counter_ns() - started) / 1000)
    return {"median_us": round(median(samples)), "min_us": round(min(samples))}


def _report(name: str, action: Callable[[], None], repeats: int) -> dict[str, object]:
    action()  # warm-up: the first event primes lazy caches
    wall = _wall(action, repeats)
    return {"name": name, "wall": wall, "cumulative_top": _profile(action)}


def test_measure_wall_time_of_market_events() -> None:
    world = _captured_world()
    reports = [
        _report("book_top", _top_action(world), 50),
        _report("quality_pass", _quality_action(world), 8),
    ]
    rows = {"quality_rows": len(world.hub._store.snapshots())}
    for name, timeframe, held in SERIES_CASES:
        _series_world, action = _series_action(timeframe, held)
        reports.append(_report(name, action, 6))
    raise AssertionError("MEASURED " + repr({"rows": rows, "reports": reports}))
