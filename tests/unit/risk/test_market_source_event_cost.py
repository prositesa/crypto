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
30 and 113 ms) it copies only the new bar and unpacks the history once. Repair 4 reuses the
exactly equal held instrument and schedule leaves in the terminal copy, takes three exact
shortcuts in the strict typed dispatch and checks every role census one fact at a time at C
level (Docker leg A, Python 3.14.8: per top 884 -> 618 starts, 81 -> 43 typed copies, one
Owned constructor -> none, 26 -> 12 role-check generators). A changed count is a
reviewed cost change, never a grant and never a relaxed guard: every check point still
verifies the live classes and every role once per call.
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
from pathlib import Path
from types import CodeType, FunctionType, MappingProxyType
from typing import TYPE_CHECKING, Any, cast

import pytest

import trader_domain as quality_parent
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.ctl.market_source_support import BTC, native_world
from tests.unit.domain.test_checked_market_copy import _instrument, _schedule
from tests.unit.marketdata.candlekit import candle_of, cheap_bar, make_history_settings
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
from trader.admin.ctl import market_source as bridge
from trader.marketdata.candle_series import unpack_candle
from trader.marketdata.state import ApplyResult, SourceClass
from trader.risk import market_source as owned_source
from trader_domain import market_source as quality_source
from trader_domain.candles import Candle, Timeframe
from trader_domain.contract_family import ContractVenue
from trader_domain.market_models import BookTop
from trader_domain.market_source import OwnedSeries, _SourceFamily
from trader_domain.venues import InstrumentKey

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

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


def _cell(function: object, name: str) -> Any:
    assert type(function) is FunctionType
    assert function.__closure__ is not None
    return function.__closure__[function.__code__.co_freevars.index(name)].cell_contents


def _role_checkers() -> tuple[FunctionType, ...]:
    """Every function whose per-role check was rewritten, read from its actual owner."""
    operations = quality_parent._require_quality_copy_origin()
    return (
        _cell(operations.copy_row, "current"),
        _cell(operations.prepare, "current"),
        vars(quality_source)["_require_quality_pass_update"],
        vars(quality_source)["_clone"],
        vars(bridge)["_quality_operations"],
        vars(owned_source)["_quality_operations"],
    )


def _role_generator_codes() -> frozenset[CodeType]:
    return frozenset(
        const
        for checker in _role_checkers()
        for const in checker.__code__.co_consts
        if type(const) is CodeType and const.co_name == "<genexpr>"
    )


def _summary(counts: dict[CodeType, int]) -> dict[str, int]:
    named = {
        "class_checks": _module_code("_require_checked_market_class"),
        "plan_checks": _module_code("_require_checked_market_plan"),
        "typed": quality_source._typed.__code__,
        "type_hints": typing.get_type_hints.__code__,
        "instrument_constructors": vars(quality_source.OwnedInstrument)["__init__"].__code__,
        "row_key_hashes": vars(InstrumentKey)["__hash__"].__code__,
    }
    summary = {label: 0 if code is None else counts.get(code, 0) for label, code in named.items()}
    summary["role_generators"] = sum(counts.get(code, 0) for code in _role_generator_codes())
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
    # Six live plan checks: the quality origin and the before/after pair of the row pass,
    # once in the admin producer and once in the risk terminal copy. The role generators
    # left are the keyword-default generators of the role checks that have keyword defaults
    # and the remaining per-role checks of the parent and owner quality origins. The two
    # row-key hashes are the held-row lookup of the terminal copy and the changed row itself.
    # The terminal copy reuses the exactly equal held record and leaves (repair 4), so no
    # Owned constructor runs and only the changed leaves take the strict typed copy.
    assert "_require_checked_market_class" not in vars(quality_source)
    assert _summary(first) == {
        "class_checks": 0,
        "plan_checks": 6,
        "typed": 43,
        "type_hints": 0,
        "instrument_constructors": 0,
        "row_key_hashes": 2,
        "role_generators": 12,
    }
    assert sum(first.values()) == 618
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
        "typed": 90,
        "type_hints": 0,
        "instrument_constructors": 0,
        "row_key_hashes": 6,
        "role_generators": 36,
    }
    assert sum(first.values()) == 1687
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
    "leaf-slot": "the original checked market storage is required",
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
def _at_first_update_constructor(
    action: Callable[[], None], kind: type[object] = quality_source._InstrumentUpdate
) -> Iterator[list[str]]:
    """Run ``action`` once, when the first constructor of the update ``kind`` starts.

    That start lies inside one terminal copy, after its before-check and before its
    after-check.
    """
    code = vars(kind)["__init__"].__code__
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


@pytest.mark.parametrize("damage", ["update-slot", "leaf-slot", "snapshot-alias", "field-name"])
def test_replacement_inside_one_event_is_refused_by_the_live_after_check(
    damage: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = _captured_world()
    _drive_row(world, "instrument")
    finance = world.finance()
    kind = quality_source._InstrumentUpdate
    slot = vars(kind)["value"]
    leaf = vars(BookTop)["bid"]
    spec = vars(kind)["__dataclass_fields__"]["value"]
    calls: list[object] = []

    def donor(instance: object) -> object:
        calls.append(instance)
        raise AssertionError("replaced row update getter executed")

    def keep(instance: object, value: object) -> None:
        # The constructor stores through the original slot; only reading is donated.
        slot.__set__(instance, value)

    def keep_leaf(instance: object, value: object) -> None:
        leaf.__set__(instance, value)

    with monkeypatch.context() as patch:

        def damage_now() -> None:
            if damage == "update-slot":
                patch.setattr(kind, "value", property(donor, keep))
            elif damage == "leaf-slot":
                # A leaf slot the held-row reuse reads (repair 4); after its last read.
                patch.setattr(BookTop, "bid", property(donor, keep_leaf))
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
    assert vars(BookTop)["bid"] is leaf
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


# -- the C-level role checks keep every guard's effect ---------------------------------------

ROW_REFUSAL = "the defining row copy function is required"
OPERATION_REFUSAL = "the defining quality copy operation is required"
NESTED_REFUSAL = "the original nested market constructor is required"
ORIGIN_REFUSAL = "QUALITY_COPY_DEFINING_ORIGIN_REQUIRED"
CELL_REFUSALS: dict[str, tuple[type[Exception], str]] = {
    "row": (TypeError, ROW_REFUSAL),
    "quality": (TypeError, "the defining quality copy function is required"),
    "require": (TypeError, OPERATION_REFUSAL),
    "nested": (TypeError, NESTED_REFUSAL),
    "admin": (TypeError, ORIGIN_REFUSAL),
    "risk": (TypeError, ORIGIN_REFUSAL),
}


def _closure_cell(function: object, name: str) -> Any:
    assert type(function) is FunctionType
    assert function.__closure__ is not None
    return function.__closure__[function.__code__.co_freevars.index(name)]


def _role_cell_case(
    check: str, world: NativeWorld, donor: Callable[..., object]
) -> tuple[Callable[[], object], Any, object]:
    """One genuine call through a rewritten role check and a cell that check must cover.

    Each donated value is one an unchecked original would actually use: a called body, the
    builtins object of a frozen constructor, or the destructured origin context.
    """
    operations = quality_parent._require_quality_copy_origin()
    entry = vars(quality_source)["_clone"]
    if check == "row":
        prepared = _prepared_row(world, "instrument")
        return (lambda: operations.copy_row(prepared)), _closure_cell(entry, "original"), donor
    if check == "quality":
        world.hub._publisher.run_pass()
        publication = world.hub._store._quality.publication
        assert publication is not None
        return (lambda: operations.prepare(publication)), _closure_cell(entry, "original"), donor
    if check == "require":
        cell = _closure_cell(operations.copy_row, "current")
        return quality_parent._require_quality_copy_origin, cell, donor
    if check == "nested":
        session = _schedule().selected_sessions[0]
        constructor = vars(quality_source.OwnedSession)["__init__"]
        assert constructor.__code__.co_freevars == ("__dataclass_builtins_object__",)
        donated = type("DonatedBuiltinsObject", (), {"__setattr__": staticmethod(donor)})
        cell = _closure_cell(constructor, "__dataclass_builtins_object__")
        return (lambda: quality_source._clone(session)), cell, donated
    module = bridge if check == "admin" else owned_source
    cell = _closure_cell(vars(quality_parent)["_require_quality_copy_origin"], "context")
    donated = type("DonatedOriginContext", (), {"__iter__": donor, "__getitem__": donor})()
    return vars(module)["_quality_operations"], cell, donated


@pytest.mark.parametrize("check", list(CELL_REFUSALS))
def test_replaced_role_cell_value_is_refused_by_each_rewritten_check_before_use(
    check: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = _captured_world()
    calls: list[object] = []

    def donor(*args: object, **_kwargs: object) -> object:
        calls.append(args)
        raise AssertionError("replaced role closure value used")

    call, cell, donated = _role_cell_case(check, world, donor)
    finance = world.finance()
    retained = cell.cell_contents
    kind, message = CELL_REFUSALS[check]
    error: Exception | None = None
    with monkeypatch.context() as patch:
        patch.setattr(cell, "cell_contents", donated)
        try:
            call()
        except (TypeError, RuntimeError) as caught:
            error = caught
    assert calls == []
    assert type(error) is kind
    assert str(error) == message
    assert cell.cell_contents is retained
    assert call() is not None
    assert world.finance() == finance
    assert calls == []


class _ForeignKey(str):
    """Equal and same-hash as the original keyword name, but not an exact str."""

    __slots__ = ()


@pytest.mark.parametrize("check", ["row", "nested"])
@pytest.mark.parametrize("damage", ["value", "key-type"])
def test_keyword_default_damage_is_refused_by_the_role_checks_that_read_it(
    check: str, damage: str
) -> None:
    world = _captured_world()
    if check == "row":
        operations = quality_parent._require_quality_copy_origin()
        prepared = _prepared_row(world, "instrument")

        def call() -> object:
            return operations.copy_row(prepared)

    else:
        session = _schedule().selected_sessions[0]

        def call() -> object:
            return quality_source._clone(session)

    finance = world.finance()
    hints = vars(quality_source)["get_type_hints"]
    assert hints is typing.get_type_hints
    keywords = hints.__kwdefaults__
    # The one checked role with keyword defaults: its non-empty generators still run.
    assert type(keywords) is dict
    assert keywords
    retained = tuple(keywords.items())
    name, value = retained[0]
    error: TypeError | None = None
    try:
        if damage == "value":
            keywords[name] = object()
        else:
            del keywords[name]
            keywords[_ForeignKey(name)] = value
        assert len(keywords) == len(retained)
        try:
            call()
        except TypeError as caught:
            error = caught
    finally:
        keywords.clear()
        keywords.update(retained)
    assert hints.__kwdefaults__ is keywords
    assert tuple(map(type, keywords)) == tuple(type(key) for key, _ in retained)
    assert all(keywords[key] is item for key, item in retained)
    assert error is not None
    assert str(error) == (ROW_REFUSAL if check == "row" else NESTED_REFUSAL)
    assert call() is not None
    assert world.finance() == finance


def _closure_code_donor(size: int) -> FunctionType:
    """A replacement Code with the target's closure arity; running it records and raises."""
    names = tuple(f"cell{index}" for index in range(size))
    source = (
        "def factory():\n"
        + "".join(f"    {name} = None\n" for name in names)
        + "    def donated(*args, **kwargs):\n"
        + "        held = ("
        + "".join(f"{name}, " for name in names)
        + ")\n"
        + "        _ROW_PASS_CALLBACK_CALLS.append(args)\n"
        + '        raise AssertionError("role checker Code donor executed")\n'
        + "    return donated\n"
    )
    home: dict[str, Any] = {}
    exec(compile(source, "<role-checker-donor>", "exec"), home)  # noqa: S102 - fixed local donor
    donated = home["factory"]()
    assert type(donated) is FunctionType
    assert len(donated.__code__.co_freevars) == size
    return donated


CHECKER_REFUSALS: dict[tuple[str, str], tuple[type[Exception], str]] = {
    ("row-current", "code"): (TypeError, OPERATION_REFUSAL),
    ("quality-current", "code"): (TypeError, OPERATION_REFUSAL),
    ("require", "code"): (RuntimeError, ORIGIN_REFUSAL),
    ("clone-entry", "alias"): (TypeError, ROW_REFUSAL),
    ("clone-entry", "code"): (TypeError, ROW_REFUSAL),
    ("admin-access", "alias"): (TypeError, ORIGIN_REFUSAL),
    ("admin-access", "code"): (TypeError, ORIGIN_REFUSAL),
    # The unchanged risk terminal role fence maps a foreign accessor to no operation.
    ("risk-access", "alias"): (TypeError, "'NoneType' object is not callable"),
    ("risk-access", "code"): (TypeError, "'NoneType' object is not callable"),
}
CHECKER_OWNERS: dict[str, tuple[object, str]] = {
    "clone-entry": (quality_source, "_clone"),
    "admin-access": (bridge, "_quality_operations"),
    "risk-access": (owned_source, "_quality_operations"),
}


@pytest.mark.parametrize(("checker", "damage"), list(CHECKER_REFUSALS))
def test_rewritten_role_checker_alias_or_code_replacement_is_refused_before_donor(
    checker: str, damage: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = _captured_world()
    operations = quality_parent._require_quality_copy_origin()
    prepared = _prepared_row(world, "instrument")
    _drive_row(world, "instrument")
    finance = world.finance()
    owner = CHECKER_OWNERS.get(checker)
    if owner is not None:
        target = vars(owner[0])[owner[1]]
    else:
        target = {
            "row-current": _cell(operations.copy_row, "current"),
            "quality-current": _cell(operations.prepare, "current"),
            "require": vars(quality_source)["_require_quality_pass_update"],
        }[checker]
    assert type(target) is FunctionType
    code = target.__code__
    calls: list[object] = []

    def donor(*args: object, **_kwargs: object) -> object:
        calls.append(args)
        raise AssertionError("role checker alias donor executed")

    def call() -> object:
        if checker in ("row-current", "quality-current", "require"):
            return quality_parent._require_quality_copy_origin()
        if checker == "clone-entry":
            return operations.copy_row(prepared)
        _drive_row(world, "instrument", update_id=101)
        return None

    kind, message = CHECKER_REFUSALS[checker, damage]
    error: Exception | None = None
    with monkeypatch.context() as patch:
        if damage == "alias":
            assert owner is not None
            patch.setattr(owner[0], owner[1], donor)
        else:
            size = len(target.__closure__ or ())
            _taint_row_function_code(patch, target, _closure_code_donor(size), calls)
        try:
            call()
        except (TypeError, RuntimeError) as caught:
            error = caught
    assert calls == []
    assert type(error) is kind
    assert str(error) == message
    assert target.__code__ is code
    if owner is not None:
        assert vars(owner[0])[owner[1]] is target
    if checker.endswith("-access"):
        _assert_aborted_and_recovers(world, finance)
    else:
        assert call() is not None
        assert world.finance() == finance
    assert calls == []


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
SERIES_PASS_REFUSAL = "the defining series pass copy is required"
SERIES_CHECK_REFUSAL = "the defining series pass copy function is required"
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
        "series_copies": quality_source._SERIES_PASS_COPY.__code__,
        "plan_checks": _module_code("_require_checked_market_plan"),
        "typed": quality_source._typed.__code__,
        "type_hints": typing.get_type_hints.__code__,
        "owned_series_constructors": vars(OwnedSeries)["__init__"].__code__,
        "candle_constructors": vars(Candle)["__init__"].__code__,
        "unpacked_bars": unpack_candle.__code__,
    }
    return {label: 0 if code is None else counts.get(code, 0) for label, code in named.items()}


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
    # One terminal copy with its before/after plan checks; 42 strict copies (the scalar fields,
    # the key and the one new bar with its 16 fields); no hint resolution and no OwnedSeries
    # constructor; one unpack of every held bar plus the copy of the new bar.
    assert {held: summary for held, (summary, _total) in measured.items()} == {
        100: {
            "series_copies": 1,
            "plan_checks": 2,
            "typed": 42,
            "type_hints": 0,
            "owned_series_constructors": 0,
            "candle_constructors": 103,
            "unpacked_bars": 102,
        },
        400: {
            "series_copies": 1,
            "plan_checks": 2,
            "typed": 42,
            "type_hints": 0,
            "owned_series_constructors": 0,
            "candle_constructors": 403,
            "unpacked_bars": 402,
        },
    }
    # The totals differ by exactly the 300 extra unpacked bars. The absolute total measured
    # 19117 with this file alone (DIAG-P5COST3-T1-A) and 19195 after the focused leg's earlier
    # files (PRE-P5COST3-c213ff51-A), with the same summary and the same difference; the
    # source of that session offset is not identified, so the total is pinned only here.
    assert measured[400][1] - measured[100][1] == 300 * UNPACK_STARTS_PER_BAR


def _assert_series_recovers(
    world: NativeWorld, finance: tuple[object, ...], held: OwnedSeries, opened: int
) -> None:
    """The refused event installed nothing; the next genuine bar publishes the Store again."""
    store = world.hub._candle_store
    assert store is not None
    assert world.finance() == finance
    assert _series_row(world) is held
    operations = store._source_operations
    assert operations._active == 0
    assert all(slot.pending is None for slot in operations._slots.values())
    assert operations._slots[(_SourceFamily.SERIES, (BTC, SERIES_FRAME.value))].closed
    _add_bar(world, opened)
    row = _series_row(world)
    assert row.closed == store.closed(BTC, SERIES_FRAME)
    assert row.closed[-1].open_time_ms == opened
    assert all(map(operator.is_, row.closed[: len(held.closed)], held.closed))
    assert world.finance() == finance


SERIES_BETWEEN_REFUSALS = {
    "pass-slot": "the original checked market storage is required",
    "series-annotation": "the original checked market annotations are required",
}


@pytest.mark.parametrize("damage", list(SERIES_BETWEEN_REFUSALS))
def test_series_class_replacement_between_two_events_is_refused_before_any_read(
    damage: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    world, opened = _series_world(100)
    length = SERIES_FRAME.milliseconds
    _add_bar(world, opened)  # this event passes every live check; nothing of it is trusted
    finance = world.finance()
    held = _series_row(world)
    calls: list[object] = []
    slot = vars(quality_source._SeriesPassUpdate)["closed"]

    def donor(*args: object, **_kwargs: object) -> object:
        calls.append(args)
        raise AssertionError("replaced series metadata donor executed")

    def keep(instance: object, value: object) -> None:
        # The producer constructor stores through the original slot; only reading is donated.
        slot.__set__(instance, value)

    with monkeypatch.context() as patch:
        if damage == "pass-slot":
            patch.setattr(quality_source._SeriesPassUpdate, "closed", property(donor, keep))
        else:
            patch.setitem(quality_source.OwnedSeries.__annotations__, "closed", object())
        with pytest.raises(TypeError) as caught:
            _add_bar(world, opened + length)
    assert str(caught.value) == SERIES_BETWEEN_REFUSALS[damage]
    assert calls == []
    _assert_series_recovers(world, finance, held, opened + 2 * length)
    assert calls == []


SERIES_INSIDE_REFUSALS = {
    "candle-slot": "the original checked market storage is required",
    "facts-alias": SERIES_CHECK_REFUSAL,
    "field-name": "the original checked market fields are required",
}


@pytest.mark.parametrize("damage", list(SERIES_INSIDE_REFUSALS))
def test_series_replacement_inside_one_copy_is_refused_by_the_live_after_check(
    damage: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    world, opened = _series_world(100)
    length = SERIES_FRAME.milliseconds
    _add_bar(world, opened)
    finance = world.finance()
    held = _series_row(world)
    slot = vars(Candle)["close"]
    spec = vars(OwnedSeries)["__dataclass_fields__"]["closed"]
    calls: list[object] = []

    def donor(instance: object) -> object:
        calls.append(instance)
        raise AssertionError("replaced series getter executed")

    def keep(instance: object, value: object) -> None:
        slot.__set__(instance, value)

    with monkeypatch.context() as patch:

        def damage_now() -> None:
            if damage == "candle-slot":
                patch.setattr(Candle, "close", property(donor, keep))
            elif damage == "facts-alias":
                patch.setattr(quality_source, "SeriesFacts", type("ForeignFacts", (), {}))
            else:
                patch.setattr(spec, "name", "foreign")

        with (
            _at_first_update_constructor(damage_now, quality_source._SeriesUpdate) as callers,
            pytest.raises(TypeError) as caught,
        ):
            _add_bar(world, opened + length)
    assert callers == ["_complete_series_pass_copy.<locals>.copy"]
    assert str(caught.value) == SERIES_INSIDE_REFUSALS[damage]
    assert calls == []
    assert vars(Candle)["close"] is slot
    assert spec.name == "closed"
    _assert_series_recovers(world, finance, held, opened + 2 * length)
    assert calls == []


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


SERIES_ACCESS_REFUSALS = {
    "risk-alias": SERIES_PASS_REFUSAL,
    "domain-alias": SERIES_PASS_REFUSAL,
    "copy-code": SERIES_PASS_REFUSAL,
    "current-code": SERIES_CHECK_REFUSAL,
    "plan-alias": SERIES_CHECK_REFUSAL,
}


@pytest.mark.parametrize("damage", list(SERIES_ACCESS_REFUSALS))
def test_series_copy_alias_code_or_binding_replacement_is_refused_before_donor(
    damage: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    world, opened = _series_world(100)
    length = SERIES_FRAME.milliseconds
    _add_bar(world, opened)
    finance = world.finance()
    held = _series_row(world)
    copy = vars(quality_source)["_SERIES_PASS_COPY"]
    check = _cell(copy, "current")
    codes = (copy.__code__, check.__code__)
    calls: list[object] = []

    def donor(*args: object, **_kwargs: object) -> object:
        calls.append(args)
        raise AssertionError("series copy donor executed")

    with monkeypatch.context() as patch:
        if damage == "risk-alias":
            patch.setattr(owned_source, "_SERIES_PASS_COPY", donor)
        elif damage == "domain-alias":
            patch.setattr(quality_source, "_SERIES_PASS_COPY", donor)
        elif damage == "copy-code":
            size = len(copy.__closure__ or ())
            _taint_row_function_code(patch, copy, _closure_code_donor(size), calls)
        elif damage == "current-code":
            size = len(check.__closure__ or ())
            _taint_row_function_code(patch, check, _closure_code_donor(size), calls)
        else:
            patch.setattr(quality_source, "_require_checked_market_plan", donor)
        with pytest.raises(TypeError) as caught:
            _add_bar(world, opened + length)
    assert str(caught.value) == SERIES_ACCESS_REFUSALS[damage]
    assert calls == []
    assert (copy.__code__, check.__code__) == codes
    assert vars(quality_source)["_SERIES_PASS_COPY"] is copy
    assert vars(owned_source)["_SERIES_PASS_COPY"] is copy
    _assert_series_recovers(world, finance, held, opened + 2 * length)
    assert calls == []


def test_market_source_event_cost_pins_its_subject_constants() -> None:
    assert Timeframe.H1.value == "1h"
