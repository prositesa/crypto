"""P5 E13 start recovery S0-S11 over SimExchange and the real ExecEngine system path.

RC-FT31 (a resting entry working when core dies: fills protected first, the remainder cancelled
by id before RUNNING), protect-first on the request log, RISK.STATE_NOT_RESTORED until S9, a
host clock jump of minutes at boot (replaces FT16; RC-FT17 v2), the S1 HALTED start and the
safe-box state at S0. SimExchange serves only virtual books, so the LIVE-book S8 rule is
exercised on the SIMULATION book by naming it in ``entry_gate_books``.
"""

import asyncio
from dataclasses import dataclass, field
from datetime import datetime

from tests.unit.execution.e12_support import KEYS
from tests.unit.recon.e13_support import ReconRig, not_match, recon_rig, resting_entry
from trader.execution.system import SystemStatus
from trader.recon.recovery import (
    BootClockGate,
    ClockGateState,
    JournalScan,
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
from trader_domain.exec_machine import OrderRecord, OrderState
from trader_domain.recon_model import ClientBinding
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_state import StateStatus
from trader_domain.venues import VenueId

NS = 1_000_000_000


@dataclass
class Restore:
    """S9 of the SIMULATION book: records what an entry would have been told at that moment."""

    sequence: RecoverySequence | None = None
    seen: list[RiskCode | None] = field(default_factory=list)
    reconciled: list[bool] = field(default_factory=list)

    async def restore(self, *, reconciled: bool, corrected_now_ns: int) -> StateStatus:
        assert self.sequence is not None
        assert corrected_now_ns > 0
        self.seen.append(self.sequence.entry_refusal(RiskBook.SIMULATION, VenueId.BINANCE))
        self.reconciled.append(reconciled)
        return StateStatus.RESTORED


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
            recons=(rig.recon,),
            executors={(RiskBook.SIMULATION, VenueId.BINANCE): rig.executor},
            restores={RiskBook.SIMULATION: self.restore},
            durable_books=frozenset({RiskBook.SIMULATION}),
            corrected_utc_ns=rig.corrected.corrected_utc_ns,
            live_authorization_valid=lambda: True,
            notify=self.notices.append,
            pause=pause,
            entry_gate_books=frozenset({RiskBook.SIMULATION}),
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


def resting_owned(rig: ReconRig) -> str:
    """Our resting LIMIT entry with its journal row (the order core knew when it died)."""
    request = resting_entry(rig.venue, serial=9, price="80000.00")
    rows = asyncio.run(rig.venue.working_orders(rig.key, deadline_ns=rig.clock.monotonic_ns() + NS))
    assert rows.snapshot is not None
    (native,) = (r for r in rows.snapshot if r.client_id == request.client_id)
    rig.local.extra_clients.add(ClientBinding(rig.venue.scope, rig.key, request.client_id))
    rig.local.extra_orders.append(
        OrderRecord(
            scope=rig.venue.scope,
            key=rig.key,
            family=native.family,
            client_id=request.client_id,
            quantity=request.quantity,
            settle_window_ns=KEYS.settle_window_ms * NS_PER_MS,
            fills_cursor=None,
            pre_dispatch_position=None,
            state=OrderState.ACKED,
            order_id=native.order_id,
        )
    )
    return request.client_id


def test_rc_ft31_fills_are_protected_first_and_the_resting_entry_cancelled_before_running() -> None:
    """RC-FT31 e1-e5 and protect-first on the request log: the fill made while core was down
    is protected (S7) before any other write; the resting entry is cancelled by its own id
    (S8) before RUNNING; no new entry is sent; the durable LiveAuthorization resumes."""
    rig = recon_rig(protect=False, restart=True)
    resting = resting_owned(rig)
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
    assert started.restore.seen == [RiskCode.STATE_NOT_RESTORED]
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
    assert started.restore.seen == [RiskCode.STATE_NOT_RESTORED]
    assert started.restore.reconciled == [True]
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
