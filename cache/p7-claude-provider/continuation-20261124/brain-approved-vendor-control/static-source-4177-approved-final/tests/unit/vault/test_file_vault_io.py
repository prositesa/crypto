"""Real Linux transaction ownership using synthetic keys and private pytest paths.

The unchanged Linux gate provides /scratch owned by its test UID and creates a
private pytest tmp_path below it. Tests never redirect the real /data vault or
change permissions on an ancestor.
Controlled process death is not physical power-loss evidence.
"""

import errno
import fcntl
import multiprocessing
import os
import signal
import stat
import threading
import traceback
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import pytest

from trader.admin.vault import filevault as owner
from trader.admin.vault.errors import (
    InvalidNameError,
    SecretNotFoundError,
    SecretWipedError,
    VaultBusyError,
    VaultCommittedCleanupError,
    VaultCommitUncertainError,
    VaultExistsError,
    VaultFileAbsentError,
    VaultFileCorruptError,
    VaultPermissionError,
    VaultStorageError,
    VaultUnavailableError,
)
from trader.admin.vault.fileformat import (
    MAX_FILE_BYTES,
    FileKeys,
    Subkeys,
    VaultIndex,
    derive,
    make_index,
    open_index_file,
    seal_entry_record,
    seal_index_file,
)
from trader.admin.vault.secret import Secret
from trader.admin.vault.vaultkey import IntakeProblem, VaultKey
from trader_domain.clock import ManualClock, SystemClock

NAMESPACE = "trader-test-owner"


def synthetic_keys(value: int = 1, *, next_value: int | None = None) -> FileKeys:
    key = VaultKey(bytes([value]) * 32)
    next_key = None if next_value is None else VaultKey(bytes([next_value]) * 32)
    try:
        return FileKeys(derive(key), None if next_key is None else derive(next_key), ())
    finally:
        key.wipe()
        if next_key is not None:
            next_key.wipe()


@dataclass
class World:
    directory: Path
    keys: FileKeys
    clock: ManualClock
    vault: owner.FileVault

    def reopen(self, *, keys: FileKeys | None = None, real_clock: bool = False) -> owner.FileVault:
        return owner.FileVault(
            str(self.directory),
            self.keys if keys is None else keys,
            expected_uid=os.getuid(),
            namespace=NAMESPACE,
            clock=SystemClock() if real_clock else self.clock,
        )

    def store(self, name: str, value: bytes) -> None:
        with Secret(value) as secret:
            self.vault.store(name, secret)

    def fetch(self, name: str) -> bytes:
        with self.vault.fetch(name) as secret:
            return secret.reveal()


@pytest.fixture
def world(tmp_path: Path) -> World:
    base = tmp_path
    assert os.getuid() == 1000
    assert base.stat().st_uid == os.getuid()
    assert stat.S_IMODE(base.stat().st_mode) == 0o700
    directory = base / "owner"
    directory.mkdir(mode=0o700)
    directory.chmod(0o700)
    keys = synthetic_keys()
    clock = ManualClock(100)
    vault = owner.FileVault.create(
        str(directory), keys, expected_uid=os.getuid(), namespace=NAMESPACE, clock=clock
    )
    return World(directory, keys, clock, vault)


def test_explicit_create_and_crud_preserve_the_vault_protocol(world: World) -> None:
    assert world.vault.namespace == NAMESPACE
    assert world.vault.target_name("alpha") == f"{NAMESPACE}/alpha"
    assert world.vault.generation() == 1
    assert world.vault.names() == ()
    with Secret(b"synthetic-value") as caller:
        world.vault.store("alpha", caller)
        assert not caller.is_wiped
        assert caller.reveal() == b"synthetic-value"
    world.store("beta", b"second")
    assert world.vault.names() == ("alpha", "beta")
    assert world.vault.names("al") == ("alpha",)
    assert world.fetch("alpha") == b"synthetic-value"
    assert world.vault.check().entry_count == 2
    assert world.vault.exists("alpha")
    assert world.vault.delete("alpha") is True
    generation = world.vault.generation()
    assert world.vault.delete("alpha") is False
    assert world.vault.generation() == generation
    with pytest.raises(SecretNotFoundError):
        world.vault.fetch("alpha")


def test_open_and_store_never_implicitly_create_a_primary(world: World) -> None:
    primary = world.directory / "vault.tv1"
    primary.unlink()
    vault = world.reopen()
    assert vault.status().state is owner.VaultState.ABSENT
    with Secret(b"synthetic") as value, pytest.raises(VaultFileAbsentError):
        vault.store("alpha", value)
    assert not primary.exists()
    with pytest.raises(VaultFileAbsentError):
        owner.FileVault.open(
            str(world.directory),
            world.keys,
            expected_uid=os.getuid(),
            namespace=NAMESPACE,
            clock=world.clock,
        )
    assert not primary.exists()


def test_create_refuses_existing_primary_without_resealing(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    before = (world.directory / "vault.tv1").read_bytes()

    def forbidden(_: int) -> bytes:
        pytest.fail("existing create reached entropy")

    monkeypatch.setattr(owner, "_owner_nonce", forbidden)
    with pytest.raises(VaultExistsError):
        owner.FileVault.create(
            str(world.directory),
            world.keys,
            expected_uid=os.getuid(),
            namespace=NAMESPACE,
            clock=world.clock,
        )
    assert (world.directory / "vault.tv1").read_bytes() == before


@pytest.mark.parametrize("mask", [0, 0o077])
def test_all_created_modes_ignore_the_callers_umask(world: World, mask: int) -> None:
    previous = os.umask(mask)
    try:
        world.store("alpha", b"value")
    finally:
        os.umask(previous)
    assert stat.S_IMODE(world.directory.stat().st_mode) == 0o700
    assert stat.S_IMODE((world.directory / "backup").stat().st_mode) == 0o700
    for path in (
        world.directory / "vault.tv1",
        world.directory / "vault.tv1.prev",
        world.directory / "vault.lock",
    ):
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
        assert path.stat().st_uid == os.getuid()


@pytest.mark.parametrize(
    ("name", "mode"), [("vault.lock", 0o644), ("vault.tv1", 0o644), ("backup", 0o755)]
)
def test_existing_unsafe_modes_are_refused_not_repaired(world: World, name: str, mode: int) -> None:
    path = world.directory / name
    path.chmod(mode)
    try:
        with Secret(b"value") as value, pytest.raises(VaultPermissionError):
            world.vault.store("alpha", value)
        assert stat.S_IMODE(path.stat().st_mode) == mode
    finally:
        path.chmod(0o700 if name == "backup" else 0o600)


@pytest.mark.parametrize("name", ["vault.lock", "vault.tv1", "backup"])
def test_fixed_name_symlinks_are_never_followed(world: World, name: str) -> None:
    path = world.directory / name
    saved = world.directory / f"saved-{name}"
    path.rename(saved)
    path.symlink_to(saved.name, target_is_directory=saved.is_dir())
    try:
        with Secret(b"value") as value, pytest.raises(VaultPermissionError):
            world.vault.store("alpha", value)
    finally:
        path.unlink()
        saved.rename(path)


@pytest.mark.parametrize("kind", ["nonempty", "hardlinked", "fifo"])
def test_lock_must_be_a_fresh_checked_regular_single_link_inode(world: World, kind: str) -> None:
    lock = world.directory / "vault.lock"
    if kind == "nonempty":
        lock.write_bytes(b"x")
    elif kind == "hardlinked":
        os.link(lock, world.directory / "other-lock")
    else:
        lock.unlink()
        os.mkfifo(lock, 0o600)
    with Secret(b"value") as value, pytest.raises(VaultPermissionError):
        world.vault.store("alpha", value)


def test_readers_take_no_writer_lock_and_names_never_decrypt_entries(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    world.store("alpha", b"value")

    def forbidden(*_: object, **__: object) -> None:
        pytest.fail("read-only operation acquired a writer lock")

    monkeypatch.setattr(owner, "_owner_flock", forbidden)
    assert world.vault.status().allows_signing
    assert world.vault.generation() == 2
    assert world.fetch("alpha") == b"value"
    monkeypatch.setattr(owner, "open_entry_record", forbidden)
    assert world.vault.names() == ("alpha",)
    assert world.vault.exists("alpha")


def test_delete_does_not_decrypt_an_entry(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    world.store("alpha", b"value")

    def forbidden(*_: object, **__: object) -> None:
        pytest.fail("delete decrypted an entry")

    monkeypatch.setattr(owner, "open_entry_record", forbidden)
    assert world.vault.delete("alpha")
    assert world.vault.names() == ()


def test_real_busy_path_observes_the_original_five_second_deadline(world: World) -> None:
    fd = os.open(world.directory / "vault.lock", os.O_RDWR | os.O_CLOEXEC)
    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    clock = SystemClock()
    vault = world.reopen(real_clock=True)
    started = clock.monotonic_ns()
    try:
        with Secret(b"value") as value, pytest.raises(VaultBusyError):
            vault.store("alpha", value)
    finally:
        os.close(fd)
    assert clock.monotonic_ns() - started >= 5_000_000_000
    assert not world.vault.exists("alpha")


def test_waits_and_eintr_do_not_restart_the_same_deadline(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    waits: list[float] = []
    calls = 0

    class Waiter:
        def wait(self, timeout: float | None = None) -> bool:
            assert timeout is not None
            waits.append(timeout)
            world.clock.advance_ns(int(timeout * 1_000_000_000))
            return False

    def contend(_: int, __: int) -> None:
        nonlocal calls
        calls += 1
        if calls % 2:
            world.clock.advance_ns(1_000_000)
            raise OSError(errno.EINTR, "synthetic")
        raise BlockingIOError(errno.EAGAIN, "synthetic")

    monkeypatch.setattr(threading, "Event", Waiter)
    monkeypatch.setattr(owner, "_owner_flock", contend)
    started = world.clock.monotonic_ns()
    with Secret(b"value") as value, pytest.raises(VaultBusyError):
        world.vault.store("alpha", value)
    assert world.clock.monotonic_ns() - started == 5_000_000_000
    assert waits
    assert all(0 < value <= 0.025 for value in waits)
    assert calls > len(waits)


def test_real_lock_release_before_the_deadline_allows_one_mutation(world: World) -> None:
    fd = os.open(world.directory / "vault.lock", os.O_RDWR | os.O_CLOEXEC)
    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    released = threading.Event()

    def release() -> None:
        threading.Event().wait(0.075)
        os.close(fd)
        released.set()

    thread = threading.Thread(target=release)
    thread.start()
    try:
        with Secret(b"value") as value:
            world.reopen(real_clock=True).store("alpha", value)
        assert released.is_set()
        assert world.fetch("alpha") == b"value"
        assert world.vault.generation() == 2
    finally:
        thread.join(10)
    assert not thread.is_alive()


def test_backward_monotonic_reading_refuses_without_wait_or_nonce(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    readings = iter((100, 99))

    def reading(_: ManualClock) -> int:
        return next(readings)

    def forbidden(_: int) -> bytes:
        pytest.fail("invalid duration reached nonce")

    monkeypatch.setattr(ManualClock, "monotonic_ns", reading)
    monkeypatch.setattr(owner, "_owner_nonce", forbidden)
    before = (world.directory / "vault.tv1").read_bytes()
    with Secret(b"value") as value, pytest.raises(VaultStorageError):
        world.vault.store("alpha", value)
    assert (world.directory / "vault.tv1").read_bytes() == before


def _write_in_child(directory: str, name: str, barrier: Any, output: Any) -> None:
    keys = synthetic_keys()
    vault = owner.FileVault(
        directory, keys, expected_uid=os.getuid(), namespace=NAMESPACE, clock=SystemClock()
    )
    barrier.wait(timeout=10)
    with Secret(name.encode("ascii")) as value:
        vault.store(name, value)
    output.send((os.getpid(), vault.generation()))
    output.close()


def test_two_processes_open_independent_lock_descriptions_and_lose_no_update(world: World) -> None:
    context = multiprocessing.get_context("fork")
    barrier = context.Barrier(2)
    receives = []
    processes = []
    for name in ("alpha", "beta"):
        receive, send = context.Pipe(duplex=False)
        process = context.Process(
            target=_write_in_child, args=(str(world.directory), name, barrier, send)
        )
        process.start()
        send.close()
        receives.append(receive)
        processes.append(process)
    pids = []
    try:
        for receive in receives:
            assert receive.poll(10), "writer did not return"
            pid, _ = receive.recv()
            pids.append(pid)
        for process in processes:
            process.join(10)
            assert process.exitcode == 0
    finally:
        for process in processes:
            if process.is_alive():
                process.kill()
                process.join(10)
        for receive in receives:
            receive.close()
    assert len(set(pids)) == 2
    assert world.vault.names() == ("alpha", "beta")
    assert world.vault.generation() == 3
    assert world.fetch("alpha") == b"alpha"
    assert world.fetch("beta") == b"beta"


def test_generation_exhaustion_refuses_before_any_nonce(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert world.keys.current is not None
    data = seal_index_file(
        world.keys.current,
        make_index(NAMESPACE, ()),
        2**64 - 1,
        100,
        lambda size: b"q" * size,
        expected_namespace=NAMESPACE,
    )
    primary = world.directory / "vault.tv1"
    primary.unlink()
    primary.write_bytes(data)
    primary.chmod(0o600)

    def forbidden(_: int) -> bytes:
        pytest.fail("exhausted generation consumed a nonce")

    monkeypatch.setattr(owner, "_owner_nonce", forbidden)
    with Secret(b"value") as value, pytest.raises(VaultStorageError):
        world.vault.store("alpha", value)
    assert primary.read_bytes() == data


def test_ten_generation_backups_and_interrupted_prune_are_recoverable(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    for ordinal in range(14):
        world.store("alpha", bytes([ordinal + 1]))
    backup = world.directory / "backup"
    assert len(tuple(backup.iterdir())) == 10
    original = owner._prune_backups
    calls = 0

    def fail_after_link(ctx: owner._OwnerContext) -> None:
        nonlocal calls
        calls += 1
        if calls == 2:
            raise OSError("synthetic-prune")
        original(ctx)

    monkeypatch.setattr(owner, "_prune_backups", fail_after_link)
    with Secret(b"last") as value, pytest.raises(VaultCommittedCleanupError):
        world.vault.store("alpha", value)
    assert len(tuple(backup.iterdir())) == 11
    assert world.fetch("alpha") == b"last"
    monkeypatch.setattr(owner, "_prune_backups", original)
    world.store("beta", b"recovered")
    assert len(tuple(backup.iterdir())) == 10
    assert world.fetch("alpha") == b"last"
    assert world.fetch("beta") == b"recovered"


@pytest.mark.parametrize("fault", ["unknown-name", "wrong-generation", "tampered"])
def test_invalid_managed_backup_members_refuse_without_sweeping(world: World, fault: str) -> None:
    backup = world.directory / "backup"
    if fault == "unknown-name":
        bad = backup / "unowned"
        bad.write_bytes(b"unowned")
    elif fault == "wrong-generation":
        bad = backup / "vault.tv1.g000000000002"
        bad.write_bytes((world.directory / "vault.tv1").read_bytes())
    else:
        bad = next(backup.iterdir())
        raw = bytearray(bad.read_bytes())
        raw[-1] ^= 1
        # Replace the backup inode rather than corrupting its primary hard link.
        bad.unlink()
        bad.write_bytes(raw)
    bad.chmod(0o600)
    before = (world.directory / "vault.tv1").read_bytes()
    with Secret(b"value") as value, pytest.raises(VaultUnavailableError):
        world.vault.store("alpha", value)
    assert bad.exists()
    assert (world.directory / "vault.tv1").read_bytes() == before


def test_rotation_reseals_all_entries_and_removes_managed_old_key_history(world: World) -> None:
    world.store("alpha", b"first")
    world.store("beta", b"second")
    keys = synthetic_keys(next_value=2)
    rotating = world.reopen(keys=keys)
    before = rotating.generation()
    receipt = rotating.rotate()
    assert receipt.committed
    assert receipt.generation == before + 1
    assert rotating.status().state is owner.VaultState.OPEN_UNDER_NEXT_KEY
    assert not (world.directory / "vault.tv1.prev").exists()
    assert len(tuple((world.directory / "backup").iterdir())) == 1
    assert world.vault.status().state is owner.VaultState.KEY_WRONG
    for name, value in (("alpha", b"first"), ("beta", b"second")):
        with rotating.fetch(name) as fetched:
            assert fetched.reveal() == value


def test_restore_authenticates_all_generation_operands_and_ignores_corrupt_header(
    world: World,
) -> None:
    world.store("alpha", b"first")
    source_generation = world.vault.generation()
    world.store("alpha", b"second")
    largest = world.vault.generation()
    primary = world.directory / "vault.tv1"
    corrupt = bytearray(primary.read_bytes())
    corrupt[32:40] = (2**64 - 1).to_bytes(8, "big")
    # Replace, so the authenticated generation backup remains intact.
    primary.unlink()
    primary.write_bytes(corrupt)
    primary.chmod(0o600)
    assert world.vault.status().state is owner.VaultState.FILE_CORRUPT
    receipt = world.vault.restore(owner.BackupSelector(source_generation))
    assert receipt.generation == largest + 1
    assert receipt.committed
    assert world.fetch("alpha") == b"first"
    assert not (world.directory / "vault.tv1.prev").exists()
    assert world.vault.status().allows_signing


def test_absent_restore_uses_authenticated_backup_without_implicit_create(world: World) -> None:
    world.store("alpha", b"first")
    generation = world.vault.generation()
    (world.directory / "vault.tv1").unlink()
    receipt = world.vault.restore(owner.BackupSelector(generation))
    assert receipt.generation == generation + 1
    assert world.fetch("alpha") == b"first"


def test_explicit_export_publishes_exact_ciphertext_once_without_changing_the_vault(
    world: World,
) -> None:
    world.store("alpha", b"synthetic-private-entry")
    destination = world.directory / "export"
    destination.mkdir(mode=0o700)
    destination.chmod(0o700)
    primary = world.directory / "vault.tv1"
    before = primary.read_bytes()
    generation = world.vault.generation()
    receipt = world.vault.export_backup(str(destination), destination_uid=os.getuid())
    exported = destination / receipt.name
    assert receipt.generation == generation
    assert exported.read_bytes() == before
    assert b"synthetic-private-entry" not in exported.read_bytes()
    assert stat.S_IMODE(exported.stat().st_mode) == 0o600
    with pytest.raises(VaultExistsError):
        world.vault.export_backup(str(destination), destination_uid=os.getuid())
    assert exported.read_bytes() == before
    assert primary.read_bytes() == before
    assert world.vault.generation() == generation


def test_restore_generation_overflow_refuses_before_nonce(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert world.keys.current is not None
    generation = 2**64 - 1
    data = seal_index_file(
        world.keys.current,
        make_index(NAMESPACE, ()),
        generation,
        100,
        lambda size: b"r" * size,
        expected_namespace=NAMESPACE,
    )
    path = world.directory / "backup" / f"vault.tv1.g{generation:012d}"
    path.write_bytes(data)
    path.chmod(0o600)
    before = (world.directory / "vault.tv1").read_bytes()

    def forbidden(_: int) -> bytes:
        pytest.fail("overflow restore reached entropy")

    monkeypatch.setattr(owner, "_owner_nonce", forbidden)
    with pytest.raises(VaultStorageError):
        world.vault.restore(owner.BackupSelector(generation))
    assert (world.directory / "vault.tv1").read_bytes() == before


def test_prepublication_write_failure_clears_foreign_context_and_keeps_primary(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    world.store("alpha", b"first")
    before = (world.directory / "vault.tv1").read_bytes()

    def fail(_: int, __: object) -> int:
        raise OSError(errno.EIO, "synthetic-sensitive-write-canary")

    monkeypatch.setattr(owner, "_w_write", fail)
    with Secret(b"second") as value, pytest.raises(VaultStorageError) as caught:
        world.vault.store("alpha", value)
    assert str(caught.value) == "STORAGE_UNAVAILABLE"
    assert caught.value.__context__ is None
    assert (world.directory / "vault.tv1").read_bytes() == before
    assert not tuple(world.directory.glob(".vault.tv1.*.tmp"))


def test_close_failure_after_commit_does_not_hide_commit_or_retry_a_descriptor(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    world.store("alpha", b"first")
    identity = (world.directory / "vault.tv1").stat().st_ino
    close = owner._close
    failed = False
    calls: list[int] = []

    def fail_once(fd: int) -> None:
        nonlocal failed
        inode = os.fstat(fd).st_ino
        calls.append(fd)
        close(fd)
        if inode == identity and not failed:
            failed = True
            raise OSError(errno.EIO, "synthetic-sensitive-close-canary")

    monkeypatch.setattr(owner, "_close", fail_once)
    with Secret(b"second") as value, pytest.raises(VaultCommittedCleanupError) as caught:
        world.vault.store("alpha", value)
    assert caught.value.committed is True
    assert str(caught.value) == "COMMITTED_CLEANUP_FAILED"
    assert len(calls) == len(set(calls))
    assert world.fetch("alpha") == b"second"
    with Secret(b"third") as value:
        world.reopen(real_clock=True).store("beta", value)
    assert world.fetch("beta") == b"third"


@pytest.mark.parametrize("after", [False, True])
def test_native_replace_failure_preserves_possible_publication_truth(
    world: World, monkeypatch: pytest.MonkeyPatch, after: bool
) -> None:
    world.store("alpha", b"first")
    replace = owner._w_replace

    def fail(source: str, target: str, *, src_dir_fd: int, dst_dir_fd: int) -> None:
        if target == "vault.tv1":
            if after:
                replace(source, target, src_dir_fd=src_dir_fd, dst_dir_fd=dst_dir_fd)
            raise OSError(errno.EIO, "synthetic-sensitive-canary")
        replace(source, target, src_dir_fd=src_dir_fd, dst_dir_fd=dst_dir_fd)

    monkeypatch.setattr(owner, "_w_replace", fail)
    with Secret(b"second") as value, pytest.raises(VaultCommitUncertainError) as caught:
        world.vault.store("alpha", value)
    assert str(caught.value) == "COMMIT_UNCERTAIN"
    assert world.fetch("alpha") == (b"second" if after else b"first")


def _killed_writer(directory: str, checkpoint: int, output: Any) -> None:
    replace, sync = owner._w_replace, owner._w_fsync
    replaces = syncs = 0

    def stop() -> None:
        output.send("checkpoint")
        threading.Event().wait(30)
        raise AssertionError("parent did not kill checkpointed child")

    def replacing(source: str, target: str, *, src_dir_fd: int, dst_dir_fd: int) -> None:
        nonlocal replaces
        replaces += 1
        if checkpoint == (0 if replaces == 1 else 2):
            stop()
        replace(source, target, src_dir_fd=src_dir_fd, dst_dir_fd=dst_dir_fd)
        if checkpoint == (1 if replaces == 1 else 3):
            stop()

    def syncing(fd: int) -> None:
        nonlocal syncs
        sync(fd)
        syncs += 1
        if checkpoint == 4 and syncs == 3:
            stop()

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(owner, "_w_replace", replacing)
        patch.setattr(owner, "_w_fsync", syncing)
        vault = owner.FileVault(
            directory,
            synthetic_keys(),
            expected_uid=os.getuid(),
            namespace=NAMESPACE,
            clock=SystemClock(),
        )
        with Secret(b"second") as value:
            vault.store("alpha", value)


@pytest.mark.parametrize("attempt", range(50))
def test_sigkill_during_each_publication_stage_keeps_a_complete_primary(
    world: World, attempt: int
) -> None:
    world.store("alpha", b"first")
    context = multiprocessing.get_context("fork")
    receive, send = context.Pipe(duplex=False)
    process = context.Process(target=_killed_writer, args=(str(world.directory), attempt % 5, send))
    process.start()
    send.close()
    try:
        assert receive.poll(10), "writer did not reach the selected native stage"
        assert receive.recv() == "checkpoint"
        assert process.pid is not None
        os.kill(process.pid, signal.SIGKILL)
        process.join(10)
        assert process.exitcode == -signal.SIGKILL
    finally:
        if process.is_alive():
            process.kill()
            process.join(10)
        receive.close()
    assert world.vault.status().allows_signing
    assert world.fetch("alpha") in (b"first", b"second")
    world.reopen(real_clock=True).backup()
    assert len(tuple((world.directory / "backup").iterdir())) <= 10


@pytest.mark.parametrize("fault", ["corrupt", "wrong-key"])
def test_rotation_authenticates_its_complete_next_key_candidate_before_publication(
    world: World, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    world.store("alpha", b"retained-entry")
    rotating = world.reopen(keys=synthetic_keys(next_value=2))
    primary = world.directory / "vault.tv1"
    before = primary.read_bytes()
    backups = {path.name: path.read_bytes() for path in (world.directory / "backup").iterdir()}
    original = seal_index_file
    foreign = synthetic_keys(3).current
    assert foreign is not None
    sealed = 0

    def substitute(
        subkeys: Subkeys,
        index: VaultIndex,
        generation: int,
        written_utc_ns: int,
        nonce_source: Callable[[int], bytes],
        *,
        expected_namespace: str,
    ) -> bytes:
        nonlocal sealed
        sealed += 1
        raw = original(
            foreign if fault == "wrong-key" else subkeys,
            index,
            generation,
            written_utc_ns,
            nonce_source,
            expected_namespace=expected_namespace,
        )
        if fault == "corrupt":
            corrupt = bytearray(raw)
            corrupt[-1] ^= 1
            return bytes(corrupt)
        return raw

    def forbidden(*_: object, **__: object) -> None:
        pytest.fail("unauthenticated rotation candidate reached publication")

    monkeypatch.setattr(owner, "seal_index_file", substitute)
    monkeypatch.setattr(owner, "_publish", forbidden)
    with pytest.raises(VaultUnavailableError):
        rotating.rotate()
    assert sealed == 1
    assert primary.read_bytes() == before
    assert {
        path.name: path.read_bytes() for path in (world.directory / "backup").iterdir()
    } == backups
    assert world.fetch("alpha") == b"retained-entry"


def _assert_closed_owner_frames(error: Exception, canary: str) -> None:
    assert error.__context__ is None
    assert error.__cause__ is None
    current = error.__traceback__
    checked = 0
    while current is not None:
        frame = current.tb_frame
        if frame.f_globals.get("__name__") == owner.__name__:
            checked += 1
            for value in frame.f_locals.values():
                assert not isinstance(value, (Secret, FileKeys, owner.FileVault))
                if isinstance(value, str):
                    assert canary not in value
        current = current.tb_next
    assert checked > 0
    captured = traceback.TracebackException.from_exception(error, capture_locals=True)
    for summary in captured.stack:
        if summary.filename == owner.__file__:
            assert canary not in str(summary.locals)


def _invoke_invalid_name(world: World, operation: str, canary: str, caller: Secret) -> None:
    if operation == "store":
        world.vault.store(canary, caller)
    elif operation == "fetch":
        world.vault.fetch(canary)
    elif operation == "exists":
        world.vault.exists(canary)
    elif operation == "delete":
        world.vault.delete(canary)
    elif operation == "names":
        world.vault.names(canary)
    else:
        world.vault.target_name(canary)


@pytest.mark.parametrize("operation", ["store", "fetch", "exists", "delete", "names", "target"])
def test_invalid_public_names_leave_only_fixed_errors_and_cleared_owner_frames(
    world: World, operation: str
) -> None:
    canary = "PRIVATE-invalid-name-canary"
    primary = world.directory / "vault.tv1"
    before = primary.read_bytes()
    with Secret(b"caller-secret-canary") as caller:
        with pytest.raises(InvalidNameError) as caught:
            _invoke_invalid_name(world, operation, canary, caller)
        assert not caller.is_wiped
        assert caller.reveal() == b"caller-secret-canary"
    expected = (
        "invalid prefix: use a-z 0-9 and underscore only"
        if operation == "names"
        else "invalid entry name: use 2 to 41 characters, a-z 0-9 and underscore, "
        "starting with a letter"
    )
    assert str(caught.value) == expected
    _assert_closed_owner_frames(caught.value, canary)
    assert primary.read_bytes() == before


def _invoke_invalid_constructor(world: World, operation: str, canary: str) -> None:
    if operation == "construct":
        owner.FileVault(
            canary, world.keys, expected_uid=os.getuid(), namespace=NAMESPACE, clock=world.clock
        )
    elif operation == "create":
        owner.FileVault.create(
            canary, world.keys, expected_uid=os.getuid(), namespace=NAMESPACE, clock=world.clock
        )
    else:
        owner.FileVault.open(
            canary, world.keys, expected_uid=os.getuid(), namespace=NAMESPACE, clock=world.clock
        )


@pytest.mark.parametrize("operation", ["construct", "create", "open"])
def test_constructor_refusal_clears_raw_arguments_before_fixed_public_error(
    world: World, operation: str
) -> None:
    canary = "PRIVATE-invalid-directory-canary"
    with pytest.raises(VaultPermissionError) as caught:
        _invoke_invalid_constructor(world, operation, canary)
    assert str(caught.value) == "PERMISSIONS"
    _assert_closed_owner_frames(caught.value, canary)


def test_missing_delete_at_maximum_generation_is_an_entropy_free_noop(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert world.keys.current is not None
    data = seal_index_file(
        world.keys.current,
        make_index(NAMESPACE, ()),
        2**64 - 1,
        100,
        lambda size: b"d" * size,
        expected_namespace=NAMESPACE,
    )
    primary = world.directory / "vault.tv1"
    primary.unlink()
    primary.write_bytes(data)
    primary.chmod(0o600)
    backups = {path.name: path.read_bytes() for path in (world.directory / "backup").iterdir()}

    def forbidden(_: int) -> bytes:
        pytest.fail("absent delete consumed entropy at maximum generation")

    monkeypatch.setattr(owner, "_owner_nonce", forbidden)
    assert world.vault.delete("absent") is False
    assert world.vault.generation() == 2**64 - 1
    assert primary.read_bytes() == data
    assert {
        path.name: path.read_bytes() for path in (world.directory / "backup").iterdir()
    } == backups


def test_missing_fetch_preserves_the_named_refusal_without_retaining_owner_secrets(
    world: World,
) -> None:
    with pytest.raises(SecretNotFoundError, match="no_such_entry") as caught:
        world.vault.fetch("no_such_entry")
    assert str(caught.value) == "no entry named no_such_entry"
    _assert_closed_owner_frames(caught.value, "synthetic-private-canary-never-retained")


def test_store_of_a_wiped_secret_preserves_its_class_without_entropy_or_mutation(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    before = {
        str(path.relative_to(world.directory)): path.read_bytes()
        for path in world.directory.rglob("*")
        if path.is_file()
    }
    generation = world.vault.generation()
    secret = Secret(b"synthetic-private-canary-never-retained")
    secret.wipe()

    def forbidden(_: int) -> bytes:
        pytest.fail("wiped secret consumed a nonce")

    monkeypatch.setattr(owner, "_owner_nonce", forbidden)
    with pytest.raises(SecretWipedError) as caught:
        world.vault.store("alpha", secret)
    assert str(caught.value) == "the secret was wiped"
    assert secret.is_wiped
    _assert_closed_owner_frames(caught.value, "synthetic-private-canary-never-retained")
    assert world.vault.generation() == generation
    assert not world.vault.exists("alpha")
    assert {
        str(path.relative_to(world.directory)): path.read_bytes()
        for path in world.directory.rglob("*")
        if path.is_file()
    } == before


def _reinitialize(world: World, keys: FileKeys | None = None) -> owner.FileVault:
    return owner.FileVault.reinitialize(
        str(world.directory),
        synthetic_keys(2) if keys is None else keys,
        expected_uid=os.getuid(),
        namespace=NAMESPACE,
        clock=world.clock,
    )


def _managed_ciphertexts(directory: Path) -> dict[str, bytes]:
    paths = [directory / "vault.tv1", directory / "vault.tv1.prev"]
    backup = directory / "backup"
    if backup.exists():
        paths.extend(backup.iterdir())
    return {
        str(path.relative_to(directory)): path.read_bytes()
        for path in paths
        if path.exists() and path.is_file() and not path.is_symlink()
    }


def _retained_archives(directory: Path) -> list[Path]:
    lost = directory / "lost"
    return sorted(lost.iterdir()) if lost.exists() else []


def _assert_old_ciphertexts_retained(directory: Path, before: dict[str, bytes]) -> None:
    current = _managed_ciphertexts(directory)
    for relative, data in before.items():
        archived = [batch / relative for batch in _retained_archives(directory)]
        assert current.get(relative) == data or any(
            path.is_file() and path.read_bytes() == data for path in archived
        ), f"old ciphertext lost: {relative}"


def test_normal_create_still_refuses_existing_state_without_creating_lost(world: World) -> None:
    before = _managed_ciphertexts(world.directory)
    with pytest.raises(VaultExistsError):
        owner.FileVault.create(
            str(world.directory),
            synthetic_keys(2),
            expected_uid=os.getuid(),
            namespace=NAMESPACE,
            clock=world.clock,
        )
    assert _managed_ciphertexts(world.directory) == before
    assert not (world.directory / "lost").exists()


def _same_native_binding(consumer: object, native: object) -> bool:
    return consumer is native


def test_reinitialize_archives_all_ten_generations_and_prev_without_old_key_reads(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    for number in range(12):
        world.store("alpha", f"old-synthetic-{number}".encode())
    before = _managed_ciphertexts(world.directory)
    assert len(list((world.directory / "backup").iterdir())) == 10
    assert "vault.tv1.prev" in before
    original = open_index_file
    assert _same_native_binding(vars(owner)["open_index_file"], original)
    observed = []

    def only_new(data: bytes, *args: Any, **kwargs: Any) -> Any:
        assert data not in before.values(), "reinitialize tried to authenticate lost-key data"
        observed.append(data)
        return original(data, *args, **kwargs)

    def no_plaintext(*_: object, **__: object) -> None:
        pytest.fail("reinitialize decrypted an old entry")

    monkeypatch.setattr(owner, "open_index_file", only_new)
    monkeypatch.setattr(owner, "open_entry_record", no_plaintext)
    vault = _reinitialize(world)
    assert observed
    assert vault.generation() == 1
    assert vault.names() == ()
    assert vault.check().entry_count == 0
    assert world.vault.status().state is owner.VaultState.KEY_WRONG
    batches = _retained_archives(world.directory)
    assert len(batches) == 1
    batch = batches[0]
    assert batch.name.startswith("reinit.")
    assert len(batch.name) == len("reinit.") + 16
    assert stat.S_IMODE(batch.stat().st_mode) == 0o700
    for relative, data in before.items():
        path = batch / relative
        assert path.read_bytes() == data
        assert path.stat().st_uid == os.getuid()
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert not (world.directory / "vault.tv1.prev").exists()
    assert [p.name for p in (world.directory / "backup").iterdir()] == ["vault.tv1.g000000000001"]
    # Restore native entry opening before exercising actual post-recovery CRUD.
    monkeypatch.undo()
    with Secret(b"new-synthetic-value") as value:
        vault.store("beta", value)
    assert vault.names() == ("beta",)
    assert vault.generation() == 2
    assert all((batch / name).read_bytes() == data for name, data in before.items())


def test_reinitialize_preserves_the_allowed_eleventh_interrupted_prune_member(world: World) -> None:
    before = (world.directory / "vault.tv1").read_bytes()
    backup = world.directory / "backup"
    for generation in range(2, 12):
        path = backup / f"vault.tv1.g{generation:012d}"
        path.write_bytes(before)
        path.chmod(0o600)
    members = _managed_ciphertexts(world.directory)
    assert len(list(backup.iterdir())) == 11
    assert _reinitialize(world).generation() == 1
    batch = _retained_archives(world.directory)[0]
    assert len(list((batch / "backup").iterdir())) == 11
    assert all((batch / name).read_bytes() == data for name, data in members.items())


@pytest.mark.parametrize("fault", ["empty", "corrupt", "unsupported"])
def test_reinitialize_preserves_safe_unopenable_ciphertext(world: World, fault: str) -> None:
    primary = world.directory / "vault.tv1"
    primary.unlink()
    primary.write_bytes(
        {"empty": b"", "corrupt": b"synthetic-invalid-ciphertext", "unsupported": b"TV999"}[fault]
    )
    primary.chmod(0o600)
    before = _managed_ciphertexts(world.directory)
    assert _reinitialize(world).names() == ()
    _assert_old_ciphertexts_retained(world.directory, before)


@pytest.mark.parametrize("kind", ["missing", "malformed", "next-only"])
def test_reinitialize_requires_a_delivered_current_key_before_mutation(
    world: World, monkeypatch: pytest.MonkeyPatch, kind: str
) -> None:
    keys = {
        "missing": FileKeys(None, None, (IntakeProblem.KEY_MISSING,)),
        "malformed": FileKeys(None, None, (IntakeProblem.KEY_MALFORMED,)),
        "next-only": FileKeys(None, synthetic_keys(2).current, ()),
    }[kind]
    before = _managed_ciphertexts(world.directory)

    def no_entropy(_: int) -> bytes:
        pytest.fail("missing current key consumed nonce entropy")

    monkeypatch.setattr(owner, "_owner_nonce", no_entropy)
    with pytest.raises(VaultUnavailableError) as caught:
        _reinitialize(world, keys)
    assert str(caught.value) == ("KEY_MALFORMED" if kind == "malformed" else "KEY_MISSING")
    _assert_closed_owner_frames(caught.value, "private-recovery-canary")
    assert _managed_ciphertexts(world.directory) == before
    assert not (world.directory / "lost").exists()


@pytest.mark.parametrize(
    "relative", ["vault.tv1", "vault.tv1.prev", "backup/vault.tv1.g000000000001"]
)
@pytest.mark.parametrize("fault", ["symlink", "mode", "oversized", "fifo"])
def test_reinitialize_refuses_unsafe_ciphertext_without_replacing_primary(
    world: World, relative: str, fault: str
) -> None:
    world.store("alpha", b"old-synthetic")
    target = world.directory / relative
    original = (world.directory / "vault.tv1").read_bytes()
    if fault == "mode":
        target.chmod(0o644)
    else:
        target.unlink()
        if fault == "symlink":
            target.symlink_to(world.directory / "vault.lock")
        elif fault == "fifo":
            os.mkfifo(target, 0o600)
        else:
            target.write_bytes(b"x" * (MAX_FILE_BYTES + 1))
            target.chmod(0o600)
    with pytest.raises(VaultPermissionError):
        _reinitialize(world)
    assert not (world.directory / "lost").exists()
    if relative != "vault.tv1":
        assert (world.directory / "vault.tv1").read_bytes() == original
    assert target.is_symlink() if fault == "symlink" else target.exists()


@pytest.mark.parametrize(
    "fault", ["unknown-member", "twelfth", "lost-symlink", "lost-mode", "collision"]
)
def test_reinitialize_refuses_unknown_or_unsafe_archive_namespace(world: World, fault: str) -> None:
    backup = world.directory / "backup"
    sentinel = world.directory / "lost" / ("reinit." + "c" * 16) / "retained"
    primary = world.directory / "vault.tv1"
    before = primary.read_bytes()
    if fault == "unknown-member":
        bad = backup / "unowned"
        bad.write_bytes(b"synthetic")
        bad.chmod(0o600)
    elif fault == "twelfth":
        for generation in range(2, 13):
            path = backup / f"vault.tv1.g{generation:012d}"
            path.write_bytes(before)
            path.chmod(0o600)
    elif fault == "lost-symlink":
        (world.directory / "lost").symlink_to(backup, target_is_directory=True)
    else:
        lost = world.directory / "lost"
        lost.mkdir(mode=0o700)
        if fault == "lost-mode":
            lost.chmod(0o755)
        else:
            batch = lost / ("reinit." + "c" * 16)
            batch.mkdir(mode=0o700)
            sentinel.write_bytes(b"do-not-overwrite")
            sentinel.chmod(0o600)
    with pytest.MonkeyPatch.context() as patch:
        if fault == "collision":
            patch.setattr(owner, "_owner_token", lambda _: "c" * 16)
        with pytest.raises(VaultUnavailableError):
            _reinitialize(world)
    assert primary.read_bytes() == before
    if fault == "collision":
        assert sentinel.read_bytes() == b"do-not-overwrite"


@pytest.mark.parametrize("after", [False, True])
def test_archive_link_failure_cannot_reinitialize_or_delete_old_ciphertext(
    world: World, monkeypatch: pytest.MonkeyPatch, after: bool
) -> None:
    world.store("alpha", b"old-synthetic")
    before = _managed_ciphertexts(world.directory)
    link = owner._w_link

    def fail(source: str, target: str, **kwargs: Any) -> None:
        if after:
            link(source, target, **kwargs)
        raise OSError(errno.EIO, "private-archive-link-canary")

    monkeypatch.setattr(owner, "_w_link", fail)
    with pytest.raises(VaultStorageError) as caught:
        _reinitialize(world)
    _assert_closed_owner_frames(caught.value, "private-archive-link-canary")
    assert _managed_ciphertexts(world.directory) == before
    assert _retained_archives(world.directory)
    _assert_old_ciphertexts_retained(world.directory, before)


def test_archive_barrier_failure_refuses_before_primary_publication(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    before = _managed_ciphertexts(world.directory)
    sync = owner._w_fsync
    primary_attempts = []

    def fail_directory(fd: int) -> None:
        sync(fd)
        if stat.S_ISDIR(os.fstat(fd).st_mode):
            raise OSError(errno.EIO, "private-archive-barrier-canary")

    def no_publish(*_: object, **__: object) -> None:
        primary_attempts.append(True)
        pytest.fail("primary publication happened before archive barriers returned")

    monkeypatch.setattr(owner, "_w_fsync", fail_directory)
    monkeypatch.setattr(owner, "_publish", no_publish)
    with pytest.raises(VaultStorageError):
        _reinitialize(world)
    assert primary_attempts == []
    assert _managed_ciphertexts(world.directory) == before
    _assert_old_ciphertexts_retained(world.directory, before)


@pytest.mark.parametrize("after", [False, True])
def test_reinitialize_preserves_uncertain_primary_publication_truth_and_durable_archive(
    world: World, monkeypatch: pytest.MonkeyPatch, after: bool
) -> None:
    world.store("alpha", b"old-synthetic")
    before = _managed_ciphertexts(world.directory)
    replace = owner._w_replace

    def fail(source: str, target: str, **kwargs: Any) -> None:
        if target == "vault.tv1":
            if after:
                replace(source, target, **kwargs)
            raise OSError(errno.EIO, "private-reinit-publication-canary")
        replace(source, target, **kwargs)

    monkeypatch.setattr(owner, "_w_replace", fail)
    with pytest.raises(VaultCommitUncertainError) as caught:
        _reinitialize(world)
    assert str(caught.value) == "COMMIT_UNCERTAIN"
    batch = _retained_archives(world.directory)[0]
    assert all((batch / name).read_bytes() == data for name, data in before.items())
    state = world.reopen(keys=synthetic_keys(2)).status().state
    assert state is (owner.VaultState.OPEN if after else owner.VaultState.KEY_WRONG)


def test_reinitialize_reports_committed_cleanup_failure_without_removing_the_archive(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    world.store("alpha", b"old-synthetic")
    before = _managed_ciphertexts(world.directory)

    def fail(*_: object, **__: object) -> None:
        raise OSError(errno.EIO, "private-reinit-cleanup-canary")

    monkeypatch.setattr(owner, "_clear_reinitialized_history", fail)
    with pytest.raises(VaultCommittedCleanupError) as caught:
        _reinitialize(world)
    assert caught.value.committed is True
    _assert_closed_owner_frames(caught.value, "private-reinit-cleanup-canary")
    assert world.reopen(keys=synthetic_keys(2)).generation() == 1
    _assert_old_ciphertexts_retained(world.directory, before)


def test_reinitializing_again_never_prunes_or_modifies_an_earlier_archive(world: World) -> None:
    first = _managed_ciphertexts(world.directory)
    _reinitialize(world)
    first_batch = _retained_archives(world.directory)[0]
    second = _managed_ciphertexts(world.directory)
    assert _reinitialize(world, synthetic_keys(3)).names() == ()
    assert len(_retained_archives(world.directory)) == 2
    assert all((first_batch / name).read_bytes() == data for name, data in first.items())
    _assert_old_ciphertexts_retained(world.directory, second)


def _killed_reinitializer(directory: str, checkpoint: str, output: Any) -> None:
    link = owner._link_archive_member
    archive = owner._archive_reinitialization
    replace, sync = owner._w_replace, owner._w_fsync
    primary_replaced = False

    def stop() -> None:
        output.send("checkpoint")
        threading.Event().wait(30)
        raise AssertionError("parent did not kill checkpointed reinitializer")

    def at(stage: str) -> None:
        if checkpoint == stage:
            stop()

    def linking(*args: Any, **kwargs: Any) -> None:
        at("before-archive-link")
        link(*args, **kwargs)
        at("after-archive-link")

    def archiving(*args: Any, **kwargs: Any) -> None:
        archive(*args, **kwargs)
        at("archive-durable")

    def replacing(source: str, target: str, **kwargs: Any) -> None:
        nonlocal primary_replaced
        if target == "vault.tv1":
            at("before-primary")
        replace(source, target, **kwargs)
        if target == "vault.tv1":
            primary_replaced = True
            at("after-primary")

    def syncing(fd: int) -> None:
        sync(fd)
        if primary_replaced:
            at("primary-durable")

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(owner, "_link_archive_member", linking)
        patch.setattr(owner, "_archive_reinitialization", archiving)
        patch.setattr(owner, "_w_replace", replacing)
        patch.setattr(owner, "_w_fsync", syncing)
        owner.FileVault.reinitialize(
            directory,
            synthetic_keys(2),
            expected_uid=os.getuid(),
            namespace=NAMESPACE,
            clock=SystemClock(),
        )


@pytest.mark.parametrize(
    "checkpoint",
    [
        "before-archive-link",
        "after-archive-link",
        "archive-durable",
        "before-primary",
        "after-primary",
        "primary-durable",
    ],
)
def test_sigkill_reinitialization_never_loses_old_ciphertext(world: World, checkpoint: str) -> None:
    for number in range(11):
        world.store("alpha", f"old-synthetic-{number}".encode())
    before = _managed_ciphertexts(world.directory)
    context = multiprocessing.get_context("fork")
    receive, send = context.Pipe(duplex=False)
    process = context.Process(
        target=_killed_reinitializer, args=(str(world.directory), checkpoint, send)
    )
    process.start()
    send.close()
    try:
        assert receive.poll(10), "reinitializer did not reach the selected native stage"
        assert receive.recv() == "checkpoint"
        assert process.pid is not None
        os.kill(process.pid, signal.SIGKILL)
        process.join(10)
        assert process.exitcode == -signal.SIGKILL
    finally:
        if process.is_alive():
            process.kill()
            process.join(10)
        receive.close()
    _assert_old_ciphertexts_retained(world.directory, before)
    new = world.reopen(keys=synthetic_keys(2))
    old = world.reopen()
    assert old.status().allows_signing or new.status().allows_signing
    if new.status().allows_signing:
        assert new.names() == ()
        batch = _retained_archives(world.directory)[0]
        assert all((batch / name).read_bytes() == data for name, data in before.items())


@pytest.mark.parametrize("fault", ["corrupt", "wrong-key"])
def test_reinitialize_authenticates_new_candidate_before_archiving_or_publication(
    world: World, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    before = _managed_ciphertexts(world.directory)
    sealer = seal_index_file
    assert _same_native_binding(vars(owner)["seal_index_file"], sealer)
    foreign = synthetic_keys(3).current
    assert foreign is not None

    def substitute(
        subkeys: Subkeys,
        index: VaultIndex,
        generation: int,
        written_utc_ns: int,
        nonce_source: Callable[[int], bytes],
        *,
        expected_namespace: str,
    ) -> bytes:
        data = sealer(
            foreign if fault == "wrong-key" else subkeys,
            index,
            generation,
            written_utc_ns,
            nonce_source,
            expected_namespace=expected_namespace,
        )
        return data if fault == "wrong-key" else data[:-1] + bytes([data[-1] ^ 1])

    def forbidden(*_: object, **__: object) -> None:
        pytest.fail("unauthenticated new recovery candidate mutated filesystem")

    monkeypatch.setattr(owner, "seal_index_file", substitute)
    monkeypatch.setattr(owner, "_archive_reinitialization", forbidden)
    monkeypatch.setattr(owner, "_publish", forbidden)
    with pytest.raises(VaultUnavailableError):
        _reinitialize(world)
    assert _managed_ciphertexts(world.directory) == before
    assert not (world.directory / "lost").exists()


def test_reinitialize_can_archive_retained_generations_when_the_primary_is_absent(
    world: World,
) -> None:
    (world.directory / "vault.tv1").unlink()
    before = _managed_ciphertexts(world.directory)
    assert before
    assert _reinitialize(world).generation() == 1
    _assert_old_ciphertexts_retained(world.directory, before)


def test_reinitialize_of_no_retained_state_refuses_and_keeps_normal_init_explicit(
    world: World,
) -> None:
    (world.directory / "vault.tv1").unlink()
    for path in (world.directory / "backup").iterdir():
        path.unlink()
    with pytest.raises(VaultFileAbsentError):
        _reinitialize(world)
    assert not (world.directory / "vault.tv1").exists()
    assert not (world.directory / "lost").exists()


def _source_preparation_metadata(path: Path) -> tuple[int, ...]:
    """Read access may change atime; identity, content metadata and links must hold."""
    info = path.stat()
    return (
        info.st_dev,
        info.st_ino,
        info.st_mode,
        info.st_uid,
        info.st_gid,
        info.st_nlink,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
    )


def _source_preparation_history(directory: Path) -> dict[str, tuple[int, int, bytes]]:
    """Native history names/inodes/bytes; replacing primary changes old link metadata."""
    paths = sorted((directory / "backup").iterdir())
    previous = directory / "vault.tv1.prev"
    if previous.exists():
        paths.append(previous)
    return {
        str(path.relative_to(directory)): (
            path.stat().st_dev,
            path.stat().st_ino,
            path.read_bytes(),
        )
        for path in paths
    }


def test_private_source_preparation_preserves_ciphertext_generation_and_history(
    world: World,
) -> None:
    world.store("alpha", b"public-source-preparation-fixture")
    primary = world.directory / "vault.tv1"
    before, image, history = (
        primary.stat(),
        primary.read_bytes(),
        _source_preparation_history(world.directory),
    )
    generation = world.vault.generation()
    assert before.st_nlink > 1
    receipt = world.vault.prepare_sbox_source()
    assert receipt == owner.CommitReceipt(generation, committed=True)
    assert primary.stat().st_nlink == 1
    assert primary.stat().st_ino != before.st_ino
    assert primary.read_bytes() == image
    assert world.vault.generation() == generation
    assert world.vault.check().entry_count == 1
    assert world.fetch("alpha") == b"public-source-preparation-fixture"
    assert _source_preparation_history(world.directory) == history


def test_private_source_preparation_single_link_retry_is_no_write_or_entropy(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    world.vault.prepare_sbox_source()
    primary = world.directory / "vault.tv1"
    before, data, history = (
        _source_preparation_metadata(primary),
        primary.read_bytes(),
        _source_preparation_history(world.directory),
    )

    def forbidden(*_args: Any, **_kwargs: Any) -> Any:
        pytest.fail("single-link preparation wrote or consumed entropy")

    monkeypatch.setattr(owner, "_owner_nonce", forbidden)
    monkeypatch.setattr(owner, "_owner_token", forbidden)
    monkeypatch.setattr(owner, "_w_replace", forbidden)
    receipt = world.vault.prepare_sbox_source()
    assert receipt == owner.CommitReceipt(1, committed=False)
    assert _source_preparation_metadata(primary) == before
    assert primary.read_bytes() == data
    assert _source_preparation_history(world.directory) == history


def test_later_native_backup_refuses_preserved_generation_inode(world: World) -> None:
    prepared = world.vault.prepare_sbox_source()
    primary = world.directory / "vault.tv1"
    image = primary.read_bytes()
    history = _source_preparation_history(world.directory)
    metadata = _source_preparation_metadata(primary)
    assert prepared.generation == 1
    assert primary.stat().st_nlink == 1
    # The retained generation backup still owns the original inode. The original
    # backup API must refuse its mismatch, never replace that encrypted history.
    with pytest.raises(VaultFileCorruptError):
        world.vault.backup()
    assert primary.stat().st_nlink == 1
    assert _source_preparation_metadata(primary) == metadata
    assert _source_preparation_history(world.directory) == history
    assert primary.read_bytes() == image
    assert world.vault.generation() == 1


@pytest.mark.parametrize("fault", ["before-replace", "after-replace", "directory-fsync"])
def test_source_preparation_retains_uncertain_native_publication(
    world: World, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    primary = world.directory / "vault.tv1"
    before, image, history = (
        primary.stat(),
        primary.read_bytes(),
        _source_preparation_history(world.directory),
    )
    native_replace, native_fsync = owner._w_replace, owner._w_fsync

    def replace_failure(*args: Any, **kwargs: Any) -> None:
        if fault == "after-replace":
            native_replace(*args, **kwargs)
        raise OSError(errno.EIO, "public DATA publication uncertainty")

    def fsync_failure(fd: int) -> None:
        native_fsync(fd)
        if stat.S_ISDIR(os.fstat(fd).st_mode):
            raise OSError(errno.EIO, "public DATA directory barrier uncertainty")

    if fault == "directory-fsync":
        monkeypatch.setattr(owner, "_w_fsync", fsync_failure)
    else:
        monkeypatch.setattr(owner, "_w_replace", replace_failure)
    with pytest.raises(VaultCommitUncertainError):
        world.vault.prepare_sbox_source()
    assert primary.read_bytes() == image
    assert (
        primary.stat().st_ino == before.st_ino
        if fault == "before-replace"
        else primary.stat().st_ino != before.st_ino
    )
    assert _source_preparation_history(world.directory) == history


def test_private_preparation_authenticates_records_inside_a_valid_index(world: World) -> None:
    world.store("alpha", b"public damaged record fixture")
    assert world.keys.current is not None
    primary = world.directory / "vault.tv1"
    header, index, _keys = open_index_file(
        primary.read_bytes(), (world.keys.current,), expected_namespace=NAMESPACE
    )
    record = index.entries[0]
    damaged = replace(record, sealed=record.sealed[:-1] + bytes([record.sealed[-1] ^ 1]))
    image = seal_index_file(
        world.keys.current,
        make_index(NAMESPACE, (damaged,)),
        header.generation,
        header.written_utc_ns,
        lambda size: b"S" * size,
        expected_namespace=NAMESPACE,
    )
    primary.write_bytes(image)
    before, history = (
        _source_preparation_metadata(primary),
        _source_preparation_history(world.directory),
    )
    assert world.vault.generation() == header.generation  # The enclosing index authenticates.
    with pytest.raises(VaultUnavailableError):
        world.vault.prepare_sbox_source()
    assert _source_preparation_metadata(primary) == before
    assert primary.read_bytes() == image
    assert _source_preparation_history(world.directory) == history


def test_private_source_preparation_uses_original_native_writer_lock(world: World) -> None:
    descriptor = os.open(world.directory / "vault.lock", os.O_RDWR | os.O_CLOEXEC)
    primary = world.directory / "vault.tv1"
    before, image = _source_preparation_metadata(primary), primary.read_bytes()
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with pytest.raises(VaultBusyError):
            world.reopen(real_clock=True).prepare_sbox_source()
        assert _source_preparation_metadata(primary) == before
        assert primary.read_bytes() == image
    finally:
        os.close(descriptor)


@pytest.mark.parametrize("damage_last", [False, True])
def test_private_source_full_cardinality_near_byte_cap_uses_real_clock(
    world: World,
    record_property: Callable[[str, object], None],
    damage_last: bool,
) -> None:
    """Public production-codec DATA:512 entries near1MiB, not private migration proof.

    The real Source read/authentication/publication owns its original real Clock.
    The five-second product bound is lock acquisition, not a claimed kernel-IO wall.
    """
    assert world.keys.current is not None
    clock = SystemClock()
    stamp = clock.now_utc_ns()
    value = b"PUBLIC-SOURCE-PRODUCTION-SIZED-DATA" * 40
    value = value[:1312]
    records = []
    for index in range(512):
        with Secret(value) as secret:
            records.append(
                seal_entry_record(
                    world.keys.current,
                    NAMESPACE,
                    f"source_{index:03d}",
                    secret,
                    os.urandom,
                    created_utc_ns=stamp,
                    updated_utc_ns=stamp,
                )
            )
    if damage_last:
        last = records[-1]
        records[-1] = replace(last, sealed=last.sealed[:-1] + bytes([last.sealed[-1] ^ 1]))
    image = seal_index_file(
        world.keys.current,
        make_index(NAMESPACE, tuple(records)),
        1,
        stamp,
        os.urandom,
        expected_namespace=NAMESPACE,
    )
    assert MAX_FILE_BYTES * 9 // 10 < len(image) <= MAX_FILE_BYTES
    primary = world.directory / "vault.tv1"
    primary.write_bytes(image)  # Explicit public fixture assembly, not a private writer receipt.
    native = owner.FileVault.open(
        str(world.directory), world.keys, expected_uid=os.getuid(), namespace=NAMESPACE, clock=clock
    )
    assert native.generation() == 1  # The full enclosing index is genuinely authenticated.
    before = _source_preparation_metadata(primary)
    history = _source_preparation_history(world.directory)
    started = clock.monotonic_ns()
    if damage_last:
        with pytest.raises(VaultUnavailableError):
            native.prepare_sbox_source()
        assert _source_preparation_metadata(primary) == before
    else:
        receipt = native.prepare_sbox_source()
        assert receipt.generation == 1
        assert primary.stat().st_nlink == 1
        with native.fetch("source_511") as fetched:
            assert fetched.reveal() == value
    elapsed = clock.monotonic_ns() - started
    assert elapsed >= 0
    record_property("source_preparation_elapsed_ns", elapsed)
    record_property("source_preparation_bytes", len(image))
    record_property("source_preparation_records", len(records))
    assert primary.read_bytes() == image
    assert _source_preparation_history(world.directory) == history
