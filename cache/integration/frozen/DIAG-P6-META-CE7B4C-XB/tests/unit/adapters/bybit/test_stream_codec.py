"""The Bybit stream decoder (task MV7 ``stream_codec.py``) on CAPTURED frames (``data/ws_*.json``).

The book frames go on into the MV6 ``BybitBookSync``, so the replay checks the decoder and the sync
together against a plain dictionary book. A test that changes a captured frame says SYNTHETIC.
"""

import copy
import json
from decimal import Decimal
from typing import Any

import pytest

from tests.unit.adapters.bybit.support import compact, ws_messages, ws_texts
from trader.adapters.bybit.parse_market import BybitSide
from trader.adapters.bybit.stream_codec import (
    REASON_NO_TOPIC,
    REASON_NOT_JSON,
    BybitBookEvent,
    BybitKlineEvent,
    BybitLiquidationEvent,
    BybitTickerEvent,
    BybitTickerMerger,
    BybitTradeEvent,
    TickerFrameKind,
    decode_frame,
)
from trader_domain.candles import Timeframe
from trader_domain.market_ports import MalformedFrame, UnknownEvent
from trader_domain.order_book import BookView
from trader_domain.stream_seam import ControlMethod, DialectReply, DialectReplyKind
from trader_domain.ws_book import BookSyncState, BybitBookSync, BybitFrameKind, Resync


def decoded(name: str) -> list[Any]:
    return [decode_frame(text) for text in ws_texts(name)]


# --- control replies (task MV5's decoder) -------------------------------------------------------


def test_the_captured_control_replies_are_dialect_replies() -> None:
    replies = decoded("ws_control.json")
    assert all(isinstance(reply, DialectReply) for reply in replies)
    kinds = [(reply.kind, reply.method) for reply in replies]
    assert kinds.count((DialectReplyKind.ACK, ControlMethod.SUBSCRIBE)) == 5
    assert kinds.count((DialectReplyKind.PONG, ControlMethod.PING)) == 2
    assert (DialectReplyKind.ACK, ControlMethod.UNSUBSCRIBE) in kinds
    refused = [reply for reply in replies if reply.kind is DialectReplyKind.ERROR]
    assert len(refused) == 1
    assert "handler not found" in refused[0].error_message


# --- order book -----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "depth"), [("ws_orderbook50_btcusdt.json", 50), ("ws_orderbook1_btcusdt.json", 1)]
)
def test_every_captured_book_frame_is_a_book_event(name: str, depth: int) -> None:
    messages = ws_messages(name)
    for message, event in zip(messages, decoded(name), strict=True):
        assert isinstance(event, BybitBookEvent)
        frame = event.frame
        assert (frame.symbol, frame.depth) == ("BTCUSDT", depth)
        assert frame.kind is BybitFrameKind(message["type"])
        assert frame.update_id == message["data"]["u"]
        assert frame.ts_ms == message["ts"]
        assert event.seq == message["data"]["seq"]
        assert event.cts_ms == message["cts"]
        assert frame.bids == tuple((Decimal(p), Decimal(q)) for p, q in message["data"]["b"])


def test_the_book_replay_through_the_decoder_stays_synced_and_matches_a_plain_book() -> None:
    """The MV5 seam route, this decoder and the MV6 sync together on 41 CAPTURED frames."""
    sync = BybitBookSync("BTCUSDT", 50)
    bids: dict[Decimal, Decimal] = {}
    asks: dict[Decimal, Decimal] = {}
    for message, event in zip(
        ws_messages("ws_orderbook50_btcusdt.json"),
        decoded("ws_orderbook50_btcusdt.json"),
        strict=True,
    ):
        assert isinstance(event, BybitBookEvent)
        if message["type"] == "snapshot":
            bids, asks = {}, {}
        for side, rows in ((bids, message["data"]["b"]), (asks, message["data"]["a"])):
            for price, size in rows:
                if Decimal(size) == 0:
                    side.pop(Decimal(price), None)
                else:
                    side[Decimal(price)] = Decimal(size)
        view = sync.apply(event.frame)
        assert isinstance(view, BookView)
        assert list(view.bids) == sorted(bids.items(), reverse=True)
        assert list(view.asks) == sorted(asks.items())
    assert sync.state is BookSyncState.SYNCED
    assert sync.last_update_id == ws_messages("ws_orderbook50_btcusdt.json")[-1]["data"]["u"]


def test_a_skipped_book_frame_reaches_the_sync_as_a_gap() -> None:
    sync = BybitBookSync("BTCUSDT", 50)
    events = decoded("ws_orderbook50_btcusdt.json")
    assert isinstance(sync.apply(events[0].frame), BookView)
    outcome = sync.apply(events[2].frame)  # events[1] lost
    assert isinstance(outcome, Resync)
    assert outcome.resubscribe


def test_a_book_frame_of_another_symbol_or_with_a_bad_level_is_malformed() -> None:
    """SYNTHETIC: a captured delta with ``data.s`` changed, and with a size in exponent form."""
    message = ws_messages("ws_orderbook50_btcusdt.json")[1]
    other = copy.deepcopy(message)
    other["data"]["s"] = "ETHUSDT"
    malformed = decode_frame(compact(other))
    assert isinstance(malformed, MalformedFrame)
    assert malformed.stream == "orderbook.50.BTCUSDT"
    assert "wrong_symbol" in malformed.reason
    bad = copy.deepcopy(message)
    bad["data"]["b"][0][1] = "1e-3"
    assert isinstance(decode_frame(compact(bad)), MalformedFrame)
    unknown_type = copy.deepcopy(message)
    unknown_type["type"] = "patch"
    rejected = decode_frame(compact(unknown_type))
    assert isinstance(rejected, MalformedFrame)
    assert "not_snapshot_or_delta" in rejected.reason


# --- tickers (mutation M7-3) ----------------------------------------------------------------------


def test_the_captured_ticker_frames_name_only_their_fields() -> None:
    messages = ws_messages("ws_tickers_btcusdt.json")
    events = decoded("ws_tickers_btcusdt.json")
    assert all(isinstance(event, BybitTickerEvent) for event in events)
    snapshot, first_delta = events[0], events[1]
    assert snapshot.kind is TickerFrameKind.SNAPSHOT
    assert first_delta.kind is TickerFrameKind.DELTA
    assert set(first_delta.fields) == {"ask_price", "ask_size"}
    assert first_delta.fields["ask_size"] == Decimal(messages[1]["data"]["ask1Size"])
    assert (first_delta.ts_ms, first_delta.cross_seq) == (messages[1]["ts"], messages[1]["cs"])


def test_a_delta_changes_only_what_it_names() -> None:
    """Mutation M7-3: a merge that sets the omitted fields to None goes RED here."""
    merger = BybitTickerMerger()
    events = decoded("ws_tickers_btcusdt.json")
    messages = ws_messages("ws_tickers_btcusdt.json")
    first = merger.apply(events[0])
    assert first is not None
    assert first.mark_price == Decimal(messages[0]["data"]["markPrice"])
    merged = merger.apply(events[1])
    assert merged is not None
    assert merged.ask_size == Decimal(messages[1]["data"]["ask1Size"])
    assert merged.mark_price == first.mark_price
    assert merged.funding_rate == first.funding_rate == Decimal(messages[0]["data"]["fundingRate"])
    assert merged.bid_price == first.bid_price
    for event in events[2:]:
        merged = merger.apply(event)
    assert merged is not None
    # replayed by hand: the latest value of every field the frames named
    latest: dict[str, str] = {}
    for message in messages:
        latest.update(message["data"])
    assert merged.ask_price == Decimal(latest["ask1Price"])
    assert merged.last_price == Decimal(latest["lastPrice"])
    assert merged.next_funding_ms == int(latest["nextFundingTime"])
    assert merger.ticker("BTCUSDT") == merged


def test_a_field_sent_empty_is_cleared_and_a_delta_without_a_snapshot_is_counted() -> None:
    """SYNTHETIC: a delta whose ``bid1Price`` is "" (the venue's "no value")."""
    merger = BybitTickerMerger()
    events = decoded("ws_tickers_btcusdt.json")
    assert merger.apply(events[1]) is None
    assert merger.orphan_deltas == 1
    merger.apply(events[0])
    cleared = copy.deepcopy(ws_messages("ws_tickers_btcusdt.json")[1])
    cleared["data"] = {"symbol": "BTCUSDT", "bid1Price": "", "bid1Size": ""}
    event = decode_frame(compact(cleared))
    assert isinstance(event, BybitTickerEvent)
    merged = merger.apply(event)
    assert merged is not None
    assert (merged.bid_price, merged.bid_size) == (None, None)
    assert merged.mark_price is not None
    merger.forget("BTCUSDT")
    assert merger.ticker("BTCUSDT") is None


def test_a_ticker_event_cannot_name_a_field_a_ticker_does_not_have() -> None:
    with pytest.raises(ValueError, match="ticker attributes"):
        BybitTickerEvent(
            topic="tickers.BTCUSDT",
            kind=TickerFrameKind.DELTA,
            symbol="BTCUSDT",
            fields={"symbol": "X"},
            ts_ms=1,
            cross_seq=None,
        )


# --- trades, liquidations, klines -----------------------------------------------------------------


def test_the_captured_trade_batches() -> None:
    messages = ws_messages("ws_public_trade_btcusdt.json")
    for message, event in zip(messages, decoded("ws_public_trade_btcusdt.json"), strict=True):
        assert isinstance(event, BybitTradeEvent)
        assert len(event.trades) == len(message["data"])
        for trade, row in zip(event.trades, message["data"], strict=True):
            assert (trade.exec_id, trade.price, trade.size, trade.time_ms) == (
                row["i"],
                Decimal(row["p"]),
                Decimal(row["v"]),
                row["T"],
            )
            assert trade.side is BybitSide(row["S"])
            assert (trade.block_trade, trade.rpi_trade, trade.seq) == (
                row["BT"],
                row["RPI"],
                row["seq"],
            )


def test_the_captured_liquidations() -> None:
    events = decoded("ws_all_liquidation.json")
    assert len(events) == 3
    for event in events:
        assert isinstance(event, BybitLiquidationEvent)
        assert event.symbol == "ETHUSDT"
        assert all(item.side is BybitSide.BUY for item in event.liquidations)


def test_the_kline_frame_that_closes_a_minute_carries_the_next_bar() -> None:
    events = decoded("ws_kline_1_btcusdt.json")
    assert all(isinstance(event, BybitKlineEvent) for event in events)
    closing = next(event for event in events if len(event.bars) == 2)
    closed, opened = closing.bars
    assert (closed.confirmed, opened.confirmed) == (True, False)
    assert opened.bar.start_ms == closed.bar.end_ms + 1
    assert closing.timeframe is Timeframe.M1
    assert closed.bar.volume == Decimal("31.562")


def test_a_kline_frame_of_another_interval_is_malformed() -> None:
    """SYNTHETIC: a captured kline frame whose bar says interval 5."""
    message = copy.deepcopy(ws_messages("ws_kline_1_btcusdt.json")[0])
    message["data"][0]["interval"] = "5"
    malformed = decode_frame(compact(message))
    assert isinstance(malformed, MalformedFrame)
    assert "not_the_topic_interval" in malformed.reason


# --- never an exception ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("not json", REASON_NOT_JSON),
        ("[1, 2]", "not_an_object"),
        ('{"data": {}}', REASON_NO_TOPIC),
        ('{"topic": 5}', REASON_NO_TOPIC),
        ('{"topic": "tickers.BTCUSDT", "type": "snapshot"}', "data:missing"),
        ('{"topic": "orderbook.50.BTCUSDT", "type": "delta", "data": []}', "not_an_object"),
        ('{"topic": "kline.1.BTCUSDT", "data": [{"interval": "1"}], "ts": 1}', "missing"),
        ('{"topic": "tickers.BTCUSDT", "ts": NaN}', REASON_NOT_JSON),
    ],
)
def test_a_bad_frame_is_malformed_with_a_reason(text: str, reason: str) -> None:
    frame = decode_frame(text)
    assert isinstance(frame, MalformedFrame)
    assert reason in frame.reason
    assert len(frame.sample) <= 80


@pytest.mark.parametrize(
    "topic",
    ["orderbook.200.BTCUSDT", "kline.7.BTCUSDT", "insurance.USDT", "liquidation.BTCUSDT", "a b"],
)
def test_a_topic_the_catalog_does_not_build_is_an_unknown_event(topic: str) -> None:
    frame = decode_frame(json.dumps({"topic": topic, "type": "snapshot", "data": {}, "ts": 1}))
    assert isinstance(frame, UnknownEvent)
    assert frame.stream == (None if " " in topic else topic)


def test_a_frame_that_is_not_text_is_malformed() -> None:
    assert isinstance(decode_frame(b"{}"), MalformedFrame)  # type: ignore[arg-type]
