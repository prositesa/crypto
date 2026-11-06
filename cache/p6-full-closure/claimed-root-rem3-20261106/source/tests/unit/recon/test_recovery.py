"""P5 E13 start recovery S0-S11 over SimExchange and the real ExecEngine system path.

RC-FT31 (a resting entry working when core dies: fills protected first, the remainder cancelled
by id before RUNNING), protect-first on the request log, RISK.STATE_NOT_RESTORED until S9, a
host clock jump of minutes at boot (replaces FT16; RC-FT17 v2), the S1 HALTED start and the
safe-box state at S0. SimExchange serves only virtual books, so the LIVE-book S8 rule is
exercised on the SIMULATION book by naming it in ``entry_gate_books``.
"""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import cast

from tests.unit.recon.e13_support import ReconRig, not_match, own_resting, recon_rig
from trader.execution.system import SystemStatus
from trader.recon.recon import Recon, ReconPass
from trader.recon.recovery import (
    BookFacts,
    BookRestore,
    BootClockGate,
    ClockGateState,
    JournalScan,
    RecordBookRestore,
    RecoveryPorts,
    RecoverySequence,
    SafeBoxState,
    SafeBoxStatus,
    StartState,
    StartStep,
)
from trader_domain.clock import (
    NS_PER_MS,
    ClockOffsetEstimator,
    FakeTimeSource,
    ManualClock,
    OffsetEstimate,
    utc_datetime_from_ns,
)
from trader_domain.risk_book import RiskScope
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_state import (
    RiskState,
    StateStatus,
    StateTransition,
    establish_restored,
    restore_state,
    to_record,
)
from trader_domain.venues import VenueId

NS = 1_000_000_000


@dataclass
class Restore:
    """S9 of the SIMULATION book: records what an entry would have been told at that moment."""

    sequence: RecoverySequence | None = None
    seen: list[RiskCode | None] = field(default_factory=list)
    reconciled: list[bool] = field(default_factory=list)

    async def restore(self, *, reconciled: bool, corrected_now_ns: int) -> StateStatus:
        """RESTORED only on a reconciled state, like the real ``RecordBookRestore``."""
        assert self.sequence is not None
        assert corrected_now_ns > 0
        self.seen.append(self.sequence.entry_refusal(RiskBook.SIMULATION, VenueId.BINANCE))
        self.reconciled.append(reconciled)
        return StateStatus.RESTORED if reconciled else StateStatus.UNRESTORED


@dataclass
class Boot:
    rig: ReconRig
    estimator: ClockOffsetEstimator
    source: FakeTimeSource
    gate: BootClockGate
    restore: Restore
    notices: list[str]
    store_ok: bool = True
    box: SafeBoxStatus = field(default_factory=lambda: SafeBoxStatus(SafeBoxState.READY))
    keyed: frozenset[RiskBook] = frozenset({RiskBook.SIMULATION})
    """The SIMULATION book stands in for the keyed LIVE book (module docstring)."""
    restores: dict[RiskBook, BookRestore] | None = None
    others: tuple[Recon, ...] = ()
    skew_now: Callable[[], bool] | None = None

    def ports(self) -> RecoveryPorts:
        rig = self.rig

        async def estimator_round() -> OffsetEstimate:
            self.estimator.measure_round(self.source)
            return self.estimator.estimate()

        async def journal_scan() -> JournalScan:
            reports = await rig.rig.engine.resume_system()
            return JournalScan(
                not_sent=sum(1 for r in reports if r.status is SystemStatus.NOT_SENT),
                unknown=sum(1 for r in reports if r.status is SystemStatus.UNKNOWN_OUTCOME),
            )

        async def open_streams() -> bool:
            return True

        async def pause() -> None:
            rig.advance_s(1)

        return RecoveryPorts(
            clock=rig.clock,
            clock_gate=self.gate,
            estimator_round=estimator_round,
            safebox=lambda: self.box,
            store_check=lambda: self.store_ok,
            journal_scan=journal_scan,
            open_streams=open_streams,
            recons=(rig.recon, *self.others),
            executors={(RiskBook.SIMULATION, VenueId.BINANCE): rig.executor},
            restores=self.restores or {RiskBook.SIMULATION: self.restore},
            durable_books=frozenset({RiskBook.SIMULATION}),
            corrected_utc_ns=rig.corrected.corrected_utc_ns,
            live_authorization_valid=lambda: True,
            notify=self.notices.append,
            pause=pause,
            entry_gate_books=frozenset({RiskBook.SIMULATION}),
            keyed_books=self.keyed,
            clock_skew_now=self.skew_now,
        )

    def sequence(self) -> RecoverySequence:
        sequence = RecoverySequence(self.ports())
        self.restore.sequence = sequence
        return sequence


class HostClock:
    """The router host's clock: the virtual clock plus a wall-clock error (a jump moves only
    the host's wall time; the exchange's time and every monotonic reading are unchanged)."""

    def __init__(self, base: ManualClock) -> None:
        self.base = base
        self.wall_error_ns = 0

    def now_utc_ns(self) -> int:
        return self.base.now_utc_ns() + self.wall_error_ns

    def now_utc(self) -> datetime:
        return utc_datetime_from_ns(self.now_utc_ns())

    def monotonic_ns(self) -> int:
        return self.base.monotonic_ns()


def boot(
    rig: ReconRig,
    *,
    offset_ms: int = 0,
    mark_utc_ns: int | None = None,
    settle: bool = True,
    host: HostClock | None = None,
) -> Boot:
    clock = host if host is not None else rig.clock
    estimator = ClockOffsetEstimator(clock)
    source = FakeTimeSource(rig.clock, true_offset_ns=offset_ms * NS_PER_MS)
    gate = BootClockGate(clock=clock, mark_utc_ns=mark_utc_ns, on_step=estimator.invalidate)
    gate.observe()
    if settle:
        rig.advance_s(31)  # K1: realtime minus monotonic stable for 30 s
    return Boot(rig, estimator, source, gate, Restore(), [])


def test_rc_ft31_fills_are_protected_first_and_the_resting_entry_cancelled_before_running() -> None:
    """RC-FT31 e1-e5 and protect-first on the request log: the fill made while core was down
    is protected (S7) before any other write; the resting entry is cancelled by its own id
    (S8) before RUNNING; no new entry is sent; the durable LiveAuthorization resumes."""
    rig = recon_rig(protect=False, restart=True)
    resting = own_resting(rig)
    started = boot(rig)
    sequence = started.sequence()
    entries_before = [op for op, _ in rig.writes()].count("submit_order")
    report = asyncio.run(sequence.run())
    assert report.state is StartState.RUNNING, (report.reasons, not_match(rig.recon.last))
    assert report.live_resumes
    writes = rig.writes()
    ops = [op for op, _ in writes]
    assert ops.count("submit_order") == entries_before  # no new entry before RUNNING
    stop_at = ops.index("submit_algo")
    cancel_at = writes.index(("cancel_order", resting))
    assert stop_at < cancel_at
    assert [step.step for step in report.steps] == list(StartStep)
    assert [step.sequence for step in report.steps] == list(range(1, 13))
    monos = [step.mono_ns for step in report.steps]
    assert monos == sorted(monos)
    rows = asyncio.run(rig.venue.working_orders(None, deadline_ns=rig.clock.monotonic_ns() + NS))
    assert rows.snapshot is not None
    assert not any(r.client_id == resting for r in rows.snapshot)
    # S9 decides on a read taken after S7 protected and S8 cancelled, and is tried again
    # until the book is RESTORED; every entry before that is STATE_NOT_RESTORED.
    assert set(started.restore.seen) == {RiskCode.STATE_NOT_RESTORED}
    assert started.restore.reconciled[-1] is True
    assert report.restored == {RiskBook.SIMULATION: StateStatus.RESTORED}
    assert sequence.entry_refusal(RiskBook.SIMULATION, VenueId.BINANCE) is None
    assert started.notices == ["RECOVERY_RUNNING"]


def test_risk_state_not_restored_until_s9() -> None:
    """A durable book answers RISK.STATE_NOT_RESTORED at every step before S9."""
    rig = recon_rig(restart=True)
    started = boot(rig)
    sequence = started.sequence()
    assert sequence.entry_refusal(RiskBook.SIMULATION, VenueId.BINANCE) is (
        RiskCode.STATE_NOT_RESTORED
    )
    report = asyncio.run(sequence.run())
    assert report.state is StartState.RUNNING, (report.reasons, not_match(rig.recon.last))
    assert set(started.restore.seen) == {RiskCode.STATE_NOT_RESTORED}
    assert started.restore.reconciled[-1] is True
    assert report.restored == {RiskBook.SIMULATION: StateStatus.RESTORED}
    assert sequence.done(StartStep.S9)


def test_s1_store_failure_is_a_halted_start_with_no_read_and_no_write() -> None:
    rig = recon_rig(restart=True)
    started = boot(rig)
    started.store_ok = False
    writes = rig.writes()
    report = asyncio.run(started.sequence().run())
    assert report.state is StartState.HALTED
    assert [s.step for s in report.steps] == [StartStep.S0, StartStep.S1]
    assert rig.reads() == 0
    assert rig.writes() == writes


def test_s0_waits_for_the_safe_box_and_halts_on_its_halt() -> None:
    rig = recon_rig(restart=True)
    started = boot(rig)
    started.box = SafeBoxStatus(SafeBoxState.KEY_MISSING)
    report = asyncio.run(started.sequence().run())
    assert report.state is StartState.WAITING
    assert rig.reads() == 0
    started.box = SafeBoxStatus(SafeBoxState.HALT)
    assert asyncio.run(started.sequence().run()).state is StartState.HALTED


def test_s2_clock_skew_blocks_entries_while_protection_is_placed() -> None:
    """RC-FT17 e3: |offset| + uncertainty above time.offset_alarm_ms is NTC.CLOCK_SKEW: entries
    blocked; reads and protective writes continue."""
    rig = recon_rig(protect=False, restart=True)
    started = boot(rig, offset_ms=1500)
    sequence = started.sequence()
    report = asyncio.run(sequence.run())
    assert report.clock_skew
    assert report.state is StartState.DEGRADED
    assert "submit_algo" in [op for op, _ in rig.writes()]
    assert not report.live_resumes
    assert sequence.entry_refusal(RiskBook.SIMULATION, VenueId.BINANCE) is RiskCode.CLOCK_SKEW


def test_rc_ft17_v2_a_host_clock_jump_of_minutes_at_boot_holds_signed_requests() -> None:
    """RC-FT17 v2 (replaces FT16): the wall clock jumped back 5 minutes at boot: K1 holds every
    signed request until wall time reaches the persisted mark; the correction is a wall-clock
    step that invalidates the estimator's samples and restarts the 30 s stability window; the
    record is ordered by sequence and monotonic time, never by host wall time."""
    rig = recon_rig(restart=True)
    host = HostClock(rig.clock)
    mark = host.now_utc_ns()  # persisted at shutdown
    host.wall_error_ns = -300 * NS  # the host's wall clock came back 5 minutes behind
    started = boot(rig, mark_utc_ns=mark, host=host)
    waiting = asyncio.run(started.sequence().run())
    assert waiting.state is StartState.WAITING
    assert [s.outcome for s in waiting.steps] == ["CLOCK_WALL_BEFORE_MARK"]
    assert rig.reads() == 0
    host.wall_error_ns = 0  # NTP corrects the host clock: a step
    assert started.gate.state(started.estimator.estimate()) is ClockGateState.UNSTABLE
    assert started.gate.steps == 1
    assert not started.estimator.estimate().usable_for_signing  # samples invalidated (K3)
    rig.advance_s(10)
    assert started.gate.state(started.estimator.estimate()) is ClockGateState.UNSTABLE
    rig.advance_s(21)
    report = asyncio.run(started.sequence().run())
    assert report.state is StartState.RUNNING, (report.reasons, not_match(rig.recon.last))
    monos = [s.mono_ns for s in report.steps]
    assert monos == sorted(monos)
    assert all(not hasattr(s, "utc_ns") for s in report.steps)


def test_a_forward_jump_inside_the_window_restarts_it() -> None:
    rig = recon_rig(restart=True)
    host = HostClock(rig.clock)
    started = boot(rig, settle=False, host=host)
    rig.advance_s(20)
    host.wall_error_ns = 600 * NS
    started.gate.observe()  # the supervisor polls the gate: the step restarts the window
    rig.advance_s(15)
    started.estimator.measure_round(started.source)
    assert started.gate.state(started.estimator.estimate()) is ClockGateState.UNSTABLE
    rig.advance_s(16)
    started.estimator.measure_round(started.source)
    assert started.gate.state(started.estimator.estimate()) is ClockGateState.READY


def test_an_unrestored_venue_in_the_safe_box_blocks_only_its_entries() -> None:
    """AMENDMENT 5 for E13: UNRESTORED per venue blocks that venue's risk-increasing requests
    (NTC.GUARD_BLOCKED); reads and protection still run and the start is DEGRADED."""
    rig = recon_rig(protect=False, restart=True)
    started = boot(rig)
    started.box = SafeBoxStatus(SafeBoxState.READY, frozenset({VenueId.BINANCE}))
    sequence = started.sequence()
    report = asyncio.run(sequence.run())
    assert report.state is StartState.DEGRADED
    assert "submit_algo" in [op for op, _ in rig.writes()]
    assert sequence.entry_refusal(RiskBook.SIMULATION, VenueId.BINANCE) is RiskCode.GUARD_BLOCKED
    assert sequence.entry_refusal(RiskBook.SIMULATION, VenueId.BYBIT) is not RiskCode.GUARD_BLOCKED


class OtherVenue:
    """A second venue of the SIMULATION book for the per-venue rules: it reports the rig's own
    reads as its reads (SimExchange serves Binance only) and is always settled."""

    book = RiskBook.SIMULATION
    venue_id = VenueId.BYBIT
    halted = False

    def __init__(self, source: Recon) -> None:
        self.source = source

    @property
    def last(self) -> ReconPass | None:
        return self.source.last

    async def full(
        self, trigger: str, *, boot: bool = False, execute: bool = True
    ) -> ReconPass | None:
        del trigger, boot, execute
        while self.source.last is None:  # noqa: ASYNC110 - the rig's own S5 read first
            await asyncio.sleep(0)
        return self.source.last

    def stable(self) -> bool:
        return True

    def entry_code(self, key: object = None) -> RiskCode | None:
        del key
        return None

    def release_streams(self) -> tuple[object, ...]:
        return ()


def test_one_unrestored_venue_never_holds_another_venue() -> None:
    """AMENDMENT 5 / si-design: one UNRESTORED venue in the safe box blocks only that venue;
    the other venue of the same book is RUNNING and its entries are not refused at all."""
    rig = recon_rig(protect=False, restart=True)
    started = boot(rig)
    started.box = SafeBoxStatus(SafeBoxState.READY, frozenset({VenueId.BINANCE}))
    started.others = (cast("Recon", OtherVenue(rig.recon)),)
    sequence = started.sequence()
    report = asyncio.run(sequence.run())
    assert report.states[(RiskBook.SIMULATION, VenueId.BINANCE)] is StartState.DEGRADED
    assert report.states[(RiskBook.SIMULATION, VenueId.BYBIT)] is StartState.RUNNING
    assert sequence.entry_refusal(RiskBook.SIMULATION, VenueId.BINANCE) is RiskCode.GUARD_BLOCKED
    assert sequence.entry_refusal(RiskBook.SIMULATION, VenueId.BYBIT) is None


def test_a_brief_clock_skew_at_s2_clears_by_itself() -> None:
    """7.8: CLOCK_SKEW is an auto-clearing gate: once the live clock is usable again the
    refusal follows it, not the S2 snapshot of the boot."""
    rig = recon_rig(restart=True)
    started = boot(rig, offset_ms=1500)
    skewed = [True]
    started.skew_now = lambda: skewed[0]
    sequence = started.sequence()
    report = asyncio.run(sequence.run())
    assert report.clock_skew
    assert sequence.entry_refusal(RiskBook.SIMULATION, VenueId.BINANCE) is RiskCode.CLOCK_SKEW
    skewed[0] = False
    assert sequence.entry_refusal(RiskBook.SIMULATION, VenueId.BINANCE) is None


def test_keyless_books_resume_while_the_safe_box_has_no_key() -> None:
    """7.6 S11: PAPER and SIMULATION resume by themselves; the safe box (KEY_MISSING, LIVE_OFF)
    holds only the keyed books."""
    rig = recon_rig(restart=True)
    started = boot(rig)
    started.keyed = frozenset({RiskBook.LIVE})
    started.box = SafeBoxStatus(SafeBoxState.KEY_MISSING)
    sequence = started.sequence()
    report = asyncio.run(sequence.run())
    assert rig.reads() > 0
    assert report.states[(RiskBook.SIMULATION, VenueId.BINANCE)] is StartState.RUNNING
    assert sequence.entry_refusal(RiskBook.SIMULATION, VenueId.BINANCE) is None
    assert sequence.entry_refusal(RiskBook.LIVE, VenueId.BINANCE) is RiskCode.GUARD_BLOCKED
    assert not report.live_resumes


def test_rc_ft31_the_real_record_restore_restores_the_book_after_protection() -> None:
    """S9 on the real RecordBookRestore (R8 restore_state and restore_book): the S5 read shows
    the fill made while core was down without its stop (D9 RC-P01), S7 protects it, and S9
    decides on a read taken after S7/S8: the book comes back RESTORED, the start RUNNING."""
    rig = recon_rig(protect=False, restart=True)
    own_resting(rig)
    started = boot(rig)
    scope = RiskScope.of_venue(VenueId.BINANCE)
    saved_at = rig.clock.now_utc_ns() - 60 * NS
    begun = RiskState.start(
        book=RiskBook.SIMULATION, scope=scope, equity=Decimal(1000), durable=True, now_ns=saved_at
    )
    saved = establish_restored(
        begun, ledger=begun.ledger, day=begun.day, now_ns=saved_at, reconciled=True
    ).state
    record = to_record(saved, at_utc_ns=saved_at)
    committed: list[StateTransition] = []

    async def facts(at: int) -> BookFacts:
        return BookFacts(
            corrected_now_ns=at,
            reconciled=True,
            equity_asset="USDT",
            equity_now=Decimal(1000),
            unrealized_now=Decimal(0),
            unrealized_at_midnight=None,
            income=(),
        )

    def load(at: int) -> StateTransition:
        fallback = RiskState.start(
            book=RiskBook.SIMULATION, scope=scope, equity=Decimal(1000), durable=True, now_ns=at
        )
        return restore_state(record, fallback=fallback, now_ns=at)

    started.restores = {
        RiskBook.SIMULATION: RecordBookRestore(load=load, facts=facts, commit=committed.append)
    }
    sequence = started.sequence()
    report = asyncio.run(sequence.run())
    boot_read = report.passes[(RiskBook.SIMULATION, VenueId.BINANCE)]
    assert ("D9", "MISMATCH", "RC-P01", "BTCUSDT") in not_match(boot_read)
    assert report.restored == {RiskBook.SIMULATION: StateStatus.RESTORED}, report.steps
    assert committed[-1].state.status is StateStatus.RESTORED
    assert report.state is StartState.RUNNING, (report.reasons, not_match(rig.recon.last))
    assert sequence.entry_refusal(RiskBook.SIMULATION, VenueId.BINANCE) is None


def test_an_unreconciled_book_stays_unrestored_and_refuses_entries() -> None:
    """S9 restores a book only on a consistent read: an unexplained position (D2, frozen) leaves
    it UNRESTORED (RISK.STATE_NOT_RESTORED) however often S9 is tried; nothing guesses it."""
    rig = recon_rig(restart=True)
    rig.local.positions = []  # the journal believes flat; the exchange holds 0.030
    started = boot(rig)
    sequence = started.sequence()
    report = asyncio.run(sequence.run())
    assert started.restore.reconciled
    assert not any(started.restore.reconciled)
    assert report.restored == {RiskBook.SIMULATION: StateStatus.UNRESTORED}
    assert sequence.entry_refusal(RiskBook.SIMULATION, VenueId.BINANCE) is (
        RiskCode.STATE_NOT_RESTORED
    )
