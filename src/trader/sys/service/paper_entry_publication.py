"""Retained-known PAPER ENTRY receiver over the original native FULL owner.

This receiver does not implement admission, a journal, TX2, O2 or an Engine
actor. Those concrete producers must supply the actual prepared lease and final
Engine stage. No structural machine port or returned DATA supplies permission.
"""

from __future__ import annotations

# ruff: noqa: SLF001 -- Closed original PAPER owner/lease metadata, no donated ports.
import asyncio
import weakref
from dataclasses import dataclass
from typing import TYPE_CHECKING

from trader.risk.engine import _NATIVE_PAPER_ENTRY_PREPARATION, RiskEngine
from trader.risk.memory_store import InvalidCommit
from trader.risk.native_paper import NativePaperRiskRepository
from trader.risk.paper_prepared import (
    _ENGINE_METADATA_CHECK,
    _ENTRY_PLAN_METADATA_CHECK,
    NativePaperPreparedEntry,
    _claim_native_paper_entry,
    _EngineMetadata,
    _entry_plan_metadata,
    _prepared_capture,
    _runtime_storage,
    _RuntimeMetadata,
    _surface,
)
from trader.sys.service.paper_plans import _PLAN_OWNED, NativePaperPlans
from trader.sys.service.paper_runtime import (
    _NATIVE_PAPER_PREPARATION_METADATA,
    NativePaperRuntime,
)

if TYPE_CHECKING:
    from trader.execution.engine import ExecEngine
    from trader.risk.prepared import EntryCommitted
    from trader_domain.exec_journal import DispatchRecord


# Defining completions FIRST, before reading fields or binding any getter.
if type(_NATIVE_PAPER_PREPARATION_METADATA) is not _RuntimeMetadata:
    raise InvalidCommit("PAPER_ENTRY_ORIGINAL_RUNTIME_METADATA_REQUIRED")
_RuntimeMetadata.check(_NATIVE_PAPER_PREPARATION_METADATA)
_RUNTIME = _NATIVE_PAPER_PREPARATION_METADATA
if type(_NATIVE_PAPER_ENTRY_PREPARATION) is not _EngineMetadata:
    raise InvalidCommit("PAPER_ENTRY_ORIGINAL_RISK_METADATA_REQUIRED")


@dataclass(frozen=True, slots=True)
class _PublicationOwner:
    runtime: NativePaperRuntime
    risk: RiskEngine
    plans: NativePaperPlans
    repository: NativePaperRiskRepository
    loop: asyncio.AbstractEventLoop


_OWNERS: weakref.WeakKeyDictionary[NativePaperEntryPublication, _PublicationOwner] = (
    weakref.WeakKeyDictionary()
)
_ATTEMPTED: weakref.WeakSet[NativePaperEntryPublication] = weakref.WeakSet()


class NativePaperEntryPublication:
    """One completed actual Runtime/Risk/plan association, never a machine grant."""

    def __init__(
        self, *, runtime: NativePaperRuntime, risk: RiskEngine, plans: NativePaperPlans
    ) -> None:
        _PUBLICATION_SURFACE.check()
        if type(self) is not NativePaperEntryPublication or self in _ATTEMPTED:
            raise InvalidCommit("PAPER_ENTRY_ORIGINAL_PUBLICATION_CONSTRUCTOR_REQUIRED")
        _ATTEMPTED.add(self)
        _RuntimeMetadata.check(_RUNTIME)
        _runtime_storage(_RUNTIME, runtime)
        _ENGINE_METADATA_CHECK(_NATIVE_PAPER_ENTRY_PREPARATION, risk)
        metadata = _entry_plan_metadata()
        _ENTRY_PLAN_METADATA_CHECK(metadata)
        owner = _PLAN_OWNED(plans)
        repository = _RUNTIME.started(runtime)
        _RUNTIME.store(runtime)
        if (
            type(repository) is not NativePaperRiskRepository
            or owner.runtime is not runtime
            or owner.repository is not repository
            or owner.risk is not risk
            or risk._repository is not repository
        ):
            raise InvalidCommit("PAPER_ENTRY_ACTUAL_OWNER_ASSOCIATION_REQUIRED")
        owner_type = _publication_owner_type()
        _OWNERS[self] = owner_type(runtime, risk, plans, repository, asyncio.get_running_loop())

    async def commit_async(
        self,
        prepared: NativePaperPreparedEntry,
        engine: ExecEngine,
        record: DispatchRecord,
        *,
        deadline_ns: int,
    ) -> EntryCommitted:
        _PUBLICATION_SURFACE.check()
        if type(self) is not NativePaperEntryPublication:
            raise InvalidCommit("PAPER_ENTRY_UNISSUED_PUBLICATION")
        owner = _OWNERS.get(self)
        if owner is None:
            raise InvalidCommit("PAPER_ENTRY_UNISSUED_PUBLICATION")
        owner_type = _publication_owner_type()
        if type(owner) is not owner_type:
            raise InvalidCommit("PAPER_ENTRY_ORIGINAL_PUBLICATION_OWNER_REQUIRED")
        _RuntimeMetadata.check(_RUNTIME)
        _runtime_storage(_RUNTIME, owner.runtime)
        _ENGINE_METADATA_CHECK(_NATIVE_PAPER_ENTRY_PREPARATION, owner.risk)
        if (
            asyncio.get_running_loop() is not owner.loop
            or _RUNTIME.started(owner.runtime) is not owner.repository
            or owner.risk._repository is not owner.repository
        ):
            raise InvalidCommit("PAPER_ENTRY_CURRENT_PUBLICATION_OWNER_CHANGED")
        _RUNTIME.store(owner.runtime)
        from trader import _diagt as _dg  # noqa: PLC0415 DIAG

        _dg.mark("commit_async_start")  # DIAG
        capture = _prepared_capture(prepared)
        capture.check(current=True)
        _dg.mark("commit_async_checked")  # DIAG
        approval = capture.known.answer.approval
        if approval is None:
            raise InvalidCommit("PAPER_ENTRY_RETAINED_APPROVAL_REQUIRED")
        metadata = _entry_plan_metadata()
        stage = metadata.take(owner.plans, engine, approval, record, deadline_ns=deadline_ns)
        _dg.mark("commit_async_taken")  # DIAG
        loan = _claim_native_paper_entry(prepared, stage)
        _dg.mark("commit_async_claimed")  # DIAG
        if loan.capture.repository is not owner.repository or loan.capture.engine is not owner.risk:
            raise InvalidCommit("PAPER_ENTRY_PREPARATION_PUBLICATION_OWNER_CHANGED")
        # The repository verifies actual original Store return +FULL registry,
        # accounts the financial root and consumes the one-use receipt itself.
        return await owner.repository.commit_entry_async(loan)


_PUBLICATION_SURFACE = _surface(NativePaperEntryPublication, ("__hash__", "__eq__"))


_PUBLICATION_OWNER_SURFACE = _surface(_PublicationOwner)


def _publication_owner_type() -> type[_PublicationOwner]:
    _PUBLICATION_OWNER_SURFACE.check()
    if _PublicationOwner is not _PUBLICATION_OWNER_SURFACE.cls:
        raise InvalidCommit("PAPER_ENTRY_ORIGINAL_PUBLICATION_OWNER_DEFINITION_REQUIRED")
    return _PublicationOwner
