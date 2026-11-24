"""E11 crash points CP-1, CP-2a, CP-2b, CP-3 and CP-C: in-process SimulatedCrash, restart.

The real RiskEngine TX1 (native entry publication), the real FULL Store journal, the real OMS
and the native outcome publication on ONE Store; the venue is a recording spy that accepts
with a NEW snapshot (its call list is the request log). After each crash a NEW ExecEngine
instance resumes over the same Store, and the same intent is submitted again. The boot id is the
KERNEL boot id (P5 plan, the signing gate's write path, step 2): every point restarts both with
the same one (a supervisor restart of core, the common case) and with a new one (a host reboot);
resume treats both alike.

Asserted at every journal state: no duplicate order (the request log never grows after the
crash), no lost protection (a row whose bytes may have left keeps its reservation WHOLE and its
SENT row and client id for reconciliation and the Guard; H5-03), and the never-sent O2 runs
only on a CREATED row (CP-1), releasing its reservation. Placing the stop after a fill is the
Guard's (E12); the lookup by client id is reconciliation's (E13); the SIGKILL form is E19's.
"""

import asyncio
from fractions import Fraction
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest

from tests.unit.execution.e11_support import (
    Crash,
    CrashJournal,
    CrashPoint,
    Events,
    RowOrders,
    SimulatedCrash,
    Vacant,
)
from tests.unit.execution.e12_support import TRADE_ID, filled_rig
from tests.unit.execution.test_engine import (
    DEADLINE,
    START_MONO,
    TIMING,
    AnsweringWrites,
    NativeAdmission,
    NativePlans,
    Uncertainty,
    snapshot_of,
)
from tests.unit.execution.test_reservations_handoff import HandoffRig, handoff_rig
from trader.adapters.binance.trade_endpoints import WRITE_TABLE
from trader.execution.engine import (
    ExecEngine,
    ExecEngineError,
    ExecJournal,
    ExecStatus,
    ExecutionReport,
)
from trader.execution.intake import IntentIntake, OccupiedInstruments
from trader.execution.oms import OMS, OrderOutcomeTransition, OrderTransition
from trader.execution.protection import ProtectionStatus
from trader.store.repos.base import load_row
from trader.store.repos.models import OrderRow
from trader.sys.service.oms_publication import NativeOmsPublication
from trader_domain.exchange_models import OrderStatus
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_machine import (
    LocalAction,
    LocalEvidence,
    OrderEvidence,
    OrderRecord,
    OrderState,
)
from trader_domain.outcomes import OutcomeClass
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import RiskBook, TradeIntent
from trader_domain.risk_reservations import ReservationPhase
from trader_domain.venue_models import OrderRequest, VenueOrder, VenueResult, VenueScope
from trader_domain.venue_ports import DispatchToken
from trader_domain.venues import venue_of

if TYPE_CHECKING:
    from trader_domain.clock import ManualClock
    from trader_domain.venue_ports import VenueWrites


class CrashingWrites:
    """The recording venue; CP-2b crashes after the venue took the request, answer unread."""

    def __init__(self, inner: AnsweringWrites, crash: Crash) -> None:
        self.inner, self.crash = inner, crash

    @property
    def scope(self) -> VenueScope:
        return self.inner.scope

    async def submit_order(self, token: object, request: object, *, deadline_ns: int) -> object:
        result = await self.inner.submit_order(token, request, deadline_ns=deadline_ns)  # type: ignore[arg-type]
        self.crash.hit(CrashPoint.CP2B)
        return result


class CrashingOms:
    """The real OMS and native publication; CP-3 before and CP-C after their commit."""

    def __init__(self, oms: OMS, publication: NativeOmsPublication, crash: Crash) -> None:
        self.oms, self.publication, self.crash = oms, publication, crash

    def acknowledge(
        self, key: DispatchKey, order: OrderRecord, evidence: OrderEvidence
    ) -> OrderTransition:
        self.crash.hit(CrashPoint.CP3)
        transition = self.oms.acknowledge(key, order, evidence)
        self.crash.hit(CrashPoint.CPC)
        return transition

    def outcome(
        self, key: DispatchKey, order: OrderRecord, evidence: OrderEvidence | LocalEvidence
    ) -> OrderOutcomeTransition:
        never_sent = type(evidence) is LocalEvidence and evidence.action is LocalAction.NOT_SENT
        if not never_sent:
            self.crash.hit(CrashPoint.CP3)
        transition = self.publication.outcome(key, order, evidence)
        if not never_sent:
            self.crash.hit(CrashPoint.CPC)
        return transition


class HeldWrites(AnsweringWrites):
    """The venue takes the request and holds its answer until released: a row in flight."""

    def __init__(self, *args: object, **kwargs: object) -> None:
        super().__init__(*args, **kwargs)  # type: ignore[arg-type]
        self.reached = asyncio.Event()
        self.release = asyncio.Event()

    async def submit_order(
        self, token: DispatchToken, request: OrderRequest, *, deadline_ns: int
    ) -> VenueResult[VenueOrder]:
        result = await super().submit_order(token, request, deadline_ns=deadline_ns)
        self.reached.set()
        await self.release.wait()
        return result


def answered(risk: HandoffRig, intent: TradeIntent) -> IntentIntake:
    """The service step before a submit: the real RiskEngine answers the intent through the
    intake; the engine then only rechecks that answer (P5 E11)."""
    intake = IntentIntake(risk.engine)
    result = asyncio.run(intake.evaluate(intent, OccupiedInstruments({})))
    assert result.answer is not None
    assert result.answer.approval is not None
    return intake


def engine_of(
    risk: HandoffRig,
    venue: AnsweringWrites,
    crash: Crash,
    boot: str,
    intake: IntentIntake | None = None,
) -> ExecEngine:
    """One engine instance over the risk rig's single Store; ``boot`` is the kernel boot id."""
    journal = risk.runtime.journal
    oms = OMS(journal)
    clock = cast("ManualClock", journal.clock)
    return ExecEngine(
        clock=clock,
        journal=cast("ExecJournal", CrashJournal(journal, crash, Events(), clock, boot)),
        writes=cast("VenueWrites", CrashingWrites(venue, crash)),
        rows=WRITE_TABLE,
        admission=NativeAdmission(risk),
        plans=NativePlans(risk),
        uncertainty=Uncertainty(),
        orders=RowOrders(journal),
        oms=CrashingOms(oms, NativeOmsPublication(oms, risk.durable), crash),
        outcomes=CrashingOms(oms, NativeOmsPublication(oms, risk.durable), crash),
        occupancy=Vacant(),
        intake=IntentIntake(risk.engine) if intake is None else intake,
        timing=TIMING,
        boot_id=boot,
    )


# point: (request log length, dispatch row after the crash, order row after the crash,
#         resume status, dispatch row after the resume, order row after the resume, released)
EXPECTED: dict[CrashPoint, tuple[int, str, str, ExecStatus, str, str, bool]] = {
    CrashPoint.CP1: (0, "CREATED", "CREATED", ExecStatus.NOT_SENT, "NOT_SENT", "REJECTED", True),
    CrashPoint.CP2A: (0, "SENT", "SENT", ExecStatus.UNKNOWN_OUTCOME, "SENT", "SENT", False),
    CrashPoint.CP2B: (1, "SENT", "SENT", ExecStatus.UNKNOWN_OUTCOME, "SENT", "SENT", False),
    CrashPoint.CP3: (1, "SENT", "SENT", ExecStatus.UNKNOWN_OUTCOME, "SENT", "SENT", False),
    CrashPoint.CPC: (1, "SENT", "ACKED", ExecStatus.UNKNOWN_OUTCOME, "SENT", "ACKED", False),
}


@pytest.mark.parametrize("reboot", [False, True], ids=["same-kernel-boot", "host-reboot"])
@pytest.mark.parametrize("point", list(CrashPoint), ids=[item.value for item in CrashPoint])
def test_crash_at_every_journal_state_restarts_without_a_duplicate_or_a_lost_reservation(
    tmp_path: Path, point: CrashPoint, *, reboot: bool
) -> None:
    posts, after_crash, order_after_crash, resumed_status, after_resume, order_after, released = (
        EXPECTED[point]
    )
    with handoff_rig(tmp_path, requested_leverage=1) as risk:
        journal = risk.runtime.journal
        clock = cast("ManualClock", journal.clock)
        clock.advance_ns(START_MONO)
        clock.step_utc_ns(-START_MONO)  # monotonic only: the world's exchange time is unchanged
        intent = risk.world.intents[0]
        key = DispatchKey(intent.intent_id, DispatchPurpose.PRIMARY, 0, 0)
        scope = VenueScope(book=intent.book, venue_id=venue_of(intent.venue), segment=intent.venue)
        orders = RowOrders(journal)
        venue = AnsweringWrites(
            scope,
            OutcomeClass.ACCEPTED,
            snapshot_of(orders, OrderStatus.NEW),  # type: ignore[arg-type]
        )
        crash = Crash(point)
        first = engine_of(risk, venue, crash, "boot-1", answered(risk, intent))
        with pytest.raises(SimulatedCrash):
            asyncio.run(first.submit(intent, deadline_ns=DEADLINE))
        assert crash.fired == [point]
        record = journal.record(key)
        assert record is not None
        cid = record.client_id
        assert cid is not None
        assert record.quantity is not None

        def order_state() -> str:
            row = journal.owner.call(lambda writer: load_row(writer, OrderRow, (cid,), clock))
            assert row is not None
            return row.state

        def reservation() -> tuple[ReservationPhase, Fraction]:
            financial = risk.durable.repository.read(RiskBook.LIVE)
            assert financial is not None
            item = financial.ledger.items[0]
            return item.phase, item.retained_units

        assert len(venue.calls) == posts
        assert (journal.dispatch_state(key), order_state()) == (after_crash, order_after_crash)
        # Before the restart the exposure is still counted whole at every point.
        assert reservation()[1] == Fraction(record.quantity)

        # A process restart keeps the kernel boot id; only a host reboot changes it.
        assert record.tx2_boot_id == "boot-1"
        restarted = engine_of(risk, venue, Crash(), "boot-2" if reboot else "boot-1")
        resumed = asyncio.run(restarted.resume())
        assert [(item.status, item.client_id) for item in resumed] == [(resumed_status, cid)]
        # A second scan before the first submit is idempotent: no second O2, no send.
        again_resumed = asyncio.run(restarted.resume())
        assert all(item.status is ExecStatus.UNKNOWN_OUTCOME for item in again_resumed)
        assert len(again_resumed) == (0 if released else 1)
        again = asyncio.run(restarted.submit(intent, deadline_ns=DEADLINE))
        assert (again.status, again.code) == (ExecStatus.DUPLICATE, RiskCode.DUPLICATE_INTENT)
        assert len(venue.calls) == posts  # no duplicate order after the restart
        assert (journal.dispatch_state(key), order_state()) == (after_resume, order_after)
        phase, retained = reservation()
        assert (phase is ReservationPhase.RELEASED) is released
        assert retained == (0 if released else Fraction(record.quantity))
        # After its first submit the instance never scans again (M5-04).
        with pytest.raises(ExecEngineError, match="EXEC_RESUME_AFTER_SUBMIT"):
            asyncio.run(restarted.resume())
        assert len(venue.calls) == posts


def test_resume_is_refused_while_a_row_of_this_instance_is_in_flight(tmp_path: Path) -> None:
    """M5-04 (adopted; it replaces the boot-id form): only a row of THIS engine instance can be
    in flight, and the kernel boot id cannot tell instances apart (a supervisor restart keeps
    it). So resume runs before the instance's first submit and is refused after it: it never
    reports or settles a row whose answer is still on its way."""
    with handoff_rig(tmp_path, requested_leverage=1) as risk:
        journal = risk.runtime.journal
        clock = cast("ManualClock", journal.clock)
        clock.advance_ns(START_MONO)
        clock.step_utc_ns(-START_MONO)
        intent = risk.world.intents[0]
        key = DispatchKey(intent.intent_id, DispatchPurpose.PRIMARY, 0, 0)
        scope = VenueScope(book=intent.book, venue_id=venue_of(intent.venue), segment=intent.venue)
        venue = HeldWrites(
            scope,
            OutcomeClass.ACCEPTED,
            snapshot_of(RowOrders(journal), OrderStatus.NEW),  # type: ignore[arg-type]
        )
        engine = engine_of(risk, venue, Crash(), "boot-1", answered(risk, intent))

        async def in_flight() -> ExecutionReport:
            sending = asyncio.create_task(engine.submit(intent, deadline_ns=DEADLINE))
            await venue.reached.wait()
            assert journal.dispatch_state(key) == "SENT"  # TX2 done, the answer not yet read
            resuming = asyncio.create_task(engine.resume())
            await asyncio.sleep(0)
            # Refused at once: it never waits for, reports or settles the row in flight.
            assert resuming.done()
            with pytest.raises(ExecEngineError, match="EXEC_RESUME_AFTER_SUBMIT"):
                resuming.result()
            venue.release.set()
            return await sending

        report = asyncio.run(in_flight())
        assert (report.status, report.order_state) == (ExecStatus.RECORDED, OrderState.ACKED)
        assert len(venue.calls) == 1


# --- E12: CP-4 and CP-4s, the stop after a fill (P5 E12 "test_crash_points.py (+CP-4, CP-4s)") ---
# CP-4: the stop reached the venue (executed there), core died before its reply. CP-4s: the
# stop's TX2 was committed (row SENT), core died before any byte left. In both, a NEW engine
# instance and a NEW desk over the same journal and venue protect the trade again: the stored
# key answers DUPLICATE (nothing is sent twice), the desk queries by client id and verifies by
# the three-way join, and a stop that never left is re-placed under a new attempt. Exit keys:
# duplicate_orders = 0 (one executed stop at the venue), unprotected_after_recovery = 0.


def test_cp4_stop_executed_reply_lost_restart_verifies_without_a_second_stop() -> None:
    rig = filled_rig(facade=True)
    assert rig.facade is not None
    rig.facade.crash_after = "submit_algo"
    with pytest.raises(SimulatedCrash):
        asyncio.run(rig.desk.protect(rig.binding, rig.fills))
    assert len(rig.executed("submit_algo")) == 1
    rig.restart()
    resumed = asyncio.run(rig.engine.resume_system())
    assert [report.status.value for report in resumed] == ["UNKNOWN_OUTCOME"]
    status = asyncio.run(rig.desk.protect(rig.binding, rig.fills))
    assert status is ProtectionStatus.VERIFIED
    assert len(rig.executed("submit_algo")) == 1
    assert rig.desk.cover(TRADE_ID).trade.protection_verified_mono_ns is not None


def test_cp4s_stop_claimed_never_sent_restart_replaces_it_once() -> None:
    rig = filled_rig()
    rig.sim.crash.point = CrashPoint.CP2A
    with pytest.raises(SimulatedCrash):
        asyncio.run(rig.desk.protect(rig.binding, rig.fills))
    assert rig.calls("submit_algo") == []
    rig.restart()
    resumed = asyncio.run(rig.engine.resume_system())
    assert [report.status.value for report in resumed] == ["UNKNOWN_OUTCOME"]
    status = asyncio.run(rig.desk.protect(rig.binding, rig.fills))
    assert status is ProtectionStatus.VERIFIED
    assert len(rig.executed("submit_algo")) == 1
    assert rig.desk.cover(TRADE_ID).attempt == 1


def test_cp4_created_stop_row_is_settled_never_sent_by_the_system_resume() -> None:
    rig = filled_rig()
    rig.sim.crash.point = CrashPoint.CP1
    with pytest.raises(SimulatedCrash):
        asyncio.run(rig.desk.protect(rig.binding, rig.fills))
    rig.restart()
    resumed = asyncio.run(rig.engine.resume_system())
    assert [report.status.value for report in resumed] == ["NOT_SENT"]
    assert len(rig.sink.never) == 1
    status = asyncio.run(rig.desk.protect(rig.binding, rig.fills))
    assert status is ProtectionStatus.VERIFIED
    assert len(rig.executed("submit_algo")) == 1
