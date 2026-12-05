"""The history bootstrap: execute a ``HistoryPlan`` against REST inside the weight budget (asyncio).

"The hub has no bars for a symbol it has just started to watch: how does it get thirty days of 15m
bars, and a month of the other frames, without upsetting the exchange?" ``HistoryBootstrap`` runs
a plan of the pure planner (``trader_domain.candles.plan_history``): klines pages of 499 bars (2
weight each, decision D1), up to ``intel.history.concurrency`` series at the same time, every page
paced to ``intel.history.weight_per_min`` (600 by default: a quarter of the shared pool of 2400, so
that the hub keeps its room; the shared budget of the REST client still has the last word) and
charged to the one weight pool in lane DATA by the REST client itself. The universe in three
frames takes 8.2 minutes at that pace, all eight frames 22 minutes.

Owner document: MARKET_INTELLIGENCE.md section 5.1 (the candle pipeline: bootstrap by REST, further
    pages until the decision frames cover ``intel.history.min_days``) and section 3 (the REST
    budget); research/binance.md BX-RL-01 to BX-RL-03 (weights, 429, the IP ban); master-prompt.md
    M§13, M§73 (no invented data: a series is what the exchange sent) and M§75; the Phase 3 design
    of 2026-10-10 (decision D1 and task T14).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY. The only exchange call is ``fetch_klines``: a public
    GET. Results go to the ``CandleStore`` in memory only; nothing is persisted (decision D24).

How a series is read. The pages of one (symbol, timeframe) are read ONE AFTER THE OTHER, newest
first: the newest page ends at the last bar that was closed when the plan was made (``end_ms`` of
the plan), and every older page ends one millisecond before the oldest bar of the page before it
(``earlier_page_end_ms``; so the pages tile the history without overlap or hole, whatever the
exchange returned). A page shorter than asked ends the history (a new listing: complete, not an
error) and the later pages of that series are not requested. A bar that closes after the end of its
page (the forming bar of an answer that forgot to cut it) is dropped and counted. The run is
IDEMPOTENT: a bar that the store holds already and that agrees changes nothing, so running a plan
twice leaves the series as running it once.

What a failure does. A refusal by the local budget (nothing was sent) waits for the time the budget
names and asks again, up to ``MAX_REFUSALS_PER_PAGE`` times. A 429 or a 418 STOPS THE RUN: the pages
in flight end, nothing new starts, and the report says why and for how long to wait. A rejected
request (for example an invalid symbol) fails that series. A timeout, a reset connection, a 5xx or
an unreadable answer is tried again up to ``MAX_ATTEMPTS_PER_PAGE`` times with a growing wait, then
fails the series. A series that fails keeps the pages it has: they are whole pages from the newest
backwards, so the store is consistent. Every loop is bounded and everything is counted (rule G13).

LIVE 2026-10-11 (the review of task T8, 1m on both hosts): a page with ``endTime = first open - 1``
returns the 499 bars before it, contiguous with the page after it (wire finding W3, verified).
UNVERIFIED live (finding W8): that the 3m and 4h bars open at multiples of their length from the
epoch is a reading of the documents. If it is wrong the run says so loudly: a page whose bars all
fail the bucket check is counted (``bars_rejected``, with samples) and fails its series.

All waiting goes through the injected ``Waiter`` and all time through the injected ``Clock``; a run
that is cancelled leaves no task behind.
"""

import asyncio
from collections import deque
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from types import MappingProxyType
from typing import Annotated, Final, Protocol, Self

from pydantic import BaseModel, ConfigDict, Field

from trader.marketdata.candle_store import CandleStore, HistoryMerge, frame_pages
from trader.marketdata.health import SampleTally
from trader_domain.candles import (
    TIMEFRAMES,
    Candle,
    CandleKind,
    CandleSource,
    HistoryFrame,
    HistoryPlan,
    HistoryScope,
    HistoryTier,
    PageRequest,
    Timeframe,
    earlier_page_end_ms,
    page_ends_history,
    tier_for_scope,
)
from trader_domain.clock import NS_PER_S, Clock
from trader_domain.contract_family import ContractVenue
from trader_domain.market_models import KlinePage
from trader_domain.market_ports import MarketRestError, MarketRestFault, Waiter

MAX_MIN_DAYS: Final = 90
"""Engineering bound, no document id (it mirrors the registry): days of history a decision frame is
asked to cover."""

MAX_WEIGHT_PER_MIN: Final = 2400
"""Engineering bound, no document id (it mirrors the registry): the whole shared pool per minute."""

MAX_CONCURRENCY: Final = 16
"""Engineering bound, no document id (it mirrors the registry): series read at the same time."""

WINDOW_NS: Final = 60 * NS_PER_S
"""The pacing window: ``intel.history.weight_per_min`` is a limit per minute."""

MAX_REFUSALS_PER_PAGE: Final = 20
"""Engineering bound, no document id: waits for the local budget on one page before the run gives
up (the budget names its own wait, so this is minutes, never a spin)."""

MAX_ATTEMPTS_PER_PAGE: Final = 3
"""Engineering bound, no document id: tries of one page after a timeout or a server error."""

REFUSAL_FLOOR_NS: Final = 1 * NS_PER_S
"""Engineering bound, no document id: the shortest wait after a refusal (a refusal that names no
wait must not become a spin)."""

REFUSAL_DEFAULT_NS: Final = 5 * NS_PER_S
"""Engineering bound, no document id: the wait after a refusal that names none."""

RETRY_INITIAL_NS: Final = 2 * NS_PER_S
"""Engineering bound, no document id: the first wait after a failed page (it doubles)."""

THROTTLE_DEFAULT_NS: Final = 30 * NS_PER_S
"""Engineering bound, no document id: reported after a 429 that names no wait."""

BAN_DEFAULT_NS: Final = 120 * NS_PER_S
"""Engineering bound, no document id: reported after a 418 that names no wait."""

POOL_RELIEF_NS: Final = 1 * NS_PER_S
"""Engineering bound, no document id: how long a page waits before it asks the shared pool again
when the pool has no room for it beside the reserve of the hub's urgent reads."""

type PoolRoom = Callable[[int], bool]
"""True when the shared weight pool has room for a request of this weight while keeping the reserve
of the hub's urgent reads free (hardening finding H6-F1)."""

HISTORY_SETTINGS_KEYS: Final = MappingProxyType(
    {
        "intel.history.min_days": "min_days",
        "intel.history.weight_per_min": "weight_per_min",
        "intel.history.concurrency": "concurrency",
    }
)
"""Registry key name -> ``HistorySettings`` field, for every key the bootstrap reads."""


class HistorySettings(BaseModel):
    """The numbers of the history bootstrap, NO defaults (the registry has the only ones).

    ``min_days`` is ``intel.history.min_days`` (days of closed bars the decision frames must
    cover), ``weight_per_min`` is ``intel.history.weight_per_min`` and ``concurrency`` is
    ``intel.history.concurrency``.
    """

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    min_days: Annotated[int, Field(strict=True, ge=1, le=MAX_MIN_DAYS)]
    weight_per_min: Annotated[int, Field(strict=True, ge=1, le=MAX_WEIGHT_PER_MIN)]
    concurrency: Annotated[int, Field(strict=True, ge=1, le=MAX_CONCURRENCY)]

    @classmethod
    def from_values(cls, values: Mapping[str, object]) -> Self:
        """Build the settings from registry values (key name -> value); other keys are ignored.

        Raises:
            ValueError: a key of ``HISTORY_SETTINGS_KEYS`` is missing or has the wrong type.
                Nothing is defaulted.
        """
        missing = [key for key in HISTORY_SETTINGS_KEYS if key not in values]
        if missing:
            raise ValueError("history keys missing: " + ", ".join(missing))
        return cls.model_validate(
            {name: values[key] for key, name in HISTORY_SETTINGS_KEYS.items()}
        )


# ---------------------------------------------------------------------------------------------
# Tiers
# ---------------------------------------------------------------------------------------------


def watch_tier(symbols: Iterable[str], min_days: int) -> HistoryTier:
    """The tier of the watch set: all eight frames, the decision frames ``min_days`` deep.

    One page of every frame, and for 15m, 1h and 4h as many pages as it takes to cover
    ``min_days`` (30 days: 6, 2 and 1 pages). Per symbol that is 14 pages and 28 weight.
    """
    frames = tuple(HistoryFrame(frame, frame_pages(frame, min_days)) for frame in TIMEFRAMES)
    return HistoryTier(name=HistoryScope.WATCH.value, symbols=tuple(symbols), frames=frames)


def tier_of(scope: HistoryScope, symbols: Iterable[str], min_days: int) -> HistoryTier:
    """The tier of a scope: the watch scope as ``watch_tier``, the others one page per frame."""
    if scope is HistoryScope.WATCH:
        return watch_tier(symbols, min_days)
    return tier_for_scope(scope, symbols)


# ---------------------------------------------------------------------------------------------
# The pace
# ---------------------------------------------------------------------------------------------


class WeightPacer:
    """Admits weight at no more than ``per_minute`` in any sliding minute (on the injected clock).

    ``acquire(weight)`` returns at once when the weight fits in the minute that ends now, and
    otherwise waits (through the ``Waiter``) until enough of the oldest charges have left the
    window. A request that is heavier than a whole minute is admitted alone, when nothing else is
    in the window. ``refund`` takes a charge back (a request the local budget refused was never
    sent). Not thread safe: one owner, the asyncio loop.

    ``room`` (optional) asks the SHARED pool too: a request whose weight does not fit beside the
    reserve of the hub's urgent reads waits ``POOL_RELIEF_NS`` and asks again. Without it the pace
    alone admitted a whole minute at once, and with 25 watched symbols the book snapshots of a
    reconnect were the reads the pool refused (hardening finding H6-F1).
    """

    def __init__(
        self, clock: Clock, waiter: Waiter, per_minute: int, room: PoolRoom | None = None
    ) -> None:
        """Create a pacer that admits ``per_minute`` weight a minute (and asks ``room``)."""
        if type(per_minute) is not int or per_minute < 1:
            raise ValueError("per_minute must be an int of at least 1")
        self._clock = clock
        self._waiter = waiter
        self._room = room
        self._pool_waits = 0
        self._limit = per_minute
        self._charges: deque[tuple[int, int, int]] = deque()
        self._used = 0
        self._sequence = 0
        self._charged = 0
        self._peak = 0

    @property
    def charged(self) -> int:
        """The weight admitted so far (refunds taken off)."""
        return self._charged

    @property
    def peak_per_minute(self) -> int:
        """The most weight the window of one minute ever held."""
        return self._peak

    @property
    def pool_waits(self) -> int:
        """How often a request waited because the shared pool had no room beside the reserve."""
        return self._pool_waits

    async def acquire(self, weight: int) -> int:
        """Wait until ``weight`` fits in the minute, charge it, and return the charge's number."""
        if type(weight) is not int or weight < 1:
            raise ValueError("weight must be an int of at least 1")
        while True:
            now = self._clock.monotonic_ns()
            self._expire(now)
            if self._used and self._used + weight > self._limit:
                await self._waiter.wait_until(self._charges[0][1] + WINDOW_NS)
                continue
            if self._room is not None and not self._room(weight):
                self._pool_waits += 1
                await self._waiter.wait_until(now + POOL_RELIEF_NS)
                continue
            self._sequence += 1
            self._charges.append((self._sequence, now, weight))
            self._used += weight
            self._charged += weight
            self._peak = max(self._peak, self._used)
            return self._sequence

    def refund(self, charge: int) -> None:
        """Take a charge back (nothing was sent). A charge that has left the window is gone."""
        for position, (number, _, weight) in enumerate(self._charges):
            if number == charge:
                del self._charges[position]
                self._used -= weight
                self._charged -= weight
                return

    def _expire(self, now_ns: int) -> None:
        while self._charges and now_ns - self._charges[0][1] >= WINDOW_NS:
            self._used -= self._charges.popleft()[2]


# ---------------------------------------------------------------------------------------------
# The report
# ---------------------------------------------------------------------------------------------


class KlineReader(Protocol):
    """The one REST read the bootstrap needs: ``fetch_klines`` (a ``MarketRest`` fits)."""

    async def fetch_klines(
        self, venue: ContractVenue, symbol: str, timeframe: str, limit: int, end_ms: int | None
    ) -> KlinePage:
        """Closed bars of one frame, oldest first; raises ``MarketRestError`` on failure."""
        ...


class SeriesState(StrEnum):
    """How the reading of one series ended."""

    COMPLETE = "COMPLETE"
    """Every planned page was read."""
    SHORT = "SHORT"
    """A page was shorter than asked: that is the whole history (a new listing)."""
    PARTIAL = "PARTIAL"
    """Some pages were read, then the run stopped or the series failed."""
    FAILED = "FAILED"
    """No page could be used."""
    NOT_STARTED = "NOT_STARTED"
    """The run stopped before the series began."""


class StopReason(StrEnum):
    """Why a run stopped before the end of the plan."""

    THROTTLED = "THROTTLED"
    """HTTP 429: wait ``retry_after_ns`` before any other request."""
    BANNED = "BANNED"
    """HTTP 418: the IP is banned; wait ``retry_after_ns``."""
    BUDGET_EXHAUSTED = "BUDGET_EXHAUSTED"
    """The local budget kept refusing the same page (``MAX_REFUSALS_PER_PAGE`` waits)."""


@dataclass(frozen=True, slots=True)
class SeriesOutcome:
    """What became of one (symbol, timeframe): the state, the pages and bars read, the reason."""

    symbol: str
    timeframe: Timeframe
    state: SeriesState
    pages: int
    bars: int
    first_open_ms: int | None
    reason: str = ""


@dataclass(frozen=True, slots=True)
class HistoryProgress:
    """A snapshot of a run, given to the progress callback after every page and at the end."""

    pages_planned: int
    pages_done: int
    weight_planned: int
    weight_charged: int
    series_planned: int
    series_done: int
    bars_added: int
    elapsed_ns: int


@dataclass(frozen=True, slots=True)
class HistoryReport:
    """The result of a run. ``complete`` is True only when no series failed and nothing stopped it.

    ``weight_charged`` is what the pacer admitted (a request the local budget refused is taken
    off); ``peak_weight_per_min`` is the most weight any minute of the run held. ``pages_skipped``
    counts planned pages that were not requested (a short history, a failed series, a stop).
    """

    pages_planned: int
    weight_planned: int
    pages_fetched: int
    pages_skipped: int
    weight_charged: int
    peak_weight_per_min: int
    series: tuple[SeriesOutcome, ...]
    stop: StopReason | None
    retry_after_ns: int
    refusals_waited: int
    retries: int
    bars_added: int
    bars_unchanged: int
    bars_replaced: int
    bars_refused: int
    bars_rejected: int
    beyond_end: int
    progress_errors: int
    max_in_flight: int
    elapsed_ns: int
    samples: tuple[str, ...] = ()

    @property
    def complete(self) -> bool:
        """True when the run was not stopped and every series is COMPLETE or SHORT."""
        done = (SeriesState.COMPLETE, SeriesState.SHORT)
        return self.stop is None and all(item.state in done for item in self.series)

    def symbols_done(self) -> frozenset[str]:
        """The symbols all of whose series are COMPLETE or SHORT."""
        done = (SeriesState.COMPLETE, SeriesState.SHORT)
        bad = {item.symbol for item in self.series if item.state not in done}
        return frozenset({item.symbol for item in self.series}) - bad


type ProgressCallback = Callable[[HistoryProgress], None]
"""Told after every page and once at the end; a callback that raises is counted and ignored."""


# ---------------------------------------------------------------------------------------------
# The workers
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class SeriesJob:
    """The pages of one (symbol, timeframe), newest first, and the venue to read them from."""

    symbol: str
    timeframe: Timeframe
    venue: ContractVenue | None
    pages: tuple[PageRequest, ...]


def split_plan(plan: HistoryPlan, venues: Mapping[str, ContractVenue]) -> list[SeriesJob]:
    """The series of a plan, in plan order, each with its pages (newest first)."""
    grouped: dict[tuple[str, Timeframe], list[PageRequest]] = {}
    for page in plan.pages:
        grouped.setdefault((page.symbol, page.timeframe), []).append(page)
    return [
        SeriesJob(symbol, timeframe, venues.get(symbol), tuple(pages))
        for (symbol, timeframe), pages in grouped.items()
    ]


@dataclass(slots=True)
class RunState:
    """The state a run shares between its workers: the pacer, the counters and the stop reason."""

    pacer: WeightPacer
    plan: HistoryPlan
    series_planned: int
    started_ns: int
    progress: ProgressCallback | None
    stop: StopReason | None = None
    retry_after_ns: int = 0
    pages_fetched: int = 0
    refusals_waited: int = 0
    retries: int = 0
    bars_added: int = 0
    bars_unchanged: int = 0
    bars_replaced: int = 0
    bars_refused: int = 0
    bars_rejected: int = 0
    beyond_end: int = 0
    progress_errors: int = 0
    series_done: int = 0
    in_flight: int = 0
    max_in_flight: int = 0
    samples: SampleTally = field(default_factory=SampleTally)

    def is_stopped(self) -> bool:
        """True once a 429, a 418 or an exhausted budget has stopped the run."""
        return self.stop is not None

    def request_stop(self, reason: StopReason, retry_after_ns: int) -> None:
        """Stop the run (the first reason stands)."""
        if self.stop is None:
            self.stop = reason
            self.retry_after_ns = retry_after_ns

    def take(self, merge: HistoryMerge) -> None:
        """Add what the store did with a page to the totals."""
        self.bars_added += merge.added
        self.bars_unchanged += merge.unchanged
        self.bars_replaced += merge.replaced
        self.bars_refused += merge.refused


class _Failure:
    """A page that could not be read: why, and whether the run was stopped (not its own fault)."""

    __slots__ = ("reason", "stopped")

    def __init__(self, reason: str, *, stopped: bool = False) -> None:
        """Describe the failure."""
        self.reason = reason
        self.stopped = stopped


@dataclass(slots=True)
class _Trace:
    """What one series has read so far."""

    pages: int = 0
    bars: int = 0
    first_open: int | None = None


class PagingWorker:
    """Reads the series of a plan one after the other: pace, refusals, retries, chaining, storing.

    One worker reads ONE series at a time, page by page, newest first. Workers share a run (the
    pacer and the counters) and a store; ``HistoryBootstrap`` starts as many as
    ``intel.history.concurrency``.
    """

    def __init__(
        self, run: RunState, rest: KlineReader, store: CandleStore, clock: Clock, waiter: Waiter
    ) -> None:
        """Create a worker over a run's shared state."""
        self._run = run
        self._rest = rest
        self._store = store
        self._clock = clock
        self._waiter = waiter

    async def read_series(self, job: SeriesJob) -> SeriesOutcome:
        """Read all pages of a series (or as many as the run allows) and say how it ended."""
        trace = _Trace()
        venue = job.venue
        if venue is None:
            return _outcome(job, SeriesState.FAILED, trace, "no venue")
        end_ms = job.pages[0].end_ms
        for request in job.pages:
            ended = await self._read_one(job, venue, request, end_ms, trace)
            if ended is not None:
                return ended
            if trace.first_open is None:
                return _outcome(job, SeriesState.FAILED, trace, "page without bars")
            end_ms = earlier_page_end_ms(trace.first_open)
        return _outcome(job, SeriesState.COMPLETE, trace, "")

    async def _read_one(
        self,
        job: SeriesJob,
        venue: ContractVenue,
        request: PageRequest,
        end_ms: int | None,
        trace: _Trace,
    ) -> SeriesOutcome | None:
        """Read and store one page; the outcome of the series if it ends here, else None."""
        run = self._run
        if run.is_stopped():
            return _outcome(job, _stopped_state(trace), trace, "stopped")
        page = await self._read_page(venue, request, end_ms)
        if isinstance(page, _Failure):
            state = SeriesState.PARTIAL if trace.pages else SeriesState.FAILED
            if page.stopped:
                state = _stopped_state(trace)
            return _outcome(job, state, trace, page.reason)
        stored = self._store_page(job, page, end_ms)
        if stored is None:
            return _outcome(job, SeriesState.FAILED, trace, "bars rejected")
        trace.pages += 1
        trace.bars += stored
        run.pages_fetched += 1
        self._report_progress()
        if not page.bars or page_ends_history(page):
            trace.first_open = page.bars[0].open_time_ms if page.bars else trace.first_open
            return _outcome(job, SeriesState.SHORT, trace, "")
        first = page.bars[0].open_time_ms
        if trace.first_open is not None and first >= trace.first_open:
            return _outcome(job, SeriesState.PARTIAL, trace, "no progress")
        trace.first_open = first
        return None

    # -- one page -----------------------------------------------------------------------------

    async def _read_page(
        self, venue: ContractVenue, request: PageRequest, end_ms: int | None
    ) -> KlinePage | _Failure:
        """One page: paced, tried again after a refusal or a transient fault, else a failure."""
        run = self._run
        refusals = attempts = 0
        while True:
            if run.is_stopped():
                return _Failure("stopped", stopped=True)
            charge = await run.pacer.acquire(request.weight)
            if run.is_stopped():
                run.pacer.refund(charge)
                return _Failure("stopped", stopped=True)
            try:
                return await self._call(venue, request, end_ms)
            except MarketRestError as error:
                failure = self._judge(error, charge, refusals, attempts)
                if failure is not None:
                    return failure
                refused = error.fault is MarketRestFault.BUDGET_REFUSED
                wait_ns = _refusal_wait_ns(error) if refused else RETRY_INITIAL_NS << attempts
            if refused:
                refusals += 1
            else:
                attempts += 1
                run.retries += 1
            await self._waiter.wait_until(self._clock.monotonic_ns() + wait_ns)

    async def _call(
        self, venue: ContractVenue, request: PageRequest, end_ms: int | None
    ) -> KlinePage:
        run = self._run
        run.in_flight += 1
        run.max_in_flight = max(run.max_in_flight, run.in_flight)
        try:
            return await self._rest.fetch_klines(
                venue, request.symbol, request.timeframe.value, request.limit, end_ms
            )
        finally:
            run.in_flight -= 1

    def _judge(
        self, error: MarketRestError, charge: int, refusals: int, attempts: int
    ) -> _Failure | None:
        """None when the page is to be tried again; else the failure that ends the series."""
        run = self._run
        fault = error.fault
        wait = error.retry_after_ns or 0
        if fault is MarketRestFault.BUDGET_REFUSED:
            run.pacer.refund(charge)  # nothing was sent
            run.refusals_waited += 1
            if refusals + 1 >= MAX_REFUSALS_PER_PAGE:
                run.request_stop(StopReason.BUDGET_EXHAUSTED, wait or REFUSAL_DEFAULT_NS)
                return _Failure("budget refused too often", stopped=True)
            return None
        if fault in (MarketRestFault.THROTTLED, MarketRestFault.BANNED):
            banned = fault is MarketRestFault.BANNED
            run.request_stop(
                StopReason.BANNED if banned else StopReason.THROTTLED,
                wait or (BAN_DEFAULT_NS if banned else THROTTLE_DEFAULT_NS),
            )
            return _Failure(fault.value, stopped=True)
        run.samples.record(f"{fault.value} {error}")
        if fault is MarketRestFault.REJECTED:
            return _Failure("rejected")
        if attempts + 1 >= MAX_ATTEMPTS_PER_PAGE:
            return _Failure(fault.value)
        return None

    # -- storing ------------------------------------------------------------------------------

    def _store_page(self, job: SeriesJob, page: KlinePage, end_ms: int | None) -> int | None:
        """Put the bars of a page into the store; the bars stored, or None if all were rejected."""
        run = self._run
        candles: list[Candle] = []
        for bar in page.bars:
            if end_ms is not None and bar.close_time_ms > end_ms:
                run.beyond_end += 1  # the forming bar of an answer that was not cut
                continue
            try:
                candles.append(
                    Candle.from_bar(
                        symbol=job.symbol,
                        timeframe=job.timeframe,
                        kind=CandleKind.TRADE,
                        source=CandleSource.REST,
                        bar=bar,
                        closed=True,
                    )
                )
            except ValueError:
                run.bars_rejected += 1
                run.samples.record(f"{job.symbol} {job.timeframe.value} bar {bar.open_time_ms}")
        if page.bars and not candles:
            return None
        run.take(self._store.add_history(job.symbol, job.timeframe, candles))
        return len(candles)

    def _report_progress(self) -> None:
        run = self._run
        if run.progress is None:
            return
        try:
            run.progress(_progress(run, self._clock.monotonic_ns()))
        except Exception:  # noqa: BLE001 - a broken display must not stop the run; it is counted
            run.progress_errors += 1


def _refusal_wait_ns(error: MarketRestError) -> int:
    """The wait after a refusal of the local budget: what it named, never less than a second."""
    return max(REFUSAL_FLOOR_NS, error.retry_after_ns or REFUSAL_DEFAULT_NS)


def _stopped_state(trace: _Trace) -> SeriesState:
    return SeriesState.PARTIAL if trace.pages else SeriesState.NOT_STARTED


def _outcome(job: SeriesJob, state: SeriesState, trace: _Trace, reason: str) -> SeriesOutcome:
    return SeriesOutcome(
        job.symbol, job.timeframe, state, trace.pages, trace.bars, trace.first_open, reason
    )


def _progress(run: RunState, now_ns: int) -> HistoryProgress:
    return HistoryProgress(
        pages_planned=len(run.plan.pages),
        pages_done=run.pages_fetched,
        weight_planned=run.plan.total_weight,
        weight_charged=run.pacer.charged,
        series_planned=run.series_planned,
        series_done=run.series_done,
        bars_added=run.bars_added,
        elapsed_ns=now_ns - run.started_ns,
    )


# ---------------------------------------------------------------------------------------------
# The bootstrap
# ---------------------------------------------------------------------------------------------


class HistoryBootstrap:
    """Executes a ``HistoryPlan``: paced, bounded, idempotent, into the ``CandleStore``."""

    def __init__(
        self,
        rest: KlineReader,
        store: CandleStore,
        clock: Clock,
        waiter: Waiter,
        settings: HistorySettings,
        room: PoolRoom | None = None,
    ) -> None:
        """Create a bootstrap; nothing is read before ``run``.

        ``room`` keeps the reserve of the hub's urgent reads free in the shared pool (see
        ``WeightPacer``); the hub passes it, a command that runs no hub need not.
        """
        self._rest = rest
        self._store = store
        self._clock = clock
        self._waiter = waiter
        self._settings = settings
        self._room = room

    async def run(
        self,
        plan: HistoryPlan,
        venues: Mapping[str, ContractVenue],
        *,
        progress: ProgressCallback | None = None,
    ) -> HistoryReport:
        """Read every page of ``plan``; ``venues`` says which host serves each symbol.

        The symbols must be tracked by the store. The run ends when the plan is done, when a 429
        or a 418 stops it, or when it is cancelled (a cancelled run leaves no task behind). The
        report says what was read and what was not.
        """
        pacer = WeightPacer(self._clock, self._waiter, self._settings.weight_per_min, self._room)
        jobs = split_plan(plan, venues)
        run = RunState(
            pacer=pacer,
            plan=plan,
            series_planned=len(jobs),
            started_ns=self._clock.monotonic_ns(),
            progress=progress,
        )
        queue = deque(jobs)
        outcomes: list[SeriesOutcome] = []
        if jobs:
            async with asyncio.TaskGroup() as group:
                for _ in range(min(self._settings.concurrency, len(jobs))):
                    group.create_task(self._work(run, queue, outcomes))
        outcomes.extend(_unstarted(job) for job in queue)
        if progress is not None:
            self._final_progress(run, progress)
        return self._report(run, outcomes)

    async def _work(
        self, run: RunState, queue: deque[SeriesJob], outcomes: list[SeriesOutcome]
    ) -> None:
        worker = PagingWorker(run, self._rest, self._store, self._clock, self._waiter)
        while queue and not run.is_stopped():
            job = queue.popleft()
            try:
                outcome = await worker.read_series(job)
            except (ValueError, TypeError) as error:
                run.samples.record(f"{job.symbol} {job.timeframe.value} {type(error).__name__}")
                outcome = _outcome(job, SeriesState.FAILED, _Trace(), type(error).__name__)
            outcomes.append(outcome)
            run.series_done += 1

    def _final_progress(self, run: RunState, progress: ProgressCallback) -> None:
        try:
            progress(_progress(run, self._clock.monotonic_ns()))
        except Exception:  # noqa: BLE001 - a broken display must not hide the report
            run.progress_errors += 1

    def _report(self, run: RunState, outcomes: Sequence[SeriesOutcome]) -> HistoryReport:
        planned = len(run.plan.pages)
        return HistoryReport(
            pages_planned=planned,
            weight_planned=run.plan.total_weight,
            pages_fetched=run.pages_fetched,
            pages_skipped=planned - run.pages_fetched,
            weight_charged=run.pacer.charged,
            peak_weight_per_min=run.pacer.peak_per_minute,
            series=tuple(outcomes),
            stop=run.stop,
            retry_after_ns=run.retry_after_ns,
            refusals_waited=run.refusals_waited,
            retries=run.retries,
            bars_added=run.bars_added,
            bars_unchanged=run.bars_unchanged,
            bars_replaced=run.bars_replaced,
            bars_refused=run.bars_refused,
            bars_rejected=run.bars_rejected,
            beyond_end=run.beyond_end,
            progress_errors=run.progress_errors,
            max_in_flight=run.max_in_flight,
            elapsed_ns=self._clock.monotonic_ns() - run.started_ns,
            samples=run.samples.samples,
        )


def _unstarted(job: SeriesJob) -> SeriesOutcome:
    return SeriesOutcome(job.symbol, job.timeframe, SeriesState.NOT_STARTED, 0, 0, None, "stopped")
