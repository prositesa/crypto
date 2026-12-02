"""One admitted read-only snapshot, separate from the execution writer queue."""

import asyncio
import errno
import sqlite3
from collections.abc import Callable, Iterator
from concurrent.futures import CancelledError as FutureCancelledError
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import contextmanager
from threading import Event, Lock, Thread, current_thread
from typing import Protocol, cast

from trader.store import Store
from trader.store.audit_db import NativeAuditPrefix
from trader.store.connection import ReaderConnection
from trader.store.database_file import DatabaseFile
from trader.store.migrate import SchemaFact, observe_schema
from trader.store.settings import DatabaseSettings
from trader_domain.clock import NS_PER_MS, NS_PER_S, Clock


class DurabilitySignal(Protocol):
    """One irreversible storage-failure latch, shared with the original owner."""

    @property
    def failed(self) -> bool: ...

    def poison(self) -> None: ...


class OriginalOwnerBudget(Protocol):
    """Borrow the caller's original clock, cancellation and immutable deadline."""

    @property
    def clock(self) -> Clock: ...

    @property
    def deadline_ns(self) -> int: ...

    @property
    def cancellation(self) -> Event: ...

    def check(self) -> None: ...


class OwnerRetirementError(RuntimeError):
    """Actual owner/job/cleanup debt remains; no stopped-owner association exists."""


def storage_failure(error: BaseException) -> bool:
    if isinstance(error, BaseExceptionGroup):
        return any(storage_failure(child) for child in error.exceptions)
    if isinstance(error, OSError):
        return error.errno in {errno.EIO, errno.ENOSPC, errno.EDQUOT}
    if isinstance(error, sqlite3.Error):
        code = getattr(error, "sqlite_errorcode", None)
        return type(code) is int and code & 0xFF in {sqlite3.SQLITE_IOERR, sqlite3.SQLITE_FULL}
    return error.__cause__ is not None and storage_failure(error.__cause__)


def poison_storage_failure(error: BaseException, durability: DurabilitySignal) -> None:
    """Latch actual storage failures before another owner cleanup is attempted."""
    if storage_failure(error):
        durability.poison()


def raise_owner_errors(errors: list[BaseException]) -> None:
    if len(errors) == 1:
        raise errors[0]
    if errors:
        raise BaseExceptionGroup("original owner retirement failures", errors)


def wait_owner_job[T](future: Future[T], budget: OriginalOwnerBudget) -> T:
    """A caller timeout never cancels, retires or closes a running borrowed job."""
    if future.done():
        return future.result()
    return future.result(timeout=remaining_owner_wait(budget))


def owner_job_error_observed(future: Future[object], error: BaseException) -> bool:
    """Completion alone cannot consume a failure racing a caller timeout."""
    if future.cancelled():
        return isinstance(error, FutureCancelledError)
    return future.done() and future.exception() is error


def remaining_owner_wait(budget: OriginalOwnerBudget) -> float:
    budget.check()
    now = budget.clock.monotonic_ns()
    if type(now) is not int or now < 0 or now >= budget.deadline_ns:
        raise TimeoutError("ORIGINAL_OWNER_RETIREMENT_EXPIRED")
    return (budget.deadline_ns - now) / NS_PER_S


def join_owner_worker(worker: Thread | None, budget: OriginalOwnerBudget) -> None:
    budget.check()
    if worker is not None:
        worker.join(timeout=remaining_owner_wait(budget))
        if worker.is_alive():
            raise OwnerRetirementError("ORIGINAL_READER_JOIN_RETAINED")
    budget.check()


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
    ) -> None:
        self._settings, self._clock, self._schema = settings, clock, schema
        self._database, self._alive = database, alive
        self._audit_prefix = audit_prefix
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="store-reader")
        self._admission, self._state = Lock(), Lock()
        self._closed = self._failed = False
        self._retiring = False
        self._active: Event | None = None
        self._worker: Thread | None = None
        self._owned_worker: Thread | None = None
        self._jobs: set[Future[object]] = set()
        self._cancelled_callers: set[Future[object]] = set()
        self._retirement_errors: list[BaseException] = []
        self._retirement_durability: DurabilitySignal | None = None

    async def run[T](
        self, operation: Callable[[ReaderConnection, Callable[[], None]], T], *, timeout_ms: int
    ) -> T:
        with self._state:
            if self._closed or self._retiring or self._failed or not self._alive():
                raise TimeoutError("ADMIN_READER_UNAVAILABLE")
            now = self._clock.monotonic_ns()
            if type(timeout_ms) is not int or timeout_ms <= 0 or type(now) is not int or now < 0:
                raise TimeoutError("ADMIN_READER_BUDGET_REFUSED")
            deadline_ns = now + timeout_ms * NS_PER_MS
            if not self._admission.acquire(blocking=False):
                raise TimeoutError("ADMIN_READER_UNAVAILABLE")
            cancelled = self._active = Event()
            try:
                future = self._executor.submit(self._work, operation, deadline_ns, cancelled, now)
                self._jobs.add(cast("Future[object]", future))
            except BaseException as submit_error:
                cancelled.set()
                self._failed = True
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
            with self._state:
                self._cancelled_callers.add(cast("Future[object]", future))
            raise
        except BaseException:
            with self._state:
                self._jobs.discard(cast("Future[object]", future))
                self._cancelled_callers.discard(cast("Future[object]", future))
            raise
        else:
            with self._state:
                self._jobs.discard(cast("Future[object]", future))
                self._cancelled_callers.discard(cast("Future[object]", future))
            check()
            return result

    def _work[T](
        self,
        operation: Callable[[ReaderConnection, Callable[[], None]], T],
        deadline_ns: int,
        cancelled: Event,
        admitted_mono_ns: int,
    ) -> tuple[T, Callable[[], None]]:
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
                raise TimeoutError("ADMIN_READER_EXPIRED")
            last = now

        try:
            with self._state:
                self._owned_worker = current_thread()
                if self._active is not cancelled or self._failed or cancelled.is_set():
                    raise TimeoutError("ADMIN_READER_UNAVAILABLE")
                self._worker = current_thread()
            check()
            if self._database.problems():
                raise ValueError("ADMIN_READER_FILE_CHANGED")
            with self._read_store() as store:
                reader = store.open_reader(self._settings)
                prefix = self._audit_prefix
                if prefix is not None:
                    prefix.offer(reader, store)
                with self._prefix_scope(prefix, reader), reader.snapshot(check):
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
                    if prefix is not None:
                        prefix.confirm(reader, deadline_ns, last)
                        check()
                    result = operation(reader, check)
                    check()
                    if self._database.problems():
                        raise ValueError("ADMIN_READER_FILE_CHANGED")
                    return result, check
        finally:
            with self._state:
                if self._active is cancelled:
                    if self._worker is current_thread():
                        self._worker = None
                    self._active = None
                    self._admission.release()

    @contextmanager
    def _prefix_scope(
        self, prefix: NativeAuditPrefix | None, reader: ReaderConnection
    ) -> Iterator[None]:
        original: BaseException | None = None
        try:
            yield
        except BaseException as error:
            original = error
            raise
        finally:
            if prefix is not None:
                try:
                    prefix.release(reader)
                except BaseException as error:
                    if original is not None:
                        raise BaseExceptionGroup(
                            "reader operation and prefix retirement failed", [original, error]
                        ) from None
                    raise

    @contextmanager
    def _read_store(self) -> Iterator[Store]:
        store = Store(self._clock)
        original: BaseException | None = None
        try:
            yield store
        except BaseException as error:
            original = error
            raise
        finally:
            with self._state:
                durability = self._retirement_durability
            try:
                if durability is None:
                    store.close()
                else:
                    store.close_for_retirement(durability=durability)
            except BaseException as error:
                if durability is not None:
                    poison_storage_failure(error, durability)
                if original is not None:
                    raise BaseExceptionGroup(
                        "reader operation and Store retirement failed", [original, error]
                    ) from None
                raise

    def owns_current_thread(self) -> bool:
        with self._state:
            return self._worker is current_thread()

    def retire_before(self, budget: OriginalOwnerBudget, *, durability: DurabilitySignal) -> None:
        """Seal admissions and join the actual read jobs without closing below them.

        Expiry/cancellation leaves the exact Futures and worker owned here. A
        subsequent ordinary close still joins that worker; it never closes its
        connection from the waiting thread.
        """
        budget.check()
        with self._state:
            if self._owned_worker is current_thread():
                raise OwnerRetirementError("CANNOT_JOIN_OWN_READER")
            self._retiring = True
            previous = self._retirement_durability
            self._retirement_durability = durability
            jobs = tuple(self._jobs)
        if previous is not None and previous.failed:
            durability.poison()
        errors: list[BaseException] = []
        for future in jobs:
            observed = False
            try:
                wait_owner_job(future, budget)
            except BaseException as error:  # noqa: BLE001 -- Retain actual job and cleanup errors.
                poison_storage_failure(error, durability)
                observed = owner_job_error_observed(future, error)
                if not self._expected_cancel(future, error):
                    errors.append(error)
            else:
                observed = True
            finally:
                if observed:
                    with self._state:
                        self._jobs.discard(future)
                        self._cancelled_callers.discard(future)
        with self._state:
            pending = bool(self._jobs) or self._active is not None
            self._retirement_errors.extend(errors)
        if pending:
            raise_owner_errors(errors)
            raise OwnerRetirementError("ORIGINAL_READER_JOB_RETAINED")
        # No SQLite operation remains when shutdown/join begins. No new timeout
        # is created: both Future and thread waits consume the same deadline.
        self._executor.shutdown(wait=False, cancel_futures=False)
        worker = self._owned_worker
        try:
            join_owner_worker(worker, budget)
        except BaseException as error:  # noqa: BLE001 -- The already-finished job errors remain visible.
            errors.append(error)
        with self._state:
            if worker is None or not worker.is_alive():
                self._closed = True
        raise_owner_errors(errors)

    def verify_retired(self) -> None:
        with self._state:
            if (
                not self._closed
                or self._jobs
                or self._active is not None
                or (self._owned_worker is not None and self._owned_worker.is_alive())
            ):
                raise OwnerRetirementError("ORIGINAL_READER_NOT_RETIRED")
            errors = list(self._retirement_errors)
        raise_owner_errors(errors)

    def close(self) -> None:
        with self._state:
            if self._worker is current_thread():
                raise RuntimeError("CANNOT_JOIN_OWN_READER")
            self._closed = True
            if self._active is not None:
                self._active.set()
                self._cancelled_callers.update(self._jobs)
        with self._state:
            jobs = tuple(self._jobs)
            errors = list(self._retirement_errors)
            durability = self._retirement_durability
        try:
            self._executor.shutdown(wait=True, cancel_futures=self._failed)
        except BaseException as error:  # noqa: BLE001 -- Preserve physical join debt and finished results.
            errors.append(error)
        for future in jobs:
            if not future.done():
                errors.append(OwnerRetirementError("ORIGINAL_READER_JOB_RETAINED"))
                continue
            try:
                future.result()
            except BaseException as error:  # noqa: BLE001 -- Observe late operation AND close failures.
                if durability is not None:
                    poison_storage_failure(error, durability)
                if not self._expected_cancel(future, error):
                    errors.append(error)
            finally:
                with self._state:
                    self._jobs.discard(future)
                    self._cancelled_callers.discard(future)
        with self._state:
            self._retirement_errors = errors
        raise_owner_errors(errors)

    def _expected_cancel(self, future: Future[object], error: BaseException) -> bool:
        # Only the original reader's plain cooperative cancellation is expected.
        # A grouped body/close fault is always retained in full.
        with self._state:
            return (
                future in self._cancelled_callers
                and type(error) is TimeoutError
                and error.args == ("ADMIN_READER_EXPIRED",)
            )
