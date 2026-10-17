import pathlib

p = pathlib.Path("src/trader/marketdata/session.py")
t = p.read_text(encoding="utf-8")


def rep(old: str, new: str, count: int = 1) -> None:
    global t
    assert old in t, old[:80]
    t = t.replace(old, new, count)


# --- module docstring ------------------------------------------------------------------------
rep(
    """and a maintenance tick. The connection supervisor (its own tasks) is stopped FIRST on the way out,""",
    """a maintenance tick and, when the configuration names the candle history (``HubConfig.history``),
the candle keeper (task T14: the closed bars of the watch set, their history, their holes and
their comparison with REST). The connection supervisor (its own tasks) is stopped FIRST on the way out,""",
)
rep(
    """``subscribe_events``, ``depth_snapshot`` (a budgeted REST read for a symbol without a local book,
with its age), ``invalidate_all`` (the port for Power), ``health``, ``diagnostics`` and
``wait_until_ready``. Names avoid the scanner traps of the design (rule G3). Not thread safe: one
owner, the asyncio loop.""",
    """``subscribe_events``, ``depth_snapshot`` (a budgeted REST read for a symbol without a local book,
with its age), ``candles`` (the closed bars of the watch set, when kept), ``invalidate_all`` (the
port for Power), ``health``, ``diagnostics`` and ``wait_until_ready``. Names avoid the scanner traps
of the design (rule G3). Not thread safe: one owner, the asyncio loop.""",
)

# --- imports ---------------------------------------------------------------------------------
rep(
    """from trader.marketdata.book_sync import (""",
    """from trader.marketdata.book_sync import (""",
)
rep(
    """from trader.marketdata.clock_sync import ClockSync, ClockSyncCounters
""",
    """from trader.marketdata.candle_keeper import CandleKeeper, KeeperCounters
from trader.marketdata.candle_store import (
    CandleCounters,
    CandleSettings,
    CandleStore,
    ExchangeNow,
)
from trader.marketdata.clock_sync import ClockSync, ClockSyncCounters
""",
)
rep(
    """from trader.marketdata.health import (
    HubHealth,
    RestPoolHealth,
    SampleTally,
    resync_table,
)
from trader.marketdata.link import HealthFlag, Jitter
""",
    """from trader.marketdata.health import (
    HubHealth,
    RestPoolHealth,
    SampleTally,
    resync_table,
)
from trader.marketdata.history import HistorySettings
from trader.marketdata.link import HealthFlag, Jitter, LinkFailure
""",
)
rep(
    """from trader.marketdata.subscriptions import SubscriptionManager
from trader.marketdata.supervisor import (
    ConnectionSupervisor,
    LinkStatus,
    SupervisorConfig,
    SupervisorParts,
)""",
    """from trader.marketdata.subscriptions import ConnectionKey, SubscriptionManager
from trader.marketdata.supervisor import (
    ConnectionSupervisor,
    LinkListener,
    LinkStatus,
    SupervisorConfig,
    SupervisorParts,
)""",
)
rep(
    """from trader_domain.market_models import Listing, StreamHost
""",
    """from trader_domain.market_models import Listing, StreamHost, StreamKind, stream_host_for
""",
)

# --- HubParts doc and HubConfig --------------------------------------------------------------
rep(
    """    ``rest_pool`` reports the shared REST weight pool for the health picture; ``candles`` is the
    candle keeper of task T14 (None: the hub keeps no candles).
    \"\"\"""",
    """    ``rest_pool`` reports the shared REST weight pool for the health picture; ``candles`` is a
    candle source of the owner's own (None: none; the hub keeps its own candles when
    ``HubConfig.history`` is set, and then ``candles`` must stay None).
    \"\"\"""",
)
rep(
    """    ``origins`` maps each stream host to its origin; ``fstream`` is required, and so is ``dstream``
    when COIN-M symbols are served by it (``stream.coinm_host``).
    \"\"\"

    settings: MarketSettings
    policy: QualityPolicy
    origins: Mapping[StreamHost, str]
""",
    """    ``origins`` maps each stream host to its origin; ``fstream`` is required, and so is ``dstream``
    when COIN-M symbols are served by it (``stream.coinm_host``). ``history`` (the ``intel.history.*``
    keys) switches the candle keeping of task T14 on: the hub then keeps the closed bars of its
    watch set, reads their history by itself and judges them (rules MD-13, MD-41, MD-42); None: it
    keeps none and a consumer that needs bars reads them itself.
    \"\"\"

    settings: MarketSettings
    policy: QualityPolicy
    origins: Mapping[StreamHost, str]
    history: HistorySettings | None = None
""",
)

# --- diagnostics -----------------------------------------------------------------------------
rep(
    """    resumes: int
    leaked_tasks: int

""",
    """    resumes: int
    leaked_tasks: int
    candles: CandleCounters | None = None
    keeper: KeeperCounters | None = None

""",
)

# --- the fan-out listener and the candle links, before the session -------------------------------
rep(
    """class _Books:
    \"\"\"The books as the publisher sees them: facts from the synchroniser, links from the plan.\"\"\"
""",
    """class _FanOut:
    \"\"\"One ``LinkListener`` that tells several (the supervisor takes one).\"\"\"

    def __init__(self, *listeners: LinkListener) -> None:
        self._listeners = list(listeners)

    def add(self, listener: LinkListener) -> None:
        \"\"\"Tell this listener too.\"\"\"
        self._listeners.append(listener)

    def link_live(self, link: str, generation: int) -> None:
        \"\"\"Tell every listener.\"\"\"
        for listener in self._listeners:
            listener.link_live(link, generation)

    def link_lost(self, link: str, generation: int, failure: LinkFailure) -> None:
        \"\"\"Tell every listener.\"\"\"
        for listener in self._listeners:
            listener.link_lost(link, generation, failure)

    def link_stopped(self, link: str) -> None:
        \"\"\"Tell every listener.\"\"\"
        for listener in self._listeners:
            listener.link_stopped(link)


class _CandleLinks:
    \"\"\"The candle keeping's view of the connections: which link carries the klines of a symbol.

    A link that was LOST and is live again may have missed closed bars: the 1m series of the
    symbols whose kline stream rides it are read again (M§66). The first time a link is live, and a
    rotation, miss nothing and cause no re-check.
    \"\"\"

    def __init__(self, store: CandleStore) -> None:
        self._store = store
        self.links: dict[str, str] = {}
        self._lost: set[str] = set()

    def link_live(self, link: str, generation: int) -> None:
        \"\"\"A link is live; if it had been lost, read the bars of its symbols again.\"\"\"
        del generation
        if link in self._lost:
            self._lost.discard(link)
            self._store.request_recheck(s for s, carrier in self.links.items() if carrier == link)

    def link_lost(self, link: str, generation: int, failure: LinkFailure) -> None:
        \"\"\"A link failed: remember that it may have missed bars.\"\"\"
        del generation, failure
        self._lost.add(link)

    def link_stopped(self, link: str) -> None:
        \"\"\"A link was stopped on purpose: nothing was missed that anybody wanted.\"\"\"
        self._lost.discard(link)


class _Books:
    \"\"\"The books as the publisher sees them: facts from the synchroniser, links from the plan.\"\"\"
""",
)

# --- constructor -----------------------------------------------------------------------------
rep(
    """        self._candles = parts.candles
        self._lag = LagMonitor(policy)""",
    """        if parts.candles is not None and config.history is not None:
            raise ValueError("a candle source of the owner and the history settings exclude each other")
        self._candles = parts.candles
        self._lag = LagMonitor(policy)""",
)
rep(
    """        self._sync = BookSynchroniser(parts.clock, self._store, settings, policy)
        hook = BookGenerationHook(""",
    """        self._sync = BookSynchroniser(parts.clock, self._store, settings, policy)
        self._link_listeners = _FanOut(self._sync)
        hook = BookGenerationHook(""",
)
rep(
    """                listener=self._sync,
                generations=hook,""",
    """                listener=self._link_listeners,
                generations=hook,""",
)
rep(
    """        self._broker = EventBroker()
        self._watcher = SnapshotWatcher()
        self._session = MarketSession(self._jobs(), self._stop_streams, parts.clock, parts.waiter)""",
    """        self._candle_store: CandleStore | None = None
        self._candle_keeper: CandleKeeper | None = None
        self._candle_links: _CandleLinks | None = None
        if config.history is not None:
            self._assemble_candles(parts, config.history)
        self._broker = EventBroker()
        self._watcher = SnapshotWatcher()
        self._session = MarketSession(self._jobs(), self._stop_streams, parts.clock, parts.waiter)""",
)

# --- jobs ------------------------------------------------------------------------------------
rep(
    """    def _jobs(self) -> list[SessionJob]:
        return [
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
""",
    """    def _jobs(self) -> list[SessionJob]:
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

    def _assemble_candles(self, parts: HubParts, history: HistorySettings) -> None:
        \"\"\"Build the candle keeping (task T14): the store, its keeper and its view of the links.\"\"\"
        store = CandleStore(
            parts.clock, CandleSettings.from_policy(self._policy, history.min_days), self._exchange_now
        )
        self._candle_store = store
        self._candle_keeper = CandleKeeper(
            store, self._rest, parts.clock, parts.waiter, self._exchange_now, history
        )
        self._candle_links = _CandleLinks(store)
        self._link_listeners.add(self._candle_links)
        self._store.set_kline_handler(store.on_kline)
        self._candles = store
""",
)

# --- live tasks ------------------------------------------------------------------------------
rep(
    """        return self._session.live_tasks + self._supervisor.live_tasks
""",
    """        keeper = 0 if self._candle_keeper is None else self._candle_keeper.live_tasks
        return self._session.live_tasks + self._supervisor.live_tasks + keeper
""",
)

# --- public API ------------------------------------------------------------------------------
rep(
    """    def set_candle_source(self, source: CandleFactsSource | None) -> None:""",
    """    @property
    def candles(self) -> CandleStore | None:
        \"\"\"The closed bars of the watch set (``HubConfig.history`` set), or None when none are kept.

        Read-only use: ``closed``, ``latest``, ``forming`` (not a decision input), ``count`` and
        ``coverage``. The bars are in memory only; nothing is persisted.
        \"\"\"
        return self._candle_store

    def set_candle_source(self, source: CandleFactsSource | None) -> None:""",
)

# --- diagnostics -----------------------------------------------------------------------------
rep(
    """            resumes=self._supervisor.resumes,
            leaked_tasks=self.leaked_tasks,
        )
""",
    """            resumes=self._supervisor.resumes,
            leaked_tasks=self.leaked_tasks,
            candles=None if self._candle_store is None else self._candle_store.counters,
            keeper=None if self._candle_keeper is None else self._candle_keeper.counters,
        )
""",
)

# --- replan ----------------------------------------------------------------------------------
rep(
    """        self._sync.set_targets(targets)
        self._books.links = {target.symbol: target.link for target in targets}
""",
    """        self._sync.set_targets(targets)
        self._books.links = {target.symbol: target.link for target in targets}
        self._track_candles()

    def _track_candles(self) -> None:
        \"\"\"Keep candles for the watch set (a symbol that left it loses its bars).\"\"\"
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
                wanted[symbol] = ConnectionKey(host, self._catalog.route_for(host, StreamKind.KLINE)).name
            except ValueError:
                continue
        for symbol in store.tracked:
            if symbol not in wanted and symbol not in self._tracker.watched:
                store.untrack(symbol)
        links.links = wanted
""",
)

# --- after invalidation ----------------------------------------------------------------------
rep(
    """        self._reconciler.reset()
        self._clock_sync.invalidate()
""",
    """        self._reconciler.reset()
        self._clock_sync.invalidate()
        if self._candle_store is not None:
            self._candle_store.request_recheck(self._candle_store.tracked)
""",
)

# --- the exchange time -----------------------------------------------------------------------
rep(
    """    def _estimate(self) -> OffsetEstimate | None:
        return self._estimator.estimate()
""",
    """    def _estimate(self) -> OffsetEstimate | None:
        return self._estimator.estimate()

    def _exchange_now(self) -> ExchangeNow | None:
        \"\"\"The exchange time (host clock plus the estimated offset), or None while unusable.\"\"\"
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
""",
)

p.write_text(t, encoding="utf-8", newline="\n")
print("patched")
