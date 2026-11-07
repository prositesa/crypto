"""Actual entry admission for ExecEngine; original task/thread/book lease stays intact.

TX1 and native checks remain synchronous and may block; this bridge does not solve
whole-Engine finite waits. It sends nothing and grants no exchange/LIVE authority.
"""

# ruff: noqa: SLF001 -- Exact existing native owner pins, never a replacement lease.
from __future__ import annotations

from contextlib import asynccontextmanager
from typing import TYPE_CHECKING

from trader.execution.engine import AdmittedEntry, EntryAdmission
from trader.risk.durable_repository import DurableRiskRepository, native_method_matches
from trader.risk.engine import RiskEngine
from trader.risk.memory_store import CashBudgetRejected, InvalidCommit
from trader.risk.prepared import EntryCommitted, PreparedEntry
from trader.store.runtime import ExecutionStoreRuntime
from trader.store.writer_thread import WriterThread
from trader.sys.service.entry_publication import NativeEntryPublication
from trader_domain.risk_codes import RiskCode

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from trader_domain.exec_journal import DispatchRecord
    from trader_domain.exec_machine import OrderRecord
    from trader_domain.risk_intent import TradeIntent
    from trader_domain.risk_verdict import ApprovedOrderIntent

_ORIGINAL_PREPARE = RiskEngine.prepare_entry
_ORIGINAL_COMMIT = NativeEntryPublication.commit


class NativeAdmittedEntry(AdmittedEntry):
    def __init__(self, owner: NativeEntryAdmission, prepared: PreparedEntry) -> None:
        if type(owner) is not NativeEntryAdmission or type(prepared) is not PreparedEntry:
            raise InvalidCommit("ACTUAL_NATIVE_PREPARED_ENTRY_REQUIRED")
        self._owner, self._prepared = owner, prepared
        self._closed = self._attempted = False
        self._failure: RiskCode | None = None

    def _check(self) -> None:
        self._owner._check()
        if self._closed:
            raise InvalidCommit("ENTRY_ADMISSION_CONTEXT_CLOSED")
        self._prepared._check(self._owner._repository)

    @property
    def approval(self) -> ApprovedOrderIntent | None:
        self._check()
        return self._prepared.answer.approval if self._failure is None else None

    @property
    def refusal(self) -> RiskCode | None:
        self._check()
        if self._failure is not None:
            return self._failure
        answer = self._prepared.answer
        if answer.approval is not None:
            return None
        codes = answer.verdict.reason_codes
        return codes[0] if codes else RiskCode.CALC_FAILURE

    def _publish(
        self, record: DispatchRecord | None, order: OrderRecord | None = None
    ) -> RiskCode | None:
        self._check()
        if self._attempted:
            raise InvalidCommit("ENTRY_ADMISSION_ALREADY_ATTEMPTED")
        self._attempted = True  # An exception is not permission to repeat an unknown commit.
        result = self._owner._commit(self._prepared, record, order)
        if isinstance(result, EntryCommitted):
            return None
        reason = result.reason if isinstance(result, CashBudgetRejected) else None
        self._failure = reason if isinstance(reason, RiskCode) else RiskCode.CALC_FAILURE
        return self._failure

    def commit(self, record: DispatchRecord) -> RiskCode | None:
        return self._publish(record)

    def commit_order(self, record: DispatchRecord, order: OrderRecord | None) -> RiskCode | None:
        """The same actual task/thread/book lease; snapshot DATA adds no authority."""
        return self._publish(record, order)


class NativeEntryAdmission(EntryAdmission):
    def __init__(
        self, store: ExecutionStoreRuntime, engine: RiskEngine, publication: NativeEntryPublication
    ) -> None:
        if (
            type(store) is not ExecutionStoreRuntime
            or type(engine) is not RiskEngine
            or type(publication) is not NativeEntryPublication
        ):
            raise InvalidCommit("ACTUAL_ENTRY_ADMISSION_OWNERS_REQUIRED")
        self._store, self._engine, self._publication = store, engine, publication
        self._repository, self._writer, self._clock = (
            publication._repository,
            publication._writer,
            store.clock,
        )
        self._prepare, self._commit = engine.prepare_entry, publication.commit
        self._closed = False
        self._check()

    def _check(self) -> None:
        if (
            self._closed
            or self._store._closed
            or type(self._repository) is not DurableRiskRepository
            or type(self._writer) is not WriterThread
            or self._writer._closed
            or self._store._core is not self._writer
            or self._store.clock is not self._clock
            or self._writer.clock is not self._clock
            or self._engine._repository is not self._repository
            or self._publication._engine is not self._engine
            or self._publication._repository is not self._repository
            or self._publication._writer is not self._writer
            or self._publication._intents.owner is not self._writer
            or self._repository._store._writer is not self._writer
            or not native_method_matches(self._prepare, self._engine, _ORIGINAL_PREPARE)
            or not native_method_matches(self._commit, self._publication, _ORIGINAL_COMMIT)
        ):
            raise InvalidCommit("ENTRY_ADMISSION_CLOSED_OR_OWNER_CHANGED")

    @asynccontextmanager
    async def admit(self, intent: TradeIntent) -> AsyncIterator[NativeAdmittedEntry]:
        self._check()
        async with self._prepare(intent) as prepared:
            admitted = NativeAdmittedEntry(self, prepared)
            try:
                if admitted.approval is None:
                    admitted._publish(None)  # Original refusal audit; never a dispatch row.
                yield admitted
            finally:
                admitted._closed = True  # Original context retires the real prepared lease.

    def close(self) -> None:
        """Stop exposure/publication; active leases retire only as their contexts exit."""
        self._closed = True
