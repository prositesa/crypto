"""Service-owned restored risk and market planning inputs; values grant no authority.

The actual native bundle owns the FULL financial root and fresh time/market
producer. Missing read/account/Guard/registry collaborators stay unavailable.
No key, Core signer, caller readiness flag or replacement financial state exists.
"""

from __future__ import annotations

# ruff: noqa: SLF001 -- Pin actual native owners; no caller-created replacement receipts.
import asyncio
from dataclasses import dataclass, replace
from decimal import Context, Decimal, localcontext
from functools import partial
from types import CodeType, FunctionType, MappingProxyType
from typing import TYPE_CHECKING, Protocol
from weakref import WeakKeyDictionary, WeakSet

from pydantic import TypeAdapter

from trader.adapters.base.face_context import RegistryInput
from trader.adapters.base.sbox_verbs import SboxGateReader
from trader.adapters.binance.recon_reads import BinanceReconReads
from trader.adapters.binance.trade_face import BinanceTradeFace
from trader.adapters.bybit.trade_face import BybitTradeFace
from trader.adapters.okx.trade_face import OkxTradeFace
from trader.admin.ctl import market_source as native_market_source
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
from trader.execution.intake import IntakeResult, IntentIntake
from trader.execution.protection import ProtectionDesk
from trader.marketdata.session import MarketHub
from trader.recon.recon import Recon
from trader.recon.repairs import RepairExecutor
from trader.risk.engine import RiskEngine
from trader.risk.inputs import (
    _NATIVE_REPOSITORY_CLOCK_CLASS,
    _NATIVE_REPOSITORY_CLOCK_LAYOUT,
    _NATIVE_REPOSITORY_CLOCK_METHODS,
    GuardSources,
    MarketQuote,
    OperatingReader,
    OwnedInstruments,
    PolicyTerms,
    RepositoryClock,
    RiskCollector,
    VenueSources,
    read_guard,
)
from trader.risk.paper_prepared import _surface
from trader.store.repos.execution import IntentRepository
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.power.boot import read_boot_id
from trader.sys.service.binance_capabilities import NativeBinanceCapabilities
from trader.sys.service.entry_admission import NativeEntryAdmission
from trader.sys.service.entry_publication import NativeEntryPublication
from trader.sys.service.oms_runtime import AsyncOmsRuntime, ExecutionInputs, OmsRuntime
from trader.sys.service.operating_reader import (
    _NATIVE_OPERATING_CLASS,
    _NATIVE_OPERATING_LAYOUT,
    _NATIVE_OPERATING_METHODS,
    _NATIVE_OPERATING_STORE_BINDING,
    NativeOperatingReader,
)
from trader.sys.service.order_records import NativeOrderRecords
from trader.sys.service.recon_runtime import NativeLocalStateSource
from trader.sys.service.risk_wiring import DurableRiskPublication
from trader.sys.service.runtime_config import NativeRuntimeConfiguration
from trader.sys.service.sbox_channel import (
    NativeImageChannelProfile,
    NativeImageRegistry,
    NativeReadOpener,
)
from trader.sys.service.trade_wiring import StoreOccupiedInstruments
from trader.sys.venues.registry import VenueRegistry
from trader.sys.venues.start import ReconStartLane, VenueStart
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import NS_PER_MS, Clock
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import (
    AlgoStatus,
    MarginType,
    OrderStatus,
    Position,
    PositionDirection,
    Side,
)
from trader_domain.exec_ids import ClientIdRole
from trader_domain.exec_journal import DispatchRecord
from trader_domain.exec_plan import PlanFacts, RemainderPolicy
from trader_domain.outcomes import OutcomeClass
from trader_domain.recon_model import (
    AccountLifetime,
    AccountProjectionFacts,
    PositionRiskFact,
    ReadSet,
    SegmentReads,
    same_read_position_config,
)
from trader_domain.risk_inputs import (
    HeldPosition,
    InstrumentRiskSpec,
    LiquiditySource,
    MarkSample,
    PoolBalance,
    SymbolQuality,
    TopSample,
    VolumeSample,
    WorkingEntry,
    WorkingEntryState,
)
from trader_domain.risk_intent import NEW_TRADE_ACTIONS, RiskBook, TradeIntent
from trader_domain.risk_limits import LIMIT_KEYS, LimitSetStatus, RiskLimitSet
from trader_domain.risk_money import LiquidationStatus
from trader_domain.risk_verdict import ApprovedOrderIntent, RiskVerdict
from trader_domain.venue_models import (
    OrderRequest,
    VenueAlgo,
    VenueOrder,
    VenuePosition,
    VenueResult,
    VenueScope,
)
from trader_domain.venues import InstrumentKey, VenueId, venue_of

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping
    from typing import ClassVar

    from trader.adapters.base.gate_face import GateFaceCore
    from trader.risk.inputs import LiveAuthorizationSource
    from trader.risk.memory_store import NativeRiskRepository
    from trader_domain.exec_ids import DispatchKey
    from trader_domain.market_models import HubQuoteStatistics24hRead
    from trader_domain.risk_inputs import GlobalQuality, OperatingFacts
    from trader_domain.venue_ports import VenueWrites


class RuntimeInputsUnavailableError(RuntimeError):
    """An actual prerequisite is absent; neither retry nor entry is authorized."""


class RuntimeInputsPendingError(RuntimeInputsUnavailableError):
    """A known missing producer: public READ can remain, effects stay unavailable."""


class _UnobservedOperating:
    """No operating/health producer has reported a fact; never default healthy."""

    def operating(self) -> OperatingFacts | None:
        return None

    def global_quality(self) -> GlobalQuality | None:
        return None


def _check_operating_definition(
    current: type,
    original: type,
    layout: tuple[tuple[type, tuple[tuple[str, object], ...]], ...],
    methods: tuple[tuple[str, object, CodeType, dict[str, object]], ...],
) -> frozenset[str]:
    if current is not original:
        raise ValueError("NATIVE_OPERATING_ORIGINAL_DEFINITION_REQUIRED")
    mro = type.__getattribute__(original, "__mro__")
    if len(mro) != len(layout) or any(a is not b[0] for a, b in zip(mro, layout, strict=True)):
        raise ValueError("NATIVE_OPERATING_ORIGINAL_DEFINITION_REQUIRED")
    names: set[str] = set()
    for base, members in layout:
        namespace = vars(base)
        if len(namespace) != len(members) or any(
            namespace.get(name) is not value for name, value in members
        ):
            raise ValueError("NATIVE_OPERATING_ORIGINAL_DEFINITION_REQUIRED")
        names.update(namespace)
    if any(
        type(method) is not FunctionType
        or method.__code__ is not code
        or method.__globals__ is not globals_
        for _, method, code, globals_ in methods
    ):
        raise ValueError("NATIVE_OPERATING_ORIGINAL_DEFINITION_REQUIRED")
    return frozenset(names)


def _check_native_operating_reader(
    reader: OperatingReader | None,
    hub: MarketHub,
    clock: Clock,
    repository: object,
    *,
    store: ExecutionStoreRuntime | None = None,
) -> None:
    if reader is None:
        return
    reader_names = _check_operating_definition(
        NativeOperatingReader,
        _NATIVE_OPERATING_CLASS,
        _NATIVE_OPERATING_LAYOUT,
        _NATIVE_OPERATING_METHODS,
    )
    clock_names = _check_operating_definition(
        RepositoryClock,
        _NATIVE_REPOSITORY_CLOCK_CLASS,
        _NATIVE_REPOSITORY_CLOCK_LAYOUT,
        _NATIVE_REPOSITORY_CLOCK_METHODS,
    )
    if type(reader) is not _NATIVE_OPERATING_CLASS:
        raise TypeError("NATIVE_OPERATING_READER_REQUIRED")
    namespace = object.__getattribute__(reader, "__dict__")
    if type(namespace) is not dict or reader_names.intersection(namespace):
        raise ValueError("NATIVE_OPERATING_ORIGINAL_DEFINITION_REQUIRED")
    owned = namespace.get("_owned")
    if type(owned) is not _NATIVE_REPOSITORY_CLOCK_CLASS:
        raise ValueError("NATIVE_OPERATING_READER_OWNER_CHANGED")
    owned_namespace = object.__getattribute__(owned, "__dict__")
    if type(owned_namespace) is not dict or clock_names.intersection(owned_namespace):
        raise ValueError("NATIVE_OPERATING_ORIGINAL_DEFINITION_REQUIRED")
    if (
        namespace.get("hub") is not hub
        or namespace.get("clock") is not clock
        or namespace.get("repository") is not repository
        or owned_namespace.get("_repository") is not repository
        or owned_namespace.get("_clock") is not clock
    ):
        raise ValueError("NATIVE_OPERATING_READER_OWNER_CHANGED")
    health_store = namespace.get("_store")
    if health_store is not None and (
        (store is not None and health_store is not store)
        or _NATIVE_OPERATING_STORE_BINDING(reader) is None
    ):
        raise ValueError("NATIVE_OPERATING_STORE_OWNER_CHANGED")


def _native_operating_port(
    reader: OperatingReader | None,
    hub: MarketHub,
    clock: Clock,
    repository: object,
    *,
    store: ExecutionStoreRuntime | None = None,
) -> OperatingReader:
    if reader is not None:
        _check_native_operating_reader(reader, hub, clock, repository, store=store)
        return reader
    _check_operating_definition(
        _UnobservedOperating,
        _UNOBSERVED_OPERATING_CLASS,
        _UNOBSERVED_OPERATING_LAYOUT,
        _UNOBSERVED_OPERATING_METHODS,
    )
    return _UNOBSERVED_OPERATING_CLASS()


def _check_bound_operating_reader(
    expected: OperatingReader,
    hub: MarketHub,
    clock: Clock,
    repository: object,
    current: OperatingReader,
    *,
    store: ExecutionStoreRuntime | None = None,
) -> None:
    if current is not expected:
        raise ValueError("NATIVE_OPERATING_READER_OWNER_CHANGED")
    if type(expected) is _UNOBSERVED_OPERATING_CLASS:
        names = _check_operating_definition(
            _UnobservedOperating,
            _UNOBSERVED_OPERATING_CLASS,
            _UNOBSERVED_OPERATING_LAYOUT,
            _UNOBSERVED_OPERATING_METHODS,
        )
        namespace = object.__getattribute__(expected, "__dict__")
        if type(namespace) is not dict or names.intersection(namespace):
            raise ValueError("NATIVE_OPERATING_ORIGINAL_DEFINITION_REQUIRED")
        return
    _check_native_operating_reader(current, hub, clock, repository, store=store)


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


_INTAKE_LATEST = IntentIntake.latest
_RISK_EVALUATE = RiskEngine.evaluate
_RISK_RECHECK = RiskEngine.recheck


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
        intake: IntentIntake,
        capabilities: NativeBinanceCapabilities,
        guards: GuardSources,
        terms: PolicyTerms,
    ) -> None:
        if (
            type(source) is not BinanceMarketSource
            or type(bundle) is not DurableBinanceClockBundle
            or type(scope) is not VenueScope
            or type(intake) is not IntentIntake
            or type(intake._risk_gate) is not RiskEngine
            or intake._risk_gate._repository is not bundle.repository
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
        self._intake, self._risk = intake, intake._risk_gate
        self._risk_source = self._risk._source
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

    def _held_result(self, approved: ApprovedOrderIntent) -> IntakeResult | None:
        if (
            self._intake._risk_gate is not self._risk
            or self._risk._repository is not self._bundle.repository
            or self._risk._source is not self._risk_source
            or getattr(self._risk.evaluate, "__func__", None) is not _RISK_EVALUATE
            or getattr(self._risk.recheck, "__func__", None) is not _RISK_RECHECK
            or getattr(self._intake.latest, "__func__", None) is not _INTAKE_LATEST
        ):
            return None
        record = self._intake._records.get(approved.intent_id)
        if record is None or record.result is None:
            return None
        held = self._intake.latest(record.intent)
        if (
            held is not record.result
            or held.intent is not record.intent
            or held.answer is None
            or held.answer.approval is not approved
        ):
            return None
        approved.verify()
        verdict = held.answer.verdict
        if (
            type(verdict) is not RiskVerdict
            or verdict.dry_run
            or RiskVerdict.from_record(verdict.to_record()).verdict_hash != approved.verdict_hash
        ):
            return None
        return held

    async def inputs(  # noqa: PLR0911 -- Independent unknown/stale source refusals.
        self, approved: ApprovedOrderIntent, key: DispatchKey, *, deadline_ns: int
    ) -> tuple[InstrumentRiskSpec, PlanFacts] | None:
        task = asyncio.current_task()
        if task is None:
            raise RuntimeInputsUnavailableError("NATIVE_PLAN_TASK_REQUIRED")
        self._planned.pop(task, None)
        self._origins.pop(task, None)
        approved.verify()
        record = self._intake._records.get(approved.intent_id)
        held = self._held_result(approved)
        if record is None or held is None or held.answer is None:
            return None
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
        if (
            capabilities is None
            or observed < before
            or observed >= deadline_ns
            or self._intake._records.get(approved.intent_id) is not record
            or self._held_result(approved) is not held
        ):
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
        if (
            end < observed
            or end >= deadline_ns
            or self._intake._records.get(approved.intent_id) is not record
            or self._held_result(approved) is not held
        ):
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
            liquidation_price=held.answer.verdict.liq_price_estimate,
            # Only the original owned approved risk path reaches this point.
            # Every accepted _Sized uses _liquidation: PRICE has a price, NONE
            # has none; failures/immediate estimates cannot retain approval.
            liquidation_status=(
                LiquidationStatus.NONE
                if held.answer.verdict.liq_price_estimate is None
                else LiquidationStatus.PRICE
            ),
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
            or engine._intake is not self._intake
            or type(engine._orders) is not NativeOrderRecords
            or engine._orders._writer is not self._bundle.financial._store.owner
            or engine._orders._financial is not self._bundle.financial
            or engine._orders._clock is not self._clock
            or engine._orders._store.clock is not self._clock
        ):
            raise RuntimeInputsUnavailableError("NATIVE_PLAN_ENGINE_OWNER_CHANGED")
        engine._orders.check_engine(engine)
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


_POSITION_FACTS = BinanceReconReads.position_facts
_RECON_POSITION_RECEIPTS = Recon.position_receipts


@dataclass(frozen=True, slots=True, weakref_slot=True, eq=False)
class _NativePositionFacts:
    owner: NativeBinanceProjection
    task: asyncio.Task[object]
    reader: BinanceReconReads
    result: VenueResult[tuple[VenuePosition, ...]]
    positions: tuple[Position, ...]


@dataclass(frozen=True, slots=True, weakref_slot=True, eq=False)
class _NativeProjectionResult:
    owner: NativeBinanceProjection
    read: ReadSet
    task: asyncio.Task[object]
    source: NativeLocalStateSource
    store: ExecutionStoreRuntime
    financial: DurableRiskPublication
    clock: Clock
    facts: AccountProjectionFacts
    positions: tuple[VenuePosition, ...]


class NativeBinanceProjection:
    """Actual signed-read supplements, bound to the native Recon pass lifetime.

    Parsed positions are consumed before the next await and retained only by the
    actual pass. The pure model still validates every exposure and derives local
    protection/trade attribution; this producer supplies neither readiness nor
    new risk authority, midnight equity, FX, a stop or an invented key epoch.
    """

    def __init__(
        self,
        settings: Settings,
        store: ExecutionStoreRuntime,
        financial: DurableRiskPublication,
        *,
        book: RiskBook,
        reads: Mapping[ContractVenue, BinanceReconReads],
    ) -> None:
        if (
            type(settings) is not Settings
            or type(store) is not ExecutionStoreRuntime
            or type(financial) is not DurableRiskPublication
            or financial._store.owner is not store.core_writer
            or financial._store.owner.clock is not store.clock
            or type(book) is not RiskBook
            or not reads
        ):
            raise TypeError("NATIVE_PROJECTION_OWNERS_REQUIRED")
        self._settings = settings
        self._store, self._financial, self._clock, self._book = store, financial, store.clock, book
        self._reads = MappingProxyType(dict(reads))
        self._recon: Recon | None = None
        self._closed = False
        self._issued: WeakSet[_NativePositionFacts] = WeakSet()
        self._native_attempts: WeakKeyDictionary[asyncio.Task[object], ReadSet] = (
            WeakKeyDictionary()
        )
        self._native_results: WeakSet[_NativeProjectionResult] = WeakSet()
        self._last_mono = -1
        self._graphs: dict[
            ContractVenue, tuple[SboxGateReader, NativeReadOpener, NativeImageChannelProfile]
        ] = {}
        for segment, reader in self._reads.items():
            if type(reader) is not BinanceReconReads or reader.scope != VenueScope(
                book=book,
                venue_id=VenueId.BINANCE,
                segment=segment,
            ):
                raise TypeError("NATIVE_PROJECTION_READ_SCOPE_REQUIRED")
            gate = reader._reader
            if (
                type(gate) is not SboxGateReader
                or type(gate._opener) is not NativeReadOpener
                or type(gate._opener._source) is not NativeImageChannelProfile
            ):
                raise TypeError("NATIVE_PROJECTION_READ_GRAPH_REQUIRED")
            self._graphs[segment] = gate, gate._opener, gate._opener._source
            self._check_reader(reader)

    def _check_reader(self, reader: BinanceReconReads) -> None:
        gate = reader._reader
        captured = self._graphs.get(reader.scope.segment)
        if (
            captured is None
            or gate is not captured[0]
            or gate._opener is not captured[1]
            or gate._opener._source is not captured[2]
            or self._closed
            or self._store._closed
            or reader._clock is not self._clock
            or self._reads.get(reader.scope.segment) is not reader
            or type(gate) is not SboxGateReader
            or gate._clock is not self._clock
            or type(gate._opener) is not NativeReadOpener
            or gate._opener._clock is not self._clock
            or gate._opener._purpose != "gate.read"
            or type(gate._opener._source) is not NativeImageChannelProfile
            or gate._opener._source._settings is not self._settings
            or gate._opener._source._clock is not self._clock
            or gate._opener._source.closed_now()
            or gate._opener._closed
            or getattr(reader.position_facts, "__func__", None) is not _POSITION_FACTS
        ):
            raise RuntimeInputsUnavailableError("NATIVE_PROJECTION_READ_OWNER_CHANGED")

    def bind(self, recon: Recon) -> None:
        if (
            self._closed
            or self._recon is not None
            or type(recon) is not Recon
            or recon._clock is not self._clock
            or recon._book is not self._book
            or recon._venue is not VenueId.BINANCE
            or recon._projection is not self
            or type(recon._local) is not NativeLocalStateSource
            or recon._local._store is not self._store
            or recon._local._financial is not self._financial
            or set(recon._reads) != set(self._reads)
            or any(recon._reads[key] is not value for key, value in self._reads.items())
            or getattr(recon.position_receipts, "__func__", None) is not _RECON_POSITION_RECEIPTS
        ):
            raise RuntimeInputsUnavailableError("NATIVE_PROJECTION_RECON_OWNER_REQUIRED")
        self._recon = recon

    def capture_positions(
        self,
        reader: object,
        result: VenueResult[tuple[VenuePosition, ...]],
    ) -> object:
        recon, task = self._recon, asyncio.current_task()
        if (
            recon is None
            or task is None
            or recon._pass_task is not task
            or type(reader) is not BinanceReconReads
            or type(result) is not VenueResult
        ):
            raise RuntimeInputsUnavailableError("NATIVE_PROJECTION_PASS_REQUIRED")
        self._check_reader(reader)
        before = self._clock.monotonic_ns()
        if before < self._last_mono:
            raise RuntimeInputsUnavailableError("NATIVE_PROJECTION_CLOCK_ROLLBACK")
        self._last_mono = before
        parsed = reader.position_facts(result)
        after = self._clock.monotonic_ns()
        if after < before:
            raise RuntimeInputsUnavailableError("NATIVE_PROJECTION_CLOCK_ROLLBACK")
        self._last_mono = after
        if parsed is None:
            return None
        receipt = _NativePositionFacts(self, task, reader, result, parsed)
        self._issued.add(receipt)
        return receipt

    def facts(  # noqa: PLR0911 -- Keep native receipt/data refusals explicit.
        self, read: ReadSet
    ) -> AccountProjectionFacts | None:
        recon, task = self._recon, asyncio.current_task()
        if (
            self._closed
            or recon is None
            or task is None
            or type(read) is not ReadSet
            or read.book is not self._book
            or read.venue_id is not VenueId.BINANCE
            or not read.full
            or self._store._closed
        ):
            return None
        current = self._clock.monotonic_ns()
        if current < self._last_mono or current < read.observed_mono_ns:
            return None
        self._last_mono = current
        receipts = recon.position_receipts(read)
        if len(receipts) != len(self._reads):
            return None
        positions: list[PositionRiskFact] = []
        pools: list[PoolBalance] = []
        entries: list[WorkingEntry] = []
        try:
            for reader in self._reads.values():
                self._check_reader(reader)
                owned = tuple(item for item in receipts if item[0] is reader)
                if len(owned) != 1:
                    return None
                _, result, receipt = owned[0]
                if (
                    type(receipt) is not _NativePositionFacts
                    or receipt not in self._issued
                    or receipt.owner is not self
                    or receipt.task is not task
                    or receipt.reader is not reader
                    or receipt.result is not result
                ):
                    return None
                self._issued.discard(receipt)
                packet = read.segment(reader.scope)
                if packet is None or packet.positions is None or packet.balances is None:
                    return None
                if (
                    not packet.positions.complete
                    or not packet.balances.complete
                    or packet.positions.result.outcome.outcome_class is not OutcomeClass.ACCEPTED
                    or packet.balances.result.outcome.outcome_class is not OutcomeClass.ACCEPTED
                    or packet.positions.result.snapshot != result.snapshot
                    or result.snapshot is None
                    or len(receipt.positions) != len(result.snapshot)
                    or packet.balances.result.snapshot is None
                ):
                    return None
                segment_facts = _native_projection_segment(read, packet, receipt.positions)
                if segment_facts is None:
                    return None
                native_pools, native_positions, native_entries = segment_facts
                pools.extend(native_pools)
                positions.extend(native_positions)
                entries.extend(native_entries)
            return AccountProjectionFacts(
                book=self._book,
                venue_id=VenueId.BINANCE,
                observed_mono_ns=read.observed_mono_ns,
                as_of_utc_ns=read.as_of_utc_ns,
                lifetime=AccountLifetime.EXCHANGE_ACCOUNT,
                lifetime_source="BINANCE_GATE_READ",
                pools=tuple(pools),
                positions=tuple(positions),
                working_entries=tuple(entries),
            )
        except ValueError:
            # Native typed-data disagreement is an unavailable projection, not
            # a fabricated empty/healthy account or a new read/retry.
            return None

    def prepare_native(self, read: ReadSet, source: NativeLocalStateSource) -> object:
        """Convert once; the actual native transaction owns this result's lifetime."""
        recon, task = self._recon, asyncio.current_task()
        if (
            task is None
            or recon is None
            or recon._pass_task is not task
            or type(source) is not NativeLocalStateSource
            or recon._local is not source
            or source._store is not self._store
            or source._financial is not self._financial
            or self._native_attempts.get(task) is read
            or type(read) is not ReadSet
            or len(read.segments) != len(self._reads)
            or {packet.scope for packet in read.segments}
            != {reader.scope for reader in self._reads.values()}
            or not recon.position_receipts(read)
        ):
            raise RuntimeInputsUnavailableError("NATIVE_PROJECTION_ATTEMPT_REFUSED")
        # Mark before fallible conversion. Partial consumption cannot be retried.
        self._native_attempts[task] = read
        facts = self.facts(read)
        if facts is None:
            raise RuntimeInputsUnavailableError("NATIVE_PROJECTION_FACTS_UNAVAILABLE")
        rows: list[VenuePosition] = []
        for packet in read.segments:
            if packet.positions is None or packet.positions.result.snapshot is None:
                raise RuntimeInputsUnavailableError("NATIVE_PROJECTION_ROWS_UNAVAILABLE")
            for row in packet.positions.result.snapshot:
                if row.signed_quantity != 0 and row.margin_type is MarginType.UNKNOWN:
                    margin, leverage = same_read_position_config(read, row)
                    joined = row.model_copy(update={"margin_type": margin, "leverage": leverage})
                else:
                    joined = row
                rows.append(joined)
        result = _NativeProjectionResult(
            self,
            read,
            task,
            source,
            self._store,
            self._financial,
            self._clock,
            facts,
            tuple(rows),
        )
        self._native_results.add(result)
        return result

    def retained_facts(self, read: ReadSet, opaque: object) -> AccountProjectionFacts | None:
        """Consume the same successful native result on its original pass task."""
        recon, task = self._recon, asyncio.current_task()
        if (
            type(opaque) is not _NativeProjectionResult
            or opaque not in self._native_results
            or opaque.owner is not self
            or opaque.read is not read
            or opaque.task is not task
            or recon is None
            or recon._pass_task is not task
            or recon._local is not opaque.source
            or opaque.source._store is not self._store
            or opaque.source._financial is not self._financial
            or opaque.store is not self._store
            or opaque.financial is not self._financial
            or opaque.clock is not self._clock
            or self._closed
            or self._store._closed
            or not recon.position_receipts(read)
        ):
            return None
        self._native_results.discard(opaque)
        current = self._clock.monotonic_ns()
        if current < self._last_mono or current < read.observed_mono_ns:
            return None
        self._last_mono = current
        for reader in self._reads.values():
            self._check_reader(reader)
        return opaque.facts

    def close(self) -> None:
        # Only supplemental DATA is retired here. Native Recon/Store worker
        # quiescence remains the original owners' physical responsibility.
        self._closed = True
        self._issued.clear()
        self._native_results.clear()
        self._native_attempts.clear()


def _native_projection_segment(  # noqa: C901, PLR0911, PLR0912 -- Explicit unavailable-data refusals.
    read: ReadSet,
    packet: SegmentReads,
    original_positions: tuple[Position, ...],
) -> tuple[tuple[PoolBalance, ...], tuple[PositionRiskFact, ...], tuple[WorkingEntry, ...]] | None:
    """Pure same-packet agreement/math; these inputs themselves grant no custody."""
    if (
        packet.positions is None
        or packet.balances is None
        or not packet.positions.complete
        or not packet.balances.complete
        or packet.positions.result.outcome.outcome_class is not OutcomeClass.ACCEPTED
        or packet.balances.result.outcome.outcome_class is not OutcomeClass.ACCEPTED
        or packet.positions.result.snapshot is None
        or packet.balances.result.snapshot is None
        or len(packet.positions.result.snapshot) != len(original_positions)
    ):
        return None
    segment = packet.scope.segment
    positions: list[PositionRiskFact] = []
    pools: list[PoolBalance] = []
    entries: list[WorkingEntry] = []
    isolated_pnl: dict[str, Decimal] = {}
    for row in packet.positions.result.snapshot:
        original = tuple(p for p in original_positions if p.symbol == row.key.symbol)
        if len(original) != 1:
            return None
        parsed = original[0]
        if (
            parsed.position_amount != row.signed_quantity
            or parsed.unrealized_pnl != row.unrealized_pnl
            or parsed.entry_price != row.entry_price
            or (parsed.mark_price if parsed.mark_price > 0 else None) != row.mark_price
            or parsed.liquidation_price != row.liquidation_price
        ):
            return None
        if row.signed_quantity == 0:
            if parsed.unrealized_pnl != 0:
                return None
            continue
        margin, leverage = row.margin_type, row.leverage
        if margin is MarginType.UNKNOWN:
            margin, leverage = same_read_position_config(read, row)
        if margin not in {MarginType.CROSSED, MarginType.ISOLATED} or leverage is None:
            return None
        if parsed.margin_asset is not None and parsed.margin_asset != row.margin_asset:
            return None
        if parsed.margin_type is not None and parsed.margin_type is not margin:
            return None
        if parsed.leverage is not None and parsed.leverage != leverage:
            return None
        if margin is MarginType.CROSSED and parsed.isolated_wallet not in {
            None,
            Decimal(0),
        }:
            return None
        if margin is MarginType.ISOLATED:
            if parsed.isolated_wallet is None:
                return None
            with localcontext(Context(prec=400)):
                isolated_pnl[row.margin_asset] = (
                    isolated_pnl.get(row.margin_asset, Decimal(0)) + parsed.unrealized_pnl
                )
        positions.append(
            PositionRiskFact(
                packet.scope,
                HeldPosition(
                    symbol=row.key.symbol,
                    venue=segment,
                    direction=(
                        PositionDirection.LONG
                        if row.signed_quantity > 0
                        else PositionDirection.SHORT
                    ),
                    quantity=abs(row.signed_quantity),
                    entry_price=parsed.entry_price,
                    liquidation_price=(
                        parsed.liquidation_price if parsed.liquidation_price > 0 else None
                    ),
                    margin_type=margin,
                    leverage=leverage,
                    isolated_wallet=(
                        parsed.isolated_wallet if margin is MarginType.ISOLATED else None
                    ),
                    margin_asset=row.margin_asset,
                    stop_price=None,
                    trade_ref=None,
                ),
            )
        )
    balances = packet.balances.result.snapshot
    if any(asset not in {balance.asset for balance in balances} for asset in isolated_pnl):
        return None
    for balance in balances:
        if balance.unrealized_pnl is None or balance.available_balance is None:
            return None
        with localcontext(Context(prec=400)):
            margin_balance = (
                balance.wallet_balance
                + balance.unrealized_pnl
                + isolated_pnl.get(balance.asset, Decimal(0))
            )
        pools.append(
            PoolBalance(
                venue=segment,
                asset=balance.asset,
                wallet_balance=balance.wallet_balance,
                margin_balance=margin_balance,
                available_balance=balance.available_balance,
            )
        )
    supplied = _native_working_entries(packet)
    if supplied is None:
        return None
    entries.extend(supplied)
    return tuple(pools), tuple(positions), tuple(entries)


def _native_working_entries(packet: SegmentReads) -> tuple[WorkingEntry, ...] | None:
    entries: list[WorkingEntry] = []
    quantity: Decimal | None
    price: Decimal | None
    for captured in (packet.orders, packet.algos):
        if (
            captured is None
            or not captured.complete
            or captured.result.outcome.outcome_class is not OutcomeClass.ACCEPTED
            or captured.result.snapshot is None
        ):
            return None
        for row in captured.result.snapshot:
            if type(row) is VenueOrder:
                active = row.status in {
                    OrderStatus.NEW,
                    OrderStatus.PARTIALLY_FILLED,
                    OrderStatus.UNKNOWN,
                }
                reducing = row.reduce_only is True
                quantity, price = row.quantity - row.executed_quantity, row.price
            elif type(row) is VenueAlgo:
                active = row.status in {
                    AlgoStatus.NEW,
                    AlgoStatus.TRIGGERING,
                    AlgoStatus.TRIGGERED,
                    AlgoStatus.UNKNOWN,
                }
                reducing = row.reduce_only is True or row.close_position is True
                quantity, price = row.quantity, row.limit_price
            else:
                return None
            if not active or reducing:
                continue
            if (
                quantity is None
                or quantity <= 0
                or price is None
                or price <= 0
                or row.client_id is None
            ):
                return None
            if row.side not in {Side.BUY, Side.SELL}:
                return None
            entries.append(
                WorkingEntry(
                    symbol=row.key.symbol,
                    venue=row.scope.segment,
                    direction=PositionDirection.LONG
                    if row.side is Side.BUY
                    else PositionDirection.SHORT,
                    quantity=quantity,
                    price=price,
                    stop_price=None,
                    client_order_id=row.client_id,
                    trade_ref=None,
                    state=WorkingEntryState.UNKNOWN
                    if row.status.value == "UNKNOWN"
                    else WorkingEntryState.WORKING,
                )
            )
    return tuple(entries)


class NativeQuoteInputs(Protocol):
    """Only public quote DATA and borrowed-read retirement; never entry permission."""

    _source: BinanceMarketSource
    _hub: MarketHub
    _repository: NativeRiskRepository
    _clock: Clock
    _corrected: RepositoryClock
    _cache: dict[str, HubQuoteStatistics24hRead]
    _tickets: dict[str, int]
    _refresh_sequence: int
    _pending: dict[asyncio.Future[None], asyncio.Task[object]]
    _closed: bool

    def __init__(
        self,
        source: BinanceMarketSource,
        hub: MarketHub | None,
        repository: NativeRiskRepository,
        clock: Clock,
    ) -> None: ...
    async def refresh(self, key: InstrumentKey) -> None: ...
    def quote(self, key: InstrumentKey) -> MarketQuote | None: ...
    def revoke(self) -> None: ...
    async def quiesce(self) -> None: ...


class _NativeQuoteConstructor(Protocol):
    def __call__(
        self,
        source: BinanceMarketSource,
        hub: MarketHub | None,
        repository: NativeRiskRepository,
        clock: Clock,
    ) -> NativeQuoteInputs: ...


def _native_quote_defined_function(candidate: object) -> FunctionType:
    """Type-check only the defining completion's newly created Python functions."""
    if type(candidate) is not FunctionType:
        raise RuntimeInputsUnavailableError("NATIVE_QUOTES_ORIGINAL_CALLBACK_REQUIRED")
    return candidate


def _native_quote_view_callbacks(
    originals: FunctionType,
    validate: FunctionType,
    defined: Callable[[object], FunctionType] = _native_quote_defined_function,
) -> tuple[FunctionType, ...]:
    raw_type, raw_vars = type, vars
    function_kind, property_kind = FunctionType, property
    error = RuntimeInputsUnavailableError

    def view(
        source: BinanceMarketSource, hub: MarketHub, reading: HubQuoteStatistics24hRead
    ) -> object:
        native = originals(source)
        if native is None or native.source.get("_hub") is not hub:
            raise error("NATIVE_QUOTES_OWNER_CHANGED")
        # The original validator reaches the earlier Hub metadata/root bridge.
        # A successful Source context alone is not a view-origin grant.
        validate(source, reading)
        selected = raw_vars(raw_type(hub)).get("view")
        if raw_type(selected) is not property_kind or raw_type(selected.fget) is not function_kind:
            raise error("NATIVE_QUOTES_ORIGINAL_CALLBACK_REQUIRED")
        result: object = selected.fget(hub)
        return result

    def symbol(
        source: BinanceMarketSource,
        actual_view: object,
        name: str,
        reading: HubQuoteStatistics24hRead,
    ) -> object:
        native = originals(source)
        if native is None or native.hub.get("_view") is not actual_view:
            raise error("NATIVE_QUOTES_OWNER_CHANGED")
        validate(source, reading)
        selected = raw_vars(raw_type(actual_view)).get("symbol")
        if raw_type(selected) is not function_kind:
            raise error("NATIVE_QUOTES_ORIGINAL_CALLBACK_REQUIRED")
        result: object = selected(actual_view, name)
        return result

    def verdict(
        source: BinanceMarketSource,
        actual_view: object,
        name: str,
        reading: HubQuoteStatistics24hRead,
    ) -> object:
        native = originals(source)
        if native is None or native.hub.get("_view") is not actual_view:
            raise error("NATIVE_QUOTES_OWNER_CHANGED")
        validate(source, reading)
        selected = raw_vars(raw_type(actual_view)).get("verdict")
        if raw_type(selected) is not function_kind:
            raise error("NATIVE_QUOTES_ORIGINAL_CALLBACK_REQUIRED")
        result: object = selected(actual_view, name)
        return result

    return tuple(defined(fn) for fn in (view, symbol, verdict))


def _native_quote_source_callbacks(
    originals: FunctionType,
    defined: Callable[[object], FunctionType] = _native_quote_defined_function,
    views: Callable[
        [FunctionType, FunctionType], tuple[FunctionType, ...]
    ] = _native_quote_view_callbacks,
) -> tuple[FunctionType, ...]:
    raw_type, raw_vars = type, vars
    function_kind = FunctionType
    error = RuntimeInputsUnavailableError

    async def read(source: BinanceMarketSource, name: str) -> HubQuoteStatistics24hRead:
        if originals(source) is None:
            raise error("NATIVE_QUOTES_NATIVE_SOURCE_UNAVAILABLE")
        selected = raw_vars(raw_type(source)).get("quote_statistics_24h_snapshot")
        if raw_type(selected) is not function_kind:
            raise error("NATIVE_QUOTES_ORIGINAL_CALLBACK_REQUIRED")
        result: HubQuoteStatistics24hRead = await selected(source, name)
        return result

    def validate(source: BinanceMarketSource, reading: HubQuoteStatistics24hRead) -> None:
        if originals(source) is None:
            raise error("NATIVE_QUOTES_NATIVE_SOURCE_UNAVAILABLE")
        selected = raw_vars(raw_type(source)).get("_validate_quote_statistics_24h_read")
        if raw_type(selected) is not function_kind:
            raise error("NATIVE_QUOTES_ORIGINAL_CALLBACK_REQUIRED")
        selected(source, reading)

    return (
        defined(read),
        defined(validate),
        *views(originals, defined(validate)),
    )


def _native_quote_sources(
    defined: Callable[[object], FunctionType] = _native_quote_defined_function,
    callbacks: Callable[[FunctionType], tuple[FunctionType, ...]] = _native_quote_source_callbacks,
) -> tuple[FunctionType, ...]:
    raw_type, raw_vars = type, vars
    every, paired, size = all, zip, len
    function_kind = FunctionType
    error = RuntimeInputsUnavailableError
    clock_kind, clock_layout, clock_methods = (
        _NATIVE_REPOSITORY_CLOCK_CLASS,
        _NATIVE_REPOSITORY_CLOCK_LAYOUT,
        _NATIVE_REPOSITORY_CLOCK_METHODS,
    )
    context_role = native_market_source._CONTRACT_SOURCE_CONTEXT_ROLE
    context = context_role[0]
    utc = raw_vars(RepositoryClock)["now_utc_ns"]
    surfaces = tuple(
        _surface(kind)
        for kind in (
            RepositoryClock,
            MarketQuote,
            MarkSample,
            VolumeSample,
            TopSample,
            SymbolQuality,
        )
    )
    functions = (context, utc)
    if not every(raw_type(fn) is function_kind for fn in functions):
        raise error("NATIVE_QUOTES_ORIGINAL_CALLBACK_REQUIRED")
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
        for fn in functions
    )

    def originals(
        source: BinanceMarketSource,
    ) -> native_market_source._ContractSourceContext | None:
        # Only the earlier original Source context may authenticate Source/Hub/View.
        # No candidate class namespace or view getter is captured at consumer EOF.
        if (
            native_market_source._CONTRACT_SOURCE_CONTEXT_ROLE is not context_role
            or native_market_source._CONTRACT_SOURCE_CONTEXT is not context
            or not every(
                fn.__code__ is code
                and fn.__globals__ is home
                and fn.__closure__ is cells
                and fn.__defaults__ is defaults
                and fn.__kwdefaults__ is keywords
                and size(fn.__closure__ or ()) == size(values)
                and every(
                    cell.cell_contents is value
                    for cell, value in paired(fn.__closure__ or (), values, strict=True)
                )
                for fn, code, home, cells, values, defaults, keywords in roles
            )
        ):
            raise error("NATIVE_QUOTES_ORIGINAL_CALLBACK_REQUIRED")
        native: native_market_source._ContractSourceContext | None = context(source)
        for surface in surfaces:
            surface.check()
        if (
            RepositoryClock is not clock_kind
            or _NATIVE_REPOSITORY_CLOCK_CLASS is not clock_kind
            or _NATIVE_REPOSITORY_CLOCK_LAYOUT is not clock_layout
            or _NATIVE_REPOSITORY_CLOCK_METHODS is not clock_methods
            or not every(
                raw_vars(base).get(name) is value
                for base, slots in clock_layout
                for name, value in slots
            )
            or not every(
                raw_vars(clock_kind).get(name) is fn
                and fn.__code__ is code
                and fn.__globals__ is home
                for name, fn, code, home in clock_methods
            )
        ):
            raise error("NATIVE_QUOTES_ORIGINAL_CALLBACK_REQUIRED")
        return native

    read, validate, view, symbol, verdict = callbacks(defined(originals))

    return tuple(
        defined(fn) for fn in (originals, context, read, validate, view, symbol, verdict, utc)
    )


def _native_quote_initializer(
    originals: FunctionType,
    defined: Callable[[object], FunctionType] = _native_quote_defined_function,
) -> FunctionType:
    raw_type, raw_get = type, object.__getattribute__
    source_kind, hub_kind, corrected_kind = BinanceMarketSource, MarketHub, RepositoryClock
    error = RuntimeInputsUnavailableError

    def initialize(
        self: NativeQuoteInputs,
        source: BinanceMarketSource,
        hub: MarketHub | None,
        repository: NativeRiskRepository,
        clock: Clock,
    ) -> None:
        # Construction joins original owners only. It does not require a
        # market publication or manufacture one before the Hub has started.
        originals(source)
        if raw_type(source) is not source_kind:
            raise error("NATIVE_QUOTES_OWNER_CHANGED")
        if hub is None:
            hub = raw_get(source, "__dict__").get("_hub")
        corrected = corrected_kind(repository)
        if (
            raw_type(source) is not source_kind
            or raw_type(hub) is not hub_kind
            or raw_get(source, "__dict__").get("_hub") is not hub
            or raw_get(hub, "__dict__").get("_clock") is not clock
            or raw_get(corrected, "__dict__").get("_clock") is not clock
        ):
            raise error("NATIVE_QUOTES_OWNER_CHANGED")
        self._source, self._hub, self._repository, self._clock = source, hub, repository, clock
        self._corrected = corrected
        self._cache: dict[str, HubQuoteStatistics24hRead] = {}
        self._tickets: dict[str, int] = {}
        self._refresh_sequence = 0
        self._pending: dict[asyncio.Future[None], asyncio.Task[object]] = {}
        self._closed = False

    return defined(initialize)


def _native_quote_refresher(
    current: FunctionType,
    read: FunctionType,
    validate: FunctionType,
    defined: Callable[[object], FunctionType] = _native_quote_defined_function,
) -> FunctionType:
    raw_type, every, paired = type, all, zip
    key_kind, segment = InstrumentKey, ContractVenue.USD_M
    error, loop, active_task = (
        RuntimeInputsUnavailableError,
        asyncio.get_running_loop,
        asyncio.current_task,
    )

    async def refresh(self: NativeQuoteInputs, key: InstrumentKey) -> None:
        if current(self, allow_closed=False) is None:
            raise error("NATIVE_QUOTES_NATIVE_SOURCE_UNAVAILABLE")
        if raw_type(key) is not key_kind:
            raise error("NATIVE_QUOTES_INSTRUMENT_REQUIRED")
        if key.segment is not segment:
            return
        name = key.symbol
        source, tickets, cache = self._source, self._tickets, self._cache
        self._refresh_sequence += 1
        ticket = self._refresh_sequence
        tickets[name] = ticket
        cache.pop(name, None)
        pending = self._pending
        completed = loop().create_future()
        task = active_task()
        if task is None:
            raise error("NATIVE_QUOTES_ACTUAL_ASYNC_TASK_REQUIRED")
        pending[completed] = task
        check = current
        expected = (
            check.__code__,
            check.__globals__,
            check.__closure__,
            tuple(cell.cell_contents for cell in check.__closure__ or ()),
            check.__defaults__,
            check.__kwdefaults__,
        )
        try:
            reading = await read(source, name)
            if (
                check.__code__ is not expected[0]
                or check.__globals__ is not expected[1]
                or check.__closure__ is not expected[2]
                or not every(
                    cell.cell_contents is value
                    for cell, value in paired(check.__closure__ or (), expected[3], strict=True)
                )
                or check.__defaults__ is not expected[4]
                or check.__kwdefaults__ is not expected[5]
            ):
                raise error("NATIVE_QUOTES_ORIGINAL_CHECK_REQUIRED")
            if check(self, allow_closed=False) is None:
                raise error("NATIVE_QUOTES_NATIVE_SOURCE_UNAVAILABLE")
            validate(source, reading)
            if tickets.get(name) != ticket:
                raise error("NATIVE_QUOTES_REFRESH_SUPERSEDED")
            statistics = reading.observation.statistics
            if statistics.symbol != name or statistics.venue is not key.segment:
                raise error("NATIVE_QUOTES_INSTRUMENT_CHANGED")
            cache[name] = reading
        finally:
            pending.pop(completed, None)
            if tickets.get(name) == ticket:
                tickets.pop(name, None)
            if not completed.done():
                completed.set_result(None)

    return defined(refresh)


def _native_quote_reader(
    current: FunctionType,
    validate: FunctionType,
    view: FunctionType,
    symbol: FunctionType,
    verdict: FunctionType,
    utc: FunctionType,
    defined: Callable[[object], FunctionType] = _native_quote_defined_function,
) -> FunctionType:
    raw_type, key_kind, segment = type, InstrumentKey, ContractVenue.USD_M
    factor = NS_PER_MS
    quote_kind, mark_kind, volume_kind, top_kind = MarketQuote, MarkSample, VolumeSample, TopSample
    quality_of, liquidity_source = SymbolQuality.of, LiquiditySource.MARKET_VIEW

    def receipt_utc(now: int, after: int, received: int | None) -> int | None:
        # The owned reading occurs no later than `after`: this is conservative,
        # never a fresh-now timestamp or a younger receipt than the actual one.
        if received is None or received < 0 or received > after:
            return None
        converted = now - (after - received)
        return None if converted < 0 else converted

    def quote(self: NativeQuoteInputs, key: InstrumentKey) -> MarketQuote | None:
        if (
            current(self, allow_closed=False) is None
            or raw_type(key) is not key_kind
            or key.segment is not segment
        ):
            return None
        reading = self._cache.get(key.symbol)
        if reading is None:
            return None
        validate(self._source, reading)
        before = self._clock.monotonic_ns()
        now = utc(self._corrected)
        after = self._clock.monotonic_ns()
        statistics = reading.observation.statistics
        at = statistics.close_ms * factor
        if (
            now is None
            or after < before
            or reading.completed_mono_ns > before
            or statistics.symbol != key.symbol
            or statistics.venue is not key.segment
            or at > now
        ):
            return None
        actual_view = view(self._source, self._hub, reading)
        snapshot = symbol(self._source, actual_view, key.symbol, reading)
        quality = verdict(self._source, actual_view, key.symbol, reading)
        if (
            snapshot is None
            or snapshot.record.venue is not key.segment
            or snapshot.record.symbol != key.symbol
        ):
            return None
        quality_at = receipt_utc(now, after, quality.as_of_mono_ns)
        if quality_at is None:
            return None
        mark_at = receipt_utc(now, after, snapshot.mark_received_mono_ns)
        top_at = receipt_utc(now, after, snapshot.top_received_mono_ns)
        mark, top = snapshot.mark, snapshot.top
        return quote_kind(
            mark=None
            if mark is None or mark_at is None
            else mark_kind(
                mark_price=mark.mark,
                index_price=mark.index,
                funding_rate=mark.funding_rate,
                next_funding_ms=mark.next_funding_ms,
                as_of_utc_ns=mark_at,
            ),
            last_price=statistics.last_price,
            last_price_as_of_utc_ns=at,
            quality=quality_of(quality, venue=key.segment, as_of_utc_ns=quality_at),
            source=liquidity_source,
            volume=volume_kind(quote_volume_24h=statistics.quote_volume, as_of_utc_ns=at),
            top=None
            if top is None or top_at is None
            else top_kind(best_bid=top.bid, best_ask=top.ask, as_of_utc_ns=top_at),
            impact=None,
        )

    return defined(quote)


def _native_quote_retirement(
    current: FunctionType,
    defined: Callable[[object], FunctionType] = _native_quote_defined_function,
) -> tuple[FunctionType, FunctionType]:
    shield, gather, tuple_of = asyncio.shield, asyncio.gather, tuple

    def revoke(self: NativeQuoteInputs) -> None:
        current(self, allow_closed=True)
        self._closed = True
        self._cache.clear()

    async def quiesce(self: NativeQuoteInputs) -> None:
        current(self, allow_closed=True)
        self._closed = True
        self._cache.clear()
        pending = tuple_of(self._pending)
        if pending:
            await shield(gather(*pending))
        current(self, allow_closed=True)

    return defined(revoke), defined(quiesce)


def _native_quote_selector(
    current: FunctionType,
    current_role: tuple[object, ...],
    kind: type[NativeQuoteInputs],
    defined: Callable[[object], FunctionType] = _native_quote_defined_function,
) -> FunctionType:
    raw_type, raw_vars, every, paired, function_kind = type, vars, all, zip, FunctionType
    error = RuntimeInputsUnavailableError

    def operation(owner: NativeQuoteInputs, name: str) -> FunctionType:
        if (
            current.__code__ is not current_role[0]
            or current.__globals__ is not current_role[1]
            or current.__closure__ is not current_role[2]
            or not every(
                cell.cell_contents is value
                for cell, value in paired(current.__closure__ or (), current_role[3], strict=True)
            )
            or current.__defaults__ is not current_role[4]
            or current.__kwdefaults__ is not current_role[5]
        ):
            raise error("NATIVE_QUOTES_ORIGINAL_CHECK_REQUIRED")
        current(owner, allow_closed=name in ("revoke", "quiesce"))
        if name not in ("refresh", "quote", "revoke", "quiesce"):
            raise error("NATIVE_QUOTES_UNKNOWN_OPERATION")
        selected: object = raw_vars(kind)[name]
        if raw_type(selected) is not function_kind:
            raise error("NATIVE_QUOTES_ORIGINAL_CALLBACK_REQUIRED")
        return selected

    return defined(operation)


def _native_quote_constructor(
    kind: type[NativeQuoteInputs],
    originals: FunctionType,
    defined: Callable[[object], FunctionType] = _native_quote_defined_function,
) -> FunctionType:
    raw_vars, every, paired, size = vars, all, zip, len
    error, function_kind = RuntimeInputsUnavailableError, FunctionType
    methods = tuple(
        raw_vars(kind)[name] for name in ("__init__", "refresh", "quote", "revoke", "quiesce")
    )
    functions = (
        originals,
        *methods,
        *(
            cell.cell_contents
            for method in methods
            for cell in method.__closure__ or ()
            if type(cell.cell_contents) is function_kind
        ),
    )
    layout, mro = tuple(raw_vars(kind).items()), kind.__mro__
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
        for fn in functions
    )

    def construct(
        source: BinanceMarketSource,
        hub: MarketHub | None,
        repository: NativeRiskRepository,
        clock: Clock,
    ) -> NativeQuoteInputs:
        if (
            kind.__mro__ != mro
            or size(raw_vars(kind)) != size(layout)
            or not every(raw_vars(kind).get(name) is value for name, value in layout)
            or not every(
                fn.__code__ is code
                and fn.__globals__ is home
                and fn.__closure__ is cells
                and size(fn.__closure__ or ()) == size(values)
                and every(
                    cell.cell_contents is value
                    for cell, value in paired(fn.__closure__ or (), values, strict=True)
                )
                and fn.__defaults__ is defaults
                and fn.__kwdefaults__ is keywords
                for fn, code, home, cells, values, defaults, keywords in roles
            )
        ):
            raise error("NATIVE_QUOTES_ORIGINAL_CALLBACK_REQUIRED")
        originals(source)
        return kind(source, hub, repository, clock)

    return defined(construct)


def _native_quote_exports(
    kind: type[NativeQuoteInputs],
    current: FunctionType,
    current_role: tuple[object, ...],
    originals: FunctionType,
    constructing: Callable[..., FunctionType] = _native_quote_constructor,
    selecting: Callable[..., FunctionType] = _native_quote_selector,
) -> tuple[FunctionType, FunctionType]:
    """Complete the two fixed exports; builders are not live runtime dispatchers."""
    select = selecting(current, current_role, kind)
    return constructing(kind, originals), select


def _complete_native_market_quotes(
    capture: Callable[[], tuple[FunctionType, ...]] = _native_quote_sources,
    initializing: Callable[[FunctionType], FunctionType] = _native_quote_initializer,
    refreshing: Callable[
        [FunctionType, FunctionType, FunctionType], FunctionType
    ] = _native_quote_refresher,
    quoting: Callable[..., FunctionType] = _native_quote_reader,
    retiring: Callable[
        [FunctionType], tuple[FunctionType, FunctionType]
    ] = _native_quote_retirement,
    exporting: Callable[..., tuple[FunctionType, FunctionType]] = _native_quote_exports,
    defining: Callable[[object], FunctionType] = _native_quote_defined_function,
) -> tuple[
    type[NativeQuoteInputs],
    _NativeQuoteConstructor,
    Callable[[NativeQuoteInputs, str], FunctionType],
]:
    raw_type, raw_vars, every, paired, size = type, vars, all, zip, len
    error = RuntimeInputsUnavailableError
    originals, context, read, validate, view, symbol, verdict, utc = capture()
    initialize = initializing(originals)

    class NativeMarketQuotes:
        """Actual Hub snapshot DATA, in the instrument's original quote currency.

        closeTime is the exchange rolling-window end. The reported price does
        not assert that a trade occurred at closeTime. Receipt ages retain the
        actual Hub monotonic observations and the owned corrected UTC bracket.
        """

        __slotnames__: ClassVar[list[str]]
        _source: BinanceMarketSource
        _hub: MarketHub
        _repository: NativeRiskRepository
        _clock: Clock
        _corrected: RepositoryClock
        _cache: dict[str, HubQuoteStatistics24hRead]
        _tickets: dict[str, int]
        _refresh_sequence: int
        _pending: dict[asyncio.Future[None], asyncio.Task[object]]
        _closed: bool

        __slots__ = (
            "_cache",
            "_clock",
            "_closed",
            "_corrected",
            "_hub",
            "_pending",
            "_refresh_sequence",
            "_repository",
            "_source",
            "_tickets",
        )

        def __init__(
            self,
            source: BinanceMarketSource,
            hub: MarketHub | None,
            repository: NativeRiskRepository,
            clock: Clock,
        ) -> None:
            initialize(self, source, hub, repository, clock)

        async def refresh(self, key: InstrumentKey) -> None:
            current(self, allow_closed=False)
            await refresh(self, key)

        def quote(self, key: InstrumentKey) -> MarketQuote | None:
            current(self, allow_closed=False)
            result: MarketQuote | None = quote(self, key)
            return result

        def revoke(self) -> None:
            revoke(self)

        async def quiesce(self) -> None:
            await quiesce(self)

    kind = NativeMarketQuotes
    originals_role = (
        originals,
        originals.__code__,
        originals.__globals__,
        originals.__closure__,
        tuple(cell.cell_contents for cell in originals.__closure__ or ()),
        originals.__defaults__,
        originals.__kwdefaults__,
    )

    def current(owner: NativeQuoteInputs, *, allow_closed: bool = False) -> object:
        # No owner fields or Source getters precede the original metadata fence.
        for fn, code, home, cells, values, defaults, keywords in (
            local_roles if allow_closed else roles
        ):
            if (
                fn.__code__ is not code
                or fn.__globals__ is not home
                or fn.__closure__ is not cells
                or fn.__defaults__ is not defaults
                or fn.__kwdefaults__ is not keywords
                or size(fn.__closure__ or ()) != size(values)
                or not every(
                    cell.cell_contents is value
                    for cell, value in paired(fn.__closure__ or (), values, strict=True)
                )
            ):
                raise error("NATIVE_QUOTES_ORIGINAL_CALLBACK_REQUIRED")
        if (
            raw_type(owner) is not kind
            or kind.__mro__ != mro
            or size(raw_vars(kind)) != size(layout)
            or not every(raw_vars(kind).get(name) is value for name, value in layout)
        ):
            raise error("NATIVE_QUOTES_ORIGINAL_OWNER_REQUIRED")
        if allow_closed:
            return None  # Retirement only joins original local borrows; no Source admission/read.
        native: native_market_source._ContractSourceContext | None = originals(owner._source)
        world_changed = native is not None and (
            native.repository_owner is not owner._repository
            or native.source.get("_hub") is not owner._hub
            or native.hub.get("_clock") is not owner._clock
        )
        if world_changed or owner._closed:
            raise error(
                "NATIVE_QUOTES_OWNER_CHANGED" if world_changed else "NATIVE_QUOTES_OWNER_CLOSED"
            )
        return native

    current_function = defining(current)
    refresh = refreshing(current_function, read, validate)
    quote = quoting(current_function, validate, view, symbol, verdict, utc)
    revoke, quiesce = retiring(current_function)
    kind.__slotnames__ = list(kind.__slots__)
    layout, mro = tuple(raw_vars(kind).items()), kind.__mro__
    functions = (
        initialize,
        refresh,
        quote,
        revoke,
        quiesce,
        *(raw_vars(kind)[name] for name in ("__init__", "refresh", "quote", "revoke", "quiesce")),
    )
    local_roles = tuple(
        (
            fn,
            fn.__code__,
            fn.__globals__,
            fn.__closure__,
            tuple(cell.cell_contents for cell in fn.__closure__ or ()),
            fn.__defaults__,
            fn.__kwdefaults__,
        )
        for fn in functions
    )
    roles = (
        originals_role,
        (
            context,
            context.__code__,
            context.__globals__,
            context.__closure__,
            tuple(cell.cell_contents for cell in context.__closure__ or ()),
            context.__defaults__,
            context.__kwdefaults__,
        ),
        *(
            (
                fn,
                fn.__code__,
                fn.__globals__,
                fn.__closure__,
                tuple(cell.cell_contents for cell in fn.__closure__ or ()),
                fn.__defaults__,
                fn.__kwdefaults__,
            )
            for fn in (read, validate, view, symbol, verdict, utc)
        ),
        *local_roles,
    )
    current_role = (
        current.__code__,
        current.__globals__,
        current.__closure__,
        tuple(cell.cell_contents for cell in current.__closure__ or ()),
        current.__defaults__,
        current.__kwdefaults__,
    )

    construct, operation = exporting(kind, current_function, current_role, originals)
    return kind, construct, operation


NativeMarketQuotes, _native_market_quotes, _native_market_quote_operation = (
    _complete_native_market_quotes()
)
del (
    _complete_native_market_quotes,
    _native_quote_sources,
    _native_quote_source_callbacks,
    _native_quote_view_callbacks,
    _native_quote_initializer,
    _native_quote_refresher,
    _native_quote_reader,
    _native_quote_retirement,
    _native_quote_selector,
    _native_quote_constructor,
    _native_quote_defined_function,
    _native_quote_exports,
)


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
        self._quote_inputs = _native_market_quotes(source, hub, financial.repository, store.clock)
        operating_port = _native_operating_port(
            operating, hub, store.clock, financial.repository, store=store
        )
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
        self._venues = MappingProxyType(
            {
                venue: replace(ports, quotes=self._quote_inputs)
                if venue is VenueId.BINANCE
                else ports
                for venue, ports in (venues or {}).items()
            }
        )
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
            operating=operating_port,
            operating_guard=partial(
                _check_bound_operating_reader,
                operating_port,
                hub,
                store.clock,
                financial.repository,
                store=store,
            ),
            clock=RepositoryClock(self.financial.repository),
            terms=self._terms,
            offline_limits=RiskLimitSet.from_values(settings.values, status=limit_status),
            guards=self._guards,
            stage_a=source.collect_stage_a,
            authorization=authorization,
            quote_refresh=self._quote_inputs.refresh,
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
        self._projections: dict[RiskBook, NativeBinanceProjection] = {}
        self._execution: AsyncOmsRuntime | None = None
        self._starting: asyncio.Task[None] | None = None
        self._retiring: asyncio.Task[None] | None = None
        self._native_sources: list[NativeLocalStateSource] = []
        self._startup_error: BaseException | None = None

    def native_binance_projection(
        self, book: RiskBook, reads: Mapping[ContractVenue, BinanceReconReads]
    ) -> NativeBinanceProjection:
        if self._closed:
            raise RuntimeInputsUnavailableError("RUNTIME_INPUT_OWNER_CLOSED")
        original = self._projections.get(book)
        if original is not None:
            if set(original._reads) != set(reads) or any(
                original._reads[key] is not value for key, value in reads.items()
            ):
                raise RuntimeInputsUnavailableError("NATIVE_PROJECTION_REPLACEMENT_REFUSED")
            return original
        source = NativeBinanceProjection(
            self.settings, self.store, self.financial, book=book, reads=reads
        )
        self._projections[book] = source
        return source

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
            raise RuntimeInputsPendingError("NATIVE_ACCOUNT_READ_GUARD_REGISTRY_BINDINGS_REQUIRED")
        if startup._registry is not registry or startup._ports.clock is not self.store.clock:
            raise RuntimeInputsUnavailableError("NATIVE_REGISTRY_STARTUP_OWNER_CHANGED")
        if scope is not None and type(scope) is not VenueScope:
            raise TypeError("NATIVE_EXECUTION_SCOPE_REQUIRED")
        if scope is None or writes is None:
            raise RuntimeInputsPendingError("NATIVE_PER_LANE_EXECUTION_BINDING_REQUIRED")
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
            raise RuntimeInputsPendingError("NATIVE_OTHER_VENUE_PLAN_SOURCE_REQUIRED")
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
            intake=self.intake,
            capabilities=capabilities,
            guards=self._guards,
            terms=self._terms,
        )
        timing = ExecTiming(
            recv_window_write_ms=_registered_int(self.settings, "exec.recv_window_write_ms"),
            acceptance_margin_ms=_registered_int(self.settings, "exec.acceptance_margin_ms"),
            gate_write_timeout_ms=_registered_int(self.settings, "exec.gate.write_timeout_ms"),
            max_clock_uncertainty_ms=self.bundle.service.policy.max_uncertainty_ms,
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

    async def _start_execution(self, execution: AsyncOmsRuntime) -> None:  # noqa: C901, PLR0912 -- One actual per-venue source binds every captured segment desk before start.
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
                ):
                    raise RuntimeInputsUnavailableError("NATIVE_STARTUP_SOURCE_CHANGED")
                desks = repairs.desks
                if (
                    type(desks) is not tuple
                    or not desks
                    or any(type(desk) is not ProtectionDesk for desk in desks)
                    or len({id(desk) for desk in desks}) != len(desks)
                    or any(owned is source for owned in self._native_sources)
                ):
                    raise RuntimeInputsUnavailableError("NATIVE_STARTUP_DESK_SET_CHANGED")
                # Retain before the first potentially failing bind/await so a
                # partially initialized native source cannot escape teardown.
                self._native_sources.append(source)
                if bundle.accounts.venue is VenueId.BINANCE:
                    projection = lane._recon._projection
                    if (
                        type(projection) is not NativeBinanceProjection
                        or self._projections.get(lane._recon._book) is not projection
                    ):
                        raise RuntimeInputsUnavailableError("NATIVE_STARTUP_PROJECTION_REQUIRED")
                    if projection._recon is None:
                        projection.bind(lane._recon)
                    elif projection._recon is not lane._recon:
                        raise RuntimeInputsUnavailableError("NATIVE_STARTUP_PROJECTION_CHANGED")
                for desk in desks:
                    source.bind_desk(desk, execution=execution)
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
        await _native_market_quote_operation(self._quote_inputs, "quiesce")(self._quote_inputs)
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
            desks = source._owned_desks
            if (
                source._closed
                or source._checkpoint_failed
                or source._observation_failed
                or not source._desks_frozen
                or not desks
                or len(desks) != len(source._desks)
            ):
                return None
            for scope, desk in desks:
                if (
                    type(desk) is not ProtectionDesk
                    or source._desks.get(scope) is not desk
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
        _native_market_quote_operation(self._quote_inputs, "revoke")(self._quote_inputs)
        self._admission.close()
        for projection in self._projections.values():
            projection.close()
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


# The absent-source port is pinned too; it never reports favourable health.
_UNOBSERVED_OPERATING_CLASS = _UnobservedOperating
_UNOBSERVED_OPERATING_LAYOUT = tuple(
    (base, tuple(vars(base).items())) for base in _UnobservedOperating.__mro__
)
_UNOBSERVED_OPERATING_METHODS = tuple(
    (name, method, method.__code__, method.__globals__)
    for name, method in (
        ("operating", _UnobservedOperating.operating),
        ("global_quality", _UnobservedOperating.global_quality),
    )
)
