"""The connection supervisor: robust WebSocket links over the stream seam (asyncio shell).

"Who keeps the public market data flowing, and what happens when a connection dies, goes silent,
is throttled, is about to be cut, or the machine sleeps?" The supervisor owns one LINK per
``ConnectionPlan`` (a host and a route: at most ``fstream/public``, ``fstream/market``,
``dstream/public`` and ``dstream/market``). A link connects, subscribes (control messages paced
0.25 s apart, canary first, ``LIST_SUBSCRIPTIONS`` last), reads, and after any failure waits and
connects again, for as long as it runs. All decisions are in the pure modules (``link``,
``subscriptions``, ``rotation``) and the frame path is ``ingest``; this module only runs them on an
event loop, with time from the injected ``Clock`` and ``Waiter`` and with every task accounted for.

Owner document: MARKET_INTELLIGENCE.md section 11 (MD-01 to MD-04); research/binance.md BX-RL-03,
    BX-RL-06, BX-CFG-09; master-prompt.md M§66 (never assume what happened while disconnected);
    the Phase 3 design of 2026-10-10 (decisions D5 to D9, D17, rule G13, the user's amendment of the
    same day and task T11; chunk A handoffs F2, F8, F9, F10 and W1).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY. Public streams only: there is no private route in the
    seam and no control message but SUBSCRIBE, UNSUBSCRIBE and LIST_SUBSCRIPTIONS.

Life cycle (the user's amendment): the supervisor is a long-lived component with an idempotent
``start`` and ``stop`` (also an async context manager) that a future application supervisor owns;
GO LIVE and STOP LIVE never start or stop it. ``stop`` cancels every task and aborts every session
within a bounded time, never closes the shared transport (a start after a stop works), and leaves no
task behind. Every task is created through one registry, so a test can prove it.

What a link does, in order:

* ``connect`` once per attempt (no retry inside the seam). A failure becomes a ``LinkFailure``; the
  wait before the next attempt follows ``LinkPolicy.fail`` (jittered exponential backoff, 429 and
  418 with their ``Retry-After``, 300 s and a flag for a refusal or a TLS fault) and the
  ``ReconnectBudget`` (one attempt per second per host, ``stream.reconnect.max_per_h`` per hour).
  A 429 or 418 on the handshake is reported to the ``RateLimitSink`` (an IP ban covers every host).
* Three tasks per connection: the READER (one reader per session, O(1) per frame, decodes inline;
  a control reply that does not match its request, an ``error`` member, a binary frame or a fault
  ends the link), the SUBSCRIBER (sends what ``ControlLedger`` plans, paced, each send under
  ``asyncio.timeout``; a send that was cancelled or timed out is indeterminate, so the link ends)
  and the WATCHDOG (``ConnectionWatch.check`` once per second: a reply overdue, a subscription that
  delivers nothing within ``data.first_msg_deadline_ms`` of its acknowledgement, a canary stream
  silent for more than ``stream.silence_abort_s``). The silence VERDICT (``data.conn_silence_ms``)
  is read from ``link_facts`` by ``evaluate_connection``; the watchdog tears down later.
* An acknowledgement and a listing prove nothing; only a frame of the canary stream does.
* When a link is lost, what its connection delivered becomes unproven in the store
  (``mark_connection_down``), and the order books on it are rebuilt after the link is LIVE again
  (the listener and the generation hook are the seams to task T12).
* Rotation at ``stream.rotate_after_h``: make-before-break (see ``rotation``). The old connection
  closes only after the replacement delivered a canary frame and the new generation is ready.
* The RESUME GUARD is one task of the supervisor: a late tick or a clock step (the PC slept, the
  loop was starved) aborts every link and calls ``invalidate_all`` on the store.

Deviation from the plan text, recorded: the resume guard is one task for all links and not one per
link (the pure decision is the same ``ResumeGuard``; several guards ticking at the same moment would
only decide the same thing several times). Not thread safe: one owner, the asyncio loop of the hub.
"""

import asyncio
from collections.abc import Callable, Coroutine, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final, Protocol, Self

from trader.marketdata.health import SampleTally, StreamHealth
from trader.marketdata.ingest import (
    BookTopSink,
    DepthSink,
    DisplaySink,
    FrameIngest,
    IngestSource,
    LinkCounters,
    MalformedSink,
    SinkFailureHook,
)
from trader.marketdata.link import (
    WATCHDOG_TICK_NS,
    ConnectionWatch,
    HealthFlag,
    Jitter,
    LinkFailure,
    LinkFailureKind,
    LinkPolicy,
    LinkSettings,
    ReconnectBudget,
    ResumeFinding,
    ResumeGuard,
    RetryDecision,
    failure_from_fault,
)
from trader.marketdata.native_events import NativeEventPublisher
from trader.marketdata.rotation import (
    ROTATION_DEADLINE_NS,
    AbandonReason,
    RotationCounters,
    RotationCycle,
    RotationSchedule,
)
from trader.marketdata.settings import MarketSettings
from trader.marketdata.state import MarketStateStore
from trader.marketdata.subscriptions import (
    CONTROL_SPACING_NS,
    ConnectionKey,
    ConnectionPlan,
    ControlLedger,
    PlanIssue,
    PlanIssueKind,
    PlanSet,
    ReplyVerdict,
)
from trader_domain.clock import NS_PER_MS, NS_PER_S, Clock
from trader_domain.market_models import StreamHost
from trader_domain.market_ports import (
    RateLimitSink,
    StreamCatalog,
    StreamDecoder,
    Waiter,
)
from trader_domain.market_quality import MS_PER_S, ConnectionFacts, LinkPhase, QualityPolicy
from trader_domain.market_source import (
    MarketControlKind,
    _ProducerInvocation,
    _SourceFamily,
    _SourceOperations,
)
from trader_domain.stream_seam import (
    DEFAULT_CLOSE_MS,
    DEFAULT_CONNECT_MS,
    StreamClosedError,
    StreamControl,
    StreamDeadlines,
    StreamFault,
    StreamRefusedError,
    StreamSession,
    StreamTarget,
    StreamTransport,
)

SEND_TIMEOUT_S: Final = 5
"""Engineering bound, no document id (chunk A handoff F9): a control message that is not handed
to the socket within this long is indeterminate (a cancelled send may still go out), so the link
ends."""

STOP_TIMEOUT_S: Final = 10
"""Engineering bound, no document id: how long ``stop`` waits for the tasks it cancelled. This is
the one real-time bound of the supervisor: a cancelled task ends at once unless something is
wrong."""

STOP_ROUNDS: Final = 3
"""Engineering bound, no document id: ``stop`` cancels what is left and waits again this many times
before it counts the rest as leaked."""

CONNECT_GRACE_S: Final = 5
"""Engineering bound, no document id: the seam enforces the open deadline itself; the supervisor
waits this much longer, so that a transport that hangs cannot keep a link CONNECTING for ever."""


# ---------------------------------------------------------------------------------------------
# Seams to the rest of the hub (tasks T12 and T13)
# ---------------------------------------------------------------------------------------------


class LinkListener(Protocol):
    """Told when a link becomes live, is lost, or is stopped on purpose (task T12 and T13 plug in).

    The calls are synchronous and must not block. The store has already been told that what the
    link delivered is unproven when ``link_lost`` is called.
    """

    def link_live(self, link: str, generation: int) -> None:
        """The subscription of ``link`` was listed in full (the link is LIVE)."""
        ...

    def link_lost(self, link: str, generation: int, failure: LinkFailure) -> None:
        """The link failed (unplanned); the books on it are to be rebuilt after it is live again."""
        ...

    def link_stopped(self, link: str) -> None:
        """The link was stopped on purpose (the supervisor stopped, or its plan went away)."""
        ...


class NullLinkListener:
    """The default listener: ignores everything."""

    def link_live(self, link: str, generation: int) -> None:
        """Ignore."""
        del link, generation

    def link_lost(self, link: str, generation: int, failure: LinkFailure) -> None:
        """Ignore."""
        del link, generation, failure

    def link_stopped(self, link: str) -> None:
        """Ignore."""
        del link


class GenerationHook(Protocol):
    """The seam of a rotation to the order books (task T12): build, switch, or discard a generation.

    ``prepare`` is called when the replacement connection has delivered a canary frame; it builds
    the books of the new generation and returns True when they are ready (or False to give up the
    rotation). ``commit`` makes the new generation the active one; ``discard`` drops it.
    """

    async def prepare(self, link: str, generation: int) -> bool:
        """Build the books of ``generation`` on its connection; True when they are ready."""
        ...

    def commit(self, link: str, generation: int) -> None:
        """``generation`` is now the active one."""
        ...

    def discard(self, link: str, generation: int) -> None:
        """The rotation was given up: drop ``generation``."""
        ...


class NullGenerationHook:
    """The default hook: there are no books yet, so a new generation is ready at once."""

    async def prepare(self, link: str, generation: int) -> bool:
        """Ready at once."""
        del link, generation
        return True

    def commit(self, link: str, generation: int) -> None:
        """Ignore."""
        del link, generation

    def discard(self, link: str, generation: int) -> None:
        """Ignore."""
        del link, generation


# ---------------------------------------------------------------------------------------------
# What the composition root hands in
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class SupervisorParts:
    """The collaborators of the supervisor, all behind ports (nothing here is created by it)."""

    transport: StreamTransport
    catalog: StreamCatalog
    decoder: StreamDecoder
    store: MarketStateStore
    clock: Clock
    waiter: Waiter
    jitter: Jitter
    rate_sink: RateLimitSink
    listener: LinkListener
    generations: GenerationHook
    depth_sink: DepthSink | None = None
    book_top_sink: BookTopSink | None = None
    sink_failure: SinkFailureHook | None = None
    malformed_sink: MalformedSink | None = None
    display: DisplaySink | None = None
    native: NativeEventPublisher | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class SupervisorConfig:
    """The numbers of the supervisor: the settings, the quality policy and the stream origins.

    ``origins`` maps each stream host to its origin (``wss://fstream.binance.com`` and so on); the
    composition root holds those literals. A plan for a host without an origin is refused.
    """

    settings: MarketSettings
    policy: QualityPolicy
    origins: Mapping[StreamHost, str]


@dataclass(frozen=True, slots=True, kw_only=True)
class LinkStatus:
    """One link at one moment: its phase, counters, flags and the last thing that went wrong."""

    connection_id: str
    host: StreamHost
    route: str
    phase: LinkPhase
    generation: int
    streams: int
    canary: str
    frames: int
    bytes_received: int
    sequence_gaps: int
    reconnects_1h: int
    last_frame_mono_ns: int | None
    last_canary_mono_ns: int | None
    compression: bool
    attempts_1h: int
    rotations: RotationCounters
    counters: LinkCounters
    last_failure: LinkFailure | None
    flags: frozenset[HealthFlag]

    def to_health(self) -> StreamHealth:
        """The picture of this link for ``HubHealth``."""
        return StreamHealth(
            connection_id=self.connection_id,
            state=self.phase,
            frames=self.frames,
            bytes_received=self.bytes_received,
            sequence_gaps=self.sequence_gaps,
            reconnects_1h=self.reconnects_1h,
            last_frame_mono_ns=self.last_frame_mono_ns,
        )


# ---------------------------------------------------------------------------------------------
# Internals
# ---------------------------------------------------------------------------------------------


class _Spawner(Protocol):
    """Creates a tracked task (the supervisor's registry)."""

    def __call__[T](self, coroutine: Coroutine[Any, Any, T], name: str) -> asyncio.Task[T]:
        """Create a task for ``coroutine`` and register it."""
        ...


@dataclass(frozen=True, slots=True, kw_only=True)
class _Shared:
    """What every link runner uses: the parts, the numbers, the budget and the task registry."""

    source_operations: _SourceOperations
    supervisor: "ConnectionSupervisor"
    parts: SupervisorParts
    config: SupervisorConfig
    link_settings: LinkSettings
    ingest: FrameIngest
    budget: ReconnectBudget
    spawn: _Spawner
    throttled: Callable[[], frozenset[str]]
    deadlines: StreamDeadlines
    crashed: Callable[[str], None]


class _Connection:
    """One WebSocket connection of one generation of a link, with its own ledger and events."""

    def __init__(
        self,
        *,
        generation: int,
        watch: ConnectionWatch,
        source: IngestSource,
        ledger: ControlLedger,
        desired: tuple[str, ...],
        replacement: bool,
    ) -> None:
        """Create the connection object of one generation (nothing is connected yet)."""
        self.generation = generation
        self.watch = watch
        self.source = source
        self.ledger = ledger
        self.desired = desired
        self.replacement = replacement
        self.session: StreamSession | None = None
        self.task: asyncio.Task[LinkFailure] | None = None
        self.wake = asyncio.Event()
        self.listed = asyncio.Event()
        self.canary = asyncio.Event()
        self.last_send_mono_ns: int | None = None

    def done(self) -> bool:
        """True when the task of the connection has ended."""
        return self.task is not None and self.task.done()


@dataclass(slots=True)
class _Rotation:
    """A rotation in progress: its task and the replacement connection it opened."""

    task: asyncio.Task[bool]
    replacement: _Connection


def _crash_text(task: asyncio.Task[Any]) -> str:
    error = task.exception()
    return f"{task.get_name()}: {type(error).__name__}"


class _LinkRunner:
    """One link: connect, serve, fail, wait, connect again, until cancelled."""

    def __init__(self, shared: _Shared, plan: ConnectionPlan) -> None:
        """Create the runner of one link; it connects when ``start`` is called."""
        self._s = shared
        self._clock = shared.parts.clock
        self._waiter = shared.parts.waiter
        self.key = plan.key
        self.name = plan.key.name
        self.plan = plan
        self.policy = LinkPolicy(shared.link_settings, shared.parts.jitter)
        self.counters = LinkCounters()
        self.schedule = RotationSchedule()
        self.compression = False
        self._current: _Connection | None = None
        self._standby: _Connection | None = None
        self._generation = 0
        self._signal = asyncio.Event()
        self._forced: LinkFailure | None = None
        self._rotate_wanted = False
        self._next_attempt_ns = 0
        self._task: asyncio.Task[None] | None = None
        self._last_generation = 0
        self._carried = False

    # -- control from the supervisor ------------------------------------------------------------

    def start(self) -> None:
        """Start the task of the link (a no-op while it runs)."""
        if self._task is None or self._task.done():
            self._next_attempt_ns = 0
            self._task = self._s.spawn(self._run(), f"{self.name} link")

    def task(self) -> asyncio.Task[None] | None:
        """The task of the link, or None before it started."""
        return self._task

    def request_stop(self) -> None:
        """Cancel the task of the link; its connection is aborted when the cancellation lands."""
        if self._task is not None and not self._task.done():
            self._task.cancel()

    def update_plan(self, plan: ConnectionPlan) -> None:
        """Take a new wish: every connection of the link sends the difference."""
        self.plan = plan
        for conn in self._connections():
            conn.desired = plan.streams
            conn.source.canary = plan.canary
            conn.wake.set()

    def force(self, failure: LinkFailure) -> None:
        """End the link's connections with ``failure`` (the resume guard does this)."""
        self._forced = failure
        self._signal.set()

    def force_generation(self, generation: int, failure: LinkFailure) -> bool:
        """``force`` when ``generation`` is the one that serves the link now; else False."""
        current = self._current
        if current is None or current.generation != generation or current.session is None:
            return False
        self.force(failure)
        return True

    def _connections(self) -> list[_Connection]:
        return [conn for conn in (self._current, self._standby) if conn is not None]

    # -- reading ----------------------------------------------------------------------------------

    def status(self, now_mono_ns: int) -> LinkStatus:
        """The link as it is now."""
        watch = self.policy.active
        counters = self.counters
        return LinkStatus(
            connection_id=self.name,
            host=self.key.host,
            route=self.key.route.value.lower(),
            phase=self.policy.phase,
            generation=self._last_generation,
            streams=len(self.plan.streams),
            canary=self.plan.canary,
            frames=counters.frames,
            bytes_received=counters.bytes_received,
            sequence_gaps=counters.sequence_gaps,
            reconnects_1h=len(self.policy.reconnect_times(now_mono_ns)),
            last_frame_mono_ns=None if watch is None else watch.last_frame_mono_ns,
            last_canary_mono_ns=None if watch is None else watch.last_canary_mono_ns,
            compression=self.compression,
            attempts_1h=self._s.budget.attempts_in_hour(self.key.host, now_mono_ns),
            rotations=self.schedule.counters,
            counters=counters,
            last_failure=self.policy.last_failure,
            flags=self.policy.flags,
        )

    # -- the life of the link -------------------------------------------------------------------

    async def _run(self) -> None:
        """Connect, serve, and after a failure wait and connect again, until cancelled."""
        self._signal = asyncio.Event()
        self.policy.begin_attempt(self._clock.monotonic_ns())  # waiting for the first attempt
        try:
            while True:
                await self._await_slot()
                self._after_failure(await self._attempt())
        finally:
            self._shutdown()

    async def _await_slot(self) -> None:
        """Wait for the backoff and for the host budget to allow an attempt, then record it."""
        budget = self._s.budget
        if self._next_attempt_ns > self._clock.monotonic_ns():
            await self._waiter.wait_until(self._next_attempt_ns)
        while True:
            now = self._clock.monotonic_ns()
            slot = budget.earliest(self.key.host, now)
            if slot.at_mono_ns <= now:
                budget.record(self.key.host, now)
                return
            if slot.capped:
                budget.note_cap_wait()
                self.policy.raise_flag(HealthFlag.RECONNECT_CAP)
            await self._waiter.wait_until(slot.at_mono_ns)

    def _new_connection(self, watch: ConnectionWatch, *, replacement: bool) -> _Connection:
        """A connection object for the next generation of the link, with the current wish."""
        self._generation += 1
        plan = self.plan
        return _Connection(
            generation=self._generation,
            watch=watch,
            source=IngestSource(
                self.name,
                self._generation,
                plan.canary,
                self._s.throttled(),
                self.counters,
                host=self.key.host,
            ),
            ledger=ControlLedger(self._s.parts.catalog),
            desired=plan.streams,
            replacement=replacement,
        )

    async def _attempt(self) -> LinkFailure:
        """One connection of the link, from its start to the failure that ended it."""
        now = self._clock.monotonic_ns()
        self._forced = None
        conn = self._new_connection(self.policy.begin_attempt(now), replacement=False)
        self._current = conn
        self._last_generation = conn.generation
        self._carried = False
        try:
            return await self._serve(conn)
        finally:
            self._current = None
            self._standby = None

    def _after_failure(self, failure: LinkFailure) -> None:
        """The link failed: unprove its data, tell the listener and the sink, set the next wait."""
        source_operation = self._s.source_operations._begin(  # noqa: SLF001 - fixed native producer/controller private protocol
            _SourceFamily.CONNECTION,
            (self.name,),
            "_LinkRunner._after_failure",
            control=MarketControlKind.LINK_LOST,
        )
        try:
            parts, now = self._s.parts, self._clock.monotonic_ns()
            decision = self.policy.fail(now, failure)
            if self._carried:
                parts.store.mark_connection_down(self.name)
            self._notify(
                "listener.link_lost",
                lambda: parts.listener.link_lost(self.name, self._last_generation, failure),
            )
            display = parts.display
            if display is not None:
                self._notify(
                    "display.lost", lambda: display.lost(self.name, self._last_generation, now)
                )
            native = parts.native
            if native is not None:
                self._notify(
                    "native.lost", lambda: native.lost(self.name, self._last_generation, now)
                )
            delay = decision.delay_ns
            if decision.report_status is not None:
                delay = max(delay, self._report_throttle(decision) * NS_PER_S)
            if decision.ban_all_hosts:
                self._s.budget.block_all_until(now + delay)
            self._next_attempt_ns = now + delay
        except BaseException:
            self._s.source_operations._abort(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol
            raise
        finally:
            self._s.source_operations._end(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol

    def _report_throttle(self, decision: RetryDecision) -> int:
        """Tell the rate limit sink about a 429 or 418 on the handshake; the wait it applied."""
        applied: list[int] = []
        status = decision.report_status
        if status is not None:
            self._notify(
                "rate_sink.record_throttle",
                lambda: applied.append(
                    self._s.parts.rate_sink.record_throttle(
                        self.key.host, status, decision.report_retry_after_s
                    )
                ),
            )
        return applied[0] if applied else 0

    def _notify(self, what: str, call: Callable[[], object]) -> None:
        """Tell a collaborator something; its bug is counted and sampled and never stops the link.

        The listener, the rate limit sink and the generation hook are other tasks' code. A link
        that died of their exception would never reconnect and the data would go stale silently.
        """
        try:
            call()
        except Exception as error:  # noqa: BLE001 - see the docstring: counted, flagged, kept alive
            self.policy.raise_flag(HealthFlag.TASK_CRASHED)
            self._s.crashed(f"{what}: {type(error).__name__}")

    def _shutdown(self) -> None:
        """The link stops on purpose (cancelled): abort what is open and unprove its data."""
        source_operation = self._s.source_operations._begin(  # noqa: SLF001 - fixed native producer/controller private protocol
            _SourceFamily.CONNECTION,
            (self.name,),
            "_LinkRunner._shutdown",
            control=MarketControlKind.LINK_STOPPED,
        )
        try:
            for conn in self._connections():
                if conn.session is not None:
                    conn.session.abort()
            self.policy.stop()
            self._s.parts.store.mark_connection_down(self.name)
            self._notify(
                "listener.link_stopped", lambda: self._s.parts.listener.link_stopped(self.name)
            )
            display = self._s.parts.display
            if display is not None:
                self._notify(
                    "display.stopped",
                    lambda: display.stopped(self.name, self._clock.monotonic_ns()),
                )
            native = self._s.parts.native
            if native is not None:
                self._notify(
                    "native.stopped", lambda: native.stopped(self.name, self._clock.monotonic_ns())
                )
        except BaseException:
            self._s.source_operations._abort(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol
            raise
        finally:
            self._s.source_operations._end(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol

    # -- serving one attempt, with rotations ----------------------------------------------------

    async def _serve(self, first: _Connection) -> LinkFailure:
        """Run ``first`` until it fails; rotate it make-before-break when it grows old.

        The connection that is watched is always ``self._current``: a rotation makes the
        replacement current at its hand-over, BEFORE the old connection is closed, so the end of
        the old connection (which the rotation causes) is never taken for a failure of the link.
        """
        spawn, name = self._s.spawn, self.name
        first.task = spawn(self._connection_main(first), f"{name} g{first.generation}")
        signal = spawn(self._signal.wait(), f"{name} signal")
        rotation: _Rotation | None = None
        try:
            while True:
                active = self._serving()
                watched: set[asyncio.Task[Any]] = {_task(active), signal}
                if rotation is not None:
                    watched.add(rotation.task)
                done, _ = await asyncio.wait(watched, return_when=asyncio.FIRST_COMPLETED)
                if rotation is not None and rotation.task in done:
                    rotation, self._standby = None, None
                elif self._current is not active:
                    continue  # the rotation switched while we waited: watch the new connection
                elif _task(active) in done:
                    return self._failure_of(_task(active))
                elif signal in done:
                    if self._forced is not None:
                        return self._forced
                    self._signal.clear()
                    signal = spawn(self._signal.wait(), f"{name} signal")
                    if rotation is None and self._rotation_allowed():
                        rotation = self._begin_rotation(active)
        finally:
            serving = self._serving()
            self._carried = serving.session is not None
            leftovers: list[asyncio.Task[Any]] = [_task(serving), signal]
            if rotation is not None:
                leftovers.append(rotation.task)
            await self._reap(leftovers)

    def _serving(self) -> _Connection:
        """The connection that serves the link now."""
        if self._current is None:
            raise RuntimeError("the link has no current connection")
        return self._current

    def _rotation_allowed(self) -> bool:
        """True when a watchdog asked for a rotation and the schedule allows one now."""
        wanted, self._rotate_wanted = self._rotate_wanted, False
        return wanted and self.schedule.may_start(self._clock.monotonic_ns())

    def _begin_rotation(self, active: _Connection) -> _Rotation:
        """Start the replacement connection and the task that carries the rotation through."""
        now = self._clock.monotonic_ns()
        replacement = self._new_connection(self.policy.replacement(now), replacement=True)
        self._standby = replacement
        task = self._s.spawn(
            self._rotate(active, replacement), f"{self.name} rotate g{replacement.generation}"
        )
        return _Rotation(task, replacement)

    async def _reap(self, tasks: Sequence[asyncio.Task[Any]]) -> None:
        """Cancel the tasks that are still running and wait until they have ended."""
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.wait(tasks)

    def _failure_of(self, task: asyncio.Task[LinkFailure]) -> LinkFailure:
        """The failure a finished connection task ended with (a crash is INTERNAL)."""
        if task.cancelled():
            return LinkFailure(LinkFailureKind.LOCAL_CLOSE, "the connection task was cancelled")
        error = task.exception()
        if error is not None:
            self.policy.raise_flag(HealthFlag.TASK_CRASHED)
            return LinkFailure(LinkFailureKind.INTERNAL, type(error).__name__)
        return task.result()

    # -- one connection ---------------------------------------------------------------------------

    async def _connection_main(self, conn: _Connection) -> LinkFailure:
        """Connect, then run the reader, the subscriber and the watchdog until one of them fails."""
        try:
            opened = await self._open()
            if isinstance(opened, LinkFailure):
                return opened
            conn.session = opened
            conn.watch.connected()
            self.compression = opened.negotiated_compression
            spawn, tag = self._s.spawn, f"{self.name} g{conn.generation}"
            children = [
                spawn(self._read(conn, opened), f"{tag} read"),
                spawn(self._subscribe(conn, opened), f"{tag} subscribe"),
                spawn(self._watchdog(conn), f"{tag} watchdog"),
            ]
            return await self._first_failure(children)
        finally:
            if conn.session is not None:
                conn.session.abort()
            conn.watch.ended()

    async def _open(self) -> StreamSession | LinkFailure:
        """Connect once; a refusal or a fault becomes a failure."""
        target = StreamTarget(self._s.config.origins[self.key.host], self.key.route)
        bound_s = self._s.deadlines.connect_ms / MS_PER_S + CONNECT_GRACE_S
        try:
            async with asyncio.timeout(bound_s):
                return await self._s.parts.transport.connect(target, self._s.deadlines)
        except TimeoutError:
            return LinkFailure(LinkFailureKind.TIMEOUT, "the transport did not answer in time")
        except StreamFault as fault:
            return failure_from_fault(fault)
        except StreamRefusedError as refused:
            return LinkFailure(LinkFailureKind.LOCAL_REFUSAL, refused.rule)
        except StreamClosedError:
            return LinkFailure(LinkFailureKind.LOCAL_CLOSE, "the transport is closed")

    async def _first_failure(self, children: Sequence[asyncio.Task[LinkFailure]]) -> LinkFailure:
        """The failure of the first child that ends; the others are cancelled and reaped."""
        try:
            done, _ = await asyncio.wait(children, return_when=asyncio.FIRST_COMPLETED)
            first = next(task for task in children if task in done)
            return self._failure_of(first)
        finally:
            await self._reap(children)

    async def _read(self, conn: _Connection, session: StreamSession) -> LinkFailure:
        """The reader: one ``receive`` loop; every frame goes through ingest, O(1) and inline."""
        ingest, watch = self._s.ingest, conn.watch
        while True:
            try:
                frame = await session.receive()
            except StreamFault as fault:
                return failure_from_fault(fault)
            except StreamClosedError:
                return LinkFailure(LinkFailureKind.LOCAL_CLOSE, "the session was closed")
            try:
                handled = ingest.handle(frame, conn.source, display_serving=self._current is conn)
                now = frame.received_mono_ns
                if handled.canary:
                    watch.canary_seen(now)
                    conn.canary.set()
                else:
                    watch.frame_seen(now)
            except BaseException:
                failed = self._s.source_operations._begin(  # noqa: SLF001 - original same-frame failure custody
                    _SourceFamily.CONNECTION, (self.name,), "_LinkRunner._read_frame"
                )
                try:
                    self._s.source_operations._abort(failed)  # noqa: SLF001 - original same-frame failure custody
                finally:
                    self._s.source_operations._end(failed)  # noqa: SLF001 - original same-frame failure custody
                raise
            # Ingest may publish its genuine instrument child. Start this
            # connection's own terminal after that synchronous work, without
            # rebasing an older invocation onto an unrelated current Root.
            source_operation = self._s.source_operations._begin(  # noqa: SLF001 - fixed native producer/controller private protocol
                _SourceFamily.CONNECTION, (self.name,), "_LinkRunner._read_frame"
            )
            try:
                self._complete_source_connection(source_operation, conn)
            except BaseException:
                self._s.source_operations._abort(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol
                raise
            finally:
                self._s.source_operations._end(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol
            if handled.reply is not None:
                result = conn.ledger.on_reply(handled.reply)
                if result.failure is not None:
                    return result.failure
                watch.acknowledged(now)
                if result.verdict is ReplyVerdict.LISTED and conn.ledger.settled(conn.desired):
                    self._on_listed(conn, now)

    def _complete_source_connection(
        self, invocation: _ProducerInvocation, connection: _Connection
    ) -> None:
        if self._current is not connection:
            return
        owner = self._s.supervisor
        previous = owner._source_connection  # noqa: SLF001 - fixed native producer/controller private protocol
        owner._source_connection = (self, connection)  # noqa: SLF001 - fixed native producer/controller private protocol
        try:
            self._s.source_operations._complete(invocation)  # noqa: SLF001 - fixed native producer/controller private protocol
        finally:
            owner._source_connection = previous  # noqa: SLF001 - fixed native producer/controller private protocol

    def _on_listed(self, conn: _Connection, now_mono_ns: int) -> None:
        """The subscription of ``conn`` is listed in full: the connection (and the link) is LIVE."""
        source_operation = self._s.source_operations._begin(  # noqa: SLF001 - fixed native producer/controller private protocol
            _SourceFamily.CONNECTION,
            (self.name,),
            "_LinkRunner._on_listed",
            control=MarketControlKind.SOURCE_REPLACED,
        )
        try:
            if self._current is not conn:
                conn.watch.listed(now_mono_ns)
            elif self.policy.listed(now_mono_ns):
                self._notify(
                    "listener.link_live",
                    lambda: self._s.parts.listener.link_live(self.name, conn.generation),
                )
                display = self._s.parts.display
                if display is not None:
                    self._notify(
                        "display.adopted",
                        lambda: display.adopted(self.name, conn.generation, now_mono_ns),
                    )
                native = self._s.parts.native
                if native is not None:
                    self._notify(
                        "native.adopted",
                        lambda: native.adopted(self.name, conn.generation, now_mono_ns),
                    )
            conn.listed.set()
            self._complete_source_connection(source_operation, conn)
        except BaseException:
            self._s.source_operations._abort(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol
            raise
        finally:
            self._s.source_operations._end(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol

    async def _subscribe(self, conn: _Connection, session: StreamSession) -> LinkFailure:
        """The subscriber: send what the ledger plans, paced, and again when the wish changes."""
        while True:
            controls = conn.ledger.plan_batch(conn.desired)
            if not controls:
                await conn.wake.wait()
                conn.wake.clear()
                continue
            for control in controls:
                failure = await self._send(conn, session, control)
                if failure is not None:
                    return failure

    async def _send(
        self, conn: _Connection, session: StreamSession, control: StreamControl
    ) -> LinkFailure | None:
        """Pace, then send one control message under a timeout; None when it went out."""
        if conn.last_send_mono_ns is not None:
            await self._waiter.wait_until(conn.last_send_mono_ns + CONTROL_SPACING_NS)
        try:
            async with asyncio.timeout(SEND_TIMEOUT_S):
                await session.send_control(control)
        except StreamRefusedError as refused:
            return LinkFailure(LinkFailureKind.SEND_FAILED, f"refused by {refused.rule}")
        except TimeoutError:
            return LinkFailure(
                LinkFailureKind.SEND_FAILED, "a control message was not sent in time"
            )
        except StreamClosedError:
            # the session has ended: the reader reports the reason, which is more exact
            await asyncio.Event().wait()
        conn.last_send_mono_ns = self._clock.monotonic_ns()
        conn.ledger.mark_sent(control, conn.last_send_mono_ns)
        return None

    async def _watchdog(self, conn: _Connection) -> LinkFailure:
        """The watchdog: once per tick, the decisions of ``ConnectionWatch.check`` and the age."""
        while True:
            await self._waiter.wait_until(self._clock.monotonic_ns() + WATCHDOG_TICK_NS)
            now = self._clock.monotonic_ns()
            failure = conn.watch.check(now, conn.ledger.oldest_pending_since())
            if failure is not None:
                return failure
            if (
                self._current is conn
                and conn.watch.rotation_due(now)
                and self.schedule.may_start(now)
            ):
                self._rotate_wanted = True
                self._signal.set()

    # -- rotation ---------------------------------------------------------------------------------

    async def _rotate(self, old: _Connection, new: _Connection) -> bool:
        """Replace ``old`` by ``new`` make-before-break; True when the switch happened."""
        parts = self._s.parts
        cycle = self.schedule.start(self._clock.monotonic_ns())
        switched = False
        retry_after_ns = 0
        try:
            if not await self._reserve_slot(cycle):
                return False
            new.task = self._s.spawn(self._connection_main(new), f"{self.name} g{new.generation}")
            switched = await self._replacement_delivers(cycle, old, new) and await self._hand_over(
                cycle, old, new
            )
            return switched
        finally:
            if not switched:
                cycle.abandon(AbandonReason.STOPPED)
                self._notify(
                    "generations.discard",
                    lambda: parts.generations.discard(self.name, new.generation),
                )
                if new.task is not None:
                    ended_unopened = new.task.done() and new.session is None
                    await self._reap([new.task])
                    if ended_unopened:
                        retry_after_ns = self._replacement_wait(new.task)
            self.schedule.finished(cycle, self._clock.monotonic_ns(), retry_after_ns)

    def _replacement_wait(self, task: asyncio.Task[LinkFailure]) -> int:
        """Obey the failure of a replacement that was never opened; the wait it asks for (ns).

        A 429 or a 418 answered to the upgrade of a replacement is the exchange limiting this IP
        address exactly as on a reconnect: it is reported to the rate limit sink (so REST stops
        too), a 418 blocks every host of the reconnect budget, and the flag is raised; nothing is
        counted as a reconnect (hardening finding H3-F1).
        """
        decision = self.policy.replacement_failed(self._failure_of(task))
        wait = decision.delay_ns
        if decision.report_status is not None:
            wait = max(wait, self._report_throttle(decision) * NS_PER_S)
        if decision.ban_all_hosts:
            self._s.budget.block_all_until(self._clock.monotonic_ns() + wait)
        return wait

    async def _reserve_slot(self, cycle: RotationCycle) -> bool:
        """A rotation is a connection attempt like any other: it takes its turn at the host.

        It waits for the one-second spacing and for the hourly cap like a reconnect does (it is
        recorded in the same budget, though it is not counted as a reconnect), but not for longer
        than the rotation deadline: the old connection is still serving.
        """
        budget, host = self._s.budget, self.key.host
        deadline = cycle.started_mono_ns + ROTATION_DEADLINE_NS
        while True:
            now = self._clock.monotonic_ns()
            slot = budget.earliest(host, now)
            if slot.at_mono_ns <= now:
                budget.record(host, now)
                return True
            if slot.at_mono_ns > deadline:
                if slot.capped:
                    budget.note_cap_wait()
                cycle.abandon(AbandonReason.NO_ATTEMPT_SLOT)
                return False
            await self._waiter.wait_until(slot.at_mono_ns)

    async def _replacement_delivers(
        self, cycle: RotationCycle, old: _Connection, new: _Connection
    ) -> bool:
        """Wait until the replacement is LIVE and has delivered a canary frame, or give up."""
        deadline = cycle.started_mono_ns + ROTATION_DEADLINE_NS
        for event, step in (
            (new.listed, cycle.replacement_live),
            (new.canary, cycle.canary_delivered),
        ):
            if not await self._until(event, (_task(old), _task(new)), deadline):
                late = self._clock.monotonic_ns() >= deadline
                cycle.abandon(_why_abandoned(old, new, deadline_passed=late))
                return False
            step()
        return True

    async def _hand_over(self, cycle: RotationCycle, old: _Connection, new: _Connection) -> bool:
        """Build the new generation, make it active, then close the old connection."""
        parts = self._s.parts
        deadline = cycle.started_mono_ns + ROTATION_DEADLINE_NS
        prepare = self._s.spawn(
            parts.generations.prepare(self.name, new.generation), f"{self.name} prepare"
        )
        timer = self._s.spawn(self._waiter.wait_until(deadline), f"{self.name} rotation deadline")
        try:
            await asyncio.wait(
                {prepare, timer, _task(old), _task(new)}, return_when=asyncio.FIRST_COMPLETED
            )
            ready = prepare.done() and not prepare.cancelled() and prepare.result()
        finally:
            await self._reap([prepare, timer])
        if not ready or old.done() or new.done():
            cycle.abandon(_why_not_handed_over(ready=ready, old=old))
            return False
        source_operation = self._s.source_operations._begin(  # noqa: SLF001 - fixed native producer/controller private protocol
            _SourceFamily.CONNECTION,
            (self.name,),
            "_LinkRunner._hand_over",
            control=MarketControlKind.SOURCE_REPLACED,
        )
        try:
            parts.generations.commit(self.name, new.generation)
            self.policy.adopt(new.watch)
            self._current = new
            self._last_generation = new.generation
            display = parts.display
            if display is not None:
                now = self._clock.monotonic_ns()
                self._notify(
                    "display.adopted", lambda: display.adopted(self.name, new.generation, now)
                )
            native = parts.native
            if native is not None:
                native_now = self._clock.monotonic_ns()
                self._notify(
                    "native.adopted", lambda: native.adopted(self.name, new.generation, native_now)
                )
            # Wake ``_serve`` at once: it still waits on the OLD connection. Until the old
            # close deadline, a NEW connection failure would go unnoticed (review F4).
            self._signal.set()
            cycle.handover_ready()
            self._complete_source_connection(source_operation, new)
        except BaseException:
            self._s.source_operations._abort(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol
            raise
        finally:
            self._s.source_operations._end(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol
        await self._retire(old)
        cycle.old_retired()
        return True

    async def _until(
        self,
        event: asyncio.Event,
        stoppers: Sequence[asyncio.Task[Any]],
        deadline_mono_ns: int,
    ) -> bool:
        """Wait for ``event``; False when a stopper task ends or the deadline passes first."""
        if event.is_set():
            return True
        spawn = self._s.spawn
        waiting = spawn(event.wait(), f"{self.name} event")
        timer = spawn(self._waiter.wait_until(deadline_mono_ns), f"{self.name} deadline")
        try:
            await asyncio.wait({waiting, timer, *stoppers}, return_when=asyncio.FIRST_COMPLETED)
        finally:
            await self._reap([waiting, timer])
        return event.is_set()

    async def _retire(self, old: _Connection) -> None:
        """Close the old connection politely (bounded by the close deadline) and end its tasks."""
        if old.session is not None:
            await old.session.close()
        await self._reap([_task(old)])


def _task(conn: _Connection) -> asyncio.Task[LinkFailure]:
    if conn.task is None:
        raise RuntimeError("the connection has no task yet")
    return conn.task


def _why_not_handed_over(*, ready: bool, old: _Connection) -> AbandonReason:
    if old.done():
        return AbandonReason.OLD_LINK_LOST
    return AbandonReason.REPLACEMENT_FAILED if ready else AbandonReason.HANDOVER_FAILED


def _why_abandoned(old: _Connection, new: _Connection, *, deadline_passed: bool) -> AbandonReason:
    if old.done():
        return AbandonReason.OLD_LINK_LOST
    if new.done():
        return (
            AbandonReason.CONNECT_FAILED
            if new.session is None
            else AbandonReason.REPLACEMENT_FAILED
        )
    return AbandonReason.DEADLINE if deadline_passed else AbandonReason.NO_CANARY


# ---------------------------------------------------------------------------------------------
# The supervisor
# ---------------------------------------------------------------------------------------------


class ConnectionSupervisor:
    """Runs the links of the hub: ``set_plans`` says what to carry, ``start`` and ``stop`` run it.

    ``start`` and ``stop`` are idempotent and may be called from different tasks (a lock orders
    them); the supervisor is also an async context manager. A start after a stop works: the plans
    are kept and the links begin again with the state they had. The shared transport is never
    closed here.
    """

    def __init__(self, parts: SupervisorParts, config: SupervisorConfig) -> None:
        """Create a stopped supervisor; nothing connects before ``start``.

        Raises:
            ValueError: the numbers contradict each other (the abort limit must be longer than the
                silence limit) or a name is not usable.
        """
        self._source_operations = _SourceOperations(self)
        self._source_connection: tuple[_LinkRunner, _Connection] | None = None
        link_settings = LinkSettings.from_settings(config.settings, config.policy)
        self._parts = parts
        self._clock = parts.clock
        self._waiter = parts.waiter
        self._config = config
        self._tasks: set[asyncio.Task[Any]] = set()
        self._crashes = SampleTally()
        self._runners: dict[ConnectionKey, _LinkRunner] = {}
        self._plan_set = PlanSet(plans={}, issues=(), throttled_streams=frozenset())
        self._running = False
        self._lifecycle = asyncio.Lock()
        self._guard_task: asyncio.Task[None] | None = None
        self._resumes = 0
        self._leaked = 0
        self._shared = _Shared(
            source_operations=self._source_operations,
            supervisor=self,
            parts=parts,
            config=config,
            link_settings=link_settings,
            ingest=FrameIngest(
                parts.decoder,
                parts.store,
                parts.depth_sink,
                parts.book_top_sink,
                parts.sink_failure,
                parts.malformed_sink,
                parts.display,
            ),
            budget=ReconnectBudget(link_settings.reconnect_max_per_hour),
            spawn=self._spawn,
            throttled=lambda: self._plan_set.throttled_streams,
            deadlines=StreamDeadlines(connect_ms=DEFAULT_CONNECT_MS, close_ms=DEFAULT_CLOSE_MS),
            crashed=self._crashes.record,
        )
        self._shared.ingest.set_native_sink(parts.native)

    # -- tasks -------------------------------------------------------------------------------------

    def _spawn[T](self, coroutine: Coroutine[Any, Any, T], name: str) -> asyncio.Task[T]:
        """Create a task and register it; a crash is counted, sampled and never lost."""
        task = asyncio.create_task(coroutine, name=name)
        self._tasks.add(task)
        task.add_done_callback(self._task_done)
        return task

    def _task_done(self, task: asyncio.Task[Any]) -> None:
        self._tasks.discard(task)
        if not task.cancelled() and task.exception() is not None:
            self._crashes.record(_crash_text(task))

    @property
    def running(self) -> bool:
        """True between ``start`` and ``stop``."""
        return self._running

    @property
    def live_tasks(self) -> int:
        """How many tasks of the supervisor have not ended (zero after ``stop``)."""
        return len(self._tasks)

    @property
    def leaked_tasks(self) -> int:
        """Tasks that did not end within the stop bound, counted over all stops (zero is right)."""
        return self._leaked

    @property
    def crashes(self) -> SampleTally:
        """Tasks that ended with an unexpected exception: a count and up to three samples."""
        return self._crashes

    @property
    def resumes(self) -> int:
        """How many times the resume guard fired (LOOP_STARVED_OR_RESUMED)."""
        return self._resumes

    # -- life cycle -------------------------------------------------------------------------------

    async def start(self) -> None:
        """Start the guard and every link of the current plans (idempotent)."""
        async with self._lifecycle:
            if self._running:
                return
            self._running = True
            self._guard_task = self._spawn(self._guard(), "resume guard")
            for runner in self._runners.values():
                runner.start()

    async def stop(self) -> None:
        """Cancel every task, abort every session and wait, within a bounded time (idempotent)."""
        async with self._lifecycle:
            self._running = False
            for _ in range(STOP_ROUNDS):
                tasks = tuple(self._tasks)
                if not tasks:
                    return
                for task in tasks:
                    task.cancel()
                _, pending = await asyncio.wait(tasks, timeout=STOP_TIMEOUT_S)
                if not pending:
                    break
            self._leaked += len(self._tasks)

    async def __aenter__(self) -> Self:
        """Start the supervisor."""
        await self.start()
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        """Stop the supervisor (also when the block ends with an exception)."""
        del exc_info
        await self.stop()

    # -- plans ------------------------------------------------------------------------------------

    def set_plans(self, plan_set: PlanSet) -> None:
        """Carry what ``plan_set`` says: new links start, changed ones send the difference, links
        that are no longer wanted stop. May be called before ``start``.

        Raises:
            ValueError: a plan names a host that has no origin in the configuration.
        """
        for key in plan_set.plans:
            if key.host not in self._config.origins:
                raise ValueError(f"no stream origin is configured for {key.host.value}")
        self._plan_set = plan_set
        for key, plan in plan_set.plans.items():
            runner = self._runners.get(key)
            if runner is None:
                runner = self._runners[key] = _LinkRunner(self._shared, plan)
                if self._running:
                    runner.start()
            else:
                runner.update_plan(plan)
        for key in [key for key in self._runners if key not in plan_set.plans]:
            self._runners.pop(key).request_stop()

    def set_depth_sink(self, sink: DepthSink | None) -> None:
        """Choose where diff depth events go (the order books of task T12); None: nowhere."""
        self._shared.ingest.set_depth_sink(sink)

    def set_book_top_sink(self, sink: BookTopSink | None) -> None:
        """Choose where book top events go after the store (the top check of task T12)."""
        self._shared.ingest.set_book_top_sink(sink)

    def restart_link(self, link: str, generation: int, detail: str) -> bool:
        """End the connection ``generation`` of ``link`` as faulty; it reconnects like any failure.

        The order books call this when they broke together (``LinkFailureKind.BOOKS_DESYNC``).
        Nothing happens (False) when the link does not exist or is already on another generation:
        a late report must not end a healthy new connection. The restart counts as an unplanned
        reconnect, so the backoff and the hourly cap of ``stream.reconnect.max_per_h`` apply.
        """
        for runner in self._runners.values():
            if runner.name == link:
                return runner.force_generation(
                    generation, LinkFailure(LinkFailureKind.BOOKS_DESYNC, detail)
                )
        return False

    @property
    def plan_set(self) -> PlanSet:
        """The plans that are being carried."""
        return self._plan_set

    def plan_issues(self) -> tuple[PlanIssue, ...]:
        """What the planner left out (shown to the operator)."""
        return self._plan_set.issues

    # -- reading ----------------------------------------------------------------------------------

    def statuses(self) -> tuple[LinkStatus, ...]:
        """Every link, sorted by name."""
        now = self._clock.monotonic_ns()
        return tuple(runner.status(now) for runner in sorted(self._runners.values(), key=_by_name))

    def health(self) -> tuple[StreamHealth, ...]:
        """The picture of every link for ``HubHealth``."""
        return tuple(status.to_health() for status in self.statuses())

    def link_facts(self) -> Mapping[str, ConnectionFacts]:
        """The facts the verdicts read for each link (``evaluate_connection``), by link name."""
        return {runner.name: runner.policy.facts() for runner in self._runners.values()}

    def reconnect_times(self) -> tuple[int, ...]:
        """The monotonic times of the unplanned reconnects of all links in the last hour."""
        now = self._clock.monotonic_ns()
        found = [t for runner in self._runners.values() for t in runner.policy.reconnect_times(now)]
        return tuple(sorted(found))

    def flags(self) -> frozenset[HealthFlag]:
        """The conditions the operator should see: those of the links and those of the plans."""
        found = {flag for runner in self._runners.values() for flag in runner.policy.flags}
        kinds = {issue.kind for issue in self._plan_set.issues}
        if PlanIssueKind.PLAN_REFUSED in kinds:
            found.add(HealthFlag.PLAN_REJECTED)
        if PlanIssueKind.NO_REFERENCE_SYMBOL in kinds:
            found.add(HealthFlag.NO_REFERENCE_SYMBOL)
        if self._crashes.count:
            found.add(HealthFlag.TASK_CRASHED)
        return frozenset(found)

    def cap_waits(self) -> int:
        """How often the hourly reconnect cap made an attempt wait."""
        return self._shared.budget.cap_waits

    # -- the resume guard -------------------------------------------------------------------------

    async def _guard(self) -> None:
        """Tick once per watchdog tick; a late tick or a clock step distrusts everything."""
        guard = ResumeGuard()
        guard.prime(self._clock.monotonic_ns(), self._clock.now_utc_ns())
        while True:
            await self._waiter.wait_until(self._clock.monotonic_ns() + WATCHDOG_TICK_NS)
            finding = guard.tick(self._clock.monotonic_ns(), self._clock.now_utc_ns())
            if finding is not None:
                try:
                    self._resumed(finding)
                except Exception as error:  # noqa: BLE001 - the guard must outlive a bug it meets
                    self._crashes.record(f"resume guard: {type(error).__name__}")

    def _resumed(self, finding: ResumeFinding) -> None:
        """The machine slept or the loop stalled: invalidate the store, end every link."""
        self._resumes += 1
        ms = finding.wall_delta_ns // NS_PER_MS
        reason = f"LOOP_STARVED_OR_RESUMED {finding.kind.value}: wall {ms} ms"
        self._parts.store.invalidate_all(reason)
        failure = LinkFailure(LinkFailureKind.RESUME, reason)
        for runner in self._runners.values():
            runner.force(failure)


def _by_name(runner: _LinkRunner) -> str:
    return runner.name
