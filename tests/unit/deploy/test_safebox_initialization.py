# IMAGE standalone deploy namespace.
# ruff: noqa: INP001
"""Wire/storage DATA controls using real local descriptors, not Root admission."""

import array
import errno
import os
import socket
import stat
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


def test_native_directory_publication_never_replaces_existing_target(tmp_path: Path) -> None:
    """Actual Linux helper on test UID-owned DATA, not a Root role observation."""
    parent = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        state._publish_directory(parent, "created", os.getuid())
        target = tmp_path / "created"
        before = target.stat()
        (target / "retained").write_bytes(b"public DATA")
        state._publish_directory(parent, "created", os.getuid())
        assert target.stat().st_ino == before.st_ino
        assert target.stat().st_uid == os.getuid()
        assert stat.S_IMODE(target.stat().st_mode) == 0o700
        assert (target / "retained").read_bytes() == b"public DATA"
        assert sorted(item.name for item in tmp_path.iterdir()) == ["created"]
    finally:
        os.close(parent)


@pytest.mark.parametrize("stage", ["before-publication", "after-publication"])
def test_directory_fsync_failure_preserves_honest_native_recovery(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stage: str
) -> None:
    original = os.fsync
    calls = 0
    selected = 1 if stage == "before-publication" else 2

    def failure(descriptor: int) -> None:
        nonlocal calls
        calls += 1
        if calls == selected:
            raise OSError(errno.EIO, "public DATA injected fsync refusal")
        original(descriptor)

    parent = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        with monkeypatch.context() as patch:
            patch.setattr(state.os, "fsync", failure)
            with pytest.raises(OSError, match="public DATA injected fsync refusal"):
                state._publish_directory(parent, "created", os.getuid())
        if stage == "before-publication":
            assert tuple(tmp_path.iterdir()) == ()
        else:
            before = (tmp_path / "created").stat()
            recovered = state._child_directory(parent, "created", os.getuid())
            try:
                assert os.fstat(recovered).st_ino == before.st_ino
                assert os.fstat(recovered).st_uid == os.getuid()
                assert stat.S_IMODE(os.fstat(recovered).st_mode) == 0o700
            finally:
                os.close(recovered)
            assert sorted(item.name for item in tmp_path.iterdir()) == ["created"]
    finally:
        os.close(parent)
