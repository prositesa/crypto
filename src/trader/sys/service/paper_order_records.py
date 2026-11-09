"""Concrete PAPER actor custody and the physically installed journal projection.

Only original admission publication creates TX1. Synchronous metadata accesses
never query SQLite or manufacture an empty journal from unavailable state.
"""

from __future__ import annotations

# ruff: noqa: SLF001 -- Concrete same-paper original owner/actor composition.
import weakref
from dataclasses import dataclass
from typing import TYPE_CHECKING

from pydantic import TypeAdapter

from trader.risk.memory_store import InvalidCommit
from trader.risk.paper_prepared import _runtime_capture, _surface
from trader.sys.service.paper_entry import (
    _ADMITTED_SURFACE,
    NativePaperAdmittedEntry,
    NativePaperEntryAdmission,
)
from trader.sys.service.paper_entry import (
    _owner as _admission_owner,
)
from trader.sys.service.paper_entry_publication import (
    _OWNERS as _PUBLICATIONS,
)
from trader.sys.service.paper_entry_publication import (
    _PUBLICATION_SURFACE,
    _publication_owner_type,
)
from trader.sys.service.paper_plans import _ENGINE, _PLAN_OWNED, _original
from trader_domain.canonical_json import loads_strict
from trader_domain.exec_ids import DispatchKey
from trader_domain.exec_journal import DispatchRecord
from trader_domain.exec_machine import OrderRecord

if TYPE_CHECKING:
    from trader.execution.engine import ExecEngine
    from trader.risk.native_paper import NativePaperMachineSnapshot, NativePaperRiskRepository
    from trader.sys.service.paper_runtime import NativePaperRuntime
    from trader_domain.risk_codes import RiskCode


@dataclass(slots=True)
class _ActorState:
    engine: weakref.ReferenceType[ExecEngine] | None = None


@dataclass(frozen=True, slots=True)
class _ActorOwner:
    admission: NativePaperEntryAdmission
    repository: NativePaperRiskRepository
    state: _ActorState


_ATTEMPTED: weakref.WeakSet[NativePaperOrderRecords] = weakref.WeakSet()
_OWNERS: weakref.WeakKeyDictionary[NativePaperOrderRecords, _ActorOwner] = (
    weakref.WeakKeyDictionary()
)
_ADMITTED_COMMIT = NativePaperAdmittedEntry.commit_async


class NativePaperOrderRecords:
    """Original same-paper admission/machine association, never a LIVE alias."""

    def __init__(self, runtime: NativePaperRuntime, admission: NativePaperEntryAdmission) -> None:
        _ACTOR_SURFACE.check()
        if (
            NativePaperOrderRecords is not _ACTOR_SURFACE.cls
            or type(self) is not NativePaperOrderRecords
        ):
            raise InvalidCommit("PAPER_RECORDS_ORIGINAL_CLASS_REQUIRED")
        if self in _ATTEMPTED:
            raise InvalidCommit("PAPER_RECORDS_CONSTRUCTION_ALREADY_ATTEMPTED")
        _ATTEMPTED.add(self)
        admitted = _admission_owner(admission)
        if admitted.runtime is not runtime:
            raise InvalidCommit("PAPER_RECORDS_SAME_RUNTIME_REQUIRED")
        owner_type, state_type = _holder_types()
        _OWNERS[self] = owner_type(admission, admitted.repository, state_type())

    def bind_engine(self, engine: ExecEngine) -> None:
        owner = _owned(self)
        _original(engine, _ENGINE)
        admitted = _admission_owner(owner.admission)
        _PUBLICATION_SURFACE.check()
        publication = _PUBLICATIONS.get(admitted.publication)
        kind = _publication_owner_type()
        if type(publication) is not kind:
            raise InvalidCommit("PAPER_RECORDS_ORIGINAL_PUBLICATION_REQUIRED")
        planned = _PLAN_OWNED(publication.plans)
        _runtime, _metadata, _storage, clock, _wait, _pins, _publisher, _config = _runtime_capture(
            owner.repository
        )
        actor: object = self
        if (
            owner.state.engine is not None
            or not all(
                value is actor
                for value in (
                    engine._journal,
                    engine._orders,
                    engine._settlement,
                    engine._machine_port,
                )
            )
            or engine._admission is not owner.admission
            or engine._plans is not publication.plans
            or engine._clock is not clock
            or planned.repository is not owner.repository
        ):
            raise InvalidCommit("PAPER_RECORDS_ORIGINAL_ENGINE_BINDING_REQUIRED")
        owner.state.engine = weakref.ref(engine)

    def check_available(self) -> None:
        _owned(self)

    def load_keys(self) -> tuple[DispatchKey, ...]:
        return tuple(key for key, _body in _snapshot(self).dispatches)

    def record(self, key: DispatchKey) -> DispatchRecord | None:
        if type(key) is not DispatchKey:
            raise InvalidCommit("PAPER_RECORDS_EXACT_KEY_REQUIRED")
        for original, body in _snapshot(self).dispatches:
            if original == key:
                return DispatchRecord.from_body(loads_strict(body.encode("ascii")))
        return None

    def order(self, key: DispatchKey) -> OrderRecord | None:
        if type(key) is not DispatchKey:
            raise InvalidCommit("PAPER_RECORDS_EXACT_KEY_REQUIRED")
        for original, body in _snapshot(self).orders:
            if original == key:
                return TypeAdapter(OrderRecord).validate_json(body, strict=True)
        return None

    def dispatch_state(self, key: DispatchKey) -> str | None:
        if type(key) is not DispatchKey:
            raise InvalidCommit("PAPER_RECORDS_EXACT_KEY_REQUIRED")
        return dict(_snapshot(self).dispatch_states).get(key)

    def commit(self, admitted: object, record: DispatchRecord) -> RiskCode | None:
        del admitted, record
        _owned(self)
        raise InvalidCommit("PAPER_RECORDS_ORIGINAL_ASYNC_COMMIT_REQUIRED")

    async def commit_async(
        self, admitted: NativePaperAdmittedEntry, record: DispatchRecord, *, deadline_ns: int
    ) -> RiskCode | None:
        owner = _owned(self)
        engine = _engine(self, owner)
        _ADMITTED_SURFACE.check()
        if type(admitted) is not NativePaperAdmittedEntry:
            raise InvalidCommit("PAPER_RECORDS_ORIGINAL_ADMISSION_REQUIRED")
        result = await _ADMITTED_COMMIT(admitted, engine, record, deadline_ns=deadline_ns)
        _owned(self)
        if (
            result is not None
            or type(record) is not DispatchRecord
            or self.record(record.key) != record
            or self.dispatch_state(record.key) != "CREATED"
            or self.order(record.key) is None
        ):
            raise InvalidCommit("PAPER_RECORDS_ACTUAL_TX1_MACHINE_REQUIRED")
        return None


def _holder_types() -> tuple[type[_ActorOwner], type[_ActorState]]:
    _OWNER_SURFACE.check()
    _STATE_SURFACE.check()
    if _ActorOwner is not _OWNER_SURFACE.cls or _ActorState is not _STATE_SURFACE.cls:
        raise InvalidCommit("PAPER_RECORDS_ORIGINAL_HOLDERS_REQUIRED")
    return _ActorOwner, _ActorState


def _owned(actor: NativePaperOrderRecords) -> _ActorOwner:
    _ACTOR_SURFACE.check()
    if (
        NativePaperOrderRecords is not _ACTOR_SURFACE.cls
        or type(actor) is not NativePaperOrderRecords
    ):
        raise InvalidCommit("PAPER_RECORDS_UNISSUED_ACTOR")
    _original(actor, _ACTOR_SURFACE)
    owner_type, state_type = _holder_types()
    owner = _OWNERS.get(actor)
    if type(owner) is not owner_type or type(owner.state) is not state_type:
        raise InvalidCommit("PAPER_RECORDS_UNISSUED_OWNER")
    admitted = _admission_owner(owner.admission)
    if admitted.repository is not owner.repository:
        raise InvalidCommit("PAPER_RECORDS_ORIGINAL_REPOSITORY_CHANGED")
    return owner


def _engine(actor: object, owner: _ActorOwner) -> ExecEngine:
    engine = None if owner.state.engine is None else owner.state.engine()
    if engine is None:
        raise InvalidCommit("PAPER_RECORDS_BOUND_ENGINE_REQUIRED")
    _original(engine, _ENGINE)
    if (
        not all(
            value is actor
            for value in (engine._journal, engine._orders, engine._settlement, engine._machine_port)
        )
        or engine._admission is not owner.admission
    ):
        raise InvalidCommit("PAPER_RECORDS_ENGINE_BINDING_CHANGED")
    return engine


def _snapshot(actor: NativePaperOrderRecords) -> NativePaperMachineSnapshot:
    owner = _owned(actor)
    return owner.repository.machine_snapshot()


_ACTOR_SURFACE = _surface(NativePaperOrderRecords, ("__hash__", "__eq__"))
_OWNER_SURFACE = _surface(_ActorOwner, ("__hash__", "__eq__"))
_STATE_SURFACE = _surface(_ActorState, ("__hash__", "__eq__"))
