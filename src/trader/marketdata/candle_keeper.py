"""The candle keeper: the asyncio shell that keeps the candle store honest (one hub job).

"Who reads the bars the store is missing, and who loads the history of a symbol the hub has just
started to watch?" ``CandleKeeper.run`` is one task of the hub's task group. Every second it asks
the ``CandleStore`` which small reads are due (an overdue bar, a re-check after a reconnect, a
hole, a comparison with REST: ``CandleStore.poll``), runs at most ``MAX_READS`` of them at the
same time through the shared ``MarketRest`` port (lane DATA of the one weight pool of 2400 per
minute), and hands each answer or failure back to the store. When tracked symbols have no history
yet, it also runs a ``HistoryBootstrap`` for them (the watch tier of ``history.watch_tier``:
eight frames, the decision frames ``intel.history.min_days`` deep, paced to
``intel.history.weight_per_min``), so a symbol becomes admissible by itself, without a command.

Owner document: MARKET_INTELLIGENCE.md section 5.1 (the candle pipeline) and section 11 (MD-13,
    MD-41, MD-42, MI-Q05); research/binance.md BX-RL-01 to BX-RL-03 (weights, 429, the IP ban);
    master-prompt.md M§66 (never assume what happened while disconnected); the Phase 3 design of
    2026-10-10 (task T14 and the user's amendment of the same day: the hub runs by itself).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY. The only exchange call is ``fetch_klines``: a public
    GET.

What a refusal does. A local budget refusal, a 429 and a 418 do not loop: the keeper remembers the
earliest moment the pool allows a request again (the wait the answer names, or a default), starts
nothing until then, and hands the failure to the store, which tries the read again after its own
backoff. A 429 or a 418 inside the bootstrap stops that run (the report says for how long); the
symbols that were not finished are read again later, with a growing wait. Nothing here retries a
call inside a call, and every loop has a wait: a failing exchange costs one read per second at most.

All waiting goes through the injected ``Waiter`` and all time through the injected ``Clock``. A
cancelled keeper cancels the reads and the bootstrap it started, hands every read back to the store
and leaves no task behind.
"""

import asyncio
from dataclasses import dataclass, replace
from typing import Final

from trader.marketdata.candle_store import CandleStore, ExchangeClock, FetchTask
from trader.marketdata.health import SampleTally
from trader.marketdata.history import (
    HistoryBootstrap,
    HistoryReport,
    HistorySettings,
    KlineReader,
    PoolRoom,
    watch_tier,
)
from trader_domain.candles import plan_history
from trader_domain.clock import NS_PER_S, Clock
from trader_domain.market_ports import MarketRestError, MarketRestFault, Waiter
from trader_domain.market_source import _SourceOperations

POLL_NS: Final = NS_PER_S
"""Engineering bound, no document id: how often the keeper looks at the store."""

MAX_READS: Final = 2
"""Engineering bound, no document id: small reads (a hole, an overdue bar, a comparison) on their
way at the same time. At one tick a second that is at most 240 weight a minute, and in practice a
handful of reads an hour."""

THROTTLE_DEFAULT_NS: Final = 30 * NS_PER_S
"""Engineering bound, no document id: the wait after a 429 or a refusal that names no wait."""

BAN_DEFAULT_NS: Final = 120 * NS_PER_S
"""Engineering bound, no document id: the wait after a 418 that names no wait."""

BOOTSTRAP_RETRY_INITIAL_NS: Final = 30 * NS_PER_S
"""Engineering bound, no document id: the first wait before the history of a symbol is read again
after a run that did not finish it (it doubles)."""

BOOTSTRAP_RETRY_MAX_NS: Final = 600 * NS_PER_S
"""Engineering bound, no document id: the longest wait between two bootstrap runs."""

BOOTSTRAP_RETRY_MAX_EXPONENT: Final = 5
"""Engineering bound, no document id: the wait stops doubling after this many failed runs."""

_POOL_FAULTS: Final = frozenset(
    {MarketRestFault.THROTTLED, MarketRestFault.BANNED, MarketRestFault.BUDGET_REFUSED}
)


@dataclass(slots=True)
class KeeperCounters:
    """What the keeper has done, as plain counts (a copy is handed out)."""

    reads_started: int = 0
    reads_done: int = 0
    reads_failed: int = 0
    pool_waits: int = 0
    crashes: int = 0
    bootstraps_started: int = 0
    bootstraps_complete: int = 0
    bootstraps_partial: int = 0
    bootstrap_weight: int = 0
    bootstrap_pages: int = 0
    clock_unusable: int = 0
    plan_refused: int = 0
    crash_samples: tuple[str, ...] = ()

    def copy(self) -> "KeeperCounters":
        """An independent copy."""
        return replace(self)


class CandleKeeper:
    """Runs the reads of the candle store and the bootstrap of the symbols it tracks."""

    def __init__(
        self,
        store: CandleStore,
        rest: KlineReader,
        clock: Clock,
        waiter: Waiter,
        exchange: ExchangeClock,
        settings: HistorySettings,
        room: PoolRoom | None = None,
    ) -> None:
        """Create a keeper over a store; nothing runs before ``run``.

        ``room`` is handed to the bootstrap: its pages keep the reserve of the hub's urgent reads
        free in the shared pool (hardening finding H6-F1).
        """
        self._source_operations = _SourceOperations(self)
        self._store = store
        self._rest = rest
        self._clock = clock
        self._waiter = waiter
        self._exchange = exchange
        self._settings = settings
        self._bootstrap = HistoryBootstrap(rest, store, clock, waiter, settings, room)
        self._reads: set[asyncio.Task[None]] = set()
        self._boot_task: asyncio.Task[HistoryReport] | None = None
        self._boot_symbols: tuple[str, ...] = ()
        self._boot_failures = 0
        self._boot_retry_ns = 0
        self._blocked_until_ns = 0
        self._counters = KeeperCounters()
        self._crashes = SampleTally()
        self._last_report: HistoryReport | None = None

    # -- reading ------------------------------------------------------------------------------

    @property
    def counters(self) -> KeeperCounters:
        """A copy of the counters, with the kept samples of crashes."""
        return replace(self._counters, crash_samples=self._crashes.samples)

    @property
    def last_report(self) -> HistoryReport | None:
        """The report of the last bootstrap run that ended, or None."""
        return self._last_report

    @property
    def blocked_until_mono_ns(self) -> int:
        """The earliest moment the pool allows a request again after a refusal (0: not blocked)."""
        return self._blocked_until_ns

    @property
    def bootstrapping(self) -> bool:
        """True while a bootstrap run is on its way."""
        return self._boot_task is not None

    @property
    def live_tasks(self) -> int:
        """Tasks of the keeper that have not ended (zero after ``run`` was cancelled)."""
        boot = 0 if self._boot_task is None or self._boot_task.done() else 1
        return boot + sum(1 for task in self._reads if not task.done())

    # -- the loop -----------------------------------------------------------------------------

    async def run(self) -> None:
        """Serve the store until cancelled (it never returns otherwise).

        A cancellation cancels every read and the bootstrap that were started and waits for them;
        each read that was on its way is handed back to the store first.
        """
        try:
            while True:
                now = self._clock.monotonic_ns()
                self.step(now)
                await self._waiter.wait_until(now + POLL_NS)
        finally:
            await self._end_tasks()

    def step(self, now_mono_ns: int) -> None:
        """One turn: collect a finished bootstrap, start the due reads, maybe start a bootstrap."""
        self._reap_bootstrap(now_mono_ns)
        if now_mono_ns >= self._blocked_until_ns:
            self._start_reads(now_mono_ns)
            if self._boot_task is None:
                self._maybe_bootstrap(now_mono_ns)

    async def _end_tasks(self) -> None:
        reads = tuple(self._reads)
        bootstrap = self._boot_task
        owned: list[asyncio.Task[None] | asyncio.Task[HistoryReport]] = list(reads)
        if bootstrap is not None:
            owned.append(bootstrap)
        for task in owned:
            if not task.done():
                task.cancel()
        interrupted: asyncio.CancelledError | None = None
        if owned:
            # Keep every original task, including already-failed tasks. A second
            # cancellation of the owner must not cancel or abandon this join.
            joined = asyncio.gather(*owned, return_exceptions=True)
            while not joined.done():
                try:
                    await asyncio.shield(joined)
                except asyncio.CancelledError as error:
                    if interrupted is None:
                        interrupted = error
            joined.result()
        for task in reads:
            self._reap_read(task)
        if bootstrap is not None and self._boot_task is bootstrap:
            self._reap_bootstrap(self._clock.monotonic_ns())
        if interrupted is not None:
            raise interrupted

    # -- the small reads ----------------------------------------------------------------------

    def _start_reads(self, now_mono_ns: int) -> None:
        free = MAX_READS - sum(1 for task in self._reads if not task.done())
        if free < 1:
            return
        for task in self._store.poll(now_mono_ns, free):
            read = asyncio.create_task(self._read(task), name=f"candles {task.symbol} {task.kind}")
            self._reads.add(read)
            read.add_done_callback(self._reap_read)

    def _reap_read(self, task: asyncio.Task[None]) -> None:
        """Observe an original completed read before releasing its retained ownership."""
        if task not in self._reads or not task.done():
            return
        if not task.cancelled():
            error = task.exception()
            if error is not None:
                self._counters.crashes += 1
                self._crashes.record(f"read task: {type(error).__name__}")
        self._reads.remove(task)

    async def _read(self, task: FetchTask) -> None:
        store = self._store
        venue = store.venue_of(task.symbol)
        if venue is None:
            store.abandon(task)
            return
        self._counters.reads_started += 1
        try:
            page = await self._rest.fetch_klines(
                venue, task.symbol, task.timeframe.value, task.limit, task.end_ms
            )
        except MarketRestError as error:
            self._counters.reads_failed += 1
            self._note_fault(error)
            store.fail(task, error)
        except asyncio.CancelledError:
            store.abandon(task)
            raise
        except Exception as error:  # noqa: BLE001 - counted; the read must always be handed back
            self._counters.reads_failed += 1
            self._counters.crashes += 1
            self._crashes.record(f"read: {type(error).__name__}")
            store.fail(task, None)
        else:
            self._counters.reads_done += 1
            try:
                store.complete(task, page)
            except Exception as error:  # noqa: BLE001 - counted; the read must always be handed back
                self._counters.crashes += 1
                self._crashes.record(f"complete: {type(error).__name__}")
                store.abandon(task)

    def _note_fault(self, error: MarketRestError) -> None:
        """A refusal of the pool, a 429 or a 418 holds back every read until the pool allows."""
        if error.fault not in _POOL_FAULTS:
            return
        banned = error.fault is MarketRestFault.BANNED
        wait = error.retry_after_ns or (BAN_DEFAULT_NS if banned else THROTTLE_DEFAULT_NS)
        self._block(wait)

    def _block(self, wait_ns: int) -> None:
        self._counters.pool_waits += 1
        self._blocked_until_ns = max(self._blocked_until_ns, self._clock.monotonic_ns() + wait_ns)

    # -- the bootstrap ------------------------------------------------------------------------

    def _maybe_bootstrap(self, now_mono_ns: int) -> None:
        """Read the history of the tracked symbols that have none, when the clock allows."""
        if now_mono_ns < self._boot_retry_ns:
            return
        pending = self._store.needs_history()
        if not pending:
            return
        exchange = self._exchange()
        if exchange is None:
            self._counters.clock_unusable += 1
            return
        venues = {
            symbol: venue
            for symbol in pending
            if (venue := self._store.venue_of(symbol)) is not None
        }
        try:
            plan = plan_history(
                [watch_tier(pending, self._settings.min_days)],
                exchange.now_ms,
                uncertainty_ms=exchange.uncertainty_ms,
            )
        except ValueError:
            self._counters.plan_refused += 1
            self._boot_retry_ns = now_mono_ns + BOOTSTRAP_RETRY_INITIAL_NS
            return
        self._counters.bootstraps_started += 1
        self._boot_symbols = pending
        self._boot_task = asyncio.create_task(
            self._bootstrap.run(plan, venues), name="candles bootstrap"
        )

    def _reap_bootstrap(self, now_mono_ns: int) -> None:
        """Take the result of a bootstrap run that has ended: mark the symbols, plan the retry."""
        task = self._boot_task
        if task is None or not task.done():
            return
        self._boot_task = None
        if task.cancelled():
            return
        error = task.exception()
        if error is not None:
            self._counters.crashes += 1
            self._crashes.record(f"bootstrap: {type(error).__name__}")
            self._retry_later(now_mono_ns, failed=True)
            return
        report = task.result()
        self._last_report = report
        self._counters.bootstrap_weight += report.weight_charged
        self._counters.bootstrap_pages += report.pages_fetched
        done = report.symbols_done()
        for symbol in self._boot_symbols:
            if symbol in done:
                self._store.mark_bootstrapped(symbol)
        unfinished = any(symbol not in done for symbol in self._boot_symbols)
        if report.stop is not None:
            self._block(report.retry_after_ns)
        if unfinished:
            self._counters.bootstraps_partial += 1
        else:
            self._counters.bootstraps_complete += 1
        self._retry_later(now_mono_ns, failed=unfinished)

    def _retry_later(self, now_mono_ns: int, *, failed: bool) -> None:
        if not failed:
            self._boot_failures = 0
            return
        self._boot_failures += 1
        exponent = min(self._boot_failures - 1, BOOTSTRAP_RETRY_MAX_EXPONENT)
        wait = min(BOOTSTRAP_RETRY_MAX_NS, BOOTSTRAP_RETRY_INITIAL_NS << exponent)
        self._boot_retry_ns = now_mono_ns + wait
