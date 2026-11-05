"""P5 H1 crashes: every crash point x every response fault x QUERY_LAG, a lost commit, TWAP.

Owner document: .cache/p5-design/PLAN.md H1 ("every crash point crossed with every response fault
and QUERY_LAG {0, 3 s, 12 s, 90 s as the residual example}"; "a lost commit plus deterministic-id
recomputation (N13)"; "TWAP crash; failover"). Written by an adversary who did not write the code.

The real ExecEngine, dispatcher and E2 publisher over the E10 SimExchange (its request log is the
oracle) and the in-memory sink; the crash points are e11_support's (CP-1 TX1 committed, CP-2a TX2
committed and no byte, CP-2b the venue took it and the answer is unread, CP-3 the answer read and
not committed, CP-C committed and not reported). A crash is a NEW engine instance over the same
sink, with the kernel boot kept (a supervisor restart) or changed (a host reboot).

QUERY_LAG is the exchange's query path lagging its matching engine: for ``lag`` seconds after the
crash an order is answered not found (-2013) by id (support.LaggedReads: a time window, which the
SimExchange's own QUERY_LAG fault, one scripted answer to one read, cannot express). The
failover's resolution (trader.execution.tools.FailoverResolver: "query, never re-send") reads
through it at half the lag and after it; then time runs past the stored acceptance horizon and the
intent is submitted again. Nothing may send a second time under the cid, and a not-found answer
may never turn a SENT row into a re-send or an O2. Limits (REPORT.md): FailoverResolver has no
caller in src yet, so the lag checks the tool's contract only and the engine's resume never sees
it; Recon's ABSENT/quarantine decision under a lag (the 90 s case included) is pinned by RC-FT30
(tests/unit/recon/test_recon.py).

A lost commit (N13) is the sink losing every row while the venue keeps the order: the restarted
engine recomputes the SAME deterministic client id, so the venue's own uniqueness rule (-4116,
closed ids not reusable) and N13's by-id query both find the first order; a second exposure for
the intent never executes. The reconciliation hold of N13 (no dispatch on the symbol until the
candidate ids are read) is Recon's and is pinned by tests/unit/recon/test_recon.py; this rig has
no Recon, so the engine's second POST under the same cid is the last line here. That second POST
is pinned (2 today): Binance documents client-id uniqueness among OPEN orders only (BX-DC-03,
BX-PROBE-02: RV), so the E17 composition with the N13 hold must bring it to 1.

TWAP: a crash after every slice (the restart never re-sends nor re-slices), and the live engine
that admitted the schedule (its reservation held) asked to dispatch an already stored slice key
again: DUPLICATE, no new venue submit, no new TX1.
"""

import asyncio
from typing import TYPE_CHECKING, Final, cast

import pytest

from tests.hardening.h1.support import LaggedReads, exposures, posts, sim_rig
from tests.unit.execution.e11_support import (
    CrashPoint,
    MemoryJournal,
    SimRig,
    SimulatedCrash,
    sim_entry,
)
from tests.unit.execution.test_execution_tools import (
    HANDOFF,
    Clocked,
    CrashAt,
    ToolRig,
    Twap,
    answered,
    executed,
    twap_case,
    twap_submit,
)
from tests.unit.execution.test_execution_tools import rig as tool_rig_of
from trader.adapters.binance.trade_endpoints import WRITE_TABLE
from trader.adapters.sim.scripts import Fault, FaultKind, FaultScript
from trader.execution import tools
from trader.execution.engine import (
    ExecEngine,
    ExecEngineError,
    ExecJournal,
    ExecStatus,
    ExecutionReport,
)
from trader.execution.tools import FailoverAction, FailoverResolver, failover_action
from trader_domain.clock import NS_PER_S
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_journal import DispatchRecord
from trader_domain.exec_plan import TwapSlice
from trader_domain.guard_wire import GuardCode
from trader_domain.outcomes import OutcomeClass
from trader_domain.risk_intent import TradeIntent
from trader_domain.risk_verdict import ApprovedOrderIntent

if TYPE_CHECKING:
    from trader_domain.venue_ports import VenueReads

RETRY_AFTER_MS: Final = 500
RETRY_AFTER_S: Final = 3
RESUBMITS: Final = 3
PAST_HORIZON_S: Final = 120
"""Past every stored acceptance horizon of the rig (handoff 1 s + 6 + 3 + 0.5 + 1 s)."""
LAGS_S: Final = (0, 3, 12, 90)
SERIAL_MATRIX: Final = 7201
SERIAL_LOST_COMMIT: Final = 7202
SERIAL_TWAP: Final = 7210
SERIAL_TWAP_LIVE: Final = 7220
LOST_COMMIT_POSTS_TODAY: Final = 2
"""The original POST and the restarted engine's resend under the same cid (refused -4116 by the
sim); E17's N13 hold must bring this to 1."""
TWAP_SLICES: Final = 6


def _fault(kind: FaultKind, value: int = 0, code: GuardCode | None = None) -> Fault:
    return Fault(kind, "submit_order", value, code)


# Every answer a submit can meet, venue-side (RC 9.1, before or after execution) and gate-side
# (AMENDMENT 5: a GUARD.RATE race refusal with its retry, a categorical refusal, sbox down,
# NOT_READY clock, the write fault of an unknown outcome).
FAULTS: Final[dict[str, Fault | None]] = {
    "none": None,
    "drop-response": _fault(FaultKind.DROP_RESPONSE),
    "http-503-unknown": _fault(FaultKind.HTTP_503_UNKNOWN),
    "http-408": _fault(FaultKind.HTTP_408),
    "error-1006": _fault(FaultKind.ERROR_1006),
    "error-1007": _fault(FaultKind.ERROR_1007),
    "write-unknown": _fault(FaultKind.WRITE_UNKNOWN),
    "refuse-503": _fault(FaultKind.REFUSE_503),
    "refuse-1008": _fault(FaultKind.REFUSE_1008),
    "refuse-1001": _fault(FaultKind.REFUSE_1001),
    "connect-fail": _fault(FaultKind.CONNECT_FAIL),
    "rate-429": _fault(FaultKind.RATE_429, RETRY_AFTER_S),
    "ban-418": _fault(FaultKind.BAN_418, RETRY_AFTER_S),
    "clock-skew": _fault(FaultKind.CLOCK_SKEW),
    "symbol-restrict": _fault(FaultKind.SYMBOL_RESTRICT),
    "permission-flip": _fault(FaultKind.PERMISSION_FLIP),
    "guard-rate": _fault(FaultKind.GATE_REFUSED, RETRY_AFTER_MS, GuardCode.RATE),
    "guard-allowlist": _fault(FaultKind.GATE_REFUSED, 0, GuardCode.ALLOWLIST),
    "gate-down": _fault(FaultKind.GATE_DOWN),
    "not-ready-clock": _fault(FaultKind.NOT_READY_CLOCK),
}


def key_of(intent: TradeIntent) -> DispatchKey:
    return DispatchKey(intent.intent_id, DispatchPurpose.PRIMARY, 0, 0)


async def _venue_has(rig: SimRig, record: DispatchRecord) -> bool:
    assert record.client_id is not None
    found = await rig.venue.order_by_client_id(
        record.instrument, record.client_id, deadline_ns=rig.clock.monotonic_ns() + NS_PER_S
    )
    return found.outcome.outcome_class is OutcomeClass.ACCEPTED


async def _failover(rig: SimRig, key: DispatchKey, lag_s: int) -> None:
    """The failover's resolution of one row under QUERY_LAG: a query by id, never a send."""
    journal = cast("ExecJournal", rig.sink)
    record = rig.sink.record(key)
    assert record is not None
    state = rig.sink.dispatch_state(key)
    lagged = LaggedReads(rig.venue, rig.clock.monotonic_ns() + lag_s * NS_PER_S)
    resolver = FailoverResolver(journal=journal, reads=cast("VenueReads", lagged), clock=rig.clock)
    # A new (spare) connection never carries a client id that already has a row.
    assert resolver.may_carry(key) is False
    assert resolver.may_carry(DispatchKey(key.intent_id, key.purpose, key.attempt + 1, 0))
    expected = FailoverAction.QUERY if state == "SENT" else FailoverAction.SETTLED
    assert failover_action(state) is expected
    writes = len(rig.venue.log)
    if lag_s:
        rig.clock.advance_ns(lag_s * NS_PER_S // 2)
        inside = await resolver.resolve(key, deadline_ns=rig.clock.monotonic_ns() + NS_PER_S)
        assert inside is None  # not found inside the lag is never ABSENT nor a re-send
        rig.clock.advance_ns(lag_s * NS_PER_S - lag_s * NS_PER_S // 2)
    resolved = await resolver.resolve(key, deadline_ns=rig.clock.monotonic_ns() + NS_PER_S)
    if state == "SENT":
        assert (resolved is not None) == await _venue_has(rig, record)
        if resolved is not None:
            assert resolved.client_id == record.client_id
    else:
        assert resolved is None
    assert rig.sink.dispatch_state(key) == state  # resolution reads; the OMS settles later
    assert len(rig.venue.log) == writes


def crash_fault_lag(point: CrashPoint, fault: str, lag_s: int, *, reboot: bool) -> bool:
    """One cell of the matrix; every invariant is asserted on the venue's request log. True when
    the injected crash fired (a cell whose path never crosses its point runs without a crash)."""
    rig = sim_rig()
    chosen = FAULTS[fault]
    rig.venue.faults = FaultScript(() if chosen is None else (chosen,))
    rig.crash.point = point
    intent = sim_entry(SERIAL_MATRIX)[0]
    key = key_of(intent)
    o2: list[tuple[DispatchKey, str | None]] = []

    async def first(engine: ExecEngine) -> None:
        answered_intent = await rig.intake.evaluate(intent, rig.occupancy.occupied(intent))
        assert answered_intent.answer is not None
        try:
            await engine.submit(intent, deadline_ns=rig.deadline())
        except SimulatedCrash:
            assert rig.crash.fired == [point]

    def collect() -> None:
        assert rig.publisher is not None
        o2.extend(rig.publisher.o2_states)

    asyncio.run(first(rig.engine()))
    collect()
    rig.crash.point = None  # the dead process cannot crash again; the restart is clean
    record = rig.sink.record(key)
    assert record is not None  # TX1 precedes every crash point
    cid = record.client_id
    sent = posts(rig.venue, cid)
    assert sent <= 1
    before = rig.sink.dispatch_state(key)
    rig.clock.advance_ns(NS_PER_S)  # the restart takes a moment

    expected = {
        "CREATED": [(ExecStatus.NOT_SENT, cid)],
        "SENT": [(ExecStatus.UNKNOWN_OUTCOME, cid)],
    }.get(str(before), [])

    async def after(engine: ExecEngine) -> list[ExecutionReport | BaseException]:
        resumed = await engine.resume()
        # O2 for a row that never left CREATED; a SENT row stays for reconciliation; a settled
        # row is never touched.
        assert [(item.status, item.client_id) for item in resumed] == expected
        await _failover(rig, key, lag_s)
        again = [
            asyncio.create_task(engine.submit(intent, deadline_ns=rig.deadline()))
            for _ in range(RESUBMITS)
        ]
        results = list(await asyncio.gather(*again, return_exceptions=True))
        rig.clock.advance_ns(PAST_HORIZON_S * NS_PER_S)
        late = await engine.submit(intent, deadline_ns=rig.deadline())
        return [*results, late]

    reports = asyncio.run(after(rig.engine(reboot=reboot)))
    collect()
    assert all(type(item) is ExecutionReport for item in reports), reports
    assert all(
        type(item) is ExecutionReport and item.status is ExecStatus.DUPLICATE for item in reports
    )
    stored = rig.sink.record(key)
    assert stored is not None
    assert stored.client_id == cid  # the restart never re-derived another id
    assert posts(rig.venue, cid) == sent  # never a second POST under the cid
    assert len(rig.venue.log) == sent  # nor under another one
    assert exposures(rig.venue, key) <= 1
    # O2 (never sent: REJECTED, reservation released) only ever ran on a CREATED row.
    assert all(state == "CREATED" for _key, state in o2)
    assert rig.sink.dispatch_state(key) != "CREATED"
    return rig.crash.fired == [point]


@pytest.mark.parametrize("fault", sorted(FAULTS))
@pytest.mark.parametrize("point", list(CrashPoint), ids=[item.value for item in CrashPoint])
def test_every_crash_point_with_every_fault_and_query_lag_posts_at_most_once(
    point: CrashPoint, fault: str
) -> None:
    for lag_s in LAGS_S:
        for reboot in (False, True):
            crash_fault_lag(point, fault, lag_s, reboot=reboot)


REACHED_WITHOUT_FAULT: Final = frozenset({CrashPoint.CP1, CrashPoint.CP2A, CrashPoint.CP2B})
"""The points a fault-free entry crosses. The liquid sim fills the IOC entry, and a filled answer
stays SENT for the OMS (no acknowledge, no outcome), so CP-3 and CP-C fire only on the paths of
faults that end in a settled answer."""


@pytest.mark.parametrize("point", list(CrashPoint), ids=[item.value for item in CrashPoint])
def test_every_crash_point_fires_in_its_matrix_row(point: CrashPoint) -> None:
    """A seam that stopped firing would turn its whole row into no-crash runs."""
    fired = [fault for fault in sorted(FAULTS) if crash_fault_lag(point, fault, 0, reboot=False)]
    assert fired, point
    if point in REACHED_WITHOUT_FAULT:
        assert "none" in fired


# --- a lost commit and the deterministic id (N13) ----------------------------------------


def lost_commit_recomputes_the_same_id() -> None:
    """The order executed, then the sink lost every row (a lying flush or an old backup) and the
    in-memory intake died with the process. The same intent comes again after the restart."""
    first = sim_rig()
    intent = sim_entry(SERIAL_LOST_COMMIT)[0]
    key = key_of(intent)

    async def submit(rig: SimRig) -> ExecutionReport:
        engine = rig.engine()
        assert await engine.resume() == ()
        answered_intent = await rig.intake.evaluate(intent, rig.occupancy.occupied(intent))
        assert answered_intent.answer is not None
        return await engine.submit(intent, deadline_ns=rig.deadline())

    report = asyncio.run(submit(first))
    assert report.status is not ExecStatus.REFUSED
    original = first.sink.record(key)
    assert original is not None
    assert original.client_id is not None
    assert exposures(first.venue, key) == 1
    # The lost commit: an empty sink over the SAME venue (the exchange kept the order).
    restarted = SimRig(first.clock, first.venue, MemoryJournal(), WRITE_TABLE)
    restarted.boots = first.boots
    first.clock.advance_ns(NS_PER_S)
    # N13 premise: the recomputed candidate id is the stored one, and a read by it finds the order.
    asyncio.run(submit(restarted))
    recomputed = restarted.sink.record(key)
    assert recomputed is not None
    assert recomputed.client_id == original.client_id
    found = asyncio.run(
        first.venue.order_by_client_id(
            original.instrument,
            original.client_id,
            deadline_ns=first.clock.monotonic_ns() + NS_PER_S,
        )
    )
    assert found.outcome.outcome_class is OutcomeClass.ACCEPTED
    # Every write for the intent carried the one id; only one ever executed.
    assert {call.client_id for call in first.venue.log} == {original.client_id}
    assert exposures(first.venue, key) == 1
    # Two POSTs under one cid TODAY: the engine alone resends after a lost commit, and only the
    # sim's -4116 (closed ids never reusable) stops the second exposure. Binance documents
    # uniqueness among OPEN orders only (BX-DC-03, BX-PROBE-02: RV). E17's composition with the
    # N13 reconciliation hold (no dispatch until Recon read the candidate ids) must bring this to
    # 1; this pin then fails on purpose and is updated with E17 (open item in REPORT.md).
    assert posts(first.venue, original.client_id) == LOST_COMMIT_POSTS_TODAY


def test_a_lost_commit_recomputes_the_same_client_id_and_never_executes_twice() -> None:
    lost_commit_recomputes_the_same_id()


# --- TWAP: a crash after every slice ------------------------------------------------------


def _slice_status(
    engine: ExecEngine, approved: ApprovedOrderIntent, key: DispatchKey, deadline_ns: int
) -> ExecStatus | str:
    """dispatch_slice of a slice key: its status, or the engine's refusal code when it raised."""
    try:
        report = asyncio.run(
            engine.dispatch_slice(approved, key, approved.quantity, deadline_ns=deadline_ns)
        )
    except ExecEngineError as error:
        return str(error)
    return report.status


def twap_crash_after_slice(at: int) -> None:
    """CP-T after slice ``at`` (1-based) executed: the restart never re-sends, never re-slices."""
    serial = SERIAL_TWAP + at
    tool_rig = tool_rig_of()
    approved, slices = twap_case(serial, tool_rig)
    assert len(slices) == TWAP_SLICES
    crashed = False
    try:
        twap_submit(tool_rig, serial, writes=CrashAt(tool_rig.capture, at))
    except SimulatedCrash:
        crashed = True
    assert crashed
    sent = tool_rig.submits()
    assert len(sent) == len(set(sent)) == at  # one POST per slice key, each its own cid
    intent, answer = answered(serial)
    restarted = tool_rig.engine(intent, answer, twap=Twap())
    asyncio.run(restarted.resume())
    deadline = tool_rig.clock.monotonic_ns() + HANDOFF
    again = asyncio.run(restarted.submit(intent, deadline_ns=deadline))
    assert again.status is ExecStatus.DUPLICATE  # the stored slice 0 makes it a duplicate
    # Every later slice key the dead run stored (slice 0 is the submit's own key, above).
    for item in slices[1:at]:
        assert _slice_status(restarted, approved, item.key, deadline) is ExecStatus.DUPLICATE
    if at < TWAP_SLICES:
        # A slice the dead run never stored: no instance that did not admit it may send it.
        fresh = tool_rig.engine(intent, answer, twap=Twap())
        refused = _slice_status(fresh, approved, slices[at].key, deadline)
        assert refused == "EXEC_SLICE_NOT_ADMITTED"
    assert tool_rig.submits() == sent
    assert executed(tool_rig) <= approved.quantity


@pytest.mark.parametrize("at", range(1, TWAP_SLICES + 1))
def test_a_twap_crash_after_every_slice_never_resends_or_reslices(at: int) -> None:
    twap_crash_after_slice(at)


# --- TWAP: the live engine asked to dispatch a stored slice key again ----------------------


class Redispatch(Clocked):
    """The live run's interval wait: before slice n (n >= 2) the SAME engine, which admitted the
    schedule and still holds its reservation, is asked to dispatch slice n-1 again under its
    stored key. Each answer (a status, or what the engine raised) is kept, with whether the
    venue's submits, the key's TX1 events and its stored row all stayed unchanged."""

    def __init__(
        self, tool_rig: ToolRig, approved: ApprovedOrderIntent, slices: tuple[TwapSlice, ...]
    ) -> None:
        super().__init__(tool_rig.clock)
        self.tool_rig, self.approved, self.slices = tool_rig, approved, slices
        self.engine: ExecEngine | None = None
        self.answers: list[ExecStatus | BaseException] = []
        self.unchanged: list[bool] = []

    async def until(self, mono_ns: int) -> None:
        await super().until(mono_ns)
        stored = self.slices[self.calls - 1]  # wait n precedes slice n: slice n-1 is stored
        if stored.key.slice < 1:
            return  # slice 0 is the submit's own key, never a dispatch_slice key
        assert self.engine is not None
        tool_rig = self.tool_rig
        record = tool_rig.sink.record(stored.key)
        assert record is not None
        assert record.quantity is not None
        submits = tool_rig.submits()
        tx1 = tool_rig.events.of(stored.key).count("TX1")
        (answer,) = await asyncio.gather(
            self.engine.dispatch_slice(
                self.approved,
                stored.key,
                record.quantity,
                deadline_ns=tool_rig.clock.monotonic_ns() + HANDOFF,
            ),
            return_exceptions=True,
        )
        self.answers.append(answer.status if isinstance(answer, ExecutionReport) else answer)
        self.unchanged.append(
            tool_rig.submits() == submits
            and tool_rig.events.of(stored.key).count("TX1") == tx1
            and tool_rig.sink.record(stored.key) == record
        )


async def _submitted(
    engine: ExecEngine, intent: TradeIntent, tool_rig: ToolRig
) -> ExecutionReport | BaseException:
    """The submit's report, or what it raised (a mutant may raise instead of answering)."""
    deadline = tool_rig.clock.monotonic_ns() + HANDOFF
    (report,) = await asyncio.gather(
        engine.submit(intent, deadline_ns=deadline), return_exceptions=True
    )
    return report


def twap_live_engine_redispatches_a_stored_slice() -> None:
    """The engine that admitted the TWAP, reservation held, never sends a stored slice key twice:
    only its stored-row duplicate check stands between the re-dispatch and a second TX1/POST."""
    tool_rig = tool_rig_of()
    approved, slices = twap_case(SERIAL_TWAP_LIVE, tool_rig)
    assert len(slices) == TWAP_SLICES
    redispatch = Redispatch(tool_rig, approved, slices)
    twap = Twap(waiter=redispatch)
    intent, answer = answered(SERIAL_TWAP_LIVE)
    engine = tool_rig.engine(intent, answer, twap=twap)
    redispatch.engine = engine
    report = asyncio.run(_submitted(engine, intent, tool_rig))
    assert type(report) is ExecutionReport, report
    # Slices 1..4 were each re-dispatched while the run held its reservation (slice 5 is last).
    assert redispatch.answers == [ExecStatus.DUPLICATE] * (TWAP_SLICES - 2)
    assert redispatch.unchanged == [True] * (TWAP_SLICES - 2)
    assert twap.run.end is tools.TwapEnd.COMPLETED
    sent = tool_rig.submits()
    assert len(sent) == len(set(sent)) == TWAP_SLICES  # one POST per slice key, each its own cid
    assert [request.dispatch_key for request in tool_rig.capture.requests] == [
        item.key for item in slices
    ]
    assert all(tool_rig.events.of(item.key).count("TX1") == 1 for item in slices)
    assert executed(tool_rig) <= approved.quantity


def test_the_live_twap_engine_never_dispatches_a_stored_slice_key_twice() -> None:
    twap_live_engine_redispatches_a_stored_slice()
