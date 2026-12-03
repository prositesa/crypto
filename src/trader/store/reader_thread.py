"""One admitted read-only snapshot, separate from the execution writer queue."""

import asyncio
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field
from threading import Event, Lock, Thread, current_thread
from typing import Literal, cast, overload

from trader.store import Store
from trader.store.audit_db import NativeAuditPrefix
from trader.store.connection import ReaderConnection, WriterConnection
from trader.store.database_file import DatabaseFile
from trader.store.migrate import SchemaFact, observe_schema
from trader.store.settings import DatabaseSettings
from trader.store.snapshot_cycle import SnapshotCycle
from trader.store.snapshots import (
    MissingSnapshotHookError,
    SnapshotBudget,
    SnapshotCancelledError,
    SnapshotDeadlineError,
    SnapshotResult,
)
from trader_domain.backup_model import PreActivationRequest
from trader_domain.clock import NS_PER_MS, Clock


class _ExistingReadExpiredError(TimeoutError):
    """The original read check stopped this job; its Future still retains the outcome."""


@dataclass(slots=True)
class _ExistingReadJob:
    cancelled: Event
    future: Future[object] | None = None
    store: Store | None = None
    reader: ReaderConnection | None = None
    result: object = None
    errors: list[BaseException] = field(default_factory=list)
    snapshot_cycle: SnapshotCycle | None = None
    snapshot_request: PreActivationRequest | None = None
    snapshot_results: tuple[SnapshotResult, ...] = ()

    @property
    def has_debt(self) -> bool:
        return (
            (self.store is not None and self.store.existing_core_debt)
            or (self.reader is not None and self.reader.existing_core_debt)
            or (self.snapshot_cycle is not None and bool(self.snapshot_cycle.unretired_paths))
        )


class ReaderThread:
    def __init__(
        self,
        settings: DatabaseSettings,
        clock: Clock,
        schema: SchemaFact,
        database: DatabaseFile,
        alive: Callable[[], bool],
        *,
        audit_prefix: NativeAuditPrefix | None = None,
        existing_core_writer: WriterConnection | None = None,
    ) -> None:
        self._settings, self._clock, self._schema = settings, clock, schema
        self._database, self._alive = database, alive
        self._audit_prefix = audit_prefix
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="store-reader")
        self._admission, self._state = Lock(), Lock()
        self._closed = self._failed = False
        self._active: Event | None = None
        self._worker: Thread | None = None
        self._existing_core_writer = existing_core_writer
        self._existing_job: _ExistingReadJob | None = None
        self._existing_errors: list[BaseException] = []
        self._existing_worker: Thread | None = None
        self._existing_joined = Event()
        self._existing_close: Future[None] | None = None
        self._snapshot_cycle: SnapshotCycle | None = None
        self._snapshot_jobs: list[_ExistingReadJob] = []
        self._snapshot_close: Future[None] | None = None
        self._snapshot_close_failure: BaseException | None = None

    def _bind_snapshot_cycle(self, cycle: SnapshotCycle) -> None:
        """Bind one original producer before native admission; this performs no I/O."""
        with self._state:
            if self._closed or self._failed or not self._alive():
                raise MissingSnapshotHookError("original snapshot reader owner is unavailable")
            if self._existing_core_writer is None:
                raise MissingSnapshotHookError("original existing Core failure owner is required")
            if self._snapshot_cycle is not None:
                raise MissingSnapshotHookError("the original snapshot producer is already bound")
            self._snapshot_cycle = cycle

    async def run_snapshot_due(
        self, *, now_utc_ms: int, interval_h: int, budget: SnapshotBudget
    ) -> tuple[SnapshotResult, ...]:
        return await self._run_snapshot(
            "due", now_utc_ms=now_utc_ms, interval_h=interval_h, budget=budget
        )

    async def snapshot_before_change(
        self, *, request: PreActivationRequest, created_utc_ms: int, budget: SnapshotBudget
    ) -> SnapshotResult:
        return await self._run_snapshot(
            "before_change", now_utc_ms=created_utc_ms, request=request, budget=budget
        )

    @overload
    async def _run_snapshot(
        self,
        operation: Literal["due"],
        *,
        now_utc_ms: int,
        interval_h: int,
        budget: SnapshotBudget,
        request: None = None,
    ) -> tuple[SnapshotResult, ...]: ...

    @overload
    async def _run_snapshot(
        self,
        operation: Literal["before_change"],
        *,
        now_utc_ms: int,
        request: PreActivationRequest,
        budget: SnapshotBudget,
        interval_h: None = None,
    ) -> SnapshotResult: ...

    async def _run_snapshot(
        self,
        operation: Literal["due", "before_change"],
        *,
        now_utc_ms: int,
        budget: SnapshotBudget,
        interval_h: int | None = None,
        request: PreActivationRequest | None = None,
    ) -> tuple[SnapshotResult, ...] | SnapshotResult:
        with self._state:
            cycle = self._snapshot_cycle
            if self._closed or self._failed or not self._alive():
                raise MissingSnapshotHookError("original snapshot reader owner is unavailable")
            if cycle is None or self._existing_core_writer is None:
                raise MissingSnapshotHookError(
                    "original snapshot producer/failure owner is unbound"
                )
            self._collect_previous_existing_read()
            budget.check()
            if not self._admission.acquire(blocking=False):
                raise TimeoutError("ADMIN_READER_UNAVAILABLE")
            cancelled = self._active = budget.cancellation
            job = self._existing_job = _ExistingReadJob(
                cancelled, snapshot_cycle=cycle, snapshot_request=request
            )
            self._snapshot_jobs.append(job)
            try:
                future = self._executor.submit(
                    self._snapshot_work,
                    operation,
                    job,
                    cycle,
                    now_utc_ms,
                    interval_h,
                    request,
                    budget,
                )
                # The original worker takes _state before any I/O; retain its real Future first.
                job.future = cast("Future[object]", future)
            except BaseException as error:
                cancelled.set()
                self._failed = True
                job.errors.append(error)
                self._retain_existing_error(error)
                if self._active is cancelled:
                    self._active = None
                    self._admission.release()
                raise
        wrapped = asyncio.wrap_future(future)
        wrapped.add_done_callback(lambda done: None if done.cancelled() else done.exception())
        try:
            # The caller can leave; this same owner retains the physical Future and its outputs.
            return await asyncio.shield(wrapped)
        except asyncio.CancelledError:
            cancelled.set()
            raise

    def _snapshot_work(
        self,
        operation: Literal["due", "before_change"],
        job: _ExistingReadJob,
        cycle: SnapshotCycle,
        now_utc_ms: int,
        interval_h: int | None,
        request: PreActivationRequest | None,
        budget: SnapshotBudget,
    ) -> tuple[SnapshotResult, ...] | SnapshotResult:
        before = len(cycle.completed)
        try:
            self._claim_work(job.cancelled)
            budget.check()
            self._check_database()
            result = self._snapshot_cycle_result(
                cycle, operation, now_utc_ms, interval_h, request, budget
            )
        except BaseException as error:
            job.errors.append(error)
            self._retain_existing_error(error)
            raise
        else:
            job.result = result
            return result
        finally:
            job.snapshot_results = cycle.completed[before:]
            with self._state:
                if self._active is job.cancelled:
                    if self._worker is current_thread():
                        self._worker = None
                    self._active = None
                    self._admission.release()

    @staticmethod
    def _snapshot_cycle_result(
        cycle: SnapshotCycle,
        operation: Literal["due", "before_change"],
        now_utc_ms: int,
        interval_h: int | None,
        request: PreActivationRequest | None,
        budget: SnapshotBudget,
    ) -> tuple[SnapshotResult, ...] | SnapshotResult:
        # Fixed opcodes, outside the ordinary BEGIN/NativeAuditPrefix path.
        if operation == "due":
            if interval_h is None:
                raise ValueError("snapshot interval is required")
            return cycle.run_due(now_utc_ms=now_utc_ms, interval_h=interval_h, budget=budget)
        if request is None:
            raise ValueError("snapshot change request is required")
        return cycle.before_change(request=request, created_utc_ms=now_utc_ms, budget=budget)

    def _close_snapshot_cycle(self) -> None:
        with self._state:
            self._worker = self._existing_worker = current_thread()
            cycle = self._snapshot_cycle
        try:
            if cycle is not None:
                cycle.close()
        except BaseException as error:
            self._snapshot_close_failure = error
            self._retain_existing_error(error)
            raise
        finally:
            with self._state:
                if self._worker is current_thread():
                    self._worker = None

    async def run[T](
        self,
        operation: Callable[[ReaderConnection, Callable[[], None]], T],
        *,
        timeout_ms: int,
        not_after_ns: int | None = None,
    ) -> T:
        with self._state:
            if self._closed or self._failed or not self._alive():
                raise TimeoutError("ADMIN_READER_UNAVAILABLE")
            self._collect_previous_existing_read()
            now, deadline_ns = self._read_deadline(timeout_ms, not_after_ns)
            if not self._admission.acquire(blocking=False):
                raise TimeoutError("ADMIN_READER_UNAVAILABLE")
            cancelled = self._active = Event()
            job = None
            if self._existing_core_writer is not None:
                job = self._existing_job = _ExistingReadJob(cancelled)
            try:
                future = self._executor.submit(self._work, operation, deadline_ns, cancelled, now)
                if job is not None:
                    # The worker takes _state before I/O, so this real Future is retained first.
                    job.future = cast("Future[object]", future)
            except BaseException as submit_error:
                cancelled.set()
                self._failed = True
                if job is not None:
                    self._retain_existing_error(submit_error)
                if self._active is cancelled:
                    self._active = None
                    self._admission.release()
                try:
                    self._executor.shutdown(wait=False, cancel_futures=True)
                except BaseException as cleanup_error:
                    raise submit_error from cleanup_error
                raise
        wrapped = asyncio.wrap_future(future)
        wrapped.add_done_callback(lambda done: None if done.cancelled() else done.exception())
        try:
            result, check = await asyncio.shield(wrapped)
        except asyncio.CancelledError:
            cancelled.set()
            raise
        else:
            check()
            return result

    def _read_deadline(self, timeout_ms: int, not_after_ns: int | None) -> tuple[int, int]:
        now = self._clock.monotonic_ns()
        if type(timeout_ms) is not int or timeout_ms <= 0 or type(now) is not int or now < 0:
            raise TimeoutError("ADMIN_READER_BUDGET_REFUSED")
        if not_after_ns is not None and (type(not_after_ns) is not int or not_after_ns < 0):
            raise TimeoutError("ADMIN_READER_BUDGET_REFUSED")
        deadline_ns = now + timeout_ms * NS_PER_MS
        if not_after_ns is not None:
            # Preserve P17's caller horizon in the original owner clock before native submit.
            deadline_ns = min(deadline_ns, not_after_ns)
        return now, deadline_ns

    def _work[T](
        self,
        operation: Callable[[ReaderConnection, Callable[[], None]], T],
        deadline_ns: int,
        cancelled: Event,
        admitted_mono_ns: int,
    ) -> tuple[T, Callable[[], None]]:
        check, not_before = self._read_check(cancelled, deadline_ns, admitted_mono_ns)

        try:
            self._claim_work(cancelled)
            check()
            self._check_database()
            if self._existing_core_writer is not None:
                return self._work_existing_core(
                    operation, check, deadline_ns, cancelled, not_before
                )
            with Store(self._clock) as store:
                reader = store.open_reader(self._settings)
                prefix = self._audit_prefix
                if prefix is not None:
                    prefix.offer(reader, store)
                try:
                    return self._snapshot_result(reader, operation, check, deadline_ns, not_before)
                finally:
                    if prefix is not None:
                        prefix.release(reader)
        except BaseException as error:
            if self._existing_core_writer is not None:
                self._retain_existing_error(error)
            raise
        finally:
            with self._state:
                if self._active is cancelled:
                    if self._worker is current_thread():
                        self._worker = None
                    self._active = None
                    self._admission.release()

    def _read_check(
        self, cancelled: Event, deadline_ns: int, admitted_mono_ns: int
    ) -> tuple[Callable[[], None], Callable[[], int]]:
        last = admitted_mono_ns

        def check() -> None:
            nonlocal last
            now = self._clock.monotonic_ns()
            if (
                cancelled.is_set()
                or self._closed
                or self._failed
                or not self._alive()
                or type(deadline_ns) is not int
                or type(now) is not int
                or now < 0
                or now < last
                or now >= deadline_ns
            ):
                if self._existing_core_writer is not None:
                    raise _ExistingReadExpiredError("ADMIN_READER_EXPIRED")
                raise TimeoutError("ADMIN_READER_EXPIRED")
            last = now

        return check, lambda: last

    def _claim_work(self, cancelled: Event) -> None:
        with self._state:
            if self._active is not cancelled or self._failed:
                raise TimeoutError("ADMIN_READER_UNAVAILABLE")
            if cancelled.is_set():
                if self._existing_core_writer is not None:
                    raise _ExistingReadExpiredError("ADMIN_READER_UNAVAILABLE")
                raise TimeoutError("ADMIN_READER_UNAVAILABLE")
            self._worker = current_thread()
            if self._existing_core_writer is not None:
                self._existing_worker = self._worker

    def _check_database(self) -> None:
        if self._database.problems():
            raise ValueError("ADMIN_READER_FILE_CHANGED")

    def owns_current_thread(self) -> bool:
        with self._state:
            if self._existing_core_writer is not None:
                return self._existing_worker is current_thread()
            return self._worker is current_thread()

    def close(self) -> None:
        if self._existing_core_writer is not None:
            self._close_existing_core()
            return
        with self._state:
            if self._worker is current_thread():
                raise RuntimeError("CANNOT_JOIN_OWN_READER")
            self._closed = True
            if self._active is not None:
                self._active.set()
        self._executor.shutdown(wait=True, cancel_futures=self._failed)

    def _collect_previous_existing_read(self) -> None:
        """Called under admission metadata lock; never wait on an unfinished Future."""
        job = self._existing_job
        if job is None:
            return
        future = job.future
        if future is None or not future.done() or job.has_debt:
            raise TimeoutError("ADMIN_READER_UNAVAILABLE")
        error = future.exception()
        if error is not None:
            self._retain_existing_error(error)

    def _retain_existing_error(self, error: BaseException) -> None:
        if all(previous is not error for previous in self._existing_errors):
            self._existing_errors.append(error)
        writer = self._existing_core_writer
        if writer is not None:
            # This records only actual failure metadata; no writer SQL is lent to this thread.
            writer.record_existing_core_failure(error)

    def _work_existing_core[T](
        self,
        operation: Callable[[ReaderConnection, Callable[[], None]], T],
        check: Callable[[], None],
        deadline_ns: int,
        cancelled: Event,
        not_before: Callable[[], int],
    ) -> tuple[T, Callable[[], None]]:
        job, writer = self._existing_job, self._existing_core_writer
        if job is None or job.cancelled is not cancelled or writer is None:
            raise RuntimeError("ORIGINAL_READER_JOB_UNAVAILABLE")
        store = job.store = Store(self._clock)
        primary: BaseException | None = None
        try:
            reader = job.reader = store.open_existing_core_reader(
                self._settings, writer=writer, check=check, deadline_ns=deadline_ns
            )
            prefix = self._audit_prefix
            if prefix is not None:
                prefix.offer(reader, store)
            try:
                result = self._snapshot_result(reader, operation, check, deadline_ns, not_before)
                job.result = result
                return result
            finally:
                if prefix is not None:
                    prefix.release(reader)
        except BaseException as error:
            primary = error
            job.errors.append(error)
            self._retain_existing_error(error)
            raise
        finally:
            try:
                store.close()
            except BaseException as cleanup:
                job.errors.append(cleanup)
                self._retain_existing_error(cleanup)
                if primary is not None and cleanup is not primary:
                    raise primary from cleanup
                raise

    def _snapshot_result[T](
        self,
        reader: ReaderConnection,
        operation: Callable[[ReaderConnection, Callable[[], None]], T],
        check: Callable[[], None],
        deadline_ns: int,
        not_before: Callable[[], int],
    ) -> tuple[T, Callable[[], None]]:
        with reader.snapshot(check):
            observed = observe_schema(reader, self._clock)
            if observed is None or (
                observed.database_name,
                observed.version,
                observed.migration_name,
                observed.checksum,
                observed.schema_sha256,
            ) != (
                self._schema.database_name,
                self._schema.version,
                self._schema.migration_name,
                self._schema.checksum,
                self._schema.schema_sha256,
            ):
                raise ValueError("ADMIN_READER_SCHEMA_CHANGED")
            if self._audit_prefix is not None:
                self._audit_prefix.confirm(reader, deadline_ns, not_before())
                check()
            result = operation(reader, check)
            check()
            if self._database.problems():
                raise ValueError("ADMIN_READER_FILE_CHANGED")
            return result, check

    @property
    def existing_core_debt(self) -> bool:
        """Actual pool join plus retained read Store/raw custody; closed is insufficient."""
        if self._existing_core_writer is None:
            return False
        with self._state:
            job = self._existing_job
            joined = self._existing_joined.is_set()
        return (
            not joined
            or (job is not None and job.has_debt)
            or self._snapshot_close_failure is not None
            or any(row.has_debt for row in self._snapshot_jobs)
        )

    def _close_existing_core(self) -> None:
        with self._state:
            if self._existing_worker is current_thread():
                raise RuntimeError("CANNOT_JOIN_OWN_READER")
            closing = self._existing_close
            first = closing is None
            if closing is None:
                closing = self._existing_close = Future()
                self._closed = True
                if self._active is not None:
                    self._active.set()
            job = self._existing_job
            if first:
                self._queue_snapshot_close()
        if not first:
            closing.result()
            return
        try:
            self._executor.shutdown(wait=True, cancel_futures=False)
            self._existing_joined.set()
            self._collect_snapshot_close()
            if job is not None and job.future is not None:
                error = job.future.exception()
                if error is not None:
                    self._retain_existing_error(error)
            self._raise_existing_retirement_error(job)
        except BaseException as error:
            self._retain_existing_error(error)
            closing.set_exception(error)
            raise
        else:
            closing.set_result(None)

    def _queue_snapshot_close(self) -> None:
        # Called under metadata exclusion. The tail takes _state before any physical I/O.
        if self._snapshot_cycle is not None:
            try:
                self._snapshot_close = self._executor.submit(self._close_snapshot_cycle)
            except BaseException as error:  # noqa: BLE001 -- Retain the actual unretired producer and submission error.
                self._snapshot_close_failure = error
                self._retain_existing_error(error)

    def _collect_snapshot_close(self) -> None:
        # The original executor has physically joined before observing this retained tail.
        if self._snapshot_close is not None:
            try:
                self._snapshot_close.result()
            except BaseException as error:  # noqa: BLE001 -- Original close failure remains visible and is never retried.
                self._snapshot_close_failure = error
                self._retain_existing_error(error)

    def _raise_existing_retirement_error(self, job: _ExistingReadJob | None) -> None:
        errors = [
            error
            for error in self._existing_errors
            if not isinstance(
                error, (_ExistingReadExpiredError, SnapshotCancelledError, SnapshotDeadlineError)
            )
        ]
        if errors:
            primary = errors[0]
            for secondary in errors[1:]:
                primary.add_note("independent original reader failure: " + repr(secondary))
            raise primary
        if job is not None and job.has_debt:
            raise RuntimeError("ORIGINAL_READER_RETAINS_PHYSICAL_DEBT")
