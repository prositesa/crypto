"""Native additive Binance clock bootstrap for Phase 4 preparation.

Only this composition layer couples the actual memory owner, raw Binance reads
and market metering. Runtime consumers receive this fixed service and reader. It
grants no current ENTRY, source authentication or durable recovery authority.
Supplied transport/clock/budgets are borrowed; only probe sessions are owned.
"""

from asyncio import Lock, current_task
from collections.abc import Callable, Mapping
from contextvars import ContextVar, Token
from dataclasses import dataclass
from typing import Protocol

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
    MemoryRiskRepository,
    OwnedClockController,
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
            # This call's own in-flight error, never a caller's handled one.
            subject: BaseException | None = None
            try:
                session = self._open_session()
                probe = _TimeProbe(lambda: self._read_time(session))
                # Keep the context incomplete throughout connection setup and
                # warm-up. Reentrant source use cannot borrow a half-built round.
                if session is not None:
                    await probe.warm_up()
                self._provider.activate(probe)
                report = await self._round()
            except BaseException as error:
                subject = error
                raise
            finally:
                # A close failure never replaces an error already in flight; it
                # stays recorded on that error as the secondary cleanup cause.
                self._provider.pause()
                try:
                    if session is not None:
                        try:
                            await session.aclose()
                        except BaseException as failure:
                            if subject is None:
                                raise
                            subject.add_note(
                                f"CLOCK_SESSION_CLOSE_SECONDARY:{type(failure).__name__}"
                            )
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
