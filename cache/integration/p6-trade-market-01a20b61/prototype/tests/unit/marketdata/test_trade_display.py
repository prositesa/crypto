"""Real retained display data, serving lifetimes and bounded recent execution prints."""

from dataclasses import replace
from decimal import Decimal

import pytest

from tests.unit.domain.market_support import captured_record
from trader.marketdata.trade_display import RECENT_TRADES, TradeDisplayStore
from trader_domain.contract_family import ContractVenue
from trader_domain.market_models import DataSource
from trader_domain.trade_display import (
    AggregateTrade,
    OpenInterestRead,
    Ticker24hPageRead,
    Ticker24hTick,
    TradeDisplayChange,
    TradeOpenInterest,
    TradeVolumeUnit,
)


def _store() -> tuple[TradeDisplayStore, list[tuple[TradeDisplayChange, int]]]:
    records = {
        record.symbol: record
        for record in (captured_record("fapi", "BTCUSDT"), captured_record("dapi", "BTCUSD_PERP"))
    }
    changes: list[tuple[TradeDisplayChange, int]] = []
    store = TradeDisplayStore(records.get, lambda change, at: changes.append((change, at)))
    store.adopt_connection("fstream/market", 1, 1)
    return store, changes


def _tick(symbol: str = "BTCUSDT", tag: int = 1) -> Ticker24hTick:
    return Ticker24hTick(
        symbol=symbol,
        venue_tag=tag,
        event_ms=1_790_000_000_100,
        price_change=Decimal("100.5"),
        price_change_percent=Decimal("0.5"),
        weighted_average_price=Decimal("19950.25"),
        last_price=Decimal("20100.5"),
        last_quantity=Decimal(2),
        open_price=Decimal(20000),
        high_price=Decimal(20200),
        low_price=Decimal(19800),
        volume=Decimal(1000),
        counter_volume=Decimal(50),
        open_time_ms=1_789_913_600_000,
        close_time_ms=1_790_000_000_000,
        first_trade_id=40,
        last_trade_id=80,
        trade_count=41,
    )


def _apply(store: TradeDisplayStore, tick: Ticker24hTick, *, generation: int = 1) -> bool:
    return store.apply_ticker(
        tick,
        received_mono_ns=1234,
        source=DataSource.STREAM,
        connection="fstream/market",
        generation=generation,
    )


@pytest.mark.parametrize(
    "symbol,tag,venue,unit",
    [
        ("BTCUSDT", 1, ContractVenue.USD_M, TradeVolumeUnit.BASE_QUOTE),
        ("BTCUSD_PERP", 2, ContractVenue.COIN_M, TradeVolumeUnit.CONTRACT_BASE),
    ],
)
def test_retains_original_ticker_receipt_and_actual_segment_units(
    symbol: str, tag: int, venue: ContractVenue, unit: TradeVolumeUnit
) -> None:
    store, changes = _store()
    assert _apply(store, _tick(symbol, tag))
    observed = store.ticker(symbol)
    assert observed is not None
    assert observed.received_mono_ns == 1234
    assert observed.source is DataSource.STREAM
    assert observed.ticker.venue is venue
    assert observed.ticker.volume_unit is unit
    assert observed.ticker.volume == Decimal(1000)
    assert observed.ticker.counter_volume == Decimal(50)
    assert changes[-1][1] == 1234


def test_ghost_or_mismatched_external_venue_cannot_replace_real_ticker() -> None:
    store, _changes = _store()
    assert _apply(store, _tick())
    original = store.ticker("BTCUSDT")
    assert not _apply(store, _tick("GHOST", 1))
    assert not _apply(store, _tick("BTCUSDT", 2))
    assert not _apply(store, _tick("BTCUSDT", 19))
    assert store.ticker("BTCUSDT") == original


def test_warming_or_retired_generation_does_not_publish_and_old_teardown_spares_new() -> None:
    store, _changes = _store()
    assert _apply(store, _tick())
    assert not _apply(store, _tick(), generation=2)
    store.adopt_connection("fstream/market", 2, 2000)
    assert store.ticker("BTCUSDT") is None
    assert not _apply(store, _tick(), generation=1)
    assert _apply(store, _tick(), generation=2)
    store.connection_lost("fstream/market", 1, 3000)
    assert store.ticker("BTCUSDT") is not None
    store.connection_lost("fstream/market", 2, 4000)
    assert store.ticker("BTCUSDT") is None


def test_late_seed_cannot_overwrite_newer_stream_window_or_survive_its_connection() -> None:
    store, _changes = _store()
    assert _apply(store, _tick())
    original = store.ticker("BTCUSDT")
    assert original is not None
    older = replace(original.ticker, close_time_ms=original.ticker.close_time_ms - 1)
    read = Ticker24hPageRead(
        venue=ContractVenue.USD_M, ticks=(older,), body_available_mono_ns=2345
    )
    assert store.apply_seed(read, connection="fstream/market", generation=1) == 0
    assert store.ticker("BTCUSDT") == original
    store.connection_lost("fstream/market", 1, 3000)
    assert store.apply_seed(read, connection="fstream/market", generation=1) == 0
    assert store.ticker("BTCUSDT") is None


def test_recent_prints_are_selected_bounded_ordered_and_clear_at_last_release() -> None:
    store, _changes = _store()
    trade = AggregateTrade(
        symbol="BTCUSDT", venue_tag=1, event_ms=1001, trade_ms=1000, aggregate_id=1,
        price=Decimal(20000), quantity=Decimal(2), first_trade_id=1, last_trade_id=2,
        buyer_maker=True,
    )
    assert not store.apply_trade(trade, received_mono_ns=100, connection="fstream/market", generation=1)
    store.set_selected(("BTCUSDT",))
    for index in range(1, RECENT_TRADES + 13):
        assert store.apply_trade(
            replace(trade, aggregate_id=index), received_mono_ns=100 + index,
            connection="fstream/market", generation=1,
        )
    prints = store.trades("BTCUSDT")
    assert len(prints) == RECENT_TRADES
    assert prints[0].trade.aggregate_id == 13
    assert prints[-1].trade.aggregate_id == RECENT_TRADES + 12
    assert prints[-1].received_mono_ns == 100 + RECENT_TRADES + 12
    assert prints[-1].trade.buyer_maker is True
    assert not store.apply_trade(trade, received_mono_ns=300, connection="fstream/market", generation=1)
    assert store.trades("BTCUSDT") == prints
    store.set_selected(())
    assert store.trades("BTCUSDT") == ()


def test_open_interest_failure_removes_available_value_without_changing_other_components() -> None:
    store, _changes = _store()
    assert _apply(store, _tick())
    ticker = store.ticker("BTCUSDT")
    store.set_selected(("BTCUSDT",))
    read = OpenInterestRead(
        interest=TradeOpenInterest(
            symbol="BTCUSDT", venue=ContractVenue.USD_M, exchange_ms=1000, quantity=Decimal(25)
        ),
        body_available_mono_ns=3000,
    )
    assert store.apply_open_interest(read)
    observed = store.open_interest("BTCUSDT")
    assert observed is not None and observed.received_mono_ns == 3000
    store.open_interest_failed("BTCUSDT", 4000)
    assert store.open_interest("BTCUSDT") is None
    assert store.ticker("BTCUSDT") == ticker
    store.set_selected(())
    assert not store.apply_open_interest(read)
