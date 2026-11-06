# IMAGE standalone deploy namespace.
# ruff: noqa: INP001
"""Wire/storage DATA controls using real local descriptors, not Root admission."""

import array
import os
import socket
from pathlib import Path

import pytest
from deploy.router import safebox_state as state


def test_reply_piece_reads_actual_socket_bytes_without_descriptors() -> None:
    sender, receiver = socket.socketpair()
    with sender, receiver:
        sender.sendall(b"public fixture")
        assert state._reply_piece(receiver, 14) == b"public fixture"


@pytest.mark.parametrize("count", [1, 3, 4])
def test_reply_piece_refuses_and_closes_actual_received_descriptors(
    tmp_path: Path, count: int
) -> None:
    sentinel = tmp_path / "public-data"
    sentinel.write_bytes(b"not credentials")
    descriptor = os.open(sentinel, os.O_RDONLY | os.O_CLOEXEC)
    sender, receiver = socket.socketpair()
    before = set(Path("/proc/self/fd").iterdir())
    try:
        with sender, receiver:
            sender.sendmsg(
                [b"x"],
                [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array("i", [descriptor] * count))],
            )
            with pytest.raises(state.ImportControlError, match="ancillary refused"):
                state._reply_piece(receiver, 1)
            assert os.pread(descriptor, 15, 0) == b"not credentials"
            assert set(Path("/proc/self/fd").iterdir()) == before
    finally:
        os.close(descriptor)


@pytest.mark.parametrize("bad", [True, False, None, "1", [1] * 8, [True] * 9])
def test_native_identity_data_refuses_non_native_shapes(bad: object) -> None:
    assert not state._identity_data(bad)


def test_native_identity_data_accepts_only_complete_integer_vector() -> None:
    assert state._identity_data([1, 2, 0o100600, 1001, 1001, 2, 100, 11, 12])


@pytest.mark.parametrize("bad", [b"{}", b"{}\nextra", b'{"x":1,"x":2}\n'])
def test_metadata_requires_exact_canonical_closed_bytes(bad: bytes) -> None:
    with pytest.raises((state.ImportControlError, ValueError)):
        state._original_intent(bad, "a" * 32, "b" * 64, 1)


def test_native_current_process_status_and_generation_have_consistent_shapes() -> None:
    pid = os.getpid()
    status = Path("/proc/self/status").read_bytes()
    data = Path("/proc/self/stat").read_bytes()
    state._process_namespace(status, pid)
    generation = state._process_generation(data, pid)
    assert generation[0] == os.getppid()
    assert generation[1] == os.getpgrp()
    assert generation[2] == os.getsid(0)
    assert generation[3] > 0


@pytest.mark.parametrize("damage", ["missing", "duplicate", "foreign", "ancestor"])
def test_process_namespace_rejects_incomplete_or_foreign_view(damage: str) -> None:
    pid = os.getpid()
    rows = {name: str(pid) for name in ("Pid", "Tgid", "NSpid", "NStgid")}
    if damage == "missing":
        del rows["NSpid"]
    elif damage == "foreign":
        rows["NSpid"] = str(pid + 1)
    elif damage == "ancestor":
        rows["NSpid"] = "1 " + str(pid)
    data = "".join(name + ": " + value + "\n" for name, value in rows.items()).encode("ascii")
    if damage == "duplicate":
        data += b"NSpid: " + str(pid).encode("ascii") + b"\n"
    with pytest.raises(state.ImportControlError, match="namespace"):
        state._process_namespace(data, pid)
