"""The request plan of a ``market`` command: what it will ask of the exchange, said BEFORE it asks.

Owner document: research/binance.md BX-RL-01 (the weight pool), MARKET_INTELLIGENCE.md section 3
    (what the hub reads and when); the Phase 3 design of 2026-10-10 (task T16: "before sending
    anything it prints the exact request and connection counts"; decisions D1, D11 and D15 for
    the weights).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY.

Pure: no clock, no network, no wiring. The numbers come from the same tables the hub and the REST
client use (the endpoint rows of ``market_endpoints``, ``kline_weight``, the watch tier of the
candle history), so the sentence cannot drift from what the program really does. It is an
ESTIMATE for the window of the run, stated as "about": a resync, a reconnect or a 429 adds calls.
What it counts, in the order of a run:

* the listing of each host at the start and again every ``data.exchange_info.refresh_s``;
* the all-symbol ``bookTicker`` of each host: once by the check itself, and once per reconciler
  pass (at the start and every ``data.verify_interval_s``, or as often as an early proof may come,
  every ``EARLY_PROOF_SPACING_NS``, when a silent real-time top asks for one: hardening H4-F1);
* ``/fapi/v1/time``: once by the check, one clock round of ``sample_count`` probes at the start (and
  again every ``time.resync_interval_s``) and one probe every ``data.verify_interval_s`` in between;
* ``tradingSchedule`` at the start and every 30 minutes;
* one depth snapshot per watched symbol, of ``book.snapshot_limit`` levels;
* the candle history of each watched symbol (the watch tier: eight frames, the decision frames
  ``intel.history.min_days`` deep, one request of 499 bars per page).

A symbol named by the user may be a COIN-M one, which cannot be known before the listing is read
(symbols are never classified by their spelling), so the number of connections is then a range.
"""

import textwrap
from dataclasses import dataclass, replace
from types import MappingProxyType
from typing import Final

from trader.adapters.binance.endpoints import SERVER_TIME
from trader.adapters.binance.market_endpoints import (
    TRADING_SCHEDULE,
    book_ticker_endpoint,
    depth_weight,
    exchange_info_endpoint,
)
from trader.admin.ctl.market_wiring import MarketConfig
from trader.admin.ctl.render import LINE_WIDTH
from trader.marketdata.history import watch_tier
from trader.marketdata.reconcile import EARLY_PROOF_SPACING_NS
from trader.marketdata.universe import ReferenceRole
from trader_domain.candles import PAGE_LIMIT, Timeframe, kline_weight
from trader_domain.clock import NS_PER_S
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.market_models import StreamHost

CROSS_CHECK_PAGES: Final = 1
"""Klines pages ``market bootstrap --run`` reads after its plan, to check one stored series."""
VERIFY_MARGIN_BARS: Final = 5
"""Engineering bound, no document id: bars the verification of ``market candles --verify`` reads
beyond the bars of its window, so that the newest closed bar and a late one are in the read."""
MS_PER_S: Final = 1_000
SCHEDULE_REFRESH_S: Final = 30 * 60
"""The trading schedule is read again every 30 minutes (``refresh.SCHEDULE_REFRESH_NS``)."""
ALWAYS_ON_CONNECTIONS: Final = 2
"""``fstream/public`` and ``fstream/market``: every hub has them (the universe rides them)."""
COIN_M_CONNECTIONS: Final = 2
"""``dstream/public`` and ``dstream/market``: they exist only while a COIN-M symbol is watched and
``stream.coinm_host`` is ``dstream`` (decision D7)."""

_VENUES: Final = (ContractVenue.USD_M, ContractVenue.COIN_M)
_ROLE_FAMILIES: Final = MappingProxyType(
    {
        ReferenceRole.BTC_PERPETUAL: ContractFamily.CRYPTO_PERPETUAL,
        ReferenceRole.ETH_PERPETUAL: ContractFamily.CRYPTO_PERPETUAL,
        ReferenceRole.GOLD_TRADIFI: ContractFamily.TRADIFI_PERPETUAL,
        ReferenceRole.BTC_CURRENT_QUARTER: ContractFamily.QUARTERLY_DELIVERY,
        ReferenceRole.COIN_M_BTC_PERPETUAL: ContractFamily.COIN_M_PERPETUAL,
        ReferenceRole.BTC_USDC_PERPETUAL: ContractFamily.CRYPTO_PERPETUAL,
    }
)
"""The family each reference role belongs to (the default watch set is one symbol per role)."""
_COIN_M_FAMILIES: Final = frozenset(
    {ContractFamily.COIN_M_PERPETUAL, ContractFamily.COIN_M_DELIVERY}
)


@dataclass(frozen=True, slots=True, kw_only=True)
class RequestPlan:
    """What one command run will ask of the exchange: calls, weight and connections.

    ``connections_least`` and ``connections_most`` are equal unless the number depends on the
    listing (a symbol the user named may or may not be a COIN-M contract). ``seconds`` is the
    length of the window the connections stay open (0: none are opened).
    """

    requests: int
    weight: int
    connections_least: int
    connections_most: int
    seconds: int

    def __post_init__(self) -> None:
        """Refuse numbers no plan could have."""
        if min(self.requests, self.weight, self.connections_least, self.seconds) < 0:
            raise ValueError("a plan has no negative number")
        if self.connections_most < self.connections_least:
            raise ValueError("connections_most is below connections_least")
        if self.connections_most and self.seconds < 1:
            raise ValueError("a plan with connections has a window")

    @property
    def connections_text(self) -> str:
        """``4``, ``2 to 4`` or ``0``: the number of WebSocket connections."""
        if self.connections_least == self.connections_most:
            return str(self.connections_most)
        return f"{self.connections_least} to {self.connections_most}"

    def sentence(self) -> str:
        """The line a command prints before it sends anything."""
        if not self.connections_most:
            return (
                f"This command makes {self.requests} REST requests (weight {self.weight}) and "
                "opens no WebSocket connection. No key. No order."
            )
        noun = (
            "connection" if self.connections_least == self.connections_most == 1 else "connections"
        )
        return (
            f"This command makes about {self.requests} REST requests (weight {self.weight}) and "
            f"opens {self.connections_text} read-only public WebSocket {noun} for "
            f"{self.seconds} seconds. No key. No order."
        )

    def lines(self) -> list[str]:
        """The sentence wrapped to the width of a report line (what a command prints)."""
        return textwrap.wrap(self.sentence(), width=LINE_WIDTH, break_on_hyphens=False)


def universe_plan() -> RequestPlan:
    """``market universe``: one listing and one ``bookTicker`` per host, and the exchange time.

    The time read tells an expired delivery contract from an unknown symbol in the book (without it
    the listing cross-check cannot be decided); it is the one request beyond the plan's weight 12.
    """
    weight = SERVER_TIME.weight(symbol_given=False)
    requests = 1
    for venue in _VENUES:
        weight += exchange_info_endpoint(venue).weight(symbol_given=False)
        weight += book_ticker_endpoint(venue).weight(symbol_given=False)
        requests += 2
    return RequestPlan(
        requests=requests, weight=weight, connections_least=0, connections_most=0, seconds=0
    )


def reference_roles(families: frozenset[ContractFamily]) -> tuple[ReferenceRole, ...]:
    """The reference roles the default watch set holds (``families`` empty: all of them)."""
    return tuple(
        role for role, family in _ROLE_FAMILIES.items() if not families or family in families
    )


def _passes(seconds: int, interval_s: int) -> int:
    """How many times something that runs at the start and every ``interval_s`` runs in a window."""
    return 1 + (seconds - 1) // interval_s


def _connections(
    config: MarketConfig, *, symbols: tuple[str, ...], families: frozenset[ContractFamily]
) -> tuple[int, int]:
    """The least and the most WebSocket connections the hub will open."""
    if config.settings.coinm_host is not StreamHost.DSTREAM:
        return ALWAYS_ON_CONNECTIONS, ALWAYS_ON_CONNECTIONS
    if symbols:
        return ALWAYS_ON_CONNECTIONS, ALWAYS_ON_CONNECTIONS + COIN_M_CONNECTIONS
    coin_m = any(_ROLE_FAMILIES[role] in _COIN_M_FAMILIES for role in reference_roles(families))
    both = ALWAYS_ON_CONNECTIONS + (COIN_M_CONNECTIONS if coin_m else 0)
    return both, both


def check_plan(
    config: MarketConfig,
    *,
    seconds: int,
    symbols: tuple[str, ...] = (),
    families: frozenset[ContractFamily] = frozenset(),
    own_reads: bool = True,
) -> RequestPlan:
    """``market check``: the calls of a hub that runs ``seconds`` seconds, plus the check's own.

    ``symbols`` are the symbols the user named (empty: the reference set, at most one per role,
    narrowed by ``families``). The count is an upper estimate: a role the listing cannot fill
    (BTCUSDC "if listed") is still counted. ``own_reads`` is True for a command that reads the
    exchange time and both books once for itself (the check and ``market watch``) and False for
    one that only runs the hub (``market book``).
    """
    if seconds < 1:
        raise ValueError("a window is at least one second")
    watched = len(symbols) if symbols else len(reference_roles(families))
    settings, policy, clock_policy = config.settings, config.policy, config.clock_policy
    listing = sum(exchange_info_endpoint(venue).weight(symbol_given=False) for venue in _VENUES)
    book = sum(book_ticker_endpoint(venue).weight(symbol_given=False) for venue in _VENUES)
    time_weight = SERVER_TIME.weight(symbol_given=False)
    schedule_weight = TRADING_SCHEDULE.weight(symbol_given=False)
    refreshes = _passes(seconds, settings.exchange_info_refresh_s)
    early_spacing_s = EARLY_PROOF_SPACING_NS // NS_PER_S  # silent real-time tops ask (H4-F1)
    reconciles = _passes(seconds, min(policy.verify_interval_s, early_spacing_s))
    rounds = _passes(seconds, clock_policy.resync_interval_s)
    probes = max(0, (seconds - 1) // policy.verify_interval_s - (rounds - 1))
    schedules = _passes(seconds, SCHEDULE_REFRESH_S)
    pages = sum(frame.pages for frame in watch_tier(("X",), config.history.min_days).frames)
    # the check itself reads the exchange time once and the books of both hosts once
    own = int(own_reads)
    requests = (
        len(_VENUES) * refreshes
        + len(_VENUES) * (own + reconciles)
        + (own + rounds * clock_policy.sample_count + probes)
        + schedules
        + watched * (1 + pages)
    )
    weight = (
        listing * refreshes
        + book * (own + reconciles)
        + time_weight * (own + rounds * clock_policy.sample_count + probes)
        + schedule_weight * schedules
        + watched * (depth_weight(settings.book_snapshot_limit) + pages * kline_weight(PAGE_LIMIT))
    )
    least, most = _connections(config, symbols=symbols, families=families)
    return RequestPlan(
        requests=requests,
        weight=weight,
        connections_least=least,
        connections_most=most,
        seconds=seconds,
    )


def book_plan(config: MarketConfig, *, seconds: int, symbol: str) -> RequestPlan:
    """``market book SYMBOL``: a hub that watches the one symbol for ``seconds`` seconds.

    The command reads nothing for itself. Whether the symbol is a COIN-M contract is known only
    after the listing is read, so the number of connections may be a range (``--host fstream``
    leaves no range: the COIN-M streams ride the two ``fstream`` connections).
    """
    return check_plan(config, seconds=seconds, symbols=(symbol,), own_reads=False)


def verify_limit(seconds: int, timeframe: Timeframe) -> int:
    """Bars the verification reads: those a window of ``seconds`` can close, plus a margin."""
    return min(PAGE_LIMIT, seconds * MS_PER_S // timeframe.milliseconds + VERIFY_MARGIN_BARS)


def candles_plan(
    config: MarketConfig,
    *,
    symbol: str,
    limit: int,
    timeframe: Timeframe,
    verify_seconds: int | None,
) -> RequestPlan:
    """``market candles SYMBOL``: the two listings and one klines read, or with ``--verify`` more.

    Without ``--verify`` only REST is read (no connection). With it the hub runs for
    ``verify_seconds`` seconds watching the symbol (its own traffic, the history bootstrap
    included) and the command reads two klines pages of its own: the one it prints and the one
    it compares with what the stream built.
    """
    if verify_seconds is None:
        weight = sum(exchange_info_endpoint(venue).weight(symbol_given=False) for venue in _VENUES)
        return RequestPlan(
            requests=len(_VENUES) + 1,
            weight=weight + kline_weight(limit),
            connections_least=0,
            connections_most=0,
            seconds=0,
        )
    hub = check_plan(config, seconds=verify_seconds, symbols=(symbol,), own_reads=False)
    compare = kline_weight(verify_limit(verify_seconds, timeframe))
    return replace(
        hub, requests=hub.requests + 2, weight=hub.weight + kline_weight(limit) + compare
    )


def bootstrap_first_plan(*, run: bool) -> RequestPlan:
    """What ``market bootstrap`` asks before it can print its plan: the two listings (and the
    exchange time when it will run the plan, for the end of the newest page).
    """
    weight = sum(exchange_info_endpoint(venue).weight(symbol_given=False) for venue in _VENUES)
    requests = len(_VENUES)
    if run:
        weight += SERVER_TIME.weight(symbol_given=False)
        requests += 1
    return RequestPlan(
        requests=requests, weight=weight, connections_least=0, connections_most=0, seconds=0
    )


def cross_check_weight() -> int:
    """Weight of the one klines page ``market bootstrap --run`` reads after its plan to lay one
    stored series against REST (a page of ``PAGE_LIMIT`` bars, like every page of the plan)."""
    return kline_weight(PAGE_LIMIT)


def bootstrap_first_lines(*, run: bool) -> list[str]:
    """The first lines of ``market bootstrap``, printed before anything is sent.

    Without ``--run`` the two listings are all the command reads, so the plain sentence of
    ``bootstrap_first_plan`` is exact. With ``--run`` the pages are known only once the listings
    are read, so the sentence says what is known (the three first requests) and points at the plan
    printed below, which states the total of the run (hardening finding H7-F2: the old line said
    "3 REST requests" before a run of thousands).
    """
    first = bootstrap_first_plan(run=run)
    if not run:
        return first.lines()
    sentence = (
        f"This command first makes {first.requests} REST requests (weight {first.weight}) for "
        "the two listings and the exchange time, then reads the pages of the plan printed below "
        f"at intel.history.weight_per_min, plus {CROSS_CHECK_PAGES} page (weight "
        f"{cross_check_weight()}) to check a series. No WebSocket. No key. No order."
    )
    return textwrap.wrap(sentence, width=LINE_WIDTH, break_on_hyphens=False)
