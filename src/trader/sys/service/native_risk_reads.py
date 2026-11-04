"""E17 detached LIVE state from the service's actual FULL financial publisher.

This observes an existing owner; it creates no state, working limit or admission.
The original registered wait bounds all synchronous Store observations together.
"""

# ruff: noqa: SLF001 -- Composition pins the existing native publication and writer.
from trader.risk.durable_repository import DurableRiskRepository, NativeFinancialStore
from trader.risk.memory_store import InvalidCommit
from trader.store.audit_db import AuditIntegrityError
from trader.store.errors import StoreError
from trader.store.migrate import MigrationError
from trader.store.repos.risk_publication import RiskPublicationRepository
from trader.store.runtime import ExecutionStoreRuntime
from trader.store.writer_thread import WriterClosedError
from trader.sys.service.risk_wiring import DurableRiskPublication
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_ports import AuditWriteError
from trader_domain.risk_state import RiskState

_NS_PER_MS = 1_000_000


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
        owner = runtime.core_writer
        repository, store = publication.repository, publication._store
        if (
            type(repository) is not DurableRiskRepository
            or type(store) is not RiskPublicationRepository
            or store.owner is not owner
            or type(repository._store) is not NativeFinancialStore
            or repository._store._writer is not owner
            or repository._store._source is not store
            or owner.clock is not runtime.clock
        ):
            raise ValueError("ADMIN_NATIVE_RISK_OWNER_REQUIRED")
        self._runtime, self._publication = runtime, publication
        self._owner, self._repository, self._store = owner, repository, store
        self._clock = runtime.clock
        self._wait_ms = wait_ms

    def states(self) -> tuple[RiskState, ...] | None:
        """One coherent existing LIVE view; unavailable on drift, failure or lateness."""
        started = self._clock.monotonic_ns()
        if (
            type(self._runtime.journal_timeout_ms) is not int
            or self._runtime.journal_timeout_ms != self._wait_ms
            or type(started) is not int
            or started < 0
        ):
            return None
        deadline = started + self._wait_ms * _NS_PER_MS
        try:
            if (
                self._runtime.clock is not self._clock
                or self._owner.clock is not self._clock
                or self._runtime.core_writer is not self._owner
                or self._publication.repository is not self._repository
                or self._publication._store is not self._store
                or self._store.owner is not self._owner
                or self._repository._store._writer is not self._owner
                or self._repository._store._source is not self._store
            ):
                return None
            digest = self._repository.financial_digest()
            snapshot = self._repository.read(RiskBook.LIVE)
            now = self._clock.monotonic_ns()
            if type(now) is not int or not started <= now < deadline:
                return None
            remaining_ms = (deadline - now) // _NS_PER_MS
            if (
                remaining_ms <= 0
                or snapshot is None
                or self._repository.financial_digest() != digest
                or self._store.observe_head(timeout_ms=remaining_ms) != digest
                or self._repository.financial_digest() != digest
            ):
                return None
            finished = self._clock.monotonic_ns()
        except (
            AuditWriteError,
            InvalidCommit,
            AuditIntegrityError,
            StoreError,
            MigrationError,
            WriterClosedError,
            OSError,
            TimeoutError,
        ):
            return None
        else:
            return (
                snapshot.states if type(finished) is int and now <= finished <= deadline else None
            )
