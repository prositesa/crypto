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
"""

import asyncio
from collections import deque
from collections.abc import Callable, Iterable, Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Final, Protocol, runtime_checkable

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
        self._source = source
        self._estimator = ClockOffsetEstimator(clock, policy)

    @property
    def venue(self) -> VenueId:
        return self._venue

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
    clock: VenueClockGate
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
    clock: VenueClockGate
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


class VenueRegistry:
    """Every CONNECTED venue's bundle (MV21), in ``VenueId`` order: the one place engines get
    their per-venue ports from. ``mark_unknown`` and ``clear_unknown`` hold the verdict that a
    venue's reads are failing (the start sequence's; later the VenueSupervisor's, MV22): the
    venue's account port then serves its last reconciled account (MV-0)."""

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
        order = tuple(VenueId)
        self._bundles = {
            bundle.venue: bundle
            for bundle in sorted(bundles, key=lambda item: order.index(item.venue))
        }
        self._locks = locks
        self._unknown: set[VenueId] = set()
        self._ports = {
            venue: VenueAccountPort(bundle.accounts, self.is_unknown)
            for venue, bundle in self._bundles.items()
        }
        self._accounts = RegistryAccounts(self._ports)

    @property
    def venues(self) -> tuple[VenueId, ...]:
        return tuple(self._bundles)

    @property
    def locks(self) -> VenueLocks:
        return self._locks

    @property
    def accounts(self) -> RegistryAccounts:
        return self._accounts

    @property
    def unknown(self) -> frozenset[VenueId]:
        return frozenset(self._unknown)

    def bundles(self) -> tuple[VenueBundle, ...]:
        return tuple(self._bundles.values())

    def is_connected(self, venue: VenueId) -> bool:
        return venue in self._bundles

    def bundle(self, venue: VenueId) -> VenueBundle:
        found = self._bundles.get(venue)
        if found is None:
            raise ValueError("VENUE_NOT_CONNECTED")
        return found

    def account_port(self, venue: VenueId) -> VenueAccountPort:
        port = self._ports.get(venue)
        if port is None:
            raise ValueError("VENUE_NOT_CONNECTED")
        return port

    def mark_unknown(self, venue: VenueId) -> None:
        self.bundle(venue)
        self._unknown.add(venue)

    def clear_unknown(self, venue: VenueId) -> None:
        self.bundle(venue)
        self._unknown.discard(venue)

    def is_unknown(self, venue: VenueId) -> bool:
        return venue in self._unknown

    def wall_step(self) -> None:
        """K3: a wall-clock step invalidates every venue's samples (each starts a new round).
        The service hands this to ``BootClockGate(on_step=...)``."""
        for bundle in self._bundles.values():
            bundle.clock.wall_step()

    def close(self) -> None:
        for bundle in self._bundles.values():
            bundle.io.close()


def _governors(specs: tuple[VenueSpec, ...], clock: Clock) -> dict[VenueId, RateGovernor]:
    """One RateGovernor per venue, bound to that venue ALONE (4.1 "one rate-pool family"; P5
    AMENDMENT 4 E11). Mutation M21-2 shares one across venues."""
    return {
        spec.venue: RateGovernor({spec.venue: spec.rate_policy}, clock, spec.budget_factory)
        for spec in specs
    }


def _clock_policy(spec: VenueSpec) -> ClockOffsetPolicy:
    alarm = (
        DEFAULT_CLOCK_ALARM_MS[spec.venue] if spec.clock_alarm_ms is None else spec.clock_alarm_ms
    )
    if type(alarm) is not int or alarm <= 0:
        raise ValueError("VENUE_CLOCK_ALARM_REFUSED")
    return ClockOffsetPolicy(offset_alarm_ms=alarm)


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
        parts = VenueParts(
            venue=spec.venue,
            governor=governors[spec.venue],
            clock=VenueClockGate(
                venue=spec.venue, clock=clock, source=spec.time_source, policy=_clock_policy(spec)
            ),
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
    "GuardJobs",
    "LaneRead",
    "RegistryAccounts",
    "RetainedAccountReader",
    "StartLane",
    "VenueAccountPort",
    "VenueBreaker",
    "VenueBundle",
    "VenueClockGate",
    "VenueIo",
    "VenueLocks",
    "VenueParts",
    "VenueRegistry",
    "VenueSpec",
    "VenueStream",
    "build_registry",
)
