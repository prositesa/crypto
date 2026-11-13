"""Native additive Binance clock bootstrap for Phase 4 preparation.

Only this composition layer couples the actual memory owner, raw Binance reads
and market metering. Runtime consumers receive this fixed service and reader. It
grants no current ENTRY, source authentication or durable recovery authority.
Supplied transport/clock/budgets are borrowed; only probe sessions are owned.
"""

import copyreg
import sys
from asyncio import Lock, current_task
from collections.abc import Awaitable, Callable, Mapping
from contextvars import ContextVar, Token
from dataclasses import dataclass
from types import FunctionType, MethodType
from typing import Any, Protocol
from weakref import WeakKeyDictionary, ref

from trader.adapters.base.transport import (
    HttpSession,
    HttpTransport,
    RequestRefusedError,
    Secret,
    SessionTransport,
    _native_request_signer_type,
)
from trader.adapters.binance.adapter import (
    BinanceAdapter,
    ReadCredentials,
    _checked_budgets,
    _TimeProbe,
)
from trader.adapters.binance.budget import WeightBudget
from trader.adapters.binance.client import ReadClient
from trader.adapters.binance.endpoints import SERVER_TIME, HostKind
from trader.adapters.binance.market_client import BinanceMarketClient, ExchangeNow
from trader.adapters.binance.parse_market import parse_server_time
from trader.adapters.binance.parsing import ParseFailure
from trader.adapters.binance.settings import BinanceReadSettings
from trader.marketdata.clock_sync import RestTimeSource
from trader.marketdata.restmeter import MeteredRest
from trader.risk.clock_source import (
    ClockInstallStale,
    ClockProbeInstalled,
    OwnedClockConfig,
    _copy_clock_policy,
)
from trader.risk.durable_repository import DurableRiskRepository
from trader.risk.memory_store import (
    InvalidCommit,
    MemoryRiskRepository,
    OwnedClockController,
    _capture_owned_clock_callbacks,
    _owned_clock_callback_functions,
    _require_owned_clock_callbacks,
    _require_owned_clock_controller,
)
from trader.store.repos.risk_publication import RiskPublicationRepository
from trader_domain.clock import (
    MAX_CONSECUTIVE_FAILURES,
    NS_PER_MS,
    Clock,
    ClockOffsetPolicy,
    ClockOffsetUnavailableError,
    OffsetEstimate,
    SampleRejectedError,
    TimeSourceError,
)
from trader_domain.clock_service import (
    ClockRefreshResult,
    OwnedClockRound,
    OwnedClockService,
    OwnedExchangeTime,
    OwnedRoundStop,
)
from trader_domain.market_quality import RestRttWindow
from trader_domain.outcomes import ClassifiedOutcome, ExchangeReadError, OutcomeClass
from trader_domain.risk_reservations import ReservationLedger
from trader_domain.risk_state import RiskState
from trader_domain.venues import VenueId
from trader_domain.virtual_account import VirtualAccountConfig


def _settings(original: BinanceReadSettings) -> BinanceReadSettings:
    if type(original) is not BinanceReadSettings:
        raise TypeError("an exact BinanceReadSettings is required")
    try:
        raw = dict(original.__dict__)
        extra = original.__pydantic_extra__
    except AttributeError as exc:
        raise ValueError("original settings storage must be complete") from exc
    if (
        set(raw) != set(BinanceReadSettings.model_fields)
        or any(type(key) is not str for key in raw)
        or extra is not None
    ):
        raise ValueError("original settings fields must be complete and exact")
    # This check precedes all model reconstruction, including default filling.
    raw["clock_policy"] = _copy_clock_policy(original.clock_policy)
    for name, value in raw.items():
        if name == "clock_policy":
            continue
        if (
            name in {"spot_origin", "coin_m_origin", "spot_weight_limit_per_minute"}
            and value is None
        ):
            continue
        expected: type[object]
        if name in {"futures_origin", "spot_origin", "coin_m_origin"}:
            expected = str
        elif name == "ip_weight_fraction":
            expected = float
        elif name == "sync_clock_on_connect":
            expected = bool
        else:
            expected = int
        if type(value) is not expected:
            raise TypeError("settings fields require their original native scalar types")
    copied = BinanceReadSettings.model_validate(raw, strict=True)
    if any(
        type(value) is not type(getattr(copied, name)) or value != getattr(copied, name)
        for name, value in raw.items()
    ):
        raise ValueError("settings must not require normalization or default repair")
    return copied


def effective_binance_clock_settings(
    settings: BinanceReadSettings, *, clock_policy: ClockOffsetPolicy
) -> BinanceReadSettings:
    """Validate both originals before applying the market configuration's policy.

    In particular, an invalid read policy cannot be hidden by the replacement.
    No resources, clock readings or source requests are made here.
    """
    checked_settings = _settings(settings)
    checked_policy = _copy_clock_policy(clock_policy)
    values = dict(checked_settings.__dict__)
    values["clock_policy"] = checked_policy
    return BinanceReadSettings.model_validate(values, strict=True)


class _InvalidationCell:
    def __init__(self) -> None:
        self._owner: OwnedClockController | None = None

    def bind(self, owner: OwnedClockController) -> None:
        if self._owner is not None:
            raise RuntimeError("clock invalidation binding is already complete")
        self._owner = owner

    def invalidate(self) -> None:
        if self._owner is None:
            raise RuntimeError("clock bootstrap is incomplete")
        self._owner.invalidate()


@dataclass(slots=True)
class _Operation:
    # Private resource state, never a published source/evidence graph.
    task: object
    complete: bool = False
    probe: _TimeProbe | None = None


class _Provider:
    def __init__(self) -> None:
        self._owner: OwnedClockController | None = None
        self._sync: RestTimeSource | None = None
        self._operation: ContextVar[_Operation | None] = ContextVar("clock_operation", default=None)
        self._reading: ContextVar[bool] = ContextVar("clock_reading", default=False)

    def bind(self, owner: OwnedClockController, metered: MeteredRest) -> None:
        if self._owner is not None or self._sync is not None:
            raise RuntimeError("clock provider binding is already complete")
        self._owner = owner
        self._sync = RestTimeSource(metered)

    def reject_reentry(self) -> None:
        if self._operation.get() is not None or self._reading.get():
            raise RuntimeError("nested or inherited clock measurement is refused")

    def begin(self) -> Token[_Operation | None]:
        self.reject_reentry()
        task = current_task()
        if task is None:
            raise RuntimeError("clock measurement needs its actual owning task")
        return self._operation.set(_Operation(task))

    def activate(self, probe: _TimeProbe | None = None) -> None:
        operation = self._operation.get()
        if operation is None or operation.task is not current_task():
            raise RuntimeError("clock operation has no owning task")
        operation.probe = probe
        operation.complete = True

    def pause(self) -> None:
        operation = self._operation.get()
        if operation is not None:
            operation.complete = False

    def end(self, token: Token[_Operation | None]) -> None:
        self._operation.reset(token)

    async def server_time_ms(self) -> int:
        sync = self._sync
        if sync is None:
            raise RuntimeError("clock provider bootstrap is incomplete")
        operation = self._operation.get()
        if operation is not None and (
            operation.task is not current_task() or not operation.complete
        ):
            raise RuntimeError("incomplete or inherited clock context is refused")
        if self._reading.get():
            raise RuntimeError("reentrant clock source read is refused")
        token = self._reading.set(True)
        try:
            if operation is not None and operation.probe is not None:
                return await operation.probe.server_time_ms()
            return await sync.server_time_ms()
        finally:
            self._reading.reset(token)


class _OwnedExchangeTime:
    def __init__(self, owner: OwnedClockController, clock: Clock) -> None:
        self._owner = owner
        self._clock = clock

    def estimate(self) -> OffsetEstimate:
        return self._owner.estimate()

    def corrected_utc_ns(self) -> int:
        estimate = self.estimate()
        if not estimate.usable_for_signing or estimate.offset_ns is None:
            raise ClockOffsetUnavailableError(
                "no usable clock offset: " + ", ".join(reason.value for reason in estimate.reasons)
            )
        return self._clock.now_utc_ns() + estimate.offset_ns

    def signing_timestamp_ms(self) -> int:
        estimate = self.estimate()
        if (
            not estimate.usable_for_signing
            or estimate.offset_ns is None
            or estimate.uncertainty_ns is None
        ):
            raise ClockOffsetUnavailableError(
                "no usable clock offset: " + ", ".join(reason.value for reason in estimate.reasons)
            )
        moment_ns = self._clock.now_utc_ns() + estimate.offset_ns - estimate.uncertainty_ns
        return moment_ns // NS_PER_MS


def _refresh_result(result: ClockProbeInstalled | ClockInstallStale) -> ClockRefreshResult:
    if type(result) is ClockProbeInstalled:
        return ClockRefreshResult.INSTALLED
    if type(result) is ClockInstallStale:
        return ClockRefreshResult.STALE
    raise TypeError("unknown actual clock publication result")


class _BinanceClockService:
    def __init__(
        self,
        *,
        owner: OwnedClockController,
        provider: _Provider,
        reader: _OwnedExchangeTime,
        settings: BinanceReadSettings,
        transport: HttpTransport,
        client: ReadClient,
        clock_refused: Callable[[], None],
    ) -> None:
        self._owner = owner
        self._provider = provider
        self._reader = reader
        self._settings = settings
        self._transport = transport
        self._client = client
        self._clock_refused = clock_refused
        self._measurement = Lock()

    @property
    def source(self) -> VenueId:
        return VenueId.BINANCE

    @property
    def policy(self) -> ClockOffsetPolicy:
        return self._owner.capture().snapshot.policy

    @property
    def exchange_time(self) -> OwnedExchangeTime:
        return self._reader

    @property
    def clock_refused(self) -> Callable[[], None]:
        return self._clock_refused

    def estimate(self) -> OffsetEstimate:
        return self._reader.estimate()

    def invalidate(self) -> None:
        self._owner.invalidate()

    async def refresh_once(self) -> ClockRefreshResult:
        self._provider.reject_reentry()
        async with self._measurement:
            token = self._provider.begin()
            try:
                self._provider.activate()
                return _refresh_result(await self._owner.probe_once())
            finally:
                self._provider.end(token)

    async def refresh_round(self) -> OwnedClockRound:
        self._provider.reject_reentry()
        async with self._measurement:
            token = self._provider.begin()
            try:
                self._provider.activate()
                return await self._round()
            finally:
                self._provider.end(token)

    async def _round(self) -> OwnedClockRound:
        attempted = installed = stale = failed = rejected = consecutive = 0
        stop = OwnedRoundStop.COMPLETE
        while attempted < self._settings.clock_policy.sample_count:
            attempted += 1
            try:
                result = _refresh_result(await self._owner.probe_once())
            except TimeSourceError as error:
                failed += 1
                consecutive += 1
                if error.abort_round:
                    stop = OwnedRoundStop.SOURCE_ABORT
                    break
                if consecutive >= MAX_CONSECUTIVE_FAILURES:
                    stop = OwnedRoundStop.FAILURE_LIMIT
                    break
            except SampleRejectedError:
                rejected += 1
            else:
                if result is ClockRefreshResult.STALE:
                    stale += 1
                    stop = OwnedRoundStop.OWNER_CHANGED
                    break
                installed += 1
                consecutive = 0
        return OwnedClockRound(attempted, installed, stale, failed, rejected, stop, self.estimate())

    async def _read_time(self, session: HttpSession | None) -> int:
        payload = await self._client.get(SERVER_TIME, via=session)
        try:
            return parse_server_time(payload)
        except ParseFailure as failure:
            raise ExchangeReadError(
                SERVER_TIME.name,
                ClassifiedOutcome(OutcomeClass.INDETERMINATE, f"parse:{failure}", 200),
            ) from None

    def _open_session(self) -> HttpSession | None:
        if not isinstance(self._transport, SessionTransport):
            return None
        try:
            return self._transport.open_session(self._settings.futures_origin)
        except RequestRefusedError:
            return None

    async def calibrate_adapter(self) -> OffsetEstimate:
        self._provider.reject_reentry()
        async with self._measurement:
            token = self._provider.begin()
            session = None
            try:
                session = self._open_session()
                probe = _TimeProbe(lambda: self._read_time(session))
                # Keep the context incomplete throughout connection setup and
                # warm-up. Reentrant source use cannot borrow a half-built round.
                if session is not None:
                    await probe.warm_up()
                self._provider.activate(probe)
                report = await self._round()
            finally:
                self._provider.pause()
                try:
                    if session is not None:
                        await session.aclose()
                finally:
                    self._provider.end(token)
            if report.installed + report.stale_candidates == 0 and probe.last_error is not None:
                raise probe.last_error
            return report.estimate


class BinanceClockBundle:
    """Native complete construction; borrowed transport lifetime stays with caller.

    No donated owner/metered client, transport creation, request, clock read,
    session or hidden credential lookup occurs during construction. The bundle
    has no close operation: only later calibration sessions belong to it.
    """

    def __init__(
        self,
        *,
        settings: BinanceReadSettings,
        transport: HttpTransport,
        clock: Clock,
        budgets: Mapping[HostKind, WeightBudget],
        states: tuple[RiskState, ...],
        ledgers: tuple[ReservationLedger, ...],
        pending_virtual: tuple[VirtualAccountConfig, ...] = (),
    ) -> None:
        if hasattr(self, "_ready"):
            raise RuntimeError("clock bundle cannot be reinitialized")
        self._ready = False
        self._settings = _settings(settings)
        self._transport = transport
        self._clock = clock
        if any(type(host) is not HostKind for host in budgets):
            raise TypeError("budget mapping keys must be native HostKind values")
        self._budgets = _checked_budgets(budgets)
        cell, provider = _InvalidationCell(), _Provider()
        handler = cell.invalidate
        client = ReadClient(
            settings=self._settings,
            transport=transport,
            budgets=self._budgets,
            signer=None,
            on_clock_refused=handler,
        )
        repository = MemoryRiskRepository(
            states=states,
            ledgers=ledgers,
            pending_virtual=pending_virtual,
            clock_config=OwnedClockConfig(
                source=VenueId.BINANCE,
                policy=self._settings.clock_policy,
                clock=clock,
                time_source=provider,
            ),
        )
        owner = repository.clock_source()
        if type(owner) is not OwnedClockController or owner is not repository.clock_source():
            raise TypeError("bootstrap needs its actual repository clock controller")
        if owner.capture().source is not VenueId.BINANCE:
            raise ValueError("Binance bootstrap requires its actual BINANCE source")
        cell.bind(owner)
        reader = _OwnedExchangeTime(owner, clock)

        def exchange_now() -> ExchangeNow:
            estimate = reader.estimate()
            if (
                not estimate.usable_for_signing
                or estimate.offset_ns is None
                or estimate.uncertainty_ns is None
            ):
                raise ClockOffsetUnavailableError(
                    "no usable clock offset: "
                    + ", ".join(reason.value for reason in estimate.reasons)
                )
            now_ns = clock.now_utc_ns() + estimate.offset_ns
            uncertainty_ms = (estimate.uncertainty_ns + NS_PER_MS - 1) // NS_PER_MS
            return ExchangeNow(now_ms=now_ns // NS_PER_MS, uncertainty_ms=uncertainty_ms)

        market = BinanceMarketClient(
            client, budgets=self._budgets, clock=clock, exchange_now=exchange_now
        )
        window = RestRttWindow()
        metered = MeteredRest(market, clock, window)
        provider.bind(owner, metered)
        service = _BinanceClockService(
            owner=owner,
            provider=provider,
            reader=reader,
            settings=self._settings,
            transport=transport,
            client=client,
            clock_refused=handler,
        )
        self._repository = repository
        self._service = service
        self._reader = reader
        self._market = market
        self._metered = metered
        self._window = window
        self._cell = cell
        self._handler = handler
        self._raw_client = client
        self._ready = True

    def _require_ready(self) -> None:
        if not self._ready:
            raise RuntimeError("clock bundle bootstrap is incomplete")

    @property
    def repository(self) -> MemoryRiskRepository:
        """The actual single root created by this native composition."""
        self._require_ready()
        return self._repository

    @property
    def service(self) -> OwnedClockService:
        """The fixed L0-facing service; no mutable estimator is exposed."""
        self._require_ready()
        return self._service

    @property
    def exchange_time(self) -> OwnedExchangeTime:
        """Read-only corrected/signing source for this actual owner."""
        self._require_ready()
        return self._reader

    @property
    def market(self) -> BinanceMarketClient:
        """The actual unsigned market facade around the fixed raw client."""
        self._require_ready()
        return self._market

    @property
    def metered_rest(self) -> MeteredRest:
        """The one wrapper whose successful small reads feed the shared window."""
        self._require_ready()
        return self._metered

    @property
    def rtt_window(self) -> RestRttWindow:
        """The actual window shared by this composition."""
        self._require_ready()
        return self._window

    def new_signed_read_client(self, *, credentials: ReadCredentials) -> ReadClient:
        """Make a distinct read client; no I/O, key lookup, reveal or raw mutation."""
        self._require_ready()
        signer_type = _native_request_signer_type()
        if type(credentials) is not ReadCredentials:
            raise TypeError("explicit ReadCredentials are required")
        try:
            signing_key, api_key = credentials.signing_key, credentials.api_key
        except AttributeError as exc:
            raise ValueError("credential fields must be complete") from exc
        if type(api_key) is not Secret or not callable(getattr(signing_key, "sign", None)):
            raise TypeError("opaque signing key and Secret API key are required")
        signer = signer_type(signing_key, api_key, self._reader, self._settings.recv_window_ms)
        return ReadClient(
            settings=self._settings,
            transport=self._transport,
            budgets=self._budgets,
            signer=signer,
            on_clock_refused=self._handler,
        )

    def new_adapter(self, *, credentials: ReadCredentials | None) -> BinanceAdapter:
        """Build an adapter from this bundle's actual bindings, without a request.

        The caller must explicitly choose a public or credentialed adapter and
        retain the existing sole transport lifetime owner.
        """
        self._require_ready()
        client = (
            self._raw_client
            if credentials is None
            else self.new_signed_read_client(credentials=credentials)
        )
        return BinanceAdapter(
            self._settings,
            self._transport,
            self._clock,
            read_client=client,
            clock_service=self._service,
        )


class NativeFinancialUnavailableError(ValueError):
    """No native publication exists; not permission to initialize or ignore corruption."""


class BinanceNativeClockParts:
    """Actual unsigned provider inputs; no repository, estimates or financial state donated."""

    def __init__(
        self,
        *,
        settings: BinanceReadSettings,
        transport: HttpTransport,
        clock: Clock,
        budgets: Mapping[HostKind, WeightBudget],
    ) -> None:
        self._settings = _settings(settings)
        self._transport = transport
        self._clock = clock
        if any(type(host) is not HostKind for host in budgets):
            raise TypeError("budget mapping keys must be native HostKind values")
        self._budgets = _checked_budgets(budgets)
        cell, provider = (_InvalidationCell(), _Provider())
        handler = cell.invalidate
        self._handler = handler
        self._cell, self._provider = cell, provider
        self._client = ReadClient(
            settings=self._settings,
            transport=transport,
            budgets=self._budgets,
            signer=None,
            on_clock_refused=handler,
        )

    @property
    def clock_config(self) -> OwnedClockConfig:
        return OwnedClockConfig(
            source=VenueId.BINANCE,
            policy=self._settings.clock_policy,
            clock=self._clock,
            time_source=self._provider,
        )


class _NativeFinancialOwner(Protocol):
    @property
    def repository(self) -> DurableRiskRepository: ...

    @property
    def _store(self) -> RiskPublicationRepository: ...


class DurableBinanceClockBundle:
    """Lend the actual service-restored financial root to its original public provider."""

    @property
    def financial(self) -> _NativeFinancialOwner:
        self._require_ready()
        return self._financial

    def __init__(self, *, parts: BinanceNativeClockParts, financial: _NativeFinancialOwner) -> None:
        if type(parts) is not BinanceNativeClockParts or hasattr(self, "_ready"):
            raise TypeError("NATIVE_CLOCK_PARTS_REQUIRED")
        self._ready = False
        self._settings, self._transport, self._clock = (
            parts._settings,  # noqa: SLF001 -- Same concrete native provider/Store/controller graph.
            parts._transport,  # noqa: SLF001 -- Same concrete native provider/Store/controller graph.
            parts._clock,  # noqa: SLF001 -- Same concrete native provider/Store/controller graph.
        )
        self._budgets = parts._budgets  # noqa: SLF001 -- Same concrete native provider/Store/controller graph.
        cell, provider, client = parts._cell, parts._provider, parts._client  # noqa: SLF001 -- Same concrete native provider/Store/controller graph.
        handler, transport, clock = parts._handler, parts._transport, parts._clock  # noqa: SLF001 -- Same concrete native provider/Store/controller graph.
        self._financial = financial
        repository = self._financial.repository
        if (
            type(repository) is not DurableRiskRepository
            or type(financial._store) is not RiskPublicationRepository  # noqa: SLF001 -- Same concrete native provider/Store/controller graph.
            or repository._store._source is not financial._store  # noqa: SLF001 -- Same concrete native provider/Store/controller graph.
            or repository._store._writer is not financial._store.owner  # noqa: SLF001 -- Same concrete native provider/Store/controller graph.
            or financial._store.owner.clock is not clock  # noqa: SLF001 -- Same concrete native provider/Store/controller graph.
        ):
            raise TypeError("NATIVE_CLOCK_FINANCIAL_ROOT_REQUIRED")
        owner = repository.clock_source()
        if type(owner) is not OwnedClockController or owner is not repository.clock_source():
            raise TypeError("bootstrap needs its actual repository clock controller")
        if (
            owner._repository is not repository  # noqa: SLF001 -- Same concrete native provider/Store/controller graph.
            or owner._clock is not clock  # noqa: SLF001 -- Same concrete native provider/Store/controller graph.
            or owner._time_source is not provider  # noqa: SLF001 -- Same concrete native provider/Store/controller graph.
        ):
            raise TypeError("NATIVE_CLOCK_PROVIDER_ROOT_CHANGED")
        if owner.capture().source is not VenueId.BINANCE:
            raise ValueError("Binance bootstrap requires its actual BINANCE source")
        cell.bind(owner)
        reader = _OwnedExchangeTime(owner, clock)

        def exchange_now() -> ExchangeNow:
            estimate = reader.estimate()
            if (
                not estimate.usable_for_signing
                or estimate.offset_ns is None
                or estimate.uncertainty_ns is None
            ):
                raise ClockOffsetUnavailableError(
                    "no usable clock offset: "
                    + ", ".join(reason.value for reason in estimate.reasons)
                )
            now_ns = clock.now_utc_ns() + estimate.offset_ns
            uncertainty_ms = (estimate.uncertainty_ns + NS_PER_MS - 1) // NS_PER_MS
            return ExchangeNow(now_ms=now_ns // NS_PER_MS, uncertainty_ms=uncertainty_ms)

        market = BinanceMarketClient(
            client, budgets=self._budgets, clock=clock, exchange_now=exchange_now
        )
        window = RestRttWindow()
        metered = MeteredRest(market, clock, window)
        provider.bind(owner, metered)
        service = _BinanceClockService(
            owner=owner,
            provider=provider,
            reader=reader,
            settings=self._settings,
            transport=transport,
            client=client,
            clock_refused=handler,
        )
        self._repository = repository
        self._service = service
        self._reader = reader
        self._market = market
        self._metered = metered
        self._window = window
        self._cell = cell
        self._handler = handler
        self._raw_client = client
        self._ready = True

    def _require_ready(self) -> None:
        if not self._ready:
            raise RuntimeError("clock bundle bootstrap is incomplete")

    @property
    def repository(self) -> "DurableRiskRepository":
        """The actual single root created by this native composition."""
        self._require_ready()
        return self._repository

    @property
    def service(self) -> OwnedClockService:
        """The fixed L0-facing service; no mutable estimator is exposed."""
        self._require_ready()
        return self._service

    @property
    def exchange_time(self) -> OwnedExchangeTime:
        """Read-only corrected/signing source for this actual owner."""
        self._require_ready()
        return self._reader

    @property
    def market(self) -> BinanceMarketClient:
        """The actual unsigned market facade around the fixed raw client."""
        self._require_ready()
        return self._market

    @property
    def metered_rest(self) -> MeteredRest:
        """The one wrapper whose successful small reads feed the shared window."""
        self._require_ready()
        return self._metered

    @property
    def rtt_window(self) -> RestRttWindow:
        """The actual window shared by this composition."""
        self._require_ready()
        return self._window


def build_binance_clock_bundle(
    *,
    settings: BinanceReadSettings,
    transport: HttpTransport,
    clock: Clock,
    budgets: Mapping[HostKind, WeightBudget],
    states: tuple[RiskState, ...],
    ledgers: tuple[ReservationLedger, ...],
    pending_virtual: tuple[VirtualAccountConfig, ...] = (),
) -> BinanceClockBundle:
    """Construct the native ready bundle; all injected resource lifetimes are borrowed."""
    return BinanceClockBundle(
        settings=settings,
        transport=transport,
        clock=clock,
        budgets=budgets,
        states=states,
        ledgers=ledgers,
        pending_virtual=pending_virtual,
    )


# Frozen defining-module operations, without constructing another clock owner.
_PAPER_FUNDING_CLOCK_METHODS = tuple(
    (kind, name, vars(kind)[name])
    for kind, names in (
        (_OwnedExchangeTime, ("__init__", "estimate", "corrected_utc_ns")),
        (OwnedClockController, ("capture", "estimate")),
        (BinanceClockBundle, ("__init__", "_require_ready")),
        (DurableBinanceClockBundle, ("__init__", "_require_ready")),
    )
    for name in names
)


# Finite defining completion; no clock estimate, instance or permission is issued.
def _complete_paper_service_parts() -> object:
    from trader.store.runtime import _DECLARE_PAPER_SERVICE_PARTS  # noqa: PLC0415 -- Exact EOF completion after the original Parts property exists.

    return _DECLARE_PAPER_SERVICE_PARTS()


_PAPER_SERVICE_PARTS_ORIGINALS = _complete_paper_service_parts()


def _provider_base_values() -> tuple[Any, ...]:
    """Complete fixed provider construction and its actual active calibration family."""
    scope = globals()
    raw_type, raw_get, raw_vars = (type, object.__getattribute__, vars)
    raw_any, raw_tuple, raw_id, raw_zip = (any, tuple, id, zip)
    raw_len, raw_dict, raw_set, raw_str = (len, dict, frozenset, str)
    method_type, function_type, weak_ref = (MethodType, FunctionType, ref)
    error = InvalidCommit
    provider_type, operation_type, service_type = (_Provider, _Operation, _BinanceClockService)
    rest_type, metered_type, market_type, client_type = (
        RestTimeSource,
        MeteredRest,
        BinanceMarketClient,
        ReadClient,
    )
    (probe_type,) = (_TimeProbe,)
    clock_owner_type = OwnedClockController
    task_now = current_task
    capture_callbacks, require_callbacks = (
        _capture_owned_clock_callbacks,
        _require_owned_clock_callbacks,
    )
    helper_functions = (_owned_clock_callback_functions, capture_callbacks, require_callbacks)
    require_controller = _require_owned_clock_controller
    provider_init, provider_bind = (provider_type.__init__, provider_type.bind)
    provider_reject, provider_begin = (provider_type.reject_reentry, provider_type.begin)
    provider_activate, provider_pause, provider_end = (
        provider_type.activate,
        provider_type.pause,
        provider_type.end,
    )
    service_init = service_type.__init__
    original_read_time = raw_vars(service_type)["_read_time"]
    parse_failure = ParseFailure
    exchange_error, classified, outcome_class = (ExchangeReadError, ClassifiedOutcome, OutcomeClass)
    probe_init = probe_type.__init__
    probe_server = probe_type.server_time_ms
    probe_warm = probe_type.warm_up
    read_send = raw_vars(client_type)["_send"]
    read_request, read_signed, read_admit, read_interpret = (
        raw_vars(client_type)["_request"],
        raw_vars(client_type)["_signed"],
        raw_vars(client_type)["_admit"],
        raw_vars(client_type)["_interpret"],
    )
    market_translate, market_fail, market_whole = (
        raw_vars(market_type)["_translate"],
        raw_vars(market_type)["_fail"],
        raw_vars(market_type)["_whole"],
    )
    meter_note = raw_vars(metered_type)["_note"]
    rest_scope, market_scope = (
        rest_type.server_time_ms.__globals__,
        raw_vars(market_type)["_get"].__globals__,
    )
    market_error, time_error, aborting_faults = (
        rest_scope["MarketRestError"],
        rest_scope["TimeSourceError"],
        rest_scope["_ABORTING_FAULTS"],
    )
    read_error, transport_closed = (
        market_scope["ExchangeReadError"],
        market_scope["TransportClosedError"],
    )
    market_fault, no_endpoint, transport_rule = (
        market_scope["MarketRestFault"],
        market_scope["RULE_NOT_IN_TABLE"],
        market_scope["RULE_TRANSPORT_CLOSED"],
    )
    market_endpoints = market_scope["MARKET_ENDPOINTS"]
    endpoint, parse_time, host_fapi = (
        SERVER_TIME,
        parse_server_time,
        MeteredRest.fetch_server_time.__globals__["HOST_FAPI"],
    )
    modules, sys_scope, module_type = (sys.modules, vars(sys), type(sys))
    module = modules[__name__]
    records: WeakKeyDictionary[Any, Any] = WeakKeyDictionary()
    required_fields = raw_set(
        ("_owner", "_sync", "_operation", "_reading", "_provider_origin", "_provider_binding")
    )
    classes: list[Any] = []
    roles: list[Any] = []
    operands: list[Any] = []
    aliases = (
        ("_Provider", _Provider),
        ("_Operation", _Operation),
        ("_BinanceClockService", _BinanceClockService),
        ("RestTimeSource", RestTimeSource),
        ("MeteredRest", MeteredRest),
        ("BinanceMarketClient", BinanceMarketClient),
        ("ReadClient", ReadClient),
        ("_TimeProbe", _TimeProbe),
        ("_capture_owned_clock_callbacks", _capture_owned_clock_callbacks),
        ("_require_owned_clock_callbacks", _require_owned_clock_callbacks),
        ("_owned_clock_callback_functions", _owned_clock_callback_functions),
        ("_require_owned_clock_controller", _require_owned_clock_controller),
    )
    return (
        scope,
        raw_type,
        raw_get,
        raw_vars,
        raw_any,
        raw_tuple,
        raw_id,
        raw_zip,
        raw_len,
        raw_dict,
        raw_set,
        raw_str,
        method_type,
        function_type,
        weak_ref,
        error,
        provider_type,
        operation_type,
        service_type,
        rest_type,
        metered_type,
        market_type,
        client_type,
        probe_type,
        clock_owner_type,
        task_now,
        capture_callbacks,
        require_callbacks,
        helper_functions,
        require_controller,
        provider_init,
        provider_bind,
        provider_reject,
        provider_begin,
        provider_activate,
        provider_pause,
        provider_end,
        service_init,
        original_read_time,
        parse_failure,
        exchange_error,
        classified,
        outcome_class,
        probe_init,
        probe_server,
        probe_warm,
        read_send,
        read_request,
        read_signed,
        read_admit,
        read_interpret,
        market_translate,
        market_fail,
        market_whole,
        meter_note,
        rest_scope,
        market_scope,
        market_error,
        time_error,
        aborting_faults,
        read_error,
        transport_closed,
        market_fault,
        no_endpoint,
        transport_rule,
        market_endpoints,
        endpoint,
        parse_time,
        host_fapi,
        modules,
        sys_scope,
        module_type,
        module,
        records,
        required_fields,
        classes,
        roles,
        operands,
        aliases,
    )


def _provider_session_values(values: tuple[Any, ...]) -> Callable[..., Any]:
    capture_callbacks, require_callbacks, raw_get, raw_type, raw_dict, raw_tuple = values

    def session_values(session: object) -> tuple[Any, ...] | None:
        if session is None:
            return None
        send = capture_callbacks(session, ("send",))
        close = capture_callbacks(session, ("aclose",))
        require_callbacks(send)
        require_callbacks(close)
        own = send[5]
        links = raw_tuple(
            (name, own[name])
            for name in ("_bundle", "_original", "_transport", "_holder")
            if raw_type(own) is raw_dict and name in own
        )
        original = own.get("_original") if raw_type(own) is raw_dict and "_bundle" in own else None
        inner_send = None if original is None else capture_callbacks(original, ("send",))
        inner_close = None if original is None else capture_callbacks(original, ("aclose",))
        for callback in (inner_send, inner_close):
            if callback is not None:
                require_callbacks(callback)
        inner_own: Any = None if inner_send is None else inner_send[5]
        inner_links = raw_tuple(
            (name, inner_own[name])
            for name in ("_transport", "_holder")
            if raw_type(inner_own) is raw_dict and name in inner_own
        )
        close_callback = raw_get(session, "aclose")
        return send, close, close_callback, links, inner_send, inner_close, inner_links

    return session_values


def _provider_session_guard(values: tuple[Any, ...]) -> Callable[..., Any]:
    require_callbacks, error, raw_any = values

    def session_current(snapshot_value: object, *, closing: bool = False) -> None:
        snapshot: Any = snapshot_value
        if snapshot is None:
            return
        send, close, _callback, links, inner_send, inner_close, inner_links = snapshot
        selected = close if closing else send
        require_callbacks(selected)
        if not closing:
            require_callbacks(close)
        own = selected[5]
        if raw_any(own.get(name) is not value for name, value in links):
            raise error("clock provider original session binding required")
        inner = inner_close if closing else inner_send
        if inner is not None:
            require_callbacks(inner)
            if not closing:
                require_callbacks(inner_close)
            if raw_any(inner[5].get(name) is not value for name, value in inner_links):
                raise error("clock provider original physical session binding required")

    return session_current


def _provider_session_close(values: tuple[Any, ...]) -> Callable[..., Any]:
    session_current, error, base_exception = values

    async def session_close(
        snapshot_value: object, subject: BaseException | None, row_value: object
    ) -> None:
        snapshot: Any = snapshot_value
        row: Any = row_value
        if snapshot is None:
            failure = error("clock provider original physical close unavailable")
            if row.get("close_failure") is None:
                row["close_failure"] = failure
            if subject is None:
                raise failure
            return
        try:
            session_current(snapshot, closing=True)
            await snapshot[2]()
        except base_exception as failure:
            if row.get("close_failure") is None:
                row["close_failure"] = failure
            if subject is None:
                raise

    return session_close


def _provider_make_read(values: tuple[Any, ...]) -> Callable[[], Awaitable[int]]:
    (
        guard,
        bound,
        provider,
        operation_row,
        operation,
        service_origin,
        self,
        raw_type,
        method_type,
        callback,
        original_read_time,
        client_get,
        session,
        parse_time,
        parse_failure,
        exchange_error,
        endpoint,
        classified,
        outcome_class,
        session_snapshot,
        session_current,
        base_exception,
        runtime_error,
    ) = values

    async def read_time() -> int:
        guard()
        bound(provider)
        row = operation_row(provider, operation)
        service_origin(self, provider)
        session_current(session_snapshot)
        try:
            if raw_type(callback) is method_type and callback.__func__ is original_read_time:
                values = bound(provider)
                payload = await client_get(provider, values[4], session)
                session_current(session_snapshot)
                guard()
                bound(provider)
                try:
                    value: int = parse_time(payload)
                except parse_failure as failure:
                    raise exchange_error(
                        endpoint.name,
                        classified(outcome_class.INDETERMINATE, f"parse:{failure}", 200),
                    ) from None
            else:
                value = await callback(session)
                session_current(session_snapshot)
            guard()
            bound(provider)
            operation_row(provider, operation)
            service_origin(self, provider)
        except base_exception as primary:
            try:
                session_current(session_snapshot)
            except runtime_error as refusal:
                if row.get("read_failure") is None:
                    row["read_failure"] = primary
                if row.get("refusal") is None:
                    row["refusal"] = refusal
            raise
        return value

    return read_time


def _provider_build_carrier(values: tuple[Any, ...]) -> Callable[..., Any]:
    (error,) = values

    def carrier(_value: object) -> None:
        raise error("clock provider origin is not a callable operation")

    return carrier


def _provider_build_originals(values: tuple[Any, ...]) -> Callable[..., Any]:
    (
        raw_any,
        aliases,
        error,
        raw_type,
        module,
        module_type,
        sys_scope,
        modules,
        raw_vars,
        scope,
        classes,
        raw_len,
        roles,
        raw_zip,
        operands,
    ) = values

    def originals() -> None:
        if raw_any((scope.get(name) is not value for name, value in aliases)):
            raise error("clock provider original aliases required")
        if (
            raw_type(module) is not module_type
            or sys_scope.get("modules") is not modules
            or modules.get("trader.admin.ctl.clock_service") is not module
            or (raw_vars(module) is not scope)
        ):
            raise error("clock provider original module required")
        for owner, layout, mro in classes:
            now = raw_vars(owner)
            if (
                raw_len(now) != raw_len(layout)
                or owner.__mro__ is not mro
                or raw_any((now.get(name) is not value for name, value in layout))
            ):
                raise error("clock provider original class required")
        for fn, code, namespace, closure, cells, defaults, keywords in roles:
            if (
                fn.__code__ is not code
                or fn.__globals__ is not namespace
                or fn.__closure__ is not closure
                or (fn.__defaults__ is not defaults)
                or (fn.__kwdefaults__ is not keywords)
                or raw_any(
                    (
                        cell.cell_contents is not value
                        for cell, value in raw_zip(closure or (), cells, strict=True)
                    )
                )
            ):
                raise error("clock provider original defining operation required")
        for namespace, builtin, name, present, value in operands:
            if (name in namespace) is not present or (
                namespace.get(name) is not value if present else builtin.get(name) is not value
            ):
                raise error("clock provider original consumed operand required")

    return originals


def _provider_build_guard(values: tuple[Any, ...]) -> Callable[..., Any]:
    originals, original_code, scope, error = values

    def guard() -> None:
        if originals.__code__ is not original_code or originals.__globals__ is not scope:
            raise error("clock provider original definition checker required")
        originals()

    return guard


def _provider_build_issued(values: tuple[Any, ...]) -> Callable[..., Any]:
    (
        raw_type,
        provider_type,
        error,
        raw_get,
        raw_dict,
        raw_any,
        raw_set,
        required_fields,
        records,
        method_type,
        carrier,
        raw_str,
    ) = values

    def issued(provider_value: object) -> tuple[Any, Any, Any, Any]:
        provider: Any = provider_value
        if raw_type(provider) is not provider_type:
            raise error("clock provider original instance required")
        own = raw_get(provider, "__dict__")
        if (
            raw_type(own) is not raw_dict
            or raw_any(raw_type(name) is not raw_str for name in own)
            or raw_set(own) != required_fields
        ):
            raise error("clock provider original storage required")
        row = records.get(provider)
        origin = own["_provider_origin"]
        if (
            row is None
            or row[0]() is not origin
            or raw_type(origin) is not method_type
            or (origin.__func__ is not carrier)
        ):
            raise error("clock provider original construction required")
        operation, reading, active, services = origin.__self__
        if own["_operation"] is not operation or own["_reading"] is not reading:
            raise error("clock provider original ContextVars required")
        return (operation, reading, active, services)

    return issued


def _provider_build_checked_callbacks(values: tuple[Any, ...]) -> Callable[..., Any]:
    raw_type, error, raw_get, raw_tuple, raw_vars, raw_any, capture_callbacks, function_type = (
        values
    )

    def checked_callbacks(value_value: object, kind_value: object) -> tuple[Any, ...]:
        value: Any = value_value
        kind: Any = kind_value
        if raw_type(value) is not kind:
            raise error("clock provider original delegated owner required")
        own = raw_get(value, "__dict__")
        names = raw_tuple(
            (name for name, fn in raw_vars(kind).items() if raw_type(fn) is function_type)
        )
        if raw_any(name in own for name in names):
            raise error("clock provider delegated operation shadowed")
        snapshot: tuple[Any, ...] = capture_callbacks(value, names)
        return snapshot

    return checked_callbacks


def _provider_build_bound(values: tuple[Any, ...]) -> Callable[..., Any]:
    (
        issued,
        raw_get,
        records,
        raw_type,
        method_type,
        carrier,
        error,
        require_callbacks,
        require_controller,
    ) = values

    def bound(provider_value: object) -> tuple[Any, ...]:
        provider: Any = provider_value
        issued(provider)
        own = raw_get(provider, "__dict__")
        row = records.get(provider)
        origin = own["_provider_binding"]
        if (
            row is None
            or row[1] is None
            or row[1]() is not origin
            or (raw_type(origin) is not method_type)
            or (origin.__func__ is not carrier)
        ):
            raise error("clock provider original binding required")
        values: tuple[Any, ...] = origin.__self__
        (
            owner,
            sync,
            metered,
            market,
            client,
            clock,
            window,
            transport,
            settings,
            callbacks,
            repository,
        ) = values
        for snapshot in callbacks:
            require_callbacks(snapshot)
        if (
            own["_owner"] is not owner
            or own["_sync"] is not sync
            or raw_get(sync, "__dict__").get("_rest") is not metered
            or (raw_get(metered, "__dict__").get("_inner") is not market)
            or (raw_get(metered, "__dict__").get("_clock") is not clock)
            or (raw_get(metered, "__dict__").get("_window") is not window)
            or (raw_get(market, "__dict__").get("_client") is not client)
            or (raw_get(client, "__dict__").get("_transport") is not transport)
            or (raw_get(client, "__dict__").get("_settings") is not settings)
        ):
            raise error("clock provider original delegated graph required")
        require_controller(owner, repository)
        return values

    return bound


def _provider_build_operation_row(values: tuple[Any, ...]) -> Callable[..., Any]:
    issued, raw_id, raw_type, operation_type, task_now, error = values

    def operation_row(provider_value: object, operation_value: object) -> dict[str, Any]:
        provider: Any = provider_value
        operation: Any = operation_value
        context, _reading, active, _services = issued(provider)
        row = active.get(raw_id(operation))
        if (
            raw_type(operation) is not operation_type
            or row is None
            or row["operation"] is not operation
            or (context.get() is not operation)
            or (operation.task is not row["task"])
            or (operation.task is not task_now())
        ):
            raise error("clock provider original active operation required")
        if row.get("refusal") is not None:
            primary = row.get("read_failure")
            if primary is not None:
                raise primary
            raise error("clock provider original session custody refused") from row["refusal"]
        checked: dict[str, Any] = row
        return checked

    return operation_row


def _provider_build_service_origin(values: tuple[Any, ...]) -> Callable[..., Any]:
    (
        issued,
        raw_id,
        raw_get,
        raw_type,
        method_type,
        carrier,
        error,
        raw_any,
        require_callbacks,
        service_index,
    ) = values

    def service_origin(
        service_value: object, provider_value: object = None
    ) -> tuple[object, Callable[[HttpSession | None], Awaitable[int]]]:
        service: Any = service_value
        weak = service_index.get(raw_id(service))
        if weak is None:
            raise error("clock provider original service construction required")
        origin = weak()
        if raw_type(origin) is not method_type or origin.__func__ is not carrier:
            raise error("clock provider original service construction required")
        original_provider, original_fields, read_callback, callback_snapshots = origin.__self__
        for callback_snapshot in callback_snapshots:
            require_callbacks(callback_snapshot)
        _context, _reading, _active, services = issued(original_provider)
        if services.get(raw_id(service)) is not weak:
            raise error("clock provider original service membership required")
        own = raw_get(service, "__dict__")
        if own.get("_provider_service_origin") is not origin:
            raise error("clock provider original service storage required")
        if (provider_value is not None and original_provider is not provider_value) or raw_any(
            (own.get(name) is not value for name, value in original_fields)
        ):
            raise error("clock provider original service binding required")
        callback: Callable[[HttpSession | None], Awaitable[int]] = read_callback
        return original_provider, callback

    return service_origin


def _provider_build_client_get(values: tuple[Any, ...]) -> Callable[..., Any]:
    (
        guard,
        bound,
        endpoint,
        read_request,
        read_signed,
        raw_get,
        read_admit,
        read_send,
        read_interpret,
    ) = values

    async def client_get(provider_value: object, client_value: object, via_value: object) -> object:
        provider: Any = provider_value
        client: Any = client_value
        via: Any = via_value
        guard()
        bound(provider)
        operation = endpoint.name
        request = read_request(client, operation, endpoint, ())
        if endpoint.signed:
            request = read_signed(client, operation, request)
        budget = raw_get(client, "__dict__")["_budgets"][endpoint.host]
        ticket = read_admit(client, operation, budget, endpoint, symbol_given=False)
        response = await read_send(client, operation, budget, ticket, request, via)
        guard()
        bound(provider)
        interpreted: object = read_interpret(client, operation, budget, ticket, response, endpoint)
        return interpreted

    return client_get


def _provider_build_sync_read(values: tuple[Any, ...]) -> Callable[..., Any]:
    (
        raw_any,
        market_endpoints,
        market_fail,
        market_fault,
        no_endpoint,
        client_get,
        read_error,
        guard,
        bound,
        market_translate,
        endpoint,
        transport_closed,
        transport_rule,
        market_whole,
        meter_note,
        host_fapi,
        market_error,
        time_error,
        aborting_faults,
        parse_time,
    ) = values

    async def sync_read(provider_value: object, values_value: object) -> int:
        provider: Any = provider_value
        values: Any = values_value
        (
            _owner,
            _sync,
            metered,
            market,
            client,
            clock,
            _window,
            _transport,
            _settings,
            _callbacks,
            _repository,
        ) = values
        try:
            began = clock.monotonic_ns()
            if not raw_any(endpoint is row for row in market_endpoints.values()):
                raise market_fail(
                    market, market_fault.REJECTED, "unlisted_endpoint", no_endpoint
                ) from None
            try:
                payload = await client_get(provider, client, None)
            except read_error as failure:
                guard()
                bound(provider)
                raise market_translate(market, endpoint, failure, symbol_given=False) from None
            except transport_closed:
                guard()
                bound(provider)
                raise market_fail(
                    market, market_fault.UNREACHABLE, endpoint.name, transport_rule
                ) from None
            guard()
            bound(provider)
            moment: int = market_whole(market, endpoint, lambda: parse_time(payload))
            guard()
            bound(provider)
            meter_note(metered, host_fapi, began)
        except market_error as failure:
            raise time_error(
                f"the exchange time could not be read: {failure.fault.value}",
                abort_round=failure.fault in aborting_faults,
            ) from failure
        else:
            return moment

    return sync_read


def _provider_build_construct(values: tuple[Any, ...]) -> Callable[..., Any]:
    (
        guard,
        raw_type,
        provider_type,
        records,
        error,
        provider_init,
        method_type,
        carrier,
        weak_ref,
        raw_get,
    ) = values

    class _Constructor:
        def __init__(self: object) -> None:
            actual: Any = self
            guard()
            if raw_type(actual) is not provider_type or actual in records:
                raise error("clock provider original constructor required")
            provider_init(actual)
            active: dict[int, Any] = {}
            services: dict[int, Any] = {}
            own = raw_get(actual, "__dict__")
            origin = method_type(carrier, (own["_operation"], own["_reading"], active, services))
            own["_provider_origin"], own["_provider_binding"] = (origin, None)
            records[actual] = (weak_ref(origin), None)

    return _Constructor.__init__


def _provider_build_bind(values: tuple[Any, ...]) -> Callable[..., Any]:
    (
        guard,
        issued,
        provider_bind,
        raw_type,
        clock_owner_type,
        error,
        raw_get,
        require_controller,
        checked_callbacks,
        metered_type,
        market_type,
        client_type,
        capture_callbacks,
        rest_type,
        method_type,
        carrier,
        records,
        weak_ref,
    ) = values

    def bind(self_value: object, owner: OwnedClockController, metered: MeteredRest) -> None:
        self: Any = self_value
        guard()
        issued(self)
        if self._owner is not None or self._sync is not None:
            provider_bind(self, owner, metered)
            return
        if raw_type(owner) is not clock_owner_type:
            raise error("clock provider exact original controller required")
        owner_raw = raw_get(owner, "__dict__")
        require_controller(owner, owner_raw["_repository"])
        metered_snapshot = checked_callbacks(metered, metered_type)
        meter_raw = raw_get(metered, "__dict__")
        market, clock, window = (meter_raw["_inner"], meter_raw["_clock"], meter_raw["_window"])
        market_snapshot = checked_callbacks(market, market_type)
        client = raw_get(market, "__dict__")["_client"]
        client_snapshot = checked_callbacks(client, client_type)
        client_raw = raw_get(client, "__dict__")
        transport, settings = (client_raw["_transport"], client_raw["_settings"])
        callbacks = (
            metered_snapshot,
            market_snapshot,
            client_snapshot,
            capture_callbacks(clock, ("monotonic_ns", "now_utc_ns", "now_utc")),
            capture_callbacks(window, ("add",)),
            capture_callbacks(transport, ("send",)),
        )
        provider_bind(self, owner, metered)
        sync = self._sync
        sync_snapshot = checked_callbacks(sync, rest_type)
        origin = method_type(
            carrier,
            (
                owner,
                sync,
                metered,
                market,
                client,
                clock,
                window,
                transport,
                settings,
                (*callbacks, sync_snapshot),
                owner_raw["_repository"],
            ),
        )
        self._provider_binding = origin
        records[self] = (records[self][0], weak_ref(origin))

    return bind


def _provider_build_reject(values: tuple[Any, ...]) -> Callable[..., Any]:
    guard, issued, provider_reject = values

    def reject(self_value: object) -> None:
        self: Any = self_value
        guard()
        issued(self)
        provider_reject(self)

    return reject


def _provider_build_begin(values: tuple[Any, ...]) -> Callable[..., Any]:
    guard, issued, provider_begin, raw_type, operation_type, task_now, error, raw_id = values

    def begin(self_value: object) -> Token[_Operation | None]:
        self: Any = self_value
        guard()
        context, _reading, active, _services = issued(self)
        token: Token[_Operation | None] = provider_begin(self)
        operation = context.get()
        if raw_type(operation) is not operation_type or operation.task is not task_now():
            raise error("clock provider original begin result required")
        active[raw_id(operation)] = {"operation": operation, "task": operation.task, "probe": None}
        return token

    return begin


def _provider_build_activate(values: tuple[Any, ...]) -> Callable[..., Any]:
    (
        guard,
        issued,
        task_now,
        provider_activate,
        operation_row,
        error,
        require_callbacks,
        service_origin,
    ) = values

    def activate(self_value: object, probe: _TimeProbe | None = None) -> None:
        self: Any = self_value
        guard()
        context, _reading, _active, _services = issued(self)
        operation = context.get()
        if operation is None or operation.task is not task_now():
            provider_activate(self, probe)
            return
        row = operation_row(self, operation)
        if probe is not None and row.get("probe") is not probe:
            raise error("clock provider original locally constructed probe required")
        if probe is not None:
            require_callbacks(row["probe_callbacks"])
            service_origin(row["service"], self)
        provider_activate(self, probe)

    return activate


def _provider_build_pause(values: tuple[Any, ...]) -> Callable[..., Any]:
    guard, issued, provider_pause = values

    def pause(self_value: object) -> None:
        self: Any = self_value
        guard()
        issued(self)
        provider_pause(self)

    return pause


def _provider_build_end(values: tuple[Any, ...]) -> Callable[..., Any]:
    guard, issued, provider_end, raw_id = values

    def end(self_value: object, token: Token[_Operation | None]) -> None:
        self: Any = self_value
        guard()
        context, _reading, active, _services = issued(self)
        operation = context.get()
        provider_end(self, token)
        if operation is not None:
            row = active.get(raw_id(operation))
            if row is not None and row["operation"] is operation:
                active.pop(raw_id(operation))

    return end


def _provider_build_server(values: tuple[Any, ...]) -> Callable[..., Any]:
    (
        guard,
        issued,
        bound,
        task_now,
        operation_row,
        error,
        require_callbacks,
        service_origin,
        probe_server,
        sync_read,
    ) = values

    async def server(self_value: object) -> int:
        self: Any = self_value
        guard()
        context, reading, _active, _services = issued(self)
        sync = self._sync
        if sync is None:
            raise RuntimeError("clock provider bootstrap is incomplete")
        values = bound(self)
        operation = context.get()
        if operation is not None and (operation.task is not task_now() or not operation.complete):
            raise RuntimeError("incomplete or inherited clock context is refused")
        if reading.get():
            raise RuntimeError("reentrant clock source read is refused")
        row = None if operation is None else operation_row(self, operation)
        token = reading.set(True)
        try:
            if operation is not None and operation.probe is not None:
                if row is None or row.get("probe") is not operation.probe:
                    raise error("clock provider original active probe required")
                require_callbacks(row["probe_callbacks"])
                service_origin(row["service"], self)
                result: int = await probe_server(operation.probe)
            else:
                result = await sync_read(self, values)
            guard()
            bound(self)
            return result
        finally:
            reading.reset(token)

    return server


def _provider_build_construct_service(values: tuple[Any, ...]) -> Callable[..., Any]:
    (
        guard,
        issued,
        bound,
        error,
        service_init,
        raw_get,
        capture_callbacks,
        require_callbacks,
        raw_tuple,
        method_type,
        carrier,
        raw_id,
        weak_ref,
        service_index,
    ) = values

    class _Constructor:
        def __init__(
            self: object,
            *,
            owner: OwnedClockController,
            provider: _Provider,
            reader: _OwnedExchangeTime,
            settings: BinanceReadSettings,
            transport: HttpTransport,
            client: ReadClient,
            clock_refused: Callable[[], None],
        ) -> None:
            actual: Any = self
            guard()
            _context, _reading, _active, services = issued(provider)
            values = bound(provider)
            if owner is not values[0] or client is not values[4] or transport is not values[7]:
                raise error("clock provider original service inputs required")
            service_init(
                actual,
                owner=owner,
                provider=provider,
                reader=reader,
                settings=settings,
                transport=transport,
                client=client,
                clock_refused=clock_refused,
            )
            own = raw_get(actual, "__dict__")
            if any(
                name in own
                for name in (
                    "_read_time",
                    "_open_session",
                    "_round",
                    "estimate",
                    "_provider_service_origin",
                )
            ):
                raise error("clock provider original service callback storage required")
            snapshots = (
                capture_callbacks(actual, ("_read_time", "_open_session", "_round", "estimate")),
                capture_callbacks(own["_measurement"], ("__aenter__", "__aexit__")),
            )
            for snapshot in snapshots:
                require_callbacks(snapshot)
            callback = raw_get(actual, "_read_time")
            fields = raw_tuple(
                (name, own[name])
                for name in (
                    "_owner",
                    "_provider",
                    "_reader",
                    "_settings",
                    "_transport",
                    "_client",
                    "_clock_refused",
                    "_measurement",
                )
            )
            origin = method_type(carrier, (provider, fields, callback, snapshots))
            own["_provider_service_origin"] = origin
            key = raw_id(actual)

            def retired(weak_value: object) -> None:
                weak: Any = weak_value
                if services.get(key) is weak:
                    services.pop(key)
                if service_index.get(key) is weak:
                    service_index.pop(key)

            services[key] = service_index[key] = weak_ref(origin, retired)

    return _Constructor.__init__


def _provider_build_calibrate(values: tuple[Any, ...]) -> Callable[..., Any]:
    (
        guard,
        issued,
        service_origin,
        probe_warm,
        parse_failure,
        capture_callbacks,
        bound,
        exchange_error,
        endpoint,
        outcome_class,
        raw_type,
        method_type,
        operation_row,
        classified,
        make_read,
        probe_type,
        error,
        client_get,
        parse_time,
        original_read_time,
        session_values,
        session_current,
        session_close,
        current_error,
        base_exception,
        runtime_error,
        reject,
        begin,
        activate,
        pause,
        end,
    ) = values

    async def calibrate(self_value: object) -> OffsetEstimate:
        self: Any = self_value
        guard()
        provider, callback = service_origin(self)
        reject(provider)
        async with self._measurement:
            token = begin(provider)
            session = None
            session_snapshot = None
            operation = issued(provider)[0].get()
            operation_state = operation_row(provider, operation)
            try:
                service_origin(self, provider)
                session = self._open_session()
                session_snapshot = session_values(session)

                def make_probe() -> _TimeProbe:
                    guard()
                    bound(provider)
                    operation = issued(provider)[0].get()
                    row = operation_row(provider, operation)
                    service_origin(self, provider)
                    if row.get("probe") is not None:
                        raise error("clock provider original calibration probe already constructed")
                    read_time = make_read(
                        (
                            guard,
                            bound,
                            provider,
                            operation_row,
                            operation,
                            service_origin,
                            self,
                            raw_type,
                            method_type,
                            callback,
                            original_read_time,
                            client_get,
                            session,
                            parse_time,
                            parse_failure,
                            exchange_error,
                            endpoint,
                            classified,
                            outcome_class,
                            session_snapshot,
                            session_current,
                            base_exception,
                            runtime_error,
                        )
                    )
                    probe: _TimeProbe = probe_type(read_time)
                    row["probe"], row["service"] = (probe, self)
                    row["probe_callbacks"] = capture_callbacks(
                        probe, ("server_time_ms", "warm_up", "_read_time")
                    )
                    return probe

                probe = make_probe()
                if session is not None:
                    await probe_warm(probe)
                activate(provider, probe)
                report = await self._round()
            finally:
                subject_error = current_error()
                pause(provider)
                try:
                    if session is not None:
                        await session_close(session_snapshot, subject_error, operation_state)
                finally:
                    end(provider, token)
            if report.installed + report.stale_candidates == 0 and probe.last_error is not None:
                raise probe.last_error
            estimate: OffsetEstimate = report.estimate
            return estimate

    return calibrate


def _complete_clock_provider(
    _base: Callable[[], tuple[Any, ...]] = _provider_base_values,
    _read_builder: Callable[[tuple[Any, ...]], Callable[[], Awaitable[int]]] = _provider_make_read,
    _session_builders: tuple[Callable[[tuple[Any, ...]], Callable[..., Any]], ...] = (
        _provider_session_values,
        _provider_session_guard,
        _provider_session_close,
    ),
    _builders: tuple[Callable[[tuple[Any, ...]], Callable[..., Any]], ...] = (
        _provider_build_carrier,
        _provider_build_originals,
        _provider_build_guard,
        _provider_build_issued,
        _provider_build_checked_callbacks,
        _provider_build_bound,
        _provider_build_operation_row,
        _provider_build_service_origin,
        _provider_build_client_get,
        _provider_build_sync_read,
        _provider_build_construct,
        _provider_build_bind,
        _provider_build_reject,
        _provider_build_begin,
        _provider_build_activate,
        _provider_build_pause,
        _provider_build_end,
        _provider_build_server,
        _provider_build_construct_service,
        _provider_build_calibrate,
    ),
) -> None:
    (
        scope,
        raw_type,
        raw_get,
        raw_vars,
        raw_any,
        raw_tuple,
        raw_id,
        raw_zip,
        raw_len,
        raw_dict,
        raw_set,
        raw_str,
        method_type,
        function_type,
        weak_ref,
        error,
        provider_type,
        operation_type,
        service_type,
        rest_type,
        metered_type,
        market_type,
        client_type,
        probe_type,
        clock_owner_type,
        task_now,
        capture_callbacks,
        require_callbacks,
        helper_functions,
        require_controller,
        provider_init,
        provider_bind,
        provider_reject,
        provider_begin,
        provider_activate,
        provider_pause,
        provider_end,
        service_init,
        original_read_time,
        parse_failure,
        exchange_error,
        classified,
        outcome_class,
        probe_init,
        probe_server,
        probe_warm,
        read_send,
        read_request,
        read_signed,
        read_admit,
        read_interpret,
        market_translate,
        market_fail,
        market_whole,
        meter_note,
        _rest_scope,
        _market_scope,
        market_error,
        time_error,
        aborting_faults,
        read_error,
        transport_closed,
        market_fault,
        no_endpoint,
        transport_rule,
        market_endpoints,
        endpoint,
        parse_time,
        host_fapi,
        modules,
        sys_scope,
        module_type,
        module,
        records,
        required_fields,
        classes,
        roles,
        operands,
        aliases,
    ) = _base()
    service_index: dict[int, Any] = {}
    session_values = _session_builders[0](
        (capture_callbacks, require_callbacks, raw_get, raw_type, raw_dict, raw_tuple)
    )
    base_exception, runtime_error = BaseException, RuntimeError
    session_current = _session_builders[1]((require_callbacks, error, raw_any))
    session_close = _session_builders[2]((session_current, error, base_exception))
    current_error = sys_scope["exception"]
    make_read = _read_builder
    carrier = _builders[0]((error,))
    originals = _builders[1](
        (
            raw_any,
            aliases,
            error,
            raw_type,
            module,
            module_type,
            sys_scope,
            modules,
            raw_vars,
            scope,
            classes,
            raw_len,
            roles,
            raw_zip,
            operands,
        )
    )
    original_code: Any = originals.__code__
    guard = _builders[2]((originals, original_code, scope, error))
    issued = _builders[3](
        (
            raw_type,
            provider_type,
            error,
            raw_get,
            raw_dict,
            raw_any,
            raw_set,
            required_fields,
            records,
            method_type,
            carrier,
            raw_str,
        )
    )
    checked_callbacks = _builders[4](
        (raw_type, error, raw_get, raw_tuple, raw_vars, raw_any, capture_callbacks, function_type)
    )
    bound = _builders[5](
        (
            issued,
            raw_get,
            records,
            raw_type,
            method_type,
            carrier,
            error,
            require_callbacks,
            require_controller,
        )
    )
    operation_row = _builders[6]((issued, raw_id, raw_type, operation_type, task_now, error))
    service_origin = _builders[7](
        (
            issued,
            raw_id,
            raw_get,
            raw_type,
            method_type,
            carrier,
            error,
            raw_any,
            require_callbacks,
            service_index,
        )
    )
    client_get = _builders[8](
        (
            guard,
            bound,
            endpoint,
            read_request,
            read_signed,
            raw_get,
            read_admit,
            read_send,
            read_interpret,
        )
    )
    sync_read = _builders[9](
        (
            raw_any,
            market_endpoints,
            market_fail,
            market_fault,
            no_endpoint,
            client_get,
            read_error,
            guard,
            bound,
            market_translate,
            endpoint,
            transport_closed,
            transport_rule,
            market_whole,
            meter_note,
            host_fapi,
            market_error,
            time_error,
            aborting_faults,
            parse_time,
        )
    )
    construct = _builders[10](
        (
            guard,
            raw_type,
            provider_type,
            records,
            error,
            provider_init,
            method_type,
            carrier,
            weak_ref,
            raw_get,
        )
    )
    bind = _builders[11](
        (
            guard,
            issued,
            provider_bind,
            raw_type,
            clock_owner_type,
            error,
            raw_get,
            require_controller,
            checked_callbacks,
            metered_type,
            market_type,
            client_type,
            capture_callbacks,
            rest_type,
            method_type,
            carrier,
            records,
            weak_ref,
        )
    )
    reject = _builders[12]((guard, issued, provider_reject))
    begin = _builders[13](
        (guard, issued, provider_begin, raw_type, operation_type, task_now, error, raw_id)
    )
    activate = _builders[14](
        (
            guard,
            issued,
            task_now,
            provider_activate,
            operation_row,
            error,
            require_callbacks,
            service_origin,
        )
    )
    pause = _builders[15]((guard, issued, provider_pause))
    end = _builders[16]((guard, issued, provider_end, raw_id))
    server = _builders[17](
        (
            guard,
            issued,
            bound,
            task_now,
            operation_row,
            error,
            require_callbacks,
            service_origin,
            probe_server,
            sync_read,
        )
    )
    construct_service = _builders[18](
        (
            guard,
            issued,
            bound,
            error,
            service_init,
            raw_get,
            capture_callbacks,
            require_callbacks,
            raw_tuple,
            method_type,
            carrier,
            raw_id,
            weak_ref,
            service_index,
        )
    )
    calibrate = _builders[19](
        (
            guard,
            issued,
            service_origin,
            probe_warm,
            parse_failure,
            capture_callbacks,
            bound,
            exchange_error,
            endpoint,
            outcome_class,
            raw_type,
            method_type,
            operation_row,
            classified,
            make_read,
            probe_type,
            error,
            client_get,
            parse_time,
            original_read_time,
            session_values,
            session_current,
            session_close,
            current_error,
            base_exception,
            runtime_error,
            reject,
            begin,
            activate,
            pause,
            end,
        )
    )
    for name, fn in (
        ("__init__", construct),
        ("bind", bind),
        ("reject_reentry", reject),
        ("begin", begin),
        ("activate", activate),
        ("pause", pause),
        ("end", end),
        ("server_time_ms", server),
    ):
        fn.__name__, fn.__qualname__ = (name, "_Provider." + name)
        setattr(provider_type, name, fn)
    for name, fn in (("__init__", construct_service), ("calibrate_adapter", calibrate)):
        fn.__name__, fn.__qualname__ = (name, "_BinanceClockService." + name)
        setattr(service_type, name, fn)
    inspected = (
        provider_type,
        operation_type,
        service_type,
        rest_type,
        metered_type,
        market_type,
        client_type,
        probe_type,
        clock_owner_type,
    )
    for kind in inspected:
        vars(copyreg)["_slotnames"](kind)
    classes.extend((kind, raw_tuple(raw_vars(kind).items()), kind.__mro__) for kind in inspected)
    functions: list[Any] = [
        make_read,
        session_values,
        session_current,
        session_close,
        carrier,
        originals,
        guard,
        issued,
        checked_callbacks,
        bound,
        operation_row,
        service_origin,
        client_get,
        sync_read,
        construct,
        bind,
        reject,
        begin,
        activate,
        pause,
        end,
        server,
        construct_service,
        calibrate,
        provider_init,
        provider_bind,
        provider_reject,
        provider_begin,
        provider_activate,
        provider_pause,
        provider_end,
        service_init,
        probe_init,
        *helper_functions,
        require_controller,
        parse_time,
    ]
    for kind in inspected:
        for fn in raw_vars(kind).values():
            if raw_type(fn) is function_type:
                functions.append(fn)
            elif raw_type(fn) in (staticmethod, classmethod):
                functions.append(fn.__func__)
            elif raw_type(fn) is property:
                functions.extend(fn for fn in (fn.fget, fn.fset, fn.fdel) if fn is not None)
    original_code = originals.__code__
    roles.extend(
        (
            fn,
            fn.__code__,
            fn.__globals__,
            fn.__closure__,
            raw_tuple(cell.cell_contents for cell in fn.__closure__ or ()),
            fn.__defaults__,
            fn.__kwdefaults__,
        )
        for fn in functions
    )
    operands.extend(
        (
            fn.__globals__,
            fn.__builtins__,
            name,
            name in fn.__globals__,
            fn.__globals__.get(name) if name in fn.__globals__ else fn.__builtins__.get(name),
        )
        for fn in functions
        for name in fn.__code__.co_names
    )
    original_code = originals.__code__


_complete_clock_provider()
del _provider_session_values, _provider_session_guard, _provider_session_close
del _complete_clock_provider
del (
    _provider_base_values,
    _provider_make_read,
    _provider_build_carrier,
    _provider_build_originals,
    _provider_build_guard,
    _provider_build_issued,
    _provider_build_checked_callbacks,
    _provider_build_bound,
    _provider_build_operation_row,
    _provider_build_service_origin,
    _provider_build_client_get,
    _provider_build_sync_read,
    _provider_build_construct,
    _provider_build_bind,
    _provider_build_reject,
    _provider_build_begin,
    _provider_build_activate,
    _provider_build_pause,
    _provider_build_end,
    _provider_build_server,
    _provider_build_construct_service,
    _provider_build_calibrate,
)
