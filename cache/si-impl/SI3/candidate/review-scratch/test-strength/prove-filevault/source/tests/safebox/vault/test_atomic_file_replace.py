"""Private writer mechanics on synthetic authenticated empty-index files only.

The fixture, not raw integers or the kernel, establishes live held descriptors,
authenticates old/new frames and holds a separate cooperative flock. Controlled
faults are not power-loss/privileged-device or arbitrary same-UID race evidence.
"""

import errno
import fcntl
import os
from collections.abc import Iterator
from contextlib import suppress
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

import trader_safebox.vault.filevault as kernel
from trader_safebox.vault.composition import open_index_file, seal_index_file
from trader_safebox.vault.fileformat import MAX_FILE_BYTES
from trader_safebox.vault.index_codec import make_index
from trader_safebox.vault.subkeys import Subkeys

TOKEN = "0123456789abcdef"
NEW_NAME = f".vault.tv1.{TOKEN}.tmp"
PREV_NAME = f".vault.tv1.{TOKEN}.prev.tmp"
NAMESPACE = "trader"


@dataclass(slots=True)
class World:
    directory: Path
    parent: int
    old: int
    lock: int
    old_data: bytes
    new_data: bytes
    prior_data: bytes
    keys: Subkeys

    def replace(self, **changes: Any) -> kernel._ReplaceOutcome:
        arguments: dict[str, Any] = {
            "parent_fd": self.parent,
            "old_fd": self.old,
            "prepared": self.new_data,
            "token": TOKEN,
            "expected_uid": os.getuid(),
        }
        arguments.update(changes)
        return kernel._replace_complete_at(**arguments)

    def primary(self) -> bytes:
        return (self.directory / "vault.tv1").read_bytes()

    def previous(self) -> bytes:
        return (self.directory / "vault.tv1.prev").read_bytes()

    def held_old(self) -> bytes:
        return os.pread(self.old, len(self.old_data) + 1, 0)


@pytest.fixture
def world(tmp_path: Path) -> Iterator[World]:
    base = Path("/vault-test")
    assert os.getuid() == 1000
    assert base.stat().st_uid == os.getuid()
    directory = base / tmp_path.name
    directory.mkdir(mode=0o700)
    directory.chmod(0o700)
    # Public synthetic vectors, not real vault material or entry plaintext.
    keys = Subkeys(bytes(range(16)), AESGCM(bytes(range(32))), AESGCM(bytes(reversed(range(32)))))
    index = make_index(NAMESPACE, ())

    def frame(generation: int) -> bytes:
        def nonce(size: int) -> bytes:
            return bytes([generation]) * size

        return seal_index_file(keys, index, generation, 100, nonce, expected_namespace=NAMESPACE)

    frames = tuple(frame(generation) for generation in (40, 41, 42))
    prior_data, old_data, new_data = frames
    for name, data in (("vault.tv1", old_data), ("vault.tv1.prev", prior_data)):
        path = directory / name
        path.write_bytes(data)
        path.chmod(0o600)
    parent = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    old = os.open("vault.tv1", os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=parent)
    lock = os.open(
        "vault.lock", os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_CLOEXEC, 0o600, dir_fd=parent
    )
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    assert (
        open_index_file(os.pread(old, len(old_data) + 1, 0), (keys,), expected_namespace=NAMESPACE)[
            0
        ].generation
        == 41
    )
    assert open_index_file(new_data, (keys,), expected_namespace=NAMESPACE)[0].generation == 42
    held = World(directory, parent, old, lock, old_data, new_data, prior_data, keys)
    try:
        yield held
    finally:
        for fd in (old, lock, parent):
            with suppress(OSError):
                os.close(fd)  # Borrowed-FD oracles own failures, not teardown noise.


@dataclass(slots=True)
class Trace:
    world: World
    fail: str = ""
    events: list[str] = field(default_factory=list)
    roles: dict[int, str] = field(default_factory=dict)
    owned_fds: list[int] = field(default_factory=list)
    parent_syncs: int = 0

    def fault(self, stage: str) -> None:
        if self.fail == stage:
            raise OSError("synthetic-fixed-fault")

    def open(self, path: str, flags: int, mode: int = 0o777, *, dir_fd: int | None = None) -> int:
        role = "new" if path == NEW_NAME else "previous"
        self.events.append(f"open:{role}")
        self.fault(f"open:{role}")
        fd = os.open(path, flags, mode, dir_fd=dir_fd)
        self.roles[fd] = role
        self.owned_fds.append(fd)
        return fd

    def chmod(self, fd: int, mode: int) -> None:
        self.events.append("chmod")
        self.fault("chmod")
        os.fchmod(fd, mode)

    def write(self, fd: int, data: object) -> int:
        self.events.append("write")
        self.fault("write")
        assert type(data) is memoryview
        return os.write(fd, data)

    def fsync(self, fd: int) -> None:
        if fd == self.world.parent:
            self.parent_syncs += 1
            stage = "previous-sync" if self.parent_syncs == 1 else "primary-sync"
        else:
            stage = "file-sync"
        self.events.append(stage)
        self.fault(stage)
        os.fsync(fd)

    def close(self, fd: int) -> None:
        assert fd not in (self.world.parent, self.world.old, self.world.lock)
        stage = f"close:{self.roles[fd]}"
        self.events.append(stage)
        os.close(fd)  # Controlled errors happen after a real close; not unconditional noleak.
        self.fault(stage)

    def link(
        self, source: str, target: str, *, src_dir_fd: int, dst_dir_fd: int, follow_symlinks: bool
    ) -> None:
        assert source == "vault.tv1"
        assert target == PREV_NAME
        assert not follow_symlinks
        assert src_dir_fd == dst_dir_fd == self.world.parent
        self.events.append("link")
        self.fault("link")
        os.link(
            source,
            target,
            src_dir_fd=src_dir_fd,
            dst_dir_fd=dst_dir_fd,
            follow_symlinks=follow_symlinks,
        )

    def replace(self, source: str, target: str, *, src_dir_fd: int, dst_dir_fd: int) -> None:
        stage = "replace:previous" if target == "vault.tv1.prev" else "replace:primary"
        assert src_dir_fd == dst_dir_fd == self.world.parent
        assert (source, target) in ((PREV_NAME, "vault.tv1.prev"), (NEW_NAME, "vault.tv1"))
        self.events.append(stage)
        self.fault(stage)
        os.replace(source, target, src_dir_fd=src_dir_fd, dst_dir_fd=dst_dir_fd)
        self.fault(stage + ":after")

    def install(self, monkeypatch: pytest.MonkeyPatch) -> None:
        for name, value in (
            ("_w_open", self.open),
            ("_w_fchmod", self.chmod),
            ("_w_write", self.write),
            ("_w_fsync", self.fsync),
            ("_w_close", self.close),
            ("_w_link", self.link),
            ("_w_replace", self.replace),
        ):
            monkeypatch.setattr(kernel, name, value)


def assert_borrowed_and_old(world: World) -> None:
    assert world.held_old() == world.old_data
    assert os.fstat(world.parent).st_ino == world.directory.stat().st_ino
    assert os.fstat(world.lock).st_nlink == 1
    assert os.lseek(world.old, 0, os.SEEK_CUR) == 0


def forbid_temporary_open(monkeypatch: pytest.MonkeyPatch) -> list[bool]:
    calls: list[bool] = []

    def donor(*_args: object, **_kwargs: object) -> int:
        calls.append(True)
        raise AssertionError("unsafe metadata reached temporary creation")

    monkeypatch.setattr(kernel, "_w_open", donor)
    return calls


def test_complete_authenticated_replacement_has_ordered_barriers_and_preserves_old_inode(
    world: World,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    os.link(world.directory / "vault.tv1", world.directory / "old-hardlink")
    trace = Trace(world)
    trace.install(monkeypatch)
    outcome = world.replace()
    assert outcome == (
        "REPLACE_RETURNED",
        "REPLACE_RETURNED",
        "PRIMARY_FSYNC_RETURNED",
        False,
        "OK",
        False,
    )
    assert world.primary() == world.new_data
    assert world.previous() == world.old_data
    assert (world.directory / "old-hardlink").read_bytes() == world.old_data
    assert_borrowed_and_old(world)
    assert trace.events == [
        "open:new",
        "chmod",
        "write",
        "file-sync",
        "close:new",
        "link",
        "open:previous",
        "replace:previous",
        "previous-sync",
        "replace:primary",
        "primary-sync",
        "close:previous",
    ]
    assert not (world.directory / NEW_NAME).exists()
    assert not (world.directory / PREV_NAME).exists()
    assert (
        kernel.read_index(
            str(world.directory),
            (world.keys,),
            expected_uid=os.getuid(),
            expected_namespace=NAMESPACE,
        )[0].generation
        == 42
    )
    assert type(outcome) is kernel._ReplaceOutcome
    with pytest.raises(AttributeError):
        object.__setattr__(outcome, "reason", "SHAPE")


@pytest.mark.parametrize(
    "changes",
    [
        {"parent_fd": True},
        {"old_fd": -1},
        {"expected_uid": False},
        {"expected_uid": 2**32 - 1},
        {"prepared": bytearray(b"public")},
        {"prepared": b"x" * (1024 * 1024 + 1)},
        {"token": "../unowned-name"},
        {"token": "A" * 16},
    ],
)
def test_native_shape_refusal_has_no_filesystem_effect(
    world: World, changes: dict[str, object], monkeypatch: pytest.MonkeyPatch
) -> None:
    def donor(*_args: object, **_kwargs: object) -> object:
        raise AssertionError("shape refusal must precede filesystem protocols")

    monkeypatch.setattr(kernel, "_w_fstat", donor)
    outcome = world.replace(**changes)
    assert outcome.primary == "NOT_ATTEMPTED"
    assert outcome.reason == "SHAPE"
    assert outcome.previous == "UNCHANGED"
    assert not outcome.cleanup_failed
    assert world.primary() == world.old_data
    assert world.previous() == world.prior_data


def test_foreign_native_subclasses_are_refused_without_their_protocols(world: World) -> None:
    calls: list[str] = []

    class Text(str):
        __slots__ = ()

        def __len__(self) -> int:
            calls.append("text")
            raise AssertionError

    class Data(bytes):
        def __len__(self) -> int:
            calls.append("bytes")
            raise AssertionError

    class Descriptor(int):
        def __ge__(self, other: object) -> bool:
            calls.append("compare")
            raise AssertionError

    for changes in (
        {"token": Text(TOKEN)},
        {"prepared": Data(b"x")},
        {"parent_fd": Descriptor(world.parent)},
    ):
        assert world.replace(**changes).reason == "SHAPE"
    assert calls == []
    assert world.primary() == world.old_data


@pytest.mark.parametrize(
    "entry",
    [
        "primary-symlink",
        "primary-fifo",
        "previous-symlink",
        "previous-directory",
        "primary-mode",
        "directory-mode",
    ],
)
def test_unsafe_metadata_refuses_before_temporary_creation(
    world: World,
    entry: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = forbid_temporary_open(monkeypatch)
    primary, previous = world.directory / "vault.tv1", world.directory / "vault.tv1.prev"
    if entry == "directory-mode":
        world.directory.chmod(0o750)
    elif entry == "primary-mode":
        primary.chmod(0o1600)
    elif entry.startswith("primary"):
        held_link = world.directory / "public-held-old-link"
        if entry.endswith("symlink"):
            os.link(primary, held_link)
        primary.unlink()
        if entry.endswith("symlink"):
            primary.symlink_to(held_link.name)
        else:
            os.mkfifo(primary, 0o600)
    else:
        previous.unlink()
        if entry.endswith("symlink"):
            previous.symlink_to("vault.tv1")
        else:
            previous.mkdir(mode=0o700)
    outcome = world.replace()
    assert outcome.reason == "PERMISSIONS"
    assert outcome.primary == "NOT_ATTEMPTED"
    assert not (world.directory / NEW_NAME).exists()
    assert not (world.directory / PREV_NAME).exists()
    assert world.held_old() == world.old_data
    assert calls == []


@pytest.mark.parametrize("umask", [0, 0o777])
def test_temporary_mode_is_exact_independent_of_umask(world: World, umask: int) -> None:
    before = os.umask(umask)
    try:
        outcome = world.replace()
    finally:
        os.umask(before)
    assert outcome.reason == "OK"
    assert (world.directory / "vault.tv1").stat().st_mode & 0o7777 == 0o600
    assert (world.directory / "vault.tv1.prev").stat().st_mode & 0o7777 == 0o600


def test_short_native_writes_reconstruct_the_complete_file(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    counts: list[int] = []

    def write(fd: int, data: memoryview) -> int:
        written = os.write(fd, data[:7])
        counts.append(written)
        return written

    monkeypatch.setattr(kernel, "_w_write", write)
    assert world.replace().reason == "OK"
    assert len(counts) > 1
    assert sum(counts) == len(world.new_data)
    assert world.primary() == world.new_data
    assert world.previous() == world.old_data


@pytest.mark.parametrize("reported", [0, -1, True, 2**63])
def test_invalid_write_count_never_reaches_primary_or_previous(
    world: World, reported: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[bool] = []

    def write(_fd: int, _data: object) -> int:
        calls.append(True)
        return reported

    monkeypatch.setattr(kernel, "_w_write", write)
    outcome = world.replace()
    assert outcome.reason == "STORAGE"
    assert outcome.primary == "NOT_ATTEMPTED"
    assert outcome.previous == "UNCHANGED"
    assert calls == [True]
    assert world.primary() == world.old_data
    assert world.previous() == world.prior_data


@pytest.mark.parametrize(
    ("stage", "primary", "previous", "barrier"),
    [
        ("open:new", "NOT_ATTEMPTED", "UNCHANGED", "NONE"),
        ("chmod", "NOT_ATTEMPTED", "UNCHANGED", "NONE"),
        ("write", "NOT_ATTEMPTED", "UNCHANGED", "NONE"),
        ("file-sync", "NOT_ATTEMPTED", "UNCHANGED", "NONE"),
        ("close:new", "NOT_ATTEMPTED", "UNCHANGED", "NONE"),
        ("link", "NOT_ATTEMPTED", "UNCHANGED", "NONE"),
        ("open:previous", "NOT_ATTEMPTED", "UNCHANGED", "NONE"),
        ("replace:previous", "NOT_ATTEMPTED", "ATTEMPTED_UNKNOWN", "NONE"),
        ("previous-sync", "NOT_ATTEMPTED", "REPLACE_RETURNED", "NONE"),
        ("replace:primary", "ATTEMPTED_UNKNOWN", "REPLACE_RETURNED", "PREVIOUS_FSYNC_RETURNED"),
        ("primary-sync", "REPLACE_RETURNED", "REPLACE_RETURNED", "PREVIOUS_FSYNC_RETURNED"),
        ("close:previous", "REPLACE_RETURNED", "REPLACE_RETURNED", "PRIMARY_FSYNC_RETURNED"),
    ],
)
def test_every_stage_failure_retains_truthful_commit_facts_without_replay(
    world: World,
    stage: str,
    primary: str,
    previous: str,
    barrier: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    trace = Trace(world, stage)
    trace.install(monkeypatch)
    outcome = world.replace()
    assert (outcome.primary, outcome.previous, outcome.barrier) == (primary, previous, barrier)
    assert outcome.reason == "STORAGE"
    assert world.primary() == (world.new_data if primary == "REPLACE_RETURNED" else world.old_data)
    assert world.previous() == (
        world.old_data if previous == "REPLACE_RETURNED" else world.prior_data
    )
    assert trace.events.count("replace:primary") <= 1
    assert trace.events.count("replace:previous") <= 1
    assert not (world.directory / NEW_NAME).exists()
    assert not (world.directory / PREV_NAME).exists()
    assert_borrowed_and_old(world)
    if stage == "close:previous":
        assert outcome.cleanup_failed
        assert outcome.barrier == "PRIMARY_FSYNC_RETURNED"
        assert world.primary() == world.new_data  # Non-OK must not invite mutator replay.


@pytest.mark.parametrize("target", ["previous", "primary"])
def test_replace_completed_then_raised_stays_unknown_without_rollback(
    world: World, target: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    trace = Trace(world, f"replace:{target}:after")
    trace.install(monkeypatch)
    outcome = world.replace()
    if target == "previous":
        assert outcome.primary == "NOT_ATTEMPTED"
        assert outcome.previous == "ATTEMPTED_UNKNOWN"
        assert outcome.barrier == "NONE"
        assert world.primary() == world.old_data
    else:
        assert outcome.primary == "ATTEMPTED_UNKNOWN"
        assert outcome.previous == "REPLACE_RETURNED"
        assert outcome.barrier == "PREVIOUS_FSYNC_RETURNED"
        assert world.primary() == world.new_data
    assert world.previous() == world.old_data
    assert outcome.reason == "STORAGE"
    assert trace.events.count(f"replace:{target}") == 1
    assert_borrowed_and_old(world)


@pytest.mark.parametrize(
    ("name", "hardlink"), [(NEW_NAME, False), (PREV_NAME, False), (PREV_NAME, True)]
)
def test_exclusive_collision_is_never_owned_even_with_matching_old_inode(
    world: World, name: str, hardlink: bool
) -> None:
    path = world.directory / name
    if hardlink:
        os.link(world.directory / "vault.tv1", path)
    else:
        path.write_bytes(b"public-foreign-collision")
        path.chmod(0o600)
    identity, data = path.stat().st_ino, path.read_bytes()
    outcome = world.replace()
    assert outcome.reason == "STORAGE"
    assert outcome.primary == "NOT_ATTEMPTED"
    assert path.stat().st_ino == identity
    assert path.read_bytes() == data
    assert world.primary() == world.old_data
    assert world.previous() == world.prior_data


@pytest.mark.parametrize("operation", ["open", "link"])
def test_completed_then_raised_creation_leaves_unregistered_orphan(
    world: World, operation: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Wrapper faults exceed native failure semantics intentionally. A returned
    # unknown FD is retained by the TEST only, so it can be closed after oracle.
    unknown: list[int] = []
    if operation == "open":

        def create(path: str, flags: int, mode: int = 0o777, *, dir_fd: int | None = None) -> int:
            unknown.append(os.open(path, flags, mode, dir_fd=dir_fd))
            raise OSError("creation-effect-before-refusal")

        monkeypatch.setattr(kernel, "_w_open", create)
    else:

        def link(
            source: str, target: str, *, src_dir_fd: int, dst_dir_fd: int, follow_symlinks: bool
        ) -> None:
            os.link(
                source,
                target,
                src_dir_fd=src_dir_fd,
                dst_dir_fd=dst_dir_fd,
                follow_symlinks=follow_symlinks,
            )
            raise OSError("link-effect-before-refusal")

        monkeypatch.setattr(kernel, "_w_link", link)
    try:
        outcome = world.replace()
        orphan = world.directory / (NEW_NAME if operation == "open" else PREV_NAME)
        assert outcome.possible_orphan
        assert outcome.primary == "NOT_ATTEMPTED"
        assert outcome.reason == "STORAGE"
        assert orphan.exists()
        assert world.primary() == world.old_data
        assert world.previous() == world.prior_data
    finally:
        for fd in unknown:
            os.close(fd)


def test_registration_failure_closes_unregistered_fd_once_but_leaves_unowned_name(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    class RefuseAppend(list[int]):
        def append(self, _fd: int) -> None:
            raise MemoryError("synthetic-registration")

    original = kernel._register_write_fd
    registered: list[int] = []
    closed: list[int] = []

    def register(fd: int, _fds: list[int]) -> None:
        registered.append(fd)
        original(fd, RefuseAppend())

    def close(fd: int) -> None:
        closed.append(fd)
        os.close(fd)

    monkeypatch.setattr(kernel, "_register_write_fd", register)
    monkeypatch.setattr(kernel, "_w_close", close)
    outcome = world.replace()
    assert len(registered) == 1
    assert closed == registered
    assert outcome.possible_orphan
    assert outcome.reason == "STORAGE"
    assert (world.directory / NEW_NAME).exists()
    assert world.primary() == world.old_data
    with pytest.raises(OSError, match=rf"\[Errno {errno.EBADF}\]") as caught:
        os.fstat(registered[0])
    assert caught.value.errno == errno.EBADF


def test_foreign_substitution_before_cleanup_identity_check_is_preserved(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    def write(_fd: int, _data: object) -> int:
        path = world.directory / NEW_NAME
        path.unlink()
        path.write_bytes(b"public-foreign-replacement")
        path.chmod(0o600)
        return 0

    monkeypatch.setattr(kernel, "_w_write", write)
    outcome = world.replace()
    assert outcome.reason == "STORAGE"
    assert outcome.cleanup_failed
    assert outcome.possible_orphan
    assert (world.directory / NEW_NAME).read_bytes() == b"public-foreign-replacement"
    assert world.primary() == world.old_data
    assert world.previous() == world.prior_data


def test_cleanup_unlink_failure_leaves_artifact_without_erasing_failure_stage(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    attempts: list[str] = []
    monkeypatch.setattr(kernel, "_w_write", lambda _fd, _data: 0)

    def unlink(name: str, *, dir_fd: int) -> None:
        assert dir_fd == world.parent
        attempts.append(name)
        raise OSError("synthetic-unlink")

    monkeypatch.setattr(kernel, "_w_unlink", unlink)
    outcome = world.replace()
    assert attempts == [NEW_NAME]
    assert outcome.cleanup_failed
    assert outcome.primary == "NOT_ATTEMPTED"
    assert outcome.reason == "STORAGE"
    assert (world.directory / NEW_NAME).exists()
    assert world.primary() == world.old_data
    # possible_orphan=False is not a guarantee that every temporary name vanished.


def test_held_parent_rename_uses_the_original_directory(world: World) -> None:
    moved = world.directory.with_name(world.directory.name + "-moved")
    world.directory.rename(moved)
    world.directory = moved
    assert world.replace().reason == "OK"
    assert world.primary() == world.new_data
    assert world.previous() == world.old_data
    assert_borrowed_and_old(world)


def test_active_process_control_wins_and_remaining_owned_cleanup_is_attempted(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[str] = []

    class Stop(BaseException):
        pass

    original = Stop("original-control")

    def write(_fd: int, _data: object) -> int:
        raise original

    def close(fd: int) -> None:
        os.close(fd)
        seen.append("close")
        raise KeyboardInterrupt

    def unlink(name: str, *, dir_fd: int) -> None:
        os.unlink(name, dir_fd=dir_fd)
        seen.append("unlink")

    monkeypatch.setattr(kernel, "_w_write", write)
    monkeypatch.setattr(kernel, "_w_close", close)
    monkeypatch.setattr(kernel, "_w_unlink", unlink)
    with pytest.raises(Stop) as caught:
        world.replace()
    assert caught.value is original
    assert seen == ["close", "unlink"]
    assert world.primary() == world.old_data
    assert world.previous() == world.prior_data
    assert_borrowed_and_old(world)


def test_outcome_retains_only_closed_scalar_facts_and_no_foreign_text(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    offered = "public-untrusted-error-marker"

    def write(_fd: int, _data: object) -> int:
        raise OSError(offered)

    monkeypatch.setattr(kernel, "_w_write", write)
    outcome = world.replace()
    assert type(outcome) is kernel._ReplaceOutcome
    assert len(outcome) == 6
    assert all(
        type(value) is str
        for value in (outcome.primary, outcome.previous, outcome.barrier, outcome.reason)
    )
    assert type(outcome.cleanup_failed) is type(outcome.possible_orphan) is bool
    rendered = repr(outcome)
    assert offered not in rendered
    assert TOKEN not in rendered
    assert str(world.directory) not in rendered
    assert outcome.reason == "STORAGE"
    assert world.primary() == world.old_data


def test_control_from_errno_handler_survives_a_distinct_cleanup_control(
    world: World,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = KeyboardInterrupt("original-errno-control")
    seen: list[str] = []

    class ForeignStorageError(OSError):
        def __getattribute__(self, name: str) -> Any:
            if name == "errno":
                seen.append("errno")
                raise original
            return super().__getattribute__(name)

    def fsync(_fd: int) -> None:
        seen.append("file-sync")
        raise ForeignStorageError

    def close(fd: int) -> None:
        os.close(fd)
        seen.append("close")
        raise SystemExit("different-cleanup-control")

    def unlink(name: str, *, dir_fd: int) -> None:
        os.unlink(name, dir_fd=dir_fd)
        seen.append("unlink")

    monkeypatch.setattr(kernel, "_w_fsync", fsync)
    monkeypatch.setattr(kernel, "_w_close", close)
    monkeypatch.setattr(kernel, "_w_unlink", unlink)
    with pytest.raises(KeyboardInterrupt) as caught:
        world.replace()
    assert caught.value is original
    assert seen == ["file-sync", "errno", "close", "unlink"]
    assert not (world.directory / NEW_NAME).exists()
    assert world.primary() == world.old_data
    assert world.previous() == world.prior_data
    assert_borrowed_and_old(world)


def test_first_cleanup_control_propagates_after_remaining_owned_names_are_attempted(
    world: World,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = SystemExit("first-cleanup-control")
    seen: list[str] = []

    def write(_fd: int, _data: object) -> int:
        return 0

    def close(fd: int) -> None:
        os.close(fd)
        seen.append("close")
        raise original

    def unlink(name: str, *, dir_fd: int) -> None:
        os.unlink(name, dir_fd=dir_fd)
        seen.append("unlink")
        raise KeyboardInterrupt("later-cleanup-control")

    monkeypatch.setattr(kernel, "_w_write", write)
    monkeypatch.setattr(kernel, "_w_close", close)
    monkeypatch.setattr(kernel, "_w_unlink", unlink)
    with pytest.raises(SystemExit) as caught:
        world.replace()
    assert caught.value is original
    assert seen == ["close", "unlink"]
    assert world.primary() == world.old_data
    assert world.previous() == world.prior_data
    assert_borrowed_and_old(world)


def test_wrong_explicit_expected_uid_refuses_before_creating_a_name(
    world: World,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = forbid_temporary_open(monkeypatch)
    outcome = world.replace(expected_uid=os.getuid() + 1)
    assert outcome.reason == "PERMISSIONS"
    assert outcome.primary == "NOT_ATTEMPTED"
    assert not (world.directory / NEW_NAME).exists()
    assert not (world.directory / PREV_NAME).exists()
    assert world.primary() == world.old_data
    assert world.previous() == world.prior_data
    assert calls == []


def test_different_regular_primary_inode_refuses_the_stale_borrowed_old_fd(
    world: World,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = forbid_temporary_open(monkeypatch)
    other = world.directory / "public-other-frame"
    other.write_bytes(world.new_data)
    other.chmod(0o600)
    other.replace(world.directory / "vault.tv1")
    outcome = world.replace()
    assert outcome.reason == "PERMISSIONS"
    assert outcome.primary == "NOT_ATTEMPTED"
    assert world.primary() == world.new_data
    assert world.previous() == world.prior_data
    assert not (world.directory / NEW_NAME).exists()
    assert world.held_old() == world.old_data
    assert calls == []


def test_substituted_temp_before_primary_guard_is_preserved_without_publication(
    world: World,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    parent_syncs: list[bool] = []

    def fsync(fd: int) -> None:
        os.fsync(fd)
        if fd == world.parent:
            parent_syncs.append(True)
            path = world.directory / NEW_NAME
            path.unlink()
            path.write_bytes(b"public-foreign-after-previous-barrier")
            path.chmod(0o600)

    monkeypatch.setattr(kernel, "_w_fsync", fsync)
    outcome = world.replace()
    assert outcome.reason == "PERMISSIONS"
    assert outcome.primary == "NOT_ATTEMPTED"
    assert outcome.previous == "REPLACE_RETURNED"
    assert outcome.barrier == "PREVIOUS_FSYNC_RETURNED"
    assert outcome.cleanup_failed
    assert outcome.possible_orphan
    assert parent_syncs == [True]
    assert (world.directory / NEW_NAME).read_bytes() == b"public-foreign-after-previous-barrier"
    assert world.primary() == world.old_data
    assert world.previous() == world.old_data


def test_shape_checks_accept_every_boundary_value() -> None:
    """Reviewer addition: fd 0, uid 0, uid 2**32 - 2 and a MAX_FILE_BYTES frame are valid.

    Only the (uid_t)-1 sentinel and one byte more than the frame limit are refused.
    """
    largest = 2**32 - 2
    for uid in (0, largest):
        assert kernel._components("/vault-test/x", uid) == ("vault-test", "x")
        assert kernel._write_shape(0, 0, bytes(MAX_FILE_BYTES), TOKEN, uid) is True
    assert kernel._components("/vault-test/x", largest + 1) is None
    assert kernel._write_shape(0, 0, b"", TOKEN, largest + 1) is False
    assert kernel._write_shape(0, 0, bytes(MAX_FILE_BYTES + 1), TOKEN, 0) is False


def test_close_failure_after_an_answer_is_the_storage_pair(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Reviewer addition: a failed owned-FD close withdraws an otherwise returned answer."""
    answer = object()

    def perform(*_args: object) -> tuple[str, object]:
        return "OK", answer

    def close_once(_fds: list[int], *, unwinding: bool) -> bool:
        del unwinding
        return True

    monkeypatch.setattr(kernel, "_perform", perform)
    monkeypatch.setattr(kernel, "_close_once", close_once)
    assert kernel._io_closed(("vault-test",), os.getuid(), None, None) == ("STORAGE", None)


def test_primary_swapped_before_the_previous_link_is_refused(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Reviewer addition: the linked previous must be the held old inode, not a swapped name."""
    real_link = kernel._w_link

    def swap_then_link(*args: Any, **kwargs: Any) -> None:
        swapped = world.directory / "swapped"
        swapped.write_bytes(world.old_data)
        swapped.chmod(0o600)
        swapped.replace(world.directory / "vault.tv1")
        real_link(*args, **kwargs)

    monkeypatch.setattr(kernel, "_w_link", swap_then_link)
    outcome = world.replace()
    assert outcome.reason == "PERMISSIONS"
    assert outcome.primary == "NOT_ATTEMPTED"
    assert outcome.previous == "UNCHANGED"
    assert world.previous() == world.prior_data


def test_first_replace_without_a_previous_file_succeeds(world: World) -> None:
    """Reviewer addition: a missing vault.tv1.prev is a valid first-rotation state."""
    (world.directory / "vault.tv1.prev").unlink()
    outcome = world.replace()
    assert outcome.reason == "OK"
    assert outcome.primary == "REPLACE_RETURNED"
    assert world.primary() == world.new_data
    assert world.previous() == world.old_data


@pytest.mark.parametrize(
    ("code", "reason"), [(errno.EACCES, "PERMISSIONS"), (errno.EIO, "STORAGE")]
)
def test_link_os_error_maps_to_the_fixed_reason(
    world: World, monkeypatch: pytest.MonkeyPatch, code: int, reason: str
) -> None:
    """Reviewer addition: the writer's errno mapping is observable in the outcome reason."""

    def fail(*_args: Any, **_kwargs: Any) -> None:
        raise OSError(code, "synthetic")

    monkeypatch.setattr(kernel, "_w_link", fail)
    outcome = world.replace()
    assert outcome.reason == reason
    assert outcome.primary == "NOT_ATTEMPTED"
    assert world.primary() == world.old_data


class _FullList(list[int]):
    def append(self, _fd: int) -> None:
        raise MemoryError


def test_failed_fd_registration_closes_the_fd_and_reraises() -> None:
    """Reviewer addition: a registration failure closes the unregistered FD and propagates."""
    fd = os.open("/dev/null", os.O_RDONLY | os.O_CLOEXEC)
    with pytest.raises(MemoryError):
        kernel._register_write_fd(fd, _FullList())
    with pytest.raises(OSError, match="Bad file descriptor"):
        os.fstat(fd)


@pytest.mark.parametrize("size", [0, MAX_FILE_BYTES])
def test_old_primary_size_bounds_are_inclusive(world: World, size: int) -> None:
    """Reviewer addition: the held old primary may be empty or exactly MAX_FILE_BYTES long."""
    os.truncate(world.directory / "vault.tv1", size)
    outcome = world.replace()
    assert outcome.reason == "OK"
    assert world.primary() == world.new_data
    assert len(world.previous()) == size


def test_short_positive_writes_are_continued(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    """Reviewer addition: a one-byte native write is progress, not a refusal."""
    real_write = kernel._w_write

    def trickle(fd: int, data: Any) -> int:
        return real_write(fd, bytes(data[:1]))

    monkeypatch.setattr(kernel, "_w_write", trickle)
    outcome = world.replace()
    assert outcome.reason == "OK"
    assert world.primary() == world.new_data
