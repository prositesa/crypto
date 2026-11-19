"""Owned, keyless PAPER startup; successful construction grants no entry.

The service borrows the original public graph and Store.  It retains those
references while its original startup workers, native clock and PAPER market
are alive.  The production caller must retire this owner before disposing its
borrowed public context or Store.  No test owner, callback or ready flag enters
this interface.
"""

from __future__ import annotations

import asyncio
import sys
import weakref
from contextlib import AsyncExitStack
from dataclasses import dataclass
from functools import partial
from types import FunctionType, GetSetDescriptorType, MappingProxyType, ModuleType
from typing import TYPE_CHECKING, cast

from trader import risk as _custody_parent
from trader.admin.ctl import clock_service, market_real_wiring, market_source, paper_clock_binding
from trader.admin.ctl.clock_service import BinanceNativeClockParts
from trader.admin.ctl.market_real_wiring import BinanceMarketWiring
from trader.admin.ctl.market_source import BinanceMarketSource
from trader.config.keys import EXEC_REPORT_WAIT_MS, RUNTIME_DB_BUSY_TIMEOUT_MS
from trader.risk.native_paper import NativePaperRiskRepository
from trader.risk.paper_config import NativePaperConfigurationOwner
from trader.risk.paper_prepared import _RuntimeMetadata
from trader.store import runtime as store_runtime
from trader.store.migrate import paper_database_settings
from trader.store.repos.paper import (
    _NATIVE_FLAT_PORTS_CANONICAL,
)
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service import (
    paper_clock,
    paper_execution,
    paper_financial_source,
    paper_inputs,
    paper_runtime,
)
from trader.sys.service.paper_financial_source import (
    NativePaperFinancialSource,
    NativePaperFinancialUnavailableError,
)
from trader.sys.service.paper_inputs import (
    NativePaperInputParts,
    NativePaperInputs,
    construct_native_paper_inputs,
    require_native_paper_inputs,
)
from trader.sys.service.retained_job import RetainedJob
from trader_domain.clock import NS_PER_MS, SystemClock
from trader_domain.contract_family import ContractVenue
from trader_domain.paper_config import PaperConfigAvailability
from trader_domain.paper_financial import PaperFinancialPolicy, native_paper_projection
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import _NATIVE_SEGMENT_SUPPLIER, InstrumentKey, _native_segment_operations

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Mapping
    from contextlib import AbstractAsyncContextManager
    from types import CellType, CodeType, MemberDescriptorType
    from typing import Protocol, TypeGuard

    from trader.admin.ctl.market_wiring import MarketRuntime
    from trader.config.settings import Settings
    from trader.execution.engine import ExecutionReport
    from trader.execution.intake import IntakeResult
    from trader.execution.settings_writes import SettingsOutcome
    from trader.risk.clock_source import OwnedClockConfig
    from trader.risk.native_paper import NativeQuoteInputs
    from trader.sys.service.paper_clock import NativePaperClockBundle
    from trader.sys.service.paper_execution import NativePaperExecution
    from trader.sys.service.paper_runtime import NativePaperRuntime
    from trader_domain.clock_service import OwnedClockService
    from trader_domain.risk_intent import TradeIntent

    class _ExecutionMarket(Protocol):
        hub: object


class NativePaperServiceUnavailableError(ValueError):
    """A real startup dependency or current owner is unavailable."""


class NativePaperServiceRecoveryHeldError(NativePaperServiceUnavailableError):
    """The original pristine adapter cannot qualify this persisted history."""


@dataclass(frozen=True, slots=True, eq=False, weakref_slot=True)
class _Inputs:
    settings: Settings
    store: ExecutionStoreRuntime
    public_source: BinanceMarketSource
    public_parts: BinanceNativeClockParts
    wiring: BinanceMarketWiring
    keys: tuple[InstrumentKey, ...]
    clock: SystemClock
    loop: asyncio.AbstractEventLoop
    values: object
    versions: object


@dataclass(frozen=True, slots=True)
class _Provider:
    declaration: object
    operations: dict[str, Callable[..., object]]


def _check_function_role(role: object) -> FunctionType:
    width = len(("operation", "code", "namespace", "cells", "values"))
    if type(role) is not tuple or len(role) != width:
        raise NativePaperServiceUnavailableError("PAPER_SERVICE_PROVIDER_OPERATION_CHANGED")
    operation, code, namespace, cells, values = role
    if (
        type(operation) is not FunctionType
        or operation.__code__ is not code
        or operation.__globals__ is not namespace
        or operation.__closure__ is not cells
        or type(values) is not tuple
        or len(operation.__closure__ or ()) != len(values)
        or any(
            cell.cell_contents is not value
            for cell, value in zip(operation.__closure__ or (), values, strict=True)
        )
    ):
        raise NativePaperServiceUnavailableError("PAPER_SERVICE_PROVIDER_OPERATION_CHANGED")
    return operation


def _providers() -> tuple[_Provider, _Provider, _Provider]:
    """Three fixed defining completions; no caller registration or class resolver."""
    _service_holders_current()
    raw_declarations = (
        store_runtime._PAPER_SERVICE_OPEN_ORIGINALS,  # noqa: SLF001
        clock_service._PAPER_SERVICE_PARTS_ORIGINALS,  # noqa: SLF001
        market_real_wiring._PAPER_SERVICE_WIRING_ORIGINALS,  # noqa: SLF001
    )
    kind = store_runtime._PaperServiceProviderDeclaration  # noqa: SLF001
    width = len(("tag", "namespace", "exported", "image", "definitions", "operations", "checker"))
    if any(
        type(declaration) is not kind or tuple.__len__(declaration) != width
        for declaration in raw_declarations
    ):
        raise NativePaperServiceUnavailableError("PAPER_SERVICE_PROVIDER_COMPLETION_REQUIRED")
    declarations = cast("tuple[tuple[object, ...], ...]", raw_declarations)
    checkers = tuple(
        _check_function_role(tuple.__getitem__(declaration, 6)) for declaration in declarations
    )
    checker = checkers[0]
    if (
        any(other is not checker for other in checkers)
        or store_runtime._PAPER_SERVICE_PROVIDER_CANONICAL is not checker  # noqa: SLF001
    ):
        raise NativePaperServiceUnavailableError("PAPER_SERVICE_PROVIDER_COMPLETION_REQUIRED")
    completed = []
    for declaration in declarations:
        # Check every finite nested helper before the checker can execute it.
        # Identity of a function alone does not freeze its mutable __code__.
        definitions = tuple.__getitem__(declaration, 4)
        operation_rows = tuple.__getitem__(declaration, 5)
        if type(definitions) is not tuple or type(operation_rows) is not tuple:
            raise NativePaperServiceUnavailableError("PAPER_SERVICE_PROVIDER_COMPLETION_REQUIRED")
        if any(
            type(row) is not tuple or len(row) != len(("name", "role")) for row in operation_rows
        ):
            raise NativePaperServiceUnavailableError("PAPER_SERVICE_PROVIDER_COMPLETION_REQUIRED")
        rows = cast("tuple[tuple[str, object], ...]", operation_rows)
        for role in definitions:
            _check_function_role(role)
        for _name, role in rows:
            _check_function_role(role)
        checker(declaration)
        operations = {
            name: cast("Callable[..., object]", _check_function_role(role)) for name, role in rows
        }
        completed.append(_Provider(declaration, operations))
    return completed[0], completed[1], completed[2]


def _raw_storage(owner: object) -> dict[str, object]:
    descriptor = vars(type(owner)).get("__dict__")
    if type(descriptor) is not GetSetDescriptorType:
        raise NativePaperServiceUnavailableError("PAPER_SERVICE_ORIGINAL_STORAGE_REQUIRED")
    raw: object = descriptor.__get__(owner, type(owner))
    if type(raw) is not dict:
        raise NativePaperServiceUnavailableError("PAPER_SERVICE_ORIGINAL_STORAGE_REQUIRED")
    return cast("dict[str, object]", raw)


def _transport_current(transport: object, clock: SystemClock) -> None:
    from trader.adapters.base.transport import httpx2_transport as transport_package  # noqa: PLC0415 -- Defining transport-owned readonly role; no concrete transport class is imported or named here.

    role = transport_package._PAPER_FUNDING_TRANSPORT_STATE_ROLE  # noqa: SLF001
    if type(role) is not tuple or len(role) != len(("operation", "code", "namespace")):
        raise NativePaperServiceUnavailableError("PAPER_SERVICE_ORIGINAL_TRANSPORT_REQUIRED")
    operation, code, namespace = role
    if (
        type(operation) is not FunctionType
        or operation.__code__ is not code
        or operation.__globals__ is not namespace
        or type(namespace) is not dict
        or namespace.get("_original_paper_funding_transport_state") is not operation
    ):
        raise NativePaperServiceUnavailableError("PAPER_SERVICE_ORIGINAL_TRANSPORT_REQUIRED")
    actual_clock, closed = operation(transport)
    if actual_clock is not clock or closed is not False:
        raise NativePaperServiceUnavailableError("PAPER_SERVICE_PUBLIC_TRANSPORT_CHANGED")


def _borrowed_current(inputs: _Inputs) -> OwnedClockConfig:
    store, parts, wiring = _providers()
    store_raw = store.operations["fields"](store.declaration, inputs.store)
    configuration, parts_raw = cast(
        "tuple[object, dict[str, object]]",
        parts.operations["parts"](parts.declaration, inputs.public_parts),
    )
    wiring_raw = cast(
        "dict[str, object]", wiring.operations["fields"](wiring.declaration, inputs.wiring)
    )
    source_descriptor = market_source._NQ_SOURCE_DICT  # noqa: SLF001 -- Original C storage descriptor; a donated property is never read.
    if (
        type(source_descriptor) is not GetSetDescriptorType
        or type(inputs.public_source) is not source_descriptor.__objclass__
    ):
        raise NativePaperServiceUnavailableError("PAPER_SERVICE_ORIGINAL_PUBLIC_SOURCE_REQUIRED")
    source_raw = source_descriptor.__get__(inputs.public_source, source_descriptor.__objclass__)
    bundle, hub = source_raw.get("_bundle"), source_raw.get("_hub")
    bundle_raw, hub_raw = _raw_storage(bundle), _raw_storage(hub)
    if (
        type(store_raw) is not dict
        or store_raw.get("clock") is not inputs.clock
        or parts_raw.get("_clock") is not inputs.clock
        or bundle_raw.get("_clock") is not inputs.clock
        or hub_raw.get("_clock") is not inputs.clock
        or parts_raw.get("_transport") is not bundle_raw.get("_transport")
        or parts_raw.get("_settings") != bundle_raw.get("_settings")
        or wiring_raw.get("_read") != bundle_raw.get("_settings")
    ):
        raise NativePaperServiceUnavailableError("PAPER_SERVICE_PUBLIC_GRAPH_CHANGED")
    left, right = parts_raw.get("_budgets"), bundle_raw.get("_budgets")
    if type(left) not in (dict, MappingProxyType) or type(right) not in (dict, MappingProxyType):
        raise NativePaperServiceUnavailableError("PAPER_SERVICE_PUBLIC_BUDGETS_CHANGED")
    left = cast("Mapping[object, object]", left)
    right = cast("Mapping[object, object]", right)
    if left.keys() != right.keys() or any(left[host] is not right[host] for host in left):
        raise NativePaperServiceUnavailableError("PAPER_SERVICE_PUBLIC_BUDGETS_CHANGED")
    _transport_current(parts_raw["_transport"], inputs.clock)
    return cast("OwnedClockConfig", configuration)


_PRISTINE_HOLDS = frozenset(
    {
        "PAPER_FINANCIAL_ENTRY_RESTORE_ADAPTER_UNAVAILABLE",
        "PAPER_FINANCIAL_PRISTINE_GENESIS_REQUIRED",
        "PAPER_FINANCIAL_EXISTING_OBLIGATIONS_REQUIRE_ORIGINAL_ADAPTER",
        "PAPER_INITIAL_STATE_PRISTINE_CURRENT_DAY_REQUIRED",
    }
)


def _runtime_metadata() -> _RuntimeMetadata:
    metadata = paper_runtime._NATIVE_PAPER_PREPARATION_METADATA  # noqa: SLF001 -- Defining-module issued completion, checked before fields.
    _RuntimeMetadata.check(metadata)
    if metadata.system_worker is not None:
        for surface in metadata.system_worker:
            surface.check()
        if metadata.system_worker[0].cls is not RetainedJob:
            raise NativePaperServiceUnavailableError("PAPER_SERVICE_ORIGINAL_JOB_REQUIRED")
    return metadata


def _runtime_operation(runtime: NativePaperRuntime, name: str) -> FunctionType:
    metadata = _runtime_metadata()
    if type(runtime) is not metadata.runtime.cls:
        raise NativePaperServiceUnavailableError("PAPER_SERVICE_ORIGINAL_RUNTIME_REQUIRED")
    storage = metadata.storage.__get__(runtime, metadata.runtime.cls)
    original = dict(metadata.runtime.slots).get(name)
    if type(original) is not FunctionType or name in storage:
        raise NativePaperServiceUnavailableError("PAPER_SERVICE_ORIGINAL_RUNTIME_REQUIRED")
    return original


def _source_operation(selected: str) -> FunctionType:
    ports = paper_financial_source._NATIVE_FLAT_SOURCE_PORTS  # noqa: SLF001 -- Existing closed, issued declaration; never caller DATA.
    _NATIVE_FLAT_PORTS_CANONICAL(ports)
    source_kind = tuple.__getitem__(ports, 0)
    if any(name in vars(source_kind) for name in ("_origin", "__getattr__", "__getattribute__")):
        raise NativePaperServiceUnavailableError("PAPER_SERVICE_ORIGINAL_SOURCE_STORAGE_REQUIRED")
    roles = tuple.__getitem__(ports, 4)
    for name, operation, code, namespace, bound in roles:
        if (
            type(operation) is not FunctionType
            or operation.__code__ is not code
            or operation.__globals__ is not namespace
            or (vars(source_kind).get(name) if bound else namespace.get(name)) is not operation
        ):
            raise NativePaperServiceUnavailableError("PAPER_SERVICE_ORIGINAL_LOADER_REQUIRED")
    for name, operation, _code, _namespace, _bound in roles:
        if name == selected:
            return cast("FunctionType", operation)
    raise NativePaperServiceUnavailableError("PAPER_SERVICE_ORIGINAL_LOADER_REQUIRED")


def _source_load() -> Callable[..., NativePaperFinancialSource]:
    return cast(
        "Callable[..., NativePaperFinancialSource]",
        _source_operation("load_native_flat_financial_source"),
    )


def _financial_policy(financial: NativePaperFinancialSource) -> PaperFinancialPolicy:
    _source_load()
    for name, kind, surface in paper_financial_source._ECONOMIC_HOLDERS:  # noqa: SLF001 -- Existing defining surfaces; never caller metadata.
        if name != "NativePaperFinancialSource" or type(financial) is not kind:
            continue
        property_ = dict(surface.slots).get("policy")
        if type(property_) is not property or type(property_.fget) is not FunctionType:
            break
        for function, code, namespace in surface.functions:
            if function is property_.fget:
                if function.__code__ is not code or function.__globals__ is not namespace:
                    break
                policy = function(financial)
                if type(policy) is not PaperFinancialPolicy:
                    break
                return policy
    raise NativePaperServiceUnavailableError("PAPER_SERVICE_ORIGINAL_POLICY_GETTER_REQUIRED")


def _runtime_construct(
    inputs: _Inputs, financial: NativePaperFinancialSource
) -> NativePaperRuntime:
    metadata = _runtime_metadata()
    constructor = dict(metadata.runtime.slots).get("__init__")
    if type(constructor) is not FunctionType:
        raise NativePaperServiceUnavailableError("PAPER_SERVICE_ORIGINAL_RUNTIME_REQUIRED")
    configuration = _borrowed_current(inputs)
    policy = _financial_policy(financial)
    runtime_kind = cast("type[NativePaperRuntime]", metadata.runtime.cls)
    runtime = runtime_kind(
        inputs.settings,
        inputs.store,
        configuration,
        financial_policy=policy,
        financial_source=financial,
    )
    if type(runtime) is not metadata.runtime.cls:
        raise NativePaperServiceUnavailableError("PAPER_SERVICE_ORIGINAL_RUNTIME_REQUIRED")
    raw = metadata.storage.__get__(runtime, metadata.runtime.cls)
    if (
        raw.get("_store") is not inputs.store
        or raw.get("_clock") is not inputs.clock
        or raw.get("_open_source") is not financial
        or raw.get("_open_policy") is not policy
    ):
        raise NativePaperServiceUnavailableError("PAPER_SERVICE_ORIGINAL_RUNTIME_REQUIRED")
    return runtime


def _clock_provider() -> tuple[_Provider, tuple[object, ...]]:
    """Authenticate the defining pair before even the original ports getter."""
    _service_holders_current()
    raw = (
        paper_clock_binding._PAPER_SERVICE_CLOCK_BINDING,  # noqa: SLF001
        paper_clock._PAPER_SERVICE_CLOCK_ORIGINALS,  # noqa: SLF001
    )
    kind = paper_clock_binding._PaperServiceClockCompletion  # noqa: SLF001
    width = len(("tag", "namespace", "export", "bindings", "roles", "operations", "checker"))
    if any(type(value) is not kind or tuple.__len__(value) != width for value in raw):
        raise NativePaperServiceUnavailableError("PAPER_SERVICE_CLOCK_COMPLETION_REQUIRED")
    declarations = cast("tuple[tuple[object, ...], ...]", raw)
    checkers = tuple(_check_function_role(tuple.__getitem__(value, 6)) for value in declarations)
    checker = checkers[0]
    if (
        checkers[1] is not checker
        or paper_clock_binding._PAPER_SERVICE_CLOCK_CANONICAL is not checker  # noqa: SLF001
    ):
        raise NativePaperServiceUnavailableError("PAPER_SERVICE_CLOCK_COMPLETION_REQUIRED")
    completed = []
    for declaration in declarations:
        definitions = tuple.__getitem__(declaration, 4)
        operations = tuple.__getitem__(declaration, 5)
        if type(definitions) is not tuple or type(operations) is not tuple:
            raise NativePaperServiceUnavailableError("PAPER_SERVICE_CLOCK_COMPLETION_REQUIRED")
        if any(type(row) is not tuple or len(row) != len(("name", "role")) for row in operations):
            raise NativePaperServiceUnavailableError("PAPER_SERVICE_CLOCK_COMPLETION_REQUIRED")
        rows = cast("tuple[tuple[str, object], ...]", operations)
        for role in definitions:
            _check_function_role(role)
        for _name, role in rows:
            _check_function_role(role)
        checker(declaration)
        completed.append(
            _Provider(
                declaration,
                {
                    name: cast("Callable[..., object]", _check_function_role(role))
                    for name, role in rows
                },
            )
        )
    ports = completed[0].operations["ports"]()
    if type(ports) is not paper_clock_binding._NativeClockPorts:  # noqa: SLF001
        raise NativePaperServiceUnavailableError("PAPER_SERVICE_CLOCK_COMPLETION_REQUIRED")
    completed[1].operations["class_check"]()
    return completed[1], cast("tuple[object, ...]", ports)


def _clock_operation(clock: NativePaperClockBundle, name: str) -> Callable[..., object]:
    provider, ports = _clock_provider()
    kind = tuple.__getitem__(ports, 0)
    if type(clock) is not kind:
        raise NativePaperServiceUnavailableError("PAPER_SERVICE_ORIGINAL_CLOCK_REQUIRED")
    originals = cast("tuple[tuple[str, object], ...]", tuple.__getitem__(ports, 3))
    storage = dict(originals)["_CLOCK_STORAGE"]
    if type(storage) is not GetSetDescriptorType:
        raise NativePaperServiceUnavailableError("PAPER_SERVICE_ORIGINAL_CLOCK_REQUIRED")
    raw = storage.__get__(clock, kind)
    if type(raw) is not dict or name in raw:
        raise NativePaperServiceUnavailableError("PAPER_SERVICE_ORIGINAL_CLOCK_REQUIRED")
    return provider.operations[name]


def _clock_construct(inputs: _Inputs, runtime: NativePaperRuntime) -> NativePaperClockBundle:
    _provider, ports = _clock_provider()
    constructor = tuple.__getitem__(ports, 1)
    kind = tuple.__getitem__(ports, 0)
    if type(constructor) is not FunctionType:
        raise NativePaperServiceUnavailableError("PAPER_SERVICE_ORIGINAL_CLOCK_REQUIRED")
    owner_kind = cast("type[NativePaperClockBundle]", kind)
    return owner_kind(parts=inputs.public_parts, runtime=runtime)


def _observed[T](task: asyncio.Task[T]) -> None:
    if not task.cancelled():
        task.exception()


class NativePaperService:
    """One service lifetime over real producers, with retained startup and close."""

    def __init__(
        self,
        settings: Settings,
        store: ExecutionStoreRuntime,
        *,
        public_source: BinanceMarketSource,
        public_parts: BinanceNativeClockParts,
        wiring: BinanceMarketWiring,
        keys: tuple[InstrumentKey, ...],
    ) -> None:
        _service_inputs(self, constructing=True)
        metadata = _runtime_metadata()
        if (
            type(settings) is not metadata.settings.cls
            or type(store) is not ExecutionStoreRuntime
            or type(public_source) is not BinanceMarketSource
            or type(public_parts) is not BinanceNativeClockParts
            or type(wiring) is not BinanceMarketWiring
            or type(keys) is not tuple
            or not keys
            or any(type(key) is not InstrumentKey for key in keys)
            or len(set(keys)) != len(keys)
        ):
            raise NativePaperServiceUnavailableError("PAPER_SERVICE_ORIGINAL_INPUTS_REQUIRED")
        segment_role: object = _NATIVE_SEGMENT_SUPPLIER
        segment_size = 7
        if type(segment_role) is not tuple or len(segment_role) != segment_size:
            raise NativePaperServiceUnavailableError("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
        segment_current = segment_role[0]
        if (
            type(segment_current) is not FunctionType
            or _native_segment_operations is not segment_current
            or segment_current.__code__ is not segment_role[1]
            or segment_current.__globals__ is not segment_role[2]
            or segment_current.__closure__ is not segment_role[3]
            or segment_current.__defaults__ is not segment_role[5]
            or segment_current.__kwdefaults__ is not segment_role[6]
            or len(segment_current.__closure__ or ()) != len(segment_role[4])
            or any(
                cell.cell_contents is not value
                for cell, value in zip(
                    segment_current.__closure__ or (), segment_role[4], strict=True
                )
            )
        ):
            raise NativePaperServiceUnavailableError("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
        try:
            require_binance_segment, _ = segment_current()
        except ValueError as refusal:
            raise NativePaperServiceUnavailableError(
                "VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED"
            ) from refusal
        try:
            _ = (*(require_binance_segment(key.segment) for key in keys),)
        except ValueError:
            raise NativePaperServiceUnavailableError(
                "PAPER_SERVICE_ORIGINAL_INPUTS_REQUIRED"
            ) from None
        if any(key.segment is not ContractVenue.USD_M for key in keys):
            raise NativePaperServiceUnavailableError("PAPER_SERVICE_ORIGINAL_INPUTS_REQUIRED")
        provider = _providers()[0]
        _clock_provider()  # Metadata only: the actual defining module must be completed first.
        raw = provider.operations["fields"](provider.declaration, store)
        if type(raw) is not dict or type(clock := raw.get("clock")) is not SystemClock:
            raise NativePaperServiceUnavailableError("PAPER_SERVICE_ORIGINAL_INPUTS_REQUIRED")
        self._inputs = _Inputs(
            settings,
            store,
            public_source,
            public_parts,
            wiring,
            keys,
            clock,
            asyncio.get_running_loop(),
            settings.values,
            settings.versions,
        )
        _borrowed_current(self._inputs)
        self._report_wait = settings.get(EXEC_REPORT_WAIT_MS)
        if type(self._report_wait) is not int or self._report_wait <= 0:
            raise NativePaperServiceUnavailableError("PAPER_SERVICE_REGISTERED_WAIT_REQUIRED")
        self._preparation: RetainedJob[NativePaperFinancialSource] = RetainedJob(
            self._inputs.clock, wait_ms=self._report_wait
        )
        self._financial: NativePaperFinancialSource | None = None
        self._runtime: NativePaperRuntime | None = None
        self._clock: NativePaperClockBundle | None = None
        self._market: MarketRuntime | None = None
        self._quote_inputs: NativeQuoteInputs | None = None
        self._preview_inputs: NativePaperInputs | None = None
        self._execution: NativePaperExecution | None = None
        self._staged_market: MarketRuntime | None = None
        self._staged_inputs: (
            tuple[NativeQuoteInputs, NativePaperInputs, NativePaperExecution] | None
        ) = None
        self._contexts = AsyncExitStack()
        self._startup: asyncio.Task[NativePaperRuntime | None] | None = None
        self._retirement: asyncio.Task[None] | None = None
        self._closed = False
        self._preparation_deadline: int | None = None
        self._runtime_job: object | None = None
        _register_service(self, self._inputs)

    def _current(self) -> _Inputs:
        inputs = _service_inputs(self)
        if type(inputs) is not _Inputs:
            raise NativePaperServiceUnavailableError("PAPER_SERVICE_ORIGINAL_CONSTRUCTION_REQUIRED")
        _runtime_metadata()
        if (
            self._closed
            or asyncio.get_running_loop() is not inputs.loop
            or inputs.settings.values is not inputs.values
            or inputs.settings.versions is not inputs.versions
        ):
            raise NativePaperServiceUnavailableError("PAPER_SERVICE_LIFETIME_CHANGED")
        _clock_provider()  # The constructor's check is not a later startup/physical-effect lease.
        _borrowed_current(inputs)
        return inputs

    def _prepare(self) -> NativePaperFinancialSource:
        """The original same Store opens paper.db before its once-only repository."""
        inputs = self._inputs
        if self._closed:
            raise NativePaperServiceUnavailableError("PAPER_SERVICE_STARTUP_REVOKED")
        _borrowed_current(inputs)
        store, _parts, _wiring = _providers()
        store.operations["open"](
            store.declaration,
            inputs.store,
            paper_database_settings(
                inputs.settings.bootstrap.data_path(),
                busy_timeout_ms=inputs.settings.get(RUNTIME_DB_BUSY_TIMEOUT_MS),
            ),
        )
        if self._closed:
            raise NativePaperServiceUnavailableError("PAPER_SERVICE_STARTUP_REVOKED")
        deadline = self._preparation_deadline
        if deadline is None:
            raise NativePaperServiceUnavailableError("PAPER_SERVICE_ORIGINAL_DEADLINE_REQUIRED")
        return _source_load()(
            inputs.settings,
            inputs.store,
            inputs.public_source,
            inputs.keys,
            deadline_ns=deadline,
        )

    async def _stage_inputs(
        self,
        inputs: _Inputs,
        runtime: NativePaperRuntime,
        repository: NativePaperRiskRepository,
    ) -> None:
        """Construct the same private consumers before recovery, without publication."""
        _service_inputs(self)
        _store, _parts, wiring = _providers()
        self._staged_market = await self._contexts.enter_async_context(
            cast(
                "AbstractAsyncContextManager[MarketRuntime]",
                wiring.operations["market"](wiring.declaration, inputs.wiring, self._clock),
            )
        )
        self._current()
        _runtime_operation(runtime, "bind_native_protection")(
            runtime,
            clock_bundle=self._clock,
            market=(
                _quote_source := wiring.operations["native_source"](
                    wiring.declaration, self._staged_market
                )
            ),
        )
        self._current()
        # Starting/watching the actual native Hub belongs to the production
        # caller's original public-data ordering, not an invented readiness loop.
        _service_quote_inputs(self, repository, _quote_source, runtime)
        staged = _staged_service_inputs(self)
        if staged is None:
            raise NativePaperServiceUnavailableError("PAPER_SERVICE_STAGED_INPUTS_REQUIRED")
        await _service_execution_operation("recover")(staged[2])
        _service_inputs(self)

    async def _start(self) -> NativePaperRuntime | None:  # noqa: C901 -- One original preparation/runtime/S9/activation lifetime; no retry or alternate authority path.
        inputs = self._current()
        if self._financial is None:
            if not self._preparation.uncollected:
                self._preparation_deadline = (
                    inputs.clock.monotonic_ns() + self._report_wait * NS_PER_MS
                )
                self._preparation.start(
                    self._prepare,
                    deadline_ns=self._preparation_deadline,
                )
            financial = await self._preparation.quiesce()
            if type(financial) is not NativePaperFinancialSource:
                raise NativePaperServiceUnavailableError("PAPER_SERVICE_ORIGINAL_SOURCE_REQUIRED")
            self._financial = financial
        self._current()
        if self._runtime is None:
            self._runtime = _runtime_construct(inputs, self._financial)
            metadata = _runtime_metadata()
            storage = metadata.storage.__get__(self._runtime, metadata.runtime.cls)
            self._runtime_job = storage["_job"]
        runtime = self._runtime
        metadata = _runtime_metadata()
        storage = metadata.storage.__get__(runtime, metadata.runtime.cls)
        if storage.get("_job") is not self._runtime_job:
            raise NativePaperServiceUnavailableError("PAPER_SERVICE_ORIGINAL_RUNTIME_JOB_REQUIRED")
        repository = await _runtime_operation(runtime, "start")(runtime)
        self._current()
        if repository is None:
            return None
        if type(repository) is not NativePaperRiskRepository:
            raise NativePaperServiceUnavailableError("PAPER_SERVICE_ORIGINAL_REPOSITORY_REQUIRED")
        if self._clock is None:
            self._clock = _clock_construct(inputs, runtime)
            clock_service = cast(
                "OwnedClockService", _clock_operation(self._clock, "service")(self._clock)
            )
            await clock_service.calibrate_adapter()
        self._current()
        await self._stage_inputs(inputs, runtime, repository)
        self._current()
        try:
            deadline = inputs.clock.monotonic_ns() + self._report_wait * NS_PER_MS
            await _runtime_operation(runtime, "restore_startup_risk")(runtime, deadline_ns=deadline)
        except NativePaperFinancialUnavailableError as failure:
            if str(failure) not in _PRISTINE_HOLDS:
                raise
            # Preserve the original refusal and stored history. No alternate
            # restore, GENESIS, reset, synthetic facts or old approval is issued.
            raise NativePaperServiceRecoveryHeldError(str(failure)) from failure
        self._current()
        configuration = repository.paper_configuration(RiskBook.PAPER)
        if type(configuration) is not NativePaperConfigurationOwner:
            raise NativePaperServiceUnavailableError(
                "PAPER_SERVICE_ORIGINAL_CONFIGURATION_REQUIRED"
            )
        activated = await configuration.activate_initial_async()
        self._current()
        if activated.availability is not PaperConfigAvailability.ACTIVE:
            raise NativePaperServiceUnavailableError("PAPER_SERVICE_CONFIGURATION_HELD")
        _publish_service_inputs(self)
        return runtime

    async def start(self) -> NativePaperRuntime | None:
        """Observe one retained owner; None never means READY or another constructor."""
        _service_inputs(self)  # Refuse an instance callback before self._current can bind it.
        self._current()
        task = self._startup
        observe_pending = (
            task is not None
            and task.done()
            and not task.cancelled()
            and task.exception() is None
            and task.result() is None
        )
        if task is None or observe_pending:
            task = asyncio.create_task(self._start())
            task.add_done_callback(_observed)
            self._startup = task
        try:
            async with asyncio.timeout(self._report_wait * NS_PER_MS / 1_000_000_000):
                return await asyncio.shield(task)
        except TimeoutError:
            if task.done():
                return task.result()
            return None

    @property
    def runtime(self) -> NativePaperRuntime | None:
        _service_inputs(self)
        self._current()
        if self._market is None:
            return None  # Keep the actual pending constructor retained, without exposing it.
        runtime = self._runtime
        if runtime is not None:
            _runtime_operation(runtime, "require_current_metadata")(runtime)
        return runtime

    @property
    def clock_bundle(self) -> NativePaperClockBundle | None:
        _service_inputs(self)
        self._current()
        if self._market is None:
            return None
        clock = self._clock
        if clock is not None:
            _clock_operation(clock, "require_current_metadata")(clock)
        return clock

    @property
    def market_runtime(self) -> MarketRuntime | None:
        _service_inputs(self)
        self._current()
        if self._clock is not None:
            _clock_operation(self._clock, "require_current_metadata")(self._clock)
        return self._market

    @property
    def quote_inputs(self) -> NativeQuoteInputs | None:
        """The original native quote DATA owner; its existence grants no readiness."""
        _service_inputs(self)
        self._current()
        quotes = self._quote_inputs
        if quotes is not None:
            runtime = self._runtime
            if runtime is None:
                raise NativePaperFinancialUnavailableError("PAPER_QUOTE_ACTUAL_RUNTIME_REQUIRED")
            _source_operation("_native_quote_operation")("_native_market_quote_operation")(
                runtime.repository, quotes, "refresh"
            )
        return quotes

    @property
    def preview_inputs(self) -> NativePaperInputs | None:
        """The real native preview composition, with unknown facts kept unknown."""
        _service_inputs(self)
        self._current()
        preview = self._preview_inputs
        if preview is not None:
            require_native_paper_inputs(preview, self._runtime, self._quote_inputs)
        return preview

    @property
    def execution(self) -> tuple[bool, int] | None:
        """Detached state of the private owner, never an executable owner reference."""
        _service_inputs(self)
        owner = _service_execution_owner(self)
        if owner is None:
            return None
        state: tuple[bool, int] = _service_execution_operation("state")(owner)
        return state

    async def start_execution(self) -> None:
        """Start the SAME native Hub and actual paired MARKET before admission."""
        _service_inputs(self)
        owner = _service_execution_owner(self, required=True)
        await _service_execution_operation("start")(owner)

    async def submit(self, intent: TradeIntent, *, deadline_ns: int) -> ExecutionReport:
        """Run one retained original PRIMARY request through this service's actors."""
        _service_inputs(self)
        owner = _service_execution_owner(self, required=True)
        result: ExecutionReport = await _service_execution_operation("submit")(
            owner, intent, deadline_ns=deadline_ns
        )
        return result

    async def evaluate(self, intent: TradeIntent, *, deadline_ns: int) -> IntakeResult:
        """Collect through the owned intake after an actual paired MARKET observation."""
        _service_inputs(self)
        owner = _service_execution_owner(self, required=True)
        result: IntakeResult = await _service_execution_operation("evaluate")(
            owner, intent, deadline_ns=deadline_ns
        )
        return result

    async def prepare_settings(self, intent: TradeIntent, *, deadline_ns: int) -> SettingsOutcome:
        """Prepare settings with the original records and the SAME retained parent."""
        _service_inputs(self)
        owner = _service_execution_owner(self, required=True)
        result: SettingsOutcome = await _service_execution_operation("prepare_settings")(
            owner, intent, deadline_ns=deadline_ns
        )
        return result

    async def _close_runtime(self, errors: list[BaseException]) -> None:
        runtime = self._runtime
        if runtime is None:
            if self._financial is not None:
                _source_operation("close")(self._financial)
            return
        try:
            await _runtime_operation(runtime, "close")(runtime)
        except BaseException as failure:  # noqa: BLE001 -- Preserve actual retirement failure while checking physical reap before releasing borrowers.
            errors.append(failure)
        metadata = _runtime_metadata()
        storage = metadata.storage.__get__(runtime, metadata.runtime.cls)
        if storage.get("_job") is not self._runtime_job:
            raise NativePaperServiceUnavailableError("PAPER_SERVICE_ORIGINAL_RUNTIME_JOB_REQUIRED")
        if type(self._runtime_job) is not RetainedJob or not self._runtime_job.physical_reaped:
            errors.append(RuntimeError("PAPER_SERVICE_PHYSICAL_WORKER_UNRETIRED"))
            raise BaseExceptionGroup("PAPER service worker retirement unconfirmed", errors)

    async def _close(self) -> None:
        errors: list[BaseException] = []
        task = self._startup
        if task is not None:
            try:
                await asyncio.shield(task)
            except BaseException as failure:  # noqa: BLE001 -- Startup failure remains observable while its physical preparation is drained.
                errors.append(failure)
        try:
            financial = await self._preparation.quiesce()
            if financial is not None and self._financial is None:
                self._financial = financial
        except BaseException as failure:  # noqa: BLE001 -- Retire the real preparation even when its result failed.
            errors.append(failure)
        await self._preparation.reap()
        await _close_service_execution(self, errors)
        quotes = await _quiesce_service_preview_inputs(self)
        if self._financial is not None:
            # The Source owns retained work before Runtime._job exists too.
            # A failed drain keeps all borrowed clocks, contexts and HTTP alive.
            await _source_operation("quiesce_economic")(self._financial)
        try:
            _service_inputs(self)
            if quotes is not None:
                runtime = self._runtime
                await _source_operation("_native_quote_operation")(
                    "_native_market_quote_operation"
                )(None if runtime is None else runtime.repository, quotes, "quiesce")(quotes)
            # This context owns Hub/streams and borrows the native Clock/Runtime.
            # Retire those consumers before their borrowed providers.
            await self._contexts.aclose()
        except BaseException as failure:
            errors.append(failure)
            raise BaseExceptionGroup(
                "PAPER service market retirement unconfirmed", errors
            ) from failure
        if self._clock is not None:
            try:
                quiesce = cast(
                    "Callable[[NativePaperClockBundle], Awaitable[None]]",
                    _clock_operation(self._clock, "quiesce"),
                )
                await quiesce(self._clock)
            except BaseException as failure:
                errors.append(failure)
                # An unretired clock loan still borrows Runtime/HTTP. Keeping
                # this failed retirement and its references is physical debt.
                raise BaseExceptionGroup(
                    "PAPER service clock retirement unconfirmed", errors
                ) from failure
        # A failure never permits premature release of borrowed Store/HTTP. The
        # native Runtime.close itself retains and joins its actual physical job.
        await self._close_runtime(errors)
        if len(errors) == 1:
            raise errors[0]
        if errors:
            raise BaseExceptionGroup("PAPER service retirement failures", errors)

    async def close(self) -> None:
        """Retain actual retirement when its observer is cancelled."""
        inputs = _service_inputs(self)
        if type(inputs) is not _Inputs:
            raise NativePaperServiceUnavailableError("PAPER_SERVICE_ORIGINAL_CONSTRUCTION_REQUIRED")
        if asyncio.get_running_loop() is not inputs.loop:
            raise NativePaperServiceUnavailableError("PAPER_SERVICE_LOOP_CHANGED")
        self._closed = True
        if self._retirement is None:
            self._retirement = asyncio.create_task(self._close())
            self._retirement.add_done_callback(_observed)
        await asyncio.shield(self._retirement)


async def _quiesce_service_preview_inputs(owner: NativePaperService) -> NativeQuoteInputs | None:
    _service_inputs(owner)
    fields = _raw_storage(owner)
    preview = _native_inputs_for_service(owner)
    if preview is None:
        return None
    _service, state, _entry = _native_inputs_core_current(preview)
    quotes = state.parts.quotes
    require_native_paper_inputs(preview, fields.get("_runtime"), quotes)
    await preview.quiesce()
    return quotes


def _service_quote_inputs(
    owner: NativePaperService,
    repository: NativePaperRiskRepository,
    source: object,
    runtime: NativePaperRuntime,
) -> NativePaperRuntime:
    """Construct the public DATA cache only after the original genuine binding.

    Return the SAME original runtime; cache DATA grants no readiness or financial authority.
    """
    inputs = _service_inputs(owner)
    if inputs is None:
        raise NativePaperServiceUnavailableError("PAPER_SERVICE_ORIGINAL_CONSTRUCTION_REQUIRED")
    if _raw_storage(owner).get("_runtime") is not runtime:
        raise NativePaperServiceUnavailableError("PAPER_SERVICE_ORIGINAL_RUNTIME_REQUIRED")
    constructor = _source_operation("_native_quote_operation")("_native_market_quotes")
    quotes = constructor(source, None, repository, inputs.clock)
    _service_inputs(owner)
    financial = _raw_storage(owner).get("_financial")
    if type(financial) is not NativePaperFinancialSource:
        raise NativePaperServiceUnavailableError("PAPER_SERVICE_ORIGINAL_FINANCIAL_REQUIRED")
    if type(source) is not BinanceMarketSource:
        raise NativePaperServiceUnavailableError("PAPER_SERVICE_ORIGINAL_PUBLIC_SOURCE_REQUIRED")
    preview = _native_inputs_construct(
        owner,
        NativePaperInputParts(
            inputs.settings,
            runtime,
            source,
            quotes,
            inputs.keys,
            inputs.clock,
            _financial_policy(financial),
        ),
    )
    _service_inputs(owner)
    require_native_paper_inputs(preview, runtime, quotes)
    market = _raw_storage(owner).get("_staged_market")
    if not _execution_market_present(market) or _raw_storage(owner).get("_clock") is None:
        raise NativePaperServiceUnavailableError("PAPER_SERVICE_ORIGINAL_EXECUTION_MARKET_REQUIRED")
    _store, _parts, wiring = _providers()
    if wiring.operations["native_source"](wiring.declaration, market) is not source:
        raise NativePaperServiceUnavailableError("PAPER_SERVICE_ORIGINAL_EXECUTION_MARKET_REQUIRED")
    execution = _service_execution_operation("construct")(
        runtime, preview, _raw_storage(owner)["_clock"], financial, market.hub
    )
    _raw_storage(owner)["_staged_inputs"] = (quotes, preview, execution)
    return runtime


def _staged_service_inputs(
    owner: NativePaperService, *, retiring: bool = False
) -> tuple[NativeQuoteInputs, NativePaperInputs, NativePaperExecution] | None:
    _service_inputs(owner)
    raw = _raw_storage(owner)
    staged = raw.get("_staged_inputs")
    if staged is None:
        return None
    market = raw.get("_staged_market")
    if (
        type(staged) is not tuple
        or len(staged) != len(("quotes", "preview", "execution"))
        or not _execution_market_present(market)
    ):
        raise NativePaperServiceUnavailableError("PAPER_SERVICE_STAGED_INPUTS_REQUIRED")
    quotes, preview, execution = staged
    require_native_paper_inputs(preview, raw.get("_runtime"), quotes)
    _store, _parts, wiring = _providers()
    if wiring.operations["native_source"](wiring.declaration, market) is not preview.parts.market:
        raise NativePaperServiceUnavailableError("PAPER_SERVICE_ORIGINAL_EXECUTION_MARKET_REQUIRED")
    _service_execution_operation("require")(
        execution,
        raw.get("_runtime"),
        preview,
        raw.get("_clock"),
        raw.get("_financial"),
        market.hub,
        retiring=retiring,
    )
    return quotes, preview, execution


def _publish_service_inputs(owner: NativePaperService) -> None:
    """Publish only the same staged objects after original S9 and activation."""
    staged = _staged_service_inputs(owner)
    if staged is None:
        raise NativePaperServiceUnavailableError("PAPER_SERVICE_STAGED_INPUTS_REQUIRED")
    raw = _raw_storage(owner)
    raw["_market"] = raw["_staged_market"]
    raw["_quote_inputs"], raw["_preview_inputs"], raw["_execution"] = staged
    raw["_staged_inputs"] = None
    raw["_staged_market"] = None


type _NativeInputOriginRow = tuple[weakref.ReferenceType[object], Any, Any, Any]
if TYPE_CHECKING:

    class _NativeInputOriginTable(weakref.WeakKeyDictionary[object, _NativeInputOriginRow]):
        data: dict[weakref.ReferenceType[object], _NativeInputOriginRow]
else:
    type _NativeInputOriginTable = weakref.WeakKeyDictionary[object, _NativeInputOriginRow]


type _NativeInputFunctionRole = tuple[
    FunctionType,
    CodeType,
    dict[str, Any],
    tuple[CellType, ...] | None,
    tuple[object, ...],
    tuple[object, ...] | None,
    dict[str, Any] | None,
]


def _execution_market_present(value: object) -> TypeGuard[_ExecutionMarket]:
    return value is not None


def _service_execution_owner(
    owner: NativePaperService, *, required: bool = False
) -> NativePaperExecution | None:
    _service_inputs(owner)
    owner._current()  # noqa: SLF001 -- Actual original service lifetime.
    raw = _raw_storage(owner)
    execution = raw.get("_execution")
    if execution is None:
        if required:
            raise NativePaperServiceUnavailableError("PAPER_SERVICE_EXECUTION_REQUIRED")
        return None
    _service_execution_operation("require")(
        execution,
        raw.get("_runtime"),
        raw.get("_preview_inputs"),
        raw.get("_clock"),
        raw.get("_financial"),
        None if raw.get("_market") is None else cast("MarketRuntime", owner._market).hub,  # noqa: SLF001 -- Same original conditional lookup.
    )
    if type(execution) is not paper_execution.NativePaperExecution:
        raise NativePaperServiceUnavailableError("PAPER_SERVICE_ORIGINAL_EXECUTION_REQUIRED")
    return execution


async def _close_service_execution(owner: NativePaperService, errors: list[BaseException]) -> None:
    _service_inputs(owner)
    staged = _staged_service_inputs(owner, retiring=True)
    execution = _raw_storage(owner).get("_execution") if staged is None else staged[2]
    if execution is not None:
        try:
            retained: tuple[BaseException, ...] = await _service_execution_operation("drain")(
                execution
            )
            errors.extend(retained)
        except BaseException as failure:
            errors.append(failure)
            raise BaseExceptionGroup("PAPER execution retirement unconfirmed", errors) from failure


def _complete_service_execution_operations() -> Callable[[str], FunctionType]:
    module = paper_execution
    namespace = vars(module)
    actual = vars(module)["_EXECUTION_API"]
    captured_functions: list[tuple[str, FunctionType]] = []
    for name, candidate in actual:
        value: object = candidate
        if type(value) is not FunctionType:
            raise NativePaperServiceUnavailableError("PAPER_SERVICE_EXECUTION_DEFINITION_CHANGED")
        captured_functions.append((name, value))
    functions = tuple(captured_functions)
    roles = tuple(
        (
            fn,
            fn.__code__,
            fn.__globals__,
            fn.__closure__,
            tuple(c.cell_contents for c in fn.__closure__ or ()),
            fn.__defaults__,
            fn.__kwdefaults__,
            tuple((fn.__kwdefaults__ or {}).items()),
        )
        for _name, fn in functions
    )
    checker_candidate: object = vars(module)["_execution_metadata"]
    if type(checker_candidate) is not FunctionType:
        raise NativePaperServiceUnavailableError("PAPER_SERVICE_EXECUTION_DEFINITION_CHANGED")
    checker = checker_candidate
    checker_role = (
        checker,
        checker.__code__,
        checker.__globals__,
        checker.__closure__,
        tuple(c.cell_contents for c in checker.__closure__ or ()),
        checker.__defaults__,
        checker.__kwdefaults__,
    )
    error = NativePaperServiceUnavailableError

    def operation(selected: str) -> FunctionType:
        if paper_execution is not module or vars(module) is not namespace:
            raise error("PAPER_SERVICE_EXECUTION_DEFINITION_CHANGED")
        fn, code, home, cells, values, defaults, keywords = checker_role
        if (
            namespace.get("_execution_metadata") is not fn
            or fn.__code__ is not code
            or fn.__globals__ is not home
            or fn.__closure__ is not cells
            or fn.__defaults__ is not defaults
            or fn.__kwdefaults__ is not keywords
            or len(fn.__closure__ or ()) != len(values)
            or any(
                c.cell_contents is not v for c, v in zip(fn.__closure__ or (), values, strict=True)
            )
            or namespace.get("_EXECUTION_API") is not actual
        ):
            raise error("PAPER_SERVICE_EXECUTION_DEFINITION_CHANGED")
        checker()
        for fn, code, home, cells, values, defaults, keywords, items in roles:
            if (
                fn.__code__ is not code
                or fn.__globals__ is not home
                or fn.__closure__ is not cells
                or fn.__defaults__ is not defaults
                or fn.__kwdefaults__ is not keywords
                or len(fn.__closure__ or ()) != len(values)
                or any(
                    c.cell_contents is not v
                    for c, v in zip(fn.__closure__ or (), values, strict=True)
                )
                or len(fn.__kwdefaults__ or {}) != len(items)
                or any((fn.__kwdefaults__ or {}).get(k) is not v for k, v in items)
            ):
                raise error("PAPER_SERVICE_EXECUTION_DEFINITION_CHANGED")
        for name, fn in functions:
            if name == selected:
                return fn
        raise error("PAPER_SERVICE_EXECUTION_OPERATION_REQUIRED")

    return operation


_service_execution_operation = _complete_service_execution_operations()


def _native_input_roles(
    functions: tuple[Callable[..., object], ...],
) -> tuple[_NativeInputFunctionRole, ...]:
    roles: list[_NativeInputFunctionRole] = []
    for fn in functions:
        if type(fn) is not FunctionType:
            raise NativePaperServiceUnavailableError("PAPER_INPUTS_ORIGINAL_DEFINITION_REQUIRED")
        roles.append(
            (
                fn,
                fn.__code__,
                fn.__globals__,
                fn.__closure__,
                tuple(cell.cell_contents for cell in fn.__closure__ or ()),
                fn.__defaults__,
                fn.__kwdefaults__,
            )
        )
    return tuple(roles)


def _native_input_functions_current(roles: tuple[_NativeInputFunctionRole, ...]) -> bool:
    return all(
        fn.__code__ is code
        and fn.__globals__ is home
        and fn.__closure__ is cells
        and fn.__defaults__ is defaults
        and fn.__kwdefaults__ is keywords
        and len(fn.__closure__ or ()) == len(values)
        and all(
            cell.cell_contents is value
            for cell, value in zip(fn.__closure__ or (), values, strict=True)
        )
        for fn, code, home, cells, values, defaults, keywords in roles
    )


def _complete_native_input_entries(
    input_home: dict[str, Any],
    absent: object,
    base: type,
    state_slots: tuple[tuple[str, MemberDescriptorType], ...],
) -> Callable[[object | None], None]:
    parts_kind, state_kind, ports_kind, operating_kind = (
        input_home[name]
        for name in ("NativePaperInputParts", "NativePaperInputState", "_NativePorts", "_Operating")
    )
    entry_classes = (parts_kind, state_kind, ports_kind, operating_kind, input_home["_Ceilings"])
    entry_layouts = tuple(
        (
            kind,
            kind.__mro__,
            tuple(vars(kind).items())
            + tuple(
                (name, vars(kind).get(name, absent)) for name in ("__getattribute__", "__getattr__")
            ),
        )
        for kind in entry_classes
    )
    entry_bindings = tuple(
        (name, value)
        for name, value in input_home.items()
        if type(value) is FunctionType and value.__globals__ is input_home
    )
    funding_kind = vars(paper_financial_source)["NativePaperFunding"]
    funding_fields = vars(paper_financial_source)["_FUNDING"]
    funding_items = tuple(funding_fields.items())
    funding_roles = _native_input_roles(tuple(fn for _, fn in funding_items))
    entry_roles = _native_input_roles(
        (
            vars(base)["_read"],
            *(fn for _, fn in entry_bindings),
            *(
                fn
                for kind in entry_classes
                for fn in vars(kind).values()
                if type(fn) is FunctionType
            ),
        )
    )

    def entry_current(state: object | None) -> None:
        if type(funding_fields) is not dict:
            raise NativePaperServiceUnavailableError("PAPER_INPUTS_ORIGINAL_ENTRY_GRAPH_REQUIRED")
        retained_fields: dict[str, FunctionType] = funding_fields
        if (
            any(input_home.get(name) is not fn for name, fn in entry_bindings)
            or any(
                kind.__mro__ != mro
                or any(vars(kind).get(name, absent) is not value for name, value in layout)
                for kind, mro, layout in entry_layouts
            )
            or not _native_input_functions_current(entry_roles)
            or not _native_input_functions_current(funding_roles)
            or vars(paper_financial_source).get("NativePaperFunding") is not funding_kind
            or vars(paper_financial_source).get("_FUNDING") is not funding_fields
            or len(retained_fields) != len(funding_items)
            or any(
                retained_fields.get(name) is not fn or vars(funding_kind).get(name) is not fn
                for name, fn in funding_items
            )
        ):
            raise NativePaperServiceUnavailableError("PAPER_INPUTS_ORIGINAL_ENTRY_GRAPH_REQUIRED")
        if state is not None:
            if type(state) is not state_kind:
                raise NativePaperServiceUnavailableError(
                    "PAPER_INPUTS_ORIGINAL_ENTRY_GRAPH_REQUIRED"
                )
            values = {name: slot.__get__(state, state_kind) for name, slot in state_slots}
            if (
                type(values["ports"]) is not ports_kind
                or type(values["operating"]) is not operating_kind
                or type(values["funding"]) is not funding_kind
            ):
                raise NativePaperServiceUnavailableError(
                    "PAPER_INPUTS_ORIGINAL_ENTRY_GRAPH_REQUIRED"
                )

    return entry_current


def _complete_native_input_constructor(
    origins: _NativeInputOriginTable,
    owned: Callable[..., object],
    input_home: dict[str, Any],
    preview_kind: type,
    preview_storage: GetSetDescriptorType,
    state_slots: tuple[tuple[str, MemberDescriptorType], ...],
    entry_current: Callable[[object | None], None],
) -> Callable[[NativePaperService, NativePaperInputParts], NativePaperInputs]:
    state_kind = input_home["NativePaperInputState"]
    engine_kind = input_home["RiskEngine"]
    engine_mro = engine_kind.__mro__
    engine_layout = tuple(
        (name, vars(engine_kind).get(name))
        for name in ("__dict__", "__getattribute__", "__getattr__", "__hash__", "__eq__")
    )
    constructor = input_home["construct_native_paper_inputs"]

    def construct_inputs(
        service: NativePaperService, parts: NativePaperInputParts
    ) -> NativePaperInputs:
        owned(service)
        registration = origins[service]
        if registration[1] is not None:
            raise NativePaperServiceUnavailableError("PAPER_INPUTS_SERVICE_CONSTRUCTION_ONCE")
        entry_current(None)
        preview = constructor(parts)
        entry_current(None)
        if type(preview) is not preview_kind:
            raise NativePaperServiceUnavailableError("PAPER_INPUTS_ISSUED_SERVICE_OWNER_REQUIRED")
        fields = preview_storage.__get__(preview, preview_kind)
        state = fields.get("_construction")
        if type(state) is not state_kind:
            raise NativePaperServiceUnavailableError("PAPER_INPUTS_ISSUED_SERVICE_OWNER_REQUIRED")
        values = tuple(slot.__get__(state, state_kind) for _, slot in state_slots)
        if values[0] is not parts or fields.get("parts") is not parts:
            raise NativePaperServiceUnavailableError("PAPER_INPUTS_ISSUED_PARTS_REQUIRED")
        engine = fields.get("risk")
        if (
            type(engine) is not engine_kind
            or engine_kind.__mro__ != engine_mro
            or any(vars(engine_kind).get(name) is not value for name, value in engine_layout)
        ):
            raise NativePaperServiceUnavailableError("PAPER_INPUTS_ORIGINAL_ENGINE_REQUIRED")
        origins[service] = (registration[0], weakref.ref(preview), state, values)
        origins[engine] = (registration[0], weakref.ref(preview), weakref.ref(service), None)
        fields["_construction"] = None
        return cast("NativePaperInputs", preview)

    return construct_inputs


def _native_input_registration(
    origins: _NativeInputOriginTable,
    preview_or_port: object,
) -> (
    tuple[
        NativePaperService, NativePaperInputs, paper_inputs.NativePaperInputState, tuple[Any, ...]
    ]
    | None
):
    found = None
    for service, registration in tuple(origins.items()):
        if type(service) is not NativePaperService or registration[2] is service:
            continue  # Pending original construction has no preview state yet.
        reference, actual_state, values = registration[1:]
        if reference is None or actual_state is None or values is None:
            continue
        actual_preview = reference()
        if any(
            preview_or_port is item for item in (actual_preview, values[2], values[3], values[4])
        ):
            found = service, actual_preview, actual_state, values
            break
    return found


def _complete_native_engine_selector(
    origins: _NativeInputOriginTable,
    core_current: Callable[
        ..., tuple[object, paper_inputs.NativePaperInputState, Callable[[object | None], None]]
    ],
    engine_kind: type,
    preview_kind: type,
    preview_storage: GetSetDescriptorType,
) -> Callable[[object], object]:
    engine_storage = vars(engine_kind)["__dict__"]
    collect_original = vars(preview_kind)["collect"]

    def for_engine(engine: object) -> object:
        registration = None
        native_items: type[tuple[tuple[object, _NativeInputOriginRow], ...]] = ().__class__
        for owner, row in native_items(origins.items()):
            if owner is engine:
                registration = row
                break
        if registration is None:
            return None
        if type(engine) is not engine_kind or registration[3] is not None:
            raise NativePaperServiceUnavailableError("PAPER_INPUTS_ORIGINAL_ENGINE_REQUIRED")
        service = registration[2]()
        preview = registration[1]()
        if type(service) is not NativePaperService or type(preview) is not preview_kind:
            raise NativePaperServiceUnavailableError("PAPER_INPUTS_ISSUED_SERVICE_OWNER_REQUIRED")
        _, state, _entry = core_current(preview)
        fields = engine_storage.__get__(engine, engine_kind)
        preview_fields = preview_storage.__get__(preview, preview_kind)
        if (
            fields.get("_source") is not preview
            or fields.get("_repository") is not state.repository
            or preview_fields.get("risk") is not engine
        ):
            raise NativePaperServiceUnavailableError("PAPER_INPUTS_SAME_ENGINE_SOURCE_REQUIRED")
        return preview, state.parts.runtime, state.repository, collect_original

    return for_engine


def _complete_native_input_core(
    origins: _NativeInputOriginTable,
    owned: Callable[..., object],
    original: Callable[..., dict[str, object]],
) -> tuple[
    Callable[
        ...,
        tuple[object, paper_inputs.NativePaperInputState, Callable[[object | None], None]],
    ],
    Callable[[NativePaperService, NativePaperInputParts], NativePaperInputs],
    Callable[[object], object],
]:
    absent = object()
    input_home = vars(paper_inputs)
    preview_kind, parts_kind, state_kind = (
        input_home[name]
        for name in ("NativePaperInputs", "NativePaperInputParts", "NativePaperInputState")
    )
    collector_kind = input_home["_RefreshingCollector"]
    preview_storage = vars(preview_kind)["__dict__"]
    collector_storage = vars(collector_kind.__mro__[1])["__dict__"]
    state_names = (
        "parts",
        "repository",
        "collector",
        "ports",
        "operating",
        "pending",
        "loop",
        "closed",
        "financial_source",
        "funding",
        "funding_methods",
        "capture_source",
        "read_repository",
        "project_source",
        "require",
        "original_read",
        "original_collect",
        "accounts",
        "depths",
    )
    state_slots = tuple((name, vars(state_kind)[name]) for name in state_names)
    parts_runtime = vars(parts_kind)["runtime"]
    core_fields = (
        (
            input_home["RiskEngine"],
            ("__dict__", "__getattribute__", "__getattr__", "__hash__", "__eq__"),
        ),
        (
            preview_kind,
            (
                "__dict__",
                "__getattribute__",
                "__getattr__",
                "parts",
                "collector",
                "loop",
                "_closed",
                "_pending",
                "collect",
                "quiesce",
            ),
        ),
        (parts_kind, ("runtime", "__getattribute__", "__getattr__")),
        (state_kind, (*state_names, "__getattribute__", "__getattr__")),
        (collector_kind, ("_capture_native_paper", "_read", "__getattribute__", "__getattr__")),
        (
            collector_kind.__mro__[1],
            ("_reduction_moment", "__dict__", "__getattribute__", "__getattr__"),
        ),
    )
    core_layouts = tuple(
        (kind, kind.__mro__, tuple((name, vars(kind).get(name, absent)) for name in names))
        for kind, names in core_fields
    )
    base = collector_kind.__mro__[1]
    original_core = vars(base)["_collect"]
    core_bindings = tuple(
        (original_core.__globals__, name, original_core.__globals__[name])
        for name in ("classify_effect", "_inputs", "reservation_views", "_require", "venue_of")
    )
    core_functions = (
        vars(preview_kind)["collect"],
        vars(preview_kind)["quiesce"],
        vars(collector_kind)["_capture_native_paper"],
        vars(collector_kind)["_read"],
        original_core,
        vars(base)["_reduction_moment"],
        *(fn for _, _, fn in core_bindings),
        vars(NativePaperRiskRepository)["capture_source_async"],
        vars(NativePaperRiskRepository)["read"],
        native_paper_projection,
        input_home["_retain_service_core_current"],
    )
    core_roles = _native_input_roles(core_functions)
    entry_current = _complete_native_input_entries(input_home, absent, base, state_slots)
    core_primitives = tuple(
        (name, input_home.get(name, absent))
        for name in (
            "sys",
            "asyncio",
            "FunctionType",
            "ModuleType",
            "MappingProxyType",
            "cast",
            "CollectorUnavailable",
            "_retain_service_core_current",
            "RiskEngine",
            "type",
            "vars",
            "len",
            "isinstance",
            "tuple",
            "any",
            "zip",
            "next",
            "object",
            "dict",
            "list",
            "set",
            "getattr",
        )
    )
    runtime_metadata = _runtime_metadata()
    runtime_kind, runtime_storage = runtime_metadata.runtime.cls, runtime_metadata.storage

    def core_current(
        preview_or_port: object,
    ) -> tuple[object, paper_inputs.NativePaperInputState, Callable[[object | None], None]]:
        if (
            not _native_input_functions_current(core_roles)
            or any(input_home.get(name, absent) is not value for name, value in core_primitives)
            or any(scope.get(name) is not fn for scope, name, fn in core_bindings)
            or any(
                kind.__mro__ != mro
                or any(vars(kind).get(name, absent) is not value for name, value in layout)
                for kind, mro, layout in core_layouts
            )
        ):
            raise NativePaperServiceUnavailableError("PAPER_INPUTS_ORIGINAL_CORE_CHAIN_REQUIRED")
        found = _native_input_registration(origins, preview_or_port)
        if found is None:
            raise NativePaperServiceUnavailableError("PAPER_INPUTS_ISSUED_SERVICE_OWNER_REQUIRED")
        service, preview, state, values = found
        owned(service)
        if type(preview) is not preview_kind or type(state) is not state_kind:
            raise NativePaperServiceUnavailableError("PAPER_INPUTS_ISSUED_SERVICE_OWNER_REQUIRED")
        if any(
            slot.__get__(state, state_kind) is not value
            for (_, slot), value in zip(state_slots, values, strict=True)
        ):
            raise NativePaperServiceUnavailableError("PAPER_INPUTS_ISSUED_SERVICE_OWNER_REQUIRED")
        fields = preview_storage.__get__(preview, preview_kind)
        parts = fields.get("parts")
        if type(parts) is not parts_kind or parts is not values[0]:
            raise NativePaperServiceUnavailableError("PAPER_INPUTS_ISSUED_PARTS_REQUIRED")
        runtime = parts_runtime.__get__(parts, parts_kind)
        if type(runtime) is not runtime_kind or runtime is not original(service).get("_runtime"):
            raise NativePaperServiceUnavailableError("PAPER_INPUTS_SAME_RUNTIME_REQUIRED")
        raw_runtime = runtime_storage.__get__(runtime, runtime_kind)
        collector = values[2]
        if type(collector) is not collector_kind:
            raise NativePaperServiceUnavailableError("PAPER_INPUTS_ORIGINAL_CORE_CHAIN_REQUIRED")
        raw_collector = collector_storage.__get__(collector, base)
        if (
            type(values[1]) is not NativePaperRiskRepository
            or raw_collector.get("_repository") is not values[1]
            or values[1] is not raw_runtime.get("repository")
            or values[1] is not raw_runtime.get("_startup_result")
            or any(
                name in raw_collector
                for name in ("_capture_native_paper", "_read", "_reduction_moment")
            )
        ):
            raise NativePaperServiceUnavailableError("PAPER_INPUTS_ORIGINAL_CORE_CHAIN_REQUIRED")
        return service, state, entry_current

    for_engine = _complete_native_engine_selector(
        origins, core_current, input_home["RiskEngine"], preview_kind, preview_storage
    )

    construct_inputs = _complete_native_input_constructor(
        origins,
        owned,
        input_home,
        preview_kind,
        preview_storage,
        state_slots,
        entry_current,
    )
    return core_current, construct_inputs, for_engine


def _complete_native_preview_owner(
    origins: _NativeInputOriginTable,
    owned: Callable[..., object],
) -> Callable[[NativePaperService], NativePaperInputs | None]:
    def preview_owned(owner: NativePaperService) -> NativePaperInputs | None:
        owned(owner)
        registration = origins[owner]
        if registration[2] is owner:
            return None  # The actual constructor has not published a preview.
        reference = registration[1]
        if reference is None:
            return None
        preview = reference()
        if type(preview) is not NativePaperInputs:
            raise NativePaperServiceUnavailableError("PAPER_INPUTS_ISSUED_SERVICE_OWNER_REQUIRED")
        return preview

    return preview_owned


def _complete_service_birth_finish(
    origins: _NativeInputOriginTable,
    owned: Callable[..., _Inputs | None],
    inputs_kind: type[_Inputs],
    completed_birth: object,
) -> Callable[[object, NativePaperService, object], NativePaperService]:
    native_ref, native_partial, native_pop = weakref.ref, partial, dict.pop
    native_type, table = type, origins.data

    def finish_child(
        parent: object, service: NativePaperService, returned: object
    ) -> NativePaperService:
        _require_native_paper_service(_NATIVE_PAPER_SERVICE_COMPLETION)
        if origins.data is not table:
            raise NativePaperServiceUnavailableError("PAPER_SERVICE_CHILD_ORIGIN_CHANGED")
        if returned is not None:
            raise TypeError("NativePaperService.__init__() must return None")
        inputs = owned(service)
        if not isinstance(inputs, _Inputs) or native_type(inputs) is not inputs_kind:
            raise NativePaperServiceUnavailableError("PAPER_SERVICE_CHILD_ORIGIN_CHANGED")
        final_key: weakref.ReferenceType[object] = native_ref(inputs)
        parent_ref = native_ref(parent, native_partial(native_pop, table, final_key))
        origins[inputs] = (final_key, parent_ref, service, completed_birth)
        origins[service] = (native_ref(inputs), None, None, None)
        return service

    return finish_child


def _complete_service_child_lookup(
    origins: _NativeInputOriginTable,
    owned: Callable[..., _Inputs | None],
    holders_current: Callable[[], None],
    kinds: tuple[type[NativePaperService], type[_Inputs]],
    birth_tags: tuple[object, object],
) -> tuple[
    Callable[[object], NativePaperService | None],
    Callable[[object], tuple[object, _NativeInputOriginRow] | None],
]:
    kind, inputs_kind = kinds
    pending_birth, completed_birth = birth_tags
    native_type, native_ref, native_tuple = type, weakref.ref, tuple
    table = origins.data

    def child_row(parent: object) -> tuple[object, _NativeInputOriginRow] | None:
        _require_native_paper_service(_NATIVE_PAPER_SERVICE_COMPLETION)
        holders_current()
        if origins.data is not table:
            raise NativePaperServiceUnavailableError("PAPER_SERVICE_CHILD_ORIGIN_CHANGED")
        for key, row in native_tuple(origins.items()):
            if native_type(row) is not native_tuple or len(row) != len(
                ("reference", "parent", "owner", "tag")
            ):
                raise NativePaperServiceUnavailableError("PAPER_SERVICE_CHILD_ORIGIN_CHANGED")
            if row[3] is not pending_birth and row[3] is not completed_birth:
                continue
            if (
                native_type(row[1]) is not native_ref
                or native_type(row[0]) is not native_ref
                or (row[3] is pending_birth and native_type(key) is not kind)
                or (row[3] is completed_birth and native_type(key) is not inputs_kind)
            ):
                raise NativePaperServiceUnavailableError("PAPER_SERVICE_CHILD_ORIGIN_CHANGED")
            if row[1]() is parent:
                return key, row
        return None

    def child(parent: object) -> NativePaperService | None:
        found = child_row(parent)
        if found is None:
            return None
        key, row = found
        if row[3] is pending_birth:
            raise NativePaperServiceUnavailableError("PAPER_SERVICE_CHILD_CONSTRUCTION_PENDING")
        service = row[2]
        if (
            not isinstance(service, NativePaperService)
            or native_type(service) is not kind
            or owned(service) is not key
            or row[0]() is not key
        ):
            raise NativePaperServiceUnavailableError("PAPER_SERVICE_CHILD_ORIGIN_CHANGED")
        return service

    return child, child_row


def _complete_service_birth(
    origins: _NativeInputOriginTable,
    owned: Callable[..., _Inputs | None],
    original: Callable[[NativePaperService], dict[str, object]],
    holders_current: Callable[[], None],
    kind: type[NativePaperService],
    inputs_kind: type[_Inputs],
    birth_tags: tuple[object, object],
) -> tuple[
    Callable[..., NativePaperService],
    Callable[[object], NativePaperService | None],
    Callable[[object], tuple[object, _NativeInputOriginRow] | None],
]:
    pending_birth, completed_birth = birth_tags
    native_type, native_object, native_ref = type, object, weakref.ref
    native_partial, native_pop = partial, dict.pop
    table = origins.data
    original_init: FunctionType = vars(kind)["__init__"]
    original_new = object.__new__

    finish_child = _complete_service_birth_finish(origins, owned, inputs_kind, completed_birth)
    child, child_row = _complete_service_child_lookup(
        origins, owned, holders_current, (kind, inputs_kind), birth_tags
    )
    return_roles = _native_input_roles((child_row, finish_child))
    native_any, native_len, native_zip = any, len, zip
    return_error = NativePaperServiceUnavailableError

    def construct_child(
        parent: object,
        settings: Settings,
        store: ExecutionStoreRuntime,
        *,
        public_source: BinanceMarketSource,
        public_parts: BinanceNativeClockParts,
        wiring: BinanceMarketWiring,
        keys: tuple[InstrumentKey, ...],
    ) -> NativePaperService:
        initializer = original_init
        if child_row(parent) is not None:
            raise NativePaperServiceUnavailableError("PAPER_SERVICE_CHILD_CONSTRUCTION_ONCE")
        if (
            native_type(kind) is not native_type
            or kind.__mro__ != (kind, native_object)
            or vars(kind).get("__new__", original_new) is not original_new
            or native_object.__new__ is not original_new
            or vars(kind).get("__init__") is not original_init
            or origins.data is not table
        ):
            raise NativePaperServiceUnavailableError("PAPER_SERVICE_ORIGINAL_ALLOCATION_REQUIRED")
        # Native weakref construction does not hash, compare or inspect parent attributes.
        native_ref(parent)
        service = original_new(kind)
        original(service)  # Original complete class/helper census before constructor dispatch.
        child_row(parent)
        gateway = _require_native_paper_service
        if not isinstance(gateway, FunctionType):
            raise return_error("PAPER_SERVICE_CHILD_RETURN_OPERATION_CHANGED")
        gateway_role = _native_input_roles((gateway,))[0]
        gateway_home = gateway.__globals__
        original_completion = _NATIVE_PAPER_SERVICE_COMPLETION
        # Keep this frame's original operands across every constructor callback.
        check_any, check_len, check_zip, post_pop, post_table, post_error = (
            native_any,
            native_len,
            native_zip,
            native_pop,
            table,
            return_error,
        )
        post_get, post_exception, post_tag, post_child, post_finish = (
            dict.get,
            BaseException,
            pending_birth,
            child_row,
            finish_child,
        )
        post_roles = (_native_input_roles((construct_child,))[0], *return_roles, gateway_role)
        pending_key: weakref.ReferenceType[object] = native_ref(service)
        parent_ref = native_ref(parent, native_partial(native_pop, table, pending_key))
        origins[service] = (pending_key, parent_ref, None, pending_birth)
        try:
            child_row(parent)  # Recheck the completed original initializer before dispatch.
            returned = initializer(
                service,
                settings,
                store,
                public_source=public_source,
                public_parts=public_parts,
                wiring=wiring,
                keys=keys,
            )
        except post_exception:
            row = post_get(post_table, pending_key)
            if row is not None and row[3] is post_tag:
                post_pop(post_table, pending_key, None)
            raise
        else:
            # Check our own cells first, using only entry-held frame locals.
            changed = False
            for fn, code, home, cells, values, defaults, keywords in post_roles:
                if (
                    fn.__code__ is not code
                    or fn.__globals__ is not home
                    or fn.__closure__ is not cells
                    or fn.__defaults__ is not defaults
                    or fn.__kwdefaults__ is not keywords
                    or check_len(fn.__closure__ or ()) != check_len(values)
                    or check_any(
                        cell.cell_contents is not value
                        for cell, value in check_zip(fn.__closure__ or (), values, strict=True)
                    )
                ):
                    changed = True
                    break
            if (
                changed
                or child_row is not post_child
                or finish_child is not post_finish
                or gateway_home.get("_require_native_paper_service") is not gateway
                or gateway_home.get("_NATIVE_PAPER_SERVICE_COMPLETION") is not original_completion
            ):
                post_pop(post_table, pending_key, None)
                raise post_error("PAPER_SERVICE_CHILD_RETURN_OPERATION_CHANGED")
            post_child(parent)
            return post_finish(parent, service, returned)

    return construct_child, child, child_row


def _complete_service_lifetime() -> tuple[
    Callable[[NativePaperService, _Inputs], None],
    Callable[..., _Inputs | None],
    Callable[[], None],
    Callable[
        ...,
        tuple[object, paper_inputs.NativePaperInputState, Callable[[object | None], None]],
    ],
    Callable[[NativePaperService, NativePaperInputParts], NativePaperInputs],
    Callable[[NativePaperService], NativePaperInputs | None],
    Callable[[object], object],
    Callable[..., NativePaperService],
    Callable[[object], NativePaperService | None],
    Callable[[object], object],
]:
    """This class's constructor identity; it confers no financial permission."""
    kind = NativePaperService
    namespace = globals()
    absent = object()
    fields = (
        "_inputs",
        "_report_wait",
        "_preparation",
        "_financial",
        "_runtime",
        "_clock",
        "_market",
        "_quote_inputs",
        "_preview_inputs",
        "_execution",
        "_staged_inputs",
        "_staged_market",
        "_contexts",
        "_startup",
        "_retirement",
        "_closed",
        "_preparation_deadline",
        "_runtime_job",
        "__getattribute__",
        "__getattr__",
        "__new__",
        "__setattr__",
        "__delattr__",
        "__hash__",
        "__eq__",
    )
    slots = tuple((name, vars(kind).get(name, absent)) for name in (*tuple(vars(kind)), *fields))
    mro = kind.__mro__
    inputs_kind = _Inputs
    holders = tuple(
        (
            name,
            holder,
            holder.__mro__,
            tuple(vars(holder).items())
            + tuple(
                (slot, vars(holder).get(slot, absent))
                for slot in (
                    "__getattribute__",
                    "__getattr__",
                    "__new__",
                    "__setattr__",
                    "__delattr__",
                    "__hash__",
                    "__eq__",
                )
            ),
            tuple(
                (
                    fn,
                    fn.__code__,
                    fn.__globals__,
                    fn.__closure__,
                    tuple(cell.cell_contents for cell in fn.__closure__ or ()),
                )
                for fn in vars(holder).values()
                if type(fn) is FunctionType
            ),
        )
        for name, holder in (
            ("_Inputs", _Inputs),
            ("_Provider", _Provider),
            ("NativePaperInputParts", NativePaperInputParts),
        )
    )
    descriptor = vars(kind)["__dict__"]
    methods = tuple(
        (method, method.__code__, method.__globals__)
        for value in vars(kind).values()
        for method in (value.fget if type(value) is property else value,)
        if type(method) is FunctionType
    )
    quote_bindings: tuple[tuple[str, Callable[..., object]], ...] = (
        ("_service_quote_inputs", _service_quote_inputs),
        ("_publish_service_inputs", _publish_service_inputs),
        ("_staged_service_inputs", _staged_service_inputs),
        ("_execution_market_present", _execution_market_present),
        ("_service_execution_operation", _service_execution_operation),
        ("_close_service_execution", _close_service_execution),
        ("_service_execution_owner", _service_execution_owner),
        ("construct_native_paper_inputs", construct_native_paper_inputs),
        ("_quiesce_service_preview_inputs", _quiesce_service_preview_inputs),
        ("require_native_paper_inputs", require_native_paper_inputs),
    )
    quote_roles = tuple(
        (
            fn,
            fn.__code__,
            fn.__globals__,
            fn.__closure__,
            tuple(cell.cell_contents for cell in fn.__closure__ or ()),
            fn.__defaults__,
            fn.__kwdefaults__,
        )
        for _name, fn in quote_bindings
    )
    # The nonempty tuple keeps the real, initially empty map on the runtime branch.
    (origins,) = (not TYPE_CHECKING and (weakref.WeakKeyDictionary(),)) or (
        _NativeInputOriginTable(),
    )
    attempted: weakref.WeakSet[NativePaperService] = weakref.WeakSet()
    pending_birth, completed_birth = object(), object()

    def holders_current() -> None:
        current = all(
            namespace.get(name) is holder
            and holder.__mro__ == holder_mro
            and all(vars(holder).get(slot, absent) is value for slot, value in layout)
            and all(
                fn.__code__ is code
                and fn.__globals__ is ns
                and fn.__closure__ is cells
                and len(fn.__closure__ or ()) == len(values)
                and all(
                    cell.cell_contents is value
                    for cell, value in zip(fn.__closure__ or (), values, strict=True)
                )
                for fn, code, ns, cells, values in functions
            )
            for name, holder, holder_mro, layout, functions in holders
        )
        if not current:
            raise NativePaperServiceUnavailableError("PAPER_SERVICE_ORIGINAL_HOLDER_REQUIRED")

    def original(owner: NativePaperService) -> dict[str, object]:
        holders_current()
        if (
            any(namespace.get(name) is not fn for name, fn in quote_bindings)
            or any(
                fn.__code__ is not code
                or fn.__globals__ is not home
                or fn.__closure__ is not cells
                or len(fn.__closure__ or ()) != len(values)
                or any(
                    cell.cell_contents is not value
                    for cell, value in zip(fn.__closure__ or (), values, strict=True)
                )
                or fn.__defaults__ is not defaults
                or fn.__kwdefaults__ is not keywords
                for fn, code, home, cells, values, defaults, keywords in quote_roles
            )
            or namespace.get("NativePaperService") is not kind
            or namespace.get("_Inputs") is not inputs_kind
            or type(owner) is not kind
            or kind.__mro__ != mro
            or any(vars(kind).get(name, absent) is not value for name, value in slots)
            or any(fn.__code__ is not code or fn.__globals__ is not ns for fn, code, ns in methods)
        ):
            raise NativePaperServiceUnavailableError("PAPER_SERVICE_ORIGINAL_DEFINITION_REQUIRED")
        raw = cast("dict[str, object]", descriptor.__get__(owner, kind))
        if any(
            name in raw and isinstance(value, (FunctionType, property)) for name, value in slots
        ):
            raise NativePaperServiceUnavailableError("PAPER_SERVICE_INSTANCE_METHOD_CHANGED")
        return raw

    def register(owner: NativePaperService, inputs: _Inputs) -> None:
        raw = original(owner)
        prior = origins.get(owner)
        if (
            owner not in attempted
            or (prior is not None and prior[3] is not pending_birth)
            or raw.get("_inputs") is not inputs
        ):
            raise NativePaperServiceUnavailableError("PAPER_SERVICE_ORIGINAL_CONSTRUCTION_REQUIRED")
        origins[owner] = (
            (weakref.ref(inputs), prior[1], owner, pending_birth)
            if prior is not None
            else (weakref.ref(inputs), None, None, None)
        )

    def owned(owner: NativePaperService, *, constructing: bool = False) -> _Inputs | None:
        raw = original(owner)
        if constructing:
            if owner in attempted:
                raise NativePaperServiceUnavailableError("PAPER_SERVICE_CONSTRUCTION_ONCE")
            attempted.add(owner)
            return None
        registration = origins.get(owner)
        reference = None if registration is None else registration[0]
        inputs = None if reference is None else reference()
        if (
            not isinstance(inputs, _Inputs)
            or type(inputs) is not inputs_kind
            or raw.get("_inputs") is not inputs
        ):
            raise NativePaperServiceUnavailableError("PAPER_SERVICE_ORIGINAL_CONSTRUCTION_REQUIRED")
        return inputs

    construct_child, child, child_row = _complete_service_birth(
        origins,
        owned,
        original,
        holders_current,
        kind,
        inputs_kind,
        (pending_birth, completed_birth),
    )

    preview_owned = _complete_native_preview_owner(origins, owned)

    core_current, construct_inputs, for_engine = _complete_native_input_core(
        origins, owned, original
    )
    quote_bindings = (
        *quote_bindings,
        ("_native_inputs_construct", construct_inputs),
        ("_native_inputs_core_current", core_current),
        ("_native_inputs_for_service", preview_owned),
        ("_native_inputs_for_engine", for_engine),
        ("_construct_service_child", construct_child),
        ("_service_child", child),
        ("_service_child_row", child_row),
    )
    quote_roles = _native_input_roles(tuple(fn for _, fn in quote_bindings))

    return (
        register,
        owned,
        holders_current,
        core_current,
        construct_inputs,
        preview_owned,
        for_engine,
        construct_child,
        child,
        child_row,
    )


(
    _register_service,
    _service_inputs,
    _service_holders_current,
    _native_inputs_core_current,
    _native_inputs_construct,
    _native_inputs_for_service,
    _native_inputs_for_engine,
    _construct_service_child,
    _service_child,
    _service_child_row,
) = _complete_service_lifetime()


if TYPE_CHECKING:
    from collections.abc import Coroutine
    from typing import Any

    from trader.adapters.base.transport import HttpTransport
    from trader.adapters.binance.budget import WeightBudget
    from trader.adapters.binance.endpoints import HostKind
    from trader.adapters.binance.settings import BinanceReadSettings
    from trader.marketdata.session import MarketHub, NativePaperHubReads
    from trader_domain.clock import Clock


@dataclass(frozen=True, slots=True, eq=False)
class NativePaperServiceOperations:
    """Original construction/lifecycle operations, never operating permission."""

    kind: type[NativePaperService]
    constructor: Callable[..., None]
    start: Callable[[NativePaperService], Coroutine[Any, Any, NativePaperRuntime | None]]
    close: Callable[[NativePaperService], Coroutine[Any, Any, None]]
    runtime: Callable[[NativePaperService], NativePaperRuntime | None]
    clock_bundle: Callable[[NativePaperService], NativePaperClockBundle | None]
    market_runtime: Callable[[NativePaperService], MarketRuntime | None]
    construct_parts: Callable[..., BinanceNativeClockParts]
    hub_reads: Callable[[MarketHub], NativePaperHubReads]
    quote_inputs: Callable[[NativePaperService], NativeQuoteInputs | None]
    preview_inputs: Callable[[NativePaperService], NativePaperInputs | None]
    execution: Callable[[NativePaperService], tuple[bool, int] | None]
    start_execution: Callable[[NativePaperService], Coroutine[Any, Any, None]]
    submit: Callable[..., Coroutine[Any, Any, ExecutionReport]]
    evaluate: Callable[..., Coroutine[Any, Any, IntakeResult]]
    prepare_settings: Callable[..., Coroutine[Any, Any, SettingsOutcome]]
    construct_child: Callable[..., NativePaperService]
    child: Callable[[object], NativePaperService | None]


class _NativePaperServiceCompletion(tuple[object, ...]):
    __slots__ = ()


def _construct_original_parts(
    *,
    settings: BinanceReadSettings,
    transport: HttpTransport,
    clock: Clock,
    budgets: Mapping[HostKind, WeightBudget],
) -> BinanceNativeClockParts:
    _store, parts, _wiring = _providers()
    return cast(
        "BinanceNativeClockParts",
        parts.operations["construct"](
            parts.declaration,
            settings=settings,
            transport=transport,
            clock=clock,
            budgets=budgets,
        ),
    )


def _service_bridge_operation(selected: str) -> Callable[..., object]:
    import sys  # noqa: PLC0415 -- Authenticate the specific defining modules before their fields.
    from types import ModuleType  # noqa: PLC0415

    if (
        type(paper_clock_binding) is not ModuleType
        or type(store_runtime) is not ModuleType
        or sys.modules.get("trader.admin.ctl.paper_clock_binding") is not paper_clock_binding
        or sys.modules.get("trader.store.runtime") is not store_runtime
    ):
        raise NativePaperServiceUnavailableError("PAPER_SERVICE_PROVIDER_COMPLETION_REQUIRED")
    binding_namespace, store_namespace = vars(paper_clock_binding), vars(store_runtime)
    offered = binding_namespace.get("_PAPER_SERVICE_BRIDGE_ORIGINALS")
    if type(offered) is not store_namespace.get(
        "_PaperServiceProviderDeclaration"
    ) or not isinstance(offered, tuple):
        raise NativePaperServiceUnavailableError("PAPER_SERVICE_PROVIDER_COMPLETION_REQUIRED")
    declaration = cast("tuple[object, ...]", offered)
    if tuple.__len__(declaration) != len(
        ("tag", "namespace", "exported", "image", "definitions", "operations", "checker")
    ):
        raise NativePaperServiceUnavailableError("PAPER_SERVICE_PROVIDER_COMPLETION_REQUIRED")
    checker = _check_function_role(tuple.__getitem__(declaration, 6))
    if store_namespace.get("_PAPER_SERVICE_PROVIDER_CANONICAL") is not checker:
        raise NativePaperServiceUnavailableError("PAPER_SERVICE_PROVIDER_COMPLETION_REQUIRED")
    definitions, rows = (tuple.__getitem__(declaration, index) for index in (4, 5))
    if type(definitions) is not tuple or type(rows) is not tuple:
        raise NativePaperServiceUnavailableError("PAPER_SERVICE_PROVIDER_COMPLETION_REQUIRED")
    for role in definitions:
        _check_function_role(role)
    operations: dict[str, Callable[..., object]] = {}
    for row in rows:
        if type(row) is not tuple or len(row) != len(("name", "role")) or type(row[0]) is not str:
            raise NativePaperServiceUnavailableError("PAPER_SERVICE_PROVIDER_COMPLETION_REQUIRED")
        operations[row[0]] = _check_function_role(row[1])
    checker(declaration)
    if set(operations) != {"declare", "require"} or selected not in operations:
        raise NativePaperServiceUnavailableError("PAPER_SERVICE_PROVIDER_COMPLETION_REQUIRED")
    operation = operations[selected]
    return lambda: operation(declaration)


def _service_read_origin(operation: str) -> tuple[object, ...]:
    import sys  # noqa: PLC0415 -- Fixed own-package defining origin only.
    from types import FunctionType, ModuleType  # noqa: PLC0415 -- Builtin types before module fields.
    from typing import cast  # noqa: PLC0415 -- Typed fixed metadata after original guards.

    from trader import marketdata as parent  # noqa: PLC0415 -- Same-package lower origin; no Core backedge.

    if type(parent) is not ModuleType or sys.modules.get("trader.marketdata") is not parent:
        raise RuntimeError("PAPER_READ_DEFINING_ORIGIN_REQUIRED")
    home = vars(parent)
    rows = home.get("_NATIVE_PAPER_READ_ORIGIN_OPERATIONS")
    definitions = home.get("_NATIVE_PAPER_READ_ORIGIN_DEFINITIONS")
    if type(rows) is not tuple or type(definitions) is not tuple:
        raise RuntimeError("PAPER_READ_DEFINING_ORIGIN_REQUIRED")
    expected = {
        "_declare_native_paper_universe_read_origin",
        "_declare_native_paper_hub_read_origin",
        "_require_native_paper_universe_read_origin",
        "_require_native_paper_hub_read_origin",
    }
    operations: dict[str, FunctionType] = {}
    helpers = set()
    absent = object()
    for table, exported in ((rows, True), (definitions, False)):
        for row in table:
            if (
                type(row) is not tuple
                or len(row) != len(("name", "role"))
                or type(row[0]) is not str
            ):
                raise RuntimeError("PAPER_READ_DEFINING_ORIGIN_REQUIRED")
            name, role = row
            if type(role) is not tuple or len(role) != len(
                (
                    "function",
                    "code",
                    "namespace",
                    "cells",
                    "values",
                    "defaults",
                    "kwdefaults",
                    "kwitems",
                )
            ):
                raise RuntimeError("PAPER_READ_DEFINING_ORIGIN_REQUIRED")
            fn, code, namespace, cells, values, defaults, kwdefaults, kwitems = role
            if (
                type(fn) is not FunctionType
                or fn.__code__ is not code
                or fn.__globals__ is not namespace
                or namespace is not home
                or fn.__closure__ is not cells
                or type(values) is not tuple
                or len(fn.__closure__ or ()) != len(values)
                or any(
                    c.cell_contents is not v
                    for c, v in zip(fn.__closure__ or (), values, strict=True)
                )
                or fn.__defaults__ is not defaults
                or fn.__kwdefaults__ is not kwdefaults
                or type(kwitems) is not tuple
                or len(fn.__kwdefaults__ or {}) != len(kwitems)
                or any((fn.__kwdefaults__ or {}).get(n, absent) is not v for n, v in kwitems)
                or home.get(name) is not fn
            ):
                raise RuntimeError("PAPER_READ_DEFINING_ORIGIN_REQUIRED")
            if exported:
                if name in operations:
                    raise RuntimeError("PAPER_READ_DEFINING_ORIGIN_REQUIRED")
                operations[name] = cast("FunctionType", fn)
            else:
                if name in helpers:
                    raise RuntimeError("PAPER_READ_DEFINING_ORIGIN_REQUIRED")
                helpers.add(name)
    if operations.keys() != expected or helpers != {
        "_paper_read_function_role",
        "_paper_read_check_role",
        "_paper_read_parent_current",
        "_paper_read_declare",
        "_paper_read_require",
    }:
        raise RuntimeError("PAPER_READ_DEFINING_ORIGIN_REQUIRED")
    return cast("tuple[object, ...]", operations[operation]())


def _complete_service_hub_reads() -> Callable[[MarketHub], NativePaperHubReads]:
    import sys  # noqa: PLC0415 -- Actual defining module identity at this Service completion.
    from types import ModuleType  # noqa: PLC0415

    from trader.marketdata import session  # noqa: PLC0415 -- Run the actual Hub declaration; never a type-only or first application-consumer snapshot.

    if type(session) is not ModuleType:
        raise NativePaperServiceUnavailableError("PAPER_SERVICE_ORIGINAL_HUB_READS_REQUIRED")
    origin = _service_read_origin("_require_native_paper_hub_read_origin")
    namespace = vars(session)
    completion, holder = origin[6], origin[7]
    defining = cast("FunctionType", cast("tuple[object, ...]", origin[8])[0])
    role = (
        defining,
        defining.__code__,
        defining.__globals__,
        defining.__closure__,
        tuple(cell.cell_contents for cell in defining.__closure__ or ()),
    )

    origin_role = (
        _service_read_origin,
        _service_read_origin.__code__,
        _service_read_origin.__globals__,
        _service_read_origin.__closure__,
        tuple(c.cell_contents for c in _service_read_origin.__closure__ or ()),
    )

    def reads(hub: MarketHub) -> NativePaperHubReads:
        _check_function_role(origin_role)
        if _service_read_origin("_require_native_paper_hub_read_origin") is not origin:
            raise NativePaperServiceUnavailableError("PAPER_SERVICE_ORIGINAL_HUB_READS_REQUIRED")
        if (
            sys.modules.get("trader.marketdata.session") is not session
            or namespace.get("_require_native_paper_hub_reads") is not defining
            or namespace.get("_NATIVE_PAPER_HUB_READ_COMPLETION") is not completion
            or namespace.get("NativePaperHubReads") is not holder
        ):
            raise NativePaperServiceUnavailableError("PAPER_SERVICE_ORIGINAL_HUB_READS_REQUIRED")
        _check_function_role(role)
        result = defining(completion, hub)
        if type(result) is not holder:
            raise NativePaperServiceUnavailableError("PAPER_SERVICE_ORIGINAL_HUB_READS_REQUIRED")
        return cast("NativePaperHubReads", result)

    return reads


_service_hub_reads = _complete_service_hub_reads()


def _complete_native_store_custody() -> Callable[[], None]:
    original_error = NativePaperServiceUnavailableError
    custody_native_type: Callable[[object], type[object]] = ().__class__.__class__
    custody_native_metaclass: object = ().__class__.__class__
    custody_native_tuple: type[tuple[object, ...]] = ().__class__
    custody_sys = (lambda: None).__globals__.get("sys")
    custody_module_kind = custody_native_type(custody_sys)
    if (
        custody_native_type(custody_module_kind) is not custody_native_metaclass
        or custody_module_kind.__name__ != "module"
        or custody_module_kind.__flags__ & (1 << 9)
        or not custody_module_kind.__flags__ & (1 << 8)
        or custody_module_kind.__mro__ != (custody_module_kind, ().__class__.__base__)
        or custody_sys is not sys
        or custody_native_type(custody_sys.__dict__.get("_getframe")) is not [].append.__class__
        or custody_sys.__dict__["_getframe"].__self__ is not custody_sys
        or custody_native_type(custody_modules := custody_sys.__dict__.get("modules"))
        is not {}.__class__
        or custody_native_type(_custody_parent) is not custody_module_kind
        or custody_modules.get("trader.risk") is not _custody_parent
        or custody_native_type(custody_native := custody_modules.get("trader.risk.native_paper"))
        is not custody_module_kind
    ):
        raise original_error("PAPER_INPUTS_STORE_DEFINING_PARENT_REQUIRED")
    custody_parent_home = _custody_parent.__dict__
    custody_parent_metadata = custody_parent_home.get("_NATIVE_OPERATING_EXECUTION_ORIGIN_METADATA")
    if (
        custody_native_type(custody_parent_metadata) is not custody_native_tuple
        or custody_parent_metadata.__len__()
        != ("module", "home", "kind", "mro", "image", "operations", "helpers").__len__()
        or custody_native.__dict__.get("_NATIVE_OPERATING_EXECUTION_PARENT_METADATA")
        is not custody_parent_metadata
        or custody_parent_metadata[0] is not _custody_parent
        or custody_parent_metadata[1] is not custody_parent_home
        or custody_parent_home.get("_NativeOperatingExecutionOrigin")
        is not custody_parent_metadata[2]
        or custody_native_type(custody_parent_metadata[2]) is not custody_native_metaclass
        or custody_native_type(custody_parent_metadata[3]) is not custody_native_tuple
        or custody_native_type(custody_parent_metadata[4]) is not custody_native_tuple
        or custody_native_type(custody_parent_metadata[6]) is not custody_native_tuple
        or custody_parent_metadata[2].__mro__ != custody_parent_metadata[3]
        or True
        in custody_native_tuple(
            custody_native_type(pair) is not custody_native_tuple
            or pair.__len__() != ("name", "value").__len__()
            or custody_native_type(pair[0]) is not "".__class__
            for pair in custody_parent_metadata[4]
        )
        or True
        in custody_native_tuple(
            custody_parent_metadata[2].__dict__.get(name) is not value
            for name, value in custody_parent_metadata[4]
        )
        or custody_native_type(custody_parent_metadata[5]) is not custody_native_tuple
        or custody_parent_metadata[5].__len__() != ("declare", "require").__len__()
    ):
        raise original_error("PAPER_INPUTS_STORE_DEFINING_PARENT_REQUIRED")
    if True in custody_native_tuple(
        custody_native_type(pair) is not custody_native_tuple
        or pair.__len__() != ("name", "role").__len__()
        or custody_native_type(pair[0]) is not "".__class__
        or custody_native_type(pair[1]) is not custody_native_tuple
        or pair[1].__len__()
        != ("fn", "code", "home", "cells", "values", "defaults", "keywords", "items").__len__()
        or custody_parent_home.get(pair[0]) is not pair[1][0]
        for pair in custody_parent_metadata[5]
    ):
        raise original_error("PAPER_INPUTS_STORE_DEFINING_PARENT_REQUIRED")
    for custody_role in (
        *(custody_pair[1] for custody_pair in custody_parent_metadata[5]),
        *custody_parent_metadata[6],
    ):
        if (
            custody_native_type(custody_role) is not custody_native_tuple
            or custody_role.__len__()
            != ("fn", "code", "home", "cells", "values", "defaults", "keywords", "items").__len__()
            or custody_native_type(custody_role[0]) is not (lambda: None).__class__
            or custody_role[0].__code__ is not custody_role[1]
            or custody_role[0].__globals__ is not custody_role[2]
            or custody_role[2] is not custody_parent_home
            or custody_role[0].__closure__ is not custody_role[3]
            or custody_native_type(custody_role[4]) is not custody_native_tuple
            or (custody_role[0].__closure__ or ()).__len__() != custody_role[4].__len__()
            or True
            in custody_native_tuple(
                custody_cell.cell_contents is not custody_values.__next__()
                for custody_values in (custody_role[4].__iter__(),)
                for custody_cell in custody_role[0].__closure__ or ()
            )
            or custody_role[0].__defaults__ is not None
            or custody_role[0].__kwdefaults__ is not None
            or custody_role[5] is not None
            or custody_role[6] is not None
            or custody_native_type(custody_role[7]) is not custody_native_tuple
            or custody_role[7].__len__() != 0
        ):
            raise original_error("PAPER_INPUTS_STORE_DEFINING_PARENT_REQUIRED")
    declare_role = custody_parent_metadata[5][0][1]
    completed = (
        value
        for name, value in zip(declare_role[0].__code__.co_freevars, declare_role[4], strict=True)
        if name == "completed"
    ).__next__()
    publication = completed.get("store")
    if (
        custody_native_type(publication) is not custody_parent_metadata[2]
        or custody_native_tuple.__len__(publication)
        != ("module", "home", "declaration", "roles").__len__()
    ):
        raise original_error("PAPER_INPUTS_STORE_DEFINING_COMPLETION_REQUIRED")
    store_module, store_home, store_declaration, store_roles = publication

    def store_current() -> None:
        if (
            completed.get("store") is not publication
            or custody_modules.get("trader.store.runtime") is not store_module
            or store_home.get("_PAPER_SERVICE_OPEN_ORIGINALS") is not store_declaration
            or store_home.get("_PAPER_SERVICE_PROVIDER_CANONICAL") is not store_roles[0][0]
        ):
            raise original_error("PAPER_INPUTS_STORE_DEFINING_COMPLETION_REQUIRED")
        for fn, code, home, cells, values, defaults, keywords, items in store_roles:
            if (
                fn.__code__ is not code
                or fn.__globals__ is not home
                or fn.__closure__ is not cells
                or fn.__defaults__ is not defaults
                or fn.__kwdefaults__ is not keywords
                or (fn.__closure__ or ()).__len__() != values.__len__()
                or True
                in custody_native_tuple(
                    cell.cell_contents is not original.__next__()
                    for original in (values.__iter__(),)
                    for cell in fn.__closure__ or ()
                )
                or (fn.__kwdefaults__ or {}).__len__() != items.__len__()
                or True
                in custody_native_tuple(
                    (fn.__kwdefaults__ or {}).get(key) is not value for key, value in items
                )
            ):
                raise original_error("PAPER_INPUTS_STORE_DEFINING_COMPLETION_REQUIRED")
        store_roles[0][0](store_declaration)

    return store_current


def _complete_service_child_storage() -> Callable[[], None]:
    weak_kind = weakref.WeakKeyDictionary
    weak_layout = tuple(vars(weak_kind).items())
    weak_roles = tuple(
        (
            fn,
            fn.__code__,
            fn.__globals__,
            fn.__closure__,
            tuple(cell.cell_contents for cell in fn.__closure__ or ()),
            fn.__defaults__,
            fn.__kwdefaults__,
        )
        for fn in vars(weak_kind).values()
        if type(fn) is FunctionType
    )
    reference_kind, partial_kind = weakref.ref, partial
    weak_home = vars(weakref)

    original_error = NativePaperServiceUnavailableError

    def current() -> None:
        if (
            type(weakref) is not ModuleType
            or vars(weakref) is not weak_home
            or weak_home.get("WeakKeyDictionary") is not weak_kind
            or weak_home.get("ref") is not reference_kind
            or partial is not partial_kind
            or any(vars(weak_kind).get(name) is not value for name, value in weak_layout)
            or any(
                fn.__code__ is not code
                or fn.__globals__ is not home
                or fn.__closure__ is not cells
                or fn.__defaults__ is not defaults
                or fn.__kwdefaults__ is not keywords
                or len(fn.__closure__ or ()) != len(values)
                or any(
                    cell.cell_contents is not value
                    for cell, value in zip(fn.__closure__ or (), values, strict=True)
                )
                for fn, code, home, cells, values, defaults, keywords in weak_roles
            )
        ):
            raise original_error("PAPER_SERVICE_ORIGINAL_CHILD_STORAGE_REQUIRED")

    return current


def _complete_native_paper_service() -> tuple[
    _NativePaperServiceCompletion,
    Callable[[object], NativePaperServiceOperations],
]:
    namespace = globals()
    store_current = _complete_native_store_custody()
    store_role = (
        store_current,
        store_current.__code__,
        store_current.__globals__,
        store_current.__closure__,
        tuple(cell.cell_contents for cell in store_current.__closure__ or ()),
        store_current.__defaults__,
        store_current.__kwdefaults__,
    )
    kind, operations_kind = NativePaperService, NativePaperServiceOperations
    absent = object()
    layouts = tuple(
        (
            owner,
            owner.__mro__,
            tuple(vars(owner).items())
            + tuple(
                (name, vars(owner).get(name, absent))
                for name in (
                    "__getattribute__",
                    "__getattr__",
                    "__new__",
                    "__setattr__",
                    "__delattr__",
                )
            ),
        )
        for owner in (kind, operations_kind, _NativePaperServiceCompletion)
    )
    methods = tuple(
        value.fget if type(value) is property else value
        for value in vars(kind).values()
        if type(value) is FunctionType or type(value) is property
    )
    helper_bindings = (
        ("_service_inputs", _service_inputs),
        ("_register_service", _register_service),
        ("_service_holders_current", _service_holders_current),
        ("_construct_service_child", _construct_service_child),
        ("_service_child", _service_child),
        ("_service_child_row", _service_child_row),
        ("_complete_service_birth", _complete_service_birth),
        ("_complete_service_birth_finish", _complete_service_birth_finish),
        ("_complete_service_child_storage", _complete_service_child_storage),
        ("_complete_service_child_lookup", _complete_service_child_lookup),
        ("_providers", _providers),
        ("_check_function_role", _check_function_role),
        ("_raw_storage", _raw_storage),
        ("_transport_current", _transport_current),
        ("_borrowed_current", _borrowed_current),
        ("_runtime_metadata", _runtime_metadata),
        ("_runtime_operation", _runtime_operation),
        ("_source_operation", _source_operation),
        ("_source_load", _source_load),
        ("_financial_policy", _financial_policy),
        ("_runtime_construct", _runtime_construct),
        ("_clock_provider", _clock_provider),
        ("_clock_operation", _clock_operation),
        ("_clock_construct", _clock_construct),
        ("_observed", _observed),
        ("_construct_original_parts", _construct_original_parts),
        ("_service_bridge_operation", _service_bridge_operation),
        ("_service_hub_reads", _service_hub_reads),
        ("_service_quote_inputs", _service_quote_inputs),
        ("_publish_service_inputs", _publish_service_inputs),
        ("_staged_service_inputs", _staged_service_inputs),
        ("_execution_market_present", _execution_market_present),
        ("_service_execution_operation", _service_execution_operation),
        ("_close_service_execution", _close_service_execution),
        ("_service_execution_owner", _service_execution_owner),
        ("construct_native_paper_inputs", construct_native_paper_inputs),
        ("_quiesce_service_preview_inputs", _quiesce_service_preview_inputs),
        ("require_native_paper_inputs", require_native_paper_inputs),
        ("_service_read_origin", _service_read_origin),
        ("_native_inputs_construct", _native_inputs_construct),
        ("_native_inputs_for_service", _native_inputs_for_service),
        ("_native_inputs_for_engine", _native_inputs_for_engine),
        ("_native_inputs_core_current", _native_inputs_core_current),
        ("_native_input_roles", _native_input_roles),
        ("_native_input_registration", _native_input_registration),
        ("_native_input_functions_current", _native_input_functions_current),
        ("_complete_native_input_entries", _complete_native_input_entries),
        ("_complete_native_input_constructor", _complete_native_input_constructor),
        ("_complete_native_input_core", _complete_native_input_core),
        ("_complete_native_engine_selector", _complete_native_engine_selector),
        ("_complete_native_preview_owner", _complete_native_preview_owner),
        ("_complete_native_store_custody", _complete_native_store_custody),
    )
    core_operation = _native_inputs_core_current
    core_helpers = tuple(
        cell.cell_contents
        for name, cell in zip(
            core_operation.__code__.co_freevars, core_operation.__closure__ or (), strict=True
        )
        if name in ("entry_current", "owned", "original")
    )
    functions = (
        *core_helpers,
        *(
            cell.cell_contents
            for name, cell in zip(
                _construct_service_child.__code__.co_freevars,
                _construct_service_child.__closure__ or (),
                strict=True,
            )
            if name == "finish_child"
        ),
        *(cast("FunctionType", fn) for fn in methods),
        *(fn for _name, fn in helper_bindings),
        *(
            cell.cell_contents
            for name, cell in zip(
                _service_inputs.__code__.co_freevars,
                _service_inputs.__closure__ or (),
                strict=True,
            )
            if name == "original"
        ),
    )
    roles = tuple(
        (
            fn,
            fn.__code__,
            fn.__globals__,
            fn.__closure__,
            tuple(c.cell_contents for c in fn.__closure__ or ()),
            fn.__defaults__,
            fn.__kwdefaults__,
        )
        for fn in functions
    )
    bindings = (
        *helper_bindings,
        ("_NativePaperServiceCompletion", _NativePaperServiceCompletion),
    )
    operations = operations_kind(
        kind,
        kind.__init__,
        kind.start,
        kind.close,
        cast(
            "Callable[[NativePaperService], NativePaperRuntime | None]", vars(kind)["runtime"].fget
        ),
        cast(
            "Callable[[NativePaperService], NativePaperClockBundle | None]",
            vars(kind)["clock_bundle"].fget,
        ),
        cast(
            "Callable[[NativePaperService], MarketRuntime | None]",
            vars(kind)["market_runtime"].fget,
        ),
        _construct_original_parts,
        _service_hub_reads,
        cast(
            "Callable[[NativePaperService], NativeQuoteInputs | None]",
            vars(kind)["quote_inputs"].fget,
        ),
        cast(
            "Callable[[NativePaperService], NativePaperInputs | None]",
            vars(kind)["preview_inputs"].fget,
        ),
        cast(
            "Callable[[NativePaperService], tuple[bool, int] | None]",
            vars(kind)["execution"].fget,
        ),
        kind.start_execution,
        kind.submit,
        kind.evaluate,
        kind.prepare_settings,
        _construct_service_child,
        _service_child,
    )
    values = tuple(
        (name, getattr(operations, name)) for name in operations_kind.__dataclass_fields__
    )
    completion = tuple.__new__(_NativePaperServiceCompletion, ())

    child_storage_current = _complete_service_child_storage()
    child_storage_role = (
        child_storage_current,
        child_storage_current.__code__,
        child_storage_current.__globals__,
        child_storage_current.__closure__,
        tuple(cell.cell_contents for cell in child_storage_current.__closure__ or ()),
    )

    primitive_bindings = tuple(
        (name, namespace.get(name, absent))
        for name in (
            "type",
            "vars",
            "len",
            "isinstance",
            "tuple",
            "any",
            "zip",
            "next",
            "object",
            "dict",
            "list",
            "set",
            "getattr",
            "FunctionType",
            "ModuleType",
            "weakref",
            "partial",
            "asyncio",
            "cast",
            "paper_inputs",
            "paper_execution",
            "paper_financial_source",
            "NativePaperServiceUnavailableError",
            "BaseException",
        )
    )
    original_error = NativePaperServiceUnavailableError

    def require(candidate: object) -> NativePaperServiceOperations:
        tuple_of: type[tuple[object, ...]] = ().__class__
        fn, code, home, cells, custody_values, defaults, keywords = store_role
        if (
            fn.__code__ is not code
            or fn.__globals__ is not home
            or fn.__closure__ is not cells
            or fn.__defaults__ is not defaults
            or fn.__kwdefaults__ is not keywords
            or (fn.__closure__ or ()).__len__() != custody_values.__len__()
            or True
            in tuple_of(
                cell.cell_contents is not original.__next__()
                for original in (custody_values.__iter__(),)
                for cell in fn.__closure__ or ()
            )
        ):
            raise original_error("PAPER_INPUTS_STORE_DEFINING_COMPLETION_REQUIRED")
        store_current()
        if True in tuple_of(
            namespace.get(name, absent) is not value for name, value in primitive_bindings
        ):
            raise original_error("PAPER_SERVICE_ORIGINAL_DEFINING_OPERATION_REQUIRED")
        storage_current, storage_code, storage_home, storage_cells, storage_values = (
            child_storage_role
        )
        if (
            storage_current.__code__ is not storage_code
            or storage_current.__globals__ is not storage_home
            or storage_current.__closure__ is not storage_cells
            or storage_current.__defaults__ is not None
            or storage_current.__kwdefaults__ is not None
            or len(storage_cells or ()) != len(storage_values)
            or any(
                cell.cell_contents is not value
                for cell, value in zip(storage_cells or (), storage_values, strict=True)
            )
        ):
            raise original_error("PAPER_SERVICE_ORIGINAL_CHILD_STORAGE_REQUIRED")
        storage_current()
        if (
            candidate is not completion
            or namespace.get("_NATIVE_PAPER_SERVICE_COMPLETION") is not completion
        ):
            raise NativePaperServiceUnavailableError("PAPER_SERVICE_DEFINING_COMPLETION_REQUIRED")
        if (
            namespace.get("NativePaperService") is not kind
            or namespace.get("NativePaperServiceOperations") is not operations_kind
            or namespace.get("_require_native_paper_service") is not require
            or any(namespace.get(name) is not fn for name, fn in bindings)
            or any(
                owner.__mro__ != mro
                or any(vars(owner).get(name, absent) is not original for name, original in slots)
                for owner, mro, slots in layouts
            )
            or any(
                fn.__code__ is not code
                or fn.__globals__ is not ns
                or fn.__closure__ is not cells
                or fn.__defaults__ is not defaults
                or fn.__kwdefaults__ is not keywords
                or len(fn.__closure__ or ()) != len(originals)
                or any(
                    c.cell_contents is not original
                    for c, original in zip(fn.__closure__ or (), originals, strict=True)
                )
                for fn, code, ns, cells, originals, defaults, keywords in roles
            )
        ):
            raise NativePaperServiceUnavailableError(
                "PAPER_SERVICE_ORIGINAL_DEFINING_OPERATION_REQUIRED"
            )
        _service_holders_current()
        if any(getattr(operations, name) is not original for name, original in values):
            raise NativePaperServiceUnavailableError("PAPER_SERVICE_ORIGINAL_OPERATIONS_REQUIRED")
        return operations

    return completion, require


_NATIVE_PAPER_SERVICE_COMPLETION, _require_native_paper_service = _complete_native_paper_service()
# DECISION CTL-BRIDGE-B-20261119: the Store's SERVICE_BRIDGE capsule is declared only by this
# actual Service defining EOF, once; a process that never defines the Service has no bridge.
paper_clock_binding._DECLARE_PAPER_SERVICE_BRIDGE_ORIGINS()  # noqa: SLF001 -- Fixed zero-argument trigger; the binding checks this module frame.
_service_bridge_operation("declare")()
