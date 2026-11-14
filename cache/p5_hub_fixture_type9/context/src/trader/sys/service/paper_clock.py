"""Genuine PAPER public clock composition; candidate awaiting frozen owner inputs.

The original clock service owns measurement and parsing. These wrappers retain
its actual operation/session loans and revoke their exposed lifetime. The outer
composition owns market work, the runtime, Store and transport disposal.
"""

# ruff: noqa: SLF001 -- One fixed native runtime/backend/provider composition graph.

from __future__ import annotations

import asyncio
import copyreg
import sys
import weakref
from contextvars import ContextVar
from dataclasses import dataclass, field
from threading import RLock
from types import (
    BuiltinFunctionType,
    FunctionType,
    MappingProxyType,
    MethodType,
    ModuleType,
)
from typing import TYPE_CHECKING, Any, cast

from trader.adapters.binance.client import ReadClient
from trader.adapters.binance.market_client import BinanceMarketClient, ExchangeNow
from trader.admin.ctl.clock_service import (
    BinanceNativeClockParts,
    _BinanceClockService,
    _InvalidationCell,
    _OwnedExchangeTime,
    _Provider,
)
from trader.admin.ctl.paper_clock_binding import _DECLARE_NATIVE_PAPER_CLOCK
from trader.marketdata.clock_sync import RestTimeSource
from trader.marketdata.restmeter import MeteredRest
from trader.risk.memory_store import OwnedClockController
from trader.risk.native_paper import NativePaperBackend, NativePaperRiskRepository
from trader.sys.service.paper_runtime import NativePaperRuntime
from trader_domain.clock import NS_PER_MS, ClockOffsetUnavailableError
from trader_domain.market_quality import RestRttWindow
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from trader.adapters.base.transport import Deadlines, HttpRequest, HttpResponse, HttpSession
    from trader_domain.clock import ClockOffsetPolicy, OffsetEstimate
    from trader_domain.clock_service import (
        ClockRefreshResult,
        OwnedClockRound,
        OwnedClockService,
        OwnedExchangeTime,
    )


_RUNTIME_STARTED = NativePaperRuntime.require_started_repository
_RUNTIME_METADATA = NativePaperRuntime.require_current_metadata
_REPOSITORY_CLOCK = NativePaperRiskRepository.clock_source
_CLIENT_BINDING = ReadClient.require_clock_binding
_CONTROLLER_INVALIDATE = OwnedClockController.invalidate
_BASE_OPEN_SESSION = _BinanceClockService._open_session
_SERVICE_METHODS = MappingProxyType(
    {
        name: getattr(_BinanceClockService, name)
        for name in (
            "refresh_once",
            "refresh_round",
            "calibrate_adapter",
            "_round",
            "_read_time",
            "invalidate",
        )
    }
)
_READER_METHODS = MappingProxyType(
    {
        name: getattr(_OwnedExchangeTime, name)
        for name in ("estimate", "corrected_utc_ns", "signing_timestamp_ms")
    }
)
_CONTROLLER_METHODS = MappingProxyType(
    {
        name: getattr(OwnedClockController, name)
        for name in ("capture", "estimate", "probe_once", "invalidate")
    }
)

_CONSTRUCTED: weakref.WeakSet[NativePaperClockBundle] = weakref.WeakSet()
_CLOSED_ISSUANCE = object()
_ISSUED: weakref.WeakKeyDictionary[NativePaperClockBundle, object] = weakref.WeakKeyDictionary()


@dataclass(frozen=True, slots=True)
class _OperationOutcome:
    """Actual operation result/error; never a native source or permission."""

    value: object = None
    error: BaseException | None = None


@dataclass(eq=False, slots=True)
class _OperationLoan:
    task: asyncio.Task[object] | None = None
    sessions: list[_SessionLoan] = field(default_factory=list)
    interrupt: BaseException | None = None
    close_failures: list[BaseException] = field(default_factory=list)


class _SessionLoan:
    def __init__(self, bundle: NativePaperClockBundle, original: HttpSession) -> None:
        self._bundle, self._original = bundle, original
        self._closed = False

    async def send(self, request: HttpRequest, deadlines: Deadlines) -> HttpResponse:
        guard = _require_original_clock_class
        guard()
        raw_type, raw_any, raw_zip, error = type, any, zip, RuntimeError
        kind = _SessionLoan
        storage = vars(kind)["__dict__"].__get__
        if raw_type(self) is not kind:
            raise error("PAPER_CLOCK_ORIGINAL_SESSION_METHOD_REQUIRED")
        own = storage(self, kind)
        bundle, original = own["_bundle"], own["_original"]
        metadata = _CLOCK_METADATA
        metadata(bundle)
        lock, active, task = bundle._loan_lock, bundle._active, asyncio.current_task()
        code, cells = guard.__code__, guard.__closure__
        values = tuple(cell.cell_contents for cell in cells or ())
        interrupts = (SystemExit, KeyboardInterrupt)
        try:
            response: HttpResponse = await original.send(request, deadlines)
        except interrupts as failure:
            # The original service's finally may itself fail while closing.
            # Retain the SAME first process interrupt before that finally.
            with lock:
                loan = active.get()
                if loan is not None and loan.task is task and loan.interrupt is None:
                    loan.interrupt = failure
            raise
        if (
            raw_type(self) is not kind
            or storage(self, kind) is not own
            or own.get("_bundle") is not bundle
            or own.get("_original") is not original
            or guard.__code__ is not code
            or guard.__closure__ is not cells
            or raw_any(
                cell.cell_contents is not value
                for cell, value in raw_zip(guard.__closure__ or (), values, strict=True)
            )
        ):
            raise error("PAPER_CLOCK_ORIGINAL_SESSION_BINDING_REQUIRED")
        guard()
        metadata(bundle)
        return response

    async def aclose(self) -> None:
        # Cleanup must remain callable after admission/lifetime withdrawal.
        # Returning from the ORIGINAL close is the witness, not Task.done().
        raw_type, kind, error = type, _SessionLoan, RuntimeError
        storage = vars(kind)["__dict__"].__get__
        if raw_type(self) is not kind:
            raise error("PAPER_CLOCK_ORIGINAL_SESSION_METHOD_REQUIRED")
        own = storage(self, kind)
        bundle, original = own["_bundle"], own["_original"]
        lock, active, task = bundle._loan_lock, bundle._active, asyncio.current_task()
        base_exception = BaseException
        try:
            await original.aclose()
        except base_exception as failure:
            with lock:
                loan = active.get()
                if loan is not None and loan.task is task:
                    loan.close_failures.append(failure)
            raise
        if (
            raw_type(self) is not kind
            or storage(self, kind) is not own
            or own.get("_bundle") is not bundle
            or own.get("_original") is not original
        ):
            raise error("PAPER_CLOCK_ORIGINAL_SESSION_BINDING_REQUIRED")
        with lock:
            own["_closed"] = True


class _RetainedClockService(_BinanceClockService):
    """Inherit every original algorithm; retain only original session ownership."""

    _paper_bundle: NativePaperClockBundle

    def _open_session(self) -> HttpSession | None:
        loan = self._paper_bundle._active.get()
        if loan is None or loan.task is not asyncio.current_task():
            raise RuntimeError("PAPER_CLOCK_ORIGINAL_OPERATION_REQUIRED")
        self._paper_bundle.require_current_metadata()
        original = _BASE_OPEN_SESSION(self)
        if original is None:
            return None
        session = _SessionLoan(self._paper_bundle, original)
        with self._paper_bundle._loan_lock:
            loan.sessions.append(session)
        return session


_RETAINED_OPEN_SESSION = _RetainedClockService._open_session


class _ExchangeReader:
    def __init__(self, bundle: NativePaperClockBundle, original: _OwnedExchangeTime) -> None:
        self._bundle, self._original = bundle, original

    def estimate(self) -> OffsetEstimate:
        self._bundle.require_current_metadata()
        result = self._original.estimate()
        self._bundle.require_current_metadata()
        return result

    def corrected_utc_ns(self) -> int:
        self._bundle.require_current_metadata()
        result = self._original.corrected_utc_ns()
        self._bundle.require_current_metadata()
        return result

    def signing_timestamp_ms(self) -> int:
        self._bundle.require_current_metadata()
        result = self._original.signing_timestamp_ms()
        self._bundle.require_current_metadata()
        return result


class _ClockService:
    def __init__(self, bundle: NativePaperClockBundle, original: _RetainedClockService) -> None:
        self._bundle, self._original = bundle, original

    @property
    def source(self) -> VenueId:
        self._bundle.require_current_metadata()
        return self._original.source

    @property
    def policy(self) -> ClockOffsetPolicy:
        self._bundle.require_current_metadata()
        result = self._original.policy
        self._bundle.require_current_metadata()
        return result

    @property
    def exchange_time(self) -> OwnedExchangeTime:
        return self._bundle.exchange_time

    @property
    def clock_refused(self) -> Callable[[], None]:
        self._bundle.require_current_metadata()
        return self._bundle._handler

    def estimate(self) -> OffsetEstimate:
        return self._bundle.exchange_time.estimate()

    def invalidate(self) -> None:
        self._bundle.require_current_metadata()
        _SERVICE_METHODS["invalidate"](self._original)
        self._bundle.require_current_metadata()

    async def refresh_once(self) -> ClockRefreshResult:
        return await self._bundle._invoke(self._original.refresh_once)

    async def refresh_round(self) -> OwnedClockRound:
        return await self._bundle._invoke(self._original.refresh_round)

    async def calibrate_adapter(self) -> OffsetEstimate:
        return await self._bundle._invoke(self._original.calibrate_adapter)


class NativePaperClockBundle:
    def __init__(self, *, parts: BinanceNativeClockParts, runtime: NativePaperRuntime) -> None:
        _require_original_clock_class()
        if type(self) is not NativePaperClockBundle or self in _CONSTRUCTED:
            raise TypeError("PAPER_CLOCK_ORIGINAL_CONSTRUCTION_REQUIRED")
        _CONSTRUCTED.add(self)
        if type(parts) is not BinanceNativeClockParts or type(runtime) is not NativePaperRuntime:
            raise TypeError("PAPER_CLOCK_ORIGINAL_PARTS_RUNTIME_REQUIRED")
        self._check_runtime_methods(runtime)
        repository = _RUNTIME_STARTED(runtime)
        backend = runtime._backend
        if (
            type(repository) is not NativePaperRiskRepository
            or type(backend) is not NativePaperBackend
            or repository._store is not backend
            or backend._source is not runtime._paper
            or backend._writer is not runtime._writer
            or backend._clock is not runtime._clock
            or parts._clock is not runtime._clock
        ):
            raise TypeError("PAPER_CLOCK_ORIGINAL_FINANCIAL_OWNER_REQUIRED")
        owner = _REPOSITORY_CLOCK(repository)
        cell, provider, client = parts._cell, parts._provider, parts._client
        handler = parts._handler
        if (
            type(owner) is not OwnedClockController
            or owner._repository is not repository
            or owner._clock is not runtime._clock
            or owner._source is not VenueId.BINANCE
            or owner._time_source is not provider
            or owner._policy != parts._settings.clock_policy
            or type(cell) is not _InvalidationCell
            or type(provider) is not _Provider
            or type(client) is not ReadClient
            or client._signer is not None
            or dict(client.budgets) != dict(parts._budgets)
            or not isinstance(handler, MethodType)
            or handler.__self__ is not cell
            or handler.__func__ is not _InvalidationCell.invalidate
            or cell._owner is not None
            or provider._owner is not None
            or provider._sync is not None
        ):
            raise TypeError("PAPER_CLOCK_ORIGINAL_UNBOUND_PROVIDER_REQUIRED")
        self._parts, self._runtime, self._repository, self._backend = (
            parts,
            runtime,
            repository,
            backend,
        )
        self._owner, self._clock = owner, runtime._clock
        self._cell, self._provider, self._raw_client, self._handler = (
            cell,
            provider,
            client,
            handler,
        )
        self._settings, self._transport, self._budgets = (
            parts._settings,
            parts._transport,
            parts._budgets,
        )
        self._loop, self._closed = runtime._loop, False
        self._loan_lock = RLock()
        self._loans: dict[asyncio.Task[object], _OperationLoan] = {}
        self._active: ContextVar[_OperationLoan | None] = ContextVar(
            "paper_clock_loan", default=None
        )
        self._quiescing: asyncio.Task[None] | None = None
        self._close_failure: BaseException | None = None
        self._reader = _ExchangeReader(self, _OwnedExchangeTime(owner, self._clock))
        _CLIENT_BINDING(
            client,
            settings=self._settings,
            transport=self._transport,
            on_clock_refused=handler,
            time_source=self._reader,
        )

        def exchange_now() -> ExchangeNow:
            estimate = self._reader.estimate()
            if (
                not estimate.usable_for_signing
                or estimate.offset_ns is None
                or estimate.uncertainty_ns is None
            ):
                raise ClockOffsetUnavailableError(
                    "no usable clock offset: "
                    + ", ".join(reason.value for reason in estimate.reasons)
                )
            now_ns = self._clock.now_utc_ns() + estimate.offset_ns
            uncertainty_ms = (estimate.uncertainty_ns + NS_PER_MS - 1) // NS_PER_MS
            return ExchangeNow(now_ms=now_ns // NS_PER_MS, uncertainty_ms=uncertainty_ms)

        market = BinanceMarketClient(
            client, budgets=self._budgets, clock=self._clock, exchange_now=exchange_now
        )
        self._window = RestRttWindow()
        self._market, self._metered = market, MeteredRest(market, self._clock, self._window)
        cell.bind(owner)
        provider.bind(owner, self._metered)
        self._sync: RestTimeSource | None = provider._sync
        original = _RetainedClockService(
            owner=owner,
            provider=provider,
            reader=self._reader._original,
            settings=self._settings,
            transport=self._transport,
            client=client,
            clock_refused=handler,
        )
        original._paper_bundle = self
        self._service = _ClockService(self, original)
        completed = _CLOCK_STORAGE.__get__(self, NativePaperClockBundle)
        _ISSUED[self] = tuple(completed[name] for name in _CLOCK_ORIGIN_FIELDS)
        try:
            self.require_current_metadata()
        except BaseException:
            _ISSUED.pop(self, None)
            raise

    def require_current_metadata(self) -> None:  # noqa: C901, PLR0912 -- Preserve every original custody check with additive issuance and slot fences.
        _require_original_clock_class()
        if type(self) is not NativePaperClockBundle:
            raise RuntimeError("PAPER_CLOCK_ORIGINAL_CONSTRUCTION_REQUIRED")
        origin = _ISSUED.get(self)
        raw: object = _CLOCK_STORAGE.__get__(self, NativePaperClockBundle)
        if (
            type(raw) is not dict
            or any(type(key) is not str for key in raw)
            or raw.keys() != _CLOCK_STORAGE_FIELDS
            or type(raw.get("_closed")) is not bool
        ):
            raise RuntimeError("PAPER_CLOCK_ORIGINAL_CONSTRUCTION_REQUIRED")
        if origin is _CLOSED_ISSUANCE:
            raise RuntimeError("PAPER_CLOCK_LIFETIME_CLOSED")
        if (
            type(origin) is not tuple
            or len(origin) != len(_CLOCK_ORIGIN_FIELDS)
            or any(
                raw.get(name) is not expected
                for name, expected in zip(_CLOCK_ORIGIN_FIELDS, origin, strict=True)
            )
        ):
            raise RuntimeError("PAPER_CLOCK_ORIGINAL_CONSTRUCTION_REQUIRED")
        if self._closed or self._loop.is_closed():
            raise RuntimeError("PAPER_CLOCK_LIFETIME_CLOSED")
        with self._loan_lock:
            if any(
                task.done()
                and (task.cancelled() or any(not session._closed for session in loan.sessions))
                for task, loan in self._loans.items()
            ):
                raise RuntimeError("PAPER_CLOCK_PHYSICAL_RETIREMENT_UNCONFIRMED")
        runtime, parts = self._runtime, self._parts
        self._check_runtime_methods(runtime)
        if (
            _RUNTIME_STARTED(runtime) is not self._repository
            or runtime._backend is not self._backend
            or runtime._clock is not self._clock
            or _REPOSITORY_CLOCK(self._repository) is not self._owner
            or self._owner._repository is not self._repository
            or self._owner._time_source is not self._provider
            or self._owner._clock is not self._clock
            or parts._cell is not self._cell
            or parts._provider is not self._provider
            or parts._client is not self._raw_client
            or parts._handler is not self._handler
            or parts._clock is not self._clock
            or parts._settings is not self._settings
            or parts._transport is not self._transport
            or parts._budgets is not self._budgets
            or self._cell._owner is not self._owner
            or self._provider._owner is not self._owner
            or self._provider._sync is not self._sync
            or type(self._sync) is not RestTimeSource
            or self._sync._rest is not self._metered
            or self._raw_client._signer is not None
            or dict(self._raw_client.budgets) != dict(self._budgets)
            or self._owner._policy != self._settings.clock_policy
        ):
            raise RuntimeError("PAPER_CLOCK_ORIGINAL_OWNER_CHANGED")
        service = self._service._original
        if (
            type(service) is not _RetainedClockService
            or service._paper_bundle is not self
            or service._owner is not self._owner
            or service._provider is not self._provider
            or service._reader is not self._reader._original
            or service._client is not self._raw_client
            or service._transport is not self._transport
            or service._settings is not self._settings
            or service._clock_refused is not self._handler
            or self._reader._original._owner is not self._owner
            or self._reader._original._clock is not self._clock
        ):
            raise RuntimeError("PAPER_CLOCK_ORIGINAL_SERVICE_GRAPH_REQUIRED")
        for name, original in (
            *_SERVICE_METHODS.items(),
            ("_open_session", _RETAINED_OPEN_SESSION),
        ):
            defining = _RetainedClockService if name == "_open_session" else _BinanceClockService
            if vars(defining).get(name) is not original or (
                defining is _BinanceClockService and name in vars(_RetainedClockService)
            ):
                raise RuntimeError("PAPER_CLOCK_ORIGINAL_SERVICE_METHOD_REQUIRED")
            operation = object.__getattribute__(service, name)
            if (
                not isinstance(operation, MethodType)
                or operation.__self__ is not service
                or operation.__func__ is not original
            ):
                raise RuntimeError("PAPER_CLOCK_ORIGINAL_SERVICE_METHOD_REQUIRED")
        for owner, originals in (
            (self._reader._original, _READER_METHODS),
            (self._owner, _CONTROLLER_METHODS),
        ):
            for name, original in originals.items():
                if vars(type(owner)).get(name) is not original:
                    raise RuntimeError("PAPER_CLOCK_ORIGINAL_OWNER_METHOD_REQUIRED")
                operation = object.__getattribute__(owner, name)
                if (
                    not isinstance(operation, MethodType)
                    or operation.__self__ is not owner
                    or operation.__func__ is not original
                ):
                    raise RuntimeError("PAPER_CLOCK_ORIGINAL_OWNER_METHOD_REQUIRED")
        _CLIENT_BINDING(
            self._raw_client,
            settings=self._settings,
            transport=self._transport,
            on_clock_refused=self._handler,
            time_source=self._reader,
        )

    @staticmethod
    def _check_runtime_methods(runtime: NativePaperRuntime) -> None:
        for name, original in (
            ("require_started_repository", _RUNTIME_STARTED),
            ("require_current_metadata", _RUNTIME_METADATA),
        ):
            if (
                type(runtime) is not NativePaperRuntime
                or vars(NativePaperRuntime).get(name) is not original
            ):
                raise RuntimeError("PAPER_CLOCK_ORIGINAL_RUNTIME_METHOD_REQUIRED")
            operation = object.__getattribute__(runtime, name)
            if (
                not isinstance(operation, MethodType)
                or operation.__self__ is not runtime
                or operation.__func__ is not original
            ):
                raise RuntimeError("PAPER_CLOCK_ORIGINAL_RUNTIME_METHOD_REQUIRED")

    @property
    def repository(self) -> NativePaperRiskRepository:
        self.require_current_metadata()
        return self._repository

    @property
    def service(self) -> OwnedClockService:
        self.require_current_metadata()
        return self._service

    @property
    def exchange_time(self) -> OwnedExchangeTime:
        self.require_current_metadata()
        return self._reader

    @property
    def market(self) -> BinanceMarketClient:
        self.require_current_metadata()
        return self._market

    @property
    def metered_rest(self) -> MeteredRest:
        self.require_current_metadata()
        return self._metered

    @property
    def rtt_window(self) -> RestRttWindow:
        self.require_current_metadata()
        return self._window

    async def _invoke[T](self, operation: Callable[[], Awaitable[T]]) -> T:
        self.require_current_metadata()
        if asyncio.get_running_loop() is not self._loop:
            raise RuntimeError("PAPER_CLOCK_ORIGINAL_LOOP_REQUIRED")
        loan = _OperationLoan()

        async def run() -> _OperationOutcome:
            token = self._active.set(loan)
            try:
                self.require_current_metadata()
                result = await operation()
                self.require_current_metadata()
                return _OperationOutcome(value=result)
            except BaseException as failure:  # noqa: BLE001 - original finally completes before transporting process interrupts
                with self._loan_lock:
                    if loan.close_failures and self._close_failure is None:
                        self._close_failure = loan.close_failures[0]
                return _OperationOutcome(
                    error=loan.interrupt if loan.interrupt is not None else failure
                )
            finally:
                self._active.reset(token)

        with self._loan_lock:
            if self._closed:
                raise RuntimeError("PAPER_CLOCK_LIFETIME_CLOSED")
            task = asyncio.create_task(run())
            loan.task = task
            self._loans[task] = loan
        task.add_done_callback(self._observe)
        try:
            outcome = await asyncio.shield(task)
            if outcome.error is not None:
                if isinstance(outcome.error, (SystemExit, KeyboardInterrupt)):
                    try:
                        self.close()
                        await asyncio.shield(self._ensure_quiesce())
                    except BaseException as cleanup:  # noqa: BLE001 - retain cleanup debt and preserve SAME original interrupt
                        if self._close_failure is None:
                            self._close_failure = cleanup
                raise outcome.error
            return cast("T", outcome.value)
        except asyncio.CancelledError:
            try:
                self.close()
            except BaseException as failure:  # noqa: BLE001 - preserve cancellation and retain withdrawal failure
                self._close_failure = failure
            self._ensure_quiesce()
            raise
        finally:
            self._retire_completed()

    def _observe(self, task: asyncio.Task[object]) -> None:
        outcome = None
        if not task.cancelled():
            failure = task.exception()
            if failure is None:
                result = task.result()
                if type(result) is _OperationOutcome:
                    outcome = result
        with self._loan_lock:
            loan = self._loans.get(task)
            uncertain = loan is not None and (
                task.cancelled()
                or outcome is None
                or isinstance(outcome.error, asyncio.CancelledError)
                or any(not session._closed for session in loan.sessions)
            )
        if uncertain or (
            outcome is not None and isinstance(outcome.error, (SystemExit, KeyboardInterrupt))
        ):
            try:
                self.close()
            except BaseException as failure:  # noqa: BLE001 - retain the callback's actual withdrawal failure
                self._close_failure = failure
            self._ensure_quiesce()

    def _retire_completed(self) -> None:
        with self._loan_lock:
            for task, loan in tuple(self._loans.items()):
                if (
                    task.done()
                    and not task.cancelled()
                    and task.exception() is None
                    and type(task.result()) is _OperationOutcome
                    and not isinstance(
                        cast("_OperationOutcome", task.result()).error, asyncio.CancelledError
                    )
                    and all(session._closed for session in loan.sessions)
                ):
                    self._loans.pop(task)

    def close(self) -> None:
        with self._loan_lock:
            if self._closed:
                return
            self._closed = True
            # Restrictive invalidation over the original financial owner makes
            # an already-running sample lose its original publication CAS.
            if self._owner._repository is not self._repository:
                self._close_failure = RuntimeError("PAPER_CLOCK_ORIGINAL_OWNER_CHANGED")
                raise self._close_failure
            try:
                _CONTROLLER_INVALIDATE(self._owner)
            except BaseException as failure:
                self._close_failure = failure
                raise

    def _ensure_quiesce(self) -> asyncio.Task[None]:
        if self._quiescing is None:
            self._quiescing = asyncio.create_task(self._drain())
            self._quiescing.add_done_callback(self._observe)
        return self._quiescing

    async def _drain(self) -> None:
        _require_original_clock_class()
        original = _ISSUED.get(self)

        def graph_current() -> bool:
            _require_original_clock_class()
            raw = _CLOCK_STORAGE.__get__(self, NativePaperClockBundle)
            return (
                type(original) is tuple
                and _ISSUED.get(self) is original
                and len(original) == len(_CLOCK_ORIGIN_FIELDS)
                and type(raw) is dict
                and all(type(key) is str for key in raw)
                and raw.keys() == _CLOCK_STORAGE_FIELDS
                and all(
                    raw.get(name) is expected
                    for name, expected in zip(_CLOCK_ORIGIN_FIELDS, original, strict=True)
                )
            )

        if not graph_current():
            raise RuntimeError("PAPER_CLOCK_PHYSICAL_RETIREMENT_UNCONFIRMED")
        # No new work is admitted after close, so this is the exact finite set.
        with self._loan_lock:
            retained = tuple(self._loans)
        if retained:
            await asyncio.gather(
                *(asyncio.shield(task) for task in retained), return_exceptions=True
            )
        if not graph_current():
            raise RuntimeError("PAPER_CLOCK_PHYSICAL_RETIREMENT_UNCONFIRMED")
        self._retire_completed()
        if self._loans:
            raise RuntimeError("PAPER_CLOCK_PHYSICAL_RETIREMENT_UNCONFIRMED")
        if self._close_failure is not None:
            raise self._close_failure
        if not self._closed:
            raise RuntimeError("PAPER_CLOCK_LIFETIME_CLOSED")
        if not graph_current():
            raise RuntimeError("PAPER_CLOCK_PHYSICAL_RETIREMENT_UNCONFIRMED")
        # Keep the completed lifetime, but release the active graph only after
        # the ORIGINAL physical drain has confirmed every loan/session ended.
        _ISSUED[self] = _CLOSED_ISSUANCE

    async def quiesce(self) -> None:
        if asyncio.get_running_loop() is not self._loop:
            raise RuntimeError("PAPER_CLOCK_ORIGINAL_LOOP_REQUIRED")
        self.close()
        await asyncio.shield(self._ensure_quiesce())

    @property
    def release_ready(self) -> bool:
        try:
            _require_original_clock_class()
        except RuntimeError:
            return False
        original = _ISSUED.get(self)
        if original is _CLOSED_ISSUANCE:
            return True  # Only the successful ORIGINAL physical drain issues it.
        raw = _CLOCK_STORAGE.__get__(self, NativePaperClockBundle)
        if (
            type(original) is not tuple
            or len(original) != len(_CLOCK_ORIGIN_FIELDS)
            or type(raw) is not dict
            or any(type(key) is not str for key in raw)
            or raw.keys() != _CLOCK_STORAGE_FIELDS
            or any(
                raw.get(name) is not expected
                for name, expected in zip(_CLOCK_ORIGIN_FIELDS, original, strict=True)
            )
        ):
            return False
        with self._loan_lock:
            return self._closed and not self._loans and self._close_failure is None


# CPython copy materializes this standard cache lazily. Complete it through
# the original stdlib operation before freezing the entire class namespace;
# later copies cannot look like a changed runtime method/property surface.
_original_slot_names = cast("Callable[[type[object]], list[str]]", vars(copyreg)["_slotnames"])
for _original_kind in (
    NativePaperClockBundle,
    _ExchangeReader,
    _ClockService,
    _RetainedClockService,
    _BinanceClockService,
    _SessionLoan,
):
    _original_slot_names(_original_kind)


_CLOCK_NAMESPACES = tuple(
    (kind, tuple(vars(kind).items()), kind.__mro__, kind.__bases__, error)
    for kind, error in (
        (NativePaperClockBundle, "PAPER_CLOCK_ORIGINAL_CLASS_CHANGED"),
        (_ExchangeReader, "PAPER_CLOCK_ORIGINAL_OWNER_METHOD_REQUIRED"),
        (_ClockService, "PAPER_CLOCK_ORIGINAL_SERVICE_METHOD_REQUIRED"),
        (_RetainedClockService, "PAPER_CLOCK_ORIGINAL_SERVICE_METHOD_REQUIRED"),
        (_BinanceClockService, "PAPER_CLOCK_ORIGINAL_SERVICE_METHOD_REQUIRED"),
        (_SessionLoan, "PAPER_CLOCK_ORIGINAL_SESSION_METHOD_REQUIRED"),
    )
)
_CLOCK_STORAGE = vars(NativePaperClockBundle)["__dict__"]
_CLOCK_METADATA = NativePaperClockBundle.require_current_metadata
_CLOCK_ORIGIN_FIELDS = (
    "_parts",
    "_runtime",
    "_repository",
    "_backend",
    "_clock",
    "_owner",
    "_cell",
    "_provider",
    "_raw_client",
    "_handler",
    "_settings",
    "_transport",
    "_budgets",
    "_loop",
    "_loan_lock",
    "_loans",
    "_active",
    "_reader",
    "_window",
    "_market",
    "_metered",
    "_sync",
    "_service",
)
_CLOCK_STORAGE_FIELDS = frozenset(
    (*_CLOCK_ORIGIN_FIELDS, "_closed", "_quiescing", "_close_failure")
)


def _require_original_clock_class() -> None:
    for kind, originals, mro, bases, error in _CLOCK_NAMESPACES:
        current = vars(kind)
        if (
            len(current) != len(originals)
            or any(current.get(name) is not original for name, original in originals)
            or len(kind.__mro__) != len(mro)
            or any(
                actual is not original for actual, original in zip(kind.__mro__, mro, strict=True)
            )
            or len(kind.__bases__) != len(bases)
            or any(
                actual is not original
                for actual, original in zip(kind.__bases__, bases, strict=True)
            )
        ):
            raise RuntimeError(error)


def native_paper_market_bundle_values(value: object) -> dict[str, Any]:
    """Read this completed concrete owner; a DTO or copied shell has no issuance."""
    _require_original_clock_class()
    if type(value) is not NativePaperClockBundle:
        raise RuntimeError("PAPER_CLOCK_ORIGINAL_CONSTRUCTION_REQUIRED")
    _CLOCK_METADATA(value)
    raw: object = _CLOCK_STORAGE.__get__(value, NativePaperClockBundle)
    if type(raw) is not dict or any(type(key) is not str for key in raw):
        raise RuntimeError("PAPER_CLOCK_ORIGINAL_OWNER_CHANGED")
    return raw


def native_paper_market_owned_reader(value: NativePaperClockBundle) -> _OwnedExchangeTime:
    """The same original controller reader, after the actual owner lifetime check."""
    values = native_paper_market_bundle_values(value)
    wrapped = values["_reader"]
    if type(wrapped) is not _ExchangeReader or type(wrapped._original) is not _OwnedExchangeTime:
        raise RuntimeError("PAPER_CLOCK_ORIGINAL_OWNER_CHANGED")
    return wrapped._original


def _complete_session_loan_originals() -> Callable[[], None]:
    """Close only the actual defining session producer and callbacks before first use."""
    scope, modules, module = globals(), sys.modules, sys.modules[__name__]
    raw_type, raw_vars, raw_any, raw_len = type, vars, any, len
    raw_tuple, raw_zip, function_type, error = tuple, zip, FunctionType, RuntimeError
    guard, kind, module_type = _require_original_clock_class, _SessionLoan, ModuleType
    namespace = raw_vars(kind)
    layout, mro, bases = raw_tuple(namespace.items()), kind.__mro__, kind.__bases__
    current_task = asyncio.current_task
    if (
        raw_type(current_task) is not function_type
        and raw_type(current_task) is not BuiltinFunctionType
    ):
        raise error("PAPER_CLOCK_ORIGINAL_SESSION_METHOD_REQUIRED")
    # A native built-in has no mutable Python Code/globals. Its original
    # callable identity remains pinned by the closed asyncio namespace below.
    task_operations = (current_task,) if raw_type(current_task) is function_type else ()
    operations = (
        guard,
        namespace["__init__"],
        namespace["send"],
        namespace["aclose"],
        *task_operations,
        _CLOCK_METADATA,
    )
    roles = raw_tuple(
        (
            fn,
            fn.__code__,
            fn.__globals__,
            fn.__defaults__,
            fn.__kwdefaults__,
            fn.__closure__,
            raw_tuple(cell.cell_contents for cell in fn.__closure__ or ()),
            fn.__builtins__,
        )
        for fn in operations
    )
    missing = object()
    operands = raw_tuple(
        (
            fn.__globals__,
            name,
            fn.__globals__.get(name, missing),
            fn.__builtins__,
            fn.__builtins__.get(name, missing),
        )
        for fn in operations
        for name in fn.__code__.co_names
        if (name in fn.__globals__ or name in fn.__builtins__)
        and name != "_require_original_clock_class"
    )
    original_namespaces = _CLOCK_NAMESPACES
    asyncio_scope = raw_vars(asyncio)

    def require() -> None:
        if (
            raw_type(module) is not module_type
            or modules.get("trader.sys.service.paper_clock") is not module
            or raw_vars(module) is not scope
            or scope.get("_require_original_clock_class") is not require
            or scope.get("_SessionLoan") is not kind
            or scope.get("_CLOCK_NAMESPACES") is not original_namespaces
            or raw_type(kind) is not raw_type
            or raw_len(namespace) != raw_len(layout)
            or raw_any(namespace.get(name) is not value for name, value in layout)
            or kind.__mro__ is not mro
            or kind.__bases__ is not bases
            or asyncio_scope.get("current_task") is not current_task
        ):
            raise error("PAPER_CLOCK_ORIGINAL_SESSION_METHOD_REQUIRED")
        for fn, code, globals_, defaults, kwdefaults, cells, values, builtins_ in roles:
            if (
                raw_type(fn) is not function_type
                or fn.__code__ is not code
                or fn.__globals__ is not globals_
                or fn.__defaults__ is not defaults
                or fn.__kwdefaults__ is not kwdefaults
                or fn.__closure__ is not cells
                or fn.__builtins__ is not builtins_
                or raw_len(fn.__closure__ or ()) != raw_len(values)
                or raw_any(
                    cell.cell_contents is not value
                    for cell, value in raw_zip(fn.__closure__ or (), values, strict=True)
                )
            ):
                raise error("PAPER_CLOCK_ORIGINAL_SESSION_METHOD_REQUIRED")
        if raw_any(
            globals_.get(name, missing) is not original
            or builtins_.get(name, missing) is not builtin
            for globals_, name, original, builtins_, builtin in operands
        ):
            raise error("PAPER_CLOCK_ORIGINAL_SESSION_METHOD_REQUIRED")
        guard()

    return require


_require_original_clock_class = _complete_session_loan_originals()
del _complete_session_loan_originals


# One completed defining-module declaration; never a type/callback registration.
_NATIVE_PAPER_CLOCK_PORTS = _DECLARE_NATIVE_PAPER_CLOCK()


def _complete_paper_service_clock() -> object:
    from trader.admin.ctl.paper_clock_binding import _DECLARE_PAPER_SERVICE_CLOCK  # noqa: PLC0415 -- Exact defining completion after original clock bodies/ports.

    return _DECLARE_PAPER_SERVICE_CLOCK()


_PAPER_SERVICE_CLOCK_ORIGINALS = _complete_paper_service_clock()
