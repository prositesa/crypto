"""Retained original paper.db worker lifetime, independent of LIVE/vault custody.

This owner does not manufacture policy, financial data, S9 restoration or entry
ports. Its caller supplies the actual existing PaperRepository and native Clock
configuration; unknown/late publication stays held until physical retirement.
"""

from __future__ import annotations

import asyncio
import sys
import weakref
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from threading import Event, Thread
from types import FunctionType, MethodType
from typing import TYPE_CHECKING, cast

from trader.config.keys import EXEC_REPORT_WAIT_MS, PHASE_5_JOURNAL_KEYS
from trader.config.settings import Settings
from trader.risk.clock_source import OwnedClockConfig
from trader.risk.native_paper import (
    _NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION,
    NativePaperBackend,
    NativePaperPublicationCalculation,
    NativePaperRiskRepository,
    NativePaperWork,
    NativePaperWorkKind,
    PaperDecisionCalculation,
    PaperEntryCalculation,
    PaperExpiryCalculation,
    PaperJournalCalculation,
    PaperObservedCalculation,
    PaperStateCalculation,
    PaperSystemCalculation,
    _check_native_paper_journal,
    _check_native_paper_system,
    _issue_native_paper_publisher,
    _require_native_paper_system_execution,
)
from trader.risk.paper_config import NativePaperConfigurationResult, NativePaperConfigurationWork
from trader.risk.paper_prepared import (
    _declare_native_paper_preparation_runtime,
    _RuntimeMetadata,
    _surface,
)
from trader.store.repos.paper import _NATIVE_FLAT_PORTS_CANONICAL, PaperRepository
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.power.boot import read_boot_id, valid_boot_id
from trader.sys.service.retained_job import RetainedJob
from trader_domain.paper_financial import PaperFinancialPolicy, PaperFinancialSource
from trader_domain.risk_inputs import NativePaperSourceV2

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.admin.ctl.market_source import BinanceMarketSource
    from trader.store.writer_thread import WriterThread
    from trader.sys.service.paper_clock import NativePaperClockBundle
    from trader.sys.service.paper_configuration import NativePaperConfiguration
    from trader.sys.service.paper_protection import NativePaperProtection
    from trader_domain.clock import Clock
    from trader_domain.risk_state import RiskState


_STORE_OPEN_PAPER = ExecutionStoreRuntime.open_paper_repository


@dataclass(frozen=True, slots=True, weakref_slot=True)
class _StorePaperOrigin:
    store: ExecutionStoreRuntime
    paper: PaperRepository
    writer: WriterThread
    clock: Clock
    collector: MethodType


@dataclass(frozen=True, slots=True)
class _StoreOpenRequest:
    store: ExecutionStoreRuntime
    policy: PaperFinancialPolicy
    source: PaperFinancialSource
    clock: Clock


def _complete_store_collector_origin(
    require_original: Callable[[NativePaperRuntime], ExecutionStoreRuntime],
) -> Callable[[NativePaperRuntime, FunctionType], ExecutionStoreRuntime]:
    native_type, native_method, native_tuple = type, MethodType, tuple
    native_storage = object.__getattribute__
    native_len, native_error = len, RuntimeError

    def collector_original(
        runtime: NativePaperRuntime, selector: FunctionType
    ) -> ExecutionStoreRuntime:
        store = require_original(runtime)
        retained_store: ExecutionStoreRuntime = store
        origin: _StorePaperOrigin | None = native_storage(runtime, "_store_paper_origin")
        if origin is None:
            raise native_error("PAPER_RUNTIME_ORIGINAL_STORE_RESULT_REQUIRED")
        carrier = origin.collector
        if native_type(carrier) is not native_method or carrier.__class__ is not MethodType:
            raise native_error("PAPER_RUNTIME_ORIGINAL_STORE_COLLECTOR_REQUIRED")
        raw = carrier.__self__
        if (
            (native_type(raw) is not native_tuple or raw.__class__ is not tuple)
            or native_len(raw) != native_len(("store", "paper", "role", "declaration"))
            or raw[0] is not store
            or raw[1] is not origin.paper
            or carrier.__func__ is not selector
            or (native_type(raw[2]) is not native_tuple or raw[2].__class__ is not tuple)
            or native_len(raw[2])
            != native_len(("fn", "code", "home", "cells", "values", "defaults", "keywords"))
            or raw[2][0] is not selector
        ):
            raise native_error("PAPER_RUNTIME_ORIGINAL_STORE_COLLECTOR_REQUIRED")
        return retained_store

    return collector_original


def _make_store_paper_origin() -> tuple[
    Callable[[NativePaperRuntime], PaperRepository],
    Callable[[NativePaperRuntime], ExecutionStoreRuntime],
    Callable[[NativePaperRuntime, FunctionType], ExecutionStoreRuntime],
]:
    """Closed actual constructor result registry, never a caller-supplied receipt."""
    native_type, native_method, native_tuple = type, MethodType, tuple
    native_storage = object.__getattribute__
    native_ref = weakref.ref
    native_len, native_any, native_zip, native_error = len, any, zip, RuntimeError
    constructor = _STORE_OPEN_PAPER
    constructor_role = (
        constructor,
        constructor.__code__,
        constructor.__globals__,
        constructor.__closure__,
        tuple(cell.cell_contents for cell in constructor.__closure__ or ()),
        constructor.__defaults__,
        constructor.__kwdefaults__,
        tuple((constructor.__kwdefaults__ or {}).items()),
    )
    resolver = _require_native_paper_system_execution
    resolver_token = _NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION
    resolver_code, resolver_scope = resolver.__code__, resolver.__globals__
    resolver_closure = resolver.__closure__
    resolver_cells = tuple(cell.cell_contents for cell in resolver_closure or ())
    resolver_defaults, resolver_kwdefaults = resolver.__defaults__, resolver.__kwdefaults__
    issued: weakref.WeakKeyDictionary[
        NativePaperRuntime,
        tuple[weakref.ReferenceType[_StorePaperOrigin], weakref.ReferenceType[MethodType]],
    ] = weakref.WeakKeyDictionary()

    def open_original(runtime: NativePaperRuntime) -> PaperRepository:
        if native_type(runtime) is not NativePaperRuntime or issued.get(runtime) is not None:
            raise native_error("PAPER_RUNTIME_STORE_OPEN_ALREADY_ISSUED")
        store = runtime._store  # noqa: SLF001 -- Closed owner/actual constructor result registry.
        request = runtime._store_request  # noqa: SLF001
        if (
            store is None
            or native_type(store) is not ExecutionStoreRuntime
            or runtime._closed  # noqa: SLF001
            or request is None
            or native_type(request) is not _StoreOpenRequest
            or request.store is not store
            or request.clock is not runtime._clock  # noqa: SLF001
            or request.policy is not runtime._open_policy  # noqa: SLF001
            or request.source is not runtime._open_source  # noqa: SLF001
            or store.clock is not runtime._clock  # noqa: SLF001
            or ExecutionStoreRuntime.open_paper_repository is not _STORE_OPEN_PAPER
        ):
            raise native_error("PAPER_RUNTIME_ORIGINAL_STORE_OPEN_REQUIRED")
        fn, code, home, cells, values, defaults, keywords, items = constructor_role
        if (
            fn is not constructor
            or _STORE_OPEN_PAPER is not constructor
            or constructor.__code__ is not code
            or constructor.__globals__ is not home
            or constructor.__closure__ is not cells
            or constructor.__defaults__ is not defaults
            or constructor.__kwdefaults__ is not keywords
            or native_len(constructor.__closure__ or ()) != native_len(values)
            or native_any(
                cell.cell_contents is not value
                for cell, value in native_zip(constructor.__closure__ or (), values, strict=True)
            )
            or native_len(constructor.__kwdefaults__ or {}) != native_len(items)
            or native_any(
                (constructor.__kwdefaults__ or {}).get(key) is not value for key, value in items
            )
        ):
            raise native_error("PAPER_RUNTIME_ORIGINAL_STORE_OPEN_REQUIRED")
        paper: PaperRepository = constructor(
            store,
            financial_policy=request.policy,
            financial_source=request.source,
        )
        held: PaperRepository = paper
        transport = native_storage(store, "__dict__").get("_paper_input_constructor_origin")
        if transport is None or (
            native_type(transport) is not native_method or transport.__class__ is not MethodType
        ):
            raise native_error("PAPER_RUNTIME_ORIGINAL_STORE_RESULT_REQUIRED")
        raw = transport.__self__
        if (
            (native_type(raw) is not native_tuple or raw.__class__ is not tuple)
            or native_len(raw) != native_len(("store", "paper", "role", "declaration"))
            or raw[0] is not store
            or raw[1] is not paper
        ):
            raise native_error("PAPER_RUNTIME_ORIGINAL_STORE_RESULT_REQUIRED")
        origin = _StorePaperOrigin(store, held, held.owner, runtime._clock, transport)  # noqa: SLF001
        runtime._store_paper_origin = origin  # noqa: SLF001
        issued[runtime] = (native_ref(origin), native_ref(transport))
        return held

    def require_original(runtime: NativePaperRuntime) -> ExecutionStoreRuntime:
        if (
            _require_native_paper_system_execution is not resolver
            or _NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION is not resolver_token
            or resolver.__code__ is not resolver_code
            or resolver.__globals__ is not resolver_scope
            or resolver.__closure__ is not resolver_closure
            or resolver.__defaults__ is not resolver_defaults
            or resolver.__kwdefaults__ is not resolver_kwdefaults
            or native_any(
                cell.cell_contents is not value
                for cell, value in native_zip(resolver_closure or (), resolver_cells, strict=True)
            )
        ):
            raise native_error("PAPER_PROTECTION_ORIGINAL_SOURCE_RESOLVER_CHANGED")
        witness = issued.get(runtime)
        origin = runtime._store_paper_origin  # noqa: SLF001
        if (
            witness is None
            or origin is None
            or witness[0]() is not origin
            or origin.collector is not witness[1]()
            or origin.store is not runtime._store  # noqa: SLF001
            or origin.paper is not runtime._paper  # noqa: SLF001
            or origin.paper is not runtime._opened_paper  # noqa: SLF001
            or origin.writer is not runtime._writer  # noqa: SLF001
            or origin.paper.owner is not origin.writer
            or origin.clock is not runtime._clock  # noqa: SLF001
            or origin.store.clock is not origin.clock
            or origin.writer.clock is not origin.clock
        ):
            raise native_error("PAPER_RUNTIME_ORIGINAL_STORE_RESULT_REQUIRED")
        return origin.store

    collector_original = _complete_store_collector_origin(require_original)

    return open_original, require_original, collector_original


_OPEN_FROM_STORE, _REQUIRE_STORE_ORIGIN, _COLLECTOR_STORE_ORIGIN = _make_store_paper_origin()


@dataclass(frozen=True, slots=True)
class _Outcome:
    """Physical callback result, including an unchanged original interrupt object."""

    value: object = None
    error: BaseException | None = None


def _make_native_query_boot() -> tuple[FunctionType, FunctionType, FunctionType]:
    """One constructor-owned kernel observation, never a caller boot argument."""
    reader, validator, module = read_boot_id, valid_boot_id, sys.modules[read_boot_id.__module__]
    reader_code, reader_scope = reader.__code__, reader.__globals__
    validator_code, validator_scope = validator.__code__, validator.__globals__
    shapes = tuple(
        (
            fn,
            fn.__defaults__,
            fn.__kwdefaults__,
            fn.__closure__,
            tuple(cell.cell_contents for cell in (fn.__closure__ or ())),
        )
        for fn in (reader, validator)
    )
    operands = tuple(
        (name, vars(module)[name])
        for name in (
            "BOOT_ID_PATH",
            "MAX_BOOT_ID_BYTES",
            "_BOOT_ID",
            "Path",
        )
    )
    path = vars(module)["BOOT_ID_PATH"]
    path_open = type(path).open
    open_code, open_scope = path_open.__code__, path_open.__globals__
    issued: weakref.WeakKeyDictionary[NativePaperRuntime, tuple[object, str]] = (
        weakref.WeakKeyDictionary()
    )
    stack = sys._getframe  # noqa: SLF001 -- Exact constructor-frame custody, no caller registration.

    def original() -> None:
        if (
            sys.modules.get("trader.sys.power.boot") is not module
            or vars(module).get("read_boot_id") is not reader
            or vars(module).get("valid_boot_id") is not validator
            or reader.__code__ is not reader_code
            or reader.__globals__ is not reader_scope
            or validator.__code__ is not validator_code
            or validator.__globals__ is not validator_scope
            or any(vars(module).get(name) is not value for name, value in operands)
            or str(path) != "/proc/sys/kernel/random/boot_id"
            or type(path).open is not path_open
            or path_open.__code__ is not open_code
            or path_open.__globals__ is not open_scope
        ):
            raise RuntimeError("PAPER_PRIMARY_QUERY_ORIGINAL_BOOT_PRODUCER_REQUIRED")
        for fn, defaults, keywords, closure, values in shapes:
            if (
                fn.__defaults__ is not defaults
                or fn.__kwdefaults__ is not keywords
                or fn.__closure__ is not closure
                or any(
                    cell.cell_contents is not value
                    for cell, value in zip(closure or (), values, strict=True)
                )
            ):
                raise RuntimeError("PAPER_PRIMARY_QUERY_ORIGINAL_BOOT_PRODUCER_REQUIRED")

    def issue(runtime: NativePaperRuntime) -> None:
        original()
        kind = _NATIVE_FLAT_RUNTIME_DECLARATION[0]
        constructor = dict(_NATIVE_FLAT_RUNTIME_DECLARATION[1])["__init__"]
        frame = stack(1)
        if (
            type(runtime) is not kind
            or runtime in issued
            or type(constructor) is not FunctionType
            or frame.f_code is not constructor.__code__
            or frame.f_globals is not constructor.__globals__
            or frame.f_locals.get("self") is not runtime
            or vars(kind).get("__init__") is not constructor
        ):
            raise RuntimeError("PAPER_PRIMARY_QUERY_ORIGINAL_BOOT_CONSTRUCTOR_REQUIRED")
        boot = validator(reader(path))
        issued[runtime] = (runtime._clock, boot)  # noqa: SLF001 -- Original constructor clock, before Source capture.

    def require(runtime: NativePaperRuntime) -> str:
        original()
        kind = _NATIVE_FLAT_RUNTIME_DECLARATION[0]
        if type(runtime) is not kind or runtime not in issued:
            raise RuntimeError("PAPER_PRIMARY_QUERY_UNISSUED_RUNTIME_BOOT")
        witness = issued[runtime]
        if runtime._clock is not witness[0]:  # noqa: SLF001 -- Same original constructor clock.
            raise RuntimeError("PAPER_PRIMARY_QUERY_ORIGINAL_BOOT_CLOCK_CHANGED")
        return validator(witness[1])

    return (
        cast("FunctionType", issue),
        cast("FunctionType", require),
        cast("FunctionType", original),
    )


_NATIVE_QUERY_BOOT_ROLES = _make_native_query_boot()
_ISSUE_NATIVE_QUERY_BOOT, _REQUIRE_NATIVE_QUERY_BOOT, _CHECK_NATIVE_QUERY_BOOT = (
    _NATIVE_QUERY_BOOT_ROLES
)


_DIAG_C5 = [0]  # DIAG

class NativePaperRuntime:
    """ONE original retained worker; successful observation is not S9 approval."""

    def __init__(
        self,
        settings: Settings,
        paper: PaperRepository | ExecutionStoreRuntime,
        clock_config: OwnedClockConfig,
        *,
        financial_policy: PaperFinancialPolicy | None = None,
        financial_source: PaperFinancialSource | None = None,
    ) -> None:
        if (
            type(settings) is not Settings
            or type(paper) not in (PaperRepository, ExecutionStoreRuntime)
            or type(clock_config) is not OwnedClockConfig
        ):
            raise TypeError("PAPER_RUNTIME_ORIGINAL_OWNERS_REQUIRED")
        self._store: ExecutionStoreRuntime | None = None
        self._paper: PaperRepository | None
        self._writer: WriterThread | None
        self._paper_origin: tuple[PaperRepository, WriterThread] | None = None
        self._opened_paper: PaperRepository | None = None
        self._store_paper_origin: _StorePaperOrigin | None = None
        self._store_request: _StoreOpenRequest | None = None
        self._configuration_load: NativePaperConfiguration | None = None
        if isinstance(paper, ExecutionStoreRuntime):
            if (
                type(financial_policy) is not PaperFinancialPolicy
                or financial_source is None
                or clock_config.clock is not paper.clock
                or ExecutionStoreRuntime.open_paper_repository is not _STORE_OPEN_PAPER
            ):
                raise TypeError("PAPER_RUNTIME_ORIGINAL_STORE_OPEN_REQUIRED")
            self._store, self._paper, self._writer = paper, None, None
            self._clock = paper.clock
            self._store_request = _StoreOpenRequest(
                paper, financial_policy, financial_source, self._clock
            )
        else:
            if (
                clock_config.clock is not paper.owner.clock
                or financial_policy is not None
                or financial_source is not None
            ):
                raise TypeError("PAPER_RUNTIME_ORIGINAL_OWNERS_REQUIRED")
            self._paper, self._writer, self._clock = paper, paper.owner, paper.owner.clock
            self._paper_origin = (paper, paper.owner)
        self._open_policy, self._open_source = financial_policy, financial_source
        reads = tuple(
            key for key in PHASE_5_JOURNAL_KEYS if key.name == "exec.journal.db_timeout_ms"
        )
        if len(reads) != 1:
            raise ValueError("PAPER_RUNTIME_REGISTERED_READ_WAIT_REQUIRED")
        read_wait, report_wait = settings.get(reads[0]), settings.get(EXEC_REPORT_WAIT_MS)
        if (
            type(read_wait) is not int
            or read_wait <= 0
            or type(report_wait) is not int
            or report_wait <= 0
        ):
            raise ValueError("PAPER_RUNTIME_REGISTERED_WAITS_REQUIRED")
        self._settings, self._values, self._versions = settings, settings.values, settings.versions
        self._clock_config = clock_config
        self._read_wait, self._report_wait = read_wait, report_wait
        _RuntimeMetadata.check(_NATIVE_PAPER_PREPARATION_METADATA)
        _ISSUE_NATIVE_QUERY_BOOT(self)
        self._loop = asyncio.get_running_loop()
        self._job: RetainedJob[object] = RetainedJob(
            self._clock, wait_ms=max(read_wait, report_wait)
        )
        self._backend: NativePaperBackend | None = None
        self.repository: NativePaperRiskRepository | None = None
        self._startup_result: NativePaperRiskRepository | None = None
        self._protection: object | None = None
        self._closed, self._retired = False, False
        self._starting = False
        self._start_lock = asyncio.Lock()
        self._retirement: asyncio.Task[None] | None = None
        self._failure: BaseException | None = None
        self._timer: asyncio.TimerHandle | None = self._loop.call_later(1.0, self._retain)

    def native_primary_boot(self) -> str:
        _RuntimeMetadata.check(_NATIVE_PAPER_PREPARATION_METADATA)
        NativePaperRuntime.require_current_metadata(self)
        return cast("str", _REQUIRE_NATIVE_QUERY_BOOT(self))

    async def _retire_primary_failure(self) -> None:
        self._revoke_exposure()
        await asyncio.shield(self._begin_retirement())

    def _primary_physical_reaped(self) -> bool:
        return (
            self._retired
            and self._job.physical_reaped
            and not (
                self.repository is not None and self.repository._works  # noqa: SLF001 -- Original Runtime owns physical retirement observation.
            )
        )

    def _retain(self) -> None:
        # Loop custody only: never retry work, alter a deadline, close a borrowed
        # Writer or turn uncertainty into successful retirement. Loop shutdown
        # is not proof that the native work or its resources retired.
        self._timer = None
        if (
            not self._retired
            or self._failure is not None
            or (
                self.repository is not None
                and (self.repository._works or self.repository.pending_configuration_work())  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
            )
        ):
            self._timer = self._loop.call_later(1.0, self._retain)

    def require_current_metadata(self) -> None:
        """Thread-safe original lifetime DATA; no Writer wait or readiness grant."""
        origin = self._paper_origin
        if (
            self._closed
            or (
                origin is not None
                and (
                    self._paper is not origin[0]
                    or self._writer is not origin[1]
                    or origin[0].owner is not origin[1]
                    or origin[1].closed
                    or origin[1].clock is not self._clock
                )
            )
            or (
                origin is None
                and (
                    type(self._store) is not ExecutionStoreRuntime
                    or self._store.clock is not self._clock
                    or self._backend is not None
                    or self.repository is not None
                )
            )
            or (self.repository is not None and self.repository._closed)  # noqa: SLF001 -- One original constructor/work observation and actual retirement boundary.
            or self._settings.values is not self._values
            or self._settings.versions is not self._versions
        ):
            raise RuntimeError("PAPER_RUNTIME_LIFETIME_CHANGED")
        backend = self._backend
        if origin is not None and self._store_paper_origin is not None:
            _REQUIRE_STORE_ORIGIN(self)
        if backend is not None:
            backend.check_metadata()

    def bind_native_protection(
        self, *, clock_bundle: NativePaperClockBundle, market: BinanceMarketSource
    ) -> NativePaperProtection:
        self._current()
        if self._protection is not None:
            raise RuntimeError("PAPER_PROTECTION_ONCE_RUNTIME_BINDING_REQUIRED")
        source, methods = self._native_protection_source()
        self._protection = methods["construct_protection"](source, self, clock_bundle, market)
        return self.require_native_protection()

    def require_native_protection(self) -> NativePaperProtection:
        self._current()
        source, methods = self._native_protection_source()
        return cast(
            "NativePaperProtection",
            methods["require_protection_producer"](source, self, self._protection),
        )

    def _native_protection_source(self) -> tuple[object, dict[str, FunctionType]]:
        self.require_configuration_store()
        operation = _require_native_paper_system_execution(
            _NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION, "_native_paper_economic_access"
        )
        source, methods = operation(self._paper)
        if source is not self._open_source:
            raise RuntimeError("PAPER_PROTECTION_SAME_RUNTIME_SOURCE_REQUIRED")
        return source, methods

    def require_started_repository(self) -> NativePaperRiskRepository:
        """The SAME observed startup result, never a donor repository or ready bool."""
        self.require_current_metadata()
        result = self._startup_result
        if type(result) is not NativePaperRiskRepository or result is not self.repository:
            raise RuntimeError("PAPER_RUNTIME_ORIGINAL_STARTUP_NOT_OBSERVED")
        return result

    def require_configuration_store(self) -> ExecutionStoreRuntime:
        """The actual Store which returned this SAME observed native PAPER root."""
        repository = self.require_started_repository()
        store, paper = _REQUIRE_STORE_ORIGIN(self), self._opened_paper
        if (
            type(store) is not ExecutionStoreRuntime
            or type(paper) is not PaperRepository
            or paper is not self._paper
            or repository._store._source is not paper  # noqa: SLF001 -- Actual registered native backend origin.
            or ExecutionStoreRuntime.open_paper_repository is not _STORE_OPEN_PAPER
        ):
            raise RuntimeError("PAPER_RUNTIME_ORIGINAL_STORE_RESULT_REQUIRED")
        return store

    def require_opened_configuration_store(self) -> ExecutionStoreRuntime:
        """Actual completed Store constructor origin, not observed startup/ACTIVE."""
        self.require_current_metadata()
        return _REQUIRE_STORE_ORIGIN(self)

    def _current(self) -> None:
        if asyncio.get_running_loop() is not self._loop:
            raise RuntimeError("PAPER_RUNTIME_LIFETIME_CHANGED")
        self.require_current_metadata()

    async def start(self) -> NativePaperRiskRepository | None:  # noqa: C901, PLR0915, PLR0912 -- One original constructor/work observation and actual retirement boundary.
        """Observe the SAME startup job; None is pending, never entry authority."""
        try:
            async with self._start_lock:
                self._current()
                if self._startup_result is not None:
                    return self.require_started_repository()
                if not self._starting:
                    self._starting = True

                    def restore() -> NativePaperRiskRepository:
                        bootstrap_backend: NativePaperBackend | None = None
                        paper = self._paper
                        if paper is None:
                            paper = _OPEN_FROM_STORE(self)
                            # Publish one immutable origin AFTER the actual public
                            # constructor returns. Before it, metadata is pending;
                            # only observing this job may establish started state.
                            self._paper, self._writer = paper, paper.owner
                            self._opened_paper = paper
                            self._paper_origin = (paper, paper.owner)
                            if self._closed:
                                raise RuntimeError("PAPER_RUNTIME_STORE_OPEN_REVOKED")
                            self.require_current_metadata()
                            from trader.sys.service.paper_configuration import (  # noqa: PLC0415 -- This actual Runtime class must be loaded before its native startup supplier.
                                _CONSTRUCT_CONFIGURATION,
                            )

                            self._configuration_load = _CONSTRUCT_CONFIGURATION(self)
                            self.require_current_metadata()
                            # Native-flat only: physical GENESIS belongs to the
                            # original Venue/Repository before original Risk init.
                            # This is the existing retained off-loop worker; it
                            # never waits from Core/PaperWriter or creates a loop.
                            if paper._native_flat_ports is not None:  # noqa: SLF001 -- Actual once-open original native-flat composition.
                                ports = paper._native_flat_ports  # noqa: SLF001
                                tuple.__getitem__(ports, 1)(self._open_source)
                                methods = dict(tuple.__getitem__(ports, 3))
                                methods["prepare_runtime"](
                                    self._open_source, self, paper, self._configuration_load
                                )
                                # This real binding authenticates only the already
                                # opened Writer/financial/Clock and original methods.
                                # Risk, publisher and observed started state remain
                                # unavailable until the original GENESIS completes.
                                bootstrap_backend = paper.native_binding()
                                bootstrap_backend.check_metadata()
                                physical = asyncio.run_coroutine_threadsafe(
                                    methods["bootstrap"](self._open_source), self._loop
                                )
                                # An observer disappearing never cancels this
                                # physical coroutine. The same job owns its reap.
                                physical.result()
                                self.require_current_metadata()
                        paper.initialize_native_risk()
                        backend = paper.native_binding()
                        if bootstrap_backend is not None and backend is not bootstrap_backend:
                            raise RuntimeError("PAPER_RUNTIME_ORIGINAL_BOOTSTRAP_BACKEND_REQUIRED")
                        repository = NativePaperRiskRepository(
                            backend, clock_config=self._clock_config
                        )
                        if bootstrap_backend is not None:
                            final_ports = paper._native_flat_ports  # noqa: SLF001 -- Same once-open defining native Source ports.
                            if final_ports is None:
                                raise RuntimeError("PAPER_RUNTIME_ORIGINAL_SOURCE_PORTS_REQUIRED")
                            _NATIVE_FLAT_PORTS_CANONICAL(final_ports)
                            tuple.__getitem__(final_ports, 1)(self._open_source)
                            final_methods = dict(tuple.__getitem__(final_ports, 3))
                            final_methods["check_restored_runtime"](
                                self._open_source, self, repository
                            )
                        self._backend, self.repository = backend, repository
                        repository.bind_publisher(
                            _issue_native_paper_publisher(
                                self._publish,
                                self._capture,
                                self.close,
                                repository,
                                backend,
                                configuration=self._publish_configuration,
                            )
                        )
                        return repository

                    # Only the observation is finite. The original worker/Writer call
                    # reaches actual completion; subsequent observations never restart it.
                    deadline = self._clock.monotonic_ns() + self._report_wait * 1_000_000
                    self._job.start(lambda: self._run(restore), deadline_ns=deadline)
                elif not self._job.uncollected:
                    return self.require_started_repository()
                deadline = self._clock.monotonic_ns() + self._report_wait * 1_000_000
                try:
                    outcome = await self._job.collect(deadline_ns=deadline)
                except TimeoutError:
                    if self._job.last_error is not None or not self._job.uncollected:
                        self._revoke_exposure()
                        self._begin_retirement()
                        raise
                    self._current()
                    return None
                except BaseException:
                    self._revoke_exposure()
                    self._begin_retirement()
                    raise
                self._current()
                if outcome is None and not self._job.uncollected:
                    # Another genuine observer consumed this same terminal startup.
                    return self.require_started_repository()
                if type(outcome) is not _Outcome:
                    self._revoke_exposure()
                    self._begin_retirement()
                    raise RuntimeError("PAPER_RUNTIME_ORIGINAL_STARTUP_OUTCOME_REQUIRED")
                if outcome.error is not None:
                    self._failure = outcome.error
                    self._revoke_exposure()
                    await asyncio.shield(self._begin_retirement())
                    raise outcome.error
                result = outcome.value
                if type(result) is not NativePaperRiskRepository or result is not self.repository:
                    self._revoke_exposure()
                    self._begin_retirement()
                    raise RuntimeError("PAPER_RUNTIME_ORIGINAL_RESTORE_REQUIRED")
                self._startup_result = result
                if self._configuration_load is not None:
                    try:
                        result.bind_configuration(self._configuration_load)
                    except BaseException:
                        self._startup_result = None
                        self._revoke_exposure()
                        self._begin_retirement()
                        raise
                return result
        except asyncio.CancelledError:
            self._revoke_exposure()
            self._begin_retirement()
            raise

    async def restore_initial_risk(self) -> tuple[RiskState, ...]:
        """Original source-derived initial S9 only, never a caller state/READY grant."""
        self._current()
        self.require_started_repository()
        paper = self._paper
        if type(paper) is not PaperRepository or paper._native_flat_ports is None:  # noqa: SLF001 -- Actual once-open original Source declaration.
            raise RuntimeError("PAPER_RUNTIME_ORIGINAL_INITIAL_SOURCE_REQUIRED")
        ports = paper._native_flat_ports  # noqa: SLF001
        _NATIVE_FLAT_PORTS_CANONICAL(ports)
        tuple.__getitem__(ports, 1)(self._open_source)
        result = await dict(tuple.__getitem__(ports, 3))["restore_initial_state"](
            self._open_source, self
        )
        self._current()
        return cast("tuple[RiskState, ...]", result)

    async def restore_startup_risk(self, *, deadline_ns: int) -> tuple[RiskState, ...]:
        """Select the original restore from a current physical Source census."""
        _kind, _capture, storage, _check = _require_native_paper_system_execution(
            _NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION, "_operating_runtime_operations"
        )()
        storage(_NATIVE_PAPER_PREPARATION_METADATA, self)
        _NATIVE_PAPER_PREPARATION_METADATA.store_origin(self)
        self._current()
        self.require_started_repository()
        paper = self._paper
        if type(paper) is not PaperRepository or paper._native_flat_ports is None:  # noqa: SLF001 -- Same defining-issued original Source declaration.
            raise RuntimeError("PAPER_RUNTIME_ORIGINAL_OPERATING_SOURCE_REQUIRED")
        ports = paper._native_flat_ports  # noqa: SLF001
        _NATIVE_FLAT_PORTS_CANONICAL(ports)
        for name, fn, code, namespace, bound in tuple.__getitem__(ports, 4):
            if (
                type(fn) is not FunctionType
                or fn.__code__ is not code
                or fn.__globals__ is not namespace
                or (vars(tuple.__getitem__(ports, 0)).get(name) if bound else namespace.get(name))
                is not fn
            ):
                raise RuntimeError("PAPER_RECOVERY_ORIGINAL_CAPTURE_REQUIRED")
        tuple.__getitem__(ports, 1)(self._open_source)
        result = await dict(tuple.__getitem__(ports, 3))["restore_startup_state"](
            self._open_source, self, deadline_ns=deadline_ns
        )
        self._current()
        return cast("tuple[RiskState, ...]", result)

    async def restore_operating_risk(self, *, deadline_ns: int) -> tuple[RiskState, ...]:
        """Ask the original Source for current physical recovery, never a ready flag."""
        _kind, _capture, storage, _check = _require_native_paper_system_execution(
            _NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION, "_operating_runtime_operations"
        )()
        storage(_NATIVE_PAPER_PREPARATION_METADATA, self)
        _NATIVE_PAPER_PREPARATION_METADATA.store_origin(self)
        self._current()
        self.require_started_repository()
        paper = self._paper
        if type(paper) is not PaperRepository or paper._native_flat_ports is None:  # noqa: SLF001 -- Same defining-issued original Source declaration.
            raise RuntimeError("PAPER_RUNTIME_ORIGINAL_OPERATING_SOURCE_REQUIRED")
        ports = paper._native_flat_ports  # noqa: SLF001
        _NATIVE_FLAT_PORTS_CANONICAL(ports)
        for name, fn, code, namespace, bound in tuple.__getitem__(ports, 4):
            if (
                type(fn) is not FunctionType
                or fn.__code__ is not code
                or fn.__globals__ is not namespace
                or (vars(tuple.__getitem__(ports, 0)).get(name) if bound else namespace.get(name))
                is not fn
            ):
                raise RuntimeError("PAPER_RECOVERY_ORIGINAL_CAPTURE_REQUIRED")
        tuple.__getitem__(ports, 1)(self._open_source)
        result = await dict(tuple.__getitem__(ports, 3))["restore_operating_state"](
            self._open_source, self, deadline_ns=deadline_ns
        )
        self._current()
        return cast("tuple[RiskState, ...]", result)

    async def _observe(  # noqa: C901, PLR0912, PLR0915 -- Keep original retained-job capture and its single physical failure boundary; SYSTEM adds one typed horizon.
        self,
        operation: Callable[[], object],
        *,
        wait_ms: int,
        work: NativePaperWork | NativePaperConfigurationWork | None = None,
    ) -> object:
        self._current()
        if self._job.uncollected:
            raise RuntimeError("PAPER_RUNTIME_PREVIOUS_WORK_UNCONFIRMED")
        # Capture ONCE before submitting/awaiting. No clock/horizon renewal.
        deadline = self._clock.monotonic_ns() + wait_ms * 1_000_000
        if type(work) is NativePaperWork and work._kind is NativePaperWorkKind.ENTRY:  # noqa: SLF001 -- Original entry loan horizon, never renewed by this observation.
            deadline = min(deadline, work.entry(caller=True).deadline_ns)
        elif type(work) is NativePaperWork and work._kind is NativePaperWorkKind.JOURNAL:  # noqa: SLF001 -- Actual registered native operation kind.
            captured = _check_native_paper_journal(work._capture.journal, caller=True)  # noqa: SLF001 -- Original actor-issued work, not a donated numeric horizon.
            deadline = min(
                deadline, deadline if captured.deadline_ns is None else captured.deadline_ns
            )
        elif type(work) is NativePaperWork and work._kind is NativePaperWorkKind.SYSTEM:  # noqa: SLF001 -- Distinct actual no-order SYSTEM capture.
            system = _check_native_paper_system(work._capture.system, caller=True)  # noqa: SLF001 -- Authentic original actor capture, not a donated horizon.
            deadline = min(deadline, system.deadline_ns)
        elif type(work) is NativePaperWork and work._kind is NativePaperWorkKind.READ:  # noqa: SLF001 -- Restrictive bound captured in actual registered READ work before queue.
            work._issued()  # noqa: SLF001 -- Supplied fields never select a new observation window.
            bound = work._capture.read_deadline_ns  # noqa: SLF001
            if bound is not None:
                deadline = min(deadline, bound)
        elif type(work) is NativePaperWork and work._kind is NativePaperWorkKind.STATE:  # noqa: SLF001 -- An operating cut may only restrict the existing registered report window.
            work._issued()  # noqa: SLF001 -- Original registered capture before reading its optional bound.
            if work._capture.operating_state is not None:  # noqa: SLF001
                bound = work._capture.operating_deadline_ns  # noqa: SLF001
                if type(bound) is not int:
                    raise RuntimeError("PAPER_OPERATING_STATE_ISSUED_HORIZON_REQUIRED")
                deadline = min(deadline, bound)
        if work is not None:
            repository = self.repository
            if repository is None or repository._publisher is None:  # noqa: SLF001 -- Original issued work/Store receipt custody.
                raise RuntimeError("PAPER_RUNTIME_ORIGINAL_PUBLISHER_REQUIRED")
            work.arm(repository._publisher, deadline)  # noqa: SLF001 -- Original issued work/Store receipt custody.
        if type(work) is NativePaperWork and work._kind is NativePaperWorkKind.SYSTEM:  # noqa: SLF001
            self._check_system_workers()
            gate = Event()
            self._job.start(lambda: self._run_system(work, operation, gate), deadline_ns=deadline)
            try:
                _require_native_paper_system_execution(
                    _NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION, "_bind_system_execution"
                )(work, self)
            except BaseException:
                self._revoke_exposure()
                self._begin_retirement()
                raise
            finally:
                gate.set()
        elif (
            type(work) is NativePaperWork
            and work._kind is NativePaperWorkKind.STATE  # noqa: SLF001 -- Distinct original registered STATE, never a SYSTEM execution loan.
            and work._capture.operating_state is not None  # noqa: SLF001
        ):
            self._check_system_workers()
            gate = Event()
            self._job.start(
                lambda: self._run_operating(work, operation, gate), deadline_ns=deadline
            )
            try:
                # Existing defining completion checks the exact Work class,
                # new methods and Code BEFORE selecting its STATE-only binder.
                _require_native_paper_system_execution(
                    _NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION, "_system_execution_current"
                )
                NativePaperWork._bind_operating_execution(work, self)  # noqa: SLF001 -- Caller-only binding of this actual pending job.
            except BaseException:
                self._revoke_exposure()
                self._begin_retirement()
                raise
            finally:
                gate.set()
        else:
            self._job.start(lambda: self._run(operation), deadline_ns=deadline)
        _d0 = self._clock.monotonic_ns()  # DIAG
        _dkind = None if work is None else getattr(getattr(work, "_kind", None), "value", type(work).__name__)  # DIAG
        try:
            try:  # DIAG
                outcome = await self._job.collect(deadline_ns=deadline)
            except TimeoutError:
                import faulthandler as _dfh  # noqa
                import sys as _dsys  # noqa
                _dnow = self._clock.monotonic_ns()
                from trader_domain import paper_financial as _dpf  # noqa
                print("DIAG-C5 projection calls/total_ms at timeout:", _dpf._DIAG_NPP[0], _dpf._DIAG_NPP[1] / 1e6, flush=True)
                for _dk, _dv in sorted(_dpf._DIAG_NPP_CALLERS.items(), key=lambda kv: -kv[1])[:8]:
                    print("DIAG-C5 projection caller", _dv, _dk, flush=True)
                print("DIAG-C5 observe TIMEOUT kind=", _dkind, "wait_ms=", wait_ms, "report_wait=", self._report_wait,
                      "read_wait=", self._read_wait, "job_wait_ms=", self._job._wait_ms,
                      "deadline_minus_start_ms=", (deadline - _d0) / 1e6, "elapsed_ms=", (_dnow - _d0) / 1e6, flush=True)
                _dsys.stderr.flush()
                _dfh.dump_traceback(file=_dsys.stderr, all_threads=True)
                _dnative = self._job._native
                _dw0 = self._clock.monotonic_ns()
                while _dnative is not None and not _dnative.done() and self._clock.monotonic_ns() - _dw0 < 20_000_000_000:
                    await asyncio.sleep(0.05)
                print("DIAG-C5 after timeout: native_done=", None if _dnative is None else _dnative.done(),
                      "extra_wait_ms=", (self._clock.monotonic_ns() - _dw0) / 1e6,
                      "result=", None if _dnative is None or not _dnative.done() else (
                          repr(_dnative.exception())[:300] if _dnative.exception() is not None else type(_dnative.result()).__name__),
                      flush=True)
                raise
            if _DIAG_C5[0] < 60:  # DIAG
                _DIAG_C5[0] += 1
                from trader_domain import paper_financial as _dpf  # noqa
                print("DIAG-C5 projection calls/total_ms:", _dpf._DIAG_NPP[0], _dpf._DIAG_NPP[1] / 1e6, flush=True)
                if _dkind == "DECISION":
                    for _dk, _dv in sorted(_dpf._DIAG_NPP_CALLERS.items(), key=lambda kv: -kv[1])[:12]:
                        print("DIAG-C5 projection caller", _dv, _dk, flush=True)
                print("DIAG-C5 observe ok kind=", _dkind, "wait_ms=", wait_ms, "job_wait_ms=", self._job._wait_ms, "deadline_minus_start_ms=", (deadline - _d0) / 1e6, "elapsed_ms=", (self._clock.monotonic_ns() - _d0) / 1e6, flush=True)
            self._current()
            if type(outcome) is not _Outcome:
                raise RuntimeError("PAPER_RUNTIME_PHYSICAL_OUTCOME_REQUIRED")  # noqa: TRY301 -- Keep original exception and owned failure/retirement boundary.
            if outcome.error is not None:
                self._failure = outcome.error
                self._revoke_exposure()
                # The callback is already terminal. Reap before propagating an
                # original process interrupt on its original observing Task.
                await asyncio.shield(self._begin_retirement())
                raise outcome.error  # noqa: TRY301 -- Keep original exception and owned failure/retirement boundary.
        except BaseException:
            self._revoke_exposure()
            self._begin_retirement()
            raise
        else:
            return outcome.value

    @staticmethod
    def _check_system_workers() -> None:
        _RuntimeMetadata.check(_NATIVE_PAPER_PREPARATION_METADATA)
        for surface in _SYSTEM_WORKER_SURFACES:
            surface.check()

    def _capture_system_execution(self) -> tuple[object, ...]:
        self._current()
        self._check_system_workers()
        job = self._job
        writer = self._writer
        if type(job) is not RetainedJob or writer is None:
            raise RuntimeError("PAPER_SYSTEM_ORIGINAL_JOB_AND_WRITER_REQUIRED")
        state = object.__getattribute__(job, "__dict__")
        pool, future = state.get("_pool"), state.get("_native")
        writer_pool = object.__getattribute__(writer, "__dict__").get("_executor")
        if (
            type(pool) is not ThreadPoolExecutor
            or type(writer_pool) is not ThreadPoolExecutor
            or type(future) is not Future
        ):
            raise RuntimeError("PAPER_SYSTEM_ORIGINAL_POOL_AND_FUTURE_REQUIRED")
        retained = tuple(object.__getattribute__(pool, "__dict__")["_threads"])
        writer_threads = tuple(object.__getattribute__(writer_pool, "__dict__")["_threads"])
        if len(retained) != 1 or len(writer_threads) != 1 or future.done():
            raise RuntimeError("PAPER_SYSTEM_PENDING_SINGLE_WORKER_REQUIRED")
        retained_thread, writer_thread = retained[0], writer_threads[0]
        if type(retained_thread) is not Thread or type(writer_thread) is not Thread:
            raise RuntimeError("PAPER_SYSTEM_ORIGINAL_THREAD_REQUIRED")
        retained_id = object.__getattribute__(retained_thread, "__dict__").get("_ident")
        writer_id = object.__getattribute__(writer_thread, "__dict__").get("_ident")
        if type(retained_id) is not int or type(writer_id) is not int:
            raise RuntimeError("PAPER_SYSTEM_ORIGINAL_NATIVE_THREAD_ID_REQUIRED")
        return (
            self,
            job,
            future,
            pool,
            retained_thread,
            writer_pool,
            writer_thread,
            retained_id,
            writer_id,
        )

    @staticmethod
    def _run_system(
        work: NativePaperWork, operation: Callable[[], object], gate: Event
    ) -> _Outcome:
        gate.wait()
        try:
            token = _require_native_paper_system_execution(
                _NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION, "_enter_system_execution"
            )(work)
            try:
                return NativePaperRuntime._run(operation)
            finally:
                _require_native_paper_system_execution(
                    _NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION, "_leave_system_execution"
                )(token)
        except BaseException as failure:  # noqa: BLE001 -- Original physical error transported to its actual observer.
            return _Outcome(error=failure)

    @staticmethod
    def _run_operating(
        work: NativePaperWork, operation: Callable[[], object], gate: Event
    ) -> _Outcome:
        gate.wait()
        try:
            _require_native_paper_system_execution(
                _NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION, "_system_execution_current"
            )
            NativePaperWork._operating_execution_current(work)  # noqa: SLF001 -- No copied Context or SYSTEM grant; actual retained STATE worker only.
            return NativePaperRuntime._run(operation)
        except BaseException as failure:  # noqa: BLE001 -- Preserve the actual physical exception for its original observer.
            return _Outcome(error=failure)

    @staticmethod
    def _run(operation: Callable[[], object]) -> _Outcome:
        try:
            return _Outcome(value=operation())
        except BaseException as failure:  # noqa: BLE001 -- Keep original exception and owned failure/retirement boundary.
            # Never raise SystemExit/KeyboardInterrupt in a separate asyncio
            # retirement Task. Preserve the actual object for its caller.
            return _Outcome(error=failure)

    async def _publish(self, work: NativePaperWork) -> NativePaperPublicationCalculation:
        if type(work) is not NativePaperWork:
            raise RuntimeError("PAPER_RUNTIME_ISSUED_NATIVE_WORK_REQUIRED")
        try:
            self._current()
            backend = self._backend
            if type(backend) is not NativePaperBackend or work._owner is not self.repository:  # noqa: SLF001 -- Exact original native owner/work custody.
                raise RuntimeError("PAPER_RUNTIME_ORIGINAL_PUBLICATION_REQUIRED")  # noqa: TRY301 -- One closed original native-method/FULL retirement boundary.
            work.check(caller=True)
            result = await self._observe(
                lambda: backend.publish(work),
                wait_ms=(
                    self._read_wait
                    if work._kind is NativePaperWorkKind.EXPIRY  # noqa: SLF001 -- Original issued native work custody.
                    else self._report_wait
                ),
                work=work,
            )
            if not isinstance(
                result,
                PaperDecisionCalculation
                | PaperExpiryCalculation
                | PaperStateCalculation
                | PaperEntryCalculation
                | PaperJournalCalculation
                | PaperObservedCalculation
                | PaperSystemCalculation,
            ):
                raise RuntimeError("PAPER_RUNTIME_ACTUAL_FULL_RESULT_REQUIRED")  # noqa: TRY301, TRY004 -- One closed original native-method/FULL retirement boundary.
            NativePaperWork.check_returned(work, result, caller=True)
        except BaseException:
            self._revoke_exposure()
            self._begin_retirement()
            raise
        else:
            return result

    async def _publish_configuration(
        self, work: NativePaperConfigurationWork
    ) -> NativePaperConfigurationResult:
        if type(work) is not NativePaperConfigurationWork:
            raise RuntimeError("PAPER_RUNTIME_ISSUED_CONFIGURATION_WORK_REQUIRED")
        try:
            self._current()
            backend = self._backend
            if type(backend) is not NativePaperBackend or work._owner is not self.repository:  # noqa: SLF001 -- Exact original native owner/work custody.
                raise RuntimeError("PAPER_RUNTIME_ORIGINAL_CONFIGURATION_REQUIRED")  # noqa: TRY301 -- Concrete original owner/closed work boundary; original algorithms retained.
            work.check(caller=True)
            result = await self._observe(
                lambda: backend.publish(work), wait_ms=self._read_wait, work=work
            )
            work.check(caller=True)
            if type(result) is not NativePaperConfigurationResult:
                raise RuntimeError("PAPER_RUNTIME_ACTUAL_CONFIGURATION_RESULT_REQUIRED")  # noqa: TRY301 -- Concrete original owner/closed work boundary; original algorithms retained.
        except BaseException:
            self._revoke_exposure()
            self._begin_retirement()
            raise
        else:
            return result

    async def _capture(self, work: NativePaperWork) -> NativePaperSourceV2:
        if type(work) is not NativePaperWork:
            raise RuntimeError("PAPER_RUNTIME_ISSUED_NATIVE_WORK_REQUIRED")
        try:
            self._current()
            backend = self._backend
            if type(backend) is not NativePaperBackend or work._owner is not self.repository:  # noqa: SLF001 -- Exact original native owner/work custody.
                raise RuntimeError("PAPER_RUNTIME_ORIGINAL_SOURCE_REQUIRED")  # noqa: TRY301 -- One closed original native-method/FULL retirement boundary.
            work.check(caller=True)
            result = await self._observe(
                lambda: backend._capture(work),  # noqa: SLF001 -- Original retained owner/Clock.
                wait_ms=self._read_wait,
                work=work,
            )
            work.check(caller=True)
            if type(result) is not NativePaperSourceV2:
                raise RuntimeError("PAPER_RUNTIME_ORIGINAL_SOURCE_RESULT_REQUIRED")  # noqa: TRY301 -- One closed original native-method/FULL retirement boundary.
        except BaseException:
            self._revoke_exposure()
            self._begin_retirement()
            raise
        else:
            return result

    def _revoke_exposure(self) -> None:
        self._closed = True
        configuration = self._configuration_load
        if configuration is not None:
            configuration.close()
        repository = self.repository
        if repository is not None:
            repository.close()

    def _begin_retirement(self) -> asyncio.Task[None]:
        if self._retirement is None:
            self._retirement = asyncio.create_task(self._retire())
            self._retirement.add_done_callback(self._observed_retirement)
        return self._retirement

    def _observed_retirement(self, task: asyncio.Task[None]) -> None:
        if task.cancelled():
            if self._failure is None:
                self._failure = RuntimeError("PAPER_RUNTIME_RETIREMENT_CANCELLED")
        else:
            failure = task.exception()
            if failure is not None and self._failure is None:
                self._failure = failure
        if self._failure is not None and self._timer is None and not self._loop.is_closed():
            self._timer = self._loop.call_later(1.0, self._retain)

    async def _retire(self) -> None:
        try:
            outcome = await self._job.quiesce()
            if type(outcome) is _Outcome and outcome.error is not None:
                self._failure = outcome.error
            await self._job.reap()
        finally:
            # Late successful constructors are captured before their worker
            # returns. Restrict them even when the original observer vanished.
            self._revoke_exposure()
        self._retired = self._job.physical_reaped
        repository = self.repository
        if self._retired and repository is not None:
            repository._retire_accounted_work()  # noqa: SLF001 -- Original issued work/Store receipt custody.
            if repository._works and self._failure is None:  # noqa: SLF001 -- Original registered work/physical Store proof.
                self._failure = RuntimeError("PAPER_RUNTIME_WORK_RETIREMENT_UNCONFIRMED")
            if repository.pending_configuration_work() and self._failure is None:
                self._failure = RuntimeError("PAPER_RUNTIME_CONFIGURATION_RETIREMENT_UNCONFIRMED")
        if self._retired and self._failure is None and self._timer is not None:
            self._timer.cancel()
            self._timer = None
        if self._retired and self._paper is not None and self._paper._native_flat_ports is not None:  # noqa: SLF001 -- Close only after the original physical job reaped.
            ports = self._paper._native_flat_ports  # noqa: SLF001
            dict(tuple.__getitem__(ports, 3))["close"](self._open_source)

    async def close(self) -> None:
        if asyncio.get_running_loop() is not self._loop:
            raise RuntimeError("PAPER_RUNTIME_LOOP_CHANGED")
        self._revoke_exposure()
        await asyncio.shield(self._begin_retirement())
        if self._failure is not None:
            raise self._failure


_SYSTEM_WORKER_SURFACES = tuple(
    _surface(kind) for kind in (RetainedJob, Future, ThreadPoolExecutor, Event, Thread)
)


_NATIVE_FLAT_RUNTIME_ABSENT = object()
_NATIVE_FLAT_RUNTIME_DECLARATION = (
    NativePaperRuntime,
    tuple(
        (name, value)
        for name, value in vars(NativePaperRuntime).items()
        if callable(value) or isinstance(value, (property, classmethod))
    )
    + tuple(
        (name, vars(NativePaperRuntime).get(name, _NATIVE_FLAT_RUNTIME_ABSENT))
        for name in ("__getattribute__", "__getattr__", "__new__", "__setattr__", "__delattr__")
    ),
    _NATIVE_FLAT_RUNTIME_ABSENT,
)


# Defining-module completion: no caller-supplied type, callback or horizon.
_require_native_paper_system_execution(
    _NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION, "_operating_preparation_current"
)()
_NATIVE_PAPER_PREPARATION_METADATA = _declare_native_paper_preparation_runtime()


# Capture the original issued metadata body at its actual defining EOF.
_NATIVE_OPERATING_RUNTIME_COMPLETION = _require_native_paper_system_execution(
    _NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION, "_declare_operating_runtime"
)()
