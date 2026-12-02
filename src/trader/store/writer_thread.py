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
from typing import TYPE_CHECKING, cast

from trader.store import Store
from trader.store.audit_db import AuditIntegrityError, NativeAuditPrefix
from trader.store.database_file import resolve_database_file
from trader.store.errors import StoreError, StoreRefusal
from trader.store.migrate import MigrationError, SchemaFact, migrate, observe_schema, require_full
from trader.store.reader_thread import (
    DurabilitySignal,
    OriginalOwnerBudget,
    OwnerRetirementError,
    ReaderThread,
    owner_job_error_observed,
    poison_storage_failure,
    raise_owner_errors,
    storage_failure,
    wait_owner_job,
)
from trader_domain.clock import NS_PER_S

if TYPE_CHECKING:
    from collections.abc import Callable
    from concurrent.futures import Future

    from trader.store.connection import ReaderConnection, WriterConnection
    from trader.store.database_file import DatabaseFile
    from trader.store.settings import DatabaseSettings
    from trader_domain.clock import Clock


class WriterClosedError(RuntimeError):
    """The owner is unavailable; no operation is reported committed."""


class WriterThread:
    def __init__(
        self,
        settings: DatabaseSettings,
        clock: Clock,
        *,
        store_factory: Callable[[], Store] | None = None,
    ) -> None:
        self.settings = settings
        self.clock = clock
        self._factory = store_factory
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="store-writer")
        self._store: Store | None = None
        self._writer: WriterConnection | None = None
        self._health_writer: WriterConnection | None = None
        self._owner: int | None = None
        self._closed = False
        self._retiring = False
        self._jobs: set[Future[object]] = set()
        self._retirement_future: Future[None] | None = None
        self._retirement_durability: DurabilitySignal | None = None
        self._retirement_errors: list[BaseException] = []
        self._close_errors: list[BaseException] = []
        self._audit_metadata_lock = threading.Lock()
        self._audit_future: Future[object | None] | None = None
        self._audit_started: threading.Event | None = None
        self._config_future: Future[tuple[int, int, int, int] | None] | None = None
        self._config_started: threading.Event | None = None
        self._write_jobs = 0
        self._work_depth = 0
        self._audit_scheduling_unknown = False
        try:
            self.schema = self._executor.submit(self._open).result()
            self._reader = self._make_reader()
        except BaseException:
            try:
                self._executor.submit(self._close).result()
            finally:
                self._executor.shutdown(wait=True, cancel_futures=True)
            raise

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
            settings, clock, schema, database, same_owner, audit_prefix=self._audit_prefix
        )

    def _open(self) -> SchemaFact:
        self._owner = threading.get_ident()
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
            if self._closed or self._retiring:
                raise WriterClosedError("WRITER_CLOSED")
            self._write_jobs += 1
            try:
                future = self._executor.submit(self._admitted_work, operation, retired)
                self._jobs.add(cast("Future[object]", future))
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
            if self._closed or self._retiring or self._write_jobs or self._audit_scheduling_unknown:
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
                or self._retiring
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
        try:
            result = future.result(
                timeout=None if wait_timeout_ms is None else wait_timeout_ms / 1000
            )
        except BaseException as error:
            # A caller TimeoutError racing actual completion has not consumed
            # the job's later error. Keep that exact Future until a real join.
            if owner_job_error_observed(cast("Future[object]", future), error):
                self._forget_job(future)
            raise
        else:
            self._forget_job(future)
            return result

    def _forget_job[T](self, future: Future[T]) -> None:
        with self._audit_metadata_lock:
            self._jobs.discard(cast("Future[object]", future))

    async def run[T](self, operation: Callable[[WriterConnection], T]) -> T:
        if self._closed:
            raise WriterClosedError("WRITER_CLOSED")
        future = self._submit_work(operation)
        wrapped = asyncio.wrap_future(future)
        wrapped.add_done_callback(lambda done: None if done.cancelled() else done.exception())
        try:
            result = await asyncio.shield(wrapped)
        except asyncio.CancelledError:
            # The atomic financial job is still owned here until its real join.
            raise
        except BaseException:
            self._forget_job(future)
            raise
        else:
            self._forget_job(future)
            return result

    async def read_snapshot[T](
        self, operation: Callable[[ReaderConnection, Callable[[], None]], T], *, timeout_ms: int
    ) -> T:
        if self._closed or self._retiring:
            raise WriterClosedError("WRITER_CLOSED")
        return await self._reader.run(operation, timeout_ms=timeout_ms)

    def schema_fact(self) -> SchemaFact:
        result = self.call(lambda writer: observe_schema(writer, self.clock))
        if result is None:
            raise WriterClosedError("SCHEMA_FACT_UNAVAILABLE")
        return result

    def _close(self) -> None:
        errors = self._observe_closed_jobs()
        with self._audit_metadata_lock:
            pending = bool(self._jobs)
        if pending:
            raise_owner_errors(errors)
            raise OwnerRetirementError("ORIGINAL_WRITER_JOB_RETAINED")
        if not any(storage_failure(error) for error in errors):
            try:
                if self._store is not None:
                    self._store.close()
            except BaseException as error:  # noqa: BLE001 -- Preserve actual borrowed and close errors.
                errors.append(error)
            else:
                self._store = None
                self._writer = None
        raise_owner_errors(errors)

    def _retire_store(self, durability: DurabilitySignal) -> None:
        if threading.get_ident() != self._owner:
            raise OwnerRetirementError("ORIGINAL_WRITER_THREAD_REQUIRED")
        store, writer = self._store, self._writer
        if store is None or writer is None:
            raise OwnerRetirementError("ORIGINAL_WRITER_OWNER_MISSING")
        errors = self._observe_closed_jobs()
        for error in errors:
            poison_storage_failure(error, durability)
        with self._audit_metadata_lock:
            pending = bool(self._jobs)
        if pending:
            raise_owner_errors(errors)
            raise OwnerRetirementError("ORIGINAL_WRITER_JOB_RETAINED")
        try:
            store.close_for_retirement(durability=durability)
        except BaseException as error:  # noqa: BLE001 -- Preserve actual job and independent close failures.
            poison_storage_failure(error, durability)
            errors.append(error)
        else:
            self._store = None
            self._writer = self._health_writer = None
        self._retirement_errors.extend(errors)
        raise_owner_errors(errors)

    def prepare_retirement(
        self,
        database: DatabaseFile,
        budget: OriginalOwnerBudget,
        *,
        durability: DurabilitySignal,
    ) -> DatabaseFile:
        """Join the actual original owner BEFORE a replacement takes WriterLock.

        Expiry/cancellation retains the exact admitted jobs and handles. It
        never authorizes a foreign close, a second writer, a renewed wait, or
        a successful stopped-owner association from a boolean.
        """
        budget.check()
        if threading.get_ident() == self._owner or self._reader.owns_current_thread():
            raise OwnerRetirementError("CANNOT_JOIN_OWN_WRITER")
        if database.path != self._database.path or database.key != self._database.key:
            raise OwnerRetirementError("ORIGINAL_WRITER_DATABASE_CHANGED")
        if database.problems():
            raise OwnerRetirementError("ORIGINAL_WRITER_DATABASE_CHANGED")
        with self._audit_metadata_lock:
            self._retiring = True
            previous = self._retirement_durability
            self._retirement_durability = durability
            jobs = tuple(self._jobs)
            metadata = (self._audit_future, self._config_future)
        if previous is not None and previous.failed:
            durability.poison()
        for error in self._retirement_errors:
            poison_storage_failure(error, durability)
        self._reader.retire_before(budget, durability=durability)
        errors: list[BaseException] = []
        for future in (*jobs, *(job for job in metadata if job is not None)):
            observed = False
            try:
                wait_owner_job(cast("Future[object]", future), budget)
            except BaseException as error:  # noqa: BLE001 -- Borrowed jobs retain actual failures.
                poison_storage_failure(error, durability)
                errors.append(error)
                observed = owner_job_error_observed(cast("Future[object]", future), error)
            else:
                observed = True
            finally:
                if observed:
                    with self._audit_metadata_lock:
                        self._jobs.discard(cast("Future[object]", future))
        self._retirement_errors.extend(errors)
        raise_owner_errors(errors)
        budget.check()
        with self._audit_metadata_lock:
            if self._jobs or self._write_jobs:
                raise OwnerRetirementError("ORIGINAL_WRITER_JOB_RETAINED")
            if self._retirement_future is None:
                self._retirement_future = self._executor.submit(self._retire_store, durability)
            retirement = self._retirement_future
        wait_owner_job(retirement, budget)
        budget.check()
        self.verify_retired(database)
        return self._database

    def verify_retired(self, database: DatabaseFile) -> None:
        """Post-lock verification only; this never closes an owner behind that lock."""
        retirement = self._retirement_future
        if (
            database.path != self._database.path
            or database.key != self._database.key
            or database.problems()
            or retirement is None
            or not retirement.done()
        ):
            raise OwnerRetirementError("ORIGINAL_WRITER_NOT_RETIRED")
        retirement.result()
        self._reader.verify_retired()
        with self._audit_metadata_lock:
            if (
                self._jobs
                or self._write_jobs
                or self._store is not None
                or self._writer is not None
            ):
                raise OwnerRetirementError("ORIGINAL_WRITER_NOT_RETIRED")
        raise_owner_errors(list(self._retirement_errors))

    def close(self) -> None:
        if self._closed:
            raise_owner_errors(list(self._close_errors))
            return
        if threading.get_ident() == self._owner or self._reader.owns_current_thread():
            raise WriterClosedError("CANNOT_JOIN_OWN_WRITER")
        self._closed = True
        self._retiring = True
        errors: list[BaseException] = []
        try:
            try:
                self._reader.close()
            except BaseException as error:  # noqa: BLE001 -- Preserve reader and writer cleanup failures.
                errors.append(error)
            try:
                self._close_after_reader(errors)
            except BaseException as error:  # noqa: BLE001 -- The original writer close must remain visible.
                errors.append(error)
        finally:
            try:
                self._executor.shutdown(wait=True, cancel_futures=False)
            except BaseException as error:  # noqa: BLE001 -- Retain actual executor join debt.
                errors.append(error)
        errors.extend(self._observe_closed_jobs())
        self._close_errors.extend(errors)
        raise_owner_errors(errors)

    def _close_after_reader(self, errors: list[BaseException]) -> None:
        worker = self._reader._owned_worker  # noqa: SLF001 -- Original parent joins its actual reader.
        if worker is not None and worker.is_alive():
            raise OwnerRetirementError("ORIGINAL_READER_JOB_RETAINED")
        if self._retirement_durability is None:
            if any(storage_failure(error) for error in errors):
                raise OwnerRetirementError("ORIGINAL_READER_STORAGE_FAILURE_RETAINS_WRITER")
            self._executor.submit(self._close).result()
        elif self._retirement_future is not None:
            self._retirement_future.result()
        else:
            self._executor.submit(self._retire_store, self._retirement_durability).result()

    def _observe_closed_jobs(self) -> list[BaseException]:
        with self._audit_metadata_lock:
            jobs = tuple(self._jobs)
        errors: list[BaseException] = []
        for future in jobs:
            if not future.done():
                errors.append(OwnerRetirementError("ORIGINAL_WRITER_JOB_RETAINED"))
                continue
            try:
                future.result()
            except BaseException as error:  # noqa: BLE001 -- A canceled caller never consumed this result.
                errors.append(error)
            finally:
                self._forget_job(future)
        return errors
