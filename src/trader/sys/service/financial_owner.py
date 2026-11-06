"""SAME Store/publisher facade; original native financial policy/seals unchanged.

Borrowed Store lives until release_ready; retained cleanup awaits quiesce.
Deadlines are trusted DATA. Engine/shim/Stack binding, recovery and reap are OPEN.
"""

# ruff: noqa: SLF001 -- Pin actual native borrowed owners without synchronous writer I/O.
from __future__ import annotations

from typing import TYPE_CHECKING

from trader.config.keys import REGISTERED_KEYS
from trader.config.settings import Settings
from trader.execution.oms import FillTransition, OrderOutcomeTransition
from trader.risk.durable_repository import (
    DurableRiskRepository,
    NativeFinancialStore,
    native_method_matches,
)
from trader.store.repos.risk_publication import RiskPublicationRepository
from trader.store.runtime import ExecutionStoreRuntime
from trader.store.writer_thread import WriterThread
from trader.sys.service.oms_publication import NativeOmsPublication
from trader.sys.service.retained_job import RetainedJob
from trader.sys.service.risk_wiring import DurableRiskPublication

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader_domain.exec_ids import DispatchKey
    from trader_domain.exec_machine import LocalEvidence, OrderEvidence, OrderRecord

type FinancialResult = FillTransition | OrderOutcomeTransition
_ORIGINAL = (NativeOmsPublication.fill, NativeOmsPublication.outcome)


class FinancialOwner:
    def __init__(
        self,
        settings: Settings,
        store: ExecutionStoreRuntime,
        financial: DurableRiskPublication,
        publication: NativeOmsPublication,
    ) -> None:
        if (
            type(settings) is not Settings
            or type(store) is not ExecutionStoreRuntime
            or type(financial) is not DurableRiskPublication
            or type(publication) is not NativeOmsPublication
        ):
            raise TypeError("ACTUAL_FINANCIAL_OWNERS_REQUIRED")
        keys = tuple(key for key in REGISTERED_KEYS if key.name == "exec.report_wait_ms")
        if len(keys) != 1:
            raise ValueError("FINANCIAL_REPORT_WAIT_NOT_REGISTERED")
        wait = settings.get(keys[0])
        if type(wait) is not int or wait <= 0:
            raise ValueError("FINANCIAL_REGISTERED_REPORT_WAIT_REQUIRED")
        self._settings, self._key, self._wait_ms = settings, keys[0], wait
        self._store, self._financial, self._publication = store, financial, publication
        self._writer, self._repository, self._clock = (
            publication._writer,
            financial.repository,
            store.clock,
        )
        self._financial_store, self._native_store = financial._store, self._repository._store
        self._operations = (publication.fill, publication.outcome)
        self._jobs = RetainedJob[FinancialResult](self._clock, wait_ms=wait)
        self._check()

    def _check(self) -> None:
        wait = self._settings.get(self._key)
        if (
            type(wait) is not int
            or wait != self._wait_ms
            or type(self._jobs) is not RetainedJob
            or self._jobs._clock is not self._clock
            or type(self._jobs._wait_ms) is not int
            or self._jobs._wait_ms != self._wait_ms
            or type(self._writer) is not WriterThread
            or self._store._closed
            or self._writer._closed
            or self._store._core is not self._writer
            or self._store.clock is not self._clock
            or self._writer.clock is not self._clock
            or type(self._repository) is not DurableRiskRepository
            or type(self._native_store) is not NativeFinancialStore
            or type(self._financial_store) is not RiskPublicationRepository
            or self._financial.repository is not self._repository
            or self._financial._store is not self._financial_store
            or self._repository._store is not self._native_store
            or self._native_store._source is not self._financial_store
            or self._repository._store._writer is not self._writer
            or self._financial._store.owner is not self._writer
            or self._publication._writer is not self._writer
            or self._publication._repository is not self._repository
        ):
            raise ValueError("FINANCIAL_BORROWED_BINDING_CHANGED")
        for current, original in zip(self._operations, _ORIGINAL, strict=True):
            if not native_method_matches(current, self._publication, original):
                raise ValueError("FINANCIAL_ORIGINAL_OPERATION_CHANGED")

    def _invoke(self, operation: Callable[[], FinancialResult]) -> FinancialResult:
        self._check()
        return operation()  # Original complete native lock→writer→root publication.

    async def fill(
        self, key: DispatchKey, order: OrderRecord, evidence: OrderEvidence, *, deadline_ns: int
    ) -> FillTransition:
        self._check()
        self._jobs.start(
            lambda: self._invoke(lambda: self._operations[0](key, order, evidence)),
            deadline_ns=deadline_ns,
        )
        result = await self._jobs.collect(deadline_ns=deadline_ns)
        if not isinstance(result, FillTransition):
            raise TypeError("FINANCIAL_FILL_COMPLETION_UNAVAILABLE")
        return result

    async def outcome(
        self,
        key: DispatchKey,
        order: OrderRecord,
        evidence: OrderEvidence | LocalEvidence,
        *,
        deadline_ns: int,
    ) -> OrderOutcomeTransition:
        self._check()
        self._jobs.start(
            lambda: self._invoke(lambda: self._operations[1](key, order, evidence)),
            deadline_ns=deadline_ns,
        )
        result = await self._jobs.collect(deadline_ns=deadline_ns)
        if not isinstance(result, OrderOutcomeTransition):
            raise TypeError("FINANCIAL_OUTCOME_COMPLETION_UNAVAILABLE")
        return result

    async def close(self, *, deadline_ns: int) -> FinancialResult | None:
        return await self._jobs.close(deadline_ns=deadline_ns)

    async def quiesce(self) -> FinancialResult | None:
        """For a retained before-disposal task; does not authenticate an Engine lease."""
        return await self._jobs.quiesce()

    async def reap(self) -> None:
        """Retain native cleanup and physically join the exact owned job pool."""
        await self._jobs.reap()

    @property
    def physical_reaped(self) -> bool:
        return self._jobs.physical_reaped

    @property
    def pending(self) -> bool:
        return self._jobs.pending

    @property
    def uncollected(self) -> bool:
        return self._jobs.uncollected

    @property
    def last_error(self) -> str | None:
        return self._jobs.last_error

    @property
    def release_ready(self) -> bool:
        return self._jobs.release_ready
