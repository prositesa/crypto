"""P5 H2: the start recovery sequence after a power cut, a 418 and a midnight-spanning outage.

Owner document: .cache/p5-design/PLAN.md task H2 ("the power-cut model with minute-scale clock
jumps"; "a stream gap during the outage; a 418 during recovery"; "a midnight-spanning outage"),
section 7.6 (S0-S11), 6 (K1, K3: "the UTC day comes from the exchange-corrected clock") and
7.2 (L-F). Written by a non-author of the code under test.

The real RecoverySequence over the E13 rig: the real Recon on SimExchange (both Binance
segments), the real ExecEngine system path and ProtectionDesk, the real BootClockGate and
ClockOffsetEstimator, and (for the midnight case) the real RecordBookRestore. Nothing reaches a
network. The SIMULATION book stands in for the keyed LIVE book, as in tests/unit/recon.

* The power cut: core dies after protecting a position; while the router is down for minutes
  the private stream is gone and the stop triggers at the venue; the router comes back with a
  wall clock minutes BEHIND its last heartbeat. K1 holds every request (zero reads, zero
  writes) until NTP steps the clock and 30 s of stability pass; then the boot FULL run
  classifies the closure from REST alone, the new stream session is released only after the
  reads, nothing is written, and the start is RUNNING. The stream gap is only PARTLY covered:
  the rig's Stream fake models it as a new epoch released after the reads; no event is lost or
  buffered, and the real BinanceUserStream (it exists, with its release(epoch) seam) is not
  composed here.
* A 418 at boot: zero requests leave and the start is never RUNNING; once the ban lifts, the
  next start is.
* A 418 that begins after S7: protection was placed first; from the ban on zero reads leave;
  the book stays UNRESTORED (entries refused) and the start DEGRADED; after the ban the book is
  restored on the next consistent reads.
* A midnight-spanning outage: the host clock says yesterday, the exchange-corrected clock says
  00:20 today; S9 takes today's day from the corrected clock and rebuilds the day start from
  the income windows, a realised loss booked at exactly 00:00:00.000 counting against today.
"""

import asyncio
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from typing import TYPE_CHECKING, Final, cast

from tests.unit.execution.e12_support import TRADE_ID
from tests.unit.recon.e13_support import ReconRig, not_match, recon_rig
from tests.unit.recon.test_recovery import HostClock, boot
from trader.recon.recovery import (
    BookFacts,
    ClockGateState,
    RecordBookRestore,
    RecoverySequence,
    StartState,
    StartStep,
)
from trader_domain.clock import NS_PER_MS
from trader_domain.contract_family import ContractVenue
from trader_domain.outage_model import BootClass, classify_boot
from trader_domain.risk_book import RiskScope
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_inputs import RealizedResult
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_state import (
    DAY_NS,
    RiskState,
    StateStatus,
    StateTransition,
    establish_restored,
    restore_state,
    to_record,
)
from trader_domain.venue_models import VenueIncome, VenueScope
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from trader.recon.repairs import RepairExecutor
    from trader_domain.recon_model import ReadSet, ReconVerdicts

NS: Final = 1_000_000_000
MINUTE_NS: Final = 60 * NS
BOOT_BEFORE: Final = "11111111-2222-4333-8444-555555555555"
BOOT_AFTER: Final = "99999999-8888-4777-8666-555555555555"
SIM_BINANCE: Final = (RiskBook.SIMULATION, VenueId.BINANCE)
D = Decimal


# --- the power cut ------------------------------------------------------------------------------


def check_power_cut_recovery(*, outage_minutes: int = 7, wall_behind_minutes: int = 10) -> None:
    """The power-cut recovery of the module docstring; AssertionError at the first break."""
    rig = recon_rig(protect=True, restart=True)
    alive = rig.clock.now_utc_ns()  # alive.ts: the last heartbeat, persisted as the K1 mark
    writes = rig.writes()
    reads = rig.reads()
    # The outage: the private stream is gone and the stop triggers inside the gap.
    rig.advance_s(outage_minutes * 60 // 3)
    rig.rig.mark("81000.00")
    rig.advance_s(outage_minutes * 60 - outage_minutes * 60 // 3)
    assert rig.rig.position().signed_quantity == 0
    assert classify_boot(BOOT_BEFORE, BOOT_AFTER) is BootClass.HOST_REBOOT
    host = HostClock(rig.clock)
    host.wall_error_ns = -wall_behind_minutes * MINUTE_NS  # no RTC: the wall clock is behind
    started = boot(rig, mark_utc_ns=alive, host=host)
    held = asyncio.run(started.sequence().run())
    assert held.state is StartState.WAITING
    assert [step.outcome for step in held.steps] == ["CLOCK_WALL_BEFORE_MARK"]
    assert (rig.reads(), rig.writes()) == (reads, writes)  # K1: no request at all
    host.wall_error_ns = 0  # NTP steps the clock: a step restarts the 30 s and the samples
    assert started.gate.state(started.estimator.estimate()) is ClockGateState.UNSTABLE
    assert not started.estimator.estimate().usable_for_signing
    rig.advance_s(10)
    early = asyncio.run(started.sequence().run())
    assert early.state is StartState.WAITING
    assert (rig.reads(), rig.writes()) == (reads, writes)
    rig.advance_s(21)
    stream = rig.streams[ContractVenue.USD_M]
    stream.epoch = 2  # the new process's own stream session (BUFFERING since S4)
    sequence = started.sequence()
    report = asyncio.run(sequence.run())
    assert report.state is StartState.RUNNING, (report.reasons, not_match(rig.recon.last))
    assert [step.step for step in report.steps] == list(StartStep)
    monos = [step.mono_ns for step in report.steps]
    assert monos == sorted(monos)
    assert report.passes[SIM_BINANCE].closures == ((TRADE_ID, "STOP_LOSS_HIT"),)
    assert stream.released == [2]
    assert stream.reads_at_release[0] > reads  # released only after the start's REST reads
    assert rig.writes() == writes  # flat: nothing to protect, nothing sent again
    assert sequence.entry_refusal(*SIM_BINANCE) is None


def test_a_power_cut_with_a_stop_hit_and_a_stream_gap_recovers_from_rest_after_k1() -> None:
    check_power_cut_recovery()


# --- 418 during recovery ------------------------------------------------------------------------


def check_ban_at_boot() -> None:
    """A 418 ban active while the sequence runs: nothing leaves, the start is not RUNNING."""
    rig = recon_rig(protect=False, restart=True)
    started = boot(rig)
    rig.rate.ban = True
    writes, reads = rig.writes(), rig.reads()
    sequence = started.sequence()
    report = asyncio.run(sequence.run())
    assert (rig.reads(), rig.writes()) == (reads, writes)  # zero requests during the ban
    assert report.state is StartState.DEGRADED
    assert not report.live_resumes
    assert dict(report.passes) == {}
    outcomes = {step.step: step.outcome for step in report.steps}
    assert outcomes[StartStep.S5] == "UNREAD=1"  # S6 is not pinned: no read, no sentinel run
    assert report.restored == {RiskBook.SIMULATION: StateStatus.UNRESTORED}
    assert sequence.entry_refusal(*SIM_BINANCE) is RiskCode.STATE_NOT_RESTORED
    rig.rate.ban = False
    after = boot(rig).sequence()
    restarted = asyncio.run(after.run())
    assert restarted.state is StartState.RUNNING, (restarted.reasons, not_match(rig.recon.last))
    assert "submit_algo" in [op for op, _ in rig.writes()]  # protected once the ban lifted


def test_a_418_at_boot_sends_nothing_and_the_start_is_never_running() -> None:
    check_ban_at_boot()


class BanAfterProtect:
    """The rig's RepairExecutor; the 418 ban begins right after S7 placed the protection."""

    def __init__(self, rig: ReconRig) -> None:
        self.rig = rig
        self.reads_at_ban: int | None = None

    async def protect_first(self, verdicts: "ReconVerdicts", read: "ReadSet") -> object:
        done = await self.rig.executor.protect_first(verdicts, read)
        self.rig.rate.ban = True
        self.reads_at_ban = self.rig.reads()
        return done

    def __getattr__(self, name: str) -> object:
        return getattr(self.rig.executor, name)


def check_ban_after_protection() -> None:
    """A 418 that begins between S7 and S9 (module docstring)."""
    rig = recon_rig(protect=False, restart=True)
    started = boot(rig)
    banning = BanAfterProtect(rig)
    ports = replace(started.ports(), executors={SIM_BINANCE: cast("RepairExecutor", banning)})
    sequence = RecoverySequence(ports)
    started.restore.sequence = sequence
    report = asyncio.run(sequence.run())
    assert banning.reads_at_ban is not None
    assert rig.reads() == banning.reads_at_ban  # zero reads from the ban on
    assert "submit_algo" in [op for op, _ in rig.writes()]  # protected before the ban
    assert report.protected
    assert report.state is StartState.DEGRADED
    assert not report.live_resumes
    assert report.restored == {RiskBook.SIMULATION: StateStatus.UNRESTORED}
    assert sequence.entry_refusal(*SIM_BINANCE) is RiskCode.STATE_NOT_RESTORED
    rig.rate.ban = False
    for _ in range(3):
        rig.advance_s(1)
        rig.full("AFTER_BAN")
    assert asyncio.run(sequence.retry_restore()) == {RiskBook.SIMULATION: StateStatus.RESTORED}


def test_a_418_after_protection_holds_every_read_and_keeps_the_book_unrestored() -> None:
    check_ban_after_protection()


# --- the midnight-spanning outage ---------------------------------------------------------------


def _income(kind: str, amount: str, at_ns: int, tx: str) -> VenueIncome:
    scope = VenueScope(
        book=RiskBook.SIMULATION, venue_id=VenueId.BINANCE, segment=ContractVenue.USD_M
    )
    return VenueIncome(
        scope=scope,
        key=None,
        transaction_id=tx,
        income_type=kind,
        asset="USDT",
        amount=D(amount),
        event_time_ms=at_ns // NS_PER_MS,
    )


def check_midnight_outage(*, omit_closed_result: bool = False) -> None:
    """Restore a declared closed quantity across midnight, with its original net-result fact.

    This fixture's single quantity closes at 00:10: its funding -2 at 23:55, realised PnL
    -30 at 00:00 and commission -1 at 00:10 all belong to that quantity. Income windows
    rebuild marked equity; the immutable closed-result fact separately debits today's -33.
    Omitting that fact must leave the book UNRESTORED rather than infer its allocation.
    """
    rig = recon_rig(restart=True)
    started = boot(rig)
    host_now = rig.clock.now_utc_ns()
    midnight = (host_now // DAY_NS + 1) * DAY_NS
    shift = midnight + 20 * MINUTE_NS - host_now  # the host clock is still on the day before

    def corrected() -> int:
        return rig.clock.now_utc_ns() + shift

    saved_at = midnight - 10 * MINUTE_NS
    scope = RiskScope.of_venue(VenueId.BINANCE)
    begun = RiskState.start(
        book=RiskBook.SIMULATION, scope=scope, equity=D(1000), durable=True, now_ns=saved_at
    )
    saved = establish_restored(
        begun, ledger=begun.ledger, day=begun.day, now_ns=saved_at, reconciled=True
    ).state
    record = to_record(saved, at_utc_ns=saved_at)
    rows = (
        _income("FUNDING_FEE", "-2", midnight - 5 * MINUTE_NS, "f-1"),  # 23:55 of day D
        _income("REALIZED_PNL", "-30", midnight, "p-1"),  # exactly 00:00:00.000 of D+1
        _income("COMMISSION", "-1", midnight + 10 * MINUTE_NS, "c-1"),
    )
    closed_result = RealizedResult(
        event_id="h2-midnight:closed-quantity-1",
        book=RiskBook.SIMULATION,
        venue=VenueId.BINANCE,
        at_ns=midnight + 10 * MINUTE_NS,
        pnl_net=D(-33),
    )
    committed: list[StateTransition] = []

    async def facts(at: int) -> BookFacts:
        return BookFacts(
            corrected_now_ns=at,
            reconciled=True,
            equity_asset="USDT",
            equity_now=D(957),  # wallet 967 (1000 - 2 - 31) plus unrealised -10
            unrealized_now=D(-10),
            unrealized_at_midnight=D(5),
            income=rows,
            realized_results=None if omit_closed_result else (closed_result,),
        )

    def load(at: int) -> StateTransition:
        fallback = RiskState.start(
            book=RiskBook.SIMULATION, scope=scope, equity=D(1000), durable=True, now_ns=at
        )
        return restore_state(record, fallback=fallback, now_ns=at)

    restores = {
        RiskBook.SIMULATION: RecordBookRestore(load=load, facts=facts, commit=committed.append)
    }
    ports = replace(started.ports(), corrected_utc_ns=corrected, restores=restores)
    assert ports.clock.now_utc_ns() < midnight <= corrected()
    sequence = RecoverySequence(ports)
    report = asyncio.run(sequence.run())
    if omit_closed_result:
        assert report.restored == {RiskBook.SIMULATION: StateStatus.UNRESTORED}, report.steps
        assert committed[-1].state.status is StateStatus.UNRESTORED
        assert committed[-1].state.realized_seen == ()
        assert sequence.entry_refusal(*SIM_BINANCE) is RiskCode.STATE_NOT_RESTORED
        return
    assert report.restored == {RiskBook.SIMULATION: StateStatus.RESTORED}, report.steps
    state = committed[-1].state
    assert state.status is StateStatus.RESTORED
    assert state.day.day_key == midnight // DAY_NS  # today, by the exchange-corrected clock
    assert state.ledger.equity == D(957)
    # The day start is 1003 (wallet 998 at 00:00 plus 5 unrealised): the loss booked at
    # exactly 00:00 counts against today's limit and never vanishes into a new baseline.
    # The daily loss is today's closed net result -33 over that start; marks never enter it
    # (RISK-LIMITS-USER-20261127, DayLedger.loss).
    assert state.day.start_equity == D(1003)
    assert state.day.loss(state.ledger.nav) == Fraction(33, 1003)
    assert state.day.realized_net.fraction == Fraction(-33)
    assert state.realized_seen == ("h2-midnight:closed-quantity-1",)
    assert report.state is StartState.RUNNING, (report.reasons, not_match(rig.recon.last))


def test_a_midnight_spanning_outage_takes_the_day_from_the_corrected_clock() -> None:
    check_midnight_outage()


def test_midnight_income_without_its_closed_result_keeps_the_book_unrestored() -> None:
    check_midnight_outage(omit_closed_result=True)
