"""The terminal row copy may reuse only exactly equal leaves of the owner's held row (repair 4).

The issued row copy is driven with real original DATA; nothing of the product is replaced. A
reused leaf must be exactly what the original strict copy builds from the producer leaf: the
same exact original class, every field of the exact annotated native type on both sides, the
same value, a Decimal with the same text. Every refusal of the strict copy stays, and the
resulting value equals the strict copy. These controls qualify copying only, never currentness,
publication or ENTRY.
"""

from dataclasses import replace
from decimal import Decimal
from types import MappingProxyType

import pytest

import trader_domain as quality_parent
from tests.unit.domain.test_checked_market_copy import (
    _count_original_constructor,
    _instrument,
    _schedule,
)
from trader_domain.contract_family import ContractRecord, ContractVenue
from trader_domain.market_models import BookTop, DataSource, SymbolSnapshot, TradingSchedule
from trader_domain.market_source import (
    OwnedInstrument,
    OwnedSchedule,
    OwnedSession,
    _InstrumentUpdate,
    _same_native,
    _ScheduleUpdate,
)
from trader_domain.venues import InstrumentKey

SYMBOL = "BTCUSDT"


class _IntSub(int):
    pass


class _StrSub(str):
    __slots__ = ()


def _top(bid: Decimal = Decimal("64999.90"), update_id: int = 7) -> BookTop:
    return BookTop(
        symbol=SYMBOL,
        bid=bid,
        bid_qty=Decimal("1.5"),
        ask=Decimal("65000.10"),
        ask_qty=Decimal("2.0"),
        update_id=update_id,
        event_ms=1_000,
        tx_ms=999,
        source=DataSource.STREAM,
        venue_tag=1,
    )


def _row(top: BookTop | None = None) -> OwnedInstrument:
    """A genuine strictly constructed row; every call builds equal but distinct objects."""
    base = _instrument(SYMBOL)
    snapshot = replace(base.snapshot, top=top or _top(), top_received_mono_ns=4_800)
    return OwnedInstrument(snapshot, "native-top", "native-mark", None, 4_000, 12.5, 4_500)


def _held(row: OwnedInstrument) -> MappingProxyType[InstrumentKey, OwnedInstrument]:
    record = row.snapshot.record
    return MappingProxyType({InstrumentKey(record.venue, record.symbol): row})


def _pass(row: OwnedInstrument) -> object:
    return quality_parent._require_quality_copy_origin().prepare_instrument(
        SYMBOL,
        row.snapshot,
        (row.top_connection, row.mark_connection, row.book_connection),
        (row.tracked_since_mono_ns, row.activity_rate_per_s, row.activity_evaluated_mono_ns),
    )


def _copy(prepared: object, held: object = None) -> _InstrumentUpdate:
    result = quality_parent._require_quality_copy_origin().copy_row(prepared, held)
    assert type(result) is _InstrumentUpdate
    return result


def _value(update: _InstrumentUpdate) -> OwnedInstrument:
    assert update.value is not None
    return update.value


def test_exactly_equal_held_leaves_are_reused_and_the_value_is_the_strict_copy() -> None:
    held, fresh = _row(), _row()
    prepared = _pass(fresh)
    strict = _copy(prepared)
    with (
        _count_original_constructor(OwnedInstrument) as owned,
        _count_original_constructor(SymbolSnapshot) as snapshots,
    ):
        reused = _copy(prepared, _held(held))
    # No Owned constructor; the snapshot still goes through its strict constructor once.
    assert owned == [0]
    assert snapshots == [1]
    assert strict.key == reused.key
    assert _same_native(_value(strict), _value(reused))
    assert _value(strict) == _value(reused)
    point, kept = _value(reused).snapshot, held.snapshot
    assert point.record is kept.record
    assert point.top is kept.top
    assert point.mark is kept.mark
    # A new snapshot and a new row; never the producer's objects.
    assert point is not kept
    assert point is not fresh.snapshot
    assert _value(reused) is not held
    assert point.record is not fresh.snapshot.record
    assert point.top is not fresh.snapshot.top


def test_first_event_without_a_held_row_takes_the_full_original_strict_copy() -> None:
    fresh = _row()
    prepared = _pass(fresh)
    other = _row()
    foreign_key = MappingProxyType({InstrumentKey(ContractVenue.USD_M, "ETHUSDT"): other})
    for held in (None, MappingProxyType({}), foreign_key):
        with _count_original_constructor(OwnedInstrument) as owned:
            result = _copy(prepared, held)
        assert owned == [1]
        point = _value(result).snapshot
        assert point.record is not other.snapshot.record
        assert point.top is not other.snapshot.top
        assert point.record is not fresh.snapshot.record
        assert _value(result) == fresh


def test_a_changed_leaf_is_copied_fresh_while_equal_leaves_are_reused() -> None:
    held, fresh = _row(_top(update_id=7)), _row(_top(update_id=8))
    result = _value(_copy(_pass(fresh), _held(held)))
    assert result.snapshot.record is held.snapshot.record
    assert result.snapshot.mark is held.snapshot.mark
    assert result.snapshot.top is not held.snapshot.top
    assert result.snapshot.top is not fresh.snapshot.top
    assert result.snapshot.top == fresh.snapshot.top
    assert result == fresh


def _subclassed_top(kind: str) -> BookTop:
    top = _top()
    if kind == "int-subclass":
        object.__setattr__(top, "update_id", _IntSub(top.update_id))
    else:
        object.__setattr__(top, "symbol", _StrSub(top.symbol))
    return top


@pytest.mark.parametrize("kind", ["int-subclass", "str-subclass"])
def test_an_exactly_typed_check_precedes_reuse_and_keeps_the_strict_refusal(kind: str) -> None:
    held = _row()
    fresh = _row()
    fresh_snapshot = replace(fresh.snapshot, top=_subclassed_top(kind))
    prepared = quality_parent._require_quality_copy_origin().prepare_instrument(
        SYMBOL, fresh_snapshot, ("native-top", "native-mark", None), (4_000, 12.5, 4_500)
    )
    with pytest.raises(TypeError, match="a native original field has the wrong union member"):
        _copy(prepared)
    # The held top is equal by value, but a subclassed field is never reused: the same refusal.
    with pytest.raises(TypeError, match="a native original field has the wrong union member"):
        _copy(prepared, _held(held))
    # A genuine next event recovers with the same held row.
    assert _value(_copy(_pass(_row()), _held(held))).snapshot.top is held.snapshot.top


def test_a_decimal_with_another_text_is_never_reused() -> None:
    held, fresh = _row(_top(Decimal("64999.90"))), _row(_top(Decimal("64999.900")))
    assert held.snapshot.top == fresh.snapshot.top  # equal by Decimal and dataclass ==
    result = _value(_copy(_pass(fresh), _held(held)))
    top = result.snapshot.top
    assert top is not None
    assert top is not held.snapshot.top
    assert str(top.bid) == "64999.900"
    assert _same_native(result, _value(_copy(_pass(fresh))))


def _foreign_venue_row(row: OwnedInstrument) -> OwnedInstrument:
    """DATA only: the same symbol and leaves, but a record of another venue."""
    record = ContractRecord.model_construct(
        **{**dict(vars(row.snapshot.record)), "venue": ContractVenue.COIN_M}
    )
    snapshot = replace(row.snapshot, record=record)
    foreign = object.__new__(OwnedInstrument)
    for name, item in (
        ("snapshot", snapshot),
        ("top_connection", row.top_connection),
        ("mark_connection", row.mark_connection),
        ("book_connection", row.book_connection),
        ("tracked_since_mono_ns", row.tracked_since_mono_ns),
        ("activity_rate_per_s", row.activity_rate_per_s),
        ("activity_evaluated_mono_ns", row.activity_evaluated_mono_ns),
    ):
        object.__setattr__(foreign, name, item)
    return foreign


def test_a_held_row_of_another_key_never_donates_a_leaf() -> None:
    fresh = _row()
    foreign = _foreign_venue_row(_row())
    # Filed under the fresh key, but its own record is of another venue.
    held = MappingProxyType({InstrumentKey(ContractVenue.USD_M, SYMBOL): foreign})
    with _count_original_constructor(OwnedInstrument) as owned:
        result = _value(_copy(_pass(fresh), held))
    assert owned == [1]
    assert result.snapshot.top is not foreign.snapshot.top
    assert result.snapshot.mark is not foreign.snapshot.mark
    assert result.snapshot.record.venue is ContractVenue.USD_M
    assert result == fresh


def test_a_tampered_held_leaf_is_never_reused_and_never_reaches_the_new_value() -> None:
    held, fresh = _row(), _row()
    top = held.snapshot.top
    assert top is not None
    object.__setattr__(top, "bid", Decimal(1))
    result = _value(_copy(_pass(fresh), _held(held)))
    copied = result.snapshot.top
    assert copied is not None
    assert copied is not top
    assert copied.bid == Decimal("64999.90")
    assert result.snapshot.record is held.snapshot.record
    assert result == fresh


@pytest.mark.parametrize("held", ["foreign", "kind"])
def test_a_foreign_held_argument_is_refused_before_any_copy(held: str) -> None:
    prepared = _pass(_row())
    with pytest.raises(TypeError, match="the owned instrument rows are required"):
        _copy(prepared, dict(_held(_row())) if held == "foreign" else _row())
    schedule = _schedule()
    scheduled = quality_parent._require_quality_copy_origin().prepare_schedule(
        schedule.schedule,
        schedule.accepted_mono_ns,
        schedule.read_time_basis,
        schedule.selected_sessions,
    )
    with pytest.raises(TypeError, match="the owned schedule row is required"):
        quality_parent._require_quality_copy_origin().copy_row(scheduled, _held(_row()))


# -- schedule -------------------------------------------------------------------------------


def _schedule_pass(schedule: OwnedSchedule) -> object:
    return quality_parent._require_quality_copy_origin().prepare_schedule(
        schedule.schedule,
        schedule.accepted_mono_ns,
        schedule.read_time_basis,
        schedule.selected_sessions,
    )


def _schedule_copy(prepared: object, held: object = None) -> OwnedSchedule:
    result = quality_parent._require_quality_copy_origin().copy_row(prepared, held)
    assert type(result) is _ScheduleUpdate
    assert result.value is not None
    return result.value


def test_an_exactly_equal_held_schedule_and_its_sessions_are_reused() -> None:
    held, fresh = _schedule(), _schedule()
    prepared = _schedule_pass(fresh)
    strict = _schedule_copy(prepared)
    with _count_original_constructor(OwnedSchedule) as owned:
        reused = _schedule_copy(prepared, held)
    assert owned == [0]
    assert _same_native(strict, reused)
    assert strict == reused
    assert reused.schedule is held.schedule
    assert all(map(lambda a, b: a is b, reused.selected_sessions, held.selected_sessions))
    assert reused is not held
    assert reused.schedule is not fresh.schedule


def test_a_changed_schedule_or_session_is_copied_fresh_and_the_rest_reused() -> None:
    held = _schedule()
    fresh = _schedule()
    changed = OwnedSession(
        fresh.selected_sessions[1].state,
        fresh.selected_sessions[1].received_mono_ns + 1,
        fresh.selected_sessions[1].received_host_utc_ns,
        DataSource.STREAM,
    )
    sessions = (fresh.selected_sessions[0], changed, *fresh.selected_sessions[2:])
    moved = replace(fresh.schedule, fetched_utc_ns=fresh.schedule.fetched_utc_ns + 1)
    prepared = quality_parent._require_quality_copy_origin().prepare_schedule(
        moved, fresh.accepted_mono_ns, fresh.read_time_basis, sessions
    )
    result = _schedule_copy(prepared, held)
    assert type(result.schedule) is TradingSchedule
    assert result.schedule is not held.schedule
    assert result.schedule is not moved
    assert result.schedule == moved
    assert result.selected_sessions[0] is held.selected_sessions[0]
    assert result.selected_sessions[1] is not held.selected_sessions[1]
    assert result.selected_sessions[1] is not changed
    assert result.selected_sessions[1] == changed
    assert all(map(lambda a, b: a is b, result.selected_sessions[2:], held.selected_sessions[2:]))
    assert _same_native(result, _schedule_copy(prepared))


def test_a_tampered_held_session_is_never_reused() -> None:
    held, fresh = _schedule(), _schedule()
    object.__setattr__(held.selected_sessions[0], "received_mono_ns", 1)
    result = _schedule_copy(_schedule_pass(fresh), held)
    assert result.selected_sessions[0] is not held.selected_sessions[0]
    assert result.selected_sessions[0] == fresh.selected_sessions[0]
    assert result.selected_sessions[1] is held.selected_sessions[1]
