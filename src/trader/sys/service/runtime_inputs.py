"""Service-owned restored risk and market planning inputs; values grant no authority.

The actual native bundle owns the FULL financial root and fresh time/market
producer. Missing read/account/Guard/registry collaborators stay unavailable.
No key, Core signer, caller readiness flag or replacement financial state exists.
"""

from __future__ import annotations

# ruff: noqa: SLF001 -- Pin actual native owners; no caller-created replacement receipts.
import asyncio
from dataclasses import dataclass
from types import MappingProxyType
from typing import TYPE_CHECKING
from weakref import WeakKeyDictionary

from pydantic import TypeAdapter

from trader.adapters.base.face_context import RegistryInput
from trader.adapters.binance.trade_face import BinanceTradeFace
from trader.adapters.bybit.trade_face import BybitTradeFace
from trader.adapters.okx.trade_face import OkxTradeFace
from trader.admin.ctl.clock_service import DurableBinanceClockBundle
from trader.admin.ctl.market_source import BinanceMarketSource
from trader.admin.ctl.virtual_account import policy_terms_from_settings, risk_release_sha256
from trader.config.keys import (
    EXEC_ENTRY_GTD_S,
    EXEC_ENTRY_GTX_TTL_S,
    EXEC_ENTRY_REMAINDER_POLICY,
    EXEC_ENTRY_RESTING_ALLOWED,
    PROTECT_VERIFY_DEADLINE_MS,
    REGISTERED_KEYS,
)
from trader.config.settings import Settings
from trader.execution.engine import ExecEngine, ExecTiming, PlanInputs
from trader.execution.intake import IntentIntake
from trader.execution.protection import ProtectionDesk
from trader.recon.repairs import RepairExecutor
from trader.risk.engine import RiskEngine
from trader.risk.inputs import (
    GuardSources,
    OperatingReader,
    OwnedInstruments,
    PolicyTerms,
    RepositoryClock,
    RiskCollector,
    VenueSources,
    read_guard,
)
from trader.store.repos.execution import IntentRepository
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.power.boot import read_boot_id
from trader.sys.service.binance_capabilities import NativeBinanceCapabilities
from trader.sys.service.entry_admission import NativeEntryAdmission
from trader.sys.service.entry_publication import NativeEntryPublication
from trader.sys.service.oms_runtime import AsyncOmsRuntime, ExecutionInputs, OmsRuntime
from trader.sys.service.order_records import NativeOrderRecords
from trader.sys.service.recon_runtime import NativeLocalStateSource
from trader.sys.service.risk_wiring import DurableRiskPublication
from trader.sys.service.runtime_config import NativeRuntimeConfiguration
from trader.sys.service.sbox_channel import NativeImageRegistry
from trader.sys.service.trade_wiring import StoreOccupiedInstruments
from trader.sys.venues.registry import VenueRegistry
from trader.sys.venues.start import ReconStartLane, VenueStart
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import NS_PER_MS
from trader_domain.exchange_models import Side
from trader_domain.exec_ids import ClientIdRole
from trader_domain.exec_journal import DispatchRecord
from trader_domain.exec_plan import PlanFacts, RemainderPolicy
from trader_domain.risk_inputs import InstrumentRiskSpec
from trader_domain.risk_intent import NEW_TRADE_ACTIONS, RiskBook, TradeIntent
from trader_domain.risk_limits import LIMIT_KEYS, LimitSetStatus, RiskLimitSet
from trader_domain.risk_verdict import ApprovedOrderIntent
from trader_domain.venue_models import OrderRequest, VenueScope
from trader_domain.venues import VenueId, venue_of

if TYPE_CHECKING:
    from collections.abc import Mapping

    from trader.adapters.base.gate_face import GateFaceCore
    from trader.marketdata.session import MarketHub
    from trader.risk.inputs import LiveAuthorizationSource
    from trader_domain.exec_ids import DispatchKey
    from trader_domain.risk_inputs import GlobalQuality, OperatingFacts
    from trader_domain.venue_ports import VenueWrites


class RuntimeInputsUnavailableError(RuntimeError):
    """An actual prerequisite is absent; neither retry nor entry is authorized."""


class _UnobservedOperating:
    """No operating/health producer has reported a fact; never default healthy."""

    def operating(self) -> OperatingFacts | None:
        return None

    def global_quality(self) -> GlobalQuality | None:
        return None


@dataclass(frozen=True, slots=True)
class _NativePlanned:
    approved: ApprovedOrderIntent
    spec: InstrumentRiskSpec
    facts: PlanFacts
    approval_json: str
    spec_json: str
    facts_json: str


@dataclass(frozen=True, slots=True)
class _NativeDispatchOrigin:
    engine: ExecEngine
    record: DispatchRecord
    approval_json: str
    payload: bytes


def _origin_json[T](model: type[T], value: T) -> str:
    return canonical_bytes(
        loads_strict(TypeAdapter(model).dump_json(value, warnings="error"))
    ).decode("ascii")


class NativeMarketPlans(PlanInputs):
    """Fresh immutable hub observations plus original native listings and Guard caps.

    PlanFacts are DATA, not signed-read/account/entry/phase evidence. Native TX1,
    risk preparation and the face independently enforce their existing bindings.
    """

    def __init__(  # noqa: PLR0913 -- Each native producer input remains explicit.
        self,
        settings: Settings,
        bundle: DurableBinanceClockBundle,
        source: BinanceMarketSource,
        hub: MarketHub,
        *,
        scope: VenueScope,
        capabilities: NativeBinanceCapabilities,
        guards: GuardSources,
        terms: PolicyTerms,
    ) -> None:
        if (
            type(source) is not BinanceMarketSource
            or type(bundle) is not DurableBinanceClockBundle
            or type(scope) is not VenueScope
            or type(capabilities) is not NativeBinanceCapabilities
            or capabilities._bundle is not bundle
            or capabilities._source is not source
            or capabilities._hub is not hub
            or capabilities._scope != scope
        ):
            raise TypeError("NATIVE_MARKET_PLAN_OWNERS_REQUIRED")
        self._settings, self._bundle, self._source, self._hub = settings, bundle, source, hub
        self._scope, self._capabilities, self._guards, self._terms = (
            scope,
            capabilities,
            guards,
            terms,
        )
        self._clock = bundle.financial._store.owner.clock
        self._corrected = RepositoryClock(bundle.repository)
        self._instruments = OwnedInstruments(bundle.repository.market_source())
        self._last_mono = -1
        # Only the actual callback Task can hand its own result to the native
        # TX1 consumer. Weak keys discard abandoned DATA with the caller; these
        # records own no writer job, key, descriptor or physical cleanup debt.
        self._planned: WeakKeyDictionary[asyncio.Task[object], _NativePlanned] = WeakKeyDictionary()
        self._origins: WeakKeyDictionary[asyncio.Task[object], _NativeDispatchOrigin] = (
            WeakKeyDictionary()
        )

    async def inputs(  # noqa: PLR0911 -- Independent unknown/stale source refusals.
        self, approved: ApprovedOrderIntent, key: DispatchKey, *, deadline_ns: int
    ) -> tuple[InstrumentRiskSpec, PlanFacts] | None:
        task = asyncio.current_task()
        if task is None:
            raise RuntimeInputsUnavailableError("NATIVE_PLAN_TASK_REQUIRED")
        self._planned.pop(task, None)
        self._origins.pop(task, None)
        approved.verify()
        before = self._clock.monotonic_ns()
        if type(deadline_ns) is not int or before < self._last_mono or before >= deadline_ns:
            return None
        self._last_mono = before
        if (approved.book, approved.venue, key.intent_id) != (
            self._scope.book,
            self._scope.segment,
            approved.intent_id,
        ):
            return None
        capabilities = await self._capabilities.snapshot(approved.key, deadline_ns=deadline_ns)
        observed = self._clock.monotonic_ns()
        if capabilities is None or observed < before or observed >= deadline_ns:
            return None
        self._last_mono = observed
        spec = self._instruments.instrument(approved.key)
        snapshot = self._hub.view.symbol(approved.symbol)
        now = self._corrected.now_utc_ns()
        if (
            spec is None
            or snapshot is None
            or snapshot.record.venue is not approved.venue
            or now is None
        ):
            return None
        mark, top = snapshot.mark, snapshot.top
        mark_at, top_at = snapshot.mark_received_mono_ns, snapshot.top_received_mono_ns
        if mark is None or top is None or mark_at is None or top_at is None:
            return None
        quality = self._hub._policy
        top_age = (
            quality.max_age_book_top_throttled_ms
            if snapshot.top_throttled
            else quality.max_age_book_top_ms
        )
        if not (
            0 <= observed - mark_at <= quality.max_age_mark_ms * NS_PER_MS
            and 0 <= observed - top_at <= top_age * NS_PER_MS
        ):
            return None
        selected = read_guard(
            approved.book,
            live_ceilings=self._guards.live_ceilings,
            live_facts=self._guards.live_facts,
            live_leverage=self._guards.live_leverage,
            virtual_guard=None,
        ).select(now_utc_ns=now, max_age_ns=self._terms.max_guard_age_ns)
        cap = selected.entry_cap_bps(approved.family)
        if selected.guard is None or cap is None or now >= approved.valid_until_utc_ns:
            return None
        end = self._clock.monotonic_ns()
        if end < observed or end >= deadline_ns:
            return None
        self._last_mono = end
        # This is a planned bounded protection deadline, never a first-fill receipt.
        facts = PlanFacts(
            scope=self._scope,
            capabilities=capabilities,
            dispatch_key=key,
            role=ClientIdRole.ENT,
            revision=0,
            reference_price=mark.mark,
            mark_price=mark.mark,
            liquidation_price=None,
            best_opposite=top.ask if approved.side is Side.BUY else top.bid,
            max_slippage_bps=cap,
            now_utc_ns=now,
            now_mono_ns=end,
            gtd_s=self._settings.get(EXEC_ENTRY_GTD_S),
            gtx_ttl_s=self._settings.get(EXEC_ENTRY_GTX_TTL_S),
            resting_allowed=self._settings.get(EXEC_ENTRY_RESTING_ALLOWED),
            remainder_policy=RemainderPolicy(self._settings.get(EXEC_ENTRY_REMAINDER_POLICY)),
            protection_deadline_mono_ns=end
            + self._settings.get(PROTECT_VERIFY_DEADLINE_MS) * NS_PER_MS,
        )
        self._planned[task] = _NativePlanned(
            approved,
            spec,
            facts,
            _origin_json(ApprovedOrderIntent, approved),
            _origin_json(InstrumentRiskSpec, spec),
            _origin_json(PlanFacts, facts),
        )
        return spec, facts

    def _origin_engine(self, engine: ExecEngine) -> None:
        if (
            type(engine) is not ExecEngine
            or engine._plans is not self
            or engine._clock is not self._clock
            or type(engine._orders) is not NativeOrderRecords
            or engine._orders._engine is not engine
            or engine._orders._writer is not self._bundle.financial._store.owner
            or engine._orders._financial is not self._bundle.financial
            or engine._orders._clock is not self._clock
            or engine._orders._store.clock is not self._clock
        ):
            raise RuntimeInputsUnavailableError("NATIVE_PLAN_ENGINE_OWNER_CHANGED")
        self._capabilities._check_graph()

    def retain_dispatch(
        self,
        engine: ExecEngine,
        approved: ApprovedOrderIntent,
        spec: InstrumentRiskSpec,
        facts: PlanFacts,
        request: OrderRequest,
        record: DispatchRecord,
    ) -> None:
        self._origin_engine(engine)
        task = asyncio.current_task()
        if task is None:
            raise RuntimeInputsUnavailableError("NATIVE_PLAN_TASK_REQUIRED")
        planned = self._planned.pop(task, None)
        if (
            planned is None
            or task in self._origins
            or planned.approved is not approved
            or planned.spec is not spec
            or planned.facts is not facts
            or planned.approval_json != _origin_json(ApprovedOrderIntent, approved)
            or planned.spec_json != _origin_json(InstrumentRiskSpec, spec)
            or planned.facts_json != _origin_json(PlanFacts, facts)
            or type(request) is not OrderRequest
            or type(record) is not DispatchRecord
            or request.scope != self._scope
            or record.scope != self._scope
            or request.dispatch_key != facts.dispatch_key
            or record.key != facts.dispatch_key
            or request.key != record.instrument
            or request.key != approved.key
            or request.client_id != record.client_id
            or record.family is not approved.family
            or request.quantity != record.quantity
            or request.side is not record.side
            or request.reduce_only != record.reduce_only
        ):
            raise RuntimeInputsUnavailableError("NATIVE_PLAN_CALLBACK_ORIGIN_REFUSED")
        approved.verify()
        payload = canonical_bytes(
            {
                "format": "trader.native-plan-origin.v1",
                "approval_json": planned.approval_json,
                "spec_json": planned.spec_json,
                "facts_json": planned.facts_json,
                "request_json": _origin_json(OrderRequest, request),
                "record_json": canonical_bytes(record.body()).decode("ascii"),
            }
        )
        self._origins[task] = _NativeDispatchOrigin(engine, record, planned.approval_json, payload)

    def take_dispatch_origin(
        self,
        engine: ExecEngine,
        admitted_approval: ApprovedOrderIntent,
        record: DispatchRecord,
    ) -> bytes:
        self._origin_engine(engine)
        task = asyncio.current_task()
        if task is None:
            raise RuntimeInputsUnavailableError("NATIVE_PLAN_TASK_REQUIRED")
        origin = self._origins.pop(task, None)
        admitted_approval.verify()
        if (
            origin is None
            or origin.engine is not engine
            or origin.record is not record
            or origin.approval_json != _origin_json(ApprovedOrderIntent, admitted_approval)
        ):
            raise RuntimeInputsUnavailableError("NATIVE_PLAN_DISPATCH_ORIGIN_REFUSED")
        return origin.payload


class RuntimeInputs:
    """One service session's real restored owners, never a readiness DTO.

    Registry/read/Guard inputs are borrowed from their actual service producers.
    The default constructor has none while those producers are absent. The real
    default factory still calls this owner and receives an explicit unavailable
    result; it cannot replace missing inputs with an empty/healthy account.
    """

    def __init__(  # noqa: PLR0913 -- Explicit service-owned read/registry/Guard collaborators.
        self,
        settings: Settings,
        store: ExecutionStoreRuntime,
        bundle: DurableBinanceClockBundle,
        source: BinanceMarketSource,
        hub: MarketHub,
        *,
        configuration: NativeRuntimeConfiguration | None = None,
        registry_metadata: Mapping[VenueId, RegistryInput] | None = None,
        registry: VenueRegistry | None = None,
        venues: Mapping[VenueId, VenueSources] | None = None,
        guards: GuardSources | None = None,
        operating: OperatingReader | None = None,
        authorization: LiveAuthorizationSource | None = None,
        startup: VenueStart | None = None,
    ) -> None:
        if (
            type(settings) is not Settings
            or type(store) is not ExecutionStoreRuntime
            or type(bundle) is not DurableBinanceClockBundle
        ):
            raise TypeError("NATIVE_RUNTIME_INPUT_OWNERS_REQUIRED")
        if (
            bundle.financial._store.owner is not store.core_writer
            or source._bundle is not bundle
            or source._hub is not hub
            or hub._clock is not store.clock
        ):
            raise ValueError("NATIVE_RUNTIME_INPUT_WORLD_CHANGED")
        if registry is not None and type(registry) is not VenueRegistry:
            raise TypeError("NATIVE_VENUE_REGISTRY_REQUIRED")
        self.settings, self.store, self.bundle, self.source, self.hub = (
            settings,
            store,
            bundle,
            source,
            hub,
        )
        financial = bundle.financial
        if type(financial) is not DurableRiskPublication:
            raise TypeError("NATIVE_RUNTIME_FINANCIAL_OWNER_REQUIRED")
        self.financial, self.registry = financial, registry
        if configuration is not None and (
            type(configuration) is not NativeRuntimeConfiguration
            or source.configuration_owner is not configuration.native
        ):
            raise ValueError("NATIVE_CONFIGURATION_SOURCE_OWNER_CHANGED")
        self._configuration = configuration
        self.registry_metadata = MappingProxyType(dict(registry_metadata or {}))
        for venue, binding in self.registry_metadata.items():
            if type(binding) is not RegistryInput or type(binding.pin) is not str:
                raise RuntimeInputsUnavailableError("NATIVE_INSTALLED_REGISTRY_INPUT_REQUIRED")
            metadata = binding.source
            if (
                type(metadata) is not NativeImageRegistry
                or metadata._venue is not venue
                or metadata._clock is not store.clock
                or metadata._settings is not settings
                or metadata._pin != binding.pin
                or metadata.closed_now()
            ):
                raise RuntimeInputsUnavailableError("NATIVE_INSTALLED_REGISTRY_OWNER_CHANGED")
        if startup is not None and (
            type(startup) is not VenueStart
            or startup._registry is not registry
            or startup._ports.clock is not store.clock
        ):
            raise ValueError("NATIVE_REGISTRY_STARTUP_OWNER_CHANGED")
        self._startup = startup
        self._venues = MappingProxyType(dict(venues or {}))
        for venue, ports in self._venues.items():
            if (
                registry is None
                or not registry.is_connected(venue)
                or ports.account is not registry.account_port(venue)
            ):
                raise ValueError("NATIVE_ACCOUNT_REGISTRY_OWNER_CHANGED")
        self._guards = GuardSources() if guards is None else guards
        self._terms = policy_terms_from_settings(settings)
        limit_status = (
            LimitSetStatus.USER_SET
            if any(settings.versions.get(name, 0) for name in LIMIT_KEYS)
            else LimitSetStatus.REGISTRY_DEFAULT
        )
        collector = RiskCollector(
            self.financial.repository,
            venues=self._venues,
            operating=_UnobservedOperating() if operating is None else operating,
            clock=RepositoryClock(self.financial.repository),
            terms=self._terms,
            offline_limits=RiskLimitSet.from_values(settings.values, status=limit_status),
            guards=self._guards,
            stage_a=source.collect_stage_a,
            authorization=authorization,
        )
        self.risk = RiskEngine(
            self.financial.repository, collector, release_sha256=risk_release_sha256()
        )
        self._closed = False
        # One genuine native admission serves every venue through its actual
        # PreparedEntry. Preserve exact RiskEngine/intake identities required by
        # the original AsyncOmsRuntime binder; no adapter replaces that owner.
        self.intake = IntentIntake(self.risk)
        self._intents = IntentRepository(store.core_writer, timeout_ms=store.journal_timeout_ms)
        self._publication = NativeEntryPublication(self.risk, self.financial, self._intents)
        self._admission = NativeEntryAdmission(store, self.risk, self._publication)
        self._admission.bind_startup(self)
        self.intake.bind_entry_refusal(self._admission.entry_fence)
        self._execution: AsyncOmsRuntime | None = None
        self._starting: asyncio.Task[None] | None = None
        self._retiring: asyncio.Task[None] | None = None
        self._native_sources: list[NativeLocalStateSource] = []
        self._startup_error: BaseException | None = None

    def execution_inputs(  # noqa: C901, PLR0912 -- Distinct actual owner/face/registry refusals remain explicit.
        self,
        *,
        scope: VenueScope | None = None,
        writes: VenueWrites | None = None,
        capabilities: NativeBinanceCapabilities | None = None,
    ) -> ExecutionInputs:
        """Construct the real per-scope ports in the existing native startup worker.

        The service selects these from its actual connected registry/read owner;
        values here are construction inputs, not account/pin/phase authority.
        """
        if self._closed:
            raise RuntimeInputsUnavailableError("RUNTIME_INPUT_OWNER_CLOSED")
        registry, startup = self.registry, self._startup
        if registry is None or not self._venues or type(startup) is not VenueStart:
            raise RuntimeInputsUnavailableError(
                "NATIVE_ACCOUNT_READ_GUARD_REGISTRY_BINDINGS_REQUIRED"
            )
        if startup._registry is not registry or startup._ports.clock is not self.store.clock:
            raise RuntimeInputsUnavailableError("NATIVE_REGISTRY_STARTUP_OWNER_CHANGED")
        if scope is not None and type(scope) is not VenueScope:
            raise TypeError("NATIVE_EXECUTION_SCOPE_REQUIRED")
        if scope is None or writes is None:
            raise RuntimeInputsUnavailableError("NATIVE_PER_LANE_EXECUTION_BINDING_REQUIRED")
        if (
            scope.book is not RiskBook.LIVE
            or writes.scope != scope
            or not registry.is_connected(scope.venue_id)
        ):
            raise RuntimeInputsUnavailableError("NATIVE_EXECUTION_SCOPE_CHANGED")
        metadata = self.registry_metadata.get(scope.venue_id)
        if metadata is None or type(metadata.source) is not NativeImageRegistry:
            raise RuntimeInputsUnavailableError("NATIVE_INSTALLED_REGISTRY_REQUIRED")
        face: BinanceTradeFace | GateFaceCore
        if type(writes) is BinanceTradeFace:
            face = writes
        elif type(writes) is BybitTradeFace or type(writes) is OkxTradeFace:
            face = writes._core
        else:
            raise RuntimeInputsUnavailableError("NATIVE_ORIGINAL_TRADE_FACE_REQUIRED")
        if (
            face._scope != scope
            or face._registry is not metadata.source
            or face._registry_pin != metadata.pin
            or metadata.source.closed_now()
        ):
            raise RuntimeInputsUnavailableError("NATIVE_FACE_INSTALLED_REGISTRY_CHANGED")
        if scope.venue_id is not VenueId.BINANCE:
            raise RuntimeInputsUnavailableError("NATIVE_OTHER_VENUE_PLAN_SOURCE_REQUIRED")
        if capabilities is None:
            capabilities = NativeBinanceCapabilities(
                self.settings,
                self.bundle,
                self.source,
                self.hub,
                scope=scope,
                registry=metadata,
            )
        boot = read_boot_id()
        records = NativeOrderRecords(
            self.settings, self.store, self.financial, writes, boot_id=boot
        )
        occupancy = StoreOccupiedInstruments(
            self._intents, self.financial, book_terms=self._terms.book_terms
        )
        plans = NativeMarketPlans(
            self.settings,
            self.bundle,
            self.source,
            self.hub,
            scope=scope,
            capabilities=capabilities,
            guards=self._guards,
            terms=self._terms,
        )
        timing = ExecTiming(
            recv_window_write_ms=_registered_int(self.settings, "exec.recv_window_write_ms"),
            acceptance_margin_ms=_registered_int(self.settings, "exec.acceptance_margin_ms"),
            gate_write_timeout_ms=_registered_int(self.settings, "exec.gate.write_timeout_ms"),
            max_clock_uncertainty_ms=_registered_int(self.settings, "time.max_uncertainty_ms"),
        )
        rows = records._face._rows
        if type(rows) is not tuple:
            raise RuntimeInputsUnavailableError("NATIVE_EXECUTION_ROWS_REQUIRED")

        def build(native: OmsRuntime) -> ExecEngine:
            if (
                self._closed
                or native._store is not self.store
                or native._financial is not self.financial
            ):
                raise RuntimeInputsUnavailableError("NATIVE_EXECUTION_OWNER_CHANGED")
            return ExecEngine(
                clock=self.store.clock,
                journal=native._journal,
                writes=writes,
                rows=rows,
                admission=self._admission,
                plans=plans,
                uncertainty=NativeClockUncertainty(self.bundle),
                orders=records,
                oms=native._oms,
                outcomes=native._publication,
                occupancy=occupancy,
                intake=self.intake,
                timing=timing,
                boot_id=boot,
                system=self.store.journal,
            )

        return ExecutionInputs(self.financial, build)

    async def start_execution(self, execution: AsyncOmsRuntime) -> None:
        """Bind the private actual Engine before native desks and aggregate recovery.

        One exact session task retains startup, including a cancelled observer.
        Actual lane/source checks and VenueStart keep every original refusal.
        Neither successful task creation nor completion is a readiness receipt.
        """
        if (
            self._closed
            or type(execution) is not AsyncOmsRuntime
            or execution.borrowed_store is not self.store
            or execution._financial is not self.financial
            or execution._engine is None
            or execution._engine._admission is not self._admission
            or execution._engine._intake is not self.intake
        ):
            raise RuntimeInputsUnavailableError("NATIVE_PRIVATE_ENGINE_BINDING_REQUIRED")
        if self._execution is not None and self._execution is not execution:
            raise RuntimeInputsUnavailableError("NATIVE_STARTUP_EXECUTION_CHANGED")
        if self._starting is None:
            self._execution = execution
            self._starting = asyncio.create_task(self._start_execution(execution))
            self._starting.add_done_callback(_observe_lifetime)
        await asyncio.shield(self._starting)

    async def _start_execution(self, execution: AsyncOmsRuntime) -> None:
        registry, startup = self.registry, self._startup
        if type(registry) is not VenueRegistry or type(startup) is not VenueStart:
            raise RuntimeInputsUnavailableError("NATIVE_AGGREGATE_STARTUP_REQUIRED")
        for bundle in registry.bundles():
            for lane in bundle.lanes.values():
                if self._closed or type(lane) is not ReconStartLane:
                    raise RuntimeInputsUnavailableError("NATIVE_STARTUP_LANE_REQUIRED")
                source, repairs = lane._recon._async_local, lane._executor
                if (
                    type(source) is not NativeLocalStateSource
                    or source._store is not self.store
                    or source._financial is not self.financial
                    or source._recon is not lane._recon
                    or source._account is not bundle.accounts
                    or type(repairs) is not RepairExecutor
                    or type(repairs.desk) is not ProtectionDesk
                ):
                    raise RuntimeInputsUnavailableError("NATIVE_STARTUP_SOURCE_CHANGED")
                # Retain before the first potentially failing bind/await so a
                # partially initialized native source cannot escape teardown.
                self._native_sources.append(source)
                source.bind_desk(repairs.desk, execution=execution)
                await source.start(self.settings)
        if self._closed:
            raise RuntimeInputsUnavailableError("NATIVE_STARTUP_REVOKED")
        await startup.run()
        if self._closed:
            raise RuntimeInputsUnavailableError("NATIVE_STARTUP_REVOKED")

    async def quiesce(self) -> None:
        """Retire owned lane tasks and real native workers before borrowed owners."""
        self.revoke()
        if self._retiring is None:
            self._retiring = asyncio.create_task(self._quiesce())
            self._retiring.add_done_callback(_observe_lifetime)
        await asyncio.shield(self._retiring)

    async def _quiesce(self) -> None:
        failures: list[BaseException] = []
        if self._starting is not None:
            try:
                await asyncio.shield(self._starting)
            except BaseException as error:  # noqa: BLE001 -- Preserve the startup result separately from physical retirement.
                self._startup_error = error
        if self._startup is not None:
            try:
                await self._startup.close()
            except BaseException as error:  # noqa: BLE001 -- Native source retirement is independent of lane cancellation.
                failures.append(error)
        for source in self._native_sources:
            try:
                await source.quiesce()
            except BaseException as error:  # noqa: BLE001 -- Attempt each exact owned native source once.
                failures.append(error)
        if failures:
            raise BaseExceptionGroup("NATIVE_RECONCILIATION_RETIREMENT_UNCONFIRMED", failures)

    @property
    def reconciliation_retired(self) -> bool:
        task = self._retiring
        return (
            task is not None and task.done() and not task.cancelled() and task.exception() is None
        )

    def non_flat(self) -> bool | None:
        """Fresh original registry projections only; never wait on a writer/read."""
        registry = self.registry
        if self._closed or type(registry) is not VenueRegistry or not self._native_sources:
            return None
        unknown = False
        for bundle in registry.bundles():
            for book in bundle.books:
                account = bundle.accounts.account(book, bundle.venue)
                if account is None:
                    unknown = True
                elif account.positions:
                    return True
        return None if unknown else False

    def last_protect_verified_ns(self) -> int | None:
        """Original machine verification time; missing/failed custody stays unknown."""
        if self._closed or not self._native_sources:
            return None
        now = self.store.clock.monotonic_ns()
        values: list[int] = []
        for source in self._native_sources:
            desk = source._desk
            if (
                source._closed
                or source._checkpoint_failed
                or source._observation_failed
                or type(desk) is not ProtectionDesk
                or desk._checkpoint_owner is not source
            ):
                return None
            for cover in desk.covers():
                stamp = cover.trade.protection_verified_mono_ns
                if stamp is None or not 0 <= stamp <= now:
                    return None
                values.append(stamp)
        return min(values) if values else None

    def require_entry(self, intent: TradeIntent) -> None:
        """Every increase path checks current real startup; reductions keep original checks."""
        if type(intent) is not TradeIntent:
            raise TypeError("ACTUAL_ENTRY_INTENT_REQUIRED")
        if intent.action not in NEW_TRADE_ACTIONS:
            return
        registry, startup = self.registry, self._startup
        if (
            self._closed
            or self.store._closed
            or self.store.clock is not self.bundle.financial._store.owner.clock
            or self.store._core is not self.bundle.financial._store.owner
            or type(registry) is not VenueRegistry
            or type(startup) is not VenueStart
            or startup._registry is not registry
            or startup._ports.clock is not self.store.clock
            or not registry.is_connected(venue_of(intent.venue))
            or startup.entry_refusal(intent.book, venue_of(intent.venue)) is not None
        ):
            raise RuntimeInputsUnavailableError("NATIVE_CURRENT_ENTRY_STARTUP_UNAVAILABLE")

    def revoke(self) -> None:
        self._closed = True
        self._admission.close()
        if self._configuration is not None:
            self._configuration.close()


class NativeClockUncertainty:
    """Only the same restored owner's actual current measurement, never a donation."""

    def __init__(self, bundle: DurableBinanceClockBundle) -> None:
        self._bundle = bundle

    def uncertainty_ns(self) -> int | None:
        estimate = self._bundle.exchange_time.estimate()
        return estimate.uncertainty_ns if estimate.usable_for_signing else None


def _registered_int(settings: Settings, name: str) -> int:
    keys = tuple(key for key in REGISTERED_KEYS if key.name == name)
    if len(keys) != 1:
        raise RuntimeInputsUnavailableError("NATIVE_REGISTERED_EXECUTION_INPUT_REQUIRED")
    value = settings.get(keys[0])
    if type(value) is not int or value < 0:
        raise RuntimeInputsUnavailableError("NATIVE_REGISTERED_EXECUTION_INPUT_REFUSED")
    return value


def _observe_lifetime(task: asyncio.Task[None]) -> None:
    if not task.cancelled():
        task.exception()
