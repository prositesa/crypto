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
import sys
from collections.abc import Awaitable, Callable, Collection, Coroutine, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from types import (
    CellType,
    CodeType,
    FunctionType,
    GetSetDescriptorType,
    MappingProxyType,
    MemberDescriptorType,
    MethodType,
    ModuleType,
)
from typing import TYPE_CHECKING, Any, Final, Self, cast
from weakref import ReferenceType, WeakKeyDictionary, ref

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
from trader.marketdata.subscriptions import ConnectionKey, SubscriptionManager
from trader.marketdata.supervisor import (
    ConnectionSupervisor,
    LinkListener,
    LinkStatus,
    SupervisorConfig,
    SupervisorParts,
)
from trader.marketdata.universe import (
    ReferenceSymbols,
    UniverseTracker,
    UniverseUpdate,
    WatchResult,
)
from trader_domain.clock import NS_PER_MS, NS_PER_S, Clock, OffsetEstimate
from trader_domain.clock_service import OwnedClockService
from trader_domain.contract_family import ContractRecord, ContractVenue, parse_symbol_status
from trader_domain.exchange_models import SymbolStatus
from trader_domain.market_models import (
    HubQuoteStatistics24hRead,
    Listing,
    QuoteStatistics24hObservation,
    StreamHost,
    StreamKind,
    UsdMQuoteStatistics24h,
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
from trader_domain.stream_seam import StreamTransport

RESTART_DELAY_NS: Final = 5 * NS_PER_S
"""Engineering bound, no document id: a job of the session that crashed is restarted after this."""

STOP_WAIT_S: Final = 40
"""Engineering bound, no document id: the real-time bound of ``stop``. The supervisor needs at most
three rounds of ten seconds; the jobs end the moment they are cancelled."""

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

    def __post_init__(self) -> None:
        """Refuse a configuration that could never connect."""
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
        self._clock_service = parts.clock_service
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
        self._rest, self._stats, self._statistics_origin = (
            parts.rest,
            parts.stats,
            None
            if parts.stats is None
            else _new_quote_statistics_origin(self, parts.stats, parts.clock),
        )
        catalog, depth_speed_ms = parts.catalog, settings.depth_speed_ms
        self._sync = BookSynchroniser(
            parts.clock,
            self._store,
            settings,
            policy,
            depth_stream_of=lambda symbol: catalog.build_depth(symbol, depth_speed_ms),
        )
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
        self._broker = EventBroker()
        self._watcher = SnapshotWatcher()
        self._session = MarketSession(self._jobs(), self._stop_streams, parts.clock, parts.waiter)
        self._streaming = False
        self._first_listing_ns: int | None = None
        self._auto_watch = True
        self._watch_report: WatchResult | None = None
        self._paused: dict[str, int] = {}
        self._resubscribed_at: dict[str, int] = {}
        self._epoch_handled = 0
        self._starts = 0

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

    if TYPE_CHECKING:

        async def quote_statistics_24h_snapshot(self, symbol: str) -> HubQuoteStatistics24hRead: ...

    if TYPE_CHECKING:

        def _quote_statistics_24h_metadata(self) -> tuple[object, ...] | None: ...

    if TYPE_CHECKING:

        def _validate_quote_statistics_24h_read(
            self, reading: HubQuoteStatistics24hRead
        ) -> None: ...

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
        """Give the supervisor the plans and the synchroniser the books for the watch set."""
        watched = tuple(s for s in self._tracker.watched if s not in self._paused)
        self._supervisor.set_plans(
            self._manager.build(self._tracker, watched, self._tracker.reference_symbols())
        )
        targets = book_targets(self._tracker, watched, self._catalog, self._settings)
        self._sync.set_targets(targets)
        self._books.links = {target.symbol: target.link for target in targets}
        self._track_candles()

    def _track_candles(self) -> None:
        """Keep candles for the watch set (a symbol that left it loses its bars)."""
        store, links = self._candle_store, self._candle_links
        if store is None or links is None:
            return
        wanted: dict[str, str] = {}
        for symbol in self._tracker.watched:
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
            if symbol not in wanted and symbol not in self._tracker.watched:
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


# Fixed defining public-read capsule, separate from any financial or send issuer.
from trader_domain.contract_family import ContractRecord as _PaperReadRecord  # noqa: E402 -- EOF-only typed metadata cofactor keeps the original module byte prefix.
from trader_domain.market_quality import Admission as _PaperReadAdmission  # noqa: E402 -- Same finite read-only defining completion.


@dataclass(frozen=True, slots=True, eq=False)
class NativePaperHubReads:
    clock: Clock
    tracker: UniverseTracker
    listing: Callable[[MarketHub, ContractVenue], Listing | None]
    wait_until_ready: Callable[[MarketHub, float], Awaitable[Readiness]]
    admission: Callable[[UniverseTracker, _PaperReadRecord, int], _PaperReadAdmission]
    listing_age_ns: Callable[[UniverseTracker, ContractVenue, int], int | None]
    listing_max_age_ns: Callable[[UniverseTracker], int]


class _NativePaperHubReadCompletion:
    __slots__ = ()


def _bind_native_paper_hub_reads(
    hub: MarketHub,
    tracker: UniverseTracker,
    clock: Clock,
    current: Callable[[MarketHub], UniverseTracker],
    originals: tuple[
        Callable[[MarketHub, ContractVenue], Listing | None],
        Callable[[MarketHub, float], Awaitable[Readiness]],
        Callable[[UniverseTracker, _PaperReadRecord, int], _PaperReadAdmission],
        Callable[[UniverseTracker, ContractVenue, int], int | None],
        Callable[[UniverseTracker], int],
    ],
) -> NativePaperHubReads:
    """Fixed linked DATA readers; only the defining completion calls this helper."""
    from types import FunctionType  # noqa: PLC0415 -- Closed private callback Code before use.

    if type(current) is not FunctionType:
        raise RuntimeError("PAPER_HUB_ORIGINAL_READS_REQUIRED")
    current_role = (current.__code__, current.__globals__, current.__closure__)
    original_listing, original_wait, original_admission, original_age, original_max_age = originals

    def linked(receiver: MarketHub) -> None:
        if (
            receiver is not hub
            or current.__code__ is not current_role[0]
            or current.__globals__ is not current_role[1]
            or current.__closure__ is not current_role[2]
            or current(hub) is not tracker
        ):
            raise RuntimeError("PAPER_HUB_ORIGINAL_READS_REQUIRED")

    def linked_tracker(receiver: UniverseTracker) -> None:
        if receiver is not tracker:
            raise RuntimeError("PAPER_HUB_ORIGINAL_READS_REQUIRED")
        linked(hub)

    def read_listing(receiver: MarketHub, venue: ContractVenue) -> Listing | None:
        linked(receiver)
        return original_listing(receiver, venue)

    async def read_wait(receiver: MarketHub, within_s: float) -> Readiness:
        linked(receiver)
        result = await original_wait(receiver, within_s)
        linked(receiver)
        return result

    def read_admission(
        receiver: UniverseTracker, record: _PaperReadRecord, now: int
    ) -> _PaperReadAdmission:
        linked_tracker(receiver)
        return original_admission(receiver, record, now)

    def read_age(receiver: UniverseTracker, venue: ContractVenue, now: int) -> int | None:
        linked_tracker(receiver)
        return original_age(receiver, venue, now)

    def read_max_age(receiver: UniverseTracker) -> int:
        linked_tracker(receiver)
        return original_max_age(receiver)

    return NativePaperHubReads(
        clock, tracker, read_listing, read_wait, read_admission, read_age, read_max_age
    )


def _native_paper_hub_operation_owner(
    raw: dict[str, Any], owner: object, storage: object
) -> object | None:
    from types import GetSetDescriptorType  # noqa: PLC0415 -- Fixed original storage, never a supplied getter.

    operation = raw.get("_source_operations")
    if type(operation) is not _SourceOperations or type(storage) is not GetSetDescriptorType:
        return None
    values = storage.__get__(operation, _SourceOperations)
    if type(values) is not dict or values.get("_owner") is not owner:
        return None
    return values.get("_sink")


def _paper_hub_origin(operation: str) -> tuple[object, ...]:
    import sys  # noqa: PLC0415 -- Fixed own-package defining origin only.
    from types import FunctionType, ModuleType  # noqa: PLC0415 -- Builtin types before module fields.
    from typing import cast  # noqa: PLC0415 -- Typed fixed metadata after original guards.

    from trader import marketdata as parent  # noqa: PLC0415 -- Same-package lower origin; no Core backedge.

    if type(parent) is not ModuleType or sys.modules.get("trader.marketdata") is not parent:
        raise RuntimeError("PAPER_READ_DEFINING_ORIGIN_REQUIRED")
    home = vars(parent)
    rows = home.get("_NATIVE_PAPER_READ_ORIGIN_OPERATIONS")
    definitions = home.get("_NATIVE_PAPER_READ_ORIGIN_DEFINITIONS")
    if type(rows) is not tuple or type(definitions) is not tuple:
        raise RuntimeError("PAPER_READ_DEFINING_ORIGIN_REQUIRED")
    expected = {
        "_declare_native_paper_universe_read_origin",
        "_declare_native_paper_hub_read_origin",
        "_require_native_paper_universe_read_origin",
        "_require_native_paper_hub_read_origin",
    }
    operations: dict[str, FunctionType] = {}
    helpers = set()
    absent = object()
    for table, exported in ((rows, True), (definitions, False)):
        for row in table:
            if (
                type(row) is not tuple
                or len(row) != len(("name", "role"))
                or type(row[0]) is not str
            ):
                raise RuntimeError("PAPER_READ_DEFINING_ORIGIN_REQUIRED")
            name, role = row
            if type(role) is not tuple or len(role) != len(
                (
                    "function",
                    "code",
                    "namespace",
                    "cells",
                    "values",
                    "defaults",
                    "kwdefaults",
                    "kwitems",
                )
            ):
                raise RuntimeError("PAPER_READ_DEFINING_ORIGIN_REQUIRED")
            fn, code, namespace, cells, values, defaults, kwdefaults, kwitems = role
            if (
                type(fn) is not FunctionType
                or fn.__code__ is not code
                or fn.__globals__ is not namespace
                or namespace is not home
                or fn.__closure__ is not cells
                or type(values) is not tuple
                or len(fn.__closure__ or ()) != len(values)
                or any(
                    c.cell_contents is not v
                    for c, v in zip(fn.__closure__ or (), values, strict=True)
                )
                or fn.__defaults__ is not defaults
                or fn.__kwdefaults__ is not kwdefaults
                or type(kwitems) is not tuple
                or len(fn.__kwdefaults__ or {}) != len(kwitems)
                or any((fn.__kwdefaults__ or {}).get(n, absent) is not v for n, v in kwitems)
                or home.get(name) is not fn
            ):
                raise RuntimeError("PAPER_READ_DEFINING_ORIGIN_REQUIRED")
            if exported:
                if name in operations:
                    raise RuntimeError("PAPER_READ_DEFINING_ORIGIN_REQUIRED")
                operations[name] = cast("FunctionType", fn)
            else:
                if name in helpers:
                    raise RuntimeError("PAPER_READ_DEFINING_ORIGIN_REQUIRED")
                helpers.add(name)
    if operations.keys() != expected or helpers != {
        "_paper_read_function_role",
        "_paper_read_check_role",
        "_paper_read_parent_current",
        "_paper_read_declare",
        "_paper_read_require",
    }:
        raise RuntimeError("PAPER_READ_DEFINING_ORIGIN_REQUIRED")
    return cast("tuple[object, ...]", operations[operation]())


def _paper_hub_universe_originals() -> tuple[tuple[object, ...], object, Any, Any]:
    origin = _paper_hub_origin("_require_native_paper_universe_read_origin")
    role = origin[8]
    if type(role) is not tuple:
        raise RuntimeError("PAPER_READ_DEFINING_ORIGIN_REQUIRED")
    return origin, origin[6], role[0], origin[2]


def _paper_hub_view_current(raw: dict[str, Any], metadata: tuple[Any, ...]) -> None:
    view_kind, view_storage, store_kind, store_storage, quality_kind, verdict_slot, maximum = (
        metadata
    )
    view = raw.get("_view")
    if type(view) is not view_kind:
        raise RuntimeError("PAPER_HUB_ORIGINAL_READS_REQUIRED")
    values = view_storage.__get__(view, view_kind)
    if (
        type(values) is not dict
        or any(type(name) is not str for name in values)
        or any(name in values for name in ("symbol", "verdict", "__getattribute__", "__getattr__"))
        or values.get("_store") is not raw.get("_store")
        or values.get("_clock") is not raw.get("_clock")
        or values.get("_verdict_max_age_ns") is not maximum
    ):
        raise RuntimeError("PAPER_HUB_ORIGINAL_READS_REQUIRED")
    store = values["_store"]
    if type(store) is not store_kind:
        raise RuntimeError("PAPER_HUB_ORIGINAL_READS_REQUIRED")
    stored = store_storage.__get__(store, store_kind)
    if (
        type(stored) is not dict
        or any(type(name) is not str for name in stored)
        or any(name in stored for name in ("snapshot", "record", "stored_verdict"))
        or type(stored.get("_records")) is not dict
        or type(stored.get("_snapshots")) is not dict
        or type(stored.get("_quality")) is not quality_kind
        or type(verdict_slot.__get__(stored["_quality"], quality_kind)) is not MappingProxyType
    ):
        raise RuntimeError("PAPER_HUB_ORIGINAL_READS_REQUIRED")


def _paper_hub_view_definition() -> tuple[Any, ...]:

    parent_home = vars(sys.modules["trader.marketdata"])
    checker_role = next(
        (
            role
            for name, role in parent_home["_NATIVE_PAPER_READ_ORIGIN_DEFINITIONS"]
            if name == "_paper_read_check_role"
        )
    )
    checker = checker_role[0]
    if type(checker) is not FunctionType:
        raise RuntimeError("PAPER_HUB_ORIGINAL_READS_REQUIRED")
    checker_operands = _quote_statistics_operands((checker,))
    original_error = RuntimeError
    view_kind, store_kind = (MarketViewImpl, MarketStateStore)
    if type(view_kind) is not type or type(store_kind) is not type:
        raise RuntimeError("PAPER_HUB_ORIGINAL_READS_REQUIRED")
    view_storage = vars(view_kind)["__dict__"]
    store_storage = vars(store_kind)["__dict__"]
    initializer = vars(view_kind)["__init__"]
    if type(initializer) is not FunctionType or type(initializer.__kwdefaults__) is not dict:
        raise RuntimeError("PAPER_HUB_ORIGINAL_READS_REQUIRED")
    state_home = initializer.__globals__
    quality_kind = state_home["_PublishedQuality"]
    if type(quality_kind) is not type:
        raise RuntimeError("PAPER_HUB_ORIGINAL_READS_REQUIRED")
    verdict_slot = vars(quality_kind)["verdicts"]
    view_descriptor = vars(MarketHub)["view"]
    if (
        type(view_descriptor) is not property
        or type(view_descriptor.fget) is not FunctionType
        or type(view_storage) is not GetSetDescriptorType
        or (type(store_storage) is not GetSetDescriptorType)
        or (type(verdict_slot) is not MemberDescriptorType)
        or (verdict_slot.__objclass__ is not quality_kind)
    ):
        raise RuntimeError("PAPER_HUB_ORIGINAL_READS_REQUIRED")
    view_metadata = (
        view_kind,
        view_storage,
        store_kind,
        store_storage,
        quality_kind,
        verdict_slot,
        initializer.__kwdefaults__["verdict_max_age_ns"],
    )
    view_getter, view_check = (view_descriptor.fget, _paper_hub_view_current)
    view_operands = _quote_statistics_operands((view_check,))
    return (
        view_kind,
        store_kind,
        checker,
        checker_role,
        checker_operands,
        original_error,
        view_metadata,
        view_getter,
        view_check,
        view_operands,
    )


def _paper_hub_require_builder(
    captured: tuple[Any, ...],
) -> Callable[[object, MarketHub], NativePaperHubReads]:
    (
        binder,
        cast,
        checker,
        checker_operands,
        checker_role,
        current,
        current_role,
        kind,
        listing,
        original,
        original_error,
        storage,
        universe_completion,
        universe_require,
        wait,
    ) = captured

    def require(candidate: object, hub: MarketHub) -> NativePaperHubReads:
        # The original private completed identity is checked before reading it.
        if (
            candidate is not original
            or checker is not checker_role[0]
            or checker.__code__ is not checker_role[1]
            or checker.__globals__ is not checker_role[2]
            or checker.__closure__ is not checker_role[3]
            or checker.__closure__ is not None
            or checker.__defaults__ is not checker_role[5]
            or checker.__kwdefaults__ is not checker_role[6]
        ):
            raise RuntimeError("PAPER_HUB_ORIGINAL_READS_REQUIRED")
        for scope, builtin, name, present, value in checker_operands:
            if (name in scope) is not present or (
                scope.get(name) is not value if present else builtin.get(name) is not value
            ):
                raise original_error("PAPER_HUB_ORIGINAL_READS_REQUIRED")
        checker(current_role)
        tracker = current(hub)
        universe = universe_require(universe_completion, tracker)
        original_listing = cast("Callable[[MarketHub, ContractVenue], Listing | None]", listing)
        original_wait = cast("Callable[[MarketHub, float], Awaitable[Readiness]]", wait)
        original_admission = cast(
            "Callable[[UniverseTracker, _PaperReadRecord, int], _PaperReadAdmission]",
            universe.admission,
        )
        original_age = cast(
            "Callable[[UniverseTracker, ContractVenue, int], int | None]", universe.listing_age_ns
        )
        original_max_age = cast("Callable[[UniverseTracker], int]", universe.listing_max_age_ns)

        return binder(
            hub,
            tracker,
            cast("Clock", storage.__get__(hub, kind)["_clock"]),
            current,
            (original_listing, original_wait, original_admission, original_age, original_max_age),
        )

    return require


def _close_native_paper_hub_reads(
    builders: tuple[Any, Any] = (_paper_hub_view_definition, _paper_hub_require_builder),
) -> Callable[[], tuple[object, Callable[[object, MarketHub], NativePaperHubReads]]]:
    view_definition, require_builder = builders

    def _complete_native_paper_hub_reads() -> tuple[
        object, Callable[[object, MarketHub], NativePaperHubReads]
    ]:
        from types import FunctionType, GetSetDescriptorType  # noqa: PLC0415 -- Defining EOF completion only.
        from typing import cast  # noqa: PLC0415 -- Typed finite originals after defining identity checks.

        namespace = globals()
        kind, holder, completion_kind = (
            MarketHub,
            NativePaperHubReads,
            _NativePaperHubReadCompletion,
        )
        absent = object()
        images = tuple(
            (owner, owner.__mro__, tuple(vars(owner).items()))
            for owner in (kind, holder, completion_kind, _SourceOperations)
        )
        storage = vars(kind)["__dict__"]
        operation_storage = vars(_SourceOperations)["__dict__"]
        if (
            type(storage) is not GetSetDescriptorType
            or type(operation_storage) is not GetSetDescriptorType
        ):
            raise RuntimeError("PAPER_HUB_ORIGINAL_READS_REQUIRED")
        listing, wait = vars(kind)["listing"], vars(kind)["wait_until_ready"]
        universe_origin, universe_completion, universe_require, universe_namespace = (
            _paper_hub_universe_originals()
        )
        # The parent sealed State before any external State/consumer import returned.
        # Its original check above precedes these class/descriptor namespace reads.
        (
            view_kind,
            store_kind,
            checker,
            checker_role,
            checker_operands,
            original_error,
            view_metadata,
            view_getter,
            view_check,
            view_operands,
        ) = view_definition()
        binder = _bind_native_paper_hub_reads
        operation_owner = _native_paper_hub_operation_owner
        functions = (
            listing,
            wait,
            view_getter,
            view_check,
            universe_require,
            binder,
            operation_owner,
            _paper_hub_origin,
            _paper_hub_universe_originals,
            *(fn for fn in vars(holder).values() if type(fn) is FunctionType),
        )
        roles = tuple(
            (
                fn,
                fn.__code__,
                fn.__globals__,
                fn.__closure__,
                tuple(c.cell_contents for c in fn.__closure__ or ()),
                fn.__defaults__,
                fn.__kwdefaults__,
                tuple((fn.__kwdefaults__ or {}).items()),
            )
            for fn in functions
            if type(fn) is FunctionType
        )
        if len(roles) != len(functions):
            raise RuntimeError("PAPER_HUB_ORIGINAL_READS_REQUIRED")
        original = completion_kind()
        bindings = (
            ("MarketHub", kind),
            ("MarketViewImpl", view_kind),
            ("MarketStateStore", store_kind),
            ("_paper_hub_view_current", view_check),
            ("MappingProxyType", MappingProxyType),
            ("NativePaperHubReads", holder),
            ("_NativePaperHubReadCompletion", completion_kind),
            ("_bind_native_paper_hub_reads", binder),
            ("_native_paper_hub_operation_owner", operation_owner),
            ("UniverseTracker", UniverseTracker),
            ("_SourceOperations", _SourceOperations),
            ("_paper_hub_origin", _paper_hub_origin),
            ("_paper_hub_universe_originals", _paper_hub_universe_originals),
        )

        def current(hub: MarketHub) -> UniverseTracker:
            if any((namespace.get(name) is not value for name, value in bindings)):
                raise RuntimeError("PAPER_HUB_ORIGINAL_READS_REQUIRED")
            if any(
                (
                    len(owner.__mro__) != len(mro)
                    or any((a is not b for a, b in zip(owner.__mro__, mro, strict=True)))
                    or len(vars(owner)) != len(image)
                    or any((vars(owner).get(name, absent) is not value for name, value in image))
                    for owner, mro, image in images
                )
            ):
                raise RuntimeError("PAPER_HUB_ORIGINAL_READS_REQUIRED")
            if (
                type(hub) is not kind
                or _paper_hub_origin("_require_native_paper_universe_read_origin")
                is not universe_origin
                or universe_namespace.get("_NATIVE_PAPER_UNIVERSE_READ_COMPLETION")
                is not universe_completion
                or (
                    universe_namespace.get("_require_native_paper_universe_reads")
                    is not universe_require
                )
                or any(
                    (
                        fn.__code__ is not code
                        or fn.__globals__ is not ns
                        or fn.__closure__ is not cells
                        or (fn.__defaults__ is not defaults)
                        or (fn.__kwdefaults__ is not kwdefaults)
                        or any((type(name) is not str for name in fn.__kwdefaults__ or {}))
                        or (len(fn.__kwdefaults__ or {}) != len(kwitems))
                        or any(
                            (
                                (fn.__kwdefaults__ or {}).get(name) is not value
                                for name, value in kwitems
                            )
                        )
                        or (len(fn.__closure__ or ()) != len(values))
                        or any(
                            (
                                c.cell_contents is not value
                                for c, value in zip(fn.__closure__ or (), values, strict=True)
                            )
                        )
                        for fn, code, ns, cells, values, defaults, kwdefaults, kwitems in roles
                    )
                )
                or any(
                    (
                        (name in scope) is not present
                        or (
                            scope.get(name) is not value
                            if present
                            else builtin.get(name) is not value
                        )
                        for scope, builtin, name, present, value in view_operands
                    )
                )
            ):
                raise RuntimeError("PAPER_HUB_ORIGINAL_READS_REQUIRED")
            raw = storage.__get__(hub, kind)
            if type(raw) is not dict or any(
                name in raw for name in ("listing", "wait_until_ready")
            ):
                raise RuntimeError("PAPER_HUB_ORIGINAL_READS_REQUIRED")
            view_check(raw, view_metadata)
            tracker, sink = (raw.get("_tracker"), operation_owner(raw, hub, operation_storage))
            if sink is None:
                raise RuntimeError("PAPER_HUB_ORIGINAL_READS_REQUIRED")
            universe_require(universe_completion, cast("UniverseTracker", tracker))
            tracker_storage = vars(UniverseTracker)["__dict__"]
            tracker_raw = tracker_storage.__get__(tracker, UniverseTracker)
            if (
                tracker_raw.get("_settings") is not raw.get("_settings")
                or operation_owner(tracker_raw, tracker, operation_storage) is not sink
            ):
                raise RuntimeError("PAPER_HUB_ORIGINAL_READS_REQUIRED")
            return cast("UniverseTracker", tracker)

        current_role = (
            current,
            current.__code__,
            current.__globals__,
            current.__closure__,
            tuple(c.cell_contents for c in current.__closure__ or ()),
            current.__defaults__,
            current.__kwdefaults__,
            tuple((current.__kwdefaults__ or {}).items()),
        )

        require = require_builder(
            (
                binder,
                cast,
                checker,
                checker_operands,
                checker_role,
                current,
                current_role,
                kind,
                listing,
                original,
                original_error,
                storage,
                universe_completion,
                universe_require,
                wait,
            )
        )

        return original, require

    return _complete_native_paper_hub_reads


_complete_native_paper_hub_reads = _close_native_paper_hub_reads()
del _close_native_paper_hub_reads, _paper_hub_view_definition, _paper_hub_require_builder


_StatisticsFunction = tuple[
    FunctionType, CodeType, object, tuple[CellType, ...] | None, tuple[object, ...], object, object
]
_StatisticsLinks = tuple[tuple[str, bool, object], ...]
_StatisticsCompanion = tuple[object, type, tuple[type, ...], _StatisticsLinks]
_StatisticsObject = tuple[
    object,
    type,
    tuple[type, ...],
    tuple[tuple[type, tuple[tuple[str, object], ...]], ...],
    tuple[_StatisticsFunction, ...],
    _StatisticsLinks,
    tuple[tuple[dict[str, object], dict[str, object], str, bool, object], ...],
    tuple[_StatisticsCompanion, ...],
]


def _quote_statistics_storage(value: object) -> dict[str, Any]:
    """Read only native instance storage, including a valid slots-only supplier."""
    kind = type(value)
    own: dict[str, Any] = {}
    for base in kind.__mro__:
        for name, descriptor in vars(base).items():
            if name == "__dict__" and type(descriptor) is GetSetDescriptorType:
                actual = descriptor.__get__(value, kind)
                if type(actual) is not dict:
                    raise MarketRestError(
                        MarketRestFault.UNREADABLE, "24h statistics storage changed"
                    )
                own.update(actual)
            elif type(descriptor) is MemberDescriptorType:
                try:
                    own.setdefault(name, descriptor.__get__(value, kind))
                except AttributeError:
                    continue
    return own


def _quote_statistics_links(own: dict[str, Any]) -> _StatisticsLinks:
    names = {
        "_client",
        "_clock",
        "_budgets",
        "_exchange_now",
        "_source_operations",
        *(name for name, value in own.items() if callable(value)),
    }
    return tuple((name, name in own, own.get(name)) for name in sorted(names))


def _quote_statistics_functions(
    value: object,
    layouts: tuple[tuple[type, tuple[tuple[str, object], ...]], ...],
    own: dict[str, Any],
) -> tuple[FunctionType, ...]:
    found: list[FunctionType] = []
    for candidate in (
        value,
        *own.values(),
        *(item for _base, rows in layouts for _name, item in rows),
    ):
        if type(candidate) is FunctionType:
            found.append(candidate)
        elif type(candidate) is MethodType:
            underlying = candidate.__func__
            if type(underlying) is FunctionType:
                found.append(underlying)
        elif type(candidate) is property:
            found.extend(
                fn
                for fn in (candidate.fget, candidate.fset, candidate.fdel)
                if type(fn) is FunctionType
            )
        elif type(candidate) in (staticmethod, classmethod):
            function = candidate.__func__
            if type(function) is FunctionType:
                found.append(function)
    return tuple(found)


def _quote_statistics_function_images(
    functions: tuple[FunctionType, ...],
) -> tuple[_StatisticsFunction, ...]:
    return tuple(
        (
            fn,
            fn.__code__,
            fn.__globals__,
            fn.__closure__,
            tuple(cell.cell_contents for cell in fn.__closure__ or ()),
            fn.__defaults__,
            fn.__kwdefaults__,
        )
        for fn in functions
    )


def _quote_statistics_operands(
    functions: tuple[FunctionType, ...],
) -> tuple[tuple[dict[str, object], dict[str, object], str, bool, object], ...]:
    return tuple(
        (
            fn.__globals__,
            fn.__builtins__,
            name,
            name in fn.__globals__,
            fn.__globals__.get(name) if name in fn.__globals__ else fn.__builtins__.get(name),
        )
        for fn in functions
        for name in fn.__code__.co_names
    ) + tuple(
        (vars(module), fn.__builtins__, name, True, vars(module)[name])
        for fn in functions
        for module in (fn.__globals__.get(alias) for alias in fn.__code__.co_names)
        if type(module) is ModuleType
        for name in fn.__code__.co_names
        if name in vars(module)
    )


def _quote_statistics_object_current(snapshot: _StatisticsObject) -> None:
    value, kind, lineage, layouts, functions, links, operands, companions = snapshot
    if type(value) is not kind or kind.__mro__ is not lineage:
        raise MarketRestError(MarketRestFault.UNREADABLE, "24h statistics supplier kind changed")
    for base, layout in layouts:
        current = vars(base)
        if len(current) != len(layout) or any(
            current.get(name) is not item for name, item in layout
        ):
            raise MarketRestError(
                MarketRestFault.UNREADABLE, "24h statistics supplier layout changed"
            )
    for fn, code, scope, closure, cells, defaults, keywords in functions:
        if (
            fn.__code__ is not code
            or fn.__globals__ is not scope
            or fn.__closure__ is not closure
            or fn.__defaults__ is not defaults
            or fn.__kwdefaults__ is not keywords
            or any(
                cell.cell_contents is not item
                for cell, item in zip(closure or (), cells, strict=True)
            )
        ):
            raise MarketRestError(
                MarketRestFault.UNREADABLE, "24h statistics supplier Code changed"
            )
    if any(
        (name in home) is not present
        or (home.get(name) is not item if present else builtin.get(name) is not item)
        for home, builtin, name, present, item in operands
    ):
        raise MarketRestError(
            MarketRestFault.UNREADABLE, "24h statistics callback operands changed"
        )
    for subject, subject_kind, subject_mro, fixed_links in (
        (value, kind, lineage, links),
        *companions,
    ):
        if type(subject) is not subject_kind or subject_kind.__mro__ is not subject_mro:
            raise MarketRestError(
                MarketRestFault.UNREADABLE, "24h statistics retained callback changed"
            )
        own = _quote_statistics_storage(subject)
        actual_links = _quote_statistics_links(own)
        if len(actual_links) != len(fixed_links) or any(
            name != expected_name or present is not expected_present or item is not expected_item
            for (name, present, item), (expected_name, expected_present, expected_item) in zip(
                actual_links, fixed_links, strict=True
            )
        ):
            raise MarketRestError(
                MarketRestFault.UNREADABLE, "24h statistics supplier links changed"
            )


def _quote_statistics_capture(
    value: object, method: str, *, bound: bool
) -> tuple[_StatisticsObject, object]:
    kind, lineage = type(value), type(value).__mro__
    layouts = tuple((base, tuple(vars(base).items())) for base in lineage)
    own = _quote_statistics_storage(value)
    functions = _quote_statistics_functions(value, layouts, own)
    snapshot: _StatisticsObject = (
        value,
        kind,
        lineage,
        layouts,
        _quote_statistics_function_images(functions),
        _quote_statistics_links(own),
        _quote_statistics_operands(functions),
        (),
    )
    _quote_statistics_object_current(snapshot)
    if not bound:
        operation = next(
            (dict(rows)[method] for _base, rows in layouts if method in dict(rows)), None
        )
        if type(operation) is not FunctionType or method in own:
            raise MarketRestError(
                MarketRestFault.UNREADABLE, "24h statistics original callback required"
            )
        return snapshot, operation
    # Getter/class/slot metadata has been checked before this one configured lookup.
    callback = getattr(value, method)
    if not callable(callback):
        raise MarketRestError(
            MarketRestFault.UNREADABLE, "24h statistics Clock callback unavailable"
        )
    # Native method objects may bind an arbitrary callable, not only a Python function.
    # Follow only their readonly __func__ chain and use the same finite supplier snapshot.
    subjects: list[object] = [callback]
    subject: object = callback
    while type(subject) is MethodType:
        subject = subject.__func__
        subjects.append(subject)
    callback_layouts: list[tuple[type, tuple[tuple[str, object], ...]]] = []
    callback_functions: list[FunctionType] = []
    companions: list[_StatisticsCompanion] = []
    for subject in subjects:
        subject_kind, subject_mro = type(subject), type(subject).__mro__
        subject_layouts = tuple((base, tuple(vars(base).items())) for base in subject_mro)
        subject_own = _quote_statistics_storage(subject)
        callback_layouts.extend(subject_layouts)
        callback_functions.extend(
            _quote_statistics_functions(subject, subject_layouts, subject_own)
        )
        companions.append(
            (subject, subject_kind, subject_mro, _quote_statistics_links(subject_own))
        )
    all_functions = (*functions, *callback_functions)
    snapshot = (
        value,
        kind,
        lineage,
        (*layouts, *callback_layouts),
        _quote_statistics_function_images(all_functions),
        _quote_statistics_links(own),
        _quote_statistics_operands(all_functions),
        tuple(companions),
    )
    _quote_statistics_object_current(snapshot)
    return snapshot, callback


def _quote_statistics_object(value: object, method: str) -> tuple[_StatisticsObject, FunctionType]:
    snapshot, operation = _quote_statistics_capture(value, method, bound=False)
    if type(operation) is not FunctionType:
        raise MarketRestError(
            MarketRestFault.UNREADABLE, "24h statistics original callback required"
        )
    return snapshot, operation


def _quote_statistics_clock(value: Clock) -> tuple[_StatisticsObject, Callable[[], int]]:
    snapshot, operation = _quote_statistics_capture(value, "monotonic_ns", bound=True)
    if not callable(operation):
        raise MarketRestError(
            MarketRestFault.UNREADABLE, "24h statistics Clock callback unavailable"
        )
    monotonic: Callable[[], int] = operation
    return snapshot, monotonic


def _quote_statistics_function_current(
    function: FunctionType, expected: _StatisticsFunction
) -> bool:
    """Finite function metadata only: no global names, closures or delegated callbacks."""
    if (
        function is not expected[0]
        or function.__code__ is not expected[1]
        or function.__globals__ is not expected[2]
        or (function.__closure__ is not expected[3])
        or (function.__defaults__ is not expected[5])
        or (function.__kwdefaults__ is not expected[6])
    ):
        return False
    closure, contents = (function.__closure__, expected[4])
    if closure is not None:
        while closure:
            if closure[0].cell_contents is not contents[0]:
                return False
            closure, contents = (closure[1:], contents[1:])
    return True


_declared_quote_statistics_verifier = _quote_statistics_function_current
if type(_declared_quote_statistics_verifier) is not FunctionType:
    raise RuntimeError("24h statistics defining Python verifier required")
_quote_statistics_verifier: FunctionType = _declared_quote_statistics_verifier


@dataclass(frozen=True, slots=True, weakref_slot=True)
class _QuoteStatisticsOrigin:
    port: QuoteStatistics24hRest
    clock: Clock
    operation: FunctionType
    monotonic: Callable[[], int]
    suppliers: MethodType
    measurements: WeakKeyDictionary[HubQuoteStatistics24hRead, tuple[object, ...]]


_StatisticsRegistry = WeakKeyDictionary[
    object,
    tuple[
        ReferenceType[_QuoteStatisticsOrigin],
        ReferenceType[WeakKeyDictionary[HubQuoteStatistics24hRead, tuple[object, ...]]],
        ReferenceType[FunctionType],
        ReferenceType[MethodType],
    ],
]


_StatisticsCompletion = tuple[FunctionType, Callable[[tuple[_StatisticsFunction, ...]], None]]
_StatisticsBuilders = tuple[
    Callable[[FunctionType, _StatisticsRegistry], _StatisticsCompletion],
    Callable[[FunctionType, _StatisticsRegistry], _StatisticsCompletion],
    Callable[[], FunctionType],
    Callable[[FunctionType, FunctionType], _StatisticsCompletion],
    Callable[[FunctionType], _StatisticsCompletion],
    Callable[[FunctionType, FunctionType], _StatisticsCompletion],
]


def _quote_statistics_complete_seal(
    previous: tuple[_StatisticsFunction, ...] | None,
    values: tuple[_StatisticsFunction, ...],
    count: int,
) -> tuple[_StatisticsFunction, ...]:
    if previous is not None or len(values) != count:
        raise RuntimeError("24h statistics defining completion already sealed")
    return values


def _build_quote_statistics_create(
    originals: FunctionType,
    records: _StatisticsRegistry,
    *,
    complete_seal: Callable[
        [tuple[_StatisticsFunction, ...] | None, tuple[_StatisticsFunction, ...], int],
        tuple[_StatisticsFunction, ...],
    ] = _quote_statistics_complete_seal,
    verifier: FunctionType = _quote_statistics_verifier,
) -> tuple[FunctionType, Callable[[tuple[_StatisticsFunction, ...]], None]]:
    kind, raw_type = (MarketHub, type)
    error, fault_unreadable = (MarketRestError, MarketRestFault.UNREADABLE)
    snapshot, origin_kind = (_quote_statistics_object, _QuoteStatisticsOrigin)
    supplier_guard = _quote_statistics_object_current
    weak_map_kind, raw_ref, method_kind, raw_get = (
        WeakKeyDictionary,
        ref,
        MethodType,
        object.__getattribute__,
    )
    verifier_shape: _StatisticsFunction = (
        verifier,
        verifier.__code__,
        verifier.__globals__,
        verifier.__closure__,
        (),
        verifier.__defaults__,
        verifier.__kwdefaults__,
    )
    sealed: tuple[_StatisticsFunction, ...] | None = None

    def create(
        hub: object, port: QuoteStatistics24hRest | None, clock: Clock
    ) -> _QuoteStatisticsOrigin | None:
        check, check_shape, family = (verifier, verifier_shape, sealed)
        fail, unavailable = (error, fault_unreadable)
        if (
            check is not check_shape[0]
            or check.__code__ is not check_shape[1]
            or check.__globals__ is not check_shape[2]
            or (check.__closure__ is not None)
            or (check.__defaults__ is not None)
            or (check.__kwdefaults__ is not None)
        ):
            raise fail(unavailable, "24h statistics original function verifier required")
        if family is None or not check(originals, family[0]):
            raise fail(unavailable, "24h statistics original definitions guard changed")
        originals()
        if raw_type(hub) is not kind:
            raise error(fault_unreadable, "24h statistics original Hub class required")
        if hub in records:
            raise error(fault_unreadable, "24h statistics origin already issued")
        if port is None:
            return None
        supplier, operation = snapshot(port, "fetch_usdm_quote_statistics_24h_observed")
        clock_supplier, monotonic = _quote_statistics_clock(clock)
        tracker = raw_get(hub, "__dict__")["_tracker"]
        tracker_supplier, record_operation = snapshot(tracker, "record")
        carrier = method_kind(
            supplier_guard,
            (supplier, clock_supplier, tracker_supplier, record_operation, monotonic),
        )
        origin = origin_kind(port, clock, operation, monotonic, carrier, weak_map_kind())
        records[hub] = (
            raw_ref(origin),
            raw_ref(origin.measurements),
            raw_ref(operation),
            raw_ref(carrier),
        )
        return origin

    def seal(values: tuple[_StatisticsFunction, ...]) -> None:
        nonlocal sealed
        sealed = complete_seal(sealed, values, 1)

    return (cast("FunctionType", create), seal)


def _build_quote_statistics_require(
    originals: FunctionType,
    records: _StatisticsRegistry,
    *,
    complete_seal: Callable[
        [tuple[_StatisticsFunction, ...] | None, tuple[_StatisticsFunction, ...], int],
        tuple[_StatisticsFunction, ...],
    ] = _quote_statistics_complete_seal,
    verifier: FunctionType = _quote_statistics_verifier,
) -> tuple[FunctionType, Callable[[tuple[_StatisticsFunction, ...]], None]]:
    kind, raw_type, method_kind = (MarketHub, type, MethodType)
    tuple_kind, tuple_length, supplier_arity = (tuple, len, 5)
    error, fault_unreadable = (MarketRestError, MarketRestFault.UNREADABLE)
    (origin_kind,) = (_QuoteStatisticsOrigin,)
    raw_get, raw_type, weak_map_kind, current = (
        object.__getattribute__,
        type,
        WeakKeyDictionary,
        _quote_statistics_object_current,
    )
    verifier_shape: _StatisticsFunction = (
        verifier,
        verifier.__code__,
        verifier.__globals__,
        verifier.__closure__,
        (),
        verifier.__defaults__,
        verifier.__kwdefaults__,
    )
    sealed: tuple[_StatisticsFunction, ...] | None = None

    def require(
        hub: object, *, expected: _QuoteStatisticsOrigin | None = None
    ) -> _QuoteStatisticsOrigin:
        check, check_shape, family = (verifier, verifier_shape, sealed)
        fail, unavailable = (error, fault_unreadable)
        if (
            check is not check_shape[0]
            or check.__code__ is not check_shape[1]
            or check.__globals__ is not check_shape[2]
            or (check.__closure__ is not None)
            or (check.__defaults__ is not None)
            or (check.__kwdefaults__ is not None)
        ):
            raise fail(unavailable, "24h statistics original function verifier required")
        if family is None or not check(originals, family[0]):
            raise fail(unavailable, "24h statistics original definitions guard changed")
        originals()
        if raw_type(hub) is not kind:
            raise error(fault_unreadable, "24h statistics original Hub class required")
        reference = records.get(hub)
        if reference is None or (origin := reference[0]()) is None:
            raise error(fault_unreadable, "24h statistics original Hub origin required")
        own = raw_get(hub, "__dict__")
        if (
            raw_type(origin) is not origin_kind
            or own.get("_statistics_origin") is not origin
            or (expected is not None and origin is not expected)
            or (own.get("_stats") is not origin.port)
            or (own.get("_clock") is not origin.clock)
            or (reference[1]() is not origin.measurements or reference[2]() is not origin.operation)
            or (raw_type(origin.measurements) is not weak_map_kind)
        ):
            raise error(fault_unreadable, "24h statistics original Hub origin required")
        registered_carrier = reference[3]()
        if (
            registered_carrier is None
            or raw_type(origin.suppliers) is not method_kind
            or registered_carrier is not origin.suppliers
        ):
            raise error(fault_unreadable, "24h statistics original readonly suppliers required")
        carrier = registered_carrier
        raw_payload = raw_get(carrier, "__self__")
        if raw_type(raw_payload) is not tuple_kind or tuple_length(raw_payload) != supplier_arity:
            raise error(fault_unreadable, "24h statistics original supplier tuple required")
        payload: tuple[
            _StatisticsObject, _StatisticsObject, _StatisticsObject, FunctionType, Callable[[], int]
        ] = raw_payload
        if (
            carrier.__func__ is not current
            or own.get("_tracker") is not payload[2][0]
            or origin.monotonic is not payload[4]
        ):
            raise error(fault_unreadable, "24h statistics original tracker required")
        for supplier in payload[:3]:
            current(supplier)
        original_origin: _QuoteStatisticsOrigin = origin
        return original_origin

    def seal(values: tuple[_StatisticsFunction, ...]) -> None:
        nonlocal sealed
        sealed = complete_seal(sealed, values, 1)

    return (cast("FunctionType", require), seal)


def _build_quote_statistics_fingerprint() -> FunctionType:
    raw_type, error, fault_unreadable = (type, MarketRestError, MarketRestFault.UNREADABLE)
    read_kind, observed_kind, statistics_kind = (
        HubQuoteStatistics24hRead,
        QuoteStatistics24hObservation,
        UsdMQuoteStatistics24h,
    )

    def fingerprint(reading: HubQuoteStatistics24hRead) -> tuple[object, ...]:
        if raw_type(reading) is not read_kind or raw_type(reading.observation) is not observed_kind:
            raise error(fault_unreadable, "24h statistics original measured DATA required")
        observed = reading.observation
        statistics = observed.statistics
        if raw_type(statistics) is not statistics_kind:
            raise error(fault_unreadable, "24h statistics original payload DATA required")
        return (
            reading.symbol,
            reading.venue,
            observed,
            reading.completed_mono_ns,
            observed.body_available_mono_ns,
            observed.page_accepted_mono_ns,
            observed.body_sha256,
            statistics,
            statistics.symbol,
            statistics.venue,
            statistics.quote_volume,
            statistics.last_price,
            statistics.open_ms,
            statistics.close_ms,
        )

    return cast("FunctionType", fingerprint)


def _build_quote_statistics_quote_statistics_24h_snapshot(
    require: FunctionType,
    fingerprint: FunctionType,
    *,
    complete_seal: Callable[
        [tuple[_StatisticsFunction, ...] | None, tuple[_StatisticsFunction, ...], int],
        tuple[_StatisticsFunction, ...],
    ] = _quote_statistics_complete_seal,
    verifier: FunctionType = _quote_statistics_verifier,
) -> tuple[FunctionType, Callable[[tuple[_StatisticsFunction, ...]], None]]:
    record_kind = ContractRecord
    error, fault_unreadable, fault_rejected = (
        MarketRestError,
        MarketRestFault.UNREADABLE,
        MarketRestFault.REJECTED,
    )
    raw_type, venue_usdm = (type, ContractVenue.USD_M)
    read_kind, observed_kind = (HubQuoteStatistics24hRead, QuoteStatistics24hObservation)
    verifier_shape: _StatisticsFunction = (
        verifier,
        verifier.__code__,
        verifier.__globals__,
        verifier.__closure__,
        (),
        verifier.__defaults__,
        verifier.__kwdefaults__,
    )
    sealed: tuple[_StatisticsFunction, ...] | None = None

    async def quote_statistics_24h_snapshot(
        self: MarketHub, symbol: str
    ) -> HubQuoteStatistics24hRead:
        check, check_shape, family = (verifier, verifier_shape, sealed)
        fail, unavailable, rejected = (error, fault_unreadable, fault_rejected)
        kind_of, allowed, record_type = (raw_type, venue_usdm, record_kind)
        observed_type, result_type = (observed_kind, read_kind)
        issue, draw = (require, fingerprint)
        current_check: FunctionType = check
        if (
            current_check is not check_shape[0]
            or current_check.__code__ is not check_shape[1]
            or current_check.__globals__ is not check_shape[2]
            or (current_check.__closure__ is not None)
            or (current_check.__defaults__ is not None)
            or (current_check.__kwdefaults__ is not None)
        ):
            raise fail(unavailable, "24h statistics original function verifier required")
        if family is None or not check(issue, family[0]) or (not check(draw, family[1])):
            raise fail(unavailable, "24h statistics original Hub functions required")
        origin = issue(self)
        tracker, record_operation = (origin.suppliers.__self__[2][0], origin.suppliers.__self__[3])
        record = record_operation(tracker, symbol)
        if (
            kind_of(record) is not record_type
            or not record.is_trading
            or record.venue is not allowed
        ):
            raise fail(rejected, "24h statistics require a listed TRADING USD-M symbol")
        selected_symbol, selected_venue = (record.symbol, record.venue)
        observation: QuoteStatistics24hObservation = await origin.operation(
            origin.port, symbol=selected_symbol
        )
        if (
            check is not check_shape[0]
            or check.__code__ is not check_shape[1]
            or check.__globals__ is not check_shape[2]
            or (check.__closure__ is not None)
            or (check.__defaults__ is not None)
            or (check.__kwdefaults__ is not None)
        ):
            raise fail(unavailable, "24h statistics original function verifier required")
        if not current_check(issue, family[0]) or not current_check(draw, family[1]):
            raise fail(unavailable, "24h statistics original Hub functions changed during read")
        issue(self, expected=origin)
        if kind_of(observation) is not observed_type:
            raise fail(unavailable, "24h statistics returned another type")
        completed: int = origin.monotonic()
        result: HubQuoteStatistics24hRead = result_type(
            symbol=selected_symbol,
            venue=selected_venue,
            observation=observation,
            completed_mono_ns=completed,
        )
        origin.measurements[result] = draw(result)
        return result

    def seal(values: tuple[_StatisticsFunction, ...]) -> None:
        nonlocal sealed
        sealed = complete_seal(sealed, values, 2)

    return (cast("FunctionType", quote_statistics_24h_snapshot), seal)


def _build_quote_statistics_quote_statistics_24h_metadata(
    require: FunctionType,
    *,
    complete_seal: Callable[
        [tuple[_StatisticsFunction, ...] | None, tuple[_StatisticsFunction, ...], int],
        tuple[_StatisticsFunction, ...],
    ] = _quote_statistics_complete_seal,
    verifier: FunctionType = _quote_statistics_verifier,
) -> tuple[FunctionType, Callable[[tuple[_StatisticsFunction, ...], object], None]]:
    error, fault_unreadable = (MarketRestError, MarketRestFault.UNREADABLE)
    verifier_shape: _StatisticsFunction = (
        verifier,
        verifier.__code__,
        verifier.__globals__,
        verifier.__closure__,
        (),
        verifier.__defaults__,
        verifier.__kwdefaults__,
    )
    sealed: tuple[_StatisticsFunction, ...] | None = None
    hub_completion: object = None

    def _quote_statistics_24h_metadata(self: MarketHub) -> tuple[object, ...] | None:
        check, check_shape, family = (verifier, verifier_shape, sealed)
        fail, unavailable = (error, fault_unreadable)
        if (
            check is not check_shape[0]
            or check.__code__ is not check_shape[1]
            or check.__globals__ is not check_shape[2]
            or (check.__closure__ is not None)
            or (check.__defaults__ is not None)
            or (check.__kwdefaults__ is not None)
        ):
            raise fail(unavailable, "24h statistics original function verifier required")
        if family is None or not check(require, family[0]):
            raise fail(unavailable, "24h statistics original origin guard changed")
        hub_require = family[1][0]
        if not check(hub_require, family[1]):
            raise fail(unavailable, "24h statistics original Hub view guard changed")
        hub_require(hub_completion, self)
        if self._stats is None:
            if self._statistics_origin is not None:
                raise fail(unavailable, "24h statistics origin changed")
            return None
        origin = require(self)
        return (
            None,
            origin.port,
            origin.operation,
            origin.operation.__code__,
            origin.operation.__globals__,
            origin.operation.__closure__,
            origin.operation.__defaults__,
            origin.operation.__kwdefaults__,
        )

    def seal(values: tuple[_StatisticsFunction, ...], original: object) -> None:
        nonlocal sealed, hub_completion
        sealed = complete_seal(sealed, values, 2)
        hub_completion = original

    return (cast("FunctionType", _quote_statistics_24h_metadata), seal)


def _build_quote_statistics_validate_quote_statistics_24h_read(
    require: FunctionType,
    fingerprint: FunctionType,
    *,
    complete_seal: Callable[
        [tuple[_StatisticsFunction, ...] | None, tuple[_StatisticsFunction, ...], int],
        tuple[_StatisticsFunction, ...],
    ] = _quote_statistics_complete_seal,
    verifier: FunctionType = _quote_statistics_verifier,
) -> tuple[FunctionType, Callable[[tuple[_StatisticsFunction, ...]], None]]:
    error, fault_unreadable = (MarketRestError, MarketRestFault.UNREADABLE)
    raw_any, raw_zip = (any, zip)
    verifier_shape: _StatisticsFunction = (
        verifier,
        verifier.__code__,
        verifier.__globals__,
        verifier.__closure__,
        (),
        verifier.__defaults__,
        verifier.__kwdefaults__,
    )
    sealed: tuple[_StatisticsFunction, ...] | None = None

    def _validate_quote_statistics_24h_read(
        self: MarketHub, reading: HubQuoteStatistics24hRead
    ) -> None:
        check, check_shape, family = (verifier, verifier_shape, sealed)
        fail, unavailable = (error, fault_unreadable)
        if (
            check is not check_shape[0]
            or check.__code__ is not check_shape[1]
            or check.__globals__ is not check_shape[2]
            or (check.__closure__ is not None)
            or (check.__defaults__ is not None)
            or (check.__kwdefaults__ is not None)
        ):
            raise fail(unavailable, "24h statistics original function verifier required")
        if family is None or not check(require, family[0]) or (not check(fingerprint, family[1])):
            raise fail(unavailable, "24h statistics original read guards changed")
        origin = require(self)
        values = fingerprint(reading)
        original = origin.measurements.get(reading)
        if original is None or raw_any(
            (first is not second for first, second in raw_zip(values, original, strict=True))
        ):
            raise fail(unavailable, "24h statistics actual same-Hub read required")

    def seal(values: tuple[_StatisticsFunction, ...]) -> None:
        nonlocal sealed
        sealed = complete_seal(sealed, values, 2)

    return (cast("FunctionType", _validate_quote_statistics_24h_read), seal)


def _paper_hub_metadata_completion(
    seal: Callable[[tuple[_StatisticsFunction, ...], object], None],
    require_shape: _StatisticsFunction,
    *,
    complete_hub: Callable[
        [], tuple[object, Callable[[object, MarketHub], NativePaperHubReads]]
    ] = _complete_native_paper_hub_reads,
) -> tuple[object, Callable[[object, MarketHub], NativePaperHubReads]]:
    original, require = complete_hub()
    if type(require) is not FunctionType:
        raise RuntimeError("PAPER_HUB_ORIGINAL_READS_REQUIRED")
    shape: _StatisticsFunction = (
        require,
        require.__code__,
        require.__globals__,
        require.__closure__,
        tuple(cell.cell_contents for cell in require.__closure__ or ()),
        require.__defaults__,
        require.__kwdefaults__,
    )
    seal((require_shape, shape), original)
    return original, require


def _complete_quote_statistics_origins(
    builders: _StatisticsBuilders = (
        _build_quote_statistics_create,
        _build_quote_statistics_require,
        _build_quote_statistics_fingerprint,
        _build_quote_statistics_quote_statistics_24h_snapshot,
        _build_quote_statistics_quote_statistics_24h_metadata,
        _build_quote_statistics_validate_quote_statistics_24h_read,
        _paper_hub_metadata_completion,
    ),
) -> tuple[
    tuple[
        Callable[[object, QuoteStatistics24hRest | None, Clock], _QuoteStatisticsOrigin | None],
        Callable[..., _QuoteStatisticsOrigin],
    ],
    tuple[object, Callable[[object, MarketHub], NativePaperHubReads]],
]:
    """Weak values authenticate original Hub-owned carriers without owner cycles."""
    (
        build_create,
        build_require,
        build_fingerprint,
        build_reader,
        build_metadata,
        build_validator,
        finish_hub,
    ) = builders
    records: _StatisticsRegistry = WeakKeyDictionary()
    scope, kind = (globals(), MarketHub)
    origin_kind, read_kind, observed_kind = (
        _QuoteStatisticsOrigin,
        HubQuoteStatistics24hRead,
        QuoteStatistics24hObservation,
    )
    read_hash, read_equal = (object.__hash__, object.__eq__)
    snapshot, current = (_quote_statistics_object, _quote_statistics_object_current)
    raw_type, error, fault_kind = (type, MarketRestError, MarketRestFault)
    raw_any, raw_vars, raw_len, raw_zip = (any, vars, len, zip)
    raw_dict, raw_list, raw_tuple = (dict, list, tuple)
    (fault_unreadable,) = (fault_kind.UNREADABLE,)
    classes = (
        origin_kind,
        read_kind,
        observed_kind,
        observed_kind.__post_init__.__globals__["UsdMQuoteStatistics24h"],
        WeakKeyDictionary,
        MethodType,
        ContractRecord,
        SymbolStatus,
    )
    model_scope = observed_kind.__post_init__.__globals__
    helpers = (
        snapshot,
        current,
        _quote_statistics_storage,
        _quote_statistics_links,
        _quote_statistics_functions,
        _quote_statistics_function_images,
        _quote_statistics_operands,
        _quote_statistics_capture,
        _quote_statistics_clock,
        _quote_statistics_function_current,
        parse_symbol_status,
        *(
            model_scope[name]
            for name in (
                "_raise_on",
                "_first_fault",
                "_symbol_fault",
                "_int_fault",
                "_decimal_fault",
            )
        ),
    )
    layouts = tuple((owner, tuple(vars(owner).items()), owner.__mro__) for owner in classes)
    functions = tuple(
        (
            fn,
            fn.__code__,
            fn.__globals__,
            fn.__closure__,
            tuple(cell.cell_contents for cell in fn.__closure__ or ()),
            fn.__defaults__,
            fn.__kwdefaults__,
        )
        for fn in (
            *helpers,
            *(
                fn
                for owner in classes
                for fn in _quote_statistics_functions(
                    None, ((owner, tuple(vars(owner).items())),), {}
                )
            ),
        )
    )
    operands = tuple(
        (
            (
                fn.__globals__,
                fn.__builtins__,
                name,
                name in fn.__globals__,
                fn.__globals__.get(name) if name in fn.__globals__ else fn.__builtins__.get(name),
            )
            for fn, *_ in functions
            for name in fn.__code__.co_names
        )
    )

    def originals() -> None:
        if read_kind.__hash__ is not read_hash or read_kind.__eq__ is not read_equal:
            raise error(fault_unreadable, "24h statistics measured DATA identity slots changed")
        if (
            scope.get("MarketHub") is not kind
            or scope.get("_QuoteStatisticsOrigin") is not origin_kind
            or scope.get("_quote_statistics_object") is not snapshot
            or (scope.get("_quote_statistics_object_current") is not current)
        ):
            raise error(fault_unreadable, "24h statistics defining aliases changed")
        for owner, layout, mro in layouts:
            actual, fixed = (raw_dict(raw_vars(owner)), raw_dict(layout))
            cache = actual.pop("__slotnames__", None) if "__slotnames__" not in fixed else None
            slots = raw_tuple(
                name
                for name in fixed.get("__slots__", ())
                if name not in ("__dict__", "__weakref__")
            )
            if (
                owner.__mro__ is not mro
                or raw_len(actual) != raw_len(layout)
                or (
                    cache is not None
                    and (raw_type(cache) is not raw_list or cache != raw_list(slots))
                )
                or raw_any((actual.get(name) is not value for name, value in layout))
            ):
                raise error(fault_unreadable, "24h statistics defining DATA changed")
        for fn, code, home, closure, cells, defaults, keywords in functions:
            if (
                fn.__code__ is not code
                or fn.__globals__ is not home
                or fn.__closure__ is not closure
                or (fn.__defaults__ is not defaults)
                or (fn.__kwdefaults__ is not keywords)
                or raw_any(
                    (
                        cell.cell_contents is not value
                        for cell, value in raw_zip(closure or (), cells, strict=True)
                    )
                )
            ):
                raise error(fault_unreadable, "24h statistics defining Code changed")
        if raw_any(
            (
                (name in home) is not present
                or (home.get(name) is not value if present else builtin.get(name) is not value)
                for home, builtin, name, present, value in operands
            )
        ):
            raise error(fault_unreadable, "24h statistics defining operands changed")

    original_guard = cast("FunctionType", originals)
    create, seal_create = build_create(original_guard, records)
    require, seal_require = build_require(original_guard, records)
    fingerprint = build_fingerprint()
    quote_statistics_24h_snapshot, seal_reader = build_reader(require, fingerprint)
    _quote_statistics_24h_metadata, seal_metadata = build_metadata(require)
    _validate_quote_statistics_24h_read, seal_validator = build_validator(require, fingerprint)
    type.__setattr__(kind, "quote_statistics_24h_snapshot", quote_statistics_24h_snapshot)
    type.__setattr__(kind, "_quote_statistics_24h_metadata", _quote_statistics_24h_metadata)
    type.__setattr__(
        kind, "_validate_quote_statistics_24h_read", _validate_quote_statistics_24h_read
    )
    layouts = (*layouts, (kind, tuple(vars(kind).items()), kind.__mro__))

    def image(fn: FunctionType) -> _StatisticsFunction:
        return (
            fn,
            fn.__code__,
            fn.__globals__,
            fn.__closure__,
            tuple(cell.cell_contents for cell in fn.__closure__ or ()),
            fn.__defaults__,
            fn.__kwdefaults__,
        )

    original_shape = image(original_guard)
    seal_create((original_shape,))
    seal_require((original_shape,))
    require_shape, fingerprint_shape = (image(require), image(fingerprint))
    seal_reader((require_shape, fingerprint_shape))
    seal_validator((require_shape, fingerprint_shape))
    return ((create, require), finish_hub(seal_metadata, require_shape))


(
    (_new_quote_statistics_origin, _require_quote_statistics_origin),
    (_NATIVE_PAPER_HUB_READ_COMPLETION, _require_native_paper_hub_reads),
) = _complete_quote_statistics_origins()
del (
    _build_quote_statistics_create,
    _build_quote_statistics_require,
    _build_quote_statistics_fingerprint,
    _build_quote_statistics_quote_statistics_24h_snapshot,
    _build_quote_statistics_quote_statistics_24h_metadata,
    _build_quote_statistics_validate_quote_statistics_24h_read,
    _complete_quote_statistics_origins,
    _paper_hub_metadata_completion,
    _quote_statistics_complete_seal,
    _declared_quote_statistics_verifier,
    _quote_statistics_verifier,
)


_paper_hub_origin("_declare_native_paper_hub_read_origin")
