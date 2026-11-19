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
from pathlib import Path
from types import FunctionType
from typing import TYPE_CHECKING, Any, cast

import pytest

import trader_domain as quality_parent
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.ctl.market_source_support import BTC
from tests.unit.domain.test_checked_market_copy import _instrument, _schedule
from tests.unit.marketdata.support import mark_event, receipt_at, tick, top_event
from tests.unit.risk.test_market_source_quality_copy import (
    _captured_world,
    _drive_row,
    _prepared_row,
    _row_helper_code_donor,
    _row_points,
    _taint_row_function_code,
)
from tests.unit.scaffold.test_hypothesis import run_bounded
from trader.marketdata.state import ApplyResult, SourceClass
from trader_domain import market_source as quality_source
from trader_domain.contract_family import ContractVenue
from trader_domain.market_source import _SourceFamily

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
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


# -- the compiled plans keep every guard's effect -------------------------------------------

PLAN_REFUSALS = {
    "copy": "the original checked market constructor is required",
    "nested": "the original nested market constructor is required",
    "row": "the defining row copy function is required",
    "quality": "the defining quality copy function is required",
}
INSIDE_REFUSALS = {
    "update-slot": "the original checked market storage is required",
    "snapshot-alias": "the defining row copy function is required",
    "field-name": "the original checked market fields are required",
}
BETWEEN_REFUSALS = {
    "pass-slot": "the original checked market storage is required",
    "quality-annotation": "the original checked market annotations are required",
}


def _check_point_call(point: str, world: NativeWorld) -> Callable[[], object]:
    """One genuine call through each check point, prepared before any damage."""
    if point == "copy":
        instrument = _instrument()
        return lambda: quality_source._copy_market_value(instrument, quality_source.OwnedInstrument)
    if point == "nested":
        session = _schedule().selected_sessions[0]
        return lambda: quality_source._clone(session)
    if point == "row":
        prepared = _prepared_row(world, "instrument")
        operations = quality_parent._require_quality_copy_origin()
        return lambda: operations.copy_row(prepared)
    assert point == "quality"
    return cast("Callable[[], object]", quality_parent._require_quality_copy_origin)


@pytest.mark.parametrize("point", ["copy", "nested", "row", "quality"])
@pytest.mark.parametrize("damage", ["alias", "code"])
def test_plan_checker_alias_or_code_replacement_refuses_every_check_point_before_donor(
    point: str, damage: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = _captured_world()
    finance = world.finance()
    call = _check_point_call(point, world)
    checker = vars(quality_source)["_require_checked_market_plan"]
    assert type(checker) is FunctionType
    code = checker.__code__
    calls: list[object] = []

    def donor(*args: object, **_kwargs: object) -> object:
        calls.append(args)
        raise AssertionError("plan checker donor executed")

    error: TypeError | None = None
    with monkeypatch.context() as patch:
        if damage == "alias":
            patch.setattr(quality_source, "_require_checked_market_plan", donor)
        else:
            _taint_row_function_code(patch, checker, _row_helper_code_donor, calls)
        try:
            call()
        except TypeError as caught:
            error = caught
    assert calls == []
    assert error is not None
    assert str(error) == PLAN_REFUSALS[point]
    assert vars(quality_source)["_require_checked_market_plan"] is checker
    assert checker.__code__ is code
    assert call() is not None
    assert world.finance() == finance


@contextmanager
def _at_first_update_constructor(action: Callable[[], None]) -> Iterator[list[str]]:
    """Run ``action`` once, when the first _InstrumentUpdate constructor starts.

    That start lies inside one row copy, after its before-check and before its after-check.
    """
    code = vars(quality_source._InstrumentUpdate)["__init__"].__code__
    monitor = sys.monitoring
    owner = get_ident()
    callers: list[str] = []
    tool = next((value for value in range(5, -1, -1) if monitor.get_tool(value) is None), None)
    assert tool is not None
    monitor.use_tool_id(tool, MONITOR_NAME)
    assert monitor.get_events(tool) == 0

    def entered(actual: CodeType, _offset: int) -> None:
        if actual is code and get_ident() == owner and not callers:
            started, caller = sys._getframe(1), sys._getframe(2)
            try:
                callers.append(
                    caller.f_code.co_qualname if started.f_code is code else "UNEXPECTED_FRAME"
                )
            finally:
                del started, caller
            action()

    previous = monitor.register_callback(tool, monitor.events.PY_START, entered)
    try:
        monitor.set_local_events(tool, code, monitor.events.PY_START)
        yield callers
    finally:
        monitor.set_local_events(tool, code, 0)
        monitor.register_callback(tool, monitor.events.PY_START, previous)
        monitor.free_tool_id(tool)
    assert monitor.get_tool(tool) is None


def _assert_aborted_and_recovers(world: NativeWorld, finance: tuple[object, ...]) -> None:
    store = world.hub._store
    assert world.finance() == finance
    assert store._source_operations._active == 0
    assert all(slot.pending is None for slot in store._source_operations._slots.values())
    assert store._source_operations._slots[(_SourceFamily.INSTRUMENT, (BTC,))].closed
    _drive_row(world, "instrument", update_id=102)
    point, _detached, _stored = _row_points(world, "instrument")
    top = cast("Any", point).snapshot.top
    assert top is not None
    assert top.update_id == 102
    assert world.finance() == finance


@pytest.mark.parametrize("damage", ["update-slot", "snapshot-alias", "field-name"])
def test_replacement_inside_one_event_is_refused_by_the_live_after_check(
    damage: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = _captured_world()
    _drive_row(world, "instrument")
    finance = world.finance()
    kind = quality_source._InstrumentUpdate
    slot = vars(kind)["value"]
    spec = vars(kind)["__dataclass_fields__"]["value"]
    calls: list[object] = []

    def donor(instance: object) -> object:
        calls.append(instance)
        raise AssertionError("replaced row update getter executed")

    def keep(instance: object, value: object) -> None:
        # The constructor stores through the original slot; only reading is donated.
        slot.__set__(instance, value)

    with monkeypatch.context() as patch:

        def damage_now() -> None:
            if damage == "update-slot":
                patch.setattr(kind, "value", property(donor, keep))
            elif damage == "snapshot-alias":
                patch.setattr(quality_source, "SymbolSnapshot", type("ForeignSnapshot", (), {}))
            else:
                patch.setattr(spec, "name", "foreign")

        with (
            _at_first_update_constructor(damage_now) as callers,
            pytest.raises(TypeError) as caught,
        ):
            _drive_row(world, "instrument", update_id=101)
    assert callers == ["_copy_instrument_pass"]
    assert str(caught.value) == INSIDE_REFUSALS[damage]
    assert calls == []
    assert vars(kind)["value"] is slot
    assert spec.name == "value"
    _assert_aborted_and_recovers(world, finance)
    assert calls == []


@pytest.mark.parametrize("damage", ["pass-slot", "quality-annotation"])
def test_replacement_between_two_events_is_refused_at_the_next_event_first_check(
    damage: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = _captured_world()
    # The first event passes every live check and publishes; nothing of it is retained.
    _drive_row(world, "instrument")
    finance = world.finance()
    calls: list[object] = []

    def donor(*args: object, **_kwargs: object) -> object:
        calls.append(args)
        raise AssertionError("replaced metadata donor executed")

    with monkeypatch.context() as patch:
        if damage == "pass-slot":
            patch.setattr(quality_source._InstrumentPassUpdate, "snapshot", property(donor))
        else:
            annotations = quality_source._QualityPassUpdate.__annotations__
            patch.setitem(annotations, "publication", object())
        with pytest.raises(TypeError) as caught:
            _drive_row(world, "instrument", update_id=101)
    assert str(caught.value) == BETWEEN_REFUSALS[damage]
    assert calls == []
    _assert_aborted_and_recovers(world, finance)
    assert calls == []


_COLD_DELETED_ATTRIBUTE = r"""
import sys
import trader_domain as parent
from tests.unit.domain.test_checked_market_copy import _instrument, _schedule
from tests.unit.risk.test_market_source_quality_copy import _captured_world, _prepared_row
from trader_domain import market_source as source
point = sys.argv[1]
if point == "copy":
    kind, value = source.OwnedInstrument, _instrument()
    def call():
        return source._copy_market_value(value, kind)
elif point == "nested":
    kind, value = source.OwnedSession, _schedule().selected_sessions[0]
    def call():
        return source._clone(value)
elif point == "row":
    kind = source._InstrumentPassUpdate
    prepared = _prepared_row(_captured_world(), "instrument")
    operations = parent._require_quality_copy_origin()
    def call():
        return operations.copy_row(prepared)
else:
    assert point == "quality"
    kind = source._QualityPassUpdate
    call = parent._require_quality_copy_origin
assert call() is not None
retained = vars(kind)["__match_args__"]
caught = None
del kind.__match_args__
try:
    try:
        call()
    except BaseException as error:
        caught = error
finally:
    kind.__match_args__ = retained
# The same TypeError family as before the plans: never a KeyError or another lookup error.
assert type(caught) is TypeError, repr(caught)
assert str(caught) == "the original checked market storage is required", str(caught)
assert vars(kind)["__match_args__"] is retained
assert call() is not None
print("DELETED_CLASS_ATTRIBUTE_REFUSED_AND_RESTORED")
"""


@pytest.mark.parametrize("point", ["copy", "nested", "row", "quality"])
def test_deleted_class_attribute_raises_the_same_type_error_family(point: str) -> None:
    # A deletion moves the restored key to the end of the class namespace, so it runs in its
    # own bounded process and never reorders a namespace another test captures.
    root = Path(__file__).resolve().parents[3]
    bootstrap = "import sys; sys.path[:0] = " + repr([str(root / "src"), str(root)]) + "; "
    result = run_bounded(
        [sys.executable, "-I", "-B", "-c", bootstrap + _COLD_DELETED_ATTRIBUTE, point],
        cwd=root,
        env=None,
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout == "DELETED_CLASS_ATTRIBUTE_REFUSED_AND_RESTORED\n"
    assert result.stderr == ""
