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
from trader_domain.risk_intent import NEW_TRADE_ACTIONS, TradeIntent

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from trader.execution.intake import EntryRefusalFence
    from trader.sys.service.runtime_inputs import RuntimeInputs
    from trader_domain.exec_journal import DispatchRecord
    from trader_domain.exec_machine import OrderRecord
    from trader_domain.risk_verdict import ApprovedOrderIntent

_ORIGINAL_PREPARE = RiskEngine.prepare_entry
_ORIGINAL_COMMIT = NativeEntryPublication.commit


class _NativeStartupFence:
    """Same real RuntimeInputs owner, with no readiness value or grant operation."""

    def __init__(self, admission: NativeEntryAdmission, owner: RuntimeInputs) -> None:
        from trader.sys.service.runtime_inputs import RuntimeInputs  # noqa: PLC0415 -- Exact same-layer producer; avoid its construction import cycle.

        if (
            type(owner) is not RuntimeInputs
            or owner.store is not admission._store
            or owner.risk is not admission._engine
            or owner.financial.repository is not admission._repository
            or owner.store.clock is not admission._clock
        ):
            raise InvalidCommit("ENTRY_STARTUP_NATIVE_OWNER_REQUIRED")
        self._admission, self._owner = admission, owner
        self._require = owner.require_entry
        self._risk, self._financial = owner.risk, owner.financial
        self._store, self._clock = owner.store, owner.store.clock
        self._bundle, self._source, self._hub = owner.bundle, owner.source, owner.hub
        self._settings = owner.settings

    def check(self, intent: TradeIntent) -> None:
        if type(intent) is not TradeIntent:
            raise TypeError("ACTUAL_ENTRY_INTENT_REQUIRED")
        if intent.action not in NEW_TRADE_ACTIONS:
            return
        from trader.sys.service.runtime_inputs import RuntimeInputs  # noqa: PLC0415 -- Original same native producer method, not a supplied callback.

        owner = self._owner
        if (
            owner.store is not self._store
            or owner.risk is not self._risk
            or owner.financial is not self._financial
            or owner.store.clock is not self._clock
            or owner.bundle is not self._bundle
            or owner.bundle.financial is not self._financial
            or owner.source is not self._source
            or owner.hub is not self._hub
            or owner.settings is not self._settings
            or self._admission._entry_fence is not self
            or self._admission._store is not self._store
            or self._admission._engine is not self._risk
            or self._admission._repository is not self._financial.repository
            or not native_method_matches(self._require, owner, RuntimeInputs.require_entry)
            or not native_method_matches(owner.require_entry, owner, RuntimeInputs.require_entry)
        ):
            raise InvalidCommit("ENTRY_STARTUP_NATIVE_OWNER_CHANGED")
        self._require(intent)  # Refusal only; original Risk and native commit still decide.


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
        if self._owner._entry_fence is not None:
            self._owner._check_startup(self._prepared.intent)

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
        self._entry_fence: _NativeStartupFence | None = None
        self._owned_entry_fence: _NativeStartupFence | None = None
        self._check()

    def bind_startup(self, owner: RuntimeInputs) -> None:
        """Bind the actual service startup owner once, before native entry exposure."""
        self._check()
        if self._entry_fence is not None:
            raise InvalidCommit("ENTRY_STARTUP_FENCE_ALREADY_BOUND")
        fence = _NativeStartupFence(self, owner)
        self._entry_fence = self._owned_entry_fence = fence

    @property
    def entry_fence(self) -> EntryRefusalFence:
        self._check()
        if self._entry_fence is None:
            raise InvalidCommit("ENTRY_STARTUP_FENCE_NOT_BOUND")
        return self._entry_fence

    def _check_startup(self, intent: TradeIntent) -> None:
        if self._entry_fence is not None:
            self._entry_fence.check(intent)

    def _check(self) -> None:
        if (
            self._closed
            or self._entry_fence is not self._owned_entry_fence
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
        self._check_startup(intent)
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
