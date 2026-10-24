"""Real Linux transaction ownership using synthetic keys and a private test mount.

The existing SI3 native runner provides /vault-test owned by its test UID. Tests
never redirect the real /data vault or change permissions on an ancestor.
Controlled process death is not physical power-loss evidence.
"""

import errno
import fcntl
import multiprocessing
import os
import signal
import stat
import threading
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from trader.admin.vault import filevault as owner
from trader.admin.vault.errors import (
    SecretNotFoundError,
    VaultBusyError,
    VaultCommittedCleanupError,
    VaultCommitUncertainError,
    VaultExistsError,
    VaultPermissionError,
    VaultStorageError,
)
from trader.admin.vault.fileformat import FileKeys, derive, make_index, seal_index_file
from trader.admin.vault.secret import Secret
from trader.admin.vault.vaultkey import VaultKey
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
        return owner.FileVault(str(self.directory), self.keys if keys is None else keys, expected_uid=os.getuid(), namespace=NAMESPACE, clock=SystemClock() if real_clock else self.clock)

    def store(self, name: str, value: bytes) -> None:
        with Secret(value) as secret:
            self.vault.store(name, secret)

    def fetch(self, name: str) -> bytes:
        with self.vault.fetch(name) as secret:
            return secret.reveal()


@pytest.fixture
def world(tmp_path: Path) -> Iterator[World]:
    base = Path("/vault-test")
    assert os.getuid() == 1000
    assert base.stat().st_uid == os.getuid()
    directory = base / f"{tmp_path.name}-owner"
    directory.mkdir(mode=0o700)
    directory.chmod(0o700)
    keys = synthetic_keys()
    clock = ManualClock(100)
    vault = owner.FileVault.create(str(directory), keys, expected_uid=os.getuid(), namespace=NAMESPACE, clock=clock)
    yield World(directory, keys, clock, vault)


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
    with Secret(b"synthetic") as value, pytest.raises(owner.VaultFileAbsentError):
        vault.store("alpha", value)
    assert not primary.exists()
    with pytest.raises(owner.VaultFileAbsentError):
        owner.FileVault.open(str(world.directory), world.keys, expected_uid=os.getuid(), namespace=NAMESPACE, clock=world.clock)
    assert not primary.exists()


def test_create_refuses_existing_primary_without_resealing(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    before = (world.directory / "vault.tv1").read_bytes()

    def forbidden(_: int) -> bytes:
        pytest.fail("existing create reached entropy")

    monkeypatch.setattr(owner, "_owner_nonce", forbidden)
    with pytest.raises(VaultExistsError):
        owner.FileVault.create(str(world.directory), world.keys, expected_uid=os.getuid(), namespace=NAMESPACE, clock=world.clock)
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
    for path in (world.directory / "vault.tv1", world.directory / "vault.tv1.prev", world.directory / "vault.lock"):
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
        assert path.stat().st_uid == os.getuid()


@pytest.mark.parametrize("name,mode", [("vault.lock", 0o644), ("vault.tv1", 0o644), ("backup", 0o755)])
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


def test_readers_take_no_writer_lock_and_names_never_decrypt_entries(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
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


def test_waits_and_eintr_do_not_restart_the_same_deadline(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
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

    monkeypatch.setattr(owner.threading, "Event", Waiter)
    monkeypatch.setattr(owner, "_owner_flock", contend)
    started = world.clock.monotonic_ns()
    with Secret(b"value") as value, pytest.raises(VaultBusyError):
        world.vault.store("alpha", value)
    assert world.clock.monotonic_ns() - started == 5_000_000_000
    assert waits
    assert all(0 < value <= 0.025 for value in waits)
    assert calls > len(waits)


def _write_in_child(directory: str, name: str, barrier: Any, output: Any) -> None:
    keys = synthetic_keys()
    vault = owner.FileVault(directory, keys, expected_uid=os.getuid(), namespace=NAMESPACE, clock=SystemClock())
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
        process = context.Process(target=_write_in_child, args=(str(world.directory), name, barrier, send))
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


def test_generation_exhaustion_refuses_before_any_nonce(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    assert world.keys.current is not None
    data = seal_index_file(world.keys.current, make_index(NAMESPACE, ()), 2**64 - 1, 100, lambda size: b"q" * size, expected_namespace=NAMESPACE)
    primary = world.directory / "vault.tv1"
    primary.write_bytes(data)
    primary.chmod(0o600)

    def forbidden(_: int) -> bytes:
        pytest.fail("exhausted generation consumed a nonce")

    monkeypatch.setattr(owner, "_owner_nonce", forbidden)
    with Secret(b"value") as value, pytest.raises(VaultStorageError):
        world.vault.store("alpha", value)
    assert primary.read_bytes() == data


def test_ten_generation_backups_and_interrupted_prune_are_recoverable(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    for value in range(14):
        world.store("alpha", bytes([value + 1]))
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
    with Secret(b"value") as value, pytest.raises(owner.VaultUnavailableError):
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


def test_restore_authenticates_all_generation_operands_and_ignores_corrupt_header(world: World) -> None:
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


@pytest.mark.parametrize("after", [False, True])
def test_native_replace_failure_preserves_possible_publication_truth(world: World, monkeypatch: pytest.MonkeyPatch, after: bool) -> None:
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

    owner._w_replace, owner._w_fsync = replacing, syncing
    vault = owner.FileVault(directory, synthetic_keys(), expected_uid=os.getuid(), namespace=NAMESPACE, clock=SystemClock())
    with Secret(b"second") as value:
        vault.store("alpha", value)


@pytest.mark.parametrize("attempt", range(50))
def test_sigkill_during_each_publication_stage_keeps_a_complete_primary(world: World, attempt: int) -> None:
    world.store("alpha", b"first")
    context = multiprocessing.get_context("fork")
    receive, send = context.Pipe(duplex=False)
    process = context.Process(target=_killed_writer, args=(str(world.directory), attempt % 5, send))
    process.start()
    send.close()
    try:
        assert receive.poll(10), "writer did not reach the selected native stage"
        assert receive.recv() == "checkpoint"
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
