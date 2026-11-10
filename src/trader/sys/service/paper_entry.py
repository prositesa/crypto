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

from trader.risk.engine import _NATIVE_PAPER_ENTRY_PREPARATION, RiskEngine
from trader.risk.memory_store import InvalidCommit, _model
from trader.risk.paper_prepared import (
    _ENGINE_METADATA_CHECK,
    NativePaperPreparedEntry,
    _configuration_association,
    _prepared_capture,
    _runtime_capture,
    _runtime_storage,
    _surface,
)
from trader.risk.prepared import EntryCommitted
from trader.sys.service.paper_entry_publication import (
    _OWNERS as _PUBLICATIONS,
)
from trader.sys.service.paper_entry_publication import (
    _PUBLICATION_SURFACE,
    NativePaperEntryPublication,
    _publication_owner_type,
)
from trader.sys.service.paper_entry_publication import (
    _RUNTIME as _PUBLICATION_RUNTIME,
)
from trader.sys.service.paper_plans import _ENGINE, _PLAN_OWNED, _original
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_verdict import ApprovedOrderIntent

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from trader.execution.engine import ExecEngine
    from trader.risk.native_paper import NativePaperRiskRepository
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


_OWNERS: weakref.WeakKeyDictionary[NativePaperEntryAdmission, _AdmissionOwner] = (
    weakref.WeakKeyDictionary()
)
_LEASES: weakref.WeakKeyDictionary[NativePaperAdmittedEntry, _AdmissionLease] = (
    weakref.WeakKeyDictionary()
)
_ATTEMPTED: weakref.WeakSet[NativePaperEntryAdmission] = weakref.WeakSet()
_CLOSED: weakref.WeakSet[NativePaperEntryAdmission] = weakref.WeakSet()
_PREPARE = RiskEngine.prepare_paper_entry
_COMMIT = NativePaperEntryPublication.commit_async


class NativePaperAdmittedEntry:
    """An issued original prepared context; detached answer DATA cannot issue it."""

    def __init__(self) -> None:
        raise InvalidCommit("PAPER_ADMISSION_ORIGINAL_CONTEXT_REQUIRED")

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
        _original(engine, _ENGINE)
        if engine._admission is not lease.admission:
            raise InvalidCommit("PAPER_ADMISSION_SAME_ENGINE_REQUIRED")
        if lease.attempted:
            raise InvalidCommit("PAPER_ADMISSION_PUBLICATION_ALREADY_ATTEMPTED")
        # An exception or cancellation can hide a completed FULL. Never retry it
        # under this admission; the original publisher retains physical custody.
        lease.attempted = True
        result = await _COMMIT(
            owner.publication, lease.prepared, engine, record, deadline_ns=deadline_ns
        )
        if type(result) is not EntryCommitted:
            raise InvalidCommit("PAPER_ADMISSION_ORIGINAL_ENTRY_RESULT_REQUIRED")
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
        _ADMISSION_SURFACE.check()
        if (
            NativePaperEntryAdmission is not _ADMISSION_SURFACE.cls
            or type(self) is not NativePaperEntryAdmission
            or self in _ATTEMPTED
        ):
            raise InvalidCommit("PAPER_ADMISSION_ORIGINAL_CONSTRUCTOR_REQUIRED")
        _ATTEMPTED.add(self)
        _PUBLICATION_SURFACE.check()
        if type(publication) is not NativePaperEntryPublication:
            raise InvalidCommit("PAPER_ADMISSION_ORIGINAL_PUBLICATION_REQUIRED")
        published = _PUBLICATIONS.get(publication)
        if published is None:
            raise InvalidCommit("PAPER_ADMISSION_COMPLETED_PUBLICATION_REQUIRED")
        owner_kind = _publication_owner_type()
        if type(published) is not owner_kind:
            raise InvalidCommit("PAPER_ADMISSION_ORIGINAL_PUBLICATION_OWNER_REQUIRED")
        _ENGINE_METADATA_CHECK(_NATIVE_PAPER_ENTRY_PREPARATION, risk)
        current_runtime, metadata, _storage, _clock, _wait, _pins, _publisher, _config = (
            _runtime_capture(published.repository)
        )
        if (
            published.runtime is not runtime
            or current_runtime is not runtime
            or published.risk is not risk
            or published.repository is not risk._repository
            or published.loop is not asyncio.get_running_loop()
            or metadata.started(runtime) is not published.repository
        ):
            raise InvalidCommit("PAPER_ADMISSION_SAME_ORIGINAL_OWNERS_REQUIRED")
        planned = _PLAN_OWNED(published.plans)
        if planned.runtime is not runtime or planned.risk is not risk:
            raise InvalidCommit("PAPER_ADMISSION_SAME_PLAN_OWNER_REQUIRED")
        kind = _owner_type()
        _OWNERS[self] = kind(runtime, risk, publication, published.repository, published.loop)

    @asynccontextmanager
    async def admit(self, intent: TradeIntent) -> AsyncIterator[NativePaperAdmittedEntry]:
        owner = _owner(self)
        async with _PREPARE(owner.risk, intent) as prepared:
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
            kind = _lease_type()
            _ADMITTED_SURFACE.check()
            if NativePaperAdmittedEntry is not _ADMITTED_SURFACE.cls:
                raise InvalidCommit("PAPER_ADMISSION_ORIGINAL_ADMITTED_CLASS_REQUIRED")
            admitted = object.__new__(NativePaperAdmittedEntry)
            _LEASES[admitted] = kind(self, prepared, weakref.ref(task))
            try:
                yield admitted
            finally:
                # The original RiskEngine context, not this DATA view, releases
                # the book admission and retires the real prepared lease.
                _LEASES.pop(admitted, None)

    def close(self) -> None:
        _owner(self)
        _CLOSED.add(self)


def _owner_type() -> type[_AdmissionOwner]:
    if _AdmissionOwner is not _OWNER_SURFACE.cls:
        raise InvalidCommit("PAPER_ADMISSION_ORIGINAL_OWNER_CLASS_REQUIRED")
    _OWNER_SURFACE.check()
    return _AdmissionOwner


def _lease_type() -> type[_AdmissionLease]:
    if _AdmissionLease is not _LEASE_SURFACE.cls:
        raise InvalidCommit("PAPER_ADMISSION_ORIGINAL_LEASE_CLASS_REQUIRED")
    _LEASE_SURFACE.check()
    return _AdmissionLease


def _owner(admission: NativePaperEntryAdmission) -> _AdmissionOwner:
    _ADMISSION_SURFACE.check()
    if (
        NativePaperEntryAdmission is not _ADMISSION_SURFACE.cls
        or type(admission) is not NativePaperEntryAdmission
    ):
        raise InvalidCommit("PAPER_ADMISSION_UNISSUED_OWNER")
    kind = _owner_type()
    owner = _OWNERS.get(admission)
    if type(owner) is not kind or admission in _CLOSED:
        raise InvalidCommit("PAPER_ADMISSION_UNISSUED_OR_CLOSED_OWNER")
    _ENGINE_METADATA_CHECK(_NATIVE_PAPER_ENTRY_PREPARATION, owner.risk)
    runtime, metadata, _storage, _clock, _wait, _pins, _publisher, _config = _runtime_capture(
        owner.repository
    )
    _PUBLICATION_SURFACE.check()
    published_kind = _publication_owner_type()
    published = _PUBLICATIONS.get(owner.publication)
    if (
        type(published) is not published_kind
        or runtime is not owner.runtime
        or published.runtime is not runtime
        or published.risk is not owner.risk
        or published.repository is not owner.repository
        or owner.risk._repository is not owner.repository
        or metadata.started(runtime) is not owner.repository
        or asyncio.get_running_loop() is not owner.loop
        or published.loop is not owner.loop
    ):
        raise InvalidCommit("PAPER_ADMISSION_ORIGINAL_OWNER_CHANGED")
    _PLAN_OWNED(published.plans)
    return owner


def _venue_handoff_owner(admission: NativePaperEntryAdmission) -> _AdmissionOwner:
    """Thread-safe original identity/revocation DATA, never a Task or write grant."""
    _ADMISSION_SURFACE.check()
    if (
        NativePaperEntryAdmission is not _ADMISSION_SURFACE.cls
        or type(admission) is not NativePaperEntryAdmission
    ):
        raise InvalidCommit("PAPER_ADMISSION_UNISSUED_HANDOFF_OWNER")
    kind = _owner_type()
    owner = _OWNERS.get(admission)
    if type(owner) is not kind or admission in _CLOSED:
        raise InvalidCommit("PAPER_ADMISSION_UNISSUED_OR_CLOSED_HANDOFF_OWNER")
    _ENGINE_METADATA_CHECK(_NATIVE_PAPER_ENTRY_PREPARATION, owner.risk)
    storage = _runtime_storage(_PUBLICATION_RUNTIME, owner.runtime)
    repository = _PUBLICATION_RUNTIME.started(owner.runtime)
    store = _PUBLICATION_RUNTIME.store(owner.runtime)
    _configuration_association(_PUBLICATION_RUNTIME, storage, repository, owner.runtime)
    _PUBLICATION_SURFACE.check()
    published_kind = _publication_owner_type()
    published = _PUBLICATIONS.get(owner.publication)
    if (
        type(published) is not published_kind
        or repository is not owner.repository
        or published.runtime is not owner.runtime
        or published.risk is not owner.risk
        or published.repository is not repository
        or owner.risk._repository is not repository
        or store is not storage.get("_store")
        or owner.loop is not storage.get("_loop")
        or published.loop is not owner.loop
    ):
        raise InvalidCommit("PAPER_ADMISSION_ORIGINAL_HANDOFF_OWNER_CHANGED")
    return owner


def _lease(admitted: NativePaperAdmittedEntry) -> _AdmissionLease:
    _ADMITTED_SURFACE.check()
    if (
        NativePaperAdmittedEntry is not _ADMITTED_SURFACE.cls
        or type(admitted) is not NativePaperAdmittedEntry
    ):
        raise InvalidCommit("PAPER_ADMISSION_UNISSUED_CONTEXT")
    kind = _lease_type()
    lease = _LEASES.get(admitted)
    if type(lease) is not kind:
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


_ADMISSION_SURFACE = _surface(NativePaperEntryAdmission, ("__hash__", "__eq__"))
_ADMITTED_SURFACE = _surface(NativePaperAdmittedEntry, ("__hash__", "__eq__"))
_OWNER_SURFACE = _surface(_AdmissionOwner, ("__hash__", "__eq__"))
_LEASE_SURFACE = _surface(_AdmissionLease, ("__hash__", "__eq__"))

# Defining originals precede any consumer binding; this metadata grants nothing.
_PAPER_VENUE_HANDOFF_ORIGINAL = (
    _venue_handoff_owner,
    _venue_handoff_owner.__code__,
    _venue_handoff_owner.__globals__,
)
