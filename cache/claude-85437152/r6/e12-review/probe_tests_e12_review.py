"""SCRATCH (review only, deleted afterwards): probes of suspected E12 defects."""

import asyncio
from decimal import Decimal

from tests.unit.execution.e12_support import KEYS, TRADE_ID, filled_rig
from tests.unit.execution.test_guard_jobs import guard, kill, protected
from trader.adapters.sim.scripts import FaultKind
from trader.execution.guard import EntryTarget, GuardJob, GuardJobKind
from trader.execution.protection import CloseRole
from trader.execution.system import SystemStatus
from trader_domain.exec_ids import DispatchPurpose
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import VenueResult

D = Decimal
STOP = D("81518.60")
CLOSE_PURPOSES = {
    DispatchPurpose.EMERGENCY,
    DispatchPurpose.KILL_FLATTEN,
    DispatchPurpose.LIQ_REDUCE,
}


def closes(rig):
    return sorted(str(k) for k in rig.sink.journal.records if k.purpose in CLOSE_PURPOSES)


def test_r1_kill_while_emergency_close_in_flight_sends_second_close() -> None:
    rig = filled_rig(facade=True)
    g = protected(rig)
    rig.facade.answers["submit_order"] = (200, None)  # accepted, not filled yet
    status = asyncio.run(rig.desk.emergency(TRADE_ID, CloseRole.EMERGENCY))
    print("R1 after emg", status, closes(rig), rig.position().signed_quantity)
    g.kill_command(kill(RiskBook.SIMULATION, flatten=True), ())
    results = asyncio.run(g.run_due())
    print("R1 after kill", [r.status for r in results], closes(rig))
    assert len(closes(rig)) == 1, closes(rig)


class Yield:
    def __init__(self, inner):
        self.inner = inner

    def __getattr__(self, name):
        attr = getattr(self.inner, name)
        if not callable(attr):
            return attr

        async def call(*args, **kwargs):
            result = await attr(*args, **kwargs)
            await asyncio.sleep(0)  # the reply arrives after the other task ran (real I/O)
            return result

        return call


def test_r2_concurrent_emergency_sends_two_closes() -> None:
    rig = filled_rig()
    asyncio.run(rig.desk.protect(rig.binding, rig.fills))
    rig.desk._reads = Yield(rig.desk._reads)

    async def both():
        return await asyncio.gather(
            rig.desk.emergency(TRADE_ID, CloseRole.EMERGENCY),
            rig.desk.emergency(TRADE_ID, CloseRole.EMERGENCY),
        )

    print("R2", asyncio.run(both()), closes(rig), rig.calls("submit_order"))
    assert len(closes(rig)) == 1, closes(rig)


def test_r3_entry_cancel_not_sent_is_never_retried() -> None:
    rig = filled_rig()
    g = guard(rig)
    trade = rig.binding.trade
    entry = EntryTarget(
        intent_id=rig.binding.intent_id,
        scope=trade.scope,
        key=trade.key,
        family=trade.family,
        client_id=trade.entry_client_id,
    )
    rig.faults((FaultKind.GATE_DOWN, "cancel_order"))
    g.enqueue(GuardJob(kind=GuardJobKind.ENTRY_GATE_CANCEL, entry=entry))
    (first,) = asyncio.run(g.run_due())
    g.enqueue(GuardJob(kind=GuardJobKind.ENTRY_GATE_CANCEL, entry=entry))
    (second,) = asyncio.run(g.run_due())
    print(
        "R3",
        first.report.status,
        second.report.status,
        rig.calls("cancel_order"),
        rig.executed("cancel_order"),
    )
    assert first.report.result.outcome.outcome_class.value == "NOT_SENT"
    assert rig.executed("cancel_order") == []
    assert second.report.status is not SystemStatus.DUPLICATE


def test_r4_one_failing_job_drops_the_other_due_jobs() -> None:
    rig = filled_rig()
    g = guard(rig)
    g.enqueue(GuardJob(kind=GuardJobKind.KILL, trade_id="trd_unknown_0001"))
    g.enqueue(GuardJob(kind=GuardJobKind.PROTECT, binding=rig.binding, fills=rig.fills))
    raised = None
    try:
        asyncio.run(g.run_due())
    except Exception as error:  # noqa: BLE001
        raised = error
    print("R4", type(raised).__name__, raised, g.pending(), rig.calls("submit_algo"))
    assert g.pending() or rig.calls("submit_algo")


class Hide:
    def __init__(self, inner):
        self.inner = inner
        self.hide = 0

    def __getattr__(self, name):
        return getattr(self.inner, name)

    async def working_algos(self, key, *, deadline_ns):
        result = await self.inner.working_algos(key, deadline_ns=deadline_ns)
        if self.hide and result.snapshot is not None:
            self.hide -= 1
            return VenueResult(result.outcome, ())
        return result


def test_r5_move_after_deadline_with_one_lagging_read_closes_the_trade() -> None:
    rig = filled_rig()
    asyncio.run(rig.desk.protect(rig.binding, rig.fills))
    rig.advance_ms(KEYS.verify_deadline_ms + 1000)
    hide = Hide(rig.desk._reads)
    rig.desk._reads = hide
    hide.hide = 1
    outcome = asyncio.run(rig.desk.move_stop(TRADE_ID, STOP + D(10), mark=D("82760.00")))
    print(
        "R5",
        outcome,
        rig.desk.cover(TRADE_ID).status,
        rig.position().signed_quantity,
        closes(rig),
        rig.calls("submit_algo"),
    )
    assert rig.position().signed_quantity != 0


def test_r6_position_read_down_past_deadline_never_closes() -> None:
    rig = filled_rig()
    rig.faults(*((FaultKind.GATE_DOWN, "submit_algo"),) * 20)
    asyncio.run(rig.desk.protect(rig.binding, rig.fills))
    rig.faults(*((FaultKind.REFUSE_503, "positions"),) * 200)
    rig.advance_ms(KEYS.verify_deadline_ms + 1000)
    for _ in range(5):
        asyncio.run(rig.desk.tick())
        rig.advance_ms(1000)
    print("R6", rig.desk.cover(TRADE_ID).status, closes(rig), rig.desk.cover(TRADE_ID).incidents)
    assert closes(rig), "no close at all while the position read is down"


def test_r7_emergency_close_refused_locally_is_never_retried() -> None:
    rig = filled_rig()
    rig.faults(*((FaultKind.GATE_DOWN, "submit_algo"),) * 20, (FaultKind.GATE_DOWN, "submit_order"))
    asyncio.run(rig.desk.protect(rig.binding, rig.fills))
    rig.advance_ms(KEYS.verify_deadline_ms + 1000)
    for _ in range(6):
        asyncio.run(rig.desk.tick())
        rig.advance_ms(1000)
    asyncio.run(rig.desk.emergency(TRADE_ID, CloseRole.EMERGENCY))
    cover = rig.desk.cover(TRADE_ID)
    print("R7", cover.status, closes(rig), rig.calls("submit_order"), rig.executed("submit_order"),
          rig.position().signed_quantity, cover.incidents)
    assert rig.position().signed_quantity == 0


def test_r7b_emergency_close_rejected_by_exchange_is_never_retried() -> None:
    rig = filled_rig(facade=True)
    asyncio.run(rig.desk.protect(rig.binding, rig.fills))
    rig.facade.answers["submit_order"] = (400, -1001)
    asyncio.run(rig.desk.emergency(TRADE_ID, CloseRole.EMERGENCY))
    for _ in range(4):
        rig.advance_ms(1000)
        asyncio.run(rig.desk.tick())
    asyncio.run(rig.desk.emergency(TRADE_ID, CloseRole.EMERGENCY))
    cover = rig.desk.cover(TRADE_ID)
    print("R7b", cover.status, cover.trade.state, closes(rig), rig.position().signed_quantity)
    assert rig.position().signed_quantity == 0
