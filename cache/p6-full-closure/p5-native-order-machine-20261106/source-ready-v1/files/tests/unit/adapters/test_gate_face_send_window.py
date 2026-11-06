"""PR52 merge: the Bybit/OKX gate face core writes the frame only before the stored send cutoff.

P5 section 6 T3 and AMENDMENT 5: the gate may sign up to its write timeout after it receives the
frame, so the shared ``DispatchContext`` (trader/adapters/base/face_context.py) carries
``send_by_ns``, the dispatcher's ``send_window`` cutoff of the stored row. Every face bounds its
remaining preflight and the frame write by it and waits for the reply until the caller's
deadline, exactly as the Binance face does. Both faces share the core
(trader/adapters/base/gate_face.py), so each case runs on Bybit and OKX.
"""

import asyncio
from dataclasses import replace
from typing import Final

import pytest

from tests.unit.adapters.gate_face_support import BYBIT, DEADLINE, OKX, SEND_BY, Rig, reduce, rig
from trader.adapters.bybit import trade_endpoints as bybit_endpoints
from trader.adapters.bybit.trade_face import BybitTradeFace
from trader.adapters.okx import trade_endpoints as okx_endpoints
from trader.adapters.okx.trade_face import OkxTradeFace
from trader_domain.contract_family import ContractVenue
from trader_domain.outcomes import OutcomeClass
from trader_domain.venue_models import VenueResult
from trader_domain.venue_write_binding import WriteOperation

FACES: Final = {
    BYBIT: (BybitTradeFace, bybit_endpoints.WRITE_TABLE),
    OKX: (OkxTradeFace, okx_endpoints.WRITE_TABLE),
}


def make(segment: ContractVenue) -> Rig:
    face_type, rows = FACES[segment]
    return rig(face_type, rows, segment, WriteOperation.ORDER_NEW, reduce(segment))


def send(data: Rig, segment: ContractVenue, deadline_ns: int) -> VenueResult[object]:
    face = data.face
    assert isinstance(face, (BybitTradeFace, OkxTradeFace))
    return asyncio.run(face.submit_order(data.token, reduce(segment), deadline_ns=deadline_ns))


@pytest.mark.parametrize("segment", [BYBIT, OKX])
def test_the_frame_write_ends_at_the_stored_cutoff_and_the_reply_at_the_deadline(
    segment: ContractVenue,
) -> None:
    data = make(segment)
    assert send(data, segment, DEADLINE).outcome.outcome_class is OutcomeClass.ACCEPTED
    assert data.gate.deadlines == [(SEND_BY, DEADLINE)]


@pytest.mark.parametrize("segment", [BYBIT, OKX])
def test_an_earlier_caller_deadline_is_also_the_frame_write_deadline(
    segment: ContractVenue,
) -> None:
    data = make(segment)
    early = SEND_BY - 1
    assert send(data, segment, early).outcome.outcome_class is OutcomeClass.ACCEPTED
    assert data.gate.deadlines == [(early, early)]


@pytest.mark.parametrize("segment", [BYBIT, OKX])
def test_a_passed_send_cutoff_sends_nothing_even_before_the_reply_deadline(
    segment: ContractVenue,
) -> None:
    data = make(segment)
    data.clock.advance_ns(SEND_BY)
    result = send(data, segment, DEADLINE)
    assert result.outcome.outcome_class is OutcomeClass.NOT_SENT
    assert result.snapshot is None
    assert data.gate.calls == []
    assert data.lanes.calls == []


@pytest.mark.parametrize("segment", [BYBIT, OKX])
@pytest.mark.parametrize("cutoff", [0, -1, True, None, float(SEND_BY)])
def test_a_context_without_a_valid_send_cutoff_is_refused_before_rpc(
    segment: ContractVenue, cutoff: object
) -> None:
    data = make(segment)
    stored = data.contexts.value
    assert stored is not None
    data.contexts.value = replace(stored, send_by_ns=cutoff)  # type: ignore[arg-type]
    result = send(data, segment, DEADLINE)
    assert result.outcome.outcome_class is OutcomeClass.NOT_SENT
    assert data.gate.calls == []


# Explicitly invoked by a separately reviewed Root-only driver, never ordinary pytest.
# This peer is a closed DATA fixture, not a SafeBox Guard/signing/factory producer.
_ROOT_NATIVE_GATE_CASES = ("ack", "terminal_late", "unknown_hold", "foreign", "corrupt")
_ROOT_NATIVE_PEER = r"""import ctypes, hashlib, json, os, socket, struct, sys
from pathlib import Path

size, expected_hash, sign_ts, case = int(sys.argv[1]), sys.argv[2], int(sys.argv[3]), sys.argv[4]
assert case in ("ack", "terminal_late", "unknown_hold", "foreign", "corrupt")
assert os.getuid() == os.geteuid() == 0 and 0 < size <= 65536
libc = ctypes.CDLL(None, use_errno=True)
libc.prctl.argtypes = [ctypes.c_int, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong]
libc.prctl.restype = ctypes.c_int
for capability in range(int(Path("/proc/sys/kernel/cap_last_cap").read_text(encoding="ascii")) + 1):
    assert libc.prctl(24, capability, 0, 0, 0) == 0
assert libc.prctl(38, 1, 0, 0, 0) == 0
os.setgroups([])
os.setresgid(1010, 1010, 1010)
os.setresuid(1010, 1010, 1010)
assert os.getuid() == os.geteuid() == os.getgid() == os.getegid() == 1010
assert os.getgroups() == []
status = dict(
    line.split(":", 1)
    for line in Path("/proc/self/status").read_text(encoding="ascii").splitlines()
    if ":" in line
)
assert int(status["CapEff"].strip(), 16) == int(status["CapBnd"].strip(), 16) == 0
assert status["NoNewPrivs"].strip() == "1"
server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
server.settimeout(3)
try:
    server.bind("/run/trader-sbox/sbox.sock")
    os.chmod("/run/trader-sbox/sbox.sock", 0o600)
    server.listen(1)
    print("NATIVE_UID1010_READY", flush=True)
    connection, _ = server.accept()
    with connection:
        connection.settimeout(3)
        peer_pid, peer_uid, _ = struct.unpack(
            "=iII",
            connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("=iII")),
        )
        assert peer_pid > 0 and peer_uid == 0

        def exact(count):
            result = b""
            while len(result) < count:
                part = connection.recv(count - len(result))
                assert part
                result += part
            return result

        assert struct.unpack("!I", exact(4))[0] == size
        frame = exact(size)
        assert hashlib.sha256(frame).hexdigest() == expected_hash
        parsed = json.loads(frame)
        assert (
            set(parsed) == {"v", "verb", "payload"}
            and parsed["v"] == 1
            and parsed["verb"] == "gate.write"
        )
        print("NATIVE_FRAME_CAPTURED", flush=True)
        assert sys.stdin.buffer.read(1) == b"R"
        payload = {
            "request_id": parsed["payload"]["request_id"],
            "outcome": "SENT",
            "sent": {
                "status": 200,
                "rate_headers": {},
                "body": '{"orderId":1000001}',
                "sign_ts": sign_ts,
            },
            "refusal": None,
            "not_ready": None,
            "fault_phase": None,
        }
        if case == "foreign":
            payload["request_id"] = "FOREIGN_PUBLIC_DATA_ID"
        if case == "corrupt":
            payload["sent"]["sign_ts"] = True
        reply = json.dumps(
            {"v": 1, "verb": "gate.write", "payload": payload},
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
        ).encode("ascii")
        connection.sendall(struct.pack("!I", len(reply)) + reply)
        assert connection.recv(1) == b""
        print("NATIVE_EOF_OBSERVED", flush=True)
finally:
    server.close()
"""


async def _root_native_gate_data_case(scratch: object, case: str) -> dict[str, object]:  # noqa: C901, PLR0912, PLR0915 -- Keep actual native peer, SAME transaction and unconditional physical cleanup together.
    import hashlib  # noqa: PLC0415 -- Root-only fixture; no product import/capability added.
    import os  # noqa: PLC0415
    import stat  # noqa: PLC0415
    import sys  # noqa: PLC0415
    from functools import partial  # noqa: PLC0415
    from pathlib import Path  # noqa: PLC0415
    from tempfile import TemporaryDirectory  # noqa: PLC0415

    from tests.unit.execution.test_engine import DEADLINE as ENTRY_DEADLINE  # noqa: PLC0415
    from tests.unit.execution.test_engine import START_MONO  # noqa: PLC0415
    from tests.unit.execution.test_journal_model import make_key  # noqa: PLC0415
    from tests.unit.execution.test_order_table import native  # noqa: PLC0415
    from tests.unit.service.test_app import settings_at  # noqa: PLC0415
    from tests.unit.service.test_order_records import compose_records, snapshot  # noqa: PLC0415
    from tests.unit.store.test_order_machine import native_machine_risk  # noqa: PLC0415
    from tests.unit.transport.test_sbox_client import ProfileData, _admission  # noqa: PLC0415
    from trader.adapters.base.sbox_client import (  # noqa: PLC0415
        ChannelLimits,
        ChannelProfile,
        ImagePeerPin,
        PeerMode,
        SignedVenueClient,
        request_frame,
    )
    from trader.adapters.binance.trade_endpoints import row_for  # noqa: PLC0415
    from trader.execution.dispatch import DispatchObservation, DispatchStage, dispatch, send_window  # noqa: PLC0415
    from trader.execution.engine import ExecStatus, _Stored  # noqa: PLC0415
    from trader.execution.intake import OccupiedInstruments  # noqa: PLC0415
    from trader.store.repos.order_machine import decode_order  # noqa: PLC0415
    from trader_domain.clock import ManualClock  # noqa: PLC0415
    from trader_domain.exchange_models import OrderStatus  # noqa: PLC0415
    from trader_domain.exec_machine import EvidenceSource, OrderEvidence, OrderState  # noqa: PLC0415
    from trader_domain.guard_wire import GateOrigin, WriteRequest, decode  # noqa: PLC0415
    from trader_domain.outcomes import ClassifiedWriteOutcome  # noqa: PLC0415
    from trader_domain.risk_intent import parse_intent_json  # noqa: PLC0415
    from trader_domain.risk_records import canonical_json, plain_object  # noqa: PLC0415
    from trader_domain.venue_models import VenueResult  # noqa: PLC0415

    assert sys.platform == "linux"
    assert os.getuid() == os.geteuid() == 0
    assert os.getpid() > 0
    assert case in _ROOT_NATIVE_GATE_CASES
    child: asyncio.subprocess.Process | None = None
    writing: asyncio.Task[object] | None = None
    child_output: bytes = b""
    result: dict[str, object] = {}

    def prepare_directory() -> tuple[Path, tuple[int, int]]:
        assert isinstance(scratch, Path)
        scratch_stat = scratch.lstat()
        assert stat.S_ISDIR(scratch_stat.st_mode)
        assert scratch_stat.st_uid == 0
        assert stat.S_IMODE(scratch_stat.st_mode) == 0o700
        socket_dir = Path("/run/trader-sbox")
        assert not socket_dir.exists()
        assert not socket_dir.is_symlink()
        socket_dir.mkdir(mode=0o700)
        os.chown(socket_dir, 1010, 1010)
        directory_identity = socket_dir.stat().st_dev, socket_dir.stat().st_ino
        return socket_dir, directory_identity

    socket_dir, directory_identity = await asyncio.to_thread(prepare_directory)
    assert isinstance(scratch, Path)
    try:
        with TemporaryDirectory(prefix="native-gate-data-", dir=scratch) as temporary:
            directory = Path(temporary)
            config = settings_at(directory / "settings-DATA")
            data = directory / "native"
            data.mkdir(mode=0o700)
            with native_machine_risk(data, requested_leverage=1) as risk:
                clock = risk.runtime.clock
                assert type(clock) is ManualClock
                clock.advance_ns(START_MONO)
                clock.step_utc_ns(-START_MONO)

                def gate_factory(actual: object) -> SignedVenueClient:
                    assert actual is clock
                    # Existing explicit test DATA inputs; no Root/phase/Guard approval.
                    return SignedVenueClient(
                        clock,
                        profile_source=ProfileData(
                            ChannelProfile(
                                ImagePeerPin(PeerMode.UID, 1010), ChannelLimits(100, 1000, 65536)
                            )
                        ),
                        live_lock=_admission(),
                    )

                async with compose_records(config, risk, gate_factory=gate_factory) as current:
                    engine, owner = current.engine, current.owner
                    intent = risk.world.intents[0]
                    approved = await engine._preconditions(intent)
                    from trader_domain.risk_verdict import ApprovedOrderIntent  # noqa: PLC0415

                    assert type(approved) is ApprovedOrderIntent
                    stored = await engine._stored(
                        GateOrigin(intent.origin.value),
                        approved,
                        current.key,
                        ENTRY_DEADLINE,
                        partial(engine._entry_request, approved, ENTRY_DEADLINE),
                    )
                    assert type(stored) is _Stored
                    async with engine._admission.admit(intent) as admitted:
                        assert admitted.approval is not None
                        assert admitted.approval.approval_hash == approved.approval_hash
                        assert current.records.commit(admitted, stored.record) is None
                    wire = decode(WriteRequest, stored.record.canonical_request)
                    frame, _ = request_frame(wire)
                    sign_ts = clock.now_utc_ns() // 1_000_000
                    child = await asyncio.create_subprocess_exec(
                        sys.executable,
                        "-I",
                        "-c",
                        _ROOT_NATIVE_PEER,
                        str(len(frame)),
                        hashlib.sha256(frame).hexdigest(),
                        str(sign_ts),
                        case,
                        stdin=asyncio.subprocess.PIPE,
                        stdout=asyncio.subprocess.PIPE,
                        stderr=asyncio.subprocess.PIPE,
                        close_fds=True,
                        start_new_session=True,
                    )
                    assert child.pid > 0
                    assert child.stdout is not None
                    assert child.stdin is not None
                    async with asyncio.timeout(3):
                        assert await child.stdout.readline() == b"NATIVE_UID1010_READY\n"
                    native_status = await asyncio.to_thread(
                        Path(f"/proc/{child.pid}/status").read_text, encoding="ascii"
                    )
                    status = dict(
                        line.split(":", 1) for line in native_status.splitlines() if ":" in line
                    )
                    assert status["Uid"].split() == ["1010"] * 4
                    assert status["Gid"].split() == ["1010"] * 4
                    assert status["Groups"].split() == []
                    assert (
                        int(status["CapEff"].strip(), 16) == int(status["CapBnd"].strip(), 16) == 0
                    )
                    assert status["NoNewPrivs"].strip() == "1"

                    async def actual_write() -> object:
                        owner.enter_primary(engine)
                        try:
                            return await dispatch(
                                engine._journal,
                                current.records._writes,
                                WriteOperation.ORDER_NEW,
                                row_for(stored.record.scope.segment, WriteOperation.ORDER_NEW),
                                stored.request,
                                stored.record,
                                clock,
                                boot_id=engine._boot_id,
                                deadline_ns=send_window(stored.record, stored.bounds)[1],
                                bounds=stored.bounds,
                                claim_owner=current.records,
                            )
                        finally:
                            owner.leave(engine)

                    writing = asyncio.create_task(actual_write())
                    async with asyncio.timeout(3):
                        assert await child.stdout.readline() == b"NATIVE_FRAME_CAPTURED\n"
                    assert not writing.done()
                    before = await asyncio.to_thread(snapshot, current)
                    assert before.stage == "CLAIMED"
                    assert before.signed_ts_ms is None
                    if case in {"terminal_late", "unknown_hold"}:
                        sent = await owner._order(stored.record.key, owner._deadline())
                        assert sent is not None
                        assert sent.state is OrderState.SENT
                        outcome = (
                            OutcomeClass.REJECTED
                            if case == "terminal_late"
                            else OutcomeClass.INDETERMINATE
                        )
                        evidence = OrderEvidence(
                            EvidenceSource.REST,
                            sent.scope,
                            sent.key,
                            sent.family,
                            sent.client_id,
                            clock.monotonic_ns(),
                            result=VenueResult(
                                ClassifiedWriteOutcome(
                                    outcome,
                                    "write:rejected"
                                    if case == "terminal_late"
                                    else "write:indeterminate",
                                    segment=sent.scope.segment,
                                ),
                                None,
                            ),
                        )
                        changed = await owner.observed(stored.record, evidence)
                        assert changed is (
                            OrderState.REJECTED if case == "terminal_late" else OrderState.UNKNOWN
                        )
                        before = await asyncio.to_thread(snapshot, current)
                    child.stdin.write(b"R")
                    await child.stdin.drain()
                    observation = await writing
                    assert type(observation) is DispatchObservation
                    assert observation.stage is DispatchStage.OBSERVED
                    reply = observation.result
                    assert isinstance(reply, VenueResult)
                    expected = (
                        OutcomeClass.INDETERMINATE
                        if case in {"foreign", "corrupt"}
                        else OutcomeClass.ACCEPTED
                    )
                    assert reply.outcome.outcome_class is expected
                    # A received reply has no separate write/checkpoint transaction.
                    assert await asyncio.to_thread(snapshot, current) == before
                    if case == "ack":
                        sent = decode_order(before.current_json)
                        evidence = native(
                            sent, OrderStatus.NEW, source=EvidenceSource.QUERY, exchange_ms=1000
                        )
                        assert await owner.observed(stored.record, evidence) is OrderState.ACKED
                        after = await asyncio.to_thread(snapshot, current)
                        assert after.signed_ts_ms == sign_ts
                        assert decode_order(after.current_json).sent_exchange_ms == sign_ts
                        assert after.claim_mono_ns == before.claim_mono_ns
                        assert after.horizon_mono_ns == before.horizon_mono_ns
                        assert after.revision == before.revision + 1
                        assert after.stage == "SETTLED"
                    else:
                        observed = await owner._order(stored.record.key, owner._deadline())
                        assert observed is not None
                        if case == "terminal_late":
                            assert observed.state is OrderState.REJECTED
                            assert observed.sent_exchange_ms is None
                            assert current.records._machine._sign is None
                            assert current.records._machine._gate_slot.empty()
                            document = plain_object(intent)
                            document["intent_id"] = make_key(1).intent_id
                            next_intent = parse_intent_json(canonical_json(document))
                            answered = await engine._intake.evaluate(
                                next_intent, OccupiedInstruments({})
                            )
                            assert answered.answer is not None
                            assert answered.answer.approval is not None
                            next_report = await engine.submit(next_intent, deadline_ns=START_MONO)
                            assert next_report.status is ExecStatus.NOT_SENT
                            assert next_report.order_state is OrderState.REJECTED
                        elif case == "unknown_hold":
                            assert observed.state is OrderState.UNKNOWN
                            assert current.records._machine._sign is not None
                            assert observed.sent_exchange_ms == sign_ts
                            assert before.signed_ts_ms is None
                        else:
                            assert observed.sent_exchange_ms is None
                            assert current.records._machine._sign is None
                        assert await asyncio.to_thread(snapshot, current) == before
                    async with asyncio.timeout(3):
                        child_output = await child.stdout.read()
                        assert await child.wait() == 0
                    assert child_output == b"NATIVE_EOF_OBSERVED\n"
                    assert child.stderr is not None
                    assert await child.stderr.read() == b""
                    result = {
                        "case": case,
                        "passed": True,
                        "native_peer_uid": 1010,
                        "request_sha256": stored.record.request_hash,
                        "child_reaped": True,
                        "actual_safebox_guard": False,
                        "actual_core_uid1001": False,
                        "clock_epoch_proof": False,
                        "factory_accepted": False,
                        "live_accepted": False,
                        "phase_accepted": False,
                    }
    finally:
        if child is not None and child.returncode is None:
            child.kill()
            await child.wait()
        if writing is not None:
            await asyncio.gather(writing, return_exceptions=True)
        if child is not None:
            if child.stdin is not None:
                child.stdin.close()
            if child.stdout is not None:
                await child.stdout.read()
            if child.stderr is not None:
                await child.stderr.read()

        def cleanup_directory() -> None:
            current_stat = socket_dir.lstat()
            assert (current_stat.st_dev, current_stat.st_ino) == directory_identity
            assert stat.S_ISDIR(current_stat.st_mode)
            assert current_stat.st_uid == 1010
            socket_path = socket_dir / "sbox.sock"
            if socket_path.exists():
                socket_stat = socket_path.lstat()
                assert stat.S_ISSOCK(socket_stat.st_mode)
                assert socket_stat.st_uid == 1010
                socket_path.unlink()
            socket_dir.rmdir()
            assert not socket_dir.exists()

        await asyncio.to_thread(cleanup_directory)
    result["socket_directory_removed"] = True
    return result


def _root_native_gate_data_cases(scratch: object) -> dict[str, object]:
    """Closed Root-only native-peer fixture; separate reviewed driver owns execution."""
    outcomes = [
        asyncio.run(_root_native_gate_data_case(scratch, case)) for case in _ROOT_NATIVE_GATE_CASES
    ]
    return {
        "format": "native-order-machine-peer-data.v1",
        "results": outcomes,
        "accepted": False,
        "phase_accepted": False,
        "guard_or_factory_accepted": False,
    }
