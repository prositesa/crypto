"""DIAGNOSTIC ONLY, removed again before qualification: per-part inclusive event cost.

Counts every Code start on the owner thread (sys.monitoring PY_START, collector off) and
attributes it inclusively to each labelled frame on the stack, plus wall time of
unmonitored repeats. Supplies no publication, permission or acceptance.
Target path: tests/unit/risk/test_market_source_event_cost_measure.py
"""

from __future__ import annotations

import gc
import sys
from _thread import get_ident
from contextlib import contextmanager
from functools import partial
from time import perf_counter_ns
from types import FunctionType
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel

import trader_domain as quality_parent
from tests.unit.ctl.market_source_support import BTC, native_world
from tests.unit.marketdata.candlekit import candle_of, cheap_bar, make_history_settings
from tests.unit.marketdata.support import mark_event, receipt_at, tick, top_event
from tests.unit.risk.test_market_source_quality_copy import _captured_world
from trader.admin.ctl import market_source as bridge
from trader.marketdata.state import ApplyResult, SourceClass
from trader.risk import market_source as owned_source
from trader_domain import market_source as quality_source
from trader_domain import quality_publication as quality
from trader_domain.candles import Timeframe
from trader_domain.contract_family import ContractVenue

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from types import CodeType, FrameType

    from tests.unit.ctl.market_source_support import NativeWorld

HOUR_MS = Timeframe.H1.milliseconds


def _cell(function: Any, name: str) -> Any:
    return function.__closure__[function.__code__.co_freevars.index(name)].cell_contents


def _labels() -> tuple[dict[CodeType, str], CodeType]:
    ops = quality_parent._require_quality_copy_origin()
    generic = _cell(quality_source._clone, "original").__code__
    labels: dict[CodeType, str] = {
        bridge.BinanceMarketSource._instrument_updates.__code__: "admin_instrument_updates",
        bridge.BinanceMarketSource._quality_updates.__code__: "admin_quality_updates",
        bridge.BinanceMarketSource._series_updates.__code__: "admin_series_updates",
        bridge.BinanceMarketSource._series.__code__: "admin_series_value",
        bridge.BinanceMarketSource._complete_observed_series.__code__: "admin_observed_series",
        bridge.BinanceMarketSource._consume.__code__: "admin_consume",
        bridge._quality_operations.__code__: "admin_quality_operations",
        owned_source.OwnedMarketController._publish.__code__: "risk_publish",
        owned_source._changed.__code__: "risk_changed",
        owned_source._quality_operations.__code__: "risk_quality_operations",
        ops.prepare_instrument.__code__: "row_prepare_instrument",
        ops.copy_row.__code__: "row_copy",
        _cell(ops.copy_row, "current").__code__: "row_current_checks",
        _cell(ops.prepare, "current").__code__: "quality_current_checks",
        ops.prepare.__code__: "quality_prepare",
        ops.copy.__code__: "quality_terminal_copy",
        quality_source._require_quality_pass_update.__code__: "quality_require",
        quality_parent._require_quality_copy_origin.__code__: "parent_require_origin",
        quality_source._require_checked_market_plan.__code__: "plan_checks",
        quality_source._clone.__code__: "clone_wrapper",
        quality_source._typed.__code__: "typed",
        quality_source._checked_fields.__code__: "checked_fields",
        quality_source._model_fields.__code__: "model_fields",
        quality_source._same_native.__code__: "same_native",
        BaseModel.model_validate.__func__.__code__: "model_validate",  # type: ignore[attr-defined]
        vars(quality_source.OwnedInstrument)["__init__"].__code__: "owned_instrument_init",
        vars(quality_source.OwnedSeries)["__init__"].__code__: "owned_series_init",
        quality.copy_quality_pass.__code__: "copy_quality_pass",
        quality.copy_symbol_verdict.__code__: "copy_symbol_verdict",
        quality.copy_global_verdict.__code__: "copy_global_verdict",
        vars(quality.QualityPassPublication)["__init__"].__code__: "publication_init",
    }
    return labels, generic


@contextmanager
def _measure() -> Iterator[tuple[dict[CodeType, int], dict[str, int]]]:
    monitor = sys.monitoring
    owner = get_ident()
    stop = sys._getframe(2)
    labels, generic = _labels()
    counts: dict[CodeType, int] = {}
    inclusive: dict[str, int] = {}
    tool = next((value for value in range(5, -1, -1) if monitor.get_tool(value) is None), None)
    assert tool is not None
    monitor.use_tool_id(tool, "market-source-event-cost-measure")

    def entered(code: CodeType, _offset: int) -> None:
        if get_ident() != owner:
            return
        counts[code] = counts.get(code, 0) + 1
        seen: set[str] = set()
        frame: FrameType | None = sys._getframe(1)
        try:
            while frame is not None and frame is not stop:
                actual = frame.f_code
                label = labels.get(actual)
                if label is None and actual is generic:
                    kind = frame.f_locals.get("kind")
                    label = "clone:" + str(getattr(kind, "__qualname__", "?"))
                if label is not None and label not in seen:
                    seen.add(label)
                    inclusive[label] = inclusive.get(label, 0) + 1
                frame = frame.f_back
        finally:
            del frame

    collecting = gc.isenabled()
    gc.collect()
    gc.disable()
    previous = monitor.register_callback(tool, monitor.events.PY_START, entered)
    try:
        monitor.set_events(tool, monitor.events.PY_START)
        yield counts, inclusive
    finally:
        monitor.set_events(tool, 0)
        monitor.register_callback(tool, monitor.events.PY_START, previous)
        monitor.free_tool_id(tool)
        if collecting:
            gc.enable()


def _hot(counts: dict[CodeType, int], limit: int = 45) -> list[tuple[str, int]]:
    rows = sorted(counts.items(), key=lambda item: (-item[1], item[0].co_qualname))
    return [
        (f"{code.co_filename.rsplit('/', 1)[-1]}:{code.co_firstlineno}:{code.co_qualname}", n)
        for code, n in rows[:limit]
    ]


def _report(name: str, action: Callable[[], None]) -> dict[str, object]:
    action()  # warm-up
    with _measure() as (counts, inclusive):
        action()
    with _measure() as (again, _inclusive_again):
        action()
    return {
        "name": name,
        "total": sum(counts.values()),
        "repeat_total": sum(again.values()),
        "same": counts == again,
        "inclusive": dict(sorted(inclusive.items(), key=lambda item: -item[1])),
        "hot": _hot(counts),
    }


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


def test_measure_per_part_event_costs() -> None:
    world = _captured_world()
    top = _top_action(world)
    marks = _mark_action(world)
    passes = _quality_action(world)
    reports = [_report("book_top", top), _report("mark_frame_3", marks)]
    reports.append(_report("quality_pass", passes))
    timings: dict[str, float | int] = {
        "book_top_us": _timed(top, 200),
        "mark_frame_3_us": _timed(marks, 100),
        "quality_pass_us": _timed(passes, 10),
        "quality_rows": len(world.hub._store.snapshots()),
    }
    for held in (100, 400):
        series_world, series = _series_world(held)
        reports.append(_report(f"series_bar_held_{held}", series))
        timings[f"series_bar_held_{held}_us"] = _timed(series, 10)
        market = series_world.bundle.repository._capture_root().market
        assert market is not None
        timings[f"series_rows_held_{held}"] = len(
            next(iter(market.observations.series.values())).closed
        )
    raise AssertionError("MEASURED " + repr({"timings": timings, "reports": reports}))


def _old_role_forms(roles: tuple[tuple[Any, ...], ...]) -> None:
    """The generator forms of the role check before the C-level rewrite (A/B only)."""
    for _binding, fn, code, home, cells, contents, defaults, kwdefaults, kwitems in roles:
        if (
            type(fn) is not FunctionType
            or fn.__code__ is not code
            or fn.__globals__ is not home
            or fn.__closure__ is not cells
            or len(fn.__closure__ or ()) != len(contents)
            or any(
                c.cell_contents is not v
                for c, v in zip(fn.__closure__ or (), contents, strict=True)
            )
            or fn.__defaults__ is not defaults
            or fn.__kwdefaults__ is not kwdefaults
            or any(type(n) is not str for n in fn.__kwdefaults__ or {})
            or len(fn.__kwdefaults__ or {}) != len(kwitems)
            or any((fn.__kwdefaults__ or {}).get(n) is not v for n, v in kwitems)
        ):
            raise TypeError("old form refused a genuine role")


def _new_role_forms(roles: tuple[tuple[Any, ...], ...]) -> None:
    """The C-level forms of the role check after the rewrite (A/B only)."""
    for _binding, fn, code, home, cells, contents, defaults, kwdefaults, kwitems in roles:
        if (
            type(fn) is not FunctionType
            or fn.__code__ is not code
            or fn.__globals__ is not home
            or fn.__closure__ is not cells
            or len(fn.__closure__ or ()) != len(contents)
            or not all(
                map(
                    int.__eq__,
                    map(id, map(getattr, fn.__closure__ or (), ("cell_contents",) * len(contents))),
                    map(id, contents),
                )
            )
            or fn.__defaults__ is not defaults
            or fn.__kwdefaults__ is not kwdefaults
            or (fn.__kwdefaults__ and any(type(n) is not str for n in fn.__kwdefaults__))
            or len(fn.__kwdefaults__ or {}) != len(kwitems)
            or (kwitems and any((fn.__kwdefaults__ or {}).get(n) is not v for n, v in kwitems))
        ):
            raise TypeError("new form refused a genuine role")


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


def test_measure_role_check_forms_and_row_map_copy_ab() -> None:
    """Same-process A/B of the old and new forms on the actual retained role rows."""
    world = _captured_world()
    operations = quality_parent._require_quality_copy_origin()
    row_roles = _cell(_cell(operations.copy_row, "current"), "roles")[0]
    require_roles = _cell(quality_source._require_quality_pass_update, "operation_roles")
    generic = (None, *_cell(quality_source._clone, "generic_role"))
    groups = {"row_17": row_roles, "require_9": require_roles, "clone_generic_1": (generic,)}
    forms: dict[str, float] = {}
    for name, roles in groups.items():
        _old_role_forms(roles)
        _new_role_forms(roles)
        forms[f"{name}_old_us"] = _best_us(partial(_old_role_forms, roles), 2000)
        forms[f"{name}_new_us"] = _best_us(partial(_new_role_forms, roles), 2000)
    top = _top_action(world)
    top()
    root = world.bundle.repository._capture_root()
    assert root.market is not None
    instruments = root.market.observations.instruments
    assert dict(instruments) == instruments.copy()  # type: ignore[attr-defined]
    rows = {
        "instrument_rows": len(instruments),
        "dict_proxy_us": _best_us(lambda: dict(instruments), 2000),
        "proxy_copy_us": _best_us(instruments.copy, 2000),  # type: ignore[attr-defined]
        "book_top_best_us": _best_us(top, 50),
        "mark_frame_3_best_us": _best_us(_mark_action(world), 20),
    }
    raise AssertionError("MEASURED_AB " + repr({"forms": forms, "rows": rows}))
