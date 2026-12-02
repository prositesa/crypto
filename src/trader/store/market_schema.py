"""Finite nonfinancial S1 owner of actual market schema metadata.

Only explicit startup provisions through the original FULL Store. Its complete
provisioning Store retires before a new NORMAL writer lifetime begins. Reads use
fresh original read-only Store snapshots, never a cached fact or migration side
effect. A cancellation/failure poisons this owner; physical retirement is joined
before close succeeds. This module supplies no Root, financial or LIVE authority.
"""

from __future__ import annotations

import os
from concurrent.futures import Future, ThreadPoolExecutor
from threading import Event, Lock, RLock, get_ident
from typing import TYPE_CHECKING, Self, cast

from trader.store import Store
from trader.store.connection import _OwnedDurability
from trader.store.database_file import DatabaseFile, resolve_database_file
from trader.store.grade import SqliteGrade
from trader.store.migrate import (
    SchemaFact,
    SchemaKind,
    migrate,
    migration,
    observe_schema,
    statements,
)
from trader.store.reader_thread import (
    DurabilitySignal,
    OriginalOwnerBudget,
    OwnerRetirementError,
    owner_job_error_observed,
    poison_storage_failure,
    raise_owner_errors,
    wait_owner_job,
)
from trader.store.settings import DatabaseSettings, SynchronousMode
from trader_domain.clock import NS_PER_MS

if TYPE_CHECKING:
    from collections.abc import Callable
    from types import TracebackType

    from trader.store.connection import ReaderConnection, WriterConnection
    from trader_domain.clock import Clock


class MarketSchemaError(ValueError):
    """Closed metadata/lifetime refusals; never financial admission."""


class MarketStagingWorkRetainedError(OwnerRetirementError):
    """The leaf must HOLD staging files while this actual original job is retained."""

    def __init__(
        self,
        owner: MarketSchemaOwner,
        future: Future[SchemaFact],
        settings: DatabaseSettings,
        original: BaseException,
    ) -> None:
        super().__init__("original market staging work retains filesystem custody")
        self.owner, self.future, self.settings, self.original = owner, future, settings, original


class _Failures:
    """Keep the actual first cause through finite independent owned cleanup."""

    def __init__(self) -> None:
        self.primary: BaseException | None = None

    def record(self, phase: str, error: BaseException) -> None:
        if self.primary is None:
            self.primary = error
        diagnostics = vars(self.primary)  # fence-guard: REAL primary/secondary error metadata
        diagnostics.setdefault("market_primary_phase", phase)
        if error is not self.primary:
            self.primary.add_note("market secondary cleanup failure: " + phase)
            previous = diagnostics.get("market_secondary_errors", ())
            if type(previous) is not tuple:
                previous = ()
            diagnostics["market_secondary_errors"] = (*previous, (phase, error))

    def capture(self, phase: str) -> _Capture:
        return _Capture(self, phase)

    def finish(self) -> None:
        if self.primary is not None:
            raise self.primary


class _Capture:
    """A private exception scope, not an operation callback or admission port."""

    def __init__(self, failures: _Failures, phase: str) -> None:
        self.failures, self.phase = failures, phase
        self.error: BaseException | None = None

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        traceback: TracebackType | None,
    ) -> bool:
        del kind, traceback
        if error is not None:
            self.error = error
            self.failures.record(self.phase, error)
        return error is not None


def validate_market_settings(value: DatabaseSettings) -> DatabaseSettings:
    if type(value) is not DatabaseSettings:
        raise MarketSchemaError("MARKET_DATABASE_SETTINGS_REQUIRED")
    if value.path.name != "market.db" or value.synchronous is not SynchronousMode.NORMAL:
        raise MarketSchemaError("MARKET_NORMAL_DATABASE_REQUIRED")
    return value


def _schema_key(fact: SchemaFact) -> tuple[str, int, str, str, str]:
    return (
        fact.database_name,
        fact.version,
        fact.migration_name,
        fact.checksum,
        fact.schema_sha256,
    )


def _metadata_layout(handle: ReaderConnection | WriterConnection) -> None:
    """Require actual current DDL to match the registered metadata-only script exactly."""
    ddl = statements(migration(SchemaKind.MARKET).text)
    names = (
        ("table", "schema_migrations"),
        ("trigger", "schema_migrations_no_delete"),
        ("trigger", "schema_migrations_no_update"),
    )
    if len(ddl) != len(names):
        raise MarketSchemaError("MARKET_REGISTERED_LAYOUT_UNSUPPORTED")
    expected = [
        (kind, name, "schema_migrations", sql[sql.index("CREATE ") :].removesuffix(";"))
        for (kind, name), sql in zip(names, ddl, strict=True)
    ]
    actual = handle.query(
        "SELECT type,name,tbl_name,sql FROM sqlite_schema WHERE name NOT L"
        "IKE 'sqlite_%' ORDER BY type,name"
    )
    if actual != expected:
        raise MarketSchemaError("MARKET_METADATA_LAYOUT_REFUSED")


class MarketSchemaOwner:
    """One original Store worker, exact market file and nonrenewed per-call budget."""

    def __init__(self, settings: DatabaseSettings, clock: Clock, *, wait_timeout_ms: int) -> None:
        if type(wait_timeout_ms) is not int or wait_timeout_ms <= 0:
            raise MarketSchemaError("MARKET_WAIT_BUDGET_REQUIRED")
        self.settings = validate_market_settings(settings)
        self.clock = clock
        self._original = self.settings, clock, wait_timeout_ms
        self._state, self._close_lock = RLock(), Lock()
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="market-schema")
        self._owner: int | None = None
        self._closed = self._failed = self._started = self._retired = False
        self._retiring = False
        self._cancelled = Event()
        self._active_cancel: Event | None = None
        self._active: Future[SchemaFact] | None = None
        self._close_future: Future[None] | None = None
        self._close_submission_attempted = False
        self._close_submission_error: BaseException | None = None
        self._shutdown_attempted = False
        self._shutdown_error: BaseException | None = None
        self._provision: Store | None = None
        self._provision_writer: WriterConnection | None = None
        self._store: Store | None = None
        self._writer: WriterConnection | None = None
        self._reader_store: Store | None = None
        self._reader: ReaderConnection | None = None
        self._database: DatabaseFile | None = None
        self._schema: SchemaFact | None = None
        self._borrowed_jobs: set[Future[SchemaFact]] = set()
        self._retirement_future: Future[None] | None = None
        self._retirement_durability: DurabilitySignal | None = None
        self._ordinary_durability = _OwnedDurability()
        self._staging_future: Future[SchemaFact] | None = None
        self._staging_settings: DatabaseSettings | None = None
        self._staging_budget: OriginalOwnerBudget | None = None
        self._staging_durability: DurabilitySignal | None = None
        self._staging_store: Store | None = None
        self._staging_writer: WriterConnection | None = None
        self._retirement_errors: list[BaseException] = []
        self._cleanup_debt: list[
            tuple[str, Store, ReaderConnection | WriterConnection | None, BaseException]
        ] = []

    @property
    def closed(self) -> bool:
        """True only after actual owned jobs, stores and executor retirement succeeded."""
        with self._state:
            return self._retired

    def _thread(self) -> None:
        current = get_ident()
        if self._owner is None:
            self._owner = current
        if self._owner != current:
            raise MarketSchemaError("MARKET_WORKER_OWNER_CHANGED")

    def _check(self, cancelled: Event, deadline: int, previous: int) -> int:
        settings, clock, _budget = self._original
        now = clock.monotonic_ns()
        with self._state:
            refused = (
                self._closed
                or self._failed
                or self._cancelled.is_set()
                or cancelled.is_set()
                or self._active_cancel is not cancelled
                or self.settings != settings
                or self.clock is not clock
            )
        if refused or type(now) is not int or now < previous or now < 0 or now >= deadline:
            raise TimeoutError("MARKET_SCHEMA_JOB_EXPIRED")
        return now

    def _work(self, operation: str, cancelled: Event, deadline: int, admitted: int) -> SchemaFact:
        self._thread()
        last = admitted

        def check() -> None:
            nonlocal last
            last = self._check(cancelled, deadline, last)

        check()
        if operation == "open":
            result = self._open(check)
        elif operation == "observe":
            result = self._observe(check)
        else:
            raise MarketSchemaError("MARKET_OPERATION_REFUSED")
        check()
        return result

    def _call(self, operation: str) -> SchemaFact:
        settings, clock, budget = self._original
        with self._state:
            if self._closed or self._retiring or self._failed:
                raise MarketSchemaError("MARKET_SCHEMA_UNAVAILABLE")
            self._reconcile_completed()
            if self.settings != settings or self.clock is not clock:
                raise MarketSchemaError("MARKET_OWNER_CHANGED")
            admitted = clock.monotonic_ns()
            if type(admitted) is not int or admitted < 0:
                raise MarketSchemaError("MARKET_CLOCK_REFUSED")
            deadline = admitted + budget * NS_PER_MS
            cancelled = Event()
            self._active_cancel = cancelled
            failures = _Failures()
            future: Future[SchemaFact] | None = None
            with failures.capture("job submission"):
                future = self._executor.submit(self._work, operation, cancelled, deadline, admitted)
                self._active = future
                self._borrowed_jobs.add(future)
            if failures.primary is not None:
                self._active_cancel = None
                self._failed = True
                failures.finish()
            if future is None:
                self._active_cancel = None
                self._failed = True
                raise MarketSchemaError("MARKET_SUBMISSION_UNCONFIRMED")

        future.add_done_callback(lambda done: self._job_finished(done, cancelled))
        result: SchemaFact | None = None
        observed = False
        with failures.capture("job result"):
            result = future.result(timeout=budget / 1000)
            observed = True
            now = clock.monotonic_ns()
            refused = not self._result_current(settings, clock)
        if failures.primary is not None:
            cancelled.set()
            with self._state:
                self._failed = True
                if observed or owner_job_error_observed(
                    cast("Future[object]", future), failures.primary
                ):
                    self._borrowed_jobs.discard(future)
            failures.finish()
        with self._state:
            self._borrowed_jobs.discard(future)
        if (
            refused
            or type(now) is not int
            or now < admitted
            or now >= deadline
            or type(result) is not SchemaFact
        ):
            cancelled.set()
            with self._state:
                self._failed = True
            raise TimeoutError("MARKET_SCHEMA_RESULT_REVOKED")
        return result

    def _job_finished(self, done: Future[SchemaFact], cancelled: Event) -> None:
        with self._state:
            if self._active is done and self._active_cancel is cancelled:
                error = None if done.cancelled() else done.exception()
                if error is not None:
                    poison_storage_failure(error, self._ordinary_durability)
                if done.cancelled() or error is not None:
                    self._failed = True
                    cancelled.set()
                self._active = None
                self._active_cancel = None

    def _reconcile_completed(self) -> None:
        """Actual FINISHED work retires admission even if its original callback is delayed."""
        cancelled = self._active_cancel
        if cancelled is None:
            return
        previous = self._active
        if previous is None or not previous.done():
            raise MarketSchemaError("MARKET_SCHEMA_UNAVAILABLE")
        if previous.cancelled():
            self._failed = True
            cancelled.set()
            raise MarketSchemaError("MARKET_SCHEMA_JOB_CANCELLED")
        error = previous.exception()
        self._active = None
        self._active_cancel = None
        if error is not None:
            self._failed = True
            cancelled.set()
            raise error

    def _result_current(self, settings: DatabaseSettings, clock: Clock) -> bool:
        # Re-read mutable lifetime under its lock after the actual future wait.
        with self._state:
            return (
                not self._closed
                and not self._failed
                and not self._cancelled.is_set()
                and self.settings == settings
                and self.clock is clock
            )

    def open(self, *, wait_for_dead_holder: bool) -> SchemaFact:
        if wait_for_dead_holder is not True:
            raise MarketSchemaError("MARKET_RECOVERY_WAIT_REQUIRED")
        with self._state:
            if self._closed or self._retiring or self._failed:
                raise MarketSchemaError("MARKET_SCHEMA_UNAVAILABLE")
            if self._started:
                operation = "observe"
            else:
                self._started = True
                operation = "open"
        return self._call(operation)

    def schema_fact(self) -> SchemaFact | None:
        with self._state:
            if self._closed or self._retiring or self._failed or self._schema is None:
                return None
        return self._call("observe")

    def provision_staging(
        self,
        settings: DatabaseSettings,
        budget: OriginalOwnerBudget,
        *,
        durability: DurabilitySignal,
    ) -> SchemaFact:
        """Build one private cache with original Store/migrate on the same stopped owner.

        The original absolute budget is borrowed, never renewed through _call.
        A retained job/SQLite/kernel debt raises typed custody so the leaf keeps
        every staging file until physical retirement; cancellation alone does
        not become a storage-failure fact.
        """
        budget.check()
        settings = validate_market_settings(settings)
        database = self._database
        if database is None:
            raise OwnerRetirementError("ORIGINAL_MARKET_OWNER_MISSING")
        self.verify_retired(database)
        if (
            settings.path.parent.parent != self.settings.path.parent
            or settings.path == self.settings.path
            or os.path.lexists(settings.path)
        ):
            raise MarketSchemaError("PRIVATE_NEW_MARKET_STAGING_REQUIRED")
        budget.check()
        with self._state:
            if self._closed or self._shutdown_attempted or self._staging_future is not None:
                raise OwnerRetirementError("ORIGINAL_MARKET_STAGING_UNAVAILABLE")
            self._staging_settings, self._staging_budget = settings, budget
            self._staging_durability = durability
            if self._ordinary_durability.failed:
                durability.poison()
            future = self._executor.submit(self._provision_staging, settings, budget, durability)
            self._staging_future = future
            self._borrowed_jobs.add(future)
        try:
            result = wait_owner_job(future, budget)
        except BaseException as error:
            poison_storage_failure(error, durability)
            observed = owner_job_error_observed(cast("Future[object]", future), error)
            if observed:
                with self._state:
                    self._borrowed_jobs.discard(future)
            if not observed or self._staging_store is not None or self._staging_writer is not None:
                raise MarketStagingWorkRetainedError(self, future, settings, error) from error
            raise
        else:
            with self._state:
                self._borrowed_jobs.discard(future)
            budget.check()
            return result

    def _provision_staging(
        self,
        settings: DatabaseSettings,
        budget: OriginalOwnerBudget,
        durability: DurabilitySignal,
    ) -> SchemaFact:
        self._thread()
        budget.check()
        full = DatabaseSettings(
            path=settings.path,
            synchronous=SynchronousMode.FULL,
            busy_timeout_ms=settings.busy_timeout_ms,
            wal_autocheckpoint_pages=settings.wal_autocheckpoint_pages,
        )
        store = self._staging_store = Store(budget.clock)
        writer: WriterConnection | None = None
        result: SchemaFact | None = None
        errors: list[BaseException] = []
        try:
            budget.check()
            writer = self._staging_writer = store.open_market_staging(
                full, budget.check, durability=durability
            )
            with writer.market_migration(budget.check, durability=durability):
                result = migrate(writer, budget.clock, check=budget.check)
                self._validate_staging(writer, budget)
        except BaseException as error:  # noqa: BLE001 -- Poison before any original Store cleanup.
            poison_storage_failure(error, durability)
            poison_storage_failure(error, self._ordinary_durability)
            errors.append(error)
        finally:
            try:
                store.close_for_retirement(durability=durability)
            except BaseException as error:  # noqa: BLE001 -- Keep actual failed-open/close custody on this owner.
                poison_storage_failure(error, durability)
                poison_storage_failure(error, self._ordinary_durability)
                self._cleanup_debt.append(("staging FULL store", store, writer, error))
                errors.append(error)
            else:
                self._staging_store = self._staging_writer = None
        raise_owner_errors(errors)
        budget.check()
        if result is None:
            raise MarketSchemaError("MARKET_STAGING_SCHEMA_UNAVAILABLE")
        return result

    def _validate_staging(self, writer: WriterConnection, budget: OriginalOwnerBudget) -> None:
        if writer.query("PRAGMA quick_check") != [("ok",)]:
            raise MarketSchemaError("MARKET_STAGING_QUICK_CHECK_FAILED")
        _metadata_layout(writer)
        database = resolve_database_file(writer.settings.path, create=False)
        if database.problems() or writer.file_problems() or not writer.lock_still_held():
            raise MarketSchemaError("MARKET_STAGING_FILE_CHANGED")
        budget.check()

    def retire_staging(self) -> None:
        """Nonblocking observation only, after the original completion event.

        This supplies no wait, result publication or new deadline. The leaf may
        retire files only after actual job/handle custody is gone, and still
        observes the original operation/cleanup error.
        """
        future, settings = self._staging_future, self._staging_settings
        if future is None or settings is None:
            return
        if not future.done():
            pending = OwnerRetirementError("ORIGINAL_MARKET_STAGING_JOB_RETAINED")
            raise MarketStagingWorkRetainedError(self, future, settings, pending) from pending
        error: BaseException | None = None
        try:
            future.result()
        except BaseException as actual:  # noqa: BLE001 -- Consume the actual completed result exactly once.
            error = actual
        finally:
            with self._state:
                self._borrowed_jobs.discard(future)
        if self._staging_store is not None or self._staging_writer is not None:
            if error is None:
                error = OwnerRetirementError("ORIGINAL_MARKET_STAGING_HANDLES_RETAINED")
            raise MarketStagingWorkRetainedError(self, future, settings, error) from error
        if error is not None:
            raise error

    def _close_store(
        self,
        phase: str,
        store: Store,
        handle: ReaderConnection | WriterConnection | None,
        failures: _Failures,
    ) -> BaseException | None:
        durability = self._retirement_durability
        if durability is None:
            durability = self._ordinary_durability
        elif self._ordinary_durability.failed:
            durability.poison()
        try:
            if self._retirement_durability is None and not durability.failed:
                store.close()
            else:
                store.close_for_retirement(durability=durability)
        except BaseException as error:  # noqa: BLE001 -- Poison at the actual close boundary, before grouping.
            poison_storage_failure(error, self._ordinary_durability)
            poison_storage_failure(error, durability)
            self._cleanup_debt.append((phase, store, handle, error))
            failures.record(phase, error)
            return error
        return None

    def _provision_close(self) -> None:
        store, writer = self._provision, self._provision_writer
        self._provision, self._provision_writer = None, None
        if store is None:
            raise MarketSchemaError("MARKET_PROVISION_OWNER_UNAVAILABLE")
        failures = _Failures()
        self._close_store("FULL provisioning store", store, writer, failures)
        failures.finish()

    def _open(self, check: Callable[[], None]) -> SchemaFact:
        check()
        normal = self.settings
        full = DatabaseSettings(
            path=normal.path,
            synchronous=SynchronousMode.FULL,
            busy_timeout_ms=normal.busy_timeout_ms,
            wal_autocheckpoint_pages=normal.wal_autocheckpoint_pages,
        )
        self._provision = Store(self.clock)
        writer = self._provision.open_writer(full, wait_for_dead_holder=True)
        self._provision_writer = writer
        check()
        schema = migrate(writer, self.clock)
        _metadata_layout(writer)
        check()
        database = resolve_database_file(normal.path, create=False)
        if database.problems() or writer.file_problems() or not writer.lock_still_held():
            raise MarketSchemaError("MARKET_PROVISION_FILE_CHANGED")
        self._database = database
        self._provision_close()
        check()
        if database.problems():
            raise MarketSchemaError("MARKET_REOPEN_IDENTITY_CHANGED")
        self._store = Store(self.clock)
        self._writer = self._store.open_writer(normal, wait_for_dead_holder=True)
        check()
        self._normal_check()
        observed = self._read_fact(schema, check)
        check()
        self._schema = observed
        return observed

    def _normal_check(self) -> None:
        store, writer, database = self._store, self._writer, self._database
        if store is None or writer is None or database is None or store.closed or writer.closed:
            raise MarketSchemaError("MARKET_NATIVE_OWNER_UNAVAILABLE")
        if (
            writer.settings.synchronous is not SynchronousMode.NORMAL
            or writer.settings.path != self.settings.path
            or not writer.lock_still_held()
            or writer.file_problems()
            or writer.pragma_problems()
            or database.problems()
            or store.grade().grade is SqliteGrade.BLOCKER
        ):
            raise MarketSchemaError("MARKET_NATIVE_OWNER_CHANGED")

    def _read_fact(self, expected: SchemaFact, check: Callable[[], None]) -> SchemaFact:
        self._normal_check()
        check()
        store = self._reader_store = Store(self.clock)
        reader = None
        result: SchemaFact | None = None
        failures = _Failures()
        body = failures.capture("read-only schema observation")
        with body:
            reader = self._reader = store.open_reader(self.settings)
            snapshot = reader.snapshot(check)
            snapshot.__enter__()
            observation = failures.capture("same snapshot schema")
            with observation:
                self._normal_check()
                _metadata_layout(reader)
                result = observe_schema(reader, self.clock)
                if result is None or _schema_key(result) != _schema_key(expected):
                    raise MarketSchemaError("MARKET_SCHEMA_CHANGED_OR_UNKNOWN")
                check()
                self._normal_check()
            with failures.capture("snapshot retirement"):
                error = observation.error
                snapshot.__exit__(
                    None if error is None else type(error),
                    error,
                    None if error is None else error.__traceback__,
                )
        # Every actual acquired reader Store gets its own once-only close attempt.
        self._reader_store, self._reader = None, None
        self._close_store("read-only store", store, reader, failures)
        failures.finish()
        check()
        self._normal_check()
        if result is None:
            raise MarketSchemaError("MARKET_SCHEMA_UNAVAILABLE")
        return result

    def _observe(self, check: Callable[[], None]) -> SchemaFact:
        expected = self._schema
        if expected is None:
            raise MarketSchemaError("MARKET_SCHEMA_NOT_OPEN")
        return self._read_fact(expected, check)

    def _retire(self) -> None:
        self._thread()
        failures = _Failures()
        for error in self._observe_borrowed_jobs():
            poison_storage_failure(error, self._ordinary_durability)
            failures.record("borrowed job result", error)
        for phase, _store, _handle, error in self._cleanup_debt:
            poison_storage_failure(error, self._ordinary_durability)
            failures.record(phase, error)
        with self._state:
            pending = bool(self._borrowed_jobs)
        if pending:
            failures.finish()
            raise OwnerRetirementError("ORIGINAL_MARKET_JOB_RETAINED")
        resources = (
            ("reader store", "_reader_store", "_reader"),
            ("NORMAL store", "_store", "_writer"),
            ("FULL store", "_provision", "_provision_writer"),
        )
        self._schema = None
        for phase, store_name, handle_name in resources:
            store, handle = getattr(self, store_name), getattr(self, handle_name)
            if store is not None:
                close_error = self._close_store(phase, store, handle, failures)
                if close_error is None:
                    setattr(self, store_name, None)
                    setattr(self, handle_name, None)
        if not self._cleanup_debt:
            self._database = None
        failures.finish()

    def _retire_for_snapshot(self, durability: DurabilitySignal) -> None:
        self._thread()
        if self._ordinary_durability.failed:
            durability.poison()
        errors: list[BaseException] = [
            error for _phase, _store, _handle, error in self._cleanup_debt
        ]
        for error in errors:
            poison_storage_failure(error, durability)
        errors.extend(self._observe_borrowed_jobs())
        for error in errors:
            poison_storage_failure(error, durability)
        with self._state:
            pending = bool(self._borrowed_jobs)
        if pending:
            raise_owner_errors(errors)
            raise OwnerRetirementError("ORIGINAL_MARKET_JOB_RETAINED")
        resources = (
            ("_reader_store", "_reader"),
            ("_store", "_writer"),
            ("_provision", "_provision_writer"),
            ("_staging_store", "_staging_writer"),
        )
        for store_name, handle_name in resources:
            store = getattr(self, store_name)
            if store is None:
                continue
            try:
                store.close_for_retirement(durability=durability)
            except BaseException as error:  # noqa: BLE001 -- Original Store retains physical close debt.
                poison_storage_failure(error, durability)
                errors.append(error)
            else:
                setattr(self, store_name, None)
                setattr(self, handle_name, None)
        self._schema = None
        self._retirement_errors.extend(errors)
        raise_owner_errors(errors)

    def _observe_borrowed_jobs(self) -> list[BaseException]:
        errors: list[BaseException] = []
        with self._state:
            jobs = tuple(self._borrowed_jobs)
        for future in jobs:
            if not future.done():
                errors.append(OwnerRetirementError("ORIGINAL_MARKET_JOB_RETAINED"))
                continue
            try:
                future.result()
            except BaseException as error:  # noqa: BLE001 -- Observe the actual result after physical job retirement.
                errors.append(error)
            finally:
                with self._state:
                    self._borrowed_jobs.discard(future)
        return errors

    def prepare_retirement(
        self,
        database: DatabaseFile,
        budget: OriginalOwnerBudget,
        *,
        durability: DurabilitySignal,
    ) -> DatabaseFile:
        """Stop this actual market owner before replacement acquires its kernel lock."""
        budget.check()
        if get_ident() == self._owner:
            raise OwnerRetirementError("MARKET_CANNOT_JOIN_OWN_WORKER")
        original = self._database
        if (
            original is None
            or original.path != database.path
            or original.key != database.key
            or database.problems()
        ):
            raise OwnerRetirementError("ORIGINAL_MARKET_OWNER_MISSING")
        with self._state:
            self._retiring = True
            previous = self._retirement_durability
            self._retirement_durability = durability
            jobs = tuple(self._borrowed_jobs)
            debt = tuple(self._cleanup_debt)
        if self._ordinary_durability.failed or (previous is not None and previous.failed):
            durability.poison()
        for _phase, _store, _handle, error in debt:
            poison_storage_failure(error, durability)
        errors: list[BaseException] = []
        for future in jobs:
            observed = False
            try:
                wait_owner_job(future, budget)
            except BaseException as error:  # noqa: BLE001 -- The actual late job failure stays visible.
                poison_storage_failure(error, durability)
                errors.append(error)
                observed = owner_job_error_observed(cast("Future[object]", future), error)
            else:
                observed = True
            finally:
                if observed:
                    with self._state:
                        self._borrowed_jobs.discard(future)
        self._retirement_errors.extend(errors)
        raise_owner_errors(errors)
        budget.check()
        with self._state:
            if self._borrowed_jobs or (self._active is not None and not self._active.done()):
                raise OwnerRetirementError("ORIGINAL_MARKET_JOB_RETAINED")
            if self._retirement_future is None:
                self._retirement_future = self._executor.submit(
                    self._retire_for_snapshot, durability
                )
            retirement = self._retirement_future
        wait_owner_job(retirement, budget)
        budget.check()
        self.verify_retired(database)
        return original

    def verify_retired(self, database: DatabaseFile) -> None:
        """Recheck actual retirement only; never close a live owner behind another lock."""
        original, retirement = self._database, self._retirement_future
        if (
            original is None
            or original.path != database.path
            or original.key != database.key
            or database.problems()
            or retirement is None
            or not retirement.done()
        ):
            raise OwnerRetirementError("ORIGINAL_MARKET_NOT_RETIRED")
        retirement.result()
        with self._state:
            if (
                self._borrowed_jobs
                or (self._active is not None and not self._active.done())
                or self._store is not None
                or self._reader_store is not None
                or self._provision is not None
                or self._writer is not None
                or self._reader is not None
                or self._provision_writer is not None
            ):
                raise OwnerRetirementError("ORIGINAL_MARKET_NOT_RETIRED")
        raise_owner_errors(list(self._retirement_errors))

    def close(self) -> None:
        if get_ident() == self._owner:
            raise RuntimeError("MARKET_CANNOT_JOIN_OWN_WORKER")
        with self._close_lock:
            if self._retired:
                return
            with self._state:
                self._closed = True
                self._cancelled.set()
                if self._active_cancel is not None:
                    self._active_cancel.set()
                if (
                    self._staging_future is not None
                    and not self._staging_future.done()
                    and self._staging_budget is not None
                ):
                    self._staging_budget.cancellation.set()
                failures = _Failures()
                if not self._close_submission_attempted:
                    self._close_submission_attempted = True
                    submission = failures.capture("retirement submission")
                    with submission:
                        self._close_future = self._submit_retirement()
                    self._close_submission_error = submission.error
                elif self._close_submission_error is not None:
                    failures.record(
                        "prior retirement submission debt", self._close_submission_error
                    )
            if self._close_future is not None:
                with failures.capture("owned Store retirement"):
                    self._close_future.result()
            if not self._shutdown_attempted:
                self._shutdown_attempted = True
                shutdown = failures.capture("worker join")
                with shutdown:
                    self._executor.shutdown(wait=True, cancel_futures=False)
                self._shutdown_error = shutdown.error
            elif self._shutdown_error is not None:
                failures.record("prior worker join debt", self._shutdown_error)
            failures.finish()
            with self._state:
                self._retired = True

    def _submit_retirement(self) -> Future[None]:
        if self._staging_future is not None and self._staging_durability is not None:
            return self._executor.submit(self._retire_for_snapshot, self._staging_durability)
        if self._retirement_future is not None:
            return self._retirement_future
        if self._retirement_durability is not None:
            return self._executor.submit(self._retire_for_snapshot, self._retirement_durability)
        return self._executor.submit(self._retire)

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        del kind, traceback
        failures = _Failures()
        if error is not None:
            failures.record("body", error)
        with failures.capture("owner retirement"):
            self.close()
        failures.finish()
