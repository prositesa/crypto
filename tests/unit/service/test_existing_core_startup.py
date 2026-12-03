"""Normal native preflight uses an existing Core; it does not initialize one.

Normal-start component controls call ProductionExecutionBootstrap.prepare directly,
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
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import closing, contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from threading import Event
from typing import TYPE_CHECKING, Any

import pytest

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
from trader.store.writer_thread import WriterClosedError
from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap
from trader_domain.clock import SystemClock

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

    from trader.config.settings import Settings
    from trader.store.connection import WriterConnection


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


_WAIT_SECONDS = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


def _seed_core(settings: Settings, clock: SystemClock) -> None:
    data = settings.bootstrap.data_path()
    with Store(clock, mounts=local_disk_mounts(data)) as store:
        writer = store.open_writer(core_database_settings(data))
        migrate(writer, clock)


@dataclass
class _NativeOpeningProbe:
    admitted: Event = field(default_factory=Event)
    release: Event = field(default_factory=Event)
    retired: list[Store] = field(default_factory=list)


@contextmanager
def _held_existing_core(
    monkeypatch: pytest.MonkeyPatch, deadline: int
) -> Iterator[_NativeOpeningProbe]:
    probe = _NativeOpeningProbe()
    original_open, original_close = Store.open_existing_core, Store.close

    def held_open(
        store: Store,
        database: DatabaseSettings,
        *,
        wait_for_dead_holder: bool,
        check: Callable[[], None],
        deadline_ns: int,
    ) -> WriterConnection:
        assert deadline_ns == deadline
        writer = original_open(
            store,
            database,
            wait_for_dead_holder=wait_for_dead_holder,
            check=check,
            deadline_ns=deadline_ns,
        )
        probe.admitted.set()
        if not probe.release.wait(_WAIT_SECONDS):
            raise TimeoutError("test native admission was not released")
        check()
        return writer

    def observed_close(store: Store) -> None:
        original_close(store)
        probe.retired.append(store)

    monkeypatch.setattr(Store, "open_existing_core", held_open)
    monkeypatch.setattr(Store, "close", observed_close)
    try:
        yield probe
    finally:
        probe.release.set()


@contextmanager
def _native_callers(
    runtime: ExecutionStoreRuntime, release: Event
) -> Iterator[tuple[ThreadPoolExecutor, list[Future[Any]]]]:
    pool = ThreadPoolExecutor(max_workers=3, thread_name_prefix="test-original-core-callers")
    callers: list[Future[Any]] = []
    failures: list[BaseException] = []
    try:
        yield pool, callers
    except BaseException as error:  # noqa: BLE001 -- Preserve the assertion with independent native cleanup failures.
        failures.append(error)
    finally:
        release.set()
        for caller in callers:
            try:
                caller.result(timeout=_WAIT_SECONDS)
            except WriterClosedError as error:
                ticket = runtime._existing_core_opening
                if caller is not callers[0] or ticket is None or ticket.failure is not error:
                    failures.append(error)
            except BaseException as error:  # noqa: BLE001 -- Do not mask an independently failed close.
                if not any(error is saved for saved in failures):
                    failures.append(error)
        drained = all(caller.done() for caller in callers)
        pool.shutdown(wait=drained, cancel_futures=False)
        if not drained:
            failures.append(
                AssertionError("original caller work remains; no physical join claimed")
            )
        else:
            try:
                runtime.close()
            except BaseException as error:  # noqa: BLE001 -- Retain original Store retirement debt.
                failures.append(error)
    if failures:
        raise BaseExceptionGroup("existing Core concurrency and cleanup failures", failures)


def test_existing_core_close_revokes_and_joins_the_actual_pending_owner(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Two close callers join one real late opener; no owner lock crosses that wait."""
    settings, clock = settings_at(tmp_path), SystemClock()
    data = settings.bootstrap.data_path()
    monkeypatch.setattr(store_module, "SystemMounts", lambda: local_disk_mounts(data))
    _seed_core(settings, clock)
    runtime = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    joining, second_joining = Event(), Event()
    deadline = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
    with (
        _held_existing_core(monkeypatch, deadline) as probe,
        _native_callers(runtime, probe.release) as (pool, callers),
    ):
        opening = pool.submit(
            runtime.open_existing_core,
            core_database_settings(data),
            wait_for_dead_holder=True,
            check=lambda: None,
            deadline_ns=deadline,
        )
        callers.append(opening)
        assert probe.admitted.wait(_WAIT_SECONDS)
        # Observe the actual retained opening and its Event, never a fixture substitute.
        ticket = runtime._existing_core_opening
        assert ticket is not None
        assert ticket.owner is not None
        original_wait = ticket.done.wait

        def observed_wait(timeout: float | None = None) -> bool:
            joining.set()
            return original_wait(timeout)

        monkeypatch.setattr(ticket.done, "wait", observed_wait)
        first = pool.submit(runtime.close)
        callers.append(first)
        assert joining.wait(_WAIT_SECONDS)
        # Revocation must publish while the original native owner is blocked.
        with runtime._lifetime:
            assert runtime._closed
            closing = runtime._existing_core_close
        assert closing is not None
        original_result = closing.result

        def observed_result(timeout: float | None = None) -> None:
            second_joining.set()
            return original_result(timeout)

        monkeypatch.setattr(closing, "result", observed_result)
        second = pool.submit(runtime.close)
        callers.append(second)
        assert second_joining.wait(_WAIT_SECONDS)
        assert not first.done()
        assert not second.done()
        assert probe.retired == []
        probe.release.set()
        with pytest.raises(WriterClosedError, match="EXISTING_CORE_OPEN_REVOKED"):
            opening.result(timeout=_WAIT_SECONDS)
        first.result(timeout=_WAIT_SECONDS)
        second.result(timeout=_WAIT_SECONDS)
        assert ticket.done.is_set()
        assert ticket.owner.closed
        assert len(probe.retired) == 1
        assert probe.retired[0].closed
        assert ticket.retirement_failure is None
        runtime.close()
        assert len(probe.retired) == 1
    _assert_original_lock_available(core_database_settings(data), clock)


def _assert_original_lock_available(settings: DatabaseSettings, clock: SystemClock) -> None:
    # The original kernel lock is available only after native owner retirement.
    lock = WriterLock(settings.path, clock)
    try:
        lock.acquire(create_database=False)
        assert lock.verify_still_held()
    finally:
        lock.release()


class _StartupRevokedError(RuntimeError):
    pass


def test_existing_core_startup_revocation_before_commit_rolls_back_original_audit(
    tmp_path: Path,
) -> None:
    """The new startup context checks the original transaction immediately before COMMIT."""
    settings, clock = settings_at(tmp_path), SystemClock()
    data = settings.bootstrap.data_path()
    _seed_core(settings, clock)
    revoked = Event()
    deadline = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000

    def check() -> None:
        if revoked.is_set():
            raise _StartupRevokedError("original startup revoked before COMMIT")

    with Store(clock, mounts=local_disk_mounts(data)) as store:
        writer = store.open_existing_core(
            core_database_settings(data),
            wait_for_dead_holder=True,
            check=check,
            deadline_ns=deadline,
        )
        audit = AuditLog(writer, clock)
        before = audit.verify()

        def attempt_cancelled_commit() -> None:
            with writer.existing_core_startup(check, deadline_ns=deadline), writer.transaction():
                audit.append_pending(
                    "fn23.cancelled_startup",
                    {"purpose": "must roll back"},
                    AuditContext("SYSTEM", "test.fn23.fixture"),
                )
                revoked.set()

        with pytest.raises(_StartupRevokedError, match="original startup revoked before COMMIT"):
            attempt_cancelled_commit()
        assert audit.verify() == before
        assert audit.rows_with_prefix("fn23.cancelled_startup") == ()
        # Ordinary startup revocation is not a durability failure: the original next
        # transaction can still commit once its actual caller condition is clear.
        revoked.clear()
        with writer.existing_core_startup(check, deadline_ns=deadline):
            saved = audit.append(
                "fn23.completed_startup",
                {"purpose": "original positive control"},
                AuditContext("SYSTEM", "test.fn23.fixture"),
            )
        assert audit.verify() == saved


def test_existing_core_native_check_cannot_join_its_own_pending_opening(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The real native callback sees its retained owner before it can call close."""
    settings, clock = settings_at(tmp_path), SystemClock()
    data = settings.bootstrap.data_path()
    monkeypatch.setattr(store_module, "SystemMounts", lambda: local_disk_mounts(data))
    _seed_core(settings, clock)
    runtime = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    refusals: list[str] = []

    def check() -> None:
        ticket = runtime._existing_core_opening
        if ticket is not None and ticket.owner is not None and ticket.owner.owns_current_thread():
            with pytest.raises(WriterClosedError, match="CANNOT_JOIN_OWN_WRITER") as refused:
                runtime.close()
            refusals.append(str(refused.value))

    with closing(runtime):
        schema = runtime.open_existing_core(
            core_database_settings(data),
            wait_for_dead_holder=True,
            check=check,
            deadline_ns=clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000,
        )
        assert schema.database_name == "core.db"
        assert refusals
        assert not runtime.core_writer.closed
