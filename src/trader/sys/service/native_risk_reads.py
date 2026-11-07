"""E17 detached LIVE risk states of the service's actual FULL financial publisher.

This observes an existing owner; it creates no state, working limit or admission and
writes nothing. One read is ONE Store snapshot on the core writer's own ReaderThread
(AdminReadRepository.financial_head): off the event loop, one admitted snapshot at a time,
cancelled at its deadline. Inside it the publication lock is waited for at most the
remaining registered wait (never an unbounded acquire), the published root and its digest
are copied and the lock is released at once; the same mode=ro snapshot then verifies the
audit chain and requires the newest risk_publication row to hold exactly that digest.
No writer job is queued by a read, and no SQL or SQLite error leaves the Store package.
"""

# ruff: noqa: SLF001 -- Composition pins the existing native publication, its lock and writer.
from __future__ import annotations

from functools import partial
from typing import TYPE_CHECKING

from trader.risk.durable_repository import DurableRiskRepository, NativeFinancialStore
from trader.risk.durable_state import durable_state
from trader.risk.memory_store import InvalidCommit
from trader.store.audit_db import AuditIntegrityError
from trader.store.errors import StoreError
from trader.store.repos.admin import AdminReadRepository
from trader.store.repos.risk_publication import RiskPublicationRepository
from trader.store.runtime import ExecutionStoreRuntime
from trader.store.writer_thread import WriterClosedError
from trader.sys.service.risk_wiring import DurableRiskPublication
from trader_domain.clock import NS_PER_MS, NS_PER_S
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_ports import AuditWriteError

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader_domain.risk_state import RiskState

type _Captured = tuple[tuple[RiskState, ...] | None, str]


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
        self._reads = AdminReadRepository(owner, timeout_ms=wait_ms)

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

    def _capture(self, deadline_ns: int, check: Callable[[], None]) -> _Captured:
        """Runs on the reader thread inside its admitted snapshot, before the head row read."""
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
        states = None if book is None else tuple(durable_state(state) for state in book.states)
        return states, digest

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
            (current, digest), head = await self._reads.financial_head(
                partial(self._capture, deadline_ns)
            )
        except AuditIntegrityError:
            raise
        except (
            AuditWriteError,
            InvalidCommit,
            StoreError,
            WriterClosedError,
            OSError,
            TimeoutError,
            ValueError,
        ):
            # ValueError includes AdminReadError and the reader's file/schema refusals.
            return None
        finished = self._clock.monotonic_ns()
        if (
            current is None
            or head is None
            or head != digest
            or type(finished) is not int
            or not started <= finished < deadline_ns
            or not self._bound()
        ):
            return None
        return current
