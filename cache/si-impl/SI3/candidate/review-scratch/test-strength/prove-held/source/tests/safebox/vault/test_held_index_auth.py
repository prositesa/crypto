"""Held private read facts on native Docker /vault-test files; no writer or lock authority.

The fixture owns every descriptor. Controlled I/O faults and metadata changes
prove bounded helper behavior, not malicious same-UID/root isolation or newest
at return. Functional execution requires a later explicit root release.
"""

import errno
import os
import shutil
import stat
import uuid
from collections.abc import Iterator
from contextlib import suppress
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from trader_safebox.vault import filevault as reader
from trader_safebox.vault.composition import open_index_file, seal_index_file
from trader_safebox.vault.errors import VaultStorageError
from trader_safebox.vault.fileformat import MAX_FILE_BYTES
from trader_safebox.vault.index_codec import make_index
from trader_safebox.vault.subkeys import Subkeys

UID = 1000
NAMESPACE = "trader"


def synthetic_keys(label: int = 1) -> Subkeys:
    return Subkeys(
        bytes([label]) * 16, AESGCM(bytes(range(32))), AESGCM(bytes(reversed(range(32))))
    )


def frame(keys: Subkeys, generation: int = 7) -> bytes:
    return seal_index_file(
        keys,
        make_index(NAMESPACE, ()),
        generation,
        5,
        lambda count: bytes([generation]) * count,
        expected_namespace=NAMESPACE,
    )


@dataclass(slots=True)
class Held:
    directory: Path
    parent: int
    key: Subkeys
    keys: tuple[Subkeys, ...]
    data: bytes
    owned: list[int] = field(default_factory=list)
    paths: list[Path] = field(default_factory=list)

    def open(self, **changes: Any) -> tuple[str, reader._Opened | None, int | None]:
        values: dict[str, Any] = {
            "parent_fd": self.parent,
            "uid": UID,
            "keys": self.keys,
            "namespace": NAMESPACE,
            "fds": self.owned,
        }
        values.update(changes)
        return reader._open_authenticated_at(**values)

    def borrow(self) -> int:
        fd = os.open("vault.tv1", reader._FILE_FLAGS, dir_fd=self.parent)
        self.owned.append(fd)
        return fd


@pytest.fixture
def held() -> Iterator[Held]:
    base = Path("/vault-test")
    assert os.getuid() == UID
    assert base.stat().st_uid == UID
    assert stat.S_IMODE(base.stat().st_mode) == 0o700
    directory = base / ("held-" + uuid.uuid4().hex)
    directory.mkdir(mode=0o700)
    key = synthetic_keys()
    captured = reader._capture_keys((key,))
    assert captured is not None
    data = frame(key)
    primary = directory / "vault.tv1"
    primary.write_bytes(data)
    primary.chmod(0o600)
    parent = os.open(directory, reader._DIR_FLAGS)
    world = Held(directory, parent, key, captured, data, paths=[directory])
    try:
        yield world
    finally:
        for fd in reversed(world.owned):
            with suppress(OSError):
                os.close(fd)
        os.close(parent)
        for path in world.paths:
            assert path.parent == base
            assert path.name.startswith("held-")
            if path.exists():
                shutil.rmtree(path)


def assert_open(fd: int) -> os.stat_result:
    info = os.fstat(fd)
    assert stat.S_ISREG(info.st_mode)
    return info


def test_open_authenticates_the_actual_retained_descriptor_without_closing_it(held: Held) -> None:
    original = (held.directory / "vault.tv1").stat()
    reason, opened, fd = held.open()
    assert reason == "UNAVAILABLE"  # Original success reason is not an authorization token.
    assert opened is not None
    assert fd is not None
    assert held.owned == [fd]
    assert opened[0].generation == 7
    assert opened[1].namespace == NAMESPACE
    assert opened[2] is not held.key
    assert opened[2].index is held.key.index
    assert opened[2].entry is held.key.entry
    info = assert_open(fd)
    assert (info.st_dev, info.st_ino) == (original.st_dev, original.st_ino)
    assert os.pread(fd, len(held.data) + 1, 0) == held.data
    assert os.lseek(fd, 0, os.SEEK_CUR) == len(held.data)
    assert os.fstat(held.parent).st_ino == held.directory.stat().st_ino


def test_borrowed_read_neither_registers_closes_seeks_nor_reopens(
    held: Held, monkeypatch: pytest.MonkeyPatch
) -> None:
    fd = held.borrow()
    owned = list(held.owned)
    called: list[str] = []

    def forbidden(*_args: object, **_kwargs: object) -> None:
        called.append("open-or-close")
        raise AssertionError

    monkeypatch.setattr(reader, "_open", forbidden)
    monkeypatch.setattr(reader, "_close", forbidden)
    reason, opened = reader._read_authenticated_fd(fd, UID, held.keys, NAMESPACE)
    assert opened is not None
    assert reason == "UNAVAILABLE"
    assert opened[0].generation == 7
    assert held.owned == owned
    assert called == []
    assert_open(fd)
    assert os.lseek(fd, 0, os.SEEK_CUR) == len(held.data)
    # The helper does not rewind a borrowed descriptor or silently retry another path.
    assert reader._read_authenticated_fd(fd, UID, held.keys, NAMESPACE) == ("CORRUPT", None)
    assert called == []


def test_relative_open_retains_the_original_parent_after_ancestor_rename(held: Held) -> None:
    renamed = held.directory.with_name(held.directory.name + "-moved")
    held.paths.append(renamed)
    held.directory.rename(renamed)
    held.directory.mkdir(mode=0o700)
    replacement = held.directory / "vault.tv1"
    replacement.write_bytes(frame(held.key, 8))
    replacement.chmod(0o600)
    _, opened, fd = held.open()
    assert opened is not None
    assert fd is not None
    assert opened[0].generation == 7
    assert assert_open(fd).st_ino == (renamed / "vault.tv1").stat().st_ino
    assert assert_open(fd).st_ino != replacement.stat().st_ino
    assert os.pread(fd, len(held.data) + 1, 0) == held.data
    assert (
        open_index_file(replacement.read_bytes(), held.keys, expected_namespace=NAMESPACE)[
            0
        ].generation
        == 8
    )


def test_post_snapshot_primary_rename_may_return_historical_same_fd_facts(
    held: Held, monkeypatch: pytest.MonkeyPatch
) -> None:
    authenticate = reader._authenticate
    seen: list[bytes] = []

    def replace_then_authenticate(
        data: bytes, keys: tuple[Subkeys, ...] | None, namespace: str | None
    ) -> tuple[str, reader._Opened | None]:
        seen.append(data)
        path = held.directory / "new-primary"
        path.write_bytes(frame(held.key, 8))
        path.chmod(0o600)
        path.replace(held.directory / "vault.tv1")
        return authenticate(data, keys, namespace)

    monkeypatch.setattr(reader, "_authenticate", replace_then_authenticate)
    _, opened, fd = held.open()
    assert opened is not None
    assert fd is not None
    assert seen == [held.data]
    assert opened[0].generation == 7
    assert assert_open(fd).st_ino != (held.directory / "vault.tv1").stat().st_ino
    assert os.pread(fd, len(held.data) + 1, 0) == held.data
    assert (
        open_index_file(
            (held.directory / "vault.tv1").read_bytes(), held.keys, expected_namespace=NAMESPACE
        )[0].generation
        == 8
    )


def test_short_reads_join_once_for_original_authentication(
    held: Held, monkeypatch: pytest.MonkeyPatch
) -> None:
    authenticate = reader._authenticate
    calls: list[bytes] = []
    requests: list[int] = []

    def short(fd: int, count: int) -> bytes:
        requests.append(count)
        return os.read(fd, min(count, 7))

    def checked(
        data: bytes, keys: tuple[Subkeys, ...] | None, namespace: str | None
    ) -> tuple[str, reader._Opened | None]:
        calls.append(data)
        return authenticate(data, keys, namespace)

    monkeypatch.setattr(reader, "_read", short)
    monkeypatch.setattr(reader, "_authenticate", checked)
    _, opened, fd = held.open()
    assert opened is not None
    assert fd is not None
    assert opened[0].generation == 7
    assert len(requests) > 2
    assert max(requests) == MAX_FILE_BYTES + 1
    assert all(0 < count <= MAX_FILE_BYTES + 1 for count in requests)
    assert calls == [held.data]
    assert_open(fd)


@pytest.mark.parametrize("case", ["oversize-before-read", "grow-on-read", "short-eof", "in-place"])
def test_bounds_and_snapshot_refusals_precede_authentication_and_keep_owned_fd(
    held: Held, case: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    reads: list[int] = []
    authenticated: list[bytes] = []
    primary = held.directory / "vault.tv1"
    before = primary.stat()
    if case == "oversize-before-read":
        primary.write_bytes(b"x" * (MAX_FILE_BYTES + 1))
    original_read = os.read

    def altered(fd: int, count: int) -> bytes:
        reads.append(count)
        if case == "grow-on-read":
            with primary.open("ab") as stream:
                stream.write(b"x" * (MAX_FILE_BYTES + 1))
        elif case == "short-eof":
            return original_read(fd, len(held.data) - 1) if len(reads) == 1 else b""
        elif case == "in-place" and len(reads) == 1:
            primary.write_bytes(frame(held.key, 8))
            os.utime(primary, ns=(before.st_atime_ns, before.st_mtime_ns + 1))
        return original_read(fd, count)

    def forbidden(data: bytes, *_args: object) -> None:
        authenticated.append(data)
        raise AssertionError("unstable or unbounded data reached authentication")

    monkeypatch.setattr(reader, "_read", altered)
    monkeypatch.setattr(reader, "_authenticate", forbidden)
    reason, opened, fd = held.open()
    assert reason == "CORRUPT"
    assert opened is None
    assert fd is not None
    assert held.owned == [fd]
    assert_open(fd)
    assert authenticated == []
    if case == "oversize-before-read":
        assert reads == []
    elif case == "grow-on-read":
        assert reads == [MAX_FILE_BYTES + 1]
    elif case == "in-place":
        assert primary.stat().st_mtime_ns != before.st_mtime_ns


@pytest.mark.parametrize(
    ("case", "reason"),
    [
        ("format", "FORMAT"),
        ("empty", "MISSING"),
        ("wrong", "WRONG"),
        ("auth", "CORRUPT"),
        ("namespace", "NAME"),
        ("invalid-keys", "UNAVAILABLE"),
    ],
)
def test_original_framing_key_auth_namespace_precedence_retains_the_same_fd(
    held: Held, case: str, reason: str
) -> None:
    keys: tuple[Subkeys, ...] | None = held.keys
    namespace: str | None = NAMESPACE
    data = held.data
    if case == "format":
        data, keys, namespace = b"!" + data[1:], None, None
    elif case == "empty":
        keys, namespace = (), None
    elif case == "wrong":
        keys, namespace = (synthetic_keys(2),), None
    elif case == "auth":
        data, namespace = data[:-1] + bytes([data[-1] ^ 1]), None
    elif case == "namespace":
        namespace = "not/trader"
    else:
        keys = None
    (held.directory / "vault.tv1").write_bytes(data)
    actual, opened, fd = held.open(keys=keys, namespace=namespace)
    assert actual == reason
    assert opened is None
    assert fd is not None
    assert held.owned == [fd]
    assert_open(fd)
    assert os.pread(fd, len(data) + 1, 0) == data


@pytest.mark.parametrize(
    "case", ["absent", "symlink", "fifo", "directory", "wrong-uid", "bad-parent"]
)
def test_primary_open_metadata_and_absence_keep_exact_owned_fd_status(
    held: Held, case: str
) -> None:
    primary = held.directory / "vault.tv1"
    changes: dict[str, Any] = {}
    if case in {"absent", "symlink", "fifo", "directory"}:
        primary.unlink()
    if case == "symlink":
        target = held.directory / "target"
        target.write_bytes(held.data)
        target.chmod(0o600)
        primary.symlink_to(target.name)
    elif case == "fifo":
        os.mkfifo(primary, 0o600)
    elif case == "directory":
        primary.mkdir(mode=0o700)
    elif case == "wrong-uid":
        changes["uid"] = UID + 1
    elif case == "bad-parent":
        changes["parent_fd"] = -1
    reason, opened, fd = held.open(**changes)
    expected = (
        "ABSENT" if case == "absent" else "STORAGE" if case == "bad-parent" else "PERMISSIONS"
    )
    assert reason == expected
    assert opened is None
    if case in {"fifo", "directory", "wrong-uid"}:
        assert fd is not None
        assert held.owned == [fd]
        os.fstat(fd)
    else:
        assert fd is None
        assert held.owned == []
    assert os.fstat(held.parent).st_ino == held.directory.stat().st_ino


@pytest.mark.parametrize(
    ("code", "reason"), [(errno.ENOENT, "STORAGE"), (errno.EACCES, "PERMISSIONS")]
)
def test_after_open_enoent_is_not_absent_and_fd_cleanup_remains_callers(
    held: Held, code: int, reason: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(_fd: int, _count: int) -> bytes:
        raise OSError(code, "public synthetic read refusal")

    monkeypatch.setattr(reader, "_read", fail)
    actual, opened, fd = held.open()
    assert actual == reason
    assert opened is None
    assert fd is not None
    assert held.owned == [fd]
    assert_open(fd)
    assert reader._close_once(held.owned, unwinding=False) is False
    assert held.owned == []
    with pytest.raises(OSError, match=rf"\[Errno {errno.EBADF}\]"):
        os.fstat(fd)


@pytest.mark.parametrize("control", [False, True])
def test_registration_failure_closes_unregistered_fd_once_without_closing_parent(
    held: Held, control: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = KeyboardInterrupt("registration-control") if control else MemoryError("registration")
    closed: list[int] = []

    class Refuse(list[int]):
        def append(self, _fd: int) -> None:
            raise original

    def close(fd: int) -> None:
        closed.append(fd)
        os.close(fd)
        raise SystemExit("different-registration-close-control")

    monkeypatch.setattr(reader, "_close", close)
    offered = Refuse()
    if control:
        with pytest.raises(KeyboardInterrupt) as caught:
            held.open(fds=offered)
        assert caught.value is original
    else:
        assert held.open(fds=offered) == ("STORAGE", None, None)
    assert len(closed) == 1
    assert offered == []
    assert held.owned == []
    with pytest.raises(OSError, match=rf"\[Errno {errno.EBADF}\]"):
        os.fstat(closed[0])
    assert os.fstat(held.parent).st_ino == held.directory.stat().st_ino


def test_active_read_control_survives_caller_cleanup_with_a_distinct_control(
    held: Held, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = KeyboardInterrupt("held-read-control")
    closed: list[int] = []

    def read(_fd: int, _count: int) -> bytes:
        raise original

    def close(fd: int) -> None:
        closed.append(fd)
        os.close(fd)
        raise SystemExit("different-owned-close-control")

    monkeypatch.setattr(reader, "_read", read)
    monkeypatch.setattr(reader, "_close", close)

    def run_with_owned_cleanup() -> None:
        try:
            held.open()
        finally:
            reader._close_once(held.owned, unwinding=True)

    with pytest.raises(KeyboardInterrupt) as caught:
        run_with_owned_cleanup()
    assert caught.value is original
    assert len(closed) == 1
    assert held.owned == []
    with pytest.raises(OSError, match=rf"\[Errno {errno.EBADF}\]"):
        os.fstat(closed[0])
    assert os.fstat(held.parent).st_ino == held.directory.stat().st_ino


def test_public_reader_still_closes_all_retained_descriptors_once(
    held: Held, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = reader._open_authenticated_at
    close = reader._close
    returned: list[int] = []
    closed: list[int] = []

    def opened(
        parent_fd: int,
        uid: int,
        keys: tuple[Subkeys, ...] | None,
        namespace: str | None,
        fds: list[int],
    ) -> tuple[str, reader._Opened | None, int | None]:
        result = original(parent_fd, uid, keys, namespace, fds)
        assert result[2] is not None
        returned.append(result[2])
        return result

    def closing(fd: int) -> None:
        closed.append(fd)
        close(fd)

    monkeypatch.setattr(reader, "_open_authenticated_at", opened)
    monkeypatch.setattr(reader, "_close", closing)
    answer = reader.read_index(
        str(held.directory), (held.key,), expected_uid=UID, expected_namespace=NAMESPACE
    )
    assert answer[0].generation == 7
    assert len(returned) == 1
    assert closed.count(returned[0]) == 1
    assert len(set(closed)) == len(closed)
    with pytest.raises(OSError, match=rf"\[Errno {errno.EBADF}\]"):
        os.fstat(returned[0])
    assert_open(held.borrow())


def test_handler_failure_is_not_reclassified_by_a_second_perform_handler(
    held: Held, monkeypatch: pytest.MonkeyPatch
) -> None:
    class ForeignReadError(OSError):
        def __getattribute__(self, name: str) -> Any:
            if name == "errno":
                raise OSError(errno.EACCES, "secondary-handler-fault")
            return super().__getattribute__(name)

    def fail(_fd: int, _count: int) -> bytes:
        raise ForeignReadError

    monkeypatch.setattr(reader, "_read", fail)
    before = set(Path("/proc/self/fd").iterdir())
    with pytest.raises(VaultStorageError, match=r"^STORAGE_UNAVAILABLE$") as caught:
        reader.read_index(
            str(held.directory), (held.key,), expected_uid=UID, expected_namespace=NAMESPACE
        )
    assert caught.value.__context__ is None
    assert caught.value.__cause__ is None
    assert set(Path("/proc/self/fd").iterdir()) == before
    assert os.fstat(held.parent).st_ino == held.directory.stat().st_ino


def test_after_open_ordinary_failure_is_storage_and_returns_the_owned_fd(
    held: Held, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Reviewer addition: the ordinary (non-OSError) branch after open keeps the fd contract."""

    def fail(_fd: int, _count: int) -> bytes:
        raise RuntimeError("public synthetic ordinary read failure")

    monkeypatch.setattr(reader, "_read", fail)
    actual, opened, fd = held.open()
    assert actual == "STORAGE"
    assert opened is None
    assert fd is not None
    assert held.owned == [fd]
    assert_open(fd)
