"""Real Linux accepted AF_UNIX sockets and kernel UIDs; no caller peer double."""

import asyncio
import base64
import json
import os
import socket
import sys
import uuid
from collections.abc import Iterator, Sequence
from contextlib import ExitStack, contextmanager
from dataclasses import replace
from types import MappingProxyType
from typing import cast

import pytest
from scripts.linux_uid_peer_fixture import (
    CONTROL_PATH,
    FixtureError,
    Sender,
    start_sender,
    validate_command,
    validate_plan,
)

from trader_safebox.gate.admission import Admission, AdmissionError

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="Linux SO_PEERCRED prerequisite")


@contextmanager
def native_peer(
    uid: int,
    data: bytes = b"queued native bytes",
    *,
    later: Sequence[tuple[float, bytes]] = (),
    finish_write: bool = False,
    before_first: float = 0,
) -> Iterator[tuple[socket.socket, int]]:
    """A real child changes uid before connect; parent owns only its accepted FD."""
    assert os.getresuid() == (1000, 1000, 1000)
    assert os.getresgid() == (1000, 1000, 1000)
    listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    listener.settimeout(5)
    address = "\0si5-peer-" + uuid.uuid4().hex
    listener.bind(address)
    listener.listen(1)
    sender: Sender | None = None
    raw: socket.socket | None = None
    try:
        sender = start_sender(uid, address, data, later, before_first, finish_write=finish_write)
        pid = sender.ready()
        raw, _ = listener.accept()
        yield raw, pid
    finally:
        if raw is not None:
            raw.close()
        listener.close()
        if sender is not None:
            sender.close()


def test_actual_kernel_uid_pid_and_admission_reads_zero_bytes() -> None:
    pool = Admission("sbox.sock", peer_auth="uid")
    with native_peer(1001) as (raw, pid), socket.socket(fileno=os.dup(raw.fileno())) as observer:
        with pool.accept(raw) as lease:
            assert (lease.uid, lease.pid) == (1001, pid)
            assert pool.connection_count == 1
            assert observer.recv(100, socket.MSG_PEEK) == b"queued native bytes"
        assert lease.closed
        lease.close()
        assert pool.connection_count == 0


@pytest.mark.parametrize(
    "uid", [1000, 1004, 1005, 1006, 1131, 1139, 1201, 1206, 1210, 1214, 1221, 1226, 65534]
)
def test_unlisted_kernel_uid_is_closed_before_any_read(uid: int) -> None:
    pool = Admission("sbox.sock", peer_auth="uid")
    body = b'{"peer":"core","uid":1001,"v":1}'
    with native_peer(uid, body) as (raw, _), socket.socket(fileno=os.dup(raw.fileno())) as observer:
        with pytest.raises(AdmissionError, match="kernel peer refused"):
            pool.accept(raw)
        assert raw.fileno() == -1
        assert observer.recv(len(body), socket.MSG_PEEK) == body
        assert pool.connection_count == 0


def test_core_quota_refuses_before_read_and_release_allows_next_connection() -> None:
    pool = Admission("sbox.sock", peer_auth="uid")
    with ExitStack() as stack:
        leases = []
        for _ in range(6):
            raw, _ = stack.enter_context(native_peer(1001))
            leases.append(stack.enter_context(pool.accept(raw)))
        assert pool.connection_count == 6
        raw, _ = stack.enter_context(native_peer(1001))
        with socket.socket(fileno=os.dup(raw.fileno())) as observer:
            with pytest.raises(AdmissionError, match="quota"):
                pool.accept(raw)
            assert observer.recv(100, socket.MSG_PEEK) == b"queued native bytes"
        leases[0].close()
        raw, _ = stack.enter_context(native_peer(1001))
        stack.enter_context(pool.accept(raw))
        assert pool.connection_count == 6
    assert pool.connection_count == 0


def test_twelve_actual_connections_and_independent_total_quota_guard() -> None:
    """Raise one test-only peer cap to isolate total12; accepted DATA is unchanged."""
    pool = Admission("sbox.sock", peer_auth="uid")
    with ExitStack() as stack:
        for uid in [1001] * 6 + [1002] * 2 + [1007] * 2 + [1003, 0]:
            raw, _ = stack.enter_context(native_peer(uid))
            stack.enter_context(pool.accept(raw))
        assert pool.connection_count == 12
        peers = dict(pool._policy.peers)
        peers[1001] = replace(peers[1001], max_connections=7)
        pool._policy = replace(pool._policy, peers=MappingProxyType(peers))
        raw, _ = stack.enter_context(native_peer(1001))
        with pytest.raises(AdmissionError, match="quota"):
            pool.accept(raw)
        assert pool.connection_count == 12
    assert pool.connection_count == 0


@pytest.mark.parametrize("failure", [RuntimeError, asyncio.CancelledError])
def test_context_error_releases_exactly_one_slot(failure: type[BaseException]) -> None:
    pool = Admission("sbox.sock", peer_auth="uid")
    with (
        native_peer(1001) as (raw, _),
        pytest.raises(failure, match="test cancellation"),
        pool.accept(raw),
    ):
        raise failure("test cancellation")
    assert pool.connection_count == 0


@pytest.mark.parametrize("mode", ["tls", "PA-2", "PA-3", "KEY", "", None, True])
def test_unsupported_modes_are_refused_without_a_fallback(mode: object) -> None:
    with pytest.raises(AdmissionError, match="unsupported peer authentication"):
        Admission("sbox.sock", peer_auth=cast("str", mode))


def test_the_key_mode_never_starts_without_its_pin_table_and_socket_path() -> None:
    """PA-2 (si-design 4.4) is the image switch's second mode: never a fallback."""
    with pytest.raises(AdmissionError, match="PA-2 needs the pin table"):
        Admission("sbox.sock", peer_auth="key")


def test_a_tcp_or_listening_socket_cannot_be_admitted() -> None:
    pool = Admission("sbox.sock", peer_auth="uid")
    tcp = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    with pytest.raises(AdmissionError, match="local stream"):
        pool.accept(tcp)
    assert tcp.fileno() == -1
    listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    listener.bind("\x00si5-listener-" + uuid.uuid4().hex)
    listener.listen(1)
    with pytest.raises(AdmissionError, match="local stream"):
        pool.accept(listener)
    assert listener.fileno() == -1


def test_caller_peer_object_is_not_a_native_admission() -> None:
    pool = Admission("sbox.sock", peer_auth="uid")
    with pytest.raises(AdmissionError, match="native accepted socket"):
        pool.accept(cast("socket.socket", {"uid": 1001, "peer": "core"}))
    assert pool.connection_count == 0


def fixture_plan() -> dict[str, object]:
    return {
        "uid": 1001,
        "address": "\0si5-peer-" + "a" * 32,
        "data": "",
        "later": [],
        "before_ms": 0,
        "finish_write": False,
    }


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("uid", True),
        ("uid", 1010),
        ("uid", 65535),
        ("address", "/run/trader-sbox/sbox.sock"),
        ("address", "\0si5-broker-1"),
        ("address", "\0si5-peer-" + "a" * 31 + "/"),
        ("before_ms", 2001),
        ("before_ms", True),
        ("finish_write", 1),
        ("later", [[2001, ""]]),
        ("data", "!" * 196609),
        ("data", base64.b64encode(b"x" * 131081).decode("ascii")),
    ],
)
def test_fixture_protocol_has_no_uid_path_or_resource_escape(field: str, value: object) -> None:
    plan = fixture_plan()
    plan[field] = value
    with pytest.raises(FixtureError):
        validate_plan(plan)


def test_fixture_protocol_refuses_unknown_commands_and_arbitrary_programs() -> None:
    plan = fixture_plan()
    plan["command"] = "/bin/sh"
    with pytest.raises(FixtureError):
        validate_plan(plan)
    with pytest.raises(FixtureError):
        validate_command(["/bin/sh", "-c", "true"])
    with pytest.raises(FixtureError):
        validate_command(
            ["/opt/venv/bin/python", "-I", "/src/scripts/linux_gate.py", "inner", "run"]
        )


def test_live_broker_rejects_a_filesystem_target_without_a_sender() -> None:
    plan = fixture_plan()
    plan["address"] = "/run/trader-sbox/sbox.sock"
    body = json.dumps(plan).encode("ascii")
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as control:
        control.settimeout(5)
        control.connect(str(CONTROL_PATH))
        control.sendall(len(body).to_bytes(4, "big") + body)
        size = int.from_bytes(control.recv(4), "big")
        assert 0 < size < 256
        response = bytearray()
        while len(response) < size:
            part = control.recv(size - len(response))
            assert part
            response.extend(part)
        assert json.loads(response) == {"error": "native UID fixture refused"}


def _forked_worker_probe() -> None:
    code = 31
    try:
        assert os.getresuid() == (1000, 1000, 1000)
        assert os.getresgid() == (1000, 1000, 1000)
        assert os.getgroups() == []
        try:
            os.setresuid(0, 0, 0)
        except PermissionError:
            pass
        else:
            raise AssertionError("saved root identity was retained")
        pool = Admission("sbox.sock", peer_auth="uid")
        with native_peer(1001) as (raw, pid), pool.accept(raw) as lease:
            assert (lease.uid, lease.pid) == (1001, pid)
        assert pool.connection_count == 0
        code = 0
    finally:
        os._exit(code)


def test_forked_pytest_worker_finds_broker_and_cannot_regain_root() -> None:
    child = os.fork()
    if child == 0:
        _forked_worker_probe()
    _, status = os.waitpid(child, 0)
    assert os.waitstatus_to_exitcode(status) == 0


def test_fixture_caps_live_senders_at_sixteen_and_cleans_every_one() -> None:
    with ExitStack() as stack:
        pids = [stack.enter_context(native_peer(1001))[1] for _ in range(16)]
        assert len(set(pids)) == 16
        with pytest.raises(FixtureError), native_peer(1001):
            raise AssertionError("seventeenth sender was started")
    for pid in pids:
        with pytest.raises(ProcessLookupError):
            os.kill(pid, 0)


def test_fixture_protocol_accepts_the_exact_public_data_plan() -> None:
    plan = validate_plan(fixture_plan())
    assert plan.uid == 1001
    assert plan.address == "\0si5-peer-" + "a" * 32
    assert plan.data == b""
    assert plan.later == ()
