"""Binance stream frames to typed events (pure): the ``StreamDecoder`` of the Futures hosts.

"What is this frame, is every number in it a number, and which symbol and stream does it belong
to?" The decoder takes the text of ONE frame and returns ONE value of the closed type
``DecodedFrame`` (``trader_domain.market_ports``). It never raises on bad input and never skips a
frame silently: a frame it does not understand is an ``UnknownEvent`` (a well-formed kind that
Phase 3 does not read) or a ``MalformedFrame`` (a short reason and a printable sample), both
counted by the caller. It does not know the listing, so ghost symbols and ``st`` mismatches pass
through as given; the hub filters them.

Owner document: research/binance.md BX-ENV-02 (routed streams), BX-ENV-07 (non-ASCII symbols),
    BX-DC-18 (tolerate new fields, treat unknown values as UNKNOWN); MARKET_INTELLIGENCE.md section
    3.1 and section 11 (MI-Q01 to MI-Q03); the Phase 3 design of 2026-10-10 (decisions D8, D12,
    D17, D18 and task T7; plan Appendix C holds the wire shapes).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY. Nothing here sends, subscribes or connects.

Wire shapes (LIVE 2026-10-10; every price and quantity is a decimal STRING, every id and time a JSON
integer):

* A DATA frame is ``{"stream": name, "data": payload}``. A CONTROL reply is bare and is NEVER
  wrapped: ``{"result": null, "id": n}`` (an acknowledgement, which proves NOTHING about a stream),
  ``{"result": [names], "id": n}`` (the answer of LIST_SUBSCRIPTIONS, which echoes invalid names
  too) and ``{"error": {"code": n, "msg": text}, "id": n}``. The id comes back as it was sent: a
  string id comes back as that string, and a null id as null. ANY reply that has an ``error``
  member is an ERROR reply, also when the error is unreadable (the connection is not trusted
  after one: after code 2 or code 4 the server closed the connection with 1008).
* ``bookTicker``: ``u`` update id, ``s`` symbol, ``b B a A`` best bid and ask with quantities,
  ``T`` and ``E`` times (``E`` is ``T`` or ``T`` plus 1 ms on every ``bookTicker`` stream, a
  maximum of 23 ms in 19,378 rows of the aggregate one, LIVE 2026-10-10, so there it measures push
  latency and says nothing about staleness; for ``depth`` ``E - T`` is at least 1 ms, median a few
  ms, maximum 300 ms), ``ps`` pair and ``st`` venue tag.
* ``depthUpdate``: ``E`` event time, ``T`` transaction time, ``U`` first id, ``u`` final id, ``pu``
  the final id of the previous event, ``b`` and ``a`` arrays of ``[price, quantity]`` (quantity
  ``"0.000"`` removes the level).
* ``markPriceUpdate``: one object, or an ARRAY of objects (``!markPrice@arr``). ``p`` mark, ``i``
  index, ``P`` estimated settle, ``r`` funding rate (signed), ``E`` event time, and ``T`` which is
  the NEXT FUNDING TIME and NOT a transaction time: a delivery contract has ``T`` 0 and ``r``
  ``"0.00000000"``. ``ap`` is ignored (its meaning is UNVERIFIED).
* ``kline``: ``E``, ``s`` and ``k`` with ``t`` and ``T`` the open and close time, ``i`` the
  interval, ``o c h l v q V Q`` the numbers, ``n`` the trade count and ``x`` the closed flag. An
  empty minute is a flat bar with zero volume, ``f`` -1, ``L`` -1 and ``n`` 0. COIN-M volumes are
  contracts and its quote volumes are coin.
* ``tradingSession``: ``e`` is ``EquityUpdate``, ``CommodityUpdate``, ``KR_EquityUpdate``,
  ``HK_EquityUpdate``, ``CN_EquityUpdate`` or ``FXUpdate``; ``t`` and ``T`` bound the session and
  ``S`` is its type.

Strictness: a number is parsed from its text by a hand-written strict parser (digits with an
optional fraction and an optional small exponent; no sign where a sign is not allowed, no space, no
NaN, no ``1_0``, no non-ASCII digit, no empty text) and is a ``Decimal``, never a float. An integer
field is a JSON integer and not a bool. A key the decoder does not know is ignored (``st``, ``ps``,
``nq`` and ``ap`` all appeared during the last year). An element of a mark price ARRAY that fails is
counted and skipped (at most three samples are kept) and the frame survives, unless more than the
allowed share of its elements failed: then the frame is ``MalformedFrame``.

Only a stream that a template of ``BinanceStreamCatalog`` names gets a typed event. A payload on any
other stream (``forceOrder`` or a speed this program never asks
for) is an ``UnknownEvent``. On a stream the catalog names, an event whose type does not match the
stream, or whose symbol is not the symbol in the stream name, is a ``MalformedFrame``.
"""

import json
import re
from collections.abc import Callable, Mapping
from decimal import Decimal
from types import MappingProxyType
from typing import Final, NoReturn

from trader.adapters.binance.stream_names import PER_SYMBOL_KINDS, ascii_lower, kind_of
from trader_domain.candles import parse_timeframe
from trader_domain.contract_family import SessionGroup
from trader_domain.exchange_models import DECIMAL_MAX_DIGITS, DECIMAL_MAX_EXPONENT
from trader_domain.market_models import (
    MAX_INT64,
    MAX_SAMPLES,
    BookTop,
    DataSource,
    KlineBar,
    MarkPriceTick,
    PartialDepthSnapshot,
    SessionState,
    StreamKind,
    parse_session_type,
    safe_sample,
)
from trader_domain.market_ports import (
    BookTopEvent,
    ControlReply,
    ControlReplyKind,
    DecodedFrame,
    DepthEvent,
    KlineEvent,
    MalformedFrame,
    MarkPriceEvents,
    PartialDepthEvent,
    SessionEvent,
    UnknownEvent,
)
from trader_domain.order_book import DepthDelta, Level
from trader_domain.stream_seam import MAX_PARAM_CHARS
from trader_domain.trade_display import (
    AggregateTrade,
    AggregateTradeEvent,
    Ticker24hEvents,
    Ticker24hTick,
)

MAX_REJECTED_FRACTION: Final = 0.5
"""Engineering bound, no document id: the share of the elements of a mark price array that may fail
before the whole frame is a ``MalformedFrame``. More than this share fails the frame (UNVERIFIED:
no live frame has ever had a failing element; the plan names the fraction as configured and
Appendix A has no key for it, so the composition root may pass another value)."""

UNREADABLE_ERROR_CODE: Final = -1
"""Engineering bound, no document id: the code reported for a reply that has an ``error`` member
the decoder could not read. It is still an ERROR reply. The control errors seen on the wire (2 and
4) are small positive integers, so this value stands for no real code."""

MAX_DECIMAL_CHARS: Final = 64
"""Engineering bound, no document id: characters of one number text (LIVE 2026-10-10 the longest
price or quantity text had 14 characters)."""

FAST_DECIMAL_CHARS: Final = 30
"""Engineering bound, no document id: a plain number text (digits and one point, no exponent) of at
most this many characters has at most 30 digits and its leading digit is at most 29 places from the
point, so it is inside the range of ``DECIMAL_MAX_DIGITS`` and ``DECIMAL_MAX_EXPONENT`` without
looking at the Decimal (the depth parser makes about 100 of these per event)."""

REASON_NOT_TEXT: Final = "frame is not text"
REASON_NOT_JSON: Final = "frame is not JSON"
REASON_NOT_OBJECT: Final = "frame is not a JSON object"
REASON_UNRECOGNISED: Final = "frame is neither a data frame nor a control reply"
REASON_AMBIGUOUS: Final = "frame has both a stream and a control reply"
REASON_NO_ENVELOPE: Final = "data frame without a stream envelope"
REASON_BAD_STREAM: Final = "stream name is not usable"
REASON_BAD_DATA: Final = "data is neither an object nor an array"
REASON_BAD_REPLY_ITEM: Final = "reply result is not null or a list of stream names"
REASON_NO_EVENT_TYPE: Final = "event type is missing"
REASON_MISMATCH_EVENT: Final = "event type does not match the stream"
REASON_MISMATCH_SYMBOL: Final = "symbol does not match the stream"
REASON_ARRAY_SHAPE: Final = "array data on a stream that sends objects"
REASON_TOO_MANY_REJECTED: Final = "too many rows of the array were rejected"

_BOOK_EVENT: Final = "bookTicker"
_DEPTH_EVENT: Final = "depthUpdate"
_MARK_EVENT: Final = "markPriceUpdate"
_KLINE_EVENT: Final = "kline"
_TICKER_EVENT: Final = "24hrTicker"
_AGGREGATE_EVENT: Final = "aggTrade"
_LEVEL_FIELDS: Final = 2
_NUMBER: Final = re.compile(r"[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]{1,2})?")
_SIGNED_NUMBER: Final = re.compile(r"-?[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]{1,2})?")
_PLAIN_NUMBER: Final = re.compile(r"[0-9]+(?:\.[0-9]+)?")
_PLAIN_SIGNED_NUMBER: Final = re.compile(r"-?[0-9]+(?:\.[0-9]+)?")
_WHITESPACE: Final = re.compile(r"\s")

_EVENT_OF_KIND: Final = MappingProxyType(
    {
        StreamKind.BOOK_TICKER: _BOOK_EVENT,
        StreamKind.ALL_BOOK_TICKERS: _BOOK_EVENT,
        StreamKind.DEPTH: _DEPTH_EVENT,
        StreamKind.PARTIAL_DEPTH: _DEPTH_EVENT,
        StreamKind.MARK_PRICE: _MARK_EVENT,
        StreamKind.ALL_MARK_PRICES: _MARK_EVENT,
        StreamKind.KLINE: _KLINE_EVENT,
        StreamKind.ALL_TICKERS: _TICKER_EVENT,
        StreamKind.AGGREGATE_TRADE: _AGGREGATE_EVENT,
    }
)
"""The event type (``e``) that the stream kinds with a fixed event type carry."""

_SESSION_GROUPS: Final = MappingProxyType(
    {
        "EquityUpdate": SessionGroup.EQUITY,
        "CommodityUpdate": SessionGroup.COMMODITY,
        "KR_EquityUpdate": SessionGroup.KR_EQUITY,
        "HK_EquityUpdate": SessionGroup.HK_EQUITY,
        "CN_EquityUpdate": SessionGroup.CN_EQUITY,
        "FXUpdate": SessionGroup.FX,
    }
)
"""The ``e`` value of a ``tradingSession`` frame and the market group it reports (LIVE)."""


class _RejectError(ValueError):
    """An object that cannot become an event. The message is a fixed short reason, never a value."""


def _reject(reason: str) -> NoReturn:
    raise _RejectError(reason)


# ---------------------------------------------------------------------------------------------
# Strict field readers
# ---------------------------------------------------------------------------------------------


def _int(obj: Mapping[str, object], key: str) -> int:
    """A required JSON integer (a bool and a float are refused) from 0 to the int64 maximum."""
    value = obj.get(key)
    if type(value) is not int or not 0 <= value <= MAX_INT64:
        _reject(f"{key} is not an integer in range")
    return value


def _text(obj: Mapping[str, object], key: str) -> str:
    """A required, non-empty JSON string."""
    value = obj.get(key)
    if type(value) is not str or not value:
        _reject(f"{key} is not text")
    return value


def _optional_text(obj: Mapping[str, object], key: str) -> str | None:
    """A JSON string that may be absent; a present value of another type is refused."""
    if key not in obj:
        return None
    value = obj[key]
    if type(value) is not str:
        _reject(f"{key} is not text")
    return value


def _optional_tag(obj: Mapping[str, object]) -> int | None:
    """``st``, the venue tag (USD-M 1, COIN-M 2): absent is None, present must be an integer."""
    if "st" not in obj:
        return None
    return _int(obj, "st")


def _decimal(value: object, name: str, *, signed: bool = False) -> Decimal:
    """A finite Decimal from the strict text form; the reason names the field, never the value."""
    if type(value) is not str or not value or len(value) > MAX_DECIMAL_CHARS:
        _reject(f"{name} is not a number text")
    plain = _PLAIN_SIGNED_NUMBER if signed else _PLAIN_NUMBER
    if len(value) <= FAST_DECIMAL_CHARS and plain.fullmatch(value) is not None:
        return Decimal(value)
    pattern = _SIGNED_NUMBER if signed else _NUMBER
    if pattern.fullmatch(value) is None:
        _reject(f"{name} is not a number text")
    number = Decimal(value)
    if (
        not number.is_finite()
        or len(number.as_tuple().digits) > DECIMAL_MAX_DIGITS
        or abs(number.adjusted()) > DECIMAL_MAX_EXPONENT
    ):
        _reject(f"{name} is out of range")
    return number


def _price(obj: Mapping[str, object], key: str, *, signed: bool = False) -> Decimal:
    """A required price or quantity (unsigned unless ``signed``)."""
    return _decimal(obj.get(key), key, signed=signed)


def _optional_price(obj: Mapping[str, object], key: str, *, signed: bool = False) -> Decimal | None:
    """A number that may be absent; a present value must parse."""
    if key not in obj:
        return None
    return _decimal(obj[key], key, signed=signed)


def _levels(value: object, name: str) -> tuple[Level, ...]:
    """The ``[price, quantity]`` pairs of one side of a depth event."""
    if type(value) is not list:
        _reject(f"{name} is not an array")
    found: list[Level] = []
    for pair in value:
        if type(pair) is not list or len(pair) != _LEVEL_FIELDS:
            _reject(f"{name} holds a level that is not a pair")
        found.append((_decimal(pair[0], name), _decimal(pair[1], name)))
    return tuple(found)


# ---------------------------------------------------------------------------------------------
# Event builders (one object of the payload to one typed event)
# ---------------------------------------------------------------------------------------------


def _book_top(data: Mapping[str, object]) -> BookTop:
    return BookTop(
        symbol=_text(data, "s"),
        bid=_price(data, "b"),
        bid_qty=_price(data, "B"),
        ask=_price(data, "a"),
        ask_qty=_price(data, "A"),
        update_id=_int(data, "u"),
        event_ms=_int(data, "E"),
        tx_ms=_int(data, "T"),
        source=DataSource.STREAM,
        venue_tag=_optional_tag(data),
    )


def _book_event(stream: str, data: Mapping[str, object]) -> DecodedFrame:
    return BookTopEvent(stream=stream, top=_book_top(data), pair=_optional_text(data, "ps"))


def _depth_event(stream: str, data: Mapping[str, object]) -> DecodedFrame:
    delta = DepthDelta(
        symbol=_text(data, "s"),
        first_id=_int(data, "U"),
        last_id=_int(data, "u"),
        prev_id=_int(data, "pu"),
        event_ms=_int(data, "E"),
        tx_ms=_int(data, "T"),
        bids=_levels(data.get("b"), "b"),
        asks=_levels(data.get("a"), "a"),
    )
    return DepthEvent(
        stream=stream,
        delta=delta,
        pair=_optional_text(data, "ps"),
        venue_tag=_optional_tag(data),
    )


def _partial_depth_event(stream: str, data: Mapping[str, object]) -> DecodedFrame:
    """Decode the supplied partial frame without creating a diff delta or joining IDs."""
    snapshot = PartialDepthSnapshot(
        symbol=_text(data, "s"),
        event_ms=_int(data, "E"),
        tx_ms=_int(data, "T"),
        first_id=_int(data, "U"),
        last_id=_int(data, "u"),
        prev_id=_int(data, "pu"),
        bids=_levels(data.get("b"), "b"),
        asks=_levels(data.get("a"), "a"),
    )
    return PartialDepthEvent(
        stream=stream,
        snapshot=snapshot,
        pair=_optional_text(data, "ps"),
        venue_tag=_optional_tag(data),
    )


def _mark_tick(data: Mapping[str, object]) -> MarkPriceTick:
    """One mark price object. ``T`` is the NEXT FUNDING TIME (0 for a delivery contract)."""
    return MarkPriceTick(
        symbol=_text(data, "s"),
        mark=_price(data, "p"),
        index=_price(data, "i"),
        next_funding_ms=_int(data, "T"),
        event_ms=_int(data, "E"),
        source=DataSource.STREAM,
        estimated_settle=_optional_price(data, "P"),
        funding_rate=_optional_price(data, "r", signed=True),
        venue_tag=_optional_tag(data),
    )


def _mark_event(stream: str, data: Mapping[str, object]) -> DecodedFrame:
    return MarkPriceEvents(stream=stream, ticks=(_mark_tick(data),), is_array=False)


def _kline_event(stream: str, data: Mapping[str, object]) -> DecodedFrame:
    body = data.get("k")
    if not isinstance(body, dict):
        _reject("k is not an object")
    frame = parse_timeframe(body.get("i"))
    if frame is None:
        _reject("i is not one of the eight kline intervals")
    symbol = _text(data, "s")
    if "s" in body and body["s"] != symbol:
        _reject("k.s is not the symbol of the event")
    if not stream.endswith(f"@kline_{frame.value}"):
        _reject("the interval does not match the stream")
    closed = body.get("x")
    if type(closed) is not bool:
        _reject("x is not a bool")
    bar = KlineBar(
        open_time_ms=_int(body, "t"),
        close_time_ms=_int(body, "T"),
        open=_price(body, "o"),
        high=_price(body, "h"),
        low=_price(body, "l"),
        close=_price(body, "c"),
        volume=_price(body, "v"),
        quote_volume=_price(body, "q"),
        trades=_int(body, "n"),
        taker_buy_volume=_price(body, "V"),
        taker_buy_quote_volume=_price(body, "Q"),
    )
    return KlineEvent(
        stream=stream,
        symbol=symbol,
        interval=frame.value,
        bar=bar,
        closed=closed,
        event_ms=_int(data, "E"),
    )


def _ticker_tick(data: Mapping[str, object]) -> Ticker24hTick:
    opened, closed = _int(data, "O"), _int(data, "C")
    if closed < opened:
        _reject("24h window closes before it opens")
    return Ticker24hTick(
        symbol=_text(data, "s"),
        event_ms=_int(data, "E"),
        price_change=_price(data, "p", signed=True),
        price_change_percent=_price(data, "P", signed=True),
        weighted_average_price=_price(data, "w"),
        last_price=_price(data, "c"),
        last_quantity=_price(data, "Q"),
        open_price=_price(data, "o"),
        high_price=_price(data, "h"),
        low_price=_price(data, "l"),
        volume=_price(data, "v"),
        counter_volume=_price(data, "q"),
        open_time_ms=opened,
        close_time_ms=closed,
        first_trade_id=_int(data, "F"),
        last_trade_id=_int(data, "L"),
        trade_count=_int(data, "n"),
        pair=_optional_text(data, "ps"),
        venue_tag=_optional_tag(data),
    )


def _aggregate_event(stream: str, data: Mapping[str, object]) -> DecodedFrame:
    maker = data.get("m")
    if type(maker) is not bool:
        _reject("m is not a bool")
    first, last = _int(data, "f"), _int(data, "l")
    if last < first:
        _reject("aggregate trade ids are reversed")
    trade = AggregateTrade(
        symbol=_text(data, "s"),
        event_ms=_int(data, "E"),
        trade_ms=_int(data, "T"),
        aggregate_id=_int(data, "a"),
        price=_price(data, "p"),
        quantity=_price(data, "q"),
        first_trade_id=first,
        last_trade_id=last,
        buyer_maker=maker,
        normal_quantity=_optional_price(data, "nq"),
        venue_tag=_optional_tag(data),
    )
    return AggregateTradeEvent(stream=stream, trade=trade)


def _session_event(stream: str, data: Mapping[str, object]) -> DecodedFrame:
    group = _SESSION_GROUPS[str(data["e"])]
    session_text = data.get("S")
    if type(session_text) is not str:
        _reject("S is not text")
    state = SessionState(
        group=group,
        session_type=parse_session_type(session_text),
        start_ms=_int(data, "t"),
        end_ms=_int(data, "T"),
        event_ms=_int(data, "E"),
    )
    return SessionEvent(stream=stream, state=state)


_Handler = Callable[[str, Mapping[str, object]], DecodedFrame]
_OBJECT_HANDLERS: Final[Mapping[str, _Handler]] = MappingProxyType(
    {
        _BOOK_EVENT: _book_event,
        _DEPTH_EVENT: _depth_event,
        _MARK_EVENT: _mark_event,
        _KLINE_EVENT: _kline_event,
        _AGGREGATE_EVENT: _aggregate_event,
    }
)
"""The builder of each event type of a stream kind that has ONE event type (session has six)."""


# ---------------------------------------------------------------------------------------------
# Frame level
# ---------------------------------------------------------------------------------------------


def _refuse_constant(_: str) -> NoReturn:
    raise ValueError("NaN and Infinity are not JSON numbers")


def _malformed(stream: str | None, reason: str, text: str) -> MalformedFrame:
    return MalformedFrame(stream=stream, reason=safe_sample(reason), sample=safe_sample(text))


def _row_label(element: object) -> str:
    """A short name for a failed array row: its symbol, or its type (never a repr of the row)."""
    if isinstance(element, dict) and type(element.get("s")) is str:
        return f"s={safe_sample(element['s'], 24)}"
    return type(element).__name__


def _event_label(value: object) -> str | None:
    return safe_sample(value) if type(value) is str else None


def _stream_usable(stream: object) -> bool:
    return (
        type(stream) is str
        and 0 < len(stream) <= MAX_PARAM_CHARS
        and stream.isprintable()
        and _WHITESPACE.search(stream) is None
    )


def _check_symbol_matches_stream(stream: str, data: Mapping[str, object]) -> None:
    """Refuse an event whose symbol is not the one in the (lower-case) name of its stream."""
    symbol = data.get("s")
    if type(symbol) is not str or ascii_lower(symbol) != stream.partition("@")[0]:
        _reject(REASON_MISMATCH_SYMBOL)


def _load(text: object) -> dict[str, object] | MalformedFrame:
    """The JSON object of a frame, or the ``MalformedFrame`` that says why there is none."""
    if type(text) is not str:
        return _malformed(None, REASON_NOT_TEXT, "")
    try:
        document = json.loads(text, parse_constant=_refuse_constant)
    except (ValueError, RecursionError):
        return _malformed(None, REASON_NOT_JSON, text)
    if type(document) is not dict:
        return _malformed(None, REASON_NOT_OBJECT, text)
    return document


def _reply_id(value: object) -> int | None:
    """The request id of a reply: an integer from 0, else None (null and text are unusable)."""
    if type(value) is int and 0 <= value <= MAX_INT64:
        return value
    return None


def _error_parts(error: object) -> tuple[int, str]:
    """The code and the message of an ``error`` member; an unreadable one still gives an ERROR."""
    if not isinstance(error, dict):
        return UNREADABLE_ERROR_CODE, ""
    code = error.get("code")
    message = error.get("msg")
    return (
        code if type(code) is int else UNREADABLE_ERROR_CODE,
        safe_sample(message) if type(message) is str else "",
    )


class BinanceStreamDecoder:
    """The ``StreamDecoder`` of Binance Futures: frame text in, one ``DecodedFrame`` out.

    Pure and stateless; ``decode`` never raises on bad input. ``max_rejected_fraction`` is the share
    of the elements of a mark price array that may fail before the frame is ``MalformedFrame``
    (greater than 0 and less than 1; an array of which every element failed is always malformed).
    """

    def __init__(self, max_rejected_fraction: float = MAX_REJECTED_FRACTION) -> None:
        """Create the decoder; a fraction outside the open interval (0, 1) is a ValueError."""
        if not 0.0 < max_rejected_fraction < 1.0:
            raise ValueError("max_rejected_fraction must be greater than 0 and less than 1")
        self._max_rejected_fraction = max_rejected_fraction

    def stream_name(self, text: str) -> str | None:
        """Read only the existing combined envelope; its payload remains unjudged."""
        document = _load(text)
        if isinstance(document, MalformedFrame):
            return None
        if "stream" not in document or "result" in document or "error" in document:
            return None
        name = document["stream"]
        if not _stream_usable(name) or not isinstance(document.get("data"), dict | list):
            return None
        return str(name)

    def decode(self, text: str) -> DecodedFrame:
        """Decode one frame: an event, a control reply, ``UnknownEvent`` or ``MalformedFrame``."""
        document = _load(text)
        if isinstance(document, MalformedFrame):
            return document
        has_stream = "stream" in document
        has_reply = "result" in document or "error" in document
        if has_stream and has_reply:
            return _malformed(None, REASON_AMBIGUOUS, text)
        if has_reply:
            return self._control_reply(document, text)
        if has_stream:
            return self._envelope(document, text)
        if "e" in document:
            return _malformed(None, REASON_NO_ENVELOPE, text)
        return _malformed(None, REASON_UNRECOGNISED, text)

    def _control_reply(self, document: Mapping[str, object], text: str) -> DecodedFrame:
        request_id = _reply_id(document.get("id"))
        try:
            if "error" in document:
                code, message = _error_parts(document["error"])
                return ControlReply(
                    kind=ControlReplyKind.ERROR,
                    request_id=request_id,
                    error_code=code,
                    error_message=message,
                )
            result = document["result"]
            if result is None:
                return ControlReply(kind=ControlReplyKind.ACK, request_id=request_id)
            if type(result) is list and all(
                type(name) is str and 0 < len(name) <= MAX_PARAM_CHARS for name in result
            ):
                return ControlReply(
                    kind=ControlReplyKind.LISTING, request_id=request_id, streams=tuple(result)
                )
        except ValueError as problem:
            return _malformed(None, str(problem), text)
        return _malformed(None, REASON_BAD_REPLY_ITEM, text)

    def _envelope(self, document: Mapping[str, object], text: str) -> DecodedFrame:
        stream = document["stream"]
        if not _stream_usable(stream):
            return _malformed(None, REASON_BAD_STREAM, text)
        name = str(stream)
        data = document.get("data")
        try:
            if isinstance(data, list):
                return self._array(name, data, text)
            if isinstance(data, dict):
                return self._object(name, data)
        except ValueError as problem:
            return _malformed(name, str(problem), text)
        return _malformed(name, REASON_BAD_DATA, text)

    def _object(self, stream: str, data: Mapping[str, object]) -> DecodedFrame:
        """One payload object; only a stream that the catalog names gets a typed event."""
        kind = kind_of(stream)
        event_type = data.get("e")
        if kind is None:
            return UnknownEvent(stream=stream, event_type=_event_label(event_type))
        if type(event_type) is not str:
            _reject(REASON_NO_EVENT_TYPE)
        if kind is StreamKind.ALL_TICKERS:
            _reject("all-market ticker payload is not an array")
        if kind is StreamKind.TRADING_SESSION:
            if event_type not in _SESSION_GROUPS:
                return UnknownEvent(stream=stream, event_type=_event_label(event_type))
            return _session_event(stream, data)
        handler = (
            _partial_depth_event
            if kind is StreamKind.PARTIAL_DEPTH
            else _OBJECT_HANDLERS.get(event_type)
        )
        if event_type != _EVENT_OF_KIND.get(kind) or handler is None:
            _reject(REASON_MISMATCH_EVENT)
        if kind in PER_SYMBOL_KINDS:
            _check_symbol_matches_stream(stream, data)
        return handler(stream, data)

    def _array(self, stream: str, items: list[object], text: str) -> DecodedFrame:
        """One payload array: a mark price array, or (on any other stream) an unread kind."""
        kind = kind_of(stream)
        if kind is None:
            first = items[0] if items else None
            first_type = first.get("e") if isinstance(first, dict) else None
            return UnknownEvent(stream=stream, event_type=_event_label(first_type))
        if kind is StreamKind.ALL_TICKERS:
            return self._ticker_array(stream, items, text)
        if kind is not StreamKind.ALL_MARK_PRICES:
            _reject(REASON_ARRAY_SHAPE)
        return self._mark_array(stream, items, text)

    def _mark_array(self, stream: str, items: list[object], text: str) -> DecodedFrame:
        ticks: list[MarkPriceTick] = []
        samples: list[str] = []
        rejected = 0
        for element in items:
            try:
                if not isinstance(element, dict) or element.get("e") != _MARK_EVENT:
                    _reject("row is not a mark price update")
                ticks.append(_mark_tick(element))
            except ValueError as problem:
                rejected += 1
                if len(samples) < MAX_SAMPLES:
                    samples.append(safe_sample(f"{problem}: {_row_label(element)}"))
        if rejected > self._max_rejected_fraction * len(items):
            return _malformed(stream, REASON_TOO_MANY_REJECTED, text)
        return MarkPriceEvents(
            stream=stream,
            ticks=tuple(ticks),
            is_array=True,
            rejected=rejected,
            samples=tuple(samples),
        )

    def _ticker_array(self, stream: str, items: list[object], text: str) -> DecodedFrame:
        ticks: list[Ticker24hTick] = []
        seen: set[str] = set()
        samples: list[str] = []
        rejected = 0
        for element in items:
            try:
                if not isinstance(element, dict) or element.get("e") != _TICKER_EVENT:
                    _reject("row is not a rolling 24h ticker")
                tick = _ticker_tick(element)
                if tick.symbol in seen:
                    _reject("duplicate ticker symbol")
                seen.add(tick.symbol)
                ticks.append(tick)
            except ValueError as problem:
                rejected += 1
                if len(samples) < MAX_SAMPLES:
                    samples.append(safe_sample(f"{problem}: {_row_label(element)}"))
        if rejected > self._max_rejected_fraction * len(items):
            return _malformed(stream, REASON_TOO_MANY_REJECTED, text)
        return Ticker24hEvents(
            stream=stream, ticks=tuple(ticks), rejected=rejected, samples=tuple(samples)
        )
