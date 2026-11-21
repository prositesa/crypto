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
from types import FunctionType, GetSetDescriptorType, MemberDescriptorType, MethodType, ModuleType
from typing import TYPE_CHECKING, cast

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
from trader.risk.paper_config import NativePaperConfigurationOwner, _native_configuration_source
from trader.risk.prepared import _fingerprint
from trader.store import runtime as _collector_store
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.risk_intent import ENTRY_ACTIONS, RiskBook, TradeIntent
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_records import content_hash
from trader_domain.risk_replay import DecisionContextV3
from trader_domain.risk_reservations import OrderBinding, ReservationEvent, ReservationEventKind
from trader_domain.risk_verdict import ApprovedOrderIntent

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable
    from contextlib import AbstractAsyncContextManager
    from types import CellType, CodeType
    from typing import Any, Protocol, TypeIs

    from trader.risk.engine import RiskEngine
    from trader_domain.clock import Clock
    from trader_domain.exec_journal import DispatchRecord
    from trader_domain.exec_machine import OrderRecord
    from trader_domain.risk_reservations import ReservationSpec

    type _PreparedFunction = tuple[
        FunctionType,
        CodeType,
        dict[str, Any],
        tuple[CellType, ...] | None,
        tuple[object, ...],
        tuple[object, ...] | None,
        dict[str, Any] | None,
    ]
    type _CollectionFunctionRole = tuple[
        FunctionType,
        CodeType,
        object,
        tuple[CellType, ...] | None,
        tuple[object, ...],
        tuple[object, ...] | None,
        object,
        tuple[tuple[str, object], ...],
    ]
    type _RuntimeCollectionRows = tuple[tuple[str, _CollectionFunctionRole], ...]
    type _StoreCollectionPublication = tuple[
        ModuleType, dict[str, object], tuple[object, ...], tuple[_CollectionFunctionRole, ...]
    ]
    type _PreparedLeases = dict[
        int, tuple[weakref.ReferenceType[NativePaperPreparedEntry], _Capture]
    ]
    type _EntryLoans = weakref.WeakKeyDictionary[
        _EntryLoan,
        tuple[_Capture, _EntryPlanMetadata, object, _EntryPlanData, int, ReservationEvent],
    ]

    class _EntryChecker(Protocol):
        def __call__(self, loan: object, *, caller: bool, current: bool = True) -> _EntryLoan: ...

    type _PreparedCaptureBuilder = Callable[
        [_PreparedLeases, FunctionType, _PreparedFunction, FunctionType, _PreparedFunction],
        Callable[[NativePaperPreparedEntry], _Capture],
    ]
    type _PreparedObservationBuilder = Callable[
        [_PreparedLeases, FunctionType, _PreparedFunction, FunctionType, _PreparedFunction],
        Callable[[RiskEngine, TradeIntent], AsyncIterator[NativePaperPreparedEntry]],
    ]
    type _EntryClaimBuilder = Callable[
        [
            _EntryLoans,
            dict[int, weakref.ReferenceType[NativePaperPreparedEntry]],
            weakref.WeakSet[object],
            FunctionType,
            _PreparedFunction,
            FunctionType,
            _PreparedFunction,
        ],
        Callable[[NativePaperPreparedEntry, object], _EntryLoan],
    ]
    type _EntryCheckBuilder = Callable[
        [_EntryLoans, FunctionType, _PreparedFunction, FunctionType, _PreparedFunction],
        _EntryChecker,
    ]
    type _EntryFinishBuilder = Callable[
        [_EntryLoans, FunctionType, _PreparedFunction, FunctionType, _PreparedFunction],
        Callable[[object], None],
    ]


_PREPARED_NATIVE_TYPE: Callable[[object], type[object]] = ().__class__.__class__
_PREPARED_NATIVE_TUPLE: type[tuple[object, ...]] = ().__class__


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
    system_worker: tuple[_Surface, ...] | None = None
    query_boot: tuple[FunctionType, FunctionType, FunctionType] | None = None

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
        cast("tuple[_Surface, ...] | None", namespace.get("_SYSTEM_WORKER_SURFACES"))
        if "_check_system_workers" in vars(cls)
        else None,
        cast(
            "tuple[FunctionType, FunctionType, FunctionType]",
            namespace.get("_NATIVE_QUERY_BOOT_ROLES"),
        ),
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


def _runtime_collection_snapshot(
    expected_constructor: FunctionType,
    modules: dict[str, ModuleType] = sys.modules,
    kind: Callable[[object], type[object]] = type,
    module_kind: type[ModuleType] = ModuleType,
    function_kind: type[FunctionType] = FunctionType,
) -> _RuntimeCollectionRows:
    tuple_of: type[tuple[object, ...]] = ().__class__
    items_of: type[tuple[tuple[str, object], ...]] = ().__class__
    rows_of: type[_RuntimeCollectionRows] = ().__class__
    module = modules.get("trader.sys.service.paper_runtime")
    if module is None or kind(module) is not module_kind:
        raise InvalidCommit("PAPER_PREPARATION_CANONICAL_MODULE_REQUIRED")
    runtime_home = module.__dict__
    rows: list[tuple[str, _CollectionFunctionRole]] = []
    for name in (
        "_OPEN_FROM_STORE",
        "_REQUIRE_STORE_ORIGIN",
        "_COLLECTOR_STORE_ORIGIN",
        "_STORE_OPEN_PAPER",
    ):
        candidate = runtime_home[name]
        if kind(candidate) is not function_kind:
            raise InvalidCommit("PAPER_PREPARATION_ORIGINAL_STORAGE_REQUIRED")
        fn: FunctionType = candidate
        if name == "_STORE_OPEN_PAPER" and fn is not expected_constructor:
            raise InvalidCommit("PAPER_RUNTIME_ORIGINAL_STORE_OPEN_REQUIRED")
        rows.append(
            (
                name,
                (
                    fn,
                    fn.__code__,
                    fn.__globals__,
                    fn.__closure__,
                    tuple_of(cell.cell_contents for cell in fn.__closure__ or ()),
                    fn.__defaults__,
                    fn.__kwdefaults__,
                    items_of((fn.__kwdefaults__ or {}).items()),
                ),
            )
        )
    return rows_of(rows)


def _runtime_collection_current(
    rows: _RuntimeCollectionRows,
    modules: dict[str, ModuleType] = sys.modules,
    kind: Callable[[object], type[object]] = type,
    module_kind: type[ModuleType] = ModuleType,
    function_kind: type[FunctionType] = FunctionType,
) -> bool:
    checks_of: type[tuple[bool, ...]] = ().__class__
    module = modules.get("trader.sys.service.paper_runtime")
    if module is None or kind(module) is not module_kind:
        return False
    runtime_home = module.__dict__
    for name, row in rows:
        candidate, code, home, cells, values, defaults, keywords, items = row
        fn: FunctionType = candidate
        if (
            kind(fn) is not function_kind
            or runtime_home.get(name) is not candidate
            or fn.__code__ is not code
            or fn.__globals__ is not home
            or fn.__closure__ is not cells
            or fn.__defaults__ is not defaults
            or fn.__kwdefaults__ is not keywords
            or (fn.__closure__ or ()).__len__() != values.__len__()
            or True
            in checks_of(
                cell.cell_contents is not original.__next__()
                for original in (values.__iter__(),)
                for cell in fn.__closure__ or ()
            )
            or (fn.__kwdefaults__ or {}).__len__() != items.__len__()
            or True
            in checks_of((fn.__kwdefaults__ or {}).get(key) is not value for key, value in items)
        ):
            return False
    return True


def _complete_runtime_collection_boundary() -> tuple[
    FunctionType,
    _PreparedFunction,
    Callable[[FunctionType], _RuntimeCollectionRows],
    Callable[[_RuntimeCollectionRows], bool],
    FunctionType,
    type[tuple[object, ...]],
]:
    tuple_of: type[tuple[object, ...]] = ().__class__
    original_store = _earlier_store_publication()
    original_constructor = original_store[3][1][0]
    collection_bindings = (
        ("_runtime_collection_snapshot", _runtime_collection_snapshot),
        ("_runtime_collection_current", _runtime_collection_current),
    )
    collection_roles = (
        tuple(
            (
                fn,
                fn.__code__,
                fn.__globals__,
                fn.__closure__,
                tuple(cell.cell_contents for cell in fn.__closure__ or ()),
                fn.__defaults__,
                fn.__kwdefaults__,
                tuple((fn.__kwdefaults__ or {}).items()),
            )
            for _, fn in collection_bindings
        )
        + original_store[3]
    )
    collection_home = globals()
    collection_snapshot, collection_current = collection_bindings[0][1], collection_bindings[1][1]

    def current() -> bool:
        for name, fn in collection_bindings:
            if collection_home.get(name) is not fn:
                return False
        for fn, code, home, cells, values, defaults, keywords, items in collection_roles:
            if (
                fn.__code__ is not code
                or fn.__globals__ is not home
                or fn.__closure__ is not cells
                or fn.__defaults__ is not defaults
                or fn.__kwdefaults__ is not keywords
                or (fn.__closure__ or ()).__len__() != values.__len__()
                or True
                in tuple_of(
                    cell.cell_contents is not original.__next__()
                    for original in (values.__iter__(),)
                    for cell in fn.__closure__ or ()
                )
                or (fn.__kwdefaults__ or {}).__len__() != items.__len__()
                or True
                in tuple_of((fn.__kwdefaults__ or {}).get(key) is not value for key, value in items)
            ):
                return False
        return True

    function: object = current
    if not isinstance(function, FunctionType):
        raise InvalidCommit("PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED")
    role: _PreparedFunction = (
        function,
        function.__code__,
        function.__globals__,
        function.__closure__,
        tuple(cell.cell_contents for cell in function.__closure__ or ()),
        function.__defaults__,
        function.__kwdefaults__,
    )
    return function, role, collection_snapshot, collection_current, original_constructor, tuple_of


def _make_runtime_declaration() -> tuple[  # noqa: C901 -- One defining completion owns the finite optional SYSTEM foreign-role witness, never another grant registry.
    Callable[[], _RuntimeMetadata], Callable[[_RuntimeMetadata], bool]
]:
    # Closed successful defining-completion origins, not a public register(type,
    # callbacks) hook. A separately constructed capsule has no issued origin.
    issued: weakref.WeakKeyDictionary[_RuntimeMetadata, _RuntimeCollectionRows] = (
        weakref.WeakKeyDictionary()
    )
    systems: weakref.WeakKeyDictionary[
        _RuntimeMetadata,
        tuple[tuple[_Surface, ...] | None, tuple[tuple[object, ...], ...]],
    ] = weakref.WeakKeyDictionary()
    queries: weakref.WeakKeyDictionary[
        _RuntimeMetadata, tuple[object, tuple[tuple[object, ...], ...]]
    ] = weakref.WeakKeyDictionary()
    (
        collection_check,
        collection_check_role,
        collection_snapshot,
        collection_current,
        original_constructor,
        tuple_of,
    ) = _complete_runtime_collection_boundary()
    metadata_kind = _RuntimeMetadata
    query_slot, system_slot = (
        cast("MemberDescriptorType", vars(metadata_kind)["query_boot"]),
        cast("MemberDescriptorType", vars(metadata_kind)["system_worker"]),
    )
    surface_kind = _Surface
    surface_slots = tuple(
        cast("MemberDescriptorType", vars(surface_kind)[name])
        for name in ("cls", "mro", "slots", "functions")
    )
    surface_layout, surface_mro, surface_check = (
        tuple(vars(surface_kind).items()),
        surface_kind.__mro__,
        surface_kind.check,
    )
    surface_code, surface_globals = surface_check.__code__, surface_check.__globals__

    def system_snapshot(
        value: tuple[_Surface, ...] | None,
    ) -> tuple[tuple[_Surface, ...] | None, tuple[tuple[object, ...], ...]]:
        if value is None:
            return None, ()
        if type(value) is not tuple or len(value) != len(
            ("job", "future", "pool", "event", "thread")
        ):
            raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_FOREIGN_WORKER_DECLARATION_REQUIRED")
        if any(type(surface) is not surface_kind for surface in value):
            raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_FOREIGN_WORKER_SURFACE_REQUIRED")
        return (
            value,
            tuple(
                tuple(slot.__get__(surface, surface_kind) for slot in surface_slots)
                for surface in value
            ),
        )

    def query_snapshot(value: object) -> tuple[object, tuple[tuple[object, ...], ...]]:
        if (
            type(value) is not tuple
            or len(value) != len(("issuer", "getter", "original"))
            or any(type(fn) is not FunctionType for fn in value)
        ):
            raise InvalidCommit("PAPER_PRIMARY_QUERY_ORIGINAL_BOOT_ROLES_REQUIRED")
        return value, tuple(
            (
                fn,
                fn.__code__,
                fn.__globals__,
                fn.__defaults__,
                fn.__kwdefaults__,
                fn.__closure__,
                tuple(cell.cell_contents for cell in (fn.__closure__ or ())),
            )
            for fn in value
        )

    def query_current(metadata: _RuntimeMetadata) -> bool:
        expected = queries.get(metadata)
        if expected is None or vars(metadata_kind).get("query_boot") is not query_slot:
            return False
        value = cast(
            "tuple[FunctionType, FunctionType, FunctionType]",
            query_slot.__get__(metadata, metadata_kind),
        )
        module = sys.modules.get("trader.sys.service.paper_runtime")
        if type(module) is not ModuleType or value is not expected[0]:
            return False
        namespace = vars(module)
        if namespace.get("_NATIVE_QUERY_BOOT_ROLES") is not value or any(
            namespace.get(name) is not fn
            for name, fn in zip(
                (
                    "_ISSUE_NATIVE_QUERY_BOOT",
                    "_REQUIRE_NATIVE_QUERY_BOOT",
                    "_CHECK_NATIVE_QUERY_BOOT",
                ),
                value,
                strict=True,
            )
        ):
            return False
        actual = query_snapshot(value)
        return all(
            all(left is right for left, right in zip(current[:-1], baseline[:-1], strict=True))
            and all(
                left is right
                for left, right in zip(
                    cast("tuple[object, ...]", current[-1]),
                    cast("tuple[object, ...]", baseline[-1]),
                    strict=True,
                )
            )
            for current, baseline in zip(actual[1], expected[1], strict=True)
        )

    def declare() -> _RuntimeMetadata:
        if (
            collection_check.__code__ is not collection_check_role[1]
            or collection_check.__globals__ is not collection_check_role[2]
            or collection_check.__closure__ is not collection_check_role[3]
            or collection_check.__defaults__ is not collection_check_role[5]
            or collection_check.__kwdefaults__ is not collection_check_role[6]
            or True
            in tuple_of(
                cell.cell_contents is not original.__next__()
                for original in (collection_check_role[4].__iter__(),)
                for cell in collection_check.__closure__ or ()
            )
            or not collection_check()
        ):
            raise InvalidCommit("PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED")
        result = _capture_runtime_declaration()
        systems[result] = system_snapshot(system_slot.__get__(result, metadata_kind))
        queries[result] = query_snapshot(query_slot.__get__(result, metadata_kind))
        issued[result] = collection_snapshot(original_constructor)
        return result

    def contains(metadata: _RuntimeMetadata) -> bool:  # noqa: PLR0911 -- Refuse each changed original field before any affected getter/call.
        if (
            metadata not in issued
            or collection_check.__code__ is not collection_check_role[1]
            or collection_check.__globals__ is not collection_check_role[2]
            or collection_check.__closure__ is not collection_check_role[3]
            or collection_check.__defaults__ is not collection_check_role[5]
            or collection_check.__kwdefaults__ is not collection_check_role[6]
            or True
            in tuple_of(
                cell.cell_contents is not original.__next__()
                for original in (collection_check_role[4].__iter__(),)
                for cell in collection_check.__closure__ or ()
            )
            or not collection_check()
        ):
            return False
        if not collection_current(issued[metadata]):
            return False
        if not query_current(metadata):
            return False
        expected = systems.get(metadata)
        if (
            expected is None
            or type(metadata) is not metadata_kind
            or vars(metadata_kind).get("system_worker") is not system_slot
            or surface_kind.__mro__ != surface_mro
            or any(vars(surface_kind).get(name) is not value for name, value in surface_layout)
            or surface_check.__code__ is not surface_code
            or surface_check.__globals__ is not surface_globals
        ):
            return False
        value = system_slot.__get__(metadata, metadata_kind)
        if value is not expected[0]:
            return False
        if value is None:
            return True
        module = sys.modules.get("trader.sys.service.paper_runtime")
        if (
            type(module) is not ModuleType
            or vars(module).get("_SYSTEM_WORKER_SURFACES") is not value
        ):
            return False
        actual = system_snapshot(value)
        if any(
            vars(module).get(name) is not baseline[0]
            for name, baseline in zip(
                ("RetainedJob", "Future", "ThreadPoolExecutor", "Event", "Thread"),
                expected[1],
                strict=True,
            )
        ):
            return False
        if any(
            current is not original
            for group, baseline in zip(actual[1], expected[1], strict=True)
            for current, original in zip(group, baseline, strict=True)
        ):
            return False
        for surface in cast("tuple[_Surface, ...]", value):
            surface_check(surface)
        return True

    return declare, contains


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
    surface = _surface(cls, ("_prepared_original_carrier", "_native_collection_carrier"))
    if dict(surface.slots).get("_retained_entry_root") is not retained:
        raise InvalidCommit("PAPER_PREPARATION_ORIGINAL_REVALIDATION_REQUIRED")
    return _EngineMetadata(surface, retained)


def _prepared_engine_carrier(public: FunctionType) -> MethodType:
    kind: Callable[[object], type[object]] = ().__class__.__class__
    native_tuple: type[tuple[object, ...]] = ().__class__
    if kind(public) is not (lambda: None).__class__:
        raise InvalidCommit("PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED")
    if kind(public.__dict__) is not {}.__class__ or "__wrapped__" not in public.__dict__:
        raise InvalidCommit("PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED")
    inner = public.__dict__["__wrapped__"]
    if kind(inner) is not (lambda: None).__class__:
        raise InvalidCommit("PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED")
    return MethodType(
        _prepared_function_current,
        native_tuple(
            (
                function,
                function.__code__,
                function.__globals__,
                function.__closure__,
                native_tuple(cell.cell_contents for cell in function.__closure__ or ()),
                function.__defaults__,
                function.__kwdefaults__,
            )
            for function in (public, inner)
        ),
    )


def _prepared_is_tuple(value: object) -> TypeIs[tuple[object, ...]]:
    return ().__class__.__class__(value) is ().__class__


def _prepared_is_function(value: object) -> TypeIs[FunctionType]:
    return ().__class__.__class__(value) is (lambda: None).__class__


def _prepared_is_method(value: object) -> TypeIs[MethodType]:
    return ().__class__.__class__(value) is (lambda: None).__get__((), ().__class__).__class__


def _prepared_is_function_record(value: object) -> TypeIs[_PreparedFunction]:
    if (
        not _prepared_is_tuple(value)
        or value.__len__()
        != ("function", "code", "globals", "closure", "cells", "defaults", "keywords").__len__()
    ):
        return False
    function = value[0]
    return (
        _prepared_is_function(function)
        and value[1] is function.__code__
        and value[2] is function.__globals__
        and value[3] is function.__closure__
        and _prepared_is_tuple(value[4])
        and value[5] is function.__defaults__
        and value[6] is function.__kwdefaults__
    )


def _prepared_engine_carrier_current(surface: _Surface | None) -> None:
    if surface is None:
        return
    kind: Callable[[object], type[object]] = ().__class__.__class__
    native_tuple: type[tuple[object, ...]] = ().__class__
    native_dict: type[dict[str, object]] = {}.__class__
    native_metaclass: object = ().__class__.__class__
    if (
        kind(surface) is not _Surface
        or kind(surface.cls) is not native_metaclass
        or kind(surface.slots) is not ().__class__
        or True
        in native_tuple(
            kind(pair) is not ().__class__
            or pair.__len__() != ("name", "value").__len__()
            or kind(pair[0]) is not "".__class__
            for pair in surface.slots
        )
    ):
        raise InvalidCommit("PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED")
    retained: dict[str, object] = native_dict(surface.slots)
    if "_prepared_original_carrier" not in retained:
        raise InvalidCommit("PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED")
    carrier = retained["_prepared_original_carrier"]
    if (
        not _prepared_is_method(carrier)
        or "_prepared_original_carrier" not in surface.cls.__dict__
        or surface.cls.__dict__["_prepared_original_carrier"] is not carrier
        or carrier.__func__ is not _prepared_function_current
    ):
        raise InvalidCommit("PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED")
    records = carrier.__self__
    if not _prepared_is_tuple(records) or records.__len__() != ("public", "inner").__len__():
        raise InvalidCommit("PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED")
    public, inner = records
    if (
        not _prepared_is_function_record(public)
        or not _prepared_is_function_record(inner)
        or not _prepared_function_current(public[0], public)
        or not _prepared_function_current(inner[0], inner)
        or retained.get("prepare_paper_entry") is not public[0]
        or kind(public[0].__dict__) is not {}.__class__
        or public[0].__dict__.get("__wrapped__") is not inner[0]
    ):
        raise InvalidCommit("PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED")


def _earlier_store_publication() -> _StoreCollectionPublication:
    native_type: Callable[[object], type[object]] = ().__class__.__class__
    # Earlier parent-issued Store publication, never a matching first-consumer export.
    parent_metadata = _operating_metadata
    if parent_metadata is None or type(parent_metadata) is not tuple:
        raise InvalidCommit("PAPER_INPUTS_STORE_DEFINING_COMPLETION_REQUIRED")
    declaration_role = parent_metadata[5][0][1]
    completed = (
        value
        for name, value in zip(
            declaration_role[0].__code__.co_freevars, declaration_role[4], strict=True
        )
        if name == "completed"
    ).__next__()
    nominated = completed.get("store")
    if type(nominated) is not parent_metadata[2]:
        raise InvalidCommit("PAPER_INPUTS_STORE_DEFINING_COMPLETION_REQUIRED")
    publication: _StoreCollectionPublication = completed["store"]
    retained_publication: _StoreCollectionPublication = publication
    if publication is not nominated or tuple.__len__(retained_publication) != len(
        ("module", "home", "declaration", "roles")
    ):
        raise InvalidCommit("PAPER_INPUTS_STORE_DEFINING_COMPLETION_REQUIRED")
    original_roles = retained_publication[3]
    for fn, code, home, cells, values, defaults, keywords, items in original_roles:
        if (
            native_type(fn) is not FunctionType
            or fn.__code__ is not code
            or fn.__globals__ is not home
            or fn.__closure__ is not cells
            or fn.__defaults__ is not defaults
            or fn.__kwdefaults__ is not keywords
            or len(fn.__closure__ or ()) != len(values)
            or any(
                cell.cell_contents is not value
                for cell, value in zip(fn.__closure__ or (), values, strict=True)
            )
            or len(fn.__kwdefaults__ or {}) != len(items)
            or any((fn.__kwdefaults__ or {}).get(key) is not value for key, value in items)
        ):
            raise InvalidCommit("PAPER_INPUTS_STORE_DEFINING_COMPLETION_REQUIRED")
    return retained_publication


def _complete_engine_collection_selector() -> tuple[FunctionType, _PreparedFunction]:
    store_module, store_home, store_declaration, original_roles = _earlier_store_publication()
    store_canonical = original_roles[0][0]
    held_canonical: FunctionType = store_canonical
    store_selector = original_roles[2][0]
    if (
        store_module is not _collector_store
        or vars(store_module) is not store_home
        or store_home.get("_PAPER_SERVICE_OPEN_ORIGINALS") is not store_declaration
        or store_home.get("_PAPER_SERVICE_PROVIDER_CANONICAL") is not store_canonical
    ):
        raise InvalidCommit("PAPER_INPUTS_STORE_DEFINING_COMPLETION_REQUIRED")
    held_canonical(store_declaration)
    defining_operations = (held_canonical, store_selector, _runtime_storage)
    defining_roles = tuple(
        (
            fn,
            fn.__code__,
            fn.__globals__,
            fn.__closure__,
            tuple(cell.cell_contents for cell in fn.__closure__ or ()),
            fn.__defaults__,
            fn.__kwdefaults__,
            tuple((fn.__kwdefaults__ or {}).items()),
        )
        for fn in defining_operations
    )
    native_type, native_function, native_tuple = type, FunctionType, tuple
    native_any, native_zip, native_len, native_vars = any, zip, len, vars
    runtime_storage = _runtime_storage

    def collection_for_engine(engine: object) -> object:
        # This function is held/censed by the SAME earlier Engine metadata completion.
        for fn, code, home, cells, values, defaults, keywords, items in defining_roles:
            if (
                native_type(fn) is not native_function
                or fn.__code__ is not code
                or fn.__globals__ is not home
                or fn.__closure__ is not cells
                or fn.__defaults__ is not defaults
                or fn.__kwdefaults__ is not keywords
                or native_len(fn.__closure__ or ()) != native_len(values)
                or native_any(
                    cell.cell_contents is not value
                    for cell, value in native_zip(fn.__closure__ or (), values, strict=True)
                )
                or native_len(fn.__kwdefaults__ or {}) != native_len(items)
                or native_any(
                    (fn.__kwdefaults__ or {}).get(key) is not value for key, value in items
                )
            ):
                raise InvalidCommit("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        if (
            native_vars(store_module) is not store_home
            or store_home.get("_PAPER_SERVICE_OPEN_ORIGINALS") is not store_declaration
            or store_home.get("_PAPER_SERVICE_PROVIDER_CANONICAL") is not store_canonical
        ):
            raise InvalidCommit("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        held_canonical(store_declaration)
        selected = store_selector(engine)
        if selected is None:
            return None
        if native_type(selected) is not native_tuple or native_len(selected) != native_len(
            ("preview", "runtime", "repository", "collect")
        ):
            raise InvalidCommit("PAPER_INPUTS_ISSUED_SERVICE_OWNER_REQUIRED")
        preview, runtime, repository, collect = selected
        runtime_module = _module("trader.sys.service.paper_runtime")
        runtime_home = native_vars(runtime_module)
        metadata = runtime_home.get("_NATIVE_PAPER_PREPARATION_METADATA")
        if metadata is None or native_type(metadata) is not _RuntimeMetadata:
            raise InvalidCommit("PAPER_PREPARATION_RUNTIME_METADATA_REQUIRED")
        retained_metadata: _RuntimeMetadata = metadata
        storage = runtime_storage(retained_metadata, runtime)
        store = retained_metadata.store_origin(runtime)
        if (
            runtime_home["_COLLECTOR_STORE_ORIGIN"](runtime, store_selector) is not store
            or storage.get("repository") is not repository
            or storage.get("_startup_result") is not repository
        ):
            raise InvalidCommit("PAPER_INPUTS_SAME_RUNTIME_REQUIRED")
        return preview, collect

    collection_function: object = collection_for_engine
    if type(collection_function) is not FunctionType:
        raise InvalidCommit("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
    collection_role = (
        collection_function,
        collection_function.__code__,
        collection_function.__globals__,
        collection_function.__closure__,
        tuple(cell.cell_contents for cell in collection_function.__closure__ or ()),
        collection_function.__defaults__,
        collection_function.__kwdefaults__,
    )
    return collection_function, collection_role


def _make_engine_completion(
    registry_current: FunctionType,
    registry_role: _PreparedFunction,
    verifier: FunctionType,
    verifier_role: _PreparedFunction,
    native_current: FunctionType,
) -> tuple[
    Callable[[], _EngineMetadata], Callable[[_EngineMetadata], tuple[_Surface, FunctionType] | None]
]:
    # Only this zero-argument defining completion mints an origin. Weak values
    # avoid a registry->function globals->canonical capsule key cycle.
    issued: weakref.WeakKeyDictionary[
        _EngineMetadata,
        tuple[weakref.ReferenceType[_Surface], weakref.ReferenceType[FunctionType]],
    ] = weakref.WeakKeyDictionary()
    collection_function, collection_role = _complete_engine_collection_selector()
    constructor = _declare_native_paper_entry_engine
    code, namespace, metadata_type = constructor.__code__, constructor.__globals__, _EngineMetadata
    completed = False
    native_role: _PreparedFunction = (
        native_current,
        native_current.__code__,
        native_current.__globals__,
        native_current.__closure__,
        tuple(cell.cell_contents for cell in native_current.__closure__ or ()),
        native_current.__defaults__,
        native_current.__kwdefaults__,
    )

    def complete() -> _EngineMetadata:
        nonlocal completed
        if (
            completed
            or constructor.__code__ is not code
            or constructor.__globals__ is not namespace
            or namespace.get("_declare_native_paper_entry_engine") is not constructor
        ):
            raise InvalidCommit("PAPER_PREPARATION_ENGINE_ALREADY_COMPLETED")
        native_kinds: tuple[object, object] = (().__class__.__class__, (lambda: None).__class__)
        if (
            (native_type := _PREPARED_NATIVE_TYPE) is not ().__class__.__class__
            or (native_tuple := _PREPARED_NATIVE_TUPLE) is not ().__class__
            or native_type(defining_home := (lambda: None).__globals__) is not {}.__class__
            or (
                (module_kind := ModuleType) is None
                or native_type(module_kind) is not native_kinds[0]
            )
            or (not module_kind.__flags__ & 1 << 8)
            or module_kind.__flags__ & 1 << 9
            or (module_kind.__name__ != "module")
            or (module_kind.__mro__.__len__() != ("module", "object").__len__())
            or (module_kind.__mro__[1] is not ().__class__.__base__)
            or (
                (sys_module := defining_home.get("sys")) is None
                or native_type(sys_module) is not module_kind
            )
            or (
                (sys_frame := sys_module.__dict__.get("_getframe")) is None
                or native_type(sys_frame) is not [].append.__class__
            )
            or (sys_frame.__name__ != "_getframe")
            or (sys_frame.__self__ is not sys_module)
            or (
                (module_cache := sys_module.__dict__.get("modules")) is None
                or native_type(module_cache) is not {}.__class__
            )
            or (
                (canonical_source := module_cache.get("trader.risk.paper_prepared")) is None
                or native_type(canonical_source) is not module_kind
            )
            or (
                (canonical_parent := module_cache.get("trader.risk")) is None
                or native_type(canonical_parent) is not module_kind
            )
            or (
                (canonical_native := module_cache.get("trader.risk.native_paper")) is None
                or native_type(canonical_native) is not module_kind
            )
            or (
                (preparation_home := canonical_source.__dict__) is None
                or native_type(preparation_home) is not {}.__class__
            )
            or (preparation_home is not defining_home)
            or (native_type(_ENGINE_METADATA_CHECK) is not (native_function := native_kinds[1]))
            or (
                "_operating_parent" not in preparation_home
                or preparation_home["_operating_parent"] is not canonical_parent
            )
            or (
                "_operating_native_module" not in preparation_home
                or preparation_home["_operating_native_module"] is not canonical_native
            )
            or ("_operating_metadata" not in preparation_home)
            or (
                (parent_metadata := preparation_home["_operating_metadata"]) is None
                or native_type(parent_metadata) is not native_tuple
            )
            or (
                parent_metadata.__len__()
                != (
                    "module",
                    "namespace",
                    "kind",
                    "mro",
                    "image",
                    "operations",
                    "helpers",
                ).__len__()
            )
            or (
                "_NATIVE_OPERATING_EXECUTION_PARENT_METADATA" not in canonical_native.__dict__
                or canonical_native.__dict__["_NATIVE_OPERATING_EXECUTION_PARENT_METADATA"]
                is not parent_metadata
            )
            or (
                "_NATIVE_OPERATING_EXECUTION_ORIGIN" not in canonical_native.__dict__
                or canonical_native.__dict__["_NATIVE_OPERATING_EXECUTION_ORIGIN"]
                is not preparation_home.get("_operating_origin")
            )
            or (
                "ModuleType" not in preparation_home
                or native_type(parent_metadata[0]) is not preparation_home["ModuleType"]
            )
            or (
                (parent_home := parent_metadata[1]) is None
                or native_type(parent_home) is not {}.__class__
            )
            or (parent_metadata[0] is not canonical_parent)
            or (parent_home is not canonical_parent.__dict__)
            or (parent_metadata[0].__dict__ is not parent_home)
            or (
                "_NATIVE_OPERATING_EXECUTION_ORIGIN_METADATA" not in parent_home
                or parent_home["_NATIVE_OPERATING_EXECUTION_ORIGIN_METADATA"] is not parent_metadata
            )
            or (
                "_operating_parent" not in preparation_home
                or parent_metadata[0] is not preparation_home["_operating_parent"]
            )
            or (
                "_operating_home" not in preparation_home
                or parent_home is not preparation_home["_operating_home"]
            )
            or (native_type(parent_metadata[5]) is not native_tuple)
            or (parent_metadata[5].__len__() != ("declare", "require").__len__())
            or (native_type(parent_metadata[6]) is not native_tuple)
            or (parent_metadata[6].__len__() != ("check", "role").__len__())
            or (
                True
                in native_tuple(
                    native_type(pair) is not native_tuple
                    or pair.__len__() != ("name", "role").__len__()
                    or native_type(pair[0]) is not "".__class__
                    or (native_type(pair[1]) is not native_tuple)
                    or (
                        pair[1].__len__()
                        != (
                            "function",
                            "code",
                            "globals",
                            "closure",
                            "cells",
                            "defaults",
                            "keywords",
                            "items",
                        ).__len__()
                    )
                    or (pair[0] not in parent_home or parent_home[pair[0]] is not pair[1][0])
                    for pair in parent_metadata[5]
                )
            )
            or (parent_metadata[5][0][0] != "_declare_native_operating_execution_origin")
            or (parent_metadata[5][1][0] != "_require_native_operating_execution_origin")
            or (
                True
                in native_tuple(
                    native_type(role) is not native_tuple
                    or role.__len__()
                    != (
                        "function",
                        "code",
                        "globals",
                        "closure",
                        "cells",
                        "defaults",
                        "keywords",
                        "items",
                    ).__len__()
                    or native_type(role[0]) is not native_function
                    or (role[0].__code__ is not role[1])
                    or (role[0].__globals__ is not role[2])
                    or (role[0].__closure__ is not role[3])
                    or (native_type(role[4]) is not native_tuple)
                    or ((role[0].__closure__ or ()).__len__() != role[4].__len__())
                    or (
                        True
                        in native_tuple(
                            cell.cell_contents is not values.__next__()
                            for values in (role[4].__iter__(),)
                            for cell in role[0].__closure__ or ()
                        )
                    )
                    or (role[0].__defaults__ is not None)
                    or (role[0].__kwdefaults__ is not None)
                    or (role[5] is not None)
                    or (role[6] is not None)
                    or (native_type(role[7]) is not native_tuple)
                    or (role[7].__len__() != 0)
                    for role in native_tuple(pair[1] for pair in parent_metadata[5])
                    + parent_metadata[6]
                )
            )
            or (
                "_operating_origin" not in preparation_home
                or (native_origin := parent_metadata[5][1][1][0]())
                is not preparation_home["_operating_origin"]
            )
            or (native_type(native_origin) is not parent_metadata[2])
            or (
                "ModuleType" not in preparation_home
                or native_type(native_module := native_origin[0])
                is not preparation_home["ModuleType"]
            )
            or (native_module is not canonical_native)
            or (
                (native_home := native_origin[1]) is None
                or native_type(native_home) is not {}.__class__
            )
            or (native_module.__dict__ is not native_home)
            or (
                "_NATIVE_OPERATING_EXECUTION_ORIGIN" not in native_home
                or native_home["_NATIVE_OPERATING_EXECUTION_ORIGIN"] is not native_origin
            )
            or (
                "_NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION" not in native_home
                or native_home["_NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION"] is not native_origin[2]
            )
            or (native_type(native_origin[3]) is not native_tuple)
            or (native_origin[3].__len__() != ("check", "require").__len__())
            or (
                True
                in native_tuple(
                    native_type(role) is not native_tuple
                    or role.__len__()
                    != (
                        "function",
                        "code",
                        "globals",
                        "closure",
                        "cells",
                        "defaults",
                        "keywords",
                        "items",
                    ).__len__()
                    or native_type(role[0]) is not native_function
                    or (role[0].__code__ is not role[1])
                    or (role[0].__globals__ is not role[2])
                    or (role[0].__closure__ is not role[3])
                    or (native_type(role[4]) is not native_tuple)
                    or ((role[0].__closure__ or ()).__len__() != role[4].__len__())
                    or (
                        True
                        in native_tuple(
                            cell.cell_contents is not values.__next__()
                            for values in (role[4].__iter__(),)
                            for cell in role[0].__closure__ or ()
                        )
                    )
                    or (role[0].__defaults__ is not None)
                    or (role[0].__kwdefaults__ is not None)
                    or (role[5] is not None)
                    or (role[6] is not None)
                    or (native_type(role[7]) is not native_tuple)
                    or (role[7].__len__() != 0)
                    for role in native_origin[3]
                )
            )
            or (
                "_system_execution_originals" not in native_home
                or native_home["_system_execution_originals"] is not native_origin[3][0][0]
            )
            or (
                "_require_native_paper_system_execution" not in native_home
                or native_home["_require_native_paper_system_execution"]
                is not native_origin[3][1][0]
            )
            or (native_origin[3][0][0]() is not None)
            or (
                (
                    actual_native_current := native_origin[3][1][0](
                        native_origin[2], "_operating_preparation_current"
                    )
                )
                is None
                or native_type(actual_native_current) is not native_function
            )
            or (actual_native_current(), False)[1]
            or (verifier is not verifier_role[0])
            or (verifier.__code__ is not verifier_role[1])
            or (verifier.__globals__ is not verifier_role[2])
            or (verifier.__closure__ is not None)
            or (verifier.__defaults__ is not None)
            or (verifier.__kwdefaults__ is not None)
            or (not verifier(registry_current, registry_role))
            or (not verifier(native_current, native_role))
        ):
            raise InvalidCommit("PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED")
        registry_current()
        original_row = native_current()
        held = {
            name: role[1:]
            for role in original_row[3]
            for name in (role[0],)
            if name
            in (
                "_prepared_registry_current",
                "_prepared_function_current",
                "_prepare_native_paper_entry",
                "_prepare_native_paper_entry.__wrapped__",
            )
        }
        engine_module = _module("trader.risk.engine")
        engine_namespace = vars(engine_module)
        kind = engine_namespace.get("RiskEngine")
        builder = engine_namespace.get("_build_native_paper_preparation_entry")
        if type(kind) is not type or type(builder) is not FunctionType:
            raise InvalidCommit("PAPER_PREPARATION_ORIGINAL_ENGINE_REQUIRED")
        original = vars(kind).get("prepare_paper_entry")
        if (
            type(original) is not FunctionType
            or builder.__globals__ is not engine_namespace
            or original.__code__ is not held["_prepare_native_paper_entry"][1]
            or original.__globals__ is not held["_prepare_native_paper_entry"][2]
        ):
            raise InvalidCommit("PAPER_PREPARATION_ORIGINAL_ENGINE_REQUIRED")
        actual_entry = builder(
            original,
            tuple(
                held[name]
                for name in (
                    "_prepared_registry_current",
                    "_prepared_function_current",
                    "_prepare_native_paper_entry",
                    "_prepare_native_paper_entry.__wrapped__",
                )
            ),
        )
        if type(actual_entry) is not FunctionType:
            raise InvalidCommit("PAPER_PREPARATION_ORIGINAL_ENGINE_REQUIRED")
        type.__setattr__(kind, "prepare_paper_entry", actual_entry)
        type.__setattr__(kind, "_prepared_original_carrier", _prepared_engine_carrier(actual_entry))
        type.__setattr__(kind, "_native_collection_carrier", MethodType(collection_function, ()))
        completed = True
        result: _EngineMetadata = constructor()
        if type(result) is not metadata_type:
            raise InvalidCommit("PAPER_PREPARATION_ORIGINAL_ENGINE_METADATA_REQUIRED")
        surface = _ENGINE_SURFACE_SLOT.__get__(result, metadata_type)
        retained = _ENGINE_RETAINED_SLOT.__get__(result, metadata_type)
        issued[result] = (weakref.ref(surface), weakref.ref(retained))
        return result

    def origin(metadata: _EngineMetadata) -> tuple[_Surface, FunctionType] | None:
        native_kinds: tuple[object, object] = (().__class__.__class__, (lambda: None).__class__)
        if (
            (native_type := _PREPARED_NATIVE_TYPE) is not ().__class__.__class__
            or (native_tuple := _PREPARED_NATIVE_TUPLE) is not ().__class__
            or native_type(defining_home := (lambda: None).__globals__) is not {}.__class__
            or (
                (module_kind := ModuleType) is None
                or native_type(module_kind) is not native_kinds[0]
            )
            or (not module_kind.__flags__ & 1 << 8)
            or module_kind.__flags__ & 1 << 9
            or (module_kind.__name__ != "module")
            or (module_kind.__mro__.__len__() != ("module", "object").__len__())
            or (module_kind.__mro__[1] is not ().__class__.__base__)
            or (
                (sys_module := defining_home.get("sys")) is None
                or native_type(sys_module) is not module_kind
            )
            or (
                (sys_frame := sys_module.__dict__.get("_getframe")) is None
                or native_type(sys_frame) is not [].append.__class__
            )
            or (sys_frame.__name__ != "_getframe")
            or (sys_frame.__self__ is not sys_module)
            or (
                (module_cache := sys_module.__dict__.get("modules")) is None
                or native_type(module_cache) is not {}.__class__
            )
            or (
                (canonical_source := module_cache.get("trader.risk.paper_prepared")) is None
                or native_type(canonical_source) is not module_kind
            )
            or (
                (canonical_parent := module_cache.get("trader.risk")) is None
                or native_type(canonical_parent) is not module_kind
            )
            or (
                (canonical_native := module_cache.get("trader.risk.native_paper")) is None
                or native_type(canonical_native) is not module_kind
            )
            or (
                (preparation_home := canonical_source.__dict__) is None
                or native_type(preparation_home) is not {}.__class__
            )
            or (preparation_home is not defining_home)
            or (native_type(_ENGINE_METADATA_CHECK) is not (native_function := native_kinds[1]))
            or (
                "_operating_parent" not in preparation_home
                or preparation_home["_operating_parent"] is not canonical_parent
            )
            or (
                "_operating_native_module" not in preparation_home
                or preparation_home["_operating_native_module"] is not canonical_native
            )
            or ("_operating_metadata" not in preparation_home)
            or (
                (parent_metadata := preparation_home["_operating_metadata"]) is None
                or native_type(parent_metadata) is not native_tuple
            )
            or (
                parent_metadata.__len__()
                != (
                    "module",
                    "namespace",
                    "kind",
                    "mro",
                    "image",
                    "operations",
                    "helpers",
                ).__len__()
            )
            or (
                "_NATIVE_OPERATING_EXECUTION_PARENT_METADATA" not in canonical_native.__dict__
                or canonical_native.__dict__["_NATIVE_OPERATING_EXECUTION_PARENT_METADATA"]
                is not parent_metadata
            )
            or (
                "_NATIVE_OPERATING_EXECUTION_ORIGIN" not in canonical_native.__dict__
                or canonical_native.__dict__["_NATIVE_OPERATING_EXECUTION_ORIGIN"]
                is not preparation_home.get("_operating_origin")
            )
            or (
                "ModuleType" not in preparation_home
                or native_type(parent_metadata[0]) is not preparation_home["ModuleType"]
            )
            or (
                (parent_home := parent_metadata[1]) is None
                or native_type(parent_home) is not {}.__class__
            )
            or (parent_metadata[0] is not canonical_parent)
            or (parent_home is not canonical_parent.__dict__)
            or (parent_metadata[0].__dict__ is not parent_home)
            or (
                "_NATIVE_OPERATING_EXECUTION_ORIGIN_METADATA" not in parent_home
                or parent_home["_NATIVE_OPERATING_EXECUTION_ORIGIN_METADATA"] is not parent_metadata
            )
            or (
                "_operating_parent" not in preparation_home
                or parent_metadata[0] is not preparation_home["_operating_parent"]
            )
            or (
                "_operating_home" not in preparation_home
                or parent_home is not preparation_home["_operating_home"]
            )
            or (native_type(parent_metadata[5]) is not native_tuple)
            or (parent_metadata[5].__len__() != ("declare", "require").__len__())
            or (native_type(parent_metadata[6]) is not native_tuple)
            or (parent_metadata[6].__len__() != ("check", "role").__len__())
            or (
                True
                in native_tuple(
                    native_type(pair) is not native_tuple
                    or pair.__len__() != ("name", "role").__len__()
                    or native_type(pair[0]) is not "".__class__
                    or (native_type(pair[1]) is not native_tuple)
                    or (
                        pair[1].__len__()
                        != (
                            "function",
                            "code",
                            "globals",
                            "closure",
                            "cells",
                            "defaults",
                            "keywords",
                            "items",
                        ).__len__()
                    )
                    or (pair[0] not in parent_home or parent_home[pair[0]] is not pair[1][0])
                    for pair in parent_metadata[5]
                )
            )
            or (parent_metadata[5][0][0] != "_declare_native_operating_execution_origin")
            or (parent_metadata[5][1][0] != "_require_native_operating_execution_origin")
            or (
                True
                in native_tuple(
                    native_type(role) is not native_tuple
                    or role.__len__()
                    != (
                        "function",
                        "code",
                        "globals",
                        "closure",
                        "cells",
                        "defaults",
                        "keywords",
                        "items",
                    ).__len__()
                    or native_type(role[0]) is not native_function
                    or (role[0].__code__ is not role[1])
                    or (role[0].__globals__ is not role[2])
                    or (role[0].__closure__ is not role[3])
                    or (native_type(role[4]) is not native_tuple)
                    or ((role[0].__closure__ or ()).__len__() != role[4].__len__())
                    or (
                        True
                        in native_tuple(
                            cell.cell_contents is not values.__next__()
                            for values in (role[4].__iter__(),)
                            for cell in role[0].__closure__ or ()
                        )
                    )
                    or (role[0].__defaults__ is not None)
                    or (role[0].__kwdefaults__ is not None)
                    or (role[5] is not None)
                    or (role[6] is not None)
                    or (native_type(role[7]) is not native_tuple)
                    or (role[7].__len__() != 0)
                    for role in native_tuple(pair[1] for pair in parent_metadata[5])
                    + parent_metadata[6]
                )
            )
            or (
                "_operating_origin" not in preparation_home
                or (native_origin := parent_metadata[5][1][1][0]())
                is not preparation_home["_operating_origin"]
            )
            or (native_type(native_origin) is not parent_metadata[2])
            or (
                "ModuleType" not in preparation_home
                or native_type(native_module := native_origin[0])
                is not preparation_home["ModuleType"]
            )
            or (native_module is not canonical_native)
            or (
                (native_home := native_origin[1]) is None
                or native_type(native_home) is not {}.__class__
            )
            or (native_module.__dict__ is not native_home)
            or (
                "_NATIVE_OPERATING_EXECUTION_ORIGIN" not in native_home
                or native_home["_NATIVE_OPERATING_EXECUTION_ORIGIN"] is not native_origin
            )
            or (
                "_NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION" not in native_home
                or native_home["_NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION"] is not native_origin[2]
            )
            or (native_type(native_origin[3]) is not native_tuple)
            or (native_origin[3].__len__() != ("check", "require").__len__())
            or (
                True
                in native_tuple(
                    native_type(role) is not native_tuple
                    or role.__len__()
                    != (
                        "function",
                        "code",
                        "globals",
                        "closure",
                        "cells",
                        "defaults",
                        "keywords",
                        "items",
                    ).__len__()
                    or native_type(role[0]) is not native_function
                    or (role[0].__code__ is not role[1])
                    or (role[0].__globals__ is not role[2])
                    or (role[0].__closure__ is not role[3])
                    or (native_type(role[4]) is not native_tuple)
                    or ((role[0].__closure__ or ()).__len__() != role[4].__len__())
                    or (
                        True
                        in native_tuple(
                            cell.cell_contents is not values.__next__()
                            for values in (role[4].__iter__(),)
                            for cell in role[0].__closure__ or ()
                        )
                    )
                    or (role[0].__defaults__ is not None)
                    or (role[0].__kwdefaults__ is not None)
                    or (role[5] is not None)
                    or (role[6] is not None)
                    or (native_type(role[7]) is not native_tuple)
                    or (role[7].__len__() != 0)
                    for role in native_origin[3]
                )
            )
            or (
                "_system_execution_originals" not in native_home
                or native_home["_system_execution_originals"] is not native_origin[3][0][0]
            )
            or (
                "_require_native_paper_system_execution" not in native_home
                or native_home["_require_native_paper_system_execution"]
                is not native_origin[3][1][0]
            )
            or (native_origin[3][0][0]() is not None)
            or (
                (
                    actual_native_current := native_origin[3][1][0](
                        native_origin[2], "_operating_preparation_current"
                    )
                )
                is None
                or native_type(actual_native_current) is not native_function
            )
            or (actual_native_current(), False)[1]
            or (not verifier(collection_function, collection_role))
        ):
            raise InvalidCommit("PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED")
        if type(metadata) is not metadata_type:
            return None
        captured = issued.get(metadata)
        if captured is None:
            return None
        surface, retained = captured[0](), captured[1]()
        _prepared_engine_carrier_current(surface)
        return None if surface is None or retained is None else (surface, retained)

    return complete, origin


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
    coordinate: object
    context: DecisionContextV3 | None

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
        # SIMPLIFY-SELF-TAMPER-FENCES-20261119 (measured DIAG-NATIVE-CLAIM3-903f6eb8-B: re-hashing
        # the whole retained receipt at every lease/claim/Work check held the loop until the
        # approval expired at the TX1 FULL): the receipt is fingerprinted once, at capture.
        if self.known.request.intent != self.intent:
            raise InvalidCommit("PAPER_PREPARATION_RETAINED_RECEIPT_CHANGED")
        if current:
            self._check_current(repository)

    def _check_current(self, repository: NativePaperRiskRepository) -> None:
        """Content, never pointer identity (PRICE-MOVES-LIMIT-ORDERS-20261119): the same
        financial Root content and durable coordinate, the deadline, a clock that was not
        invalidated, and for an approval nothing that NOW forbids its PRIMARY dispatch."""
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
        _dreason = None if self.context is None else current_restriction(  # DIAG
            self.context, self.known.answer, latest, commit_moment(latest, self.clock)
        )
        if self.context is None or _dreason:
            _diag_restriction(self.context, self.known.answer, latest, self.clock, _dreason)  # DIAG
            raise InvalidCommit("PAPER_PREPARATION_CURRENT_RESTRICTION")


def _diag_restriction(context: object, answer: object, latest: object, clock: object, reason: object) -> None:  # DIAG (temporary): bounded scalars only
    import sys as _s  # noqa: PLC0415
    import time as _t  # noqa: PLC0415

    from trader.risk.commit_admission import _clock_unusable, _kill_refusal, _quality_now  # noqa: PLC0415

    parts = [f"reason={reason}", f"mono_ms={_t.monotonic_ns() // 1000000}"]
    try:
        moment = commit_moment(latest, clock)  # type: ignore[arg-type]
        if context is None or moment is None:
            parts.append(f"context_none={context is None} moment_none={moment is None}")
        else:
            until = answer.verdict.valid_until_utc_ns  # type: ignore[attr-defined]
            parts.append(f"clock_unusable={_clock_unusable(moment)}")
            parts.append(f"until_minus_now_ms={None if until is None else (until - moment.utc_ns) / 1e6:.0f}" if until is not None else "until=None")
            policy = context.evaluation_policy()  # type: ignore[attr-defined]
            parts.append(f"verdict_max_ms={policy.method.verdict_max_age_ms}")
            key = context.payload.decision.intent.instrument_key  # type: ignore[attr-defined]
            found = _quality_now(latest, key.symbol, key.segment)  # type: ignore[arg-type]
            if found is None:
                parts.append("quality=None")
            else:
                g, s = found
                parts.append(f"global_age_ms={(moment.mono_ns - g.as_of_mono_ns) / 1e6:.0f} global_state={g.state} global_codes={[str(c) for c in g.ntc_codes][:6]}")
                if s is None:
                    parts.append("symbol=None")
                else:
                    parts.append(f"symbol_age_ms={(moment.mono_ns - s.as_of_mono_ns) / 1e6:.0f} symbol_state={s.state} symbol_codes={[str(c) for c in s.ntc_codes][:6]} excluded={s.excluded} provisional={s.provisional}")
            market = latest.market  # type: ignore[attr-defined]
            inv = None if market is None else market.observations.last_invalidation
            parts.append(f"invalidation_age_ms={None if inv is None else (moment.mono_ns - inv.at_mono_ns) / 1e6}")
            parts.append(f"kill={_kill_refusal(context, latest)}")  # type: ignore[arg-type]
    except Exception as exc:  # noqa: BLE001
        parts.append(f"diag_error={type(exc).__name__}")
    _s.stderr.write("DIAGR " + " ".join(parts)[:2000] + "\n")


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


# Values contain no prepared-object or strong Task reference. A Task's frame may
# own its lease, so retaining that Task here would create an immortal registry cycle.


@dataclass(frozen=True, slots=True, init=False, eq=False, weakref_slot=True)
class NativePaperPreparedEntry:
    """Original retained answer under one admission lease; not a FULL receipt."""

    def __init__(self) -> None:
        raise InvalidCommit("PAPER_PREPARATION_CLOSED_ISSUER_REQUIRED")

    if TYPE_CHECKING:

        def _capture(self) -> _Capture: ...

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


def _prepared_function_current(function: FunctionType, expected: _PreparedFunction) -> bool:
    kind: Callable[[object], type[object]] = ().__class__.__class__
    if (
        kind(function) is not (lambda: None).__class__
        or kind(expected) is not ().__class__
        or expected.__len__()
        != ("function", "code", "globals", "closure", "cells", "defaults", "keywords").__len__()
        or kind(expected[4]) is not ().__class__
        or function is not expected[0]
        or function.__code__ is not expected[1]
        or function.__globals__ is not expected[2]
        or function.__closure__ is not expected[3]
        or function.__defaults__ is not expected[5]
        or function.__kwdefaults__ is not expected[6]
        or (function.__closure__ or ()).__len__() != expected[4].__len__()
    ):
        return False
    closure, contents = function.__closure__, expected[4]
    if closure is not None:
        while closure:
            if closure[0].cell_contents is not contents[0]:
                return False
            closure, contents = closure[1:], contents[1:]
    return True


_prepared_verifier_candidate: object = _prepared_function_current
if type(_prepared_verifier_candidate) is not FunctionType:
    raise InvalidCommit("PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED")
_prepared_verifier: FunctionType = _prepared_verifier_candidate
_prepared_verifier_role: _PreparedFunction = (
    _prepared_verifier,
    _prepared_verifier.__code__,
    _prepared_verifier.__globals__,
    _prepared_verifier.__closure__,
    (),
    _prepared_verifier.__defaults__,
    _prepared_verifier.__kwdefaults__,
)
del _prepared_verifier_candidate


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


def _make_prepared_registry_current(
    origin: tuple[Any, ...],
) -> tuple[FunctionType, _PreparedFunction]:
    namespace, token, roles = origin[1], origin[2], origin[3]
    original_current = roles[1][0](token, "_operating_preparation_current")
    names = ("_system_execution_originals", "_require_native_paper_system_execution")
    kind_of, function_kind, any_of, pairs, length_of = type, FunctionType, any, zip, len
    error = InvalidCommit
    original_keywords = (("current", True),)

    def current() -> None:
        # The actual parent-issued Native origin was authenticated before capture.
        # Authenticate BOTH retained original callbacks before invoking either.
        if namespace.get("_NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION") is not token:
            raise error("PAPER_SYSTEM_UNISSUED_EXECUTION_COMPLETION")
        for name, role in pairs(names, roles, strict=True):
            function = role[0]
            if (
                kind_of(function) is not function_kind
                or namespace.get(name) is not function
                or function.__code__ is not role[1]
                or function.__globals__ is not role[2]
                or function.__closure__ is not role[3]
                or any_of(
                    cell.cell_contents is not value
                    for cell, value in pairs(role[3] or (), role[4], strict=True)
                )
                or function.__defaults__ is not role[5]
                or function.__kwdefaults__ is not role[6]
                or length_of(function.__kwdefaults__ or {}) != length_of(role[7])
                or any_of(
                    (function.__kwdefaults__ or {}).get(key) is not value for key, value in role[7]
                )
            ):
                raise error("PAPER_SYSTEM_ORIGINAL_EXECUTION_OPERATIONS_REQUIRED")
        roles[0][0]()
        actual_current = roles[1][0](token, "_operating_preparation_current")
        if actual_current is not original_current:
            raise error("PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED")
        row = actual_current()
        for name, function, *_shape in row[3]:
            if name == "_check_native_paper_entry":
                keywords = function.__kwdefaults__
                if (
                    keywords is None
                    or length_of(keywords) != length_of(original_keywords)
                    or any_of(keywords.get(key) is not value for key, value in original_keywords)
                ):
                    raise error("PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED")

    actual: object = current
    if type(actual) is not FunctionType:
        raise InvalidCommit("PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED")
    return actual, (
        actual,
        actual.__code__,
        actual.__globals__,
        actual.__closure__,
        tuple(cell.cell_contents for cell in actual.__closure__ or ()),
        actual.__defaults__,
        actual.__kwdefaults__,
    )


# Authenticate earlier parent metadata before either native bridge function executes.
_operating_parent = sys.modules.get("trader.risk")
if type(_operating_parent) is not ModuleType:
    raise InvalidCommit("PAPER_OPERATING_EXECUTION_DEFINING_ORIGIN_REQUIRED")
_operating_home = vars(_operating_parent)
_operating_metadata = _operating_home.get("_NATIVE_OPERATING_EXECUTION_ORIGIN_METADATA")
if type(_operating_metadata) is not tuple or len(_operating_metadata) != len(
    ("module", "namespace", "kind", "mro", "image", "operations", "helpers")
):
    raise InvalidCommit("PAPER_OPERATING_EXECUTION_DEFINING_ORIGIN_REQUIRED")
if (
    _operating_metadata[0] is not _operating_parent
    or _operating_metadata[1] is not _operating_home
    or type(_operating_metadata[2]) is not type
    or _operating_home.get("_NativeOperatingExecutionOrigin") is not _operating_metadata[2]
    or _operating_metadata[2].__mro__ != _operating_metadata[3]
    or len(vars(_operating_metadata[2])) != len(_operating_metadata[4])
    or any(
        vars(_operating_metadata[2]).get(name) is not value
        for name, value in _operating_metadata[4]
    )
):
    raise InvalidCommit("PAPER_OPERATING_EXECUTION_DEFINING_ORIGIN_REQUIRED")
for _operating_name, _operating_role in _operating_metadata[5]:
    if _operating_home.get(_operating_name) is not _operating_role[0]:
        raise InvalidCommit("PAPER_OPERATING_EXECUTION_DEFINING_ORIGIN_REQUIRED")
_operating_function: object = None
for _operating_role in (
    *(_role for _name, _role in _operating_metadata[5]),
    *_operating_metadata[6],
):
    _operating_function = _operating_role[0]
    if (
        type(_operating_function) is not FunctionType
        or _operating_function.__code__ is not _operating_role[1]
        or _operating_function.__globals__ is not _operating_role[2]
        or _operating_function.__closure__ is not _operating_role[3]
        or any(
            cell.cell_contents is not value
            for cell, value in zip(_operating_role[3] or (), _operating_role[4], strict=True)
        )
        or _operating_function.__defaults__ is not _operating_role[5]
        or _operating_function.__kwdefaults__ is not _operating_role[6]
        or len(_operating_function.__kwdefaults__ or {}) != len(_operating_role[7])
        or any(
            (_operating_function.__kwdefaults__ or {}).get(name) is not value
            for name, value in _operating_role[7]
        )
    ):
        raise InvalidCommit("PAPER_OPERATING_EXECUTION_DEFINING_ORIGIN_REQUIRED")
_operating_native_module = _module("trader.risk.native_paper")
if (
    vars(_operating_native_module).get("_NATIVE_OPERATING_EXECUTION_PARENT_METADATA")
    is not _operating_metadata
    or type(_operating_metadata) is not tuple
):
    raise InvalidCommit("PAPER_OPERATING_EXECUTION_DEFINING_ORIGIN_REQUIRED")
_operating_origin = _operating_metadata[5][1][1][0]()
if (
    vars(_operating_native_module).get("_NATIVE_OPERATING_EXECUTION_ORIGIN")
    is not _operating_origin
    or type(_operating_origin) is not _operating_metadata[2]
    or not isinstance(_operating_origin, tuple)
):
    raise InvalidCommit("PAPER_OPERATING_EXECUTION_ISSUED_ORIGIN_REQUIRED")
# Original parent require authenticates issuance before any witness field access.
if (
    _operating_origin[0] is not _operating_native_module
    or _operating_origin[1] is not vars(_operating_native_module)
    or _operating_origin[2]
    is not vars(_operating_native_module).get("_NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION")
):
    raise InvalidCommit("PAPER_OPERATING_EXECUTION_ISSUED_ORIGIN_REQUIRED")
for _operating_name, _operating_role in zip(
    ("_system_execution_originals", "_require_native_paper_system_execution"),
    _operating_origin[3],
    strict=True,
):
    _operating_function = _operating_role[0]
    if (
        vars(_operating_native_module).get(_operating_name) is not _operating_function
        or type(_operating_function) is not FunctionType
        or _operating_function.__code__ is not _operating_role[1]
        or _operating_function.__globals__ is not _operating_role[2]
        or _operating_function.__closure__ is not _operating_role[3]
        or any(
            cell.cell_contents is not value
            for cell, value in zip(_operating_role[3] or (), _operating_role[4], strict=True)
        )
        or _operating_function.__defaults__ is not _operating_role[5]
        or _operating_function.__kwdefaults__ is not _operating_role[6]
        or len(_operating_function.__kwdefaults__ or {}) != len(_operating_role[7])
        or any(
            (_operating_function.__kwdefaults__ or {}).get(name) is not value
            for name, value in _operating_role[7]
        )
    ):
        raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_EXECUTION_OPERATIONS_REQUIRED")
_operating_origin[3][0][0]()
_prepared_registry_current, _registry_current_role = _make_prepared_registry_current(
    _operating_origin
)
del _make_prepared_registry_current


_declare_native_paper_preparation_runtime, _runtime_metadata_issued = _make_runtime_declaration()


def _single_use_prepared_builder[**P, T](builder: Callable[P, T]) -> Callable[P, T]:
    used = False

    def build(*args: P.args, **kwargs: P.kwargs) -> T:
        nonlocal used
        if used:
            raise InvalidCommit("PAPER_PREPARATION_DEFINING_BUILDER_ALREADY_CONSUMED")
        used = True
        return builder(*args, **kwargs)

    return build


def _build_prepared_capture(
    leases: dict[int, tuple[weakref.ReferenceType[NativePaperPreparedEntry], _Capture]],
    registry_current: FunctionType,
    registry_role: _PreparedFunction,
    verifier: FunctionType,
    verifier_shape: _PreparedFunction,
) -> Callable[[NativePaperPreparedEntry], _Capture]:

    def _capture(self: NativePaperPreparedEntry) -> _Capture:
        native_kinds: tuple[object, object] = (().__class__.__class__, (lambda: None).__class__)
        if (
            (native_type := _PREPARED_NATIVE_TYPE) is not ().__class__.__class__
            or (native_tuple := _PREPARED_NATIVE_TUPLE) is not ().__class__
            or native_type(defining_home := (lambda: None).__globals__) is not {}.__class__
            or (
                (module_kind := ModuleType) is None
                or native_type(module_kind) is not native_kinds[0]
            )
            or (not module_kind.__flags__ & 1 << 8)
            or module_kind.__flags__ & 1 << 9
            or (module_kind.__name__ != "module")
            or (module_kind.__mro__.__len__() != ("module", "object").__len__())
            or (module_kind.__mro__[1] is not ().__class__.__base__)
            or (
                (sys_module := defining_home.get("sys")) is None
                or native_type(sys_module) is not module_kind
            )
            or (
                (sys_frame := sys_module.__dict__.get("_getframe")) is None
                or native_type(sys_frame) is not [].append.__class__
            )
            or (sys_frame.__name__ != "_getframe")
            or (sys_frame.__self__ is not sys_module)
            or (
                (module_cache := sys_module.__dict__.get("modules")) is None
                or native_type(module_cache) is not {}.__class__
            )
            or (
                (canonical_source := module_cache.get("trader.risk.paper_prepared")) is None
                or native_type(canonical_source) is not module_kind
            )
            or (
                (canonical_parent := module_cache.get("trader.risk")) is None
                or native_type(canonical_parent) is not module_kind
            )
            or (
                (canonical_native := module_cache.get("trader.risk.native_paper")) is None
                or native_type(canonical_native) is not module_kind
            )
            or (
                (preparation_home := canonical_source.__dict__) is None
                or native_type(preparation_home) is not {}.__class__
            )
            or (preparation_home is not defining_home)
            or (native_type(_ENGINE_METADATA_CHECK) is not (native_function := native_kinds[1]))
            or (
                "_operating_parent" not in preparation_home
                or preparation_home["_operating_parent"] is not canonical_parent
            )
            or (
                "_operating_native_module" not in preparation_home
                or preparation_home["_operating_native_module"] is not canonical_native
            )
            or ("_operating_metadata" not in preparation_home)
            or (
                (parent_metadata := preparation_home["_operating_metadata"]) is None
                or native_type(parent_metadata) is not native_tuple
            )
            or (
                parent_metadata.__len__()
                != (
                    "module",
                    "namespace",
                    "kind",
                    "mro",
                    "image",
                    "operations",
                    "helpers",
                ).__len__()
            )
            or (
                "_NATIVE_OPERATING_EXECUTION_PARENT_METADATA" not in canonical_native.__dict__
                or canonical_native.__dict__["_NATIVE_OPERATING_EXECUTION_PARENT_METADATA"]
                is not parent_metadata
            )
            or (
                "_NATIVE_OPERATING_EXECUTION_ORIGIN" not in canonical_native.__dict__
                or canonical_native.__dict__["_NATIVE_OPERATING_EXECUTION_ORIGIN"]
                is not preparation_home.get("_operating_origin")
            )
            or (
                "ModuleType" not in preparation_home
                or native_type(parent_metadata[0]) is not preparation_home["ModuleType"]
            )
            or (
                (parent_home := parent_metadata[1]) is None
                or native_type(parent_home) is not {}.__class__
            )
            or (parent_metadata[0] is not canonical_parent)
            or (parent_home is not canonical_parent.__dict__)
            or (parent_metadata[0].__dict__ is not parent_home)
            or (
                "_NATIVE_OPERATING_EXECUTION_ORIGIN_METADATA" not in parent_home
                or parent_home["_NATIVE_OPERATING_EXECUTION_ORIGIN_METADATA"] is not parent_metadata
            )
            or (
                "_operating_parent" not in preparation_home
                or parent_metadata[0] is not preparation_home["_operating_parent"]
            )
            or (
                "_operating_home" not in preparation_home
                or parent_home is not preparation_home["_operating_home"]
            )
            or (native_type(parent_metadata[5]) is not native_tuple)
            or (parent_metadata[5].__len__() != ("declare", "require").__len__())
            or (native_type(parent_metadata[6]) is not native_tuple)
            or (parent_metadata[6].__len__() != ("check", "role").__len__())
            or (
                True
                in native_tuple(
                    native_type(pair) is not native_tuple
                    or pair.__len__() != ("name", "role").__len__()
                    or native_type(pair[0]) is not "".__class__
                    or (native_type(pair[1]) is not native_tuple)
                    or (
                        pair[1].__len__()
                        != (
                            "function",
                            "code",
                            "globals",
                            "closure",
                            "cells",
                            "defaults",
                            "keywords",
                            "items",
                        ).__len__()
                    )
                    or (pair[0] not in parent_home or parent_home[pair[0]] is not pair[1][0])
                    for pair in parent_metadata[5]
                )
            )
            or (parent_metadata[5][0][0] != "_declare_native_operating_execution_origin")
            or (parent_metadata[5][1][0] != "_require_native_operating_execution_origin")
            or (
                True
                in native_tuple(
                    native_type(role) is not native_tuple
                    or role.__len__()
                    != (
                        "function",
                        "code",
                        "globals",
                        "closure",
                        "cells",
                        "defaults",
                        "keywords",
                        "items",
                    ).__len__()
                    or native_type(role[0]) is not native_function
                    or (role[0].__code__ is not role[1])
                    or (role[0].__globals__ is not role[2])
                    or (role[0].__closure__ is not role[3])
                    or (native_type(role[4]) is not native_tuple)
                    or ((role[0].__closure__ or ()).__len__() != role[4].__len__())
                    or (
                        True
                        in native_tuple(
                            cell.cell_contents is not values.__next__()
                            for values in (role[4].__iter__(),)
                            for cell in role[0].__closure__ or ()
                        )
                    )
                    or (role[0].__defaults__ is not None)
                    or (role[0].__kwdefaults__ is not None)
                    or (role[5] is not None)
                    or (role[6] is not None)
                    or (native_type(role[7]) is not native_tuple)
                    or (role[7].__len__() != 0)
                    for role in native_tuple(pair[1] for pair in parent_metadata[5])
                    + parent_metadata[6]
                )
            )
            or (
                "_operating_origin" not in preparation_home
                or (native_origin := parent_metadata[5][1][1][0]())
                is not preparation_home["_operating_origin"]
            )
            or (native_type(native_origin) is not parent_metadata[2])
            or (
                "ModuleType" not in preparation_home
                or native_type(native_module := native_origin[0])
                is not preparation_home["ModuleType"]
            )
            or (native_module is not canonical_native)
            or (
                (native_home := native_origin[1]) is None
                or native_type(native_home) is not {}.__class__
            )
            or (native_module.__dict__ is not native_home)
            or (
                "_NATIVE_OPERATING_EXECUTION_ORIGIN" not in native_home
                or native_home["_NATIVE_OPERATING_EXECUTION_ORIGIN"] is not native_origin
            )
            or (
                "_NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION" not in native_home
                or native_home["_NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION"] is not native_origin[2]
            )
            or (native_type(native_origin[3]) is not native_tuple)
            or (native_origin[3].__len__() != ("check", "require").__len__())
            or (
                True
                in native_tuple(
                    native_type(role) is not native_tuple
                    or role.__len__()
                    != (
                        "function",
                        "code",
                        "globals",
                        "closure",
                        "cells",
                        "defaults",
                        "keywords",
                        "items",
                    ).__len__()
                    or native_type(role[0]) is not native_function
                    or (role[0].__code__ is not role[1])
                    or (role[0].__globals__ is not role[2])
                    or (role[0].__closure__ is not role[3])
                    or (native_type(role[4]) is not native_tuple)
                    or ((role[0].__closure__ or ()).__len__() != role[4].__len__())
                    or (
                        True
                        in native_tuple(
                            cell.cell_contents is not values.__next__()
                            for values in (role[4].__iter__(),)
                            for cell in role[0].__closure__ or ()
                        )
                    )
                    or (role[0].__defaults__ is not None)
                    or (role[0].__kwdefaults__ is not None)
                    or (role[5] is not None)
                    or (role[6] is not None)
                    or (native_type(role[7]) is not native_tuple)
                    or (role[7].__len__() != 0)
                    for role in native_origin[3]
                )
            )
            or (
                "_system_execution_originals" not in native_home
                or native_home["_system_execution_originals"] is not native_origin[3][0][0]
            )
            or (
                "_require_native_paper_system_execution" not in native_home
                or native_home["_require_native_paper_system_execution"]
                is not native_origin[3][1][0]
            )
            or (native_origin[3][0][0]() is not None)
            or (
                (
                    actual_native_current := native_origin[3][1][0](
                        native_origin[2], "_operating_preparation_current"
                    )
                )
                is None
                or native_type(actual_native_current) is not native_function
            )
            or (actual_native_current(), False)[1]
            or (verifier is not verifier_shape[0])
            or (verifier.__code__ is not verifier_shape[1])
            or (verifier.__globals__ is not verifier_shape[2])
            or (verifier.__closure__ is not None)
            or (verifier.__defaults__ is not None)
            or (verifier.__kwdefaults__ is not None)
            or (not verifier(registry_current, registry_role))
        ):
            raise InvalidCommit("PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED")
        registry_current()
        _PREPARED_SURFACE.check()
        item = leases.get(id(self))
        if type(self) is not NativePaperPreparedEntry or item is None or item[0]() is not self:
            raise InvalidCommit("PAPER_PREPARATION_UNISSUED_OR_RETIRED")
        item[1].check()
        return item[1]

    return _capture


def _build_prepared_observation(
    leases: dict[int, tuple[weakref.ReferenceType[NativePaperPreparedEntry], _Capture]],
    registry_current: FunctionType,
    registry_role: _PreparedFunction,
    verifier: FunctionType,
    verifier_shape: _PreparedFunction,
) -> Callable[[RiskEngine, TradeIntent], AsyncIterator[NativePaperPreparedEntry]]:

    async def _prepare_native_paper_entry(
        engine: RiskEngine, intent: TradeIntent
    ) -> AsyncIterator[NativePaperPreparedEntry]:
        native_kinds: tuple[object, object] = (().__class__.__class__, (lambda: None).__class__)
        if (
            (native_type := _PREPARED_NATIVE_TYPE) is not ().__class__.__class__
            or (native_tuple := _PREPARED_NATIVE_TUPLE) is not ().__class__
            or native_type(defining_home := (lambda: None).__globals__) is not {}.__class__
            or (
                (module_kind := ModuleType) is None
                or native_type(module_kind) is not native_kinds[0]
            )
            or (not module_kind.__flags__ & 1 << 8)
            or module_kind.__flags__ & 1 << 9
            or (module_kind.__name__ != "module")
            or (module_kind.__mro__.__len__() != ("module", "object").__len__())
            or (module_kind.__mro__[1] is not ().__class__.__base__)
            or (
                (sys_module := defining_home.get("sys")) is None
                or native_type(sys_module) is not module_kind
            )
            or (
                (sys_frame := sys_module.__dict__.get("_getframe")) is None
                or native_type(sys_frame) is not [].append.__class__
            )
            or (sys_frame.__name__ != "_getframe")
            or (sys_frame.__self__ is not sys_module)
            or (
                (module_cache := sys_module.__dict__.get("modules")) is None
                or native_type(module_cache) is not {}.__class__
            )
            or (
                (canonical_source := module_cache.get("trader.risk.paper_prepared")) is None
                or native_type(canonical_source) is not module_kind
            )
            or (
                (canonical_parent := module_cache.get("trader.risk")) is None
                or native_type(canonical_parent) is not module_kind
            )
            or (
                (canonical_native := module_cache.get("trader.risk.native_paper")) is None
                or native_type(canonical_native) is not module_kind
            )
            or (
                (preparation_home := canonical_source.__dict__) is None
                or native_type(preparation_home) is not {}.__class__
            )
            or (preparation_home is not defining_home)
            or (native_type(_ENGINE_METADATA_CHECK) is not (native_function := native_kinds[1]))
            or (
                "_operating_parent" not in preparation_home
                or preparation_home["_operating_parent"] is not canonical_parent
            )
            or (
                "_operating_native_module" not in preparation_home
                or preparation_home["_operating_native_module"] is not canonical_native
            )
            or ("_operating_metadata" not in preparation_home)
            or (
                (parent_metadata := preparation_home["_operating_metadata"]) is None
                or native_type(parent_metadata) is not native_tuple
            )
            or (
                parent_metadata.__len__()
                != (
                    "module",
                    "namespace",
                    "kind",
                    "mro",
                    "image",
                    "operations",
                    "helpers",
                ).__len__()
            )
            or (
                "_NATIVE_OPERATING_EXECUTION_PARENT_METADATA" not in canonical_native.__dict__
                or canonical_native.__dict__["_NATIVE_OPERATING_EXECUTION_PARENT_METADATA"]
                is not parent_metadata
            )
            or (
                "_NATIVE_OPERATING_EXECUTION_ORIGIN" not in canonical_native.__dict__
                or canonical_native.__dict__["_NATIVE_OPERATING_EXECUTION_ORIGIN"]
                is not preparation_home.get("_operating_origin")
            )
            or (
                "ModuleType" not in preparation_home
                or native_type(parent_metadata[0]) is not preparation_home["ModuleType"]
            )
            or (
                (parent_home := parent_metadata[1]) is None
                or native_type(parent_home) is not {}.__class__
            )
            or (parent_metadata[0] is not canonical_parent)
            or (parent_home is not canonical_parent.__dict__)
            or (parent_metadata[0].__dict__ is not parent_home)
            or (
                "_NATIVE_OPERATING_EXECUTION_ORIGIN_METADATA" not in parent_home
                or parent_home["_NATIVE_OPERATING_EXECUTION_ORIGIN_METADATA"] is not parent_metadata
            )
            or (
                "_operating_parent" not in preparation_home
                or parent_metadata[0] is not preparation_home["_operating_parent"]
            )
            or (
                "_operating_home" not in preparation_home
                or parent_home is not preparation_home["_operating_home"]
            )
            or (native_type(parent_metadata[5]) is not native_tuple)
            or (parent_metadata[5].__len__() != ("declare", "require").__len__())
            or (native_type(parent_metadata[6]) is not native_tuple)
            or (parent_metadata[6].__len__() != ("check", "role").__len__())
            or (
                True
                in native_tuple(
                    native_type(pair) is not native_tuple
                    or pair.__len__() != ("name", "role").__len__()
                    or native_type(pair[0]) is not "".__class__
                    or (native_type(pair[1]) is not native_tuple)
                    or (
                        pair[1].__len__()
                        != (
                            "function",
                            "code",
                            "globals",
                            "closure",
                            "cells",
                            "defaults",
                            "keywords",
                            "items",
                        ).__len__()
                    )
                    or (pair[0] not in parent_home or parent_home[pair[0]] is not pair[1][0])
                    for pair in parent_metadata[5]
                )
            )
            or (parent_metadata[5][0][0] != "_declare_native_operating_execution_origin")
            or (parent_metadata[5][1][0] != "_require_native_operating_execution_origin")
            or (
                True
                in native_tuple(
                    native_type(role) is not native_tuple
                    or role.__len__()
                    != (
                        "function",
                        "code",
                        "globals",
                        "closure",
                        "cells",
                        "defaults",
                        "keywords",
                        "items",
                    ).__len__()
                    or native_type(role[0]) is not native_function
                    or (role[0].__code__ is not role[1])
                    or (role[0].__globals__ is not role[2])
                    or (role[0].__closure__ is not role[3])
                    or (native_type(role[4]) is not native_tuple)
                    or ((role[0].__closure__ or ()).__len__() != role[4].__len__())
                    or (
                        True
                        in native_tuple(
                            cell.cell_contents is not values.__next__()
                            for values in (role[4].__iter__(),)
                            for cell in role[0].__closure__ or ()
                        )
                    )
                    or (role[0].__defaults__ is not None)
                    or (role[0].__kwdefaults__ is not None)
                    or (role[5] is not None)
                    or (role[6] is not None)
                    or (native_type(role[7]) is not native_tuple)
                    or (role[7].__len__() != 0)
                    for role in native_tuple(pair[1] for pair in parent_metadata[5])
                    + parent_metadata[6]
                )
            )
            or (
                "_operating_origin" not in preparation_home
                or (native_origin := parent_metadata[5][1][1][0]())
                is not preparation_home["_operating_origin"]
            )
            or (native_type(native_origin) is not parent_metadata[2])
            or (
                "ModuleType" not in preparation_home
                or native_type(native_module := native_origin[0])
                is not preparation_home["ModuleType"]
            )
            or (native_module is not canonical_native)
            or (
                (native_home := native_origin[1]) is None
                or native_type(native_home) is not {}.__class__
            )
            or (native_module.__dict__ is not native_home)
            or (
                "_NATIVE_OPERATING_EXECUTION_ORIGIN" not in native_home
                or native_home["_NATIVE_OPERATING_EXECUTION_ORIGIN"] is not native_origin
            )
            or (
                "_NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION" not in native_home
                or native_home["_NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION"] is not native_origin[2]
            )
            or (native_type(native_origin[3]) is not native_tuple)
            or (native_origin[3].__len__() != ("check", "require").__len__())
            or (
                True
                in native_tuple(
                    native_type(role) is not native_tuple
                    or role.__len__()
                    != (
                        "function",
                        "code",
                        "globals",
                        "closure",
                        "cells",
                        "defaults",
                        "keywords",
                        "items",
                    ).__len__()
                    or native_type(role[0]) is not native_function
                    or (role[0].__code__ is not role[1])
                    or (role[0].__globals__ is not role[2])
                    or (role[0].__closure__ is not role[3])
                    or (native_type(role[4]) is not native_tuple)
                    or ((role[0].__closure__ or ()).__len__() != role[4].__len__())
                    or (
                        True
                        in native_tuple(
                            cell.cell_contents is not values.__next__()
                            for values in (role[4].__iter__(),)
                            for cell in role[0].__closure__ or ()
                        )
                    )
                    or (role[0].__defaults__ is not None)
                    or (role[0].__kwdefaults__ is not None)
                    or (role[5] is not None)
                    or (role[6] is not None)
                    or (native_type(role[7]) is not native_tuple)
                    or (role[7].__len__() != 0)
                    for role in native_origin[3]
                )
            )
            or (
                "_system_execution_originals" not in native_home
                or native_home["_system_execution_originals"] is not native_origin[3][0][0]
            )
            or (
                "_require_native_paper_system_execution" not in native_home
                or native_home["_require_native_paper_system_execution"]
                is not native_origin[3][1][0]
            )
            or (native_origin[3][0][0]() is not None)
            or (
                (
                    actual_native_current := native_origin[3][1][0](
                        native_origin[2], "_operating_preparation_current"
                    )
                )
                is None
                or native_type(actual_native_current) is not native_function
            )
            or (actual_native_current(), False)[1]
            or (verifier is not verifier_shape[0])
            or (verifier.__code__ is not verifier_shape[1])
            or (verifier.__globals__ is not verifier_shape[2])
            or (verifier.__closure__ is not None)
            or (verifier.__defaults__ is not None)
            or (verifier.__kwdefaults__ is not None)
            or (not verifier(registry_current, registry_role))
            or (registry_current(), False)[1]
        ):
            raise InvalidCommit("PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED")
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
        runtime, runtime_metadata, storage, clock, wait, pins, publisher, configured = (
            _runtime_capture(repository)
        )
        deadline = clock.monotonic_ns() + wait * 1_000_000
        backend, writer = repository._store, repository._store._writer
        configuration, controller = repository._configuration, repository._clock_controller
        task = _prepared_original_task()
        async with asyncio.timeout(wait / 1000) as observation:
            async with repository.admission(RiskBook.PAPER):
                if (
                    (native_type := _PREPARED_NATIVE_TYPE) is not ().__class__.__class__
                    or (native_tuple := _PREPARED_NATIVE_TUPLE) is not ().__class__
                    or native_type(defining_home := (lambda: None).__globals__) is not {}.__class__
                    or (
                        (module_kind := ModuleType) is None
                        or native_type(module_kind) is not native_kinds[0]
                    )
                    or (not module_kind.__flags__ & 1 << 8)
                    or module_kind.__flags__ & 1 << 9
                    or (module_kind.__name__ != "module")
                    or (module_kind.__mro__.__len__() != ("module", "object").__len__())
                    or (module_kind.__mro__[1] is not ().__class__.__base__)
                    or (
                        (sys_module := defining_home.get("sys")) is None
                        or native_type(sys_module) is not module_kind
                    )
                    or (
                        (sys_frame := sys_module.__dict__.get("_getframe")) is None
                        or native_type(sys_frame) is not [].append.__class__
                    )
                    or (sys_frame.__name__ != "_getframe")
                    or (sys_frame.__self__ is not sys_module)
                    or (
                        (module_cache := sys_module.__dict__.get("modules")) is None
                        or native_type(module_cache) is not {}.__class__
                    )
                    or (
                        (canonical_source := module_cache.get("trader.risk.paper_prepared")) is None
                        or native_type(canonical_source) is not module_kind
                    )
                    or (
                        (canonical_parent := module_cache.get("trader.risk")) is None
                        or native_type(canonical_parent) is not module_kind
                    )
                    or (
                        (canonical_native := module_cache.get("trader.risk.native_paper")) is None
                        or native_type(canonical_native) is not module_kind
                    )
                    or (
                        (preparation_home := canonical_source.__dict__) is None
                        or native_type(preparation_home) is not {}.__class__
                    )
                    or (preparation_home is not defining_home)
                    or (
                        native_type(_ENGINE_METADATA_CHECK)
                        is not (native_function := native_kinds[1])
                    )
                    or (
                        "_operating_parent" not in preparation_home
                        or preparation_home["_operating_parent"] is not canonical_parent
                    )
                    or (
                        "_operating_native_module" not in preparation_home
                        or preparation_home["_operating_native_module"] is not canonical_native
                    )
                    or ("_operating_metadata" not in preparation_home)
                    or (
                        (parent_metadata := preparation_home["_operating_metadata"]) is None
                        or native_type(parent_metadata) is not native_tuple
                    )
                    or (
                        parent_metadata.__len__()
                        != (
                            "module",
                            "namespace",
                            "kind",
                            "mro",
                            "image",
                            "operations",
                            "helpers",
                        ).__len__()
                    )
                    or (
                        "_NATIVE_OPERATING_EXECUTION_PARENT_METADATA"
                        not in canonical_native.__dict__
                        or canonical_native.__dict__["_NATIVE_OPERATING_EXECUTION_PARENT_METADATA"]
                        is not parent_metadata
                    )
                    or (
                        "_NATIVE_OPERATING_EXECUTION_ORIGIN" not in canonical_native.__dict__
                        or canonical_native.__dict__["_NATIVE_OPERATING_EXECUTION_ORIGIN"]
                        is not preparation_home.get("_operating_origin")
                    )
                    or (
                        "ModuleType" not in preparation_home
                        or native_type(parent_metadata[0]) is not preparation_home["ModuleType"]
                    )
                    or (
                        (parent_home := parent_metadata[1]) is None
                        or native_type(parent_home) is not {}.__class__
                    )
                    or (parent_metadata[0] is not canonical_parent)
                    or (parent_home is not canonical_parent.__dict__)
                    or (parent_metadata[0].__dict__ is not parent_home)
                    or (
                        "_NATIVE_OPERATING_EXECUTION_ORIGIN_METADATA" not in parent_home
                        or parent_home["_NATIVE_OPERATING_EXECUTION_ORIGIN_METADATA"]
                        is not parent_metadata
                    )
                    or (
                        "_operating_parent" not in preparation_home
                        or parent_metadata[0] is not preparation_home["_operating_parent"]
                    )
                    or (
                        "_operating_home" not in preparation_home
                        or parent_home is not preparation_home["_operating_home"]
                    )
                    or (native_type(parent_metadata[5]) is not native_tuple)
                    or (parent_metadata[5].__len__() != ("declare", "require").__len__())
                    or (native_type(parent_metadata[6]) is not native_tuple)
                    or (parent_metadata[6].__len__() != ("check", "role").__len__())
                    or (
                        True
                        in native_tuple(
                            native_type(pair) is not native_tuple
                            or pair.__len__() != ("name", "role").__len__()
                            or native_type(pair[0]) is not "".__class__
                            or (native_type(pair[1]) is not native_tuple)
                            or (
                                pair[1].__len__()
                                != (
                                    "function",
                                    "code",
                                    "globals",
                                    "closure",
                                    "cells",
                                    "defaults",
                                    "keywords",
                                    "items",
                                ).__len__()
                            )
                            or (
                                pair[0] not in parent_home or parent_home[pair[0]] is not pair[1][0]
                            )
                            for pair in parent_metadata[5]
                        )
                    )
                    or (parent_metadata[5][0][0] != "_declare_native_operating_execution_origin")
                    or (parent_metadata[5][1][0] != "_require_native_operating_execution_origin")
                    or (
                        True
                        in native_tuple(
                            native_type(role) is not native_tuple
                            or role.__len__()
                            != (
                                "function",
                                "code",
                                "globals",
                                "closure",
                                "cells",
                                "defaults",
                                "keywords",
                                "items",
                            ).__len__()
                            or native_type(role[0]) is not native_function
                            or (role[0].__code__ is not role[1])
                            or (role[0].__globals__ is not role[2])
                            or (role[0].__closure__ is not role[3])
                            or (native_type(role[4]) is not native_tuple)
                            or ((role[0].__closure__ or ()).__len__() != role[4].__len__())
                            or (
                                True
                                in native_tuple(
                                    cell.cell_contents is not values.__next__()
                                    for values in (role[4].__iter__(),)
                                    for cell in role[0].__closure__ or ()
                                )
                            )
                            or (role[0].__defaults__ is not None)
                            or (role[0].__kwdefaults__ is not None)
                            or (role[5] is not None)
                            or (role[6] is not None)
                            or (native_type(role[7]) is not native_tuple)
                            or (role[7].__len__() != 0)
                            for role in native_tuple(pair[1] for pair in parent_metadata[5])
                            + parent_metadata[6]
                        )
                    )
                    or (
                        "_operating_origin" not in preparation_home
                        or (native_origin := parent_metadata[5][1][1][0]())
                        is not preparation_home["_operating_origin"]
                    )
                    or (native_type(native_origin) is not parent_metadata[2])
                    or (
                        "ModuleType" not in preparation_home
                        or native_type(native_module := native_origin[0])
                        is not preparation_home["ModuleType"]
                    )
                    or (native_module is not canonical_native)
                    or (
                        (native_home := native_origin[1]) is None
                        or native_type(native_home) is not {}.__class__
                    )
                    or (native_module.__dict__ is not native_home)
                    or (
                        "_NATIVE_OPERATING_EXECUTION_ORIGIN" not in native_home
                        or native_home["_NATIVE_OPERATING_EXECUTION_ORIGIN"] is not native_origin
                    )
                    or (
                        "_NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION" not in native_home
                        or native_home["_NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION"]
                        is not native_origin[2]
                    )
                    or (native_type(native_origin[3]) is not native_tuple)
                    or (native_origin[3].__len__() != ("check", "require").__len__())
                    or (
                        True
                        in native_tuple(
                            native_type(role) is not native_tuple
                            or role.__len__()
                            != (
                                "function",
                                "code",
                                "globals",
                                "closure",
                                "cells",
                                "defaults",
                                "keywords",
                                "items",
                            ).__len__()
                            or native_type(role[0]) is not native_function
                            or (role[0].__code__ is not role[1])
                            or (role[0].__globals__ is not role[2])
                            or (role[0].__closure__ is not role[3])
                            or (native_type(role[4]) is not native_tuple)
                            or ((role[0].__closure__ or ()).__len__() != role[4].__len__())
                            or (
                                True
                                in native_tuple(
                                    cell.cell_contents is not values.__next__()
                                    for values in (role[4].__iter__(),)
                                    for cell in role[0].__closure__ or ()
                                )
                            )
                            or (role[0].__defaults__ is not None)
                            or (role[0].__kwdefaults__ is not None)
                            or (role[5] is not None)
                            or (role[6] is not None)
                            or (native_type(role[7]) is not native_tuple)
                            or (role[7].__len__() != 0)
                            for role in native_origin[3]
                        )
                    )
                    or (
                        "_system_execution_originals" not in native_home
                        or native_home["_system_execution_originals"] is not native_origin[3][0][0]
                    )
                    or (
                        "_require_native_paper_system_execution" not in native_home
                        or native_home["_require_native_paper_system_execution"]
                        is not native_origin[3][1][0]
                    )
                    or (native_origin[3][0][0]() is not None)
                    or (
                        (
                            actual_native_current := native_origin[3][1][0](
                                native_origin[2], "_operating_preparation_current"
                            )
                        )
                        is None
                        or native_type(actual_native_current) is not native_function
                    )
                    or (actual_native_current(), False)[1]
                    or ((admission_verifier := verifier) is not verifier_shape[0])
                    or (admission_verifier.__code__ is not verifier_shape[1])
                    or (admission_verifier.__globals__ is not verifier_shape[2])
                    or (admission_verifier.__closure__ is not None)
                    or (admission_verifier.__defaults__ is not None)
                    or (admission_verifier.__kwdefaults__ is not None)
                    or (not admission_verifier(registry_current, registry_role))
                ):
                    raise InvalidCommit("PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED")
                registry_current()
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
                known, root = _prepared_retained_receipt(repository, original)
                if known.answer.approval is not None:
                    root = await metadata.retained(engine, original, known)
                    if (
                        (native_type := _PREPARED_NATIVE_TYPE) is not ().__class__.__class__
                        or (native_tuple := _PREPARED_NATIVE_TUPLE) is not ().__class__
                        or native_type(defining_home := (lambda: None).__globals__)
                        is not {}.__class__
                        or (
                            (module_kind := ModuleType) is None
                            or native_type(module_kind) is not native_kinds[0]
                        )
                        or (not module_kind.__flags__ & 1 << 8)
                        or module_kind.__flags__ & 1 << 9
                        or (module_kind.__name__ != "module")
                        or (module_kind.__mro__.__len__() != ("module", "object").__len__())
                        or (module_kind.__mro__[1] is not ().__class__.__base__)
                        or (
                            (sys_module := defining_home.get("sys")) is None
                            or native_type(sys_module) is not module_kind
                        )
                        or (
                            (sys_frame := sys_module.__dict__.get("_getframe")) is None
                            or native_type(sys_frame) is not [].append.__class__
                        )
                        or (sys_frame.__name__ != "_getframe")
                        or (sys_frame.__self__ is not sys_module)
                        or (
                            (module_cache := sys_module.__dict__.get("modules")) is None
                            or native_type(module_cache) is not {}.__class__
                        )
                        or (
                            (canonical_source := module_cache.get("trader.risk.paper_prepared"))
                            is None
                            or native_type(canonical_source) is not module_kind
                        )
                        or (
                            (canonical_parent := module_cache.get("trader.risk")) is None
                            or native_type(canonical_parent) is not module_kind
                        )
                        or (
                            (canonical_native := module_cache.get("trader.risk.native_paper"))
                            is None
                            or native_type(canonical_native) is not module_kind
                        )
                        or (
                            (preparation_home := canonical_source.__dict__) is None
                            or native_type(preparation_home) is not {}.__class__
                        )
                        or (preparation_home is not defining_home)
                        or (
                            native_type(_ENGINE_METADATA_CHECK)
                            is not (native_function := native_kinds[1])
                        )
                        or (
                            "_operating_parent" not in preparation_home
                            or preparation_home["_operating_parent"] is not canonical_parent
                        )
                        or (
                            "_operating_native_module" not in preparation_home
                            or preparation_home["_operating_native_module"] is not canonical_native
                        )
                        or ("_operating_metadata" not in preparation_home)
                        or (
                            (parent_metadata := preparation_home["_operating_metadata"]) is None
                            or native_type(parent_metadata) is not native_tuple
                        )
                        or (
                            parent_metadata.__len__()
                            != (
                                "module",
                                "namespace",
                                "kind",
                                "mro",
                                "image",
                                "operations",
                                "helpers",
                            ).__len__()
                        )
                        or (
                            "_NATIVE_OPERATING_EXECUTION_PARENT_METADATA"
                            not in canonical_native.__dict__
                            or canonical_native.__dict__[
                                "_NATIVE_OPERATING_EXECUTION_PARENT_METADATA"
                            ]
                            is not parent_metadata
                        )
                        or (
                            "_NATIVE_OPERATING_EXECUTION_ORIGIN" not in canonical_native.__dict__
                            or canonical_native.__dict__["_NATIVE_OPERATING_EXECUTION_ORIGIN"]
                            is not preparation_home.get("_operating_origin")
                        )
                        or (
                            "ModuleType" not in preparation_home
                            or native_type(parent_metadata[0]) is not preparation_home["ModuleType"]
                        )
                        or (
                            (parent_home := parent_metadata[1]) is None
                            or native_type(parent_home) is not {}.__class__
                        )
                        or (parent_metadata[0] is not canonical_parent)
                        or (parent_home is not canonical_parent.__dict__)
                        or (parent_metadata[0].__dict__ is not parent_home)
                        or (
                            "_NATIVE_OPERATING_EXECUTION_ORIGIN_METADATA" not in parent_home
                            or parent_home["_NATIVE_OPERATING_EXECUTION_ORIGIN_METADATA"]
                            is not parent_metadata
                        )
                        or (
                            "_operating_parent" not in preparation_home
                            or parent_metadata[0] is not preparation_home["_operating_parent"]
                        )
                        or (
                            "_operating_home" not in preparation_home
                            or parent_home is not preparation_home["_operating_home"]
                        )
                        or (native_type(parent_metadata[5]) is not native_tuple)
                        or (parent_metadata[5].__len__() != ("declare", "require").__len__())
                        or (native_type(parent_metadata[6]) is not native_tuple)
                        or (parent_metadata[6].__len__() != ("check", "role").__len__())
                        or (
                            True
                            in native_tuple(
                                native_type(pair) is not native_tuple
                                or pair.__len__() != ("name", "role").__len__()
                                or native_type(pair[0]) is not "".__class__
                                or (native_type(pair[1]) is not native_tuple)
                                or (
                                    pair[1].__len__()
                                    != (
                                        "function",
                                        "code",
                                        "globals",
                                        "closure",
                                        "cells",
                                        "defaults",
                                        "keywords",
                                        "items",
                                    ).__len__()
                                )
                                or (
                                    pair[0] not in parent_home
                                    or parent_home[pair[0]] is not pair[1][0]
                                )
                                for pair in parent_metadata[5]
                            )
                        )
                        or (
                            parent_metadata[5][0][0] != "_declare_native_operating_execution_origin"
                        )
                        or (
                            parent_metadata[5][1][0] != "_require_native_operating_execution_origin"
                        )
                        or (
                            True
                            in native_tuple(
                                native_type(role) is not native_tuple
                                or role.__len__()
                                != (
                                    "function",
                                    "code",
                                    "globals",
                                    "closure",
                                    "cells",
                                    "defaults",
                                    "keywords",
                                    "items",
                                ).__len__()
                                or native_type(role[0]) is not native_function
                                or (role[0].__code__ is not role[1])
                                or (role[0].__globals__ is not role[2])
                                or (role[0].__closure__ is not role[3])
                                or (native_type(role[4]) is not native_tuple)
                                or ((role[0].__closure__ or ()).__len__() != role[4].__len__())
                                or (
                                    True
                                    in native_tuple(
                                        cell.cell_contents is not values.__next__()
                                        for values in (role[4].__iter__(),)
                                        for cell in role[0].__closure__ or ()
                                    )
                                )
                                or (role[0].__defaults__ is not None)
                                or (role[0].__kwdefaults__ is not None)
                                or (role[5] is not None)
                                or (role[6] is not None)
                                or (native_type(role[7]) is not native_tuple)
                                or (role[7].__len__() != 0)
                                for role in native_tuple(pair[1] for pair in parent_metadata[5])
                                + parent_metadata[6]
                            )
                        )
                        or (
                            "_operating_origin" not in preparation_home
                            or (native_origin := parent_metadata[5][1][1][0]())
                            is not preparation_home["_operating_origin"]
                        )
                        or (native_type(native_origin) is not parent_metadata[2])
                        or (
                            "ModuleType" not in preparation_home
                            or native_type(native_module := native_origin[0])
                            is not preparation_home["ModuleType"]
                        )
                        or (native_module is not canonical_native)
                        or (
                            (native_home := native_origin[1]) is None
                            or native_type(native_home) is not {}.__class__
                        )
                        or (native_module.__dict__ is not native_home)
                        or (
                            "_NATIVE_OPERATING_EXECUTION_ORIGIN" not in native_home
                            or native_home["_NATIVE_OPERATING_EXECUTION_ORIGIN"]
                            is not native_origin
                        )
                        or (
                            "_NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION" not in native_home
                            or native_home["_NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION"]
                            is not native_origin[2]
                        )
                        or (native_type(native_origin[3]) is not native_tuple)
                        or (native_origin[3].__len__() != ("check", "require").__len__())
                        or (
                            True
                            in native_tuple(
                                native_type(role) is not native_tuple
                                or role.__len__()
                                != (
                                    "function",
                                    "code",
                                    "globals",
                                    "closure",
                                    "cells",
                                    "defaults",
                                    "keywords",
                                    "items",
                                ).__len__()
                                or native_type(role[0]) is not native_function
                                or (role[0].__code__ is not role[1])
                                or (role[0].__globals__ is not role[2])
                                or (role[0].__closure__ is not role[3])
                                or (native_type(role[4]) is not native_tuple)
                                or ((role[0].__closure__ or ()).__len__() != role[4].__len__())
                                or (
                                    True
                                    in native_tuple(
                                        cell.cell_contents is not values.__next__()
                                        for values in (role[4].__iter__(),)
                                        for cell in role[0].__closure__ or ()
                                    )
                                )
                                or (role[0].__defaults__ is not None)
                                or (role[0].__kwdefaults__ is not None)
                                or (role[5] is not None)
                                or (role[6] is not None)
                                or (native_type(role[7]) is not native_tuple)
                                or (role[7].__len__() != 0)
                                for role in native_origin[3]
                            )
                        )
                        or (
                            "_system_execution_originals" not in native_home
                            or native_home["_system_execution_originals"]
                            is not native_origin[3][0][0]
                        )
                        or (
                            "_require_native_paper_system_execution" not in native_home
                            or native_home["_require_native_paper_system_execution"]
                            is not native_origin[3][1][0]
                        )
                        or (native_origin[3][0][0]() is not None)
                        or (
                            (
                                actual_native_current := native_origin[3][1][0](
                                    native_origin[2], "_operating_preparation_current"
                                )
                            )
                            is None
                            or native_type(actual_native_current) is not native_function
                        )
                        or (actual_native_current(), False)[1]
                        or ((retained_verifier := verifier) is not verifier_shape[0])
                        or (retained_verifier.__code__ is not verifier_shape[1])
                        or (retained_verifier.__globals__ is not verifier_shape[2])
                        or (retained_verifier.__closure__ is not None)
                        or (retained_verifier.__defaults__ is not None)
                        or (retained_verifier.__kwdefaults__ is not None)
                        or (not retained_verifier(registry_current, registry_role))
                    ):
                        raise InvalidCommit("PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED")
                    registry_current()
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
                    repository._financial_coordinate(),
                    _retained_context(known),
                )
                capture.check(current=True)
                entry = object.__new__(NativePaperPreparedEntry)
                identity, retired = id(entry), leases
                reference = weakref.ref(entry, lambda _ref: retired.pop(identity, None))
                retired[identity] = (reference, capture)
                # The observation completed. Its immutable pre-effect horizon remains
                # captured; it must not cancel arbitrary caller work after yielding.
                observation.reschedule(None)
                try:
                    yield entry
                finally:
                    item = retired.get(identity)
                    if item is not None and item[0] is reference:
                        del retired[identity]

    return _prepare_native_paper_entry


_build_prepared_capture = _single_use_prepared_builder(_build_prepared_capture)
_build_prepared_observation = _single_use_prepared_builder(_build_prepared_observation)


def _complete_prepared_registry(
    capture_builder: _PreparedCaptureBuilder = _build_prepared_capture,
    observation_builder: _PreparedObservationBuilder = _build_prepared_observation,
) -> Callable[[RiskEngine, TradeIntent], AbstractAsyncContextManager[NativePaperPreparedEntry]]:
    # Values retain no prepared/strong Task; original weak retirement is unchanged.
    leases: dict[int, tuple[weakref.ReferenceType[NativePaperPreparedEntry], _Capture]] = {}
    type.__setattr__(
        NativePaperPreparedEntry,
        "_capture",
        capture_builder(
            leases,
            _prepared_registry_current,
            _registry_current_role,
            _prepared_verifier,
            _prepared_verifier_role,
        ),
    )
    return asynccontextmanager(
        observation_builder(
            leases,
            _prepared_registry_current,
            _registry_current_role,
            _prepared_verifier,
            _prepared_verifier_role,
        )
    )


_prepare_native_paper_entry = _complete_prepared_registry()
del _complete_prepared_registry, _build_prepared_capture, _build_prepared_observation


_PREPARED_SURFACE = _surface(NativePaperPreparedEntry)
_prepared_capture = NativePaperPreparedEntry._capture

_PUBLISHER_SURFACE = _surface(NativePaperPublisher)
_PUBLISHER_CHECK = NativePaperPublisher.check
_PUBLISHER_SOURCE = cast("MemberDescriptorType", vars(NativePaperPublisher)["_source"])


@dataclass(frozen=True, slots=True, eq=False, weakref_slot=True)
class _EntryPlanOriginals:
    values: tuple[tuple[FunctionType, object, object], ...]


@dataclass(frozen=True, slots=True, eq=False, weakref_slot=True)
class _EntryPlanMetadata:
    surface: _Surface
    take: FunctionType
    check_stage: FunctionType
    originals: _EntryPlanOriginals

    def check(self) -> None:
        metadata_type = _entry_plan_metadata_type()
        if type(self) is not metadata_type:
            raise InvalidCommit("PAPER_ENTRY_ORIGINAL_PLAN_METADATA_REQUIRED")
        original = _ENTRY_PLAN_METADATA.get(self)
        if original is None:
            raise InvalidCommit("PAPER_ENTRY_ORIGINAL_PLAN_METADATA_REQUIRED")
        originals_type = _entry_plan_originals_type()
        if (
            type(self.originals) is not originals_type
            or self.surface is not original[0]()
            or self.take is not original[1]()
            or self.check_stage is not original[2]()
            or self.originals is not original[3]()
        ):
            raise InvalidCommit("PAPER_ENTRY_IMMUTABLE_PLAN_METADATA_REQUIRED")
        namespace = vars(_module("trader.sys.service.paper_plans"))
        if (
            namespace.get("_NATIVE_PAPER_ENTRY_STAGE_METADATA") is not self
            or namespace.get("NativePaperPlans") is not self.surface.cls
            or namespace.get("_take_native_paper_entry_stage") is not self.take
            or namespace.get("_check_native_paper_entry_stage") is not self.check_stage
            or any(
                fn.__globals__ is not namespace
                or fn.__globals__ is not original_globals
                or fn.__code__ is not code
                for fn, code, original_globals in self.originals.values
            )
        ):
            raise InvalidCommit("PAPER_ENTRY_ORIGINAL_PLAN_DEFINITION_REQUIRED")
        self.surface.check()


_ENTRY_PLAN_METADATA: weakref.WeakKeyDictionary[
    _EntryPlanMetadata,
    tuple[
        weakref.ReferenceType[_Surface],
        weakref.ReferenceType[FunctionType],
        weakref.ReferenceType[FunctionType],
        weakref.ReferenceType[_EntryPlanOriginals],
    ],
] = weakref.WeakKeyDictionary()


def _complete_paper_entry_plan_metadata() -> _EntryPlanMetadata:
    """Complete only the defining loaded PAPER plan module, never caller ports."""
    namespace = vars(_module("trader.sys.service.paper_plans"))
    kind = namespace.get("NativePaperPlans")
    take = namespace.get("_take_native_paper_entry_stage")
    check_stage = namespace.get("_check_native_paper_entry_stage")
    if (
        type(kind) is not type
        or type(take) is not FunctionType
        or type(check_stage) is not FunctionType
        or take.__globals__ is not namespace
        or check_stage.__globals__ is not namespace
        or namespace.get("_NATIVE_PAPER_ENTRY_STAGE_METADATA") is not None
    ):
        raise InvalidCommit("PAPER_ENTRY_PLAN_DEFINING_COMPLETION_REQUIRED")
    metadata_type = _entry_plan_metadata_type()
    originals_type = _entry_plan_originals_type()
    metadata = metadata_type(
        _surface(kind, ("__hash__", "__eq__")),
        take,
        check_stage,
        originals_type(tuple((fn, fn.__code__, fn.__globals__) for fn in (take, check_stage))),
    )
    _ENTRY_PLAN_METADATA[metadata] = (
        weakref.ref(metadata.surface),
        weakref.ref(metadata.take),
        weakref.ref(metadata.check_stage),
        weakref.ref(metadata.originals),
    )
    return metadata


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


def _entry_plan_metadata() -> _EntryPlanMetadata:
    value = vars(_module("trader.sys.service.paper_plans")).get(
        "_NATIVE_PAPER_ENTRY_STAGE_METADATA"
    )
    if type(value) is not _EntryPlanMetadata:
        raise InvalidCommit("PAPER_ENTRY_ORIGINAL_PLAN_METADATA_REQUIRED")
    _ENTRY_PLAN_METADATA_CHECK(value)
    return value


@dataclass(frozen=True, slots=True, eq=False, weakref_slot=True)
class _EntryLoan:
    capture: _Capture
    metadata: _EntryPlanMetadata
    stage: object
    data: _EntryPlanData
    deadline_ns: int
    event: ReservationEvent


def _entry_approval_json(known: DecisionReceipt) -> str:
    approval = known.answer.approval
    if approval is None:
        raise InvalidCommit("PAPER_ENTRY_APPROVAL_REQUIRED")
    return canonical_bytes(
        loads_strict(TypeAdapter(ApprovedOrderIntent).dump_json(approval))
    ).decode("ascii")


def _build_entry_claim(
    loans: weakref.WeakKeyDictionary[
        _EntryLoan,
        tuple[_Capture, _EntryPlanMetadata, object, _EntryPlanData, int, ReservationEvent],
    ],
    claimed: dict[int, weakref.ReferenceType[NativePaperPreparedEntry]],
    stages: weakref.WeakSet[object],
    registry_current: FunctionType,
    registry_role: _PreparedFunction,
    verifier: FunctionType,
    verifier_shape: _PreparedFunction,
) -> Callable[[NativePaperPreparedEntry, object], _EntryLoan]:

    def _claim_native_paper_entry(prepared: NativePaperPreparedEntry, stage: object) -> _EntryLoan:
        native_kinds: tuple[object, object] = (().__class__.__class__, (lambda: None).__class__)
        if (
            (native_type := _PREPARED_NATIVE_TYPE) is not ().__class__.__class__
            or (native_tuple := _PREPARED_NATIVE_TUPLE) is not ().__class__
            or native_type(defining_home := (lambda: None).__globals__) is not {}.__class__
            or (
                (module_kind := ModuleType) is None
                or native_type(module_kind) is not native_kinds[0]
            )
            or (not module_kind.__flags__ & 1 << 8)
            or module_kind.__flags__ & 1 << 9
            or (module_kind.__name__ != "module")
            or (module_kind.__mro__.__len__() != ("module", "object").__len__())
            or (module_kind.__mro__[1] is not ().__class__.__base__)
            or (
                (sys_module := defining_home.get("sys")) is None
                or native_type(sys_module) is not module_kind
            )
            or (
                (sys_frame := sys_module.__dict__.get("_getframe")) is None
                or native_type(sys_frame) is not [].append.__class__
            )
            or (sys_frame.__name__ != "_getframe")
            or (sys_frame.__self__ is not sys_module)
            or (
                (module_cache := sys_module.__dict__.get("modules")) is None
                or native_type(module_cache) is not {}.__class__
            )
            or (
                (canonical_source := module_cache.get("trader.risk.paper_prepared")) is None
                or native_type(canonical_source) is not module_kind
            )
            or (
                (canonical_parent := module_cache.get("trader.risk")) is None
                or native_type(canonical_parent) is not module_kind
            )
            or (
                (canonical_native := module_cache.get("trader.risk.native_paper")) is None
                or native_type(canonical_native) is not module_kind
            )
            or (
                (preparation_home := canonical_source.__dict__) is None
                or native_type(preparation_home) is not {}.__class__
            )
            or (preparation_home is not defining_home)
            or (native_type(_ENGINE_METADATA_CHECK) is not (native_function := native_kinds[1]))
            or (
                "_operating_parent" not in preparation_home
                or preparation_home["_operating_parent"] is not canonical_parent
            )
            or (
                "_operating_native_module" not in preparation_home
                or preparation_home["_operating_native_module"] is not canonical_native
            )
            or ("_operating_metadata" not in preparation_home)
            or (
                (parent_metadata := preparation_home["_operating_metadata"]) is None
                or native_type(parent_metadata) is not native_tuple
            )
            or (
                parent_metadata.__len__()
                != (
                    "module",
                    "namespace",
                    "kind",
                    "mro",
                    "image",
                    "operations",
                    "helpers",
                ).__len__()
            )
            or (
                "_NATIVE_OPERATING_EXECUTION_PARENT_METADATA" not in canonical_native.__dict__
                or canonical_native.__dict__["_NATIVE_OPERATING_EXECUTION_PARENT_METADATA"]
                is not parent_metadata
            )
            or (
                "_NATIVE_OPERATING_EXECUTION_ORIGIN" not in canonical_native.__dict__
                or canonical_native.__dict__["_NATIVE_OPERATING_EXECUTION_ORIGIN"]
                is not preparation_home.get("_operating_origin")
            )
            or (
                "ModuleType" not in preparation_home
                or native_type(parent_metadata[0]) is not preparation_home["ModuleType"]
            )
            or (
                (parent_home := parent_metadata[1]) is None
                or native_type(parent_home) is not {}.__class__
            )
            or (parent_metadata[0] is not canonical_parent)
            or (parent_home is not canonical_parent.__dict__)
            or (parent_metadata[0].__dict__ is not parent_home)
            or (
                "_NATIVE_OPERATING_EXECUTION_ORIGIN_METADATA" not in parent_home
                or parent_home["_NATIVE_OPERATING_EXECUTION_ORIGIN_METADATA"] is not parent_metadata
            )
            or (
                "_operating_parent" not in preparation_home
                or parent_metadata[0] is not preparation_home["_operating_parent"]
            )
            or (
                "_operating_home" not in preparation_home
                or parent_home is not preparation_home["_operating_home"]
            )
            or (native_type(parent_metadata[5]) is not native_tuple)
            or (parent_metadata[5].__len__() != ("declare", "require").__len__())
            or (native_type(parent_metadata[6]) is not native_tuple)
            or (parent_metadata[6].__len__() != ("check", "role").__len__())
            or (
                True
                in native_tuple(
                    native_type(pair) is not native_tuple
                    or pair.__len__() != ("name", "role").__len__()
                    or native_type(pair[0]) is not "".__class__
                    or (native_type(pair[1]) is not native_tuple)
                    or (
                        pair[1].__len__()
                        != (
                            "function",
                            "code",
                            "globals",
                            "closure",
                            "cells",
                            "defaults",
                            "keywords",
                            "items",
                        ).__len__()
                    )
                    or (pair[0] not in parent_home or parent_home[pair[0]] is not pair[1][0])
                    for pair in parent_metadata[5]
                )
            )
            or (parent_metadata[5][0][0] != "_declare_native_operating_execution_origin")
            or (parent_metadata[5][1][0] != "_require_native_operating_execution_origin")
            or (
                True
                in native_tuple(
                    native_type(role) is not native_tuple
                    or role.__len__()
                    != (
                        "function",
                        "code",
                        "globals",
                        "closure",
                        "cells",
                        "defaults",
                        "keywords",
                        "items",
                    ).__len__()
                    or native_type(role[0]) is not native_function
                    or (role[0].__code__ is not role[1])
                    or (role[0].__globals__ is not role[2])
                    or (role[0].__closure__ is not role[3])
                    or (native_type(role[4]) is not native_tuple)
                    or ((role[0].__closure__ or ()).__len__() != role[4].__len__())
                    or (
                        True
                        in native_tuple(
                            cell.cell_contents is not values.__next__()
                            for values in (role[4].__iter__(),)
                            for cell in role[0].__closure__ or ()
                        )
                    )
                    or (role[0].__defaults__ is not None)
                    or (role[0].__kwdefaults__ is not None)
                    or (role[5] is not None)
                    or (role[6] is not None)
                    or (native_type(role[7]) is not native_tuple)
                    or (role[7].__len__() != 0)
                    for role in native_tuple(pair[1] for pair in parent_metadata[5])
                    + parent_metadata[6]
                )
            )
            or (
                "_operating_origin" not in preparation_home
                or (native_origin := parent_metadata[5][1][1][0]())
                is not preparation_home["_operating_origin"]
            )
            or (native_type(native_origin) is not parent_metadata[2])
            or (
                "ModuleType" not in preparation_home
                or native_type(native_module := native_origin[0])
                is not preparation_home["ModuleType"]
            )
            or (native_module is not canonical_native)
            or (
                (native_home := native_origin[1]) is None
                or native_type(native_home) is not {}.__class__
            )
            or (native_module.__dict__ is not native_home)
            or (
                "_NATIVE_OPERATING_EXECUTION_ORIGIN" not in native_home
                or native_home["_NATIVE_OPERATING_EXECUTION_ORIGIN"] is not native_origin
            )
            or (
                "_NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION" not in native_home
                or native_home["_NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION"] is not native_origin[2]
            )
            or (native_type(native_origin[3]) is not native_tuple)
            or (native_origin[3].__len__() != ("check", "require").__len__())
            or (
                True
                in native_tuple(
                    native_type(role) is not native_tuple
                    or role.__len__()
                    != (
                        "function",
                        "code",
                        "globals",
                        "closure",
                        "cells",
                        "defaults",
                        "keywords",
                        "items",
                    ).__len__()
                    or native_type(role[0]) is not native_function
                    or (role[0].__code__ is not role[1])
                    or (role[0].__globals__ is not role[2])
                    or (role[0].__closure__ is not role[3])
                    or (native_type(role[4]) is not native_tuple)
                    or ((role[0].__closure__ or ()).__len__() != role[4].__len__())
                    or (
                        True
                        in native_tuple(
                            cell.cell_contents is not values.__next__()
                            for values in (role[4].__iter__(),)
                            for cell in role[0].__closure__ or ()
                        )
                    )
                    or (role[0].__defaults__ is not None)
                    or (role[0].__kwdefaults__ is not None)
                    or (role[5] is not None)
                    or (role[6] is not None)
                    or (native_type(role[7]) is not native_tuple)
                    or (role[7].__len__() != 0)
                    for role in native_origin[3]
                )
            )
            or (
                "_system_execution_originals" not in native_home
                or native_home["_system_execution_originals"] is not native_origin[3][0][0]
            )
            or (
                "_require_native_paper_system_execution" not in native_home
                or native_home["_require_native_paper_system_execution"]
                is not native_origin[3][1][0]
            )
            or (native_origin[3][0][0]() is not None)
            or (
                (
                    actual_native_current := native_origin[3][1][0](
                        native_origin[2], "_operating_preparation_current"
                    )
                )
                is None
                or native_type(actual_native_current) is not native_function
            )
            or (actual_native_current(), False)[1]
            or (verifier is not verifier_shape[0])
            or (verifier.__code__ is not verifier_shape[1])
            or (verifier.__globals__ is not verifier_shape[2])
            or (verifier.__closure__ is not None)
            or (verifier.__defaults__ is not None)
            or (verifier.__kwdefaults__ is not None)
            or (not verifier(registry_current, registry_role))
        ):
            raise InvalidCommit("PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED")
        registry_current()
        capture = _prepared_capture(prepared)
        capture.check(current=True)
        identity = id(prepared)
        previous = claimed.get(identity)
        if previous is not None and previous() is prepared:
            raise InvalidCommit("PAPER_ENTRY_PREPARATION_ALREADY_CLAIMED")
        metadata = _entry_plan_metadata()
        data_type = _entry_plan_data_type()
        data = metadata.check_stage(stage, caller=True)
        if (
            type(data) is not data_type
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
        if stage in stages:
            raise InvalidCommit("PAPER_ENTRY_FINAL_STAGE_ALREADY_CLAIMED")

        def forget(reference: weakref.ReferenceType[NativePaperPreparedEntry]) -> None:
            if claimed.get(identity) is reference:
                del claimed[identity]

        claimed[identity] = weakref.ref(prepared, forget)
        stages.add(stage)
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
        loan_type = _entry_loan_type()
        loan = loan_type(
            capture, metadata, stage, data, min(capture.deadline, data.deadline_ns), event
        )
        loans[loan] = (capture, metadata, stage, data, loan.deadline_ns, event)
        _check_native_paper_entry(loan, caller=True)
        return loan

    return _claim_native_paper_entry


def _build_entry_check(
    loans: weakref.WeakKeyDictionary[
        _EntryLoan,
        tuple[_Capture, _EntryPlanMetadata, object, _EntryPlanData, int, ReservationEvent],
    ],
    registry_current: FunctionType,
    registry_role: _PreparedFunction,
    verifier: FunctionType,
    verifier_shape: _PreparedFunction,
) -> _EntryChecker:

    def _check_native_paper_entry(
        loan: object, *, caller: bool, current: bool = True
    ) -> _EntryLoan:
        # Fixed defining class check precedes even weak-key hash/equality lookup;
        # completed issuance still precedes every supplied field or callback.
        native_kinds: tuple[object, object] = (().__class__.__class__, (lambda: None).__class__)
        if (
            (native_type := _PREPARED_NATIVE_TYPE) is not ().__class__.__class__
            or (native_tuple := _PREPARED_NATIVE_TUPLE) is not ().__class__
            or native_type(defining_home := (lambda: None).__globals__) is not {}.__class__
            or (
                (module_kind := ModuleType) is None
                or native_type(module_kind) is not native_kinds[0]
            )
            or (not module_kind.__flags__ & 1 << 8)
            or module_kind.__flags__ & 1 << 9
            or (module_kind.__name__ != "module")
            or (module_kind.__mro__.__len__() != ("module", "object").__len__())
            or (module_kind.__mro__[1] is not ().__class__.__base__)
            or (
                (sys_module := defining_home.get("sys")) is None
                or native_type(sys_module) is not module_kind
            )
            or (
                (sys_frame := sys_module.__dict__.get("_getframe")) is None
                or native_type(sys_frame) is not [].append.__class__
            )
            or (sys_frame.__name__ != "_getframe")
            or (sys_frame.__self__ is not sys_module)
            or (
                (module_cache := sys_module.__dict__.get("modules")) is None
                or native_type(module_cache) is not {}.__class__
            )
            or (
                (canonical_source := module_cache.get("trader.risk.paper_prepared")) is None
                or native_type(canonical_source) is not module_kind
            )
            or (
                (canonical_parent := module_cache.get("trader.risk")) is None
                or native_type(canonical_parent) is not module_kind
            )
            or (
                (canonical_native := module_cache.get("trader.risk.native_paper")) is None
                or native_type(canonical_native) is not module_kind
            )
            or (
                (preparation_home := canonical_source.__dict__) is None
                or native_type(preparation_home) is not {}.__class__
            )
            or (preparation_home is not defining_home)
            or (native_type(_ENGINE_METADATA_CHECK) is not (native_function := native_kinds[1]))
            or (
                "_operating_parent" not in preparation_home
                or preparation_home["_operating_parent"] is not canonical_parent
            )
            or (
                "_operating_native_module" not in preparation_home
                or preparation_home["_operating_native_module"] is not canonical_native
            )
            or ("_operating_metadata" not in preparation_home)
            or (
                (parent_metadata := preparation_home["_operating_metadata"]) is None
                or native_type(parent_metadata) is not native_tuple
            )
            or (
                parent_metadata.__len__()
                != (
                    "module",
                    "namespace",
                    "kind",
                    "mro",
                    "image",
                    "operations",
                    "helpers",
                ).__len__()
            )
            or (
                "_NATIVE_OPERATING_EXECUTION_PARENT_METADATA" not in canonical_native.__dict__
                or canonical_native.__dict__["_NATIVE_OPERATING_EXECUTION_PARENT_METADATA"]
                is not parent_metadata
            )
            or (
                "_NATIVE_OPERATING_EXECUTION_ORIGIN" not in canonical_native.__dict__
                or canonical_native.__dict__["_NATIVE_OPERATING_EXECUTION_ORIGIN"]
                is not preparation_home.get("_operating_origin")
            )
            or (
                "ModuleType" not in preparation_home
                or native_type(parent_metadata[0]) is not preparation_home["ModuleType"]
            )
            or (
                (parent_home := parent_metadata[1]) is None
                or native_type(parent_home) is not {}.__class__
            )
            or (parent_metadata[0] is not canonical_parent)
            or (parent_home is not canonical_parent.__dict__)
            or (parent_metadata[0].__dict__ is not parent_home)
            or (
                "_NATIVE_OPERATING_EXECUTION_ORIGIN_METADATA" not in parent_home
                or parent_home["_NATIVE_OPERATING_EXECUTION_ORIGIN_METADATA"] is not parent_metadata
            )
            or (
                "_operating_parent" not in preparation_home
                or parent_metadata[0] is not preparation_home["_operating_parent"]
            )
            or (
                "_operating_home" not in preparation_home
                or parent_home is not preparation_home["_operating_home"]
            )
            or (native_type(parent_metadata[5]) is not native_tuple)
            or (parent_metadata[5].__len__() != ("declare", "require").__len__())
            or (native_type(parent_metadata[6]) is not native_tuple)
            or (parent_metadata[6].__len__() != ("check", "role").__len__())
            or (
                True
                in native_tuple(
                    native_type(pair) is not native_tuple
                    or pair.__len__() != ("name", "role").__len__()
                    or native_type(pair[0]) is not "".__class__
                    or (native_type(pair[1]) is not native_tuple)
                    or (
                        pair[1].__len__()
                        != (
                            "function",
                            "code",
                            "globals",
                            "closure",
                            "cells",
                            "defaults",
                            "keywords",
                            "items",
                        ).__len__()
                    )
                    or (pair[0] not in parent_home or parent_home[pair[0]] is not pair[1][0])
                    for pair in parent_metadata[5]
                )
            )
            or (parent_metadata[5][0][0] != "_declare_native_operating_execution_origin")
            or (parent_metadata[5][1][0] != "_require_native_operating_execution_origin")
            or (
                True
                in native_tuple(
                    native_type(role) is not native_tuple
                    or role.__len__()
                    != (
                        "function",
                        "code",
                        "globals",
                        "closure",
                        "cells",
                        "defaults",
                        "keywords",
                        "items",
                    ).__len__()
                    or native_type(role[0]) is not native_function
                    or (role[0].__code__ is not role[1])
                    or (role[0].__globals__ is not role[2])
                    or (role[0].__closure__ is not role[3])
                    or (native_type(role[4]) is not native_tuple)
                    or ((role[0].__closure__ or ()).__len__() != role[4].__len__())
                    or (
                        True
                        in native_tuple(
                            cell.cell_contents is not values.__next__()
                            for values in (role[4].__iter__(),)
                            for cell in role[0].__closure__ or ()
                        )
                    )
                    or (role[0].__defaults__ is not None)
                    or (role[0].__kwdefaults__ is not None)
                    or (role[5] is not None)
                    or (role[6] is not None)
                    or (native_type(role[7]) is not native_tuple)
                    or (role[7].__len__() != 0)
                    for role in native_tuple(pair[1] for pair in parent_metadata[5])
                    + parent_metadata[6]
                )
            )
            or (
                "_operating_origin" not in preparation_home
                or (native_origin := parent_metadata[5][1][1][0]())
                is not preparation_home["_operating_origin"]
            )
            or (native_type(native_origin) is not parent_metadata[2])
            or (
                "ModuleType" not in preparation_home
                or native_type(native_module := native_origin[0])
                is not preparation_home["ModuleType"]
            )
            or (native_module is not canonical_native)
            or (
                (native_home := native_origin[1]) is None
                or native_type(native_home) is not {}.__class__
            )
            or (native_module.__dict__ is not native_home)
            or (
                "_NATIVE_OPERATING_EXECUTION_ORIGIN" not in native_home
                or native_home["_NATIVE_OPERATING_EXECUTION_ORIGIN"] is not native_origin
            )
            or (
                "_NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION" not in native_home
                or native_home["_NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION"] is not native_origin[2]
            )
            or (native_type(native_origin[3]) is not native_tuple)
            or (native_origin[3].__len__() != ("check", "require").__len__())
            or (
                True
                in native_tuple(
                    native_type(role) is not native_tuple
                    or role.__len__()
                    != (
                        "function",
                        "code",
                        "globals",
                        "closure",
                        "cells",
                        "defaults",
                        "keywords",
                        "items",
                    ).__len__()
                    or native_type(role[0]) is not native_function
                    or (role[0].__code__ is not role[1])
                    or (role[0].__globals__ is not role[2])
                    or (role[0].__closure__ is not role[3])
                    or (native_type(role[4]) is not native_tuple)
                    or ((role[0].__closure__ or ()).__len__() != role[4].__len__())
                    or (
                        True
                        in native_tuple(
                            cell.cell_contents is not values.__next__()
                            for values in (role[4].__iter__(),)
                            for cell in role[0].__closure__ or ()
                        )
                    )
                    or (role[0].__defaults__ is not None)
                    or (role[0].__kwdefaults__ is not None)
                    or (role[5] is not None)
                    or (role[6] is not None)
                    or (native_type(role[7]) is not native_tuple)
                    or (role[7].__len__() != 0)
                    for role in native_origin[3]
                )
            )
            or (
                "_system_execution_originals" not in native_home
                or native_home["_system_execution_originals"] is not native_origin[3][0][0]
            )
            or (
                "_require_native_paper_system_execution" not in native_home
                or native_home["_require_native_paper_system_execution"]
                is not native_origin[3][1][0]
            )
            or (native_origin[3][0][0]() is not None)
            or (
                (
                    actual_native_current := native_origin[3][1][0](
                        native_origin[2], "_operating_preparation_current"
                    )
                )
                is None
                or native_type(actual_native_current) is not native_function
            )
            or (actual_native_current(), False)[1]
            or (verifier is not verifier_shape[0])
            or (verifier.__code__ is not verifier_shape[1])
            or (verifier.__globals__ is not verifier_shape[2])
            or (verifier.__closure__ is not None)
            or (verifier.__defaults__ is not None)
            or (verifier.__kwdefaults__ is not None)
            or (not verifier(registry_current, registry_role))
        ):
            raise InvalidCommit("PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED")
        registry_current()
        loan_type = _entry_loan_type()
        if type(loan) is not loan_type or loan not in loans:
            raise InvalidCommit("PAPER_ENTRY_UNISSUED_OR_RETIRED_LOAN")
        original = loans[loan]
        if (
            loan.capture is not original[0]
            or loan.metadata is not original[1]
            or loan.stage is not original[2]
            or loan.data is not original[3]
            or type(loan.deadline_ns) is not int
            or loan.deadline_ns != original[4]
            or loan.event is not original[5]
        ):
            raise InvalidCommit("PAPER_ENTRY_IMMUTABLE_LOAN_CAPTURE_CHANGED")
        capture = loan.capture
        _ENGINE_METADATA_CHECK(capture.engine_metadata, capture.engine)
        capture.metadata.check()
        raw = _runtime_storage(capture.metadata, capture.runtime)
        _ENTRY_PLAN_METADATA_CHECK(loan.metadata)
        data_type = _entry_plan_data_type()
        data = loan.metadata.check_stage(loan.stage, caller=caller and current)
        if type(data) is not data_type or type(loan.data) is not data_type:
            raise InvalidCommit("PAPER_ENTRY_ORIGINAL_PLAN_DATA_REQUIRED")
        if data != loan.data:
            raise InvalidCommit("PAPER_ENTRY_IMMUTABLE_PLAN_STAGE_CHANGED")
        repository = capture.repository
        if (
            raw is not capture.storage
            or any(raw.get(name, _ABSENT) is not value for name, value in capture.pins)
            or capture.engine._repository is not repository
            or repository._closed
            or repository._store is not capture.backend
            or repository._publisher is not capture.publisher
            or repository._original_publisher is not capture.publisher
            or repository._store._writer is not capture.writer
            or repository._store._clock is not capture.clock
            or repository._configuration is not capture.configuration
            or repository._clock_controller is not capture.controller
            or (current and not _same_root(repository._capture_root(), capture.root))
            or capture.clock.monotonic_ns() >= loan.deadline_ns
            or capture.known.request.intent != capture.intent
            or capture.task() is None
        ):
            raise InvalidCommit("PAPER_ENTRY_CURRENT_LOAN_CUSTODY_CHANGED")
        capture.metadata.started(capture.runtime)
        if capture.metadata.store(capture.runtime) is not raw.get("_store"):
            raise InvalidCommit("PAPER_ENTRY_ORIGINAL_STORE_CHANGED")
        if (
            _configuration_association(capture.metadata, raw, repository, capture.runtime)
            is not capture.configuration_owner
        ):
            raise InvalidCommit("PAPER_ENTRY_CONFIGURATION_OWNER_CHANGED")
        _PUBLISHER_SURFACE.check()
        _PUBLISHER_CHECK(capture.publisher, repository)
        if caller:
            _prepared_original_caller(capture)
            if current:
                capture.check(current=True)
        return loan

    return _check_native_paper_entry


def _build_entry_finish(
    loans: weakref.WeakKeyDictionary[
        _EntryLoan,
        tuple[_Capture, _EntryPlanMetadata, object, _EntryPlanData, int, ReservationEvent],
    ],
    registry_current: FunctionType,
    registry_role: _PreparedFunction,
    verifier: FunctionType,
    verifier_shape: _PreparedFunction,
) -> Callable[[object], None]:

    def _finish_native_paper_entry(loan: object) -> None:
        # Called only after the original physical work is accounted and reaped.
        native_kinds: tuple[object, object] = (().__class__.__class__, (lambda: None).__class__)
        if (
            (native_type := _PREPARED_NATIVE_TYPE) is not ().__class__.__class__
            or (native_tuple := _PREPARED_NATIVE_TUPLE) is not ().__class__
            or native_type(defining_home := (lambda: None).__globals__) is not {}.__class__
            or (
                (module_kind := ModuleType) is None
                or native_type(module_kind) is not native_kinds[0]
            )
            or (not module_kind.__flags__ & 1 << 8)
            or module_kind.__flags__ & 1 << 9
            or (module_kind.__name__ != "module")
            or (module_kind.__mro__.__len__() != ("module", "object").__len__())
            or (module_kind.__mro__[1] is not ().__class__.__base__)
            or (
                (sys_module := defining_home.get("sys")) is None
                or native_type(sys_module) is not module_kind
            )
            or (
                (sys_frame := sys_module.__dict__.get("_getframe")) is None
                or native_type(sys_frame) is not [].append.__class__
            )
            or (sys_frame.__name__ != "_getframe")
            or (sys_frame.__self__ is not sys_module)
            or (
                (module_cache := sys_module.__dict__.get("modules")) is None
                or native_type(module_cache) is not {}.__class__
            )
            or (
                (canonical_source := module_cache.get("trader.risk.paper_prepared")) is None
                or native_type(canonical_source) is not module_kind
            )
            or (
                (canonical_parent := module_cache.get("trader.risk")) is None
                or native_type(canonical_parent) is not module_kind
            )
            or (
                (canonical_native := module_cache.get("trader.risk.native_paper")) is None
                or native_type(canonical_native) is not module_kind
            )
            or (
                (preparation_home := canonical_source.__dict__) is None
                or native_type(preparation_home) is not {}.__class__
            )
            or (preparation_home is not defining_home)
            or (native_type(_ENGINE_METADATA_CHECK) is not (native_function := native_kinds[1]))
            or (
                "_operating_parent" not in preparation_home
                or preparation_home["_operating_parent"] is not canonical_parent
            )
            or (
                "_operating_native_module" not in preparation_home
                or preparation_home["_operating_native_module"] is not canonical_native
            )
            or ("_operating_metadata" not in preparation_home)
            or (
                (parent_metadata := preparation_home["_operating_metadata"]) is None
                or native_type(parent_metadata) is not native_tuple
            )
            or (
                parent_metadata.__len__()
                != (
                    "module",
                    "namespace",
                    "kind",
                    "mro",
                    "image",
                    "operations",
                    "helpers",
                ).__len__()
            )
            or (
                "_NATIVE_OPERATING_EXECUTION_PARENT_METADATA" not in canonical_native.__dict__
                or canonical_native.__dict__["_NATIVE_OPERATING_EXECUTION_PARENT_METADATA"]
                is not parent_metadata
            )
            or (
                "_NATIVE_OPERATING_EXECUTION_ORIGIN" not in canonical_native.__dict__
                or canonical_native.__dict__["_NATIVE_OPERATING_EXECUTION_ORIGIN"]
                is not preparation_home.get("_operating_origin")
            )
            or (
                "ModuleType" not in preparation_home
                or native_type(parent_metadata[0]) is not preparation_home["ModuleType"]
            )
            or (
                (parent_home := parent_metadata[1]) is None
                or native_type(parent_home) is not {}.__class__
            )
            or (parent_metadata[0] is not canonical_parent)
            or (parent_home is not canonical_parent.__dict__)
            or (parent_metadata[0].__dict__ is not parent_home)
            or (
                "_NATIVE_OPERATING_EXECUTION_ORIGIN_METADATA" not in parent_home
                or parent_home["_NATIVE_OPERATING_EXECUTION_ORIGIN_METADATA"] is not parent_metadata
            )
            or (
                "_operating_parent" not in preparation_home
                or parent_metadata[0] is not preparation_home["_operating_parent"]
            )
            or (
                "_operating_home" not in preparation_home
                or parent_home is not preparation_home["_operating_home"]
            )
            or (native_type(parent_metadata[5]) is not native_tuple)
            or (parent_metadata[5].__len__() != ("declare", "require").__len__())
            or (native_type(parent_metadata[6]) is not native_tuple)
            or (parent_metadata[6].__len__() != ("check", "role").__len__())
            or (
                True
                in native_tuple(
                    native_type(pair) is not native_tuple
                    or pair.__len__() != ("name", "role").__len__()
                    or native_type(pair[0]) is not "".__class__
                    or (native_type(pair[1]) is not native_tuple)
                    or (
                        pair[1].__len__()
                        != (
                            "function",
                            "code",
                            "globals",
                            "closure",
                            "cells",
                            "defaults",
                            "keywords",
                            "items",
                        ).__len__()
                    )
                    or (pair[0] not in parent_home or parent_home[pair[0]] is not pair[1][0])
                    for pair in parent_metadata[5]
                )
            )
            or (parent_metadata[5][0][0] != "_declare_native_operating_execution_origin")
            or (parent_metadata[5][1][0] != "_require_native_operating_execution_origin")
            or (
                True
                in native_tuple(
                    native_type(role) is not native_tuple
                    or role.__len__()
                    != (
                        "function",
                        "code",
                        "globals",
                        "closure",
                        "cells",
                        "defaults",
                        "keywords",
                        "items",
                    ).__len__()
                    or native_type(role[0]) is not native_function
                    or (role[0].__code__ is not role[1])
                    or (role[0].__globals__ is not role[2])
                    or (role[0].__closure__ is not role[3])
                    or (native_type(role[4]) is not native_tuple)
                    or ((role[0].__closure__ or ()).__len__() != role[4].__len__())
                    or (
                        True
                        in native_tuple(
                            cell.cell_contents is not values.__next__()
                            for values in (role[4].__iter__(),)
                            for cell in role[0].__closure__ or ()
                        )
                    )
                    or (role[0].__defaults__ is not None)
                    or (role[0].__kwdefaults__ is not None)
                    or (role[5] is not None)
                    or (role[6] is not None)
                    or (native_type(role[7]) is not native_tuple)
                    or (role[7].__len__() != 0)
                    for role in native_tuple(pair[1] for pair in parent_metadata[5])
                    + parent_metadata[6]
                )
            )
            or (
                "_operating_origin" not in preparation_home
                or (native_origin := parent_metadata[5][1][1][0]())
                is not preparation_home["_operating_origin"]
            )
            or (native_type(native_origin) is not parent_metadata[2])
            or (
                "ModuleType" not in preparation_home
                or native_type(native_module := native_origin[0])
                is not preparation_home["ModuleType"]
            )
            or (native_module is not canonical_native)
            or (
                (native_home := native_origin[1]) is None
                or native_type(native_home) is not {}.__class__
            )
            or (native_module.__dict__ is not native_home)
            or (
                "_NATIVE_OPERATING_EXECUTION_ORIGIN" not in native_home
                or native_home["_NATIVE_OPERATING_EXECUTION_ORIGIN"] is not native_origin
            )
            or (
                "_NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION" not in native_home
                or native_home["_NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION"] is not native_origin[2]
            )
            or (native_type(native_origin[3]) is not native_tuple)
            or (native_origin[3].__len__() != ("check", "require").__len__())
            or (
                True
                in native_tuple(
                    native_type(role) is not native_tuple
                    or role.__len__()
                    != (
                        "function",
                        "code",
                        "globals",
                        "closure",
                        "cells",
                        "defaults",
                        "keywords",
                        "items",
                    ).__len__()
                    or native_type(role[0]) is not native_function
                    or (role[0].__code__ is not role[1])
                    or (role[0].__globals__ is not role[2])
                    or (role[0].__closure__ is not role[3])
                    or (native_type(role[4]) is not native_tuple)
                    or ((role[0].__closure__ or ()).__len__() != role[4].__len__())
                    or (
                        True
                        in native_tuple(
                            cell.cell_contents is not values.__next__()
                            for values in (role[4].__iter__(),)
                            for cell in role[0].__closure__ or ()
                        )
                    )
                    or (role[0].__defaults__ is not None)
                    or (role[0].__kwdefaults__ is not None)
                    or (role[5] is not None)
                    or (role[6] is not None)
                    or (native_type(role[7]) is not native_tuple)
                    or (role[7].__len__() != 0)
                    for role in native_origin[3]
                )
            )
            or (
                "_system_execution_originals" not in native_home
                or native_home["_system_execution_originals"] is not native_origin[3][0][0]
            )
            or (
                "_require_native_paper_system_execution" not in native_home
                or native_home["_require_native_paper_system_execution"]
                is not native_origin[3][1][0]
            )
            or (native_origin[3][0][0]() is not None)
            or (
                (
                    actual_native_current := native_origin[3][1][0](
                        native_origin[2], "_operating_preparation_current"
                    )
                )
                is None
                or native_type(actual_native_current) is not native_function
            )
            or (actual_native_current(), False)[1]
            or (verifier is not verifier_shape[0])
            or (verifier.__code__ is not verifier_shape[1])
            or (verifier.__globals__ is not verifier_shape[2])
            or (verifier.__closure__ is not None)
            or (verifier.__defaults__ is not None)
            or (verifier.__kwdefaults__ is not None)
            or (not verifier(registry_current, registry_role))
        ):
            raise InvalidCommit("PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED")
        registry_current()
        loan_type = _entry_loan_type()
        if type(loan) is not loan_type or loan not in loans:
            raise InvalidCommit("PAPER_ENTRY_ORIGINAL_RETIREMENT_LOAN_REQUIRED")
        del loans[loan]

    return _finish_native_paper_entry


_build_entry_claim = _single_use_prepared_builder(_build_entry_claim)
_build_entry_check = _single_use_prepared_builder(_build_entry_check)
_build_entry_finish = _single_use_prepared_builder(_build_entry_finish)


def _complete_entry_registries(
    claim_builder: _EntryClaimBuilder = _build_entry_claim,
    check_builder: _EntryCheckBuilder = _build_entry_check,
    finish_builder: _EntryFinishBuilder = _build_entry_finish,
) -> tuple[
    Callable[[NativePaperPreparedEntry, object], _EntryLoan],
    _EntryChecker,
    Callable[[object], None],
]:
    loans: weakref.WeakKeyDictionary[
        _EntryLoan,
        tuple[_Capture, _EntryPlanMetadata, object, _EntryPlanData, int, ReservationEvent],
    ] = weakref.WeakKeyDictionary()
    claimed: dict[int, weakref.ReferenceType[NativePaperPreparedEntry]] = {}
    stages: weakref.WeakSet[object] = weakref.WeakSet()
    return (
        claim_builder(
            loans,
            claimed,
            stages,
            _prepared_registry_current,
            _registry_current_role,
            _prepared_verifier,
            _prepared_verifier_role,
        ),
        check_builder(
            loans,
            _prepared_registry_current,
            _registry_current_role,
            _prepared_verifier,
            _prepared_verifier_role,
        ),
        finish_builder(
            loans,
            _prepared_registry_current,
            _registry_current_role,
            _prepared_verifier,
            _prepared_verifier_role,
        ),
    )


(_claim_native_paper_entry, _check_native_paper_entry, _finish_native_paper_entry) = (
    _complete_entry_registries()
)
del _complete_entry_registries, _build_entry_claim, _build_entry_check, _build_entry_finish
del _single_use_prepared_builder


_ENTRY_PLAN_METADATA_CHECK = _EntryPlanMetadata.check

_ENTRY_PLAN_METADATA_SURFACE = _surface(_EntryPlanMetadata, ("__hash__", "__eq__"))
_ENTRY_LOAN_SURFACE = _surface(_EntryLoan, ("__hash__", "__eq__"))


_ENTRY_PLAN_ORIGINALS_SURFACE = _surface(_EntryPlanOriginals)
_ENTRY_PLAN_DATA_SURFACE = _surface(_EntryPlanData)


def _entry_plan_originals_type() -> type[_EntryPlanOriginals]:
    """Defining class binding and descriptors FIRST; never a stage/entry grant."""
    _ENTRY_PLAN_ORIGINALS_SURFACE.check()
    if _EntryPlanOriginals is not _ENTRY_PLAN_ORIGINALS_SURFACE.cls:
        raise InvalidCommit("PAPER_ENTRY_ORIGINAL_FUNCTION_DATA_DEFINITION_REQUIRED")
    return _EntryPlanOriginals


def _entry_plan_data_type() -> type[_EntryPlanData]:
    """Return only the original DATA class after its complete defining fence."""
    _ENTRY_PLAN_DATA_SURFACE.check()
    if _EntryPlanData is not _ENTRY_PLAN_DATA_SURFACE.cls:
        raise InvalidCommit("PAPER_ENTRY_ORIGINAL_PLAN_DATA_DEFINITION_REQUIRED")
    return _EntryPlanData


def _entry_plan_metadata_type() -> type[_EntryPlanMetadata]:
    _ENTRY_PLAN_METADATA_SURFACE.check()
    if _EntryPlanMetadata is not _ENTRY_PLAN_METADATA_SURFACE.cls:
        raise InvalidCommit("PAPER_ENTRY_ORIGINAL_PLAN_METADATA_DEFINITION_REQUIRED")
    return _EntryPlanMetadata


def _entry_loan_type() -> type[_EntryLoan]:
    _ENTRY_LOAN_SURFACE.check()
    if _EntryLoan is not _ENTRY_LOAN_SURFACE.cls:
        raise InvalidCommit("PAPER_ENTRY_ORIGINAL_LOAN_DEFINITION_REQUIRED")
    return _EntryLoan


_complete_native_paper_entry_engine, _engine_metadata_origin = _make_engine_completion(
    _prepared_registry_current,
    _registry_current_role,
    _prepared_verifier,
    _prepared_verifier_role,
    _operating_origin[3][1][0](_operating_origin[2], "_operating_preparation_current"),
)

_NATIVE_OPERATING_PREPARATION_COMPLETION = _operating_origin[3][1][0](
    _operating_origin[2], "_declare_operating_preparation"
)()
del _operating_name, _operating_role, _operating_function
