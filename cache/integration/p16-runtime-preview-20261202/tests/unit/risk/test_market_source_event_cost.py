"""Deterministic per-event cost of applied market rows, not latency or ENTRY acceptance.

Monitoring only counts original synchronous Code entries on the owner thread; it supplies
no publication, completion, Clock, Source owner or permission. The pinned literals are the
measured counts of this source (Docker leg A, Python 3.14.8; before the compiled plans
DIAG-P5COST-MEASURE0-A: 32 class checks and 2443 starts per top; after them
DIAG-P5COST-MEASURE2-A: 1563 starts, 651 of them role-check generators, and 131 row-key
hashes per top; after the C-level role checks and the proxy row copy
DIAG-P5COST-MEASURE4-A: 26 role-check generators and one row-key hash per top, with the
parent quality-origin check kept in its original text). A new series bar (wall time,
DIAG-P5COST3-WALL1-A: 86 ms at 400 held 1h bars, 615 ms at the full 2994-bar 15m capacity)
built two full strict copies of the history and unpacked it five times; after the series pass
copy (DIAG-P5COST3-P1-A: 50 and 263 ms) and the packed observation image (DIAG-P5COST3-P2-A:
30 and 113 ms) it copies only the new bar and unpacks the history once. The in-process
self-tamper fences (compiled class plans, role checks, the quality-copy origin and the nested
clone wrapper) were cancelled by the user decision SIMPLIFY-SELF-TAMPER-FENCES-20261119
(slice W1-S01): no plan check and no role-check generator runs per event any more. Under the
coordinator decision OQ1 (slice W1-S01b, validate once) the terminal no longer copies or
re-validates frozen values: _typed checks each owned field's own declared type once and returns
the same value; the single construction of each owned row and the bar reuse stay.
A changed count is a reviewed cost change, never a grant and never a relaxed guard.
"""

from __future__ import annotations

import gc
import operator
import sys
import typing
from _thread import get_ident
from contextlib import contextmanager
from dataclasses import fields
from decimal import Decimal
from types import CodeType, MappingProxyType
from typing import TYPE_CHECKING, Any

import pytest

from tests.unit.ctl.market_source_support import BTC, native_world
from tests.unit.marketdata.candlekit import candle_of, cheap_bar, make_history_settings
from tests.unit.marketdata.support import mark_event, receipt_at, tick, top_event
from tests.unit.risk.test_market_source_quality_copy import _captured_world, _drive_row
from trader.marketdata.candle_series import unpack_candle
from trader.marketdata.state import ApplyResult, SourceClass
from trader.risk import market_source as owned_source
from trader_domain import market_source as quality_source
from trader_domain.candles import Candle, Timeframe
from trader_domain.contract_family import ContractVenue
from trader_domain.market_source import OwnedSeries
from trader_domain.venues import InstrumentKey

if TYPE_CHECKING:
    from collections.abc import Iterator

    from tests.unit.ctl.market_source_support import NativeWorld


MONITOR_NAME = "market-source-event-cost"
ARRAY_SYMBOLS = 3
# Code starts of one applied top and of one three-symbol mark frame after validate once
# Historical DIAG-S01B-98098643-A counted 145 and 427 (535/1603 with strict copies;
# 884/2647 with the cancelled fences). Actual c1af B33 now counts 146 and 430:
# the invalidation dispatch in _publish adds one generator start per completed
# instrument row, one per top and three per array. All typed/copy/hash counts stay.
# This is a deterministic source-count update, not an isolated timing gain.
TOP_STARTS = 146
MARK_STARTS = 430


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


def _summary(counts: dict[CodeType, int]) -> dict[str, int]:
    named = {
        "typed": quality_source._typed.__code__,
        "type_hints": typing.get_type_hints.__code__,
        "instrument_constructors": vars(quality_source.OwnedInstrument)["__init__"].__code__,
        "row_key_hashes": vars(InstrumentKey)["__hash__"].__code__,
    }
    summary = {label: counts.get(code, 0) for label, code in named.items()}
    summary["starts"] = sum(counts.values())
    return summary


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
    # One construction of the changed instrument row with its own field checks (12 _typed
    # calls, none recursing into the snapshot; 81 with the strict copy) and one row-key hash
    # for the changed row itself; no fence runs.
    assert _summary(first) == {
        "typed": 12,
        "type_hints": 0,
        "instrument_constructors": 1,
        "row_key_hashes": 1,
        "starts": TOP_STARTS,
    }
    assert world.finance() == finance


def test_mark_array_frame_cost_is_one_check_set_per_applied_symbol() -> None:
    world = _captured_world()
    finance = world.finance()
    symbols = _array_symbols(world)
    _applied_marks(world, symbols)
    first = _applied_marks(world, symbols)
    second = _applied_marks(world, symbols)
    assert first == second
    # One owned row construction per applied symbol (36 _typed calls; 249 with the copy).
    assert _summary(first) == {
        "typed": 36,
        "type_hints": 0,
        "instrument_constructors": 3,
        "row_key_hashes": 3,
        "starts": MARK_STARTS,
    }
    assert world.finance() == finance


def test_row_map_copy_keeps_exact_rows_and_order_in_a_fresh_plain_dict() -> None:
    world = _captured_world()
    _drive_row(world, "instrument")

    def instruments() -> Any:
        root = world.bundle.repository._capture_root()
        assert root.market is not None
        return root.market.observations.instruments

    before = instruments()
    _drive_row(world, "instrument", update_id=101)
    after = instruments()
    key = InstrumentKey(ContractVenue.USD_M, BTC)
    assert type(before) is MappingProxyType
    assert type(after) is MappingProxyType
    assert type(after.copy()) is dict
    assert after is not before
    assert list(after) == list(before)
    assert all(after[item] is before[item] for item in before if item != key)
    assert after[key] is not before[key]
    # The reducer itself: removal drops only its key, a plain mapping keeps the generic
    # rebuild, and neither the proxy's map nor the plain argument is ever mutated.
    image = tuple(before.items())
    removed = owned_source._row_change(before, key, None)
    assert type(removed) is MappingProxyType
    assert list(removed) == [item for item in before if item != key]
    assert tuple(before.items()) == image
    plain = dict(before)
    replaced = owned_source._row_change(plain, key, after[key])
    assert type(replaced) is MappingProxyType
    assert type(replaced.copy()) is dict
    assert replaced[key] is after[key]
    assert list(replaced) == list(before)
    assert tuple(plain.items()) == image


# -- the series pass: one terminal copy of the new bar, one unpack of the history ------------

SERIES_FRAME = Timeframe.H1
SERIES_HELD = (100, 400)
# Code starts of one producer unpack of one held bar: candle_at, unpack_candle and the
# validating Candle constructor (measured, DIAG-P5COST3-T1-A).
UNPACK_STARTS_PER_BAR = 30


def _bar(opened: int) -> Candle:
    return candle_of(cheap_bar(SERIES_FRAME, opened), SERIES_FRAME, symbol=BTC)


def _series_world(held: int) -> tuple[NativeWorld, int]:
    """A genuine native world holding ``held`` closed 1h bars; returns the next open time."""
    world = native_world(history=make_history_settings())
    world.load()
    world.hub.watch((BTC,))
    store = world.hub._candle_store
    assert store is not None
    length = SERIES_FRAME.milliseconds
    newest = world.clock.now_utc_ns() // 1_000_000 // length * length - 60 * length
    first = newest - (held - 1) * length
    store.add_history(
        BTC, SERIES_FRAME, tuple(_bar(opened) for opened in range(first, newest + 1, length))
    )
    assert store.count(BTC, SERIES_FRAME) == held
    return world, newest + length


def _series_row(world: NativeWorld) -> OwnedSeries:
    store = world.hub._candle_store
    assert store is not None
    segment = store.venue_of(BTC)
    assert segment is not None
    market = world.bundle.repository._capture_root().market
    assert market is not None
    row = market.observations.series[InstrumentKey(segment, BTC), SERIES_FRAME]
    assert type(row) is OwnedSeries
    return row


def _add_bar(world: NativeWorld, opened: int) -> None:
    store = world.hub._candle_store
    assert store is not None
    store.add_history(BTC, SERIES_FRAME, (_bar(opened),))


def _counted_bar(world: NativeWorld, opened: int) -> dict[CodeType, int]:
    store = world.hub._candle_store
    assert store is not None
    bar = _bar(opened)
    before = world.bundle.repository._capture_root()
    with _count_entries() as counts:
        store.add_history(BTC, SERIES_FRAME, (bar,))
    assert world.bundle.repository._capture_root() is not before
    return counts


def _bar_values(bar: Candle) -> dict[str, Any]:
    return {item.name: getattr(bar, item.name) for item in fields(Candle)}


def _bar_texts(bar: Candle) -> tuple[str, ...]:
    """Every field as text: equal texts include equal Decimal exponents."""
    return tuple(map(str, _bar_values(bar).values()))


def _series_summary(counts: dict[CodeType, int]) -> dict[str, int]:
    named = {
        "series_copies": quality_source._copy_series_pass.__code__,
        "typed": quality_source._typed.__code__,
        "type_hints": typing.get_type_hints.__code__,
        "owned_series_constructors": vars(OwnedSeries)["__init__"].__code__,
        "candle_constructors": vars(Candle)["__init__"].__code__,
        "unpacked_bars": unpack_candle.__code__,
    }
    return {label: counts.get(code, 0) for label, code in named.items()}


def test_one_series_bar_copies_only_its_new_bar_and_unpacks_the_history_once() -> None:
    # Before (DIAG-P5COST3-WALL1-A): each new bar built two full strict copies of the whole
    # history and unpacked it five times. Now the terminal copies only the new bar, reuses
    # every exactly equal owned bar, and the only unpack is the producer read: the copy and
    # check counts no longer grow with the held history; the unpack grows by one bar each.
    measured: dict[int, tuple[dict[str, int], int]] = {}
    length = SERIES_FRAME.milliseconds
    for held in SERIES_HELD:
        world, opened = _series_world(held)
        finance = world.finance()
        _add_bar(world, opened)  # the first bar after the history primes lazy caches
        before = _series_row(world)
        first = _counted_bar(world, opened + length)
        middle = _series_row(world)
        second = _counted_bar(world, opened + 2 * length)
        after = _series_row(world)
        # The only work that grows with the held history is the one producer unpack.
        grown = _series_summary(first)
        grown["candle_constructors"] += 1
        grown["unpacked_bars"] += 1
        assert _series_summary(second) == grown
        assert sum(second.values()) - sum(first.values()) == UNPACK_STARTS_PER_BAR
        store = world.hub._candle_store
        assert store is not None
        current = store.closed(BTC, SERIES_FRAME)
        assert after.closed == current
        assert list(map(_bar_texts, after.closed)) == list(map(_bar_texts, current))
        assert len(after.closed) == len(middle.closed) + 1 == held + 3
        # Every held bar is the identical already-owned object; only the new bar is new.
        assert all(map(operator.is_, after.closed[:-1], middle.closed))
        assert all(map(operator.is_, middle.closed[:-1], before.closed))
        assert all(bar is not after.closed[-1] for bar in current)
        measured[held] = (_series_summary(first), sum(first.values()))
        assert world.finance() == finance
    # One terminal series pass; 16 declared type checks (the scalar fields, the key and the
    # one new bar, none recursing into a value; 42 strict copies before validate once); no hint
    # resolution and no OwnedSeries constructor; one unpack of every held bar and no copy of
    # the new bar (measured, DIAG-S01B-98098643-A).
    assert {held: summary for held, (summary, _total) in measured.items()} == {
        100: {
            "series_copies": 1,
            "typed": 16,
            "type_hints": 0,
            "owned_series_constructors": 0,
            "candle_constructors": 102,
            "unpacked_bars": 102,
        },
        400: {
            "series_copies": 1,
            "typed": 16,
            "type_hints": 0,
            "owned_series_constructors": 0,
            "candle_constructors": 402,
            "unpacked_bars": 402,
        },
    }
    # The totals differ by exactly the 300 extra unpacked bars. The absolute total measured
    # 19117 with this file alone (DIAG-P5COST3-T1-A) and 19195 after the focused leg's earlier
    # files (PRE-P5COST3-c213ff51-A), with the same summary and the same difference; the
    # source of that session offset is not identified, so the total is pinned only here.
    assert measured[400][1] - measured[100][1] == 300 * UNPACK_STARTS_PER_BAR


_FOREIGN_BAR_READS: list[str] = []


class _ForeignCandle(Candle):
    """An equal-valued Candle subclass: never an exact original bar, never read once armed."""

    __slots__ = ()
    armed = False

    def __getattribute__(self, name: str) -> Any:
        if type(self).armed:
            _FOREIGN_BAR_READS.append(name)
            raise AssertionError("a foreign held bar was read")
        return super().__getattribute__(name)


@pytest.mark.parametrize("damage", ["value", "exponent", "subclass"])
def test_a_tampered_held_bar_is_never_reused_and_never_reaches_the_new_root(
    damage: str,
) -> None:
    world, opened = _series_world(100)
    length = SERIES_FRAME.milliseconds
    _add_bar(world, opened)
    finance = world.finance()
    held = _series_row(world)
    retained = held.closed
    index = 10
    values = _bar_values(retained[index])
    if damage == "value":
        foreign: Candle = Candle(**{**values, "volume": values["volume"] + 1})
    elif damage == "exponent":
        close = values["close"]
        widened = close.quantize(Decimal(1).scaleb(close.as_tuple().exponent - 1))
        assert widened == close
        assert str(widened) != str(close)
        foreign = Candle(**{**values, "close": widened})
    else:
        foreign = _ForeignCandle(**values)
    # Tamper the held owned row itself (a frozen slot written past its guard).
    object.__setattr__(held, "closed", (*retained[:index], foreign, *retained[index + 1 :]))
    _FOREIGN_BAR_READS.clear()
    _ForeignCandle.armed = True
    try:
        _add_bar(world, opened + length)
    finally:
        _ForeignCandle.armed = False
        object.__setattr__(held, "closed", retained)
    assert _FOREIGN_BAR_READS == []
    store = world.hub._candle_store
    assert store is not None
    current = store.closed(BTC, SERIES_FRAME)
    row = _series_row(world)
    assert row is not held
    assert row.closed == current
    assert all(bar is not foreign for bar in row.closed)
    assert type(row.closed[index]) is Candle
    assert str(row.closed[index].close) == str(current[index].close)
    assert str(row.closed[index].volume) == str(current[index].volume)
    if damage == "subclass":
        # A foreign element makes no held bar reusable at all: every bar is a fresh copy.
        assert all(bar is not kept for bar, kept in zip(row.closed, retained, strict=False))
    else:
        assert row.closed[index] is not retained[index]
        assert all(
            row.closed[item] is retained[item] for item in range(len(retained)) if item != index
        )
    assert world.finance() == finance


def test_market_source_event_cost_pins_its_subject_constants() -> None:
    assert Timeframe.H1.value == "1h"
