"""One admitted read-only snapshot, separate from the execution writer queue."""

import asyncio
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from threading import Event, Lock, Thread, current_thread

from trader.store import Store
from trader.store.audit_db import NativeAuditPrefix
from trader.store.connection import ReaderConnection
from trader.store.database_file import DatabaseFile
from trader.store.migrate import SchemaFact, observe_schema
from trader.store.settings import DatabaseSettings
from trader_domain.clock import NS_PER_MS, Clock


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
        self._active: Event | None = None
        self._worker: Thread | None = None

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
            now = self._clock.monotonic_ns()
            if type(timeout_ms) is not int or timeout_ms <= 0 or type(now) is not int or now < 0:
                raise TimeoutError("ADMIN_READER_BUDGET_REFUSED")
            if not_after_ns is not None and (
                type(not_after_ns) is not int or not_after_ns < 0
            ):
                raise TimeoutError("ADMIN_READER_BUDGET_REFUSED")
            deadline_ns = now + timeout_ms * NS_PER_MS
            if not_after_ns is not None:
                # One immutable caller horizon in this SAME owner clock. It can
                # only shorten the original admission budget, including metadata
                # and SQLite progress before the operation callback starts.
                deadline_ns = min(deadline_ns, not_after_ns)
            if not self._admission.acquire(blocking=False):
                raise TimeoutError("ADMIN_READER_UNAVAILABLE")
            cancelled = self._active = Event()
            try:
                future = self._executor.submit(self._work, operation, deadline_ns, cancelled, now)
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
            raise
        else:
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
                if self._active is not cancelled or self._failed or cancelled.is_set():
                    raise TimeoutError("ADMIN_READER_UNAVAILABLE")
                self._worker = current_thread()
            check()
            if self._database.problems():
                raise ValueError("ADMIN_READER_FILE_CHANGED")
            with Store(self._clock) as store:
                reader = store.open_reader(self._settings)
                prefix = self._audit_prefix
                if prefix is not None:
                    prefix.offer(reader, store)
                try:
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
                        if prefix is not None:
                            prefix.confirm(reader, deadline_ns, last)
                            check()
                        result = operation(reader, check)
                        check()
                        if self._database.problems():
                            raise ValueError("ADMIN_READER_FILE_CHANGED")
                        return result, check
                finally:
                    if prefix is not None:
                        prefix.release(reader)
        finally:
            with self._state:
                if self._active is cancelled:
                    if self._worker is current_thread():
                        self._worker = None
                    self._active = None
                    self._admission.release()

    def owns_current_thread(self) -> bool:
        with self._state:
            return self._worker is current_thread()

    def close(self) -> None:
        with self._state:
            if self._worker is current_thread():
                raise RuntimeError("CANNOT_JOIN_OWN_READER")
            self._closed = True
            if self._active is not None:
                self._active.set()
        self._executor.shutdown(wait=True, cancel_futures=self._failed)
