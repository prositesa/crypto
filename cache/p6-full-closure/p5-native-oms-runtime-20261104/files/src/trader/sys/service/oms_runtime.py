"""Actual OMS/financial ports over borrowed native owners; no sender or authority.

Close ends this logical component only. Escaped native ports are borrowed and
not revoked; service callers must quiesce before Store teardown. Original native
publication waits/late-commit semantics remain a separate bounded-wait debt.
"""

# ruff: noqa: SLF001 -- Validate actual native binding fields, never replacement metadata.
from __future__ import annotations

from threading import RLock
from typing import TYPE_CHECKING

from trader.execution.oms import OMS, FillTransition, OrderOutcomeTransition, OrderTransition
from trader.risk.durable_repository import (
    DurableRiskRepository,
    NativeFinancialStore,
    native_method_matches,
)
from trader.store.repos.risk_publication import RiskPublicationRepository
from trader.store.runtime import ExecutionStoreRuntime
from trader.store.writer_thread import WriterThread
from trader.sys.service.oms_publication import NativeOmsPublication
from trader.sys.service.risk_wiring import DurableRiskPublication

if TYPE_CHECKING:
    from trader.store.connection import WriterConnection
    from trader_domain.exec_ids import DispatchKey
    from trader_domain.exec_machine import LocalEvidence, OrderEvidence, OrderRecord


class OmsRuntime:
    def __init__(self, store: ExecutionStoreRuntime, financial: DurableRiskPublication) -> None:
        if (
            type(store) is not ExecutionStoreRuntime
            or type(financial) is not DurableRiskPublication
        ):
            raise TypeError("OMS_ACTUAL_OWNERS_REQUIRED")
        budget = store.journal_timeout_ms
        if type(budget) is not int or budget <= 0:
            raise ValueError("OMS_REGISTERED_WAIT_REQUIRED")
        self._lock, self._closed = RLock(), False
        self._store, self._financial, self._clock, self._budget = (
            store,
            financial,
            store.clock,
            budget,
        )
        self._writer, self._journal = store.core_writer, store.journal
        self._repository, self._financial_store = financial.repository, financial._store
        if type(self._repository) is not DurableRiskRepository:
            raise TypeError("OMS_ACTUAL_FINANCIAL_REPOSITORY_REQUIRED")
        self._native = self._repository._store
        if (
            type(self._native) is not NativeFinancialStore
            or type(self._financial_store) is not RiskPublicationRepository
            or self._native._writer is not self._writer
            or self._financial_store.owner is not self._writer
        ):
            raise ValueError("OMS_SAME_FINANCIAL_WRITER_REQUIRED")
        self._oms = OMS(self._journal)
        self._publication = NativeOmsPublication(self._oms, financial)
        self._check()

    def _check(self) -> None:
        if self._closed:
            raise RuntimeError("OMS_RUNTIME_CLOSED")
        if (
            self._store.clock is not self._clock
            or self._writer.clock is not self._clock
            or type(self._store.journal_timeout_ms) is not int
            or self._store.journal_timeout_ms != self._budget
            or self._journal.timeout_ms != self._budget
            or self._journal.owner is not self._writer
            or self._journal.clock is not self._clock
            or self._financial.repository is not self._repository
            or self._financial._store is not self._financial_store
            or self._repository._store is not self._native
            or self._native._source is not self._financial_store
            or self._native._writer is not self._writer
            or self._financial_store.owner is not self._writer
            or self._publication._oms is not self._oms
            or self._publication._repository is not self._repository
            or self._publication._writer is not self._writer
        ):
            raise ValueError("OMS_BORROWED_BINDING_CHANGED")
        methods = (
            (self._writer.call, self._writer, WriterThread.call),
            (self._oms.acknowledge, self._oms, OMS.acknowledge),
            (self._publication.fill, self._publication, NativeOmsPublication.fill),
            (self._publication.outcome, self._publication, NativeOmsPublication.outcome),
        )
        for operation, owner, original in methods:
            if not native_method_matches(operation, owner, original):
                raise ValueError("OMS_ORIGINAL_OPERATION_CHANGED")
        if self._store.core_writer is not self._writer:
            raise ValueError("OMS_CORE_WRITER_CHANGED")

        def verify(_writer: WriterConnection) -> None:
            # No risk publication lock: preserve the existing lock-before-writer ordering.
            self._oms.verify_native_owner()
            self._native._check()

        self._writer.call(verify, wait_timeout_ms=self._budget)

    @property
    def oms(self) -> OMS:
        with self._lock:
            self._check()
            return self._oms

    @property
    def publication(self) -> NativeOmsPublication:
        with self._lock:
            self._check()
            return self._publication

    def acknowledge(
        self, key: DispatchKey, order: OrderRecord, evidence: OrderEvidence
    ) -> OrderTransition:
        with self._lock:
            self._check()
            return self._oms.acknowledge(key, order, evidence)

    def fill(self, key: DispatchKey, order: OrderRecord, evidence: OrderEvidence) -> FillTransition:
        with self._lock:
            self._check()
            return self._publication.fill(key, order, evidence)

    def outcome(
        self, key: DispatchKey, order: OrderRecord, evidence: OrderEvidence | LocalEvidence
    ) -> OrderOutcomeTransition:
        with self._lock:
            self._check()
            return self._publication.outcome(key, order, evidence)

    def close(self) -> None:
        with self._lock:
            self._closed = True  # Neither borrowed writer nor financial owner is closed.
