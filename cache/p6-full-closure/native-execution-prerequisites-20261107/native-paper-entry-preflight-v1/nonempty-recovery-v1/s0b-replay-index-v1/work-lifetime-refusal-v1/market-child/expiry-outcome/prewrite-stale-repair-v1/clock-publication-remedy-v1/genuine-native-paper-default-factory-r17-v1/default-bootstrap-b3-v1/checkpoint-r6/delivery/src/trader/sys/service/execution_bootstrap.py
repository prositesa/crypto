"""Consumed service lifetime for existing-only native execution inputs.

Public transport creation uses the existing closed Binance composition helpers.
It does not make a credentialed adapter. Other venues require their actual MV21
sources; a Binance public hub never stands in for another venue or active account.
"""

from __future__ import annotations

import asyncio
import sys
import weakref
from contextlib import asynccontextmanager
from dataclasses import dataclass
from types import CellType, CodeType, FunctionType, ModuleType
from typing import TYPE_CHECKING, Protocol, cast

from trader.adapters.base.sbox_verbs import SboxGateReader, StreamHub
from trader.adapters.base.transport import (
    HttpTransport,
    PatternScrubber,
    StreamSettings,
    TransportKind,
    create_stream_transport,
    create_transport,
)
from trader.adapters.binance.adapter import default_budgets
from trader.adapters.binance.endpoints import HostKind
from trader.adapters.binance.parse_stream import BinanceStreamDecoder
from trader.adapters.binance.stream_names import BinanceStreamCatalog
from trader.admin.ctl import paper_clock_binding
from trader.admin.ctl.clock_service import (
    BinanceClockBundle,
    BinanceNativeClockParts,
    DurableBinanceClockBundle,
    NativeFinancialUnavailableError,
)
from trader.admin.ctl.market_real_wiring import (
    PRODUCTION_STREAM_ORIGINS,
    AsyncioWaiter,
    BinanceMarketWiring,
    BudgetRateSink,
    SystemJitter,
    rest_pool_probe,
)
from trader.admin.ctl.market_source import BinanceMarketSource, build_binance_market_source
from trader.admin.ctl.market_wiring import MarketConfig, MarketRuntime
from trader.admin.ctl.public_settings import production_read_settings
from trader.config.keys import (
    REGISTERED_KEYS,
    RUNTIME_DB_BUSY_TIMEOUT_MS,
    RUNTIME_DB_WAL_AUTOCHECKPOINT_PAGES,
)
from trader.config.native_runtime import ConfigurationHistoryAbsentError
from trader.config.settings import Settings
from trader.marketdata.session import HubConfig, HubParts, MarketHub
from trader.risk.durable_state import decode_state
from trader.store import SqliteGradeRecord, core_database_settings
from trader.store import runtime as store_runtime
from trader.store.repos.risk_publication import RiskPublicationRepository
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service import paper_service  # noqa: TC001 -- Complete the actual declaring module before the closed binding bridge; a TYPE-only import would leave a healthy factory unavailable.
from trader.sys.service.gate_timeouts import GateTimeouts
from trader.sys.service.oms_runtime import AsyncOmsRuntime, ExecutionFactory, ExecutionInputs
from trader.sys.service.operating_reader import NativeOperatingReader
from trader.sys.service.retained_job import RetainedJob
from trader.sys.service.risk_wiring import DurableRiskPublication
from trader.sys.service.runtime_config import (
    NativeRuntimeConfiguration,
)
from trader.sys.service.runtime_inputs import (
    RuntimeInputs,
    RuntimeInputsPendingError,
    RuntimeInputsUnavailableError,
)
from trader.sys.service.sbox_channel import (
    NativeImageChannelProfile,
    NativeImageRegistry,
    NativeReadOpener,
)
from trader_domain.clock import ClockOffsetUnavailableError, SystemClock, TimeSourceError
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.market_models import Listing
from trader_domain.market_ports import MarketRestError
from trader_domain.market_quality import Admission
from trader_domain.outcomes import ExchangeReadError
from trader_domain.venues import (
    _NATIVE_SEGMENT_SUPPLIER,
    InstrumentKey,
    VenueId,
    _native_segment_operations,
)

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable, Mapping

    from trader.adapters.base.face_context import RegistryInput
    from trader.adapters.binance.budget import WeightBudget
    from trader.adapters.binance.settings import BinanceReadSettings
    from trader.execution.engine import ExecutionReport
    from trader.execution.intake import IntakeResult
    from trader.execution.settings_writes import SettingsOutcome
    from trader.store.connection import WriterConnection
    from trader.store.migrate import SchemaFact
    from trader.sys.service.paper_runtime import NativePaperRuntime
    from trader.sys.service.paper_service import NativePaperService
    from trader_domain.clock import Clock
    from trader_domain.market_models import StreamHost
    from trader_domain.risk_inputs import InstrumentRiskListing
    from trader_domain.risk_intent import TradeIntent
    from trader_domain.stream_seam import StreamTransport


def _startup_wait(settings: Settings) -> int:
    keys = tuple(key for key in REGISTERED_KEYS if key.name == "exec.report_wait_ms")
    if len(keys) != 1:
        raise RuntimeInputsUnavailableError("REGISTERED_EXECUTION_STARTUP_WAIT_REQUIRED")
    value = settings.get(keys[0])
    if type(value) is not int or value <= 0:
        raise RuntimeInputsUnavailableError("REGISTERED_EXECUTION_STARTUP_WAIT_REFUSED")
    return value


def _observe_close(task: asyncio.Task[None]) -> None:
    if not task.cancelled():
        task.exception()


def restore_durable_binance_clock_bundle(
    *,
    settings: BinanceReadSettings,
    transport: HttpTransport,
    clock: Clock,
    budgets: Mapping[HostKind, WeightBudget],
    store: ExecutionStoreRuntime,
) -> DurableBinanceClockBundle:
    """Actual service native restoration, never a lower-layer callback or donated root."""
    if type(store) is not ExecutionStoreRuntime or store.clock is not clock:
        raise TypeError("NATIVE_CLOCK_SAME_STORE_REQUIRED")
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        pass
    else:
        raise ValueError("DURABLE_CLOCK_STARTUP_WORKER_REQUIRED")
    parts = BinanceNativeClockParts(
        settings=settings, transport=transport, clock=clock, budgets=budgets
    )
    owner = store.core_writer

    def restore(writer: WriterConnection) -> DurableRiskPublication:
        if writer is not owner._writer or owner.clock is not clock:  # noqa: SLF001 -- Original actual owning callback.
            raise ValueError("NATIVE_CLOCK_WRITER_CHANGED")
        with writer.transaction():
            current = RiskPublicationRepository(owner).load_snapshot()
            if current is None:
                raise NativeFinancialUnavailableError("NATIVE_FINANCIAL_PUBLICATION_UNAVAILABLE")
            restored = decode_state(current)
            if len(restored.books) != 1:
                raise ValueError("NATIVE_FINANCIAL_BOOK_REQUIRED")
            book = restored.books[0]
            financial = DurableRiskPublication(
                owner, states=book.states, ledgers=(book.ledger,), clock_config=parts.clock_config
            )
            if financial.repository.financial_snapshot() != current:
                raise ValueError("NATIVE_FINANCIAL_RESTORE_CHANGED")
            return financial

    # The retained startup worker observes the original same Writer callback to
    # physical completion; product read/write waits are not altered.
    financial = owner.call(restore)
    return DurableBinanceClockBundle(parts=parts, financial=financial)


class _VaultState(Protocol):
    def state(self) -> str: ...


@dataclass(frozen=True, slots=True)
class NativePreflight:
    schema: SchemaFact
    grade: SqliteGradeRecord
    vault_state: str


def _paper_service_role(role: object) -> FunctionType:
    """Validate executable metadata, not origin; the fixed issuer checks origin next."""
    if type(role) is not tuple or len(role) != len(
        ("function", "code", "namespace", "cells", "values")
    ):
        raise RuntimeInputsUnavailableError("PAPER_SERVICE_BRIDGE_ORIGINALS_REQUIRED")
    function, code, namespace, cells, values = role
    if (
        type(function) is not FunctionType
        or function.__code__ is not code
        or function.__globals__ is not namespace
        or function.__closure__ is not cells
        or type(values) is not tuple
        or len(function.__closure__ or ()) != len(values)
        or any(
            cell.cell_contents is not value
            for cell, value in zip(function.__closure__ or (), values, strict=True)
        )
    ):
        raise RuntimeInputsUnavailableError("PAPER_SERVICE_BRIDGE_ORIGINALS_REQUIRED")
    return function


def _paper_service_operations() -> paper_service.NativePaperServiceOperations:
    """Authenticate the existing issued declaration BEFORE any bridge callback."""
    if (
        type(paper_clock_binding) is not ModuleType
        or type(store_runtime) is not ModuleType
        or sys.modules.get("trader.admin.ctl.paper_clock_binding") is not paper_clock_binding
        or sys.modules.get("trader.store.runtime") is not store_runtime
    ):
        raise RuntimeInputsUnavailableError("PAPER_SERVICE_BRIDGE_ORIGINALS_REQUIRED")
    declaration = paper_clock_binding._PAPER_SERVICE_BRIDGE_ORIGINALS  # noqa: SLF001 -- Defining-issued fourth fixed Store capsule, no current-consumer snapshot.
    kind = store_runtime._PaperServiceProviderDeclaration  # noqa: SLF001
    if type(declaration) is not kind or tuple.__len__(declaration) != len(
        ("tag", "namespace", "export", "image", "definitions", "operations", "checker")
    ):
        raise RuntimeInputsUnavailableError("PAPER_SERVICE_BRIDGE_ORIGINALS_REQUIRED")
    checker = _paper_service_role(tuple.__getitem__(declaration, 6))
    if checker is not store_runtime._PAPER_SERVICE_PROVIDER_CANONICAL:  # noqa: SLF001
        raise RuntimeInputsUnavailableError("PAPER_SERVICE_BRIDGE_ORIGINALS_REQUIRED")
    definitions, rows = tuple.__getitem__(declaration, 4), tuple.__getitem__(declaration, 5)
    if type(definitions) is not tuple or type(rows) is not tuple:
        raise RuntimeInputsUnavailableError("PAPER_SERVICE_BRIDGE_ORIGINALS_REQUIRED")
    for role in definitions:
        _paper_service_role(role)
    operations: dict[str, FunctionType] = {}
    for row in rows:
        if type(row) is not tuple or len(row) != len(("name", "role")) or type(row[0]) is not str:
            raise RuntimeInputsUnavailableError("PAPER_SERVICE_BRIDGE_ORIGINALS_REQUIRED")
        operations[row[0]] = _paper_service_role(row[1])
    checker(declaration)  # Actual private issued identity, not mere tuple equality.
    if operations.keys() != {"declare", "require"}:
        raise RuntimeInputsUnavailableError("PAPER_SERVICE_BRIDGE_ORIGINALS_REQUIRED")
    return cast("paper_service.NativePaperServiceOperations", operations["require"](declaration))


def _observe_paper_start(task: asyncio.Task[NativePaperRuntime | None]) -> None:
    if not task.cancelled():
        task.exception()


def _paper_keys(listing: Listing) -> tuple[InstrumentKey, ...]:
    """All actually listed contracts in the existing funded native profile scope."""
    if type(listing) is not Listing:
        raise RuntimeInputsUnavailableError("PAPER_CURRENT_USDM_LISTING_REQUIRED")
    segment_role: object = _NATIVE_SEGMENT_SUPPLIER
    segment_size = 7
    if type(segment_role) is not tuple or len(segment_role) != segment_size:
        raise RuntimeInputsUnavailableError("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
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
            for cell, value in zip(segment_current.__closure__ or (), segment_role[4], strict=True)
        )
    ):
        raise RuntimeInputsUnavailableError("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
    try:
        require_binance_segment, _ = segment_current()
    except ValueError as refusal:
        raise RuntimeInputsUnavailableError("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED") from refusal
    try:
        require_binance_segment(listing.venue)
    except ValueError:
        raise RuntimeInputsUnavailableError("PAPER_CURRENT_USDM_LISTING_REQUIRED") from None
    if listing.venue is not ContractVenue.USD_M:
        raise RuntimeInputsUnavailableError("PAPER_CURRENT_USDM_LISTING_REQUIRED")
    keys = tuple(
        InstrumentKey(record.venue, record.symbol)
        for record in listing.records
        if record.is_trading
        and record.family is ContractFamily.CRYPTO_PERPETUAL
        and record.quote_asset == "USDT"
        and record.margin_asset == "USDT"
    )
    if not keys:
        raise RuntimeInputsUnavailableError("PAPER_SUPPORTED_FUNDED_UNIVERSE_REQUIRED")
    return keys


class ProductionExecutionBootstrap:
    """Actual default factory and market owner; absence stays explicitly unavailable.

    Construction does no Store/network I/O. The service opens Store first and enters
    this public market lifetime before invoking the real ExecutionFactory. Original
    retained jobs keep borrowed Store/transports until actual worker completion.
    """

    def __init__(self, settings: Settings, store: ExecutionStoreRuntime) -> None:
        if type(settings) is not Settings or type(store) is not ExecutionStoreRuntime:
            raise TypeError("NATIVE_EXECUTION_BOOTSTRAP_OWNERS_REQUIRED")
        _paper_service_operations()  # Defining metadata only; no Store/network I/O.
        self._settings, self._store, self._clock = settings, store, store.clock
        self._public = BinanceMarketWiring.production(settings)
        self._config = self._public.market_settings()
        self._read = production_read_settings(settings)
        self.factory = ExecutionFactory(self.open_inputs)
        # Only the fixed protected IMAGE publication supplies expected-peer DATA.
        # Missing/unsafe publication refuses before socket I/O; it is not a slot.
        self._profile = NativeImageChannelProfile(settings, store.clock)
        self._metadata_timeouts = GateTimeouts.from_settings(settings, store.clock)
        self._registries = {
            venue: NativeImageRegistry(settings, store.clock, venue=venue)
            for venue in (VenueId.BINANCE, VenueId.BYBIT, VenueId.OKX)
        }
        self._registry_inputs: dict[VenueId, RegistryInput] = {}
        self._read_opener = NativeReadOpener(
            store.clock, profile_source=self._profile, purpose="gate.read"
        )
        self._stream_opener = NativeReadOpener(
            store.clock, profile_source=self._profile, purpose="stream.attach"
        )
        self.reads = SboxGateReader(self._read_opener, store.clock)
        self.streams = StreamHub(self._stream_opener, store.clock)
        self._preflight_job: RetainedJob[NativePreflight] | None = None
        self._preflight_result: NativePreflight | None = None
        self._preflight_vault: _VaultState | None = None
        self._restore: RetainedJob[DurableBinanceClockBundle | None] | None = None
        self._inputs_job: RetainedJob[RuntimeInputs] | None = None
        self.inputs: RuntimeInputs | None = None
        self._native_bundle: DurableBinanceClockBundle | None = None
        self._native_publication: DurableRiskPublication | None = None
        self._configuration: NativeRuntimeConfiguration | None = None
        self._reaping: asyncio.Task[None] | None = None
        self._closed = False
        self._entered = False
        self._market_closed = False
        self._market_error: BaseException | None = None
        self._http: HttpTransport | None = None
        self._streams: StreamTransport | None = None
        self._hub: MarketHub | None = None
        # These are actual constructor-owned public inputs, not a PAPER root.
        self._paper_public_bundle: BinanceClockBundle | DurableBinanceClockBundle | None = None
        self._paper_public_source: BinanceMarketSource | None = None
        self._paper_public_parts: BinanceNativeClockParts | None = None
        self._paper_budgets: Mapping[HostKind, WeightBudget] | None = None
        self._paper_waiter: AsyncioWaiter | None = None
        self._paper_startup: asyncio.Task[NativePaperRuntime | None] | None = None
        self._paper_service: NativePaperService | None = None
        self._paper_close: asyncio.Task[None] | None = None
        self._paper_public_read: asyncio.Task[InstrumentRiskListing] | None = None
        self._paper_deadline: int | None = None
        self._paper_ready_runtime: NativePaperRuntime | None = None
        # Created at this original constructor, before any child exists. The
        # startup task retains these exact closures before its first await.
        self._paper_publish, self._paper_select = _make_paper_child(self, settings, store)
        self._paper_child_roles = _capture_paper_child_roles(
            (self._paper_publish, self._paper_select)
        )

    async def start_paper(self) -> NativePaperRuntime | None:
        """Observe one birth and its first deadline; late completion is not admission."""
        _paper_bootstrap_definition()
        if self._closed or self._hub is None or self._paper_public_source is None:
            raise RuntimeInputsUnavailableError("PAPER_PUBLIC_STARTUP_OWNER_REQUIRED")
        if self._paper_startup is None:
            deadline = self._clock.monotonic_ns() + _startup_wait(self._settings) * 1_000_000
            publish, select = _paper_child_operations(self)
            roles = self._paper_child_roles
            self._paper_deadline = deadline
            task = asyncio.create_task(self._start_paper(publish, select, roles, deadline))
            self._paper_startup = task
            task.add_done_callback(_observe_paper_start)
        task = self._paper_startup
        deadline = self._paper_deadline
        if deadline is None:
            raise RuntimeInputsUnavailableError("PAPER_ORIGINAL_STARTUP_DEADLINE_REQUIRED")
        if task.done():
            return task.result()
        remaining = deadline - self._clock.monotonic_ns()
        if remaining <= 0:
            return None
        try:
            async with asyncio.timeout(remaining / 1_000_000_000):
                return await asyncio.shield(task)
        except TimeoutError:
            return task.result() if task.done() else None

    def paper_service_for_admin(self) -> NativePaperService | None:
        """Metadata-only access to the original child; no late first-seen nomination."""
        _paper_bootstrap_definition()
        return None if self._closed else _paper_child_operations(self)[1]()

    def paper_service_selector(self) -> Callable[[], NativePaperService | None]:
        """Capture this constructor's reader before startup at the Admin caller."""
        _paper_bootstrap_definition()
        select = _paper_child_operations(self)[1]
        select()
        return select

    async def submit_paper(self, intent: TradeIntent, *, deadline_ns: int) -> ExecutionReport:
        _paper_bootstrap_definition()
        service = _paper_child_operations(self)[1]()
        if self._closed or service is None or self._paper_ready_runtime is None:
            raise RuntimeInputsPendingError("PAPER_EXECUTION_STARTUP_REQUIRED")
        operations = _paper_service_operations()
        if operations.runtime(service) is not self._paper_ready_runtime:
            raise RuntimeInputsUnavailableError("PAPER_ORIGINAL_READY_RUNTIME_CHANGED")
        return await operations.submit(service, intent, deadline_ns=deadline_ns)

    async def evaluate_paper(self, intent: TradeIntent, *, deadline_ns: int) -> IntakeResult:
        _paper_bootstrap_definition()
        service = _paper_child_operations(self)[1]()
        if self._closed or service is None or self._paper_ready_runtime is None:
            raise RuntimeInputsPendingError("PAPER_EXECUTION_STARTUP_REQUIRED")
        operations = _paper_service_operations()
        if operations.runtime(service) is not self._paper_ready_runtime:
            raise RuntimeInputsUnavailableError("PAPER_ORIGINAL_READY_RUNTIME_CHANGED")
        return await operations.evaluate(service, intent, deadline_ns=deadline_ns)

    async def prepare_paper_settings(
        self, intent: TradeIntent, *, deadline_ns: int
    ) -> SettingsOutcome:
        _paper_bootstrap_definition()
        service = _paper_child_operations(self)[1]()
        if self._closed or service is None or self._paper_ready_runtime is None:
            raise RuntimeInputsPendingError("PAPER_EXECUTION_STARTUP_REQUIRED")
        operations = _paper_service_operations()
        if operations.runtime(service) is not self._paper_ready_runtime:
            raise RuntimeInputsUnavailableError("PAPER_ORIGINAL_READY_RUNTIME_CHANGED")
        return await operations.prepare_settings(service, intent, deadline_ns=deadline_ns)

    def _paper_listing(self, hub: MarketHub) -> tuple[Listing, tuple[InstrumentKey, ...]] | None:
        reads = _paper_service_operations().hub_reads(hub)
        if type(reads.clock) is not SystemClock or reads.clock is not self._clock:
            raise RuntimeInputsUnavailableError("PAPER_ORIGINAL_PHYSICAL_CLOCK_REQUIRED")
        listing = reads.listing(hub, ContractVenue.USD_M)
        if listing is None:
            return None
        keys = _paper_keys(listing)
        selected = {key.symbol for key in keys}
        now = reads.clock.monotonic_ns()
        age = reads.listing_age_ns(reads.tracker, ContractVenue.USD_M, now)
        if age is None or any(
            reads.admission(reads.tracker, record, now) is not Admission.SCORED
            for record in listing.records
            if record.symbol in selected
        ):
            return None  # Whole startup remains pending; no stale member is dropped.
        return listing, keys

    async def _read_paper_public(
        self, bundle: BinanceClockBundle | DurableBinanceClockBundle, hub: MarketHub
    ) -> InstrumentRiskListing:
        # Original public calibration owns the real budget/clock prerequisite.
        reads = _paper_service_operations().hub_reads(hub)
        before = reads.listing(hub, ContractVenue.USD_M)
        calibrated = await bundle.service.calibrate_adapter()
        if not calibrated.usable_for_signing:
            raise RuntimeInputsPendingError("PAPER_PUBLIC_CLOCK_UNAVAILABLE")
        if self.closed_now():
            raise RuntimeInputsPendingError("PAPER_PUBLIC_STARTUP_REVOKED")
        result = await bundle.market.fetch_instrument_risk(ContractVenue.USD_M)
        after = _paper_service_operations().hub_reads(hub).listing(hub, ContractVenue.USD_M)
        if after is not before:
            raise RuntimeInputsPendingError("PAPER_PUBLIC_LISTING_CHANGED_DURING_READ")
        return result

    async def _start_paper(
        self,
        publish: Callable[[NativePaperService], None],
        select: Callable[[], NativePaperService | None],
        roles: tuple[_PaperChildRole, ...],
        deadline: int,
    ) -> NativePaperRuntime | None:
        _paper_bootstrap_definition()
        _paper_child_roles_current(roles)
        hub, source, parts, waiter = (
            self._hub,
            self._paper_public_source,
            self._paper_public_parts,
            self._paper_waiter,
        )
        if hub is None or source is None or parts is None or waiter is None:
            raise RuntimeInputsUnavailableError("PAPER_PUBLIC_STARTUP_OWNER_REQUIRED")
        selected = None
        while not self.closed_now():
            remaining = deadline - self._clock.monotonic_ns()
            if remaining <= 0:
                return None
            reads = _paper_service_operations().hub_reads(hub)
            readiness = await reads.wait_until_ready(hub, remaining / 1_000_000_000)
            _paper_bootstrap_definition()
            _paper_child_roles_current(roles)
            select()
            if self.closed_now():
                return None
            if readiness.ready:
                selected = self._paper_listing(hub)
                if selected is not None:
                    break
            await waiter.wait_until(deadline)
        if selected is None or self.closed_now():
            return None
        public_read = self._paper_public_read
        if public_read is None or not public_read.done() or public_read.cancelled():
            raise RuntimeInputsPendingError("PAPER_PUBLIC_RISK_READ_UNAVAILABLE")
        failed = public_read.exception()
        if failed is not None:
            raise RuntimeInputsPendingError("PAPER_PUBLIC_RISK_READ_UNAVAILABLE") from failed
        listing, keys = selected
        operations = _paper_service_operations()
        if operations.hub_reads(hub).listing(hub, ContractVenue.USD_M) is not listing:
            raise RuntimeInputsPendingError("PAPER_STARTUP_LISTING_CHANGED")
        service = operations.kind(
            self._settings,
            self._store,
            public_source=source,
            public_parts=parts,
            wiring=self._public,
            keys=keys,
        )
        _paper_child_roles_current(roles)
        publish(service)  # Original constructor return, before the first child await.
        return await self._observe_paper_service(service, select, roles, deadline)

    async def _observe_paper_service(
        self,
        service: NativePaperService,
        select: Callable[[], NativePaperService | None],
        roles: tuple[_PaperChildRole, ...],
        deadline: int,
    ) -> NativePaperRuntime | None:
        while not self.closed_now():
            remaining = deadline - self._clock.monotonic_ns()
            if remaining <= 0:
                return None
            _paper_child_roles_current(roles)
            if select() is not service:
                raise RuntimeInputsUnavailableError("PAPER_ORIGINAL_CHILD_CHANGED")
            operations = _paper_service_operations()
            try:
                async with asyncio.timeout(remaining / 1_000_000_000):
                    runtime = await operations.start(service)
                    if runtime is None:
                        _paper_child_roles_current(roles)
                        await asyncio.sleep(0)
                        continue
                    _paper_bootstrap_definition()
                    _paper_child_roles_current(roles)
                    if select() is not service or self.closed_now():
                        return None
                    await _paper_service_operations().start_execution(service)
            except TimeoutError:
                return None
            _paper_bootstrap_definition()
            _paper_child_roles_current(roles)
            if (
                select() is not service
                or self.closed_now()
                or self._clock.monotonic_ns() >= deadline
            ):
                return None
            self._paper_ready_runtime = runtime
            return runtime
        return None

    async def _retire_paper(self) -> asyncio.CancelledError | None:
        cancelled_start: asyncio.CancelledError | None = None
        _paper_bootstrap_definition()
        service = _paper_child_operations(self)[1]()
        if service is not None:
            operations = _paper_service_operations()
            if self._paper_close is None:
                self._paper_close = asyncio.create_task(operations.close(service))
                self._paper_close.add_done_callback(_observe_close)
            await asyncio.shield(self._paper_close)
        startup = self._paper_startup
        if startup is not None:
            try:
                await asyncio.shield(startup)
            except asyncio.CancelledError as error:
                current = asyncio.current_task()
                if (
                    current is None
                    or current is not self._reaping
                    or current.cancelling() != 0
                    or not startup.done()
                    or not startup.cancelled()
                ):
                    raise
                # Service.close has completed above. Retain the original
                # startup cancellation while joining the remaining readers.
                cancelled_start = error
            except RuntimeInputsPendingError as error:
                if not startup.done() or startup.exception() is not error:
                    raise  # An observer failure is not a physically completed typed absence.
        if self._paper_public_read is not None:
            try:
                await asyncio.shield(self._paper_public_read)
            except (
                MarketRestError,
                ExchangeReadError,
                TimeSourceError,
                ClockOffsetUnavailableError,
                RuntimeInputsPendingError,
            ) as error:
                if (
                    not self._paper_public_read.done()
                    or self._paper_public_read.exception() is not error
                ):
                    raise
        return cancelled_start

    def _known_preflight(self) -> NativePreflight | None:
        return self._preflight_result

    async def prepare(self, vault: _VaultState) -> NativePreflight:
        if self._closed or (
            self._preflight_vault is not None and self._preflight_vault is not vault
        ):
            raise RuntimeInputsUnavailableError("NATIVE_PREFLIGHT_OWNER_REVOKED")
        if self._preflight_result is not None:
            return self._preflight_result
        self._preflight_vault = vault
        if self._preflight_job is None:
            wait = _startup_wait(self._settings)
            job = RetainedJob[NativePreflight](self._clock, wait_ms=wait)
            self._preflight_job = job

            def original_preflight() -> NativePreflight:
                if self._closed:
                    raise RuntimeInputsUnavailableError("NATIVE_PREFLIGHT_REVOKED")
                schema = self._store.open_writer(
                    core_database_settings(
                        self._settings.bootstrap.data_path(),
                        busy_timeout_ms=self._settings.get(RUNTIME_DB_BUSY_TIMEOUT_MS),
                        wal_autocheckpoint_pages=self._settings.get(
                            RUNTIME_DB_WAL_AUTOCHECKPOINT_PAGES
                        ),
                    ),
                    wait_for_dead_holder=True,
                )
                grade = self._store.grade()
                # Revocation cannot consume a fresh key descriptor after the
                # original Store open has physically completed.
                state = "UNKNOWN" if self.closed_now() else vault.state()
                return NativePreflight(schema, grade, state)

            job.start(
                original_preflight,
                deadline_ns=self._clock.monotonic_ns() + wait * 1_000_000,
            )
        result = await self._preflight_job.quiesce()
        if result is None:
            result = self._known_preflight()
        if type(result) is not NativePreflight:
            raise RuntimeInputsUnavailableError("NATIVE_PREFLIGHT_RESULT_MISSING")
        self._preflight_result = result
        if self.closed_now():
            raise RuntimeInputsUnavailableError("NATIVE_PREFLIGHT_REVOKED")
        return result

    def closed_now(self) -> bool:
        return self._closed

    @property
    def observation_wait_ms(self) -> int:
        return _startup_wait(self._settings)

    def market_settings(self) -> MarketConfig:
        return self._config

    @asynccontextmanager
    async def runtime(  # noqa: C901, PLR0912, PLR0915 -- One native worker/transport lifetime, independent cleanup.
        self, clock: Clock, *, coinm_host: StreamHost | None = None
    ) -> AsyncIterator[MarketRuntime]:
        if self._closed or self._entered or clock is not self._clock:
            raise RuntimeInputsUnavailableError("NATIVE_MARKET_LIFETIME_CHANGED")
        self._entered = True
        config = self._config if coinm_host is None else self._config.with_coinm_host(coinm_host)
        scrubber = PatternScrubber()
        http = None
        streams = None
        hub = None
        try:
            http = create_transport(
                TransportKind.HTTPX2,
                self._read.transport_settings(allow_plaintext_loopback=False),
                clock,
                scrubber,
            )
            self._http = http
            streams = create_stream_transport(
                StreamSettings(
                    allowed_origins=frozenset(PRODUCTION_STREAM_ORIGINS.values()),
                    allow_plaintext_loopback=False,
                    compression=config.settings.compression,
                ),
                clock,
                scrubber,
            )
            self._streams = streams
            budgets = default_budgets(self._read, clock)
            self._paper_budgets = budgets
            operations = _paper_service_operations()
            self._paper_public_parts = operations.construct_parts(
                settings=self._read, transport=http, clock=clock, budgets=budgets
            )
            wait = _startup_wait(self._settings)
            deadline = clock.monotonic_ns() + wait * 1_000_000
            job = RetainedJob[DurableBinanceClockBundle | None](clock, wait_ms=wait)
            self._restore = job

            def restore() -> DurableBinanceClockBundle | None:
                try:
                    return restore_durable_binance_clock_bundle(
                        settings=self._read,
                        transport=http,
                        clock=clock,
                        budgets=budgets,
                        store=self._store,
                    )
                except NativeFinancialUnavailableError:
                    # Typed original absence only: corruption/foreign Store errors propagate.
                    return None

            job.start(restore, deadline_ns=deadline)
            native = await job.quiesce()
            if self.closed_now():
                raise RuntimeInputsUnavailableError("NATIVE_STARTUP_REVOKED")
            self._native_bundle = native
            if native is not None:
                restored_publication = native.financial
                if type(restored_publication) is not DurableRiskPublication:
                    raise RuntimeInputsUnavailableError("NATIVE_METADATA_PUBLICATION_REQUIRED")
                self._native_publication = restored_publication
            bundle = (
                native
                if native is not None
                else BinanceClockBundle(
                    settings=self._read,
                    transport=http,
                    clock=clock,
                    budgets=budgets,
                    states=(),
                    ledgers=(),
                )
            )
            self._paper_public_bundle = bundle
            source = build_binance_market_source(bundle)
            self._paper_public_source = source
            pool = budgets[HostKind.FUTURES]
            waiter = AsyncioWaiter(clock)
            self._paper_waiter = waiter
            hub = MarketHub(
                HubParts(
                    transport=streams,
                    catalog=BinanceStreamCatalog(),
                    decoder=BinanceStreamDecoder(),
                    rest=bundle.metered_rest,
                    stats=bundle.market,
                    clock_service=bundle.service,
                    source_writer=source.writer,
                    clock=clock,
                    waiter=waiter,
                    jitter=SystemJitter(),
                    rate_sink=BudgetRateSink(pool),
                    rest_pool=rest_pool_probe(pool, clock),
                ),
                HubConfig(
                    settings=config.settings,
                    policy=config.policy,
                    origins=PRODUCTION_STREAM_ORIGINS,
                    history=config.history,
                ),
            )
            self._hub = hub
            source.bind(hub)
            # Retain the real unsigned read before awaiting it. It runs before
            # Hub publication starts, without quieting/rebasing a live Root.
            task = asyncio.create_task(self._read_paper_public(bundle, hub))
            self._paper_public_read = task
            task.add_done_callback(lambda done: None if done.cancelled() else done.exception())
            try:
                await asyncio.shield(task)
            except (
                MarketRestError,
                ExchangeReadError,
                TimeSourceError,
                ClockOffsetUnavailableError,
                RuntimeInputsPendingError,
            ) as error:
                # Only the physically completed original typed failure permits
                # public startup; its actual task/error remains visible to PAPER.
                if not task.done() or task.exception() is not error:
                    raise
            if native is not None:
                await self._load_registry_metadata()
                if self._closed:
                    raise RuntimeInputsUnavailableError("NATIVE_STARTUP_REVOKED")
                inputs_job = RetainedJob[RuntimeInputs](clock, wait_ms=wait)
                self._inputs_job = inputs_job
                actual_hub = hub
                inputs_job.start(
                    lambda: self._restore_inputs(native, source, actual_hub),
                    deadline_ns=clock.monotonic_ns() + wait * 1_000_000,
                )
                actual_inputs = await inputs_job.quiesce()
                if type(actual_inputs) is not RuntimeInputs:
                    raise RuntimeInputsUnavailableError("NATIVE_STARTUP_RESULT_MISSING")
                self.inputs = actual_inputs
                if self.closed_now():
                    actual_inputs.revoke()
                    raise RuntimeInputsUnavailableError("NATIVE_STARTUP_REVOKED")
            yield MarketRuntime(
                hub=hub,
                rest=bundle.market,
                clock=clock,
                waiter=waiter,
                policy=config.policy,
                exchange_time=bundle.exchange_time,
            )
        finally:
            # No transport can be released while its native constructor still borrows it.
            failures: list[BaseException] = []
            try:
                await self.reap()
            except BaseException as error:
                if not self.workers_retired:
                    raise
                failures.append(error)
            market_failures: list[BaseException] = []
            if hub is not None:
                try:
                    await hub.stop()
                except BaseException as error:  # noqa: BLE001 -- Preserve failures and attempt independent retirement.
                    market_failures.append(error)
            if streams is not None:
                try:
                    await streams.aclose()
                except BaseException as error:  # noqa: BLE001 -- Preserve failures and attempt independent retirement.
                    market_failures.append(error)
            if http is not None:
                try:
                    await http.aclose()
                except BaseException as error:  # noqa: BLE001 -- Preserve failures and attempt independent retirement.
                    market_failures.append(error)
            if market_failures:
                self._market_error = BaseExceptionGroup(
                    "NATIVE_MARKET_RETIREMENT_UNCONFIRMED", market_failures
                )
                failures.append(self._market_error)
            else:
                self._market_closed = True
                self._http = self._streams = self._hub = None
            if failures:
                raise BaseExceptionGroup("NATIVE_INPUT_LIFETIME_FAILURE", failures)

    async def _load_registry_metadata(self) -> None:
        # All three fixed readers share this original read deadline. This reads
        # installed planning DATA only; it neither declares connected venues
        # nor approves a current slot/software lock/private request.
        deadline = self._metadata_timeouts.read_deadline_ns()
        for venue, owner in self._registries.items():
            if self._closed:
                return
            try:
                native = await owner.load(deadline_ns=deadline)
            except TimeoutError:
                native = None
            if native is not None and not self._closed:
                self._registry_inputs[venue] = native

    def _restore_inputs(
        self, native: DurableBinanceClockBundle, source: BinanceMarketSource, hub: MarketHub
    ) -> RuntimeInputs:
        financial = native.financial
        if type(financial) is not DurableRiskPublication:
            raise RuntimeInputsUnavailableError("NATIVE_FINANCIAL_OWNER_CHANGED")
        try:
            config = NativeRuntimeConfiguration(self._settings, self._store, financial)
        except ConfigurationHistoryAbsentError:
            config = None
        if config is not None:
            self._configuration = config
            source.bind_configuration(config.native)
        inputs = RuntimeInputs(
            self._settings,
            self._store,
            native,
            source,
            hub,
            configuration=config,
            registry_metadata=self._registry_inputs,
            operating=NativeOperatingReader(
                hub, self._clock, financial.repository, store=self._store
            ),
        )
        if self._closed:
            inputs.revoke()
        return inputs

    def metadata_publication(self) -> DurableRiskPublication | None:
        """Original completed restore DATA; never engine, slot or entry readiness.

        NativeRiskReads performs the original FULL/Store binding on its worker.
        This current-owner observation performs no Writer call or publication lock.
        """
        if self._closed:
            return None
        native = self._native_bundle
        if native is None:
            return None
        financial = native.financial
        if (
            type(native) is not DurableBinanceClockBundle
            or type(financial) is not DurableRiskPublication
            or financial is not self._native_publication
            or financial._store.owner.clock is not self._clock  # noqa: SLF001 -- Same actual restored owner, metadata only.
            or self._store.clock is not self._clock
        ):
            raise RuntimeInputsUnavailableError("NATIVE_METADATA_OWNER_CHANGED")
        return financial

    def open_inputs(self, settings: Settings, store: ExecutionStoreRuntime) -> ExecutionInputs:
        if self._closed or settings is not self._settings or store is not self._store:
            raise RuntimeInputsUnavailableError("EXECUTION_INPUT_OWNER_CHANGED")
        inputs = self.inputs
        if inputs is None:
            raise RuntimeInputsPendingError("EXISTING_NATIVE_FINANCIAL_INPUTS_REQUIRED")
        return inputs.execution_inputs()

    async def start_execution(self, execution: AsyncOmsRuntime) -> None:
        inputs = self.inputs
        if self._closed or inputs is None:
            raise RuntimeInputsUnavailableError("NATIVE_INPUT_LIFETIME_UNAVAILABLE")
        await inputs.start_execution(execution)

    async def quiesce_reconciliation(self) -> None:
        inputs = self.inputs
        if inputs is not None:
            await inputs.quiesce()

    def revoke(self) -> None:
        self._closed = True
        if self._configuration is not None:
            self._configuration.close()
        if self.inputs is not None:
            self.inputs.revoke()

    async def _reap(self) -> None:
        self.revoke()
        failures: list[BaseException] = []
        # A failed PAPER drain must stop before borrowed graph/HTTP/Store disposal.
        cancelled_start = await self._retire_paper()
        failures.extend(() if cancelled_start is None else (cancelled_start,))
        try:
            await self.quiesce_reconciliation()
        except BaseException as error:  # noqa: BLE001 -- Retain native lane debt while retiring independent channels.
            failures.append(error)
        self.streams.close()
        for owner in self._registries.values():
            try:
                await owner.close()
            except BaseException as error:  # noqa: BLE001 -- Preserve each fixed metadata-reader FD/pool debt.
                failures.append(error)
        for channel in (self._stream_opener, self._read_opener):
            try:
                await channel.close()
            except BaseException as error:  # noqa: BLE001 -- Retain each actual channel debt.
                failures.append(error)
        try:
            await self._profile.close()
        except BaseException as error:  # noqa: BLE001 -- Native policy FD/pool debt is retained.
            failures.append(error)
        for job in (self._inputs_job, self._restore, self._preflight_job):
            if job is not None:
                try:
                    await job.reap()
                except BaseException as error:  # noqa: BLE001 -- Preserve failures and attempt independent retirement.
                    failures.append(error)
        if failures:
            raise BaseExceptionGroup("NATIVE_INPUT_WORKER_RETIREMENT_UNCONFIRMED", failures)

    async def reap(self) -> None:
        if self._reaping is None:
            self._reaping = asyncio.create_task(self._reap())
            self._reaping.add_done_callback(_observe_close)
        await asyncio.shield(self._reaping)

    @property
    def workers_retired(self) -> bool:
        paper_retired = (
            (self._paper_public_read is None or self._paper_public_read.done())
            and (self._paper_startup is None or self._paper_startup.done())
            and (
                self._paper_service is None
                or (
                    self._paper_close is not None
                    and self._paper_close.done()
                    and not self._paper_close.cancelled()
                    and self._paper_close.exception() is None
                )
            )
        )
        return (
            paper_retired
            and all(
                job is None or job.physical_reaped
                for job in (self._restore, self._inputs_job, self._preflight_job)
            )
            and self._read_opener.release_ready
            and self._stream_opener.release_ready
            and self._profile.release_ready
            and all(owner.release_ready for owner in self._registries.values())
            and (self.inputs is None or self.inputs.reconciliation_retired)
        )

    @property
    def disposal_ready(self) -> bool:
        return (
            self.workers_retired
            and self._market_error is None
            and (not self._entered or self._market_closed)
        )

    def non_flat(self) -> bool | None:
        inputs = self.inputs
        return None if self._closed or inputs is None else inputs.non_flat()

    def last_protect_verified_ns(self) -> int | None:
        inputs = self.inputs
        return None if self._closed or inputs is None else inputs.last_protect_verified_ns()


def _make_paper_child(
    owner: ProductionExecutionBootstrap, settings: Settings, store: ExecutionStoreRuntime
) -> tuple[Callable[[NativePaperService], None], Callable[[], NativePaperService | None]]:
    """One constructor-owned child slot, separate from its mutable public mirror."""
    reference = weakref.ref(owner)
    children: list[NativePaperService] = []

    def select() -> NativePaperService | None:
        _paper_bootstrap_definition()
        parent = reference()
        if parent is None:
            raise RuntimeInputsUnavailableError("PAPER_ORIGINAL_BOOTSTRAP_RETIRED")
        fields = object.__getattribute__(parent, "__dict__")
        if fields.get("_settings") is not settings or fields.get("_store") is not store:
            raise RuntimeInputsUnavailableError("PAPER_ORIGINAL_BOOTSTRAP_CHANGED")
        if fields.get("_paper_select") is not select or fields.get("_paper_publish") is not publish:
            raise RuntimeInputsUnavailableError("PAPER_ORIGINAL_CHILD_BINDING_CHANGED")
        child = children[0] if children else None
        if fields.get("_paper_service") is not child:
            raise RuntimeInputsUnavailableError("PAPER_ORIGINAL_CHILD_CHANGED")
        if child is not None:
            operations = _paper_service_operations()
            if type(child) is not operations.kind:
                raise RuntimeInputsUnavailableError("PAPER_ORIGINAL_CHILD_REQUIRED")
        return child

    def publish(child: NativePaperService) -> None:
        if select() is not None or children:
            raise RuntimeInputsUnavailableError("PAPER_CHILD_CONSTRUCTION_ONCE")
        operations = _paper_service_operations()
        if type(child) is not operations.kind:
            raise RuntimeInputsUnavailableError("PAPER_ORIGINAL_CHILD_REQUIRED")
        parent = reference()
        if parent is None:
            raise RuntimeInputsUnavailableError("PAPER_ORIGINAL_BOOTSTRAP_RETIRED")
        children.append(child)
        object.__getattribute__(parent, "__dict__")["_paper_service"] = child

    return publish, select


type _PaperChildRole = tuple[
    FunctionType,
    CodeType,
    dict[str, object],
    tuple[CellType, ...] | None,
    tuple[object, ...],
    tuple[object, ...] | None,
    dict[str, object] | None,
]


def _capture_paper_child_roles(
    operations: tuple[Callable[..., object], ...],
) -> tuple[_PaperChildRole, ...]:
    rows: list[_PaperChildRole] = []
    for offered in operations:
        fn: object = offered
        if not isinstance(fn, FunctionType) or type(fn) is not FunctionType:
            raise RuntimeInputsUnavailableError("PAPER_ORIGINAL_CHILD_BINDING_CHANGED")
        rows.append(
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
    return tuple(rows)


def _paper_child_roles_current(roles: tuple[_PaperChildRole, ...]) -> tuple[FunctionType, ...]:
    _paper_bootstrap_definition()
    functions: list[FunctionType] = []
    for role in roles:
        if type(role) is not tuple or len(role) != len(
            ("fn", "code", "home", "cells", "values", "defaults", "keywords")
        ):
            raise RuntimeInputsUnavailableError("PAPER_ORIGINAL_CHILD_BINDING_CHANGED")
        fn, code, home, cells, values, defaults, keywords = role
        if (
            type(fn) is not FunctionType
            or type(values) is not tuple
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
        ):
            raise RuntimeInputsUnavailableError("PAPER_ORIGINAL_CHILD_BINDING_CHANGED")
        functions.append(fn)
    return tuple(functions)


def _paper_child_operations(
    owner: ProductionExecutionBootstrap,
) -> tuple[Callable[[NativePaperService], None], Callable[[], NativePaperService | None]]:
    _paper_bootstrap_definition()
    fields = object.__getattribute__(owner, "__dict__")
    roles = fields.get("_paper_child_roles")
    if type(roles) is not tuple or len(roles) != len(("publish", "select")):
        raise RuntimeInputsUnavailableError("PAPER_ORIGINAL_CHILD_BINDING_CHANGED")
    functions = _paper_child_roles_current(roles)
    if (
        fields.get("_paper_publish") is not roles[0][0]
        or fields.get("_paper_select") is not roles[1][0]
    ):
        raise RuntimeInputsUnavailableError("PAPER_ORIGINAL_CHILD_BINDING_CHANGED")
    return functions[0], functions[1]


def _complete_paper_bootstrap_definition() -> Callable[[], None]:
    namespace = globals()
    kind = ProductionExecutionBootstrap
    absent = object()
    names = (
        "__init__",
        "start_paper",
        "_start_paper",
        "_observe_paper_service",
        "_retire_paper",
        "paper_service_for_admin",
        "paper_service_selector",
        "submit_paper",
        "evaluate_paper",
        "prepare_paper_settings",
    )
    methods = tuple((name, vars(kind)[name]) for name in names)
    helpers = tuple(
        (name, namespace[name])
        for name in (
            "_make_paper_child",
            "_paper_child_operations",
            "_paper_child_roles_current",
            "_capture_paper_child_roles",
            "_paper_service_operations",
            "_paper_service_role",
            "_startup_wait",
        )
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
        for _, fn in (*methods, *helpers)
    )
    native_any, native_vars, native_zip = any, vars, zip
    primitives = tuple(
        (name, namespace.get(name, absent))
        for name in (
            "type",
            "isinstance",
            "vars",
            "len",
            "tuple",
            "any",
            "zip",
            "dict",
            "object",
            "weakref",
            "asyncio",
            "FunctionType",
            "ModuleType",
            "paper_service",
            "RuntimeInputsUnavailableError",
            "RuntimeInputsPendingError",
        )
    )
    failure = RuntimeInputsUnavailableError

    def current() -> None:
        if (
            namespace.get("ProductionExecutionBootstrap") is not kind
            or native_any(
                namespace.get(name, absent) is not original for name, original in primitives
            )
            or native_any(native_vars(kind).get(name) is not fn for name, fn in methods)
            or native_any(namespace.get(name) is not fn for name, fn in helpers)
        ):
            raise failure("PAPER_BOOTSTRAP_ORIGINAL_DEFINITION_REQUIRED")
        for fn, code, home, cells, values, defaults, keywords in roles:
            if (
                fn.__code__ is not code
                or fn.__globals__ is not home
                or fn.__closure__ is not cells
                or fn.__defaults__ is not defaults
                or fn.__kwdefaults__ is not keywords
                or native_any(
                    cell.cell_contents is not value
                    for cell, value in native_zip(fn.__closure__ or (), values, strict=True)
                )
            ):
                raise failure("PAPER_BOOTSTRAP_ORIGINAL_DEFINITION_REQUIRED")

    return current


_paper_bootstrap_definition = _complete_paper_bootstrap_definition()
