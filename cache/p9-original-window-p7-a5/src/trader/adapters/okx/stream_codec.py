"""Lossless MV8 public frames over native MV5 control replies and MV6 book frames.

The bounded OKX union retains venue batches, CONTRACT sizes, book sequence cursor,
trade counts/seqIds and candle confirmation. MV12 must project this richer union to
the Phase3 hub ports explicitly; the Binance DecodedFrame union cannot carry those
facts. No connection is opened and no local time is substituted for a missing venue
timestamp. Unknown/malformed frames are visible outcomes, never uncaught wire errors.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal

from trader.adapters.okx.parse_instruments import check_symbol
from trader.adapters.okx.parse_market import (
    OkxCandle,
    OkxFunding,
    OkxMarkPrice,
    OkxTicker,
    OkxTrade,
    book_levels,
    parse_candle_row,
    parse_funding_row,
    parse_mark_row,
    parse_ticker_row,
    parse_trade_row,
)
from trader.adapters.okx.parsing import (
    JsonError,
    ParseFailure,
    as_array,
    as_object,
    decimal_value,
    decode_json,
    integer_value,
    required,
    text_value,
)
from trader.adapters.okx.stream_catalog import OkxTopic
from trader_domain.market_models import safe_sample
from trader_domain.market_ports import MalformedFrame, UnknownEvent
from trader_domain.stream_seam import (
    ControlDialect,
    DialectReply,
    OkxChannelArg,
    StreamRoute,
    decode_dialect_reply,
)
from trader_domain.ws_book import OkxBookAction, OkxBookChannel, OkxBookFrame


@dataclass(frozen=True, slots=True)
class OkxTradeDetail:
    """A public trade plus source batching facts that REST does not provide."""

    trade: OkxTrade
    count: int
    seq_id: int


@dataclass(frozen=True, slots=True)
class OkxLiquidation:
    """One forced close: position side and close side remain different fields."""

    symbol: str
    position_side: str
    side: str
    size: Decimal
    bankruptcy_price: Decimal
    bankruptcy_loss: Decimal
    currency: str
    ts_ms: int


type OkxValue = (
    OkxBookFrame
    | OkxTicker
    | OkxFunding
    | OkxMarkPrice
    | OkxCandle
    | OkxTradeDetail
    | OkxLiquidation
)


@dataclass(frozen=True, slots=True)
class OkxDataEvent:
    """All rows of one frame in venue order, with its canonical public route/topic."""

    topic: str
    route: StreamRoute
    values: tuple[OkxValue, ...]


type OkxDecodedFrame = DialectReply | OkxDataEvent | UnknownEvent | MalformedFrame


def _book(row: Mapping[str, object], topic: OkxTopic, action: object) -> OkxBookFrame:
    if "instId" in row and row["instId"] != topic.symbol:
        raise ParseFailure("instId", "wrong_symbol")
    channel = OkxBookChannel(topic.channel)
    if channel is OkxBookChannel.BOOKS:
        kind = OkxBookAction(text_value(action, "action"))
        previous = required(row, "prevSeqId")
        previous_id = (
            -1 if type(previous) is int and previous == -1 else integer_value(previous, "prevSeqId")
        )
    else:
        kind, previous_id = None, None
        if action is not None or "prevSeqId" in row:
            raise ParseFailure("book", "unexpected_sequence_fields")
    return OkxBookFrame(
        channel,
        check_symbol(topic.symbol),
        kind,
        integer_value(required(row, "seqId"), "seqId"),
        previous_id,
        integer_value(required(row, "ts"), "ts"),
        book_levels(required(row, "bids"), "bids"),
        book_levels(required(row, "asks"), "asks"),
    )


def _liquidations(row: Mapping[str, object]) -> tuple[OkxLiquidation, ...]:
    if row.get("instType") != "SWAP":
        raise ParseFailure("instType", "not_swap")
    symbol = check_symbol(required(row, "instId"))
    result: list[OkxLiquidation] = []
    for raw in as_array(required(row, "details"), "details"):
        detail = as_object(raw, "detail")
        pos_side = text_value(required(detail, "posSide"), "posSide")
        side = text_value(required(detail, "side"), "side")
        if (pos_side, side) not in {("long", "sell"), ("short", "buy")}:
            raise ParseFailure("side", "unknown_or_inconsistent")
        size = decimal_value(required(detail, "sz"), "sz")
        price = decimal_value(required(detail, "bkPx"), "bkPx")
        if size <= 0 or price <= 0:
            raise ParseFailure("detail", "not_positive")
        result.append(
            OkxLiquidation(
                symbol,
                pos_side,
                side,
                size,
                price,
                decimal_value(required(detail, "bkLoss"), "bkLoss", signed=True),
                text_value(required(detail, "ccy"), "ccy", allow_empty=True),
                integer_value(required(detail, "ts"), "ts"),
            )
        )
    return tuple(result)


def _row(raw: object, topic: OkxTopic, document: Mapping[str, object]) -> tuple[OkxValue, ...]:
    if topic.timeframe is not None:
        return (parse_candle_row(raw, topic.timeframe),)
    row = as_object(raw, "data.row")
    if topic.channel == "liquidation-orders":
        return _liquidations(row)
    if topic.channel in {"books", "books5", "bbo-tbt"}:
        return (_book(row, topic, document.get("action")),)
    if row.get("instId") != topic.symbol:
        raise ParseFailure("instId", "wrong_symbol")
    if topic.channel == "tickers":
        value: OkxValue = parse_ticker_row(row)
    elif topic.channel == "funding-rate":
        value = parse_funding_row(row)
    elif topic.channel == "mark-price":
        value = parse_mark_row(row)
    else:
        trade = parse_trade_row(row, symbol=topic.symbol)
        value = OkxTradeDetail(
            trade,
            integer_value(required(row, "count"), "count", minimum=1),
            integer_value(required(row, "seqId"), "seqId"),
        )
    return (value,)


def _topic(raw: object) -> OkxTopic:
    arg = as_object(raw, "arg")
    # Build the canonical native selector: extra selectors are never silently ignored.
    if not set(arg) <= {"channel", "instId", "instFamily", "instType"}:
        raise ParseFailure("arg", "unknown_selector")
    native = OkxChannelArg(
        text_value(required(arg, "channel"), "channel"),
        inst_type=None if "instType" not in arg else text_value(arg["instType"], "instType"),
        inst_family=None
        if "instFamily" not in arg
        else text_value(arg["instFamily"], "instFamily"),
        inst_id=None if "instId" not in arg else text_value(arg["instId"], "instId"),
    )
    return OkxTopic.parse(native.name)


def _data_event(
    document: Mapping[str, object], topic: OkxTopic, route: StreamRoute | None
) -> OkxDataEvent:
    if route is not None and topic.route is not route:
        raise ParseFailure("route", "wrong_public_route")
    rows = as_array(required(document, "data"), "data")
    if not rows:
        raise ParseFailure("data", "empty")
    values = tuple(value for raw in rows for value in _row(raw, topic, document))
    return OkxDataEvent(topic.name, topic.route, values)


def decode_frame(text: str, *, route: StreamRoute | None = None) -> OkxDecodedFrame:
    """Decode one complete frame; no malformed input escapes as a wire exception."""
    value: object = text
    if not isinstance(value, str):
        return MalformedFrame(stream=None, reason="not_text", sample="not_text")
    reply = decode_dialect_reply(ControlDialect.OKX, text)
    if reply is not None:
        return reply
    try:
        document = as_object(decode_json(text.encode("utf-8")), "frame")
        arg = as_object(required(document, "arg"), "arg")
        channel = text_value(required(arg, "channel"), "channel")
        try:
            topic = _topic(arg)
        except ValueError:
            return UnknownEvent(stream=None, event_type=safe_sample(channel))
        return _data_event(document, topic, route)
    except (JsonError, ParseFailure, ValueError, UnicodeError, TypeError):
        return MalformedFrame(
            stream=None, reason="invalid_public_frame", sample=safe_sample(text) or "empty"
        )
