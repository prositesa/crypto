"""Full native DATA copies at the measured checked-value boundary.

Real original constructors are counted without replacing a program function.
These controls qualify copying and detachment, never currentness or ENTRY.
"""

import json
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import fields
from decimal import Decimal
from pathlib import Path
from types import CodeType, FunctionType
from typing import cast, get_args, get_origin

import pytest

from trader.adapters.binance.parse_market_rest import parse_trading_schedule
from trader_domain.candles import Candle
from trader_domain.contract_family import ContractRecord, ContractVenue
from trader_domain.market_models import DataSource, MarkPriceTick, SymbolSnapshot, TradingSchedule
from trader_domain.market_source import (
    _CANDLE_TYPES,
    _SERIES_FIELDS,
    OriginalTimeBasis,
    OwnedInstrument,
    OwnedSchedule,
    OwnedSeries,
    OwnedSession,
    _copy_market_value,
    _InstrumentUpdate,
    _ScheduleUpdate,
    _SeriesPassUpdate,
)
from trader_domain.venues import InstrumentKey

ROOT = Path(__file__).resolve().parents[3]


def _instrument(symbol: str = "BTCUSDT") -> OwnedInstrument:
    record = ContractRecord(
        symbol=symbol,
        pair=symbol,
        venue=ContractVenue.USD_M,
        contract_type_raw="PERPETUAL",
        status_raw="TRADING",
        underlying_raw="COIN",
        base_asset="BTC",
        quote_asset="USDT",
        margin_asset="USDT",
        tick_size=Decimal("0.10"),
        step_size=Decimal("0.0010"),
        min_price=Decimal("0.10"),
        max_price=Decimal(1000000),
    )
    mark = MarkPriceTick(
        symbol=symbol,
        mark=Decimal("65000.10"),
        index=Decimal("65000.00"),
        next_funding_ms=99_999,
        event_ms=1_000,
        source=DataSource.STREAM,
        funding_rate=Decimal("0.00010000"),
        venue_tag=1,
    )
    snapshot = SymbolSnapshot(record=record, mark=mark, mark_received_mono_ns=5_000)
    return OwnedInstrument(snapshot, None, "native-mark", None, 4_000, 12.5, 4_500)


def _schedule() -> OwnedSchedule:
    path = ROOT / "tests/unit/binance_market/rest_data/trading_schedule.json"
    parsed = parse_trading_schedule(json.loads(path.read_text(encoding="utf-8")), 6_000)
    assert parsed.rejected == 0
    assert len(parsed.value.sessions) == 147
    selected = tuple(
        OwnedSession(state, 5_000 + index, 6_000 + index, DataSource.STREAM)
        for index, state in enumerate(parsed.value.sessions[:6])
    )
    return OwnedSchedule(parsed.value, 7_000, OriginalTimeBasis.HOST_UTC_UNMAPPED, selected)


@contextmanager
def _count_original_constructor(kind: type[object]) -> Iterator[list[int]]:
    code = cast("FunctionType", vars(kind)["__init__"]).__code__
    monitor = sys.monitoring
    before = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index in range(6) if before[index] is None)
    count = [0]

    def entered(actual: CodeType, _offset: int) -> None:
        assert actual is code
        count[0] += 1

    monitor.use_tool_id(tool, "checked-market-copy-original-constructor")
    try:
        assert monitor.get_events(tool) == 0
        assert monitor.register_callback(tool, monitor.events.PY_START, entered) is None
        monitor.set_local_events(tool, code, monitor.events.PY_START)
        yield count
    finally:
        monitor.set_local_events(tool, code, 0)
        monitor.register_callback(tool, monitor.events.PY_START, None)
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(index) for index in range(6)) == before


@pytest.mark.parametrize("subject", ["instrument", "schedule"])
@pytest.mark.parametrize("wrapped", [False, True])
def test_checked_copy_detaches_full_values_with_exact_original_constructor_count(
    subject: str, wrapped: bool
) -> None:
    value: OwnedInstrument | OwnedSchedule
    offered: object
    terminal: type[object]
    if subject == "instrument":
        value = _instrument()
        offered = (
            _InstrumentUpdate(InstrumentKey(ContractVenue.USD_M, "BTCUSDT"), value)
            if wrapped
            else value
        )
        terminal = SymbolSnapshot
    else:
        value = _schedule()
        offered = _ScheduleUpdate(value) if wrapped else value
        terminal = TradingSchedule
    with _count_original_constructor(terminal) as count:
        copied = _copy_market_value(offered, type(offered))
    # The original checked constructor alone validates and detaches the complete value.
    assert count[0] == 1
    assert type(copied) is type(offered)
    assert copied == offered
    assert copied is not offered


def test_original_and_independent_capture_cannot_mutate_each_others_contract_or_mark() -> None:
    value = _instrument()
    copied = _copy_market_value(value, OwnedInstrument)
    expected_record = copied.snapshot.record.model_dump_json()
    expected_mark = copied.snapshot.mark
    assert expected_mark is not None
    assert expected_mark.funding_rate is not None
    expected_mark_record = expected_mark.to_record()
    expected_rate = expected_mark.funding_rate.as_tuple()
    value.snapshot.record.__dict__["tick_size"] = Decimal(999)
    assert value.snapshot.mark is not None
    object.__setattr__(value.snapshot.mark, "mark", Decimal(1))
    assert copied.snapshot.record.model_dump_json() == expected_record
    held_mark = copied.snapshot.mark
    assert held_mark is not None
    assert held_mark.funding_rate is not None
    assert held_mark.to_record() == expected_mark_record
    assert held_mark.funding_rate.as_tuple() == expected_rate
    public = _copy_market_value(copied, OwnedInstrument)
    public.snapshot.record.__dict__["margin_asset"] = "OTHER"
    assert public.snapshot.mark is not None
    object.__setattr__(public.snapshot.mark, "event_ms", 2_000)
    assert copied.snapshot.record.model_dump_json() == expected_record
    assert held_mark.to_record() == expected_mark_record


def test_full_147_session_schedule_and_receipts_are_detached_in_both_directions() -> None:
    value = _schedule()
    copied = _copy_market_value(value, OwnedSchedule)
    before = tuple(state.to_record() for state in copied.schedule.sessions)
    selected = tuple(state.state.to_record() for state in copied.selected_sessions)
    object.__setattr__(value.schedule.sessions[0], "start_ms", 1)
    object.__setattr__(value.selected_sessions[0].state, "event_ms", 123)
    assert tuple(state.to_record() for state in copied.schedule.sessions) == before
    assert tuple(state.state.to_record() for state in copied.selected_sessions) == selected
    public = _copy_market_value(copied, OwnedSchedule)
    object.__setattr__(public.schedule.sessions[-1], "end_ms", 2)
    assert tuple(state.to_record() for state in copied.schedule.sessions) == before
    assert copied.accepted_mono_ns == 7_000
    assert copied.read_time_basis is OriginalTimeBasis.HOST_UTC_UNMAPPED


def test_61_distinct_contract_values_keep_every_declared_original_without_sharing() -> None:
    values = tuple(_instrument(f"ASSET{index}USDT") for index in range(61))
    copies = tuple(_copy_market_value(value, OwnedInstrument) for value in values)
    assert len(copies) == len(values) == 61
    for original, copied in zip(values, copies, strict=True):
        assert copied == original
        assert (
            copied.snapshot.record.model_dump_json() == original.snapshot.record.model_dump_json()
        )
        assert copied.snapshot.record is not original.snapshot.record
        assert copied.snapshot.mark is not original.snapshot.mark


@pytest.mark.parametrize("subject", ["instrument", "schedule"])
@pytest.mark.parametrize("damage", ["foreign_nested", "bool_as_int", "missing"])
def test_original_strict_fields_refuse_foreign_getters_and_restore(
    subject: str, damage: str
) -> None:
    value = _instrument() if subject == "instrument" else _schedule()
    kind = type(value)
    calls: list[str] = []

    class Foreign:
        def __getattribute__(self, name: str) -> object:
            calls.append(name)
            raise AssertionError("foreign field getter ran")

    name = (
        ("snapshot" if subject == "instrument" else "schedule")
        if damage == "foreign_nested"
        else ("tracked_since_mono_ns" if subject == "instrument" else "accepted_mono_ns")
    )
    original = getattr(value, name)
    if damage == "missing":
        object.__delattr__(value, name)
    else:
        object.__setattr__(value, name, Foreign() if damage == "foreign_nested" else True)
    error = ValueError if damage == "missing" else TypeError
    try:
        with pytest.raises(error):
            _copy_market_value(value, kind)
        assert calls == []
    finally:
        object.__setattr__(value, name, original)
    assert _copy_market_value(value, kind) == value


def test_series_pass_mirrors_owned_series_and_candle_field_types_are_plain_classes() -> None:
    # _copy_series_pass reads the pass by the OwnedSeries field names, so a field declared only
    # on the pass would be dropped silently; bar reuse compares exact field types, so a string
    # or generic Candle annotation would silently disable it.
    assert tuple(item.name for item in fields(_SeriesPassUpdate)) == _SERIES_FIELDS
    history: object = OwnedSeries.__annotations__["closed"]
    assert get_origin(history) is tuple
    assert get_args(history) == (Candle, Ellipsis)
    assert _CANDLE_TYPES
    assert all(isinstance(kind, type) for kind in _CANDLE_TYPES)
