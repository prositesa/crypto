"""MV21: the start sequence across venues (P5 7.6 S0-S11, one lane per venue).

Owner documents: .cache/mv-design/PLAN.md task MV21 (line 1642: "S0-S4 global; S5-S8 per venue IN
PARALLEL (a stuck venue never delays another venue's protection); S9 restores per-venue then
aggregate risk state; aggregate entries open once every CONNECTED venue has passed S8 or been
marked UNKNOWN") and rule MV-0 (lines 351-354), section 4.6 (line 489: UNKNOWN is "reads failing:
equity 0, protection on"); .cache/p5-design/PLAN.md 7.6 (lines 891-912), rules K1 and K3 (lines
817-824) and AMENDMENT 4 E13 (line 2114: "S5-S8 run per venue in parallel").

The single-venue sequence of E13 (``trader.recon.recovery.RecoverySequence``) runs every step as
one barrier across venues: one venue whose FULL read hangs at S5 holds every other venue's S7
protection. Here only what has no venue in it is global, and everything that talks to a venue
runs in that venue's own lane, so a venue whose time endpoint, stream or reads hang holds no
other venue (line 1642):

* Global: S0 the global part of K1 (``BootClockGate.state``: wall time at or after the persisted
  mark, realtime minus monotonic stable for 30 s) and the safe-box state; S1 the store; S3 the
  journal scan. A wall clock before the mark or not yet stable stops the whole start at S0.
* One asyncio task per venue: S0 the venue's own estimator round, then K1 for that venue (its
  round USABLE; P5 PLAN line 818); S2 its round again, so K3 judges it against its own alarm, and
  K1 once more; S4 its private stream opened and BUFFERING. Each round and the stream open is
  bounded by ``step_deadline_s``. A venue that fails K1 sends no signed request at all, not even
  its stream login: it is UNKNOWN at once (mutation M21-K1 opens its stream anyway). Then S5 the
  FULL boot read of each book, S6 the durability sentinel, S7 PROTECT FIRST, S8 the entry-gate
  cancel and the other repairs, S9 a FULL read and the venue's own RiskState per durable book
  (``venue_restores``), S10 the buffered events released and the stable reads, S11 RUNNING,
  DEGRADED or HALTED per (book, venue). Nothing one venue does waits for another venue (mutation
  M21-1 is a serial start; mutation M21-B a global barrier on the venues' rounds).
* ``run`` waits for every venue's S9 until ``venue_deadline_s``. A venue still short of it is
  marked UNKNOWN in the registry: its entries are refused (VENUE_STATE_UNKNOWN) and its account
  port serves its last reconciled account, so its exposure is kept (MV-0; mutation M21-3 drops
  it). Its lane is NOT cancelled: protection on it goes on, and a late S9 clears UNKNOWN by itself.
  Then the aggregate RiskState of every durable book is restored (``aggregate_restores``, told
  the UNKNOWN venues) and aggregate entries open. ``retry_restore`` restores again only the
  scopes not yet RESTORED, never one that is (a restore commits a transition over the live
  RiskState).

A registry is started only once it is FINALIZED (``VenueRegistry.finalize``; one built from
bundles is FINALIZED at construction) and not closed. A venue FAILED at finalize (Root/UID
2026-11-07 09:24: its genuine lanes or Guard could not be built) has no lane: before S0 it gets
one UNKNOWN record (``FINALIZE:<fault>``, plus ``:UNSEEDED=<books>`` for its declared books that
have no reconciled account) and HALTED for each of its declared books, it is never read,
protected or cancelled here (no protective actor exists for it in this process: its resting
exchange-side protection stays as placed), its account port keeps serving the seed of each seeded
book in full (MV-0; an unseeded book answers None, so its exposure is not counted: the reason
says so), and every other venue runs its own lane exactly as before.

Nothing here sets live authority (``live_venues`` only says which venues a durable
LiveAuthorization may resume on, judged once when ``run`` ends: a venue that clears UNKNOWN later
is never added, so its LIVE resume is the service's and the VenueSupervisor's (MV22) to judge);
keyless books resume by themselves whatever the safe box says, and the safe box's UNRESTORED
venues hold only their own keyed books (AMENDMENT 5 for E13). Every durable book needs its
restores (P5 PLAN 7.6 S9, line 911: "A durable book stays UNRESTORED until this step"): the ports
have no default for them, and a durable lane without its restore is refused at construction.
``ReconStartLane`` is the ``StartLane`` of the existing E13 ``Recon`` and ``RepairExecutor``:
the same calls ``RecoverySequence`` makes, so no reconciliation is rewritten here.
"""

import asyncio
from collections.abc import Awaitable, Callable, Iterable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from math import isfinite
from typing import Final, Protocol

from trader.recon.recon import PassKind, Recon, ReconPass
from trader.recon.recovery import (
    STABLE_ATTEMPTS,
    BookRestore,
    BootClockGate,
    ClockGateState,
    JournalScan,
    SafeBoxState,
    SafeBoxStatus,
    StartState,
    StartStep,
)
from trader.recon.repairs import RepairExecutor, RepairOutcome, working_entries
from trader.sys.venues.registry import (
    LaneRead,
    RegistryPhase,
    StartLane,
    VenueBundle,
    VenueRegistry,
)
from trader_domain.clock import Clock
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_state import StateStatus
from trader_domain.venues import VenueId

DEFAULT_VENUE_DEADLINE_S: Final = 120.0
"""How long a venue may take to reach S9 before it is marked UNKNOWN: recon.max_resolve_s (P5 PLAN
7.2 L-B, 120 s: an unresolved venue goes HALTED for entries, protection continues). The service
reads its own key value (E17)."""
DEFAULT_STEP_DEADLINE_S: Final = 30.0
"""The bound of one venue's own estimator round (8 probes) or stream open, inside that venue's own
lane: an engineering bound (no plan key names it), so a lane whose time endpoint or stream hangs
ends with its venue UNKNOWN. It never holds another venue (MV PLAN line 1642); the service may
pass its own value."""


class StartMark(StrEnum):
    """A record of the start that is not a numbered step."""

    UNKNOWN = "UNKNOWN"
    LATE = "LATE"
    AGGREGATE = "AGGREGATE"


@dataclass(frozen=True, slots=True)
class VenueStepRecord:
    """One record of the start: ``venue`` None for a global step and the aggregate. The order is
    the sequence number and the monotonic time, never host wall time (K3)."""

    venue: VenueId | None
    step: StartStep | StartMark
    sequence: int
    mono_ns: int
    outcome: str


class AggregateRestore(Protocol):
    """S9 of the AGGREGATE scope of one durable book, after every venue's own S9 (or UNKNOWN):
    RESTORED when the risk side committed it. ``unknown`` are the venues counted at their last
    reconciled snapshot (MV-0)."""

    async def restore(
        self, *, reconciled: bool, unknown: frozenset[VenueId], corrected_now_ns: int
    ) -> StateStatus: ...


@dataclass(frozen=True, slots=True, kw_only=True)
class VenueStartPorts:
    """Every global capability of the start, injected by the service (no construction here).

    ``venue_restores`` is the S9 of each (book, venue) scope, ``aggregate_restores`` the S9 of
    each durable book's AGGREGATE scope. Like E13 ``RecoveryPorts`` they and ``durable_books``
    have no default: a wiring that forgets one fails here, never by opening entries without a
    restore (``VenueStart`` also refuses a durable lane or book whose restore is missing)."""

    clock: Clock
    clock_gate: BootClockGate
    safebox: Callable[[], SafeBoxStatus]
    store_check: Callable[[], bool]
    journal_scan: Callable[[], Awaitable[JournalScan]]
    corrected_utc_ns: Callable[[], int | None]
    live_authorization_valid: Callable[[], bool]
    notify: Callable[[str], None]
    pause: Callable[[], Awaitable[None]]
    venue_restores: Mapping[tuple[RiskBook, VenueId], BookRestore]
    aggregate_restores: Mapping[RiskBook, AggregateRestore]
    durable_books: frozenset[RiskBook]
    entry_gate_books: frozenset[RiskBook] = frozenset({RiskBook.LIVE})
    keyed_books: frozenset[RiskBook] = frozenset({RiskBook.LIVE})
    venue_deadline_s: float = DEFAULT_VENUE_DEADLINE_S
    step_deadline_s: float = DEFAULT_STEP_DEADLINE_S
    on_step: Callable[[VenueStepRecord], None] | None = None


@dataclass(slots=True)
class VenueProgress:
    """Where one venue's start stands: the last step its lane finished, and UNKNOWN."""

    step: StartStep | None = None
    unknown: bool = False
    reason: str = ""
    unread: frozenset[RiskBook] = frozenset()
    protected: list[RepairOutcome] = field(default_factory=list)
    cancelled: list[RepairOutcome] = field(default_factory=list)


@dataclass(slots=True)
class VenueStartReport:
    state: StartState = StartState.WAITING
    steps: list[VenueStepRecord] = field(default_factory=list)
    venues: dict[VenueId, VenueProgress] = field(default_factory=dict)
    clock_skew: dict[VenueId, bool] = field(default_factory=dict)
    streams: dict[VenueId, bool] = field(default_factory=dict)
    venue_restored: dict[tuple[RiskBook, VenueId], StateStatus] = field(default_factory=dict)
    aggregate_restored: dict[RiskBook, StateStatus] = field(default_factory=dict)
    aggregate_open: bool = False
    states: dict[tuple[RiskBook, VenueId], StartState] = field(default_factory=dict)
    """S11 per (book, venue); a late venue's rows arrive when its lane ends."""
    live_venues: frozenset[VenueId] = frozenset()
    """Judged once, when ``run`` ends (as ``state``): a venue that clears UNKNOWN later is never
    added (fail closed); the service or the VenueSupervisor (MV22) re-judges its LIVE resume."""
    reasons: list[str] = field(default_factory=list)


def _deadline(value: float) -> float:
    if type(value) not in (int, float) or not isfinite(value) or value <= 0:
        raise ValueError("VENUE_START_DEADLINE_REFUSED")
    return float(value)


async def _all_set(events: Iterable[asyncio.Event], when: float | None) -> None:
    """Wait until every event is set or the loop time ``when`` passes (None: no bound)."""
    try:
        async with asyncio.timeout_at(when):
            for event in events:
                await event.wait()
    except TimeoutError:
        return


class VenueStart:
    """S0-S11 across the registry's venues; one run per process start (module docstring)."""

    def __init__(self, registry: VenueRegistry, ports: VenueStartPorts) -> None:
        if type(registry) is not VenueRegistry or type(ports) is not VenueStartPorts:
            raise ValueError("VENUE_START_REFUSED")
        # Lanes and Guard exist only once the registry is FINALIZED (a staged registry has none),
        # and a closed registry's venue I/O is gone.
        if registry.phase is not RegistryPhase.FINALIZED:
            raise ValueError("VENUE_START_REGISTRY_NOT_FINALIZED")
        if registry.closed:
            raise ValueError("VENUE_START_REGISTRY_CLOSED")
        # P5 7.6 S9: a durable book stays UNRESTORED until its restore ran, so a durable lane
        # without its venue restore, or a durable book without its aggregate restore, is a
        # wiring fault refused here (it would otherwise never be restored).
        if any(
            book in ports.durable_books and (book, bundle.venue) not in ports.venue_restores
            for bundle in registry.bundles()
            for book in bundle.books
        ) or any(book not in ports.aggregate_restores for book in ports.durable_books):
            raise ValueError("VENUE_START_RESTORE_MISSING")
        self._venue_deadline = _deadline(ports.venue_deadline_s)
        self._step_deadline = _deadline(ports.step_deadline_s)
        self._registry = registry
        self._ports = ports
        self._sequence = 0
        self._box = SafeBoxState.READY
        self._unrestored: frozenset[VenueId] = frozenset()
        self._active: dict[VenueId, tuple[tuple[RiskBook, StartLane], ...]] = {}
        self._lanes: dict[VenueId, asyncio.Task[None]] = {}
        self._s9: dict[VenueId, asyncio.Event] = {}
        self._s11: dict[VenueId, asyncio.Event] = {}
        self._ran = False
        self.report = VenueStartReport(venues={venue: VenueProgress() for venue in registry.venues})

    # --- records --------------------------------------------------------------------------------

    def _record(self, venue: VenueId | None, step: StartStep | StartMark, outcome: str) -> None:
        self._sequence += 1
        record = VenueStepRecord(
            venue, step, self._sequence, self._ports.clock.monotonic_ns(), outcome
        )
        self.report.steps.append(record)
        if venue is not None and isinstance(step, StartStep):
            self.report.venues[venue].step = step
        if self._ports.on_step is not None:
            self._ports.on_step(record)

    def _mark_unknown(self, venue: VenueId, reason: str) -> None:
        """Reads failing (4.6): entries refused on this venue, its exposure kept (MV-0)."""
        progress = self.report.venues[venue]
        if progress.unknown:
            return
        progress.unknown, progress.reason = True, reason
        self._registry.mark_unknown(venue)
        self.report.reasons.append(f"{venue.value}:UNKNOWN:{reason}")
        self._record(venue, StartMark.UNKNOWN, reason)

    def _record_failures(self) -> None:
        """Before S0: each venue FAILED at finalize (``VenueBuildState.FAILED``), in ``VenueId``
        order, is UNKNOWN with reason ``FINALIZE:<fault>`` (``:UNSEEDED=<books>`` added when a
        declared book has no reconciled account: its exposure is not counted) and HALTED for each
        declared book (no reconciliation and no protective actor exists for it in this
        process)."""
        finalization = self._registry.finalization
        if finalization is None:  # VenueStart takes a FINALIZED registry only
            return
        for venue, failure in finalization.failed.items():
            unseeded = ",".join(book.value for book in failure.unseeded)
            reason = f"FINALIZE:{failure.fault.value}"
            self._mark_unknown(venue, f"{reason}:UNSEEDED={unseeded}" if unseeded else reason)
            for book in self._registry.books(venue):
                self.report.states[(book, venue)] = StartState.HALTED

    # --- the run -----------------------------------------------------------------------------

    async def _bounded[T](self, step: StartStep, venue: VenueId, work: Awaitable[T]) -> T | None:
        """One venue's own round or stream open, bounded inside its lane; a venue that raised or
        ran out of time answers None, which is that venue's verdict only."""
        try:
            async with asyncio.timeout(self._step_deadline):
                return await work
        except TimeoutError:
            self.report.reasons.append(f"{step.value}:{venue.value}:TIMEOUT")
        except Exception as error:  # noqa: BLE001 - one venue's failure is its own verdict only
            self.report.reasons.append(f"{step.value}:{venue.value}:{type(error).__name__}")
        return None

    async def run(self) -> VenueStartReport:
        if self._ran:
            raise RuntimeError("VENUE_START_RUNS_ONCE")
        self._ran = True
        report, registry = self.report, self._registry
        self._record_failures()
        keyless_only = await self._global_steps()
        if keyless_only is None:
            return report
        # One lane per venue, from its own clock round to S11; no venue waits for another.
        for bundle in registry.bundles():
            self._s9[bundle.venue], self._s11[bundle.venue] = asyncio.Event(), asyncio.Event()
        for bundle in registry.bundles():
            venue = bundle.venue
            if not self._active[venue]:
                self._mark_unknown(venue, f"SAFEBOX_{self._box.value}")
                self._s9[venue].set()
                self._s11[venue].set()
                continue
            lane = asyncio.create_task(self._lane(bundle), name=f"mv21-start-{venue.value}")
            self._lanes[venue] = lane
        # Every venue's S9, or UNKNOWN at the deadline; then the aggregate scope (MV21).
        when = asyncio.get_running_loop().time() + self._venue_deadline
        await _all_set(self._s9.values(), when)
        for venue, event in self._s9.items():
            if not event.is_set():
                self._mark_unknown(venue, "DEADLINE")
        await self._restore_aggregate()
        await _all_set(
            (self._s11[venue] for venue in registry.venues if not registry.is_unknown(venue)), when
        )
        self._settle_report(keyless_only=keyless_only)
        return report

    async def _global_steps(self) -> bool | None:
        """S0, S1 and S3, which hold no venue; None when the start stops (K1 wall clock, S1
        store), else whether only the keyless books run (the safe box is not READY)."""
        ports, report, registry = self._ports, self.report, self._registry
        bundles = registry.bundles()
        # S0: the global part of K1 (wall time and its stability; no venue's round: each venue's
        # round is judged in its own lane, ``_signable``) and the safe-box state.
        gate = ports.clock_gate.state(None)
        box = ports.safebox()
        self._box, self._unrestored = box.state, box.unrestored
        if gate in {ClockGateState.WALL_BEFORE_MARK, ClockGateState.UNSTABLE}:
            self._record(None, StartStep.S0, f"CLOCK_{gate.value}")
            report.reasons.append(f"S0:{gate.value}")
            return None
        keyless_only = box.state is not SafeBoxState.READY
        for venue in registry.venues:  # a venue FAILED at finalize has no lane: an empty row
            self._active[venue] = ()
        for bundle in bundles:
            self._active[bundle.venue] = tuple(
                (book, bundle.lanes[book])
                for book in bundle.books
                if not keyless_only or book not in ports.keyed_books
            )
        if keyless_only:
            report.reasons.append(f"S0:SAFEBOX_{box.state.value}")
            if not any(self._active.values()):  # nothing keyless to run: nothing can be read
                self._record(None, StartStep.S0, f"SAFEBOX_{box.state.value}")
                for bundle in bundles:
                    self._mark_unknown(bundle.venue, f"SAFEBOX_{box.state.value}")
                if box.state is SafeBoxState.HALT:
                    report.state = StartState.HALTED
                return None
        self._record(
            None, StartStep.S0, "READY" if not keyless_only else f"KEYLESS_{box.state.value}"
        )
        # S1: the store; on failure a HALTED start.
        if not ports.store_check():
            self._record(None, StartStep.S1, "STORE_FAILED")
            report.state = StartState.HALTED
            report.reasons.append("S1:STORE_FAILED")
            return None
        self._record(None, StartStep.S1, "OK")
        # S3: the journal scan (S2 and S4 talk to a venue: each venue's lane runs its own).
        scan = await ports.journal_scan()
        self._record(None, StartStep.S3, f"NOT_SENT={scan.not_sent};UNKNOWN={scan.unknown}")
        return keyless_only

    def _settle_report(self, *, keyless_only: bool) -> None:
        report, registry = self.report, self._registry
        states = set(report.states.values())
        missing = any(
            (book, venue) not in report.states
            for venue in registry.venues
            for book, _ in self._active[venue]
        )
        report.state = (
            StartState.HALTED
            if StartState.HALTED in states
            else StartState.DEGRADED
            if StartState.DEGRADED in states or missing or keyless_only or registry.unknown
            else StartState.RUNNING
        )
        live = self._ports.live_authorization_valid()
        report.live_venues = frozenset(
            venue
            for venue in registry.venues
            if live
            and not registry.is_unknown(venue)
            and any(book in self._ports.keyed_books for book, _ in self._active[venue])
            and all(
                report.states.get((book, venue)) is StartState.RUNNING
                for book, _ in self._active[venue]
                if book in self._ports.keyed_books
            )
        )
        self._record(None, StartStep.S11, report.state.value)
        self._ports.notify(f"RECOVERY_{report.state.value}")

    # --- one venue's lane -----------------------------------------------------------------------

    async def _lane(self, bundle: VenueBundle) -> None:
        venue = bundle.venue
        try:
            await self._lane_steps(bundle)
        except Exception as error:  # noqa: BLE001 - a raised read or write of ONE venue: reads failing
            if not self._s9[venue].is_set():
                self._mark_unknown(venue, f"RAISED:{type(error).__name__}")
            else:
                self.report.reasons.append(f"{venue.value}:RAISED:{type(error).__name__}")
                for book, _ in self._active[venue]:
                    self.report.states.setdefault((book, venue), StartState.DEGRADED)
        finally:
            self._s9[venue].set()
            self._s11[venue].set()

    def _signable(self, bundle: VenueBundle, step: StartStep) -> bool:
        """K1 for ONE venue (P5 PLAN line 818): the global wall-clock part again and a round of
        THIS venue USABLE for signing. A venue that fails it sends no signed request at all (no
        stream login, no REST read): it is UNKNOWN at once and its lane ends."""
        gate = self._ports.clock_gate.state(bundle.clock.estimate())
        if gate is not ClockGateState.READY:
            self._record(bundle.venue, step, f"CLOCK_{gate.value}")
            self._mark_unknown(bundle.venue, f"K1:{gate.value}")
            return False
        return True

    async def _connect(self, bundle: VenueBundle) -> bool:
        """S0, S2 and S4 of ONE venue, in its own lane; False when K1 stopped it."""
        venue, report = bundle.venue, self.report
        # S0: this venue's own estimator round, then K1 for this venue.
        await self._bounded(StartStep.S0, venue, bundle.clock.round())
        if not self._signable(bundle, StartStep.S0):
            return False
        self._record(venue, StartStep.S0, "READY")
        # S2: its round again; K3 judges it against its own alarm; K1 again before any login.
        await self._bounded(StartStep.S2, venue, bundle.clock.round())
        report.clock_skew[venue] = bundle.clock.skew()
        if not self._signable(bundle, StartStep.S2):
            return False
        self._record(venue, StartStep.S2, "CLOCK_SKEW" if report.clock_skew[venue] else "OK")
        # S4: its private stream opened and BUFFERING before its REST reads.
        opened = await self._bounded(StartStep.S4, venue, bundle.stream.open())
        report.streams[venue] = opened is True
        self._record(venue, StartStep.S4, "BUFFERING" if opened is True else "DOWN")
        return True

    async def _lane_steps(self, bundle: VenueBundle) -> None:
        venue, ports = bundle.venue, self._ports
        progress = self.report.venues[venue]
        lanes = self._active[venue]
        if not await self._connect(bundle):
            return
        # S5: the FULL boot read of every book; nothing dispatched yet.
        reads: list[LaneRead] = list(await asyncio.gather(*(lane.boot_read() for _, lane in lanes)))
        read = tuple(
            (book, lane) for (book, lane), got in zip(lanes, reads, strict=True) if got.read
        )
        progress.unread = frozenset(book for book, _ in lanes) - {book for book, _ in read}
        self._record(venue, StartStep.S5, "READ" if not progress.unread else "UNREAD")
        if not read:
            self._mark_unknown(venue, "S5:UNREAD")
            return
        self._record(
            venue, StartStep.S6, f"DURABILITY={sum(r.durability_violations for r in reads)}"
        )
        # S7: PROTECT FIRST on this venue, before any other dispatch of it.
        for outcomes in await asyncio.gather(*(lane.protect_first() for _, lane in read)):
            progress.protected.extend(outcomes)
        self._record(venue, StartStep.S7, f"PROTECTIVE={len(progress.protected)}")
        # S8: our working entries of the entry-gate books cancelled by id, then other repairs.
        for outcomes in await asyncio.gather(
            *(lane.cancel_entries(entry_gate=book in ports.entry_gate_books) for book, lane in read)
        ):
            progress.cancelled.extend(outcomes)
        self._record(venue, StartStep.S8, f"REPAIRS={len(progress.cancelled)}")
        # S9: a FULL read after S7 and S8, then this venue's RiskState per durable book.
        await asyncio.gather(*(lane.reconcile() for _, lane in read))
        await self._restore_venue(venue)
        self._record(venue, StartStep.S9, self._restored_text(venue))
        self._s9[venue].set()
        if progress.unknown and progress.reason == "DEADLINE":
            progress.unknown, progress.reason = False, ""  # UNKNOWN clears by itself (4.6, G2)
            self._registry.clear_unknown(venue)
            self._record(venue, StartMark.LATE, "CLEARED")
        # S10: the buffered events released, two stable reads.
        for _, lane in read:
            lane.release_streams()
        for _ in range(STABLE_ATTEMPTS):
            if all(lane.stable() or lane.halted for _, lane in read) and self._venue_restored(
                venue
            ):
                break
            await ports.pause()
            for _, lane in read:
                if not lane.stable() and not lane.halted:
                    await lane.settle()
            await self._restore_venue(venue)
        stable = all(lane.stable() for _, lane in read)
        self._record(venue, StartStep.S10, "STABLE" if stable else "NOT_STABLE")
        # S11: RUNNING, DEGRADED or HALTED per (book, venue).
        for book, lane in lanes:
            self.report.states[(book, venue)] = self._state(bundle, book, lane)
        worst = {self.report.states[(book, venue)] for book, _ in lanes}
        self._record(venue, StartStep.S11, ",".join(sorted(state.value for state in worst)))

    def _state(self, bundle: VenueBundle, book: RiskBook, lane: StartLane) -> StartState:
        venue, ports = bundle.venue, self._ports
        if lane.halted:
            return StartState.HALTED
        if (
            not lane.stable()
            or book in self.report.venues[venue].unread
            or not self.report.streams.get(venue, False)
            or bundle.clock.skew()
            or (
                book in ports.durable_books
                and self.report.venue_restored.get((book, venue)) is not StateStatus.RESTORED
            )
            or (
                book in ports.keyed_books
                and (self._box is not SafeBoxState.READY or venue in self._unrestored)
            )
        ):
            return StartState.DEGRADED
        return StartState.RUNNING

    # --- S9 -------------------------------------------------------------------------------------

    def _venue_restored(self, venue: VenueId) -> bool:
        return all(
            self.report.venue_restored.get((book, venue)) is StateStatus.RESTORED
            for book, _ in self._active[venue]
            if book in self._ports.durable_books
        )

    def _restored_text(self, venue: VenueId) -> str:
        rows = [
            f"{book.value}={self.report.venue_restored[(book, venue)].value}"
            for book, _ in self._active[venue]
            if (book, venue) in self.report.venue_restored
        ]
        return ";".join(rows) or "NONE"

    async def _restore_venue(self, venue: VenueId) -> None:
        """S9 of each durable book's scope on this venue, from a reconciled read only."""
        ports, report = self._ports, self.report
        now = ports.corrected_utc_ns()
        for book, lane in self._active[venue]:
            key = (book, venue)
            if book not in ports.durable_books or report.venue_restored.get(key) is (
                StateStatus.RESTORED
            ):
                continue
            restore = ports.venue_restores.get(key)
            reconciled = lane.reconciled() and book not in report.venues[venue].unread
            report.venue_restored[key] = (
                StateStatus.UNRESTORED
                if restore is None or now is None
                else await restore.restore(reconciled=reconciled, corrected_now_ns=now)
            )

    async def _restore_aggregate(self, *, retry: bool = False) -> None:
        """S9 of each durable book's AGGREGATE scope, once every venue has its own S9 or is
        UNKNOWN; aggregate entries open after the first one (MV21). A retry restores only the
        books not yet RESTORED: a restore commits a transition over the live RiskState, so a
        RESTORED book is never restored twice."""
        ports, report, registry = self._ports, self.report, self._registry
        unknown = registry.unknown
        now = ports.corrected_utc_ns()
        done: list[str] = []
        for book in RiskBook:
            if book not in ports.durable_books or (
                retry and report.aggregate_restored.get(book) is StateStatus.RESTORED
            ):
                continue
            known = [
                lane
                for venue in registry.venues
                if venue not in unknown
                for held, lane in self._active.get(venue, ())
                if held is book
            ]
            # As E13 ``_reconciled``: a book that no known venue reconciled is not reconciled.
            reconciled = bool(known) and all(lane.reconciled() for lane in known)
            report.aggregate_restored[book] = (
                StateStatus.UNRESTORED
                if now is None
                else await ports.aggregate_restores[book].restore(
                    reconciled=reconciled, unknown=unknown, corrected_now_ns=now
                )
            )
            done.append(f"{book.value}={report.aggregate_restored[book].value}")
        names = ",".join(venue.value for venue in registry.venues if venue in unknown) or "NONE"
        if not retry:
            report.aggregate_open = True
            self._record(None, StartMark.AGGREGATE, f"OPEN;UNKNOWN={names}")
        elif done:
            self._record(None, StartMark.AGGREGATE, f"RETRY;{';'.join(done)};UNKNOWN={names}")

    async def retry_restore(self) -> None:
        """S9 again for every scope not yet RESTORED (the service calls it after a FULL run): a
        known venue past its S9, then the aggregate scope of every durable book not RESTORED. An
        UNKNOWN venue is never restored (its reads are failing)."""
        for venue in self._registry.venues:
            if (
                venue in self._s9
                and self._s9[venue].is_set()
                and not self._registry.is_unknown(venue)
            ):
                await self._restore_venue(venue)
        if self.report.aggregate_open:
            await self._restore_aggregate(retry=True)

    # --- entries ------------------------------------------------------------------------------

    def entry_refusal(self, book: RiskBook, venue: VenueId) -> RiskCode | None:  # noqa: PLR0911
        """Why a risk-increasing intent of ``book`` on ``venue`` is refused now (None: the start
        does not refuse it). Reductions, cancels and protection never ask this (INV-20)."""
        registry, report, ports = self._registry, self.report, self._ports
        if not registry.is_connected(venue):
            return RiskCode.VENUE_NOT_ACTIVE
        if registry.is_unknown(venue):
            return RiskCode.VENUE_STATE_UNKNOWN
        if not report.aggregate_open:
            return RiskCode.RECONCILIATION_PENDING
        if book in ports.durable_books and (
            report.venue_restored.get((book, venue)) is not StateStatus.RESTORED
            or report.aggregate_restored.get(book) is not StateStatus.RESTORED
        ):
            return RiskCode.STATE_NOT_RESTORED
        if book in ports.keyed_books and (
            self._box is not SafeBoxState.READY or venue in self._unrestored
        ):
            return RiskCode.GUARD_BLOCKED
        bundle = registry.bundle(venue)
        if bundle.clock.skew():
            return RiskCode.CLOCK_SKEW
        lane = bundle.lanes.get(book)
        if lane is None or (book, venue) not in report.states:
            return RiskCode.RECONCILIATION_PENDING
        # S4 is a startup observation; a failed open stays held until a new start.
        if book in ports.keyed_books and not report.streams.get(venue, False):
            return RiskCode.RECONCILIATION_PENDING
        return lane.entry_code()

    # --- lifetime -------------------------------------------------------------------------------

    async def join(self) -> None:
        """Wait for every venue's lane to end, a late venue's included."""
        await asyncio.gather(*self._lanes.values())

    async def close(self) -> None:
        """Cancel the lanes still running (shutdown) and wait for them."""
        running = [lane for lane in self._lanes.values() if not lane.done()]
        for lane in running:
            lane.cancel()
        await asyncio.gather(*running, return_exceptions=True)


class ReconStartLane:
    """``StartLane`` over the EXISTING E13 ``Recon`` and ``RepairExecutor`` of one book on one
    venue: exactly the calls ``RecoverySequence.run`` makes (S5 ``full("S5_BOOT", boot=True,
    execute=False)``; S7 ``protect_first`` on that read; S8 ``cancel_entries`` of its
    ``working_entries`` on an entry-gate book, then ``others``; S9 ``full("S9_RECONCILE",
    execute=False)``; S10 ``full("S10_STABLE")``)."""

    def __init__(self, recon: Recon, executor: RepairExecutor | None = None) -> None:
        if type(recon) is not Recon or (
            executor is not None and type(executor) is not RepairExecutor
        ):
            raise ValueError("VENUE_START_LANE_REFUSED")
        self._recon = recon
        self._executor = executor
        self._boot: ReconPass | None = None

    @property
    def book(self) -> RiskBook:
        return self._recon.book

    @property
    def venue_id(self) -> VenueId:
        return self._recon.venue_id

    @property
    def halted(self) -> bool:
        return self._recon.halted

    async def boot_read(self) -> LaneRead:
        result = await self._recon.full("S5_BOOT", boot=True, execute=False)
        self._boot = result
        if result is None:
            return LaneRead(read=False)
        return LaneRead(read=True, durability_violations=1 if result.durability_violation else 0)

    async def protect_first(self) -> tuple[RepairOutcome, ...]:
        boot, executor = self._boot, self._executor
        if boot is None or executor is None:
            return ()
        return tuple(await executor.protect_first(boot.verdicts, boot.read))

    async def cancel_entries(self, *, entry_gate: bool) -> tuple[RepairOutcome, ...]:
        boot, executor = self._boot, self._executor
        if boot is None or executor is None:
            return ()
        outcomes: list[RepairOutcome] = []
        if entry_gate:
            outcomes.extend(await executor.cancel_entries(working_entries(boot.read)))
        outcomes.extend(await executor.others(boot.verdicts, boot.read, trigger=boot.report_id))
        return tuple(outcomes)

    async def reconcile(self) -> bool:
        await self._recon.full("S9_RECONCILE", execute=False)
        return self.reconciled()

    def reconciled(self) -> bool:
        last = self._recon.last
        return (
            last is not None
            and last.kind is PassKind.FULL
            and last.consistent
            and not self._recon.halted
        )

    async def settle(self) -> None:
        await self._recon.full("S10_STABLE")

    def release_streams(self) -> None:
        self._recon.release_streams()

    def stable(self) -> bool:
        return self._recon.stable()

    def entry_code(self) -> RiskCode | None:
        return self._recon.entry_code()


__all__ = (
    "DEFAULT_STEP_DEADLINE_S",
    "DEFAULT_VENUE_DEADLINE_S",
    "AggregateRestore",
    "ReconStartLane",
    "StartMark",
    "VenueProgress",
    "VenueStart",
    "VenueStartPorts",
    "VenueStartReport",
    "VenueStepRecord",
)
