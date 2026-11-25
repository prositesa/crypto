"""P-file 2: stateful dispatch properties DP-1..DP-11 over the real ExecEngine (P5 E11).

A RuleBasedStateMachine drives the real ExecEngine, its real dispatcher and the REAL
BinanceTradeFace over the in-memory FakeBinance (E6) and the in-memory sink (MemoryJournal, the
DbJournal CAS model that survives a restart like the FULL Store); see face_support. Two USD-M
instruments, ownership facts from the sink and the venue, so one-way netting refuses a second
entry while a reservation, a working order or a position exists on the instrument. As in the
service, the intake answers every decision before its submit (the engine only rechecks it).

Rules: submit a new decision, submit the same decision again, a late submit; venue answers
(refused, dropped, indeterminate, connect failure) and gate answers (refused, NOT_READY); fills
(a scripted fill of the next decision's IOC entry); stream events (the venue's user stream,
delivered in order); clock advance and trust; crash_at a crash point; restart, keeping the
kernel boot (a supervisor restart of core) or not (a host reboot).

Deferred, with the component each needs (ADOPTED clarification, E11): the reconciliation tick
and query lag (E13 Recon: only reconciliation reads orders back; the face's VenueResult carries
no snapshot, so an accepted entry stays SENT for it); feeding stream events to the OMS (the
Binance user-stream decoder to OrderEvent does not exist yet: src/trader/adapters/binance has no
ORDER_TRADE_UPDATE parser, sbox stream.attach is SI work); cancel entry (E12 Guard), the TWAP
slice (E14) and the foreign order (E13). The real OMS needs the FULL Store (face_support).

Invariants (ADOPTED definitions, E11 catalogue), read from the venue's request log, the frames
handed to the gate, the venue's user stream and the sink spy:
- DP-1 one POST per dispatch key: at most one gate frame per key and one venue POST per client
  id, across crashes and restarts;
- DP-2 a gate frame exists only for a row that left CREATED;
- DP-3 write-ahead order by sink spy: per key the events are a prefix of TX1, TX2, WRITE;
- DP-4 a CREATED row has no gate frame and no venue request;
- DP-5 the never-sent O2 runs only on a CREATED row that no byte left;
- DP-6 a report carries verified state only: RECORDED with the committed state, UNKNOWN_OUTCOME
  with the row's client id and no state, NOT_SENT only for an unsent row, codes are RiskCodes;
- DP-7 a duplicate submit reaches neither the admission nor the venue;
- DP-8 no gate frame at or after the row's stored send cutoff;
- DP-9 an engine instance sends only rows it stored itself, under its own kernel boot id, and
  its restart scan leaves no CREATED row: O2 for every CREATED row of an earlier instance,
  whether the kernel boot changed or not;
- DP-10 one-way netting: at most one row per instrument holds its reservation (CREATED or
  SENT), and a decision on an owned instrument is refused POSITION_CONFLICT without a row;
- DP-11 the venue's user stream speaks only of orders whose rows left CREATED and were handed
  to the gate, never fills above the row's quantity or above its BUY limit, and per order its
  cumulative quantity never decreases.
"""

import asyncio
from decimal import Decimal
from typing import TYPE_CHECKING

from hypothesis import settings
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, invariant, precondition, rule

from tests.contract.venue.faults import FaultKind
from tests.contract.venue.wire_facts import ScriptFill
from tests.unit.execution.e11_support import CrashPoint, MemoryJournal, SimulatedCrash, sim_clock
from tests.unit.execution.e12_support import KEYS, filled_rig
from tests.unit.execution.e12_support import TRADE_ID as E12_TRADE
from tests.unit.execution.face_support import (
    BOUNDS,
    FaceRig,
    GateAnswerKind,
    entry_of,
    face_entry,
    fake_binance,
)
from trader.adapters.sim.scripts import FaultKind as SimFault
from trader.execution.dispatch import send_window
from trader.execution.engine import ExecEngine, ExecStatus, ExecutionReport
from trader.execution.protection import CloseRole, ProtectionStatus
from trader_domain.clock import NS_PER_MS
from trader_domain.exchange_models import OrderStatus
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_machine import OrderState
from trader_domain.risk_codes import RiskCode

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader_domain.venues import InstrumentKey

MAX_DECISIONS = 12
FAULTS = (
    FaultKind.DROP_RESPONSE.value,
    FaultKind.HTTP_503_UNKNOWN.value,
    FaultKind.ERROR_1006.value,
    FaultKind.ERROR_1007.value,
    FaultKind.REFUSE_503.value,
    FaultKind.REFUSE_1008.value,
    FaultKind.CONNECT_FAIL.value,
    GateAnswerKind.REFUSED,
    GateAnswerKind.NOT_READY,
)
LIVE_STATES = frozenset({"CREATED", "SENT"})


def key_of(serial: int) -> DispatchKey:
    return DispatchKey(face_entry(serial).intent.intent_id, DispatchPurpose.PRIMARY, 0, 0)


class DispatchMachine(RuleBasedStateMachine):
    def __init__(self) -> None:
        super().__init__()
        self.clock = sim_clock()
        self.sink = MemoryJournal()
        self.rig = FaceRig(self.clock, fake_binance(self.clock), self.sink)
        self.loop = asyncio.new_event_loop()
        self.o2: list[tuple[DispatchKey, str | None]] = []
        self.netting: list[DispatchKey] = []
        self.delivered = 0
        self.cumulative: dict[str, Decimal] = {}
        self.engine = self._boot()
        self.decisions = 0

    def teardown(self) -> None:
        self.loop.close()

    def _boot(self, *, reboot: bool = False) -> ExecEngine:
        if self.rig.publisher is not None:
            self.o2.extend(self.rig.publisher.o2_states)
        engine = self.rig.engine(reboot=reboot)
        before = {key: self.sink.dispatch_state(key) for key in self.sink.load_keys()}
        reports = self.loop.run_until_complete(engine.resume())
        instance = self.rig.instance()
        for report in reports:
            key = DispatchKey(report.intent_id, DispatchPurpose.PRIMARY, 0, 0)
            record = self.sink.record(key)
            assert record is not None
            stored_by = [row[2] for row in self.rig.events.rows if row[:2] == ("TX1", key)]
            assert stored_by
            assert instance not in stored_by  # DP-9: rows of an earlier instance only
            if report.status is ExecStatus.NOT_SENT:
                assert before[key] == "CREATED"  # DP-9: O2 only for an unsent earlier row
            else:
                assert report.status is ExecStatus.UNKNOWN_OUTCOME
                assert (before[key], report.client_id) == ("SENT", record.client_id)
        # DP-9: whatever the kernel boot, the scan leaves no CREATED row behind.
        assert all(self.sink.dispatch_state(key) != "CREATED" for key in self.sink.load_keys())
        return engine

    def _frames(self) -> list[tuple[str, DispatchKey, str, int]]:
        return [row for row in self.rig.events.rows if row[0] == "WRITE"]

    def _posts(self) -> list[str | None]:
        return [item.client_id for item in self.rig.venue.log if item.method == "POST"]

    def _live(self, instrument: "InstrumentKey") -> list[DispatchKey]:
        rows = []
        for key in self.sink.load_keys():
            record = self.sink.record(key)
            assert record is not None
            if record.instrument == instrument and self.sink.dispatch_state(key) in LIVE_STATES:
                rows.append(key)
        return rows

    def _submit(self, serial: int, *, late: bool = False) -> None:
        entry = face_entry(serial)
        intent, key = entry.intent, entry.key
        existed = self.sink.dispatch_state(key) is not None
        owned = self.rig.occupancy.owners().get(intent.instrument_key) is not None
        assert self.rig.admission is not None
        admits = len(self.rig.admission.admits)
        frames, posts = len(self._frames()), len(self._posts())
        deadline = (
            self.clock.monotonic_ns() if late else self.clock.monotonic_ns() + 1_000 * (NS_PER_MS)
        )
        try:
            # The service step: the intake answers (an exact repeat replays its answer).
            self.loop.run_until_complete(
                self.rig.intake.evaluate(intent, self.rig.occupancy.occupied(intent))
            )
            report = self.loop.run_until_complete(self.engine.submit(intent, deadline_ns=deadline))
        except SimulatedCrash:
            self.loop.close()
            self.loop = asyncio.new_event_loop()
            self.engine = self._boot()  # a supervisor restart keeps the kernel boot
            return
        if existed:  # DP-7
            assert (report.status, report.code) == (
                ExecStatus.DUPLICATE,
                RiskCode.DUPLICATE_INTENT,
            )
            assert len(self.rig.admission.admits) == admits
            assert (len(self._frames()), len(self._posts())) == (frames, posts)
        elif owned:  # DP-10: one-way netting before the admission
            assert (report.status, report.code) == (
                ExecStatus.REFUSED,
                RiskCode.POSITION_CONFLICT,
            )
            assert len(self.rig.admission.admits) == admits
            assert (len(self._frames()), len(self._posts())) == (frames, posts)
            self.netting.append(key)
        self._verified(key, report)

    def _verified(self, key: DispatchKey, report: ExecutionReport) -> None:
        """DP-6 for one report against the durable row and the gate frames."""
        assert report.code is None or type(report.code) is RiskCode
        record = self.sink.record(key)
        state = self.sink.dispatch_state(key)
        wrote = any(row[1] == key for row in self._frames())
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
            # Only a zero-byte refusal of the face itself settles REJECTED without a frame.
            assert wrote or report.order_state is OrderState.REJECTED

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
    def venue_answer_fault(self, kind: str) -> None:
        self.rig.gate.fault_next(kind)

    @precondition(lambda self: self.decisions < MAX_DECISIONS)
    @rule(full=st.booleans())
    def fills(self, *, full: bool) -> None:
        """The venue fills the next decision's IOC entry at its limit (whole or half)."""
        entry = face_entry(self.decisions)
        quantity = entry.approved.quantity if full else entry.approved.quantity / 2
        assert entry.approved.entry_price is not None
        self.rig.venue.schedule_fills(
            entry.client_id,
            (ScriptFill(str(quantity), str(entry.approved.entry_price), "0", "USDT"),),
        )

    @rule()
    def stream_events(self) -> None:
        """Deliver the venue's pending user-stream events in order (DP-11 per order)."""
        events = self.rig.venue.events["fapi"]
        for event in events[self.delivered :]:
            if event["e"] != "ORDER_TRADE_UPDATE":
                continue
            order = event["o"]
            assert isinstance(order, dict)
            cid, total = str(order["c"]), Decimal(str(order["z"]))
            assert total >= self.cumulative.get(cid, Decimal(0))  # DP-11
            self.cumulative[cid] = total
        self.delivered = len(events)

    @rule(ms=st.integers(0, 1500))
    def advance_clock(self, ms: int) -> None:
        self.clock.advance_ns(ms * NS_PER_MS)

    @rule(trusted=st.booleans())
    def clock_trust(self, *, trusted: bool) -> None:
        self.rig.uncertainty.value = 100 * NS_PER_MS if trusted else None

    @rule(point=st.sampled_from(CrashPoint))
    def crash_at(self, point: CrashPoint) -> None:
        self.rig.crash.point = point

    @rule(reboot=st.booleans())
    def restart(self, *, reboot: bool) -> None:
        self.engine = self._boot(reboot=reboot)

    @invariant()
    def one_post_per_key_after_tx2_in_write_ahead_order(self) -> None:
        keys = [row[1] for row in self._frames()]
        assert len(keys) == len(set(keys))  # DP-1
        posts = self._posts()
        assert len(posts) == len(set(posts))  # DP-1 on the venue's own log
        for key in set(keys):
            assert self.sink.dispatch_state(key) != "CREATED"  # DP-2
        for key in self.sink.load_keys():
            events = self.rig.events.of(key)
            assert events == ["TX1", "TX2", "WRITE"][: len(events)]  # DP-3

    @invariant()
    def created_rows_are_unsent_and_o2_is_only_theirs(self) -> None:
        framed = {row[1] for row in self._frames()}
        posts = set(self._posts())
        for key in self.sink.load_keys():
            if self.sink.dispatch_state(key) == "CREATED":
                record = self.sink.record(key)
                assert record is not None
                assert key not in framed  # DP-4
                assert record.client_id not in posts  # DP-4
        assert self.rig.publisher is not None
        for key, state in (*self.o2, *self.rig.publisher.o2_states):
            assert state == "CREATED"  # DP-5
            assert key not in framed  # DP-5

    @invariant()
    def frames_end_before_the_cutoff_and_stay_in_their_instance(self) -> None:
        for _, key, instance, mono in self._frames():
            record = self.sink.record(key)
            assert record is not None
            cutoff, _ = send_window(record, BOUNDS)
            assert mono < cutoff  # DP-8
            stored_by = [row[2] for row in self.rig.events.rows if row[:2] == ("TX1", key)]
            assert stored_by == [instance]  # DP-9: the instance that stored it sent it
            assert instance.split("#")[0] == record.tx2_boot_id  # DP-9: under its kernel boot

    @invariant()
    def one_live_row_per_instrument(self) -> None:
        instruments = set()
        for key in self.sink.load_keys():
            record = self.sink.record(key)
            assert record is not None
            instruments.add(record.instrument)
        for instrument in instruments:
            assert len(self._live(instrument)) <= 1  # DP-10

    @invariant()
    def the_stream_speaks_only_of_sent_rows_within_their_limits(self) -> None:
        by_cid = {}
        for key in self.sink.load_keys():
            record = self.sink.record(key)
            assert record is not None
            by_cid[record.client_id] = record
        framed = {row[1] for row in self._frames()}
        for event in self.rig.venue.events["fapi"]:
            if event["e"] != "ORDER_TRADE_UPDATE":
                continue
            order = event["o"]
            assert isinstance(order, dict)
            record = by_cid.get(str(order["c"]))
            assert record is not None  # DP-11: never an order without a row
            assert record.key in framed  # DP-11: handed to the gate, so it left CREATED
            assert self.sink.dispatch_state(record.key) != "CREATED"
            assert record.quantity is not None
            assert Decimal(str(order["z"])) <= record.quantity  # DP-11
            if Decimal(str(order["l"])) > 0:
                limit = entry_of(record.key).approved.entry_price
                assert limit is not None
                assert Decimal(str(order["L"])) <= limit  # DP-11: never above the BUY limit


DispatchMachine.TestCase.settings = settings(stateful_step_count=20)
TestDispatchProperties = DispatchMachine.TestCase


def test_the_machine_reaches_writes_netting_crashes_restarts_fills_and_o2() -> None:
    """A fixed rule walk: the invariants above are not vacuous (gate frames, a venue refusal,
    a fill and its stream, netting refusals, crashes with same-boot restarts, a host reboot, O2
    and a duplicate all happen and every invariant holds after each step)."""
    machine = DispatchMachine()
    checks: tuple[Callable[[], None], ...] = (
        machine.one_post_per_key_after_tx2_in_write_ahead_order,
        machine.created_rows_are_unsent_and_o2_is_only_theirs,
        machine.frames_end_before_the_cutoff_and_stay_in_their_instance,
        machine.one_live_row_per_instrument,
        machine.the_stream_speaks_only_of_sent_rows_within_their_limits,
    )
    try:
        steps: tuple[Callable[[], None], ...] = (
            lambda: machine.venue_answer_fault(FaultKind.REFUSE_1008.value),
            machine.submit_new,  # 0 BTC: refused by the venue, REJECTED, BTC free again
            machine.submit_late,  # 1 ETH: at its cutoff, never sent, O2
            lambda: machine.crash_at(CrashPoint.CP1),
            machine.submit_new,  # 2 BTC: TX1, crash, same-boot restart, O2 by resume
            lambda: machine.fills(full=True),
            machine.submit_new,  # 3 ETH: filled IOC, UNKNOWN_OUTCOME, ETH owned
            lambda: machine.crash_at(CrashPoint.CP2B),
            machine.submit_new,  # 4 BTC: handed to the venue, crash, same-boot restart
            machine.submit_new,  # 5 ETH: POSITION_CONFLICT
            machine.submit_new,  # 6 BTC: POSITION_CONFLICT
            lambda: machine.restart(reboot=True),
            machine.stream_events,
        )
        for step in steps:
            step()
            for check in checks:
                check()
        machine._submit(0)
        assert {row[1] for row in machine._frames()} == {key_of(0), key_of(3), key_of(4)}
        assert len(machine._posts()) == 3
        assert machine.rig.crash.fired == [CrashPoint.CP1, CrashPoint.CP2B]
        assert (machine.rig.boots, machine.rig.instances) == (2, 4)
        states = [machine.sink.dispatch_state(key_of(n)) for n in range(7)]
        assert states == ["OUTCOME", "NOT_SENT", "NOT_SENT", "SENT", "SENT", None, None]
        assert machine.netting == [key_of(5), key_of(6)]
        assert machine.rig.publisher is not None
        o2 = [key for key, _ in (*machine.o2, *machine.rig.publisher.o2_states)]
        assert o2 == [key_of(1), key_of(2)]
        filled = face_entry(3)
        assert machine.cumulative[filled.client_id] == filled.approved.quantity
        assert machine.rig.venue.positions["fapi", "ETHUSDT"] > 0
    finally:
        machine.teardown()


# --- P5 E12: the protection invariants -----------------------------------------------------------
# A second machine drives the E12 ProtectionDesk over the real ExecEngine system path and the
# SimExchange (e12_support): ticks and time, stop and close faults (GATE_DOWN), a close the venue
# accepts but never books, every close role, a reduction, a coexistence move and verification.
# Invariants, read from the venue and the journal after every step:
# - PI-1 the position never flips and never grows (every protective write reduces);
# - PI-2 every close row is reduce-only and a safety exit;
# - PI-3 at most one whole-position close order of the trade is working on the venue;
# - PI-4 the desk is CLOSING exactly while one whole-position close is in flight;
# - PI-5 no stop is placed once the trade is flat or while its close is in flight;
# - PI-6 one venue POST per close client id (a key's row is never sent twice).
_WHOLE = ("emg", "bkp", "brc", "kfl")
_CLOSE_PURPOSES = (
    DispatchPurpose.EMERGENCY,
    DispatchPurpose.KILL_FLATTEN,
    DispatchPurpose.LIQ_REDUCE,
)
_OPEN_ORDER = frozenset({OrderStatus.NEW, OrderStatus.PARTIALLY_FILLED})


class ProtectionMachine(RuleBasedStateMachine):
    def __init__(self) -> None:
        super().__init__()
        self.rig = filled_rig(facade=True)
        self.entry = self.rig.position().signed_quantity
        self.stops_at_flat: int | None = None
        self.stops_at_closing: int | None = None
        asyncio.run(self.rig.desk.protect(self.rig.binding, self.rig.fills))

    def _stops(self) -> int:
        return len(self.rig.rows(DispatchPurpose.PROTECT_STOP))

    @rule(milliseconds=st.integers(min_value=0, max_value=3000))
    def tick(self, milliseconds: int) -> None:
        self.rig.advance_ms(milliseconds)
        asyncio.run(self.rig.desk.tick())

    @rule(count=st.integers(min_value=1, max_value=3), operation=st.sampled_from(("a", "o")))
    def gate_down(self, count: int, operation: str) -> None:
        name = "submit_algo" if operation == "a" else "submit_order"
        self.rig.faults(*((SimFault.GATE_DOWN, name),) * count)

    @rule(on=st.booleans())
    def unbooked_closes(self, on: bool) -> None:
        facade = self.rig.facade
        assert facade is not None
        if on:
            facade.noop.add("submit_order")
        else:
            facade.noop.discard("submit_order")

    @rule(
        role=st.sampled_from(tuple(role for role in CloseRole if role is not CloseRole.LIQ_REDUCE))
    )
    def close(self, role: CloseRole) -> None:
        asyncio.run(self.rig.desk.emergency(E12_TRADE, role))

    @rule()
    def reduce(self) -> None:
        asyncio.run(
            self.rig.desk.emergency(E12_TRADE, CloseRole.LIQ_REDUCE, fraction=Decimal("0.5"))
        )

    @rule(step=st.integers(min_value=1, max_value=50))
    def move(self, step: int) -> None:
        trigger = self.rig.desk.cover(E12_TRADE).trade.stop.trigger_price + Decimal(step)
        asyncio.run(
            self.rig.desk.move_stop(E12_TRADE, trigger, mark=Decimal("82760.00"), coexistence=True)
        )

    @rule()
    def verify(self) -> None:
        asyncio.run(self.rig.desk.verify(E12_TRADE))

    @invariant()
    def protection_never_raises_risk_and_one_close_flies(self) -> None:
        rig = self.rig
        held = rig.position().signed_quantity
        assert 0 <= held <= self.entry  # PI-1
        for record in rig.rows(*_CLOSE_PURPOSES):
            assert record.reduce_only is True  # PI-2
            assert record.safety_exit is True  # PI-2
        core = rig.venue.cores[rig.binding.trade.key]
        working = [
            row
            for row in core.orders.values()
            if row.request.client_id.startswith(_WHOLE) and row.status in _OPEN_ORDER
        ]
        assert len(working) <= 1  # PI-3
        cover = rig.desk.cover(E12_TRADE)
        assert (cover.status is ProtectionStatus.CLOSING) == (cover.closing is not None)  # PI-4
        if cover.status is ProtectionStatus.FLAT and self.stops_at_flat is None:
            self.stops_at_flat = self._stops()
        if self.stops_at_flat is not None:
            assert self._stops() == self.stops_at_flat  # PI-5
        if cover.closing is not None:
            if self.stops_at_closing is None:
                self.stops_at_closing = self._stops()
            assert self._stops() == self.stops_at_closing  # PI-5
        else:
            self.stops_at_closing = None
        posts = [c for c in rig.calls("submit_order") if c and c.startswith(_WHOLE)]
        executed = [c for c in rig.executed("submit_order") if c and c.startswith(_WHOLE)]
        assert len(set(executed)) == len(executed)  # PI-6
        assert len(posts) >= len(executed)


ProtectionMachine.TestCase.settings = settings(
    max_examples=20, stateful_step_count=10, deadline=None
)
TestProtectionProperties = ProtectionMachine.TestCase


def test_the_protection_machine_reaches_retries_inflight_closes_and_flat() -> None:
    """A fixed walk: the protection invariants are not vacuous (an owed close after GATE_DOWN, a
    close accepted but never booked, KILL while it flies, its next attempt, flat)."""
    machine = ProtectionMachine()
    check = machine.protection_never_raises_risk_and_one_close_flies
    steps: tuple[Callable[[], None], ...] = (
        lambda: machine.gate_down(2, "o"),
        lambda: machine.close(CloseRole.EMERGENCY),
        lambda: machine.unbooked_closes(on=True),
        lambda: machine.tick(0),
        lambda: machine.close(CloseRole.KILL),
        machine.reduce,
        lambda: machine.unbooked_closes(on=False),
        lambda: machine.tick(KEYS.settle_window_ms),
        lambda: machine.tick(0),
    )
    for step in steps:
        step()
        check()
    cover = machine.rig.desk.cover(E12_TRADE)
    assert cover.status is ProtectionStatus.FLAT
    assert machine.rig.position().signed_quantity == 0
    attempts = [r.key.attempt for r in machine.rig.rows(*_CLOSE_PURPOSES)]
    assert attempts == [0, 1, 2, 3]
    assert machine.stops_at_flat == 1
