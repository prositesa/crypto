"""BT6/BT10 point-in-time filter snapshot history over SYNTHETIC FilterSnapshot events.

Every snapshot is synthetic DATA built through the original FilterSnapshot/InstrumentSpec
validators; none is a captured exchangeInfo row. No network, file or clock is used.
"""

import random
from decimal import Decimal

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
from trader_domain.replay_events import FilterSnapshot
from trader_domain.venues import InstrumentKey

EPOCH = "epoch-1"
LAG = 50
"""exchange_ns precedes available_ns by LAG, so an exchange-time lookup differs."""
T1, T2, T3 = 1_000, 2_000, 3_000
TICKS = ("0.01", "0.1", "1")


def _filters(tick: str, symbol: str = "BTCUSDT") -> InstrumentSpec:
    values = make_filters().model_dump(mode="python")
    values["tick_size"] = Decimal(tick)
    values["symbol"] = symbol
    return InstrumentSpec.model_validate(values)


def _snapshot(
    available_ns: int,
    tick: str,
    *,
    seq: int = 0,
    key: InstrumentKey = KEY,
    epoch_id: str = EPOCH,
    family: ContractFamily = FAMILY,
) -> FilterSnapshot:
    return FilterSnapshot(
        exchange_ns=available_ns - LAG,
        available_ns=available_ns,
        key=key,
        family=family,
        epoch_id=epoch_id,
        source_ref=f"synthetic snapshot {available_ns}/{seq}",
        seq=seq,
        filters=_filters(tick, key.symbol),
    )


def _three() -> tuple[FilterSnapshot, ...]:
    return tuple(_snapshot(t, tick) for t, tick in zip((T1, T2, T3), TICKS, strict=True))


def _history(epoch: InstrumentEpoch | None = None) -> FilterHistory:
    return build_filter_history(KEY, EPOCH, _three(), epoch=epoch)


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
    history = _history()
    rng = random.Random(20261112)  # noqa: S311 - deterministic test sampling, not security
    queries = [rng.randrange(T1, T3 + 2_000) for _ in range(500)] + [T1, T2, T3]
    times = (T1, T2, T3)
    for at_ns in queries:
        lookup = history.filters_at(KEY, EPOCH, at_ns)
        assert lookup.snapshot.available_ns <= at_ns
        assert lookup.snapshot.available_ns == max(t for t in times if t <= at_ns)


def control_conflicting_duplicate_refused() -> None:
    events = (_snapshot(T1, "0.01"), _snapshot(T1, "0.1", seq=1), _snapshot(T2, "1"))
    _refused(FilterHistoryCode.CONFLICTING_DUPLICATE, build_filter_history, KEY, EPOCH, events)


def control_exact_boundary_at_available_ns() -> None:
    history = _history()
    assert _tick(history.filters_at(KEY, EPOCH, T2)) == Decimal("0.1")
    assert _tick(history.filters_at(KEY, EPOCH, T2 - 1)) == Decimal("0.01")


@pytest.mark.parametrize(
    "control",
    [
        control_lookup_golden_across_three_snapshots,
        control_before_first_is_filters_current,
        control_never_later_than_t_property,
        control_conflicting_duplicate_refused,
        control_exact_boundary_at_available_ns,
    ],
)
def test_control(control: object) -> None:
    assert callable(control)
    control()


# --- ordinary behaviour and refusals ----------------------------------------------------------


def test_strict_mode_refuses_before_first_and_answers_after() -> None:
    history = _history()
    _refused(
        FilterHistoryCode.BEFORE_FIRST_SNAPSHOT, history.filters_at, KEY, EPOCH, T1 - 1, strict=True
    )
    assert _tick(history.filters_at(KEY, EPOCH, T1, strict=True)) == Decimal("0.01")


def test_identical_duplicate_collapses_to_first_seq() -> None:
    first = _snapshot(T1, "0.01")
    again = _snapshot(T1, "0.01", seq=1)
    history = build_filter_history(KEY, EPOCH, (first, again, _snapshot(T2, "1")))
    assert history.snapshots == (first, _snapshot(T2, "1"))


def test_same_value_other_decimal_text_is_a_conflict() -> None:
    events = (_snapshot(T1, "0.01"), _snapshot(T1, "0.010", seq=1))
    _refused(FilterHistoryCode.CONFLICTING_DUPLICATE, build_filter_history, KEY, EPOCH, events)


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
    _refused(
        FilterHistoryCode.FOREIGN_SCOPE,
        build_filter_history,
        KEY,
        EPOCH,
        (_snapshot(T1, "0.01"), _snapshot(T2, "0.1", key=other)),
    )
    _refused(
        FilterHistoryCode.FOREIGN_SCOPE,
        build_filter_history,
        KEY,
        EPOCH,
        (_snapshot(T1, "0.01", epoch_id="epoch-2"),),
    )
    _refused(
        FilterHistoryCode.FOREIGN_SCOPE,
        build_filter_history,
        KEY,
        EPOCH,
        (_snapshot(T1, "0.01"), _snapshot(T2, "0.1", family=ContractFamily.QUARTERLY_DELIVERY)),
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
    _refused(FilterHistoryCode.MALFORMED, build_filter_history, KEY, EPOCH, ("not an event",))
    _refused(FilterHistoryCode.MALFORMED, build_filter_history, KEY.text, EPOCH, _three())
    _refused(FilterHistoryCode.MALFORMED, build_filter_history, KEY, "", _three())
    _refused(FilterHistoryCode.MALFORMED, _history().filters_at, KEY, EPOCH, T2, strict=1)
    corrupt = _snapshot(T1, "0.01").model_copy(update={"available_ns": 0})
    _refused(FilterHistoryCode.MALFORMED, build_filter_history, KEY, EPOCH, (corrupt,))


def test_delisted_epoch_interval_refuses_outside_listed_from_to() -> None:
    base = make_epoch()
    epoch = InstrumentEpoch(
        key=base.key,
        family=base.family,
        epoch_id=base.epoch_id,
        listed_from_ns=T1 - 500,
        listed_to_ns=T3 + 100,
        contract_multiplier=base.contract_multiplier,
        source_ref=base.source_ref,
        source_sha256=base.source_sha256,
    )
    history = _history(epoch)
    assert history.filters_at(KEY, EPOCH, T1 - 500).labels == (LabLabel.FILTERS_CURRENT,)
    assert _tick(history.filters_at(KEY, EPOCH, T3 + 99)) == Decimal(1)
    _refused(FilterHistoryCode.OUT_OF_EPOCH, history.filters_at, KEY, EPOCH, T1 - 501)
    _refused(FilterHistoryCode.OUT_OF_EPOCH, history.filters_at, KEY, EPOCH, T3 + 100)
    _refused(FilterHistoryCode.OUT_OF_EPOCH, history.filters_at, KEY, EPOCH, T3 + 10_000)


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


def test_build_is_deterministic() -> None:
    assert _history() == _history()
    first = _history().filters_at(KEY, EPOCH, T2 + 7)
    assert first.canonical_bytes() == _history().filters_at(KEY, EPOCH, T2 + 7).canonical_bytes()


# --- mutants: each replaces one guard of the subject and must turn its control RED --------------

_RED = (AssertionError, ValueError)


def test_mutant_returns_the_next_snapshot_turns_the_golden_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    control_lookup_golden_across_three_snapshots()
    original = history_module._index_at

    def next_snapshot(times: tuple[int, ...], at_ns: int) -> int:
        return min(original(times, at_ns) + 1, len(times) - 1)

    monkeypatch.setattr(history_module, "_index_at", next_snapshot)
    with pytest.raises(_RED):
        control_lookup_golden_across_three_snapshots()
    with pytest.raises(_RED):
        control_never_later_than_t_property()


def test_mutant_exchange_ns_instead_of_available_ns_turns_the_golden_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    control_lookup_golden_across_three_snapshots()
    monkeypatch.setattr(history_module, "_available", lambda event: event.exchange_ns)
    with pytest.raises(_RED):
        control_lookup_golden_across_three_snapshots()


def test_mutant_dropping_filters_current_turns_its_control_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    control_before_first_is_filters_current()
    monkeypatch.setattr(history_module, "_before_first_labels", tuple)
    with pytest.raises(_RED):
        control_before_first_is_filters_current()


def test_mutant_accepting_a_conflicting_duplicate_turns_its_control_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    control_conflicting_duplicate_refused()
    monkeypatch.setattr(history_module, "_same_filters", lambda _first, _second: True)
    with pytest.raises(_RED):
        control_conflicting_duplicate_refused()


def test_mutant_off_by_one_boundary_turns_the_boundary_control_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    control_exact_boundary_at_available_ns()
    original = history_module._index_at
    monkeypatch.setattr(history_module, "_index_at", lambda times, at: original(times, at - 1))
    with pytest.raises(_RED):
        control_exact_boundary_at_available_ns()
    with pytest.raises(_RED):
        control_lookup_golden_across_three_snapshots()
