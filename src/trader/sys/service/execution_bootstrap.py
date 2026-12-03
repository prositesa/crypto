"""Consumed service lifetime for existing-only native execution inputs.

Public transport creation uses the existing closed Binance composition helpers.
It does not make a credentialed adapter. Other venues require their actual MV21
sources; a Binance public hub never stands in for another venue or active account.
"""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Protocol, cast

from trader.adapters.base.sbox_client import SignedVenueClient
from trader.adapters.base.sbox_verbs import (
    LinkFailureError,
    SboxGateReader,
    StreamHub,
    VerbRefusedError,
)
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
from trader.adapters.binance.license import software_live_lock
from trader.adapters.binance.parse_stream import BinanceStreamDecoder
from trader.adapters.binance.stream_names import BinanceStreamCatalog
from trader.admin.audit.anchor import Anchor, AnchorReceipt
from trader.admin.audit.verification import AuditVerification, VerificationBusyError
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
from trader.admin.native_configuration import ConfigurationHistoryAbsentError
from trader.config.keys import (
    REGISTERED_KEYS,
    RUNTIME_DB_BUSY_TIMEOUT_MS,
    RUNTIME_DB_WAL_AUTOCHECKPOINT_PAGES,
)
from trader.config.settings import Settings
from trader.marketdata.session import (
    HubConfig,
    HubParts,
    MarketHub,
    _require_native_paper_hub_reads,
)
from trader.risk.durable_state import decode_state
from trader.risk.inputs import GuardSources
from trader.store import SqliteGradeRecord, core_database_settings, market_database_settings
from trader.store.repos.risk_publication import RiskPublicationRepository
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service import paper_service
from trader.sys.service.gate_timeouts import GateTimeouts
from trader.sys.service.guard_stream import NativeGuardFacts
from trader.sys.service.native_mail import (
    MailResult,
    MailState,
    MailSubmissionError,
    NativeMailClient,
    mail_request_body,
)
from trader.sys.service.oms_runtime import AsyncOmsRuntime, ExecutionFactory, ExecutionInputs
from trader.sys.service.operating_reader import NativeOperatingReader
from trader.sys.service.paper_processing_waits import paper_startup_wait_ms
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
    NativeGateWriteProfile,
    NativeImageChannelProfile,
    NativeImageRegistry,
    NativeReadOpener,
)
from trader_domain.ai_health import BoundAiHealth
from trader_domain.clock import ClockOffsetUnavailableError, SystemClock, TimeSourceError
from trader_domain.clock_service import ObservedExchangeTime
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.market_models import Listing
from trader_domain.market_ports import MarketRestError
from trader_domain.market_quality import Admission
from trader_domain.outcomes import ExchangeReadError
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import (
    InstrumentKey,
    VenueId,
    require_binance_segment,
)

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Awaitable, Callable, Mapping

    from trader.adapters.base.face_context import RegistryInput
    from trader.adapters.binance.budget import WeightBudget
    from trader.adapters.binance.settings import BinanceReadSettings
    from trader.admin.audit.verification import VerificationReceipt
    from trader.execution.engine import ExecutionReport
    from trader.execution.intake import IntakeResult
    from trader.execution.settings_writes import SettingsOutcome
    from trader.risk.inputs import AuthoritySource
    from trader.store.connection import WriterConnection
    from trader.store.migrate import SchemaFact
    from trader.sys.service.brain_account_context import ContextIdentityReader
    from trader.sys.service.paper_brain_authority import BrainOrderAuthorities
    from trader.sys.service.paper_runtime import NativePaperRuntime
    from trader.sys.service.paper_service import NativePaperService
    from trader.sys.service.tool_intake import ToolSubmission
    from trader.sys.service.tool_simulation import ConfiguredSimulationJob
    from trader_domain.ai_health import AiHealthPort
    from trader_domain.clock import Clock
    from trader_domain.custody_inventory import CustodyInventory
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


def _observe_paper_start(task: asyncio.Task[NativePaperRuntime | None]) -> None:
    if not task.cancelled():
        task.exception()


def _paper_keys(listing: Listing) -> tuple[InstrumentKey, ...]:
    """All actually listed contracts in the existing funded native profile scope."""
    if type(listing) is not Listing:
        raise RuntimeInputsUnavailableError("PAPER_CURRENT_USDM_LISTING_REQUIRED")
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


_UNBOUND_CONTEXT_IDENTITY = object()


class ProductionExecutionBootstrap:
    """Actual default factory and market owner; absence stays explicitly unavailable.

    Construction does no Store/network I/O. The service opens Store first and enters
    this public market lifetime before invoking the real ExecutionFactory. Original
    retained jobs keep borrowed Store/transports until actual worker completion.
    """

    def __init__(self, settings: Settings, store: ExecutionStoreRuntime) -> None:  # noqa: PLR0915 -- One production owner retains its actual ports.
        if type(settings) is not Settings or type(store) is not ExecutionStoreRuntime:
            raise TypeError("NATIVE_EXECUTION_BOOTSTRAP_OWNERS_REQUIRED")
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
        self._custody_inventory: CustodyInventory | None = None
        self._read_opener = NativeReadOpener(
            store.clock, profile_source=self._profile, purpose="gate.read"
        )
        self._stream_opener = NativeReadOpener(
            store.clock, profile_source=self._profile, purpose="stream.attach"
        )
        self._status_opener = NativeReadOpener(
            store.clock, profile_source=self._profile, purpose="write.status"
        )
        self._charter_opener = NativeReadOpener(
            store.clock, profile_source=self._profile, purpose="charter.get"
        )
        self._ceilings_opener = NativeReadOpener(
            store.clock, profile_source=self._profile, purpose="ceilings.get"
        )
        self.reads = SboxGateReader(
            self._read_opener,
            store.clock,
            status_opener=self._status_opener,
            charter_opener=self._charter_opener,
            ceilings_opener=self._ceilings_opener,
        )
        self._mail_opener = NativeReadOpener(
            store.clock,
            profile_source=self._profile,
            purpose="mail.send",
            nonprotective_reader=self.reads,
        )
        self.mail = NativeMailClient(self._mail_opener, store.clock)
        self._mail_retirement_result: MailResult | None = None
        self.streams = StreamHub(self._stream_opener, store.clock)
        self._guard_facts = NativeGuardFacts(
            self.streams, reader=self.reads, timeouts=self._metadata_timeouts
        )
        self._preflight_job: RetainedJob[NativePreflight] | None = None
        self._preflight_result: NativePreflight | None = None
        self._preflight_vault: _VaultState | None = None
        self._audit_config: tuple[int, Path, int, int] | None = None
        self._audit_verifier: AuditVerification | None = None
        self._audit_anchor: Anchor | None = None
        self._audit_task: asyncio.Task[None] | None = None
        self._audit_anchor_job: RetainedJob[AnchorReceipt] | None = None
        self._audit_verified: VerificationReceipt | None = None
        self._audit_anchored: AnchorReceipt | None = None
        self._audit_emitted = False
        self._audit_mail_result: MailResult | None = None
        self._audit_report_failure: BaseException | None = None
        self._restore: RetainedJob[DurableBinanceClockBundle | None] | None = None
        self._inputs_job: RetainedJob[RuntimeInputs] | None = None
        self.inputs: RuntimeInputs | None = None
        self._native_bundle: DurableBinanceClockBundle | None = None
        self._configuration: NativeRuntimeConfiguration | None = None
        self._reaping: asyncio.Task[None] | None = None
        self._closed = False
        self._entered = False
        self._runtime_failure_port: Callable[[BaseException], None] | None = None
        self._write_client: SignedVenueClient | None = None
        self._context_identity_reader: object = _UNBOUND_CONTEXT_IDENTITY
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
        self._paper_passive_wait: asyncio.Task[object] | None = None
        self._paper_service: NativePaperService | None = None
        self._paper_constructing = False
        self._paper_close: asyncio.Task[None] | None = None
        self._paper_public_read: asyncio.Task[InstrumentRiskListing] | None = None
        self._paper_deadline: int | None = None
        self._paper_ready_runtime: NativePaperRuntime | None = None
        # Every operating-facts builder of this service reads this one slot; the service binds
        # its AI-health producer once, before PAPER or execution start (AI-HEALTH-PRODUCER).
        self._ai_health = BoundAiHealth()
        self._tool_authorities: AuthoritySource | None = None
        self._tool_simulation: ConfiguredSimulationJob | None = None
        self._tool_closed = False

    def configure_audit(
        self,
        *,
        verify_timeout_ms: int,
        anchor_directory: Path,
        anchor_wait_ms: int,
        mail_wait_ms: int,
    ) -> None:
        """Bind actual budgets and an installed directory before original S1; absent stays HOLD."""
        directory: object = anchor_directory
        if (
            self._closed
            or self._preflight_vault is not None
            or self._audit_config is not None
            or type(verify_timeout_ms) is not int
            or verify_timeout_ms <= 0
            or type(anchor_wait_ms) is not int
            or anchor_wait_ms <= 0
            or type(mail_wait_ms) is not int
            or mail_wait_ms <= 0
            or not isinstance(directory, Path)
            or not directory.is_absolute()
            or ".." in directory.parts
        ):
            raise ValueError("AUDIT_RUNTIME_INPUTS_REQUIRED")
        self._audit_config = verify_timeout_ms, directory, anchor_wait_ms, mail_wait_ms

    def metadata_audit(self) -> AuditVerification | None:
        """The cached same-Store owner only after original preflight completes; no writer call."""
        preflight = self._preflight_result
        if self._closed or preflight is None or preflight.grade.grade.value == "BLOCKER":
            return None
        return self._audit_verifier

    def _audit_observed(self, task: asyncio.Task[None]) -> None:
        if task.cancelled():
            return
        failure = task.exception()
        if failure is not None:
            handler = self._runtime_failure_port
            if handler is not None:
                try:
                    handler(failure)
                except BaseException as error:  # noqa: BLE001 -- Keep the real reporting failure through retirement.
                    self._audit_report_failure = error

    def audit_tick(
        self, emit: Callable[[VerificationReceipt, AnchorReceipt], Mapping[str, object]]
    ) -> None:
        """One nonblocking admission from the existing heartbeat; no second polling loop."""
        if self.metadata_audit() is None:
            return
        if self._runtime_failure_port is None or not callable(emit):
            raise RuntimeInputsUnavailableError("AUDIT_RUNTIME_OUTPUT_OWNER_REQUIRED")
        task = self._audit_task
        if task is not None:
            if not task.done():
                return
            task.result()  # A failed anchor or output cannot start another append.
            self._audit_task = None
            job = self._audit_anchor_job
            if job is not None:
                if not job.physical_reaped:
                    raise RuntimeInputsUnavailableError("AUDIT_ANCHOR_RETIREMENT_UNCONFIRMED")
                self._audit_anchor_job = None
        self._audit_task = asyncio.create_task(self._run_audit(emit))
        self._audit_task.add_done_callback(self._audit_observed)

    async def _run_audit(
        self, emit: Callable[[VerificationReceipt, AnchorReceipt], Mapping[str, object]]
    ) -> None:
        verifier, anchor, config = self.metadata_audit(), self._audit_anchor, self._audit_config
        if verifier is None or anchor is None or config is None:
            return
        try:
            verified = await verifier.run_due()
        except VerificationBusyError:
            return  # The same original manual reader still owns this verifier.
        if verified is None:
            return
        self._audit_verified, self._audit_anchored, self._audit_emitted = verified, None, False
        self._audit_mail_result = None
        job = RetainedJob[AnchorReceipt](self._clock, wait_ms=config[2])
        self._audit_anchor_job = job

        def save_anchor() -> AnchorReceipt:
            receipt = anchor.save(full=False)
            self._audit_anchored = receipt  # Actual SQL/FULL receipt survives output failure.
            return receipt

        deadline = self._clock.monotonic_ns() + config[2] * 1_000_000
        job.start(save_anchor, deadline_ns=deadline)
        receipt = await job.collect(deadline_ns=deadline)
        if receipt is None:
            raise RuntimeInputsUnavailableError("AUDIT_ANCHOR_RECEIPT_UNAVAILABLE")
        await job.reap()  # Callback completion is separate from physical pool retirement.
        fields = emit(verified, receipt)
        self._audit_emitted = True  # stdout only; neither queue ACK nor SMTP delivery.
        mail_deadline = self._clock.monotonic_ns() + config[3] * 1_000_000
        await self._send_audit_mail(fields, deadline_ns=mail_deadline)

    async def _send_audit_mail(self, fields: Mapping[str, object], *, deadline_ns: int) -> None:
        body = mail_request_body("CORE_AUDIT_ANCHOR", fields)
        try:
            result = await self.mail.submit(body, deadline_ns=deadline_ns)
        except asyncio.CancelledError as cancelled:
            # Observe the same submitted operation; cancellation never creates another H.
            while True:
                try:
                    self._audit_mail_result = await self.mail.collect()
                    break
                except asyncio.CancelledError:
                    continue
                except MailSubmissionError as failure:
                    self._audit_mail_result = failure.result
                    raise BaseExceptionGroup(
                        "AUDIT_MAIL_FAILED_WHILE_CANCELLED", [cancelled, failure]
                    ) from None
            retained = self._audit_mail_result
            if retained.state is not MailState.QUEUED:
                refusal = RuntimeInputsUnavailableError("AUDIT_MAIL_NOT_QUEUED")
                raise BaseExceptionGroup(
                    "AUDIT_MAIL_FAILED_WHILE_CANCELLED", [cancelled, refusal]
                ) from None
            raise
        except MailSubmissionError as failure:
            self._audit_mail_result = failure.result
            raise
        self._audit_mail_result = result
        if result.state is not MailState.QUEUED:
            raise RuntimeInputsUnavailableError("AUDIT_MAIL_NOT_QUEUED")

    async def _reap_audit(self) -> None:
        failures: list[BaseException] = []
        if self._audit_task is not None:
            try:
                await asyncio.shield(self._audit_task)
            except asyncio.CancelledError:
                if not self._audit_task.cancelled():
                    raise
            except BaseException as error:  # noqa: BLE001 -- Preserve daily failure while retiring its actual worker.
                failures.append(error)
        if self._audit_anchor_job is not None:
            try:
                await self._audit_anchor_job.reap()
            except BaseException as error:  # noqa: BLE001 -- Timeout never proves physical anchor retirement.
                failures.append(error)
        verifier = self._audit_verifier
        retained = None if verifier is None else verifier.retained_failure
        for retained_error in (retained, self._audit_report_failure):
            if retained_error is not None and all(
                previous is not retained_error for previous in failures
            ):
                failures.append(retained_error)
        if failures:
            raise BaseExceptionGroup("AUDIT_RUNTIME_RETIREMENT_UNCONFIRMED", failures)

    def bind_runtime_failure(self, handler: Callable[[BaseException], None]) -> None:
        """Bind the service halt owner once before the native runtime starts."""
        if (
            self._closed
            or self._entered
            or self._preflight_vault is not None
            or self._runtime_failure_port is not None
            or not callable(handler)
        ):
            raise ValueError("NATIVE_RUNTIME_FAILURE_PORT_REQUIRED")
        # The same service owns the original connection cleanup and its failure
        # callback. Missing actual phase/settings producers keep LIVE closed;
        # IMAGE metadata supplies expected peer DATA, never software admission.
        self._write_client = SignedVenueClient(
            self._clock,
            profile_source=NativeGateWriteProfile(
                self._settings, self._clock, metadata=self._profile
            ),
            live_lock=software_live_lock(None, None),
            on_retirement_failure=handler,
        )
        self._runtime_failure_port = handler

    def bind_context_identity_reader(self, reader: ContextIdentityReader | None) -> None:
        """Bind the actual Brain reader once before native reconciliation begins."""
        if (
            self._closed
            or self._context_identity_reader is not _UNBOUND_CONTEXT_IDENTITY
            or (self._inputs_job is not None and self.inputs is None)
        ):
            raise RuntimeInputsUnavailableError("NATIVE_ACCOUNT_IDENTITY_BINDING_REFUSED")
        if self.inputs is not None:
            self.inputs.bind_context_identity_reader(reader)
        self._context_identity_reader = reader

    def bind_ai_health(self, producer: AiHealthPort) -> None:
        """Bind the service's one AI-health producer; unknown until then, refused twice."""
        if self._closed:
            raise RuntimeInputsUnavailableError("AI_HEALTH_BOOTSTRAP_CLOSED")
        self._ai_health.bind(producer)

    async def start_paper(self) -> NativePaperRuntime | None:
        """Observe one birth and its first deadline; late completion is not admission."""
        if (
            self._closed
            or self._tool_closed
            or self._hub is None
            or self._paper_public_source is None
        ):
            raise RuntimeInputsUnavailableError("PAPER_PUBLIC_STARTUP_OWNER_REQUIRED")
        if self._paper_startup is None:
            startup_deadline = (
                self._clock.monotonic_ns()
                + paper_startup_wait_ms(_startup_wait(self._settings)) * 1_000_000
            )
            self._paper_deadline = startup_deadline
            task = asyncio.create_task(self._start_paper(startup_deadline))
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
        return None if self._closed else self._paper_service

    def paper_service_selector(self) -> Callable[[object], NativePaperService | None]:
        return paper_service._service_child  # noqa: SLF001 -- Read the parent's actual child slot.

    def bind_tool_authorities(self, source: BrainOrderAuthorities | None) -> None:
        if self._paper_startup is not None or self._closed:
            raise RuntimeInputsUnavailableError("TOOL_AUTHORITY_BINDING_AFTER_START")
        self._tool_authorities = None if source is None else source.for_book(RiskBook.PAPER)

    def configure_simulation(self, job: ConfiguredSimulationJob) -> None:
        """Explicit deterministic job, never an automatically started daemon."""
        if self._closed or self._tool_closed or self._tool_simulation is not None:
            raise RuntimeInputsUnavailableError("TOOL_SIMULATION_JOB_ALREADY_CONFIGURED")
        self._tool_simulation = job

    async def submit_tool(self, intent: TradeIntent, *, deadline_ns: int) -> ToolSubmission:
        if self._closed or self._tool_closed:
            raise RuntimeInputsPendingError("TOOL_EXECUTION_CLOSED")
        if intent.book is RiskBook.SIMULATION:
            job = self._tool_simulation
            if job is None:
                raise RuntimeInputsPendingError("TOOL_SIMULATION_JOB_NOT_CONFIGURED")
            return await job.submit(intent, deadline_ns=deadline_ns)
        service = self._paper_service
        if (
            intent.book is not RiskBook.PAPER
            or service is None
            or self._paper_ready_runtime is None
        ):
            raise RuntimeInputsPendingError("PAPER_EXECUTION_STARTUP_REQUIRED")
        return await service.submit_tool(intent, deadline_ns=deadline_ns)

    async def quiesce_tool_books(self) -> None:
        """Stop Tool and physically retire its borrowers before brain journal/pack close."""
        self._tool_closed = True
        self._wake_paper_passive_wait()
        if self._tool_simulation is not None:
            await self._tool_simulation.close()
        cancelled = await self._retire_paper()
        if cancelled is not None:
            raise cancelled

    async def submit_paper(self, intent: TradeIntent, *, deadline_ns: int) -> ExecutionReport:
        service = self._paper_service
        if self._closed or service is None or self._paper_ready_runtime is None:
            raise RuntimeInputsPendingError("PAPER_EXECUTION_STARTUP_REQUIRED")
        return await service.submit(intent, deadline_ns=deadline_ns)

    async def evaluate_paper(self, intent: TradeIntent, *, deadline_ns: int) -> IntakeResult:
        service = self._paper_service
        if self._closed or service is None or self._paper_ready_runtime is None:
            raise RuntimeInputsPendingError("PAPER_EXECUTION_STARTUP_REQUIRED")
        return await service.evaluate(intent, deadline_ns=deadline_ns)

    async def prepare_paper_settings(
        self, intent: TradeIntent, *, deadline_ns: int
    ) -> SettingsOutcome:
        service = self._paper_service
        if self._closed or service is None or self._paper_ready_runtime is None:
            raise RuntimeInputsPendingError("PAPER_EXECUTION_STARTUP_REQUIRED")
        return await service.prepare_settings(intent, deadline_ns=deadline_ns)

    def _paper_listing(self, hub: MarketHub) -> tuple[Listing, tuple[InstrumentKey, ...]] | None:
        reads = _require_native_paper_hub_reads(hub)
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
        reads = _require_native_paper_hub_reads(hub)
        before = reads.listing(hub, ContractVenue.USD_M)
        calibrated = await bundle.service.calibrate_adapter()
        if not calibrated.usable_for_signing:
            raise RuntimeInputsPendingError("PAPER_PUBLIC_CLOCK_UNAVAILABLE")
        if self.closed_now():
            raise RuntimeInputsPendingError("PAPER_PUBLIC_STARTUP_REVOKED")
        result = await bundle.market.fetch_instrument_risk(ContractVenue.USD_M)
        after = _require_native_paper_hub_reads(hub).listing(hub, ContractVenue.USD_M)
        if after is not before:
            raise RuntimeInputsPendingError("PAPER_PUBLIC_LISTING_CHANGED_DURING_READ")
        return result

    def _wake_paper_passive_wait(self) -> None:
        """Wake only the async readiness/timer child; never cancel native work."""
        waiting = self._paper_passive_wait
        if waiting is not None:
            waiting.get_loop().call_soon_threadsafe(waiting.cancel)

    async def _await_paper_passive[T](
        self, deadline_ns: int, operation: Callable[[float], Awaitable[T]]
    ) -> T | None:
        async def consume() -> T | None:
            remaining = deadline_ns - self._clock.monotonic_ns()
            if remaining <= 0 or self._closed or self._tool_closed:
                return None
            return await operation(remaining / 1_000_000_000)

        waiting = asyncio.create_task(consume())
        self._paper_passive_wait = cast("asyncio.Task[object]", waiting)
        try:
            if self._closed or self._tool_closed:
                waiting.cancel()
            try:
                return await waiting
            except asyncio.CancelledError:
                current = asyncio.current_task()
                if (
                    not (self._closed or self._tool_closed)
                    or current is None
                    or current.cancelling() != 0
                    or not waiting.cancelled()
                ):
                    raise
                return None  # Same-book stop retired this passive child, not its startup owner.
        finally:
            self._paper_passive_wait = None

    def _paper_startup_stopped(self) -> bool:
        return self.closed_now() or self._tool_closed

    def _raise_completed_paper_public_failure(self) -> None:
        # A completed one-shot read cannot recover while waiting for Hub readiness.
        # Preserve its original error as the same typed unavailable cause.
        public_read = self._paper_public_read
        if public_read is not None and public_read.done() and not public_read.cancelled():
            failed = public_read.exception()
            if failed is not None:
                raise RuntimeInputsPendingError("PAPER_PUBLIC_RISK_READ_UNAVAILABLE") from failed

    async def _start_paper(
        self,
        deadline: int,
    ) -> NativePaperRuntime | None:
        hub, source, parts, waiter = (
            self._hub,
            self._paper_public_source,
            self._paper_public_parts,
            self._paper_waiter,
        )
        if hub is None or source is None or parts is None or waiter is None:
            raise RuntimeInputsUnavailableError("PAPER_PUBLIC_STARTUP_OWNER_REQUIRED")
        self._raise_completed_paper_public_failure()
        selected = None
        while not self.closed_now() and not self._tool_closed:
            remaining = deadline - self._clock.monotonic_ns()
            if remaining <= 0:
                return None
            reads = _require_native_paper_hub_reads(hub)
            readiness = await self._await_paper_passive(
                deadline, partial(reads.wait_until_ready, hub)
            )
            if (
                readiness is None
                or self._paper_startup_stopped()
                or self._clock.monotonic_ns() >= deadline
            ):
                return None
            if readiness.ready:
                selected = self._paper_listing(hub)
                if selected is not None:
                    break
            await self._await_paper_passive(deadline, lambda _within: waiter.wait_until(deadline))
        if selected is None or self.closed_now() or self._tool_closed:
            return None
        public_read = self._paper_public_read
        if public_read is None or not public_read.done() or public_read.cancelled():
            raise RuntimeInputsPendingError("PAPER_PUBLIC_RISK_READ_UNAVAILABLE")
        failed = public_read.exception()
        if failed is not None:
            raise RuntimeInputsPendingError("PAPER_PUBLIC_RISK_READ_UNAVAILABLE") from failed
        listing, keys = selected
        if _require_native_paper_hub_reads(hub).listing(hub, ContractVenue.USD_M) is not listing:
            raise RuntimeInputsPendingError("PAPER_STARTUP_LISTING_CHANGED")
        if self._paper_startup_stopped() or self._clock.monotonic_ns() >= deadline:
            return None
        service = paper_service._construct_service_child(  # noqa: SLF001 -- One child per bootstrap lifetime.
            self,
            self._settings,
            self._store,
            public_source=source,
            public_parts=parts,
            wiring=self._public,
            keys=keys,
            ai_health=self._ai_health,
            authorities=self._tool_authorities,
        )
        return await self._observe_paper_service(service, deadline)

    async def _observe_paper_service(
        self,
        service: NativePaperService,
        deadline: int,
    ) -> NativePaperRuntime | None:
        while not self.closed_now():
            remaining = deadline - self._clock.monotonic_ns()
            if remaining <= 0:
                return None
            try:
                async with asyncio.timeout(remaining / 1_000_000_000):
                    runtime = await service.start()
                    if runtime is None:
                        await asyncio.sleep(0)
                        continue
                    if self.closed_now():
                        return None
                    await service.start_execution()
            except TimeoutError:
                return None
            if self.closed_now() or self._clock.monotonic_ns() >= deadline:
                return None
            self._paper_ready_runtime = runtime
            return runtime
        return None

    async def _retire_paper(self) -> asyncio.CancelledError | None:
        cancelled_start: asyncio.CancelledError | None = None
        service = self._paper_service
        if service is not None:
            if self._paper_close is None:
                self._paper_close = asyncio.create_task(service.close())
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
                # Metadata shares this same retained S1 worker and actual Store.
                # A later release read never provisions a missing owner.
                if grade.grade.value != "BLOCKER" and not self.closed_now():
                    self._store.open_market_schema(
                        market_database_settings(
                            self._settings.bootstrap.data_path(),
                            busy_timeout_ms=self._settings.get(RUNTIME_DB_BUSY_TIMEOUT_MS),
                            wal_autocheckpoint_pages=self._settings.get(
                                RUNTIME_DB_WAL_AUTOCHECKPOINT_PAGES
                            ),
                        ),
                        wait_for_dead_holder=True,
                    )
                config = self._audit_config
                if grade.grade.value != "BLOCKER" and not self.closed_now() and config is not None:
                    owner = self._store.core_writer  # Actual S1 worker, never the event loop.
                    self._audit_verifier = AuditVerification(owner, timeout_ms=config[0])
                    self._audit_anchor = Anchor(owner, config[1])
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
            self._guard_facts.start()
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
            self._paper_public_parts = BinanceNativeClockParts(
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
                observed = native.exchange_time
                if not isinstance(observed, ObservedExchangeTime):
                    raise RuntimeInputsUnavailableError(
                        "NATIVE_EXCHANGE_CLOCK_OBSERVATION_REQUIRED"
                    )
                self.reads.bind_exchange_clock(observed)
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
                    display_rest=bundle.market,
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
                native_source=source,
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
        # Custody and installed planning DATA share the original metadata cap;
        # neither declares connected venues nor approves a current slot,
        # software lock or private request.
        deadline = self._metadata_timeouts.read_deadline_ns()
        if self.closed_now():
            return
        try:
            inventory = await self.reads.custody_inventory(
                "native-custody-" + str(deadline), deadline_ns=deadline
            )
        except (LinkFailureError, VerbRefusedError):
            inventory = None
        if self.closed_now():
            return
        self._custody_inventory = inventory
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
            guards=GuardSources(live_facts=self._guard_facts, live_ceilings=self._guard_facts),
            operating=NativeOperatingReader(
                hub, self._clock, financial.repository, store=self._store, ai=self._ai_health
            ),
        )
        reader = self._context_identity_reader
        if reader is not _UNBOUND_CONTEXT_IDENTITY:
            inputs.bind_context_identity_reader(cast("ContextIdentityReader | None", reader))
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
        self._tool_closed = True
        self._closed = True
        self.mail.revoke()
        self._wake_paper_passive_wait()
        if self._configuration is not None:
            self._configuration.close()
        if self.inputs is not None:
            self.inputs.revoke()

    @property
    def mail_retirement_result(self) -> MailResult | None:
        """Exact queue observation collected at retirement; never SMTP delivery."""
        return self._mail_retirement_result

    async def _reap(self) -> None:  # noqa: C901, PLR0912, PLR0915 -- One owned SIM/PAPER/native retirement retains each independent physical failure.
        self.revoke()
        failures: list[BaseException] = []
        try:
            await self._reap_audit()
        except BaseException as error:  # noqa: BLE001 -- Preserve audit retirement while joining independent workers.
            failures.append(error)
        if self._tool_simulation is not None:
            try:
                await self._tool_simulation.close()
            except BaseException as error:  # noqa: BLE001 -- Retain actual SIM writer/task retirement debt.
                failures.append(error)
        # A failed PAPER drain must stop before borrowed graph/HTTP/Store disposal.
        cancelled_start = await self._retire_paper()
        failures.extend(() if cancelled_start is None else (cancelled_start,))
        try:
            await self.quiesce_reconciliation()
        except BaseException as error:  # noqa: BLE001 -- Retain native lane debt while retiring independent channels.
            failures.append(error)
        try:
            await self._guard_facts.close()
        except BaseException as error:  # noqa: BLE001 -- Retain the guard consumer's retirement debt.
            failures.append(error)
        try:
            await self.streams.reap()
        except BaseException as error:  # noqa: BLE001 -- Keep the original stream connection retirement debt.
            failures.append(error)
        try:
            self._mail_retirement_result = await self.mail.close()
        except MailSubmissionError as error:
            self._mail_retirement_result = error.result
            failures.append(error)
        except BaseException as error:  # noqa: BLE001 -- Retain exact mail result and cleanup debt.
            failures.append(error)
        for owner in self._registries.values():
            try:
                await owner.close()
            except BaseException as error:  # noqa: BLE001 -- Preserve each fixed metadata-reader FD/pool debt.
                failures.append(error)
        for channel in (
            self._stream_opener,
            self._read_opener,
            self._status_opener,
            self._charter_opener,
            self._ceilings_opener,
            self._mail_opener,
        ):
            try:
                await channel.close()
            except BaseException as error:  # noqa: BLE001 -- Retain each actual channel debt.
                failures.append(error)
        if self._write_client is not None:
            try:
                await self._write_client.close()
            except BaseException as error:  # noqa: BLE001 -- Keep original RPC debt before disposing borrowed IMAGE metadata.
                failures.append(error)
            if not self._write_client.release_ready:
                if not failures:
                    failures.append(RuntimeError("NATIVE_WRITE_CLIENT_RETIREMENT_UNCONFIRMED"))
                raise BaseExceptionGroup("NATIVE_INPUT_WORKER_RETIREMENT_UNCONFIRMED", failures)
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
            and (self._audit_task is None or self._audit_task.done())
            and (self._audit_anchor_job is None or self._audit_anchor_job.physical_reaped)
            and (self._tool_simulation is None or self._tool_simulation.retired)
            and all(
                job is None or job.physical_reaped
                for job in (self._restore, self._inputs_job, self._preflight_job)
            )
            and self.mail.release_ready
            and self._mail_opener.release_ready
            and self._read_opener.release_ready
            and self._status_opener.release_ready
            and self._charter_opener.release_ready
            and self._ceilings_opener.release_ready
            and self._stream_opener.release_ready
            and self.streams.release_ready
            and self._guard_facts.release_ready
            and (self._write_client is None or self._write_client.release_ready)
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
