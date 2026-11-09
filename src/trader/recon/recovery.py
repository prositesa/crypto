"""P5 E13 start recovery sequence S0-S11, the RiskState restore (S9) and the boot clock gate.

Owner documents: .cache/p5-design/PLAN.md 7.6 (M65, adapted to the router), section 6 rules K1
and K3 (the boot clock gate, a wall-clock step), AMENDMENT 3 (a durable LiveAuthorization:
LIVE resumes by itself after this sequence passes) and AMENDMENT 5 for E13 (S0 is the safe-box
state, UNRESTORED per venue), RISK H5-08 / D-24 (the day-start equity rebuilt from income by time
windows when the outage crossed 00:00 UTC on the exchange-corrected clock).

The sequence (each step recorded with its sequence number and monotonic time, never host wall
time, so a clock jump cannot reorder the record):

* S0 supervisor: the boot clock gate (K1: wall time at or after the persisted mark, realtime
  minus monotonic stable for 30 s, a USABLE ClockOffsetEstimator round) and the safe-box state;
* S1 the store (single writer, quick_check, migrations); on failure a HALTED start;
* S2 one estimator round: |offset| + uncertainty above time.offset_alarm_ms is NTC.CLOCK_SKEW
  (entries blocked; reads and protective writes continue);
* S3 the journal scan (CREATED without TX2 becomes NOT_SENT, SENT becomes UNKNOWN, jobs and
  quarantines reloaded, a pending EmergencyJournal file merged);
* S4 the private streams opened and BUFFERING;
* S5/S6 one FULL reconciliation per book and venue (in parallel across venues): every UNKNOWN
  resolved by id, closures in the gap classified, orphans adopted, the durability sentinel (D14)
  and N13;
* S7 PROTECT FIRST: every position's three-way join, then place, verify or emergency-close,
  before any other dispatch (per venue, in parallel across venues);
* S8 ENTRY_GATE_CANCEL of our working entries on the LIVE book, after their fills are protected
  (per venue, in parallel);
* S9 the Phase 4 RiskState of every durable book restored from its chained record and a
  reconciled state read AFTER S7 and S8 (UNRESTORED, RISK.STATE_NOT_RESTORED, until a consistent
  read; S10 and ``retry_restore`` try again on each new read);
* S10 the buffered events released, two stable reads, an outbox notice;
* S11 RUNNING, DEGRADED or HALTED per (book, venue). Nothing here sets live authority:
  ``live_resumes`` only says that a durable LiveAuthorization may resume LIVE (the authority
  module's decision). The safe box holds only the keyed books (AMENDMENT 5): keyless PAPER and
  SIMULATION resume by themselves whatever its state, and an UNRESTORED venue blocks only that
  venue. Entry refusals after S11 follow each (book, venue)'s live Recon and clock state.
"""

import asyncio
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field, replace
from decimal import Decimal
from enum import StrEnum
from typing import Final, Protocol

from trader.recon.recon import PassKind, Recon, ReconPass
from trader.recon.repairs import RepairExecutor, RepairOutcome, working_entries
from trader_domain.clock import NS_PER_MS, Clock, ClockOffsetState, OffsetEstimate
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_state import (
    DAY_NS,
    DayLedger,
    NavLedger,
    RiskState,
    StateStatus,
    StateTransition,
    TripKind,
    establish_restored,
)
from trader_domain.venue_models import VenueIncome
from trader_domain.venues import VenueId

NS_PER_SECOND: Final = 1_000_000_000
CLOCK_STABLE_S: Final = 30
"""K1: realtime minus monotonic must stay still this long before the first signed request."""
WALL_ALLOWANCE_NS: Final = 20 * NS_PER_MS
"""Reading noise tolerated when comparing realtime with monotonic (the estimator's own bound)."""
DEFAULT_OFFSET_ALARM_MS: Final = 500
STABLE_ATTEMPTS: Final = 6
"""S10 asks for the stable reads at most this many times before S11 reports DEGRADED."""


# --- K1: the boot clock gate --------------------------------------------------------------------


class ClockGateState(StrEnum):
    READY = "READY"
    WALL_BEFORE_MARK = "WALL_BEFORE_MARK"
    UNSTABLE = "UNSTABLE"
    NO_USABLE_ROUND = "NO_USABLE_ROUND"


class BootClockGate:
    """K1: no signed request until wall time >= the persisted mark, realtime minus monotonic is
    stable for 30 s and a ClockOffsetEstimator round is USABLE. A wall-clock step restarts the
    30 s and (K3) invalidates the estimator's samples."""

    def __init__(
        self,
        *,
        clock: Clock,
        mark_utc_ns: int | None,
        stable_s: int = CLOCK_STABLE_S,
        on_step: Callable[[], None] | None = None,
    ) -> None:
        if mark_utc_ns is not None and (type(mark_utc_ns) is not int or mark_utc_ns < 0):
            raise ValueError("RECOVERY_CLOCK_MARK_REFUSED")
        if type(stable_s) is not int or stable_s <= 0:
            raise ValueError("RECOVERY_CLOCK_WINDOW_REFUSED")
        self._clock = clock
        self._mark = mark_utc_ns
        self._stable_ns = stable_s * NS_PER_SECOND
        self._on_step = on_step
        self._difference: int | None = None
        self._since: int = 0
        self.steps = 0

    def observe(self) -> None:
        """Read both clocks once; a change of realtime minus monotonic is a wall-clock step."""
        utc = self._clock.now_utc_ns()
        mono = self._clock.monotonic_ns()
        difference = utc - mono
        if self._difference is None:
            self._difference, self._since = difference, mono
            return
        if abs(difference - self._difference) > WALL_ALLOWANCE_NS:
            self._difference, self._since = difference, mono
            self.steps += 1
            if self._on_step is not None:
                self._on_step()

    def state(self, estimate: OffsetEstimate | None) -> ClockGateState:
        self.observe()
        if self._mark is not None and self._clock.now_utc_ns() < self._mark:
            return ClockGateState.WALL_BEFORE_MARK
        if self._clock.monotonic_ns() - self._since < self._stable_ns:
            return ClockGateState.UNSTABLE
        if estimate is None or not estimate.usable_for_signing:
            return ClockGateState.NO_USABLE_ROUND
        return ClockGateState.READY


# --- H5-08: the day-start equity across 00:00 UTC ------------------------------------------------


class IncomeClass(StrEnum):
    """What one income row is to the P4 day ledger (H-FV1: recon classifies the income type)."""

    PNL = "PNL"
    FUNDING = "FUNDING"
    FEE = "FEE"
    FLOW = "FLOW"
    UNKNOWN = "UNKNOWN"


_INCOME: Final[Mapping[str, IncomeClass]] = {
    "REALIZED_PNL": IncomeClass.PNL,
    "INSURANCE_CLEAR": IncomeClass.PNL,
    "DELIVERED_SETTELMENT": IncomeClass.PNL,
    "AUTO_EXCHANGE": IncomeClass.PNL,
    "FUNDING_FEE": IncomeClass.FUNDING,
    "SPECIAL_FUNDING_FEE": IncomeClass.FUNDING,  # H-FV1: TradFi dividend funding is funding
    "COMMISSION": IncomeClass.FEE,
    "COMMISSION_REBATE": IncomeClass.FEE,
    "REFERRAL_KICKBACK": IncomeClass.FEE,
    "API_REBATE": IncomeClass.FEE,
    "FEE_RETURN": IncomeClass.FEE,
    "POSITION_LIMIT_INCREASE_FEE": IncomeClass.FEE,
    "TRANSFER": IncomeClass.FLOW,
    "INTERNAL_TRANSFER": IncomeClass.FLOW,
    "CROSS_COLLATERAL_TRANSFER": IncomeClass.FLOW,
    "STRATEGY_UMFUTURES_TRANSFER": IncomeClass.FLOW,
    "COIN_SWAP_DEPOSIT": IncomeClass.FLOW,
    "COIN_SWAP_WITHDRAW": IncomeClass.FLOW,
}


def classify_income(income_type: str) -> IncomeClass:
    """An income type the plan does not name is UNKNOWN: never guessed into a class."""
    return _INCOME.get(income_type, IncomeClass.UNKNOWN)


@dataclass(frozen=True, slots=True, kw_only=True)
class BookFacts:
    """The reconciled facts of one book at S9, in the book's equity asset.

    ``equity_now`` is marked equity (wallet plus unrealised PnL), ``income`` every income row
    since the saved state's last observation (the windows are cut here), and
    ``unrealized_at_midnight`` the unrealised PnL of the positions held at 00:00 UTC marked at
    00:00 (None when it is not known: then the day start cannot be rebuilt)."""

    corrected_now_ns: int
    reconciled: bool
    equity_asset: str
    equity_now: Decimal
    unrealized_now: Decimal
    unrealized_at_midnight: Decimal | None
    income: tuple[VenueIncome, ...]


def _income_ns(row: VenueIncome) -> int:
    return row.event_time_ms * NS_PER_MS


def day_start_equity(facts: BookFacts) -> Decimal | None:
    """The marked equity at 00:00 UTC (exchange-corrected) rebuilt from income by time window:
    the wallet now minus every income row after 00:00, plus the unrealised PnL at 00:00. None
    when one row cannot be classified or is in another asset, or the 00:00 marks are unknown."""
    midnight = facts.corrected_now_ns - facts.corrected_now_ns % DAY_NS
    after = [row for row in facts.income if _income_ns(row) >= midnight]
    if facts.unrealized_at_midnight is None:
        return None
    if any(
        classify_income(row.income_type) is IncomeClass.UNKNOWN or row.asset != facts.equity_asset
        for row in after
    ):
        return None
    wallet_now = facts.equity_now - facts.unrealized_now
    wallet_midnight = wallet_now - sum((row.amount for row in after), Decimal(0))
    return wallet_midnight + facts.unrealized_at_midnight


def _unrestored(state: RiskState) -> StateTransition:
    return StateTransition(state=state.model_copy(update={"status": StateStatus.UNRESTORED}))


def _flows(ledger: NavLedger, rows: list[VenueIncome]) -> NavLedger:
    for row in sorted(rows, key=lambda r: (r.event_time_ms, r.transaction_id)):
        ledger = ledger.flow(row.amount)
    return ledger


def _marked_then_flows(ledger: NavLedger, equity: Decimal, rows: list[VenueIncome]) -> NavLedger:
    """Mark the equity without the window's flows, then unitise the flows at that NAV: every
    gain or loss of the window counts in full (as if it came before the flows), so a deposit
    never dilutes the day's loss fraction (the conservative pricing of an unknown moment)."""
    flows = sum((row.amount for row in rows), Decimal(0))
    return _flows(ledger.mark(equity - flows), rows)


def restore_book(restored: StateTransition, *, facts: BookFacts) -> StateTransition:  # noqa: PLR0911
    """S9 for one durable book: the risk owner's restore of its chained record (R8's
    restore_state: an unreadable or foreign record engages ENGINE_FAULT; a record of an earlier
    UTC day comes back UNRESTORED), then the reconciled state.

    Recon never reads or rebuilds the record itself (the R8 writer rule, WLW-3): it supplies the
    reconciled ledgers. Without a clean reconciliation the book stays UNRESTORED. A same-day
    restart re-marks the ledger; an outage across 00:00 rebuilds today's day-start NAV from the
    income windows (a loss after 00:00 never vanishes into a new baseline) or stays UNRESTORED
    when that cannot be done exactly."""
    now = facts.corrected_now_ns
    transition = restored
    state = transition.state
    if now < state.last_observed_ns:
        return _unrestored(state)
    if transition.events or any(trip.kind is TripKind.ENGINE_FAULT for trip in state.trips):
        return transition
    if not facts.reconciled:
        return _unrestored(state)
    if any(
        classify_income(row.income_type) is IncomeClass.UNKNOWN or row.asset != facts.equity_asset
        for row in facts.income
        if _income_ns(row) >= state.last_observed_ns
    ):
        return _unrestored(state)
    midnight = now - now % DAY_NS
    since_save = [row for row in facts.income if _income_ns(row) >= state.last_observed_ns]
    flows = [row for row in since_save if classify_income(row.income_type) is IncomeClass.FLOW]
    if state.day.day_key == now // DAY_NS:
        ledger = _marked_then_flows(state.ledger, facts.equity_now, flows)
        return establish_restored(state, ledger=ledger, day=state.day, now_ns=now, reconciled=True)
    start = day_start_equity(facts)
    if start is None or start < 0:
        return _unrestored(state)
    before = [row for row in flows if _income_ns(row) < midnight]
    after = [row for row in flows if _income_ns(row) >= midnight]
    at_midnight = _marked_then_flows(state.ledger, start, before)
    day = DayLedger.start(now_ns=now, nav=at_midnight.nav)
    ledger = _marked_then_flows(at_midnight, facts.equity_now, after)
    return establish_restored(state, ledger=ledger, day=day, now_ns=now, reconciled=True)


class BookRestore(Protocol):
    """S9 for one book: True when its RiskState is RESTORED (the risk side commits it)."""

    async def restore(self, *, reconciled: bool, corrected_now_ns: int) -> StateStatus: ...


class RecordBookRestore:
    """``BookRestore`` of a durable book: ``load`` is the risk owner's restore of its last
    chained record at the corrected time (R8 restore_state), ``facts`` the reconciled facts
    the service supplies (LIVE from the reconciled account; PAPER from its paper ledger)."""

    def __init__(
        self,
        *,
        load: Callable[[int], StateTransition | None],
        facts: Callable[[int], Awaitable[BookFacts | None]],
        commit: Callable[[StateTransition], None],
    ) -> None:
        self._load = load
        self._facts = facts
        self._commit = commit

    async def restore(self, *, reconciled: bool, corrected_now_ns: int) -> StateStatus:
        restored = self._load(corrected_now_ns)
        if restored is None:
            return StateStatus.UNRESTORED  # no chained record: never a guessed baseline
        if not restored.state.durable:
            raise ValueError("RECOVERY_RESTORE_NEEDS_DURABLE_BOOK")
        facts = await self._facts(corrected_now_ns)
        if facts is None:
            return StateStatus.UNRESTORED
        transition = restore_book(restored, facts=replace(facts, reconciled=reconciled))
        self._commit(transition)
        return transition.state.status


# --- the sequence ---------------------------------------------------------------------------------


class StartStep(StrEnum):
    S0 = "S0"
    S1 = "S1"
    S2 = "S2"
    S3 = "S3"
    S4 = "S4"
    S5 = "S5"
    S6 = "S6"
    S7 = "S7"
    S8 = "S8"
    S9 = "S9"
    S10 = "S10"
    S11 = "S11"


class StartState(StrEnum):
    WAITING = "WAITING"
    RUNNING = "RUNNING"
    DEGRADED = "DEGRADED"
    HALTED = "HALTED"


class SafeBoxState(StrEnum):
    """AMENDMENT 5 for E13: S0 "vault state" becomes the safe-box state."""

    READY = "READY"
    KEY_MISSING = "KEY_MISSING"
    HALT = "HALT"
    LIVE_OFF = "LIVE_OFF"


@dataclass(frozen=True, slots=True)
class SafeBoxStatus:
    state: SafeBoxState
    unrestored: frozenset[VenueId] = frozenset()


@dataclass(frozen=True, slots=True)
class StepRecord:
    step: StartStep
    sequence: int
    mono_ns: int
    outcome: str


@dataclass(frozen=True, slots=True)
class JournalScan:
    """S3: what the journal scan settled (engine resume, system resume, EJ replay)."""

    not_sent: int
    unknown: int
    ej_replayed: int = 0


@dataclass(frozen=True, slots=True, kw_only=True)
class RecoveryPorts:
    """Every capability of the sequence, injected by the service (no construction here)."""

    clock: Clock
    clock_gate: BootClockGate
    estimator_round: Callable[[], Awaitable[OffsetEstimate]]
    safebox: Callable[[], SafeBoxStatus]
    store_check: Callable[[], bool]
    journal_scan: Callable[[], Awaitable[JournalScan]]
    open_streams: Callable[[], Awaitable[bool]]
    recons: tuple[Recon, ...]
    executors: Mapping[tuple[RiskBook, VenueId], RepairExecutor]
    restores: Mapping[RiskBook, BookRestore]
    durable_books: frozenset[RiskBook]
    corrected_utc_ns: Callable[[], int | None]
    live_authorization_valid: Callable[[], bool]
    notify: Callable[[str], None]
    pause: Callable[[], Awaitable[None]]
    offset_alarm_ms: int = DEFAULT_OFFSET_ALARM_MS
    entry_gate_books: frozenset[RiskBook] = frozenset({RiskBook.LIVE})
    """S8 cancels our working entries on these books (the LIVE book, RC-09, BK-07); PAPER and
    SIMULATION resume by themselves."""
    keyed_books: frozenset[RiskBook] = frozenset({RiskBook.LIVE})
    """The books that sign with a key held by the safe box (AMENDMENT 5): only they wait for its
    READY state or are held by an UNRESTORED venue; keyless books never are."""
    clock_skew_now: Callable[[], bool] | None = None
    """The live clock state (NTC.CLOCK_SKEW now; it clears itself). None: the S2 round's."""


@dataclass(slots=True)
class RecoveryReport:
    state: StartState = StartState.WAITING
    steps: list[StepRecord] = field(default_factory=list)
    clock_skew: bool = False
    passes: dict[tuple[RiskBook, VenueId], ReconPass] = field(default_factory=dict)
    protected: list[RepairOutcome] = field(default_factory=list)
    cancelled: list[RepairOutcome] = field(default_factory=list)
    restored: dict[RiskBook, StateStatus] = field(default_factory=dict)
    states: dict[tuple[RiskBook, VenueId], StartState] = field(default_factory=dict)
    """S11 per (book, venue); ``state`` is the worst of them (HALTED, DEGRADED, RUNNING)."""
    live_resumes: bool = False
    reasons: list[str] = field(default_factory=list)


class RecoverySequence:
    """S0-S11 of PLAN 7.6 over the injected ports; one run per process start. Its outcome is
    kept per (book, venue): one venue that is not ready never holds another one."""

    def __init__(self, ports: RecoveryPorts) -> None:
        if type(ports) is not RecoveryPorts or not ports.recons:
            raise ValueError("RECOVERY_PORTS_REFUSED")
        self._ports = ports
        self._sequence = 0
        self._done: set[StartStep] = set()
        self._unrestored: frozenset[VenueId] = frozenset()
        self._box = SafeBoxState.READY
        self._active: tuple[Recon, ...] = ()
        self.report = RecoveryReport()

    def _record(self, step: StartStep, outcome: str) -> None:
        self._sequence += 1
        self.report.steps.append(
            StepRecord(step, self._sequence, self._ports.clock.monotonic_ns(), outcome)
        )
        self._done.add(step)

    def done(self, step: StartStep) -> bool:
        return step in self._done

    def _skew(self) -> bool:
        live = self._ports.clock_skew_now
        return self.report.clock_skew if live is None else live()

    def entry_refusal(self, book: RiskBook, venue: VenueId) -> RiskCode | None:
        """Why a risk-increasing intent of ``book`` on ``venue`` is refused now (None: recovery
        does not refuse it). Reductions, cancels and protection never ask this. After S11 the
        answer is that (book, venue)'s own live state (its Recon and the clock now), never the
        start's overall state."""
        if book in self._ports.durable_books and (
            StartStep.S9 not in self._done
            or self.report.restored.get(book) is not StateStatus.RESTORED
        ):
            return RiskCode.STATE_NOT_RESTORED
        if book in self._ports.keyed_books and (
            self._box is not SafeBoxState.READY or venue in self._unrestored
        ):
            # AMENDMENT 5 for E13: an UNRESTORED venue in the safe box blocks only that venue's
            # risk-increasing requests of the keyed books; reads and reductions never wait.
            return RiskCode.GUARD_BLOCKED
        if self._skew():
            return RiskCode.CLOCK_SKEW
        if StartStep.S11 not in self._done:
            return RiskCode.RECONCILIATION_PENDING
        recon = next((r for r in self._active if (r.book, r.venue_id) == (book, venue)), None)
        if recon is None:
            return RiskCode.RECONCILIATION_PENDING
        return recon.entry_code()

    async def retry_restore(self) -> dict[RiskBook, StateStatus]:
        """S9 again for every durable book not yet RESTORED, on each of its venues' latest
        FULL read (the service calls it after a FULL run; S10 calls it between its reads)."""
        now = self._ports.corrected_utc_ns()
        for book, restore in self._ports.restores.items():
            if self.report.restored.get(book) is StateStatus.RESTORED:
                continue
            reconciled = self._reconciled(book)
            self.report.restored[book] = (
                StateStatus.UNRESTORED
                if now is None
                else await restore.restore(reconciled=reconciled, corrected_now_ns=now)
            )
        return dict(self.report.restored)

    def _reconciled(self, book: RiskBook) -> bool:
        """A book is reconciled when every venue it runs on has a latest FULL read that is
        consistent and not halted (``ReconPass.consistent``: no hold, nothing blocked, every
        verdict MATCH), taken after S7 protected and S8 cancelled."""
        recons = [r for r in self._active if r.book is book]
        return bool(recons) and all(
            r.last is not None
            and r.last.kind is PassKind.FULL
            and r.last.consistent
            and not r.halted
            for r in recons
        )

    def _venue_state(self, recon: Recon, *, opened: bool, unread: bool) -> StartState:
        book = recon.book
        if recon.halted:
            return StartState.HALTED
        if (
            not recon.stable()
            or unread
            or not opened
            or self.report.clock_skew
            or (
                book in self._ports.durable_books
                and self.report.restored.get(book) is not StateStatus.RESTORED
            )
            or (
                book in self._ports.keyed_books
                and (self._box is not SafeBoxState.READY or recon.venue_id in self._unrestored)
            )
        ):
            return StartState.DEGRADED
        return StartState.RUNNING

    async def run(self) -> RecoveryReport:  # noqa: C901, PLR0912, PLR0915 - S0..S11 in order
        ports = self._ports
        report = self.report
        # S0: the boot clock gate (K1) and the safe-box state.
        estimate = await ports.estimator_round()
        gate = ports.clock_gate.state(estimate)
        box = ports.safebox()
        self._unrestored = box.unrestored
        self._box = box.state
        if gate is not ClockGateState.READY:
            self._record(StartStep.S0, f"CLOCK_{gate.value}")
            report.reasons.append(f"S0:{gate.value}")
            return report
        # The safe box holds the keyed books only: keyless PAPER and SIMULATION resume by
        # themselves whatever its state (7.6 S11).
        keyless_only = box.state is not SafeBoxState.READY
        self._active = tuple(
            r for r in ports.recons if not keyless_only or r.book not in ports.keyed_books
        )
        if keyless_only:
            report.reasons.append(f"S0:SAFEBOX_{box.state.value}")
            if not self._active:
                self._record(StartStep.S0, f"SAFEBOX_{box.state.value}")
                if box.state is SafeBoxState.HALT:
                    report.state = StartState.HALTED
                return report
        self._record(StartStep.S0, "READY" if not keyless_only else f"KEYLESS_{box.state.value}")
        # S1: the store; on failure a HALTED start (emergency configuration, listing only).
        if not ports.store_check():
            self._record(StartStep.S1, "STORE_FAILED")
            report.state = StartState.HALTED
            report.reasons.append("S1:STORE_FAILED")
            return report
        self._record(StartStep.S1, "OK")
        # S2: one ClockOffsetEstimator round (8 probes).
        estimate = await ports.estimator_round()
        worst = estimate.max_abs_offset_ns
        report.clock_skew = (
            estimate.state is ClockOffsetState.NO_TRADE
            or worst is None
            or worst > ports.offset_alarm_ms * NS_PER_MS
        )
        self._record(StartStep.S2, "CLOCK_SKEW" if report.clock_skew else "OK")
        # S3: the journal scan.
        scan = await ports.journal_scan()
        self._record(StartStep.S3, f"NOT_SENT={scan.not_sent};UNKNOWN={scan.unknown}")
        # S4: both private streams opened and BUFFERING before any REST read.
        opened = await ports.open_streams()
        self._record(StartStep.S4, "BUFFERING" if opened else "STREAMS_DOWN")
        if not opened:
            report.reasons.append("S4:STREAMS_DOWN")
        # S5/S6: FULL per book and venue, in parallel across venues; nothing dispatched yet.
        active = self._active
        runs = await asyncio.gather(
            *(recon.full("S5_BOOT", boot=True, execute=False) for recon in active)
        )
        for recon, result in zip(active, runs, strict=True):
            if result is not None:
                report.passes[(recon.book, recon.venue_id)] = result
        unread = {
            (r.book, r.venue_id) for r, result in zip(active, runs, strict=True) if result is None
        }
        self._record(StartStep.S5, "READ" if not unread else f"UNREAD={len(unread)}")
        sentinel = sum(1 for result in runs if result is not None and result.durability_violation)
        self._record(StartStep.S6, f"DURABILITY_VIOLATIONS={sentinel}")
        # S7: PROTECT FIRST, before any other dispatch (checked on the request log); every
        # venue in parallel.
        boot_passes = list(report.passes.items())

        async def protect(book: RiskBook, venue: VenueId, result: ReconPass) -> list[RepairOutcome]:
            executor = ports.executors.get((book, venue))
            if executor is None:
                return []
            return list(await executor.protect_first(result.verdicts, result.read))

        for outcomes in await asyncio.gather(
            *(protect(book, venue, result) for (book, venue), result in boot_passes)
        ):
            report.protected.extend(outcomes)
        self._record(StartStep.S7, f"PROTECTIVE={len(report.protected)}")

        # S8: ENTRY_GATE_CANCEL of our working entries on the LIVE book, then the other
        # repairs; every venue in parallel.
        async def cancel(book: RiskBook, venue: VenueId, result: ReconPass) -> list[RepairOutcome]:
            executor = ports.executors.get((book, venue))
            if executor is None:
                return []
            outcomes: list[RepairOutcome] = []
            if book in ports.entry_gate_books:
                outcomes.extend(await executor.cancel_entries(working_entries(result.read)))
            outcomes.extend(
                await executor.others(result.verdicts, result.read, trigger=result.report_id)
            )
            return outcomes

        for outcomes in await asyncio.gather(
            *(cancel(book, venue, result) for (book, venue), result in boot_passes)
        ):
            report.cancelled.extend(outcomes)
        self._record(StartStep.S8, f"REPAIRS={len(report.cancelled)}")
        # S9: the RiskState of every durable book, from its record and a reconciled state read
        # AFTER S7 protected and S8 cancelled (a FULL read of every venue; no dispatch).
        await asyncio.gather(
            *(
                recon.full("S9_RECONCILE", execute=False)
                for recon in active
                if (recon.book, recon.venue_id) not in unread
            )
        )
        await self.retry_restore()
        self._record(
            StartStep.S9,
            ";".join(f"{book.value}={status.value}" for book, status in report.restored.items())
            or "NONE",
        )
        # S10: release the buffered events, two stable reads, an outbox notice; a book still
        # UNRESTORED is restored again on each new reconciled read.
        for recon in active:
            recon.release_streams()
        for _ in range(STABLE_ATTEMPTS):
            if all(recon.stable() or recon.halted for recon in active) and all(
                status is StateStatus.RESTORED for status in report.restored.values()
            ):
                break
            await ports.pause()
            for recon in active:
                if not recon.stable() and not recon.halted:
                    await recon.full("S10_STABLE")
            await self.retry_restore()
        stable = all(recon.stable() for recon in active)
        self._record(StartStep.S10, "STABLE" if stable else "NOT_STABLE")
        # S11: RUNNING, DEGRADED or HALTED per (book, venue); the start's state is the worst.
        for recon in active:
            key = (recon.book, recon.venue_id)
            report.states[key] = self._venue_state(recon, opened=opened, unread=key in unread)
        states = set(report.states.values())
        held_back = len(active) < len(ports.recons)
        report.state = (
            StartState.HALTED
            if StartState.HALTED in states
            else StartState.DEGRADED
            if StartState.DEGRADED in states or held_back
            else StartState.RUNNING
        )
        keyed = [state for (book, _), state in report.states.items() if book in ports.keyed_books]
        report.live_resumes = (
            bool(keyed)
            and all(state is StartState.RUNNING for state in keyed)
            and ports.live_authorization_valid()
        )
        self._record(StartStep.S11, report.state.value)
        ports.notify(f"RECOVERY_{report.state.value}")
        return report


__all__ = (
    "BookFacts",
    "BookRestore",
    "BootClockGate",
    "ClockGateState",
    "IncomeClass",
    "JournalScan",
    "RecordBookRestore",
    "RecoveryPorts",
    "RecoveryReport",
    "RecoverySequence",
    "SafeBoxState",
    "SafeBoxStatus",
    "StartState",
    "StartStep",
    "StepRecord",
    "classify_income",
    "day_start_equity",
    "restore_book",
)


# Defining-module originals for the concrete native PAPER S9 composition. This
# is calculation DATA, never a reconciliation or publication capability.
_NATIVE_PAPER_RESTORE_ORIGINALS = (
    BookFacts,
    restore_book,
    tuple(vars(BookFacts).items()),
    restore_book.__code__,
    tuple((name, globals()[name]) for name in restore_book.__code__.co_names if name in globals()),
)


# This finite defining completion supplies original S9 mathematics only.  It is
# not a reconciliation result, Source read witness or STATE publication grant.
from collections.abc import Callable as _RecoveryCallable  # noqa: E402
from types import FunctionType as _RecoveryFunctionType  # noqa: E402
from typing import cast as _recovery_cast  # noqa: E402


class _PaperRecoveryMathOriginals:
    __slots__ = ()
    check: object

    def __init__(self) -> None:
        raise ValueError("PAPER_RECOVERY_MATH_CLOSED_COMPLETION_REQUIRED")


type _RecoveryMathDefinition = tuple[type[BookFacts], _RecoveryCallable[..., StateTransition]]
type _RecoveryMathCheckRole = tuple[object, object, object, object, tuple[object, ...]]


def _complete_native_paper_recovery_math() -> tuple[
    _PaperRecoveryMathOriginals,
    object,
    type[_PaperRecoveryMathOriginals],
    object,
    _RecoveryMathCheckRole,
]:
    namespace = globals()
    kind = _PaperRecoveryMathOriginals
    holder = object.__new__(kind)
    facts_kind, restore = BookFacts, restore_book
    facts_mro, facts_layout = facts_kind.__mro__, tuple(vars(facts_kind).items())
    functions = tuple(
        _recovery_cast("_RecoveryFunctionType", function)
        for function in (
            restore,
            day_start_equity,
            classify_income,
            _income_ns,
            _unrestored,
            _flows,
            _marked_then_flows,
            establish_restored,
            *(
                function
                for math_kind in (facts_kind, NavLedger, DayLedger)
                for value in vars(math_kind).values()
                if type(value) in (_RecoveryFunctionType, classmethod, staticmethod, property)
                for function in (
                    value.fget
                    if type(value) is property
                    else value.__func__
                    if type(value) in (classmethod, staticmethod)
                    else value,
                )
                if type(function) is _RecoveryFunctionType
            ),
        )
    )
    operations = tuple(
        (
            function,
            function.__code__,
            function.__globals__,
            function.__closure__,
            tuple(cell.cell_contents for cell in function.__closure__ or ()),
            function.__defaults__,
            function.__kwdefaults__,
        )
        for function in functions
    )
    named_globals = tuple(
        (
            owner,
            name,
            owner[name],
            owner[name].__code__ if type(owner[name]) is _RecoveryFunctionType else None,
        )
        for function, _code, owner, *_rest in operations
        for name in function.__code__.co_names
        if name in owner
    )
    income_mapping, income_items = _INCOME, tuple(_INCOME.items())
    type_attribute = type.__getattribute__
    related_classes = tuple(
        (
            related,
            type_attribute(related, "__mro__"),
            tuple(type_attribute(related, "__dict__").items()),
        )
        for related in (IncomeClass, TripKind, StateStatus, NavLedger, DayLedger)
    )
    meta_slots = tuple(
        (base, name, type_attribute(base, "__dict__").get(name))
        for related, _mro, _layout in related_classes
        for base in type_attribute(type(related), "__mro__")
        for name in ("__getattribute__", "__getattr__")
    )
    meta_operations = tuple(
        (value, value.__code__, value.__globals__)
        for _base, _name, value in meta_slots
        if type(value) is _RecoveryFunctionType
    )
    definition: _RecoveryMathDefinition = facts_kind, restore

    def check(candidate: object) -> _RecoveryMathDefinition:
        if candidate is not holder or type(candidate) is not kind:
            raise ValueError("PAPER_RECOVERY_MATH_UNISSUED_COMPLETION")
        if (
            namespace.get("_NATIVE_PAPER_RECOVERY_MATH_COMPLETION") is not holder
            or namespace.get("_PAPER_RECOVERY_MATH_KIND") is not kind
            or namespace.get("_PAPER_RECOVERY_MATH_CHECK") is not check
            or kind.__mro__ != kind_mro
            or tuple(vars(kind)) != tuple(name for name, _value in kind_layout)
            or any(vars(kind).get(name) is not value for name, value in kind_layout)
            or namespace.get("BookFacts") is not facts_kind
            or namespace.get("restore_book") is not restore
            or facts_kind.__mro__ != facts_mro
            or tuple(vars(facts_kind)) != tuple(name for name, _value in facts_layout)
            or any(vars(facts_kind).get(name) is not value for name, value in facts_layout)
            or namespace.get("_INCOME") is not income_mapping
            or len(income_mapping) != len(income_items)
            or any(type(name) is not str for name in income_mapping)
            or any(income_mapping.get(name) is not value for name, value in income_items)
            or any(
                type_attribute(base, "__dict__").get(name) is not value
                for base, name, value in meta_slots
            )
            or any(
                function.__code__ is not code or function.__globals__ is not owner
                for function, code, owner in meta_operations
            )
            or any(
                type_attribute(related, "__mro__") != related_mro
                or tuple(type_attribute(related, "__dict__"))
                != tuple(name for name, _value in related_layout)
                or any(
                    type_attribute(related, "__dict__").get(name) is not value
                    for name, value in related_layout
                )
                for related, related_mro, related_layout in related_classes
            )
            or any(
                function.__code__ is not code
                or function.__globals__ is not owner
                or function.__closure__ is not closure
                or function.__defaults__ is not defaults
                or function.__kwdefaults__ is not keywords
                or any(
                    cell.cell_contents is not value
                    for cell, value in zip(closure or (), contents, strict=True)
                )
                for function, code, owner, closure, contents, defaults, keywords in operations
            )
            or any(
                owner.get(name) is not value
                or (
                    code is not None
                    and _recovery_cast("_RecoveryFunctionType", value).__code__ is not code
                )
                for owner, name, value, code in named_globals
            )
        ):
            raise ValueError("PAPER_RECOVERY_MATH_DEFINING_ORIGINALS_CHANGED")
        return definition

    kind.check = staticmethod(check)
    kind_mro, kind_layout = kind.__mro__, tuple(vars(kind).items())
    role: _RecoveryMathCheckRole = (
        check,
        check.__code__,
        check.__globals__,
        check.__closure__,
        tuple(cell.cell_contents for cell in check.__closure__ or ()),
    )
    return holder, check, kind, vars(kind)["check"], role


(
    _NATIVE_PAPER_RECOVERY_MATH_COMPLETION,
    _PAPER_RECOVERY_MATH_CHECK,
    _PAPER_RECOVERY_MATH_KIND,
    _PAPER_RECOVERY_MATH_CHECK_SLOT,
    _PAPER_RECOVERY_MATH_CHECK_ROLE,
) = _complete_native_paper_recovery_math()
del _complete_native_paper_recovery_math
