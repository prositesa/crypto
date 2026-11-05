"""E4 one single-worker executor owns Store and its original writer handle.

No SQLite connection is opened here: Store.open_writer owns the unchanged
volume, alias, lock and pragma checks. Repositories submit work to this one
thread; asyncio callers use run(), synchronous P4/Journal ports use call().
"""

from __future__ import annotations

import asyncio
import threading
from concurrent.futures import ThreadPoolExecutor
from typing import TYPE_CHECKING

from trader.store import Store
from trader.store.audit_db import AuditLog as Audit
from trader.store.database_file import resolve_database_file
from trader.store.migrate import SchemaFact, migrate, observe_schema, require_full
from trader.store.reader_thread import ReaderThread

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.store.connection import ReaderConnection, WriterConnection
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
        self._owner: int | None = None
        self._closed = False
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

        return ReaderThread(settings, clock, schema, database, same_owner)

    def _open(self) -> SchemaFact:
        self._owner = threading.get_ident()
        store = Store(self.clock) if self._factory is None else self._factory()
        try:
            writer = store.open_writer(self.settings, wait_for_dead_holder=True)
            observed = migrate(writer, self.clock)
            Audit(writer, self.clock).verify()
            self._database = resolve_database_file(self.settings.path, create=False)
        except BaseException:
            store.close()
            raise
        self._store, self._writer = store, writer
        return observed

    def _work[T](self, operation: Callable[[WriterConnection], T]) -> T:
        if self._writer is None or threading.get_ident() != self._owner:
            raise WriterClosedError("WRITER_NOT_OWNED")
        require_full(self._writer)
        return operation(self._writer)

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
        future = self._executor.submit(self._work, operation)
        return future.result(timeout=None if wait_timeout_ms is None else wait_timeout_ms / 1000)

    async def run[T](self, operation: Callable[[WriterConnection], T]) -> T:
        if self._closed:
            raise WriterClosedError("WRITER_CLOSED")
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(self._executor, self._work, operation)

    async def read_snapshot[T](
        self, operation: Callable[[ReaderConnection, Callable[[], None]], T], *, timeout_ms: int
    ) -> T:
        if self._closed:
            raise WriterClosedError("WRITER_CLOSED")
        return await self._reader.run(operation, timeout_ms=timeout_ms)

    def schema_fact(self) -> SchemaFact:
        result = self.call(lambda writer: observe_schema(writer, self.clock))
        if result is None:
            raise WriterClosedError("SCHEMA_FACT_UNAVAILABLE")
        return result

    def _close(self) -> None:
        if self._store is not None:
            self._store.close()
        self._store = None
        self._writer = None

    def close(self) -> None:
        if self._closed:
            return
        if threading.get_ident() == self._owner or self._reader.owns_current_thread():
            raise WriterClosedError("CANNOT_JOIN_OWN_WRITER")
        self._closed = True
        try:
            try:
                self._reader.close()
            finally:
                self._executor.submit(self._close).result()
        finally:
            self._executor.shutdown(wait=True, cancel_futures=False)
