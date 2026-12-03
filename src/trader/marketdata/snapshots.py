"""The snapshot scheduler: paced REST depth snapshots for the books, and the make-before-break hook.

"The books say which snapshots they want; who asks the exchange for them, how fast, and what
happens when the shared REST budget says no?" This is the asyncio shell of the book synchroniser
(module ``book_sync``, which is synchronous). ``SnapshotScheduler.run`` is one task: every
``POLL_NS`` it asks the synchroniser what is due (and lets it do what time requires), and serves
each request: AT MOST TWO snapshots are in flight, a new one starts at least 250 ms after the one
before, and the call goes through the shared ``MarketRest`` port (lane DATA of the one weight pool
of 2400 per minute, charged at ``rate.ip_weight_fraction``). A snapshot of 1000 levels costs 20
weight, so 25 books built at start cost 500 weight paced over about 4 to 5 seconds, and so does the
rebuild of everything after a reconnect; a full-universe book would take about 13 minutes at 60
requests a minute, which is why only a watch set keeps books.

Owner document: research/binance.md BX-RL-01 to BX-RL-03 (weights, 429, the IP ban) and BX-DC-19
    (depth snapshots); MARKET_INTELLIGENCE.md section 3.3 (the REST budget of snapshots); the
    Phase 3 design of 2026-10-10 (task T12 and Appendix B).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY. Only ``fetch_depth`` is called: a public GET.

What a refusal does. A local budget refusal (the pool has no room), a 429 and a 418 do not loop:
the scheduler remembers the earliest moment the pool allows a request again (the wait the REST side
reported, or ``REFUSAL_DEFAULT_WAIT_NS``), holds every other request until then, and hands the fault
to the book, which waits and asks again. Any other fault (a timeout, a 5xx, an unreadable answer) is
handed over the same way and the book backs off. The scheduler never retries a call itself.

The hook for rotation (``BookGenerationHook``) builds the books of a replacement connection in
parallel and says when they are all usable; the supervisor then switches (``GenerationHook``).

All waiting goes through the injected ``Waiter`` and all time through the injected ``Clock``; a task
that is cancelled leaves no task behind (``run`` cancels what it started and waits for it).
"""

import asyncio
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Final, Protocol

from trader.marketdata.book_sync import (
    BookSynchroniser,
    GenerationState,
    SnapshotOutcome,
    SnapshotRequest,
)
from trader.marketdata.health import SampleTally
from trader.marketdata.state import Receipt
from trader_domain.clock import NS_PER_MS, Clock
from trader_domain.contract_family import ContractVenue
from trader_domain.market_ports import MarketRestError, MarketRestFault, Waiter
from trader_domain.order_book import DepthSnapshot

MAX_IN_FLIGHT: Final = 2
"""Phase 3 plan task T12 (an engineering bound): REST snapshots on their way at the same time."""

SPACING_NS: Final = 250 * NS_PER_MS
"""Phase 3 plan task T12 (an engineering bound): the shortest time between two snapshot starts."""

POLL_NS: Final = 250 * NS_PER_MS
"""Engineering bound, no document id: how often the synchroniser is asked what is due. Timers are
quantised to about 15.6 ms on Windows, so a finer tick means nothing."""

REFUSAL_DEFAULT_WAIT_NS: Final = 30_000 * NS_PER_MS
"""Engineering bound, no document id: the wait after a refusal that carries no wait of its own."""

_WAITING_FAULTS: Final = frozenset(
    {MarketRestFault.THROTTLED, MarketRestFault.BANNED, MarketRestFault.BUDGET_REFUSED}
)


class DepthReader(Protocol):
    """The one REST read the scheduler needs: ``MarketRest.fetch_depth`` (a ``MarketRest`` fits)."""

    async def fetch_depth(self, venue: ContractVenue, symbol: str, limit: int) -> DepthSnapshot:
        """A depth snapshot; raises ``MarketRestError`` on failure."""
        ...


class SnapshotSource(Protocol):
    """What the scheduler serves: the book synchroniser (any object with these three methods)."""

    def poll(self, now_mono_ns: int) -> Sequence[SnapshotRequest]:
        """Do what time requires and return the snapshots that are due now."""
        ...

    def is_wanted(self, request: SnapshotRequest) -> bool:
        """True while a request is still wanted (a book that was dropped no longer waits)."""
        ...

    def snapshot_arrived(self, request: SnapshotRequest, outcome: SnapshotOutcome) -> None:
        """Hand the answer back: a snapshot or the fault."""
        ...


@dataclass(frozen=True, slots=True)
class SchedulerCounters:
    """What the scheduler has done (plain counts)."""

    started: int
    completed: int
    failed: int
    throttled: int
    refused: int
    skipped_unwanted: int
    crashes: int
    high_water: int


class SnapshotScheduler:
    """Serves the snapshot requests of the books, paced and bounded (see the module docstring)."""

    def __init__(
        self,
        rest: DepthReader,
        clock: Clock,
        waiter: Waiter,
        *,
        max_in_flight: int = MAX_IN_FLIGHT,
        spacing_ns: int = SPACING_NS,
    ) -> None:
        """Create a scheduler over the REST port; nothing runs before ``run``."""
        if type(max_in_flight) is not int or max_in_flight < 1:
            raise ValueError("max_in_flight must be an int of at least 1")
        if type(spacing_ns) is not int or spacing_ns < 0:
            raise ValueError("spacing_ns must be a non-negative int")
        self._rest = rest
        self._clock = clock
        self._waiter = waiter
        self._spacing_ns = spacing_ns
        self._slots = asyncio.Semaphore(max_in_flight)
        self._in_flight = 0
        self._high_water = 0
        self._next_start_ns = 0
        self._blocked_until_ns = 0
        self._crashes = SampleTally()
        self._started = 0
        self._completed = 0
        self._failed = 0
        self._throttled = 0
        self._refused = 0
        self._skipped = 0
        self._waiting: dict[int, tuple[asyncio.Task[None], SnapshotRequest]] = {}

    # -- reading ------------------------------------------------------------------------------

    @property
    def in_flight(self) -> int:
        """Snapshots on their way right now (never more than ``max_in_flight``)."""
        return self._in_flight

    @property
    def blocked_until_mono_ns(self) -> int:
        """The earliest moment a request may start after a refusal (0: not blocked)."""
        return self._blocked_until_ns

    @property
    def waiting(self) -> int:
        """Requests that have a task but have not started their call (a bounded number)."""
        return len(self._waiting)

    @property
    def crashes(self) -> SampleTally:
        """Tasks that ended with an unexpected exception: a count and up to three samples."""
        return self._crashes

    @property
    def counters(self) -> SchedulerCounters:
        """What the scheduler has done so far."""
        return SchedulerCounters(
            started=self._started,
            completed=self._completed,
            failed=self._failed,
            throttled=self._throttled,
            refused=self._refused,
            skipped_unwanted=self._skipped,
            crashes=self._crashes.count,
            high_water=self._high_water,
        )

    # -- the loop -----------------------------------------------------------------------------

    async def run(self, source: SnapshotSource) -> None:
        """Poll ``source`` and serve its requests until cancelled (it never returns otherwise).

        A cancellation cancels every request that is on its way and waits for them to end. A bug in
        ``source`` is counted and sampled, and the loop goes on: a book that waits for an answer
        that never comes gives up its request on its own. At every poll the requests that have not
        started their call and are no longer wanted (the book gave the ticket up, was dropped or
        rebuilt) have their tasks cancelled, so a ban or a throttle of any length cannot pile tasks
        up behind it, and none of them takes a spacing slot from a fresh request afterwards (review
        F2 of the concurrency adversary). A call that has started is never cancelled for that.
        """
        tasks: set[asyncio.Task[None]] = set()
        try:
            while True:
                now = self._clock.monotonic_ns()
                self._prune(source)
                for request in self._poll(source, now):
                    task = asyncio.create_task(
                        self._serve(source, request), name=f"snapshot {request.symbol}"
                    )
                    tasks.add(task)
                    self._waiting[request.ticket] = (task, request)
                    task.add_done_callback(tasks.discard)
                    task.add_done_callback(self._forgetter(request.ticket))
                await self._waiter.wait_until(now + POLL_NS)
        finally:
            running = tuple(tasks)
            for task in running:
                task.cancel()
            if running:
                await asyncio.wait(running)
            self._waiting.clear()

    def _forgetter(self, ticket: int) -> Callable[[asyncio.Task[None]], None]:
        """The done-callback that takes a ticket out of the waiting room when its task ends."""

        def forget(done: asyncio.Task[None]) -> None:
            """Take the ticket of the finished task out of the waiting room."""
            del done
            self._waiting.pop(ticket, None)

        return forget

    def _prune(self, source: SnapshotSource) -> None:
        """Cancel the tasks whose request has not started and is not wanted any more."""
        for ticket, (task, request) in tuple(self._waiting.items()):
            try:
                wanted = source.is_wanted(request)
            except Exception as error:  # noqa: BLE001 - counted and sampled; the loop must go on
                self._crashes.record(f"wanted: {type(error).__name__}")
                continue
            if not wanted:
                del self._waiting[ticket]
                self._skipped += 1
                task.cancel()

    def _poll(self, source: SnapshotSource, now: int) -> Sequence[SnapshotRequest]:
        try:
            return source.poll(now)
        except Exception as error:  # noqa: BLE001 - counted and sampled; the loop must outlive a bug
            self._crashes.record(f"poll: {type(error).__name__}")
            return ()

    async def _serve(self, source: SnapshotSource, request: SnapshotRequest) -> None:
        try:
            outcome = await self.fetch(request, source.is_wanted)
            if outcome is not None:
                source.snapshot_arrived(request, outcome)
        except Exception as error:  # noqa: BLE001 - counted and sampled; one request must not end the loop
            self._crashes.record(f"serve: {type(error).__name__}")

    async def fetch(
        self, request: SnapshotRequest, wanted: Callable[[SnapshotRequest], bool]
    ) -> SnapshotOutcome | None:
        """Wait for a free slot and the pacing, then read the snapshot; None if nobody wants it now.

        The request is checked with ``wanted`` just before the call goes out, so a book that was
        dropped while it waited costs nothing. A fault of the REST side is returned as an outcome.
        """
        async with self._slots:
            if not await self._pace(request, wanted):
                self._skipped += 1
                return None
            self._waiting.pop(request.ticket, None)  # the call starts now: it is not cancelled
            self._in_flight += 1
            self._high_water = max(self._high_water, self._in_flight)
            self._started += 1
            began = self._clock.monotonic_ns()
            try:
                snapshot = await self._rest.fetch_depth(
                    request.venue, request.symbol, request.limit
                )
            except MarketRestError as error:
                return self._fault(error, began)
            finally:
                self._in_flight -= 1
            self._completed += 1
            completed_mono_ns = self._clock.monotonic_ns()
            # Owned REST completion, never a claim about wire-receive time.
            receipt = Receipt(mono_ns=completed_mono_ns, utc_ns=self._clock.now_utc_ns())
            return SnapshotOutcome(
                snapshot=snapshot,
                fault=None,
                elapsed_ns=completed_mono_ns - began,
                receipt=receipt,
            )

    async def _pace(
        self, request: SnapshotRequest, wanted: Callable[[SnapshotRequest], bool]
    ) -> bool:
        """Wait until a start is allowed (spacing and any refusal), then take the start slot.

        False when nobody wants the request (any more): it takes no slot, so a request that was
        given up during a ban costs the fresh ones behind it nothing. ``wanted`` is asked before
        every wait and once more at the moment the slot is taken (no suspension in between).
        """
        while True:
            if not wanted(request):
                return False
            now = self._clock.monotonic_ns()
            earliest = max(self._next_start_ns, self._blocked_until_ns)
            if now >= earliest:
                self._next_start_ns = now + self._spacing_ns
                return True
            await self._waiter.wait_until(earliest)

    def _fault(self, error: MarketRestError, began_ns: int) -> SnapshotOutcome:
        now = self._clock.monotonic_ns()
        fault = error.fault
        wait = error.retry_after_ns or 0
        self._failed += 1
        if fault in _WAITING_FAULTS:
            if fault is MarketRestFault.BUDGET_REFUSED:
                self._refused += 1
            else:
                self._throttled += 1
            wait = wait or REFUSAL_DEFAULT_WAIT_NS
            self._blocked_until_ns = max(self._blocked_until_ns, now + wait)
        return SnapshotOutcome(
            snapshot=None, fault=fault, retry_after_ns=wait, elapsed_ns=now - began_ns
        )


class BookGenerationHook:
    """The ``GenerationHook`` of the supervisor for the order books (make-before-break).

    ``prepare`` builds the books of the replacement connection and returns True when every one is
    usable, or False after ``deadline_ns`` (``book.align_deadline_s``): the supervisor then gives
    the rotation up and tries again later. ``commit`` switches the store to the new books and drops
    the old ones; ``discard`` drops the new ones. The snapshots themselves are requested by the
    scheduler loop, which must be running.
    """

    def __init__(
        self, books: BookSynchroniser, clock: Clock, waiter: Waiter, deadline_ns: int
    ) -> None:
        """Create the hook over a synchroniser; ``deadline_ns`` bounds ``prepare``."""
        if type(deadline_ns) is not int or deadline_ns < 1:
            raise ValueError("deadline_ns must be an int of at least 1")
        self._books = books
        self._clock = clock
        self._waiter = waiter
        self._deadline_ns = deadline_ns

    async def prepare(self, link: str, generation: int) -> bool:
        """Build the books of ``generation`` on its connection; True when they are all usable."""
        state = self._books.begin_generation(link, generation)
        deadline = self._clock.monotonic_ns() + self._deadline_ns
        while state is GenerationState.BUILDING:
            now = self._clock.monotonic_ns()
            if now >= deadline:
                return False
            await self._waiter.wait_until(min(deadline, now + POLL_NS))
            state = self._books.generation_state(link, generation)
        return state is GenerationState.READY

    def commit(self, link: str, generation: int) -> None:
        """``generation`` is now the active one: the store shows its books."""
        self._books.commit_generation(link, generation)

    def discard(self, link: str, generation: int) -> None:
        """The rotation was given up: drop the books of ``generation``."""
        self._books.discard_generation(link, generation)
