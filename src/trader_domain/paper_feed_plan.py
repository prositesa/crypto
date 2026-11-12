"""Paper feed subscription plan: the pure kernel (L0).

"Which public market streams does paper trading need, and how does the program move from the
streams it holds to the streams it needs?" This module answers that question and nothing else. It
is pure: no I/O, no clock read, no asyncio, no configuration read and no default cap. Every input
arrives as an argument.

Owner document: the Phase 12/13 design (.cache/p12-design/PLAN.md), task BT17 "Paper feeds and
    latency measurement": depth@100ms and aggTrade subscriptions for every symbol with a paper
    working order or position (HO13-03); key ``paper.feed.max_symbols`` 50; "Must NOT exceed the
    stream limits of Phase 3".
Filled in: Phase 13 (BT17, slice b: the subscription plan kernel only).

What is here:

* ``PaperFeedStream``: the closed set of stream KINDS one paper symbol needs (``DEPTH_100MS`` and
  ``AGG_TRADE``).
* ``build_feed_plan``: from the frozenset of symbols with a paper working order, the frozenset of
  symbols with a paper position and an explicit ``max_symbols``, either a ``FeedPlan`` (the sorted
  unique symbols and their ordered ``(symbol, kind)`` pairs) or a ``FeedPlanRefusal`` when more
  symbols are needed than ``max_symbols`` allows. Over the cap NOTHING is dropped silently: the
  refusal lists every needed symbol, and the caller decides (it keeps its previous plan).
* ``plan_diff``: the subscribe and unsubscribe pairs that move one plan to another. Opening the
  first order or position of a symbol adds its pairs; closing the last one removes them; an
  unchanged symbol set gives an empty diff.
* ``chunk_control_params``: the pairs of one diff split into control frames of at most
  ``MAX_PARAMS_PER_FRAME`` (50, the stream seam bound) each.

What is NOT here, stated plainly (BT17 is NOT complete with this module):

* Wire names. The ``<symbol>@aggTrade`` name is not landed in the Binance stream-name table (D19
  extension, H-8: ``stream_names.kind_of`` returns None for aggTrade), so this module emits KINDS,
  never stream names. The shell that maps each kind to its venue name, holds the subscriptions on a
  connection and sends the frames is a later task.
* Debt: the registry key ``paper.feed.max_symbols`` (plan value 50) is not registered, so this
  module has NO default; the caller passes ``max_symbols`` explicitly. When the key is registered
  the shell reads it from Settings and passes it here unchanged.

Symbols are checked twice: by the domain ``Symbol`` rule (``exchange_models``: upper case, at most
``SYMBOL_MAX_LENGTH``, printable, no whitespace) AND by the stream-name symbol rule of the Binance
table (word characters only, ``\\w+``), restated here because L0 must not import ``trader.*``; the
test pins the two rules together. A symbol that could not name a stream is refused at the input.

Engineering bounds in this module carry the words "Engineering bound, no document id" in their
docstring.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from pydantic import TypeAdapter, ValidationError

from trader_domain.exchange_models import Symbol
from trader_domain.stream_seam import MAX_PARAMS_PER_FRAME

PER_CONNECTION_STREAM_CAP: Final = 900
"""Engineering bound, no document id: the streams one connection may carry. A restatement of
``trader.adapters.binance.stream_names.MAX_STREAMS_PER_CONNECTION`` (Phase 3, LIVE 2026-10-10: a
batch reaching 1050 was refused with code 4 and the connection closed). L0 cannot import the
adapter, so the test pins the two by equality."""


class PaperFeedStream(StrEnum):
    """The public stream kinds one paper symbol needs (BT17, HO13-03): closed set, in plan order."""

    DEPTH_100MS = "depth_100ms"
    AGG_TRADE = "agg_trade"


_STREAM_ORDER: Final = tuple(PaperFeedStream)

STREAMS_PER_SYMBOL: Final = len(_STREAM_ORDER)
"""How many streams one paper symbol takes (2)."""

MAX_SYMBOLS_CEILING: Final = PER_CONNECTION_STREAM_CAP // STREAMS_PER_SYMBOL
"""The largest ``max_symbols`` accepted (450): at that cap a full plan is exactly the per-connection
stream cap, so no accepted plan can cross it."""

_STREAM_SYMBOL: Final = re.compile(r"\w+")
"""The stream-name symbol rule of ``trader.adapters.binance.stream_names`` (``_SYMBOL``)."""

_SYMBOL_ADAPTER: Final = TypeAdapter(Symbol)

_PAIR_LEN: Final = 2

FeedPair = tuple[str, PaperFeedStream]
"""One subscription of a plan: a symbol and one stream kind."""


def _checked_symbol(value: object) -> str:
    """``value`` if it is a domain ``Symbol`` that can also name a stream, else a ValueError."""
    try:
        symbol = _SYMBOL_ADAPTER.validate_python(value, strict=True)
    except ValidationError:
        raise ValueError("not a valid exchange symbol") from None
    if not _STREAM_SYMBOL.fullmatch(symbol):
        raise ValueError("not a symbol that can name a stream")
    return symbol


def _checked_symbols(what: str, values: object) -> frozenset[str]:
    if type(values) is not frozenset:
        raise ValueError(f"{what}: a frozenset of symbols is required")
    return frozenset(_checked_symbol(value) for value in values)


def _checked_max_symbols(max_symbols: object) -> int:
    if type(max_symbols) is not int:
        raise ValueError("max_symbols: an int is required (a bool is refused)")
    if not 1 <= max_symbols <= MAX_SYMBOLS_CEILING:
        raise ValueError(f"max_symbols: must be in 1..{MAX_SYMBOLS_CEILING}")
    return max_symbols


def _pairs_of(symbols: Iterable[str]) -> tuple[FeedPair, ...]:
    return tuple((symbol, stream) for symbol in symbols for stream in _STREAM_ORDER)


@dataclass(frozen=True, slots=True)
class FeedPlan:
    """The streams paper needs: sorted unique symbols, each with every ``PaperFeedStream``."""

    symbols: tuple[str, ...]
    pairs: tuple[FeedPair, ...]

    def __post_init__(self) -> None:
        if type(self.symbols) is not tuple or type(self.pairs) is not tuple:
            raise ValueError("FeedPlan: symbols and pairs are tuples")
        checked = tuple(_checked_symbol(symbol) for symbol in self.symbols)
        if list(checked) != sorted(set(checked)):
            raise ValueError("FeedPlan: symbols are sorted and unique")
        if len(checked) * STREAMS_PER_SYMBOL > PER_CONNECTION_STREAM_CAP:
            raise ValueError("FeedPlan: more streams than one connection may carry")
        if self.pairs != _pairs_of(checked):
            raise ValueError("FeedPlan: pairs are every stream of every symbol, in plan order")


EMPTY_PLAN: Final = FeedPlan(symbols=(), pairs=())
"""The plan with no paper order and no paper position: no stream."""


@dataclass(frozen=True, slots=True)
class FeedPlanRefusal:
    """More symbols are needed than ``max_symbols`` allows: none is dropped, every one is listed."""

    max_symbols: int
    symbols: tuple[str, ...]

    def __post_init__(self) -> None:
        _checked_max_symbols(self.max_symbols)
        if type(self.symbols) is not tuple:
            raise ValueError("FeedPlanRefusal: symbols is a tuple")
        checked = tuple(_checked_symbol(symbol) for symbol in self.symbols)
        if list(checked) != sorted(set(checked)):
            raise ValueError("FeedPlanRefusal: symbols are sorted and unique")
        if len(checked) <= self.max_symbols:
            raise ValueError("FeedPlanRefusal: only a set larger than max_symbols is refused")


def build_feed_plan(
    order_symbols: frozenset[str],
    position_symbols: frozenset[str],
    max_symbols: int,
) -> FeedPlan | FeedPlanRefusal:
    """The plan for the symbols with a paper working order or a paper position, or a refusal.

    ``max_symbols`` is ``paper.feed.max_symbols`` passed by the caller (no default here; the key is
    not registered yet). A symbol with both an order and a position appears once. Refused with a
    ValueError: an input that is not a frozenset, an invalid symbol, a ``max_symbols`` that is not
    an int (a bool is refused) or is outside ``1..MAX_SYMBOLS_CEILING``.
    """
    orders = _checked_symbols("order_symbols", order_symbols)
    positions = _checked_symbols("position_symbols", position_symbols)
    cap = _checked_max_symbols(max_symbols)
    symbols = tuple(sorted(orders | positions))
    if len(symbols) > cap:
        return FeedPlanRefusal(max_symbols=cap, symbols=symbols)
    return FeedPlan(symbols=symbols, pairs=_pairs_of(symbols))


@dataclass(frozen=True, slots=True)
class FeedPlanDiff:
    """What moves one plan to another: pairs to subscribe and to unsubscribe, each in plan order."""

    subscribe: tuple[FeedPair, ...]
    unsubscribe: tuple[FeedPair, ...]

    @property
    def is_empty(self) -> bool:
        """True when the two plans hold the same streams."""
        return not self.subscribe and not self.unsubscribe


def plan_diff(previous: FeedPlan, new: FeedPlan) -> FeedPlanDiff:
    """The subscribe and unsubscribe pairs that turn ``previous`` into ``new``."""
    if type(previous) is not FeedPlan or type(new) is not FeedPlan:
        raise ValueError("plan_diff: two FeedPlan values are required")
    held = frozenset(previous.pairs)
    needed = frozenset(new.pairs)
    return FeedPlanDiff(
        subscribe=tuple(pair for pair in new.pairs if pair not in held),
        unsubscribe=tuple(pair for pair in previous.pairs if pair not in needed),
    )


def chunk_control_params(pairs: tuple[FeedPair, ...]) -> tuple[tuple[FeedPair, ...], ...]:
    """``pairs`` split, in order, into frames of at most ``MAX_PARAMS_PER_FRAME`` (50) each.

    No pairs give no frame (an empty SUBSCRIBE is refused by the server and drops the connection).
    """
    if type(pairs) is not tuple:
        raise ValueError("chunk_control_params: a tuple of pairs is required")
    items: tuple[object, ...] = pairs
    for pair in items:
        if (
            type(pair) is not tuple
            or len(pair) != _PAIR_LEN
            or type(pair[1]) is not PaperFeedStream
        ):
            raise ValueError("chunk_control_params: every item is a (symbol, PaperFeedStream) pair")
        _checked_symbol(pair[0])
    return tuple(
        pairs[start : start + MAX_PARAMS_PER_FRAME]
        for start in range(0, len(pairs), MAX_PARAMS_PER_FRAME)
    )
