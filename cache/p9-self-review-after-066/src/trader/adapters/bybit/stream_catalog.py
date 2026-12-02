"""The Bybit public linear stream: topic names by construction, the route and the control plan.

Owner document: the multi-venue plan of 2026-10-16 (.cache/mv-design/PLAN.md task MV7, the line
    "stream_catalog.py and stream_codec.py: topics tickers.{s}, orderbook.{1|50}.{s},
    publicTrade.{s}, allLiquidation.{s}, kline.{i}.{s}"; conflict C10: the watch set runs on the
    stream, at most 40 symbols a venue, depth for at most 10); the stream seam of task MV5
    (``trader_domain.stream_seam``: ``StreamRoute.BYBIT_LINEAR_PUBLIC``, ``ControlDialect.BYBIT``,
    the PING every 20 s, ``BYBIT_ARGS_CHARS_CEILING``); DOC v5/ws/connect and
    v5/websocket/public/* (FV research section 4.3); LIVE 2026-10-15 (.cache/mv-design/fixtures/
    bybit ``ws_*.json``: every topic below answered on ``/v5/public/linear``).
Filled in: multi-venue task MV7, READ SIDE ONLY. PUBLIC topics only: no private topic, no order
    entry and no login exists here or in the seam.

A topic NAME is built here and nowhere else, and has exactly one spelling, ``BybitTopic.name``:
``tickers.BTCUSDT``, ``orderbook.50.BTCUSDT``, ``publicTrade.BTCUSDT``, ``allLiquidation.BTCUSDT``,
``kline.1.BTCUSDT``. ``BybitTopic.parse`` reads only that spelling back (the codec uses it on every
frame's ``topic``). The book depths are the plan's 1 and 50 (DOC also offers 200 and 1000 on
linear: not used); a kline interval is one of the eight timeframes (``endpoints.KLINE_INTERVALS``).
A symbol is a Bybit symbol (``parse_market.check_symbol``): Bybit symbols are ASCII (LIVE), so a
topic needs no case or encoding rule.

``plan_controls`` turns a list of topics into SUBSCRIBE (or UNSUBSCRIBE) controls of the BYBIT
dialect, at most ``TOPICS_PER_FRAME`` a frame with consecutive request ids, and refuses a
subscription whose topics, written as the JSON list the venue reads, hold more than the seam's
``BYBIT_ARGS_CHARS_CEILING`` (18,000 of the venue's 21,000 characters a connection). The caller
also runs the seam's ``SubscribeBudget`` per connection; this check makes a plan that can never fit
fail before anything is sent.
"""

import json
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Final, Self

from trader.adapters.bybit.endpoints import KLINE_INTERVALS, TIMEFRAME_OF_INTERVAL
from trader.adapters.bybit.parse_market import check_symbol
from trader.adapters.bybit.settings import STREAM_ROUTE
from trader_domain.candles import Timeframe
from trader_domain.stream_seam import (
    BYBIT_ARGS_CHARS_CEILING,
    ControlDialect,
    ControlMethod,
    StreamControl,
)

STREAM_BOOK_DEPTHS: Final = (1, 50)
"""The book depths of the plan's ``orderbook.{1|50}.{s}`` (DOC v5/websocket/public/orderbook:
linear 1, 50, 200 and 1000; LIVE 2026-10-15 1 and 50)."""
TOPICS_PER_FRAME: Final = 10
"""Engineering bound: topics in one SUBSCRIBE frame (DOC states 10 a request for spot and no
number for linear; LIVE 2026-10-15 five in one frame were acknowledged)."""
TOPIC_SEPARATOR: Final = "."


class TopicKind(StrEnum):
    """The public topics the program reads (the value is the first part of the name)."""

    TICKERS = "tickers"
    ORDERBOOK = "orderbook"
    PUBLIC_TRADE = "publicTrade"
    ALL_LIQUIDATION = "allLiquidation"
    KLINE = "kline"


_PARTS_PLAIN: Final = 2
_PARTS_WITH_PARAMETER: Final = 3


@dataclass(frozen=True, slots=True)
class BybitTopic:
    """One public topic: a kind, a symbol and, for a book its depth, for a kline its timeframe.

    Raises (on construction):
        ValueError: a symbol that is not a Bybit symbol, a depth that is not 1 or 50 on a book, a
            depth or a timeframe on a kind that has none, a missing one on a kind that needs it.
    """

    kind: TopicKind
    symbol: str
    depth: int | None = None
    timeframe: Timeframe | None = None

    def __post_init__(self) -> None:
        """Refuse a topic the catalog may not build."""
        kind: object = self.kind
        if not isinstance(kind, TopicKind):
            raise TypeError("kind is a TopicKind member")
        check_symbol(self.symbol)
        needs_depth = kind is TopicKind.ORDERBOOK
        needs_frame = kind is TopicKind.KLINE
        if needs_depth != (self.depth is not None) or needs_frame != (self.timeframe is not None):
            raise ValueError("only a book topic has a depth and only a kline topic a timeframe")
        if needs_depth and not (type(self.depth) is int and self.depth in STREAM_BOOK_DEPTHS):
            raise ValueError("a book topic has depth 1 or 50")
        frame: object = self.timeframe
        if needs_frame and not isinstance(frame, Timeframe):
            raise TypeError("a kline topic's timeframe is a Timeframe member")

    @property
    def name(self) -> str:
        """The one spelling of the topic."""
        if self.depth is not None:
            return TOPIC_SEPARATOR.join((self.kind.value, str(self.depth), self.symbol))
        if self.timeframe is not None:
            return TOPIC_SEPARATOR.join(
                (self.kind.value, KLINE_INTERVALS[self.timeframe], self.symbol)
            )
        return TOPIC_SEPARATOR.join((self.kind.value, self.symbol))

    @classmethod
    def parse(cls, name: str) -> Self:
        """The topic whose ``name`` is exactly ``name``.

        Raises:
            ValueError: any other text (an unknown kind, a depth or interval the catalog does not
                build, another spelling).
        """
        text: object = name
        if not isinstance(text, str):
            raise TypeError("a topic name is text")
        parts = text.split(TOPIC_SEPARATOR)
        kind = TopicKind(parts[0])
        if kind is TopicKind.ORDERBOOK and len(parts) == _PARTS_WITH_PARAMETER:
            if not parts[1].isascii() or not parts[1].isdigit():
                raise ValueError("a book depth is a number")
            topic = cls(kind, parts[2], depth=int(parts[1]))
        elif kind is TopicKind.KLINE and len(parts) == _PARTS_WITH_PARAMETER:
            frame = TIMEFRAME_OF_INTERVAL.get(parts[1])
            if frame is None:
                raise ValueError("not a kline interval of the catalog")
            topic = cls(kind, parts[2], timeframe=frame)
        elif len(parts) == _PARTS_PLAIN:
            topic = cls(kind, parts[1])
        else:
            raise ValueError("not the spelling of a topic")
        if topic.name != text:
            raise ValueError("not the one spelling of a topic")
        return topic


def tickers_topic(symbol: str) -> str:
    """``tickers.<symbol>``: a snapshot, then deltas of the changed fields (100 ms, DOC)."""
    return BybitTopic(TopicKind.TICKERS, symbol).name


def orderbook_topic(symbol: str, depth: int) -> str:
    """``orderbook.<1|50>.<symbol>``: synchronised by ``ws_book.BybitBookSync`` (task MV6)."""
    return BybitTopic(TopicKind.ORDERBOOK, symbol, depth=depth).name


def public_trade_topic(symbol: str) -> str:
    """``publicTrade.<symbol>``: batches of trades of the tape."""
    return BybitTopic(TopicKind.PUBLIC_TRADE, symbol).name


def all_liquidation_topic(symbol: str) -> str:
    """``allLiquidation.<symbol>``: every liquidation of the symbol (LIVE: rare, 3 in 58 s)."""
    return BybitTopic(TopicKind.ALL_LIQUIDATION, symbol).name


def kline_topic(symbol: str, timeframe: Timeframe) -> str:
    """``kline.<interval>.<symbol>`` for one of the eight timeframes."""
    return BybitTopic(TopicKind.KLINE, symbol, timeframe=timeframe).name


def args_chars(names: Sequence[str]) -> int:
    """Characters of ``names`` written as the compact JSON list the venue reads (0 for none)."""
    if not names:
        return 0
    return len(json.dumps(list(names), separators=(",", ":")))


def plan_controls(
    names: Sequence[str],
    *,
    first_request_id: int,
    method: ControlMethod = ControlMethod.SUBSCRIBE,
) -> tuple[StreamControl, ...]:
    """SUBSCRIBE (or UNSUBSCRIBE) controls of the BYBIT dialect for ``names`` (see the module).

    Raises:
        ValueError: no topic, a name that is not the one spelling of a catalog topic, a topic twice,
            a method other than SUBSCRIBE or UNSUBSCRIBE, or a subscription over the args ceiling.
    """
    if method not in {ControlMethod.SUBSCRIBE, ControlMethod.UNSUBSCRIBE}:
        raise ValueError("a topic plan subscribes or unsubscribes")
    topics = tuple(BybitTopic.parse(name).name for name in names)
    if not topics or len(set(topics)) != len(topics):
        raise ValueError("a plan names each topic once, and at least one")
    if method is ControlMethod.SUBSCRIBE and args_chars(topics) > BYBIT_ARGS_CHARS_CEILING:
        raise ValueError("the topics exceed the args ceiling of one Bybit connection")
    batches = [
        topics[start : start + TOPICS_PER_FRAME]
        for start in range(0, len(topics), TOPICS_PER_FRAME)
    ]
    return tuple(
        StreamControl(method, batch, first_request_id + index, ControlDialect.BYBIT)
        for index, batch in enumerate(batches)
    )


def ping_control(request_id: int) -> StreamControl:
    """The PING of the BYBIT dialect (``{"op":"ping"}``, every 20 s: the seam's ``PING_RULES``)."""
    return StreamControl(ControlMethod.PING, (), request_id, ControlDialect.BYBIT)


__all__ = [
    "STREAM_BOOK_DEPTHS",
    "STREAM_ROUTE",
    "TOPICS_PER_FRAME",
    "TOPIC_SEPARATOR",
    "BybitTopic",
    "TopicKind",
    "all_liquidation_topic",
    "args_chars",
    "kline_topic",
    "orderbook_topic",
    "ping_control",
    "plan_controls",
    "public_trade_topic",
    "tickers_topic",
]
