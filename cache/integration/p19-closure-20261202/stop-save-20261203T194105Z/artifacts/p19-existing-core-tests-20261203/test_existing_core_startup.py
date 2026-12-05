"""Normal native preflight uses an existing Core; it does not initialize one.

These two component controls call ProductionExecutionBootstrap.prepare directly,
with no provisioning command or first-run token. Only the existing MountSource
and KEY_MISSING vault input seams are supplied; Store, SQLite, migrations, Audit
and kernel locks remain original. KEY_MISSING grants no PAPER/S11/entry authority.
The missing-Core case is expected RED by source inspection at a5445b1e6da2455c;
all runtime execution is UNRUN until the official Linux qualification.
"""

from __future__ import annotations

import asyncio
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING, Any

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service.test_app import FakeVault, settings_at
from tests.unit.store.support import local_disk_mounts
from trader.store import (
    DatabaseSettings,
    SqliteGrade,
    Store,
    StoreError,
    StoreRefusal,
    SynchronousMode,
    WriterLock,
    core_database_settings,
    lock_path_for,
    market_database_settings,
)
from trader.store import store as store_module
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.database_file import sqlite_sidecar_paths
from trader.store.migrate import migrate
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap
from trader_domain.clock import SystemClock

if TYPE_CHECKING:
    from collections.abc import Iterator

    import pytest

    from trader.config.settings import Settings


@contextmanager
def _normal_owner(
    settings: Settings, clock: SystemClock
) -> Iterator[tuple[asyncio.Runner, ProductionExecutionBootstrap, ExecutionStoreRuntime]]:
    """Keep the prepare/reap loop alive; join before closing the borrowed Store."""
    runtime = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    owner = ProductionExecutionBootstrap(settings, runtime)
    failures: list[BaseException] = []
    with asyncio.Runner() as runner:
        try:
            yield runner, owner, runtime
        except BaseException as error:  # noqa: BLE001 -- Keep the test failure alongside independent cleanup debt.
            failures.append(error)
        try:
            runner.run(owner.reap())
        except BaseException as error:  # noqa: BLE001 -- Physical worker retirement errors must stay visible.
            failures.append(error)
        if owner.workers_retired:
            try:
                runtime.close()
            except BaseException as error:  # noqa: BLE001 -- Preserve the original Store close failure as well.
                failures.append(error)
        else:
            failures.append(AssertionError("native workers remain; borrowed Store cannot close"))
    if len(failures) == 1:
        raise failures[0]
    if failures:
        raise BaseExceptionGroup("native preflight and retirement failures", failures)


def test_normal_prepare_missing_core_refuses_before_database_or_lock_creation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A real empty local state home must not become a new Core during normal start."""
    settings = settings_at(tmp_path)
    data = settings.bootstrap.data_path()
    clock = SystemClock()
    mounts = local_disk_mounts(data)
    monkeypatch.setattr(store_module, "SystemMounts", lambda: mounts)
    assert tuple(data.iterdir()) == ()
    core = core_database_settings(data).path
    names = (core, lock_path_for(core), *sqlite_sidecar_paths(core))
    creates: list[tuple[str, int | None]] = []
    connections: list[object] = []
    original_open, original_connect = os.open, sqlite3.connect

    def observed_open(
        path: str | bytes | os.PathLike[str] | os.PathLike[bytes],
        flags: int,
        mode: int = 0o777,
        *,
        dir_fd: int | None = None,
    ) -> int:
        # Observe the real syscall before delegation: even create-then-remove is a failure.
        candidate = Path(os.fsdecode(path))
        if flags & os.O_CREAT and (candidate.is_relative_to(data) or dir_fd is not None):
            creates.append((os.fsdecode(path), dir_fd))
        return original_open(path, flags, mode, dir_fd=dir_fd)

    def observed_connect(*args: Any, **kwargs: Any) -> sqlite3.Connection:
        connections.append(args[0] if args else kwargs.get("database"))
        connection: sqlite3.Connection = original_connect(*args, **kwargs)
        return connection

    monkeypatch.setattr(os, "open", observed_open)
    monkeypatch.setattr(sqlite3, "connect", observed_connect)
    events: list[str] = []
    vault = FakeVault(events, "KEY_MISSING")
    refusal: StoreError | None = None
    with _normal_owner(settings, clock) as (runner, owner, _runtime):
        try:
            runner.run(owner.prepare(vault))
        except StoreError as error:
            refusal = error
    assert creates == []
    assert connections == []
    assert events == []
    assert not any(path.exists() for path in names)
    assert tuple(data.iterdir()) == ()
    assert refusal is not None
    assert refusal.refusal is StoreRefusal.DATABASE_MISSING


def test_normal_key_missing_preflight_preserves_existing_core_audit_sentinel(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Original FULL fixture initialization precedes the distinct normal preflight."""
    settings = settings_at(tmp_path)
    data = settings.bootstrap.data_path()
    clock = SystemClock()
    mounts = local_disk_mounts(data)
    monkeypatch.setattr(store_module, "SystemMounts", lambda: mounts)
    core = core_database_settings(data)
    market = market_database_settings(data)
    sentinel = {"purpose": "existing Core survives normal KEY_MISSING preflight", "value": 37}
    with Store(clock, mounts=mounts) as seed:
        writer = seed.open_writer(core)
        migrate(writer, clock)
        audit = AuditLog(writer, clock)
        saved = audit.append(
            "fn23.existing_core_sentinel", sentinel, AuditContext("SYSTEM", "test.fn23.fixture")
        )
        assert audit.verify() == saved
        # Registered Market migration also requires a FULL original fixture lifetime.
        market_writer = seed.open_writer(
            DatabaseSettings(
                path=market.path,
                synchronous=SynchronousMode.FULL,
                busy_timeout_ms=market.busy_timeout_ms,
                wal_autocheckpoint_pages=market.wal_autocheckpoint_pages,
            )
        )
        assert migrate(market_writer, clock).database_name == "market.db"
    before = core.path.stat()
    events: list[str] = []
    vault = FakeVault(events, "KEY_MISSING")
    with _normal_owner(settings, clock) as (runner, owner, runtime):
        result = runner.run(owner.prepare(vault))
        assert result.schema.database_name == "core.db"
        assert result.grade.grade in {SqliteGrade.PASS, SqliteGrade.WARN}
        assert result.vault_state == "KEY_MISSING"
        assert events == ["vault.assess"]
        # This synchronous public loan runs off the prepare event loop on the same Writer.
        assert (
            runtime.startup_call(lambda _owner, writer: AuditLog(writer, clock).verify()).sequence
            >= saved.sequence
        )
        assert (
            runtime.startup_call(
                lambda _owner, writer: AuditLog(writer, clock).payload(saved.sequence)
            )
            == sentinel
        )
        assert runtime.startup_call(
            lambda _owner, writer: AuditLog(writer, clock).rows_with_prefix("fn23.")
        ) == (("fn23.existing_core_sentinel", sentinel),)
        during = core.path.stat()
        assert (during.st_dev, during.st_ino) == (before.st_dev, before.st_ino)
    # Probe only after actual worker join and original Store close; never open live DB bytes.
    lock = WriterLock(core.path, clock)
    try:
        lock.acquire(create_database=False)
        assert lock.held
        assert lock.verify_still_held()
    finally:
        lock.release()
