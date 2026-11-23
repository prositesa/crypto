"""Retained PAPER preparation and one-use ENTRY loans over actual owned work.

Admission, the caller Task, configuration generation, current financial facts and
physical Store publication determine the lifetime. Metadata helpers retained for
other consumers are ordinary callable lookup tables, without code authentication.
"""

from __future__ import annotations

# The native lease intentionally reads its owning repository/runtime's internal state.
# ruff: noqa: SLF001
import asyncio
import sys
import weakref
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from functools import cache
from threading import get_ident
from typing import TYPE_CHECKING, Any, cast

from pydantic import TypeAdapter

from trader.risk.commit_admission import commit_moment, current_restriction, same_financial_root
from trader.risk.memory_store import (
    DecisionReceipt,
    EvaluationRequest,
    InvalidCommit,
    RecheckRequest,
    _model,
    _Root,
    _spec,
    bound_decision_context,
)
from trader.risk.native_paper import NativePaperPublisher, NativePaperRiskRepository
from trader.risk.paper_config import NativePaperConfigurationOwner
from trader.risk.prepared import _fingerprint
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.risk_intent import ENTRY_ACTIONS, RiskBook, TradeIntent
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_records import content_hash
from trader_domain.risk_replay import DecisionContextV3
from trader_domain.risk_reservations import OrderBinding, ReservationEvent, ReservationEventKind
from trader_domain.risk_verdict import ApprovedOrderIntent

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable
    from types import FunctionType, ModuleType

    from trader.risk.engine import RiskEngine
    from trader_domain.clock import Clock
    from trader_domain.exec_journal import DispatchRecord
    from trader_domain.exec_machine import OrderRecord
    from trader_domain.risk_reservations import ReservationSpec


@dataclass(frozen=True, slots=True, weakref_slot=True)
class _Surface:
    """Temporary ordinary class/callable description for existing consumers."""

    cls: type[object]
    slots: tuple[tuple[str, object], ...]
    functions: tuple[tuple[FunctionType, object, object], ...] = ()
    mro: tuple[type[object], ...] = ()

    def check(self) -> None:
        """Compatibility shim until later slices remove their callers."""


def _surface(cls: type[object], fields: tuple[str, ...] = ()) -> _Surface:
    del fields
    return _Surface(cls, tuple(vars(cls).items()))


def _module(name: str) -> ModuleType:
    return sys.modules[name]


@dataclass(frozen=True, slots=True, eq=False, weakref_slot=True)
class _RuntimeMetadata:
    runtime: _Surface
    settings: _Surface
    storage: object
    get: Callable[..., Any]
    values: Any
    versions: Any
    key: object
    declaration: object
    started: Callable[[object], object]
    store: Callable[[object], object]
    store_origin: Callable[[object], object]
    system_worker: tuple[_Surface, ...] | None = None
    query_boot: tuple[FunctionType, FunctionType, FunctionType] | None = None

    def check(self) -> None:
        """Compatibility shim; actual lifetime checks live on the runtime."""


@cache
def _runtime_metadata() -> _RuntimeMetadata:
    runtime = vars(_module("trader.sys.service.paper_runtime"))["NativePaperRuntime"]
    settings = vars(_module("trader.config.settings"))["Settings"]
    keys = vars(_module("trader.sys.service.paper_runtime"))["PHASE_5_JOURNAL_KEYS"]
    key = next(key for key in keys if key.name == "exec.journal.db_timeout_ms")
    return _RuntimeMetadata(
        _surface(runtime),
        _surface(settings),
        None,
        settings.get,
        settings.values,
        settings.versions,
        key,
        None,
        runtime.require_started_repository,
        runtime.require_configuration_store,
        runtime.require_configuration_store,
    )


def _declare_native_paper_preparation_runtime() -> _RuntimeMetadata:
    """Plain compatibility getter for an older runtime EOF consumer."""
    return _runtime_metadata()


def _runtime_storage(metadata: _RuntimeMetadata, runtime: object) -> dict[str, Any]:
    del metadata
    return vars(runtime)


@dataclass(frozen=True, slots=True, eq=False, weakref_slot=True)
class _EngineMetadata:
    surface: _Surface
    retained: Callable[..., Any]

    def check(self, engine: object) -> None:
        del engine


_ENGINE_METADATA_CHECK = _EngineMetadata.check


def _complete_native_paper_entry_engine() -> _EngineMetadata:
    """Plain description for remaining plan consumers; never patches RiskEngine."""
    engine = vars(_module("trader.risk.engine"))["RiskEngine"]
    return _EngineMetadata(_surface(engine), engine._retained_entry_root)


@dataclass(frozen=True, slots=True)
class _Capture:
    engine: RiskEngine
    repository: NativePaperRiskRepository
    runtime: Any
    metadata: _RuntimeMetadata
    storage: dict[str, Any]
    pins: tuple[tuple[str, object], ...]
    backend: object
    publisher: NativePaperPublisher
    writer: object
    clock: Clock
    configuration: object
    configuration_owner: NativePaperConfigurationOwner
    controller: object
    root: object
    intent: TradeIntent
    known: DecisionReceipt
    fingerprint: str
    task: weakref.ReferenceType[asyncio.Task[object]]
    thread: int
    deadline: int
    coordinate: object
    context: DecisionContextV3 | None
    retired: bool = field(default=False, init=False, repr=False, compare=False)
    claimed: bool = field(default=False, init=False, repr=False, compare=False)

    def check(self, *, current: bool = False) -> None:
        repository = self.repository
        if (
            self.engine._repository is not repository
            or asyncio.current_task() is not self.task()
            or get_ident() != self.thread
            or repository._closed
            or repository._store is not self.backend
            or repository._publisher is not self.publisher
            or repository._store._writer is not self.writer
            or repository._store._clock is not self.clock
            or repository._configuration is not self.configuration
            or repository._clock_controller is not self.controller
            or self.runtime.require_started_repository() is not repository
        ):
            raise InvalidCommit("PAPER_PREPARATION_LEASE_CHANGED")
        if self.runtime.require_configuration_store() is not self.storage.get("_store"):
            raise InvalidCommit("PAPER_PREPARATION_ORIGINAL_STORE_CHANGED")
        if (
            _configuration_association(self.metadata, self.storage, repository, self.runtime)
            is not self.configuration_owner
        ):
            raise InvalidCommit("PAPER_PREPARATION_CONFIGURATION_OWNER_CHANGED")
        repository._store.check_metadata()
        if self.known.request.intent != self.intent:
            raise InvalidCommit("PAPER_PREPARATION_RETAINED_RECEIPT_CHANGED")
        if current:
            self._check_current(repository)

    def _check_current(self, repository: NativePaperRiskRepository) -> None:
        latest, coordinate = repository._root_and_coordinate()
        if (
            not _same_root(latest, self.root)
            or coordinate != self.coordinate
            or self.clock.monotonic_ns() >= self.deadline
            or latest.clock.snapshot.invalidated
        ):
            raise InvalidCommit("PAPER_PREPARATION_CURRENT_ROOT_OR_DEADLINE_CHANGED")
        if self.known.answer.approval is None:
            return
        if self.context is None or current_restriction(
            self.context, self.known.answer, latest, commit_moment(latest, self.clock)
        ):
            raise InvalidCommit("PAPER_PREPARATION_CURRENT_RESTRICTION")


def _same_root(left: object, right: object) -> bool:
    """Financial-content equality of two Roots (both exact Roots)."""
    return type(left) is _Root and type(right) is _Root and same_financial_root(left, right)


def _retained_context(known: DecisionReceipt) -> DecisionContextV3 | None:
    """An approval's own retained v3 context, read once per lease (None: no approval or not
    v3; an approval without one then refuses its dispatch)."""
    binding = known.context
    if binding is None or known.answer.approval is None:
        return None
    context = bound_decision_context(binding)  # DECODE-ONCE-AT-BOUNDARY-20261121
    return context if type(context) is DecisionContextV3 else None


@dataclass(frozen=True, slots=True, eq=False, weakref_slot=True)
class NativePaperPreparedEntry:
    """Retained answer under one live admission lease; not a FULL receipt."""

    value: _Capture

    def _capture(self) -> _Capture:
        capture = self.value
        if capture.retired:
            raise InvalidCommit("PAPER_PREPARATION_UNISSUED_OR_RETIRED")
        capture.check()
        return capture

    @property
    def intent(self) -> TradeIntent:
        return _model(TradeIntent, self._capture().intent)

    @property
    def answer(self) -> GateAnswer:
        return _model(GateAnswer, self._capture().known.answer)

    @property
    def reservation_spec(self) -> ReservationSpec | None:
        known = self._capture().known
        if known.answer.approval is None:
            return None
        matches = [
            item.spec
            for item in known.ledger_after.items
            if item.spec.original.reservation_id == known.answer.approval.reservation_id
        ]
        if len(matches) != 1:
            raise InvalidCommit("PAPER_PREPARATION_ORIGINAL_RESERVATION_REQUIRED")
        return _spec(matches[0])

    def check_current(self) -> None:
        self._capture().check(current=True)


def _configuration_association(
    metadata: _RuntimeMetadata,
    storage: dict[str, Any],
    repository: NativePaperRiskRepository,
    runtime: object,
) -> NativePaperConfigurationOwner:
    configured = repository._paper_configurations.get(RiskBook.PAPER)
    source = storage.get("_configuration_load")
    if (
        type(configured) is not NativePaperConfigurationOwner
        or configured._closed
        or configured._repository is not repository
        or configured._source is not source
        or configured._epoch is not repository._configuration
        or source is None
    ):
        raise InvalidCommit("PAPER_PREPARATION_CONFIGURATION_ASSOCIATION_REQUIRED")
    historical = source.historical_settings()
    if (
        source.runtime() is not runtime
        or source.repository() is not repository
        or historical.values != storage.get("_values")
        or historical.versions != storage.get("_versions")
        or historical.get(metadata.key) != storage.get("_read_wait")
    ):
        raise InvalidCommit("PAPER_PREPARATION_ORIGINAL_CONFIGURATION_SETTINGS_REQUIRED")
    return configured


def _runtime_capture(
    repository: NativePaperRiskRepository,
) -> tuple[
    Any,
    _RuntimeMetadata,
    dict[str, Any],
    Clock,
    int,
    tuple[tuple[str, object], ...],
    NativePaperPublisher,
    NativePaperConfigurationOwner,
]:
    repository._store.check_metadata()
    publisher = repository._publisher
    if repository._closed or type(publisher) is not NativePaperPublisher:
        raise InvalidCommit("PAPER_PREPARATION_PUBLISHER_REQUIRED")
    runtime = cast("Any", publisher._source)
    metadata = _runtime_metadata()
    storage = _runtime_storage(metadata, runtime)
    if storage.get("_loop") is not asyncio.get_running_loop():
        raise InvalidCommit("PAPER_PREPARATION_ORIGINAL_LOOP_REQUIRED")
    settings = storage.get("_settings")
    if settings is None:
        raise InvalidCommit("PAPER_PREPARATION_SETTINGS_REQUIRED")
    if settings.values != storage.get("_values") or settings.versions != storage.get("_versions"):
        raise InvalidCommit("PAPER_PREPARATION_SETTINGS_GENERATION_CHANGED")
    wait = settings.get(metadata.key)
    if type(wait) is not int or wait <= 0 or storage.get("_read_wait") != wait:
        raise InvalidCommit("PAPER_PREPARATION_REGISTERED_HORIZON_CHANGED")
    if runtime.require_started_repository() is not repository:
        raise InvalidCommit("PAPER_PREPARATION_STARTED_REPOSITORY_CHANGED")
    if runtime.require_configuration_store() is not storage.get("_store"):
        raise InvalidCommit("PAPER_PREPARATION_ORIGINAL_STORE_REQUIRED")
    clock = cast("Clock", repository._store._clock)
    configured = _configuration_association(metadata, storage, repository, runtime)
    return runtime, metadata, storage, clock, wait, (), publisher, configured


def _prepared_retained_receipt(
    repository: NativePaperRiskRepository, original: TradeIntent
) -> tuple[DecisionReceipt, object]:
    known = repository.lookup(EvaluationRequest(original))
    while known is not None:
        following = repository.lookup(RecheckRequest(original, known.records[-1].record_hash))
        if following is None:
            break
        known = following
    if known is None:
        raise InvalidCommit("PAPER_PREPARATION_RETAINED_COMMITTED_RECEIPT_REQUIRED")
    root = repository._capture_root()
    return known, root


def _prepared_original_caller(capture: _Capture) -> None:
    if asyncio.current_task() is not capture.task() or get_ident() != capture.thread:
        raise InvalidCommit("PAPER_ENTRY_ORIGINAL_CALLER_REQUIRED")


def _prepared_original_task() -> asyncio.Task[object]:
    task = asyncio.current_task()
    if task is None:
        raise InvalidCommit("PAPER_PREPARATION_ACTUAL_TASK_REQUIRED")
    return task


@asynccontextmanager
async def _prepare_native_paper_entry(
    engine: RiskEngine, intent: TradeIntent
) -> AsyncIterator[NativePaperPreparedEntry]:
    repository = engine._repository
    if type(repository) is not NativePaperRiskRepository:
        raise InvalidCommit("PAPER_PREPARATION_ACTUAL_NATIVE_OWNER_REQUIRED")
    original = _model(TradeIntent, intent)
    if original.book is not RiskBook.PAPER or original.action not in ENTRY_ACTIONS:
        raise InvalidCommit("PAPER_PREPARATION_PAPER_ENTRY_REQUIRED")
    runtime, metadata, storage, clock, wait, pins, publisher, configured = _runtime_capture(
        repository
    )
    deadline = clock.monotonic_ns() + wait * 1_000_000
    backend, writer = repository._store, repository._store._writer
    configuration, controller = repository._configuration, repository._clock_controller
    task = _prepared_original_task()
    async with asyncio.timeout(wait / 1000) as observation:
        async with repository.admission(RiskBook.PAPER):
            if runtime.require_configuration_store() is not storage.get("_store"):
                raise InvalidCommit("PAPER_PREPARATION_ORIGINAL_STORE_CHANGED")
            if (
                engine._repository is not repository
                or repository._store is not backend
                or repository._publisher is not publisher
                or repository._configuration is not configuration
                or repository._clock_controller is not controller
                or _configuration_association(metadata, storage, repository, runtime)
                is not configured
            ):
                raise InvalidCommit("PAPER_PREPARATION_OWNER_CHANGED_DURING_ADMISSION")
            known, root = _prepared_retained_receipt(repository, original)
            if known.answer.approval is not None:
                root = await engine._retained_entry_root(original, known)
            capture = _Capture(
                engine=engine,
                repository=repository,
                runtime=runtime,
                metadata=metadata,
                storage=storage,
                pins=pins,
                backend=backend,
                publisher=publisher,
                writer=writer,
                clock=clock,
                configuration=configuration,
                configuration_owner=configured,
                controller=controller,
                root=root,
                intent=original,
                known=known,
                fingerprint=_fingerprint(known),
                task=weakref.ref(task),
                thread=get_ident(),
                deadline=deadline,
                coordinate=repository._financial_coordinate(),
                context=_retained_context(known),
            )
            capture.check(current=True)
            entry = NativePaperPreparedEntry(capture)
            # End the observation timeout; the fixed pre-effect horizon remains on capture.
            observation.reschedule(None)
            try:
                yield entry
            finally:
                object.__setattr__(capture, "retired", True)


def _prepared_capture(entry: NativePaperPreparedEntry) -> _Capture:
    return entry._capture()


_PUBLISHER_CHECK = NativePaperPublisher.check
_PUBLISHER_SURFACE = _surface(NativePaperPublisher)


@dataclass(frozen=True, slots=True, eq=False, weakref_slot=True)
class _EntryPlanMetadata:
    surface: _Surface
    take: Callable[..., Any]
    check_stage: Callable[..., Any]

    def check(self) -> None:
        """Compatibility shim for remaining plan consumers."""


def _entry_plan_metadata() -> _EntryPlanMetadata:
    module = vars(_module("trader.sys.service.paper_plans"))
    return _EntryPlanMetadata(
        _surface(module["NativePaperPlans"]),
        module["_take_native_paper_entry_stage"],
        module["_check_native_paper_entry_stage"],
    )


def _complete_paper_entry_plan_metadata() -> _EntryPlanMetadata:
    """Plain compatibility accessor for an older plan EOF consumer."""
    return _entry_plan_metadata()


@dataclass(frozen=True, slots=True)
class _EntryPlanData:
    repository: NativePaperRiskRepository
    risk: object
    runtime: object
    engine: object
    root: object
    task: weakref.ReferenceType[asyncio.Task[object]]
    record: DispatchRecord
    origin: bytes
    order: OrderRecord
    approval_json: str
    deadline_ns: int


@dataclass(frozen=True, slots=True, eq=False, weakref_slot=True)
class _EntryLoan:
    capture: _Capture
    metadata: _EntryPlanMetadata
    stage: object
    data: _EntryPlanData
    deadline_ns: int
    event: ReservationEvent
    retired: bool = field(default=False, init=False, repr=False, compare=False)


def _entry_approval_json(known: DecisionReceipt) -> str:
    approval = known.answer.approval
    if approval is None:
        raise InvalidCommit("PAPER_ENTRY_APPROVAL_REQUIRED")
    return canonical_bytes(
        loads_strict(TypeAdapter(ApprovedOrderIntent).dump_json(approval))
    ).decode("ascii")


# Actual consumption, not origin authentication: a final stage cannot dispatch twice.
_CONSUMED_ENTRY_STAGES: weakref.WeakSet[object] = weakref.WeakSet()


def _claim_native_paper_entry(prepared: NativePaperPreparedEntry, stage: object) -> _EntryLoan:
    capture = _prepared_capture(prepared)
    capture.check(current=True)
    if capture.claimed:
        raise InvalidCommit("PAPER_ENTRY_PREPARATION_ALREADY_CLAIMED")
    metadata = _entry_plan_metadata()
    data = metadata.check_stage(stage, caller=True)
    if (
        type(data) is not _EntryPlanData
        or data.repository is not capture.repository
        or data.risk is not capture.engine
        or data.runtime is not capture.runtime
        or not _same_root(data.root, capture.root)
        or data.task() is not capture.task()
        or capture.known.answer.approval is None
        or data.approval_json != _entry_approval_json(capture.known)
        or type(data.deadline_ns) is not int
    ):
        raise InvalidCommit("PAPER_ENTRY_ORIGINAL_PREPARATION_STAGE_REQUIRED")
    if stage in _CONSUMED_ENTRY_STAGES:
        raise InvalidCommit("PAPER_ENTRY_FINAL_STAGE_ALREADY_CLAIMED")
    object.__setattr__(capture, "claimed", True)
    _CONSUMED_ENTRY_STAGES.add(stage)
    spec = prepared.reservation_spec
    approval = capture.known.answer.approval
    if spec is None or data.record.client_id is None:
        raise InvalidCommit("PAPER_ENTRY_ORIGINAL_RESERVATION_REQUIRED")
    original = spec.original
    event = ReservationEvent(
        ReservationEventKind.DISPATCH,
        content_hash({"dispatch": data.record.body(), "reservation": approval.reservation_id}),
        OrderBinding(original.book, original.key, original.trade_ref, data.record.client_id),
        None,
        data.record.request_hash,
    )
    loan = _EntryLoan(
        capture, metadata, stage, data, min(capture.deadline, data.deadline_ns), event
    )
    _check_native_paper_entry(loan, caller=True)
    return loan


def _check_native_paper_entry(loan: object, *, caller: bool, current: bool = True) -> _EntryLoan:
    if type(loan) is not _EntryLoan or loan.retired:
        raise InvalidCommit("PAPER_ENTRY_UNISSUED_OR_RETIRED_LOAN")
    capture = loan.capture
    data = loan.metadata.check_stage(loan.stage, caller=caller and current)
    if type(data) is not _EntryPlanData or type(loan.data) is not _EntryPlanData:
        raise InvalidCommit("PAPER_ENTRY_ORIGINAL_PLAN_DATA_REQUIRED")
    if data != loan.data:
        raise InvalidCommit("PAPER_ENTRY_IMMUTABLE_PLAN_STAGE_CHANGED")
    repository = capture.repository
    if (
        capture.engine._repository is not repository
        or repository._closed
        or repository._store is not capture.backend
        or repository._publisher is not capture.publisher
        or repository._store._writer is not capture.writer
        or repository._store._clock is not capture.clock
        or repository._configuration is not capture.configuration
        or repository._clock_controller is not capture.controller
        or (current and not _same_root(repository._capture_root(), capture.root))
        or capture.clock.monotonic_ns() >= loan.deadline_ns
        or capture.known.request.intent != capture.intent
        or capture.task() is None
        or capture.runtime.require_started_repository() is not repository
    ):
        raise InvalidCommit("PAPER_ENTRY_CURRENT_LOAN_CUSTODY_CHANGED")
    if capture.runtime.require_configuration_store() is not capture.storage.get("_store"):
        raise InvalidCommit("PAPER_ENTRY_ORIGINAL_STORE_CHANGED")
    if (
        _configuration_association(capture.metadata, capture.storage, repository, capture.runtime)
        is not capture.configuration_owner
    ):
        raise InvalidCommit("PAPER_ENTRY_CONFIGURATION_OWNER_CHANGED")
    if caller:
        _prepared_original_caller(capture)
        if current:
            capture.check(current=True)
    return loan


def _finish_native_paper_entry(loan: object) -> None:
    # Called only after actual physical work is accounted and reaped.
    if type(loan) is not _EntryLoan or loan.retired:
        raise InvalidCommit("PAPER_ENTRY_ORIGINAL_RETIREMENT_LOAN_REQUIRED")
    object.__setattr__(loan, "retired", True)


_ENTRY_PLAN_METADATA_CHECK = _EntryPlanMetadata.check
_ENTRY_PLAN_METADATA_SURFACE = _surface(_EntryPlanMetadata)
_ENTRY_PLAN_DATA_SURFACE = _surface(_EntryPlanData)
_ENTRY_LOAN_SURFACE = _surface(_EntryLoan)


def _entry_plan_data_type() -> type[_EntryPlanData]:
    return _EntryPlanData


def _entry_plan_metadata_type() -> type[_EntryPlanMetadata]:
    return _EntryPlanMetadata


def _entry_loan_type() -> type[_EntryLoan]:
    return _EntryLoan
