"""E17 detached LIVE risk states of the service's actual FULL financial publisher.

This observes an existing owner; it creates no state, working limit or admission and
writes nothing. One read is ONE operation on the core writer's own ReaderThread: off the
event loop, one admitted snapshot at a time, cancelled at its deadline. Inside it the
publication lock is waited for at most the remaining registered wait (never an unbounded
acquire), the published root and its digest are copied and the lock is released at once.
The same mode=ro snapshot then verifies the audit chain and requires the newest
risk_publication row to hold exactly that digest. No writer job is queued by a read.
"""

# ruff: noqa: SLF001 -- Composition pins the existing native publication, its lock and writer.
from __future__ import annotations

import sqlite3
from functools import partial
from typing import TYPE_CHECKING

from trader.risk.durable_repository import DurableRiskRepository, NativeFinancialStore
from trader.risk.durable_state import body_digest, durable_state
from trader.risk.memory_store import InvalidCommit
from trader.store.audit_db import AuditIntegrityError, AuditLog
from trader.store.errors import StoreError
from trader.store.migrate import MigrationError
from trader.store.repos.risk_publication import RiskPublicationRepository
from trader.store.runtime import ExecutionStoreRuntime
from trader.store.writer_thread import WriterClosedError
from trader.sys.service.risk_wiring import DurableRiskPublication
from trader_domain.clock import NS_PER_MS, NS_PER_S
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_ports import AuditWriteError

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.store.connection import ReaderConnection
    from trader_domain.risk_state import RiskState

_HEAD = "SELECT snapshot_json,snapshot_sha256 FROM risk_publication ORDER BY seq DESC LIMIT 1"


class NativeRiskReads:
    def __init__(self, runtime: ExecutionStoreRuntime, publication: DurableRiskPublication) -> None:
        if (
            type(runtime) is not ExecutionStoreRuntime
            or type(publication) is not DurableRiskPublication
        ):
            raise ValueError("ADMIN_NATIVE_RISK_OWNER_REQUIRED")
        wait_ms = runtime.journal_timeout_ms
        if type(wait_ms) is not int or wait_ms <= 0:
            raise ValueError("ADMIN_NATIVE_RISK_WAIT_REQUIRED")
        # Composition time only: the original FULL/file/lock probe of the open owner.
        owner = runtime.core_writer
        self._runtime, self._publication, self._owner = runtime, publication, owner
        self._repository, self._store = publication.repository, publication._store
        self._clock, self._wait_ms = runtime.clock, wait_ms
        if type(self._repository) is not DurableRiskRepository or not self._bound():
            raise ValueError("ADMIN_NATIVE_RISK_OWNER_REQUIRED")

    def _bound(self) -> bool:
        """Identity of every pinned owner, without I/O or a lock the writer may hold."""
        runtime, repository, store = self._runtime, self._publication.repository, self._store
        native = getattr(repository, "_store", None)
        return (
            runtime.clock is self._clock
            and self._owner.clock is self._clock
            and not runtime._closed
            and runtime._core is self._owner
            and not self._owner.closed
            and repository is self._repository
            and self._publication._store is store
            and type(store) is RiskPublicationRepository
            and store.owner is self._owner
            and type(native) is NativeFinancialStore
            and native._writer is self._owner
            and native._source is store
        )

    def _observe(
        self, deadline_ns: int, reader: ReaderConnection, check: Callable[[], None]
    ) -> tuple[RiskState, ...] | None:
        """Runs on the reader thread inside its admitted snapshot."""
        remaining_ns = deadline_ns - self._clock.monotonic_ns()
        if remaining_ns <= 0:
            raise TimeoutError("ADMIN_RISK_READ_EXPIRED")
        repository = self._repository
        lock = repository._publication
        if not lock.acquire(timeout=remaining_ns / NS_PER_S):
            raise TimeoutError("ADMIN_RISK_PUBLICATION_BUSY")
        try:
            # The same pair DurableRiskRepository._capture_published returns, but bounded.
            root, digest = repository._root, repository._digest
        finally:
            lock.release()
        check()
        if self._clock.monotonic_ns() >= deadline_ns:
            raise TimeoutError("ADMIN_RISK_READ_EXPIRED")
        book = root.books.get(RiskBook.LIVE)
        if book is None:
            return None
        AuditLog(reader, self._clock, abort_check=check).verify_new()
        rows = reader.query(_HEAD)
        check()
        if len(rows) != 1:
            return None
        body, stored = rows[0]
        if type(body) is not str or type(stored) is not str:
            return None
        if body_digest(body.encode("ascii")) != stored:
            raise AuditIntegrityError("ADMIN_RISK_PUBLICATION_BYTES_CHANGED")
        if stored != digest:
            return None
        states = tuple(durable_state(state) for state in book.states)
        check()
        return states

    async def states(self) -> tuple[RiskState, ...] | None:
        """One coherent existing LIVE view; None on drift, failure, busy owner or lateness.

        AuditIntegrityError (a damaged audit chain or publication row) propagates.
        """
        wait_ms = self._runtime.journal_timeout_ms
        if type(wait_ms) is not int or wait_ms != self._wait_ms:
            return None
        started = self._clock.monotonic_ns()
        if type(started) is not int or started < 0 or not self._bound():
            return None
        deadline_ns = started + wait_ms * NS_PER_MS
        try:
            states = await self._owner.read_snapshot(
                partial(self._observe, deadline_ns), timeout_ms=wait_ms
            )
        except AuditIntegrityError:
            raise
        except (
            AuditWriteError,
            InvalidCommit,
            StoreError,
            MigrationError,
            WriterClosedError,
            sqlite3.Error,
            OSError,
            TimeoutError,
            ValueError,
        ):
            # Includes the reader's own file/schema-change refusals (ValueError).
            return None
        finished = self._clock.monotonic_ns()
        if (
            states is None
            or type(finished) is not int
            or not started <= finished < deadline_ns
            or not self._bound()
        ):
            return None
        return states
