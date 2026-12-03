"""E4 one single-worker executor owns Store and its original writer handle.

No SQLite connection is opened here: Store.open_writer owns the unchanged
volume, alias, lock and pragma checks. Repositories submit work to this one
thread; asyncio callers use run(), synchronous P4/Journal ports use call().
"""

from __future__ import annotations

import asyncio
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor
from typing import TYPE_CHECKING, Self

from trader.store import Store
from trader.store.audit_db import AuditIntegrityError, NativeAuditPrefix
from trader.store.database_file import resolve_database_file
from trader.store.errors import StoreError, StoreRefusal
from trader.store.migrate import (
    MigrationError,
    SchemaFact,
    SchemaKind,
    migrate,
    migrations,
    observe_schema,
    require_full,
)
from trader.store.reader_thread import ReaderThread
from trader.store.snapshot_cycle import SnapshotCycle
from trader.store.snapshot_owner import SQLiteSnapshotOwner
from trader.store.snapshots import MissingSnapshotHookError, SnapshotBudget
from trader_domain.backup_model import PreActivationReason, PreActivationRequest
from trader_domain.clock import NS_PER_MS, NS_PER_S

if TYPE_CHECKING:
    from collections.abc import Callable
    from concurrent.futures import Future
    from pathlib import Path

    from trader.store.connection import ReaderConnection, WriterConnection
    from trader.store.settings import DatabaseSettings
    from trader.store.snapshots import SnapshotResult
    from trader_domain.clock import Clock


class WriterClosedError(RuntimeError):
    """The owner is unavailable; no operation is reported committed."""


class WriterThread:
    _opening: Future[SchemaFact] | None

    def __init__(
        self,
        settings: DatabaseSettings,
        clock: Clock,
        *,
        store_factory: Callable[[], Store] | None = None,
    ) -> None:
        self._initialize(settings, clock, store_factory)
        try:
            self._opening = self._executor.submit(self._open)
            self._finish_opening()
        except BaseException:
            try:
                self._executor.submit(self._close).result()
            finally:
                self._executor.shutdown(wait=True, cancel_futures=True)
            raise

    def _initialize(
        self, settings: DatabaseSettings, clock: Clock, store_factory: Callable[[], Store] | None
    ) -> None:
        self.settings = settings
        self.clock = clock
        self._factory = store_factory
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="store-writer")
        self._store: Store | None = None
        self._writer: WriterConnection | None = None
        self._health_writer: WriterConnection | None = None
        self._owner: int | None = None
        self._owner_thread: threading.Thread | None = None
        self._closed = False
        self._reader: ReaderThread | None = None
        self._opening = None
        self._existing_core_deadline: int | None = None
        self._existing_core_cancellation = threading.Event()
        self._snapshot_directory: Path | None = None
        self._snapshot_owner_uid: int | None = None
        self._premigration_cycle: SnapshotCycle | None = None
        self._premigration_retirement_error: BaseException | None = None
        self._existing_close_failure: BaseException | None = None
        self._existing_core_joined = threading.Event()
        self._audit_metadata_lock = threading.Lock()
        self._audit_future: Future[object | None] | None = None
        self._audit_started: threading.Event | None = None
        self._config_future: Future[tuple[int, int, int, int] | None] | None = None
        self._config_started: threading.Event | None = None
        self._write_jobs = 0
        self._work_depth = 0
        self._audit_scheduling_unknown = False

    @classmethod
    def prepare_existing_core(
        cls,
        settings: DatabaseSettings,
        clock: Clock,
        *,
        store_factory: Callable[[], Store],
        deadline_ns: int,
        snapshot_directory: Path | None = None,
        snapshot_owner_uid: int | None = None,
        cancellation: threading.Event | None = None,
    ) -> Self:
        """Initialize the original owner without admitting native opening work."""
        if (snapshot_directory is None) != (snapshot_owner_uid is None):
            raise ValueError("snapshot directory and process UID are required together")
        self = cls.__new__(cls)
        self._initialize(settings, clock, store_factory)
        self._existing_core_deadline = deadline_ns
        self._snapshot_directory, self._snapshot_owner_uid = snapshot_directory, snapshot_owner_uid
        if cancellation is not None:
            self._existing_core_cancellation = cancellation
        return self

    def start_existing_core(self, *, check: Callable[[], None]) -> SchemaFact:
        """Admit only after Runtime retains this exact partial owner, then join its result."""
        deadline_ns = self._existing_core_deadline
        if self._closed or self._opening is not None or deadline_ns is None:
            raise WriterClosedError("EXISTING_CORE_OPENING_UNAVAILABLE")
        self._opening = self._executor.submit(self._open_existing_core, check, deadline_ns)
        return self._finish_opening()

    def _finish_opening(self) -> SchemaFact:
        if self._closed or self._opening is None:
            raise WriterClosedError("WRITER_OPENING_UNAVAILABLE")
        self.schema = self._opening.result()
        if self._reader is None:
            self._reader = self._make_reader()
        return self.schema

    def _make_reader(self) -> ReaderThread:
        settings, clock, schema = self.settings, self.clock, self.schema
        store, writer, database = self._store, self._writer, self._database

        def same_owner() -> bool:
            # Immutable settings/schema retain value semantics; native owners retain identity.
            return (
                not self._closed
                and self.clock is clock
                and type(self.settings) is type(settings)
                and self.settings == settings
                and type(self.schema) is type(schema)
                and self.schema == schema
                and self._database is database
                and self._store is store
                and store is not None
                and not store.closed
                and self._writer is writer
                and writer is not None
                and not writer.closed
            )

        return ReaderThread(
            settings,
            clock,
            schema,
            database,
            same_owner,
            audit_prefix=self._audit_prefix,
            existing_core_writer=writer if self._existing_core_deadline is not None else None,
        )

    def _open(self) -> SchemaFact:
        self._owner = threading.get_ident()
        self._owner_thread = threading.current_thread()
        store = Store(self.clock) if self._factory is None else self._factory()
        try:
            writer = store.open_writer(self.settings, wait_for_dead_holder=True)
            writer._quick_check()  # noqa: SLF001 -- S1 of the Store's own handle, before migrate.
            observed = migrate(writer, self.clock)
            self._database = resolve_database_file(self.settings.path, create=False)
            self._store, self._writer = store, writer
            self._audit_prefix = NativeAuditPrefix(writer, self)
            self._health_writer = writer
        except BaseException:
            store.close()
            raise
        self._store, self._writer = store, writer
        return observed

    def _open_existing_core(self, check: Callable[[], None], deadline_ns: int) -> SchemaFact:
        self._owner = threading.get_ident()
        self._owner_thread = threading.current_thread()
        check()
        store = Store(self.clock) if self._factory is None else self._factory()
        # Keep the real partial owner reachable even if native open/startup fails.
        self._store = store
        writer = store.open_existing_core(
            self.settings, wait_for_dead_holder=True, check=check, deadline_ns=deadline_ns
        )
        self._writer = writer
        with writer.existing_core_startup(check, deadline_ns=deadline_ns):
            writer._quick_check()  # noqa: SLF001 -- Original S1, on its own native thread.
            present = observe_schema(writer, self.clock)
            if present is None:
                raise StoreError(StoreRefusal.DATABASE_MISSING, "registered existing Core required")
            self._snapshot_before_migration(store, writer, present, check, deadline_ns)
            check()
            # Older registered schemas still use the original FULL migration transaction.
            observed = migrate(writer, self.clock)
            self._database = resolve_database_file(self.settings.path, create=False)
            self._audit_prefix = NativeAuditPrefix(writer, self)
            self._health_writer = writer
            check()
        return observed

    def _snapshot_before_migration(
        self,
        store: Store,
        writer: WriterConnection,
        present: SchemaFact,
        check: Callable[[], None],
        deadline_ns: int,
    ) -> None:
        if not any(item.version > present.version for item in migrations(SchemaKind.CORE)):
            return
        directory, owner_uid = self._snapshot_directory, self._snapshot_owner_uid
        if directory is None or owner_uid is None:
            raise MissingSnapshotHookError("pending Core migration requires its snapshot root")
        check()
        observed_utc_ns = self.clock.now_utc_ns()
        if type(observed_utc_ns) is not int or observed_utc_ns < 0:
            raise ValueError("snapshot UTC clock refused")
        created_utc_ms = observed_utc_ns // NS_PER_MS
        source = resolve_database_file(self.settings.path, create=False)
        sqlite_owner = SQLiteSnapshotOwner(store, self.settings, failure_owner=writer)
        cycle = self._premigration_cycle = SnapshotCycle(
            source=source,
            settings=self.settings,
            expected_schema=present,
            directory=directory,
            owner_uid=owner_uid,
            sqlite_owner=sqlite_owner,
            failure_owner=writer,
        )
        budget = SnapshotBudget(self.clock, deadline_ns, self._existing_core_cancellation)
        primary: BaseException | None = None
        try:
            cycle.before_change(
                request=PreActivationRequest(PreActivationReason.MIGRATION, created_utc_ms),
                created_utc_ms=created_utc_ms,
                budget=budget,
            )
        except BaseException as error:
            primary = error
            raise
        finally:
            # Retire this startup-only producer on the SAME original Writer executor.
            # Preserve its old-schema observations; this grants no Daily/Audit credit.
            try:
                cycle.close()
            except BaseException as cleanup:
                self._premigration_retirement_error = cleanup
                writer.record_existing_core_failure(cleanup)
                if primary is not None and cleanup is not primary:
                    raise BaseExceptionGroup(
                        "pre-migration snapshot and retirement failed", [primary, cleanup]
                    ) from None
                raise
        budget.check()
        check()

    def _work[T](self, operation: Callable[[WriterConnection], T]) -> T:
        if self._writer is None or threading.get_ident() != self._owner:
            raise WriterClosedError("WRITER_NOT_OWNED")
        if self._writer.closed:
            raise StoreError(StoreRefusal.HANDLE_CLOSED, "native health connection required")
        try:
            require_full(self._writer)
        except sqlite3.Error as error:
            self._writer._health_error(error)  # noqa: SLF001 -- The Store's own health latch.
            raise
        self._work_depth += 1
        try:
            return operation(self._writer)
        except sqlite3.Error as error:
            self._writer._health_error(error)  # noqa: SLF001 -- The Store's own health latch.
            raise
        finally:
            self._work_depth -= 1
            if self._work_depth == 0:
                self._audit_prefix.publish()

    def _retire_writer_job(self, retired: threading.Event) -> None:
        with self._audit_metadata_lock:
            if not retired.is_set():
                retired.set()
                self._write_jobs -= 1

    def _admitted_work[T](
        self, operation: Callable[[WriterConnection], T], retired: threading.Event
    ) -> T:
        try:
            return self._work(operation)
        finally:
            # Retire before Future.set_result can wake the caller. Otherwise an
            # already-finished job could falsely make the next long read busy.
            self._retire_writer_job(retired)

    def _canceled_writer_job[T](self, future: Future[T], retired: threading.Event) -> None:
        if future.cancelled():
            self._retire_writer_job(retired)

    def _submit_work[T](self, operation: Callable[[WriterConnection], T]) -> Future[T]:
        # This lock orders both actual queue admissions, not an idle hint. A
        # financial job admitted first makes metadata fall back immediately.
        retired = threading.Event()
        with self._audit_metadata_lock:
            if self._closed:
                raise WriterClosedError("WRITER_CLOSED")
            self._write_jobs += 1
            try:
                future = self._executor.submit(self._admitted_work, operation, retired)
            except BaseException:
                retired.set()
                self._write_jobs -= 1
                self._audit_scheduling_unknown = True
                raise
        future.add_done_callback(lambda done: self._canceled_writer_job(done, retired))
        return future

    @property
    def closed(self) -> bool:
        return self._closed

    def health_snapshot(self) -> tuple[bool | None, bool | None]:
        """Metadata only; never joins the Writer queue or refreshes an outcome."""
        writer = self._writer
        if self._closed or writer is None or writer is not self._health_writer:
            return None, None
        return writer._health_snapshot()  # noqa: SLF001 -- The Store's own health observation.

    def audit_connection_is_owned(self, writer: WriterConnection) -> bool:
        return not self._closed and self._writer is writer and threading.get_ident() == self._owner

    def _observe_audit_prefix(self, started: threading.Event) -> object | None:
        with self._audit_metadata_lock:
            started.set()
        writer = self._writer
        if writer is None or not self.audit_connection_is_owned(writer):
            return None
        try:
            require_full(writer)
            return self._audit_prefix.observe()
        except (AuditIntegrityError, MigrationError, StoreError, sqlite3.Error) as error:
            if isinstance(error, sqlite3.Error):
                writer._health_error(error)  # noqa: SLF001 -- The Store's own health latch.
            self._audit_prefix.invalidate()
            return None  # No proof; the original reader verifier/checks still decide.

    def observe_audit_prefix(self, deadline_ns: int, *, not_before_ns: int) -> object | None:
        """One fixed coalesced metadata job, requested AFTER the reader's snapshot read.

        A queued job starts after all snapshots that coalesced onto it. A job
        already running cannot attest freshness for a newer caller. No history
        scan, admin operation or unbounded callback queue reaches this executor.
        """
        with self._audit_metadata_lock:
            if self._closed or self._write_jobs or self._audit_scheduling_unknown:
                return None
            now = self.clock.monotonic_ns()
            if (
                type(now) is not int
                or type(deadline_ns) is not int
                or type(not_before_ns) is not int
                or not_before_ns < 0
                or now < not_before_ns
                or now < 0
                or now >= deadline_ns
            ):
                return None
            if self._audit_future is None or self._audit_future.done():
                started = threading.Event()
                try:
                    self._audit_future = self._executor.submit(self._observe_audit_prefix, started)
                except BaseException:
                    self._audit_scheduling_unknown = True
                    raise
                self._audit_started = started
            elif self._audit_started is None or self._audit_started.is_set():
                return None
            future = self._audit_future
        current = self.clock.monotonic_ns()
        if type(current) is not int or current < now or current >= deadline_ns:
            return None
        try:
            return future.result(timeout=(deadline_ns - current) / NS_PER_S)
        except TimeoutError:
            return None  # The one owned metadata job is retained, never canceled.

    def _observe_configuration(self, started: threading.Event) -> tuple[int, int, int, int] | None:
        with self._audit_metadata_lock:
            started.set()
        writer = self._writer
        if writer is None or not self.audit_connection_is_owned(writer):
            return None
        try:
            require_full(writer)
            if writer.transaction_active:
                return None  # An open transaction cannot attest a committed generation.
            return writer.configuration_mark()
        except (MigrationError, StoreError, sqlite3.Error) as error:
            if isinstance(error, sqlite3.Error):
                writer._health_error(error)  # noqa: SLF001 -- The Store's own health latch.
            return None  # No proof; the consumer keeps its configuration unavailable.

    def observe_configuration(self, deadline_ns: int) -> tuple[int, int, int, int] | None:
        """One fixed coalesced metadata job: the Writer connection's configuration_mark, or None.

        None at once when: called on the Writer thread; closed; any write job queued or
        running; scheduling unknown; the deadline is not a native int or already passed; or
        the coalesced job already STARTED (it cannot attest freshness for a newer caller).
        None from the job when it found no owned connection, an open transaction, or a
        require_full/StoreError/sqlite3 failure; None when the deadline expires (the job is
        retained, never canceled). At most one configuration job is queued or running; it is
        never a write job, so it neither waits behind finance nor delays audit metadata.
        """
        with self._audit_metadata_lock:
            if (
                threading.get_ident() == self._owner
                or self._closed
                or self._write_jobs
                or self._audit_scheduling_unknown
            ):
                return None
            now = self.clock.monotonic_ns()
            if (
                type(now) is not int
                or type(deadline_ns) is not int
                or now < 0
                or now >= deadline_ns
            ):
                return None
            if self._config_future is None or self._config_future.done():
                started = threading.Event()
                try:
                    self._config_future = self._executor.submit(
                        self._observe_configuration, started
                    )
                except BaseException:
                    self._audit_scheduling_unknown = True
                    raise
                self._config_started = started
            elif self._config_started is None or self._config_started.is_set():
                return None
            future = self._config_future
        current = self.clock.monotonic_ns()
        if type(current) is not int or current < now or current >= deadline_ns:
            return None
        try:
            return future.result(timeout=(deadline_ns - current) / NS_PER_S)
        except TimeoutError:
            return None  # The one owned metadata job is retained, never canceled.

    def call[T](
        self, operation: Callable[[WriterConnection], T], *, wait_timeout_ms: int | None = None
    ) -> T:
        if self._closed:
            raise WriterClosedError("WRITER_CLOSED")
        if wait_timeout_ms is not None and (
            type(wait_timeout_ms) is not int or wait_timeout_ms <= 0
        ):
            raise ValueError("native positive writer wait bound required")
        if threading.get_ident() == self._owner:
            if wait_timeout_ms is not None:
                raise WriterClosedError("BOUNDED_WRITER_CANNOT_WAIT_ON_ITSELF")
            return self._work(operation)
        # Timeout bounds this caller only. Do not cancel: EX-16/CP-J1 allow a late
        # atomic commit which recovery must merge with the emergency key.
        future = self._submit_work(operation)
        return future.result(timeout=None if wait_timeout_ms is None else wait_timeout_ms / 1000)

    async def run[T](self, operation: Callable[[WriterConnection], T]) -> T:
        if self._closed:
            raise WriterClosedError("WRITER_CLOSED")
        return await asyncio.wrap_future(self._submit_work(operation))

    def bind_snapshots(self, directory: Path, *, owner_uid: int) -> None:
        """Capture this original Store's one producer before its reader worker performs I/O."""
        reader, store, writer = self._reader, self._store, self._writer
        if self._closed or reader is None or store is None or writer is None:
            raise MissingSnapshotHookError("original snapshot Store owner is unavailable")
        if self._existing_core_deadline is None:
            raise MissingSnapshotHookError("original existing Core failure owner is required")
        sqlite_owner = SQLiteSnapshotOwner(store, self.settings, failure_owner=writer)
        cycle = SnapshotCycle(
            source=self._database,
            settings=self.settings,
            expected_schema=self.schema,
            directory=directory,
            owner_uid=owner_uid,
            sqlite_owner=sqlite_owner,
            failure_owner=writer,
        )
        reader._bind_snapshot_cycle(cycle)  # noqa: SLF001 -- Closed composition by the original captured Writer owner.

    async def run_snapshot_due(
        self, *, now_utc_ms: int, interval_h: int, budget: SnapshotBudget
    ) -> tuple[SnapshotResult, ...]:
        reader = self._reader
        if self._closed or reader is None:
            raise WriterClosedError("WRITER_CLOSED")
        return await reader.run_snapshot_due(
            now_utc_ms=now_utc_ms, interval_h=interval_h, budget=budget
        )

    async def snapshot_before_change(
        self, *, request: PreActivationRequest, created_utc_ms: int, budget: SnapshotBudget
    ) -> SnapshotResult:
        reader = self._reader
        if self._closed or reader is None:
            raise WriterClosedError("WRITER_CLOSED")
        return await reader.snapshot_before_change(
            request=request, created_utc_ms=created_utc_ms, budget=budget
        )

    async def read_snapshot[T](
        self,
        operation: Callable[[ReaderConnection, Callable[[], None]], T],
        *,
        timeout_ms: int,
        not_after_ns: int | None = None,
    ) -> T:
        if self._closed or self._reader is None:
            raise WriterClosedError("WRITER_CLOSED")
        if not_after_ns is None:
            return await self._reader.run(operation, timeout_ms=timeout_ms)
        return await self._reader.run(operation, timeout_ms=timeout_ms, not_after_ns=not_after_ns)

    def schema_fact(self) -> SchemaFact:
        result = self.call(lambda writer: observe_schema(writer, self.clock))
        if result is None:
            raise WriterClosedError("SCHEMA_FACT_UNAVAILABLE")
        return result

    def _close(self) -> None:
        if self._premigration_retirement_error is not None:
            raise self._premigration_retirement_error
        if self._store is not None:
            self._store.close()
        self._store = None
        self._writer = None

    def owns_current_thread(self) -> bool:
        """Actual native worker identity, including a worker currently being joined."""
        reader = self._reader
        return self._owner_thread is threading.current_thread() or (
            reader is not None and reader.owns_current_thread()
        )

    @property
    def existing_core_debt(self) -> bool:
        """Actual raw/FD/borrower custody or a native pool whose join is unconfirmed."""
        if self._existing_core_deadline is None:
            return False
        store = self._store
        reader = self._reader
        return (
            not self._existing_core_joined.is_set()
            or (reader is not None and reader.existing_core_debt)
            or (store is not None and store.existing_core_debt)
        )

    def close(self) -> None:
        if self._existing_core_deadline is not None:
            self._close_existing_core()
            return
        if self._closed:
            return
        reader = self._reader
        if self.owns_current_thread():
            raise WriterClosedError("CANNOT_JOIN_OWN_WRITER")
        self._closed = True
        try:
            try:
                if reader is not None:
                    reader.close()
            finally:
                self._executor.submit(self._close).result()
        finally:
            self._executor.shutdown(wait=True, cancel_futures=False)

    def _close_existing_core(self) -> None:
        if self._closed:
            if self._existing_close_failure is not None:
                raise self._existing_close_failure
            return
        if self.owns_current_thread():
            raise WriterClosedError("CANNOT_JOIN_OWN_WRITER")
        self._closed = True
        self._existing_core_cancellation.set()
        failures: list[BaseException] = []
        reader_joined = self._retire_existing_reader(failures)
        # An unjoined/uncertain read borrower keeps the mutable Store/raw/pin/lock untouched.
        if reader_joined:
            try:
                self._executor.submit(self._close).result()
            except BaseException as error:  # noqa: BLE001 -- Failed Store ownership stays on this object.
                failures.append(error)
        elif not failures:
            failures.append(WriterClosedError("ORIGINAL_READER_RETAINS_PHYSICAL_DEBT"))
        try:
            self._executor.shutdown(wait=True, cancel_futures=False)
        except BaseException as error:  # noqa: BLE001 -- Pool exit is part of physical retirement.
            failures.append(error)
        else:
            store = self._store
            if reader_joined and (store is None or not store.existing_core_debt):
                self._existing_core_joined.set()
        self._remember_existing_close_failures(failures)

    def _retire_existing_reader(self, failures: list[BaseException]) -> bool:
        reader = self._reader
        if reader is None:
            return True
        try:
            reader.close()
        except BaseException as error:  # noqa: BLE001 -- Preserve actual reader outcome before dependent mutable close.
            failures.append(error)
            writer = self._writer
            if writer is not None:
                writer.record_existing_core_failure(error)
        return not reader.existing_core_debt

    def _remember_existing_close_failures(self, failures: list[BaseException]) -> None:
        if not failures:
            return
        primary = self._existing_close_failure = failures[0]
        for secondary in failures[1:]:
            primary.add_note("independent native writer retirement failure: " + repr(secondary))
        self._existing_close_errors = tuple(failures)
        raise primary
