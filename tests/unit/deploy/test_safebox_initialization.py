# IMAGE standalone deploy namespace.
# ruff: noqa: INP001
"""Wire/storage DATA controls using real local descriptors, not Root admission."""

import array
import errno
import json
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


def test_descriptor_retirement_keeps_primary_and_all_actual_close_failures(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Ordinary Linux DATA descriptors; no projected Root admission."""
    path = tmp_path / "public-data"
    path.write_bytes(b"public DATA")
    descriptors = [os.open(path, os.O_RDONLY | os.O_CLOEXEC) for _ in range(2)]
    close = os.close
    primary = ValueError("public DATA publication failure")
    called: list[int] = []

    def failing_close(fd: int) -> None:
        called.append(fd)
        close(fd)
        raise OSError(errno.EIO, "public DATA close failure")

    def retire_after_failure() -> None:
        try:
            raise primary
        finally:
            state._close_owned(descriptors)

    with monkeypatch.context() as patch:
        patch.setattr(os, "close", failing_close)
        with pytest.raises(ExceptionGroup, match="descriptor cleanup") as raised:
            retire_after_failure()
    assert raised.value.exceptions[0] is primary
    assert len(raised.value.exceptions) == 3
    assert called == list(reversed(descriptors))
    for fd in descriptors:
        with pytest.raises(OSError, match=rf"\[Errno {errno.EBADF}\]") as retired:
            os.fstat(fd)
        assert retired.value.errno == errno.EBADF


def test_immutable_publication_keeps_fsync_and_retirement_failures(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Exercise native write/unlink/close on UID-owned DATA; not Root publication evidence."""
    parent = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    close, fsync = os.close, os.fsync
    primary = OSError(errno.EIO, "public DATA file fsync failure")
    calls: list[int] = []

    def failing_fsync(fd: int) -> None:
        if fd != parent:
            raise primary
        fsync(fd)

    def failing_close(fd: int) -> None:
        calls.append(fd)
        close(fd)
        raise OSError(errno.EIO, "public DATA close failure")

    try:
        with monkeypatch.context() as patch:
            patch.setattr(os, "fsync", failing_fsync)
            patch.setattr(os, "close", failing_close)
            with pytest.raises(ExceptionGroup, match="publication cleanup") as raised:
                state._immutable(parent, "pins.json", b'{"format":1,"pins":{},"seq":1}')
        assert raised.value.exceptions[0] is primary
        assert len(calls) == 1
        assert tuple(tmp_path.iterdir()) == ()
        with pytest.raises(OSError, match=rf"\[Errno {errno.EBADF}\]") as retired:
            os.fstat(calls[0])
        assert retired.value.errno == errno.EBADF
    finally:
        close(parent)


def test_first_identity_failure_closes_fd_and_preserves_unconfirmed_temporary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A failed native fstat grants no authority to unlink the temporary name."""
    parent = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    primary = OSError(errno.EIO, "public DATA identity observation failed")
    captured: list[int] = []

    def failing_identity(fd: int) -> os.stat_result:
        captured.append(fd)
        raise primary

    try:
        with monkeypatch.context() as patch:
            patch.setattr(os, "fstat", failing_identity)
            with pytest.raises(ExceptionGroup, match="publication cleanup") as raised:
                state._immutable(parent, "pins.json", b"public DATA")
        assert raised.value.exceptions[0] is primary
        assert str(raised.value.exceptions[1]) == "import temporary ownership unconfirmed"
        assert len(captured) == 1
        with pytest.raises(OSError, match=rf"\[Errno {errno.EBADF}\]") as retired:
            os.fstat(captured[0])
        assert retired.value.errno == errno.EBADF
        residue = tuple(tmp_path.iterdir())
        assert len(residue) == 1
        assert residue[0].name != "pins.json"
        assert residue[0].read_bytes() == b""
    finally:
        os.close(parent)


@pytest.mark.parametrize("operation", ["directory", "child", "releases", "regular"])
def test_descriptor_validators_close_when_the_first_observation_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, operation: str
) -> None:
    """Native ordinary-UID FD failures; this does not establish Root admission."""
    (tmp_path / "child").mkdir(mode=0o700)
    (tmp_path / "releases").mkdir(mode=0o700)
    (tmp_path / "record").write_bytes(b"public DATA")
    (tmp_path / "record").chmod(0o400)
    parent = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    primary = OSError(errno.EIO, "public DATA first fstat failure")
    observed: list[int] = []

    def failed(fd: int) -> os.stat_result:
        observed.append(fd)
        raise primary

    def invoke() -> int:
        if operation == "directory":
            return state._directory(tmp_path, os.getuid(), 0o700)
        if operation == "child":
            return state._child_directory(parent, "child", os.getuid())
        if operation == "releases":
            return state._release_directory(parent)
        return state._regular(parent, "record", os.getuid(), 0o400, single=True)

    try:
        with monkeypatch.context() as patch:
            patch.setattr(os, "fstat", failed)
            with pytest.raises(OSError, match="public DATA first fstat failure") as raised:
                invoke()
        assert raised.value is primary
        assert len(observed) == 1
        with pytest.raises(OSError, match=rf"\[Errno {errno.EBADF}\]") as retired:
            os.fstat(observed[0])
        assert retired.value.errno == errno.EBADF
        assert os.fstat(parent).st_ino == tmp_path.stat().st_ino
    finally:
        os.close(parent)


def test_successful_missing_directory_does_not_relabel_its_handled_lookup_as_primary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    parent = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    close = os.close
    cleanup = OSError(errno.EIO, "public DATA final close failure")

    def failed(fd: int) -> None:
        close(fd)
        raise cleanup

    try:
        with monkeypatch.context() as patch:
            patch.setattr(os, "close", failed)
            with pytest.raises(ExceptionGroup, match="publication cleanup") as raised:
                state._child_directory(parent, "created", os.getuid())
        assert raised.value.exceptions == (cleanup,)
        assert (tmp_path / "created").is_dir()
    finally:
        close(parent)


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
            patch.setattr(os, "fsync", failure)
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


def intent_data() -> dict[str, object]:
    """Complete historical schema DATA, never actual Root or captured eligibility."""
    return {
        "format": "trader.sbox.vault-import-intent.v1",
        "import_id": "a" * 32,
        "source": "/mnt/oldvault",
        "target": "/data/sb/state",
        "cipher_sha256": "b" * 64,
        "cipher_size": 10,
        "mounts": {
            "/data/sb": ["2", "1:2", "/sb", "rw"],
            "/mnt/oldvault": ["3", "1:2", "/vault", "ro"],
        },
        "primary": [1, 2, 0o100600, 1001, 1001, 2, 10, 11, 12],
        "lock": [1, 3, 0o100600, 1001, 1001, 1, 0, 11, 12],
        "root": {
            "pid": 4,
            "start_ticks": 5,
            "boot_id": "00000000-0000-0000-0000-000000000000",
            "namespace": "pid:[6]",
        },
        "daemon": {
            "pid": 7,
            "start_ticks": 8,
            "boot_id": "00000000-0000-0000-0000-000000000000",
            "namespace": "pid:[6]",
        },
    }


def test_original_intent_complete_data_schema_is_not_root_approval() -> None:
    value = intent_data()
    assert state._original_intent(state.canonical(value), "a" * 32, "b" * 64, 10) == value


@pytest.mark.parametrize(
    ("damage", "path", "replacement"),
    [
        ("extra", ("approved",), True),
        ("size-bool", ("cipher_size",), True),
        ("primary-owner", ("primary", 3), 0),
        ("primary-group", ("primary", 4), 0),
        ("primary-mode", ("primary", 2), 0o100644),
        ("primary-bool", ("primary", 0), True),
        ("lock-link", ("lock", 5), 2),
        ("lock-size", ("lock", 6), 1),
        ("root-pid", ("root", "pid"), False),
        ("root-birth", ("root", "start_ticks"), 0),
        ("daemon-boot", ("daemon", "boot_id"), "11111111-1111-1111-1111-111111111111"),
        ("daemon-namespace", ("daemon", "namespace"), "pid:[999]"),
        ("mount-missing", ("mounts", "/mnt/oldvault"), None),
        ("mount-shape", ("mounts", "/data/sb"), [True] * 4),
    ],
)
def test_original_intent_closed_data_refuses_corrupted_native_shapes(
    damage: str, path: tuple[str | int, ...], replacement: object
) -> None:
    # Ordinary JSON containers match persisted DATA and confer no native authority.
    damaged = json.loads(state.canonical(intent_data()))
    target = damaged
    for name in path[:-1]:
        target = target[name]
    if damage == "mount-missing":
        del target[path[-1]]
    else:
        target[path[-1]] = replacement
    with pytest.raises(state.ImportControlError, match="import original"):
        state._original_intent(state.canonical(damaged), "a" * 32, "b" * 64, 10)


def test_root_source_preparation_refuses_actual_multilink_before_mount_or_target_io(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Local UID/path projection is fixture DATA, not native Root custody."""
    source = tmp_path / "public-source"
    source.mkdir(mode=0o700)
    primary = source / "vault.tv1"
    primary.write_bytes(b"public ciphertext fixture")
    primary.chmod(0o600)
    alias = source / "retained-backup"
    os.link(primary, alias)
    lock = source / "vault.lock"
    lock.write_bytes(b"")
    lock.chmod(0o600)
    before = (primary.stat(), primary.read_bytes(), alias.read_bytes())
    monkeypatch.setattr(state, "SOURCE", source)
    monkeypatch.setattr(state, "LEGACY_UID", os.getuid())
    descriptors: list[int] = []
    try:
        with pytest.raises(state.ImportControlError, match=r"^import file refused$"):
            state._prepare_source(ForbiddenLockClock(), descriptors)
        assert len(descriptors) == 1  # Only source directory; lock/target never opened.
        assert primary.stat().st_nlink == 2
        assert primary.stat().st_ino == before[0].st_ino
        assert primary.read_bytes() == before[1]
        assert alias.read_bytes() == before[2]
        assert lock.read_bytes() == b""
    finally:
        for descriptor in reversed(descriptors):
            os.close(descriptor)


class ForbiddenLockClock:
    """This refusal must precede any lock/deadline operation."""

    def mono_ns(self) -> int:
        raise AssertionError("hardlinked source must refuse before lock observation")
