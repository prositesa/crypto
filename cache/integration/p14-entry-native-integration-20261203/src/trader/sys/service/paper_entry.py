"""Original PAPER admission leases for the async native ENTRY publication.

The admission retains the RiskEngine's real context on its original Task. It
does not evaluate another decision or implement a journal, TX2 or settlement.
Those ports belong to the concrete PAPER order actor.
"""

from __future__ import annotations

# ruff: noqa: SLF001 -- Original native owner completions, never structural grants.
import asyncio
import weakref
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING

from trader.risk.memory_store import InvalidCommit, _model
from trader.risk.paper_prepared import NativePaperPreparedEntry, _prepared_capture
from trader.risk.prepared import EntryCommitted
from trader.sys.service.paper_entry_used import current_entry_used
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_verdict import ApprovedOrderIntent

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from trader.execution.engine import ExecEngine
    from trader.risk.engine import RiskEngine
    from trader.risk.native_paper import NativePaperRiskRepository
    from trader.sys.service.paper_entry_publication import NativePaperEntryPublication
    from trader.sys.service.paper_entry_used import EntryUsedCompletion
    from trader.sys.service.paper_runtime import NativePaperRuntime
    from trader_domain.exec_journal import DispatchRecord
    from trader_domain.risk_intent import TradeIntent


@dataclass(frozen=True, slots=True)
class _AdmissionOwner:
    runtime: NativePaperRuntime
    risk: RiskEngine
    publication: NativePaperEntryPublication
    repository: NativePaperRiskRepository
    loop: asyncio.AbstractEventLoop


@dataclass(slots=True)
class _AdmissionLease:
    admission: NativePaperEntryAdmission
    prepared: NativePaperPreparedEntry
    task: weakref.ReferenceType[asyncio.Task[object]]
    attempted: bool = False


class NativePaperAdmittedEntry:
    """An issued original prepared context; detached answer DATA cannot issue it."""

    def __init__(self, lease: _AdmissionLease) -> None:
        self._lease: _AdmissionLease | None = lease
        self._completion: EntryUsedCompletion | None = None

    @property
    def completion(self) -> EntryUsedCompletion | None:
        """Immutable returned ENTRY DATA; valid after the admission view retires."""
        return self._completion

    @property
    def approval(self) -> ApprovedOrderIntent | None:
        lease = _lease(self)
        approval = _prepared_capture(lease.prepared).known.answer.approval
        return None if approval is None else _model(ApprovedOrderIntent, approval)

    @property
    def refusal(self) -> RiskCode | None:
        lease = _lease(self)
        answer = _prepared_capture(lease.prepared).known.answer
        if answer.approval is not None:
            return None
        reasons = answer.verdict.reason_codes
        return reasons[0] if reasons else RiskCode.CALC_FAILURE

    def commit(self, record: DispatchRecord) -> RiskCode | None:
        """Never send the native FULL operation through the legacy sync port."""
        del record
        _lease(self)
        raise InvalidCommit("PAPER_ADMISSION_ASYNC_MACHINE_REQUIRED")

    async def commit_async(
        self, engine: ExecEngine, record: DispatchRecord, *, deadline_ns: int
    ) -> RiskCode | None:
        lease = _lease(self)
        owner = _owner(lease.admission)
        if engine._admission is not lease.admission:
            raise InvalidCommit("PAPER_ADMISSION_SAME_ENGINE_REQUIRED")
        if lease.attempted:
            raise InvalidCommit("PAPER_ADMISSION_PUBLICATION_ALREADY_ATTEMPTED")
        # An exception or cancellation can hide a completed FULL. Never retry it
        # under this admission; the original publisher retains physical custody.
        lease.attempted = True
        result = await owner.publication.commit_async(
            lease.prepared, engine, record, deadline_ns=deadline_ns
        )
        if type(result) is not EntryCommitted:
            raise InvalidCommit("PAPER_ADMISSION_ORIGINAL_ENTRY_RESULT_REQUIRED")
        self._completion = current_entry_used()
        return None


class NativePaperEntryAdmission:
    """One actual Runtime/Risk/publication association, with no readiness flag."""

    def __init__(
        self,
        *,
        runtime: NativePaperRuntime,
        risk: RiskEngine,
        publication: NativePaperEntryPublication,
    ) -> None:
        published = publication._owner
        repository = runtime.require_started_repository()
        runtime.require_configuration_store()
        if (
            published.runtime is not runtime
            or published.risk is not risk
            or published.repository is not repository
            or risk._repository is not repository
            or published.loop is not asyncio.get_running_loop()
        ):
            raise InvalidCommit("PAPER_ADMISSION_SAME_ORIGINAL_OWNERS_REQUIRED")
        self._owner = _AdmissionOwner(runtime, risk, publication, repository, published.loop)
        self._closed = False

    @asynccontextmanager
    async def admit(self, intent: TradeIntent) -> AsyncIterator[NativePaperAdmittedEntry]:
        owner = _owner(self)
        async with owner.risk.prepare_paper_entry(intent) as prepared:
            _owner(self)
            capture = _prepared_capture(prepared)
            capture.check(current=True)
            if (
                capture.engine is not owner.risk
                or capture.repository is not owner.repository
                or capture.runtime is not owner.runtime
            ):
                raise InvalidCommit("PAPER_ADMISSION_SAME_PREPARED_CONTEXT_REQUIRED")
            task = asyncio.current_task()
            if task is None:
                raise InvalidCommit("PAPER_ADMISSION_ORIGINAL_TASK_REQUIRED")
            admitted = NativePaperAdmittedEntry(_AdmissionLease(self, prepared, weakref.ref(task)))
            try:
                yield admitted
            finally:
                # The original RiskEngine context, not this DATA view, releases
                # the book admission and retires the real prepared lease.
                admitted._lease = None

    def close(self) -> None:
        _owner(self)
        self._closed = True


def _owner(admission: NativePaperEntryAdmission) -> _AdmissionOwner:
    if admission._closed:
        raise InvalidCommit("PAPER_ADMISSION_UNISSUED_OR_CLOSED_OWNER")
    owner = _venue_handoff_owner(admission)
    if asyncio.get_running_loop() is not owner.loop:
        raise InvalidCommit("PAPER_ADMISSION_ORIGINAL_OWNER_CHANGED")
    return owner


def _venue_handoff_owner(admission: NativePaperEntryAdmission) -> _AdmissionOwner:
    """Thread-safe resource lifetime and the actual published configuration."""
    owner = admission._owner
    if admission._closed:
        raise InvalidCommit("PAPER_ADMISSION_UNISSUED_OR_CLOSED_HANDOFF_OWNER")
    if owner.runtime.require_started_repository() is not owner.repository:
        raise InvalidCommit("PAPER_ADMISSION_ORIGINAL_HANDOFF_OWNER_CHANGED")
    owner.runtime.require_configuration_store()
    return owner


def _lease(admitted: NativePaperAdmittedEntry) -> _AdmissionLease:
    lease = admitted._lease
    if lease is None:
        raise InvalidCommit("PAPER_ADMISSION_UNISSUED_OR_RETIRED_CONTEXT")
    owner = _owner(lease.admission)
    capture = _prepared_capture(lease.prepared)
    capture.check(current=True)
    if (
        asyncio.current_task() is not lease.task()
        or capture.engine is not owner.risk
        or capture.repository is not owner.repository
        or capture.runtime is not owner.runtime
    ):
        raise InvalidCommit("PAPER_ADMISSION_PREPARED_CUSTODY_CHANGED")
    return lease


# SHIM-UNTIL-S17: PaperVenue still consumes this forwarding shape.
