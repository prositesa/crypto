"""Retained PAPER preparation; a lease on original DATA, never TX1 permission.

The canonical runtime completion captures storage and original functions before
any consumer can bind them. No Sys import, donor callback or mutable declaration
can install a producer here. New preparation requires the original Store-backed
Runtime origin; the legacy direct-Paper Runtime API is unchanged.
"""

from __future__ import annotations

# Concrete original PAPER owner/lease pins; no structural port grants.
# ruff: noqa: SLF001
import asyncio
import sys
import weakref
from contextlib import asynccontextmanager
from dataclasses import dataclass, field, replace
from threading import get_ident
from types import FunctionType, GetSetDescriptorType, MemberDescriptorType, ModuleType
from typing import TYPE_CHECKING, cast

from trader.risk.memory_store import (
    DecisionReceipt,
    EvaluationRequest,
    InvalidCommit,
    RecheckRequest,
    _model,
    _spec,
)
from trader.risk.native_paper import NativePaperPublisher, NativePaperRiskRepository
from trader.risk.paper_config import NativePaperConfigurationOwner, _native_configuration_source
from trader.risk.prepared import _fingerprint
from trader_domain.risk_intent import ENTRY_ACTIONS, RiskBook, TradeIntent
from trader_domain.risk_ports import GateAnswer

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable

    from trader.risk.engine import RiskEngine
    from trader_domain.clock import Clock
    from trader_domain.risk_reservations import ReservationSpec

_ABSENT = object()


@dataclass(frozen=True, slots=True, weakref_slot=True)
class _Surface:
    cls: type[object]
    mro: tuple[type[object], ...] = field()
    slots: tuple[tuple[str, object], ...]
    functions: tuple[tuple[FunctionType, object, object], ...]

    def check(self) -> None:
        if (
            self.cls.__mro__ != self.mro
            or any(vars(self.cls).get(name, _ABSENT) is not value for name, value in self.slots)
            or any(
                fn.__code__ is not code or fn.__globals__ is not namespace
                for fn, code, namespace in self.functions
            )
        ):
            raise InvalidCommit("PAPER_PREPARATION_ORIGINAL_CLASS_REQUIRED")


def _surface(cls: type[object], fields: tuple[str, ...] = ()) -> _Surface:
    names = set(fields) | set(cast("tuple[str, ...]", vars(cls).get("__static_attributes__", ())))
    names.update(
        ("__dict__", "__getattribute__", "__getattr__", "__new__", "__setattr__", "__delattr__")
    )
    functions = []
    for name, value in vars(cls).items():
        if isinstance(
            value,
            (
                FunctionType,
                property,
                classmethod,
                staticmethod,
                GetSetDescriptorType,
                MemberDescriptorType,
            ),
        ):
            names.add(name)
            fn = (
                value.fget
                if isinstance(value, property)
                else (value.__func__ if isinstance(value, (classmethod, staticmethod)) else value)
            )
            if type(fn) is FunctionType:
                functions.append((fn, fn.__code__, fn.__globals__))
    return _Surface(
        cls,
        cls.__mro__,
        tuple((name, vars(cls).get(name, _ABSENT)) for name in sorted(names)),
        tuple(functions),
    )


def _module(name: str) -> ModuleType:
    module = sys.modules.get(name)
    if type(module) is not ModuleType:
        raise InvalidCommit("PAPER_PREPARATION_CANONICAL_MODULE_REQUIRED")
    return module


@dataclass(frozen=True, slots=True, eq=False, weakref_slot=True)
class _RuntimeMetadata:
    runtime: _Surface
    settings: _Surface
    storage: GetSetDescriptorType
    get: FunctionType
    values: MemberDescriptorType
    versions: MemberDescriptorType
    key: object
    declaration: object
    started: FunctionType
    store: FunctionType
    store_origin: FunctionType

    def check(self) -> None:
        module = _module("trader.sys.service.paper_runtime")
        settings = _module("trader.config.settings")
        if (
            not _runtime_metadata_issued(self)
            or vars(module).get("_NATIVE_PAPER_PREPARATION_METADATA") is not self
            or vars(module).get("NativePaperRuntime") is not self.runtime.cls
            or vars(module).get("_NATIVE_FLAT_RUNTIME_DECLARATION") is not self.declaration
            or vars(module).get("_REQUIRE_STORE_ORIGIN") is not self.store_origin
            or vars(settings).get("Settings") is not self.settings.cls
        ):
            raise InvalidCommit("PAPER_PREPARATION_CANONICAL_METADATA_REQUIRED")
        self.runtime.check()
        self.settings.check()


def _capture_runtime_declaration() -> _RuntimeMetadata:
    """Zero-argument defining-module completion, not caller registration."""
    module = _module("trader.sys.service.paper_runtime")
    namespace = vars(module)
    if "_NATIVE_PAPER_PREPARATION_METADATA" in namespace:
        raise InvalidCommit("PAPER_PREPARATION_RUNTIME_ALREADY_COMPLETED")
    cls = namespace.get("NativePaperRuntime")
    settings = vars(_module("trader.config.settings")).get("Settings")
    if type(cls) is not type or type(settings) is not type:
        raise InvalidCommit("PAPER_PREPARATION_RUNTIME_REQUIRED")
    declaration = namespace.get("_NATIVE_FLAT_RUNTIME_DECLARATION")
    if type(declaration) is not tuple or declaration[0] is not cls:
        raise InvalidCommit("PAPER_PREPARATION_ORIGINAL_DECLARATION_REQUIRED")
    storage, started = vars(cls).get("__dict__"), vars(cls).get("require_started_repository")
    store = vars(cls).get("require_configuration_store")
    store_origin = namespace.get("_REQUIRE_STORE_ORIGIN")
    get = vars(settings).get("get")
    values, versions = vars(settings).get("values"), vars(settings).get("versions")
    keys = namespace.get("PHASE_5_JOURNAL_KEYS")
    if (
        type(storage) is not GetSetDescriptorType
        or storage.__objclass__ is not cls
        or type(started) is not FunctionType
        or started.__globals__ is not namespace
        or type(store) is not FunctionType
        or store.__globals__ is not namespace
        or type(store_origin) is not FunctionType
        or store_origin.__globals__ is not namespace
        or type(get) is not FunctionType
        or get.__globals__ is not vars(_module("trader.config.settings"))
        or type(values) is not MemberDescriptorType
        or type(versions) is not MemberDescriptorType
        or type(keys) is not tuple
    ):
        raise InvalidCommit("PAPER_PREPARATION_ORIGINAL_STORAGE_REQUIRED")
    candidates = [key for key in keys if key.name == "exec.journal.db_timeout_ms"]
    if len(candidates) != 1:
        raise InvalidCommit("PAPER_PREPARATION_REGISTERED_HORIZON_REQUIRED")
    surface = _surface(cls)
    surface = replace(
        surface,
        functions=(
            *surface.functions,
            (store_origin, store_origin.__code__, store_origin.__globals__),
        ),
    )
    return _RuntimeMetadata(
        surface,
        _surface(settings),
        storage,
        get,
        values,
        versions,
        candidates[0],
        declaration,
        started,
        store,
        store_origin,
    )


def _runtime_storage(metadata: _RuntimeMetadata, runtime: object) -> dict[str, object]:
    metadata.check()
    if type(runtime) is not metadata.runtime.cls:
        raise InvalidCommit("PAPER_PREPARATION_ORIGINAL_RUNTIME_REQUIRED")
    storage: object = metadata.storage.__get__(runtime, metadata.runtime.cls)
    if type(storage) is not dict:
        raise InvalidCommit("PAPER_PREPARATION_ORIGINAL_STORAGE_REQUIRED")
    # Original methods may bind other original self methods internally. Reject
    # instance shadows BEFORE invoking even the captured outer method.
    for name, original in metadata.runtime.slots:
        if name in storage and isinstance(
            original,
            (
                FunctionType,
                property,
                classmethod,
                staticmethod,
                GetSetDescriptorType,
                MemberDescriptorType,
            ),
        ):
            raise InvalidCommit("PAPER_PREPARATION_RUNTIME_METHOD_SHADOW_REFUSED")
    return storage


def _make_runtime_declaration() -> tuple[
    Callable[[], _RuntimeMetadata], Callable[[_RuntimeMetadata], bool]
]:
    # Closed successful defining-completion origins, not a public register(type,
    # callbacks) hook. A separately constructed capsule has no issued origin.
    issued: weakref.WeakSet[_RuntimeMetadata] = weakref.WeakSet()

    def declare() -> _RuntimeMetadata:
        result = _capture_runtime_declaration()
        issued.add(result)
        return result

    def contains(metadata: _RuntimeMetadata) -> bool:
        return metadata in issued

    return declare, contains


_declare_native_paper_preparation_runtime, _runtime_metadata_issued = _make_runtime_declaration()


@dataclass(frozen=True, slots=True, eq=False, weakref_slot=True)
class _EngineMetadata:
    surface: _Surface
    retained: FunctionType

    def check(self, engine: object) -> None:
        # No surface/retained field or callback is trusted merely because an
        # exact-class shell was placed in the mutable canonical module slot.
        origin = _engine_metadata_origin(self)
        if origin is None:
            raise InvalidCommit("PAPER_PREPARATION_UNISSUED_ENGINE_METADATA")
        surface, retained = origin
        if (
            vars(_EngineMetadata).get("surface") is not _ENGINE_SURFACE_SLOT
            or vars(_EngineMetadata).get("retained") is not _ENGINE_RETAINED_SLOT
            or _ENGINE_SURFACE_SLOT.__get__(self, _EngineMetadata) is not surface
            or _ENGINE_RETAINED_SLOT.__get__(self, _EngineMetadata) is not retained
        ):
            raise InvalidCommit("PAPER_PREPARATION_ENGINE_METADATA_CHANGED")
        module = _module("trader.risk.engine")
        if (
            vars(module).get("_NATIVE_PAPER_ENTRY_PREPARATION") is not self
            or vars(module).get("RiskEngine") is not surface.cls
            or type(engine) is not surface.cls
            or dict(surface.slots).get("_retained_entry_root") is not retained
        ):
            raise InvalidCommit("PAPER_PREPARATION_ORIGINAL_ENGINE_REQUIRED")
        surface.check()


_ENGINE_SURFACE_SLOT = cast("MemberDescriptorType", vars(_EngineMetadata)["surface"])
_ENGINE_RETAINED_SLOT = cast("MemberDescriptorType", vars(_EngineMetadata)["retained"])
_ENGINE_METADATA_CHECK = _EngineMetadata.check


def _declare_native_paper_entry_engine() -> _EngineMetadata:
    module = _module("trader.risk.engine")
    if "_NATIVE_PAPER_ENTRY_PREPARATION" in vars(module):
        raise InvalidCommit("PAPER_PREPARATION_ENGINE_ALREADY_COMPLETED")
    cls = vars(module).get("RiskEngine")
    if type(cls) is not type:
        raise InvalidCommit("PAPER_PREPARATION_ORIGINAL_ENGINE_REQUIRED")
    retained = vars(cls).get("_retained_entry_root")
    if type(retained) is not FunctionType or retained.__globals__ is not vars(module):
        raise InvalidCommit("PAPER_PREPARATION_ORIGINAL_REVALIDATION_REQUIRED")
    surface = _surface(cls)
    if dict(surface.slots).get("_retained_entry_root") is not retained:
        raise InvalidCommit("PAPER_PREPARATION_ORIGINAL_REVALIDATION_REQUIRED")
    return _EngineMetadata(surface, retained)


def _make_engine_completion() -> tuple[
    Callable[[], _EngineMetadata], Callable[[_EngineMetadata], tuple[_Surface, FunctionType] | None]
]:
    # Only this zero-argument defining completion mints an origin. Weak values
    # avoid a registry->function globals->canonical capsule key cycle.
    issued: weakref.WeakKeyDictionary[
        _EngineMetadata,
        tuple[weakref.ReferenceType[_Surface], weakref.ReferenceType[FunctionType]],
    ] = weakref.WeakKeyDictionary()
    constructor = _declare_native_paper_entry_engine
    code, namespace, metadata_type = constructor.__code__, constructor.__globals__, _EngineMetadata
    completed = False

    def complete() -> _EngineMetadata:
        nonlocal completed
        if (
            completed
            or constructor.__code__ is not code
            or constructor.__globals__ is not namespace
            or namespace.get("_declare_native_paper_entry_engine") is not constructor
        ):
            raise InvalidCommit("PAPER_PREPARATION_ENGINE_ALREADY_COMPLETED")
        completed = True
        result: _EngineMetadata = constructor()
        if type(result) is not metadata_type:
            raise InvalidCommit("PAPER_PREPARATION_ORIGINAL_ENGINE_METADATA_REQUIRED")
        surface = _ENGINE_SURFACE_SLOT.__get__(result, metadata_type)
        retained = _ENGINE_RETAINED_SLOT.__get__(result, metadata_type)
        issued[result] = (weakref.ref(surface), weakref.ref(retained))
        return result

    def origin(metadata: _EngineMetadata) -> tuple[_Surface, FunctionType] | None:
        if type(metadata) is not metadata_type:
            return None
        captured = issued.get(metadata)
        if captured is None:
            return None
        surface, retained = captured[0](), captured[1]()
        return None if surface is None or retained is None else (surface, retained)

    return complete, origin


_complete_native_paper_entry_engine, _engine_metadata_origin = _make_engine_completion()


@dataclass(frozen=True, slots=True)
class _Capture:
    engine: RiskEngine
    engine_metadata: _EngineMetadata
    repository: NativePaperRiskRepository
    runtime: object
    metadata: _RuntimeMetadata
    storage: dict[str, object]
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

    def check(self, *, current: bool = False) -> None:
        _ENGINE_METADATA_CHECK(self.engine_metadata, self.engine)
        self.metadata.check()
        raw: object = _runtime_storage(self.metadata, self.runtime)
        if raw is not self.storage or any(
            self.storage.get(name, _ABSENT) is not value for name, value in self.pins
        ):
            raise InvalidCommit("PAPER_PREPARATION_STORAGE_CHANGED")
        repository = self.repository
        if (
            self.engine._repository is not repository
            or asyncio.current_task() is not self.task()
            or get_ident() != self.thread
            or repository._closed
            or repository._store is not self.backend
            or repository._publisher is not self.publisher
            or repository._original_publisher is not self.publisher
            or repository._store._writer is not self.writer
            or repository._store._clock is not self.clock
            or repository._configuration is not self.configuration
            or repository._clock_controller is not self.controller
            or self.storage.get("_backend") is not self.backend
            or self.storage.get("repository") is not repository
            or self.storage.get("_startup_result") is not repository
        ):
            raise InvalidCommit("PAPER_PREPARATION_LEASE_CHANGED")
        self.metadata.started(self.runtime)
        if self.metadata.store(self.runtime) is not self.storage.get("_store"):
            raise InvalidCommit("PAPER_PREPARATION_ORIGINAL_STORE_CHANGED")
        if (
            _configuration_association(self.metadata, self.storage, repository, self.runtime)
            is not self.configuration_owner
        ):
            raise InvalidCommit("PAPER_PREPARATION_CONFIGURATION_OWNER_CHANGED")
        _PUBLISHER_SURFACE.check()
        _PUBLISHER_CHECK(self.publisher, repository)
        repository._store.check_metadata()
        if _fingerprint(self.known) != self.fingerprint or self.known.request.intent != self.intent:
            raise InvalidCommit("PAPER_PREPARATION_RETAINED_RECEIPT_CHANGED")
        if current and (
            repository._capture_root() is not self.root
            or self.clock.monotonic_ns() >= self.deadline
        ):
            raise InvalidCommit("PAPER_PREPARATION_CURRENT_ROOT_OR_DEADLINE_CHANGED")


# Values contain no prepared-object or strong Task reference. A Task's frame may
# own its lease, so retaining that Task here would create an immortal registry cycle.
_LEASES: dict[int, tuple[weakref.ReferenceType[NativePaperPreparedEntry], _Capture]] = {}


@dataclass(frozen=True, slots=True, init=False, eq=False, weakref_slot=True)
class NativePaperPreparedEntry:
    """Original retained answer under one admission lease; not a FULL receipt."""

    def __init__(self) -> None:
        raise InvalidCommit("PAPER_PREPARATION_CLOSED_ISSUER_REQUIRED")

    def _capture(self) -> _Capture:
        _PREPARED_SURFACE.check()
        item = _LEASES.get(id(self))
        if type(self) is not NativePaperPreparedEntry or item is None or item[0]() is not self:
            raise InvalidCommit("PAPER_PREPARATION_UNISSUED_OR_RETIRED")
        item[1].check()
        return item[1]

    @property
    def intent(self) -> TradeIntent:
        return _model(TradeIntent, _prepared_capture(self).intent)

    @property
    def answer(self) -> GateAnswer:
        return _model(GateAnswer, _prepared_capture(self).known.answer)

    @property
    def reservation_spec(self) -> ReservationSpec | None:
        known = _prepared_capture(self).known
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
        """Pre-effect validation, distinct from reading the immutable retained DATA."""
        _prepared_capture(self).check(current=True)


def _configuration_association(
    metadata: _RuntimeMetadata,
    storage: dict[str, object],
    repository: NativePaperRiskRepository,
    runtime: object,
) -> NativePaperConfigurationOwner:
    """Existing original configured-source metadata only; never Core I/O/ACTIVE."""
    configured = repository._paper_configurations.get(RiskBook.PAPER)
    source = storage.get("_configuration_load")
    if (
        type(configured) is not NativePaperConfigurationOwner
        or configured._closed
        or configured._repository is not repository
        or configured._source is not source
        or configured._epoch is not repository._configuration
    ):
        raise InvalidCommit("PAPER_PREPARATION_CONFIGURATION_ASSOCIATION_REQUIRED")
    capsule = _native_configuration_source(source)
    original_runtime = cast("Callable[[object], object]", capsule["runtime"])(source)
    original_repository = cast("Callable[[object], object]", capsule["repository"])(source)
    historical = cast("Callable[[object], object]", capsule["historical_settings"])(source)
    if (
        original_runtime is not runtime
        or original_repository is not repository
        or type(historical) is not metadata.settings.cls
        or metadata.values.__get__(historical, type(historical)) != storage.get("_values")
        or metadata.versions.__get__(historical, type(historical)) != storage.get("_versions")
        or metadata.get(historical, metadata.key) != storage.get("_read_wait")
    ):
        raise InvalidCommit("PAPER_PREPARATION_ORIGINAL_CONFIGURATION_SETTINGS_REQUIRED")
    return configured


def _runtime_capture(
    repository: NativePaperRiskRepository,
) -> tuple[
    object,
    _RuntimeMetadata,
    dict[str, object],
    Clock,
    int,
    tuple[tuple[str, object], ...],
    NativePaperPublisher,
    NativePaperConfigurationOwner,
]:
    publisher = repository._original_publisher
    if type(publisher) is not NativePaperPublisher or repository._publisher is not publisher:
        raise InvalidCommit("PAPER_PREPARATION_ORIGINAL_PUBLISHER_REQUIRED")
    _PUBLISHER_SURFACE.check()
    runtime: object = _PUBLISHER_SOURCE.__get__(publisher, NativePaperPublisher)
    runtime_metadata = vars(_module("trader.sys.service.paper_runtime")).get(
        "_NATIVE_PAPER_PREPARATION_METADATA"
    )
    if type(runtime_metadata) is not _RuntimeMetadata:
        raise InvalidCommit("PAPER_PREPARATION_RUNTIME_METADATA_REQUIRED")
    storage = _runtime_storage(runtime_metadata, runtime)
    if storage.get("_loop") is not asyncio.get_running_loop():
        raise InvalidCommit("PAPER_PREPARATION_ORIGINAL_LOOP_REQUIRED")
    settings = storage.get("_settings")
    if type(settings) is not runtime_metadata.settings.cls:
        raise InvalidCommit("PAPER_PREPARATION_ORIGINAL_SETTINGS_REQUIRED")
    if runtime_metadata.values.__get__(settings, type(settings)) is not storage.get(
        "_values"
    ) or runtime_metadata.versions.__get__(settings, type(settings)) is not storage.get(
        "_versions"
    ):
        raise InvalidCommit("PAPER_PREPARATION_SETTINGS_GENERATION_CHANGED")
    wait: object = runtime_metadata.get(settings, runtime_metadata.key)
    if type(wait) is not int or wait <= 0 or storage.get("_read_wait") != wait:
        raise InvalidCommit("PAPER_PREPARATION_REGISTERED_HORIZON_CHANGED")
    runtime_metadata.started(runtime)
    if runtime_metadata.store(runtime) is not storage.get("_store"):
        raise InvalidCommit("PAPER_PREPARATION_ORIGINAL_STORE_REQUIRED")
    _PUBLISHER_CHECK(publisher, repository)
    clock = cast("Clock", repository._store._clock)
    pins = tuple(
        (name, storage.get(name, _ABSENT))
        for name in (
            "_configuration_load",
            "_loop",
            "_settings",
            "_values",
            "_versions",
            "_read_wait",
            "_clock",
            "_paper",
            "_writer",
            "_paper_origin",
            "_store",
            "_store_paper_origin",
        )
    )
    configured = _configuration_association(runtime_metadata, storage, repository, runtime)
    return runtime, runtime_metadata, storage, clock, wait, pins, publisher, configured


@asynccontextmanager
async def _prepare_native_paper_entry(
    engine: RiskEngine, intent: TradeIntent
) -> AsyncIterator[NativePaperPreparedEntry]:
    metadata = vars(_module("trader.risk.engine")).get("_NATIVE_PAPER_ENTRY_PREPARATION")
    if type(metadata) is not _EngineMetadata:
        raise InvalidCommit("PAPER_PREPARATION_ORIGINAL_ENGINE_REQUIRED")
    _ENGINE_METADATA_CHECK(metadata, engine)
    repository = engine._repository
    if type(repository) is not NativePaperRiskRepository:
        raise InvalidCommit("PAPER_PREPARATION_ACTUAL_NATIVE_OWNER_REQUIRED")
    original = _model(TradeIntent, intent)
    if original.book is not RiskBook.PAPER or original.action not in ENTRY_ACTIONS:
        raise InvalidCommit("PAPER_PREPARATION_PAPER_ENTRY_REQUIRED")
    runtime, runtime_metadata, storage, clock, wait, pins, publisher, configured = _runtime_capture(
        repository
    )
    deadline = clock.monotonic_ns() + wait * 1_000_000
    backend, writer = repository._store, repository._store._writer
    configuration, controller = repository._configuration, repository._clock_controller
    task = asyncio.current_task()
    if task is None:
        raise InvalidCommit("PAPER_PREPARATION_ACTUAL_TASK_REQUIRED")
    async with asyncio.timeout(wait / 1000) as observation:
        async with repository.admission(RiskBook.PAPER):
            _ENGINE_METADATA_CHECK(metadata, engine)
            runtime_metadata.check()
            # The original Store witness itself requires the SAME observed startup.
            if runtime_metadata.store(runtime) is not storage.get("_store"):
                raise InvalidCommit("PAPER_PREPARATION_ORIGINAL_STORE_CHANGED")
            if (
                engine._repository is not repository
                or repository._store is not backend
                or repository._publisher is not publisher
                or repository._original_publisher is not publisher
                or repository._configuration is not configuration
                or repository._clock_controller is not controller
                or _configuration_association(runtime_metadata, storage, repository, runtime)
                is not configured
            ):
                raise InvalidCommit("PAPER_PREPARATION_OWNER_CHANGED_DURING_ADMISSION")
            known = repository.lookup(EvaluationRequest(original))
            while known is not None:
                following = repository.lookup(
                    RecheckRequest(original, known.records[-1].record_hash)
                )
                if following is None:
                    break
                known = following
            if known is None:
                raise InvalidCommit("PAPER_PREPARATION_RETAINED_COMMITTED_RECEIPT_REQUIRED")
            root = repository._capture_root()
            if known.answer.approval is not None:
                root = await metadata.retained(engine, original, known)
            capture = _Capture(
                engine,
                metadata,
                repository,
                runtime,
                runtime_metadata,
                storage,
                pins,
                backend,
                publisher,
                writer,
                clock,
                configuration,
                configured,
                controller,
                root,
                original,
                known,
                _fingerprint(known),
                weakref.ref(task),
                get_ident(),
                deadline,
            )
            capture.check(current=True)
            entry = object.__new__(NativePaperPreparedEntry)
            identity = id(entry)
            reference = weakref.ref(entry, lambda _ref: _LEASES.pop(identity, None))
            _LEASES[identity] = (reference, capture)
            # The observation completed. Its immutable pre-effect horizon remains
            # captured; it must not cancel arbitrary caller work after yielding.
            observation.reschedule(None)
            try:
                yield entry
            finally:
                item = _LEASES.get(identity)
                if item is not None and item[0] is reference:
                    del _LEASES[identity]


_PREPARED_SURFACE = _surface(NativePaperPreparedEntry)
_prepared_capture = NativePaperPreparedEntry._capture

_PUBLISHER_SURFACE = _surface(NativePaperPublisher)
_PUBLISHER_CHECK = NativePaperPublisher.check
_PUBLISHER_SOURCE = cast("MemberDescriptorType", vars(NativePaperPublisher)["_source"])
