"""BT6/BT10 point-in-time filter snapshot history over SYNTHETIC FilterSnapshot events.

Every snapshot is synthetic DATA built through the original FilterSnapshot/InstrumentSpec
validators; none is a captured exchangeInfo row. No network or clock is used; the only file read
is the module's own source for the L0 purity control.
"""

import ast
import random
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path

import pytest

from tests.unit.lab import FAMILY, KEY, make_epoch, make_filters
from trader_domain import filter_history as history_module
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.data_manifest import InstrumentEpoch
from trader_domain.exchange_models import InstrumentSpec
from trader_domain.filter_history import (
    FilterHistory,
    FilterHistoryCode,
    FilterHistoryError,
    FilterLookup,
    build_filter_history,
)
from trader_domain.lab_vocab import LabLabel
from trader_domain.replay_events import FilterSnapshot, parse_event
from trader_domain.venues import InstrumentKey

EPOCH = "epoch-1"
LAG = 50
"""exchange_ns precedes available_ns by LAG, so an exchange-time lookup differs."""
T1, T2, T3 = 1_000, 2_000, 3_000
TIMES = (T1, T2, T3)
TICKS = ("0.01", "0.1", "1")
SOURCE = Path(history_module.__file__).read_text(encoding="utf-8")
PURE_IMPORTS = frozenset(
    {
        "bisect",
        "dataclasses",
        "enum",
        "itertools",
        "typing",
        "pydantic",
        "trader_domain.contract_family",
        "trader_domain.data_manifest",
        "trader_domain.lab_vocab",
        "trader_domain.replay_events",
        "trader_domain.venues",
    }
)
BANNED_CALLS = frozenset(
    {
        "open",
        "print",
        "input",
        "hash",
        "id",
        "float",
        "round",
        "eval",
        "exec",
        "__import__",
    }
)


CONFLICTS = (("tick_size", "0.1"), ("step_size", "0.01"), ("min_notional", "100"))
"""One numerically different filter each, against make_filters (0.01 tick, 0.001 step, 5)."""


def _filters(
    tick: str, symbol: str = "BTCUSDT", changes: tuple[tuple[str, str], ...] = ()
) -> InstrumentSpec:
    values = make_filters().model_dump(mode="python")
    values["tick_size"] = Decimal(tick)
    values["symbol"] = symbol
    for name, text in changes:
        values[name] = Decimal(text)
    return InstrumentSpec.model_validate(values)


def _snapshot(
    available_ns: int,
    tick: str,
    *,
    seq: int = 0,
    key: InstrumentKey = KEY,
    epoch_id: str = EPOCH,
    family: ContractFamily = FAMILY,
    changes: tuple[tuple[str, str], ...] = (),
) -> FilterSnapshot:
    return FilterSnapshot(
        exchange_ns=available_ns - LAG,
        available_ns=available_ns,
        key=key,
        family=family,
        epoch_id=epoch_id,
        source_ref=f"synthetic snapshot {available_ns}/{seq}",
        seq=seq,
        filters=_filters(tick, key.symbol, changes),
    )


def _wire_round_trip(event: FilterSnapshot) -> FilterSnapshot:
    """The same snapshot read back through its own BT1 wire (canonical_bytes -> parse_event)."""
    parsed = parse_event(event.canonical_bytes())
    assert isinstance(parsed, FilterSnapshot)
    return parsed


def _three() -> tuple[FilterSnapshot, ...]:
    return tuple(_snapshot(t, tick) for t, tick in zip(TIMES, TICKS, strict=True))


def _history(epoch: InstrumentEpoch | None = None) -> FilterHistory:
    return build_filter_history(KEY, EPOCH, _three(), epoch=epoch)


def _epoch(listed_from_ns: int, listed_to_ns: int | None) -> InstrumentEpoch:
    base = make_epoch()
    return InstrumentEpoch(
        key=base.key,
        family=base.family,
        epoch_id=base.epoch_id,
        listed_from_ns=listed_from_ns,
        listed_to_ns=listed_to_ns,
        contract_multiplier=base.contract_multiplier,
        source_ref=base.source_ref,
        source_sha256=base.source_sha256,
    )


def _tick(lookup: FilterLookup) -> Decimal:
    return lookup.snapshot.filters.tick_size


def _refused(code: FilterHistoryCode, call: object, *args: object, **kwargs: object) -> None:
    """Plain assertions, so a mutant that stops the refusal is an AssertionError (RED)."""
    assert callable(call)
    refused: FilterHistoryCode | None = None
    try:
        call(*args, **kwargs)
    except FilterHistoryError as error:
        refused = error.code
    assert refused is code, f"{code.value} was not refused (got {refused})"


# --- controls: each runs its subject on concrete input; each has a mutant below -----------------


def control_lookup_golden_across_three_snapshots() -> None:
    history = _history()
    expected = {
        T1: "0.01",
        T1 + 1: "0.01",
        T2 - 1: "0.01",
        T2: "0.1",
        T2 + LAG - 1: "0.1",
        T3 - 1: "0.1",
        T3 - LAG: "0.1",
        T3: "1",
        T3 + 10_000: "1",
    }
    for at_ns, tick in expected.items():
        lookup = history.filters_at(KEY, EPOCH, at_ns)
        assert _tick(lookup) == Decimal(tick), at_ns
        assert lookup.labels == ()
        assert lookup.point_in_time is True
        assert lookup.at_ns == at_ns
        assert lookup.source_ref == lookup.snapshot.source_ref
        assert lookup.snapshot.available_ns <= at_ns


def control_before_first_is_filters_current() -> None:
    history = _history()
    for at_ns in (0, T1 - LAG, T1 - 1):
        lookup = history.filters_at(KEY, EPOCH, at_ns)
        assert lookup.snapshot == _three()[0]
        assert lookup.labels == (LabLabel.FILTERS_CURRENT,)
        assert lookup.point_in_time is False
        assert lookup.source_ref == "synthetic snapshot 1000/0"


def control_never_later_than_t_property() -> None:
    """Over random query times: never later than t unless labelled FILTERS_CURRENT."""
    history = _history()
    rng = random.Random(20261112)  # noqa: S311 - deterministic test sampling, not a secret
    fixed = [0, T1 - 1, T1, T2 - 1, T2, T3 - 1, T3]
    queries = fixed + [rng.randrange(0, T3 + 2_000) for _ in range(500)]
    for at_ns in queries:
        lookup = history.filters_at(KEY, EPOCH, at_ns)
        earlier = [t for t in TIMES if t <= at_ns]
        if earlier:
            assert lookup.snapshot.available_ns <= at_ns
            assert lookup.snapshot.available_ns == max(earlier)
            assert lookup.labels == ()
            assert history.filters_at(KEY, EPOCH, at_ns, strict=True) == lookup
        else:
            assert lookup.labels == (LabLabel.FILTERS_CURRENT,)
            assert lookup.point_in_time is False
            assert lookup.snapshot.available_ns == T1


def control_conflicting_duplicate_refused() -> None:
    """A same-time duplicate whose filters differ in value in any one field is refused."""
    for name, text in CONFLICTS:
        first = _snapshot(T1, "0.01")
        other = _snapshot(T1, "0.01", seq=1, changes=((name, text),))
        assert getattr(other.filters, name) != getattr(first.filters, name), name
        events = (first, other, _snapshot(T2, "1"))
        _refused(FilterHistoryCode.CONFLICTING_DUPLICATE, build_filter_history, KEY, EPOCH, events)


def control_wire_round_trip_duplicate_collapses() -> None:
    """tick_size 0.10 as parsed from exchangeInfo and 0.1 read back from the BT1 wire are one
    filter: the duplicate collapses to the lowest seq, keeping that event's own text."""
    first = _snapshot(T1, "0.10")
    parsed = _wire_round_trip(first)
    assert str(first.filters.tick_size) == "0.10"
    assert str(parsed.filters.tick_size) == "0.1"
    assert parsed.canonical_bytes() == first.canonical_bytes()
    again = parsed.model_copy(update={"seq": 1})
    history = build_filter_history(KEY, EPOCH, (first, again, _snapshot(T2, "1")))
    assert [event.available_ns for event in history.snapshots] == [T1, T2]
    kept = history.snapshots[0]
    assert kept.seq == 0
    assert str(kept.filters.tick_size) == "0.10"
    lookup = history.filters_at(KEY, EPOCH, T1)
    assert lookup.snapshot.seq == 0
    assert lookup.point_in_time is True


def control_exact_boundary_at_available_ns() -> None:
    history = _history()
    assert _tick(history.filters_at(KEY, EPOCH, T2)) == Decimal("0.1")
    assert _tick(history.filters_at(KEY, EPOCH, T2 - 1)) == Decimal("0.01")


def control_module_is_pure_l0(source: str = SOURCE) -> None:
    """PLAN S4/S6: the module imports only these modules and calls no banned builtin."""
    tree = ast.parse(source)
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.module is not None
            imported.add(node.module)
    assert imported == PURE_IMPORTS
    calls = {
        node.func.id
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }
    assert not calls & BANNED_CALLS


CONTROLS: tuple[Callable[[], None], ...] = (
    control_lookup_golden_across_three_snapshots,
    control_before_first_is_filters_current,
    control_never_later_than_t_property,
    control_conflicting_duplicate_refused,
    control_wire_round_trip_duplicate_collapses,
    control_exact_boundary_at_available_ns,
    control_module_is_pure_l0,
)


@pytest.mark.parametrize("control", CONTROLS)
def test_control(control: Callable[[], None]) -> None:
    control()


# --- ordinary behaviour and refusals ----------------------------------------------------------


def test_strict_mode_refuses_before_first_and_answers_after() -> None:
    history = _history()
    for at_ns in (0, T1 - LAG, T1 - 1):
        _refused(
            FilterHistoryCode.BEFORE_FIRST_SNAPSHOT,
            history.filters_at,
            KEY,
            EPOCH,
            at_ns,
            strict=True,
        )
    lookup = history.filters_at(KEY, EPOCH, T1, strict=True)
    assert _tick(lookup) == Decimal("0.01")
    assert lookup.point_in_time is True


def test_identical_duplicate_collapses_to_first_seq() -> None:
    first = _snapshot(T1, "0.01")
    again = _snapshot(T1, "0.01", seq=1)
    history = build_filter_history(KEY, EPOCH, (first, again, _snapshot(T2, "1")))
    assert history.snapshots == (first, _snapshot(T2, "1"))
    assert history.snapshots[0].source_ref == "synthetic snapshot 1000/0"


def test_same_value_other_decimal_text_collapses_to_the_lowest_seq() -> None:
    first = _snapshot(T1, "0.01")
    again = _snapshot(T1, "0.010", seq=1)
    assert str(again.filters.tick_size) == "0.010"
    history = build_filter_history(KEY, EPOCH, (first, again))
    assert len(history.snapshots) == 1
    assert history.snapshots[0].seq == 0
    assert history.snapshots[0].source_ref == "synthetic snapshot 1000/0"
    assert str(history.snapshots[0].filters.tick_size) == "0.01"


def test_unordered_input_is_refused_never_repaired() -> None:
    events = _three()
    reversed_events = (events[1], events[0], events[2])
    _refused(FilterHistoryCode.UNORDERED, build_filter_history, KEY, EPOCH, reversed_events)
    same_order_identity = (_snapshot(T1, "0.01"), _snapshot(T1, "0.01"))
    _refused(FilterHistoryCode.UNORDERED, build_filter_history, KEY, EPOCH, same_order_identity)
    _refused(
        FilterHistoryCode.UNORDERED,
        FilterHistory,
        key=KEY,
        epoch_id=EPOCH,
        family=FAMILY,
        snapshots=(events[0], events[0]),
    )


def test_foreign_key_epoch_and_family_are_refused() -> None:
    other = InstrumentKey(ContractVenue.USD_M, "ETHUSDT")
    quarterly = ContractFamily.QUARTERLY_DELIVERY
    for events in (
        (_snapshot(T1, "0.01"), _snapshot(T2, "0.1", key=other)),
        (_snapshot(T1, "0.01", epoch_id="epoch-2"),),
        (_snapshot(T1, "0.01"), _snapshot(T2, "0.1", family=quarterly)),
        (_snapshot(T1, "0.01"), _snapshot(T1, "0.01", seq=1, family=quarterly)),
    ):
        _refused(FilterHistoryCode.FOREIGN_SCOPE, build_filter_history, KEY, EPOCH, events)
    _refused(
        FilterHistoryCode.FOREIGN_SCOPE,
        FilterHistory,
        key=KEY,
        epoch_id=EPOCH,
        family=quarterly,
        snapshots=_three(),
    )


def test_query_of_another_scope_is_refused() -> None:
    history = _history()
    other = InstrumentKey(ContractVenue.USD_M, "ETHUSDT")
    _refused(FilterHistoryCode.SCOPE_MISMATCH, history.filters_at, other, EPOCH, T2)
    _refused(FilterHistoryCode.SCOPE_MISMATCH, history.filters_at, KEY, "epoch-2", T2)


@pytest.mark.parametrize("at_ns", [-1, 1 << 63, True, 1.0, "2000", None])
def test_malformed_query_time_is_refused(at_ns: object) -> None:
    _refused(FilterHistoryCode.MALFORMED, _history().filters_at, KEY, EPOCH, at_ns)


def test_malformed_and_empty_input_is_refused() -> None:
    _refused(FilterHistoryCode.EMPTY, build_filter_history, KEY, EPOCH, ())
    _refused(FilterHistoryCode.MALFORMED, build_filter_history, KEY, EPOCH, list(_three()))
    _refused(FilterHistoryCode.MALFORMED, build_filter_history, KEY, EPOCH, ("not an event",))
    _refused(FilterHistoryCode.MALFORMED, build_filter_history, KEY.text, EPOCH, _three())
    _refused(FilterHistoryCode.MALFORMED, build_filter_history, KEY, "", _three())
    _refused(FilterHistoryCode.MALFORMED, _history().filters_at, KEY, EPOCH, T2, strict=1)
    corrupt = _snapshot(T1, "0.01").model_copy(update={"available_ns": 0})
    _refused(FilterHistoryCode.MALFORMED, build_filter_history, KEY, EPOCH, (corrupt,))
    _refused(
        FilterHistoryCode.MALFORMED,
        build_filter_history,
        KEY,
        EPOCH,
        _three(),
        epoch="epoch-1",
    )
    _refused(
        FilterHistoryCode.MALFORMED,
        FilterHistory,
        key=KEY,
        epoch_id=EPOCH,
        family=FAMILY.value,
        snapshots=_three(),
    )


def test_delisted_epoch_interval_refuses_outside_listed_from_to() -> None:
    history = _history(_epoch(T1 - 500, T3 + 100))
    assert history.filters_at(KEY, EPOCH, T1 - 500).labels == (LabLabel.FILTERS_CURRENT,)
    assert _tick(history.filters_at(KEY, EPOCH, T3 + 99)) == Decimal(1)
    _refused(FilterHistoryCode.OUT_OF_EPOCH, history.filters_at, KEY, EPOCH, T1 - 501)
    _refused(FilterHistoryCode.OUT_OF_EPOCH, history.filters_at, KEY, EPOCH, T3 + 100)
    _refused(FilterHistoryCode.OUT_OF_EPOCH, history.filters_at, KEY, EPOCH, T3 + 10_000)
    _refused(FilterHistoryCode.OUT_OF_EPOCH, history.filters_at, KEY, EPOCH, T3 + 100, strict=True)


def test_open_epoch_has_no_upper_bound() -> None:
    history = _history(_epoch(0, None))
    assert _tick(history.filters_at(KEY, EPOCH, T3 + 10_000)) == Decimal(1)
    assert history.filters_at(KEY, EPOCH, 0).labels == (LabLabel.FILTERS_CURRENT,)


def test_epoch_of_another_scope_is_refused() -> None:
    _refused(
        FilterHistoryCode.FOREIGN_SCOPE,
        build_filter_history,
        KEY,
        EPOCH,
        _three(),
        epoch=make_epoch().model_copy(update={"epoch_id": "epoch-2"}),
    )


def test_lookup_record_refuses_inconsistent_labels() -> None:
    later = _three()[2]
    with pytest.raises(ValueError, match="never later than t"):
        FilterLookup(
            at_ns=T1, snapshot=later, labels=(), source_ref=later.source_ref, point_in_time=True
        )
    with pytest.raises(ValueError, match="FILTERS_CURRENT"):
        FilterLookup(
            at_ns=T3, snapshot=later, labels=(), source_ref=later.source_ref, point_in_time=False
        )
    with pytest.raises(ValueError, match="source reference"):
        FilterLookup(
            at_ns=T3, snapshot=later, labels=(), source_ref="another source", point_in_time=True
        )


def test_build_is_deterministic() -> None:
    assert _history() == _history()
    first = _history().filters_at(KEY, EPOCH, T2 + 7)
    assert first.canonical_bytes() == _history().filters_at(KEY, EPOCH, T2 + 7).canonical_bytes()


# --- mutants: each replaces one guard of the subject and must turn its control RED --------------
# "guarded" keeps the FilterLookup record validator; unguarded replaces the record by an
# unvalidated model_construct, so the control's own assertions must catch the mutant (L46).

type Red = type[Exception] | tuple[type[Exception], ...]
_RED: Red = (AssertionError, ValueError)
_GUARDS = pytest.mark.parametrize("guarded", [True, False], ids=["record-guard", "unguarded"])


def _unguard(monkeypatch: pytest.MonkeyPatch, *, guarded: bool) -> Red:
    if guarded:
        return _RED
    monkeypatch.setattr(history_module, "FilterLookup", FilterLookup.model_construct)
    return AssertionError


def test_unguarded_record_keeps_the_healthy_controls_green(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _unguard(monkeypatch, guarded=False)
    for control in CONTROLS:
        control()


@_GUARDS
def test_mutant_returns_the_next_snapshot_turns_the_golden_red(
    monkeypatch: pytest.MonkeyPatch, guarded: bool
) -> None:
    control_lookup_golden_across_three_snapshots()
    control_never_later_than_t_property()
    red = _unguard(monkeypatch, guarded=guarded)
    original = history_module._index_at

    def next_snapshot(times: tuple[int, ...], at_ns: int) -> int:
        return min(original(times, at_ns) + 1, len(times) - 1)

    monkeypatch.setattr(history_module, "_index_at", next_snapshot)
    with pytest.raises(red):
        control_lookup_golden_across_three_snapshots()
    with pytest.raises(red):
        control_never_later_than_t_property()


@_GUARDS
def test_mutant_exchange_ns_instead_of_available_ns_turns_the_golden_red(
    monkeypatch: pytest.MonkeyPatch, guarded: bool
) -> None:
    control_lookup_golden_across_three_snapshots()
    control_never_later_than_t_property()
    red = _unguard(monkeypatch, guarded=guarded)
    monkeypatch.setattr(history_module, "_available", lambda event: event.exchange_ns)
    with pytest.raises(red):
        control_lookup_golden_across_three_snapshots()
    with pytest.raises(red):
        control_never_later_than_t_property()


@_GUARDS
def test_mutant_dropping_filters_current_turns_its_control_red(
    monkeypatch: pytest.MonkeyPatch, guarded: bool
) -> None:
    control_before_first_is_filters_current()
    red = _unguard(monkeypatch, guarded=guarded)
    monkeypatch.setattr(history_module, "_before_first_labels", tuple)
    with pytest.raises(red):
        control_before_first_is_filters_current()
    with pytest.raises(red):
        control_never_later_than_t_property()


def test_mutant_accepting_a_conflicting_duplicate_turns_its_control_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    control_conflicting_duplicate_refused()
    monkeypatch.setattr(history_module, "_same_filters", lambda _first, _second: True)
    with pytest.raises(AssertionError):
        control_conflicting_duplicate_refused()


def _tick_size_only(first: FilterSnapshot, second: FilterSnapshot) -> bool:
    """Mutant: compares only some filter fields (tick_size), so a step/notional conflict passes."""
    return first.filters.tick_size == second.filters.tick_size


def _exact_representation(first: FilterSnapshot, second: FilterSnapshot) -> bool:
    """Mutant: the rejected rule that counts the Decimal exponent as filter identity."""

    def same(left: object, right: object) -> bool:
        if isinstance(left, Decimal) and isinstance(right, Decimal):
            return left.as_tuple() == right.as_tuple()
        return left == right

    return all(
        same(getattr(first.filters, name), getattr(second.filters, name))
        for name in InstrumentSpec.model_fields
    )


def test_mutant_comparing_only_tick_size_turns_the_conflict_control_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    control_conflicting_duplicate_refused()
    monkeypatch.setattr(history_module, "_same_filters", _tick_size_only)
    with pytest.raises(AssertionError, match="CONFLICTING_DUPLICATE was not refused"):
        control_conflicting_duplicate_refused()


def test_mutant_exact_decimal_representation_refuses_the_wire_round_trip(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    control_wire_round_trip_duplicate_collapses()
    monkeypatch.setattr(history_module, "_same_filters", _exact_representation)
    with pytest.raises(FilterHistoryError) as refused:
        control_wire_round_trip_duplicate_collapses()
    assert refused.value.code is FilterHistoryCode.CONFLICTING_DUPLICATE


@_GUARDS
def test_mutant_off_by_one_boundary_turns_the_boundary_control_red(
    monkeypatch: pytest.MonkeyPatch, guarded: bool
) -> None:
    control_exact_boundary_at_available_ns()
    red = _unguard(monkeypatch, guarded=guarded)
    original = history_module._index_at
    monkeypatch.setattr(history_module, "_index_at", lambda times, at: original(times, at - 1))
    with pytest.raises(red):
        control_exact_boundary_at_available_ns()
    with pytest.raises(red):
        control_lookup_golden_across_three_snapshots()
    with pytest.raises(red):
        control_never_later_than_t_property()


@pytest.mark.parametrize(
    "addition",
    ["import time\n", "import random\n", "import numpy\n", "VALUE = hash(1)\n", "X = id(1)\n"],
    ids=["clock", "random", "numpy", "hash", "id"],
)
def test_mutant_impure_module_source_turns_the_purity_control_red(addition: str) -> None:
    control_module_is_pure_l0(SOURCE)
    with pytest.raises(AssertionError):
        control_module_is_pure_l0(SOURCE + "\n" + addition)
