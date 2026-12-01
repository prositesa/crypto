"""MV21: the venue registry, one bundle of per-venue parts for every CONNECTED venue.

Owner documents: .cache/mv-design/PLAN.md task MV21 (lines 1632-1657), section 4.1 (line 255: a
venue is one key, one wallet, one reconciliation, one clock estimator and one rate-pool family),
section 4.3 (line 322: one RateGovernor, Recon, clock estimator and private stream per venue) and
rule MV-0 (lines 351-354); .cache/p5-design/PLAN.md rule K3 (lines 819-824), 7.8 (f) (line 953)
and AMENDMENT 4 (line 2109: locks per (venue_id, symbol); line 2113: the RateGovernor and the K3
clock gate per VenueId); .cache/kr-design/PLAN.md lines 1918 and 2180 (the Kraken bundle and its
K3 alarm; every MV21 table is total over the four venues).

What a bundle holds for ONE venue (``VenueBundle``), each part made here once per venue and never
shared with another venue:

* ``governor``: the venue's own ``RateGovernor``, bound to that venue ALONE, so a request routed
  to another venue's governor is refused before anything is sent ("no explicit rate policy for
  this venue"). Mutation M21-2 is one governor shared across venues: a bundle refuses a governor
  that serves any other venue, and the registry refuses any part held by two bundles, so a shared
  governor cannot be composed.
* ``clock``: ``VenueClockGate``, the venue's own ``ClockOffsetEstimator`` with its own K3 alarm
  (``DEFAULT_CLOCK_ALARM_MS``: Bybit 500 ms and OKX 5 s by the MV21 line; Binance the documented
  ``time.offset_alarm_ms`` of 500 ms; Kraken venue.kraken.clock_alarm_ms 2000 ms, KR18). A skew
  blocks entries on that venue only; reads and protective writes continue (K3). A wall-clock
  step invalidates every venue's samples (``VenueRegistry.wall_step``).
* ``lanes``: the venue's reconciliation, one ``StartLane`` per book (the service adapts the
  existing E13 ``Recon`` and ``RepairExecutor`` with ``start.ReconStartLane``).
* ``guard``: the venue's Guard jobs (``GuardJobs``; the existing ``execution.guard.Guard`` fits),
  required for every venue.
* ``stream``: the venue's private stream, opened and BUFFERING before its REST reads (7.6 S4).
* ``breaker``: ``VenueBreaker``, the venue's EXCHANGE_FAULT input of P5 7.8 (f).
* ``accounts``: ``RetainedAccountReader``, the venue's AccountReader (H5-04) that also keeps the
  venue's last RECONCILED account, so the exposure of an UNKNOWN venue is never dropped (MV-0;
  mutation M21-3 drops it). ``VenueAccountPort`` serves it to ``RiskInputs.accounts``.
* ``io``: ``VenueIo``, one worker thread per venue: a blocking call of one venue never blocks
  core's loop or another venue.

Engines get their ports from the registry only (``VenueParts`` handed to the service's
factories, or ``VenueRegistry.bundle``); no engine imports an adapter (AR-R-01-ENG unchanged).
Locks are per (venue_id, symbol) and the book lock stays per BOOK (``VenueLocks``).

Nothing here sends, signs, reads a host clock or builds an adapter: the service supplies every
port in a ``VenueSpec`` and composes the registry at boot (E17).

Two ways to build ONE registry (the same ``VenueRegistry`` type either way):

* ``build_registry`` (every existing caller): per venue its parts, then its lanes and Guard from
  the service's factories, then the registry; any factory or bundle failure raises globally.
* Staged (E17, Root/UID 2026-11-07): the genuine Guard and lanes need the Engine, and the Engine
  needs ``RuntimeInputs`` whose ``VenueSources.account`` is exactly ``account_port(venue)``.
  ``stage_registry`` makes every connected venue's parts, seeded ``RetainedAccountReader``,
  ``VenueAccountPort`` and the ``RegistryAccounts`` once (phase STAGED: no lane, no Guard, no
  bundle); the service builds its Engine over those ports, then calls ``finalize`` ONCE with one
  finisher per venue, which receives the registry's own ``VenueParts`` and returns the genuine
  lanes and Guard it built. Finalize never re-creates a part, reader or port. A venue whose
  finisher is missing, raises or returns something refused stays connected with its parts, seed
  and port and is UNKNOWN for the process lifetime (``VenueBuildState.FAILED``, Root's condition
  of 2026-11-07 09:24): its port serves the seed of each SEEDED book in full (MV-0), it never
  gets a dummy, a placeholder or another venue's lanes, and every other venue keeps its own
  start. A declared book of a FAILED venue with no seed has no reconciled account in this
  process: its port answers None (as for any UNKNOWN venue without a seed), and finalize records
  it in ``VenueFailure.unseeded`` (the start reports it) so that the consumer can gate on it.
"""

import asyncio
from collections import deque
from collections.abc import Callable, Iterable, Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from enum import StrEnum
from types import MappingProxyType
from typing import Final, Protocol, Self, runtime_checkable

from trader.execution.rate import RateGovernor, VenueRatePolicy
from trader.recon.account import DEFAULT_MAX_AGE_MS, ReconAccountReader
from trader.recon.repairs import RepairOutcome
from trader_domain.clock import (
    DEFAULT_OFFSET_ALARM_MS,
    NS_PER_S,
    AsyncTimeSource,
    Clock,
    ClockOffsetEstimator,
    ClockOffsetPolicy,
    ClockOffsetState,
    OffsetEstimate,
)
from trader_domain.rate_budget import WeightBudgetFactory
from trader_domain.recon_model import AccountProjection
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_inputs import AccountState
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import VenueId

BYBIT_CLOCK_ALARM_MS: Final = 500
"""MV21: "K3 gate (Bybit alarm 500 ms ...)" (.cache/mv-design/PLAN.md line 1641)."""
OKX_CLOCK_ALARM_MS: Final = 5_000
"""MV21: "K3 gate (... OKX alarm 5 s)" (.cache/mv-design/PLAN.md line 1641)."""
KRAKEN_CLOCK_ALARM_MS: Final = 2_000
"""venue.kraken.clock_alarm_ms 2000 (.cache/kr-design/PLAN.md line 1918, KR18)."""
DEFAULT_CLOCK_ALARM_MS: Final[Mapping[VenueId, int]] = MappingProxyType(
    {
        VenueId.BINANCE: DEFAULT_OFFSET_ALARM_MS,
        VenueId.BYBIT: BYBIT_CLOCK_ALARM_MS,
        VenueId.OKX: OKX_CLOCK_ALARM_MS,
        VenueId.KRAKEN: KRAKEN_CLOCK_ALARM_MS,
    }
)
"""The K3 alarm of each venue, total over ``VenueId``; a ``VenueSpec`` may name its own."""
UNKNOWN_TRIP_COUNT: Final = 3
"""exec.fault.unknown_trip_count (.cache/p5-design/PLAN.md lines 953 and 1492)."""
UNKNOWN_TRIP_WINDOW_S: Final = 3600
"""exec.fault.unknown_trip_window_s (.cache/p5-design/PLAN.md lines 953 and 1492)."""


# --- the ports the service hands in ---------------------------------------------------------


@dataclass(frozen=True, slots=True)
class LaneRead:
    """S5 and S6 of one book on one venue: whether its FULL boot read happened (False: nothing
    could be read, so nothing of it is known), and how many durability findings (D14) it had."""

    read: bool
    durability_violations: int = 0


@runtime_checkable
class StartLane(Protocol):
    """One book's reconciliation on one venue, as the start sequence drives it (P5 7.6 S5-S11).

    ``start.ReconStartLane`` is this over the existing E13 ``Recon`` and ``RepairExecutor``."""

    @property
    def book(self) -> RiskBook: ...

    @property
    def venue_id(self) -> VenueId: ...

    @property
    def halted(self) -> bool: ...

    async def boot_read(self) -> LaneRead:
        """S5: the FULL read of every segment, nothing dispatched."""
        ...

    async def protect_first(self) -> tuple[RepairOutcome, ...]:
        """S7: place, verify or emergency-close the protection of every position of the boot
        read, before any other dispatch on this venue."""
        ...

    async def cancel_entries(self, *, entry_gate: bool) -> tuple[RepairOutcome, ...]:
        """S8: our working entries cancelled by their own ids (when ``entry_gate``), then the
        other repairs of the boot read."""
        ...

    async def reconcile(self) -> bool:
        """S9: a FULL read after S7 and S8; True when it is consistent."""
        ...

    def reconciled(self) -> bool:
        """The latest FULL read is consistent and the lane is not halted."""
        ...

    async def settle(self) -> None:
        """S10: one more FULL read toward the two stable reads."""
        ...

    def release_streams(self) -> None:
        """S10: release the buffered private-stream events."""
        ...

    def stable(self) -> bool: ...

    def entry_code(self) -> RiskCode | None:
        """Why this lane refuses a risk-increasing entry now (None: it does not)."""
        ...


@runtime_checkable
class VenueStream(Protocol):
    """The private stream of one venue (E9: one per venue); S4 opens it."""

    async def open(self) -> bool:
        """Open the stream and BUFFER its events before any REST read; False when it is down."""
        ...


@runtime_checkable
class GuardJobs(Protocol):
    """The Guard jobs of one venue (``execution.guard.Guard`` fits)."""

    def pending(self) -> tuple[object, ...]: ...

    async def run_due(self) -> tuple[object, ...]: ...


# --- the per-venue parts made here ------------------------------------------------------------


@runtime_checkable
class VenueClockPort(Protocol):
    """The actual venue clock owner consumed by staged startup."""

    @property
    def venue(self) -> VenueId: ...

    @property
    def clock(self) -> Clock: ...

    @property
    def policy(self) -> ClockOffsetPolicy: ...

    async def round(self) -> OffsetEstimate: ...

    def estimate(self) -> OffsetEstimate: ...

    def usable(self) -> bool: ...

    def skew(self) -> bool: ...

    def wall_step(self) -> None: ...


class VenueClockGate:
    """K3 of ONE venue (P5 PLAN lines 819-824; AMENDMENT 4 E11): its own estimator and alarm.

    ``usable`` is the K1 condition of this venue (a round USABLE for signing); ``skew`` is
    NTC.CLOCK_SKEW on this venue only: |offset| + uncertainty at or above its alarm, or no usable
    sample (the estimator's NO_TRADE): entries are blocked there, reads and protective writes go
    on. A wall-clock step invalidates the samples (``wall_step``)."""

    def __init__(
        self,
        *,
        venue: VenueId,
        clock: Clock,
        source: AsyncTimeSource,
        policy: ClockOffsetPolicy,
    ) -> None:
        if type(venue) is not VenueId or type(policy) is not ClockOffsetPolicy:
            raise ValueError("VENUE_CLOCK_REFUSED")
        self._venue = venue
        self._clock = clock
        self._source = source
        self._estimator = ClockOffsetEstimator(clock, policy)

    @property
    def venue(self) -> VenueId:
        return self._venue

    @property
    def clock(self) -> Clock:
        return self._clock

    @property
    def policy(self) -> ClockOffsetPolicy:
        return self._estimator.policy

    @property
    def estimator(self) -> ClockOffsetEstimator:
        return self._estimator

    @property
    def alarm_ms(self) -> int:
        return self._estimator.policy.offset_alarm_ms

    async def round(self) -> OffsetEstimate:
        """One round of probes against THIS venue's time endpoint (S0, S2)."""
        await self._estimator.measure_round_async(self._source)
        return self._estimator.estimate()

    def estimate(self) -> OffsetEstimate:
        return self._estimator.estimate()

    def usable(self) -> bool:
        return self._estimator.estimate().usable_for_signing

    def skew(self) -> bool:
        return self._estimator.estimate().state is ClockOffsetState.NO_TRADE

    def wall_step(self) -> None:
        self._estimator.invalidate()


class VenueBreaker:
    """The EXCHANGE_FAULT input of ONE venue (P5 PLAN 7.8 (f), line 953): at least
    ``trip_count`` UNKNOWN outcomes resolved ABSENT or late within ``window_s``. It is an input of
    that venue's trip only (MV plan 4.4 trip table: "exchange fault | v | entries on v")."""

    def __init__(
        self,
        *,
        venue: VenueId,
        clock: Clock,
        trip_count: int = UNKNOWN_TRIP_COUNT,
        window_s: int = UNKNOWN_TRIP_WINDOW_S,
    ) -> None:
        if (
            type(venue) is not VenueId
            or type(trip_count) is not int
            or trip_count <= 0
            or type(window_s) is not int
            or window_s <= 0
        ):
            raise ValueError("VENUE_BREAKER_REFUSED")
        self._venue = venue
        self._clock = clock
        self._count = trip_count
        self._window_ns = window_s * NS_PER_S
        self._marks: deque[int] = deque()

    @property
    def venue(self) -> VenueId:
        return self._venue

    def record_unknown_outcome(self, *, absent_or_late: bool) -> bool:
        """One UNKNOWN outcome of this venue was resolved; True when the input now stands."""
        if type(absent_or_late) is not bool:
            raise ValueError("VENUE_BREAKER_OUTCOME_REFUSED")
        if absent_or_late:
            self._marks.append(self._clock.monotonic_ns())
        return self.exchange_fault()

    def exchange_fault(self) -> bool:
        now = self._clock.monotonic_ns()
        while self._marks and now - self._marks[0] > self._window_ns:
            self._marks.popleft()
        return len(self._marks) >= self._count


class VenueLocks:
    """P5 AMENDMENT 4 E4: the dispatch locks are per (venue_id, symbol), so the same symbol on two
    venues never waits on one lock; the book lock stays one per BOOK, across venues."""

    def __init__(self) -> None:
        self._symbols: dict[tuple[VenueId, str], asyncio.Lock] = {}
        self._books: dict[RiskBook, asyncio.Lock] = {}

    def symbol(self, venue: VenueId, symbol: str) -> asyncio.Lock:
        if type(venue) is not VenueId or type(symbol) is not str or not symbol:
            raise ValueError("VENUE_LOCK_REFUSED")
        lock = self._symbols.get((venue, symbol))
        if lock is None:
            lock = self._symbols[(venue, symbol)] = asyncio.Lock()
        return lock

    def book(self, book: RiskBook) -> asyncio.Lock:
        if type(book) is not RiskBook:
            raise ValueError("VENUE_LOCK_REFUSED")
        lock = self._books.get(book)
        if lock is None:
            lock = self._books[book] = asyncio.Lock()
        return lock


class VenueIo:
    """Venue I/O never blocks core's loop (MV21): a blocking call of this venue runs on this
    venue's own worker thread, so it holds neither the loop nor another venue's calls."""

    def __init__(self, venue: VenueId) -> None:
        if type(venue) is not VenueId:
            raise ValueError("VENUE_IO_REFUSED")
        self._venue = venue
        self._executor: ThreadPoolExecutor | None = None
        self._closed = False

    @property
    def venue(self) -> VenueId:
        return self._venue

    async def run[T](self, call: Callable[[], T]) -> T:
        if self._closed:
            raise RuntimeError("VENUE_IO_CLOSED")
        if self._executor is None:
            self._executor = ThreadPoolExecutor(
                max_workers=1, thread_name_prefix=f"venue-io-{self._venue.value}"
            )
        return await asyncio.get_running_loop().run_in_executor(self._executor, call)

    def close(self) -> None:
        self._closed = True
        if self._executor is not None:
            self._executor.shutdown(wait=False, cancel_futures=True)


class RetainedAccountReader(ReconAccountReader):
    """The E13 ``ReconAccountReader`` of ONE venue that also keeps the venue's last RECONCILED
    account (MV-0: a stale or UNKNOWN venue "still counts its exposure in full, at the last
    reconciled quantities").

    ``account`` is the E13 answer unchanged (None when missing, unbuildable or older than
    recon.account_max_age_ms). ``last_reconciled`` is the newest account a FULL read reconciled,
    whatever its age. ``seed`` is the service's durable copy of the last one (it survives a
    restart) and ``persist`` receives every newer one, so the service can keep it durable.
    ``persist`` is called synchronously from the E13 projection on core's loop: it must only hand
    the account off (to the store's writer), never write in place. The durable store is
    ``trader.store.repos.account_seed.AccountSeedStore``: its ``load`` gives ``seed`` at start and
    its ``persist`` is this port (the service wires both, E17). Without a seed, a venue UNKNOWN at
    boot has no reconciled account yet and its port answers None."""

    def __init__(
        self,
        *,
        venue: VenueId,
        clock: Clock,
        max_age_ms: int = DEFAULT_MAX_AGE_MS,
        seed: Mapping[RiskBook, AccountState] | None = None,
        persist: Callable[[RiskBook, AccountState], None] | None = None,
    ) -> None:
        super().__init__(clock=clock, max_age_ms=max_age_ms)
        if type(venue) is not VenueId:
            raise ValueError("RECON_ACCOUNT_SCOPE_REFUSED")
        self._venue = venue
        self._last: dict[RiskBook, AccountState] = {}
        for book, account in (seed or {}).items():
            self._retain(book, account)
        self._persist = persist

    @property
    def venue(self) -> VenueId:
        return self._venue

    def _retain(self, book: RiskBook, account: AccountState) -> bool:
        if (
            type(book) is not RiskBook
            or type(account) is not AccountState
            or account.venue_id is not self._venue
            or not account.reconciled
        ):
            raise ValueError("RECON_ACCOUNT_RETAIN_REFUSED")
        current = self._last.get(book)
        if current is not None and current.as_of_utc_ns > account.as_of_utc_ns:
            return False
        self._last[book] = account
        return True

    def update(
        self,
        book: RiskBook,
        venue: VenueId,
        projection: AccountProjection,
        observed_mono_ns: int,
    ) -> None:
        """The E13 update; a reconciled account it took is also retained (and persisted)."""
        if venue is not self._venue:
            raise ValueError("RECON_ACCOUNT_VENUE_REFUSED")
        super().update(book, venue, projection, observed_mono_ns)
        account = projection.account
        held = self._held.get((book, venue))
        if account is None or not account.reconciled or held is None:
            return
        taken = held.projection is projection and self._retain(book, account)
        if taken and self._persist is not None:
            self._persist(book, account)

    def account(self, book: RiskBook, venue: VenueId) -> AccountState | None:
        return None if venue is not self._venue else super().account(book, venue)

    def last_reconciled(self, book: RiskBook) -> AccountState | None:
        return self._last.get(book)


class VenueAccountPort:
    """The AccountReader of ONE venue, for its ``VenueSources.account`` (P4 R11, MV1).

    A known venue answers its fresh reconciled account. An UNKNOWN venue, or one without a fresh
    account (missing, refused or older than recon.account_max_age_ms), answers its LAST
    RECONCILED account (MV-0): the aggregate layer then counts it stale (0 to E_agg) while its
    exposure counts in full, and the venue layer's own account gate still refuses an entry on it
    (CALC_FAILURE for an old account). None only when no reconciled account was ever seen."""

    def __init__(self, reader: RetainedAccountReader, unknown: Callable[[VenueId], bool]) -> None:
        if type(reader) is not RetainedAccountReader:
            raise ValueError("VENUE_ACCOUNT_PORT_REFUSED")
        self._reader = reader
        self._unknown = unknown

    @property
    def venue(self) -> VenueId:
        return self._reader.venue

    def account(self, book: RiskBook, venue: VenueId) -> AccountState | None:
        if venue is not self._reader.venue:
            return None
        fresh = self._reader.account(book, venue)
        if fresh is not None and not self._unknown(venue):
            return fresh
        return self._reader.last_reconciled(book)


class RegistryAccounts:
    """One AccountReader over every connected venue (``RiskInputs.accounts`` holds at most one
    account per venue); a venue that is not connected answers None."""

    def __init__(self, ports: Mapping[VenueId, VenueAccountPort]) -> None:
        self._ports = MappingProxyType(dict(ports))

    def account(self, book: RiskBook, venue: VenueId) -> AccountState | None:
        port = self._ports.get(venue)
        return None if port is None else port.account(book, venue)


# --- the bundle, its spec and the registry -----------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class VenueParts:
    """What the registry made for ONE venue, handed to the service's factories: an engine of this
    venue gets its ports from here only."""

    venue: VenueId
    governor: RateGovernor
    clock: VenueClockPort
    accounts: RetainedAccountReader
    breaker: VenueBreaker
    io: VenueIo
    locks: VenueLocks


@dataclass(frozen=True, slots=True, kw_only=True)
class VenueSpec:
    """What the service supplies for ONE connected venue: its rate policy and budget, its time
    endpoint, its private stream, and the factories of its reconciliation lanes (one per book)
    and Guard jobs, which receive the venue's ``VenueParts``. ``seed`` and ``persist`` carry the
    venue's last reconciled account across a restart (MV-0): ``AccountSeedStore.load`` and
    ``AccountSeedStore.persist`` of ``trader.store.repos.account_seed``."""

    venue: VenueId
    rate_policy: VenueRatePolicy
    budget_factory: WeightBudgetFactory
    time_source: AsyncTimeSource
    stream: VenueStream
    lanes: Callable[[VenueParts], Mapping[RiskBook, StartLane]]
    guard: Callable[[VenueParts], GuardJobs]
    """Required: "Per venue: ... Guard jobs" (MV PLAN line 1641), whatever books it holds."""
    clock_alarm_ms: int | None = None
    trip_count: int = UNKNOWN_TRIP_COUNT
    trip_window_s: int = UNKNOWN_TRIP_WINDOW_S
    seed: Mapping[RiskBook, AccountState] = field(default_factory=dict)
    persist: Callable[[RiskBook, AccountState], None] | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class VenueBundle:
    """Every per-venue part of ONE venue (MV21): see the module docstring."""

    venue: VenueId
    governor: RateGovernor
    clock: VenueClockPort
    accounts: RetainedAccountReader
    breaker: VenueBreaker
    io: VenueIo
    lanes: Mapping[RiskBook, StartLane]
    guard: GuardJobs
    stream: VenueStream

    def __post_init__(self) -> None:
        stream: object = self.stream
        guard: object = self.guard
        if (
            type(self.venue) is not VenueId
            or type(self.governor) is not RateGovernor
            or (self.clock.venue, self.accounts.venue, self.breaker.venue, self.io.venue)
            != (self.venue,) * 4
            or not isinstance(stream, VenueStream)
            or not isinstance(guard, GuardJobs)
        ):
            raise ValueError("VENUE_BUNDLE_REFUSED")
        self.governor.snapshot(self.venue)  # the governor serves this venue (ValueError if not)
        for other in VenueId:  # ... and no other venue (M21-2: one governor per venue)
            if other is self.venue:
                continue
            try:
                self.governor.snapshot(other)
            except ValueError:
                continue
            raise ValueError("VENUE_BUNDLE_GOVERNOR_SHARED")
        rows: tuple[tuple[object, object], ...] = tuple(self.lanes.items())
        if not rows or any(
            type(book) is not RiskBook
            or not isinstance(lane, StartLane)
            or lane.book is not book
            or lane.venue_id is not self.venue
            for book, lane in rows
        ):
            raise ValueError("VENUE_BUNDLE_LANE_REFUSED")

    @property
    def books(self) -> tuple[RiskBook, ...]:
        return tuple(book for book in RiskBook if book in self.lanes)


_PER_VENUE_PARTS: Final = ("governor", "clock", "accounts", "breaker", "io", "guard", "stream")
"""The parts of a ``VenueBundle`` that no two venues may share."""


# --- the staged construction (E17: the Engine exists between stage and finalize) ---------------


class RegistryPhase(StrEnum):
    """Where one registry stands: ``stage_registry`` makes it STAGED, ``finalize`` passes it
    through FINALIZING to FINALIZED once; ``VenueRegistry(bundles, locks=...)`` (and so
    ``build_registry``) is FINALIZED at construction."""

    STAGED = "STAGED"
    """Parts, readers and ports made; no lane, no Guard; bundles refused."""
    FINALIZING = "FINALIZING"
    """Inside ``finalize``; bundles still refused; a second ``finalize`` refused."""
    FINALIZED = "FINALIZED"


class VenueBuildState(StrEnum):
    """One connected venue's construction: STAGED until the registry is FINALIZED, then READY
    (its genuine ``VenueBundle`` is installed) or FAILED (no genuine lanes or Guard: UNKNOWN for
    the process lifetime, its seed counted in full; nothing ever moves it to READY)."""

    STAGED = "STAGED"
    READY = "READY"
    FAILED = "FAILED"


class FinalizeFault(StrEnum):
    """Why one venue is FAILED after ``finalize`` (recorded, never raised)."""

    NO_FINISHER = "NO_FINISHER"
    """No finisher was given for this staged venue."""
    FINISH_RAISED = "FINISH_RAISED"
    """The finisher raised an ``Exception``."""
    FINISH_REFUSED = "FINISH_REFUSED"
    """It returned something that is not exactly a ``VenueFinished``."""
    LANES_REFUSED = "LANES_REFUSED"
    """Lanes not a mapping, empty, a key not a ``RiskBook``, a lane not a ``StartLane``, a lane
    whose book is not its key or whose venue is not this venue (another venue's plans)."""
    BOOKS_CHANGED = "BOOKS_CHANGED"
    """The lanes' books are not exactly the books declared at stage."""
    GUARD_REFUSED = "GUARD_REFUSED"
    """The guard is not a ``GuardJobs`` (None, a placeholder of no shape)."""
    SHARED_PART = "SHARED_PART"
    """One object (a guard or a lane, either role) was returned for two venues: every venue that
    would be READY holding it fails."""
    BUNDLE_REFUSED = "BUNDLE_REFUSED"
    """Any other refusal of the bundle (unreachable by design: kept so that no refusal is ever
    mapped to READY)."""


@dataclass(frozen=True, slots=True, kw_only=True)
class VenueStageSpec:
    """One CONNECTED venue before its lanes and Guard exist: a ``VenueSpec`` without the lane
    and Guard factories, plus the books the venue holds (``books``: nonempty; its lanes must
    cover exactly these; E17 passes ``AccountSeedStore.books``). ``seed`` and ``persist`` are
    ``AccountSeedStore.load`` and ``AccountSeedStore.persist`` as for ``VenueSpec``."""

    venue: VenueId
    books: frozenset[RiskBook]
    rate_policy: VenueRatePolicy
    budget_factory: WeightBudgetFactory
    time_source: AsyncTimeSource
    stream: VenueStream
    clock_alarm_ms: int | None = None
    clock_gate: VenueClockPort | None = None
    clock_policy: ClockOffsetPolicy | None = None
    trip_count: int = UNKNOWN_TRIP_COUNT
    trip_window_s: int = UNKNOWN_TRIP_WINDOW_S
    seed: Mapping[RiskBook, AccountState] = field(default_factory=dict)
    persist: Callable[[RiskBook, AccountState], None] | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class VenueFinished:
    """What one venue's finisher built from the registry's own ``VenueParts``: its genuine
    lanes (one per declared book) and Guard jobs. A plain carrier: ``finalize`` validates it, so
    a bad value is that venue's FAILED state, never a raise."""

    lanes: Mapping[RiskBook, StartLane]
    guard: GuardJobs


type VenueFinisher = Callable[[VenueParts], VenueFinished]
"""One venue's finisher: called once by ``finalize`` with ``registry.parts(venue)``."""


@dataclass(frozen=True, slots=True, kw_only=True)
class VenueFailure:
    """One FAILED venue of a finalize. ``error`` is the refusal code, or for FINISH_RAISED the
    exception's type name only (never its message). ``returned`` is the ``VenueFinished`` the
    finisher returned and the registry refused, kept for its owner to dispose of (never started,
    never in a bundle); None when no ``VenueFinished`` was returned. No guard and no lane of a
    READY venue is ever in a ``returned`` the registry could read (``FinalizeFault.SHARED_PART``);
    ``lanes`` that is not a readable mapping is never opened, so its contents are unchecked.

    ``unseeded``: the venue's declared books (``RiskBook`` order) with NO reconciled account at
    the commit. A FAILED venue is never reconciled in this process, so its port answers None for
    them for the process lifetime and their exposure is not counted anywhere (MV-0 holds for the
    seeded books only); the start reports them (``FINALIZE:<fault>:UNSEEDED=<books>``)."""

    venue: VenueId
    fault: FinalizeFault
    error: str
    returned: VenueFinished | None
    unseeded: tuple[RiskBook, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class RegistryFinalization:
    """The one finalize of a registry: ``ready`` and ``failed`` (both in ``VenueId`` order)
    partition its connected venues exactly."""

    ready: tuple[VenueId, ...]
    failed: Mapping[VenueId, VenueFailure]


_BUNDLE_FAULTS: Final[Mapping[str, FinalizeFault]] = MappingProxyType(
    {
        "VENUE_BUNDLE_REFUSED": FinalizeFault.GUARD_REFUSED,
        "VENUE_BUNDLE_LANE_REFUSED": FinalizeFault.LANES_REFUSED,
        "VENUE_BUNDLE_GOVERNOR_SHARED": FinalizeFault.BUNDLE_REFUSED,
    }
)
"""A ``VenueBundle`` refusal inside ``finalize``: every other part is the registry's own and the
stream was checked at stage, so VENUE_BUNDLE_REFUSED can only be the guard."""


class VenueRegistry:
    """Every CONNECTED venue's bundle (MV21), in ``VenueId`` order: the one place engines get
    their per-venue ports from. ``mark_unknown`` and ``clear_unknown`` hold the verdict that a
    venue's reads are failing (the start sequence's; later the VenueSupervisor's, MV22): the
    venue's account port then serves its last reconciled account (MV-0).

    ``VenueRegistry(bundles, locks=...)`` is FINALIZED at construction, every venue READY.
    ``stage_registry`` makes a STAGED one that ``finalize`` completes once (module docstring).
    The parts, readers, account ports and ``accounts`` of a registry are made once, in
    ``_open``, and are the same objects in every phase."""

    _bundles: dict[VenueId, VenueBundle]
    _failed: dict[VenueId, VenueFailure]
    _finalization: RegistryFinalization | None
    _phase: RegistryPhase

    def __init__(self, bundles: tuple[VenueBundle, ...], *, locks: VenueLocks) -> None:
        if (
            type(bundles) is not tuple
            or not bundles
            or any(type(bundle) is not VenueBundle for bundle in bundles)
            or type(locks) is not VenueLocks
        ):
            raise ValueError("VENUE_REGISTRY_REFUSED")
        venues = [bundle.venue for bundle in bundles]
        if len(set(venues)) != len(venues):
            raise ValueError("VENUE_REGISTRY_DUPLICATE_VENUE")
        # Every part is one venue's alone (module docstring): the same object in two bundles,
        # a shared governor first (M21-2), is refused.
        for part in _PER_VENUE_PARTS:
            if len({id(getattr(bundle, part)) for bundle in bundles}) != len(bundles):
                raise ValueError("VENUE_REGISTRY_SHARED_PART")
        self._open(
            parts={
                bundle.venue: VenueParts(
                    venue=bundle.venue,
                    governor=bundle.governor,
                    clock=bundle.clock,
                    accounts=bundle.accounts,
                    breaker=bundle.breaker,
                    io=bundle.io,
                    locks=locks,
                )
                for bundle in bundles
            },
            books={bundle.venue: frozenset(bundle.lanes) for bundle in bundles},
            streams={bundle.venue: bundle.stream for bundle in bundles},
            locks=locks,
        )
        given = {bundle.venue: bundle for bundle in bundles}
        self._bundles = {venue: given[venue] for venue in self._parts}
        self._finalization = RegistryFinalization(
            ready=tuple(self._bundles), failed=MappingProxyType({})
        )
        self._phase = RegistryPhase.FINALIZED

    def _open(
        self,
        *,
        parts: Mapping[VenueId, VenueParts],
        books: Mapping[VenueId, frozenset[RiskBook]],
        streams: Mapping[VenueId, VenueStream],
        locks: VenueLocks,
    ) -> None:
        """The one place a registry's parts, account ports and ``accounts`` are made (STAGED:
        no bundle yet). Nothing assigns them again."""
        order = tuple(VenueId)
        self._parts = {venue: parts[venue] for venue in order if venue in parts}
        self._books = {venue: books[venue] for venue in self._parts}
        self._streams = {venue: streams[venue] for venue in self._parts}
        self._locks = locks
        self._unknown: set[VenueId] = set()
        self._ports = {
            venue: VenueAccountPort(made.accounts, self.is_unknown)
            for venue, made in self._parts.items()
        }
        self._accounts = RegistryAccounts(self._ports)
        self._bundles = {}
        self._failed = {}
        self._finalization = None
        self._phase = RegistryPhase.STAGED
        self._closed = False

    @classmethod
    def _staged(
        cls,
        *,
        parts: Mapping[VenueId, VenueParts],
        books: Mapping[VenueId, frozenset[RiskBook]],
        streams: Mapping[VenueId, VenueStream],
        locks: VenueLocks,
    ) -> Self:
        """The STAGED registry of ``stage_registry`` (this module's own constructor)."""
        registry = cls.__new__(cls)
        cls._open(registry, parts=parts, books=books, streams=streams, locks=locks)
        return registry

    @property
    def venues(self) -> tuple[VenueId, ...]:
        """Every connected venue (STAGED, READY or FAILED), in ``VenueId`` order."""
        return tuple(self._parts)

    @property
    def locks(self) -> VenueLocks:
        return self._locks

    @property
    def accounts(self) -> RegistryAccounts:
        return self._accounts

    @property
    def unknown(self) -> frozenset[VenueId]:
        return frozenset(self._unknown)

    @property
    def phase(self) -> RegistryPhase:
        return self._phase

    @property
    def closed(self) -> bool:
        return self._closed

    @property
    def finalization(self) -> RegistryFinalization | None:
        """The one finalize's outcome; None until FINALIZED."""
        return self._finalization

    def _require_finalized(self) -> None:
        if self._phase is not RegistryPhase.FINALIZED:
            raise RuntimeError("VENUE_REGISTRY_NOT_FINALIZED")

    def _connected(self, venue: VenueId) -> None:
        if venue not in self._parts:
            raise ValueError("VENUE_NOT_CONNECTED")

    def bundles(self) -> tuple[VenueBundle, ...]:
        """The READY venues' bundles (lanes and Guard exist only once FINALIZED)."""
        self._require_finalized()
        return tuple(self._bundles.values())

    def is_connected(self, venue: VenueId) -> bool:
        return venue in self._parts

    def bundle(self, venue: VenueId) -> VenueBundle:
        self._require_finalized()
        found = self._bundles.get(venue)
        if found is None:
            raise ValueError(
                "VENUE_BUNDLE_FAILED" if venue in self._failed else "VENUE_NOT_CONNECTED"
            )
        return found

    def parts(self, venue: VenueId) -> VenueParts:
        """The venue's ``VenueParts``: the object its finisher receives, in every phase."""
        self._connected(venue)
        return self._parts[venue]

    def books(self, venue: VenueId) -> tuple[RiskBook, ...]:
        """The venue's books in ``RiskBook`` order: declared at stage (``bundle.books`` of a
        registry built from bundles)."""
        self._connected(venue)
        declared = self._books[venue]
        return tuple(book for book in RiskBook if book in declared)

    def build_state(self, venue: VenueId) -> VenueBuildState:
        self._connected(venue)
        if self._phase is not RegistryPhase.FINALIZED:
            return VenueBuildState.STAGED
        return VenueBuildState.FAILED if venue in self._failed else VenueBuildState.READY

    def account_port(self, venue: VenueId) -> VenueAccountPort:
        port = self._ports.get(venue)
        if port is None:
            raise ValueError("VENUE_NOT_CONNECTED")
        return port

    def mark_unknown(self, venue: VenueId) -> None:
        self._connected(venue)
        self._unknown.add(venue)

    def clear_unknown(self, venue: VenueId) -> None:
        """A FAILED venue stays UNKNOWN for the process lifetime (it has no reconciliation)."""
        self._connected(venue)
        if venue in self._failed:
            raise RuntimeError("VENUE_REGISTRY_VENUE_FAILED")
        self._unknown.discard(venue)

    def is_unknown(self, venue: VenueId) -> bool:
        return venue in self._unknown

    def wall_step(self) -> None:
        """K3: a wall-clock step invalidates every venue's samples (each starts a new round).
        The service hands this to ``BootClockGate(on_step=...)``."""
        for made in self._parts.values():
            made.clock.wall_step()

    def close(self) -> None:
        """Every connected venue's ``VenueIo`` (FAILED and STAGED ones included); idempotent."""
        self._closed = True
        for made in self._parts.values():
            made.io.close()

    # --- the one-time finalize ---------------------------------------------------------------

    def finalize(self, finishers: Mapping[VenueId, VenueFinisher]) -> RegistryFinalization:
        """Install every staged venue's genuine lanes and Guard, ONCE.

        Refused, before any finisher runs and with nothing changed: a closed registry, a second
        finalize (or any registry built from bundles), a reentry, ``finishers`` that is not a
        mapping of ``VenueId`` to callables, or a finisher of a venue this registry did not
        stage. The phase is FINALIZING before the caller's ``finishers`` is first read (reading
        a mapping runs its code), so a finalize from inside that read is a reentry too; a read
        or check of ``finishers`` that is refused or raises restores STAGED. Otherwise each
        venue's finisher is called once, in ``VenueId`` order, with ``self.parts(venue)``; a
        venue whose finisher is missing, raises an ``Exception`` or returns a value refused is
        FAILED (``VenueFailure``) and joins ``unknown`` at the commit; every other venue is
        READY. Nothing but the phase is observable before the commit. A ``BaseException`` that
        is not an ``Exception`` from a finisher propagates and leaves the registry FINALIZING
        for good (closable, never startable); the results of the finishers called before it are
        not reachable through the registry (their owner holds what its finishers built), so
        such an interrupt at boot ends the process."""
        if self._closed:
            raise RuntimeError("VENUE_REGISTRY_CLOSED")
        if self._phase is RegistryPhase.FINALIZED:
            raise RuntimeError("VENUE_REGISTRY_ALREADY_FINALIZED")
        if self._phase is RegistryPhase.FINALIZING:
            raise RuntimeError("VENUE_REGISTRY_FINALIZING")
        self._phase = RegistryPhase.FINALIZING  # before any caller code runs (reentry refused)
        try:
            chosen = self._chosen(finishers)
        except BaseException:
            self._phase = RegistryPhase.STAGED  # refused before any finisher ran: unchanged
            raise
        finished: dict[VenueId, VenueFinished] = {}
        held: dict[VenueId, tuple[object, ...]] = {}
        bundles: dict[VenueId, VenueBundle] = {}
        failed: dict[VenueId, VenueFailure] = {}
        for venue in self._parts:
            result = self._finish(venue, chosen.get(venue))
            if isinstance(result, VenueFailure):
                failed[venue] = result
                continue
            finished[venue] = result
            lanes = self._read_lanes(result)
            held[venue] = (result.guard, *(lanes or {}).values())
            outcome = self._bundle_of(venue, result, lanes)
            if isinstance(outcome, VenueFailure):
                failed[venue] = outcome
            else:
                bundles[venue] = outcome
        self._refuse_shared_parts(held, finished, bundles, failed)
        failed = {
            venue: replace(failed[venue], unseeded=self._unseeded(venue))
            for venue in self._parts
            if venue in failed
        }
        done = RegistryFinalization(
            ready=tuple(venue for venue in self._parts if venue in bundles),
            failed=MappingProxyType(failed),
        )
        self._bundles = {venue: bundles[venue] for venue in done.ready}
        self._failed = failed
        self._unknown.update(failed)
        self._finalization = done
        self._phase = RegistryPhase.FINALIZED
        return done

    def _chosen(self, finishers: object) -> dict[VenueId, VenueFinisher]:
        """The caller's finishers copied once (caller code: read while FINALIZING) and checked:
        a mapping of exactly ``VenueId`` to callables, each venue one this registry staged."""
        chosen = dict(finishers) if isinstance(finishers, Mapping) else None
        if chosen is None or any(
            type(venue) is not VenueId or not callable(job) for venue, job in chosen.items()
        ):
            raise ValueError("VENUE_FINALIZE_REFUSED")
        if any(venue not in self._parts for venue in chosen):
            raise ValueError("VENUE_FINALIZE_VENUE_NOT_STAGED")
        return chosen

    def _unseeded(self, venue: VenueId) -> tuple[RiskBook, ...]:
        """The venue's declared books without a reconciled account (its port answers None)."""
        reader = self._parts[venue].accounts
        declared = self._books[venue]
        return tuple(
            book for book in RiskBook if book in declared and reader.last_reconciled(book) is None
        )

    def _finish(
        self, venue: VenueId, finisher: VenueFinisher | None
    ) -> VenueFinished | VenueFailure:
        """One venue's finisher, called once with this registry's own parts of that venue."""
        if finisher is None:
            return VenueFailure(
                venue=venue,
                fault=FinalizeFault.NO_FINISHER,
                error="VENUE_FINALIZE_NO_FINISHER",
                returned=None,
            )
        try:
            result: object = finisher(self._parts[venue])
        except Exception as error:  # noqa: BLE001 - one venue's finisher fault is its FAILED state only
            return VenueFailure(
                venue=venue,
                fault=FinalizeFault.FINISH_RAISED,
                error=type(error).__name__,
                returned=None,
            )
        if type(result) is not VenueFinished:
            return VenueFailure(
                venue=venue,
                fault=FinalizeFault.FINISH_REFUSED,
                error="VENUE_FINALIZE_FINISH_REFUSED",
                returned=None,
            )
        return result

    @staticmethod
    def _read_lanes(result: VenueFinished) -> dict[RiskBook, StartLane] | None:
        """The finisher's lanes read ONCE into a plain dict; None when they are not a mapping or
        its read raised (``lanes`` is then never opened again)."""
        lanes: object = result.lanes
        try:
            return dict(lanes) if isinstance(lanes, Mapping) else None
        except Exception:  # noqa: BLE001 - a mapping that cannot be read is this venue's refusal
            return None

    def _bundle_of(
        self, venue: VenueId, result: VenueFinished, rows: dict[RiskBook, StartLane] | None
    ) -> VenueBundle | VenueFailure:
        """The genuine bundle of one venue from what its finisher returned (``rows``: its lanes
        as read once), judged by the one ``VenueBundle`` validator; the registry never builds,
        wraps or substitutes a lane or a Guard."""
        if rows is None:
            return VenueFailure(
                venue=venue,
                fault=FinalizeFault.LANES_REFUSED,
                error="VENUE_FINALIZE_LANES_REFUSED",
                returned=result,
            )
        made = self._parts[venue]
        try:
            bundle = VenueBundle(
                venue=venue,
                governor=made.governor,
                clock=made.clock,
                accounts=made.accounts,
                breaker=made.breaker,
                io=made.io,
                lanes=MappingProxyType(rows),
                guard=result.guard,
                stream=self._streams[venue],
            )
        except Exception as error:  # noqa: BLE001 - the bundle's refusal is this venue's FAILED state
            code = str(error) if type(error) is ValueError else ""
            fault = _BUNDLE_FAULTS.get(code)
            return VenueFailure(
                venue=venue,
                fault=FinalizeFault.BUNDLE_REFUSED if fault is None else fault,
                error=type(error).__name__ if fault is None else code,
                returned=result,
            )
        if frozenset(rows) != self._books[venue]:
            return VenueFailure(
                venue=venue,
                fault=FinalizeFault.BOOKS_CHANGED,
                error="VENUE_FINALIZE_BOOKS_CHANGED",
                returned=result,
            )
        return bundle

    @staticmethod
    def _refuse_shared_parts(
        held: Mapping[VenueId, tuple[object, ...]],
        finished: Mapping[VenueId, VenueFinished],
        bundles: dict[VenueId, VenueBundle],
        failed: dict[VenueId, VenueFailure],
    ) -> None:
        """One object returned for two venues, READY or not (``held``: each returned guard and
        every lane of a readable lanes mapping, either role): every venue that would be READY
        holding it fails SHARED_PART (a Guard and a lane are one venue's alone, as
        ``_PER_VENUE_PARTS``), so disposing a refused ``returned`` never disposes a READY
        venue's Guard or lane. A FAILED venue keeps its first fault."""
        holders: dict[int, set[VenueId]] = {}
        for venue, objects in held.items():
            for item in objects:
                holders.setdefault(id(item), set()).add(venue)
        for venues in holders.values():
            if len(venues) == 1:
                continue
            for venue in venues:
                if bundles.pop(venue, None) is not None:
                    failed[venue] = VenueFailure(
                        venue=venue,
                        fault=FinalizeFault.SHARED_PART,
                        error="VENUE_REGISTRY_SHARED_PART",
                        returned=finished[venue],
                    )


def _governors(
    specs: tuple[VenueSpec, ...] | tuple[VenueStageSpec, ...], clock: Clock
) -> dict[VenueId, RateGovernor]:
    """One RateGovernor per venue, bound to that venue ALONE (4.1 "one rate-pool family"; P5
    AMENDMENT 4 E11). Mutation M21-2 shares one across venues."""
    return {
        spec.venue: RateGovernor({spec.venue: spec.rate_policy}, clock, spec.budget_factory)
        for spec in specs
    }


def _clock_policy(spec: VenueSpec | VenueStageSpec) -> ClockOffsetPolicy:
    alarm = (
        DEFAULT_CLOCK_ALARM_MS[spec.venue] if spec.clock_alarm_ms is None else spec.clock_alarm_ms
    )
    if type(alarm) is not int or alarm <= 0:
        raise ValueError("VENUE_CLOCK_ALARM_REFUSED")
    return ClockOffsetPolicy(offset_alarm_ms=alarm)


def _make_parts(
    spec: VenueSpec | VenueStageSpec,
    *,
    governor: RateGovernor,
    clock: Clock,
    account_max_age_ms: int,
    locks: VenueLocks,
) -> VenueParts:
    """One venue's parts, made once (both builders call this at the same position)."""
    staged = spec if isinstance(spec, VenueStageSpec) else None
    owned_gate = None if staged is None else staged.clock_gate
    if owned_gate is None:
        if staged is not None and staged.clock_policy is not None:
            raise ValueError("VENUE_CLOCK_OWNER_REQUIRED")
        venue_clock: VenueClockPort = VenueClockGate(
            venue=spec.venue, clock=clock, source=spec.time_source, policy=_clock_policy(spec)
        )
    else:
        if staged is None:
            raise ValueError("VENUE_CLOCK_OWNER_REQUIRED")
        policy = staged.clock_policy
        expected_alarm = (
            DEFAULT_CLOCK_ALARM_MS[spec.venue]
            if spec.clock_alarm_ms is None
            else spec.clock_alarm_ms
        )
        if (
            not isinstance(owned_gate, VenueClockPort)
            or owned_gate.venue is not spec.venue
            or owned_gate.clock is not clock
            or type(policy) is not ClockOffsetPolicy
            or owned_gate.policy != policy
            or type(expected_alarm) is not int
            or expected_alarm <= 0
            or policy.offset_alarm_ms != expected_alarm
        ):
            raise ValueError("VENUE_CLOCK_OWNER_CHANGED")
        venue_clock = owned_gate
    return VenueParts(
        venue=spec.venue,
        governor=governor,
        clock=venue_clock,
        accounts=RetainedAccountReader(
            venue=spec.venue,
            clock=clock,
            max_age_ms=account_max_age_ms,
            seed=spec.seed,
            persist=spec.persist,
        ),
        breaker=VenueBreaker(
            venue=spec.venue,
            clock=clock,
            trip_count=spec.trip_count,
            window_s=spec.trip_window_s,
        ),
        io=VenueIo(spec.venue),
        locks=locks,
    )


def stage_registry(
    specs: Iterable[VenueStageSpec],
    *,
    clock: Clock,
    account_max_age_ms: int = DEFAULT_MAX_AGE_MS,
) -> VenueRegistry:
    """The STAGED registry of the connected venues (module docstring): every venue's parts,
    seeded ``RetainedAccountReader``, ``VenueAccountPort`` and the ``RegistryAccounts`` made
    once; no lane, no Guard. Every refusal is global (no registry exists, nothing to close: a
    ``VenueIo`` starts no thread until used); a corrupt seed is one of them, as in
    ``build_registry`` (exposure that cannot be counted correctly fails the start closed)."""
    given = tuple(specs)
    if not given or any(type(spec) is not VenueStageSpec for spec in given):
        raise ValueError("VENUE_REGISTRY_SPECS_REFUSED")
    if any(type(spec.venue) is not VenueId for spec in given) or len(
        {spec.venue for spec in given}
    ) != len(given):
        raise ValueError("VENUE_REGISTRY_DUPLICATE_VENUE")
    for spec in given:
        books: object = spec.books
        if (
            type(books) is not frozenset
            or not books
            or any(type(book) is not RiskBook for book in books)
        ):
            raise ValueError("VENUE_STAGE_BOOKS_REFUSED")
        if any(book not in spec.books for book in spec.seed):
            raise ValueError("VENUE_STAGE_SEED_BOOK_REFUSED")
    streams: tuple[object, ...] = tuple(spec.stream for spec in given)
    if not all(isinstance(stream, VenueStream) for stream in streams):
        raise ValueError("VENUE_STAGE_STREAM_REFUSED")
    if len({id(stream) for stream in streams}) != len(streams):
        raise ValueError("VENUE_REGISTRY_SHARED_PART")
    governors = _governors(given, clock)
    locks = VenueLocks()
    parts = {
        spec.venue: _make_parts(
            spec,
            governor=governors[spec.venue],
            clock=clock,
            account_max_age_ms=account_max_age_ms,
            locks=locks,
        )
        for spec in given
    }
    return VenueRegistry._staged(  # noqa: SLF001 - this module's own STAGED constructor
        parts=parts,
        books={spec.venue: spec.books for spec in given},
        streams={spec.venue: spec.stream for spec in given},
        locks=locks,
    )


def build_registry(
    specs: Iterable[VenueSpec],
    *,
    clock: Clock,
    account_max_age_ms: int = DEFAULT_MAX_AGE_MS,
) -> VenueRegistry:
    """The registry of the connected venues: every part made once per venue (MV21)."""
    given = tuple(specs)
    if not given or any(type(spec) is not VenueSpec for spec in given):
        raise ValueError("VENUE_REGISTRY_SPECS_REFUSED")
    if any(type(spec.venue) is not VenueId for spec in given) or len(
        {spec.venue for spec in given}
    ) != len(given):
        raise ValueError("VENUE_REGISTRY_DUPLICATE_VENUE")
    governors = _governors(given, clock)
    locks = VenueLocks()
    bundles: list[VenueBundle] = []
    for spec in given:
        parts = _make_parts(
            spec,
            governor=governors[spec.venue],
            clock=clock,
            account_max_age_ms=account_max_age_ms,
            locks=locks,
        )
        bundles.append(
            VenueBundle(
                venue=spec.venue,
                governor=parts.governor,
                clock=parts.clock,
                accounts=parts.accounts,
                breaker=parts.breaker,
                io=parts.io,
                lanes=MappingProxyType(dict(spec.lanes(parts))),
                guard=spec.guard(parts),
                stream=spec.stream,
            )
        )
    return VenueRegistry(tuple(bundles), locks=locks)


__all__ = (
    "BYBIT_CLOCK_ALARM_MS",
    "DEFAULT_CLOCK_ALARM_MS",
    "KRAKEN_CLOCK_ALARM_MS",
    "OKX_CLOCK_ALARM_MS",
    "UNKNOWN_TRIP_COUNT",
    "UNKNOWN_TRIP_WINDOW_S",
    "FinalizeFault",
    "GuardJobs",
    "LaneRead",
    "RegistryAccounts",
    "RegistryFinalization",
    "RegistryPhase",
    "RetainedAccountReader",
    "StartLane",
    "VenueAccountPort",
    "VenueBreaker",
    "VenueBuildState",
    "VenueBundle",
    "VenueClockGate",
    "VenueFailure",
    "VenueFinished",
    "VenueFinisher",
    "VenueIo",
    "VenueLocks",
    "VenueParts",
    "VenueRegistry",
    "VenueSpec",
    "VenueStageSpec",
    "VenueStream",
    "build_registry",
    "stage_registry",
)
