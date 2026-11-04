"""The refreshers: the listing, the trading schedule, and the mark price fallback (asyncio shells).

"Which contracts exist, which market sessions are open, and what does the hub do when the mark
price stream dies?" Three small loops answer, each by one public REST read, each bounded and
counted, none of them able to block the hub:

* ``UniverseRefresher``: ``exchangeInfo`` of both hosts at start and every
  ``data.exchange_info.refresh_s`` (300 s; 60 s around a quarterly delivery, which the tracker
  decides), hands each listing to the state store and the universe tracker and tells the hub what
  changed. A failed read is retried with a backoff (5 s doubling to 60 s; the wait the answer
  names after a 429 or a 418).
* ``ScheduleKeeper``: ``tradingSchedule`` at start and every 30 minutes. The stream
  ``tradingSession`` is the source of the session of each market group; the schedule is the
  fallback for a group the stream has not described lately and the cross-check for the others (a
  disagreement is counted, nothing is changed). A session only ANNOTATES a quiet symbol (decision
  D18); it never turns a stale one into a quiet one, so a failed read costs nothing.
* ``MarkFallback``: while the mark price heartbeat (the ``!markPrice@arr`` stream) is dead for
  ``data.max_age_ms.mark``, the all-symbol ``premiumIndex`` of both hosts is read every 10 s
  (weight 10 each) and stored with ``source`` REST; the model shows those marks as LAGGING
  (``MARK_FROM_REST``) and accepts them for ``data.max_age_ms.mark_rest`` (rule MD-10).

Owner document: MARKET_INTELLIGENCE.md section 4 (the universe, the refresh of ``exchangeInfo``)
    and section 11 (MD-10, MD-16); research/binance.md BX-RL-01 to BX-RL-03 (weights, 429, 418),
    BX-CFG-17 (the refresh of ``exchangeInfo``); the Phase 3 design of 2026-10-10 (decisions D15,
    D18 and D23, tasks T10 and T13).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY. Only public GETs: ``fetch_listing``,
    ``fetch_trading_schedule`` and ``fetch_mark_prices``.

Not thread safe: one owner, the asyncio loop of the hub.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field, replace
from typing import Final

from trader.marketdata.health import SampleTally
from trader.marketdata.state import ListingApplied, MarketStateStore, Receipt
from trader.marketdata.universe import UniverseTracker, UniverseUpdate
from trader_domain.clock import NS_PER_MS, NS_PER_S, Clock, OffsetEstimate
from trader_domain.contract_family import ContractVenue, SessionGroup
from trader_domain.market_models import SessionState, TradingSchedule
from trader_domain.market_ports import (
    ListingSource,
    MarketRest,
    MarketRestError,
    MarketRestFault,
    MarkPriceEvents,
    SessionEvent,
    Waiter,
)
from trader_domain.market_source import MarketControlKind, _SourceFamily, _SourceOperations

TICK_NS: Final = NS_PER_S
"""Engineering bound, no document id: how often the loops look at the clock."""

VENUES: Final = (ContractVenue.USD_M, ContractVenue.COIN_M)

RETRY_INITIAL_NS: Final = 5 * NS_PER_S
"""Engineering bound, no document id: the first wait after a read that failed."""

RETRY_MAX_NS: Final = 60 * NS_PER_S
"""Engineering bound, no document id: the longest wait after repeated failures."""

RETRY_MAX_EXPONENT: Final = 4
"""Engineering bound, no document id: the wait stops doubling after this many failures."""

THROTTLE_DEFAULT_WAIT_NS: Final = 30 * NS_PER_S
"""Engineering bound, no document id: the wait after a 429 or a budget refusal without a wait."""

BAN_DEFAULT_WAIT_NS: Final = 120 * NS_PER_S
"""Engineering bound, no document id: the wait after a 418 without a wait."""

SCHEDULE_REFRESH_NS: Final = 30 * 60 * NS_PER_S
"""Phase 3 task T13: the trading schedule is read at start and every 30 minutes."""

SESSION_FRESH_NS: Final = 120 * NS_PER_S
"""Engineering bound, no document id: a session the stream described within this long is the
stream's to keep; the schedule only cross-checks it."""

FALLBACK_PERIOD_NS: Final = 10 * NS_PER_S
"""Phase 3 task T13: while the mark heartbeat is dead the mark prices are polled every 10 s."""

SCHEDULE_STREAM: Final = "rest/tradingSchedule"
"""The name under which a REST session enters the state store (printable, no whitespace)."""

MARK_FALLBACK_STREAM: Final = "rest/premiumIndex"
"""The name under which REST mark prices enter the state store (printable, no whitespace)."""

_POOL_FAULTS: Final = frozenset(
    {MarketRestFault.THROTTLED, MarketRestFault.BANNED, MarketRestFault.BUDGET_REFUSED}
)

type ListingHook = Callable[[UniverseUpdate, ListingApplied], Awaitable[None]]
"""Told after each listing was taken: what changed, and what the store did with it."""


def retry_wait_ns(error: MarketRestError, failures: int) -> int:
    """The wait after the ``failures``-th failed read in a row.

    A 429, a 418 or a refusal of the pool waits for the time the answer names (30 s and 120 s
    when it names none); any other failure waits 5 s, doubling to 60 s.
    """
    if error.fault in _POOL_FAULTS:
        if error.retry_after_ns:
            return error.retry_after_ns
        banned = error.fault is MarketRestFault.BANNED
        return BAN_DEFAULT_WAIT_NS if banned else THROTTLE_DEFAULT_WAIT_NS
    exponent = min(max(failures - 1, 0), RETRY_MAX_EXPONENT)
    return min(RETRY_MAX_NS, RETRY_INITIAL_NS << exponent)


# ---------------------------------------------------------------------------------------------
# The listing
# ---------------------------------------------------------------------------------------------


@dataclass(slots=True)
class UniverseCounters:
    """What the universe refresher did, as plain counts (``failures`` is by fault value)."""

    listings: int = 0
    failures: dict[str, int] = field(default_factory=dict)


class UniverseRefresher:
    """Reads the listing of each host on schedule and tells the hub (see the module docstring)."""

    def __init__(
        self,
        rest: MarketRest,
        clock: Clock,
        waiter: Waiter,
        store: MarketStateStore,
        tracker: UniverseTracker,
        hook: ListingHook,
    ) -> None:
        """Create a refresher; nothing is read before ``run`` or ``read_once``."""
        self._source_operations = _SourceOperations(self)
        self._rest = rest
        self._clock = clock
        self._waiter = waiter
        self._store = store
        self._tracker = tracker
        self._hook = hook
        self._counters = UniverseCounters()
        self._retry_at: dict[ContractVenue, int] = {}
        self._failures: dict[ContractVenue, int] = {}
        self._samples = SampleTally()

    @property
    def counters(self) -> UniverseCounters:
        """A copy of the counters."""
        return replace(self._counters, failures=dict(self._counters.failures))

    @property
    def failure_samples(self) -> tuple[str, ...]:
        """Up to three printable notes on failed reads."""
        return self._samples.samples

    async def run(self) -> None:
        """Read the listings on schedule until cancelled."""
        while True:
            now = self._clock.monotonic_ns()
            await self.step(now)
            await self._waiter.wait_until(now + TICK_NS)

    async def step(self, now_mono_ns: int) -> None:
        """One turn: read every host whose listing is due and not waiting after a failure."""
        utc_ns = self._clock.now_utc_ns()
        for venue in VENUES:
            waiting = now_mono_ns < self._retry_at.get(venue, 0)
            if not waiting and self._tracker.refresh_due(venue, now_mono_ns, utc_ns):
                await self.read_once(venue)

    async def read_once(self, venue: ContractVenue) -> bool:
        """Read the listing of one host now; False when the read failed."""
        try:
            listing = await self._rest.fetch_listing(venue)
        except MarketRestError as error:
            self._fail(venue, error)
            return False
        source_operation = self._source_operations._begin(  # noqa: SLF001 - fixed native producer/controller private protocol
            _SourceFamily.LISTING,
            ("LISTING_READ", venue.value),
            "UniverseRefresher.read_once",
            control=MarketControlKind.LISTING_CHANGED
            if self._store._listing_changed(listing)  # noqa: SLF001 - fixed native producer/controller private protocol
            else None,
        )
        try:
            now = self._clock.monotonic_ns()
            applied = self._store.set_listing(listing)
            update = self._tracker.update(listing, now)
            self._failures[venue] = 0
            self._counters.listings += 1
            # This real composite point ends before fallible downstream replanning.
            self._source_operations._complete(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol
            self._source_operations._end(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol
            await self._hook(update, applied)
            return True  # noqa: TRY300 - return evaluation remains inside the producer failure fence
        except BaseException:
            self._source_operations._abort(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol
            raise
        finally:
            self._source_operations._end(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol

    def _fail(self, venue: ContractVenue, error: MarketRestError) -> None:
        failures = self._failures.get(venue, 0) + 1
        self._failures[venue] = failures
        fault = error.fault.value
        self._counters.failures[fault] = self._counters.failures.get(fault, 0) + 1
        self._samples.record(f"{venue.value} {fault}")
        self._retry_at[venue] = self._clock.monotonic_ns() + retry_wait_ns(error, failures)


# ---------------------------------------------------------------------------------------------
# The trading schedule
# ---------------------------------------------------------------------------------------------


@dataclass(slots=True)
class ScheduleCounters:
    """What the schedule keeper did, as plain counts."""

    reads: int = 0
    failures: int = 0
    applied: int = 0
    confirmed: int = 0
    mismatches: int = 0
    unknown_groups: int = 0


class ScheduleKeeper:
    """Reads ``tradingSchedule`` every 30 minutes; fallback and cross-check only, never blocking."""

    def __init__(
        self,
        rest: MarketRest,
        clock: Clock,
        waiter: Waiter,
        store: MarketStateStore,
        estimate: Callable[[], OffsetEstimate | None],
    ) -> None:
        """Create a keeper; ``estimate`` gives the clock estimate (the exchange time of "now")."""
        self._source_operations = _SourceOperations(self)
        self._rest = rest
        self._clock = clock
        self._waiter = waiter
        self._store = store
        self._estimate = estimate
        self._counters = ScheduleCounters()
        self._next_at = 0
        self._source_schedule: TradingSchedule | None = None
        self._source_schedule_mono: int | None = None
        self._failures = 0
        self._samples = SampleTally()

    @property
    def counters(self) -> ScheduleCounters:
        """A copy of the counters."""
        return replace(self._counters)

    @property
    def mismatch_samples(self) -> tuple[str, ...]:
        """Up to three notes on groups where the stream and the schedule disagreed."""
        return self._samples.samples

    async def run(self) -> None:
        """Read the schedule at start and every 30 minutes until cancelled."""
        while True:
            now = self._clock.monotonic_ns()
            if now >= self._next_at:
                await self.read_once()
            await self._waiter.wait_until(now + TICK_NS)

    async def read_once(self) -> bool:
        """Read the schedule now; False when the read failed (nothing changes then)."""
        try:
            schedule = await self._rest.fetch_trading_schedule()
        except MarketRestError as error:
            self._failures += 1
            self._counters.failures += 1
            self._next_at = self._clock.monotonic_ns() + retry_wait_ns(error, self._failures)
            return False
        source_operation = self._source_operations._begin(  # noqa: SLF001 - fixed native producer/controller private protocol
            _SourceFamily.SCHEDULE,
            ("SCHEDULE",),
            "ScheduleKeeper.read_once",
            control=MarketControlKind.SESSION_CHANGED
            if self._source_schedule is None or self._source_schedule.sessions != schedule.sessions
            else None,
        )
        try:
            now = self._clock.monotonic_ns()
            self._failures = 0
            self._counters.reads += 1
            self._next_at = now + SCHEDULE_REFRESH_NS
            self._source_schedule = schedule
            self._source_schedule_mono = now
            present_ms = self._present_ms()
            held = self._held_sessions()
            for group in SessionGroup:
                if group is SessionGroup.NONE:
                    continue
                state = schedule.state_at(group, present_ms)
                if state is None:
                    self._counters.unknown_groups += 1
                else:
                    self._take(group, state, held.get(group), now)
            self._source_operations._complete(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol
            return True  # noqa: TRY300 - return evaluation remains inside the producer failure fence
        except BaseException:
            self._source_operations._abort(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol
            raise
        finally:
            self._source_operations._end(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol

    def _present_ms(self) -> int:
        """The best present time there is: the exchange's when the clock estimate allows it."""
        estimate = self._estimate()
        offset_ns = 0
        if estimate is not None and estimate.usable_for_signing and estimate.offset_ns is not None:
            offset_ns = estimate.offset_ns
        return (self._clock.now_utc_ns() + offset_ns) // NS_PER_MS

    def _held_sessions(self) -> dict[SessionGroup, tuple[SessionState, int]]:
        """The newest session each group holds in the store, with the moment it was received."""
        held: dict[SessionGroup, tuple[SessionState, int]] = {}
        for snapshot in self._store.snapshots():
            session, seen = snapshot.session, snapshot.session_received_mono_ns
            if session is None or seen is None:
                continue
            group = snapshot.record.session_group
            known = held.get(group)
            if known is None or seen > known[1]:
                held[group] = (session, seen)
        return held

    def _take(
        self,
        group: SessionGroup,
        state: SessionState,
        held: tuple[SessionState, int] | None,
        now: int,
    ) -> None:
        if held is not None and now - held[1] <= SESSION_FRESH_NS:
            if held[0].session_type is state.session_type:
                self._counters.confirmed += 1
            else:
                self._counters.mismatches += 1
                self._samples.record(
                    f"{group.value} stream {held[0].session_type.value} "
                    f"schedule {state.session_type.value}"
                )
            return
        receipt = Receipt(mono_ns=now, utc_ns=self._clock.now_utc_ns())
        self._store.apply_session(SessionEvent(stream=SCHEDULE_STREAM, state=state), receipt)
        self._counters.applied += 1


# ---------------------------------------------------------------------------------------------
# The mark price fallback
# ---------------------------------------------------------------------------------------------


@dataclass(slots=True)
class FallbackCounters:
    """What the mark price fallback did, as plain counts."""

    polls: int = 0
    failures: int = 0
    rows: int = 0
    rows_unlisted: int = 0
    rows_not_trading: int = 0
    stale_epoch_batches: int = 0


class MarkFallback:
    """Polls ``premiumIndex`` while the mark price heartbeat is dead (rule MD-10)."""

    def __init__(
        self,
        rest: MarketRest,
        clock: Clock,
        waiter: Waiter,
        store: MarketStateStore,
        listings: ListingSource,
        alive: Callable[[], bool],
        dead_after_ns: int,
    ) -> None:
        """Create the fallback.

        ``alive`` says whether the heartbeat is alive; ``dead_after_ns`` (``data.max_age_ms.mark``)
        is how long it must have been dead before the first poll.
        """
        if type(dead_after_ns) is not int or dead_after_ns < 0:
            raise ValueError("dead_after_ns must be a non-negative int")
        self._rest = rest
        self._clock = clock
        self._waiter = waiter
        self._store = store
        self._listings = listings
        self._alive = alive
        self._dead_after_ns = dead_after_ns
        self._counters = FallbackCounters()
        self._dead_since: int | None = None
        self._next_poll = 0
        self._failures = 0

    @property
    def counters(self) -> FallbackCounters:
        """A copy of the counters."""
        return replace(self._counters)

    @property
    def active(self) -> bool:
        """True while the heartbeat has been dead long enough for the fallback to poll."""
        return self._dead_since is not None

    async def run(self) -> None:
        """Poll while the heartbeat is dead, until cancelled."""
        while True:
            now = self._clock.monotonic_ns()
            await self.step(now)
            await self._waiter.wait_until(now + TICK_NS)

    async def step(self, now_mono_ns: int) -> None:
        """One turn: remember when the heartbeat died; poll when it has been dead long enough."""
        if self._alive():
            self._dead_since = None
            return
        if self._dead_since is None:
            self._dead_since = now_mono_ns
        if now_mono_ns - self._dead_since < self._dead_after_ns or now_mono_ns < self._next_poll:
            return
        for venue in VENUES:
            if self._listings.listing(venue) is not None:
                await self.poll_once(venue)
        self._next_poll = max(self._next_poll, self._clock.monotonic_ns() + FALLBACK_PERIOD_NS)

    async def poll_once(self, venue: ContractVenue) -> bool:
        """Read the mark prices of one host and store the TRADING ones; False on a failure.

        A read that was in flight when the store was invalidated is dropped and counted
        (chunk B concurrency review F3): its rows describe the market before the stall.
        """
        epoch = self._store.epoch
        try:
            batch = await self._rest.fetch_mark_prices(venue)
        except MarketRestError as error:
            self._failures += 1
            self._counters.failures += 1
            wait = retry_wait_ns(error, self._failures)
            self._next_poll = max(self._next_poll, self._clock.monotonic_ns() + wait)
            return False
        if self._store.epoch != epoch:
            self._counters.stale_epoch_batches += 1
            return False
        self._failures = 0
        self._counters.polls += 1
        usable = []
        for tick in batch.ticks:
            record = self._listings.record(tick.symbol)
            if record is None or record.venue is not venue:
                self._counters.rows_unlisted += 1
            elif not record.is_trading:
                self._counters.rows_not_trading += 1
            else:
                usable.append(tick)
        self._counters.rows += len(usable)
        if usable:
            now = self._clock.monotonic_ns()
            event = MarkPriceEvents(
                stream=MARK_FALLBACK_STREAM,
                ticks=tuple(usable),
                is_array=True,
                rejected=batch.rejected_rows,
            )
            self._store.apply_mark(
                event, Receipt(mono_ns=now, utc_ns=self._clock.now_utc_ns()), connection=None
            )
        return True
