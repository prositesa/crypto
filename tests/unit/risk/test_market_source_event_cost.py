"""Deterministic per-event cost of applied market rows, not latency or ENTRY acceptance.

Monitoring only counts original synchronous Code entries on the owner thread; it supplies
no publication, completion, Clock, Source owner or permission. The pinned literals are the
measured counts of this source (Docker leg A, Python 3.14.8; before the compiled plans
DIAG-P5COST-MEASURE0-A: 32 class checks and 2443 starts per top, after them
DIAG-P5COST-MEASURE1-A). A changed count is a reviewed cost change, never a grant and never
a relaxed guard: every check point still verifies the live classes once per call.
"""

from __future__ import annotations

import gc
import sys
import typing
from _thread import get_ident
from contextlib import contextmanager
from typing import TYPE_CHECKING

from tests.unit.marketdata.support import mark_event, receipt_at, tick, top_event
from tests.unit.risk.test_market_source_quality_copy import _captured_world
from trader.marketdata.state import ApplyResult, SourceClass
from trader_domain import market_source as quality_source
from trader_domain.contract_family import ContractVenue

if TYPE_CHECKING:
    from collections.abc import Iterator
    from types import CodeType

    from tests.unit.ctl.market_source_support import NativeWorld


MONITOR_NAME = "market-source-event-cost"
ARRAY_SYMBOLS = 3


@contextmanager
def _count_entries() -> Iterator[dict[CodeType, int]]:
    """Count every Code start on the owner thread; the collector stays off for the window."""
    monitor = sys.monitoring
    owner = get_ident()
    counts: dict[CodeType, int] = {}
    tool = next((value for value in range(5, -1, -1) if monitor.get_tool(value) is None), None)
    assert tool is not None
    monitor.use_tool_id(tool, MONITOR_NAME)
    assert monitor.get_events(tool) == 0

    def entered(code: CodeType, _offset: int) -> None:
        if get_ident() == owner:
            counts[code] = counts.get(code, 0) + 1

    collecting = gc.isenabled()
    gc.collect()
    gc.disable()
    previous = monitor.register_callback(tool, monitor.events.PY_START, entered)
    try:
        monitor.set_events(tool, monitor.events.PY_START)
        yield counts
    finally:
        monitor.set_events(tool, 0)
        monitor.register_callback(tool, monitor.events.PY_START, previous)
        monitor.free_tool_id(tool)
        if collecting:
            gc.enable()
    assert monitor.get_tool(tool) is None


def _module_code(name: str) -> CodeType | None:
    function = vars(quality_source).get(name)
    return None if function is None else function.__code__


def _summary(counts: dict[CodeType, int]) -> dict[str, int]:
    named = {
        "class_checks": _module_code("_require_checked_market_class"),
        "plan_checks": _module_code("_require_checked_market_plan"),
        "typed": quality_source._typed.__code__,
        "type_hints": typing.get_type_hints.__code__,
        "instrument_constructors": vars(quality_source.OwnedInstrument)["__init__"].__code__,
    }
    return {label: 0 if code is None else counts.get(code, 0) for label, code in named.items()}


def _applied_top(world: NativeWorld, update_id: int) -> dict[CodeType, int]:
    store = world.hub._store
    event = top_event(update_id=update_id, event_ms=world.clock.now_utc_ns() // 1_000_000)
    receipt = receipt_at(world.clock)
    before = world.bundle.repository._capture_root()
    with _count_entries() as counts:
        result = store.apply_book_top(
            event, receipt, source_class=SourceClass.REALTIME, connection="row-test"
        )
    assert result is ApplyResult.APPLIED
    assert world.bundle.repository._capture_root() is not before
    return counts


def _array_symbols(world: NativeWorld) -> tuple[str, ...]:
    listed = sorted(
        snapshot.record.symbol
        for snapshot in world.hub._store.snapshots()
        if snapshot.record.venue is ContractVenue.USD_M
    )
    assert len(listed) >= ARRAY_SYMBOLS
    return tuple(listed[:ARRAY_SYMBOLS])


def _applied_marks(world: NativeWorld, symbols: tuple[str, ...]) -> dict[CodeType, int]:
    store = world.hub._store
    now_ms = world.clock.now_utc_ns() // 1_000_000
    event = mark_event(*(tick(symbol, event_ms=now_ms) for symbol in symbols))
    receipt = receipt_at(world.clock)
    before = world.bundle.repository._capture_root()
    with _count_entries() as counts:
        result = store.apply_mark(event, receipt, connection="row-test")
    assert result.applied == len(symbols)
    assert (result.ghosts, result.venue_mismatches, result.overage, result.regressions) == (
        0,
        0,
        0,
        0,
    )
    assert world.bundle.repository._capture_root() is not before
    return counts


def test_one_applied_book_top_has_pinned_deterministic_check_and_copy_costs() -> None:
    world = _captured_world()
    finance = world.finance()
    # The first genuine top primes lazy caches; the next two are the measured events.
    _applied_top(world, 100)
    first = _applied_top(world, 101)
    second = _applied_top(world, 102)
    assert first == second
    # Six live plan checks: the quality origin and the before/after pair of the row pass,
    # once in the admin producer and once in the risk terminal copy.
    assert "_require_checked_market_class" not in vars(quality_source)
    assert _summary(first) == {
        "class_checks": 0,
        "plan_checks": 6,
        "typed": 81,
        "type_hints": 0,
        "instrument_constructors": 1,
    }
    assert sum(first.values()) <= 1525
    assert world.finance() == finance


def test_mark_array_frame_cost_is_one_check_set_per_applied_symbol() -> None:
    world = _captured_world()
    finance = world.finance()
    symbols = _array_symbols(world)
    _applied_marks(world, symbols)
    first = _applied_marks(world, symbols)
    second = _applied_marks(world, symbols)
    assert first == second
    # Six live plan checks per applied symbol: no frame-level sharing of any check.
    assert _summary(first) == {
        "class_checks": 0,
        "plan_checks": 18,
        "typed": 249,
        "type_hints": 0,
        "instrument_constructors": 3,
    }
    assert sum(first.values()) <= 4561
    assert world.finance() == finance
