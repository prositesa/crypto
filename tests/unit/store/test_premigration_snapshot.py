"""Original pending Core migration snapshot controls; behavior is UNRUN on Windows.

The owned native child retains fatal raw/FD debt to kernel exit. An actual older
registered Core schema is created by the original migration engine and scripts.
PRE_ACTIVATION's original quick_check is kept; no Daily/FULL-Audit receipt is
claimed. Component test deadlines use the original functional wait only.
"""

from __future__ import annotations

import errno
import hashlib
import json
import os
import shutil
import sqlite3
import stat
import subprocess
import sys
import threading
from pathlib import Path
from typing import TYPE_CHECKING
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parents[3]
if __name__ == "__main__":
    sys.path[:0] = [str(ROOT / "src"), str(ROOT)]

import trader.store.migrate as migrate_module  # noqa: E402
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS  # noqa: E402
from tests.support.owned_subprocess import DescendantOwner, run_owned  # noqa: E402
from tests.unit.store.runtime_support import Background  # noqa: E402
from tests.unit.store.support import STEP_1B_NS, local_disk_mounts  # noqa: E402
from trader.store import Store, core_database_settings  # noqa: E402
from trader.store.audit_db import AuditContext, AuditLog  # noqa: E402
from trader.store.database_file import resolve_database_file  # noqa: E402
from trader.store.migrate import Migration, SchemaKind, migrate, migrations  # noqa: E402
from trader.store.snapshot_cycle import SnapshotCycle  # noqa: E402
from trader.store.snapshot_owner import SQLiteSnapshotOwner  # noqa: E402
from trader.store.snapshots import (  # noqa: E402
    Directory,
    MissingSnapshotHookError,
    SnapshotCancelledError,
)
from trader.store.writer_thread import WriterThread  # noqa: E402
from trader_domain.backup_model import PreActivationReason, SnapshotKind  # noqa: E402
from trader_domain.clock import NS_PER_MS, ManualClock  # noqa: E402

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.store.database_file import DatabaseFile
    from trader.store.migrate import SchemaFact
    from trader.store.snapshots import (
        DurabilityFailure,
        SnapshotBudget,
        SnapshotResult,
        SnapshotTarget,
    )
    from trader_domain.backup_model import PreActivationRequest

WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


def _contains(error: BaseException, expected: BaseException, seen: set[int] | None = None) -> bool:
    if error is expected:
        return True
    visited = set() if seen is None else seen
    if id(error) in visited:
        return False
    visited.add(id(error))
    if isinstance(error, BaseExceptionGroup) and any(
        _contains(child, expected, visited) for child in error.exceptions
    ):
        return True
    return any(
        cause is not None and _contains(cause, expected, visited)
        for cause in (error.__cause__, error.__context__)
    )


def _seed(data: Path, clock: ManualClock, *, pending: bool) -> None:
    original = migrations
    registered = original(SchemaKind.CORE)
    assert tuple(row.version for row in registered) == (1, 3, 4, 5)

    def available(kind: SchemaKind) -> tuple[Migration, ...]:
        return registered[:3] if pending and kind is SchemaKind.CORE else original(kind)

    with (
        patch.object(migrate_module, "migrations", available),
        Store(clock, mounts=local_disk_mounts(data)) as store,
    ):
        writer = store.open_writer(core_database_settings(data))
        fact = migrate(writer, clock)
        assert fact.version == (4 if pending else 5)
        AuditLog(writer, clock).append(
            "fn27.before_migration_seed", {"value": 37}, AuditContext("SYSTEM", "test.seed")
        )


def _version(data: Path) -> int:
    connection = sqlite3.connect(
        core_database_settings(data).path.as_uri() + "?mode=ro", uri=True, autocommit=True
    )
    try:
        row = connection.execute("SELECT max(version) FROM schema_migrations").fetchone()
        assert row is not None
        assert type(row[0]) is int
        return row[0]
    finally:
        connection.close()


def _cold_audit(
    result: SnapshotResult, data: Path, clock: ManualClock, check: Callable[[], None]
) -> None:
    """Verify a genuine canonical cold Core; the published artifact stays untouched."""
    digest = hashlib.sha256(result.path.read_bytes()).hexdigest()
    cold = data / "cold-snapshot"
    cold.mkdir(mode=0o700)
    settings = core_database_settings(cold)
    shutil.copyfile(result.path, settings.path)
    # Fixture setup only: the original Store establishes its required WAL configuration.
    # No migration runs on this copied v4 Core, and no published snapshot is modified.
    with Store(clock, mounts=local_disk_mounts(cold)) as setup:
        setup.open_writer(settings)
    with (
        Store(clock, mounts=local_disk_mounts(cold)) as store,
        store.open_reader(settings) as reader,
        reader.snapshot(check),
    ):
        assert reader.query("SELECT max(version) FROM schema_migrations") == [(4,)]
        assert AuditLog(reader, clock).verify().sequence == 1
    assert digest == result.marker.sha256
    assert hashlib.sha256(result.path.read_bytes()).hexdigest() == digest


def _run_child(data: Path, mode: str) -> None:  # noqa: C901, PLR0912, PLR0915 -- One retained native startup, failure and physical-retirement case.
    clock = ManualClock(STEP_1B_NS)
    _seed(data, clock, pending=mode != "current")
    backup = data / "backups"
    backup.mkdir(mode=0o700)
    deadline = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
    cancelled = threading.Event()
    owner = WriterThread.prepare_existing_core(
        core_database_settings(data),
        clock,
        store_factory=lambda: Store(clock, mounts=local_disk_mounts(data)),
        deadline_ns=deadline,
        snapshot_directory=None if mode == "missing_root" else backup,
        snapshot_owner_uid=None if mode == "missing_root" else os.getuid(),
        cancellation=cancelled,
    )
    fault = OSError(errno.EIO, "reported native pre-migration boundary failure")
    entered, release, observed = (threading.Event() for _ in range(3))
    native_sync, native_close = os.fsync, Directory.close
    original_before = SnapshotCycle.before_change
    original_vacuum = SQLiteSnapshotOwner.vacuum_into
    failures: list[BaseException] = []
    sync_failed = False
    snapshot_key: tuple[int, int] | None = None
    copy_finished = False
    captured_horizons: list[int] = []

    def before(
        cycle: SnapshotCycle,
        *,
        request: PreActivationRequest,
        created_utc_ms: int,
        budget: SnapshotBudget,
    ) -> SnapshotResult:
        captured_horizons.append(budget.deadline_ns)
        assert budget.cancellation is cancelled
        result = original_before(
            cycle, request=request, created_utc_ms=created_utc_ms, budget=budget
        )
        if mode == "late_deadline":
            clock.advance_ns(FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS + 1)
        elif mode == "late_cancel":
            cancelled.set()
        return result

    def vacuum(
        original: SQLiteSnapshotOwner,
        source: DatabaseFile,
        target: SnapshotTarget,
        check: Callable[[], None],
        *,
        durability: DurabilityFailure,
    ) -> None:
        nonlocal snapshot_key, copy_finished
        original_vacuum(original, source, target, check, durability=durability)
        # Witness the ORIGINAL completed copy and its still-owned target FD inode.
        snapshot_key = target.key
        copy_finished = True

    def sync(fd: int) -> None:
        nonlocal sync_failed
        native_sync(fd)
        status = os.fstat(fd)
        actual_copy = copy_finished and snapshot_key == (status.st_dev, status.st_ino)
        if mode == "cancel" and actual_copy:
            cancelled.set()
        if mode == "io" and actual_copy and stat.S_ISREG(status.st_mode) and not sync_failed:
            sync_failed = True
            raise fault

    def close(directory: Directory) -> None:
        if mode == "io" and sync_failed:
            entered.set()
            observed.set()
            if not release.wait(WAIT_S):
                raise TimeoutError("original cleanup was not released")
        native_close(directory)
        if mode == "close" and directory.path.name == "snapshot":
            raise fault

    def check() -> None:
        if clock.monotonic_ns() >= deadline:
            raise TimeoutError("original unchanged startup deadline")

    with (
        patch("trader.store.store.SystemMounts", return_value=local_disk_mounts(data)),
        patch.object(SnapshotCycle, "before_change", before),
        patch.object(SQLiteSnapshotOwner, "vacuum_into", vacuum),
        patch.object(os, "fsync", sync),
        patch.object(Directory, "close", close),
    ):

        def open_original() -> SchemaFact:
            try:
                return owner.start_existing_core(check=check)
            finally:
                observed.set()

        opening = Background(open_original, "actual-core-opening")
        if mode == "io":
            try:
                assert observed.wait(WAIT_S)
                if not entered.is_set():
                    opening.join()
                    if opening.error is not None:
                        raise opening.error
                    raise AssertionError("actual snapshot cleanup boundary was not reached")
                assert copy_finished
                assert snapshot_key is not None
                assert not opening.done.is_set()
                assert owner._reader is None
                assert _version(data) == 4
                writer = owner._writer
                assert writer is not None
                original = writer._existing_core_open
                assert original is not None
                assert original.failed
            finally:
                release.set()
        opening.join()
        error = opening.error
        if error is not None:
            failures.append(error)
        if mode in {"pending", "current"}:
            if error is not None:
                raise error
            assert opening.value is not None
            assert opening.value.version == 5
            assert _version(data) == 5
            cycle = owner._premigration_cycle
            if mode == "current":
                assert cycle is None
                assert tuple(backup.iterdir()) == ()
                assert captured_horizons == []
            else:
                assert cycle is not None
                assert len(cycle.completed) == 1
                request, result = cycle.before_change_results[0]
                assert request.reason is PreActivationReason.MIGRATION
                assert result.marker.kind is SnapshotKind.PRE_ACTIVATION
                assert result.marker.daily_check is None
                assert captured_horizons == [deadline]
                settings = core_database_settings(data)
                with Store(clock, mounts=local_disk_mounts(data)) as copy_store:
                    adapter = SQLiteSnapshotOwner(copy_store, settings)
                    copy = resolve_database_file(result.path, create=False)
                    copy_settings = settings.model_copy(update={"path": result.path})
                    reader = adapter.open_copy(copy, copy_settings)
                    try:
                        assert reader.query("SELECT max(version) FROM schema_migrations") == [(4,)]
                    finally:
                        reader.close()
                _cold_audit(result, data, clock, check)
            owner.close()
            assert not owner.existing_core_debt
        else:
            assert error is not None
            assert owner._reader is None
            assert _version(data) == 4
            if mode == "missing_root":
                assert isinstance(error, MissingSnapshotHookError)
                assert owner._premigration_cycle is None
                assert tuple(backup.iterdir()) == ()
            elif mode in {"cancel", "late_cancel"}:
                assert isinstance(error, SnapshotCancelledError)
                assert cancelled.is_set()
                assert owner._writer is not None
                assert owner._writer._existing_core_open is not None
                assert not owner._writer._existing_core_open.failed
                if mode == "late_cancel":
                    cycle = owner._premigration_cycle
                    assert cycle is not None
                    assert len(cycle.completed) == 1
                    assert captured_horizons == [deadline]
            elif mode == "late_deadline":
                assert isinstance(error, TimeoutError)
                cycle = owner._premigration_cycle
                assert cycle is not None
                assert len(cycle.completed) == 1
                assert captured_horizons == [deadline]
            else:
                assert _contains(error, fault)
            try:
                owner.close()
            except BaseException as cleanup:  # noqa: BLE001 -- Fatal custody remains until kernel exit.
                failures.append(cleanup)
            if mode == "late_cancel":
                assert not owner.existing_core_debt
                assert owner._existing_core_joined.is_set()
            if mode in {"io", "close"}:
                assert owner.existing_core_debt
                assert any(_contains(failure, fault) for failure in failures)
                assert owner._store is not None
    sys.stdout.write(json.dumps({"mode": mode, "assertions": "completed"}) + "\n")
    sys.stdout.flush()
    os._exit(0)


@pytest.mark.parametrize(
    "mode",
    ["pending", "current", "missing_root", "late_deadline", "cancel", "late_cancel", "io", "close"],
)
def test_original_premigration_snapshot(tmp_path: Path, mode: str) -> None:
    data = tmp_path / "data"
    data.mkdir(mode=0o700)
    custody = DescendantOwner()
    try:
        result = run_owned(
            [
                sys.executable,
                "-X",
                "utf8",
                str(Path(__file__).resolve()),
                "--premigration",
                mode,
                str(data),
            ],
            cwd=ROOT,
            timeout_s=WAIT_S,
            encoding="utf-8",
            owner=custody,
        )
    except subprocess.TimeoutExpired as error:
        captured = error.stderr
        text = captured.decode("utf-8", errors="replace") if captured is not None else ""
        if text:
            error.add_note(
                "owned child stderr tail (full stderr retained on exception):\n" + text[-8192:]
            )
        raise
    finally:
        custody.close()
    assert result.returncode == 0, result.stdout + result.stderr
    assert json.loads(result.stdout) == {"mode": mode, "assertions": "completed"}
    assert _version(data) == (5 if mode in {"pending", "current"} else 4)


if __name__ == "__main__":
    assert len(sys.argv) == 4
    assert sys.argv[1] == "--premigration"
    _run_child(Path(sys.argv[3]), sys.argv[2])
