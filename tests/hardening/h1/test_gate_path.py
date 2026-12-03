"""P5 H1 through gate.write: refused-then-resent, a GUARD.RATE retry racing the original, spares.

Owner document: .cache/p5-design/PLAN.md H1 and its AMENDMENT 5 item ("the duplicate-order
adversary through gate.write: spare-connection reuse, refused-then-resent, a GUARD.RATE retry
racing the original"); si-design PLAN 4.4 (gate.write: a refusal sends zero bytes and writes no
row; no automatic retry; single-use write connections, the spares). Written by an adversary who
did not write the code.

Core side: the real ExecEngine and the REAL BinanceTradeFace (tests/unit/execution/face_support:
FakeBinanceGate is sbox's gate.write in front of the in-memory FakeBinance, whose request log is
the oracle). A refused frame is never handed again under its dispatch key; a GUARD.RATE answer
that belongs to another request id (the reply of a racing retry crossing the original's) never
settles the original as never-sent, so no O2 and no re-send can follow a frame that did leave.

SafeBox side: the real GateWrite pipeline (tests/safebox/gate/fakes) refuses with zero bytes and
no journal row, so write.status answers NEVER_SENT and the resend after the refusal clears leaves
exactly once; the real ``Spares`` hands one pre-opened connection to one write only, also under
twenty threads; a real write ``Connection`` carries one request and is stale afterwards.
"""

import asyncio
import threading
from pathlib import Path
from typing import TYPE_CHECKING, Final, cast

import pytest

from tests.safebox.gate.fakes import (
    BOOT_A,
    FakeClock,
    RecordingDispatcher,
    ReducingGuard,
    make_gate,
    own_id,
    reduce_close,
)
from tests.unit.execution.e11_support import MemoryJournal, sim_clock
from tests.unit.execution.face_support import (
    FaceRig,
    FakeBinanceGate,
    GateAnswerKind,
    face_entry,
    fake_binance,
    request_key,
)
from trader.adapters.base.face_context import BeforeSend, OutcomeObserver
from trader.execution.engine import ExecStatus, ExecutionReport, request_id
from trader_domain.clock import NS_PER_MS
from trader_domain.exec_ids import DispatchKey
from trader_domain.guard_wire import (
    GateOutcome,
    GateOutcomeKind,
    GateRefusal,
    GuardCode,
    RefusalKind,
    WriteRequest,
)
from trader_safebox.codes import GuardCode as SboxCode
from trader_safebox.gate.http import Connection, ConnectionUsedError
from trader_safebox.gate.journal import StatusKind
from trader_safebox.gate.senders import SpareKind, Spares
from trader_safebox.gate.server import Undelivered
from trader_safebox.gate.weight import Drawer
from trader_safebox.wire import FaultPhase, NotReadyReason, Venue
from trader_safebox.wire import GateOutcomeKind as SboxOutcome

if TYPE_CHECKING:
    import ssl

    from trader_safebox.sign import SignedRequest

HANDOFF_NS: Final = 1_000 * NS_PER_MS
RETRY_AFTER_MS: Final = 500
SERIAL_CROSSED: Final = 7301
SERIAL_REFUSED: Final = 7302
HOST: Final = "fapi.binance.com"
THREADS: Final = 20
ORDER_ROW: Final = "BN-UM-ORDER-NEW"
MAX_FILL: Final = 100_000
NS_PER_MS_INT: Final = 1_000_000


def _posts(rig: FaceRig, client_id: str) -> int:
    return sum(1 for row in rig.venue.log if row.method == "POST" and row.client_id == client_id)


def _frames(rig: FaceRig, key: DispatchKey) -> int:
    return sum(1 for frame, _mono in rig.gate.frames if request_key(frame) == key)


# --- core: a GUARD.RATE answer of a racing retry crossing the original's ---------------------


class CrossedRateGate(FakeBinanceGate):
    """The frame leaves and the venue executes it; the answer on the channel is the GUARD.RATE
    refusal of the racing retry (attempt + 1 of the same intent): another request id."""

    async def write(
        self,
        proposed: WriteRequest,
        *,
        send_by_ns: int,
        deadline_ns: int,
        before_send: BeforeSend | None = None,
        on_outcome: OutcomeObserver | None = None,
    ) -> GateOutcome:
        # The base consumes the face's rate permit at the first frame byte, then the venue runs.
        await super().write(
            proposed,
            send_by_ns=send_by_ns,
            deadline_ns=deadline_ns,
            before_send=before_send,
            on_outcome=on_outcome,
        )
        key = request_key(proposed)
        retry = DispatchKey(key.intent_id, key.purpose, key.attempt + 1, key.slice)
        return GateOutcome(
            request_id=request_id(retry),
            outcome=GateOutcomeKind.REFUSED,
            sent=None,
            refusal=GateRefusal(
                code=GuardCode.RATE, kind=RefusalKind.RACE, retry_after_ms=RETRY_AFTER_MS
            ),
            not_ready=None,
            fault_phase=None,
        )


def crossed_rate_refusal_never_settles_the_original() -> None:
    clock = sim_clock()
    rig = FaceRig(clock, fake_binance(clock), MemoryJournal())
    rig.gate = CrossedRateGate(rig.venue, clock, rig.events)
    entry = face_entry(SERIAL_CROSSED)

    async def run() -> tuple[ExecutionReport, list[ExecutionReport]]:
        engine = rig.engine()
        answered = await rig.intake.evaluate(entry.intent, rig.occupancy.occupied(entry.intent))
        assert answered.answer is not None
        first = await engine.submit(entry.intent, deadline_ns=clock.monotonic_ns() + HANDOFF_NS)
        again = await engine.submit(entry.intent, deadline_ns=clock.monotonic_ns() + HANDOFF_NS)
        restarted = rig.engine()
        resumed = list(await restarted.resume())
        late = await restarted.submit(entry.intent, deadline_ns=clock.monotonic_ns() + HANDOFF_NS)
        return first, [again, *resumed, late]

    first, later = asyncio.run(run())
    # The frame left: a foreign refusal is not this request's answer, so the outcome is unknown,
    # the row stays SENT with its cid for reconciliation and its reservation is kept.
    assert (first.status, first.client_id, first.order_state) == (
        ExecStatus.UNKNOWN_OUTCOME,
        entry.client_id,
        None,
    )
    assert rig.sink.dispatch_state(entry.key) == "SENT"
    assert [report.status for report in later] == [
        ExecStatus.DUPLICATE,
        ExecStatus.UNKNOWN_OUTCOME,
        ExecStatus.DUPLICATE,
    ]
    assert rig.publisher is not None
    assert rig.publisher.o2_states == []
    assert _posts(rig, entry.client_id) == 1
    assert _frames(rig, entry.key) == 1


def test_a_guard_rate_answer_of_a_racing_retry_never_settles_the_original() -> None:
    crossed_rate_refusal_never_settles_the_original()


@pytest.mark.parametrize("answer", [GateAnswerKind.REFUSED, GateAnswerKind.NOT_READY])
def test_a_refused_frame_is_never_handed_again_under_its_key(answer: str) -> None:
    clock = sim_clock()
    rig = FaceRig(clock, fake_binance(clock), MemoryJournal())
    entry = face_entry(SERIAL_REFUSED)

    async def run() -> list[ExecutionReport]:
        engine = rig.engine()
        answered = await rig.intake.evaluate(entry.intent, rig.occupancy.occupied(entry.intent))
        assert answered.answer is not None
        rig.gate.fault_next(answer)
        reports = [
            await engine.submit(entry.intent, deadline_ns=clock.monotonic_ns() + HANDOFF_NS)
            for _ in range(3)
        ]
        restarted = rig.engine(reboot=True)
        assert await restarted.resume() == ()  # the refusal was settled, nothing to resume
        reports.append(
            await restarted.submit(entry.intent, deadline_ns=clock.monotonic_ns() + HANDOFF_NS)
        )
        return reports

    first, *again = asyncio.run(run())
    assert first.status not in {ExecStatus.DUPLICATE, ExecStatus.UNKNOWN_OUTCOME}
    assert [report.status for report in again] == [ExecStatus.DUPLICATE] * 3
    assert _frames(rig, entry.key) == 1  # the refused frame, never a second one
    assert _posts(rig, entry.client_id) == 0  # zero bytes reached the venue


# --- sbox: a refusal sends zero bytes and writes no row; its resend leaves once --------------


def _rows(directory: Path) -> int:
    return sum(len(path.read_bytes().splitlines()) for path in directory.glob("*.jsonl"))


def test_a_not_ready_refusal_writes_no_row_and_its_resend_leaves_once(tmp_path: Path) -> None:
    gate = make_gate(
        tmp_path, guard=ReducingGuard(), dispatcher=RecordingDispatcher(is_ready=False)
    )
    request = reduce_close(own_id("cls", 1))
    refused = gate.pipeline.handle(request, role="core")
    assert (refused.outcome, refused.not_ready) == (
        SboxOutcome.NOT_READY,
        NotReadyReason.KEY_MISSING,
    )
    assert gate.dispatcher.sent == []
    assert _rows(tmp_path) == 0
    assert gate.journal.status(request.client_id, BOOT_A).kind is StatusKind.NEVER_SENT
    gate.dispatcher.is_ready = True
    resent = gate.pipeline.handle(request, role="core")
    assert resent.outcome is SboxOutcome.SENT
    assert len(gate.dispatcher.sent) == 1
    assert gate.journal.status(request.client_id, BOOT_A).kind is StatusKind.SENT


def test_a_guard_rate_refusal_writes_no_row_and_its_retry_leaves_once(tmp_path: Path) -> None:
    gate = make_gate(tmp_path, guard=ReducingGuard())
    now_ms = gate.clock.monotonic_ns() // NS_PER_MS_INT
    for _ in range(MAX_FILL):  # core's share of the ORDERS buckets, used up
        code, _retry = gate.rates.check(
            ORDER_ROW, 1, drawer=Drawer.CORE, risk_increasing=False, now_ms=now_ms
        )
        if code is not None:
            break
        gate.rates.charge(ORDER_ROW, 1, drawer=Drawer.CORE, now_ms=now_ms)
    request = reduce_close(own_id("cls", 2))
    refused = gate.pipeline.handle(request, role="core")
    assert refused.outcome is SboxOutcome.REFUSED
    assert refused.refusal is not None
    assert refused.refusal.code is SboxCode.RATE
    retry_after = refused.refusal.retry_after_ms
    assert retry_after is not None
    assert retry_after > 0
    assert gate.dispatcher.sent == []
    assert _rows(tmp_path) == 0
    assert gate.journal.status(request.client_id, BOOT_A).kind is StatusKind.NEVER_SENT
    gate.clock.advance(retry_after * NS_PER_MS_INT)
    retried = gate.pipeline.handle(request, role="core")
    assert retried.outcome is SboxOutcome.SENT
    assert len(gate.dispatcher.sent) == 1


# --- sbox: spare-connection reuse ------------------------------------------------------------


class FakeConnection:
    """A pre-opened connection that never carried a request (no socket)."""

    def __init__(self, opened_ns: int) -> None:
        self.opened_ns = opened_ns
        self.closed = False

    def stale(self) -> bool:
        return False

    def close(self) -> None:
        self.closed = True


class CountingOpener:
    def __init__(self, clock: FakeClock) -> None:
        self.clock = clock
        self.opened: list[FakeConnection] = []
        self._lock = threading.Lock()

    def open(self, venue: Venue, host: str) -> Connection:
        assert (venue, host) == (Venue.BINANCE, HOST)
        connection = FakeConnection(self.clock.monotonic_ns())
        with self._lock:
            self.opened.append(connection)
        return cast("Connection", connection)


def spare_is_handed_to_one_write_only() -> None:
    clock = FakeClock()
    spares = Spares(CountingOpener(clock), hosts=((Venue.BINANCE, HOST),), clock=clock)
    for kind in SpareKind:
        spares._open((HOST, kind))  # the two pre-opened spares, synchronously
    assert all(spares.ready(HOST, kind) for kind in SpareKind)
    taken: list[Connection] = []
    lock = threading.Lock()
    barrier = threading.Barrier(THREADS)

    def write(index: int) -> None:
        barrier.wait()
        connection = spares.take(HOST, protect=index % 2 == 0)
        if connection is not None:
            with lock:
                taken.append(connection)

    workers = [threading.Thread(target=write, args=(index,)) for index in range(THREADS)]
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join()
    spares.stop()
    assert len(taken) >= len(SpareKind)
    assert len({id(connection) for connection in taken}) == len(taken)


def test_a_spare_connection_is_handed_to_one_write_only() -> None:
    spare_is_handed_to_one_write_only()


class FakeTls:
    def __init__(self) -> None:
        self.closed = 0

    def close(self) -> None:
        self.closed += 1


def write_connection_carries_one_request() -> None:
    tls = FakeTls()
    connection = Connection(Venue.BINANCE, HOST, cast("ssl.SSLSocket", tls), 0)
    not_signed = cast("SignedRequest", object())
    first = connection.exchange(not_signed, timeout_s=1.0, body_cap=1_024)
    assert isinstance(first, Undelivered)
    assert first.phase is FaultPhase.CONNECT
    assert connection.carried
    assert tls.closed == 1
    reused = False
    try:
        connection.exchange(not_signed, timeout_s=1.0, body_cap=1_024)
    except ConnectionUsedError:
        reused = True
    assert reused  # a second request on the same connection is refused before any byte
    assert connection.stale()  # and the carried connection is never offered as a spare


def test_a_write_connection_carries_one_request_only() -> None:
    write_connection_carries_one_request()
