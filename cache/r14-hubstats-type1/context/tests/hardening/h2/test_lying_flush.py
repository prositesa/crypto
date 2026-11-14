"""P5 H2: a lying flush (the last committed dispatch row is gone): the sentinel must trip.

Owner document: .cache/p5-design/PLAN.md task H2 ("a lying flush (delete the last committed
dispatch row: the sentinel must trip)"), 7.2 L-J ("every FULL and every boot: durability
sentinel (D14)"), 7.5 D14 ("our-prefix order with no journal row (lost commit or old backup):
entry types: cancel by id; protective: adopt; DURABILITY_VIOLATION + EXCHANGE_FAULT input;
N13") and 7.6 S6. Written by a non-author of the code under test.

The E13 rig: a filled SIMULATION entry protected by its stop through the real ExecEngine system
path; core dies; the journal (the in-memory model of the FULL Store's dispatch CAS, which
survives the restart) then LIES: the last dispatch row it acknowledged as committed, the
stop's, is not there when the new process reads it. The stop itself works at the venue under
its own client id. The real RecoverySequence runs over the real Recon.

The sentinel must trip at the boot read (S6 DURABILITY_VIOLATIONS=1, a D14 MISMATCH on the
stop's client id, EXCHANGE_INCONSISTENT and an EXCHANGE_FAULT input), N13 must query every
candidate client id of the surviving intent, and the protective stop must be ADOPTED, never
cancelled (the position stays protected). The honest flush is the control: the same rig with
the row in place passes the boot with no violation and RUNNING.
"""

import asyncio
from dataclasses import dataclass
from typing import Final

from tests.unit.recon.e13_support import ReconRig, not_match, recon_rig
from tests.unit.recon.test_recovery import boot
from trader.recon.recon import ReconPass
from trader.recon.recovery import RecoveryReport, StartState, StartStep
from trader_domain.exec_ids import DispatchPurpose
from trader_domain.recon_model import DriftRule, ReconKind, RepairKind
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import VenueId

NS: Final = 1_000_000_000
SIM_BINANCE: Final = (RiskBook.SIMULATION, VenueId.BINANCE)


@dataclass(frozen=True, slots=True)
class Booted:
    rig: ReconRig
    stop_cid: str
    report: RecoveryReport
    boot_pass: ReconPass


def lie_about_the_last_flush(rig: ReconRig) -> str:
    """Delete the LAST committed dispatch row from the durable journal; returns its client id."""
    journal = rig.rig.sink.journal
    last = list(journal.records)[-1]
    record = journal.records.pop(last)
    journal.states.pop(last)
    assert last.purpose is DispatchPurpose.PROTECT_STOP  # the stop was the last commit
    assert record.client_id is not None
    return record.client_id


def booted(*, lie: bool) -> Booted:
    rig = recon_rig(protect=True, restart=True)
    (algo,) = rig.local._algos()
    stop_cid = algo.request.client_id
    if lie:
        assert lie_about_the_last_flush(rig) == stop_cid
    started = boot(rig)
    report = asyncio.run(started.sequence().run())
    return Booted(rig, stop_cid, report, report.passes[SIM_BINANCE])


def _working_algos(rig: ReconRig) -> set[str | None]:
    rows = asyncio.run(rig.venue.working_algos(None, deadline_ns=rig.clock.monotonic_ns() + NS))
    assert rows.snapshot is not None
    return {row.client_id for row in rows.snapshot}


def check_lying_flush_trips_the_sentinel() -> None:
    """The lie of the module docstring; AssertionError when the sentinel does not trip."""
    run = booted(lie=True)
    rig, result, report = run.rig, run.boot_pass, run.report
    outcomes = {step.step: step.outcome for step in report.steps}
    assert outcomes[StartStep.S6] == "DURABILITY_VIOLATIONS=1"
    assert result.durability_violation
    assert result.exchange_fault
    assert RiskCode.EXCHANGE_INCONSISTENT in result.verdicts.ntc
    assert ("D14", "MISMATCH", "RC-O02", "BTCUSDT") in not_match(result)
    flagged = [
        v
        for v in result.verdicts.verdicts
        if v.rule is DriftRule.D14 and v.kind is ReconKind.MISMATCH
    ]
    assert flagged
    # protective: adopt, never cancel by id (the stop keeps the position protected)
    adopted = [a for a in result.verdicts.actions if a.kind is RepairKind.ADOPT_ORDER]
    assert adopted
    assert not any(a.kind is RepairKind.CANCEL_BY_ID for a in result.verdicts.actions)
    assert result.n13_queries  # N13: every candidate client id of the surviving intent
    assert ("cancel_algo", run.stop_cid) not in rig.writes()
    assert run.stop_cid in _working_algos(rig)
    assert report.state is not StartState.RUNNING
    assert not report.live_resumes


def check_honest_flush_is_quiet() -> None:
    run = booted(lie=False)
    outcomes = {step.step: step.outcome for step in run.report.steps}
    assert outcomes[StartStep.S6] == "DURABILITY_VIOLATIONS=0"
    assert not run.boot_pass.durability_violation
    assert run.report.state is StartState.RUNNING, not_match(run.rig.recon.last)
    assert run.stop_cid in _working_algos(run.rig)


def test_a_lying_flush_of_the_last_dispatch_row_trips_the_durability_sentinel() -> None:
    check_lying_flush_trips_the_sentinel()


def test_the_honest_flush_control_boots_clean() -> None:
    check_honest_flush_is_quiet()
