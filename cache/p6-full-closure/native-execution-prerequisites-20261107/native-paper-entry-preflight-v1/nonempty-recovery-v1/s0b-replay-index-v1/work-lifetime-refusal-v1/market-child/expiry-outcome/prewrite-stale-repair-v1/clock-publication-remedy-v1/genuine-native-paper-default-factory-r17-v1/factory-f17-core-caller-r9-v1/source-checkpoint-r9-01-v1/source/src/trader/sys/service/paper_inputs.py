"""Real native PAPER preview inputs owned by the existing service lifetime.

Collection reads one native financial cut through the original RiskCollector.
Public refresh happens only after its original reduction classification. Missing
observations stay unknown; this module neither publishes finance nor grants entry.
"""

from __future__ import annotations

import asyncio
import sys
from contextvars import ContextVar
from dataclasses import dataclass
from types import FunctionType, MappingProxyType, ModuleType
from typing import TYPE_CHECKING, NoReturn, cast

from trader.admin.ctl import market_source
from trader.admin.ctl.virtual_account import policy_terms_from_settings, risk_release_sha256
from trader.config.keys import EXEC_REPORT_WAIT_MS
from trader.risk.engine import PreviewPacket, RiskEngine
from trader.risk.inputs import (
    CollectorUnavailable,
    GuardSources,
    OwnedInstruments,
    RepositoryClock,
    RiskCollector,
    SyntheticBrackets,
    VenueSources,
)
from trader.risk.paper_config import NativePaperConfigurationOwner
from trader.risk.paper_leverage import PaperLeverageBound
from trader.risk.paper_prepared import _RuntimeMetadata
from trader.store.repos.paper import _NATIVE_FLAT_PORTS_CANONICAL
from trader.store.runtime import _NATIVE_OPERATING_STORE_HEALTH_DEFINITION, ExecutionStoreRuntime
from trader.sys.service import paper_financial_source, paper_runtime
from trader_domain.clock import NS_PER_MS
from trader_domain.paper_financial import native_paper_projection
from trader_domain.risk_inputs import (
    DEPTH_BAND_FRACTION,
    FundingSample,
    GlobalQuality,
    OperatingFacts,
    PaperAccountState,
    ReconciliationStatus,
    VenueOperatingFacts,
    depth_sample,
)
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_limits import LIMIT_KEYS, LimitSetStatus, RiskLimitSet
from trader_domain.risk_ports import GuardUnavailable
from trader_domain.venues import InstrumentKey, VenueId

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from trader.admin.ctl.market_source import _ContractSourceContext
    from trader.config.settings import Settings
    from trader.risk.inputs import MarketQuote, _Read
    from trader.risk.memory_store import AdmissionStamp
    from trader.risk.native_paper import NativePaperRiskRepository, NativeQuoteInputs
    from trader.sys.service.paper_financial_source import _SourceOrigin
    from trader.sys.service.paper_runtime import NativePaperRuntime
    from trader_domain.candles import Candle, Timeframe
    from trader_domain.clock import SystemClock
    from trader_domain.guard_wire import CeilingView
    from trader_domain.paper_financial import PaperFinancialPolicy, PaperNativeProjection
    from trader_domain.risk_inputs import (
        AccountState,
        DepthSample,
        NativePaperSource,
        NativePaperSourceV2,
        SeriesCompleteness,
    )
    from trader_domain.risk_intent import TradeIntent


_DEPTH_LIMIT = 1000


@dataclass(frozen=True, slots=True)
class NativePaperInputParts:
    settings: Settings
    runtime: NativePaperRuntime
    market: market_source.BinanceMarketSource
    quotes: NativeQuoteInputs
    keys: tuple[InstrumentKey, ...]
    clock: SystemClock
    policy: PaperFinancialPolicy


@dataclass(frozen=True, slots=True, eq=False)
class NativePaperInputState:
    parts: NativePaperInputParts
    repository: NativePaperRiskRepository
    collector: RiskCollector
    ports: _NativePorts
    operating: _Operating
    pending: dict[asyncio.Future[None], asyncio.Task[object]]
    loop: asyncio.AbstractEventLoop
    closed: list[bool]
    financial_source: object
    funding: object
    funding_methods: Mapping[str, FunctionType]
    capture_source: FunctionType
    read_repository: FunctionType
    project_source: Callable[[NativePaperSource | NativePaperSourceV2], PaperNativeProjection]
    require: FunctionType
    original_read: FunctionType
    original_collect: FunctionType
    accounts: ContextVar[tuple[PaperAccountState, ...]]
    depths: ContextVar[Mapping[InstrumentKey, DepthSample | None]]


def _runtime_call(runtime: NativePaperRuntime, name: str) -> object:
    metadata = vars(paper_runtime)["_NATIVE_PAPER_PREPARATION_METADATA"]
    _RuntimeMetadata.check(metadata)
    if type(runtime) is not metadata.runtime.cls:
        raise CollectorUnavailable("PAPER_INPUTS_ORIGINAL_RUNTIME_REQUIRED")
    fields = metadata.storage.__get__(runtime, metadata.runtime.cls)
    fn = dict(metadata.runtime.slots).get(name)
    if type(fn) is not FunctionType or name in fields:
        raise CollectorUnavailable("PAPER_INPUTS_ORIGINAL_RUNTIME_REQUIRED")
    return cast("object", fn(runtime))


def _quote_operation(parts: NativePaperInputParts, name: str) -> FunctionType:
    ports = vars(paper_financial_source)["_NATIVE_FLAT_SOURCE_PORTS"]
    _NATIVE_FLAT_PORTS_CANONICAL(ports)
    roles = tuple.__getitem__(ports, 4)
    for label, fn, code, home, bound in roles:
        kind = tuple.__getitem__(ports, 0)
        if (
            type(fn) is not FunctionType
            or fn.__code__ is not code
            or fn.__globals__ is not home
            or (vars(kind).get(label) if bound else home.get(label)) is not fn
        ):
            raise CollectorUnavailable("PAPER_INPUTS_ORIGINAL_SOURCE_REQUIRED")
    selector = next(fn for label, fn, *_ in roles if label == "_native_quote_operation")
    gateway = selector("_native_market_quote_operation")
    repository = _runtime_call(parts.runtime, "require_started_repository")
    return cast("FunctionType", gateway(repository, parts.quotes, name))


def _context(parts: NativePaperInputParts) -> _ContractSourceContext:
    _quote_operation(parts, "quote")
    metadata = vars(paper_runtime)["_NATIVE_PAPER_PREPARATION_METADATA"]
    _RuntimeMetadata.check(metadata)
    raw = metadata.storage.__get__(parts.runtime, metadata.runtime.cls)
    if (
        raw.get("_settings") is not parts.settings
        or raw.get("_open_policy") is not parts.policy
        or object.__getattribute__(parts.quotes, "_source") is not parts.market
        or type(parts.keys) is not tuple
        or any(type(key) is not InstrumentKey for key in parts.keys)
        or len(parts.keys) != len(set(parts.keys))
        or set(parts.keys) != {row.profile.key for row in parts.policy.instruments}
    ):
        raise CollectorUnavailable("PAPER_INPUTS_SAME_CONFIGURATION_REQUIRED")
    fn, code, home = vars(market_source)["_CONTRACT_SOURCE_CONTEXT_ROLE"]
    original_context: FunctionType = fn
    if (
        type(fn) is not FunctionType
        or vars(market_source).get("_CONTRACT_SOURCE_CONTEXT") is not fn
        or original_context.__code__ is not code
        or original_context.__globals__ is not home
    ):
        raise CollectorUnavailable("PAPER_INPUTS_ORIGINAL_SOURCE_REQUIRED")
    context = original_context(parts.market)
    if (
        context is None
        or context.repository_owner
        is not _runtime_call(parts.runtime, "require_started_repository")
        or context.source.get("_hub") is not object.__getattribute__(parts.quotes, "_hub")
        or context.hub.get("_clock") is not parts.clock
        or not context.current()
    ):
        raise CollectorUnavailable("PAPER_INPUTS_SAME_NATIVE_GRAPH_REQUIRED")
    return cast("_ContractSourceContext", context)


def _financial_owner(
    parts: NativePaperInputParts,
) -> tuple[object, _SourceOrigin, object, Mapping[str, FunctionType]]:
    _context(parts)
    ports = vars(paper_financial_source)["_NATIVE_FLAT_SOURCE_PORTS"]
    _NATIVE_FLAT_PORTS_CANONICAL(ports)
    roles = tuple.__getitem__(ports, 4)
    for name, fn, code, home, bound in roles:
        kind = tuple.__getitem__(ports, 0)
        if (
            type(fn) is not FunctionType
            or fn.__code__ is not code
            or fn.__globals__ is not home
            or (vars(kind).get(name) if bound else home.get(name)) is not fn
        ):
            raise CollectorUnavailable("PAPER_INPUTS_ORIGINAL_SOURCE_REQUIRED")
    operation = next(fn for name, fn, *_ in roles if name == "_economic_bound")
    metadata = vars(paper_runtime)["_NATIVE_PAPER_PREPARATION_METADATA"]
    _RuntimeMetadata.check(metadata)
    raw = metadata.storage.__get__(parts.runtime, metadata.runtime.cls)
    source = raw.get("_open_source")
    origin, binding = operation(source)
    store = _runtime_call(parts.runtime, "require_configuration_store")
    if (
        binding.runtime() is not parts.runtime
        or origin.store is not store
        or origin.clock is not parts.clock
    ):
        raise CollectorUnavailable("PAPER_INPUTS_SAME_FINANCIAL_SOURCE_REQUIRED")
    funding = origin.funding
    methods = vars(paper_financial_source)["_FUNDING"]
    methods["require_source"](funding, origin.market, origin.keys)
    return source, origin, funding, MappingProxyType(dict(methods))


def _moment(parts: NativePaperInputParts, observed_mono_ns: int) -> int:
    repository = cast(
        "NativePaperRiskRepository", _runtime_call(parts.runtime, "require_started_repository")
    )
    now = RepositoryClock(repository).now_utc_ns()
    age = parts.clock.monotonic_ns() - observed_mono_ns
    if now is None or age < 0 or age > now:
        raise CollectorUnavailable("PAPER_INPUTS_OWNED_OBSERVATION_TIME_REQUIRED")
    return now - age


def _known(values: tuple[bool | None, ...]) -> bool | None:
    return False if False in values else True if all(value is True for value in values) else None


class _NativePorts:
    def __init__(self, parts: NativePaperInputParts) -> None:
        self.parts = parts
        self.accounts: ContextVar[tuple[PaperAccountState, ...]] = ContextVar(
            "paper_input_accounts"
        )
        self.depths: ContextVar[Mapping[InstrumentKey, DepthSample | None]] = ContextVar(
            "paper_input_depths"
        )

    async def refresh(
        self, keys: tuple[InstrumentKey, ...]
    ) -> Mapping[InstrumentKey, DepthSample | None]:
        native_type = ().__class__.__class__
        sys_module = (lambda: None).__globals__.get("sys")
        module_kind = native_type(sys_module)
        if (
            native_type(module_kind) is not native_type
            or module_kind.__name__ != "module"
            or module_kind.__flags__ & (1 << 9)
            or not module_kind.__flags__ & (1 << 8)
            or module_kind.__mro__ != (module_kind, ().__class__.__base__)
            or native_type(sys_module.__dict__.get("_getframe")) is not [].append.__class__
            or sys_module.__dict__["_getframe"].__self__ is not sys_module
            or native_type(sys_module.__dict__.get("modules")) is not {}.__class__
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        binding_module = sys.modules.get("trader.admin.ctl.paper_clock_binding")
        store_module = sys.modules.get("trader.store.runtime")
        if type(binding_module) is not ModuleType or type(store_module) is not ModuleType:
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        binding_home, store_home = vars(binding_module), vars(store_module)
        declaration = binding_home.get("_PAPER_SERVICE_BRIDGE_ORIGINALS")
        if type(declaration) is not store_home.get(
            "_PaperServiceProviderDeclaration"
        ) or not isinstance(declaration, tuple):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        if tuple.__len__(declaration) != len(
            ("tag", "home", "name", "image", "definitions", "operations", "checker")
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        canonical = store_home.get("_PAPER_SERVICE_PROVIDER_CANONICAL")
        if native_type(canonical) is not (lambda: None).__class__:
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        canonical(declaration)
        definitions, rows, checker_role = (
            tuple.__getitem__(declaration, index) for index in (4, 5, 6)
        )
        if (
            type(definitions) is not tuple
            or type(rows) is not tuple
            or any(type(row) is not tuple or len(row) != len(("name", "role")) for row in rows)
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        for role in (checker_role, *definitions, *(row[1] for row in rows)):
            if type(role) is not tuple or len(role) != len(
                ("fn", "code", "home", "cells", "values")
            ):
                raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
            fn, code, home, cells, values = role
            if (
                type(fn) is not FunctionType
                or fn.__code__ is not code
                or fn.__globals__ is not home
                or fn.__closure__ is not cells
                or type(values) is not tuple
                or len(fn.__closure__ or ()) != len(values)
                or any(
                    cell.cell_contents is not value
                    for cell, value in zip(fn.__closure__ or (), values, strict=True)
                )
            ):
                raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        checker = checker_role[0]
        retained_checker: FunctionType = checker
        if (
            type(checker) is not FunctionType
            or store_home.get("_PAPER_SERVICE_PROVIDER_CANONICAL") is not checker
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        retained_checker(declaration)
        require_bridge = next(role[0] for name, role in rows if name == "require")
        operations = require_bridge(declaration)
        core_guard = operations.constructor.__globals__["_native_inputs_core_current"]
        state: NativePaperInputState
        _service, state, entry_current = core_guard(self)
        entry_current(state)
        parts = state.parts
        if type(keys) is not tuple or any(
            type(key) is not InstrumentKey or key not in parts.keys for key in keys
        ):
            raise CollectorUnavailable("PAPER_INPUTS_UNREGISTERED_BOOK_KEY")
        deadline = parts.clock.monotonic_ns() + parts.settings.get(EXEC_REPORT_WAIT_MS) * NS_PER_MS
        terms = policy_terms_from_settings(parts.settings)
        instruments = OwnedInstruments(state.repository.market_source())
        depths: dict[InstrumentKey, DepthSample | None] = {}
        for key in keys:
            await _quote_operation(parts, "refresh")(parts.quotes, key)
            core_guard(self)
            entry_current(state)
            _context(parts)
            await state.funding_methods["refresh"](
                state.funding, key, deadline_ns=deadline, max_age_ns=terms.max_guard_age_ns
            )
            core_guard(self)
            entry_current(state)
            context = _context(parts)
            reading = await context.source["_hub"].depth_snapshot(key.symbol, _DEPTH_LIMIT)
            core_guard(self)
            entry_current(state)
            _context(parts)
            spec = instruments.instrument(key)
            depths[key] = (
                None
                if spec is None
                else depth_sample(
                    key.symbol,
                    _moment(parts, reading.taken_mono_ns),
                    reading.snapshot.bids,
                    reading.snapshot.asks,
                    bids_whole=len(reading.snapshot.bids) < reading.limit,
                    asks_whole=len(reading.snapshot.asks) < reading.limit,
                    band_fraction=DEPTH_BAND_FRACTION,
                    contract_size=spec.contract_size,
                    contract_value=spec.contract_value,
                )
            )
        return depths

    def quote(self, key: InstrumentKey) -> MarketQuote | None:
        native_type = ().__class__.__class__
        sys_module = (lambda: None).__globals__.get("sys")
        module_kind = native_type(sys_module)
        if (
            native_type(module_kind) is not native_type
            or module_kind.__name__ != "module"
            or module_kind.__flags__ & (1 << 9)
            or not module_kind.__flags__ & (1 << 8)
            or module_kind.__mro__ != (module_kind, ().__class__.__base__)
            or native_type(sys_module.__dict__.get("_getframe")) is not [].append.__class__
            or sys_module.__dict__["_getframe"].__self__ is not sys_module
            or native_type(sys_module.__dict__.get("modules")) is not {}.__class__
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        binding_module = sys.modules.get("trader.admin.ctl.paper_clock_binding")
        store_module = sys.modules.get("trader.store.runtime")
        if type(binding_module) is not ModuleType or type(store_module) is not ModuleType:
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        binding_home, store_home = vars(binding_module), vars(store_module)
        declaration = binding_home.get("_PAPER_SERVICE_BRIDGE_ORIGINALS")
        if type(declaration) is not store_home.get(
            "_PaperServiceProviderDeclaration"
        ) or not isinstance(declaration, tuple):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        if tuple.__len__(declaration) != len(
            ("tag", "home", "name", "image", "definitions", "operations", "checker")
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        canonical = store_home.get("_PAPER_SERVICE_PROVIDER_CANONICAL")
        if native_type(canonical) is not (lambda: None).__class__:
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        canonical(declaration)
        definitions, rows, checker_role = (
            tuple.__getitem__(declaration, index) for index in (4, 5, 6)
        )
        if (
            type(definitions) is not tuple
            or type(rows) is not tuple
            or any(type(row) is not tuple or len(row) != len(("name", "role")) for row in rows)
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        for role in (checker_role, *definitions, *(row[1] for row in rows)):
            if type(role) is not tuple or len(role) != len(
                ("fn", "code", "home", "cells", "values")
            ):
                raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
            fn, code, home, cells, values = role
            if (
                type(fn) is not FunctionType
                or fn.__code__ is not code
                or fn.__globals__ is not home
                or fn.__closure__ is not cells
                or type(values) is not tuple
                or len(fn.__closure__ or ()) != len(values)
                or any(
                    cell.cell_contents is not value
                    for cell, value in zip(fn.__closure__ or (), values, strict=True)
                )
            ):
                raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        checker = checker_role[0]
        retained_checker: FunctionType = checker
        if (
            type(checker) is not FunctionType
            or store_home.get("_PAPER_SERVICE_PROVIDER_CANONICAL") is not checker
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        retained_checker(declaration)
        require_bridge = next(role[0] for name, role in rows if name == "require")
        operations = require_bridge(declaration)
        core_guard = operations.constructor.__globals__["_native_inputs_core_current"]
        state: NativePaperInputState
        _service, state, entry_current = core_guard(self)
        entry_current(state)
        parts = state.parts
        return cast("MarketQuote | None", _quote_operation(parts, "quote")(parts.quotes, key))

    def funding(self, key: InstrumentKey) -> FundingSample | None:
        native_type = ().__class__.__class__
        sys_module = (lambda: None).__globals__.get("sys")
        module_kind = native_type(sys_module)
        if (
            native_type(module_kind) is not native_type
            or module_kind.__name__ != "module"
            or module_kind.__flags__ & (1 << 9)
            or not module_kind.__flags__ & (1 << 8)
            or module_kind.__mro__ != (module_kind, ().__class__.__base__)
            or native_type(sys_module.__dict__.get("_getframe")) is not [].append.__class__
            or sys_module.__dict__["_getframe"].__self__ is not sys_module
            or native_type(sys_module.__dict__.get("modules")) is not {}.__class__
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        binding_module = sys.modules.get("trader.admin.ctl.paper_clock_binding")
        store_module = sys.modules.get("trader.store.runtime")
        if type(binding_module) is not ModuleType or type(store_module) is not ModuleType:
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        binding_home, store_home = vars(binding_module), vars(store_module)
        declaration = binding_home.get("_PAPER_SERVICE_BRIDGE_ORIGINALS")
        if type(declaration) is not store_home.get(
            "_PaperServiceProviderDeclaration"
        ) or not isinstance(declaration, tuple):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        if tuple.__len__(declaration) != len(
            ("tag", "home", "name", "image", "definitions", "operations", "checker")
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        canonical = store_home.get("_PAPER_SERVICE_PROVIDER_CANONICAL")
        if native_type(canonical) is not (lambda: None).__class__:
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        canonical(declaration)
        definitions, rows, checker_role = (
            tuple.__getitem__(declaration, index) for index in (4, 5, 6)
        )
        if (
            type(definitions) is not tuple
            or type(rows) is not tuple
            or any(type(row) is not tuple or len(row) != len(("name", "role")) for row in rows)
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        for role in (checker_role, *definitions, *(row[1] for row in rows)):
            if type(role) is not tuple or len(role) != len(
                ("fn", "code", "home", "cells", "values")
            ):
                raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
            fn, code, home, cells, values = role
            if (
                type(fn) is not FunctionType
                or fn.__code__ is not code
                or fn.__globals__ is not home
                or fn.__closure__ is not cells
                or type(values) is not tuple
                or len(fn.__closure__ or ()) != len(values)
                or any(
                    cell.cell_contents is not value
                    for cell, value in zip(fn.__closure__ or (), values, strict=True)
                )
            ):
                raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        checker = checker_role[0]
        retained_checker: FunctionType = checker
        if (
            type(checker) is not FunctionType
            or store_home.get("_PAPER_SERVICE_PROVIDER_CANONICAL") is not checker
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        retained_checker(declaration)
        require_bridge = next(role[0] for name, role in rows if name == "require")
        operations = require_bridge(declaration)
        core_guard = operations.constructor.__globals__["_native_inputs_core_current"]
        state: NativePaperInputState
        _service, state, entry_current = core_guard(self)
        entry_current(state)
        age = policy_terms_from_settings(state.parts.settings).max_guard_age_ns
        cut = state.funding_methods["capture"](state.funding, max_age_ns=age)
        state.funding_methods["validate"](state.funding, cut, max_age_ns=age)
        row = next((row for row in cut.forecasts if row.key == key), None)
        return (
            None
            if row is None
            else FundingSample(
                symbol=key.symbol,
                venue=key.segment,
                predicted_rate=row.predicted_rate,
                last_rate=row.last_rate,
                as_of_utc_ns=row.utc_ns,
            )
        )

    async def depth(self, key: InstrumentKey) -> DepthSample | None:
        native_type = ().__class__.__class__
        sys_module = (lambda: None).__globals__.get("sys")
        module_kind = native_type(sys_module)
        if (
            native_type(module_kind) is not native_type
            or module_kind.__name__ != "module"
            or module_kind.__flags__ & (1 << 9)
            or not module_kind.__flags__ & (1 << 8)
            or module_kind.__mro__ != (module_kind, ().__class__.__base__)
            or native_type(sys_module.__dict__.get("_getframe")) is not [].append.__class__
            or sys_module.__dict__["_getframe"].__self__ is not sys_module
            or native_type(sys_module.__dict__.get("modules")) is not {}.__class__
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        binding_module = sys.modules.get("trader.admin.ctl.paper_clock_binding")
        store_module = sys.modules.get("trader.store.runtime")
        if type(binding_module) is not ModuleType or type(store_module) is not ModuleType:
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        binding_home, store_home = vars(binding_module), vars(store_module)
        declaration = binding_home.get("_PAPER_SERVICE_BRIDGE_ORIGINALS")
        if type(declaration) is not store_home.get(
            "_PaperServiceProviderDeclaration"
        ) or not isinstance(declaration, tuple):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        if tuple.__len__(declaration) != len(
            ("tag", "home", "name", "image", "definitions", "operations", "checker")
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        canonical = store_home.get("_PAPER_SERVICE_PROVIDER_CANONICAL")
        if native_type(canonical) is not (lambda: None).__class__:
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        canonical(declaration)
        definitions, rows, checker_role = (
            tuple.__getitem__(declaration, index) for index in (4, 5, 6)
        )
        if (
            type(definitions) is not tuple
            or type(rows) is not tuple
            or any(type(row) is not tuple or len(row) != len(("name", "role")) for row in rows)
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        for role in (checker_role, *definitions, *(row[1] for row in rows)):
            if type(role) is not tuple or len(role) != len(
                ("fn", "code", "home", "cells", "values")
            ):
                raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
            fn, code, home, cells, values = role
            if (
                type(fn) is not FunctionType
                or fn.__code__ is not code
                or fn.__globals__ is not home
                or fn.__closure__ is not cells
                or type(values) is not tuple
                or len(fn.__closure__ or ()) != len(values)
                or any(
                    cell.cell_contents is not value
                    for cell, value in zip(fn.__closure__ or (), values, strict=True)
                )
            ):
                raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        checker = checker_role[0]
        retained_checker: FunctionType = checker
        if (
            type(checker) is not FunctionType
            or store_home.get("_PAPER_SERVICE_PROVIDER_CANONICAL") is not checker
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        retained_checker(declaration)
        require_bridge = next(role[0] for name, role in rows if name == "require")
        operations = require_bridge(declaration)
        core_guard = operations.constructor.__globals__["_native_inputs_core_current"]
        state: NativePaperInputState
        _service, state, entry_current = core_guard(self)
        entry_current(state)
        parts = state.parts
        _context(parts)
        return state.depths.get().get(key)

    def closed_bars(
        self, key: InstrumentKey, timeframe: Timeframe, limit: int
    ) -> tuple[Candle, ...]:
        native_type = ().__class__.__class__
        sys_module = (lambda: None).__globals__.get("sys")
        module_kind = native_type(sys_module)
        if (
            native_type(module_kind) is not native_type
            or module_kind.__name__ != "module"
            or module_kind.__flags__ & (1 << 9)
            or not module_kind.__flags__ & (1 << 8)
            or module_kind.__mro__ != (module_kind, ().__class__.__base__)
            or native_type(sys_module.__dict__.get("_getframe")) is not [].append.__class__
            or sys_module.__dict__["_getframe"].__self__ is not sys_module
            or native_type(sys_module.__dict__.get("modules")) is not {}.__class__
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        binding_module = sys.modules.get("trader.admin.ctl.paper_clock_binding")
        store_module = sys.modules.get("trader.store.runtime")
        if type(binding_module) is not ModuleType or type(store_module) is not ModuleType:
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        binding_home, store_home = vars(binding_module), vars(store_module)
        declaration = binding_home.get("_PAPER_SERVICE_BRIDGE_ORIGINALS")
        if type(declaration) is not store_home.get(
            "_PaperServiceProviderDeclaration"
        ) or not isinstance(declaration, tuple):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        if tuple.__len__(declaration) != len(
            ("tag", "home", "name", "image", "definitions", "operations", "checker")
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        canonical = store_home.get("_PAPER_SERVICE_PROVIDER_CANONICAL")
        if native_type(canonical) is not (lambda: None).__class__:
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        canonical(declaration)
        definitions, rows, checker_role = (
            tuple.__getitem__(declaration, index) for index in (4, 5, 6)
        )
        if (
            type(definitions) is not tuple
            or type(rows) is not tuple
            or any(type(row) is not tuple or len(row) != len(("name", "role")) for row in rows)
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        for role in (checker_role, *definitions, *(row[1] for row in rows)):
            if type(role) is not tuple or len(role) != len(
                ("fn", "code", "home", "cells", "values")
            ):
                raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
            fn, code, home, cells, values = role
            if (
                type(fn) is not FunctionType
                or fn.__code__ is not code
                or fn.__globals__ is not home
                or fn.__closure__ is not cells
                or type(values) is not tuple
                or len(fn.__closure__ or ()) != len(values)
                or any(
                    cell.cell_contents is not value
                    for cell, value in zip(fn.__closure__ or (), values, strict=True)
                )
            ):
                raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        checker = checker_role[0]
        retained_checker: FunctionType = checker
        if (
            type(checker) is not FunctionType
            or store_home.get("_PAPER_SERVICE_PROVIDER_CANONICAL") is not checker
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        retained_checker(declaration)
        require_bridge = next(role[0] for name, role in rows if name == "require")
        operations = require_bridge(declaration)
        core_guard = operations.constructor.__globals__["_native_inputs_core_current"]
        state: NativePaperInputState
        _service, state, entry_current = core_guard(self)
        entry_current(state)
        parts = state.parts
        _context(parts)
        series = vars(market_source)["_STAGE_A_SERIES_NATIVE"](parts.market, key.symbol, timeframe)
        return () if series is None or series.key != key else series.closed[-limit:]

    def completeness(self, _key: InstrumentKey, _timeframe: Timeframe) -> SeriesCompleteness | None:
        native_type = ().__class__.__class__
        sys_module = (lambda: None).__globals__.get("sys")
        module_kind = native_type(sys_module)
        if (
            native_type(module_kind) is not native_type
            or module_kind.__name__ != "module"
            or module_kind.__flags__ & (1 << 9)
            or not module_kind.__flags__ & (1 << 8)
            or module_kind.__mro__ != (module_kind, ().__class__.__base__)
            or native_type(sys_module.__dict__.get("_getframe")) is not [].append.__class__
            or sys_module.__dict__["_getframe"].__self__ is not sys_module
            or native_type(sys_module.__dict__.get("modules")) is not {}.__class__
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        binding_module = sys.modules.get("trader.admin.ctl.paper_clock_binding")
        store_module = sys.modules.get("trader.store.runtime")
        if type(binding_module) is not ModuleType or type(store_module) is not ModuleType:
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        binding_home, store_home = vars(binding_module), vars(store_module)
        declaration = binding_home.get("_PAPER_SERVICE_BRIDGE_ORIGINALS")
        if type(declaration) is not store_home.get(
            "_PaperServiceProviderDeclaration"
        ) or not isinstance(declaration, tuple):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        if tuple.__len__(declaration) != len(
            ("tag", "home", "name", "image", "definitions", "operations", "checker")
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        canonical = store_home.get("_PAPER_SERVICE_PROVIDER_CANONICAL")
        if native_type(canonical) is not (lambda: None).__class__:
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        canonical(declaration)
        definitions, rows, checker_role = (
            tuple.__getitem__(declaration, index) for index in (4, 5, 6)
        )
        if (
            type(definitions) is not tuple
            or type(rows) is not tuple
            or any(type(row) is not tuple or len(row) != len(("name", "role")) for row in rows)
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        for role in (checker_role, *definitions, *(row[1] for row in rows)):
            if type(role) is not tuple or len(role) != len(
                ("fn", "code", "home", "cells", "values")
            ):
                raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
            fn, code, home, cells, values = role
            if (
                type(fn) is not FunctionType
                or fn.__code__ is not code
                or fn.__globals__ is not home
                or fn.__closure__ is not cells
                or type(values) is not tuple
                or len(fn.__closure__ or ()) != len(values)
                or any(
                    cell.cell_contents is not value
                    for cell, value in zip(fn.__closure__ or (), values, strict=True)
                )
            ):
                raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        checker = checker_role[0]
        retained_checker: FunctionType = checker
        if (
            type(checker) is not FunctionType
            or store_home.get("_PAPER_SERVICE_PROVIDER_CANONICAL") is not checker
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        retained_checker(declaration)
        require_bridge = next(role[0] for name, role in rows if name == "require")
        operations = require_bridge(declaration)
        core_guard = operations.constructor.__globals__["_native_inputs_core_current"]
        state: NativePaperInputState
        _service, state, entry_current = core_guard(self)
        entry_current(state)
        parts = state.parts
        _context(parts)
        # Original OwnedSeries currently has no observed time. Do not restamp history.
        return None

    def segments(self, _group: object) -> None:
        native_type = ().__class__.__class__
        sys_module = (lambda: None).__globals__.get("sys")
        module_kind = native_type(sys_module)
        if (
            native_type(module_kind) is not native_type
            or module_kind.__name__ != "module"
            or module_kind.__flags__ & (1 << 9)
            or not module_kind.__flags__ & (1 << 8)
            or module_kind.__mro__ != (module_kind, ().__class__.__base__)
            or native_type(sys_module.__dict__.get("_getframe")) is not [].append.__class__
            or sys_module.__dict__["_getframe"].__self__ is not sys_module
            or native_type(sys_module.__dict__.get("modules")) is not {}.__class__
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        binding_module = sys.modules.get("trader.admin.ctl.paper_clock_binding")
        store_module = sys.modules.get("trader.store.runtime")
        if type(binding_module) is not ModuleType or type(store_module) is not ModuleType:
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        binding_home, store_home = vars(binding_module), vars(store_module)
        declaration = binding_home.get("_PAPER_SERVICE_BRIDGE_ORIGINALS")
        if type(declaration) is not store_home.get(
            "_PaperServiceProviderDeclaration"
        ) or not isinstance(declaration, tuple):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        if tuple.__len__(declaration) != len(
            ("tag", "home", "name", "image", "definitions", "operations", "checker")
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        canonical = store_home.get("_PAPER_SERVICE_PROVIDER_CANONICAL")
        if native_type(canonical) is not (lambda: None).__class__:
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        canonical(declaration)
        definitions, rows, checker_role = (
            tuple.__getitem__(declaration, index) for index in (4, 5, 6)
        )
        if (
            type(definitions) is not tuple
            or type(rows) is not tuple
            or any(type(row) is not tuple or len(row) != len(("name", "role")) for row in rows)
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        for role in (checker_role, *definitions, *(row[1] for row in rows)):
            if type(role) is not tuple or len(role) != len(
                ("fn", "code", "home", "cells", "values")
            ):
                raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
            fn, code, home, cells, values = role
            if (
                type(fn) is not FunctionType
                or fn.__code__ is not code
                or fn.__globals__ is not home
                or fn.__closure__ is not cells
                or type(values) is not tuple
                or len(fn.__closure__ or ()) != len(values)
                or any(
                    cell.cell_contents is not value
                    for cell, value in zip(fn.__closure__ or (), values, strict=True)
                )
            ):
                raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        checker = checker_role[0]
        retained_checker: FunctionType = checker
        if (
            type(checker) is not FunctionType
            or store_home.get("_PAPER_SERVICE_PROVIDER_CANONICAL") is not checker
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        retained_checker(declaration)
        require_bridge = next(role[0] for name, role in rows if name == "require")
        operations = require_bridge(declaration)
        core_guard = operations.constructor.__globals__["_native_inputs_core_current"]
        state: NativePaperInputState
        _service, state, entry_current = core_guard(self)
        entry_current(state)
        parts = state.parts
        _context(parts)

    def as_of_utc_ns(self) -> None:
        native_type = ().__class__.__class__
        sys_module = (lambda: None).__globals__.get("sys")
        module_kind = native_type(sys_module)
        if (
            native_type(module_kind) is not native_type
            or module_kind.__name__ != "module"
            or module_kind.__flags__ & (1 << 9)
            or not module_kind.__flags__ & (1 << 8)
            or module_kind.__mro__ != (module_kind, ().__class__.__base__)
            or native_type(sys_module.__dict__.get("_getframe")) is not [].append.__class__
            or sys_module.__dict__["_getframe"].__self__ is not sys_module
            or native_type(sys_module.__dict__.get("modules")) is not {}.__class__
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        binding_module = sys.modules.get("trader.admin.ctl.paper_clock_binding")
        store_module = sys.modules.get("trader.store.runtime")
        if type(binding_module) is not ModuleType or type(store_module) is not ModuleType:
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        binding_home, store_home = vars(binding_module), vars(store_module)
        declaration = binding_home.get("_PAPER_SERVICE_BRIDGE_ORIGINALS")
        if type(declaration) is not store_home.get(
            "_PaperServiceProviderDeclaration"
        ) or not isinstance(declaration, tuple):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        if tuple.__len__(declaration) != len(
            ("tag", "home", "name", "image", "definitions", "operations", "checker")
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        canonical = store_home.get("_PAPER_SERVICE_PROVIDER_CANONICAL")
        if native_type(canonical) is not (lambda: None).__class__:
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        canonical(declaration)
        definitions, rows, checker_role = (
            tuple.__getitem__(declaration, index) for index in (4, 5, 6)
        )
        if (
            type(definitions) is not tuple
            or type(rows) is not tuple
            or any(type(row) is not tuple or len(row) != len(("name", "role")) for row in rows)
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        for role in (checker_role, *definitions, *(row[1] for row in rows)):
            if type(role) is not tuple or len(role) != len(
                ("fn", "code", "home", "cells", "values")
            ):
                raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
            fn, code, home, cells, values = role
            if (
                type(fn) is not FunctionType
                or fn.__code__ is not code
                or fn.__globals__ is not home
                or fn.__closure__ is not cells
                or type(values) is not tuple
                or len(fn.__closure__ or ()) != len(values)
                or any(
                    cell.cell_contents is not value
                    for cell, value in zip(fn.__closure__ or (), values, strict=True)
                )
            ):
                raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        checker = checker_role[0]
        retained_checker: FunctionType = checker
        if (
            type(checker) is not FunctionType
            or store_home.get("_PAPER_SERVICE_PROVIDER_CANONICAL") is not checker
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        retained_checker(declaration)
        require_bridge = next(role[0] for name, role in rows if name == "require")
        operations = require_bridge(declaration)
        core_guard = operations.constructor.__globals__["_native_inputs_core_current"]
        state: NativePaperInputState
        _service, state, entry_current = core_guard(self)
        entry_current(state)
        parts = state.parts
        _context(parts)

    def account(self, _book: RiskBook, _venue: VenueId) -> None:
        raise CollectorUnavailable("PAPER_INPUTS_COMPLETE_NATIVE_ACCOUNT_CUT_REQUIRED")

    def operating(self, venue: VenueId) -> VenueOperatingFacts | None:
        native_type = ().__class__.__class__
        sys_module = (lambda: None).__globals__.get("sys")
        module_kind = native_type(sys_module)
        if (
            native_type(module_kind) is not native_type
            or module_kind.__name__ != "module"
            or module_kind.__flags__ & (1 << 9)
            or not module_kind.__flags__ & (1 << 8)
            or module_kind.__mro__ != (module_kind, ().__class__.__base__)
            or native_type(sys_module.__dict__.get("_getframe")) is not [].append.__class__
            or sys_module.__dict__["_getframe"].__self__ is not sys_module
            or native_type(sys_module.__dict__.get("modules")) is not {}.__class__
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        binding_module = sys.modules.get("trader.admin.ctl.paper_clock_binding")
        store_module = sys.modules.get("trader.store.runtime")
        if type(binding_module) is not ModuleType or type(store_module) is not ModuleType:
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        binding_home, store_home = vars(binding_module), vars(store_module)
        declaration = binding_home.get("_PAPER_SERVICE_BRIDGE_ORIGINALS")
        if type(declaration) is not store_home.get(
            "_PaperServiceProviderDeclaration"
        ) or not isinstance(declaration, tuple):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        if tuple.__len__(declaration) != len(
            ("tag", "home", "name", "image", "definitions", "operations", "checker")
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        canonical = store_home.get("_PAPER_SERVICE_PROVIDER_CANONICAL")
        if native_type(canonical) is not (lambda: None).__class__:
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        canonical(declaration)
        definitions, rows, checker_role = (
            tuple.__getitem__(declaration, index) for index in (4, 5, 6)
        )
        if (
            type(definitions) is not tuple
            or type(rows) is not tuple
            or any(type(row) is not tuple or len(row) != len(("name", "role")) for row in rows)
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        for role in (checker_role, *definitions, *(row[1] for row in rows)):
            if type(role) is not tuple or len(role) != len(
                ("fn", "code", "home", "cells", "values")
            ):
                raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
            fn, code, home, cells, values = role
            if (
                type(fn) is not FunctionType
                or fn.__code__ is not code
                or fn.__globals__ is not home
                or fn.__closure__ is not cells
                or type(values) is not tuple
                or len(fn.__closure__ or ()) != len(values)
                or any(
                    cell.cell_contents is not value
                    for cell, value in zip(fn.__closure__ or (), values, strict=True)
                )
            ):
                raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        checker = checker_role[0]
        retained_checker: FunctionType = checker
        if (
            type(checker) is not FunctionType
            or store_home.get("_PAPER_SERVICE_PROVIDER_CANONICAL") is not checker
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        retained_checker(declaration)
        require_bridge = next(role[0] for name, role in rows if name == "require")
        operations = require_bridge(declaration)
        core_guard = operations.constructor.__globals__["_native_inputs_core_current"]
        state: NativePaperInputState
        _service, state, entry_current = core_guard(self)
        entry_current(state)
        parts = state.parts
        _context(parts)
        account = next((row for row in state.accounts.get() if row.venue_id is venue), None)
        if account is None:
            return None
        return VenueOperatingFacts(
            as_of_utc_ns=account.as_of_utc_ns,
            venue_id=venue,
            network_down=None,
            exchange_degraded=None,
            exchange_inconsistent=None,
            reconciliation=ReconciliationStatus.CLEAN if account.reconciled is True else None,
            unknown_position_symbols=(),
            clock_usable=RepositoryClock(
                cast(
                    "NativePaperRiskRepository",
                    _runtime_call(parts.runtime, "require_started_repository"),
                )
            ).now_utc_ns()
            is not None,
            withdrawal_permission_detected=None,
            live_lock_passed=None,
        )

    def activation(self, _venue: VenueId) -> None:
        native_type = ().__class__.__class__
        sys_module = (lambda: None).__globals__.get("sys")
        module_kind = native_type(sys_module)
        if (
            native_type(module_kind) is not native_type
            or module_kind.__name__ != "module"
            or module_kind.__flags__ & (1 << 9)
            or not module_kind.__flags__ & (1 << 8)
            or module_kind.__mro__ != (module_kind, ().__class__.__base__)
            or native_type(sys_module.__dict__.get("_getframe")) is not [].append.__class__
            or sys_module.__dict__["_getframe"].__self__ is not sys_module
            or native_type(sys_module.__dict__.get("modules")) is not {}.__class__
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        binding_module = sys.modules.get("trader.admin.ctl.paper_clock_binding")
        store_module = sys.modules.get("trader.store.runtime")
        if type(binding_module) is not ModuleType or type(store_module) is not ModuleType:
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        binding_home, store_home = vars(binding_module), vars(store_module)
        declaration = binding_home.get("_PAPER_SERVICE_BRIDGE_ORIGINALS")
        if type(declaration) is not store_home.get(
            "_PaperServiceProviderDeclaration"
        ) or not isinstance(declaration, tuple):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        if tuple.__len__(declaration) != len(
            ("tag", "home", "name", "image", "definitions", "operations", "checker")
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        canonical = store_home.get("_PAPER_SERVICE_PROVIDER_CANONICAL")
        if native_type(canonical) is not (lambda: None).__class__:
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        canonical(declaration)
        definitions, rows, checker_role = (
            tuple.__getitem__(declaration, index) for index in (4, 5, 6)
        )
        if (
            type(definitions) is not tuple
            or type(rows) is not tuple
            or any(type(row) is not tuple or len(row) != len(("name", "role")) for row in rows)
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        for role in (checker_role, *definitions, *(row[1] for row in rows)):
            if type(role) is not tuple or len(role) != len(
                ("fn", "code", "home", "cells", "values")
            ):
                raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
            fn, code, home, cells, values = role
            if (
                type(fn) is not FunctionType
                or fn.__code__ is not code
                or fn.__globals__ is not home
                or fn.__closure__ is not cells
                or type(values) is not tuple
                or len(fn.__closure__ or ()) != len(values)
                or any(
                    cell.cell_contents is not value
                    for cell, value in zip(fn.__closure__ or (), values, strict=True)
                )
            ):
                raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        checker = checker_role[0]
        retained_checker: FunctionType = checker
        if (
            type(checker) is not FunctionType
            or store_home.get("_PAPER_SERVICE_PROVIDER_CANONICAL") is not checker
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        retained_checker(declaration)
        require_bridge = next(role[0] for name, role in rows if name == "require")
        operations = require_bridge(declaration)
        core_guard = operations.constructor.__globals__["_native_inputs_core_current"]
        state: NativePaperInputState
        _service, state, entry_current = core_guard(self)
        entry_current(state)
        parts = state.parts
        _context(parts)


class _Operating:
    def __init__(self, parts: NativePaperInputParts) -> None:
        self.parts = parts

    def operating(self) -> OperatingFacts | None:
        native_type = ().__class__.__class__
        sys_module = (lambda: None).__globals__.get("sys")
        module_kind = native_type(sys_module)
        if (
            native_type(module_kind) is not native_type
            or module_kind.__name__ != "module"
            or module_kind.__flags__ & (1 << 9)
            or not module_kind.__flags__ & (1 << 8)
            or module_kind.__mro__ != (module_kind, ().__class__.__base__)
            or native_type(sys_module.__dict__.get("_getframe")) is not [].append.__class__
            or sys_module.__dict__["_getframe"].__self__ is not sys_module
            or native_type(sys_module.__dict__.get("modules")) is not {}.__class__
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        binding_module = sys.modules.get("trader.admin.ctl.paper_clock_binding")
        store_module = sys.modules.get("trader.store.runtime")
        if type(binding_module) is not ModuleType or type(store_module) is not ModuleType:
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        binding_home, store_home = vars(binding_module), vars(store_module)
        declaration = binding_home.get("_PAPER_SERVICE_BRIDGE_ORIGINALS")
        if type(declaration) is not store_home.get(
            "_PaperServiceProviderDeclaration"
        ) or not isinstance(declaration, tuple):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        if tuple.__len__(declaration) != len(
            ("tag", "home", "name", "image", "definitions", "operations", "checker")
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        canonical = store_home.get("_PAPER_SERVICE_PROVIDER_CANONICAL")
        if native_type(canonical) is not (lambda: None).__class__:
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        canonical(declaration)
        definitions, rows, checker_role = (
            tuple.__getitem__(declaration, index) for index in (4, 5, 6)
        )
        if (
            type(definitions) is not tuple
            or type(rows) is not tuple
            or any(type(row) is not tuple or len(row) != len(("name", "role")) for row in rows)
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        for role in (checker_role, *definitions, *(row[1] for row in rows)):
            if type(role) is not tuple or len(role) != len(
                ("fn", "code", "home", "cells", "values")
            ):
                raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
            fn, code, home, cells, values = role
            if (
                type(fn) is not FunctionType
                or fn.__code__ is not code
                or fn.__globals__ is not home
                or fn.__closure__ is not cells
                or type(values) is not tuple
                or len(fn.__closure__ or ()) != len(values)
                or any(
                    cell.cell_contents is not value
                    for cell, value in zip(fn.__closure__ or (), values, strict=True)
                )
            ):
                raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        checker = checker_role[0]
        retained_checker: FunctionType = checker
        if (
            type(checker) is not FunctionType
            or store_home.get("_PAPER_SERVICE_PROVIDER_CANONICAL") is not checker
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        retained_checker(declaration)
        require_bridge = next(role[0] for name, role in rows if name == "require")
        operations = require_bridge(declaration)
        core_guard = operations.constructor.__globals__["_native_inputs_core_current"]
        state: NativePaperInputState
        _service, state, entry_current = core_guard(self)
        entry_current(state)
        parts = state.parts
        _source, origin, funding, _methods = _financial_owner(parts)
        if funding is not state.funding:
            raise CollectorUnavailable("PAPER_INPUTS_ORIGINAL_FUNDING_OWNER_REQUIRED")
        store = _runtime_call(parts.runtime, "require_configuration_store")
        original, code, home = _NATIVE_OPERATING_STORE_HEALTH_DEFINITION
        if (
            original.__code__ is not code
            or original.__globals__ is not home
            or vars(ExecutionStoreRuntime).get("health_snapshot") is not original
        ):
            raise CollectorUnavailable("PAPER_INPUTS_ORIGINAL_STORE_HEALTH_REQUIRED")
        snapshot = original(store)
        metadata = vars(paper_runtime)["_NATIVE_PAPER_PREPARATION_METADATA"]
        _RuntimeMetadata.check(metadata)
        raw = metadata.storage.__get__(parts.runtime, metadata.runtime.cls)
        if (
            snapshot is None
            or snapshot[0] is not parts.clock
            or snapshot[1] is not origin.core
            or snapshot[3] is not raw.get("_writer")
            or snapshot[4] is None
        ):
            return None
        now = RepositoryClock(state.repository).now_utc_ns()
        return (
            None
            if now is None
            else OperatingFacts(
                as_of_utc_ns=now,
                ai_available=None,
                db_ok=_known((snapshot[2][0], snapshot[4][0])),
                audit_ok=_known((snapshot[2][1], snapshot[4][1])),
                malformed_ai_response=None,
            )
        )

    def global_quality(self) -> GlobalQuality:
        native_type = ().__class__.__class__
        sys_module = (lambda: None).__globals__.get("sys")
        module_kind = native_type(sys_module)
        if (
            native_type(module_kind) is not native_type
            or module_kind.__name__ != "module"
            or module_kind.__flags__ & (1 << 9)
            or not module_kind.__flags__ & (1 << 8)
            or module_kind.__mro__ != (module_kind, ().__class__.__base__)
            or native_type(sys_module.__dict__.get("_getframe")) is not [].append.__class__
            or sys_module.__dict__["_getframe"].__self__ is not sys_module
            or native_type(sys_module.__dict__.get("modules")) is not {}.__class__
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        binding_module = sys.modules.get("trader.admin.ctl.paper_clock_binding")
        store_module = sys.modules.get("trader.store.runtime")
        if type(binding_module) is not ModuleType or type(store_module) is not ModuleType:
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        binding_home, store_home = vars(binding_module), vars(store_module)
        declaration = binding_home.get("_PAPER_SERVICE_BRIDGE_ORIGINALS")
        if type(declaration) is not store_home.get(
            "_PaperServiceProviderDeclaration"
        ) or not isinstance(declaration, tuple):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        if tuple.__len__(declaration) != len(
            ("tag", "home", "name", "image", "definitions", "operations", "checker")
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        canonical = store_home.get("_PAPER_SERVICE_PROVIDER_CANONICAL")
        if native_type(canonical) is not (lambda: None).__class__:
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        canonical(declaration)
        definitions, rows, checker_role = (
            tuple.__getitem__(declaration, index) for index in (4, 5, 6)
        )
        if (
            type(definitions) is not tuple
            or type(rows) is not tuple
            or any(type(row) is not tuple or len(row) != len(("name", "role")) for row in rows)
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        for role in (checker_role, *definitions, *(row[1] for row in rows)):
            if type(role) is not tuple or len(role) != len(
                ("fn", "code", "home", "cells", "values")
            ):
                raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
            fn, code, home, cells, values = role
            if (
                type(fn) is not FunctionType
                or fn.__code__ is not code
                or fn.__globals__ is not home
                or fn.__closure__ is not cells
                or type(values) is not tuple
                or len(fn.__closure__ or ()) != len(values)
                or any(
                    cell.cell_contents is not value
                    for cell, value in zip(fn.__closure__ or (), values, strict=True)
                )
            ):
                raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        checker = checker_role[0]
        retained_checker: FunctionType = checker
        if (
            type(checker) is not FunctionType
            or store_home.get("_PAPER_SERVICE_PROVIDER_CANONICAL") is not checker
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        retained_checker(declaration)
        require_bridge = next(role[0] for name, role in rows if name == "require")
        operations = require_bridge(declaration)
        core_guard = operations.constructor.__globals__["_native_inputs_core_current"]
        state: NativePaperInputState
        _service, state, entry_current = core_guard(self)
        entry_current(state)
        parts = state.parts
        context = _context(parts)
        verdict = context.source["_hub"].view.global_verdict()
        return GlobalQuality.of(verdict, as_of_utc_ns=_moment(parts, verdict.as_of_mono_ns))


class _Ceilings:
    def __init__(self, parts: NativePaperInputParts) -> None:
        self.parts = parts

    def ceilings(self) -> CeilingView:
        _context(self.parts)
        return self.parts.policy.ceilings

    def guard_snapshot(self, _canary: object, _other: object) -> NoReturn:
        raise GuardUnavailable("native PAPER guard is the original collector's same-cut GR1")


_ORIGINAL_READ = vars(RiskCollector)["_read"]
_ORIGINAL_COLLECT = vars(RiskCollector)["_collect"]


class _RefreshingCollector(RiskCollector):
    async def _capture_native_paper(
        self, book: RiskBook, expected: AdmissionStamp
    ) -> PaperNativeProjection | None:
        native_type = ().__class__.__class__
        sys_module = (lambda: None).__globals__.get("sys")
        module_kind = native_type(sys_module)
        if (
            native_type(module_kind) is not native_type
            or module_kind.__name__ != "module"
            or module_kind.__flags__ & (1 << 9)
            or not module_kind.__flags__ & (1 << 8)
            or module_kind.__mro__ != (module_kind, ().__class__.__base__)
            or native_type(sys_module.__dict__.get("_getframe")) is not [].append.__class__
            or sys_module.__dict__["_getframe"].__self__ is not sys_module
            or native_type(sys_module.__dict__.get("modules")) is not {}.__class__
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        binding_module = sys.modules.get("trader.admin.ctl.paper_clock_binding")
        store_module = sys.modules.get("trader.store.runtime")
        if type(binding_module) is not ModuleType or type(store_module) is not ModuleType:
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        binding_home, store_home = vars(binding_module), vars(store_module)
        declaration = binding_home.get("_PAPER_SERVICE_BRIDGE_ORIGINALS")
        if type(declaration) is not store_home.get(
            "_PaperServiceProviderDeclaration"
        ) or not isinstance(declaration, tuple):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        if tuple.__len__(declaration) != len(
            ("tag", "home", "name", "image", "definitions", "operations", "checker")
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        canonical = store_home.get("_PAPER_SERVICE_PROVIDER_CANONICAL")
        if native_type(canonical) is not (lambda: None).__class__:
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        canonical(declaration)
        definitions, rows, checker_role = (
            tuple.__getitem__(declaration, index) for index in (4, 5, 6)
        )
        if (
            type(definitions) is not tuple
            or type(rows) is not tuple
            or any(type(row) is not tuple or len(row) != len(("name", "role")) for row in rows)
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        for role in (checker_role, *definitions, *(row[1] for row in rows)):
            if type(role) is not tuple or len(role) != len(
                ("fn", "code", "home", "cells", "values")
            ):
                raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
            fn, code, home, cells, values = role
            if (
                type(fn) is not FunctionType
                or fn.__code__ is not code
                or fn.__globals__ is not home
                or fn.__closure__ is not cells
                or type(values) is not tuple
                or len(fn.__closure__ or ()) != len(values)
                or any(
                    cell.cell_contents is not value
                    for cell, value in zip(fn.__closure__ or (), values, strict=True)
                )
            ):
                raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        checker = checker_role[0]
        retained_checker: FunctionType = checker
        if (
            type(checker) is not FunctionType
            or store_home.get("_PAPER_SERVICE_PROVIDER_CANONICAL") is not checker
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        retained_checker(declaration)
        require_bridge = next(role[0] for name, role in rows if name == "require")
        operations = require_bridge(declaration)
        core_guard = operations.constructor.__globals__["_native_inputs_core_current"]
        state: NativePaperInputState
        _service, state, _entry_current = core_guard(self)
        if book is not RiskBook.PAPER:
            return None
        repository = state.repository
        source = await state.capture_source(repository, expected)
        for role in (checker_role, *definitions, *(row[1] for row in rows)):
            fn, code, home, cells, values = role
            if (
                fn.__code__ is not code
                or fn.__globals__ is not home
                or fn.__closure__ is not cells
                or type(values) is not tuple
                or len(fn.__closure__ or ()) != len(values)
                or any(
                    cell.cell_contents is not value
                    for cell, value in zip(fn.__closure__ or (), values, strict=True)
                )
            ):
                raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        retained_checker(declaration)
        require_bridge(declaration)
        _service, state, _entry_current = core_guard(self)
        state.require(state.repository is repository, "native PAPER collector owner changed")
        current = state.read_repository(repository, book)
        state.require(
            current is not None and current.stamp == expected,
            "native PAPER book moved during source capture",
        )
        projection = state.project_source(source)
        state.require(
            {row.venue_id for row in projection.accounts}
            <= set(object.__getattribute__(state.collector, "_venues")),
            "native PAPER source lacks configured venue read ports",
        )
        return projection

    async def _read(
        self,
        book: RiskBook,
        keys: tuple[InstrumentKey, ...],
        accounts: tuple[AccountState | PaperAccountState, ...],
    ) -> _Read:
        native_type = ().__class__.__class__
        sys_module = (lambda: None).__globals__.get("sys")
        module_kind = native_type(sys_module)
        if (
            native_type(module_kind) is not native_type
            or module_kind.__name__ != "module"
            or module_kind.__flags__ & (1 << 9)
            or not module_kind.__flags__ & (1 << 8)
            or module_kind.__mro__ != (module_kind, ().__class__.__base__)
            or native_type(sys_module.__dict__.get("_getframe")) is not [].append.__class__
            or sys_module.__dict__["_getframe"].__self__ is not sys_module
            or native_type(sys_module.__dict__.get("modules")) is not {}.__class__
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        binding_module = sys.modules.get("trader.admin.ctl.paper_clock_binding")
        store_module = sys.modules.get("trader.store.runtime")
        if type(binding_module) is not ModuleType or type(store_module) is not ModuleType:
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        binding_home, store_home = vars(binding_module), vars(store_module)
        declaration = binding_home.get("_PAPER_SERVICE_BRIDGE_ORIGINALS")
        if type(declaration) is not store_home.get(
            "_PaperServiceProviderDeclaration"
        ) or not isinstance(declaration, tuple):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        if tuple.__len__(declaration) != len(
            ("tag", "home", "name", "image", "definitions", "operations", "checker")
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        canonical = store_home.get("_PAPER_SERVICE_PROVIDER_CANONICAL")
        if native_type(canonical) is not (lambda: None).__class__:
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        canonical(declaration)
        definitions, rows, checker_role = (
            tuple.__getitem__(declaration, index) for index in (4, 5, 6)
        )
        if (
            type(definitions) is not tuple
            or type(rows) is not tuple
            or any(type(row) is not tuple or len(row) != len(("name", "role")) for row in rows)
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        for role in (checker_role, *definitions, *(row[1] for row in rows)):
            if type(role) is not tuple or len(role) != len(
                ("fn", "code", "home", "cells", "values")
            ):
                raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
            fn, code, home, cells, values = role
            if (
                type(fn) is not FunctionType
                or fn.__code__ is not code
                or fn.__globals__ is not home
                or fn.__closure__ is not cells
                or type(values) is not tuple
                or len(fn.__closure__ or ()) != len(values)
                or any(
                    cell.cell_contents is not value
                    for cell, value in zip(fn.__closure__ or (), values, strict=True)
                )
            ):
                raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        checker = checker_role[0]
        retained_checker: FunctionType = checker
        if (
            type(checker) is not FunctionType
            or store_home.get("_PAPER_SERVICE_PROVIDER_CANONICAL") is not checker
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        retained_checker(declaration)
        require_bridge = next(role[0] for name, role in rows if name == "require")
        operations = require_bridge(declaration)
        core_guard = operations.constructor.__globals__["_native_inputs_core_current"]
        state: NativePaperInputState
        _service, state, entry_current = core_guard(self)
        entry_current(state)
        ports = state.ports
        if book is not RiskBook.PAPER or any(
            type(account) is not PaperAccountState for account in accounts
        ):
            raise CollectorUnavailable("PAPER_INPUTS_COMPLETE_NATIVE_ACCOUNT_CUT_REQUIRED")
        account_token = state.accounts.set(cast("tuple[PaperAccountState, ...]", accounts))
        try:
            depth_token = state.depths.set(await ports.refresh(keys))
            try:
                entry_current(state)
                return cast("_Read", await state.original_read(self, book, keys, accounts))
            finally:
                state.depths.reset(depth_token)
        finally:
            state.accounts.reset(account_token)


class NativePaperInputs:
    """A PreviewSource facade whose retained scope covers the entire original collect."""

    def __init__(self, parts: NativePaperInputParts) -> None:
        _check_definition()
        if type(parts) is not NativePaperInputParts:
            raise CollectorUnavailable("PAPER_INPUTS_ORIGINAL_PARTS_REQUIRED")
        _context(parts)
        self.parts = parts
        self.loop = asyncio.get_running_loop()
        self._closed = False
        pending: dict[asyncio.Future[None], asyncio.Task[object]] = {}
        self._pending = MappingProxyType(pending)
        repository = cast(
            "NativePaperRiskRepository", _runtime_call(parts.runtime, "require_started_repository")
        )
        self.ports = _NativePorts(parts)
        instruments = OwnedInstruments(repository.market_source())
        brackets = SyntheticBrackets(instruments)
        clock = RepositoryClock(repository)
        bound = PaperLeverageBound(
            RiskBook.PAPER, guard=_Ceilings(parts), brackets=brackets, clock=clock
        )
        status = (
            LimitSetStatus.USER_SET
            if any(parts.settings.versions.get(key, 0) != 0 for key in LIMIT_KEYS)
            else LimitSetStatus.REGISTRY_DEFAULT
        )
        configured = repository.paper_configuration(RiskBook.PAPER)
        if type(configured) is not NativePaperConfigurationOwner:
            raise CollectorUnavailable("PAPER_INPUTS_CURRENT_NATIVE_CONFIGURATION_REQUIRED")
        self.collector = _RefreshingCollector(
            repository,
            venues={
                VenueId.BINANCE: VenueSources(
                    account=self.ports,
                    instruments=instruments,
                    brackets=brackets,
                    fees=configured,
                    candles=self.ports,
                    depth=self.ports,
                    sessions=self.ports,
                    quotes=self.ports,
                    funding=self.ports,
                    status=self.ports,
                )
            },
            operating=_Operating(parts),
            clock=clock,
            terms=policy_terms_from_settings(parts.settings),
            offline_limits=RiskLimitSet.from_values(parts.settings.values, status=status),
            guards=GuardSources(virtual_leverage={RiskBook.PAPER: bound}),
            stage_a=parts.market.collect_stage_a,
        )
        source, _origin, funding, funding_methods = _financial_owner(parts)
        native_kind = type(repository)
        self._construction = NativePaperInputState(
            parts,
            repository,
            self.collector,
            self.ports,
            object.__getattribute__(self.collector, "_operating"),
            pending,
            self.loop,
            [False],
            source,
            funding,
            funding_methods,
            vars(native_kind)["capture_source_async"],
            vars(native_kind)["read"],
            native_paper_projection,
            _ORIGINAL_COLLECT.__globals__["_require"],
            _ORIGINAL_READ,
            _ORIGINAL_COLLECT,
            self.ports.accounts,
            self.ports.depths,
        )
        self.risk = RiskEngine(repository, self, release_sha256=risk_release_sha256())

    async def collect(self, intent: TradeIntent, expected: AdmissionStamp) -> PreviewPacket:
        native_type = ().__class__.__class__
        sys_module = (lambda: None).__globals__.get("sys")
        module_kind = native_type(sys_module)
        if (
            native_type(module_kind) is not native_type
            or module_kind.__name__ != "module"
            or module_kind.__flags__ & (1 << 9)
            or not module_kind.__flags__ & (1 << 8)
            or module_kind.__mro__ != (module_kind, ().__class__.__base__)
            or native_type(sys_module.__dict__.get("_getframe")) is not [].append.__class__
            or sys_module.__dict__["_getframe"].__self__ is not sys_module
            or native_type(sys_module.__dict__.get("modules")) is not {}.__class__
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        binding_module = sys.modules.get("trader.admin.ctl.paper_clock_binding")
        store_module = sys.modules.get("trader.store.runtime")
        if type(binding_module) is not ModuleType or type(store_module) is not ModuleType:
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        binding_home, store_home = vars(binding_module), vars(store_module)
        declaration = binding_home.get("_PAPER_SERVICE_BRIDGE_ORIGINALS")
        if type(declaration) is not store_home.get(
            "_PaperServiceProviderDeclaration"
        ) or not isinstance(declaration, tuple):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        if tuple.__len__(declaration) != len(
            ("tag", "home", "name", "image", "definitions", "operations", "checker")
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        canonical = store_home.get("_PAPER_SERVICE_PROVIDER_CANONICAL")
        if native_type(canonical) is not (lambda: None).__class__:
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        canonical(declaration)
        definitions, rows, checker_role = (
            tuple.__getitem__(declaration, index) for index in (4, 5, 6)
        )
        if (
            type(definitions) is not tuple
            or type(rows) is not tuple
            or any(type(row) is not tuple or len(row) != len(("name", "role")) for row in rows)
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        for role in (checker_role, *definitions, *(row[1] for row in rows)):
            if type(role) is not tuple or len(role) != len(
                ("fn", "code", "home", "cells", "values")
            ):
                raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
            fn, code, home, cells, values = role
            if (
                type(fn) is not FunctionType
                or fn.__code__ is not code
                or fn.__globals__ is not home
                or fn.__closure__ is not cells
                or type(values) is not tuple
                or len(fn.__closure__ or ()) != len(values)
                or any(
                    cell.cell_contents is not value
                    for cell, value in zip(fn.__closure__ or (), values, strict=True)
                )
            ):
                raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        checker = checker_role[0]
        retained_checker: FunctionType = checker
        if (
            type(checker) is not FunctionType
            or store_home.get("_PAPER_SERVICE_PROVIDER_CANONICAL") is not checker
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        retained_checker(declaration)
        require_bridge = next(role[0] for name, role in rows if name == "require")
        operations = require_bridge(declaration)
        core_guard = operations.constructor.__globals__["_native_inputs_core_current"]
        state: NativePaperInputState
        _service, state, _entry_current = core_guard(self)
        if state.closed[0] or asyncio.get_running_loop() is not state.loop:
            raise CollectorUnavailable("PAPER_INPUTS_LIFETIME_ENDED")
        caller = asyncio.current_task()
        if caller is None:
            raise CollectorUnavailable("PAPER_INPUTS_ACTUAL_COLLECT_TASK_REQUIRED")
        pending = state.pending
        scope: asyncio.Future[None] = state.loop.create_future()
        pending[scope] = caller
        try:
            return cast(
                "PreviewPacket",
                await state.original_collect(state.collector, intent, expected, offline_guard=None),
            )
        finally:
            pending.pop(scope)
            scope.set_result(None)

    async def quiesce(self) -> None:
        native_type = ().__class__.__class__
        sys_module = (lambda: None).__globals__.get("sys")
        module_kind = native_type(sys_module)
        if (
            native_type(module_kind) is not native_type
            or module_kind.__name__ != "module"
            or module_kind.__flags__ & (1 << 9)
            or not module_kind.__flags__ & (1 << 8)
            or module_kind.__mro__ != (module_kind, ().__class__.__base__)
            or native_type(sys_module.__dict__.get("_getframe")) is not [].append.__class__
            or sys_module.__dict__["_getframe"].__self__ is not sys_module
            or native_type(sys_module.__dict__.get("modules")) is not {}.__class__
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        binding_module = sys.modules.get("trader.admin.ctl.paper_clock_binding")
        store_module = sys.modules.get("trader.store.runtime")
        if type(binding_module) is not ModuleType or type(store_module) is not ModuleType:
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        binding_home, store_home = vars(binding_module), vars(store_module)
        declaration = binding_home.get("_PAPER_SERVICE_BRIDGE_ORIGINALS")
        if type(declaration) is not store_home.get(
            "_PaperServiceProviderDeclaration"
        ) or not isinstance(declaration, tuple):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        if tuple.__len__(declaration) != len(
            ("tag", "home", "name", "image", "definitions", "operations", "checker")
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        canonical = store_home.get("_PAPER_SERVICE_PROVIDER_CANONICAL")
        if native_type(canonical) is not (lambda: None).__class__:
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        canonical(declaration)
        definitions, rows, checker_role = (
            tuple.__getitem__(declaration, index) for index in (4, 5, 6)
        )
        if (
            type(definitions) is not tuple
            or type(rows) is not tuple
            or any(type(row) is not tuple or len(row) != len(("name", "role")) for row in rows)
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        for role in (checker_role, *definitions, *(row[1] for row in rows)):
            if type(role) is not tuple or len(role) != len(
                ("fn", "code", "home", "cells", "values")
            ):
                raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
            fn, code, home, cells, values = role
            if (
                type(fn) is not FunctionType
                or fn.__code__ is not code
                or fn.__globals__ is not home
                or fn.__closure__ is not cells
                or type(values) is not tuple
                or len(fn.__closure__ or ()) != len(values)
                or any(
                    cell.cell_contents is not value
                    for cell, value in zip(fn.__closure__ or (), values, strict=True)
                )
            ):
                raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        checker = checker_role[0]
        retained_checker: FunctionType = checker
        if (
            type(checker) is not FunctionType
            or store_home.get("_PAPER_SERVICE_PROVIDER_CANONICAL") is not checker
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        retained_checker(declaration)
        require_bridge = next(role[0] for name, role in rows if name == "require")
        operations = require_bridge(declaration)
        core_guard = operations.constructor.__globals__["_native_inputs_core_current"]
        state: NativePaperInputState
        _service, state, _entry_current = core_guard(self)
        if asyncio.get_running_loop() is not state.loop:
            raise CollectorUnavailable("PAPER_INPUTS_LOOP_CHANGED")
        state.closed[0] = True
        object.__getattribute__(self, "__dict__")["_closed"] = True
        caller = asyncio.current_task()
        pending = state.pending
        if caller in pending.values():
            raise CollectorUnavailable("PAPER_INPUTS_CANNOT_DRAIN_OWN_COLLECT_SCOPE")
        while pending:
            await asyncio.shield(asyncio.gather(*pending))
        # Funding is the existing Source owner's loan, never disposed by this borrower.


def construct_native_paper_inputs(parts: NativePaperInputParts) -> NativePaperInputs:
    _check_definition()
    if type(parts) is not NativePaperInputParts:
        raise CollectorUnavailable("PAPER_INPUTS_ORIGINAL_PARTS_REQUIRED")
    return NativePaperInputs(parts)


def require_native_paper_inputs(owner: NativePaperInputs, runtime: object, quotes: object) -> None:
    native_type = ().__class__.__class__
    sys_module = (lambda: None).__globals__.get("sys")
    module_kind = native_type(sys_module)
    if (
        native_type(module_kind) is not native_type
        or module_kind.__name__ != "module"
        or module_kind.__flags__ & (1 << 9)
        or not module_kind.__flags__ & (1 << 8)
        or module_kind.__mro__ != (module_kind, ().__class__.__base__)
        or native_type(sys_module.__dict__.get("_getframe")) is not [].append.__class__
        or sys_module.__dict__["_getframe"].__self__ is not sys_module
        or native_type(sys_module.__dict__.get("modules")) is not {}.__class__
    ):
        raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
    binding_module = sys.modules.get("trader.admin.ctl.paper_clock_binding")
    store_module = sys.modules.get("trader.store.runtime")
    if type(binding_module) is not ModuleType or type(store_module) is not ModuleType:
        raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
    binding_home, store_home = vars(binding_module), vars(store_module)
    declaration = binding_home.get("_PAPER_SERVICE_BRIDGE_ORIGINALS")
    if type(declaration) is not store_home.get(
        "_PaperServiceProviderDeclaration"
    ) or not isinstance(declaration, tuple):
        raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
    if tuple.__len__(declaration) != len(
        ("tag", "home", "name", "image", "definitions", "operations", "checker")
    ):
        raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
    definitions, rows, checker_role = (tuple.__getitem__(declaration, index) for index in (4, 5, 6))
    if (
        type(definitions) is not tuple
        or type(rows) is not tuple
        or any(type(row) is not tuple or len(row) != len(("name", "role")) for row in rows)
    ):
        raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
    for role in (checker_role, *definitions, *(row[1] for row in rows)):
        if type(role) is not tuple or len(role) != len(("fn", "code", "home", "cells", "values")):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        fn, code, home, cells, values = role
        if (
            type(fn) is not FunctionType
            or fn.__code__ is not code
            or fn.__globals__ is not home
            or fn.__closure__ is not cells
            or len(fn.__closure__ or ()) != len(values)
            or any(
                cell.cell_contents is not value
                for cell, value in zip(fn.__closure__ or (), values, strict=True)
            )
        ):
            raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
    checker = checker_role[0]
    retained_checker: FunctionType = checker
    if (
        type(checker) is not FunctionType
        or store_home.get("_PAPER_SERVICE_PROVIDER_CANONICAL") is not checker
    ):
        raise CollectorUnavailable("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
    retained_checker(declaration)
    require_bridge = next(role[0] for name, role in rows if name == "require")
    operations = require_bridge(declaration)
    core_guard = operations.constructor.__globals__["_native_inputs_core_current"]
    state: NativePaperInputState
    _service, state, _entry_current = core_guard(owner)
    if state.parts.runtime is not runtime or state.parts.quotes is not quotes:
        raise CollectorUnavailable("PAPER_INPUTS_SAME_SERVICE_OWNER_REQUIRED")


def _complete_inputs_definition() -> Callable[[], None]:
    """Finite defining metadata of these new callbacks, never an authority registry."""
    namespace = globals()
    classes = (
        NativePaperInputParts,
        NativePaperInputState,
        _NativePorts,
        _Operating,
        _Ceilings,
        _RefreshingCollector,
        NativePaperInputs,
    )
    class_bindings = tuple((kind.__name__, kind) for kind in classes)
    layouts = tuple((kind, kind.__mro__, tuple(vars(kind).items())) for kind in classes)
    functions = tuple(
        (name, fn)
        for name, fn in tuple(namespace.items())
        if type(fn) is FunctionType
        and (fn.__globals__ is namespace or name in ("_ORIGINAL_READ", "_ORIGINAL_COLLECT"))
    )
    roles = tuple(
        (
            fn,
            fn.__code__,
            fn.__globals__,
            fn.__closure__,
            tuple(cell.cell_contents for cell in fn.__closure__ or ()),
            fn.__defaults__,
            fn.__kwdefaults__,
        )
        for fn in (
            *(fn for _, fn in functions),
            *(fn for kind in classes for fn in vars(kind).values() if type(fn) is FunctionType),
        )
    )

    def current() -> None:
        if (
            namespace.get("_check_definition") is not current
            or any(namespace.get(name) is not fn for name, fn in functions)
            or any(namespace.get(name) is not kind for name, kind in class_bindings)
            or any(
                kind.__mro__ != mro
                or len(vars(kind)) != len(slots)
                or any(vars(kind).get(name) is not value for name, value in slots)
                for kind, mro, slots in layouts
            )
            or any(
                fn.__code__ is not code
                or fn.__globals__ is not home
                or fn.__closure__ is not cells
                or fn.__defaults__ is not defaults
                or fn.__kwdefaults__ is not keywords
                or type(values) is not tuple
                or len(fn.__closure__ or ()) != len(values)
                or any(
                    cell.cell_contents is not value
                    for cell, value in zip(fn.__closure__ or (), values, strict=True)
                )
                for fn, code, home, cells, values, defaults, keywords in roles
            )
        ):
            raise CollectorUnavailable("PAPER_INPUTS_ORIGINAL_DEFINITION_REQUIRED")

    return current


_check_definition = _complete_inputs_definition()
