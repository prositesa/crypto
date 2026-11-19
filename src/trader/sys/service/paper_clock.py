"""Genuine PAPER public clock composition; candidate awaiting frozen owner inputs.

The original clock service owns measurement and parsing. These wrappers retain
its actual operation/session loans and revoke their exposed lifetime. The outer
composition owns market work, the runtime, Store and transport disposal.
"""

# ruff: noqa: SLF001 -- One fixed native runtime/backend/provider composition graph.

from __future__ import annotations

import asyncio
from contextvars import ContextVar
from dataclasses import dataclass, field
from threading import RLock
from typing import TYPE_CHECKING, Any, cast

from trader.adapters.binance.market_client import BinanceMarketClient, ExchangeNow
from trader.admin.ctl.clock_service import (
    BinanceNativeClockParts,
    _BinanceClockService,
    _OwnedExchangeTime,
)
from trader.admin.ctl.paper_clock_binding import _DECLARE_NATIVE_PAPER_CLOCK
from trader.marketdata.restmeter import MeteredRest
from trader_domain.clock import NS_PER_MS, ClockOffsetUnavailableError
from trader_domain.market_quality import RestRttWindow
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from trader.adapters.base.transport import Deadlines, HttpRequest, HttpResponse, HttpSession
    from trader.marketdata.clock_sync import RestTimeSource
    from trader.risk.native_paper import NativePaperRiskRepository
    from trader.sys.service.paper_runtime import NativePaperRuntime
    from trader_domain.clock import ClockOffsetPolicy, OffsetEstimate
    from trader_domain.clock_service import (
        ClockRefreshResult,
        OwnedClockRound,
        OwnedClockService,
        OwnedExchangeTime,
    )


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
        bundle = self._bundle
        bundle._require_open()
        lock, active, task = bundle._loan_lock, bundle._active, asyncio.current_task()
        try:
            response: HttpResponse = await self._original.send(request, deadlines)
        except (SystemExit, KeyboardInterrupt) as failure:
            # The original service's finally may itself fail while closing.
            # Retain the SAME first process interrupt before that finally.
            with lock:
                loan = active.get()
                if loan is not None and loan.task is task and loan.interrupt is None:
                    loan.interrupt = failure
            raise
        # A sample completing after close is never returned for installation.
        bundle._require_open()
        return response

    async def aclose(self) -> None:
        # Cleanup must remain callable after admission/lifetime withdrawal.
        # Returning from the ORIGINAL close is the witness, not Task.done().
        bundle = self._bundle
        lock, active, task = bundle._loan_lock, bundle._active, asyncio.current_task()
        try:
            await self._original.aclose()
        except BaseException as failure:
            with lock:
                loan = active.get()
                if loan is not None and loan.task is task:
                    loan.close_failures.append(failure)
            raise
        with lock:
            self._closed = True


class _RetainedClockService(_BinanceClockService):
    """Inherit every original algorithm; retain only original session ownership."""

    _paper_bundle: NativePaperClockBundle

    def _open_session(self) -> HttpSession | None:
        loan = self._paper_bundle._active.get()
        if loan is None or loan.task is not asyncio.current_task():
            raise RuntimeError("PAPER_CLOCK_ORIGINAL_OPERATION_REQUIRED")
        self._paper_bundle._require_open()
        original = super()._open_session()
        if original is None:
            return None
        session = _SessionLoan(self._paper_bundle, original)
        with self._paper_bundle._loan_lock:
            loan.sessions.append(session)
        return session


class _ExchangeReader:
    def __init__(self, bundle: NativePaperClockBundle, original: _OwnedExchangeTime) -> None:
        self._bundle, self._original = bundle, original

    def estimate(self) -> OffsetEstimate:
        self._bundle._require_open()
        return self._original.estimate()

    def corrected_utc_ns(self) -> int:
        self._bundle._require_open()
        return self._original.corrected_utc_ns()

    def signing_timestamp_ms(self) -> int:
        self._bundle._require_open()
        return self._original.signing_timestamp_ms()


class _ClockService:
    def __init__(self, bundle: NativePaperClockBundle, original: _RetainedClockService) -> None:
        self._bundle, self._original = bundle, original

    @property
    def source(self) -> VenueId:
        self._bundle._require_open()
        return self._original.source

    @property
    def policy(self) -> ClockOffsetPolicy:
        self._bundle._require_open()
        return self._original.policy

    @property
    def exchange_time(self) -> OwnedExchangeTime:
        return self._bundle.exchange_time

    @property
    def clock_refused(self) -> Callable[[], None]:
        self._bundle._require_open()
        return self._bundle._handler

    def estimate(self) -> OffsetEstimate:
        return self._bundle.exchange_time.estimate()

    def invalidate(self) -> None:
        self._bundle._require_open()
        self._original.invalidate()

    async def refresh_once(self) -> ClockRefreshResult:
        return await self._bundle._invoke(self._original.refresh_once)

    async def refresh_round(self) -> OwnedClockRound:
        return await self._bundle._invoke(self._original.refresh_round)

    async def calibrate_adapter(self) -> OffsetEstimate:
        return await self._bundle._invoke(self._original.calibrate_adapter)


class NativePaperClockBundle:
    def __init__(self, *, parts: BinanceNativeClockParts, runtime: NativePaperRuntime) -> None:
        if vars(self).get("_parts") is not None:
            # A closed or live lifetime is never reopened by re-running __init__.
            raise TypeError("PAPER_CLOCK_ORIGINAL_CONSTRUCTION_REQUIRED")
        repository = runtime.require_started_repository()
        backend = runtime._backend
        if (
            backend is None
            or repository._store is not backend
            or backend._source is not runtime._paper
            or backend._writer is not runtime._writer
            or backend._clock is not runtime._clock
            or parts._clock is not runtime._clock
        ):
            raise TypeError("PAPER_CLOCK_ORIGINAL_FINANCIAL_OWNER_REQUIRED")
        owner = repository.clock_source()
        cell, provider, client = parts._cell, parts._provider, parts._client
        handler = parts._handler
        if (
            owner._repository is not repository
            or owner._clock is not runtime._clock
            or owner._source is not VenueId.BINANCE
            or owner._time_source is not provider
            or owner._policy != parts._settings.clock_policy
            or client._signer is not None
            or dict(client.budgets) != dict(parts._budgets)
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
        self._loop, self._closed, self._drained = runtime._loop, False, False
        self._loan_lock = RLock()
        self._loans: dict[asyncio.Task[object], _OperationLoan] = {}
        self._active: ContextVar[_OperationLoan | None] = ContextVar(
            "paper_clock_loan", default=None
        )
        self._quiescing: asyncio.Task[None] | None = None
        self._close_failure: BaseException | None = None
        self._reader = _ExchangeReader(self, _OwnedExchangeTime(owner, self._clock))
        client.require_clock_binding(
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

    def _require_open(self) -> None:
        """Actual lifetime only: closed bundle/runtime/repository or unretired work."""
        if (
            self._closed
            or self._loop.is_closed()
            or self._runtime._closed
            or self._repository._closed
        ):
            raise RuntimeError("PAPER_CLOCK_LIFETIME_CLOSED")
        with self._loan_lock:
            if any(
                task.done()
                and (task.cancelled() or any(not session._closed for session in loan.sessions))
                for task, loan in self._loans.items()
            ):
                raise RuntimeError("PAPER_CLOCK_PHYSICAL_RETIREMENT_UNCONFIRMED")

    # SHIM-UNTIL-S14: paper_service and paper_clock_binding call this name.
    def require_current_metadata(self) -> None:
        self._require_open()

    # SHIM-UNTIL-S14: paper_clock_binding declares this staticmethod; no check remains.
    @staticmethod
    def _check_runtime_methods(runtime: NativePaperRuntime) -> None:
        del runtime

    @property
    def repository(self) -> NativePaperRiskRepository:
        self._require_open()
        return self._repository

    @property
    def service(self) -> OwnedClockService:
        self._require_open()
        return self._service

    @property
    def exchange_time(self) -> OwnedExchangeTime:
        self._require_open()
        return self._reader

    @property
    def market(self) -> BinanceMarketClient:
        self._require_open()
        return self._market

    @property
    def metered_rest(self) -> MeteredRest:
        self._require_open()
        return self._metered

    @property
    def rtt_window(self) -> RestRttWindow:
        self._require_open()
        return self._window

    async def _invoke[T](self, operation: Callable[[], Awaitable[T]]) -> T:
        self._require_open()
        if asyncio.get_running_loop() is not self._loop:
            raise RuntimeError("PAPER_CLOCK_ORIGINAL_LOOP_REQUIRED")
        loan = _OperationLoan()

        async def run() -> _OperationOutcome:
            token = self._active.set(loan)
            try:
                self._require_open()
                result = await operation()
                self._require_open()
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
            try:
                self._owner.invalidate()
            except BaseException as failure:
                self._close_failure = failure
                raise

    def _ensure_quiesce(self) -> asyncio.Task[None]:
        if self._quiescing is None:
            self._quiescing = asyncio.create_task(self._drain())
            self._quiescing.add_done_callback(self._observe)
        return self._quiescing

    async def _drain(self) -> None:
        # No new work is admitted after close, so this is the exact finite set.
        with self._loan_lock:
            retained = tuple(self._loans)
        if retained:
            await asyncio.gather(
                *(asyncio.shield(task) for task in retained), return_exceptions=True
            )
        self._retire_completed()
        if self._loans:
            raise RuntimeError("PAPER_CLOCK_PHYSICAL_RETIREMENT_UNCONFIRMED")
        if self._close_failure is not None:
            raise self._close_failure
        if not self._closed:
            raise RuntimeError("PAPER_CLOCK_LIFETIME_CLOSED")
        # Only the ORIGINAL physical drain confirms every loan/session ended.
        self._drained = True

    async def quiesce(self) -> None:
        if asyncio.get_running_loop() is not self._loop:
            raise RuntimeError("PAPER_CLOCK_ORIGINAL_LOOP_REQUIRED")
        self.close()
        await asyncio.shield(self._ensure_quiesce())

    @property
    def release_ready(self) -> bool:
        if self._drained:
            return True  # Only the successful ORIGINAL physical drain sets it.
        with self._loan_lock:
            return self._closed and not self._loans and self._close_failure is None


def native_paper_market_bundle_values(value: object) -> dict[str, Any]:
    """The actual owner's fields after its lifetime check."""
    if type(value) is not NativePaperClockBundle:
        raise RuntimeError("PAPER_CLOCK_ORIGINAL_CONSTRUCTION_REQUIRED")
    value._require_open()
    return vars(value)


def native_paper_market_owned_reader(value: NativePaperClockBundle) -> _OwnedExchangeTime:
    """The same original controller reader, after the actual owner lifetime check."""
    if type(value) is not NativePaperClockBundle:
        raise RuntimeError("PAPER_CLOCK_ORIGINAL_CONSTRUCTION_REQUIRED")
    value._require_open()
    return value._reader._original


# SHIM-UNTIL-S14: admin/ctl/paper_clock_binding reads these names (_FUNCTION_NAMES,
# _GLOBAL_NAMES) and paper_service reads _CLOCK_STORAGE; they carry no checks.
def _require_original_clock_class() -> None:
    return None


_CONSTRUCTED: tuple[()] = ()
_ISSUED: tuple[()] = ()
_CLOCK_NAMESPACES: tuple[()] = ()
_CLOCK_STORAGE = vars(NativePaperClockBundle)["__dict__"]
_CLOCK_METADATA = NativePaperClockBundle.require_current_metadata
_CLOCK_ORIGIN_FIELDS: tuple[()] = ()
_CLOCK_STORAGE_FIELDS: frozenset[str] = frozenset()
_CLOSED_ISSUANCE = object()


# One completed defining-module declaration; never a type/callback registration.
_NATIVE_PAPER_CLOCK_PORTS = _DECLARE_NATIVE_PAPER_CLOCK()


def _complete_paper_service_clock() -> object:
    from trader.admin.ctl.paper_clock_binding import _DECLARE_PAPER_SERVICE_CLOCK  # noqa: PLC0415 -- Exact defining completion after original clock bodies/ports.

    return _DECLARE_PAPER_SERVICE_CLOCK()


_PAPER_SERVICE_CLOCK_ORIGINALS = _complete_paper_service_clock()
