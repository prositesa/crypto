"""UNRUN FN27 stopped-original-owner restore publication prefixes.

The actual WriterThread initializes/migrates core.db and verifies its native audit
prefix. SQLiteSnapshotOwner copies two genuine audit rows, then a third original
FULL append distinguishes the later database. Actual writer/reader jobs and
threads retire before the restore kernel lock; its callback only verifies them.

Delegated write/fsync/replace barriers establish eight concrete SIGKILL prefixes.
Retained staging is an actual same-name FileExists/HOLD, not recovery convergence.
No temporary file is removed to manufacture success. This component test grants
no PAPER, protection, S11, service, restore receipt or whole-phase acceptance.
"""

from __future__ import annotations

import asyncio
import contextlib
import fcntl
import hashlib
import json
import os
import select
import signal
import stat
import subprocess
import sys
import threading
import traceback
from pathlib import Path
from threading import Event
from typing import TYPE_CHECKING, cast
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parents[3]
if __name__ == "__main__":
    sys.path[:0] = [str(ROOT / "src"), str(ROOT)]

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS  # noqa: E402
from tests.unit.store.support import Child, ProcessHandle, local_disk_mounts  # noqa: E402
from tests.unit.store.test_snapshot_publication_kill import (  # noqa: E402
    AUDIT_CONTEXT,
    CREATED_MS,
    WAIT_S,
    _copy_settings,
    _document,
    _emit,
    _owned_descriptors,
)
from trader.store import Store, WriterLockHeldError  # noqa: E402
from trader.store.audit_db import AuditLog  # noqa: E402
from trader.store.database_file import resolve_database_file, sqlite_sidecar_paths  # noqa: E402
from trader.store.migrate import schema_digest  # noqa: E402
from trader.store.settings import core_database_settings  # noqa: E402
from trader.store.snapshot_owner import SQLiteSnapshotOwner  # noqa: E402
from trader.store.snapshots import (  # noqa: E402
    Directory,
    DurabilityFailure,
    SnapshotBudget,
    create_snapshot,
    restore_snapshot,
)
from trader.store.writer_lock import WriterLock  # noqa: E402
from trader.store.writer_thread import WriterThread  # noqa: E402
from trader_domain.backup_model import SnapshotKind, snapshot_name  # noqa: E402
from trader_domain.clock import NS_PER_MS, Clock, SystemClock  # noqa: E402

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

    from _typeshed import ReadableBuffer

    from trader.store.audit_db import AuditHead
    from trader.store.connection import ReaderConnection, WriterConnection
    from trader.store.database_file import DatabaseFile
    from trader.store.reader_thread import DurabilitySignal
    from trader.store.settings import DatabaseSettings
    from trader.store.snapshot_owner import OriginalSnapshotRetirement


def _budget(clock: Clock) -> SnapshotBudget:
    return SnapshotBudget(
        clock, clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS, Event()
    )


def _open_original(settings: DatabaseSettings, clock: Clock) -> tuple[Store, WriterThread]:
    store = Store(clock, mounts=local_disk_mounts(settings.path.parent))
    return store, WriterThread(settings, clock, store_factory=lambda: store)


def _stop_original(
    owner: WriterThread, database: DatabaseFile, budget: SnapshotBudget
) -> DurabilityFailure:
    failure = DurabilityFailure()
    owner.prepare_retirement(database, budget, durability=failure)
    owner.verify_retired(database)
    owner.close()  # Actual executor join, before any restore/replacement WriterLock.
    owner.verify_retired(database)
    budget.check()
    assert not failure.failed
    return failure


def _verify_stopped(
    original: WriterThread, failure: DurabilityFailure
) -> OriginalSnapshotRetirement:
    def verify(
        database: DatabaseFile,
        _lock: WriterLock,
        check: Callable[[], None],
        /,
        *,
        durability: DurabilitySignal,
    ) -> None:
        check()
        if failure.failed:
            durability.poison()
        original.verify_retired(database)  # Verification only: no post-lock close/checkpoint.
        check()

    return verify


class RestoreCuts:
    """Observe and delegate the original operations; never choose their buffers/flags."""

    def __init__(self, base: Path, name: str, cut: str) -> None:
        self.base, self.name, self.cut = base, name, cut
        self.state = base / "state"
        self.staged = self.state / (".core.restore-" + name)
        self.prior = self.state / (".core.before-" + name)
        info = self.state.stat()
        self.state_key = info.st_dev, info.st_ino
        self.state_syncs = 0
        self.reached = False
        self.original_write, self.original_fsync = os.write, os.fsync
        self.original_replace = os.replace

    def hold(self, point: str) -> None:
        if self.reached or point != self.cut:
            return
        self.reached = True
        _emit(
            json.dumps(
                {"cut": point, "session": os.getsid(0), "fds": _owned_descriptors(self.base)}
            )
        )
        readable, _, _ = select.select([sys.stdin], [], [], WAIT_S)
        if not readable:
            raise TimeoutError("parent did not SIGKILL the actual restore prefix")
        raise RuntimeError("restore prefix was released without SIGKILL")

    def write(self, fd: int, data: ReadableBuffer) -> int:
        target = str(Path(f"/proc/self/fd/{fd}").readlink())
        count = self.original_write(fd, data)
        if count > 0:
            if target == str(self.staged):
                self.hold("staging-written")
            elif target == str(self.prior):
                self.hold("prior-written")
        return count

    def sync(self, fd: int) -> None:
        status = os.fstat(fd)
        target = str(Path(f"/proc/self/fd/{fd}").readlink())
        self.original_fsync(fd)
        if target == str(self.staged):
            self.hold("staging-synced")
        elif target == str(self.prior):
            self.hold("prior-synced")
        elif (status.st_dev, status.st_ino) == self.state_key:
            self.state_syncs += 1
            if self.state_syncs == 1:
                self.hold("prior-directory-synced")
            elif self.state_syncs == 2:
                self.hold("final-directory-synced")

    def replace(
        self,
        src: str,
        dst: str,
        *,
        src_dir_fd: int | None = None,
        dst_dir_fd: int | None = None,
    ) -> None:
        publication = src == self.staged.name and dst == "core.db"
        if publication:
            self.hold("replace-before")
        self.original_replace(src, dst, src_dir_fd=src_dir_fd, dst_dir_fd=dst_dir_fd)
        if publication:
            self.hold("replace-after")

    @contextlib.contextmanager
    def installed(self) -> Iterator[None]:
        with (
            patch("trader.store.snapshots.os.write", new=self.write),
            patch("trader.store.snapshots.os.fsync", new=self.sync),
            patch("trader.store.snapshots.os.replace", new=self.replace),
        ):
            yield


def _restore_in_child(base: Path, cut: str) -> None:
    state, destination = base / "state", base / "daily"
    state.mkdir(mode=0o700)
    destination.mkdir(mode=0o700)
    clock = SystemClock()
    settings = core_database_settings(state)
    store, original = _open_original(settings, clock)

    def append(writer: WriterConnection, action: str) -> AuditHead:
        return AuditLog(writer, clock).append(action, {"component": "restore"}, AUDIT_CONTEXT)

    original.call(
        lambda writer: append(writer, "FN27_SNAPSHOT_FIRST"),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    snapshot_head = original.call(
        lambda writer: append(writer, "FN27_SNAPSHOT_SECOND"),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    schema = original.schema
    copied = create_snapshot(
        source=resolve_database_file(settings.path, create=False),
        settings=settings,
        directory=destination,
        owner_uid=os.getuid(),
        kind=SnapshotKind.DAILY,
        created_utc_ms=CREATED_MS,
        expected_schema=schema,
        budget=_budget(clock),
        sqlite_owner=SQLiteSnapshotOwner(store, settings),
    )
    original.call(
        lambda writer: append(writer, "FN27_AFTER_SNAPSHOT"),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    later_head = original.call(
        lambda writer: AuditLog(writer, clock).verify(), wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
    )
    writer_thread = original.call(
        lambda _: threading.current_thread(), wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
    )

    def read(reader: ReaderConnection, check: Callable[[], None]) -> threading.Thread:
        check()
        assert AuditLog(reader, clock).verify() == later_head
        return threading.current_thread()

    # The original ReaderThread creates its own Store. Use the existing mount-table
    # input seam, preserving the actual Store class, SQL, schema and owner operations.
    with patch("trader.store.store.SystemMounts", new=lambda: local_disk_mounts(state)):
        reader_thread = asyncio.run(
            original.read_snapshot(read, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        )
    database = resolve_database_file(settings.path, create=False)
    restore_budget = _budget(clock)
    failure = _stop_original(original, database, restore_budget)
    assert not writer_thread.is_alive()
    assert not reader_thread.is_alive()
    assert store.closed
    assert not any(path.exists() for path in sqlite_sidecar_paths(settings.path))
    later_hash = hashlib.sha256(settings.path.read_bytes()).hexdigest()
    cuts = RestoreCuts(base, copied.path.name, cut)
    _emit(f"READY {os.getpid()}")
    _emit(
        json.dumps(
            {
                "snapshot_audit_hash": snapshot_head.row_hash,
                "later_audit_hash": later_head.row_hash,
                "snapshot_sha256": copied.marker.sha256,
                "later_sha256": later_hash,
                "schema_digest": schema.schema_sha256,
                "snapshot_name": copied.path.name,
            }
        )
    )
    with cuts.installed():
        restore_snapshot(
            directory=destination,
            name=copied.path.name,
            settings=settings,
            expected_schema=schema,
            owner_uid=os.getuid(),
            budget=restore_budget,
            sqlite_owner=SQLiteSnapshotOwner(
                store, settings, retire_original=_verify_stopped(original, failure)
            ),
        )
    raise AssertionError(f"actual restore never reached {cut}")


@contextlib.contextmanager
def _restore_child(base: Path, cut: str) -> Iterator[Child]:
    # Reuse the frozen helper's Child/pidfd/pipe contract; this script is a distinct child entry.
    compile(Path(__file__).read_bytes(), str(Path(__file__)), "exec", dont_inherit=True)
    process = subprocess.Popen(
        [sys.executable, "-I", str(Path(__file__).resolve()), str(base), cut],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        close_fds=True,
        start_new_session=True,
    )
    child: Child | None = None
    primary: BaseException | None = None
    try:
        child = Child(process)
        yield child
    except BaseException as error:
        primary = error
        raise
    finally:
        try:
            if child is not None:
                child.dispose()
            else:
                if process.poll() is None:
                    process.kill()
                try:
                    process.communicate(timeout=WAIT_S)
                finally:
                    if process.poll() is not None:
                        for stream in (process.stdin, process.stdout, process.stderr):
                            if stream is not None:
                                stream.close()
        except BaseException as cleanup:
            if primary is not None:
                raise BaseExceptionGroup(
                    "restore child body and cleanup failed", [primary, cleanup]
                ) from None
            raise


def _file_fact(path: Path) -> dict[str, object]:
    observed = path.stat()
    return {
        "device": observed.st_dev,
        "inode": observed.st_ino,
        "size": observed.st_size,
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    }


@pytest.mark.skipif(sys.platform != "linux", reason="actual Linux pidfd/SQLite/FD retirement")
@pytest.mark.parametrize(
    ("cut", "restored", "prior_complete"),
    [
        ("staging-written", False, False),
        ("staging-synced", False, False),
        ("prior-written", False, False),
        ("prior-synced", False, True),
        ("prior-directory-synced", False, True),
        ("replace-before", False, True),
        ("replace-after", True, True),
        ("final-directory-synced", True, True),
    ],
)
def test_original_stopped_restore_sigkill_prefix(  # noqa: PLR0915 -- Actual child death, next native start and retained-state refusal.
    tmp_path: Path,
    cut: str,
    restored: bool,
    prior_complete: bool,
    record_property: Callable[[str, object], None],
) -> None:
    state, destination = tmp_path / "state", tmp_path / "daily"
    clock = SystemClock()
    settings = core_database_settings(state)
    name = snapshot_name(SnapshotKind.DAILY, CREATED_MS)
    staged, prior = state / (".core.restore-" + name), state / (".core.before-" + name)
    with _restore_child(tmp_path, cut) as child:
        ready = child.read_line(protocol_timeout_s=WAIT_S).split()
        assert ready[0] == "READY"
        assert int(ready[1]) == child.process.pid
        baseline = _document(child.read_line(protocol_timeout_s=WAIT_S))
        blocked = _document(child.read_line(protocol_timeout_s=WAIT_S))
        assert blocked["cut"] == cut
        assert blocked["session"] == child.real_pid
        descriptors = cast("list[dict[str, object]]", blocked["fds"])
        assert any(
            row["path"] == str(state) and stat.S_ISDIR(cast("int", row["mode"]))
            for row in descriptors
        )
        probe = WriterLock(settings.path, clock)
        try:
            with pytest.raises(WriterLockHeldError):
                probe.acquire(create_database=False)
        finally:
            probe.release()
        for directory in (state, destination):
            fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
            try:
                with pytest.raises(BlockingIOError):
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            finally:
                os.close(fd)
        handle = ProcessHandle(child.real_pid)
        try:
            handle.terminate()
            handle.wait()
            child.process.wait(timeout=WAIT_S)
        finally:
            handle.close()
        assert child.process.returncode == -signal.SIGKILL
    assert all(
        stream is not None and stream.closed
        for stream in (child.process.stdin, child.process.stdout, child.process.stderr)
    )
    # These are real post-pidfd kernel reacquisitions, before any new SQLite owner.
    lock = WriterLock(settings.path, clock)
    lock.acquire(create_database=False)
    try:
        with Directory(state, os.getuid()), Directory(destination, os.getuid()):
            current_fact = _file_fact(settings.path)
            assert (
                current_fact["sha256"]
                == baseline["snapshot_sha256" if restored else "later_sha256"]
            )
            retained = {path.name: _file_fact(path) for path in (staged, prior) if path.exists()}
            assert staged.exists() is (not restored)
            if prior_complete:
                assert retained[prior.name]["sha256"] == baseline["later_sha256"]
    finally:
        lock.release()

    store, started = _open_original(settings, clock)
    try:
        # WriterThread._open already ran NativeAuditPrefix/AuditLog.verify on this
        # actual core.db. Observe the original full verification again for its head.
        head = started.call(
            lambda writer: AuditLog(writer, clock).verify(),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
        assert head.sequence == (2 if restored else 3)
        assert head.row_hash == baseline["snapshot_audit_hash" if restored else "later_audit_hash"]
        assert started.call(
            lambda writer: writer.query("PRAGMA quick_check"),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        ) == [("ok",)]
        assert (
            started.call(schema_digest, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
            == baseline["schema_digest"]
        )
        if prior_complete:
            copy_owner = SQLiteSnapshotOwner(store, settings)
            copy_file = resolve_database_file(prior, create=False)
            with copy_owner.open_copy(copy_file, _copy_settings(settings, prior)) as reader:
                assert reader.query("PRAGMA quick_check") == [("ok",)]
                assert reader.query("PRAGMA integrity_check") == [("ok",)]
                assert schema_digest(reader) == baseline["schema_digest"]
                assert reader.query("SELECT count(*) FROM audit_log") == [(3,)]
                assert reader.query("SELECT row_hash FROM audit_log ORDER BY seq DESC LIMIT 1") == [
                    (baseline["later_audit_hash"],)
                ]
        if not restored:
            # A new genuine owner must itself stop/join before a new restore attempt.
            # The raw retained stage is not removed or promoted from its byte hash.
            database = resolve_database_file(settings.path, create=False)
            budget = _budget(clock)
            failure = _stop_original(started, database, budget)
            unchanged_main = _file_fact(settings.path)
            with pytest.raises(FileExistsError):
                restore_snapshot(
                    directory=destination,
                    name=name,
                    settings=settings,
                    expected_schema=started.schema,
                    owner_uid=os.getuid(),
                    budget=budget,
                    sqlite_owner=SQLiteSnapshotOwner(
                        store, settings, retire_original=_verify_stopped(started, failure)
                    ),
                )
            assert _file_fact(settings.path) == unchanged_main
            remaining = {path.name: _file_fact(path) for path in (staged, prior) if path.exists()}
            assert remaining == retained
    finally:
        started.close()
    record_property(
        "fn27_restore_component_prefix",
        json.dumps(
            {
                "cut": cut,
                "component_only": True,
                "core_state": "RESTORED" if restored else "ORIGINAL",
                "native_audit_sequence": head.sequence,
                "native_audit_hash": head.row_hash,
                "retained": retained,
                "temporary_state": (
                    "HOLD_SAME_NAME_FILE_EXISTS" if not restored else "PRIOR_PRESERVED"
                ),
                "attempt_outcome": "COMPLETED_SWAP" if restored else "ABORTED_RESTORE_HOLD",
                "financial_convergence": "REQUIRES_ORIGINAL_P5_FIXTURES",
            },
            sort_keys=True,
        ),
    )


if __name__ == "__main__":
    try:
        _restore_in_child(Path(sys.argv[1]), sys.argv[2])
    except BaseException:  # noqa: BLE001 -- Preserve child failure without guessed mutable cleanup.
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)
