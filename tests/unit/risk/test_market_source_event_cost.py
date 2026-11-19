"""Deterministic per-event cost of applied market rows, not latency or ENTRY acceptance.

Monitoring only counts original synchronous Code entries on the owner thread; it supplies
no publication, completion, Clock, Source owner or permission. The pinned literals are the
measured counts of this source (Docker leg A, Python 3.14.8; before the compiled plans
DIAG-P5COST-MEASURE0-A: 32 class checks and 2443 starts per top; after them
DIAG-P5COST-MEASURE2-A: 651 role-check generator starts and 131 row-key hashes per top;
after the C-level role checks and the proxy row copy DIAG-P5COST-MEASURE4-A). A changed
count is a reviewed cost change, never a grant and never a relaxed guard: every check point
still verifies the live classes and every role once per call.
"""

from __future__ import annotations

import gc
import sys
import typing
from _thread import get_ident
from contextlib import contextmanager
from pathlib import Path
from types import CodeType, FunctionType, MappingProxyType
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
from trader.admin.ctl import market_source as bridge
from trader.marketdata.state import ApplyResult, SourceClass
from trader.risk import market_source as owned_source
from trader_domain import market_source as quality_source
from trader_domain.contract_family import ContractVenue
from trader_domain.market_source import _SourceFamily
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
        vars(quality_parent)["_quality_copy_check_role"],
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
    # left are the binding fences and the keyword-default generators of the one role that
    # has keyword defaults (get_type_hints); one row-key hash is the changed row itself.
    assert "_require_checked_market_class" not in vars(quality_source)
    assert _summary(first) == {
        "class_checks": 0,
        "plan_checks": 6,
        "typed": 81,
        "type_hints": 0,
        "instrument_constructors": 1,
        "row_key_hashes": 1,
        "role_generators": 22,
    }
    assert sum(first.values()) <= 770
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
        "row_key_hashes": 3,
        "role_generators": 66,
    }
    assert sum(first.values()) <= 2350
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
    "parent": (RuntimeError, ORIGIN_REFUSAL),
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
    if check == "parent":
        cell = _closure_cell(vars(quality_source)["_require_quality_pass_update"], "current")
        return quality_parent._require_quality_copy_origin, cell, donor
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
    ("parent-check", "alias"): (TypeError, ORIGIN_REFUSAL),
    ("parent-check", "code"): (TypeError, ORIGIN_REFUSAL),
    ("admin-access", "alias"): (TypeError, ORIGIN_REFUSAL),
    ("admin-access", "code"): (TypeError, ORIGIN_REFUSAL),
    # The unchanged risk terminal role fence maps a foreign accessor to no operation.
    ("risk-access", "alias"): (TypeError, "'NoneType' object is not callable"),
    ("risk-access", "code"): (TypeError, "'NoneType' object is not callable"),
}
CHECKER_OWNERS: dict[str, tuple[object, str]] = {
    "clone-entry": (quality_source, "_clone"),
    "parent-check": (quality_parent, "_quality_copy_check_role"),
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
        if checker == "parent-check":
            return bridge._quality_operations()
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
