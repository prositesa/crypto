"""UNRUN actual original Store/migration controls for bounded market staging."""

from __future__ import annotations

import subprocess
import sys
import threading
from contextlib import suppress
from typing import TYPE_CHECKING, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader.store import DatabaseSettings, StatementRefusedError, Store, SynchronousMode, WriterLock
from trader.store.database_file import resolve_database_file, sqlite_sidecar_paths
from trader.store.market_schema import (
    MarketSchemaError,
    MarketSchemaOwner,
    MarketStagingWorkRetainedError,
)
from trader.store.migrate import migrate, observe_schema
from trader.store.reader_thread import OwnerRetirementError
from trader.store.snapshots import (
    DurabilityFailure,
    SnapshotBudget,
    SnapshotCancelledError,
    SnapshotDeadlineError,
)
from trader_domain.clock import NS_PER_MS

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from concurrent.futures import Future
    from pathlib import Path

    from trader.store.connection import WriterConnection
    from trader.store.reader_thread import DurabilitySignal
    from trader_domain.clock import ManualClock

_WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


@pytest.fixture
def prepared_owner(
    market_settings: DatabaseSettings, clock: ManualClock
) -> Iterator[tuple[MarketSchemaOwner, SnapshotBudget, DurabilityFailure, WriterLock]]:
    owner = MarketSchemaOwner(market_settings, clock, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    budget, signal = original_budget(clock), DurabilityFailure()
    lock = WriterLock(market_settings.path, clock)
    try:
        owner.open(wait_for_dead_holder=True)
        owner.prepare_retirement(
            resolve_database_file(market_settings.path, create=False), budget, durability=signal
        )
        lock.acquire(create_database=False)
        owner.verify_retired(resolve_database_file(market_settings.path, create=False))
        yield owner, budget, signal, lock
    finally:
        lock.release()
        owner.close()


def staging_settings(source: DatabaseSettings) -> DatabaseSettings:
    target = source.path.parent / ".market-private-rebuild"
    target.mkdir(mode=0o700)
    return DatabaseSettings(
        path=target / "market.db",
        synchronous=source.synchronous,
        busy_timeout_ms=source.busy_timeout_ms,
        wal_autocheckpoint_pages=source.wal_autocheckpoint_pages,
    )


def original_budget(clock: ManualClock) -> SnapshotBudget:
    return SnapshotBudget(
        clock, clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS, threading.Event()
    )


def full_market(settings: DatabaseSettings) -> DatabaseSettings:
    return DatabaseSettings(
        path=settings.path,
        synchronous=SynchronousMode.FULL,
        busy_timeout_ms=settings.busy_timeout_ms,
        wal_autocheckpoint_pages=settings.wal_autocheckpoint_pages,
    )


def test_original_legacy_core_migrate_default_and_transaction_still_commit(
    core_settings: DatabaseSettings, clock: ManualClock
) -> None:
    with Store(clock) as store:
        writer = store.open_writer(core_settings)
        actual = migrate(writer, clock)
        assert actual.database_name == "core.db"
        assert actual.version == 5
        assert observe_schema(writer, clock) == actual
        assert migrate(writer, clock) == actual


@pytest.mark.parametrize("stop", ["cancel", "deadline"])
def test_actual_market_migration_cancellation_before_commit_rolls_back_original_schema(
    market_settings: DatabaseSettings, clock: ManualClock, stop: str
) -> None:
    budget, signal = original_budget(clock), DurabilityFailure()
    trace: list[str] = []

    def cancel_at_actual_ledger_write(sql: str) -> None:
        trace.append(sql)
        if sql.startswith("INSERT INTO schema_migrations"):
            if stop == "cancel":
                budget.cancellation.set()
            else:
                clock.advance_ns(budget.deadline_ns - clock.monotonic_ns())

    with Store(clock) as store:
        writer = store.open_writer(full_market(market_settings))
        native = writer._connection()
        native.set_trace_callback(cancel_at_actual_ledger_write)
        expected = SnapshotCancelledError if stop == "cancel" else SnapshotDeadlineError
        with (
            pytest.raises(expected),
            writer.market_migration(budget.check, durability=signal),
        ):
            migrate(writer, budget.clock, check=budget.check)
        native.set_trace_callback(None)
        assert not signal.failed
        assert not writer.transaction_active
        assert writer.query("SELECT name FROM sqlite_schema WHERE name NOT LIKE 'sqlite_%'") == []
        assert "BEGIN IMMEDIATE" in trace
        assert "COMMIT" not in trace


def test_bounded_market_context_preserves_original_writer_authorizer_and_full_pragmas(
    market_settings: DatabaseSettings, clock: ManualClock
) -> None:
    budget, signal = original_budget(clock), DurabilityFailure()
    other = market_settings.path.parent / "other.db"
    with Store(clock) as store:
        writer = store.open_writer(full_market(market_settings))
        with writer.market_migration(budget.check, durability=signal):
            with pytest.raises(StatementRefusedError):
                writer.execute("ATTACH DATABASE ? AS other", (str(other),))
            with pytest.raises(StatementRefusedError):
                writer.execute("PRAGMA synchronous=OFF")
            actual = migrate(writer, budget.clock, check=budget.check)
        assert actual.database_name == "market.db"
        assert writer.query("PRAGMA synchronous") == [(2,)]
        assert writer.pragma_problems() == []
        assert not other.exists()
        assert not signal.failed


def test_ordinary_cancel_keeps_application_rollback_with_the_expired_hook_retired(
    market_settings: DatabaseSettings, clock: ManualClock
) -> None:
    budget, signal = original_budget(clock), DurabilityFailure()
    trace: list[str] = []
    with Store(clock) as store:
        writer = store.open_writer(full_market(market_settings))
        writer._connection().set_trace_callback(trace.append)

        def canceled() -> None:
            with writer.market_migration(budget.check, durability=signal), writer.transaction():
                writer.execute("CREATE TABLE canceled_probe(n INTEGER) STRICT")
                # Outside SQLite, while the original transaction is active.
                budget.cancellation.set()

        with pytest.raises(SnapshotCancelledError):
            canceled()
        assert not signal.failed
        assert not writer.transaction_active
        assert "ROLLBACK" in trace
        assert "COMMIT" not in trace
        assert writer.query("SELECT name FROM sqlite_schema WHERE name='canceled_probe'") == []


def test_actual_same_owner_builds_registered_full_staging_and_closes_every_handle(
    prepared_owner: tuple[MarketSchemaOwner, SnapshotBudget, DurabilityFailure, WriterLock],
    market_settings: DatabaseSettings,
    clock: ManualClock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    owner, budget, signal, lock = prepared_owner
    target = staging_settings(market_settings)
    original_bytes = market_settings.path.read_bytes()
    original_deadline = budget.deadline_ns
    observed: list[tuple[WriterConnection, int]] = []
    original_open = Store.open_market_staging

    def opened(
        store: Store,
        settings: DatabaseSettings,
        check: Callable[[], None],
        *,
        durability: DurabilitySignal,
    ) -> WriterConnection:
        writer = original_open(store, settings, check, durability=durability)
        assert writer.query("PRAGMA synchronous") == [(2,)]
        observed.append((writer, threading.get_ident()))
        return writer

    monkeypatch.setattr(Store, "open_market_staging", opened)
    actual = owner.provision_staging(target, budget, durability=signal)
    assert actual.database_name == "market.db"
    assert actual.version == 5
    assert observed[0][1] == owner._owner
    assert observed[0][0].closed
    assert owner._staging_store is None
    assert owner._staging_writer is None
    assert not owner._borrowed_jobs
    assert budget.deadline_ns == original_deadline
    assert not signal.failed

    assert lock.verify_still_held()
    assert market_settings.path.read_bytes() == original_bytes
    assert not any(path.exists() for path in sqlite_sidecar_paths(target.path))
    owner.retire_staging()  # Actual completed observation, no fresh result or deadline.
    with Store(clock) as validation:
        reader = validation.open_reader(target)
        assert reader.query("PRAGMA quick_check") == [("ok",)]
        assert observe_schema(reader, clock) == actual


_FAILURE_CHILD = r"""
import errno
import os
from pathlib import Path
import sqlite3
import sys
import threading
import traceback
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader.store import Store, WriterLock
from trader.store.database_file import resolve_database_file
from trader.store.market_schema import MarketSchemaOwner, MarketStagingWorkRetainedError
from trader.store.settings import market_database_settings
from trader.store.snapshots import DurabilityFailure, SnapshotBudget, SnapshotCancelledError
from trader_domain.clock import ManualClock, NS_PER_MS

def leaves(error):
    if isinstance(error, BaseExceptionGroup):
        return [leaf for child in error.exceptions for leaf in leaves(child)]
    return [error] + ([] if error.__cause__ is None else leaves(error.__cause__))

def run():
    mode = sys.argv[1]
    root = Path(sys.argv[2])
    clock = ManualClock(1_000_000_000, 0)
    source = market_database_settings(root)
    owner = MarketSchemaOwner(source, clock, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    budget = SnapshotBudget(
        clock, clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS,
        threading.Event()
    )
    signal = DurabilityFailure()
    owner.open(wait_for_dead_holder=True)
    owner.prepare_retirement(
        resolve_database_file(source.path, create=False), budget, durability=signal
    )
    source_lock = WriterLock(source.path, clock)
    source_lock.acquire(create_database=False)
    original_source = source.path.read_bytes()
    directory = root / ".market-failing-staging"
    directory.mkdir(mode=0o700)
    target = market_database_settings(directory)
    storage = sqlite3.OperationalError("actual original staging SQL then reported storage failure")
    storage.sqlite_errorcode = (
        sqlite3.SQLITE_FULL if mode == "commit_full" else sqlite3.SQLITE_IOERR_FSYNC
    )
    cleanup = OSError(errno.EIO, "actual progress clear then reported EIO")
    original_connect = sqlite3.connect
    actual_connections, violations = [], []

    class FaultConnection(sqlite3.Connection):
        failed = False
        cleanup_reported = False

        def execute(self, sql, parameters=()):
            if self.failed or signal.failed:
                violations.append(sql)
                raise AssertionError("application SQL after actual storage failure")
            hit = (
                (mode == "open_ioerr" and sql.startswith("PRAGMA journal_mode="))
                or (mode == "ddl_ioerr" and "CREATE TABLE" in sql)
                or (mode == "commit_full" and sql == "COMMIT")
            )
            if mode == "callback_ioerr" and "CREATE TABLE" in sql:
                self.set_trace_callback(
                    lambda query: budget.cancellation.set()
                    if query.startswith("WITH RECURSIVE") else None
                )
                try:
                    super().execute(
                        "WITH RECURSIVE x(n) AS (VALUES(1) UNION ALL "
                        "SELECT n+1 FROM x WHERE n<100000) SELECT sum(n) FROM x"
                    ).fetchall()
                except sqlite3.Error as interrupted:
                    assert interrupted.sqlite_errorcode & 0xFF == sqlite3.SQLITE_INTERRUPT
                    self.failed = True
                    raise storage from interrupted
                raise AssertionError("real SQLite progress callback did not interrupt")
            cursor = super().execute(sql, parameters)
            if hit:
                cursor.close()
                self.failed = True
                raise storage
            return cursor

        def set_progress_handler(self, handler, count=0):
            super().set_progress_handler(handler, count)
            if handler is None and self.failed and mode == "callback_ioerr":
                if not self.cleanup_reported:
                    self.cleanup_reported = True
                    raise cleanup

        def close(self):
            if self.failed or signal.failed:
                violations.append("SQLite close/checkpoint")
                raise AssertionError("SQLite close/checkpoint after actual storage failure")
            super().close()

    def connect(*args, **kwargs):
        connection = original_connect(*args, **kwargs, factory=FaultConnection)
        actual_connections.append(connection)
        return connection

    sqlite3.connect = connect
    try:
        owner.provision_staging(target, budget, durability=signal)
    except MarketStagingWorkRetainedError as held:
        assert held.owner is owner and held.settings is target
        assert held.future is owner._staging_future and held.future.done()
        observed = leaves(held.original)
        assert storage in observed
        if mode == "callback_ioerr":
            assert cleanup in observed
            assert any(isinstance(error, SnapshotCancelledError) for error in observed)
    else:
        raise AssertionError("failed staging open/transaction did not retain actual custody")
    assert signal.failed and not violations
    assert source.path.read_bytes() == original_source
    assert source_lock.verify_still_held()
    assert target.path.exists()
    assert owner._staging_store is not None
    if mode == "open_ioerr":
        assert owner._staging_writer is None  # Failure really preceded wrapper construction.
        debt = owner._staging_store._market_open_debt[0]
        assert debt.connection is actual_connections[0] and debt.lock.held
        os.fstat(debt.lock._fd)
    else:
        assert owner._staging_writer._conn is actual_connections[0]
        assert owner._staging_writer._lock.held
        os.fstat(owner._staging_writer._lock._fd)
    try:
        owner.retire_staging()
    except MarketStagingWorkRetainedError as held:
        assert held.future.done()  # Done never substitutes for actual retired SQLite/kernel leases.
        assert storage in leaves(held.original)
    else:
        raise AssertionError("completed failed staging job falsely released custody")
    try:
        owner.close()
    except BaseException as error:
        assert storage in leaves(error)
    else:
        raise AssertionError("ordinary close hid actual staging debt")
    assert not violations
    print(mode, flush=True)

try:
    run()
except BaseException:
    traceback.print_exc()
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(1)
else:
    # Actual failed SQLite/kernel leases are HOLD debt; kernel exit retires
    # them without a later application ROLLBACK, checkpoint or record mutation.
    os._exit(0)
"""


@pytest.mark.parametrize("mode", ["open_ioerr", "ddl_ioerr", "commit_full", "callback_ioerr"])
def test_actual_staging_io_failure_precedes_every_later_application_mutation(
    data_dir: Path, mode: str
) -> None:
    compile(_FAILURE_CHILD, "market-staging-failure-child", "exec")
    result = subprocess.run(
        [sys.executable, "-c", _FAILURE_CHILD, mode, str(data_dir)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=_WAIT_S,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout.strip() == mode


def test_missing_actual_source_owner_refuses_before_any_staging_store(
    market_settings: DatabaseSettings, clock: ManualClock
) -> None:
    owner = MarketSchemaOwner(market_settings, clock, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    target = staging_settings(market_settings)
    try:
        with pytest.raises(OwnerRetirementError, match="OWNER_MISSING"):
            owner.provision_staging(target, original_budget(clock), durability=DurabilityFailure())
        assert not target.path.exists()
        assert not market_settings.path.exists()
    finally:
        owner.close()


def test_existing_foreign_staging_file_is_never_opened_or_changed(
    prepared_owner: tuple[MarketSchemaOwner, SnapshotBudget, DurabilityFailure, WriterLock],
    market_settings: DatabaseSettings,
) -> None:
    owner, budget, signal, _lock = prepared_owner
    target = staging_settings(market_settings)
    target.path.write_bytes(b"foreign temporary fixture")
    with pytest.raises(MarketSchemaError, match="PRIVATE_NEW"):
        owner.provision_staging(target, budget, durability=signal)
    assert target.path.read_bytes() == b"foreign temporary fixture"
    assert owner._staging_future is None
    assert not any(path.exists() for path in sqlite_sidecar_paths(target.path))


def bind_timed_staging_future(
    owner: MarketSchemaOwner,
    budget: SnapshotBudget,
    monkeypatch: pytest.MonkeyPatch,
    entered: threading.Event,
    release: threading.Event,
    finish_before_handler: bool,
) -> list[tuple[Future[object], Callable[..., object]]]:
    original_submit = owner._executor.submit
    actual_job: list[tuple[Future[object], Callable[..., object]]] = []

    def submit[T](operation: Callable[..., T], *args: object, **kwargs: object) -> Future[T]:
        future = original_submit(operation, *args, **kwargs)
        if not actual_job:
            assert entered.wait(_WAIT_S)
            actual = cast("Future[object]", future)
            original_result = actual.result
            actual_job.append((actual, original_result))
            first = True

            def result(timeout: float | None = None) -> object:
                nonlocal first
                if first:
                    first = False
                    try:
                        return original_result(timeout=0)
                    except TimeoutError:
                        if finish_before_handler:
                            budget.cancellation.set()
                            release.set()
                            with suppress(SnapshotCancelledError):
                                original_result(timeout=_WAIT_S)
                        raise
                return original_result(timeout=timeout)

            monkeypatch.setattr(actual, "result", result)
        return future

    monkeypatch.setattr(owner._executor, "submit", submit)
    return actual_job


@pytest.mark.parametrize("finish_before_handler", [False, True])
def test_actual_staging_wait_keeps_custody_through_timeout_and_completion_race(
    prepared_owner: tuple[MarketSchemaOwner, SnapshotBudget, DurabilityFailure, WriterLock],
    market_settings: DatabaseSettings,
    monkeypatch: pytest.MonkeyPatch,
    finish_before_handler: bool,
) -> None:
    owner, budget, signal, lock = prepared_owner
    target = staging_settings(market_settings)
    entered, release = threading.Event(), threading.Event()
    original_open = Store.open_market_staging
    native_writers: list[WriterConnection] = []

    def held(
        store: Store,
        settings: DatabaseSettings,
        check: Callable[[], None],
        *,
        durability: DurabilitySignal,
    ) -> WriterConnection:
        writer = original_open(store, settings, check, durability=durability)
        native_writers.append(writer)
        entered.set()
        assert release.wait(_WAIT_S)
        return writer

    monkeypatch.setattr(Store, "open_market_staging", held)
    actual_job = bind_timed_staging_future(
        owner, budget, monkeypatch, entered, release, finish_before_handler
    )
    try:
        with pytest.raises(MarketStagingWorkRetainedError) as caught:
            owner.provision_staging(target, budget, durability=signal)
        future, _original_result = actual_job[0]
        assert caught.value.owner is owner
        assert caught.value.future is future
        assert caught.value.settings is target
        assert future in owner._borrowed_jobs
        assert not signal.failed
        assert lock.verify_still_held()
        if not finish_before_handler:
            assert not future.done()
            assert bool(native_writers[0].closed) is False
            assert native_writers[0].lock_still_held()
            with pytest.raises(MarketStagingWorkRetainedError):
                owner.retire_staging()
    finally:
        budget.cancellation.set()
        release.set()
        if actual_job:
            with pytest.raises(SnapshotCancelledError):
                actual_job[0][1](timeout=_WAIT_S)
            with pytest.raises(SnapshotCancelledError):
                owner.retire_staging()
    assert not owner._borrowed_jobs
    assert owner._staging_store is None
    assert owner._staging_writer is None
    assert native_writers[0].closed
    assert not signal.failed
