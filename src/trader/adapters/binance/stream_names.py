"""Binance stream names, the route table and the canary of every connection (pure).

"Which exact text goes into SUBSCRIBE, on which route does the server answer it, and which stream
proves a connection alive?" A wrong answer to the first two is SILENT: the exchange acknowledges ANY
string (an invalid name, an upper-case name, a name on the wrong route, an expired contract), and
then sends nothing. So every name here is built by a template, never typed by hand, and every
template is registered under exactly one route. The module builds text and answers questions about
text; it subscribes to nothing, opens nothing and knows no listing.

Owner document: research/binance.md BX-ENV-02 (routed stream paths), BX-ENV-07 (non-ASCII symbols),
    BX-RL-06 (lower-case symbols, 1024 streams per connection); MARKET_INTELLIGENCE.md section 3.1
    (the sources); the Phase 3 design of 2026-10-10 (plan section 1.2, decisions D7, D8, D9, D17
    and task T7).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY. Public market streams only: no user-data stream,
    no private route and no order-capable method can be named here.

Facts the code encodes (LIVE 2026-10-10 unless marked):

* Symbols are lower case in a stream name. The lowering is ASCII-ONLY: five TRADING symbols are
  Chinese-named and ``str.lower`` is not safe for every non-ASCII letter (U+0130 gives two
  characters), so a non-ASCII letter is kept as it is. A Chinese symbol delivered 240 frames in 8 s.
* The default speed has NO suffix: the diff depth default is 250 ms (``@250ms`` is acknowledged and
  silent) and the mark price default is 3 s (``@3s`` is acknowledged and silent). ``@100ms`` and
  ``@500ms`` (depth) and ``@1s`` (mark price) are the only suffixes. ``kline_1s`` is acknowledged
  and silent; the eight timeframes of GL 0.5 are the only kline intervals.
* The Futures production host ENFORCES the route split: ``bookTicker``, ``!bookTicker`` and the diff
  depth are PUBLIC; the mark price streams, the kline and ``tradingSession`` (not listed in
  BX-ENV-02; LIVE it was delivered on the market route in the 90 s ``allmarket`` run) are MARKET.
  The COIN-M host tolerates either route (three investigators) but is not documented to, so the one
  table is applied to both hosts and nothing changes the day that host starts to enforce.
* Soft cap of 900 streams per connection: 1000 were accepted and a batch that reached 1050 was
  refused with error code 4 AND the connection was closed (the document says 1024).
"""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from trader_domain.candles import TIMEFRAMES, parse_timeframe
from trader_domain.exchange_models import SYMBOL_MAX_LENGTH
from trader_domain.market_models import StreamHost, StreamKind
from trader_domain.stream_seam import MAX_PARAM_CHARS, MAX_PARAMS_PER_FRAME, StreamRoute

MAX_STREAMS_PER_CONNECTION: Final = 900
"""Engineering bound, no document id: streams that one connection may carry. BX-RL-06 says 1024;
LIVE 2026-10-10 a batch reaching 1050 was refused with code 4 and the connection was closed, so the
soft cap sits below the document and a plan is never allowed to cross it."""

ROUTES_VERIFIED_ON: Final = "2026-10-10"
"""The day the route of every template was checked against the production host (LIVE)."""

DEPTH_SUFFIX_BY_SPEED_MS: Final = MappingProxyType({100: "@100ms", 250: "", 500: "@500ms"})
"""Diff depth: speed in ms to name suffix. 250 is the default speed and has NO suffix (LIVE:
``@250ms`` is acknowledged and silent)."""

PARTIAL_DEPTH_SUFFIX_BY_SPEED_MS: Final = MappingProxyType({100: "@100ms", 500: "@500ms"})
"""OP4 selects depth20 at 100 ms hot or 500 ms warm; neither is a default."""

MARK_SUFFIX_BY_SPEED_S: Final = MappingProxyType({1: "@1s", 3: ""})
"""Mark price: speed in seconds to name suffix. 3 is the default speed and has NO suffix (LIVE:
``@3s`` is acknowledged and silent)."""

_UPPER_ASCII: Final = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
_ASCII_LOWER: Final = MappingProxyType(str.maketrans(_UPPER_ASCII, _UPPER_ASCII.lower()))
_SYMBOL: Final = re.compile(r"\w+")
_WHITESPACE: Final = re.compile(r"\s")

_ALL_BOOK: Final = "!bookTicker"
_ALL_TICKERS: Final = "!ticker@arr"
_AGGREGATE_TRADE: Final = "aggTrade"
_ALL_MARK: Final = "!markPrice@arr"
_SESSION: Final = "tradingSession"
_BOOK: Final = "bookTicker"
_DEPTH: Final = "depth"
_PARTIAL_DEPTH: Final = "depth20"
_MARK: Final = "markPrice"
_KLINE: Final = "kline_"


def ascii_lower(text: str) -> str:
    """``text`` with the ASCII letters A to Z lower-cased and every other character unchanged.

    ``str.lower`` is NOT used: it changes some non-ASCII letters (U+0130 becomes two characters),
    and the Chinese-named symbols of the exchange must round-trip.
    """
    return text.translate(_ASCII_LOWER)


def _checked_symbol(symbol: object) -> str:
    """The stream-name form of ``symbol``, or a ValueError.

    A symbol is word characters only (letters of any script, digits, the underscore of a delivery
    contract such as ``BTCUSDT_261225``) and at most ``SYMBOL_MAX_LENGTH`` long. Anything that could
    change the meaning of a name (``@``, ``!``, ``/``, a quote, a space) is refused.
    """
    if type(symbol) is not str or len(symbol) > SYMBOL_MAX_LENGTH or not _SYMBOL.fullmatch(symbol):
        raise ValueError("not a symbol that can name a stream")
    return ascii_lower(symbol)


def _suffix(table: Mapping[int, str], speed: object, what: str) -> str:
    """The name suffix of ``speed`` in ``table``, or a ValueError (a bool is refused)."""
    if type(speed) is not int or speed not in table:
        raise ValueError(f"{what} is not one of {sorted(table)}")
    return table[speed]


# ---------------------------------------------------------------------------------------------
# The route table
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class RouteRule:
    """The route of one stream kind and how it was verified."""

    kind: StreamKind
    route: StreamRoute
    verified_on: str
    evidence: str


ROUTE_RULES: Final = (
    RouteRule(
        StreamKind.ALL_TICKERS,
        StreamRoute.MARKET,
        "2026-11-24",
        "Official Binance merged UM+CM !ticker@arr on fstream/market/stream",
    ),
    RouteRule(
        StreamKind.AGGREGATE_TRADE,
        StreamRoute.MARKET,
        "2026-11-24",
        "Official Binance selected symbol aggTrade on market route",
    ),
    RouteRule(
        StreamKind.BOOK_TICKER,
        StreamRoute.PUBLIC,
        ROUTES_VERIFIED_ON,
        "BX-ENV-02; LIVE: a name on the wrong route is acknowledged and silent (plan 1.2)",
    ),
    RouteRule(
        StreamKind.ALL_BOOK_TICKERS,
        StreamRoute.PUBLIC,
        ROUTES_VERIFIED_ON,
        "BX-ENV-02; LIVE: about 100 messages per second, one row per symbol every 5 s at most",
    ),
    RouteRule(
        StreamKind.DEPTH,
        StreamRoute.PUBLIC,
        ROUTES_VERIFIED_ON,
        "BX-ENV-02 (diff depth); LIVE: 100 ms and 500 ms deliver, the 250 ms suffix is silent",
    ),
    RouteRule(
        StreamKind.MARK_PRICE,
        StreamRoute.MARKET,
        ROUTES_VERIFIED_ON,
        "BX-ENV-02; LIVE: one object per second per symbol at the 1 s speed",
    ),
    RouteRule(
        StreamKind.ALL_MARK_PRICES,
        StreamRoute.MARKET,
        ROUTES_VERIFIED_ON,
        "BX-ENV-02; LIVE: two arrays per second (745 and 217 rows)",
    ),
    RouteRule(
        StreamKind.KLINE,
        StreamRoute.MARKET,
        ROUTES_VERIFIED_ON,
        "BX-ENV-02; LIVE: a closed 1 m bar arrives 0.007 s to 3.0 s after the bar end",
    ),
    RouteRule(
        StreamKind.TRADING_SESSION,
        StreamRoute.MARKET,
        ROUTES_VERIFIED_ON,
        "UNDOCUMENTED in BX-ENV-02; LIVE: six small frames per second on the market route",
    ),
    RouteRule(
        StreamKind.PARTIAL_DEPTH,
        StreamRoute.PUBLIC,
        "2026-12-03",
        "OP4 PLAN 938/952/958; Binance Futures partial-depth20 stream template",
    ),
)
"""One rule per stream kind (a test pins that every kind appears exactly once)."""

STREAM_ROUTES: Final = MappingProxyType(
    {host: MappingProxyType({rule.kind: rule.route for rule in ROUTE_RULES}) for host in StreamHost}
)
"""The route of every kind per host: ``STREAM_ROUTES[host][kind]`` (one table for both hosts)."""


@dataclass(frozen=True, slots=True)
class CanaryRule:
    """The stream that proves one connection alive, and what it needs to be built."""

    kind: StreamKind
    needs_reference_symbol: bool
    evidence: str


CANARIES: Final = MappingProxyType(
    {
        (StreamHost.FSTREAM, StreamRoute.PUBLIC): CanaryRule(
            StreamKind.ALL_BOOK_TICKERS,
            needs_reference_symbol=False,
            evidence="LIVE: about 100 messages per second, largest gap 0.42 s",
        ),
        (StreamHost.FSTREAM, StreamRoute.MARKET): CanaryRule(
            StreamKind.ALL_MARK_PRICES,
            needs_reference_symbol=False,
            evidence="LIVE: two arrays per second, largest gap 0.69 s",
        ),
        (StreamHost.DSTREAM, StreamRoute.PUBLIC): CanaryRule(
            StreamKind.DEPTH,
            needs_reference_symbol=True,
            evidence="LIVE: reference COIN-M perpetual, 8 to 9 per second, largest gap 0.22 s",
        ),
        (StreamHost.DSTREAM, StreamRoute.MARKET): CanaryRule(
            StreamKind.MARK_PRICE,
            needs_reference_symbol=True,
            evidence="LIVE: reference COIN-M perpetual, exactly one per second, largest gap 1.10 s",
        ),
    }
)
"""The canary of each (host, route) connection (task T7, plan section 1.2). Every canary kind is
routed to the route of its own connection (a test pins it)."""


# ---------------------------------------------------------------------------------------------
# Classification of a name (exact: only names that a template here produces)
# ---------------------------------------------------------------------------------------------


def _symbol_suffixes() -> Mapping[str, StreamKind]:
    """Every text that may follow ``<symbol>@`` in a name that a template here produces."""
    found: dict[str, StreamKind] = {
        _BOOK: StreamKind.BOOK_TICKER,
        _AGGREGATE_TRADE: StreamKind.AGGREGATE_TRADE,
    }
    found.update(
        {f"{_DEPTH}{tail}": StreamKind.DEPTH for tail in DEPTH_SUFFIX_BY_SPEED_MS.values()}
    )
    found.update(
        {
            f"{_PARTIAL_DEPTH}{tail}": StreamKind.PARTIAL_DEPTH
            for tail in PARTIAL_DEPTH_SUFFIX_BY_SPEED_MS.values()
        }
    )
    found.update(
        {f"{_MARK}{tail}": StreamKind.MARK_PRICE for tail in MARK_SUFFIX_BY_SPEED_S.values()}
    )
    found.update({f"{_KLINE}{frame.value}": StreamKind.KLINE for frame in TIMEFRAMES})
    return found


_SYMBOL_SUFFIXES: Final = MappingProxyType(_symbol_suffixes())
_FIXED_NAMES: Final = MappingProxyType(
    {
        _ALL_BOOK: StreamKind.ALL_BOOK_TICKERS,
        _ALL_TICKERS: StreamKind.ALL_TICKERS,
        _SESSION: StreamKind.TRADING_SESSION,
        **{
            f"{_ALL_MARK}{tail}": StreamKind.ALL_MARK_PRICES
            for tail in MARK_SUFFIX_BY_SPEED_S.values()
        },
    }
)

PER_SYMBOL_KINDS: Final = frozenset(
    {
        StreamKind.BOOK_TICKER,
        StreamKind.DEPTH,
        StreamKind.PARTIAL_DEPTH,
        StreamKind.MARK_PRICE,
        StreamKind.KLINE,
        StreamKind.AGGREGATE_TRADE,
    }
)
"""The kinds whose name starts with a symbol (the others are universe-wide)."""


def kind_of(name: object) -> StreamKind | None:
    """The kind of a stream name that a template here produces, or None for any other text.

    The match is EXACT: an upper-case symbol, ``@250ms``, ``@3s``, ``kline_1s``, a name with a path
    or a space, every name this program does not subscribe to give None.
    """
    if type(name) is not str:
        return None
    fixed = _FIXED_NAMES.get(name)
    if fixed is not None:
        return fixed
    symbol, separator, tail = name.partition("@")
    if not separator or not _SYMBOL.fullmatch(symbol) or len(symbol) > SYMBOL_MAX_LENGTH:
        return None
    if symbol != ascii_lower(symbol):
        return None
    return _SYMBOL_SUFFIXES.get(tail)


def _usable_name(name: object) -> bool:
    """True for a text that can be one parameter of a control frame (the seam checks it again)."""
    return (
        type(name) is str
        and 0 < len(name) <= MAX_PARAM_CHARS
        and name.isprintable()
        and not _WHITESPACE.search(name)
    )


def _require_member(value: object, enum_type: type[StrEnum], what: str) -> None:
    """A ValueError unless ``value`` is exactly a member of ``enum_type`` (text is not)."""
    if type(value) is not enum_type:
        raise ValueError(f"{what} must be a {enum_type.__name__} member")


def _is_name_sequence(names: object) -> bool:
    """True for a list or tuple (not a bare string, not a generator that could be consumed)."""
    return isinstance(names, list | tuple)


def _required(reference_symbol: str | None) -> str:
    if reference_symbol is None:
        raise ValueError("this canary needs a reference symbol")
    return reference_symbol


class BinanceStreamCatalog:
    """The ``StreamCatalog`` of Binance Futures: names by template, routes, canaries, frame plans.

    Pure and stateless. Every builder returns a name that ``kind_of`` classifies; a bad argument is
    a ValueError, never a name that the exchange would acknowledge and ignore.

    One thing it cannot tell is a SYMBOL from a PAIR: ``build_mark_price("BTCUSD", 1)`` is the name
    ``btcusd@markPrice@1s``, which the exchange acknowledges and never answers (pair-level mark
    streams are silent, five captures of 2026-10-10; wire finding W5 of the chunk A review). The
    caller builds every name, and the reference symbol of a canary, from ``ContractRecord.symbol``
    (``BTCUSD_PERP``) and never from its ``pair``; ``tests/unit/marketdata/test_subscriptions.py``
    pins that the plans of the hub do.
    """

    def build_book_ticker(self, symbol: str) -> str:
        """``<symbol>@bookTicker`` (PUBLIC route)."""
        return f"{_checked_symbol(symbol)}@{_BOOK}"

    def build_all_book_tickers(self) -> str:
        """``!bookTicker`` (PUBLIC route): about 100 messages per second for the whole universe."""
        return _ALL_BOOK

    def build_all_tickers(self) -> str:
        """``!ticker@arr`` on the existing MARKET route."""
        return _ALL_TICKERS

    def build_aggregate_trade(self, symbol: str) -> str:
        """``<symbol>@aggTrade`` for an actually selected symbol."""
        return f"{_checked_symbol(symbol)}@{_AGGREGATE_TRADE}"

    def build_depth(self, symbol: str, speed_ms: int) -> str:
        """``<symbol>@depth@100ms`` / ``@depth@500ms``; 250 is the default and has NO suffix."""
        tail = _suffix(DEPTH_SUFFIX_BY_SPEED_MS, speed_ms, "depth speed in ms")
        return f"{_checked_symbol(symbol)}@{_DEPTH}{tail}"

    def build_partial_depth(self, symbol: str, speed_ms: int) -> str:
        """Approved OP4 top-20 snapshot stream; never the diff-depth template."""
        tail = _suffix(PARTIAL_DEPTH_SUFFIX_BY_SPEED_MS, speed_ms, "partial depth speed in ms")
        return f"{_checked_symbol(symbol)}@{_PARTIAL_DEPTH}{tail}"

    def build_mark_price(self, symbol: str, speed_s: int) -> str:
        """``<symbol>@markPrice@1s``; 3 is the default speed and has NO suffix."""
        tail = _suffix(MARK_SUFFIX_BY_SPEED_S, speed_s, "mark price speed in s")
        return f"{_checked_symbol(symbol)}@{_MARK}{tail}"

    def build_all_mark_prices(self, speed_s: int) -> str:
        """``!markPrice@arr@1s``; 3 is the default speed and has NO suffix."""
        tail = _suffix(MARK_SUFFIX_BY_SPEED_S, speed_s, "mark price speed in s")
        return f"{_ALL_MARK}{tail}"

    def build_kline(self, symbol: str, interval: str) -> str:
        """``<symbol>@kline_<interval>`` for one of the eight timeframes of GL 0.5.

        ``1s`` (acknowledged and silent), ``1M``, ``1w`` and every other text are refused.
        """
        frame = parse_timeframe(interval)
        if frame is None:
            raise ValueError("not one of the eight kline intervals")
        return f"{_checked_symbol(symbol)}@{_KLINE}{frame.value}"

    def build_trading_session(self) -> str:
        """``tradingSession`` (MARKET route): one frame per market group."""
        return _SESSION

    def kind_of(self, name: str) -> StreamKind | None:
        """The kind of a name this catalog builds, or None (see the module function)."""
        return kind_of(name)

    def route_for(self, host: StreamHost, kind: StreamKind) -> StreamRoute:
        """The route that carries ``kind`` on ``host``; a ValueError for any other argument."""
        _require_member(host, StreamHost, "host")
        _require_member(kind, StreamKind, "kind")
        route = STREAM_ROUTES[host].get(kind)
        if route is None:
            raise ValueError("no route is registered for this kind")
        return route

    def canary_for(
        self,
        host: StreamHost,
        route: StreamRoute,
        reference_symbol: str | None,
        *,
        depth_speed_ms: int,
        mark_speed_s: int,
    ) -> str:
        """The stream that proves a ``host`` / ``route`` connection alive.

        The fstream connections need no reference symbol: ``!bookTicker`` on PUBLIC and
        ``!markPrice@arr`` (at ``mark_speed_s``) on MARKET. The dstream connections use a reference
        COIN-M perpetual: its diff depth (at ``depth_speed_ms``) on PUBLIC and its mark price (at
        ``mark_speed_s``) on MARKET. A missing reference symbol is a ValueError.

        At ``mark_speed_s`` 3 the dstream MARKET canary flows only every 3 s (median gap 2.999 s,
        maximum 3.29 s, LIVE 2026-10-10), not "at least once a second". What keeps that link from
        reading as dead is the configuration rule of ``trader.config.consistency``:
        ``data.conn_silence_ms`` must then be at least 3500 (wire finding W1 of the chunk A
        review; a test pins the captured gaps against the limits).
        """
        _require_member(host, StreamHost, "host")
        _require_member(route, StreamRoute, "route")
        rule = CANARIES.get((host, route))
        if rule is None:
            raise ValueError("no canary is registered for this connection")
        if rule.kind is StreamKind.ALL_BOOK_TICKERS:
            return self.build_all_book_tickers()
        if rule.kind is StreamKind.ALL_MARK_PRICES:
            return self.build_all_mark_prices(mark_speed_s)
        if rule.kind is StreamKind.DEPTH:
            return self.build_depth(_required(reference_symbol), depth_speed_ms)
        if rule.kind is StreamKind.MARK_PRICE:
            return self.build_mark_price(_required(reference_symbol), mark_speed_s)
        raise ValueError("the canary rule names a kind that has no builder")

    def plan_frames(self, names: Sequence[str]) -> tuple[tuple[str, ...], ...]:
        """Split ``names`` into SUBSCRIBE batches of at most 50 names, in order.

        Refused with a ValueError: more than ``MAX_STREAMS_PER_CONNECTION`` names (900), a name
        twice, and any text that is not a name this catalog builds (an upper-case symbol,
        ``@250ms``, a path, a stream this program never subscribes to). An empty list gives no
        batch.
        """
        if not _is_name_sequence(names):
            raise ValueError("names must be a sequence of stream names")
        items = tuple(names)
        if len(items) > MAX_STREAMS_PER_CONNECTION:
            raise ValueError(f"a plan holds at most {MAX_STREAMS_PER_CONNECTION} streams")
        if not all(_usable_name(name) and kind_of(name) is not None for name in items):
            raise ValueError("a name in the plan is not a stream name this catalog builds")
        if len(set(items)) != len(items):
            raise ValueError("a stream name appears twice in one plan")
        return tuple(
            items[start : start + MAX_PARAMS_PER_FRAME]
            for start in range(0, len(items), MAX_PARAMS_PER_FRAME)
        )
