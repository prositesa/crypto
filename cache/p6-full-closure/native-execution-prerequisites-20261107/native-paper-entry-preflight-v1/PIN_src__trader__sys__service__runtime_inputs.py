"""Service-owned restored risk and market planning inputs; values grant no authority.

The actual native bundle owns the FULL financial root and fresh time/market
producer. Missing read/account/Guard/registry collaborators stay unavailable.
No key, Core signer, caller readiness flag or replacement financial state exists.
"""

from __future__ import annotations

# ruff: noqa: SLF001 -- Pin actual native owners; no caller-created replacement receipts.
import asyncio
from dataclasses import dataclass
from decimal import Context, Decimal, localcontext
from hashlib import sha256
from types import MappingProxyType
from typing import TYPE_CHECKING
from weakref import WeakKeyDictionary, WeakSet

from pydantic import TypeAdapter

from trader.adapters.base.face_context import RegistryInput
from trader.adapters.base.sbox_verbs import SboxGateReader
from trader.adapters.binance.recon_reads import BinanceReconReads
from trader.adapters.binance.trade_face import BinanceTradeFace
from trader.adapters.bybit.trade_face import BybitTradeFace
from trader.adapters.okx.trade_face import OkxTradeFace
from trader.admin.ctl.clock_service import DurableBinanceClockBundle, _OwnedExchangeTime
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
from trader.recon.recon import Recon
from trader.recon.repairs import RepairExecutor
from trader.risk.durable_repository import native_method_matches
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
from trader.store.journal_db import key_text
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
from trader.sys.service.sbox_channel import (
    NativeImageChannelProfile,
    NativeImageRegistry,
    NativeReadOpener,
)
from trader.sys.service.trade_wiring import StoreOccupiedInstruments
from trader.sys.venues.registry import RegistryPhase, VenueRegistry
from trader.sys.venues.start import ReconStartLane, VenueStart, VenueStartPorts
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import NS_PER_MS, Clock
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
    PoolBalance,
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
    VenueFill,
    VenueOrder,
    VenuePosition,
    VenueResult,
    VenueScope,
)
from trader_domain.venues import VenueId, venue_of

_STARTUP_SYSTEM_METHODS = (
    ("resume_system", ExecEngine.resume_system),
    ("_resume_system", ExecEngine._resume_system),
)

if TYPE_CHECKING:
    from collections.abc import Mapping

    from trader.adapters.base.gate_face import GateFaceCore
    from trader.marketdata.session import MarketHub
    from trader.risk.inputs import LiveAuthorizationSource
    from trader.store.writer_thread import WriterThread
    from trader.sys.venues.registry import VenueFinisher
    from trader_domain.contract_family import ContractVenue
    from trader_domain.exec_ids import DispatchKey
    from trader_domain.risk_inputs import GlobalQuality, OperatingFacts
    from trader_domain.venue_ports import VenueWrites
    from trader_domain.venues import InstrumentKey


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


@dataclass(frozen=True, slots=True)
class _NativePlanned:
    approved: ApprovedOrderIntent
    spec: InstrumentRiskSpec
    facts: PlanFacts
    approval_json: str
    spec_json: str
    facts_json: str
    read_context: _NativeDispatchReads


@dataclass(frozen=True, slots=True)
class _NativeDispatchOrigin:
    engine: ExecEngine
    record: DispatchRecord
    approval_json: str
    payload: bytes
    read_context: _NativeDispatchReads


@dataclass(frozen=True, slots=True, eq=False)
class _NativeDispatchReads:
    """Registered original completed reads, not a deserialized approval."""

    owner: NativeMarketPlans
    task: asyncio.Task[object]
    reader: BinanceReconReads
    key: InstrumentKey
    position: VenuePosition
    positions: VenueResult[tuple[VenuePosition, ...]]
    fills: VenueResult[tuple[VenueFill, ...]]
    cursor: int
    until: int
    position_mono: int
    fills_mono: int
    deadline: int
    boot_id: str
    positions_sha: str
    fills_sha: str

    def document(self, record: DispatchRecord) -> str:
        self.owner._check_dispatch_reads(self)
        if (record.scope, record.instrument, record.tx2_boot_id) != (
            self.position.scope,
            self.key,
            self.boot_id,
        ):
            raise RuntimeInputsUnavailableError("NATIVE_DISPATCH_READ_RECORD_CHANGED")
        return canonical_bytes(
            {
                "format": "trader.native-dispatch-read-context.v1",
                "dispatch_key": key_text(record.key),
                "request_sha256": record.request_hash,
                "boot_id": self.boot_id,
                "position_json": _origin_json(VenuePosition, self.position),
                "fills_cursor": str(self.cursor),
                "fills_until_ms": self.until,
                "pre_fill_ids": sorted(row.trade_id for row in self.fills.snapshot or ()),
                "position_received_mono_ns": self.position_mono,
                "fills_received_mono_ns": self.fills_mono,
                "position_result_sha256": self.positions_sha,
                "fills_result_sha256": self.fills_sha,
            }
        ).decode("ascii")


@dataclass(frozen=True, slots=True, eq=False)
class _RegisteredDispatchReads:
    context: _NativeDispatchReads
    seal: str
    positions: VenueResult[tuple[VenuePosition, ...]]
    fills: VenueResult[tuple[VenueFill, ...]]
    position_snapshot: tuple[VenuePosition, ...]
    fills_snapshot: tuple[VenueFill, ...]


def _origin_json[T](model: type[T], value: T) -> str:
    return canonical_bytes(
        loads_strict(TypeAdapter(model).dump_json(value, warnings="error"))
    ).decode("ascii")


_INTAKE_LATEST = IntentIntake.latest
_RISK_EVALUATE = RiskEngine.evaluate
_RISK_RECHECK = RiskEngine.recheck
_DISPATCH_POSITIONS = BinanceReconReads.positions
_DISPATCH_FILLS = BinanceReconReads.fills_since
_DISPATCH_POSITION_FACTS = BinanceReconReads.position_facts
_DISPATCH_TIME_SAMPLE = _OwnedExchangeTime.signing_timestamp_ms
_DISPATCH_TIME_ESTIMATE = _OwnedExchangeTime.estimate
_DISPATCH_STORE_CURRENT = ExecutionStoreRuntime._generation_current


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
        projection: NativeBinanceProjection | None = None,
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
        self._projection = projection
        self._dispatch_store = (
            projection._store if type(projection) is NativeBinanceProjection else None
        )
        self._dispatch_owner: WriterThread | None = None
        self._dispatch_generation: object | None = None
        store = self._dispatch_store
        if store is not None:
            if type(store) is not ExecutionStoreRuntime:
                raise TypeError("NATIVE_DISPATCH_STORE_OWNER_REQUIRED")
            # This original short lock protects lifetime fields only. Actual
            # SQL custody stays at the original Writer/FULL publication boundary.
            with store._lifetime:
                owner, generation = store._core, store._generation
                if (
                    owner is None
                    or generation is None
                    or owner is not bundle.financial._store.owner
                    or owner.closed
                    or not _DISPATCH_STORE_CURRENT(store, owner, generation, self._clock)
                ):
                    raise TypeError("NATIVE_DISPATCH_STORE_OWNER_REQUIRED")
                self._dispatch_owner, self._dispatch_generation = owner, generation
        exchange_time = bundle.exchange_time
        if type(exchange_time) is not _OwnedExchangeTime:
            raise TypeError("NATIVE_DISPATCH_CLOCK_OWNER_REQUIRED")
        self._exchange_time = exchange_time
        self._clock_owner = bundle.repository.clock_source()
        self._dispatch_reads: dict[asyncio.Task[object], _RegisteredDispatchReads] = {}
        # Only the actual callback Task can hand its own result to the native
        # TX1 consumer. Weak keys discard abandoned DATA with the caller; these
        # records own no writer job, key, descriptor or physical cleanup debt.
        self._planned: WeakKeyDictionary[asyncio.Task[object], _NativePlanned] = WeakKeyDictionary()
        self._origins: WeakKeyDictionary[asyncio.Task[object], _NativeDispatchOrigin] = (
            WeakKeyDictionary()
        )

    def _private_dispatch_reader(self) -> BinanceReconReads:
        projection = self._projection
        if type(projection) is not NativeBinanceProjection:
            raise RuntimeInputsUnavailableError("NATIVE_DISPATCH_READ_OWNER_REQUIRED")
        owner, generation = self._dispatch_owner, self._dispatch_generation
        if (
            type(projection._store) is not ExecutionStoreRuntime
            or projection._store is not self._dispatch_store
            or projection._financial is not self._bundle.financial
            or owner is None
            or generation is None
            or owner is not self._bundle.financial._store.owner
            or owner.closed
            or not _DISPATCH_STORE_CURRENT(projection._store, owner, generation, self._clock)
            or projection._clock is not self._clock
            or projection._settings is not self._settings
            or projection._book is not self._scope.book
            or self._bundle.exchange_time is not self._exchange_time
            or self._bundle.repository.clock_source() is not self._clock_owner
            or self._exchange_time._owner is not self._clock_owner
            or self._exchange_time._clock is not self._clock
        ):
            raise RuntimeInputsUnavailableError("NATIVE_DISPATCH_READ_GRAPH_CHANGED")
        candidate = projection._reads.get(self._scope.segment)
        if candidate is None:
            raise RuntimeInputsUnavailableError("NATIVE_DISPATCH_READ_SCOPE_REQUIRED")
        reader: BinanceReconReads = candidate
        if type(reader) is not BinanceReconReads or reader.scope != self._scope:
            raise RuntimeInputsUnavailableError("NATIVE_DISPATCH_READ_SCOPE_REQUIRED")
        projection._check_reader(reader)
        for name, original in (
            ("positions", _DISPATCH_POSITIONS),
            ("position_facts", _DISPATCH_POSITION_FACTS),
            ("fills_since", _DISPATCH_FILLS),
        ):
            operation = getattr(reader, name)
            if (
                getattr(operation, "__self__", None) is not reader
                or getattr(operation, "__func__", None) is not original
            ):
                raise RuntimeInputsUnavailableError("NATIVE_DISPATCH_ORIGINAL_READ_REQUIRED")
        for clock_name, clock_original in (
            ("signing_timestamp_ms", _DISPATCH_TIME_SAMPLE),
            ("estimate", _DISPATCH_TIME_ESTIMATE),
        ):
            clock_operation = getattr(self._exchange_time, clock_name)
            if (
                getattr(clock_operation, "__self__", None) is not self._exchange_time
                or getattr(clock_operation, "__func__", None) is not clock_original
            ):
                raise RuntimeInputsUnavailableError("NATIVE_DISPATCH_ORIGINAL_CLOCK_REQUIRED")
        if not self._exchange_time.estimate().usable_for_signing:
            raise RuntimeInputsUnavailableError("NATIVE_DISPATCH_CLOCK_UNAVAILABLE")
        return reader

    async def _capture_dispatch_reads(
        self, key: InstrumentKey, task: asyncio.Task[object], deadline_ns: int
    ) -> _NativeDispatchReads | None:
        reader = self._private_dispatch_reader()
        before = self._clock.monotonic_ns()
        boot = read_boot_id()
        lower = self._exchange_time.signing_timestamp_ms()
        if type(lower) is not int or lower < 0 or before >= deadline_ns:
            return None
        positions = await reader.positions(key, deadline_ns=deadline_ns)
        # Consume only THIS exact result, synchronously before any next await.
        original = reader.position_facts(positions)
        position_mono = self._clock.monotonic_ns()
        if self._private_dispatch_reader() is not reader:
            raise RuntimeInputsUnavailableError("NATIVE_DISPATCH_READ_OWNER_CHANGED")
        if (
            original is None
            or not positions.outcome.data_trustworthy
            or positions.snapshot is None
            or len(positions.snapshot) != 1
            or len(original) != 1
            or not before <= position_mono < deadline_ns
        ):
            return None
        position = positions.snapshot[0]
        if (position.scope, position.key) != (self._scope, key):
            return None
        upper = self._exchange_time.signing_timestamp_ms()
        if type(upper) is not int or upper < lower:
            return None
        fills = await reader.fills_since(key, lower, until_ms=upper, deadline_ns=deadline_ns)
        fills_mono = self._clock.monotonic_ns()
        if self._private_dispatch_reader() is not reader or read_boot_id() != boot:
            raise RuntimeInputsUnavailableError("NATIVE_DISPATCH_READ_OWNER_CHANGED")
        if (
            not fills.outcome.data_trustworthy
            or fills.snapshot is None
            or not position_mono <= fills_mono < deadline_ns
            or asyncio.current_task() is not task
            or any((row.scope, row.key) != (self._scope, key) for row in fills.snapshot)
            or len({row.trade_id for row in fills.snapshot}) != len(fills.snapshot)
        ):
            return None
        captured = _NativeDispatchReads(
            self,
            task,
            reader,
            key,
            position,
            positions,
            fills,
            lower,
            upper,
            position_mono,
            fills_mono,
            deadline_ns,
            boot,
            sha256(
                TypeAdapter(VenueResult[tuple[VenuePosition, ...]]).dump_json(
                    positions, warnings="error"
                )
            ).hexdigest(),
            sha256(
                TypeAdapter(VenueResult[tuple[VenueFill, ...]]).dump_json(fills, warnings="error")
            ).hexdigest(),
        )
        self._dispatch_reads[task] = _RegisteredDispatchReads(
            captured,
            self._dispatch_read_seal(captured),
            positions,
            fills,
            positions.snapshot,
            fills.snapshot,
        )
        task.add_done_callback(self._retire_dispatch_task)
        return captured

    def _retire_dispatch_task(self, task: asyncio.Task[object]) -> None:
        # Completed reads own no socket; a consumed context is already retained
        # by the exact machine-owned original plan stage through physical TX1.
        self._dispatch_reads.pop(task, None)
        self._planned.pop(task, None)
        self._origins.pop(task, None)

    def _check_dispatch_reads(self, value: _NativeDispatchReads) -> None:
        if type(value) is not _NativeDispatchReads:
            raise RuntimeInputsUnavailableError("NATIVE_DISPATCH_REGISTERED_READ_CONTEXT_REQUIRED")
        registered = self._dispatch_reads.get(value.task)
        if (
            type(value) is not _NativeDispatchReads
            or value.owner is not self
            or asyncio.current_task() is not value.task
            or registered is None
            or registered.context is not value
            or registered.seal != self._dispatch_read_seal(value)
            or registered.positions is not value.positions
            or registered.fills is not value.fills
            or value.positions.snapshot is not registered.position_snapshot
            or value.fills.snapshot is not registered.fills_snapshot
            or value.position is not registered.position_snapshot[0]
            or self._private_dispatch_reader() is not value.reader
            or not value.fills_mono <= self._clock.monotonic_ns() < value.deadline
            or read_boot_id() != value.boot_id
            or sha256(
                TypeAdapter(VenueResult[tuple[VenuePosition, ...]]).dump_json(
                    value.positions, warnings="error"
                )
            ).hexdigest()
            != value.positions_sha
            or sha256(
                TypeAdapter(VenueResult[tuple[VenueFill, ...]]).dump_json(
                    value.fills, warnings="error"
                )
            ).hexdigest()
            != value.fills_sha
            or value.positions.snapshot != (value.position,)
        ):
            raise RuntimeInputsUnavailableError("NATIVE_DISPATCH_REGISTERED_READ_CONTEXT_REQUIRED")

    @staticmethod
    def _dispatch_read_seal(value: _NativeDispatchReads) -> str:
        return sha256(
            canonical_bytes(
                {
                    "key": {"segment": value.key.segment.value, "symbol": value.key.symbol},
                    "position": _origin_json(VenuePosition, value.position),
                    "cursor": value.cursor,
                    "until": value.until,
                    "position_mono": value.position_mono,
                    "fills_mono": value.fills_mono,
                    "deadline": value.deadline,
                    "boot": value.boot_id,
                    "position_result_sha256": value.positions_sha,
                    "fills_result_sha256": value.fills_sha,
                }
            )
        ).hexdigest()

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
        self._dispatch_reads.pop(task, None)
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
        captured = await self._capture_dispatch_reads(approved.key, task, deadline_ns)
        self._capabilities._check_graph()
        observed = self._clock.monotonic_ns()
        if (
            captured is None
            or captured.position.family is not approved.family
            or observed < self._last_mono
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
            captured,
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
                "format": "trader.native-plan-origin.v2",
                "approval_json": planned.approval_json,
                "spec_json": planned.spec_json,
                "facts_json": planned.facts_json,
                "request_json": _origin_json(OrderRequest, request),
                "record_json": canonical_bytes(record.body()).decode("ascii"),
                "read_context_json": planned.read_context.document(record),
            }
        )
        self._origins[task] = _NativeDispatchOrigin(
            engine, record, planned.approval_json, payload, planned.read_context
        )

    def take_dispatch_read_context(
        self, engine: ExecEngine, admitted_approval: ApprovedOrderIntent, record: DispatchRecord
    ) -> _NativeDispatchReads:
        self._origin_engine(engine)
        task = asyncio.current_task()
        origin = None if task is None else self._origins.get(task)
        admitted_approval.verify()
        if (
            origin is None
            or origin.engine is not engine
            or origin.record is not record
            or origin.approval_json != _origin_json(ApprovedOrderIntent, admitted_approval)
        ):
            raise RuntimeInputsUnavailableError("NATIVE_PLAN_DISPATCH_ORIGIN_REFUSED")
        self._check_dispatch_reads(origin.read_context)
        return origin.read_context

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
        self._check_dispatch_reads(origin.read_context)
        self._dispatch_reads.pop(task)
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


class RuntimeInputs:
    """One service session's real restored owners, never a readiness DTO.

    Registry/read/Guard inputs are borrowed from their actual service producers.
    The default constructor has none while those producers are absent. The real
    default factory still calls this owner and receives an explicit unavailable
    result; it cannot replace missing inputs with an empty/healthy account.
    """

    def __init__(  # noqa: C901, PLR0913 -- Explicit native owner and staged/finalized lifetime checks remain together.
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
        staged_finishers: Mapping[VenueId, VenueFinisher] | None = None,
        startup_ports: VenueStartPorts | None = None,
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
        if (staged_finishers is not None or startup_ports is not None) and (
            registry is None
            or registry.phase is not RegistryPhase.STAGED
            or startup is not None
            or staged_finishers is None
            or type(startup_ports) is not VenueStartPorts
            or startup_ports.clock is not store.clock
            or set(staged_finishers) != set(registry.venues)
            or any(not callable(finisher) for finisher in staged_finishers.values())
        ):
            raise ValueError("NATIVE_STAGED_STARTUP_BINDING_REQUIRED")
        self._finishers = (
            None if staged_finishers is None else MappingProxyType(dict(staged_finishers))
        )
        self._startup_ports = startup_ports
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

    def execution_inputs(  # noqa: C901, PLR0912, PLR0915 -- One finite native actor graph; preserve original owner checks together.
        self,
        *,
        scope: VenueScope | None = None,
        writes: VenueWrites | None = None,
        capabilities: NativeBinanceCapabilities | None = None,
        scopes: tuple[tuple[VenueScope, VenueWrites, NativeBinanceCapabilities | None], ...]
        | None = None,
    ) -> ExecutionInputs:
        """Construct the real per-scope ports in the existing native startup worker.

        The service selects these from its actual connected registry/read owner;
        values here are construction inputs, not account/pin/phase authority.
        """
        if self._closed:
            raise RuntimeInputsUnavailableError("RUNTIME_INPUT_OWNER_CLOSED")
        registry, startup = self.registry, self._startup
        staged = (
            type(registry) is VenueRegistry
            and registry.phase is RegistryPhase.STAGED
            and self._finishers is not None
            and type(self._startup_ports) is VenueStartPorts
        )
        if registry is None or not self._venues or (not staged and type(startup) is not VenueStart):
            raise RuntimeInputsPendingError("NATIVE_ACCOUNT_READ_GUARD_REGISTRY_BINDINGS_REQUIRED")
        if startup is not None and (
            startup._registry is not registry or startup._ports.clock is not self.store.clock
        ):
            raise RuntimeInputsUnavailableError("NATIVE_REGISTRY_STARTUP_OWNER_CHANGED")
        scope_fields = 3
        selected: tuple[tuple[VenueScope, VenueWrites, NativeBinanceCapabilities | None], ...]
        if scopes is None:
            if scope is None or writes is None:
                raise RuntimeInputsPendingError("NATIVE_PER_LANE_EXECUTION_BINDING_REQUIRED")
            selected = ((scope, writes, capabilities),)
        else:
            if (
                type(scopes) is not tuple
                or not scopes
                or scope is not None
                or writes is not None
                or capabilities is not None
                or any(type(row) is not tuple or len(row) != scope_fields for row in scopes)
                or len({row[0] for row in scopes}) != len(scopes)
            ):
                raise RuntimeInputsUnavailableError("NATIVE_FINITE_EXECUTION_SCOPES_REQUIRED")
            selected = scopes
        boot = read_boot_id()
        records: NativeOrderRecords | None = None
        prepared = []
        for actor_scope, actor_writes, supplied_capabilities in selected:
            actor_capabilities = supplied_capabilities
            if type(actor_scope) is not VenueScope:
                raise TypeError("NATIVE_EXECUTION_SCOPE_REQUIRED")
            if (
                actor_scope.book is not RiskBook.LIVE
                or actor_writes.scope != actor_scope
                or not registry.is_connected(actor_scope.venue_id)
            ):
                raise RuntimeInputsUnavailableError("NATIVE_EXECUTION_SCOPE_CHANGED")
            metadata = self.registry_metadata.get(actor_scope.venue_id)
            if metadata is None or type(metadata.source) is not NativeImageRegistry:
                raise RuntimeInputsUnavailableError("NATIVE_INSTALLED_REGISTRY_REQUIRED")
            face: BinanceTradeFace | GateFaceCore
            if type(actor_writes) is BinanceTradeFace:
                face = actor_writes
            elif type(actor_writes) is BybitTradeFace or type(actor_writes) is OkxTradeFace:
                face = actor_writes._core
            else:
                raise RuntimeInputsUnavailableError("NATIVE_ORIGINAL_TRADE_FACE_REQUIRED")
            if (
                face._scope != actor_scope
                or face._registry is not metadata.source
                or face._registry_pin != metadata.pin
                or metadata.source.closed_now()
            ):
                raise RuntimeInputsUnavailableError("NATIVE_FACE_INSTALLED_REGISTRY_CHANGED")
            if actor_scope.venue_id is not VenueId.BINANCE:
                raise RuntimeInputsPendingError("NATIVE_OTHER_VENUE_PLAN_SOURCE_REQUIRED")
            if actor_capabilities is None:
                actor_capabilities = NativeBinanceCapabilities(
                    self.settings,
                    self.bundle,
                    self.source,
                    self.hub,
                    scope=actor_scope,
                    registry=metadata,
                )
            if records is None:
                records = NativeOrderRecords(
                    self.settings, self.store, self.financial, actor_writes, boot_id=boot
                )
            occupancy = StoreOccupiedInstruments(
                self._intents, self.financial, book_terms=self._terms.book_terms
            )
            projection = self._projections.get(actor_scope.book)
            if (
                type(projection) is not NativeBinanceProjection
                or projection._store is not self.store
            ):
                raise RuntimeInputsPendingError("NATIVE_PREDISPATCH_READ_OWNER_REQUIRED")
            plans = NativeMarketPlans(
                self.settings,
                self.bundle,
                self.source,
                self.hub,
                scope=actor_scope,
                intake=self.intake,
                capabilities=actor_capabilities,
                guards=self._guards,
                terms=self._terms,
                projection=projection,
            )
            timing = ExecTiming(
                recv_window_write_ms=_registered_int(self.settings, "exec.recv_window_write_ms"),
                acceptance_margin_ms=_registered_int(self.settings, "exec.acceptance_margin_ms"),
                gate_write_timeout_ms=_registered_int(self.settings, "exec.gate.write_timeout_ms"),
                max_clock_uncertainty_ms=_registered_int(self.settings, "time.max_uncertainty_ms"),
            )
            rows = face._rows
            if type(rows) is not tuple:
                raise RuntimeInputsUnavailableError("NATIVE_EXECUTION_ROWS_REQUIRED")

            prepared.append((actor_writes, rows, plans, occupancy, timing))
        if records is None:
            raise RuntimeInputsUnavailableError("NATIVE_FINITE_EXECUTION_SCOPES_REQUIRED")

        def build(native: OmsRuntime) -> ExecEngine | tuple[ExecEngine, ...]:
            if (
                self._closed
                or native._store is not self.store
                or native._financial is not self.financial
            ):
                raise RuntimeInputsUnavailableError("NATIVE_EXECUTION_OWNER_CHANGED")
            actors = []
            for native_writes, rows, plans, occupancy, timing in prepared:
                engine = ExecEngine(
                    clock=self.store.clock,
                    journal=native._journal,
                    writes=native_writes,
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
                    system=native._journal,
                )

                actors.append(engine)
            return actors[0] if len(actors) == 1 else tuple(actors)

        return ExecutionInputs(self.financial, build)

    def _retain_startup_source(self, source: NativeLocalStateSource) -> None:
        """Capture a real allocation before its finisher can perform another fallible step."""
        if (
            self._closed
            or type(source) is not NativeLocalStateSource
            or source._store is not self.store
            or source._financial is not self.financial
            or source._clock is not self.store.clock
        ):
            raise RuntimeInputsUnavailableError("NATIVE_FINISHER_SOURCE_OWNER_CHANGED")
        if not any(owned is source for owned in self._native_sources):
            self._native_sources.append(source)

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

    async def _start_execution(self, execution: AsyncOmsRuntime) -> None:  # noqa: C901, PLR0912, PLR0915 -- One retained startup owns native SYSTEM recovery and every source bind.
        registry, startup = self.registry, self._startup
        if type(registry) is VenueRegistry and registry.phase is RegistryPhase.STAGED:
            if (
                self._closed
                or not execution._registration_closed
                or not execution._engine_actors
                or self._finishers is None
                or type(self._startup_ports) is not VenueStartPorts
            ):
                raise RuntimeInputsUnavailableError("NATIVE_SEALED_STAGED_ACTORS_REQUIRED")
            for engine in execution._engine_actors:
                if (
                    engine._admission is not self._admission
                    or engine._intake is not self.intake
                    or engine._clock is not self.store.clock
                    or type(engine._orders) is not NativeOrderRecords
                ):
                    raise RuntimeInputsUnavailableError("NATIVE_STAGED_ACTOR_OWNER_CHANGED")
                engine._orders.check_engine(engine)
            registry.finalize(self._finishers)
            if self._closed:
                raise RuntimeInputsUnavailableError("NATIVE_STARTUP_REVOKED")
            startup = VenueStart(registry, self._startup_ports)
            self._startup = startup
        if type(registry) is not VenueRegistry or type(startup) is not VenueStart:
            raise RuntimeInputsUnavailableError("NATIVE_AGGREGATE_STARTUP_REQUIRED")
        actors = tuple(execution._engine_actors)

        def check_recovery_owner() -> None:
            if (
                self._closed
                or self.registry is not registry
                or self._startup is not startup
                or registry.closed
                or registry.phase is not RegistryPhase.FINALIZED
                or self._execution is not execution
                or asyncio.current_task() is not self._starting
                or execution.borrowed_store is not self.store
                or execution._financial is not self.financial
                or not execution._registration_closed
                or not actors
                or tuple(execution._engine_actors) != actors
            ):
                raise RuntimeInputsUnavailableError("NATIVE_SYSTEM_STARTUP_OWNER_CHANGED")
            for actor in actors:
                if (
                    type(actor) is not ExecEngine
                    or actor._admission is not self._admission
                    or actor._intake is not self.intake
                    or actor._clock is not self.store.clock
                    or type(actor._orders) is not NativeOrderRecords
                    or any(
                        not native_method_matches(getattr(actor, name), actor, original)
                        for name, original in _STARTUP_SYSTEM_METHODS
                    )
                ):
                    raise RuntimeInputsUnavailableError("NATIVE_ORIGINAL_SYSTEM_RECOVERY_REQUIRED")
            execution.check_available()

        # Every sealed native actor recovers the original journal before a
        # source or venue startup can act. Empty results are genuine zero debt;
        # an error, cancellation or missing result never substitutes for them.
        check_recovery_owner()
        for engine in actors:
            reports = await engine.resume_system()
            check_recovery_owner()
            if type(reports) is not tuple:
                raise RuntimeInputsUnavailableError("NATIVE_SYSTEM_RECOVERY_RESULT_REQUIRED")
        started_sources: list[NativeLocalStateSource] = []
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
                    or any(owned is source for owned in started_sources)
                ):
                    raise RuntimeInputsUnavailableError("NATIVE_STARTUP_DESK_SET_CHANGED")
                # Retain before the first potentially failing bind/await so a
                # partially initialized native source cannot escape teardown.
                self._retain_startup_source(source)
                started_sources.append(source)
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
                check_recovery_owner()
        if self._closed:
            raise RuntimeInputsUnavailableError("NATIVE_STARTUP_REVOKED")
        check_recovery_owner()
        await startup.run()
        check_recovery_owner()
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
        interrupted = self._startup_error
        if failures:
            if interrupted is not None and not isinstance(interrupted, Exception):
                failures.insert(0, interrupted)
            raise BaseExceptionGroup("NATIVE_RECONCILIATION_RETIREMENT_UNCONFIRMED", failures)
        if interrupted is not None and not isinstance(interrupted, Exception):
            raise interrupted

    @property
    def reconciliation_retired(self) -> bool:
        task = self._retiring
        return (
            task is not None and task.done() and not task.cancelled() and task.exception() is None
        )

    def non_flat(self) -> bool | None:
        """Fresh original registry projections only; never wait on a writer/read."""
        registry = self.registry
        if self._closed or type(registry) is not VenueRegistry:
            return None
        unknown = False
        for venue in registry.venues:
            port = registry.account_port(venue)
            for book in registry.books(venue):
                account = port.account(book, venue)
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
        finalization = registry.finalization if type(registry) is VenueRegistry else None
        if finalization is not None and any(
            intent.book in failure.unseeded for failure in finalization.failed.values()
        ):
            raise RuntimeInputsUnavailableError("NATIVE_UNSEEDED_BOOK_EXPOSURE_UNKNOWN")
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
