"""The Bybit public stream decoder: one frame of text to one decoded frame, never an exception.

Owner document: the multi-venue plan of 2026-10-16 (.cache/mv-design/PLAN.md task MV7, the line
    "stream_catalog.py and stream_codec.py: ...; decoding to DecodedFrame variants; tickers deltas
    merged (an omitted field means unchanged)"; mutation M7-3 "a tickers delta overwrites with
    null"); task MV5 (``stream_seam.decode_dialect_reply``: the BYBIT control replies); task MV6
    (``ws_book.BybitBookFrame`` and ``BybitBookSync``, which this decoder feeds); the lane D
    verification MV-07 of 2026-10-23 (the document never says that the book's ``u`` grows by
    exactly one; ``u`` = 1 is a restart snapshot; a level-1 snapshot is pushed again after 3 s with
    the SAME ``u``: the decoder carries ``u`` as sent and ``BybitBookSync`` judges it); DOC
    v5/websocket/public/*; LIVE 2026-10-15 (.cache/mv-design/fixtures/bybit ``ws_*.json``).
Filled in: multi-venue task MV7, READ SIDE ONLY.

The closed result (``BybitDecodedFrame``):

* ``DialectReply`` (task MV5): an acknowledgement, a refusal (LIVE: "error:handler not found,topic:
  ..." with ``success`` false) or the pong of ``{"op":"ping"}``;
* ``BybitBookEvent``: an ``orderbook.{1|50}.{s}`` frame as the ``BybitBookFrame`` of task MV6 (the
  ``type`` snapshot or delta, ``u``, the frame's ``ts``, the levels; quantity "0" deletes), with
  ``seq`` and ``cts``, which the sync rules do not use;
* ``BybitTickerEvent``: a ``tickers.{s}`` snapshot or delta with ONLY the fields the frame names
  (LIVE: 45 different key sets in 496 deltas; the most common is ``{ask1Price, ask1Size,
  symbol}``); ``BybitTickerMerger`` keeps the merged ticker per symbol;
* ``BybitTradeEvent`` (``publicTrade.{s}``, a batch of trades), ``BybitLiquidationEvent``
  (``allLiquidation.{s}``) and ``BybitKlineEvent`` (``kline.{i}.{s}``: the frame that closes a
  minute carries ``confirm`` true AND the new minute's first bar, LIVE);
* the shared L0 ``UnknownEvent`` (a well-formed frame of a topic the catalog does not build) and
  ``MalformedFrame`` (anything else, with a reason and a short printable sample).

A frame whose topic names one symbol and whose data names another is malformed: a frame of the
wrong stream must not change a book or a ticker. A ``MalformedFrame`` of a known topic names that
topic (``stream``), so the hub (task MV12) can treat a malformed book frame as the inconsistency
that task MV6 says it is (a frame of the stream may have been lost behind it: resubscribe).
Nothing here reads a clock, sends or sleeps.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from decimal import Decimal
from enum import StrEnum
from types import MappingProxyType
from typing import Any, Final

from trader.adapters.bybit.endpoints import KLINE_INTERVALS
from trader.adapters.bybit.parse_market import (
    TICKER_FIELDS,
    BybitKline,
    BybitPublicTrade,
    BybitSide,
    BybitTicker,
    TickerValue,
    parse_side,
    ticker_fields,
)
from trader.adapters.bybit.parsing import (
    JsonError,
    ParseFailure,
    as_array,
    as_object,
    decimal_value,
    decode_json,
    flag,
    integer_value,
    required,
    text_value,
)
from trader.adapters.bybit.stream_catalog import BybitTopic, TopicKind
from trader_domain.candles import Timeframe
from trader_domain.market_models import MAX_SAMPLE_CHARS, safe_sample
from trader_domain.market_ports import MalformedFrame, UnknownEvent
from trader_domain.order_book import Level
from trader_domain.stream_seam import (
    MAX_PARAM_CHARS,
    ControlDialect,
    DialectReply,
    decode_dialect_reply,
)
from trader_domain.ws_book import BybitBookFrame, BybitFrameKind

_TOPIC: Final = "topic"
_TYPE: Final = "type"
_DATA: Final = "data"
_TS: Final = "ts"
_LEVEL_FIELDS: Final = 2
_TICKER_ATTRIBUTES: Final = frozenset(attribute for attribute, _ in TICKER_FIELDS.values())

REASON_NOT_TEXT: Final = "not_text"
REASON_NOT_JSON: Final = "not_json"
REASON_NOT_OBJECT: Final = "not_an_object"
REASON_NO_TOPIC: Final = "no_topic"
REASON_WRONG_SYMBOL: Final = "wrong_symbol"


class TickerFrameKind(StrEnum):
    """The ``type`` of a ``tickers`` frame."""

    SNAPSHOT = "snapshot"
    DELTA = "delta"


@dataclass(frozen=True, slots=True, kw_only=True)
class BybitBookEvent:
    """One ``orderbook`` frame: the MV6 frame plus ``seq`` and ``cts`` as sent."""

    topic: str
    frame: BybitBookFrame
    seq: int | None
    cts_ms: int | None


@dataclass(frozen=True, slots=True, kw_only=True)
class BybitTickerEvent:
    """One ``tickers`` frame: the ``BybitTicker`` attributes it NAMES (None: sent as "")."""

    topic: str
    kind: TickerFrameKind
    symbol: str
    fields: Mapping[str, TickerValue]
    ts_ms: int
    cross_seq: int | None

    def __post_init__(self) -> None:
        """Freeze the fields and refuse a name that is not a ticker attribute."""
        if not set(self.fields) <= _TICKER_ATTRIBUTES:
            raise ValueError("a ticker event names only ticker attributes")
        object.__setattr__(self, "fields", MappingProxyType(dict(self.fields)))


@dataclass(frozen=True, slots=True, kw_only=True)
class BybitTradeEvent:
    """One ``publicTrade`` frame: a batch of trades of one symbol, in the venue's order."""

    topic: str
    symbol: str
    trades: tuple[BybitPublicTrade, ...]
    ts_ms: int


@dataclass(frozen=True, slots=True, kw_only=True)
class BybitLiquidation:
    """One liquidation of ``allLiquidation`` (DOC: ``S`` Buy is a LONG position liquidated)."""

    symbol: str
    side: BybitSide
    size: Decimal
    price: Decimal
    time_ms: int


@dataclass(frozen=True, slots=True, kw_only=True)
class BybitLiquidationEvent:
    """One ``allLiquidation`` frame."""

    topic: str
    symbol: str
    liquidations: tuple[BybitLiquidation, ...]
    ts_ms: int


@dataclass(frozen=True, slots=True, kw_only=True)
class BybitStreamBar:
    """One bar of a ``kline`` frame and whether the venue closed it (``confirm``)."""

    bar: BybitKline
    confirmed: bool
    timestamp_ms: int


@dataclass(frozen=True, slots=True, kw_only=True)
class BybitKlineEvent:
    """One ``kline`` frame: its bars in the venue's order (a closing frame holds two)."""

    topic: str
    symbol: str
    timeframe: Timeframe
    bars: tuple[BybitStreamBar, ...]
    ts_ms: int


type BybitDecodedFrame = (
    DialectReply
    | BybitBookEvent
    | BybitTickerEvent
    | BybitTradeEvent
    | BybitLiquidationEvent
    | BybitKlineEvent
    | UnknownEvent
    | MalformedFrame
)
"""The closed result of ``decode_frame``."""


def _stream_or_none(topic: object) -> str | None:
    """``topic`` when it is a valid stream name for an L0 record, else None."""
    if (
        isinstance(topic, str)
        and 0 < len(topic) <= MAX_PARAM_CHARS
        and all(char.isprintable() and not char.isspace() for char in topic)
    ):
        return topic
    return None


def _malformed(stream: object, reason: str, text: str) -> MalformedFrame:
    return MalformedFrame(
        stream=_stream_or_none(stream),
        reason=safe_sample(reason),
        sample=safe_sample(text, MAX_SAMPLE_CHARS),
    )


def _check_symbol(value: object, topic: BybitTopic, where: str) -> str:
    if value != topic.symbol:
        raise ParseFailure(where, REASON_WRONG_SYMBOL)
    return topic.symbol


def _levels(raw: object, where: str) -> tuple[Level, ...]:
    levels: list[Level] = []
    for index, item in enumerate(as_array(raw, where)):
        pair = as_array(item, f"{where}[{index}]")
        if len(pair) != _LEVEL_FIELDS:
            raise ParseFailure(f"{where}[{index}]", "not_a_level")
        levels.append(
            (
                decimal_value(pair[0], f"{where}[{index}].price"),
                decimal_value(pair[1], f"{where}[{index}].size"),
            )
        )
    return tuple(levels)


def _optional_int(document: Mapping[str, object], key: str) -> int | None:
    value = document.get(key)
    return None if value is None else integer_value(value, key)


def _book(document: Mapping[str, object], topic: BybitTopic) -> BybitBookEvent:
    if topic.depth is None:
        raise ParseFailure(_TOPIC, "book_without_depth")
    data = as_object(required(document, _DATA), _DATA)
    _check_symbol(data.get("s"), topic, "data.s")
    try:
        kind = BybitFrameKind(text_value(required(document, _TYPE), _TYPE))
    except ValueError:
        raise ParseFailure(_TYPE, "not_snapshot_or_delta") from None
    try:
        frame = BybitBookFrame(
            symbol=topic.symbol,
            depth=topic.depth,
            kind=kind,
            update_id=integer_value(required(data, "u"), "data.u"),
            ts_ms=integer_value(required(document, _TS), _TS),
            bids=_levels(required(data, "b"), "data.b"),
            asks=_levels(required(data, "a"), "data.a"),
        )
    except ValueError:
        raise ParseFailure("orderbook", "invalid_frame") from None
    return BybitBookEvent(
        topic=topic.name,
        frame=frame,
        seq=_optional_int(data, "seq"),
        cts_ms=_optional_int(document, "cts"),
    )


def _tickers(document: Mapping[str, object], topic: BybitTopic) -> BybitTickerEvent:
    data = as_object(required(document, _DATA), _DATA)
    _check_symbol(data.get("symbol"), topic, "data.symbol")
    try:
        kind = TickerFrameKind(text_value(required(document, _TYPE), _TYPE))
    except ValueError:
        raise ParseFailure(_TYPE, "not_snapshot_or_delta") from None
    return BybitTickerEvent(
        topic=topic.name,
        kind=kind,
        symbol=topic.symbol,
        fields=ticker_fields(data),
        ts_ms=integer_value(required(document, _TS), _TS),
        cross_seq=_optional_int(document, "cs"),
    )


def _trade(raw: object, where: str, topic: BybitTopic) -> BybitPublicTrade:
    row = as_object(raw, where)
    rpi = row.get("RPI")
    seq = row.get("seq")
    return BybitPublicTrade(
        exec_id=text_value(required(row, "i"), f"{where}.i"),
        symbol=_check_symbol(row.get("s"), topic, f"{where}.s"),
        price=decimal_value(required(row, "p"), f"{where}.p"),
        size=decimal_value(required(row, "v"), f"{where}.v"),
        side=parse_side(required(row, "S"), f"{where}.S"),
        time_ms=integer_value(required(row, "T"), f"{where}.T"),
        block_trade=flag(required(row, "BT"), f"{where}.BT"),
        rpi_trade=None if rpi is None else flag(rpi, f"{where}.RPI"),
        seq=None if seq is None else integer_value(seq, f"{where}.seq"),
    )


def _trades(document: Mapping[str, object], topic: BybitTopic) -> BybitTradeEvent:
    rows = as_array(required(document, _DATA), _DATA)
    return BybitTradeEvent(
        topic=topic.name,
        symbol=topic.symbol,
        trades=tuple(_trade(raw, f"data[{index}]", topic) for index, raw in enumerate(rows)),
        ts_ms=integer_value(required(document, _TS), _TS),
    )


def _liquidation(raw: object, where: str, topic: BybitTopic) -> BybitLiquidation:
    row = as_object(raw, where)
    return BybitLiquidation(
        symbol=_check_symbol(row.get("s"), topic, f"{where}.s"),
        side=parse_side(required(row, "S"), f"{where}.S"),
        size=decimal_value(required(row, "v"), f"{where}.v"),
        price=decimal_value(required(row, "p"), f"{where}.p"),
        time_ms=integer_value(required(row, "T"), f"{where}.T"),
    )


def _liquidations(document: Mapping[str, object], topic: BybitTopic) -> BybitLiquidationEvent:
    rows = as_array(required(document, _DATA), _DATA)
    return BybitLiquidationEvent(
        topic=topic.name,
        symbol=topic.symbol,
        liquidations=tuple(
            _liquidation(raw, f"data[{index}]", topic) for index, raw in enumerate(rows)
        ),
        ts_ms=integer_value(required(document, _TS), _TS),
    )


def _stream_bar(raw: object, where: str, frame: Timeframe, interval: str) -> BybitStreamBar:
    row = as_object(raw, where)
    if row.get("interval") != interval:
        raise ParseFailure(f"{where}.interval", "not_the_topic_interval")
    start = integer_value(required(row, "start"), f"{where}.start")
    end = integer_value(required(row, "end"), f"{where}.end")
    if end != start + frame.milliseconds - 1:
        raise ParseFailure(f"{where}.end", "not_the_interval_end")
    try:
        bar = BybitKline(
            start_ms=start,
            end_ms=end,
            open=decimal_value(required(row, "open"), f"{where}.open"),
            high=decimal_value(required(row, "high"), f"{where}.high"),
            low=decimal_value(required(row, "low"), f"{where}.low"),
            close=decimal_value(required(row, "close"), f"{where}.close"),
            volume=decimal_value(required(row, "volume"), f"{where}.volume"),
            turnover=decimal_value(required(row, "turnover"), f"{where}.turnover"),
        )
    except ValueError:
        raise ParseFailure(where, "inconsistent_bar") from None
    return BybitStreamBar(
        bar=bar,
        confirmed=flag(required(row, "confirm"), f"{where}.confirm"),
        timestamp_ms=integer_value(required(row, "timestamp"), f"{where}.timestamp"),
    )


def _klines(document: Mapping[str, object], topic: BybitTopic) -> BybitKlineEvent:
    frame = topic.timeframe
    if frame is None:
        raise ParseFailure(_TOPIC, "kline_without_interval")
    interval = KLINE_INTERVALS[frame]
    rows = as_array(required(document, _DATA), _DATA)
    return BybitKlineEvent(
        topic=topic.name,
        symbol=topic.symbol,
        timeframe=frame,
        bars=tuple(
            _stream_bar(raw, f"data[{index}]", frame, interval) for index, raw in enumerate(rows)
        ),
        ts_ms=integer_value(required(document, _TS), _TS),
    )


type _Decoder = Callable[[Mapping[str, object], BybitTopic], BybitDecodedFrame]
_DECODERS: Final[Mapping[TopicKind, _Decoder]] = MappingProxyType(
    {
        TopicKind.ORDERBOOK: _book,
        TopicKind.TICKERS: _tickers,
        TopicKind.PUBLIC_TRADE: _trades,
        TopicKind.ALL_LIQUIDATION: _liquidations,
        TopicKind.KLINE: _klines,
    }
)
"""The decoder of each topic kind (a total table over ``TopicKind``)."""


def decode_frame(text: str) -> BybitDecodedFrame:
    """Decode one frame of the Bybit public stream (see the module docstring). Never raises."""
    value: object = text
    if not isinstance(value, str):
        return _malformed(None, REASON_NOT_TEXT, "")
    reply = decode_dialect_reply(ControlDialect.BYBIT, value)
    if reply is not None:
        return reply
    document = _document(value)
    if isinstance(document, MalformedFrame):
        return document
    return _data_frame(document, value)


def _document(text: str) -> Mapping[str, object] | MalformedFrame:
    """The JSON object of a frame, or why it is not one."""
    try:
        decoded = decode_json(text.encode("utf-8"))
    except (JsonError, UnicodeEncodeError):
        return _malformed(None, REASON_NOT_JSON, text)
    if not isinstance(decoded, dict):
        return _malformed(None, REASON_NOT_OBJECT, text)
    return decoded


def _data_frame(document: Mapping[str, object], text: str) -> BybitDecodedFrame:
    """The event of a data frame: its topic decides the decoder."""
    topic_text = document.get(_TOPIC)
    if not isinstance(topic_text, str):
        return _malformed(None, REASON_NO_TOPIC, text)
    try:
        topic = BybitTopic.parse(topic_text)
    except (ValueError, TypeError):
        prefix = topic_text.split(".", 1)[0]
        return UnknownEvent(
            stream=_stream_or_none(topic_text),
            event_type=safe_sample(prefix) if prefix else None,
        )
    try:
        return _DECODERS[topic.kind](document, topic)
    except ParseFailure as failure:
        return _malformed(topic.name, f"{failure.location}:{failure.reason}", text)
    except ValueError:
        return _malformed(topic.name, "invalid_value", text)


class BybitTickerMerger:
    """The merged ticker of each symbol of the ``tickers`` topics (task MV7, mutation M7-3).

    A snapshot replaces the symbol's ticker. A delta changes ONLY the fields it names: an omitted
    field keeps its value, a field sent as "" becomes None (the venue's "no value"). A delta for a
    symbol without a snapshot cannot be merged (the base is unknown): it is counted and gives None;
    the caller resubscribes the topic, and the venue answers a subscription with a snapshot.
    """

    def __init__(self) -> None:
        """Start with no ticker."""
        self._tickers: dict[str, BybitTicker] = {}
        self._orphan_deltas = 0

    @property
    def orphan_deltas(self) -> int:
        """Deltas that arrived before any snapshot of their symbol."""
        return self._orphan_deltas

    def apply(self, event: BybitTickerEvent) -> BybitTicker | None:
        """The ticker of ``event``'s symbol after the event, or None for an orphan delta.

        Raises:
            ValueError: the event's values do not make a valid ticker (nothing is kept then).
        """
        changes: dict[str, Any] = dict(event.fields)
        if event.kind is TickerFrameKind.SNAPSHOT:
            base = BybitTicker(symbol=event.symbol)
        else:
            previous = self._tickers.get(event.symbol)
            if previous is None:
                self._orphan_deltas += 1
                return None
            base = previous
        merged = replace(base, **changes)
        self._tickers[event.symbol] = merged
        return merged

    def ticker(self, symbol: str) -> BybitTicker | None:
        """The merged ticker of ``symbol``, or None."""
        return self._tickers.get(symbol)

    def forget(self, symbol: str) -> None:
        """Drop the ticker of ``symbol`` (its topic was unsubscribed or must be resubscribed)."""
        self._tickers.pop(symbol, None)


__all__ = [
    "REASON_NOT_JSON",
    "REASON_NO_TOPIC",
    "REASON_WRONG_SYMBOL",
    "BybitBookEvent",
    "BybitDecodedFrame",
    "BybitKlineEvent",
    "BybitLiquidation",
    "BybitLiquidationEvent",
    "BybitStreamBar",
    "BybitTickerEvent",
    "BybitTickerMerger",
    "BybitTradeEvent",
    "TickerFrameKind",
    "decode_frame",
]
