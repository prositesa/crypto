"""Real Linux accepted AF_UNIX sockets and kernel UIDs; no caller peer double."""

import asyncio
import os
import select
import socket
import sys
import uuid
from collections.abc import Iterator, Sequence
from contextlib import ExitStack, contextmanager, suppress
from dataclasses import replace
from pathlib import Path
from types import MappingProxyType
from typing import cast

import pytest

from trader_safebox.gate.admission import Admission, AdmissionError

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="Linux SO_PEERCRED prerequisite")


def _close_inherited(ready_w: int, hold_r: int) -> None:
    for entry in Path("/proc/self/fd").iterdir():
        fd = int(entry.name)
        if fd > 2 and fd not in {ready_w, hold_r}:
            with suppress(OSError):
                os.close(fd)


def _child_sender(
    uid: int,
    address: str,
    data: bytes,
    later: Sequence[tuple[float, bytes]],
    finish_write: bool,
    before_first: float,
    pipes: tuple[int, int],
) -> None:
    ready_w, hold_r = pipes
    code = 31
    try:
        _close_inherited(ready_w, hold_r)
        os.setgroups([])
        os.setgid(uid)
        os.setuid(uid)
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.connect(address)
            if before_first:
                os.write(ready_w, b"R")
                if select.select([hold_r], [], [], before_first)[0]:
                    return
            client.sendall(data)
            if not before_first:
                os.write(ready_w, b"R")
            for delay, part in later:
                if select.select([hold_r], [], [], delay)[0]:
                    break
                try:
                    client.sendall(part)
                except BrokenPipeError:
                    break
            if finish_write:
                client.shutdown(socket.SHUT_WR)
            os.read(hold_r, 1)
        code = 0
    finally:
        os._exit(code)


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
    assert os.geteuid() == 0, "native UID witnesses require the governed Linux root test container"
    listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    listener.settimeout(5)
    address = "\x00si5-" + uuid.uuid4().hex
    listener.bind(address)
    listener.listen(1)
    ready_r, ready_w = os.pipe()
    hold_r, hold_w = os.pipe()
    pid = os.fork()
    if pid == 0:
        _child_sender(uid, address, data, later, finish_write, before_first, (ready_w, hold_r))
    os.close(ready_w)
    os.close(hold_r)
    raw: socket.socket | None = None
    try:
        raw, _ = listener.accept()
        assert select.select([ready_r], [], [], 5)[0], "child did not publish bytes"
        assert os.read(ready_r, 1) == b"R", "child failed before native peer setup"
        yield (raw, pid)
    finally:
        if raw is not None:
            raw.close()
        listener.close()
        os.close(ready_r)
        os.close(hold_w)
        _, status = os.waitpid(pid, 0)
        assert os.waitstatus_to_exitcode(status) == 0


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


@pytest.mark.parametrize("mode", ["key", "tls", "PA-2", "PA-3", "", None, True])
def test_unsupported_modes_are_refused_without_a_fallback(mode: object) -> None:
    with pytest.raises(AdmissionError, match="unsupported peer authentication"):
        Admission("sbox.sock", peer_auth=cast("str", mode))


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
