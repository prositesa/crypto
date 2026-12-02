"""FN27 original-owner publication prefixes; Linux runtime cases remain UNRUN.

One real Store/core.db, registered migrations and a nonempty AuditLog survive each
owned child SIGKILL. The actual SQLiteSnapshotOwner/ReaderConnection perform the
copy and detached-copy checks. Instrumentation delegates native SQLite progress,
fsync and link; it parks only at the selected observed boundary.

At marker-link.after the pending/final aliases still have two links: the original
verifier must HOLD. Raw marker/copy diagnostics grant no readiness. Once pending
is unlinked, final-directory-sync prefixes must pass the strict original verifier.
Recovery/convergence of an interrupted alias remains a separate owner binding.

This is component write-prefix evidence. It establishes no PAPER order,
protection, S11, service readiness, restore receipt or whole-phase result.
"""

from __future__ import annotations

import contextlib
import fcntl
import hashlib
import json
import os
import select
import signal
import sqlite3
import stat
import subprocess
import sys
import traceback
from pathlib import Path
from threading import Event
from typing import TYPE_CHECKING, cast
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parents[3]
if __name__ == "__main__":
    # The child uses the same frozen checkout under -I, including its test helpers.
    sys.path[:0] = [str(ROOT / "src"), str(ROOT)]

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS  # noqa: E402
from tests.unit.store.support import Child, ProcessHandle, local_disk_mounts  # noqa: E402
from trader.store import Store, WriterLockHeldError  # noqa: E402
from trader.store.audit_db import AuditContext, AuditLog  # noqa: E402
from trader.store.connection import ReaderConnection  # noqa: E402
from trader.store.database_file import resolve_database_file  # noqa: E402
from trader.store.migrate import migrate, observe_schema, schema_digest  # noqa: E402
from trader.store.settings import DatabaseSettings, core_database_settings  # noqa: E402
from trader.store.snapshot_owner import SQLiteSnapshotOwner  # noqa: E402
from trader.store.snapshots import (  # noqa: E402
    Directory,
    SnapshotBudget,
    SnapshotError,
    create_snapshot,
    verify_snapshot,
)
from trader.store.writer_lock import WriterLock  # noqa: E402
from trader_domain.backup_model import (  # noqa: E402
    SnapshotKind,
    decode_marker,
    marker_name,
    snapshot_name,
)
from trader_domain.clock import NS_PER_MS, ManualClock, SystemClock  # noqa: E402

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

    from trader.store.migrate import SchemaFact
    from trader_domain.backup_model import SnapshotMarker

CREATED_MS = 1_794_443_400_123
WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
AUDIT_CONTEXT = AuditContext("SYSTEM", "test.fn27.original.publication")


def _budget() -> SnapshotBudget:
    clock = SystemClock()
    return SnapshotBudget(
        clock, clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS, Event()
    )


def _document(line: str) -> dict[str, object]:
    value = json.loads(line)
    assert isinstance(value, dict)
    assert all(type(key) is str for key in value)
    return cast("dict[str, object]", value)


def _emit(line: str) -> None:
    sys.stdout.write(line + "\n")
    sys.stdout.flush()


def _owned_descriptors(base: Path) -> list[dict[str, object]]:
    """Observe the child's real kernel handles; do not open/hash source DB files."""
    result: list[dict[str, object]] = []
    for entry in Path("/proc/self/fd").iterdir():
        try:
            target = str(entry.readlink())
            status = os.fstat(int(entry.name))
        except FileNotFoundError:
            # The descriptor used by the directory enumeration has already closed.
            continue
        if target == str(base) or target.startswith(str(base) + "/"):
            result.append(
                {
                    "fd": int(entry.name),
                    "path": target,
                    "device": status.st_dev,
                    "inode": status.st_ino,
                    "mode": status.st_mode,
                }
            )
    return result


def _child_snapshot(base: Path, cut: str) -> None:  # noqa: C901, PLR0915 -- One native operation and its observed boundaries.
    state, destination = base / "state", base / "daily"
    state.mkdir(mode=0o700)
    destination.mkdir(mode=0o700)
    clock = ManualClock(CREATED_MS * NS_PER_MS)
    settings = core_database_settings(state)
    store = Store(clock, mounts=local_disk_mounts(state))
    writer = store.open_writer(settings)
    schema = migrate(writer, clock)
    audit = AuditLog(writer, clock)
    audit.append("FN27_SOURCE_FIRST", {"component": "snapshot"}, AUDIT_CONTEXT)
    audit.append("FN27_SOURCE_SECOND", {"component": "snapshot"}, AUDIT_CONTEXT)
    head = audit.verify()
    source = resolve_database_file(settings.path, create=False)
    destination_key = destination.stat()
    name = snapshot_name(SnapshotKind.DAILY, CREATED_MS)
    copy_pending = destination / ("." + name + ".pending")
    marker_pending = destination / ("." + name + ".marker-pending")
    reached = False
    directory_syncs = 0
    original_connect = cast("Callable[..., sqlite3.Connection]", sqlite3.connect)
    original_fsync, original_link = os.fsync, os.link

    def barrier(point: str) -> None:
        nonlocal reached
        if point != cut or reached:
            return
        reached = True
        _emit(json.dumps({"cut": point, "session": os.getsid(0), "fds": _owned_descriptors(base)}))
        readable, _, _ = select.select([sys.stdin], [], [], WAIT_S)
        if not readable:
            raise TimeoutError("parent did not SIGKILL the observed publication boundary")
        raise RuntimeError("publication boundary was released without the required SIGKILL")

    class ObservedConnection(sqlite3.Connection):
        def set_progress_handler(
            self, progress_handler: Callable[[], int | None] | None, n: int
        ) -> None:
            if progress_handler is None:
                super().set_progress_handler(None, n)
                return

            def observed_progress() -> int | None:
                outcome = progress_handler()
                if outcome in (0, None):
                    barrier("copy-progress")
                return outcome

            # Preserve the original operation's requested native progress granularity.
            super().set_progress_handler(observed_progress, n)

    def observed_connect(*args: object, **kwargs: object) -> sqlite3.Connection:
        if "factory" in kwargs:
            raise AssertionError("the original copy opener acquired another connection factory")
        return original_connect(*args, **kwargs, factory=ObservedConnection)

    def observed_fsync(fd: int) -> None:
        nonlocal directory_syncs
        info = os.fstat(fd)
        target = str(Path(f"/proc/self/fd/{fd}").readlink())
        is_destination = (info.st_dev, info.st_ino) == (
            destination_key.st_dev,
            destination_key.st_ino,
        )
        if is_destination:
            directory_syncs += 1
            if directory_syncs == 2:
                barrier("final-directory-sync-before")
        original_fsync(fd)
        if target == str(copy_pending):
            barrier("copy-file-synced")
        elif target == str(marker_pending):
            barrier("marker-file-synced")
        elif is_destination:
            if directory_syncs == 1:
                barrier("copy-directory-synced")
            elif directory_syncs == 2:
                barrier("final-directory-synced")

    def observed_link(
        src: str,
        dst: str,
        *,
        src_dir_fd: int | None = None,
        dst_dir_fd: int | None = None,
        follow_symlinks: bool = True,
    ) -> None:
        original_link(
            src,
            dst,
            src_dir_fd=src_dir_fd,
            dst_dir_fd=dst_dir_fd,
            follow_symlinks=follow_symlinks,
        )
        if src == copy_pending.name and dst == name:
            barrier("copy-linked")
        elif src == marker_pending.name and dst == marker_name(name):
            barrier("marker-linked")

    _emit(f"READY {os.getpid()}")
    _emit(
        json.dumps(
            {
                "audit_sequence": head.sequence,
                "audit_hash": head.row_hash,
                "schema_version": schema.version,
                "schema_checksum": schema.checksum,
                "schema_digest": schema.schema_sha256,
                "source_device": source.device,
                "source_inode": source.inode,
            }
        )
    )
    # SQLiteSnapshotOwner calls ReaderConnection.vacuum_snapshot unchanged. SQLite
    # performs its own native I/O; the wrappers below delegate the real operations.
    with (
        patch("trader.store.connection.sqlite3.connect", new=observed_connect),
        patch("trader.store.snapshots.os.fsync", new=observed_fsync),
        patch("trader.store.snapshots.os.link", new=observed_link),
    ):
        create_snapshot(
            source=source,
            settings=settings,
            directory=destination,
            owner_uid=os.getuid(),
            kind=SnapshotKind.DAILY,
            created_utc_ms=CREATED_MS,
            expected_schema=schema,
            budget=_budget(),
            sqlite_owner=SQLiteSnapshotOwner(store, settings),
        )
    raise AssertionError(f"the original publication never reached {cut}")


@contextlib.contextmanager
def _snapshot_child(base: Path, cut: str) -> Iterator[Child]:
    # The selected test file is also the child script: no generated/mutated producer.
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
                # A failed helper construction still owns the launched process/pipes.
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
                    "snapshot child body and retirement failed", [primary, cleanup]
                ) from None
            raise


def _copy_settings(settings: DatabaseSettings, path: Path) -> DatabaseSettings:
    return DatabaseSettings(
        path=path,
        synchronous=settings.synchronous,
        busy_timeout_ms=settings.busy_timeout_ms,
        wal_autocheckpoint_pages=settings.wal_autocheckpoint_pages,
    )


def _copy_diagnostics(
    owner: SQLiteSnapshotOwner,
    settings: DatabaseSettings,
    path: Path,
    schema: SchemaFact,
    marker: SnapshotMarker,
) -> dict[str, object]:
    """Independent file/SQLite observations, including for a verifier-HOLD prefix."""
    actual_digest = hashlib.sha256(path.read_bytes()).hexdigest()
    assert marker.sha256 == actual_digest
    assert marker.daily_check is not None
    assert marker.daily_check.row_counts["audit_log"] == 2
    assert marker.daily_check.schema_version == schema.version
    assert marker.daily_check.expected_schema_version == schema.version
    copy = resolve_database_file(path, create=False)
    with owner.open_copy(copy, _copy_settings(settings, copy.path)) as reader:
        assert isinstance(reader, ReaderConnection)
        quick = reader.query("PRAGMA quick_check")
        integrity = reader.query("PRAGMA integrity_check")
        digest = schema_digest(reader)
        rows = reader.query("SELECT count(*) FROM audit_log")
        assert quick == [("ok",)]
        assert integrity == [("ok",)]
        assert digest == schema.schema_sha256
        assert rows == [(2,)]
    return {
        "copy_sha256": actual_digest,
        "quick_check": quick,
        "integrity_check": integrity,
        "schema_digest": digest,
        "audit_rows": rows,
    }


@pytest.mark.skipif(sys.platform != "linux", reason="real Linux pidfd/SIGKILL/SQLite/FD custody")
@pytest.mark.parametrize(
    ("cut", "visible_marker", "transient_hold"),
    [
        ("copy-progress", False, False),
        ("copy-file-synced", False, False),
        ("copy-linked", False, False),
        ("copy-directory-synced", False, False),
        ("marker-file-synced", False, False),
        ("marker-linked", True, True),
        ("final-directory-sync-before", True, False),
        ("final-directory-synced", True, False),
    ],
)
def test_actual_original_owner_sigkill_publication_prefix(  # noqa: PLR0915 -- Same child/kernel/source/snapshot chronology.
    tmp_path: Path,
    cut: str,
    visible_marker: bool,
    transient_hold: bool,
    record_property: Callable[[str, object], None],
) -> None:
    state, destination = tmp_path / "state", tmp_path / "daily"
    clock = ManualClock(CREATED_MS * NS_PER_MS)
    settings = core_database_settings(state)
    name = snapshot_name(SnapshotKind.DAILY, CREATED_MS)
    with _snapshot_child(tmp_path, cut) as child:
        ready = child.read_line(protocol_timeout_s=WAIT_S).split()
        assert len(ready) == 2
        assert ready[0] == "READY"
        assert int(ready[1]) == child.process.pid
        baseline = _document(child.read_line(protocol_timeout_s=WAIT_S))
        blocked = _document(child.read_line(protocol_timeout_s=WAIT_S))
        assert blocked["cut"] == cut
        assert blocked["session"] == child.real_pid
        assert baseline["audit_sequence"] == 2
        descriptors = cast("list[dict[str, object]]", blocked["fds"])
        assert any(
            row["path"] == str(settings.path)
            and row["device"] == baseline["source_device"]
            and row["inode"] == baseline["source_inode"]
            for row in descriptors
        )
        assert any(
            row["path"] == str(destination) and stat.S_ISDIR(cast("int", row["mode"]))
            for row in descriptors
        )
        # Observe real kernel exclusion while the child is parked, before SIGKILL.
        probe = WriterLock(settings.path, clock)
        try:
            with pytest.raises(WriterLockHeldError):
                probe.acquire(create_database=False)
        finally:
            probe.release()
        directory_fd = os.open(destination, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
        try:
            with pytest.raises(BlockingIOError):
                fcntl.flock(directory_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        finally:
            os.close(directory_fd)
        handle = ProcessHandle(child.real_pid)
        try:
            handle.terminate()
            handle.wait()  # Original pidfd wait proves kernel descriptors have exited.
            child.process.wait(timeout=WAIT_S)
        finally:
            handle.close()
        assert child.process.returncode == -signal.SIGKILL
        observed_marker = (destination / marker_name(name)).exists()

    # Child.dispose bounded/reaped the process, joined pipe readers and closed every pipe.
    assert all(
        stream is not None and stream.closed
        for stream in (child.process.stdin, child.process.stdout, child.process.stderr)
    )
    with Store(clock, mounts=local_disk_mounts(state)) as store:
        # Reacquire the actual writer kernel lock; numeric child FD slots are not
        # interpreted in this process. The same source inode and durable Audit stay.
        writer = store.open_writer(settings, wait_for_dead_holder=True)
        assert (settings.path.stat().st_dev, settings.path.stat().st_ino) == (
            baseline["source_device"],
            baseline["source_inode"],
        )
        assert writer.query("PRAGMA quick_check") == [("ok",)]
        head = AuditLog(writer, clock).verify()
        assert head.sequence == 2
        assert head.row_hash == baseline["audit_hash"]
        schema = observe_schema(writer, clock)
        assert schema is not None
        assert schema.version == baseline["schema_version"]
        assert schema.checksum == baseline["schema_checksum"]
        assert schema_digest(writer) == baseline["schema_digest"]
        diagnostics: dict[str, object] = {
            "cut": cut,
            "component_only": True,
            "marker_visible": observed_marker,
            "source_audit_sequence": head.sequence,
            "source_audit_hash": head.row_hash,
        }
        with Directory(destination, os.getuid()) as directory:
            if observed_marker:
                owner = SQLiteSnapshotOwner(store, settings)
                if transient_hold:
                    published = destination / marker_name(name)
                    pending = destination / ("." + name + ".marker-pending")
                    final_stat, pending_stat = published.stat(), pending.stat()
                    assert final_stat.st_nlink == 2
                    assert (final_stat.st_dev, final_stat.st_ino) == (
                        pending_stat.st_dev,
                        pending_stat.st_ino,
                    )
                    with pytest.raises(SnapshotError, match="ownership, type, links or device"):
                        verify_snapshot(
                            directory=directory,
                            name=name,
                            settings=settings,
                            expected_schema=schema,
                            budget=_budget(),
                            sqlite_owner=owner,
                        )
                    raw_marker = published.read_bytes()
                    marker = decode_marker(raw_marker)
                    assert marker.name == name
                    diagnostics.update(
                        marker_state="HOLD_OWNED_TRANSIENT_ALIAS",
                        marker_raw_hex=raw_marker.hex(),
                        marker_sha256=hashlib.sha256(raw_marker).hexdigest(),
                        marker_links=final_stat.st_nlink,
                    )
                else:
                    marker = verify_snapshot(
                        directory=directory,
                        name=name,
                        settings=settings,
                        expected_schema=schema,
                        budget=_budget(),
                        sqlite_owner=owner,
                    )
                    diagnostics["marker_state"] = "VERIFIED_COMPONENT_COPY"
                diagnostics.update(
                    _copy_diagnostics(owner, settings, destination / name, schema, marker)
                )
            else:
                assert not (destination / marker_name(name)).exists()
                diagnostics["marker_state"] = "INCOMPLETE_NO_MARKER"
    assert observed_marker is visible_marker
    record_property("fn27_component_publication_prefix", json.dumps(diagnostics, sort_keys=True))


if __name__ == "__main__":
    try:
        _child_snapshot(Path(sys.argv[1]), sys.argv[2])
    except BaseException:  # noqa: BLE001 -- Child reports the original failure, then exits without storage cleanup.
        # No guessed graceful close/checkpoint after a real unexpected storage fault.
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)
