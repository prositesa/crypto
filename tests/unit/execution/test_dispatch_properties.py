"""P-file 2: stateful dispatch properties DP-1..DP-9 over the real ExecEngine (P5 E11).

A RuleBasedStateMachine drives the real ExecEngine and its real dispatcher over the E10
SimExchange (the same VenueWrites port, the FakeBinance fault statuses) and the in-memory
sink (MemoryJournal, the DbJournal CAS model that survives a restart like the FULL Store).
The admission is synthetic (TX1 = the sink reserve of the engine's own record) and the OMS
ports record over the original E2 machine. Rules: submit a new decision, submit the same
decision again, a late submit, refuse/drop/indeterminate venue answers, liquidity, clock
advance, clock trust, crash_at a crash point, restart. Reconciliation ticks, cancel entry, the
TWAP slice and foreign orders need E13/E12/E14 and join this machine there.

The invariants are read from the venue request log and the sink spy. The original DP-1..DP-9
texts are not in the retained plan; these are the ADOPTED definitions (E11 catalogue):
- DP-1 one POST per dispatch key: at most one venue write per key and per client id, across
  crashes and restarts;
- DP-2 a venue write exists only for a row that left CREATED;
- DP-3 write-ahead order by sink spy: per key the events are a prefix of TX1, TX2, WRITE;
- DP-4 a CREATED row has no venue write and the venue's write.status says NEVER_SENT;
- DP-5 the never-sent O2 runs only on a CREATED row that no byte left;
- DP-6 a report carries verified state only: RECORDED with the committed state, UNKNOWN_OUTCOME
  with the row's client id and no state, NOT_SENT only for an unsent row, codes are RiskCodes;
- DP-7 a duplicate submit reaches neither the admission nor the venue;
- DP-8 no venue write at or after the row's stored send cutoff;
- DP-9 a boot never sends a row stored by another boot, and resume publishes O2 only for a
  CREATED row of an earlier boot.
"""

import asyncio
from typing import TYPE_CHECKING

from hypothesis import settings
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, invariant, precondition, rule

from tests.unit.execution.e11_support import (
    TIMING,
    CrashPoint,
    MemoryJournal,
    SimRig,
    SimulatedCrash,
    fault,
    observe,
    sim_clock,
    sim_entry,
    sim_venue,
)
from trader.adapters.binance.trade_endpoints import WRITE_TABLE
from trader.adapters.sim.exchange import SimWriteStatus
from trader.adapters.sim.scripts import FaultKind
from trader.execution.dispatch import send_window
from trader.execution.engine import ExecEngine, ExecStatus, ExecutionReport, acceptance_bounds
from trader_domain.clock import NS_PER_MS
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_machine import OrderState
from trader_domain.risk_codes import RiskCode

if TYPE_CHECKING:
    from collections.abc import Callable

BOUNDS = acceptance_bounds(TIMING)
MAX_DECISIONS = 12
FAULTS = (
    FaultKind.DROP_RESPONSE,
    FaultKind.HTTP_503_UNKNOWN,
    FaultKind.ERROR_1006,
    FaultKind.WRITE_UNKNOWN,
    FaultKind.REFUSE_503,
    FaultKind.REFUSE_1008,
    FaultKind.CLOCK_SKEW,
    FaultKind.GATE_DOWN,
    FaultKind.CONNECT_FAIL,
)


def key_of(serial: int) -> DispatchKey:
    return DispatchKey(sim_entry(serial)[0].intent_id, DispatchPurpose.PRIMARY, 0, 0)


class DispatchMachine(RuleBasedStateMachine):
    def __init__(self) -> None:
        super().__init__()
        self.clock = sim_clock()
        self.sink = MemoryJournal()
        self.rig = SimRig(self.clock, sim_venue(self.clock), self.sink, WRITE_TABLE)
        self.loop = asyncio.new_event_loop()
        self.o2: list[tuple[DispatchKey, str | None]] = []
        self.engine = self._boot()
        self.decisions = 0
        self.frames = 1

    def teardown(self) -> None:
        self.loop.close()

    def _boot(self) -> ExecEngine:
        if self.rig.publisher is not None:
            self.o2.extend(self.rig.publisher.o2_states)
        engine = self.rig.engine()
        before = {key: self.sink.dispatch_state(key) for key in self.sink.load_keys()}
        reports = self.loop.run_until_complete(engine.resume())
        boot = self.rig.boot_id()
        for report in reports:
            key = DispatchKey(report.intent_id, DispatchPurpose.PRIMARY, 0, 0)
            record = self.sink.record(key)
            assert record is not None
            assert record.tx2_boot_id != boot  # DP-9
            if report.status is ExecStatus.NOT_SENT:
                assert before[key] == "CREATED"  # DP-9: O2 only for an unsent earlier row
            else:
                assert report.status is ExecStatus.UNKNOWN_OUTCOME
                assert (before[key], report.client_id) == ("SENT", record.client_id)
        return engine

    def _writes(self) -> list[tuple[str, DispatchKey, str, int]]:
        return [row for row in self.rig.events.rows if row[0] == "WRITE"]

    def _submit(self, serial: int, *, late: bool = False) -> None:
        intent = sim_entry(serial)[0]
        key = key_of(serial)
        existed = self.sink.dispatch_state(key) is not None
        assert self.rig.admission is not None
        admits = len(self.rig.admission.admits)
        writes = len(self._writes())
        deadline = self.clock.monotonic_ns() if late else self.rig.deadline()
        try:
            report = self.loop.run_until_complete(self.engine.submit(intent, deadline_ns=deadline))
        except SimulatedCrash:
            self.loop.close()
            self.loop = asyncio.new_event_loop()
            self.engine = self._boot()
            return
        if existed:  # DP-7
            assert (report.status, report.code) == (
                ExecStatus.DUPLICATE,
                RiskCode.DUPLICATE_INTENT,
            )
            assert len(self.rig.admission.admits) == admits
            assert len(self._writes()) == writes
        self._verified(key, report)

    def _verified(self, key: DispatchKey, report: ExecutionReport) -> None:
        """DP-6 for one report against the durable row and the request log."""
        assert report.code is None or type(report.code) is RiskCode
        record = self.sink.record(key)
        state = self.sink.dispatch_state(key)
        wrote = any(row[1] == key for row in self._writes())
        if report.status is ExecStatus.REFUSED:
            assert record is None
            return
        if report.status is ExecStatus.DUPLICATE:
            return
        assert record is not None
        if report.status is ExecStatus.NOT_SENT:
            assert not wrote
            assert report.order_state is OrderState.REJECTED
            assert state == "NOT_SENT"
        elif report.status is ExecStatus.UNKNOWN_OUTCOME:
            assert (report.client_id, report.order_state) == (record.client_id, None)
            assert state != "CREATED"
        else:
            assert report.status is ExecStatus.RECORDED
            assert report.order_state is not None
            assert report.client_id == record.client_id
            assert wrote

    @precondition(lambda self: self.decisions < MAX_DECISIONS)
    @rule()
    def submit_new(self) -> None:
        self.decisions += 1
        self._submit(self.decisions - 1)

    @precondition(lambda self: self.decisions < MAX_DECISIONS)
    @rule()
    def submit_late(self) -> None:
        self.decisions += 1
        self._submit(self.decisions - 1, late=True)

    @precondition(lambda self: self.decisions > 0)
    @rule(data=st.data())
    def submit_same_decision_again(self, data: st.DataObject) -> None:
        self._submit(data.draw(st.integers(0, self.decisions - 1)))

    @rule(kind=st.sampled_from(FAULTS))
    def venue_answer_fault(self, kind: FaultKind) -> None:
        self.rig.venue.faults = fault(kind)

    @rule(liquid=st.booleans())
    def market(self, liquid: bool) -> None:
        self.frames += 1
        observe(self.rig.venue, liquid=liquid, sequence=self.frames)

    @rule(ms=st.integers(0, 1500))
    def advance_clock(self, ms: int) -> None:
        self.clock.advance_ns(ms * NS_PER_MS)

    @rule(trusted=st.booleans())
    def clock_trust(self, trusted: bool) -> None:
        self.rig.uncertainty.value = 100 * NS_PER_MS if trusted else None

    @rule(point=st.sampled_from(CrashPoint))
    def crash_at(self, point: CrashPoint) -> None:
        self.rig.crash.point = point

    @rule()
    def restart(self) -> None:
        self.engine = self._boot()

    @invariant()
    def one_post_per_key_after_tx2_in_write_ahead_order(self) -> None:
        writes = self._writes()
        keys = [row[1] for row in writes]
        assert len(keys) == len(set(keys))  # DP-1
        cids = [call.client_id for call in self.rig.venue.log if call.operation == "submit_order"]
        assert len(cids) == len(set(cids))  # DP-1 on the venue's own log
        for key in set(keys):
            assert self.sink.dispatch_state(key) != "CREATED"  # DP-2
        for key in self.sink.load_keys():
            events = self.rig.events.of(key)
            assert events == ["TX1", "TX2", "WRITE"][: len(events)]  # DP-3

    @invariant()
    def created_rows_are_unsent_and_o2_is_only_theirs(self) -> None:
        written = {row[1] for row in self._writes()}
        for key in self.sink.load_keys():
            if self.sink.dispatch_state(key) == "CREATED":
                record = self.sink.record(key)
                assert record is not None
                assert record.client_id is not None
                assert key not in written  # DP-4
                status = self.rig.venue.write_status(record.client_id)
                assert status is SimWriteStatus.NEVER_SENT  # DP-4
        assert self.rig.publisher is not None
        for key, state in (*self.o2, *self.rig.publisher.o2_states):
            assert state == "CREATED"  # DP-5
            assert key not in written  # DP-5

    @invariant()
    def writes_end_before_the_cutoff_and_stay_in_their_boot(self) -> None:
        for _, key, boot, mono in self._writes():
            record = self.sink.record(key)
            assert record is not None
            cutoff, _ = send_window(record, BOUNDS)
            assert mono < cutoff  # DP-8
            assert boot == record.tx2_boot_id  # DP-9


DispatchMachine.TestCase.settings = settings(stateful_step_count=20)
TestDispatchProperties = DispatchMachine.TestCase


def test_the_machine_reaches_writes_crashes_restarts_and_o2() -> None:
    """A fixed rule walk: the invariants above are not vacuous (writes, a crash with its
    restart, an O2 and a duplicate all happen and every invariant holds after each step)."""
    machine = DispatchMachine()
    checks: tuple[Callable[[], None], ...] = (
        machine.one_post_per_key_after_tx2_in_write_ahead_order,
        machine.created_rows_are_unsent_and_o2_is_only_theirs,
        machine.writes_end_before_the_cutoff_and_stay_in_their_boot,
    )
    try:
        steps: tuple[Callable[[], None], ...] = (
            machine.submit_new,
            lambda: machine.crash_at(CrashPoint.CP2B),
            machine.submit_new,
            lambda: machine.crash_at(CrashPoint.CP1),
            machine.submit_new,
            machine.submit_late,
            lambda: machine.venue_answer_fault(FaultKind.DROP_RESPONSE),
            machine.submit_new,
            lambda: machine.market(liquid=False),
            machine.submit_new,
            machine.restart,
        )
        for step in steps:
            step()
            for check in checks:
                check()
        machine._submit(0)
        writes = {row[1] for row in machine._writes()}
        assert len(writes) == 4  # serials 0, 1, 4, 5 wrote; 2 crashed at CP-1, 3 was late
        assert machine.rig.crash.fired == [CrashPoint.CP2B, CrashPoint.CP1]
        assert machine.rig.boots == 4
        states = {machine.sink.dispatch_state(key_of(n)) for n in range(6)}
        assert states == {"SENT", "NOT_SENT", "OUTCOME"}
        assert machine.rig.publisher is not None
        o2 = [key for key, _ in (*machine.o2, *machine.rig.publisher.o2_states)]
        assert o2 == [key_of(2), key_of(3)]
    finally:
        machine.teardown()
