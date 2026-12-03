"""Paper feed subscription plan: the pure kernel (L0).

"Which public market streams does paper trading need, on which route connection does each one
ride, and how does the program move from the streams it holds to the streams it needs without ever
crossing the stream cap of a connection?" This module answers that question and nothing else. It is
pure: no I/O, no clock read, no asyncio, no configuration read and no default cap. Every input
arrives as an argument.

Owner document: the Phase 12/13 design (.cache/p12-design/PLAN.md), task BT17 "Paper feeds and
    latency measurement": depth@100ms and aggTrade subscriptions for every symbol with a paper
    working order or position (HO13-03); key ``paper.feed.max_symbols`` 50; "Must NOT exceed the
    stream limits of Phase 3".
Filled in: Phase 13 (BT17, slice b: the subscription plan kernel only; round 4 made every control
    frame route-pure and made applying a diff safe against the per-connection stream cap; round 5
    made one plan change all-or-nothing across the route connections, bounded the union of the
    stream hosts and refused a pair twice in one frame; round 6 made one plan change all-or-nothing
    across the stream hosts too, through ``host_change_frames``).

Each kind rides its OWN route connection, so the two kinds of one symbol never share a connection
or a control frame:

* ``DEPTH_100MS`` rides ``StreamRoute.PUBLIC``: the diff depth is a PUBLIC stream in the Phase 3
  route table (``trader.adapters.binance.stream_names.ROUTE_RULES``, LIVE 2026-10-10).
* ``AGG_TRADE`` rides ``StreamRoute.MARKET``: the BT17 plan (Files, and H-8: the D19 extension
  "``<symbol>@aggTrade`` MARKET route"). It is NOT in ``ROUTE_RULES`` yet.

The Futures host enforces the route split and a name on the wrong route is acknowledged and silent,
so a frame that mixed the two kinds would lose one of them without any error. ``ROUTE_OF_STREAM``
holds the table; the test pins the depth row to ``stream_names`` and the aggTrade row to the plan
(and to ``stream_names`` once H-8 lands there).

What is here:

* ``PaperFeedStream``: the closed set of stream KINDS one paper symbol needs (``DEPTH_100MS`` and
  ``AGG_TRADE``), and ``ROUTE_OF_STREAM``, the route connection of each kind.
* ``build_feed_plan``: from the frozenset of symbols with a paper working order, the frozenset of
  symbols with a paper position and an explicit ``max_symbols``, either a ``FeedPlan`` (the sorted
  unique symbols and their ordered ``(symbol, kind)`` pairs) or a ``FeedPlanRefusal`` when more
  symbols are needed than ``max_symbols`` allows. Over the cap NOTHING is dropped silently: the
  refusal lists every needed symbol, and the caller decides (it keeps its previous plan).
* ``plan_diff``: the subscribe and unsubscribe pairs that move one plan to another. Opening the
  first order or position of a symbol adds its pairs; closing the last one removes them; an
  unchanged symbol set gives an empty diff. The diff holds BOTH kinds: it is applied per route
  connection by ``connection_frames``, never chunked as it is.
* ``chunk_control_params``: the pairs of ONE kind split into control frames of at most
  ``MAX_PARAMS_PER_FRAME`` (50, the stream seam bound) each; a tuple that mixes kinds or holds a
  pair twice is refused.
* ``connection_frames`` and ``FeedControlFrame``: the frames that move ONE route connection from
  the previous plan to the new one: every UNSUBSCRIBE frame first, then every SUBSCRIBE frame,
  against an explicit count of the streams that connection already holds, refused when any step of
  applying them would carry more than ``PER_CONNECTION_STREAM_CAP``.
* ``plan_change_frames``: the frames of EVERY route connection of one stream host for one plan
  change, or a refusal. One plan change applies to both route connections or to neither
  (HO13-03: depth@100ms AND aggTrade for every symbol).
* ``host_feed_plans``: one plan per stream host, with ``max_symbols`` bounding the UNION of the
  paper symbols of every host.
* ``host_change_frames``: the frames of EVERY stream host for one plan change, or a refusal. It
  calls ``plan_change_frames`` for every host and returns only when every call succeeded, so one
  plan change applies to every route connection of every host or to none, and the shell sends no
  frame of any host unless this function returned.

Stream accounting is per kind, per connection: a plan puts ONE stream per symbol on the route
connection of each kind, so a plan of N symbols holds N streams on its PUBLIC connection and N on
its MARKET connection. The same connections also carry other streams (the market hub's own book,
depth, mark price and kline streams, and always the canary of the connection); the caller counts
them, with the paper streams it already holds, in the ``held_streams`` budget of
``connection_frames``.

What is NOT here, stated plainly (BT17 is NOT complete with this module):

* Wire names. The ``<symbol>@aggTrade`` name is not landed in the Binance stream-name table (D19
  extension, H-8: ``stream_names.kind_of`` returns None for aggTrade), so this module emits KINDS,
  never stream names. The shell that maps each kind to its venue name, holds the subscriptions on a
  connection and sends the frames is a later task.
* The stream host of a symbol. The kernel knows no listing: each symbol rides the connections of
  its own stream host (a USD-M symbol on fstream; a COIN-M symbol on the host the key
  ``stream.coinm_host`` names, dstream by default), so a USD-M and a COIN-M symbol MAY ride
  different connections, and ride the same ones when that key names fstream. The shell reads the
  host of every needed symbol (``trader_domain.market_models.stream_host_for``) and passes it to
  ``host_feed_plans``, which checks the union against ``max_symbols`` before it builds one plan per
  host; then it passes the previous and the new plans of every host, with each (host, route)
  connection's own ``held_streams``, to ``host_change_frames``, and sends a frame of a host only
  when that call returned.
* A stream the market hub holds too. The same name held by the hub and by paper is one stream on
  the connection: counting it twice in ``held_streams`` is conservative, but unsubscribing it when
  paper closes the symbol would silence the hub. Sharing a stream (reference counting) is the
  shell's job.
* Debt: the registry key ``paper.feed.max_symbols`` (plan value 50) is not registered, so this
  module has NO default; the caller passes ``max_symbols`` explicitly. When the key is registered
  the shell reads it from Settings and passes it here unchanged. Decision (round 5): the key bounds
  the UNION of the paper symbols across the stream hosts, never each host on its own. It is one
  key, so this is the conservative reading: USD-M and COIN-M at 50 each would hold 100.

Symbols are checked twice: by the domain ``Symbol`` rule (``exchange_models``: upper case, at most
``SYMBOL_MAX_LENGTH``, printable, no whitespace) AND by the stream-name symbol rule of the Binance
table (word characters only, ``\\w+``), restated here because L0 must not import ``trader.*``; the
test pins the two rules together. A symbol that could not name a stream is refused at the input.

Engineering bounds in this module carry the words "Engineering bound, no document id" in their
docstring.
"""

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from pydantic import TypeAdapter, ValidationError

from trader_domain.exchange_models import Symbol
from trader_domain.market_models import StreamHost
from trader_domain.stream_seam import MAX_PARAMS_PER_FRAME, ControlMethod, StreamRoute

PER_CONNECTION_STREAM_CAP: Final = 900
"""Engineering bound, no document id: the streams one route connection may carry. A restatement of
``trader.adapters.binance.stream_names.MAX_STREAMS_PER_CONNECTION`` (Phase 3, LIVE 2026-10-10: a
batch reaching 1050 was refused with code 4 and the connection closed). L0 cannot import the
adapter, so the test pins the two by equality."""


class PaperFeedStream(StrEnum):
    """The public stream kinds one paper symbol needs (BT17, HO13-03): closed set, in plan order."""

    DEPTH_100MS = "depth_100ms"
    AGG_TRADE = "agg_trade"


_STREAM_ORDER: Final = tuple(PaperFeedStream)

ROUTE_OF_STREAM: Final = MappingProxyType(
    {
        PaperFeedStream.DEPTH_100MS: StreamRoute.PUBLIC,
        PaperFeedStream.AGG_TRADE: StreamRoute.MARKET,
    }
)
"""The route connection each kind rides: the diff depth on PUBLIC (``stream_names.ROUTE_RULES``),
aggTrade on MARKET (BT17 Files, H-8). One table for both stream hosts, as in ``stream_names``."""


def _most_kinds_on_one_route() -> int:
    """How many paper kinds share the busiest route (1: every kind rides its own route)."""
    routes = tuple(ROUTE_OF_STREAM.values())
    return max(routes.count(route) for route in routes)


MAX_SYMBOLS_CEILING: Final = PER_CONNECTION_STREAM_CAP // _most_kinds_on_one_route()
"""The largest ``max_symbols`` accepted (900): a bound on the PLAN alone. Per kind, per connection:
a plan puts one stream per symbol on the route connection of each kind, so a ceiling plan holds 900
depth streams for its PUBLIC connection and 900 aggTrade streams for its MARKET connection, and no
plan alone can cross the per-connection cap. A ceiling plan never fits a LIVE connection: every
live (host, route) connection carries its canary (``trader.adapters.binance.stream_names.CANARIES``,
one stream per connection; only the test reads it, because L0 must not import the adapter), so its
``held_streams`` is at least 1 and ``connection_frames`` refuses the growth to 900 more. Whether a
connection can take a plan NEXT TO the streams it already holds is decided by ``connection_frames``
against its ``held_streams``."""

_STREAM_SYMBOL: Final = re.compile(r"\w+")
"""The stream-name symbol rule of ``trader.adapters.binance.stream_names`` (``_SYMBOL``)."""

_SYMBOL_ADAPTER: Final = TypeAdapter(Symbol)

_PAIR_LEN: Final = 2

_FRAME_METHODS: Final = frozenset({ControlMethod.UNSUBSCRIBE, ControlMethod.SUBSCRIBE})
"""The control methods a paper feed frame may carry (never LIST_SUBSCRIPTIONS or PING)."""

_MAPPING_TYPES: Final = (dict, MappingProxyType)
"""The exact types a mapping input may have: a dict, or a read-only view of one."""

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


def _require_pair(what: str, pair: object) -> None:
    """A ValueError unless ``pair`` is exactly a ``(symbol, PaperFeedStream)`` tuple.

    Exact types: a tuple subclass (a namedtuple) or a list is refused, and so is a ``str`` equal to
    the value of a kind (``PaperFeedStream`` is a StrEnum, so equality alone would accept it).
    """
    if type(pair) is not tuple or len(pair) != _PAIR_LEN or type(pair[1]) is not PaperFeedStream:
        raise ValueError(f"{what}: every pair is a (symbol, PaperFeedStream) tuple")
    _checked_symbol(pair[0])


def _require_one_kind(what: str, pairs: object) -> None:
    """A ValueError unless ``pairs`` is a tuple of exact, distinct pairs of ONE kind (or none).

    A pair twice is refused, as ``stream_names.plan_frames`` ("a stream name appears twice") and the
    stream seam's frame check refuse a name twice: the server holds that stream once, while a count
    by pairs would count it twice.
    """
    if type(pairs) is not tuple:
        raise ValueError(f"{what}: a tuple of pairs is required")
    for pair in pairs:
        _require_pair(what, pair)
    if len({pair[1] for pair in pairs}) > 1:
        raise ValueError(f"{what}: one frame carries one stream kind (each kind has its own route)")
    if len(set(pairs)) != len(pairs):
        raise ValueError(f"{what}: a pair appears twice")


def _require_stream(stream: object) -> None:
    if type(stream) is not PaperFeedStream:
        raise ValueError("connection_frames: stream must be a PaperFeedStream member")


def _require_frame_method(method: object) -> None:
    if type(method) is not ControlMethod or method not in _FRAME_METHODS:
        raise ValueError("FeedControlFrame: the method is SUBSCRIBE or UNSUBSCRIBE")


def _checked_held_type(held_streams: object) -> int:
    if type(held_streams) is not int:
        raise ValueError("held_streams: an int is required (a bool is refused)")
    return held_streams


def _checked_held_per_stream(
    held_streams: Mapping[PaperFeedStream, int],
) -> dict[PaperFeedStream, int]:
    """A copy of ``held_streams`` if it maps every ``PaperFeedStream`` member once, else ValueError.

    Only the keys are checked here; every count is checked by ``connection_frames``.
    """
    if type(held_streams) not in _MAPPING_TYPES:
        raise ValueError("held_streams: a dict of every PaperFeedStream to its count is required")
    copy = dict(held_streams)
    if len(copy) != len(_STREAM_ORDER) or any(type(key) is not PaperFeedStream for key in copy):
        raise ValueError("held_streams: every PaperFeedStream member once, and nothing else")
    return copy


def _checked_host_of(
    host_of: Mapping[str, StreamHost], symbols: tuple[str, ...]
) -> dict[str, StreamHost]:
    """A copy of ``host_of`` if it maps exactly ``symbols`` to ``StreamHost`` members."""
    if type(host_of) not in _MAPPING_TYPES:
        raise ValueError("host_of: a dict of every needed symbol to its StreamHost is required")
    copy = dict(host_of)
    if set(copy) != set(symbols) or any(type(host) is not StreamHost for host in copy.values()):
        raise ValueError("host_of: every needed symbol, and only those, to a StreamHost member")
    return copy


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
        if len(checked) > MAX_SYMBOLS_CEILING:
            raise ValueError("FeedPlan: more symbols than one route connection may carry")
        for pair in self.pairs:
            _require_pair("FeedPlan", pair)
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


def host_feed_plans(
    order_symbols: frozenset[str],
    position_symbols: frozenset[str],
    host_of: Mapping[str, StreamHost],
    max_symbols: int,
) -> Mapping[StreamHost, FeedPlan] | FeedPlanRefusal:
    """One plan per stream host, with ``max_symbols`` bounding the UNION of every host's symbols.

    ``max_symbols`` is the one key ``paper.feed.max_symbols``, read conservatively: it bounds every
    paper symbol together, USD-M and COIN-M, never each stream host on its own. The union is checked
    first (``build_feed_plan``): over the cap the refusal lists every needed symbol and no host plan
    is built. Under it, ``host_of`` (the stream host of every needed symbol, from
    ``market_models.stream_host_for`` in the shell) splits the union: every ``StreamHost`` gets its
    plan, ``EMPTY_PLAN`` when it serves no paper symbol, in the order of ``StreamHost``. The shell
    then passes the previous and the new plans of every host to ``host_change_frames``.

    Refused with a ValueError: every refusal of ``build_feed_plan``, and a ``host_of`` that is not a
    dict (or a read-only view of one) whose keys are exactly the needed symbols and whose values are
    ``StreamHost`` members, over the cap as well as under it.
    """
    whole = build_feed_plan(order_symbols, position_symbols, max_symbols)
    hosts = _checked_host_of(host_of, whole.symbols)
    if type(whole) is FeedPlanRefusal:
        return whole
    plans: dict[StreamHost, FeedPlan] = {}
    for host in StreamHost:
        symbols = tuple(symbol for symbol in whole.symbols if hosts[symbol] is host)
        plans[host] = FeedPlan(symbols=symbols, pairs=_pairs_of(symbols))
    return MappingProxyType(plans)


@dataclass(frozen=True, slots=True)
class FeedPlanDiff:
    """What moves one plan to another: pairs to subscribe and to unsubscribe, each in plan order.

    Both tuples mix the two kinds, and the kinds ride different route connections, so a diff is
    never chunked or sent as it is. Applying it is UNSUBSCRIBE before SUBSCRIBE on each route
    connection, budgeted against the streams that connection already holds: ``connection_frames``.
    """

    subscribe: tuple[FeedPair, ...]
    unsubscribe: tuple[FeedPair, ...]

    @property
    def is_empty(self) -> bool:
        """True when the two plans hold the same streams."""
        return not self.subscribe and not self.unsubscribe


def plan_diff(previous: FeedPlan, new: FeedPlan) -> FeedPlanDiff:
    """The subscribe and unsubscribe pairs that turn ``previous`` into ``new``.

    The pairs of both kinds are mixed; ``connection_frames`` applies them per route connection,
    unsubscribing first.
    """
    if type(previous) is not FeedPlan or type(new) is not FeedPlan:
        raise ValueError("plan_diff: two FeedPlan values are required")
    held = frozenset(previous.pairs)
    needed = frozenset(new.pairs)
    return FeedPlanDiff(
        subscribe=tuple(pair for pair in new.pairs if pair not in held),
        unsubscribe=tuple(pair for pair in previous.pairs if pair not in needed),
    )


def chunk_control_params(pairs: tuple[FeedPair, ...]) -> tuple[tuple[FeedPair, ...], ...]:
    """``pairs`` of ONE kind split, in order, into frames of at most ``MAX_PARAMS_PER_FRAME`` (50).

    Refused with a ValueError: what is not a tuple of exact ``(symbol, PaperFeedStream)`` pairs, a
    tuple that MIXES kinds (each kind rides its own route connection; a frame holding both would
    put one of them on the wrong route, where it is acknowledged and silent), and a pair twice. No
    pairs give no frame (an empty SUBSCRIBE is refused by the server and drops the connection).
    """
    _require_one_kind("chunk_control_params", pairs)
    return tuple(
        pairs[start : start + MAX_PARAMS_PER_FRAME]
        for start in range(0, len(pairs), MAX_PARAMS_PER_FRAME)
    )


@dataclass(frozen=True, slots=True)
class FeedControlFrame:
    """One frame for one route connection: a SUBSCRIBE or UNSUBSCRIBE of 1 to 50 distinct pairs.

    Every pair carries the same ONE kind.

    ``stream`` is that kind and ``route`` the route connection the frame is sent on.
    """

    method: ControlMethod
    pairs: tuple[FeedPair, ...]

    def __post_init__(self) -> None:
        _require_frame_method(self.method)
        _require_one_kind("FeedControlFrame", self.pairs)
        if not 1 <= len(self.pairs) <= MAX_PARAMS_PER_FRAME:
            raise ValueError(f"FeedControlFrame: a frame carries 1..{MAX_PARAMS_PER_FRAME} pairs")

    @property
    def stream(self) -> PaperFeedStream:
        """The one kind every pair of this frame carries."""
        return self.pairs[0][1]

    @property
    def route(self) -> StreamRoute:
        """The route connection this frame is sent on (``ROUTE_OF_STREAM`` of its kind)."""
        return ROUTE_OF_STREAM[self.stream]


def connection_frames(
    previous: FeedPlan,
    new: FeedPlan,
    stream: PaperFeedStream,
    held_streams: int,
) -> tuple[FeedControlFrame, ...]:
    """The frames that move the route connection of ``stream`` from ``previous`` to ``new``.

    The order is the contract: every UNSUBSCRIBE frame first, then every SUBSCRIBE frame, and the
    shell sends a frame only after the one before it is acknowledged. Only the pairs of ``stream``
    are here; the other kind rides its own route connection and gets its own call. This judges ONE
    connection: the shell never sends what it returns directly, it calls ``host_change_frames``,
    which calls ``plan_change_frames`` for every stream host, which calls this for every kind; each
    returns only when every call it made succeeded.

    ``held_streams`` is the explicit budget input: every stream that route connection holds NOW,
    the streams of ``previous`` of this kind included, and every other stream on it (the market
    hub's). Through the unsubscribes the count only falls and through the subscribes it only rises,
    so its largest value at any step of applying the frames is the larger of ``held_streams`` and
    the final count, and both must be at most ``PER_CONNECTION_STREAM_CAP``.

    Refused with a ValueError: ``stream`` not a ``PaperFeedStream`` member; ``held_streams`` not an
    int (a bool is refused) or outside ``len(previous.symbols)..PER_CONNECTION_STREAM_CAP`` (the
    connection holds at least the streams of the previous plan); values that are not ``FeedPlan``;
    a final count above the cap (then no route connection of any stream host gets a frame, through
    ``host_change_frames``, and the caller keeps its previous plans). An unchanged plan gives no
    frame.
    """
    _require_stream(stream)
    held = _checked_held_type(held_streams)
    diff = plan_diff(previous, new)
    floor = len(previous.symbols)
    if not floor <= held <= PER_CONNECTION_STREAM_CAP:
        raise ValueError(f"held_streams: must be in {floor}..{PER_CONNECTION_STREAM_CAP}")
    unsubscribe = tuple(pair for pair in diff.unsubscribe if pair[1] is stream)
    subscribe = tuple(pair for pair in diff.subscribe if pair[1] is stream)
    final = held - len(unsubscribe) + len(subscribe)
    if final > PER_CONNECTION_STREAM_CAP:
        raise ValueError(
            f"connection_frames: the connection would carry {final} streams, "
            f"more than {PER_CONNECTION_STREAM_CAP}"
        )
    frames = [
        FeedControlFrame(method=ControlMethod.UNSUBSCRIBE, pairs=chunk)
        for chunk in chunk_control_params(unsubscribe)
    ]
    frames.extend(
        FeedControlFrame(method=ControlMethod.SUBSCRIBE, pairs=chunk)
        for chunk in chunk_control_params(subscribe)
    )
    return tuple(frames)


def plan_change_frames(
    previous: FeedPlan,
    new: FeedPlan,
    held_streams: Mapping[PaperFeedStream, int],
) -> Mapping[PaperFeedStream, tuple[FeedControlFrame, ...]]:
    """The frames of EVERY route connection of one stream host for one plan change, or a refusal.

    One plan change applies to both route connections or to neither: HO13-03 needs depth@100ms AND
    aggTrade for every symbol, so a symbol must never get one kind without the other.
    ``held_streams`` maps every ``PaperFeedStream`` member, once, to the ``held_streams`` budget of
    the route connection that kind rides on this stream host (``ROUTE_OF_STREAM``: its canary, the
    market hub's streams and the paper streams of ``previous`` of that kind). ``connection_frames``
    is called for every kind, in plan order, and the frames come back grouped per kind, in plan
    order, only when EVERY call succeeded; the first refusal raises its ValueError and nothing is
    returned.

    This judges ONE stream host: the shell never sends what it returns directly, it calls
    ``host_change_frames`` with the plans of every host (from ``host_feed_plans``), which calls this
    for every host and returns only when every call succeeded.

    Refused with a ValueError: ``held_streams`` not a dict (or a read-only view of one) holding
    every ``PaperFeedStream`` member exactly once and nothing else; and every refusal of
    ``connection_frames`` for any kind (a count that is not an int, a bool included, or is out of
    its range; values that are not ``FeedPlan``; a connection that would cross the cap).
    """
    held = _checked_held_per_stream(held_streams)
    frames = {
        stream: connection_frames(previous, new, stream, held[stream]) for stream in _STREAM_ORDER
    }
    return MappingProxyType(frames)


def _checked_per_host[V](what: str, values: Mapping[StreamHost, V]) -> dict[StreamHost, V]:
    """A copy of ``values`` if it maps every ``StreamHost`` member once, else a ValueError.

    The closed checks of ``_checked_held_per_stream``, keyed by stream host: a dict or a read-only
    view of one, exact ``StreamHost`` keys (a ``str`` equal to the value of a host is refused), no
    host missing and none extra. The values are checked by the caller.
    """
    if type(values) not in _MAPPING_TYPES:
        raise ValueError(f"{what}: a dict of every StreamHost is required")
    copy = dict(values)
    if len(copy) != len(StreamHost) or any(type(key) is not StreamHost for key in copy):
        raise ValueError(f"{what}: every StreamHost member once, and nothing else")
    return copy


def _checked_host_plans(
    what: str, plans: Mapping[StreamHost, FeedPlan]
) -> dict[StreamHost, FeedPlan]:
    """A copy of ``plans`` if it maps every ``StreamHost`` member once to a ``FeedPlan``."""
    copy = _checked_per_host(what, plans)
    if any(type(plan) is not FeedPlan for plan in copy.values()):
        raise ValueError(f"{what}: every value is a FeedPlan")
    return copy


def host_change_frames(
    previous_plans: Mapping[StreamHost, FeedPlan],
    new_plans: Mapping[StreamHost, FeedPlan],
    held_streams_per_host: Mapping[StreamHost, Mapping[PaperFeedStream, int]],
) -> Mapping[StreamHost, Mapping[PaperFeedStream, tuple[FeedControlFrame, ...]]]:
    """The frames of EVERY stream host for one plan change, or a refusal: all hosts or none.

    One plan change applies to every route connection of every stream host or to none, as it
    applies to both route connections of one host or to neither (``plan_change_frames``): a change
    that needs a USD-M and a COIN-M symbol must not feed one of them while the frames of the other
    host are refused. ``previous_plans`` and ``new_plans`` hold one ``FeedPlan`` per stream host,
    as ``host_feed_plans`` returns them; ``held_streams_per_host`` maps every stream host to the
    ``held_streams`` budget of ``plan_change_frames`` for that host (every ``PaperFeedStream``
    member once, to the count of the route connection that kind rides on that host).
    ``plan_change_frames`` is called for every host, in ``StreamHost`` order, and the frames come
    back grouped per host, in that order, only when EVERY call succeeded; the first refusal raises
    its ValueError and nothing is returned.

    The shell sends no frame of any host unless this function returned.

    Refused with a ValueError: ``previous_plans``, ``new_plans`` or ``held_streams_per_host`` not a
    dict (or a read-only view of one) holding every ``StreamHost`` member exactly once and nothing
    else (a ``str`` equal to the value of a host is refused, and so is a ``FeedPlanRefusal`` in
    place of the plans); a plan that is not a ``FeedPlan``; and every refusal of
    ``plan_change_frames`` for any host (its budget not one count per kind, a count that is not an
    int, a bool included, or is out of its range, a connection that would cross the cap).
    """
    previous = _checked_host_plans("previous_plans", previous_plans)
    new = _checked_host_plans("new_plans", new_plans)
    held = _checked_per_host("held_streams_per_host", held_streams_per_host)
    frames = {
        host: plan_change_frames(previous[host], new[host], held[host]) for host in StreamHost
    }
    return MappingProxyType(frames)
