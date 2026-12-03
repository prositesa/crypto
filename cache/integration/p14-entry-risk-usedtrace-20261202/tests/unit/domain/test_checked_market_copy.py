"""The checked-value hop at the measured terminal boundary: validate once, never copy.

Real original constructors are counted without replacing a program function. Every
owned value checked its own fields when it was built and is frozen afterwards (user
decision OQ1), so the hop returns the same value and constructs nothing. These controls
qualify that cost, never currentness or ENTRY.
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
def test_checked_hop_returns_the_same_frozen_value_and_constructs_nothing(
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
    # The value checked its fields when it was built; the hop rebuilds nothing.
    assert count[0] == 0
    assert copied is offered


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
