"""Retained-known PAPER ENTRY receiver over the original native FULL owner.

This receiver does not implement admission, a journal, TX2, O2 or an Engine
actor. Those concrete producers must supply the actual prepared lease and final
Engine stage. No structural machine port or returned DATA supplies permission.
"""

from __future__ import annotations

# ruff: noqa: SLF001 -- Closed original PAPER owner/lease metadata, no donated ports.
import asyncio
from dataclasses import dataclass
from typing import TYPE_CHECKING

from trader.risk.memory_store import InvalidCommit
from trader.risk.native_paper import NativePaperRiskRepository
from trader.risk.paper_prepared import (
    NativePaperPreparedEntry,
    _claim_native_paper_entry,
    _prepared_capture,
)
from trader.sys.service.paper_entry_used import record_entry_used
from trader.sys.service.paper_plans import NativePaperPlans, _take_native_paper_entry_stage

if TYPE_CHECKING:
    from trader.execution.engine import ExecEngine
    from trader.risk.engine import RiskEngine
    from trader.risk.prepared import EntryCommitted
    from trader.sys.service.paper_entry_used import EntryUsedReceiver
    from trader.sys.service.paper_runtime import NativePaperRuntime
    from trader_domain.exec_journal import DispatchRecord


@dataclass(frozen=True, slots=True)
class _PublicationOwner:
    runtime: NativePaperRuntime
    risk: RiskEngine
    plans: NativePaperPlans
    repository: NativePaperRiskRepository
    loop: asyncio.AbstractEventLoop


class NativePaperEntryPublication:
    """One completed actual Runtime/Risk/plan association, never a machine grant."""

    def __init__(
        self,
        *,
        runtime: NativePaperRuntime,
        risk: RiskEngine,
        plans: NativePaperPlans,
        entry_used_receiver: EntryUsedReceiver[object] | None = None,
    ) -> None:
        owner = plans._owned()
        repository = runtime.require_started_repository()
        runtime.require_configuration_store()
        if (
            type(repository) is not NativePaperRiskRepository
            or owner.runtime is not runtime
            or owner.repository is not repository
            or owner.risk is not risk
            or risk._repository is not repository
        ):
            raise InvalidCommit("PAPER_ENTRY_ACTUAL_OWNER_ASSOCIATION_REQUIRED")
        self._owner = _PublicationOwner(
            runtime, risk, plans, repository, asyncio.get_running_loop()
        )
        self._entry_used_receiver = entry_used_receiver

    async def commit_async(
        self,
        prepared: NativePaperPreparedEntry,
        engine: ExecEngine,
        record: DispatchRecord,
        *,
        deadline_ns: int,
    ) -> EntryCommitted:
        owner = self._owner
        if (
            asyncio.get_running_loop() is not owner.loop
            or owner.runtime.require_started_repository() is not owner.repository
        ):
            raise InvalidCommit("PAPER_ENTRY_CURRENT_PUBLICATION_OWNER_CHANGED")
        owner.runtime.require_configuration_store()
        capture = _prepared_capture(prepared)
        capture.check(current=True)
        approval = capture.known.answer.approval
        if approval is None:
            raise InvalidCommit("PAPER_ENTRY_RETAINED_APPROVAL_REQUIRED")
        stage = _take_native_paper_entry_stage(
            owner.plans, engine, approval, record, deadline_ns=deadline_ns
        )
        loan = _claim_native_paper_entry(prepared, stage)
        if loan.capture.repository is not owner.repository or loan.capture.engine is not owner.risk:
            raise InvalidCommit("PAPER_ENTRY_PREPARATION_PUBLICATION_OWNER_CHANGED")
        # The repository verifies actual original Store return +FULL registry,
        # accounts the financial root and consumes the one-use receipt itself.
        origin_json, original_deadline = loan.data.origin, loan.deadline_ns
        result = await owner.repository.commit_entry_async(loan)
        if self._entry_used_receiver is not None:
            # The loan is now retired. Use only its captured immutable origin
            # and the SAME actual committed return, never the prepared getters.
            record_entry_used(origin_json, result, deadline_ns=original_deadline)
        return result
