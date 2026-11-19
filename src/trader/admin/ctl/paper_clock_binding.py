"""Closed defining-module metadata for the actual native PAPER clock owner.

Admin never imports the service package. The completed, canonical service
module declares its sole concrete owner once, through a zero-argument factory.
The protocol is an annotation only: instance authority remains in that owner's
original completed-constructor registry and current lifetime checks.
"""

import sys
from collections.abc import Callable, Mapping
from types import FunctionType, ModuleType
from typing import Any, Protocol, TypeGuard, cast

from trader.adapters.base.transport import HttpTransport
from trader.adapters.binance.budget import WeightBudget
from trader.adapters.binance.client import ReadClient
from trader.adapters.binance.endpoints import HostKind
from trader.adapters.binance.market_client import BinanceMarketClient
from trader.adapters.binance.settings import BinanceReadSettings
from trader.admin.ctl.clock_service import _OwnedExchangeTime
from trader.marketdata.restmeter import MeteredRest
from trader.risk.native_paper import NativePaperRiskRepository
from trader_domain.clock import Clock
from trader_domain.clock_service import OwnedClockService, OwnedExchangeTime
from trader_domain.market_quality import RestRttWindow


class NativePaperMarketBundle(Protocol):
    """Read-only composition contract; structural equality grants nothing."""

    _clock: Clock
    _raw_client: ReadClient
    _market: BinanceMarketClient
    _transport: HttpTransport
    _repository: NativePaperRiskRepository
    _settings: BinanceReadSettings
    _budgets: Mapping[HostKind, WeightBudget]
    _window: RestRttWindow

    @property
    def _reader(self) -> OwnedExchangeTime: ...

    @property
    def _handler(self) -> Callable[[], None]: ...

    @property
    def repository(self) -> NativePaperRiskRepository: ...

    @property
    def service(self) -> OwnedClockService: ...

    @property
    def exchange_time(self) -> OwnedExchangeTime: ...

    @property
    def market(self) -> BinanceMarketClient: ...

    @property
    def metered_rest(self) -> MeteredRest: ...


class _NativeClockPorts(tuple[Any, ...]):
    __slots__ = ()


_PORTS_KIND = _NativeClockPorts
_FUNCTION_NAMES = (
    "native_paper_market_bundle_values",
    "native_paper_market_owned_reader",
    "_require_original_clock_class",
)
_GLOBAL_NAMES = (
    "_CONSTRUCTED",
    "_ISSUED",
    "_CLOCK_NAMESPACES",
    "_CLOCK_STORAGE",
    "_CLOCK_METADATA",
    "_CLOCK_ORIGIN_FIELDS",
    "_CLOCK_STORAGE_FIELDS",
    "_CLOSED_ISSUANCE",
)
_PORT_COUNT = 5


def _make_declaration() -> Callable[
    [], tuple[Callable[[], _NativeClockPorts], Callable[[_NativeClockPorts], None]]
]:
    namespace = globals()
    if any(
        name in namespace for name in ("_DECLARE_NATIVE_PAPER_CLOCK", "_canonical", "_CANONICAL")
    ):
        raise RuntimeError("PAPER_CLOCK_MARKET_DECLARATION_REFUSED")
    builder = namespace["_make_declaration"]
    kind = _PORTS_KIND
    issued: list[tuple[_NativeClockPorts, dict[str, Any], tuple[tuple[object, object], ...]]] = []
    completed = False

    def _canonical(ports: _NativeClockPorts) -> None:
        module = sys.modules.get("trader.sys.service.paper_clock")
        witness = next((row for row in issued if row[0] is ports), None)
        if type(module) is not ModuleType or type(ports) is not _PORTS_KIND or witness is None:
            raise RuntimeError("PAPER_CLOCK_MARKET_CANONICAL_EXPORTS_REQUIRED")
        namespace, codes = witness[1], witness[2]
        if tuple.__len__(ports) != _PORT_COUNT:
            raise RuntimeError("PAPER_CLOCK_MARKET_CANONICAL_EXPORTS_REQUIRED")
        kind, constructor, functions, globals_, metadata = (
            tuple.__getitem__(ports, i) for i in range(_PORT_COUNT)
        )
        if (
            type(kind) is not type
            or type(constructor) is not FunctionType
            or vars(module) is not namespace
            or namespace.get("_NATIVE_PAPER_CLOCK_PORTS") is not ports
            or namespace.get("NativePaperClockBundle") is not kind
            or vars(kind).get("__init__") is not constructor
            or vars(kind).get("require_current_metadata") is not metadata
            or any(namespace.get(name) is not operation for name, operation in functions)
            or any(namespace.get(name) is not original for name, original in globals_)
            or any(
                type(operation) is not FunctionType
                or operation.__globals__ is not namespace
                or operation.__code__ is not code
                for operation, code in codes
            )
        ):
            raise RuntimeError("PAPER_CLOCK_MARKET_CANONICAL_EXPORTS_REQUIRED")

    def declare() -> _NativeClockPorts:
        module = sys.modules.get("trader.sys.service.paper_clock")
        if type(module) is not ModuleType:
            raise RuntimeError("PAPER_CLOCK_MARKET_COMPLETED_MODULE_REQUIRED")
        namespace = vars(module)
        owner = namespace.get("NativePaperClockBundle")
        if (
            issued
            or "_NATIVE_PAPER_CLOCK_PORTS" in namespace
            or type(owner) is not type
            or type(vars(owner).get("__init__")) is not FunctionType
            or type(vars(owner).get("require_current_metadata")) is not FunctionType
            or any(type(namespace.get(name)) is not FunctionType for name in _FUNCTION_NAMES)
            or any(name not in namespace for name in _GLOBAL_NAMES)
        ):
            raise RuntimeError("PAPER_CLOCK_MARKET_DECLARATION_REFUSED")
        constructor = vars(owner)["__init__"]
        metadata = vars(owner)["require_current_metadata"]
        functions = tuple((name, namespace[name]) for name in _FUNCTION_NAMES)
        originals = (constructor, metadata, *(operation for _, operation in functions))
        if any(operation.__globals__ is not namespace for operation in originals):
            raise RuntimeError("PAPER_CLOCK_MARKET_DECLARATION_REFUSED")
        result = tuple.__new__(
            kind,
            (
                owner,
                constructor,
                functions,
                tuple((name, namespace[name]) for name in _GLOBAL_NAMES),
                metadata,
            ),
        )
        issued.append(
            (result, namespace, tuple((operation, operation.__code__) for operation in originals))
        )
        return result

    def complete() -> tuple[Callable[[], _NativeClockPorts], Callable[[_NativeClockPorts], None]]:
        nonlocal completed
        if (
            completed
            or namespace.get("_complete_clock_ports") is not complete
            or namespace.get("_make_declaration") is not builder
        ):
            raise RuntimeError("PAPER_CLOCK_MARKET_DECLARATION_REFUSED")
        completed = True
        del namespace["_make_declaration"], namespace["_complete_clock_ports"]
        return declare, _canonical

    return complete


_complete_clock_ports = _make_declaration()
_DECLARE_NATIVE_PAPER_CLOCK, _canonical = _complete_clock_ports()
_CANONICAL = _canonical


def _ports() -> _NativeClockPorts:
    module = sys.modules.get("trader.sys.service.paper_clock")
    if type(module) is not ModuleType:
        raise RuntimeError("PAPER_CLOCK_MARKET_COMPLETED_MODULE_REQUIRED")
    ports = vars(module).get("_NATIVE_PAPER_CLOCK_PORTS")
    if type(ports) is not _PORTS_KIND:
        raise RuntimeError("PAPER_CLOCK_MARKET_CANONICAL_EXPORTS_REQUIRED")
    _CANONICAL(ports)
    return ports


def is_native_paper_market_bundle(value: object) -> TypeGuard[NativePaperMarketBundle]:
    module = sys.modules.get("trader.sys.service.paper_clock")
    if type(module) is not ModuleType:
        return False
    ports = vars(module).get("_NATIVE_PAPER_CLOCK_PORTS")
    if type(ports) is not _PORTS_KIND:
        return False
    _CANONICAL(ports)
    return type(value) is tuple.__getitem__(ports, 0)


def native_paper_market_bundle_values(value: object) -> dict[str, Any]:
    ports = _ports()
    if type(value) is not tuple.__getitem__(ports, 0):
        raise RuntimeError("PAPER_CLOCK_ORIGINAL_CONSTRUCTION_REQUIRED")
    functions = tuple.__getitem__(ports, 2)
    operation = cast("Callable[[object], dict[str, Any]]", tuple.__getitem__(functions, 0)[1])
    return operation(value)


def native_paper_market_owned_reader(value: object) -> _OwnedExchangeTime:
    ports = _ports()
    if type(value) is not tuple.__getitem__(ports, 0):
        raise RuntimeError("PAPER_CLOCK_ORIGINAL_CONSTRUCTION_REQUIRED")
    functions = tuple.__getitem__(ports, 2)
    operation = cast("Callable[[object], _OwnedExchangeTime]", tuple.__getitem__(functions, 1)[1])
    return operation(value)


def _defining_operations() -> tuple[
    Callable[[object], TypeGuard[NativePaperMarketBundle]],
    Callable[[object], dict[str, Any]],
    Callable[[object], _OwnedExchangeTime],
]:
    predicate = is_native_paper_market_bundle
    values = native_paper_market_bundle_values
    reader = native_paper_market_owned_reader
    namespace = globals()
    originals = tuple((operation, operation.__code__) for operation in (predicate, values, reader))

    def current() -> None:
        if any(
            operation.__globals__ is not namespace or operation.__code__ is not code
            for operation, code in originals
        ):
            raise RuntimeError("PAPER_CLOCK_MARKET_ORIGINAL_OPERATION_REQUIRED")

    def original_predicate(value: object) -> TypeGuard[NativePaperMarketBundle]:
        current()
        return predicate(value)

    def original_values(value: object) -> dict[str, Any]:
        current()
        return values(value)

    def original_reader(value: object) -> _OwnedExchangeTime:
        current()
        return reader(value)

    return original_predicate, original_values, original_reader


(
    _original_is_native_paper_market_bundle,
    _original_native_paper_market_bundle_values,
    _original_native_paper_market_owned_reader,
) = _defining_operations()


_NATIVE_PAPER_MARKET_WRAPPERS = (
    ("_original_is_native_paper_market_bundle", _original_is_native_paper_market_bundle),
    ("_original_native_paper_market_bundle_values", _original_native_paper_market_bundle_values),
    ("_original_native_paper_market_owned_reader", _original_native_paper_market_owned_reader),
)
_NATIVE_PAPER_MARKET_SHARED_CURRENT = cast(
    "FunctionType",
    next(
        cell.cell_contents
        for name, cell in zip(
            _original_is_native_paper_market_bundle.__code__.co_freevars,
            _original_is_native_paper_market_bundle.__closure__ or (),
            strict=True,
        )
        if name == "current"
    ),
)
_NATIVE_PAPER_MARKET_CLOSED_ROLES = tuple(
    (
        name,
        operation,
        operation.__code__,
        operation.__globals__,
        operation.__closure__,
        tuple(cell.cell_contents for cell in operation.__closure__ or ()),
    )
    for name, value in (
        *_NATIVE_PAPER_MARKET_WRAPPERS,
        ("_NATIVE_PAPER_MARKET_SHARED_CURRENT", _NATIVE_PAPER_MARKET_SHARED_CURRENT),
    )
    for operation in (cast("FunctionType", value),)
)


class _PaperServiceClockCompletion(tuple[object, ...]):
    """Two fixed defining completions; never an owner or caller registration."""

    __slots__ = ()


def _complete_paper_service_clock_origins() -> tuple[
    _PaperServiceClockCompletion,
    Callable[[], _PaperServiceClockCompletion],
    Callable[[_PaperServiceClockCompletion], None],
]:
    kind = _PaperServiceClockCompletion
    issued: dict[str, _PaperServiceClockCompletion] = {}
    binding_namespace = globals()
    ports, canonical = _ports, _canonical

    def role(fn: object) -> tuple[object, ...]:
        if type(fn) is not FunctionType:
            raise RuntimeError("PAPER_SERVICE_CLOCK_DEFINITION_REQUIRED")
        cells = fn.__closure__
        return fn, fn.__code__, fn.__globals__, cells, tuple(c.cell_contents for c in cells or ())

    def check(value: _PaperServiceClockCompletion) -> None:
        width = len(("tag", "namespace", "export", "bindings", "roles", "operations", "checker"))
        if type(value) is not kind or tuple.__len__(value) != width:
            raise RuntimeError("PAPER_SERVICE_CLOCK_COMPLETION_REQUIRED")
        tag, namespace, exported, bindings, _roles, _operations, _checker = value
        if (
            type(tag) is not str
            or issued.get(tag) is not value
            or type(namespace) is not dict
            or namespace.get(exported) is not value
        ):
            raise RuntimeError("PAPER_SERVICE_CLOCK_COMPLETION_REQUIRED")
        pairs = cast("tuple[tuple[str, object], ...]", bindings)
        if any(namespace.get(name) is not original for name, original in pairs):
            raise RuntimeError("PAPER_SERVICE_CLOCK_DEFINITION_CHANGED")

    binding = tuple.__new__(
        kind,
        (
            "BINDING",
            binding_namespace,
            "_PAPER_SERVICE_CLOCK_BINDING",
            (("_ports", ports), ("_canonical", canonical), ("_CANONICAL", _CANONICAL)),
            (role(ports), role(canonical)),
            (("ports", role(ports)),),
            role(check),
        ),
    )
    issued["BINDING"] = binding

    def declare_native() -> _PaperServiceClockCompletion:
        module = sys.modules.get("trader.sys.service.paper_clock")
        if type(module) is not ModuleType or "NATIVE" in issued:
            raise RuntimeError("PAPER_SERVICE_CLOCK_COMPLETION_REQUIRED")
        namespace = vars(module)
        owner = namespace.get("NativePaperClockBundle")
        if type(owner) is not type or "_PAPER_SERVICE_CLOCK_ORIGINALS" in namespace:
            raise RuntimeError("PAPER_SERVICE_CLOCK_DEFINITION_REQUIRED")
        names = (
            "__init__",
            "require_current_metadata",
            "quiesce",
            "close",
            "_ensure_quiesce",
            "_drain",
            "_retire_completed",
            "_observe",
        )
        methods = tuple((name, vars(owner).get(name)) for name in names)
        service = vars(owner).get("service")
        runtime_check = vars(owner).get("_check_runtime_methods")
        class_check = namespace.get("_require_original_clock_class")
        if (
            type(service) is not property
            or type(service.fget) is not FunctionType
            or type(runtime_check) is not staticmethod
            or type(runtime_check.__func__) is not FunctionType
        ):
            raise RuntimeError("PAPER_SERVICE_CLOCK_DEFINITION_REQUIRED")
        operations = (
            *methods,
            ("service", service.fget),
            ("class_check", class_check),
        )
        result = tuple.__new__(
            kind,
            (
                "NATIVE",
                namespace,
                "_PAPER_SERVICE_CLOCK_ORIGINALS",
                (("NativePaperClockBundle", owner), ("_require_original_clock_class", class_check)),
                (*tuple(role(fn) for _name, fn in operations), role(runtime_check.__func__)),
                tuple((name, role(fn)) for name, fn in operations),
                role(check),
            ),
        )
        issued["NATIVE"] = result
        return result

    return binding, declare_native, check


(
    _PAPER_SERVICE_CLOCK_BINDING,
    _DECLARE_PAPER_SERVICE_CLOCK,
    _PAPER_SERVICE_CLOCK_CANONICAL,
) = _complete_paper_service_clock_origins()


class _PaperServiceCompletionBridge(tuple[object, ...]):
    """The sole actual Service definition, closed at that module's EOF."""

    __slots__ = ()


def _complete_paper_service_bridge() -> tuple[Callable[[], object], Callable[[], None]]:
    kind = _PaperServiceCompletionBridge
    declared: dict[str, _PaperServiceCompletionBridge] = {}

    def declare() -> None:
        module = sys.modules.get("trader.sys.service.paper_service")
        if declared or type(module) is not ModuleType:
            raise RuntimeError("PAPER_SERVICE_DEFINING_COMPLETION_REQUIRED")
        namespace = vars(module)
        operation = namespace.get("_require_native_paper_service")
        completion = namespace.get("_NATIVE_PAPER_SERVICE_COMPLETION")
        service_kind = namespace.get("NativePaperService")
        if type(operation) is not FunctionType or type(service_kind) is not type:
            raise RuntimeError("PAPER_SERVICE_DEFINING_COMPLETION_REQUIRED")
        cells = operation.__closure__
        declared["SERVICE"] = tuple.__new__(
            kind,
            (
                module,
                namespace,
                service_kind,
                operation,
                operation.__code__,
                operation.__globals__,
                cells,
                tuple(cell.cell_contents for cell in cells or ()),
                completion,
            ),
        )

    def require() -> object:
        definition = declared.get("SERVICE")
        width = len(
            (
                "module",
                "namespace",
                "kind",
                "operation",
                "code",
                "globals",
                "cells",
                "values",
                "cut",
            )
        )
        if type(definition) is not kind or tuple.__len__(definition) != width:
            raise RuntimeError("PAPER_SERVICE_DEFINING_COMPLETION_REQUIRED")
        (
            module,
            namespace,
            service_kind,
            operation,
            code,
            function_namespace,
            cells,
            values,
            completion,
        ) = (tuple.__getitem__(definition, index) for index in range(width))
        if (
            sys.modules.get("trader.sys.service.paper_service") is not module
            or type(namespace) is not dict
            or namespace.get("NativePaperService") is not service_kind
            or namespace.get("_require_native_paper_service") is not operation
            or namespace.get("_NATIVE_PAPER_SERVICE_COMPLETION") is not completion
            or type(operation) is not FunctionType
            or operation.__code__ is not code
            or operation.__globals__ is not function_namespace
            or operation.__closure__ is not cells
            or type(values) is not tuple
            or len(operation.__closure__ or ()) != len(values)
            or any(
                cell.cell_contents is not value
                for cell, value in zip(operation.__closure__ or (), values, strict=True)
            )
        ):
            raise RuntimeError("PAPER_SERVICE_ORIGINAL_DEFINING_REQUIRE_REQUIRED")
        return operation(completion)

    return require, declare


(
    _require_paper_service_completion,
    _DECLARE_NATIVE_PAPER_SERVICE_COMPLETION,
) = _complete_paper_service_bridge()


def _complete_paper_service_bridge_origins() -> Callable[[], None]:
    """Once-only trigger of the Store's fourth fixed capsule; never a caller registration.

    DECISION CTL-BRIDGE-B-20261119: this module still defines and exports the capsule, but
    only the actual Service defining EOF (module frame of trader.sys.service.paper_service,
    after its own completion exists) triggers it. A process that never defines the PAPER
    Service (the cold ``ctl risk check``) has no bridge and takes the Store's existing
    no-bridge branch; a declared bridge without its Service completion still refuses.
    The Store pins this module's bridge definitions when triggered, so they are captured
    HERE, at this module's own EOF, and any later replacement refuses instead of being
    adopted as original (the Service import is a consumer, not this defining boundary).
    """
    namespace = globals()
    exported = "_PAPER_SERVICE_BRIDGE_ORIGINALS"
    service = "trader.sys.service.paper_service"
    triggered: dict[str, bool] = {}
    absent = object()
    kind = _PaperServiceCompletionBridge
    special = ("__dict__", "__getattribute__", "__getattr__", "__new__", "__setattr__")
    layout = (
        kind.__mro__,
        tuple(vars(kind).items()),
        tuple((name, vars(kind).get(name, absent)) for name in (*special, "__delattr__")),
    )
    bindings = tuple(
        (name, namespace[name])
        for name in (
            "_PaperServiceCompletionBridge",
            "_require_paper_service_completion",
            "_DECLARE_NATIVE_PAPER_SERVICE_COMPLETION",
        )
    )
    roles = tuple(
        (fn, fn.__code__, fn.__globals__, fn.__closure__, tuple(c.cell_contents for c in cells))
        for _name, fn in bindings[1:]
        if type(fn) is FunctionType
        for cells in (fn.__closure__ or (),)
    )
    if len(roles) != len(bindings) - 1:
        raise RuntimeError("PAPER_SERVICE_BRIDGE_DEFINITION_REQUIRED")

    def unchanged() -> bool:
        mro, items, slots = layout
        return (
            all(namespace.get(name, absent) is value for name, value in bindings)
            and kind.__mro__ == mro
            and all(vars(kind).get(name, absent) is value for name, value in (*items, *slots))
            and all(
                fn.__code__ is code
                and fn.__globals__ is home
                and fn.__closure__ is cells
                and len(fn.__closure__ or ()) == len(values)
                and all(
                    c.cell_contents is v for c, v in zip(fn.__closure__ or (), values, strict=True)
                )
                for fn, code, home, cells, values in roles
            )
        )

    def declare() -> None:
        module = sys.modules.get(service)
        caller = sys._getframe(1)  # noqa: SLF001 -- Actual defining module frame, not caller-supplied metadata.
        if (
            triggered
            or exported in namespace
            or namespace.get("_DECLARE_PAPER_SERVICE_BRIDGE_ORIGINS") is not declare
            or type(module) is not ModuleType
            or caller.f_globals is not vars(module)
            or caller.f_code.co_name != "<module>"
        ):
            raise RuntimeError("PAPER_SERVICE_BRIDGE_DECLARATION_REFUSED")
        home = vars(module)
        if (
            type(home.get("NativePaperService")) is not type
            or type(home.get("_require_native_paper_service")) is not FunctionType
            or type(home.get("_NATIVE_PAPER_SERVICE_COMPLETION"))
            is not home.get("_NativePaperServiceCompletion")
        ):
            raise RuntimeError("PAPER_SERVICE_BRIDGE_DECLARATION_REFUSED")
        if not unchanged():  # Defining-EOF originals, before the Store reads any of them.
            raise RuntimeError("PAPER_SERVICE_BRIDGE_DEFINITION_CHANGED")
        triggered["SERVICE"] = True  # Spent before the Store call: a failure never retries.
        from trader.store.runtime import _DECLARE_PAPER_SERVICE_BRIDGE  # noqa: PLC0415 -- Fourth fixed EOF completion; no consumer registers a class or callback.

        namespace[exported] = _DECLARE_PAPER_SERVICE_BRIDGE()

    return declare


_DECLARE_PAPER_SERVICE_BRIDGE_ORIGINS = _complete_paper_service_bridge_origins()
