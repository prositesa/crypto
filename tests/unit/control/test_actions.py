"""P5 E16 STOP LIVE and the M§54 commands in a running core: immediate, audited, safety exit.

EX-T16 (unit part): with core.db unwritable STOP LIVE still voids, still runs the entry-gate
cancel and is noted in the safety fallback; protection is never touched by STOP LIVE.
"""

import asyncio
from dataclasses import dataclass, field

import pytest

from tests.unit.control.support import (
    FakeAccount,
    FakeStepJournal,
    RecordingAudit,
    RecordingFallback,
    authority,
    consent,
    order,
    package,
    position,
)
from trader.execution.emergency import EmergencyProcedures, ProcedureStatus, RunRef
from trader.sys.control.actions import AuthorityStopper, ControlActionError, ControlDesk
from trader.sys.control.authority import AuthorityState, ControlAction
from trader_domain.exec_ids import ClientIdRole
from trader_domain.risk_intent import RiskBook

DEADLINE = 10**18


@dataclass
class EntryGate:
    books: list[RiskBook] = field(default_factory=list)
    down: bool = False

    async def entry_gate_cancel(self, book: RiskBook, *, deadline_ns: int) -> None:
        assert deadline_ns > 0
        if self.down:
            raise RuntimeError("guard busy")
        self.books.append(book)


@dataclass
class SafeBox:
    halts: list[str] = field(default_factory=list)
    down: bool = False

    async def halt(self, *, reason: str, deadline_ns: int) -> bool:
        assert deadline_ns > 0
        if self.down:
            raise ConnectionRefusedError("sbox.sock")
        self.halts.append(reason)
        return True


def _desk(
    state: AuthorityState, account: FakeAccount, gate: EntryGate, box: SafeBox
) -> ControlDesk:
    procedures = EmergencyProcedures(
        reads=account,
        actions=account,
        journal=FakeStepJournal(),
        stopper=AuthorityStopper(state),
        flat_reads=2,
        max_close_attempts=2,
    )
    return ControlDesk(authority=state, entry_gate=gate, safebox=box, procedures=procedures)


def _live(audit: RecordingAudit, fallback: RecordingFallback) -> AuthorityState:
    state = authority(audit, fallback)
    built = package()
    state.go_live(consent=consent(built), package=built, actor="HUMAN")
    return state


def test_stop_live_is_immediate_cancels_live_entries_halts_sbox_and_audits() -> None:
    audit, fallback = RecordingAudit(), RecordingFallback()
    state = _live(audit, fallback)
    account = FakeAccount(orders=[order(ClientIdRole.STP, 1)])
    gate, box = EntryGate(), SafeBox()
    receipt = asyncio.run(
        _desk(state, account, gate, box).stop_live(actor="HUMAN", deadline_ns=DEADLINE)
    )
    assert state.live_authorized is False
    assert state.stop_live_active is True
    assert gate.books == [RiskBook.LIVE]
    assert box.halts == ["STOP_LIVE"]
    assert (receipt.entry_gate_cancelled, receipt.sbox_halted, receipt.audit.audited) == (
        True,
        True,
        True,
    )
    assert audit.actions()[-2:] == [ControlAction.LVA_VOID.value, ControlAction.STOP_LIVE.value]
    assert account.calls == []  # protection stays: STOP LIVE sends nothing itself
    assert len(account.orders) == 1


def test_stop_live_with_core_db_unwritable_and_sbox_down_still_stops() -> None:
    audit, fallback = RecordingAudit(), RecordingFallback()
    state = _live(audit, fallback)
    audit.down = True
    gate, box = EntryGate(), SafeBox(down=True)
    receipt = asyncio.run(
        _desk(state, FakeAccount(), gate, box).stop_live(actor="HUMAN", deadline_ns=DEADLINE)
    )
    assert state.live_authorized is False
    assert gate.books == [RiskBook.LIVE]
    assert receipt.sbox_halted is False
    assert receipt.audit.audited is False
    assert receipt.audit.fallback_noted is True
    assert [row[0] for row in fallback.rows] == [
        ControlAction.LVA_VOID.value,
        ControlAction.STOP_LIVE.value,
    ]


def test_a_failing_entry_gate_job_does_not_undo_the_stop() -> None:
    state = _live(RecordingAudit(), RecordingFallback())
    receipt = asyncio.run(
        _desk(state, FakeAccount(), EntryGate(down=True), SafeBox()).stop_live(
            actor="HUMAN", deadline_ns=DEADLINE
        )
    )
    assert receipt.entry_gate_cancelled is False
    assert state.live_authorized is False


def test_emergency_stop_runs_the_procedure_with_request_and_result_rows() -> None:
    audit = RecordingAudit()
    state = _live(audit, RecordingFallback())
    account = FakeAccount(
        orders=[order(ClientIdRole.ENT, 1), order(ClientIdRole.STP, 2)],
        positions=[
            position("BTCUSDT", "900", verified=True),
            position("ETHUSDT", "400", verified=False),
        ],
    )
    gate, box = EntryGate(), SafeBox()
    receipt = asyncio.run(
        _desk(state, account, gate, box).emergency_stop(
            RunRef(run_id="run1", actor="HUMAN"), deadline_ns=DEADLINE
        )
    )
    assert state.emergency_active is True
    assert state.live_authorized is False
    assert receipt.report is not None
    assert receipt.report.status is ProcedureStatus.COMPLETE
    assert ("cancel", "BTCUSDT", "o1") in account.calls
    assert ("close:emg:LONG", "ETHUSDT", None) in account.calls
    assert not any(call[1] == "BTCUSDT" and call[0].startswith("close") for call in account.calls)
    actions = audit.actions()
    assert actions.count(ControlAction.EMERGENCY_STOP.value) == 3  # request, stop, result
    assert box.halts == ["EMERGENCY_STOP"]


@pytest.mark.parametrize("verb", ["close_out", "cancel_entries"])
def test_close_all_and_cancel_orders_are_audited_twice(verb: str) -> None:
    audit = RecordingAudit()
    state = authority(audit)
    account = FakeAccount(
        orders=[order(ClientIdRole.ENT, 1)], positions=[position("BTCUSDT", "100", verified=True)]
    )
    desk = _desk(state, account, EntryGate(), SafeBox())
    run = RunRef(run_id="run2", actor="HUMAN")
    receipt = asyncio.run(getattr(desk, verb)(run, deadline_ns=DEADLINE))
    assert receipt.report is not None
    expected = (
        ControlAction.EMERGENCY_CLOSE_ALL
        if verb == "close_out"
        else ControlAction.EMERGENCY_CANCEL_ENTRIES
    )
    assert audit.actions() == [expected.value, expected.value]
    assert audit.rows[0][1]["phase"] == "requested"
    assert audit.rows[1][1]["phase"] == "finished"


def test_the_desk_needs_every_port() -> None:
    state = authority()
    with pytest.raises(ControlActionError):
        ControlDesk(authority=object(), entry_gate=EntryGate(), safebox=SafeBox(), procedures=None)  # type: ignore[arg-type]
    with pytest.raises(ControlActionError):
        ControlDesk(authority=state, entry_gate=None, safebox=SafeBox(), procedures=None)  # type: ignore[arg-type]
