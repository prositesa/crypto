"""Subscription plans: which streams go on which connection, and the control messages that get them
there (pure).

"Which exact stream names does the hub subscribe to, on which host and route, which of them proves a
connection alive, and what is sent to change a connection from what it carries to what it should
carry?" ``SubscriptionManager`` builds one ``ConnectionPlan`` per (host, route) from the universe,
the watch set and the settings; ``ControlLedger`` keeps, for ONE connection, what was asked for, the
control messages with their unique ids, and the replies that came back, and turns a difference
between wish and fact into control messages of at most 50 names each, the canary first, followed by
``LIST_SUBSCRIPTIONS``.

Owner document: research/binance.md BX-ENV-02 (routed streams), BX-RL-06 (10 incoming messages per
    second, 1024 streams per connection); MARKET_INTELLIGENCE.md section 3.1 (the sources) and
    section 11 (MD-02: an acknowledgement proves nothing); the Phase 3 design of 2026-10-10 (plan
    sections 1.2 and 1.3, decisions D7, D8, D17 and task T11; chunk A handoffs W1 and W5).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY.

Rules the code encodes:

* Every stream name is built by the catalog (``StreamCatalog``), never typed here, and from
  ``ContractRecord.symbol`` and never from the pair (a pair-level mark price stream is acknowledged
  and silent, wire finding W5). A plan is checked by ``StreamCatalog.plan_frames``, which refuses a
  name that no template builds, a duplicate, and more than 900 streams: a plan that cannot be sent
  is reported as an issue and never partly subscribed.
* ``fstream`` always carries the universe-wide streams (``!bookTicker`` on the public route, the
  mark price array and ``tradingSession`` on the market route), so both ``fstream`` plans exist even
  when nothing is watched. A watched symbol adds its ``bookTicker`` and diff depth (public route)
  and its 1 m kline (market route) on the host of its venue: USD-M on ``fstream``, COIN-M on
  ``stream.coinm_host``. A ``dstream`` plan exists only when a COIN-M symbol is watched there, and
  needs the reference COIN-M perpetual for its canary; without one it is not built.
* The canary of a plan is its first stream; it flows at least once per second (the catalog's
  ``canary_for``), so its silence means a dead connection. An acknowledgement and a
  ``LIST_SUBSCRIPTIONS`` echo are never proof of delivery (the exchange acknowledges ANY string).
* Control messages: unique integer ids from 1 per connection, 1 to 50 names, never empty, spaced by
  ``CONTROL_SPACING_NS`` (4 per second at most). Replies come back in the order of the requests; a
  reply that no pending request explains, an error reply, and a ``LIST_SUBSCRIPTIONS`` echo that
  differs from what was asked for are failures of the connection (decision D17).
"""

from collections import deque
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from trader.marketdata.link import LinkFailure, LinkFailureKind
from trader.marketdata.settings import MarketSettings
from trader.marketdata.universe import ReferenceRole, ReferenceSymbols
from trader_domain.clock import NS_PER_S
from trader_domain.market_models import (
    MAX_SAMPLES,
    StreamHost,
    StreamKind,
    safe_sample,
    stream_host_for,
)
from trader_domain.market_ports import (
    ControlReply,
    ControlReplyKind,
    ListingSource,
    StreamCatalog,
)
from trader_domain.stream_seam import (
    CONTROL_FRAMES_PER_SECOND,
    ControlMethod,
    StreamControl,
    StreamRoute,
)

WATCH_KLINE_INTERVAL: Final = "1m"
"""Phase 3 plan section 1.2: a watched symbol gets the 1 m kline stream (the other frames are
aggregated from it or read from REST)."""

CONTROL_SPACING_NS: Final = NS_PER_S // CONTROL_FRAMES_PER_SECOND
"""Phase 3 task T11: control messages go out at least 0.25 s apart (4 per second at most)."""

MAX_SYMBOL_SAMPLE: Final = 24
"""Engineering bound, no document id: characters of a symbol quoted in an issue (the longest symbol
of the exchange has 17, LIVE 2026-10-10)."""

COIN_M_REFERENCE_ROLE: Final = ReferenceRole.COIN_M_BTC_PERPETUAL
"""The role whose symbol is the reference of the ``dstream`` canaries (never a literal symbol)."""


# ---------------------------------------------------------------------------------------------
# Plans
# ---------------------------------------------------------------------------------------------


class PlanRole(StrEnum):
    """What a connection is for."""

    UNIVERSE = "UNIVERSE"
    """An ``fstream`` connection: carries the universe-wide streams, always exists."""
    WATCH = "WATCH"
    """A connection that exists only because symbols are watched on it (``dstream``)."""


@dataclass(frozen=True, slots=True, order=True)
class ConnectionKey:
    """A connection is named by its host and route: ``fstream/public``, ``dstream/market``."""

    host: StreamHost
    route: StreamRoute

    @property
    def name(self) -> str:
        """The short printable name used in health, the store and the logs."""
        return f"{self.host.value}/{self.route.value.lower()}"


@dataclass(frozen=True, slots=True)
class ConnectionPlan:
    """The streams one connection should carry, canary first, without duplicates.

    ``role`` says why the connection exists. The plan is validated on construction: a stream list
    that is empty, does not start with the canary, or repeats a name is refused.
    """

    key: ConnectionKey
    role: PlanRole
    canary: str
    streams: tuple[str, ...]

    def __post_init__(self) -> None:
        """Refuse a list that is empty, does not start with the canary or repeats a name."""
        if not self.streams or self.streams[0] != self.canary:
            raise ValueError("a plan starts with its canary stream")
        if len(set(self.streams)) != len(self.streams):
            raise ValueError("a stream appears twice in a plan")


class PlanIssueKind(StrEnum):
    """Why a plan, or a part of it, was not built."""

    NO_REFERENCE_SYMBOL = "NO_REFERENCE_SYMBOL"
    """A ``dstream`` canary needs the reference COIN-M perpetual and the listing has none."""
    PLAN_REFUSED = "PLAN_REFUSED"
    """The catalog refused the plan (more than 900 streams, a name no template builds)."""
    UNLISTED_SYMBOL = "UNLISTED_SYMBOL"
    """A watched symbol is not listed, or not TRADING: it gets no stream."""
    BAD_SYMBOL = "BAD_SYMBOL"
    """A watched symbol cannot be put into a stream name."""


@dataclass(frozen=True, slots=True)
class PlanIssue:
    """A part of the wish that was left out, with a short printable reason."""

    kind: PlanIssueKind
    key: ConnectionKey | None
    detail: str


@dataclass(frozen=True, slots=True)
class PlanSet:
    """The plans of all connections, the issues, and the streams that the exchange throttles.

    ``throttled_streams`` are the streams whose rows are rate limited by the exchange
    (``!bookTicker``: one row per symbol every 5 s at most, decision D10); the ingest path labels
    their book tops THROTTLED.
    """

    plans: Mapping[ConnectionKey, ConnectionPlan]
    issues: tuple[PlanIssue, ...]
    throttled_streams: frozenset[str]


class SubscriptionManager:
    """Builds the plans of all connections from the universe, the watch set and the settings.

    Pure and stateless: the same inputs give the same plans. Every name is built by the catalog.
    """

    def __init__(self, catalog: StreamCatalog, settings: MarketSettings) -> None:
        """Create a manager over a stream catalog and the hub settings."""
        self._catalog = catalog
        self._settings = settings

    def build(
        self,
        listings: ListingSource,
        watched: Sequence[str],
        reference: ReferenceSymbols,
        *,
        display_enabled: bool = False,
        detail_symbols: Sequence[str] = (),
        hot_symbols: Sequence[str] = (),
        warm_symbols: Sequence[str] = (),
    ) -> PlanSet:
        """The plans for the watched symbols (in the order given) and the issues found.

        ``reference`` supplies the COIN-M reference perpetual for the ``dstream`` canaries.
        """
        catalog, settings = self._catalog, self._settings
        wanted: dict[ConnectionKey, list[str]] = {}
        issues: list[PlanIssue] = []
        universe: tuple[tuple[StreamKind, str], ...] = (
            (StreamKind.ALL_BOOK_TICKERS, catalog.build_all_book_tickers()),
            (StreamKind.ALL_MARK_PRICES, catalog.build_all_mark_prices(settings.markprice_speed_s)),
            (StreamKind.TRADING_SESSION, catalog.build_trading_session()),
        )
        if display_enabled:
            universe += ((StreamKind.ALL_TICKERS, catalog.build_all_tickers()),)
        for kind, name in universe:
            key = ConnectionKey(StreamHost.FSTREAM, catalog.route_for(StreamHost.FSTREAM, kind))
            wanted.setdefault(key, []).append(name)
        for symbol in dict.fromkeys(watched):
            self._add_symbol(listings, symbol, wanted, issues, detail_symbols)
        hot = frozenset(hot_symbols)
        for symbol in dict.fromkeys(hot_symbols):
            self._add_tier_symbol(listings, symbol, wanted, issues, hot=True)
        for symbol in dict.fromkeys(warm_symbols):
            if symbol not in hot:
                self._add_tier_symbol(listings, symbol, wanted, issues, hot=False)
        plans: dict[ConnectionKey, ConnectionPlan] = {}
        for key in sorted(wanted):
            plan = self._plan_for(key, wanted[key], reference, issues)
            if plan is not None:
                plans[key] = plan
        return PlanSet(
            plans=MappingProxyType(plans),
            issues=tuple(issues),
            throttled_streams=frozenset({catalog.build_all_book_tickers()}),
        )

    def _add_symbol(
        self,
        listings: ListingSource,
        symbol: str,
        wanted: dict[ConnectionKey, list[str]],
        issues: list[PlanIssue],
        detail_symbols: Sequence[str],
    ) -> None:
        """Add the per-symbol streams of one watched symbol to the wish (or record why not)."""
        catalog = self._catalog
        record = listings.record(symbol)
        if record is None or not record.is_trading:
            detail = f"{safe_sample(symbol, MAX_SYMBOL_SAMPLE)} is not listed or not TRADING"
            issues.append(PlanIssue(PlanIssueKind.UNLISTED_SYMBOL, None, detail))
            return
        host = stream_host_for(record.venue, self._settings.coinm_host)
        try:
            names: tuple[tuple[StreamKind, str], ...] = (
                (StreamKind.BOOK_TICKER, catalog.build_book_ticker(record.symbol)),
                (
                    StreamKind.DEPTH,
                    catalog.build_depth(record.symbol, self._settings.depth_speed_ms),
                ),
                (StreamKind.KLINE, catalog.build_kline(record.symbol, WATCH_KLINE_INTERVAL)),
            )
            if symbol in detail_symbols:
                names += (
                    (StreamKind.AGGREGATE_TRADE, catalog.build_aggregate_trade(record.symbol)),
                )
        except ValueError:
            detail = f"no stream name for {safe_sample(symbol, MAX_SYMBOL_SAMPLE)}"
            issues.append(PlanIssue(PlanIssueKind.BAD_SYMBOL, None, detail))
            return
        for kind, name in names:
            wanted.setdefault(ConnectionKey(host, catalog.route_for(host, kind)), []).append(name)

    def _add_tier_symbol(
        self,
        listings: ListingSource,
        symbol: str,
        wanted: dict[ConnectionKey, list[str]],
        issues: list[PlanIssue],
        *,
        hot: bool,
    ) -> None:
        """Append genuine partial-snapshot streams; never turn them into diff LocalBooks."""
        record = listings.record(symbol)
        if record is None or not record.is_trading:
            issues.append(
                PlanIssue(
                    PlanIssueKind.UNLISTED_SYMBOL,
                    None,
                    f"{safe_sample(symbol, MAX_SYMBOL_SAMPLE)} is not listed or not TRADING",
                )
            )
            return
        catalog = self._catalog
        host = stream_host_for(record.venue, self._settings.coinm_host)
        try:
            names: tuple[tuple[StreamKind, str], ...] = (
                (
                    StreamKind.PARTIAL_DEPTH,
                    catalog.build_partial_depth(record.symbol, 100 if hot else 500),
                ),
            )
            if hot:
                names += (
                    (StreamKind.BOOK_TICKER, catalog.build_book_ticker(record.symbol)),
                    (StreamKind.AGGREGATE_TRADE, catalog.build_aggregate_trade(record.symbol)),
                    (StreamKind.KLINE, catalog.build_kline(record.symbol, WATCH_KLINE_INTERVAL)),
                )
            routed = tuple(
                (ConnectionKey(host, catalog.route_for(host, kind)), name) for kind, name in names
            )
        except ValueError:
            issues.append(
                PlanIssue(
                    PlanIssueKind.BAD_SYMBOL,
                    None,
                    f"no tier stream name for {safe_sample(symbol, MAX_SYMBOL_SAMPLE)}",
                )
            )
            return
        for key, name in routed:
            wanted.setdefault(key, []).append(name)

    def _plan_for(
        self,
        key: ConnectionKey,
        names: Sequence[str],
        reference: ReferenceSymbols,
        issues: list[PlanIssue],
    ) -> ConnectionPlan | None:
        """The plan of one connection, or None (with an issue) when it cannot be built."""
        try:
            canary = self._catalog.canary_for(
                key.host,
                key.route,
                reference.get(COIN_M_REFERENCE_ROLE),
                depth_speed_ms=self._settings.depth_speed_ms,
                mark_speed_s=self._settings.markprice_speed_s,
            )
        except ValueError:
            issues.append(
                PlanIssue(PlanIssueKind.NO_REFERENCE_SYMBOL, key, "no reference COIN-M perpetual")
            )
            return None
        streams = tuple(dict.fromkeys((canary, *names)))
        try:
            self._catalog.plan_frames(streams)
        except ValueError as error:
            issues.append(PlanIssue(PlanIssueKind.PLAN_REFUSED, key, str(error)))
            return None
        role = PlanRole.UNIVERSE if key.host is StreamHost.FSTREAM else PlanRole.WATCH
        return ConnectionPlan(key=key, role=role, canary=canary, streams=streams)


# ---------------------------------------------------------------------------------------------
# What one connection was asked for, and what it answered
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class SubscriptionDiff:
    """The streams to add and to remove to turn what a connection carries into what it should."""

    add: tuple[str, ...]
    remove: tuple[str, ...]

    @property
    def empty(self) -> bool:
        """True when nothing has to be sent."""
        return not self.add and not self.remove


class ReplyVerdict(StrEnum):
    """What a control reply meant for the connection."""

    ACKNOWLEDGED = "ACKNOWLEDGED"
    """A SUBSCRIBE or UNSUBSCRIBE was acknowledged (which proves nothing about delivery)."""
    LISTED = "LISTED"
    """LIST_SUBSCRIPTIONS echoed exactly the streams that were asked for."""
    FAILED = "FAILED"
    """The connection can no longer be trusted: see ``ReplyResult.failure``."""


@dataclass(frozen=True, slots=True)
class ReplyResult:
    """The outcome of ``ControlLedger.on_reply``; ``failure`` is set exactly when FAILED."""

    verdict: ReplyVerdict
    failure: LinkFailure | None = None


@dataclass(slots=True)
class _Pending:
    """One control message that has not been answered yet."""

    request_id: int
    method: ControlMethod
    expected: frozenset[str] = field(default_factory=frozenset)
    sent_mono_ns: int | None = None


class ControlLedger:
    """What ONE connection was asked for, in which messages, and what it has answered.

    ``sent`` is the set of streams the connection was asked to carry (after the messages planned so
    far), ``pending`` the messages that have no reply yet, in order. ``plan_batch`` turns the
    difference between a wish and ``sent`` into messages (adds first, the canary first of them, then
    removals, then LIST_SUBSCRIPTIONS) and updates ``sent`` at once, so the next difference is
    taken against the state the connection WILL be in. Ids are unique per connection and start at 1.
    Not thread safe: one owner.
    """

    def __init__(self, catalog: StreamCatalog) -> None:
        """Create the ledger of a new connection: nothing asked for, nothing pending."""
        self._catalog = catalog
        self._next_id = 1
        self._sent: dict[str, None] = {}
        self._pending: deque[_Pending] = deque()

    @property
    def sent(self) -> frozenset[str]:
        """The streams the connection was asked to carry."""
        return frozenset(self._sent)

    @property
    def pending(self) -> int:
        """How many control messages have no reply yet."""
        return len(self._pending)

    @property
    def next_request_id(self) -> int:
        """The id the next message will carry."""
        return self._next_id

    def oldest_pending_since(self) -> int | None:
        """When the oldest message that was SENT and has no reply was sent, or None."""
        stamps = [item.sent_mono_ns for item in self._pending if item.sent_mono_ns is not None]
        return min(stamps) if stamps else None

    def diff(self, desired: Sequence[str]) -> SubscriptionDiff:
        """What to add and remove so that the connection carries ``desired`` (order kept)."""
        wish = dict.fromkeys(desired)
        return SubscriptionDiff(
            add=tuple(name for name in wish if name not in self._sent),
            remove=tuple(name for name in self._sent if name not in wish),
        )

    def settled(self, desired: Sequence[str]) -> bool:
        """True when nothing is pending and the connection carries exactly ``desired``."""
        return not self._pending and self.diff(desired).empty

    def _issue(
        self, method: ControlMethod, params: tuple[str, ...], expected: frozenset[str]
    ) -> StreamControl:
        control = StreamControl(method, params, self._next_id)
        self._pending.append(_Pending(self._next_id, method, expected))
        self._next_id += 1
        return control

    def plan_batch(self, desired: Sequence[str]) -> tuple[StreamControl, ...]:
        """The messages that turn the connection into ``desired``; empty when nothing differs.

        The batch is: SUBSCRIBE in chunks of at most 50 (the order of ``desired``, so the canary
        comes first on a new connection), UNSUBSCRIBE in chunks, then one LIST_SUBSCRIPTIONS whose
        reply must echo exactly the streams of ``desired``. ``sent`` already holds the result.

        Raises:
            ValueError: a name is not one that the catalog builds, or the result would exceed the
                streams per connection (the catalog refuses both).
        """
        difference = self.diff(desired)
        if difference.empty:
            return ()
        wish = frozenset(desired)
        self._catalog.plan_frames(tuple(dict.fromkeys(desired)))  # the whole wish must be sendable
        controls = [
            self._issue(ControlMethod.SUBSCRIBE, chunk, frozenset())
            for chunk in self._catalog.plan_frames(difference.add)
        ]
        controls.extend(
            self._issue(ControlMethod.UNSUBSCRIBE, chunk, frozenset())
            for chunk in self._catalog.plan_frames(difference.remove)
        )
        controls.append(self._issue(ControlMethod.LIST_SUBSCRIPTIONS, (), wish))
        for name in difference.add:
            self._sent[name] = None
        for name in difference.remove:
            del self._sent[name]
        return tuple(controls)

    def mark_sent(self, control: StreamControl, now_mono_ns: int) -> None:
        """Remember when ``control`` went out (the clock of the reply deadline starts here)."""
        for item in self._pending:
            if item.request_id == control.request_id:
                item.sent_mono_ns = now_mono_ns
                return

    def on_reply(self, reply: ControlReply) -> ReplyResult:
        """Match a control reply with the oldest pending message.

        An error reply, a reply without a pending message, an id that is not the oldest pending
        one, a reply of the wrong shape, and a LIST_SUBSCRIPTIONS echo that differs from what was
        asked for are all FAILED: the connection is not trusted after any of them (decision D17).
        """
        if reply.kind is ControlReplyKind.ERROR:
            return _failed(
                LinkFailureKind.ERROR_REPLY, f"code {reply.error_code}: {reply.error_message}"
            )
        if not self._pending:
            return _failed(LinkFailureKind.CONTROL_MISMATCH, "a reply without a request")
        head = self._pending[0]
        if reply.request_id != head.request_id:
            return _failed(LinkFailureKind.CONTROL_MISMATCH, "a reply out of sequence")
        self._pending.popleft()
        listing = head.method is ControlMethod.LIST_SUBSCRIPTIONS
        if listing != (reply.kind is ControlReplyKind.LISTING):
            return _failed(LinkFailureKind.CONTROL_MISMATCH, "a reply of the wrong shape")
        return (
            self._check_listing(head, reply) if listing else ReplyResult(ReplyVerdict.ACKNOWLEDGED)
        )

    @staticmethod
    def _check_listing(head: _Pending, reply: ControlReply) -> ReplyResult:
        """LISTED when the echo is exactly what was asked for, else FAILED (LIST_MISMATCH)."""
        echoed = frozenset(reply.streams)
        if echoed == head.expected:
            return ReplyResult(ReplyVerdict.LISTED)
        missing = sorted(head.expected - echoed)[:MAX_SAMPLES]
        return _failed(
            LinkFailureKind.LIST_MISMATCH,
            f"listed {len(echoed)} of {len(head.expected)}; missing {missing}; "
            f"extra {len(echoed - head.expected)}",
        )


def _failed(kind: LinkFailureKind, detail: str) -> ReplyResult:
    return ReplyResult(ReplyVerdict.FAILED, LinkFailure(kind, detail))
