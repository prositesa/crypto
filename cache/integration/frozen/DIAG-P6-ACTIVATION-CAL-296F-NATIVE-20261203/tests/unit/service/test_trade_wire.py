"""Closed Trade read-only frames, real JSON corruption and the largest bounded display."""

import json
from dataclasses import replace
from decimal import Decimal

import pytest
from pydantic import ValidationError

from tests.unit.domain.candle_support import BASE_OPEN_MS, make_candle
from tests.unit.domain.market_support import captured_listing, make_record
from trader_domain import health_wire as wire
from trader_domain import trade_display as td
from trader_domain.canonical_json import canonical_bytes
from trader_domain.market_models import DataSource, SymbolSnapshot
from trader_domain.market_quality import aggregate_global, excluded_verdict
from trader_domain.order_book import BookState


def _detail() -> td.TradeSymbolDetail:
    record = make_record()
    ticker = td.TradeTicker24h(
        symbol=record.symbol,
        event_ms=10,
        price_change=Decimal(-1),
        price_change_percent=Decimal(-1),
        weighted_average_price=Decimal(100),
        last_price=Decimal(100),
        last_quantity=Decimal(1),
        open_price=Decimal(101),
        high_price=Decimal(110),
        low_price=Decimal(90),
        volume=Decimal(1000),
        counter_volume=Decimal(100000),
        open_time_ms=0,
        close_time_ms=10,
        first_trade_id=0,
        last_trade_id=49,
        trade_count=50,
        venue=record.venue,
        volume_unit=td.TradeVolumeUnit.BASE_QUOTE,
    )
    return td.TradeSymbolDetail(
        as_of_mono_ns=20,
        selection=td.TradeSelectionState.SELECTED,
        record=record,
        snapshot=SymbolSnapshot(record=record),
        verdict=excluded_verdict(record.symbol, 20),
        ticker24h=td.ObservedTicker24h(
            ticker=ticker,
            received_mono_ns=10,
            source=DataSource.STREAM,
            connection="fstream/public",
            generation=1,
        ),
        open_interest=td.ObservedOpenInterest(
            interest=td.TradeOpenInterest(
                symbol=record.symbol, venue=record.venue, exchange_ms=10, quantity=Decimal(12)
            ),
            received_mono_ns=10,
        ),
        book=td.TradeBookView(
            symbol=record.symbol,
            version=1,
            last_update_id=1,
            state=BookState.SYNCED,
            bids=tuple((Decimal(99 - i), Decimal(1)) for i in range(20)),
            asks=tuple((Decimal(101 + i), Decimal(1)) for i in range(20)),
            bid_frontier=Decimal(80),
            ask_frontier=Decimal(120),
            complete_bid=False,
            complete_ask=False,
        ),
        book_verified_mono_ns=10,
        closed_candles=tuple(
            make_candle(open_time_ms=BASE_OPEN_MS + i * 60_000) for i in range(120)
        ),
        forming_candle=make_candle(open_time_ms=BASE_OPEN_MS + 120 * 60_000, closed=False),
        candle_observed_mono_ns=10,
        forming_received_mono_ns=10,
        recent_trades=tuple(
            td.ObservedAggregateTrade(
                trade=td.AggregateTrade(
                    symbol=record.symbol,
                    event_ms=10,
                    trade_ms=10,
                    aggregate_id=i,
                    price=Decimal(100),
                    quantity=Decimal(1),
                    first_trade_id=i,
                    last_trade_id=i,
                    buyer_maker=True,
                ),
                venue=record.venue,
                received_mono_ns=10,
                connection="fstream/public",
                generation=1,
            )
            for i in range(50)
        ),
    )


def _page() -> td.TradeUniversePage:
    detail = _detail()
    return td.TradeUniversePage(
        as_of_mono_ns=20,
        revision=7,
        rows=(
            td.TradeUniverseRow(
                record=detail.record,
                snapshot=detail.snapshot,
                verdict=detail.verdict,
                ticker24h=detail.ticker24h,
            ),
        ),
        next_after=None,
    )


def _frame(document: object) -> bytes:
    raw = canonical_bytes(document)
    return len(raw).to_bytes(4, "big") + raw


def test_optional_detail_selection_retains_legacy_bytes_and_strict_new_boolean() -> None:
    legacy = wire.market_channel_request(("BTCUSDT",), "m")
    original = {"v": 1, "request_id": "m", "verb": "market.subscribe", "symbols": ["BTCUSDT"]}
    assert legacy == _frame(original)
    decoded = wire.decode_request(legacy)
    explicit = wire.decode_request(_frame(original | {"details": False}))
    assert isinstance(decoded, wire.SubscribeRequest)
    assert decoded.details is False
    assert isinstance(explicit, wire.SubscribeRequest)
    assert explicit.details is False
    selected = wire.market_channel_request(("BTCUSDT",), "m", details=True)
    decoded = wire.decode_request(selected)
    assert isinstance(decoded, wire.SubscribeRequest)
    assert decoded.details is True
    for flag in (1, 0, "true", None):
        with pytest.raises(wire.WireError):
            wire.decode_request(_frame(original | {"details": flag}))


def test_trade_request_families_roundtrip_and_page_continuation_needs_exact_revision() -> None:
    page = wire.trade_universe_request("u", after="BTCUSDT", revision=7, limit=1)
    assert wire.decode_request(page) == wire.TradeUniverseRequest(
        v=1,
        request_id="u",
        verb="trade.universe",
        after="BTCUSDT",
        revision=7,
        limit=1,
    )
    detail = wire.trade_detail_request("d", "BTCUSDT")
    assert wire.decode_request(detail) == wire.TradeDetailRequest(
        v=1,
        request_id="d",
        verb="trade.detail",
        symbol="BTCUSDT",
    )
    for change in (
        {"limit": 0},
        {"limit": 65},
        {"limit": True},
        {"revision": True},
        {"revision": None},
        {"unknown": True},
    ):
        document = json.loads(page[4:]) | change
        with pytest.raises(wire.WireError):
            wire.decode_request(_frame(document))


def test_trade_unicode_symbols_roundtrip_in_continuation_and_detail() -> None:
    symbols = tuple(
        record.symbol
        for record in captured_listing("fapi").records
        if record.is_trading and not record.symbol.isascii()
    )
    assert symbols
    for symbol in (*symbols, "界" * 60 + "USDT"):
        request = wire.TradeUniverseRequest(
            v=1, request_id="u", verb="trade.universe", after=symbol, revision=7, limit=2
        )
        assert (
            wire.decode_request(wire.trade_universe_request("u", after=symbol, revision=7, limit=2))
            == request
        )
        assert wire.decode_request(
            wire.trade_detail_request("d", symbol)
        ) == wire.TradeDetailRequest(v=1, request_id="d", verb="trade.detail", symbol=symbol)
        reply = wire.TradeDetailReply(
            v=1, request_id="d", verb="trade.detail", symbol=symbol, detail=None
        )
        assert wire.decode_reply(wire.encode_reply(reply)) == reply
        with pytest.raises(ValidationError):
            wire.TradeUniverseRequest(
                v=1, request_id="u", verb="trade.universe", after=symbol, limit=2
            )


@pytest.mark.parametrize(
    "symbol", ["", "btcusdt", "BTC USDT", "BTC\x00USDT", "A" * 65, 123, True, b"BTCUSDT"]
)
def test_trade_symbols_preserve_original_domain_validation(symbol: object) -> None:
    with pytest.raises(ValidationError):
        wire.TradeUniverseRequest.model_validate(
            {"v": 1, "request_id": "u", "verb": "trade.universe", "after": symbol, "revision": 7},
            strict=True,
        )
    with pytest.raises(ValidationError):
        wire.TradeDetailRequest.model_validate(
            {"v": 1, "request_id": "d", "verb": "trade.detail", "symbol": symbol}, strict=True
        )


def test_complete_native_display_with_maximum_book_candles_and_prints_fits_real_frame() -> None:
    assert wire.MAX_FRAME_BYTES == 262144
    detail = _detail()
    frame = wire.encode_reply(
        wire.TradeDetailReply(
            v=1,
            request_id="d",
            verb="trade.detail",
            symbol="BTCUSDT",
            detail=detail,
        )
    )
    assert len(frame) <= wire.MAX_FRAME_BYTES + 4
    decoded = wire.trade_detail_state(frame, "d", "BTCUSDT")
    assert decoded == detail
    assert decoded is not None
    assert decoded.book is not None
    assert len(decoded.book.bids) == len(decoded.book.asks) == 20
    assert len(decoded.closed_candles) == 120
    assert len(decoded.recent_trades) == 50
    assert decoded.closed_candles[-1].closed
    assert decoded.forming_candle is not None
    assert not decoded.forming_candle.closed
    assert decoded.ticker24h is not None
    assert decoded.ticker24h.ticker.price_change == Decimal(-1)
    assert decoded.book.bids[0][0] == Decimal(99)
    with pytest.raises(wire.WireError):
        wire.trade_detail_state(frame, "other", "BTCUSDT")
    with pytest.raises(wire.WireError):
        wire.trade_detail_state(frame, "d", "ETHUSDT")


@pytest.mark.parametrize(
    "fault",
    [
        "book_cap",
        "candle_cap",
        "print_cap",
        "foreign_symbol",
        "negative_price",
        "future_receipt",
        "nan",
        "boolean_clock",
    ],
)
def test_actual_external_full_display_corruptions_are_rejected(fault: str) -> None:
    frame = wire.encode_reply(
        wire.TradeDetailReply(
            v=1,
            request_id="d",
            verb="trade.detail",
            symbol="BTCUSDT",
            detail=_detail(),
        )
    )
    document = json.loads(frame[4:])
    detail = document["detail"]
    if fault == "book_cap":
        detail["book"]["bids"].append(["1", "1"])
    elif fault == "candle_cap":
        detail["closed_candles"].append(detail["closed_candles"][-1])
    elif fault == "print_cap":
        detail["recent_trades"].append(detail["recent_trades"][-1])
    elif fault == "foreign_symbol":
        detail["recent_trades"][0]["trade"]["symbol"] = "ETHUSDT"
    elif fault == "negative_price":
        detail["ticker24h"]["ticker"]["last_price"] = "-1"
    elif fault == "future_receipt":
        detail["ticker24h"]["received_mono_ns"] = 21
    elif fault == "nan":
        detail["ticker24h"]["ticker"]["last_price"] = "NaN"
    elif fault == "boolean_clock":
        detail["as_of_mono_ns"] = True
    with pytest.raises(wire.WireError):
        wire.decode_reply(_frame(document))


def test_trade_page_scope_and_capacity_unknowns_remain_explicit() -> None:
    page = _page()
    frame = wire.encode_reply(
        wire.TradeUniverseReply(v=1, request_id="u", verb="trade.universe", page=page)
    )
    assert wire.trade_universe_state(frame, "u", revision=7, limit=1) == page
    for scope in ({"revision": 8}, {"limit": 0}, {"after": "BTCUSDT"}):
        with pytest.raises(wire.WireError):
            wire.trade_universe_state(frame, "u", **scope)
    unavailable = wire.encode_reply(
        wire.TradeDetailReply(
            v=1,
            request_id="d",
            verb="trade.detail",
            symbol="BTCUSDT",
            detail=None,
        )
    )
    assert wire.trade_detail_state(unavailable, "d", "BTCUSDT") is None
    capacity = replace(
        _detail(),
        selection=td.TradeSelectionState.CAPACITY,
        book=None,
        open_interest=None,
        closed_candles=(),
        forming_candle=None,
        recent_trades=(),
    )
    frame = wire.encode_reply(
        wire.TradeDetailReply(
            v=1,
            request_id="d",
            verb="trade.detail",
            symbol="BTCUSDT",
            detail=capacity,
        )
    )
    result = wire.trade_detail_state(frame, "d", "BTCUSDT")
    assert result is not None
    assert result.selection is td.TradeSelectionState.CAPACITY
    assert result.book is None
    assert result.recent_trades == ()


def test_only_correlated_explicit_listing_change_is_restartable() -> None:
    changed = wire.encode_reply(
        wire.ErrorReply(v=1, request_id="u", verb="error", code="PAGE_REVISION_CHANGED")
    )
    with pytest.raises(wire.TradePageChangedError):
        wire.trade_universe_state(changed, "u", after="BTCUSDT", revision=7)
    for request_id, code in (
        ("other", "PAGE_REVISION_CHANGED"),
        ("u", "UNAVAILABLE"),
        ("u", "LIMIT"),
        ("u", "BAD_REQUEST"),
    ):
        frame = wire.encode_reply(
            wire.ErrorReply.model_validate(
                {"v": 1, "request_id": request_id, "verb": "error", "code": code}, strict=True
            )
        )
        with pytest.raises(wire.WireError) as caught:
            wire.trade_universe_state(frame, "u", after="BTCUSDT", revision=7)
        assert not isinstance(caught.value, wire.TradePageChangedError)


@pytest.mark.parametrize("kind", [td.TradeDisplayKind.TICKER24H, td.TradeDisplayKind.UNAVAILABLE])
def test_actual_source_unavailability_clear_has_no_fabricated_market_row(
    kind: td.TradeDisplayKind,
) -> None:
    update = wire.MarketUpdate(
        v=1,
        request_id="m",
        verb="market.update",
        sequence=1,
        kind="DISPLAY",
        as_of_mono_ns=20,
        row=None,
        global_verdict=aggregate_global([], [], None, 20),
        dropped=0,
        conflated=0,
        rejected=0,
        display=td.TradeDisplayChange(symbol="BTCUSDT", kind=kind, ticker24h=None),
    )
    assert wire.market_channel_update(wire.encode_reply(update), "m") == update
    legacy = wire.MarketUpdate(
        v=1,
        request_id="m",
        verb="market.update",
        sequence=1,
        kind="GLOBAL",
        as_of_mono_ns=20,
        row=None,
        global_verdict=aggregate_global([], [], None, 20),
        dropped=0,
        conflated=0,
        rejected=0,
    )
    frame = wire.encode_reply(legacy)
    assert "display" not in json.loads(frame[4:])
    assert wire.market_channel_update(frame, "m") == legacy
