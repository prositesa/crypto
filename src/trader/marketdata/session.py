"""The market data hub: the session that runs it and the public API that consumers use.

"What is the thing that Phase 4 and the commands talk to, who starts it, who stops it, and what does
it do all day?" ``MarketHub`` is that thing: ONE long-lived component that reads PUBLIC market data
for the four Binance futures families (USDT/USDC perpetuals, quarterly delivery, TradFi perpetuals,
COIN-M), keeps the state of every symbol and the local order books of a watch set, and judges the
quality of the data. It is assembled from its parts behind ports (``HubParts``) and numbers
(``HubConfig``), it has an idempotent ``start`` and ``stop`` (it is an async context manager), and
it is owned by a future application supervisor: GO LIVE and STOP LIVE never start or stop it (the
user's amendment of 2026-10-10), because it only READS public data and runs in every mode but
BACKTEST. The ctl ``market`` commands are diagnostic clients that compose the same hub.

Owner document: MARKET_INTELLIGENCE.md section 3 (the data flow, the hub and its view) and
    section 11 (MI-Q01 to MI-Q09: what is judged and what it means); master-prompt.md M§55 and
    M§66; the Phase 3 design of 2026-10-10 (plan section 1.3, tasks T10 to T13, rule G13 and the
    user's amendment of the same day, A1 to A3).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY. There is no order, no private stream and no write in
    this package; the REST reads are the public GETs of the ``MarketRest`` port.

What runs. ``MarketSession`` owns one ``asyncio.TaskGroup`` (inside a runner task, so that the
group is entered and left by the same task whoever calls ``start`` and ``stop``) with these jobs:
the universe refresher (``exchangeInfo`` of both hosts at start and every
``data.exchange_info.refresh_s``; it also starts the connections after the first listing, so that no
stream row is ever a ghost), the snapshot scheduler of the order books, the reconciler (REST proofs
every ``data.verify_interval_s``), the clock offset keeper, the trading schedule keeper, the mark
price fallback, the verdict publisher (ONE pass per second, never faster), the loop lag monitor
a maintenance tick and, when the configuration names the candle history (``HubConfig.history``),
the candle keeper (task T14: the closed bars of the watch set, their history, their holes and
their comparison with REST). The connection supervisor (its own tasks) is stopped FIRST on the way
out, then the jobs are cancelled and awaited, within a bounded time; cancellation always runs that
path. A job that crashes is counted, flagged and restarted after 5 s; its verdicts age out
meanwhile (a verdict older than 5 s is not served: silence is not health).

The public API of ``MarketHub``: ``view`` (the ``MarketView`` of Phase 4), ``watch`` and
``unwatch`` (bounded by ``book.max_symbols``, they re-plan the subscriptions),
``subscribe_events``, ``depth_snapshot`` (a budgeted REST read for a symbol without a local book,
with its age), ``candles`` (the closed bars of the watch set, when kept), ``invalidate_all`` (the
port for Power), ``health``, ``diagnostics`` and ``wait_until_ready``. Names avoid the scanner traps
of the design (rule G3). Not thread safe: one owner, the asyncio loop.
"""

import asyncio
import math
from collections.abc import Awaitable, Callable, Collection, Coroutine, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from decimal import Decimal
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, Final, Self

from trader.marketdata.book_sync import (
    BookHealth,
    BookSynchroniser,
    SnapshotRequest,
    SyncCounters,
    book_targets,
)
from trader.marketdata.candle_keeper import CandleKeeper, KeeperCounters
from trader.marketdata.candle_store import (
    CandleCounters,
    CandleSettings,
    CandleStore,
    ExchangeNow,
)
from trader.marketdata.clock_sync import ClockSync, ClockSyncCounters
from trader.marketdata.events import (
    EventBroker,
    EventSubscription,
    MarketEvent,
    MarketEventKind,
    SnapshotWatcher,
)
from trader.marketdata.feeds import FeedPolicy
from trader.marketdata.health import (
    HubHealth,
    RestPoolHealth,
    SampleTally,
    resync_table,
)
from trader.marketdata.history import HistorySettings
from trader.marketdata.link import HealthFlag, Jitter, LinkFailure
from trader.marketdata.loopmon import LagMonitor, LoopLagMonitor
from trader.marketdata.native_events import NativeEventPublisher
from trader.marketdata.publisher import (
    PUBLISH_PERIOD_NS,
    UNIVERSE_MARK_LINK,
    CandleFactsSource,
    PassResult,
    PublisherParts,
    ResumeTracker,
    VerdictPublisher,
)
from trader.marketdata.reconcile import ReconcileCounters, Reconciler, ReconcileSettings
from trader.marketdata.refresh import (
    FallbackCounters,
    MarkFallback,
    ScheduleCounters,
    ScheduleKeeper,
    UniverseCounters,
    UniverseRefresher,
)
from trader.marketdata.restmeter import MeteredRest
from trader.marketdata.settings import DEPTH_SNAPSHOT_LIMITS, MarketSettings
from trader.marketdata.snapshots import BookGenerationHook, SchedulerCounters, SnapshotScheduler
from trader.marketdata.state import KlineHandler, ListingApplied, MarketStateStore, MarketViewImpl
from trader.marketdata.subscriptions import ConnectionKey, PlanIssue, SubscriptionManager
from trader.marketdata.supervisor import (
    ConnectionSupervisor,
    LinkListener,
    LinkStatus,
    SupervisorConfig,
    SupervisorParts,
)
from trader.marketdata.trade_display import (
    TradeDetailBorrow,
    TradeDisplayProjection,
    TradeDisplaySelections,
    TradeDisplayStore,
)
from trader.marketdata.trade_display_owner import TradeDisplayOwner, TradeDisplayParts
from trader.marketdata.universe import (
    ReferenceSymbols,
    UniverseTracker,
    UniverseUpdate,
    WatchResult,
)
from trader.marketdata.warm import WarmBooks
from trader.marketdata.watch import (
    HotMember,
    WatchControl,
    WatchLease,
    WatchPriority,
    WatchRefusalReason,
    WatchRefused,
)
from trader_domain.clock import NS_PER_MS, NS_PER_S, Clock, OffsetEstimate
from trader_domain.clock_service import ClockOffsetSnapshotReader, OwnedClockService
from trader_domain.contract_family import ContractRecord, ContractVenue
from trader_domain.market_models import (
    HubQuoteStatistics24hRead,
    Listing,
    QuoteStatistics24hObservation,
    StreamHost,
    StreamKind,
    stream_host_for,
)
from trader_domain.market_ports import (
    DEPTH_SNAPSHOT_WEIGHTS,
    MarketRestError,
    MarketRestFault,
    QuoteStatistics24hRest,
    RateLimitSink,
    StreamCatalog,
    StreamDecoder,
    Waiter,
    urgent_weight_reserve,
)
from trader_domain.market_quality import (
    Admission,
    BookFacts,
    ConnectionFacts,
    LinkPhase,
    QualityPolicy,
)
from trader_domain.market_source import (
    MarketControlKind,
    MarketSourceWriter,
    _SourceFamily,
    _SourceOperations,
)
from trader_domain.order_book import BookState, DepthSnapshot
from trader_domain.risk_inputs import DepthSample
from trader_domain.stream_seam import StreamTransport
from trader_domain.trade_display import (
    TradeDisplayChange,
    TradeDisplayRest,
    TradeSymbolDetail,
    TradeUniversePage,
)

RESTART_DELAY_NS: Final = 5 * NS_PER_S
"""Engineering bound, no document id: a job of the session that crashed is restarted after this."""

STOP_WAIT_S: Final = 40
"""Engineering bound, no document id: the real-time bound of ``stop``. The supervisor needs at most
three rounds of ten seconds; the jobs end the moment they are cancelled."""

if TYPE_CHECKING:
    from trader.marketdata.events import NativeData
    from trader.marketdata.paper_capture import BookOrigin, RawPaperCapture
    from trader_domain.order_book import BookView
    from trader_domain.venues import InstrumentKey


MAINTENANCE_TICK_NS: Final = NS_PER_S
"""Engineering bound, no document id: the period of the maintenance job."""

RESUBSCRIBE_PAUSE_NS: Final = 5 * NS_PER_S
"""Engineering bound, no document id: how long the streams of a symbol stay unsubscribed when the
reconciler asks for a resubscription (the UNSUBSCRIBE is sent, listed, and then the SUBSCRIBE)."""

RESUBSCRIBE_MIN_INTERVAL_NS: Final = 60 * NS_PER_S
"""Engineering bound, no document id: the shortest time between two resubscriptions of a symbol."""

STREAM_START_PATIENCE_NS: Final = 10 * NS_PER_S
"""Engineering bound, no document id: the connections start when both listings are in, or this
long after the first one when the other cannot be read."""

READY_POLL_NS: Final = 100_000_000
"""Engineering bound, no document id: how often ``wait_until_ready`` looks (100 ms)."""

ON_DEMAND_TICKET: Final = 0
"""The ticket of an on-demand depth snapshot (book builds count from 1)."""

ON_DEMAND_LINK: Final = "on-demand"
"""The link name of an on-demand depth snapshot (no connection carries it)."""

VENUES: Final = (ContractVenue.USD_M, ContractVenue.COIN_M)
_BOOK_USABLE: Final = frozenset({BookState.SEEDED, BookState.SYNCED})


# ---------------------------------------------------------------------------------------------
# What the composition root hands in
# ---------------------------------------------------------------------------------------------


def _no_rest_pool() -> RestPoolHealth | None:
    """The default pool probe: the weight pool is not reported."""
    return None


@dataclass(frozen=True, slots=True, kw_only=True)
class HubParts:
    """The collaborators of the hub, all behind ports (nothing here is created by the hub).

    ``clock_service`` is the required owned clock service (its policy carries
    ``time.resync_interval_s``); ``jitter`` is the random source of the reconnect backoff;
    ``rest_pool`` reports the shared REST weight pool for the health picture; ``candles`` is a
    candle source of the owner's own (None: none; the hub keeps its own candles when
    ``HubConfig.history`` is set, and then ``candles`` must stay None).
    """

    transport: StreamTransport
    catalog: StreamCatalog
    decoder: StreamDecoder
    rest: MeteredRest
    clock_service: OwnedClockService
    source_writer: MarketSourceWriter
    clock: Clock
    waiter: Waiter
    jitter: Jitter
    rate_sink: RateLimitSink
    rest_pool: Callable[[], RestPoolHealth | None] = _no_rest_pool
    candles: CandleFactsSource | None = None
    stats: QuoteStatistics24hRest | None = field(default=None, kw_only=True)
    display_rest: TradeDisplayRest | None = field(default=None, kw_only=True)
    hot_watch: WatchControl | None = field(default=None, kw_only=True)
    warm_symbols: Callable[[], Sequence[str] | None] | None = field(default=None, kw_only=True)


@dataclass(frozen=True, slots=True, kw_only=True)
class HubConfig:
    """The numbers of the hub: the settings, the quality policy and the stream origins.

    ``origins`` maps each stream host to its origin; ``fstream`` is required, and so is ``dstream``
    when COIN-M symbols are served by it (``stream.coinm_host``). ``history`` (the
    ``intel.history.*`` keys) switches the candle keeping of task T14 on: the hub then keeps the
    closed bars of its watch set, reads their history by itself and judges them (rules MD-13,
    MD-41, MD-42); None: it keeps none and a consumer that needs bars reads them itself.
    """

    settings: MarketSettings
    policy: QualityPolicy
    origins: Mapping[StreamHost, str]
    history: HistorySettings | None = None
    partial_max_age_ns: int | None = None
    warm_refresh_ns: int | None = None

    def __post_init__(self) -> None:
        """Refuse a configuration that could never connect."""
        for name, value in (
            ("partial_max_age_ns", self.partial_max_age_ns),
            ("warm_refresh_ns", self.warm_refresh_ns),
        ):
            if value is not None and (type(value) is not int or value <= 0):
                raise ValueError(f"{name} must be an explicit positive int")
        if StreamHost.FSTREAM not in self.origins:
            raise ValueError("the fstream origin is required")
        if self.settings.coinm_host not in self.origins:
            raise ValueError("the origin of the host that serves COIN-M is required")


@dataclass(frozen=True, slots=True, kw_only=True)
class Readiness:
    """Whether the hub has what it needs to be useful, and what it still waits for.

    ``missing`` names the pieces: ``listing:USD_M``, ``listing:COIN_M``, ``mark_heartbeat``,
    ``proof:USD_M``, ``proof:COIN_M``, ``first_verdicts``.
    """

    ready: bool
    missing: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class DepthRead:
    """An on-demand depth snapshot and the moment it was taken (its age is for the caller)."""

    symbol: str
    limit: int
    snapshot: DepthSnapshot
    taken_mono_ns: int

    def age_ns(self, now_mono_ns: int) -> int:
        """How old the snapshot is at ``now_mono_ns`` (never negative)."""
        return max(0, now_mono_ns - self.taken_mono_ns)


@dataclass(frozen=True, slots=True, kw_only=True)
class HubDiagnostics:
    """Everything the hub counts, for the market check and the displays (all immutable copies)."""

    as_of_mono_ns: int
    links: tuple[LinkStatus, ...]
    books: tuple[BookHealth, ...]
    sync: SyncCounters
    scheduler: SchedulerCounters
    reconcile: ReconcileCounters
    reconcile_pending: int
    reconcile_tracked: int
    clock: ClockSyncCounters
    clock_estimate: OffsetEstimate
    universe: UniverseCounters
    schedule: ScheduleCounters
    fallback: FallbackCounters
    publisher_passes: int
    flags: frozenset[HealthFlag]
    watched: tuple[str, ...]
    paused: tuple[str, ...]
    crash_count: int
    crash_samples: tuple[str, ...]
    job_restarts: Mapping[str, int]
    resumes: int
    leaked_tasks: int
    candles: CandleCounters | None = None
    keeper: KeeperCounters | None = None


# ---------------------------------------------------------------------------------------------
# The session
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class SessionJob:
    """A named job of the session; ``run`` gets the stop event of the run."""

    name: str
    run: Callable[[asyncio.Event], Coroutine[Any, Any, None]]


class MarketSession:
    """Owns one ``asyncio.TaskGroup`` and the jobs in it; ``start`` and ``stop`` are idempotent.

    The group lives inside a runner task: it is entered and left by that one task, whoever calls
    ``start`` and ``stop``. ``on_stop`` is the first thing that runs on the way out (the hub stops
    its connections there); it also runs when the runner is cancelled. A start after a stop makes
    a new run.
    """

    def __init__(
        self,
        jobs: Sequence[SessionJob],
        on_stop: Callable[[], Awaitable[None]],
        clock: Clock,
        waiter: Waiter,
    ) -> None:
        """Create a stopped session over ``jobs``."""
        self._jobs = tuple(jobs)
        self._on_stop = on_stop
        self._clock = clock
        self._waiter = waiter
        self._lock = asyncio.Lock()
        self._runner: asyncio.Task[None] | None = None
        self._stop: asyncio.Event | None = None
        self._children: list[asyncio.Task[None]] = []
        self._streams_closed = True
        self._crashes = SampleTally()
        self._restarts: dict[str, int] = {}
        self._leaked = 0

    @property
    def running(self) -> bool:
        """True between ``start`` and ``stop`` (and while the runner has not ended by itself)."""
        return self._runner is not None and not self._runner.done()

    @property
    def live_tasks(self) -> int:
        """How many tasks of the session have not ended (zero after ``stop``)."""
        runner = 0 if self._runner is None or self._runner.done() else 1
        return runner + sum(1 for task in self._children if not task.done())

    @property
    def leaked_tasks(self) -> int:
        """Runners that did not end within the stop bound, over all stops (zero is right)."""
        return self._leaked

    @property
    def crashes(self) -> SampleTally:
        """Jobs that ended with an unexpected exception: a count and up to three samples."""
        return self._crashes

    @property
    def job_restarts(self) -> Mapping[str, int]:
        """How often each job was restarted after a crash (a read-only copy)."""
        return MappingProxyType(dict(self._restarts))

    async def start(self) -> None:
        """Start the jobs (idempotent); returns when the group is up, not when data flows."""
        async with self._lock:
            if self.running:
                return
            self._stop = asyncio.Event()
            entered = asyncio.Event()
            self._streams_closed = False
            self._children = []
            self._runner = asyncio.create_task(
                self._run(self._stop, entered), name="market session"
            )
            try:
                await entered.wait()
            except asyncio.CancelledError:
                # The owner was cancelled while the run was coming up: ``stop`` will never be called
                # (``__aexit__`` does not run when ``__aenter__`` is cancelled), so the run is wound
                # down here, in the owner's own cancellation, before the cancellation goes on
                # (review F1 of the concurrency adversary: nothing is left behind, A3).
                await self._wind_down()
                raise

    async def stop(self) -> None:
        """Stop the connections, cancel every job and wait, within a bounded time (idempotent)."""
        async with self._lock:
            await self._wind_down()

    async def _wind_down(self) -> None:
        """Set the stop event, wait for the runner, cancel it after the bound; the lock is held.

        Once the event is set the runner winds itself down even when this wait is cancelled again.
        """
        runner, stop = self._runner, self._stop
        if runner is None or stop is None:
            return
        stop.set()
        _, pending = await asyncio.wait({runner}, timeout=STOP_WAIT_S)
        if pending:
            runner.cancel()
            _, pending = await asyncio.wait({runner}, timeout=STOP_WAIT_S)
        if pending:
            self._leaked += 1
        else:
            self._note_end(runner)
        self._runner = None

    async def __aenter__(self) -> Self:
        """Start the session."""
        await self.start()
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        """Stop the session (also when the block ends with an exception)."""
        del exc_info
        await self.stop()

    def _note_end(self, runner: asyncio.Task[None]) -> None:
        if not runner.cancelled() and runner.exception() is not None:
            self._crashes.record(f"session: {type(runner.exception()).__name__}")

    async def _run(self, stop: asyncio.Event, entered: asyncio.Event) -> None:
        try:
            async with asyncio.TaskGroup() as group:
                for job in self._jobs:
                    self._children.append(
                        group.create_task(self._guard(job, stop), name=f"market {job.name}")
                    )
                entered.set()
                await stop.wait()
                await self._close_streams()
                for task in self._children:
                    task.cancel()
        finally:
            entered.set()
            await self._close_streams()

    async def _close_streams(self) -> None:
        """Run the stop hook once per run (the hub stops its connections)."""
        if self._streams_closed:
            return
        self._streams_closed = True
        try:
            await self._on_stop()
        except Exception as error:  # noqa: BLE001 - counted and sampled; the way out must go on
            self._crashes.record(f"stop: {type(error).__name__}")

    async def _guard(self, job: SessionJob, stop: asyncio.Event) -> None:
        """Run a job; a crash is counted and the job restarts after a pause (never a spin)."""
        while not stop.is_set():
            try:
                await job.run(stop)
            except Exception as error:  # noqa: BLE001 - counted, sampled and restarted below
                self._crashes.record(f"{job.name}: {type(error).__name__}")
                self._restarts[job.name] = self._restarts.get(job.name, 0) + 1
                await self._waiter.wait_until(self._clock.monotonic_ns() + RESTART_DELAY_NS)
            else:
                return


# ---------------------------------------------------------------------------------------------
# The hub
# ---------------------------------------------------------------------------------------------


class _FanOut:
    """One ``LinkListener`` that tells several (the supervisor takes one)."""

    def __init__(self, *listeners: LinkListener) -> None:
        """Create a fan-out over ``listeners``."""
        self._listeners = list(listeners)

    def add(self, listener: LinkListener) -> None:
        """Tell this listener too."""
        self._listeners.append(listener)

    def link_live(self, link: str, generation: int) -> None:
        """Tell every listener."""
        for listener in self._listeners:
            listener.link_live(link, generation)

    def link_lost(self, link: str, generation: int, failure: LinkFailure) -> None:
        """Tell every listener."""
        for listener in self._listeners:
            listener.link_lost(link, generation, failure)

    def link_stopped(self, link: str) -> None:
        """Tell every listener."""
        for listener in self._listeners:
            listener.link_stopped(link)


class _CandleLinks:
    """The candle keeping's view of the connections: which link carries the klines of a symbol.

    A link that was LOST and is live again may have missed closed bars: the 1m series of the
    symbols whose kline stream rides it are read again (M§66). The first time a link is live, and a
    rotation, miss nothing and cause no re-check.
    """

    def __init__(self, store: CandleStore) -> None:
        """Create the view over the candle store; the hub fills ``links`` with every plan."""
        self._store = store
        self.links: dict[str, str] = {}
        self._lost: set[str] = set()

    def link_live(self, link: str, generation: int) -> None:
        """A link is live; if it had been lost, read the bars of its symbols again."""
        del generation
        if link in self._lost:
            self._lost.discard(link)
            self._store.request_recheck(s for s, carrier in self.links.items() if carrier == link)

    def link_lost(self, link: str, generation: int, failure: LinkFailure) -> None:
        """A link failed: remember that it may have missed bars."""
        del generation, failure
        self._lost.add(link)

    def link_stopped(self, link: str) -> None:
        """A link was stopped on purpose: nothing was missed that anybody wanted."""
        self._lost.discard(link)


class _Books:
    """The books as the publisher sees them: facts from the synchroniser, links from the plan."""

    def __init__(self, sync: BookSynchroniser) -> None:
        """Wrap the synchroniser; the links are filled by the hub with every plan."""
        self._sync = sync
        self.links: dict[str, str] = {}

    def facts(self, symbol: str, now_mono_ns: int) -> BookFacts | None:
        """What ``evaluate_book`` reads for ``symbol``; None when no book is kept for it."""
        return self._sync.facts(symbol, now_mono_ns)

    def link_of(self, symbol: str) -> str | None:
        """The link that carries the depth stream of ``symbol``."""
        return self.links.get(symbol)


class WarmPlanRefusedError(ValueError):
    """The original catalog refused the complete proposed warm plan; old source stays installed."""

    def __init__(self, issues: tuple[PlanIssue, ...]) -> None:
        self.issues = issues
        super().__init__("whole warm subscription plan was refused")


class HubWatchLease:
    """Actual attached resource handle: every mutation routes through original Hub admission.

    The underlying pure-policy reference is private; no public operation exposes or mutates it
    without the same physical book/stream preflight and replan. Pure WatchLease remains separate.
    """

    def __init__(self, hub: "MarketHub", lease: WatchLease) -> None:
        self._hub, self._lease = hub, lease

    @property
    def symbol(self) -> str:
        return self._lease.symbol

    @property
    def owner(self) -> str:
        return self._lease.owner

    @property
    def reason(self) -> str:
        return self._lease.reason

    @property
    def evicted(self) -> tuple[str, ...]:
        return self._lease.evicted

    @property
    def active(self) -> bool:
        return self._lease.active

    @property
    def priority(self) -> WatchPriority:
        return self._lease.priority

    def pin(self, priority: WatchPriority) -> bool | WatchRefused:
        return self.pin_in(self._hub, priority)

    def unpin(self) -> bool:
        return self.unpin_in(self._hub)

    def unwatch(self) -> bool:
        return self.unwatch_in(self._hub)

    def pin_in(self, hub: "MarketHub", priority: WatchPriority) -> bool | WatchRefused:
        """Facade delegation still uses the target Hub's actual policy ownership/admission."""
        return hub.pin_hot(self._lease, priority)

    def unpin_in(self, hub: "MarketHub") -> bool:
        return hub.unpin_hot(self._lease)

    def unwatch_in(self, hub: "MarketHub") -> bool:
        return hub.unwatch_hot(self._lease)


class _HubWatchControl:
    """Actual original-hub enrollment facade over its single owned policy instance."""

    def __init__(self, hub: "MarketHub") -> None:
        self._hub = hub

    def watch(
        self, symbol: str, priority: WatchPriority, reason: str, *, owner: str
    ) -> HubWatchLease | WatchRefused:
        return self._hub.enroll_hot(symbol, priority, reason, owner=owner)

    def pin(self, lease: HubWatchLease, priority: WatchPriority) -> bool | WatchRefused:
        return lease.pin_in(self._hub, priority)

    def unpin(self, lease: HubWatchLease) -> bool:
        return lease.unpin_in(self._hub)

    def unwatch(self, lease: HubWatchLease) -> bool:
        return lease.unwatch_in(self._hub)


class MarketHub:
    """The market data hub (see the module docstring)."""

    def __init__(self, parts: HubParts, config: HubConfig) -> None:
        """Assemble the hub from its parts; nothing runs and nothing connects before ``start``."""
        settings, policy = config.settings, config.policy
        self._source_operations = _SourceOperations(self)
        self._clock = parts.clock
        self._waiter = parts.waiter
        self._settings = settings
        self._policy = policy
        self._catalog = parts.catalog
        self._assemble_native_events(parts, config)
        self._rest_pool = parts.rest_pool
        self._urgent_reserve = urgent_weight_reserve(
            settings.book_max_symbols, settings.book_snapshot_limit
        )
        self._snapshot_weight = DEPTH_SNAPSHOT_WEIGHTS[settings.book_snapshot_limit]
        self._candles = parts.candles
        self._owned_kline_handler: KlineHandler | None = None
        self._lag = LagMonitor(policy)
        self._store = MarketStateStore(
            parts.clock, policy, self._lag, source_writer=parts.source_writer
        )
        self._view = MarketViewImpl(self._store, parts.clock)
        self._tracker = UniverseTracker(settings, max_watched=settings.book_max_symbols)
        self._manager = SubscriptionManager(parts.catalog, settings)
        self._rtt = parts.rest.window
        self._rest, self._stats = parts.rest, parts.stats
        catalog, depth_speed_ms = parts.catalog, settings.depth_speed_ms
        self._sync = BookSynchroniser(
            parts.clock,
            self._store,
            settings,
            policy,
            depth_stream_of=lambda symbol: catalog.build_depth(symbol, depth_speed_ms),
        )
        self._assemble_trade(parts)
        self._link_listeners = _FanOut(self._sync)
        hook = BookGenerationHook(
            self._sync, parts.clock, parts.waiter, settings.book_align_deadline_s * NS_PER_S
        )
        self._supervisor = ConnectionSupervisor(
            SupervisorParts(
                transport=parts.transport,
                catalog=parts.catalog,
                decoder=parts.decoder,
                store=self._store,
                clock=parts.clock,
                waiter=parts.waiter,
                jitter=parts.jitter,
                rate_sink=parts.rate_sink,
                listener=self._link_listeners,
                generations=hook,
                depth_sink=self._sync.on_depth,
                book_top_sink=self._sync.on_book_top,
                sink_failure=self._sync.on_sink_failure,
                malformed_sink=self._sync.on_malformed,
                display=self._trade_owner if self._display_enabled else None,
                native=self._native_events,
            ),
            SupervisorConfig(settings=settings, policy=policy, origins=config.origins),
        )
        self._sync.set_fault_sink(self._links_broke)
        self._scheduler = SnapshotScheduler(self._rest, parts.clock, parts.waiter)
        self._reconciler = Reconciler(
            self._rest,
            parts.clock,
            parts.waiter,
            self._store,
            self._tracker,
            self._sync,
            ReconcileSettings.from_policy(policy, settings.book_max_resyncs_per_hour),
        )
        self._reconciler.set_resubscribe(self._resubscribe)
        self._clock_sync = ClockSync(
            parts.clock_service,
            self._lag,
            parts.clock,
            parts.waiter,
            probe_interval_s=policy.verify_interval_s,
        )
        self._loop_lag = LoopLagMonitor(
            parts.clock, parts.waiter, window_ns=policy.lag_window_s * NS_PER_S
        )
        self._books = _Books(self._sync)
        self._resume = ResumeTracker()
        self._publisher = VerdictPublisher(
            PublisherParts(
                clock=parts.clock,
                policy=policy,
                book_policy=settings.book_policy(),
                store=self._store,
                tracker=self._tracker,
                lag=self._lag,
                loop_lag=self._loop_lag,
                rtt=self._rtt,
                books=self._books,
                links=self._supervisor,
                proofs=self._reconciler.proofs,
                ask_proof=self._reconciler.ask_proof,
                estimate=self._estimate,
                resume=self._resume_pending,
                watched=self._watched_source,
                candles=self._candle_source,
            )
        )
        self._universe = UniverseRefresher(
            self._rest, parts.clock, parts.waiter, self._store, self._tracker, self._on_listing
        )
        self._schedule = ScheduleKeeper(
            self._rest, parts.clock, parts.waiter, self._store, self._estimate
        )
        self._fallback = MarkFallback(
            self._rest,
            parts.clock,
            parts.waiter,
            self._store,
            self._tracker,
            self._heartbeat_alive,
            policy.max_age_mark_ms * NS_PER_MS,
        )
        self._candle_store, self._candle_keeper, self._candle_links = self._assemble_candles(
            parts, config.history
        )
        self._assemble_public_views(parts)
        self._session = MarketSession(self._jobs(), self._stop_streams, parts.clock, parts.waiter)
        self._streaming = False
        self._first_listing_ns: int | None = None
        self._auto_watch = True
        self._watch_report: WatchResult | None = None
        self._paused: dict[str, int] = {}
        self._resubscribed_at: dict[str, int] = {}
        self._epoch_handled = 0
        self._starts = 0

    def _assemble_native_events(self, parts: HubParts, config: HubConfig) -> None:
        self._clock_service = parts.clock_service
        self._broker = EventBroker()
        self._native_events = NativeEventPublisher(
            self._broker,
            lambda: (
                parts.clock_service.offset_snapshot()
                if isinstance(parts.clock_service, ClockOffsetSnapshotReader)
                else None
            ),
        )
        self._assemble_tiers(parts, config)

    def _assemble_tiers(self, parts: HubParts, config: HubConfig) -> None:
        self._hot_policy = parts.hot_watch
        self._hot_facade = None if parts.hot_watch is None else _HubWatchControl(self)
        self._warm_provider = parts.warm_symbols
        self._warm_refresh_ns = config.warm_refresh_ns
        self._warm_due_ns: int | None = None
        self._warm_symbols: tuple[str, ...] = ()
        self._warm_plan_issues: tuple[PlanIssue, ...] = ()
        self._hot_requested: tuple[str, ...] = ()
        self._tier_mutating = False
        if parts.warm_symbols is not None and config.warm_refresh_ns is None:
            raise ValueError("warm eligibility requires its actual refresh interval")
        if (
            parts.hot_watch is not None or parts.warm_symbols is not None
        ) and config.partial_max_age_ns is None:
            raise ValueError("tier attachment requires actual partial-depth freshness settings")
        self._warm_books = (
            None
            if config.partial_max_age_ns is None
            else WarmBooks(
                catalog=parts.catalog,
                decoder=parts.decoder,
                max_age_ns=config.partial_max_age_ns,
                on_gap=self._native_events.report_gap,
            )
        )
        self._native_events.set_partial_sink(self._warm_books)

    def _assemble_public_views(self, parts: HubParts) -> None:
        self._trade_projection = TradeDisplayProjection(
            parts.clock,
            self._view,
            self._trade_store,
            self._candle_store,
            self._sync.facts,
            lambda: self._listing_revision,
            self._trade_selections.state,
        )
        self._watcher = SnapshotWatcher()

    def _assemble_trade(self, parts: HubParts) -> None:
        settings = self._settings
        self._display_enabled = parts.display_rest is not None
        self._trade_store = TradeDisplayStore(self._tracker.record, self._display_changed)
        self._trade_selections = TradeDisplaySelections(
            parts.clock,
            self._tracker.record,
            lambda: self._tracker.watched,
            settings.book_max_symbols,
            self._trade_store,
            self._replan,
        )
        self._physical_watched: tuple[str, ...] = ()
        self._trade_owner = TradeDisplayOwner(
            TradeDisplayParts(
                clock=parts.clock,
                waiter=parts.waiter,
                rest=parts.display_rest,
                record=self._tracker.record,
                store=self._trade_store,
                selections=self._trade_selections,
                pool_room=self._pool_room,
            )
        )
        self._listing_revision = 0

    # -- life cycle ---------------------------------------------------------------------------

    @property
    def running(self) -> bool:
        """True between ``start`` and ``stop``."""
        return self._session.running

    @property
    def live_tasks(self) -> int:
        """Tasks of the hub that have not ended, the connections' included (zero after stop)."""
        keeper = 0 if self._candle_keeper is None else self._candle_keeper.live_tasks
        return self._session.live_tasks + self._supervisor.live_tasks + keeper

    @property
    def leaked_tasks(self) -> int:
        """Tasks that did not end within the stop bounds, over all stops (zero is right)."""
        return self._session.leaked_tasks + self._supervisor.leaked_tasks

    async def start(self) -> None:
        """Start the hub (idempotent): the jobs run, the connections follow the first listing.

        A start after a stop distrusts everything that was held before (the store is invalidated)
        and goes on from the listings it already has.
        """
        if self.running:
            return
        if self._starts:
            self.invalidate_all("hub restart")
            self._publisher.reset()
        self._starts += 1
        await self._session.start()

    async def stop(self) -> None:
        """Stop the connections, cancel every job and wait, within a bounded time (idempotent)."""
        await self._session.stop()

    async def __aenter__(self) -> Self:
        """Start the hub."""
        await self.start()
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        """Stop the hub (also when the block ends with an exception)."""
        del exc_info
        await self.stop()

    async def _stop_streams(self) -> None:
        """The hook of the session: the connections go first."""
        try:
            await self._supervisor.stop()
        finally:
            self._streaming = False
            self._first_listing_ns = None

    def _jobs(self) -> list[SessionJob]:
        jobs = [
            SessionJob("universe", _plain(self._run_universe)),
            SessionJob("snapshots", _plain(self._run_snapshots)),
            SessionJob("reconcile", _plain(self._reconciler.run)),
            SessionJob("clock", _plain(self._clock_sync.run)),
            SessionJob("schedule", _plain(self._schedule.run)),
            SessionJob("marks", _plain(self._fallback.run)),
            SessionJob("publish", _plain(self._run_publisher)),
            SessionJob("loop lag", self._loop_lag.run),
            SessionJob("maintenance", _plain(self._run_maintenance)),
        ]
        if self._display_enabled:
            jobs.append(SessionJob("trade display", _plain(self._trade_owner.run)))
        if self._candle_keeper is not None:
            jobs.append(SessionJob("candles", _plain(self._candle_keeper.run)))
        return jobs

    def _assemble_candles(
        self, parts: HubParts, history: HistorySettings | None
    ) -> tuple[CandleStore | None, CandleKeeper | None, _CandleLinks | None]:
        """Build the candle keeping (task T14): the store, its keeper and its view of the links.

        Nothing is built without ``history`` (the hub keeps no candles).

        Raises:
            ValueError: the owner gave a candle source of its own as well.
        """
        if history is None:
            return None, None, None
        if parts.candles is not None:
            raise ValueError(
                "a candle source of the owner and the history settings exclude each other"
            )
        store = CandleStore(
            parts.clock,
            CandleSettings.from_policy(self._policy, history.min_days),
            self._exchange_now,
        )
        keeper = CandleKeeper(
            store,
            self._rest,
            parts.clock,
            parts.waiter,
            self._exchange_now,
            history,
            room=self._pool_room,
        )
        links = _CandleLinks(store)
        self._link_listeners.add(links)
        handler = store.on_kline
        self._owned_kline_handler = handler
        self._store.set_kline_handler(handler)
        self._candles = store
        return store, keeper, links

    def _watched_source(self) -> tuple[str, ...]:
        return self._tracker.watched

    def _candle_source(self) -> CandleFactsSource | None:
        return self._candles

    def _pool_room(self, weight: int) -> bool:
        """True when the shared pool has room for a history page of ``weight`` beside the reserve.

        The reserve stays free for the reads that keep the gate honest, and the history bootstrap
        waits for relief instead (hardening finding H6-F1): ``urgent_weight_reserve`` (a whole new
        round of book snapshots, as a reconnect of every link asks for, and the other urgent reads
        of a minute) plus one snapshot for every book that is not usable now (at a cold start the
        first round is still to come, and history must not take its room before it is read). A
        pool that is not reported leaves the pace of ``intel.history.weight_per_min`` (and the
        budget) alone in charge.
        """
        pool = self._rest_pool()
        if pool is None or pool.cap_non_protect is None:
            return True
        pending = sum(1 for state in self._sync.book_states().values() if state not in _BOOK_USABLE)
        reserve = self._urgent_reserve + pending * self._snapshot_weight
        return pool.used_estimate + weight <= pool.cap_non_protect - reserve

    async def _run_universe(self) -> None:
        """Read the listings; start the connections once the listings are in (or have waited)."""
        while True:
            now = self._clock.monotonic_ns()
            await self._universe.step(now)
            await self._begin_streaming(now)
            await self._waiter.wait_until(now + MAINTENANCE_TICK_NS)

    async def _run_snapshots(self) -> None:
        await self._scheduler.run(self._sync)

    async def _run_publisher(self) -> None:
        while True:
            started = self._clock.monotonic_ns()
            self._publish(self._publisher.run_pass())
            await self._waiter.wait_until(started + PUBLISH_PERIOD_NS)

    async def _run_maintenance(self) -> None:
        while True:
            now = self._clock.monotonic_ns()
            self._maintain(now)
            await self._waiter.wait_until(now + MAINTENANCE_TICK_NS)

    # -- the public API -----------------------------------------------------------------------

    @property
    def view(self) -> MarketViewImpl:
        """The read side (the ``MarketView`` of Phase 4): snapshots, books and verdicts."""
        return self._view

    def set_paper_capture(self, capture: "Callable[[NativeData], RawPaperCapture] | None") -> None:
        """Attach/detach the caller-owned synchronous capture on this existing publisher."""
        self._native_events.set_paper_capture(capture)

    def compare_paper_capture(
        self,
        expected: "Callable[[NativeData], RawPaperCapture] | None",
        replacement: "Callable[[NativeData], RawPaperCapture] | None",
    ) -> bool:
        """Attach or detach only the retained callback binding on this owner."""
        return self._native_events.compare_paper_capture(expected, replacement)

    def paper_book_origin(self, key: "InstrumentKey", book: "BookView") -> "BookOrigin | None":
        """Borrow this hub's original keeper metadata; no read or timestamp is renewed."""
        return self._sync.book_origin(key, book)

    @property
    def watched(self) -> tuple[str, ...]:
        """The symbols that keep a local order book and per-symbol streams."""
        return self._tracker.watched

    def listing(self, venue: ContractVenue) -> Listing | None:
        """The latest listing of one host, or None before the first read."""
        return self._tracker.listing(venue)

    def reference_symbols(self) -> ReferenceSymbols:
        """The reference symbols found in the listings, by role."""
        return self._tracker.reference_symbols()

    def watch(self, symbols: Iterable[str]) -> WatchResult:
        """Add symbols to the watch set (bounded by ``book.max_symbols``) and re-plan.

        A symbol that is not listed, not TRADING, or beyond the limit is refused and said so in the
        result. The first call (like ``unwatch``) ends the automatic watch set of the reference
        symbols: the owner has taken over.
        """
        self._auto_watch = False
        result = self._tracker.watch(symbols)
        if result.added:
            self._replan()
        return result

    def unwatch(self, symbols: Iterable[str]) -> tuple[str, ...]:
        """Remove symbols from the watch set and re-plan; return those that were in it."""
        self._auto_watch = False
        removed = self._tracker.unwatch(symbols)
        for symbol in removed:
            self._paused.pop(symbol, None)
        if removed:
            self._replan()
        return removed

    def trade_universe(
        self, *, after: str | None = None, revision: int | None = None, limit: int = 64
    ) -> TradeUniversePage:
        """Actual listed rows, with the listing generation held across continuation pages."""
        return self._trade_projection.universe(after=after, revision=revision, limit=limit)

    def trade_detail(self, symbol: str) -> TradeSymbolDetail | None:
        """Current retained public data; this read never initiates a request."""
        return self._trade_projection.detail(symbol)

    def borrow_trade_detail(self, symbol: str) -> TradeDetailBorrow:
        """Own one bounded subscriber interest; the caller closes the returned handle."""
        if not self._display_enabled:
            raise ValueError("TRADE_DISPLAY_UNAVAILABLE")
        return self._trade_selections.borrow(symbol)

    def _display_changed(self, change: TradeDisplayChange, at_mono_ns: int) -> None:
        self._broker.publish(
            MarketEvent(
                kind=MarketEventKind.DISPLAY,
                as_of_mono_ns=at_mono_ns,
                symbol=change.symbol,
                display=change,
            )
        )

    def subscribe_events(
        self,
        kinds: Collection[MarketEventKind],
        symbols: Collection[str] | None,
        maxlen: int,
        policy: FeedPolicy,
    ) -> EventSubscription:
        """Open a bounded, filtered queue of hub events (see ``events``).

        Raises:
            ValueError: no kind, an empty symbol set, a queue size out of bounds, or too many
                subscriptions.
        """
        return self._broker.subscribe(kinds, symbols, maxlen, policy)

    def end_subscriptions(self) -> None:
        """Close every event subscription (the owner of the hub is done with its consumers)."""
        self._broker.release_all()
        self._trade_selections.close()

    @property
    def candles(self) -> CandleStore | None:
        """The closed bars of the watch set (``HubConfig.history`` set), or None when none are kept.

        Read-only use: ``closed``, ``latest``, ``forming`` (not a decision input), ``count`` and
        ``coverage``. The bars are in memory only; nothing is persisted.
        """
        return self._candle_store

    def set_candle_source(self, source: CandleFactsSource | None) -> None:
        """Choose the keeper of closed bars (task T14); None: the hub keeps no candles.

        With a source, the closed bars of a symbol that the source has series for are a CRITICAL
        input of its verdict (rules MD-13, MD-41 and MD-42); without one they are not judged.
        """
        source_operation = self._source_operations._begin(  # noqa: SLF001 - fixed native producer/controller private protocol
            _SourceFamily.CANDLE_BINDING,
            ("SOURCE",),
            "MarketHub.set_candle_source",
            control=MarketControlKind.SOURCE_REPLACED,
        )
        try:
            self._candles = source
            self._source_operations._complete(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol
        except BaseException:
            self._source_operations._abort(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol
            raise
        finally:
            self._source_operations._end(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol

    def set_kline_handler(self, handler: KlineHandler | None) -> None:
        """Choose where the stream klines of listed symbols go (task T14); None: nowhere."""
        self._store.set_kline_handler(handler)

    async def quote_statistics_24h_snapshot(self, symbol: str) -> HubQuoteStatistics24hRead:
        """Read the 24h statistics of a listed TRADING USD-M symbol: one GET, nothing published.

        Without the optional statistics port the read is unavailable. A symbol that is not listed,
        not TRADING or not USD-M is refused before any request is sent.

        Raises:
            MarketRestError: UNREADABLE without the port or when the port answers with another
                type, REJECTED for a symbol outside the admission, and every fault of the read.
        """
        if self._stats is None:
            raise MarketRestError(MarketRestFault.UNREADABLE, "24h statistics are not available")
        # The record is looked up in the USD-M listing itself (every record of a listing belongs
        # to its venue), so no two-way branch over the segments decides the admission (VEN-1).
        listing = self._tracker.listing(ContractVenue.USD_M)
        record = None if listing is None else listing.get(symbol)
        if record is None or not record.is_trading:
            raise MarketRestError(
                MarketRestFault.REJECTED, "24h statistics require a listed TRADING USD-M symbol"
            )
        observation = await self._stats.fetch_usdm_quote_statistics_24h_observed(
            symbol=record.symbol
        )
        if type(observation) is not QuoteStatistics24hObservation:
            raise MarketRestError(
                MarketRestFault.UNREADABLE, "24h statistics returned another type"
            )
        return HubQuoteStatistics24hRead(
            symbol=record.symbol,
            venue=record.venue,
            observation=observation,
            completed_mono_ns=self._clock.monotonic_ns(),
        )

    async def depth_snapshot(self, symbol: str, limit: int) -> DepthRead:
        """A REST depth snapshot of a TRADING symbol, for an entry on a symbol without a local book.

        The read goes through the same pacing and the same shared weight pool as the snapshots of
        the books (at most two in flight, 250 ms apart, a refusal holds everybody back); the result
        carries the moment it was taken, and Phase 4 decides how old it may be.

        Raises:
            ValueError: the symbol is not listed or not TRADING, or ``limit`` is not one of the
                seven the exchange accepts.
            MarketRestError: the read failed (a refusal of the budget, 429, 418, a timeout ...).
        """
        if limit not in DEPTH_SNAPSHOT_LIMITS:
            raise ValueError("limit is one of 5, 10, 20, 50, 100, 500, 1000")
        record = self._tracker.record(symbol)
        if record is None or not record.is_trading:
            raise ValueError("depth_snapshot needs a listed TRADING symbol")
        request = SnapshotRequest(
            ticket=ON_DEMAND_TICKET,
            symbol=record.symbol,
            venue=record.venue,
            limit=limit,
            link=ON_DEMAND_LINK,
            generation=0,
            attempt=1,
            issued_mono_ns=self._clock.monotonic_ns(),
        )
        outcome = await self._scheduler.fetch(request, _always)
        if outcome is None or outcome.snapshot is None:
            fault = MarketRestFault.UNREADABLE if outcome is None else outcome.fault
            raise MarketRestError(
                fault or MarketRestFault.UNREADABLE,
                "the depth snapshot could not be read",
                retry_after_ns=None if outcome is None else outcome.retry_after_ns or None,
            )
        snapshot = outcome.snapshot
        if snapshot.requested_limit is None:
            snapshot = replace(snapshot, requested_limit=limit)
        return DepthRead(
            symbol=record.symbol,
            limit=limit,
            snapshot=snapshot,
            taken_mono_ns=self._clock.monotonic_ns(),
        )

    def invalidate_all(self, reason: str) -> int:
        """Distrust everything held (a resume from sleep, a clock step): the port for Power.

        Every book top and mark price is removed, every book is rebuilt from scratch, the REST
        proofs are dropped, the clock offset is measured again, and every symbol is UNKNOWN until
        the feed has been proven again (rule MD-04). Returns the number of symbols.

        Raises:
            ValueError: ``reason`` is empty.
        """
        count = self._store.invalidate_all(reason)
        self._clock_sync.invalidate()
        self._epoch_handled = self._store.epoch
        self._sync.restart_books()
        self._after_invalidation(self._clock.monotonic_ns())
        return count

    def health(self) -> HubHealth:
        """The health of the pipes: connections, counters, losses, REST pool, lag, loop lag."""
        now = self._clock.monotonic_ns()
        lag = self._lag.stats(now)
        loop_lag = self._loop_lag.stats(now)
        return HubHealth(
            as_of_mono_ns=now,
            connections=self._supervisor.health(),
            counters=self._store.counters,
            resyncs=resync_table(self._store.resyncs()),
            feeds=self._broker.counters(),
            rest_pool=self._rest_pool(),
            lag=lag if lag.n else None,
            loop_lag=loop_lag if loop_lag.n else None,
        )

    def diagnostics(self) -> HubDiagnostics:
        """Everything the hub counts (copies), for the market check and the displays."""
        now = self._clock.monotonic_ns()
        crashes = self._session.crashes
        return HubDiagnostics(
            as_of_mono_ns=now,
            links=self._supervisor.statuses(),
            books=self._sync.health(now),
            sync=self._sync.counters,
            scheduler=self._scheduler.counters,
            reconcile=self._reconciler.counters,
            reconcile_pending=self._reconciler.pending,
            reconcile_tracked=self._reconciler.tracked,
            clock=self._clock_sync.counters,
            clock_estimate=self._clock_service.estimate(),
            universe=self._universe.counters,
            schedule=self._schedule.counters,
            fallback=self._fallback.counters,
            publisher_passes=self._publisher.passes,
            flags=self.flags(),
            watched=self._tracker.watched,
            paused=tuple(self._paused),
            crash_count=crashes.count + self._supervisor.crashes.count,
            crash_samples=(*crashes.samples, *self._supervisor.crashes.samples),
            job_restarts=self._session.job_restarts,
            resumes=self._supervisor.resumes,
            leaked_tasks=self.leaked_tasks,
            candles=None if self._candle_store is None else self._candle_store.counters,
            keeper=None if self._candle_keeper is None else self._candle_keeper.counters,
        )

    def flags(self) -> frozenset[HealthFlag]:
        """The conditions the operator should see (links, plans, crashed tasks)."""
        found = set(self._supervisor.flags())
        if self._session.crashes.count or self._scheduler.crashes.count:
            found.add(HealthFlag.TASK_CRASHED)
        return frozenset(found)

    def readiness(self) -> Readiness:
        """Which pieces the hub still waits for (see ``Readiness``)."""
        missing = [
            f"listing:{venue.value}" for venue in VENUES if self._tracker.listing(venue) is None
        ]
        if self._store.counters.marks_applied == 0:
            missing.append("mark_heartbeat")
        missing.extend(
            f"proof:{venue.value}"
            for venue in VENUES
            if self._tracker.listing(venue) is not None and not self._reconciler.proven(venue)
        )
        if self._publisher.passes == 0:
            missing.append("first_verdicts")
        return Readiness(ready=not missing, missing=tuple(missing))

    async def wait_until_ready(self, within_s: float) -> Readiness:
        """Wait up to ``within_s`` seconds for the first listings, heartbeat, proofs and verdicts.

        Returns the readiness at the end of the wait (``ready`` False means the time ran out and
        ``missing`` says what was still missing); it never raises on a timeout.

        Raises:
            ValueError: ``within_s`` is not a positive finite number.
        """
        seconds = _positive_seconds(within_s)
        deadline = self._clock.monotonic_ns() + round(seconds * NS_PER_S)
        while True:
            state = self.readiness()
            now = self._clock.monotonic_ns()
            if state.ready or now >= deadline:
                return state
            await self._waiter.wait_until(min(deadline, now + READY_POLL_NS))

    # -- the universe and the plans -----------------------------------------------------------

    async def _on_listing(self, update: UniverseUpdate, applied: ListingApplied) -> None:
        """A listing was taken: tell the parts, publish the changes, re-plan, start streaming."""
        now = self._clock.monotonic_ns()
        if applied.added or applied.updated or applied.removed:
            self._listing_revision += 1
            if self._display_enabled:
                self._trade_owner.listing_changed(update.venue, now)
        self._trade_store.forget((*applied.removed, *applied.updated), now)
        if applied.removed:
            self._publisher.forget(applied.removed)
            self._reconciler.forget(applied.removed)
            self._watcher.forget(applied.removed)
        for change in update.changes:
            self._broker.publish(
                MarketEvent(
                    kind=MarketEventKind.UNIVERSE,
                    as_of_mono_ns=now,
                    symbol=change.symbol,
                    change=change,
                )
            )
        if not self._streaming:
            return  # the plans are made when the connections start
        before = self._tracker.watched
        self._apply_auto_watch()
        moved = update.changes or update.unwatched or applied.added or applied.updated
        if moved or self._tracker.watched != before:
            self._replan()

    async def _begin_streaming(self, now_mono_ns: int) -> None:
        """Start the connections when both listings are in, or one has waited long enough.

        No stream row is a ghost that way (a row of a symbol that is not listed yet), and a host
        whose listing cannot be read does not keep the other one from streaming.
        """
        if self._streaming:
            return
        held = [self._tracker.listing(venue) is not None for venue in VENUES]
        if self._first_listing_ns is None and any(held):
            self._first_listing_ns = now_mono_ns
        first = self._first_listing_ns
        patient = first is not None and now_mono_ns - first >= STREAM_START_PATIENCE_NS
        if all(held) or (any(held) and patient):
            self._apply_auto_watch()
            self._replan()
            await self._supervisor.start()
            self._streaming = True

    def _apply_auto_watch(self) -> None:
        """While the owner has not chosen, watch the configured symbols or the reference set."""
        if not self._auto_watch:
            return
        names = self._settings.book_watch_symbols or self._tracker.reference_symbols().symbols
        self._watch_report = self._tracker.watch(names)

    def _replan(self) -> None:
        """Give the original supervisor/synchroniser the complete legacy and tier interests."""
        physical = self._trade_selections.physical_watches(self._tracker.watched)
        hot = () if self._hot_policy is None else self._hot_policy.hot_symbols
        pins = () if self._hot_policy is None else self._hot_policy.diff_book_symbols
        books = tuple(dict.fromkeys((*physical, *pins)))
        if len(books) > self._settings.book_max_symbols:
            raise ValueError("hot pins exceed original book.max_symbols allocation")
        self._physical_watched = tuple(dict.fromkeys((*physical, *hot)))
        watched = tuple(s for s in books if s not in self._paused)
        hot = tuple(s for s in hot if s not in self._paused)
        warm = tuple(s for s in self._warm_symbols if s not in self._paused)
        plans = self._manager.build(
            self._tracker,
            watched,
            self._tracker.reference_symbols(),
            display_enabled=self._display_enabled,
            detail_symbols=tuple(
                s for s in self._trade_selections.selected if s not in self._paused
            ),
            hot_symbols=hot,
            warm_symbols=warm,
        )
        self._trade_owner.selection_changed()
        self._supervisor.set_plans(plans)
        requested_hot = () if self._hot_policy is None else self._hot_policy.hot_symbols
        for symbol in self._hot_requested:
            if symbol not in requested_hot:
                self._native_events.demoted(symbol, self._clock.monotonic_ns())
        self._hot_requested = requested_hot
        targets = book_targets(self._tracker, watched, self._catalog, self._settings)
        self._sync.set_targets(targets)
        self._books.links = {target.symbol: target.link for target in targets}
        if self._warm_books is not None:
            self._warm_books.set_interest(
                warm_symbols=warm, hot_symbols=hot, at_mono_ns=self._clock.monotonic_ns()
            )
        self._track_candles()

    @property
    def watch_control(self) -> _HubWatchControl | None:
        """Configured actual hub attachment, absent until caller supplies original policy/budget."""
        return self._hot_facade

    def _preflight_hot(self, symbol: str, members: tuple[HotMember, ...]) -> WatchRefused | None:
        record = self._tracker.record(symbol)
        if record is None or not record.is_trading:
            return WatchRefused(symbol, WatchRefusalReason.SOURCE_UNAVAILABLE)
        physical = self._trade_selections.physical_watches(self._tracker.watched)
        pins = tuple(item.symbol for item in members if item.priority <= WatchPriority.PIN_PLAN)
        books = tuple(dict.fromkeys((*physical, *pins)))
        if len(books) > self._settings.book_max_symbols:
            return WatchRefused(symbol, WatchRefusalReason.BOOK_CAPACITY)
        hot = tuple(item.symbol for item in members if item.symbol not in self._paused)
        plans = self._manager.build(
            self._tracker,
            tuple(item for item in books if item not in self._paused),
            self._tracker.reference_symbols(),
            display_enabled=self._display_enabled,
            detail_symbols=tuple(
                item for item in self._trade_selections.selected if item not in self._paused
            ),
            hot_symbols=hot,
            warm_symbols=self._warm_symbols,
        )
        if plans.issues:
            return WatchRefused(symbol, WatchRefusalReason.PLAN_REFUSED)
        return None

    def enroll_hot(
        self, symbol: str, priority: WatchPriority, reason: str, *, owner: str
    ) -> HubWatchLease | WatchRefused:
        if self._tier_mutating:
            raise RuntimeError("tier mutation is already in progress")
        self._tier_mutating = True
        try:
            result = self._enroll_hot(symbol, priority, reason, owner=owner)
            return HubWatchLease(self, result) if isinstance(result, WatchLease) else result
        finally:
            self._tier_mutating = False

    def _enroll_hot(
        self, symbol: str, priority: WatchPriority, reason: str, *, owner: str
    ) -> WatchLease | WatchRefused:
        policy = self._hot_policy
        if policy is None:
            return WatchRefused(symbol, WatchRefusalReason.SOURCE_UNAVAILABLE)
        proposed = policy.prospective(symbol, priority)
        if isinstance(proposed, WatchRefused):
            return proposed
        refused = self._preflight_hot(symbol, proposed)
        if refused is not None:
            return refused
        result = policy.watch(symbol, priority, reason, owner=owner)
        if isinstance(result, WatchLease):
            self._replan()
        return result

    def pin_hot(self, lease: WatchLease, priority: WatchPriority) -> bool | WatchRefused:
        if self._tier_mutating:
            raise RuntimeError("tier mutation is already in progress")
        self._tier_mutating = True
        try:
            return self._pin_hot(lease, priority)
        finally:
            self._tier_mutating = False

    def _pin_hot(self, lease: WatchLease, priority: WatchPriority) -> bool | WatchRefused:
        policy = self._hot_policy
        if policy is None:
            return WatchRefused(lease.symbol, WatchRefusalReason.SOURCE_UNAVAILABLE)
        if not lease.active:
            return False
        refused = self._preflight_hot(lease.symbol, policy.prospective_pin(lease, priority))
        if refused is not None:
            return refused
        changed = policy.pin(lease, priority)
        if changed:
            self._replan()
        return changed

    def unpin_hot(self, lease: WatchLease) -> bool:
        if self._tier_mutating:
            raise RuntimeError("tier mutation is already in progress")
        self._tier_mutating = True
        try:
            return self._unpin_hot(lease)
        finally:
            self._tier_mutating = False

    def _unpin_hot(self, lease: WatchLease) -> bool:
        if self._hot_policy is None:
            raise RuntimeError("hot watch is not configured")
        changed = self._hot_policy.unpin(lease)
        if changed:
            self._replan()
        return changed

    def unwatch_hot(self, lease: WatchLease) -> bool:
        if self._tier_mutating:
            raise RuntimeError("tier mutation is already in progress")
        self._tier_mutating = True
        try:
            return self._unwatch_hot(lease)
        finally:
            self._tier_mutating = False

    def _unwatch_hot(self, lease: WatchLease) -> bool:
        if self._hot_policy is None:
            raise RuntimeError("hot watch is not configured")
        changed = self._hot_policy.unwatch(lease)
        if changed:
            self._replan()
        return changed

    def set_warm_symbols(self, symbols: Sequence[str]) -> None:
        if self._tier_mutating:
            raise RuntimeError("tier mutation is already in progress")
        self._tier_mutating = True
        try:
            self._set_warm_symbols(symbols)
        finally:
            self._tier_mutating = False

    def _set_warm_symbols(self, symbols: Sequence[str]) -> None:
        """Consume the actual P4/Tier-C eligibility producer, never infer the volume floor here."""
        if self._warm_books is None:
            raise RuntimeError("partial-depth settings are not configured")
        names = tuple(dict.fromkeys(symbols))
        for symbol in names:
            record = self._tracker.record(symbol)
            if record is None or not record.is_trading:
                raise ValueError("warm interest requires actual listed TRADING symbols")
        physical = self._trade_selections.physical_watches(self._tracker.watched)
        hot = () if self._hot_policy is None else self._hot_policy.hot_symbols
        pins = () if self._hot_policy is None else self._hot_policy.diff_book_symbols
        books = tuple(dict.fromkeys((*physical, *pins)))
        plans = self._manager.build(
            self._tracker,
            tuple(symbol for symbol in books if symbol not in self._paused),
            self._tracker.reference_symbols(),
            display_enabled=self._display_enabled,
            detail_symbols=tuple(
                symbol for symbol in self._trade_selections.selected if symbol not in self._paused
            ),
            hot_symbols=tuple(symbol for symbol in hot if symbol not in self._paused),
            warm_symbols=tuple(symbol for symbol in names if symbol not in self._paused),
        )
        if plans.issues:
            self._warm_plan_issues = plans.issues
            raise WarmPlanRefusedError(plans.issues)
        self._warm_symbols = names
        self._warm_plan_issues = ()
        self._replan()

    @property
    def warm_plan_issues(self) -> tuple[PlanIssue, ...]:
        """Last warm proposal's actual catalog refusal, not source health or trading authority."""
        return self._warm_plan_issues

    def partial_depth(
        self,
        symbol: str,
        *,
        band_fraction: Decimal,
        contract_size: Decimal | None,
        contract_value: Decimal | None,
    ) -> DepthSample | None:
        """Original partial snapshot arithmetic; no LocalBook or financial authority is invented."""
        warm = self._warm_books
        record = self._tracker.record(symbol)
        if warm is None or record is None or not record.is_trading:
            return None
        current = (
            self._clock_service.offset_snapshot()
            if isinstance(self._clock_service, ClockOffsetSnapshotReader)
            else None
        )
        return warm.read(
            symbol,
            now_mono_ns=self._clock.monotonic_ns(),
            now_utc_ns=self._clock.now_utc_ns(),
            current_clock=current,
            band_fraction=band_fraction,
            contract_size=contract_size,
            contract_value=contract_value,
        )

    def _refresh_warm(self, now: int) -> None:
        provider, interval = self._warm_provider, self._warm_refresh_ns
        if provider is None or interval is None:
            return
        if self._warm_due_ns is not None and now < self._warm_due_ns:
            return
        selected = provider()
        self._warm_due_ns = now + interval
        if selected is not None:
            try:
                self.set_warm_symbols(selected)
            except WarmPlanRefusedError:
                # The typed rejection remains visible through warm_plan_issues. This proposal
                # must not stop the original publisher/supervisor or busy-retry every tick.
                return

    def _track_candles(self) -> None:
        """Keep candles for the watch set (a symbol that left it loses its bars)."""
        store, links = self._candle_store, self._candle_links
        if store is None or links is None:
            return
        wanted: dict[str, str] = {}
        for symbol in self._physical_watched:
            record = self._tracker.record(symbol)
            if record is None:
                continue
            store.track(symbol, record.venue, record.tick_size)
            host = stream_host_for(record.venue, self._settings.coinm_host)
            try:
                wanted[symbol] = ConnectionKey(
                    host, self._catalog.route_for(host, StreamKind.KLINE)
                ).name
            except ValueError:
                continue
        for symbol in store.tracked:
            if symbol not in wanted and symbol not in self._physical_watched:
                store.untrack(symbol)
        links.links = wanted

    def _links_broke(self, link: str, generation: int, symbols: tuple[str, ...]) -> None:
        """Many books of one link broke together: it is the connection's fault, so end it."""
        self._supervisor.restart_link(link, generation, f"{len(symbols)} books broke together")

    def _resubscribe(self, symbol: str) -> bool:
        """Unsubscribe the streams of a watched symbol now and subscribe them again soon.

        Rationed: once a minute per symbol. Returns False when it was not done (the reconciler
        then asks the synchroniser for a resync of the book instead).
        """
        now = self._clock.monotonic_ns()
        last = self._resubscribed_at.get(symbol)
        if symbol not in self._tracker.watched or symbol in self._paused:
            return False
        if last is not None and now - last < RESUBSCRIBE_MIN_INTERVAL_NS:
            return False
        self._paused[symbol] = now + RESUBSCRIBE_PAUSE_NS
        self._resubscribed_at[symbol] = now
        self._native_events.resubscribed(symbol, now)
        self._replan()
        return True

    # -- what the publisher and the keepers read ----------------------------------------------

    def _estimate(self) -> OffsetEstimate | None:
        return self._clock_service.estimate()

    def _exchange_now(self) -> ExchangeNow | None:
        """The exchange time (host clock plus the estimated offset), or None while unusable."""
        estimate = self._estimate()
        if estimate is None or not estimate.usable_for_signing:
            return None
        if estimate.offset_ns is None or estimate.uncertainty_ns is None:
            return None
        host_ms = self._clock.now_utc_ns() // NS_PER_MS
        return ExchangeNow(
            now_ms=host_ms + estimate.offset_ns // NS_PER_MS,
            uncertainty_ms=-(-estimate.uncertainty_ns // NS_PER_MS),
        )

    def _heartbeat_alive(self) -> bool:
        """True while the link that carries the mark price array delivers its canary frames."""
        facts = self._supervisor.link_facts().get(UNIVERSE_MARK_LINK)
        if facts is None:
            return False
        return _is_live_and_flowing(facts, self._clock.monotonic_ns(), self._policy)

    def _resume_pending(self, now_mono_ns: int) -> bool:
        return self._resume.update(self._store.epoch, now_mono_ns, self._repaired_since)

    def _repaired_since(self, since_mono_ns: int) -> bool:
        """True when every link, proof and book has been proven again after ``since_mono_ns``."""
        facts = self._supervisor.link_facts()
        if not self._streaming or not facts:
            return False
        for item in facts.values():
            stamp = item.last_frame_mono_ns
            if item.phase is not LinkPhase.LIVE or stamp is None or stamp < since_mono_ns:
                return False
        for venue in VENUES:
            if self._tracker.listing(venue) is None:
                continue
            proof = self._reconciler.last_success_mono_ns(venue)
            if proof is None or proof < since_mono_ns:
                return False
        return all(state in _BOOK_USABLE for state in self._sync.book_states().values())

    # -- one publisher pass, one maintenance tick ---------------------------------------------

    def _publish(self, result: PassResult) -> None:
        """Send the events of a pass to the subscribers that want them."""
        broker = self._broker
        if not broker.subscriptions:
            return
        now = result.as_of_mono_ns
        if broker.wants_kind(MarketEventKind.VERDICT):
            for symbol in result.changed:
                broker.publish(
                    MarketEvent(
                        kind=MarketEventKind.VERDICT,
                        as_of_mono_ns=now,
                        symbol=symbol,
                        verdict=result.verdicts[symbol],
                    )
                )
        if result.global_changed:
            broker.publish(
                MarketEvent(
                    kind=MarketEventKind.GLOBAL,
                    as_of_mono_ns=now,
                    global_verdict=result.global_verdict,
                )
            )
        tops = broker.wants_kind(MarketEventKind.TOP)
        marks = broker.wants_kind(MarketEventKind.MARK)
        if tops or marks:
            broker.publish_all(
                self._watcher.look(self._store.snapshots(), now, tops=tops, marks=marks)
            )
        if broker.wants_kind(MarketEventKind.HEALTH):
            broker.publish(
                MarketEvent(kind=MarketEventKind.HEALTH, as_of_mono_ns=now, health=self.health())
            )

    def _maintain(self, now: int) -> None:
        """Handle an invalidation the supervisor made; end the pauses of resubscribed symbols."""
        self._refresh_warm(now)
        if self._store.epoch != self._epoch_handled:
            self._clock_sync.invalidate()
            self._epoch_handled = self._store.epoch
            self._after_invalidation(now)
        due = [symbol for symbol, until in self._paused.items() if now >= until]
        for symbol in due:
            del self._paused[symbol]
        if due:
            self._replan()

    def _after_invalidation(self, now: int) -> None:
        """After owner invalidation, update proof/candle/event mirrors only."""
        self._reconciler.reset()
        self._trade_owner.invalidate(now)
        if self._candle_store is not None:
            self._candle_store.request_recheck(self._candle_store.tracked)
        last = self._store.last_invalidation
        reason = "invalidated" if last is None else last.reason
        self._broker.publish(
            MarketEvent(kind=MarketEventKind.INVALIDATED, as_of_mono_ns=now, detail=reason)
        )


def _positive_seconds(value: object) -> float:
    """``value`` as a positive finite number of seconds (a bool is not a number here)."""
    if (
        isinstance(value, bool)
        or not isinstance(value, int | float)
        or not math.isfinite(value)
        or value <= 0
    ):
        raise ValueError("within_s must be a positive finite number of seconds")
    return float(value)


def _plain(
    run: Callable[[], Coroutine[Any, Any, None]],
) -> Callable[[asyncio.Event], Coroutine[Any, Any, None]]:
    """A job that ignores the stop event (it ends when it is cancelled)."""

    async def job(stop: asyncio.Event) -> None:
        """Run the wrapped job; the stop event is not its business."""
        del stop
        await run()

    return job


def _always(request: SnapshotRequest) -> bool:
    """The ``wanted`` check of an on-demand snapshot: nobody withdraws it."""
    del request
    return True


def _is_live_and_flowing(facts: ConnectionFacts, now_mono_ns: int, policy: QualityPolicy) -> bool:
    """True when a link is LIVE and its canary frame is no older than ``data.conn_silence_ms``."""
    stamp = facts.last_frame_mono_ns
    if facts.phase is not LinkPhase.LIVE or stamp is None:
        return False
    return now_mono_ns - stamp <= policy.conn_silence_ms * NS_PER_MS


# SHIM-UNTIL-S17: execution_bootstrap (S14) calls this holder's fields.
@dataclass(frozen=True, slots=True, eq=False)
class NativePaperHubReads:
    """The public readers of one Hub and its tracker, as the paper service calls them."""

    clock: Clock
    tracker: UniverseTracker
    listing: Callable[[MarketHub, ContractVenue], Listing | None]
    wait_until_ready: Callable[[MarketHub, float], Awaitable[Readiness]]
    admission: Callable[[UniverseTracker, ContractRecord, int], Admission]
    listing_age_ns: Callable[[UniverseTracker, ContractVenue, int], int | None]
    listing_max_age_ns: Callable[[UniverseTracker], int]


def _listing_max_age_ns(tracker: UniverseTracker) -> int:
    return tracker.listing_max_age_ns


# SHIM-UNTIL-S17: the paper service operations capsule (S14) still carries this holder.
def _require_native_paper_hub_reads(hub: MarketHub) -> NativePaperHubReads:
    """The public readers of ``hub``; plain forwarding to its own methods and tracker."""
    return NativePaperHubReads(
        hub._clock,  # noqa: SLF001 - same-module Hub fields
        hub._tracker,  # noqa: SLF001 - same-module Hub fields
        MarketHub.listing,
        MarketHub.wait_until_ready,
        UniverseTracker.admission,
        UniverseTracker.listing_age_ns,
        _listing_max_age_ns,
    )
