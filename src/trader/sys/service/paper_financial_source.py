"""Closed native PAPER bootstrap and retained original economic source.

The actual Core/public producer owns policy, seed and funding provenance. Only
an original PRIMARY or distinct SETTING actor Task with actual SENT/P4 custody
may request its bounded native operation. Physical FULL accounting/install
survives observer withdrawal; no ACK, default runtime or LIVE grant is issued.
"""

# ruff: noqa: SLF001, TRY301 -- Fixed original composition; cleanup retains real loan failures.

from __future__ import annotations

import asyncio
import weakref
from contextlib import AsyncExitStack
from dataclasses import dataclass, field, replace
from decimal import Decimal
from fractions import Fraction
from hashlib import sha256
from threading import Lock
from types import AsyncGeneratorType, FunctionType, MappingProxyType, TracebackType
from typing import TYPE_CHECKING, Any, Literal, cast, overload

from pydantic import TypeAdapter

from trader.adapters.paper.market import PaperMarket
from trader.adapters.paper.settings import PaperSettings
from trader.adapters.paper.state import PaperOperationClock
from trader.adapters.paper.venue import (
    PaperVenue,
)
from trader.adapters.paper.wire import HashFaultSource, PaperWire
from trader.admin.ctl.market_real_wiring import AsyncioWaiter
from trader.admin.ctl.market_source import BinanceMarketSource, _contract_source_context
from trader.admin.ctl.virtual_account import _BUILD_GUARD_PROFILE_NATIVE
from trader.config.keys import (
    DATA_MAX_AGE_MARK_MS,
    DATA_VERIFY_MAX_AGE_S,
    PAPER_FAULT_RATE,
    PAPER_IMPACT_COEFFICIENT,
    PAPER_LATENCY_SOURCE,
    PAPER_QUEUE_AHEAD_FACTOR,
    PAPER_SEED,
    PHASE_5_JOURNAL_KEYS,
    PROTECT_VERIFY_DEADLINE_MS,
)
from trader.config.settings import DEFAULT_VERSION, Settings
from trader.execution.dispatch import (
    _bind as _dispatch_bind,
)
from trader.execution.dispatch import (
    _write as _dispatch_write,
)
from trader.execution.dispatch import send_window
from trader.execution.tools import query_order as _query_order
from trader.recon.recovery import BookFacts, restore_book
from trader.risk import native_paper as native_quote_owner
from trader.risk.commit_admission import commit_moment, current_restriction, same_financial_root
from trader.risk.inputs import (
    AuthoritySource,
    CollectorUnavailable,
    MarketQuote,
    RepositoryClock,
    registered_authorities_of,
)
from trader.risk.memory_store import (
    DecisionReceipt,
    PreparedStateEvents,
    _cash_views,
    _owned_requirement,
    bound_decision_context,
)
from trader.risk.native_paper import (
    _NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION,
    NativePaperPrimaryQueryPreQueueDeadlineError,
    _require_native_paper_system_execution,
)
from trader.risk.paper_config import _native_configuration_source
from trader.risk.paper_prepared import _runtime_capture
from trader.risk.presend_recheck import (
    conserving_recheck_items,
    one_committed_presend_recheck,
    same_presend_hold,
)
from trader.store.repos.paper import (
    _NATIVE_FLAT_CHECK_HISTORY,
    _NATIVE_FLAT_HISTORY,
    PaperRepository,
    _in_job_scope,
    _NativeEconomicCommit,
    _NativeFlatHistory,
    _NativePaperEventWindow,
)
from trader.store.repos.paper_financial import stored_first_policy
from trader.store.repos.paper_risk import NativePaperPrimaryReadDeadlineError, PaperRiskPublication
from trader.store.repos.recovery_observation import publish_recovery_observation
from trader.store.runtime import (
    _NATIVE_FLAT_GENERATION_CURRENT,
    _PAPER_PROFILE_CONFIGURATION_GENERATION,
    _PAPER_PROFILE_STARTUP_CALL,
    ConfigurationGeneration,
    ExecutionStoreRuntime,
)
from trader.sys.power.recovery_record import RecoveryObservation
from trader.sys.service import paper_entry_cancel, paper_recovery
from trader.sys.service.paper_configuration import (
    _SETTINGS_VALUE_IDENTITY,
    NativePaperConfiguration,
)
from trader.sys.service.paper_funding import (
    _OWNER_METHODS,
    NativePaperFunding,
    NativePaperFundingCut,
    same_restore_period,
)
from trader.sys.service.paper_processing_waits import paper_processing_wait_ms
from trader.sys.service.paper_profiles import (
    NativePaperProfileInputs,
    load_native_paper_profile_inputs,
    native_usdm_paper_profile,
)
from trader.sys.service.paper_runtime import (
    NativePaperRuntime,
)
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import NS_PER_MS, NS_PER_S, SystemClock
from trader_domain.contract_family import ContractFamily, ContractVenue, QuantityUnit
from trader_domain.exchange_models import OrderStatus, PositionDirection, Side
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_journal import DispatchRecord, note_payload
from trader_domain.exec_machine import (
    EffectKind,
    EvidenceSource,
    OrderEffect,
    OrderEvidence,
    OrderRecord,
    OrderState,
    apply_evidence,
)
from trader_domain.guard_wire import CeilingKey
from trader_domain.outage_model import OutageRecord
from trader_domain.outcomes import OutcomeClass
from trader_domain.paper_cash import cash_scalar
from trader_domain.paper_financial import (
    PaperCompletedRoundtrip,
    PaperFinancialCut,
    PaperFinancialInputs,
    PaperFinancialPolicy,
    PaperIntentFinancial,
    PaperPoolGenesis,
    PaperPoolLedger,
    PaperPoolPrice,
    PaperRoundtripOpening,
    copy_financial_inputs,
    encode_financial,
    native_paper_projection,
    policy_hash,
)
from trader_domain.paper_native_flat import NativeFlatCapital, NativeFlatInstrumentGenesis
from trader_domain.paper_observation import PaperFinancialUnavailableError
from trader_domain.paper_ports import (
    PaperContractPrint,
    PaperDelivery,
    PaperIntentContext,
    PaperSaved,
    PaperState,
    PaperTransition,
    encode_state,
    encode_transition,
)
from trader_domain.risk_book import RiskScope, _down, base_equity, equity_for_sizing
from trader_domain.risk_inputs import (
    InstrumentRiskSpec,
    LiquiditySource,
    MarkSample,
    SymbolQuality,
    TopSample,
    TradeOutcome,
    VolumeSample,
)
from trader_domain.risk_intent import NEW_TRADE, IntentEffect, RiskBook, TradeIntent
from trader_domain.risk_records import GENESIS_HASH
from trader_domain.risk_replay import DecisionContextV3
from trader_domain.risk_reservations import (
    ReservationLedger,
    ReservationPhase,
    reservation_views,
)
from trader_domain.risk_sizing import _on_grid, kelly_terms
from trader_domain.risk_state import (
    DAY_NS,
    RiskPolicy,
    RiskState,
    StateStatus,
    StateTransition,
    transition_records,
)
from trader_domain.risk_stats import RATIO_QUANTUM
from trader_domain.user_events import AccountEvent, AlgoEvent, OrderEvent, UserEvent
from trader_domain.venue_models import (
    AlgoRequest,
    CancelRequest,
    OrderRequest,
    SettingRequest,
    VenueConfig,
    VenueOrder,
    VenueResult,
)
from trader_domain.venue_ports import DispatchToken
from trader_domain.venue_write_binding import WriteOperation
from trader_domain.venues import InstrumentKey, VenueId, require_binance_segment

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Mapping

    from trader.execution.engine import ExecEngine
    from trader.execution.intake import IntakeResult
    from trader.execution.settings_writes import SettingAuditEntry
    from trader.risk.cash import OpeningCashRequirement
    from trader.risk.memory_store import _Root
    from trader.risk.native_paper import (
        NativePaperMachineSnapshot,
        NativePaperRiskRepository,
        NativePaperWork,
        PaperPrimaryEffectDebt,
        PaperPrimaryQueryDisposition,
    )
    from trader.risk.paper_prepared import _RuntimeMetadata
    from trader.store.connection import WriterConnection
    from trader.store.repos.paper_financial import PaperFinancialRepository
    from trader.store.repos.paper_protection import (
        NativePaperProtectionCensus,
        ProtectionCheckpointDeliveryData,
    )
    from trader.store.writer_thread import WriterThread
    from trader.sys.power.power_start import PowerStartEvidence
    from trader.sys.service.paper_order_records import _ActorOwner, _SystemStage
    from trader.sys.service.paper_plans import _Owners
    from trader.sys.service.paper_protection import NativePaperProtection
    from trader.sys.service.paper_protection_source import (
        _ProtectionPlanOwners,
        _ProtectionStage,
        _ReceiverQuery,
    )
    from trader.sys.service.retained_job import RetainedJob
    from trader_domain.market_models import HubQuoteStatistics24hRead
    from trader_domain.paper_financial import PaperNativeProjection
    from trader_domain.risk_inputs import NativePaperSourceV2
    from trader_domain.risk_records import RiskEventRecord, RiskStateRecord
    from trader_domain.venue_models import VenueScope
    from trader_domain.virtual_account import VirtualAccountConfig


_PRIMARY_ORDER_NOT_FOUND_CODE = -2013

_PRIMARY_CAPTURE_FIELDS = (
    "repository",
    "actor",
    "engine",
    "task",
    "parent",
    "root",
    "machine",
    "record",
    "evidence",
    "deadline_ns",
    "reception",
    "origin_json",
)


class NativePaperFinancialUnavailableError(PaperFinancialUnavailableError):
    """Actual provenance/lifetime/current facts unavailable; never an empty fallback."""


# SHIM-UNTIL-S13/S14: paper_inputs and paper_service read this name-to-function table.
_FUNDING = _OWNER_METHODS
_UNIT_SOURCE = "ORIGINAL_VIRTUAL_USD_SEED_ACCOUNTING_UNIT"
_FINANCIAL_ROOT_PARTS = ("books", "receipts", "contexts", "records")
_NATIVE_QUOTE_OWNER_FIELDS = 4


@dataclass(frozen=True, slots=True, weakref_slot=True)
class _SourceOrigin:
    settings: Settings
    store: ExecutionStoreRuntime
    core: WriterThread
    generation: ConfigurationGeneration
    clock: SystemClock
    loan: NativePaperProfileInputs
    close_loan: Callable[[], None]
    market: BinanceMarketSource
    funding: NativePaperFunding
    keys: tuple[InstrumentKey, ...]
    policy: PaperFinancialPolicy
    policy_bytes: bytes
    settings_by_scope: tuple[PaperSettings, ...]
    max_age_ns: int
    read_wait_ns: int
    recovery_power: PowerStartEvidence | None = None
    bound: list[_RuntimeBinding] = field(default_factory=list)
    closed: list[bool] = field(default_factory=lambda: [False])


@dataclass(slots=True)
class _RuntimeBinding:
    runtime: weakref.ReferenceType[NativePaperRuntime]
    paper: weakref.ReferenceType[PaperRepository]
    configuration: NativePaperConfiguration
    financial: PaperFinancialRepository
    financial_policy: PaperFinancialPolicy
    loop: asyncio.AbstractEventLoop
    task: weakref.ReferenceType[asyncio.Task[object]] | None = None
    cut: NativePaperFundingCut | None = None
    venues: list[PaperVenue] = field(default_factory=list)
    admitted: dict[int, tuple[PaperVenue, PaperTransition, NativePaperFundingCut]] = field(
        default_factory=dict
    )
    prepared: dict[int, _Prepared] = field(default_factory=dict)
    initial_cuts: dict[_InitialStateCut, tuple[object, ...]] = field(default_factory=dict)
    economic: _EconomicBinding | None = None
    restored_history: _NativeFlatHistory | None = None
    restored_cut: NativePaperFundingCut | None = None
    operating_pending: dict[
        asyncio.Task[object], tuple[_OperatingRecoveryPending, tuple[object, ...]]
    ] = field(default_factory=dict)
    operating_cuts: dict[paper_recovery.NativePaperRecoveryCut, tuple[object, ...]] = field(
        default_factory=dict
    )
    primary: _PrimaryLifecycle | None = None
    delivery_primary: _PrimaryLifecycle | None = None
    s9_started: PaperPrimaryStageTerminal | None = None
    outcome_projection: (
        tuple[tuple[PaperCompletedRoundtrip, ...], tuple[TradeOutcome, ...]] | None
    ) = None


class NativePaperPrimaryHorizonNotSentError(NativePaperFinancialUnavailableError):
    """Original synchronous fixed-horizon refusal, before QUERY publication."""


class NativePaperPrimaryPublicationError(NativePaperFinancialUnavailableError):
    code = "PAPER_PRIMARY_QUERY_PUBLICATION_REFUSED"

    def __init__(
        self, original: BaseException, disposition: PaperPrimaryQueryDisposition | None
    ) -> None:
        self.original, self.disposition = original, disposition
        super().__init__(self.code)
        self.__cause__ = original


class NativePaperPrimaryCommittedThenRefusedError(NativePaperPrimaryPublicationError):
    code = "PAPER_PRIMARY_QUERY_COMMITTED_THEN_REFUSED"


class NativePaperPrimaryNotSentError(NativePaperPrimaryPublicationError):
    code = "PAPER_PRIMARY_QUERY_NOT_SENT"


class NativePaperPrimaryOutcomeUnknownError(NativePaperPrimaryPublicationError):
    code = "PAPER_PRIMARY_QUERY_OUTCOME_UNKNOWN"


@dataclass(frozen=True, slots=True, eq=False, weakref_slot=True)
class _PrimaryReadLoan:
    role: Literal["RECEIVER"]
    source: weakref.ReferenceType[NativePaperFinancialSource]
    runtime: weakref.ReferenceType[NativePaperRuntime]
    lifecycle: weakref.ReferenceType[_PrimaryLifecycle]
    key: weakref.ReferenceType[_PrimaryKey]
    task: weakref.ReferenceType[asyncio.Task[object]]
    repository: weakref.ReferenceType[NativePaperRiskRepository]
    paper: weakref.ReferenceType[PaperRepository]
    venue: PaperVenue
    method: Literal["order_by_client_id"]
    instrument: InstrumentKey
    client_id: str
    deadline_ns: int
    root_before: object
    machine_before: NativePaperMachineSnapshot
    served_before: PaperSaved


@dataclass(slots=True, eq=False, weakref_slot=True)
class _PrimaryKey:
    lifecycle: _PrimaryLifecycle
    key: DispatchKey
    deadline_ns: int
    lock: Lock = field(default_factory=Lock)
    task: asyncio.Task[object] | None = None
    state: Literal["NEW", "READING", "WRITING", "VERIFIED", "HELD", "FAULTED"] = "NEW"
    resources: AsyncExitStack = field(default_factory=AsyncExitStack)
    resources_started: bool = False
    resources_closed: bool = False
    root: object | None = None
    machine: NativePaperMachineSnapshot | None = None
    served: PaperSaved | None = None
    record: DispatchRecord | None = None
    evidence: OrderEvidence | None = None
    loan: _PrimaryReadLoan | None = None
    result: object | None = None
    result_received: bool = False
    capture: object | None = None
    revoked: bool = False
    reason: str | None = None
    boot_witness: tuple[object, object, _ActorOwner, ExecEngine, str] | None = None
    query_attempted: bool = False
    confirmation: Literal["CONFIRMED", "UNCONFIRMED"] | None = None


@dataclass(slots=True, eq=False, weakref_slot=True)
class _PrimaryLifecycle:
    source: weakref.ReferenceType[NativePaperFinancialSource]
    receiver: NativePaperPrimaryReceiver
    runtime: NativePaperRuntime
    repository: NativePaperRiskRepository
    paper: PaperRepository
    caller: asyncio.Task[object]
    loop: asyncio.AbstractEventLoop
    clock: SystemClock
    boot_id: str
    deadline_ns: int
    state: Literal["OPENING", "OPEN", "READY", "HELD", "FAULTED"] = "OPENING"
    keys: dict[DispatchKey, _PrimaryKey] = field(default_factory=dict)
    read_queries: dict[object, _ReceiverQuery] = field(default_factory=dict)
    tasks: set[asyncio.Task[object]] = field(default_factory=set)
    errors: list[BaseException] = field(default_factory=list)
    terminal: PaperPrimaryStageTerminal | None = None
    census_fresh: bool = False
    revoked: bool = False


@dataclass(frozen=True, slots=True, eq=False)
class PaperPrimaryStageTerminal:
    """Registered stage DATA, never a caller-created S9 witness."""

    state: Literal["READY", "HELD"]
    remaining: tuple[PaperPrimaryEffectDebt, ...]
    census_fresh: bool
    reasons: tuple[tuple[DispatchKey, str], ...]
    protection_only: bool


def _primary_query_lifecycles(binding: _RuntimeBinding) -> tuple[_PrimaryLifecycle, ...]:
    return tuple(life for life in (binding.primary, binding.delivery_primary) if life is not None)


def _primary_query_busy(life: _PrimaryLifecycle) -> bool:
    return (
        life.state in {"OPENING", "OPEN"}
        or bool(life.tasks)
        or bool(life.read_queries)
        or any(key.loan is not None for key in life.keys.values())
        or any(
            key.capture is not None or (key.resources_started and not key.resources_closed)
            for key in life.keys.values()
        )
    )


class NativePaperPrimaryReceiver:
    """The actual Source-owned startup query lifecycle on the same Runtime/Writer."""

    _owner: (
        tuple[
            weakref.ReferenceType[NativePaperFinancialSource],
            weakref.ReferenceType[NativePaperRuntime],
            SystemClock,
        ]
        | None
    ) = None

    def __init__(self, runtime: NativePaperRuntime) -> None:
        if self._owner is not None:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_ORIGINAL_RECEIVER_REQUIRED")
        if type(runtime) is not NativePaperRuntime:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_ORIGINAL_RUNTIME_REQUIRED")
        runtime.require_current_metadata()
        source = runtime._open_source
        if type(source) is not NativePaperFinancialSource:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_ORIGINAL_SOURCE_REQUIRED")
        origin, binding = _bound(source)
        if binding.runtime() is not runtime or runtime._clock is not origin.clock:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_ORIGINAL_RUNTIME_REQUIRED")
        self._owner = (weakref.ref(source), weakref.ref(runtime), origin.clock)

    def _source(self) -> NativePaperFinancialSource:
        owner = self._owner
        if owner is None:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_UNISSUED_RECEIVER")
        ref_source, ref_runtime, clock = owner
        source = ref_source()
        runtime = ref_runtime()
        if source is None or runtime is None:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_RECEIVER_RETIRED")
        origin, binding = _bound(source)
        if binding.runtime() is not runtime or origin.clock is not clock:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_RECEIVER_CHANGED")
        return source

    async def open(self, *, deadline_ns: int) -> tuple[DispatchKey, ...]:
        source = NativePaperPrimaryReceiver._source(self)
        return await NativePaperFinancialSource.open_primary_stage(
            source, self, deadline_ns=deadline_ns
        )

    async def verify(self, key: DispatchKey) -> None:
        source = NativePaperPrimaryReceiver._source(self)
        await NativePaperFinancialSource.verify_primary_stage_key(source, self, key)

    async def finish(self) -> PaperPrimaryStageTerminal:
        source = NativePaperPrimaryReceiver._source(self)
        return await NativePaperFinancialSource.finish_primary_stage(source, self)


@dataclass(slots=True)
class _OperatingRecoveryPending:
    """Retained preparation/Writer debt, separate from every economic grant."""

    runtime: NativePaperRuntime
    caller: asyncio.Task[object]
    deadline_ns: int
    metadata: _RuntimeMetadata
    storage: dict[str, object]
    job: object
    observe_only: bool = False
    resources: AsyncExitStack = field(default_factory=AsyncExitStack)
    revoked: bool = False
    error: BaseException | None = None


@dataclass(frozen=True, slots=True)
class _EconomicBinding:
    # Do not create global weak-key value→Source→actor/plan/price-key cycles.
    # Actual operation loans retain these owners strongly only through reap.
    records_ref: weakref.ReferenceType[object]
    plans_ref: weakref.ReferenceType[object]
    owners: _Owners | _ProtectionPlanOwners
    prices_ref: weakref.ReferenceType[object]
    venue: PaperVenue
    funding: NativePaperFunding
    operations: dict[asyncio.Task[object], _EconomicOperation | _MarketOperation] = field(
        default_factory=dict
    )
    issued: dict[int, tuple[_EconomicOperation | _MarketOperation, tuple[object, ...]]] = field(
        default_factory=dict
    )
    failures: list[BaseException] = field(default_factory=list)
    setting_reads: weakref.WeakKeyDictionary[asyncio.Task[object], _SettingRead] = field(
        default_factory=weakref.WeakKeyDictionary
    )
    setting_results: dict[int, tuple[_SettingResult, tuple[object, ...]]] = field(
        default_factory=dict
    )
    primary_results: dict[int, _PrimaryCompletion] = field(default_factory=dict)
    primary_outcomes: dict[DispatchKey, _PrimaryObservedOutcome] = field(default_factory=dict)
    market_pending: dict[asyncio.Task[object], _MarketPending] = field(default_factory=dict)

    @property
    def records(self) -> object:
        return _economic_borrow(self.records_ref)

    @property
    def plans(self) -> object:
        return _economic_borrow(self.plans_ref)

    @property
    def prices(self) -> object:
        return _economic_borrow(self.prices_ref)


@dataclass(frozen=True, slots=True, weakref_slot=True, eq=False)
class _EconomicOperation:
    source: weakref.ReferenceType[NativePaperFinancialSource]
    binding: _EconomicBinding
    caller: asyncio.Task[object]
    actor_lease: object
    actor: object
    engine: ExecEngine
    prices: object
    before: object
    previous_digest: str
    machine_before: object
    backend: object
    configuration: object
    configuration_epoch: object
    record: object
    request: object
    request_bytes: bytes
    token: object
    receipt: object
    receipt_fingerprint: str
    read_source: object
    deadline_ns: int
    phase: _EconomicPhase
    setting: object | None = None
    protection: _ProtectionStage | None = None
    entry_cancel: paper_entry_cancel.EntryCancelStage | None = None


@dataclass(frozen=True, slots=True, weakref_slot=True, eq=False)
class _MarketPending:
    """Actual pre-await custody only; it cannot enroll or commit a transition."""

    source: weakref.ReferenceType[NativePaperFinancialSource]
    binding: _EconomicBinding
    runtime: NativePaperRuntime
    caller: asyncio.Task[object]
    actor: object
    engine: ExecEngine
    prices: object
    before: object
    machine: object
    backend: object
    epoch: object
    deadline_ns: int
    resources: AsyncExitStack
    phase: _EconomicPhase
    route: Literal["FLAT", "SETTINGS", "PRIMARY"]


@dataclass(frozen=True, slots=True, weakref_slot=True, eq=False)
class _MarketOperation:
    """One issued non-send refresh; no DispatchToken, approval or Engine Task loan."""

    source: weakref.ReferenceType[NativePaperFinancialSource]
    binding: _EconomicBinding
    caller: asyncio.Task[object]
    actor: object
    engine: ExecEngine
    prices: object
    before: object
    previous_digest: str
    machine_before: object
    backend: object
    configuration: object
    configuration_epoch: object
    read_source: object
    deadline_ns: int
    pending: _MarketPending
    phase: _EconomicPhase


@dataclass(slots=True)
class _EconomicPhase:
    task: asyncio.Task[object] | None = None
    revoked: bool = False
    clock: PaperOperationClock | None = None
    history: _NativeFlatHistory | None = None
    funding: NativePaperFundingCut | None = None
    transition: PaperTransition | None = None
    physical: object | None = None
    installed: bool = False
    reaped: bool = False
    resources: AsyncExitStack | None = None
    proposed: PaperTransition | None = None
    primary: _PrimaryCompletion | None = None


@dataclass(slots=True, weakref_slot=True, eq=False)
class _PrimaryProgress:
    window: object | None = None
    pending: _PrimaryReception | None = None
    delivery: _ProtectionDelivery | None = None
    publication_id: str | None = None
    last_saved_sequence: int = 0
    last_ordinal: int = -1
    received_sequence: int = 0
    received_ordinal: int = -1
    event_hashes: set[str] = field(default_factory=set)
    fill_ids: set[str] = field(default_factory=set)
    order_steps: int = 0
    record_keys: set[DispatchKey] = field(default_factory=set)
    finished: bool = False


@dataclass(frozen=True, slots=True, weakref_slot=True, eq=False)
class _PrimaryCompletion:
    operation: _EconomicOperation | _MarketOperation
    physical: _NativeEconomicCommit
    saved: PaperSaved
    iterator: object
    deadline_ns: int
    progress: _PrimaryProgress


@dataclass(frozen=True, slots=True, weakref_slot=True, eq=False)
class _PrimaryReception:
    completion: _PrimaryCompletion
    window: _NativePaperEventWindow
    saved: PaperSaved
    ordinal: int
    event: UserEvent
    evidence_json: bytes


@dataclass(slots=True, eq=False)
class _ProtectionDelivery:
    reception: _PrimaryReception
    deadline_ns: int
    borrower: asyncio.Task[object] | None = None
    active: bool = True


@dataclass(frozen=True, slots=True, weakref_slot=True, eq=False)
class _PrimaryObservedOutcome:
    record_json: bytes
    machine: object
    result: object | None


@dataclass(slots=True)
class _EconomicOutcome:
    value: object | None = None
    error: BaseException | None = None


@dataclass(frozen=True, slots=True)
class _SettingRead:
    source: weakref.ReferenceType[NativePaperFinancialSource]
    binding: _EconomicBinding
    task: weakref.ReferenceType[asyncio.Task[object]]
    stage: object


@dataclass(slots=True)
class _SettingsReadScope:
    source: NativePaperFinancialSource
    venue: PaperVenue
    context: _SettingRead | None = None

    async def __aenter__(self) -> None:
        _origin, binding = _economic_bound(self.source)
        economic = binding.economic
        if economic is None or economic.venue is not self.venue or self.context is not None:
            raise NativePaperFinancialUnavailableError("PAPER_SETTING_READ_ORIGINAL_VENUE_REQUIRED")
        owner, _engine, methods = _economic_actor(economic, source=self.source)
        task = asyncio.current_task()
        if task is None or task in economic.setting_reads:
            raise NativePaperFinancialUnavailableError("PAPER_SETTING_READ_FRESH_TASK_REQUIRED")
        stage = methods["_system_stage"](economic.records, owner, task)
        context = _SettingRead(weakref.ref(self.source), economic, weakref.ref(task), stage)
        economic.setting_reads[task] = context
        self.context = context
        try:
            _setting_read_current(self.source, self.venue)
        except BaseException:
            del economic.setting_reads[task]
            self.context = None
            raise

    async def __aexit__(
        self,
        error_kind: type[BaseException] | None,
        error: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        del error_kind, traceback
        context = self.context
        if type(context) is not _SettingRead:
            raise NativePaperFinancialUnavailableError("PAPER_SETTING_READ_CUSTODY_CHANGED")
        task = context.task()
        if task is not None and context.binding.setting_reads.get(task) is context:
            try:
                if error is None:
                    _setting_read_current(self.source, self.venue)
            finally:
                del context.binding.setting_reads[task]
        else:
            failure = NativePaperFinancialUnavailableError("PAPER_SETTING_READ_CUSTODY_CHANGED")
            if error is None:
                raise failure
            context.binding.failures.append(failure)
        self.context = None


@dataclass(slots=True, eq=False)
class _SettingResult:
    operation: _EconomicOperation
    result: VenueResult[VenueConfig]
    physical: _NativeEconomicCommit
    saved: PaperSaved
    publication: PaperRiskPublication
    publication_bytes: bytes
    readback: VenueResult[VenueConfig] | None = None
    readback_saved: PaperSaved | None = None
    audit: SettingAuditEntry | None = None


@dataclass(frozen=True, slots=True, eq=False)
class _EconomicContractPrices:
    source: weakref.ReferenceType[NativePaperFinancialSource]

    def latest(self, key: InstrumentKey) -> PaperContractPrint | None:
        source = self.source()
        if source is None:
            raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_PRICE_SOURCE_RETIRED")
        return source._economic_contract_price(key)


def _unit_pool_prices(policy: PaperFinancialPolicy, utc_ns: int) -> tuple[PaperPoolPrice, ...]:
    """Every policy pool's declared accounting-unit price at one input cut.

    derive_financial requires each pool price at the inputs' own utc_ns. The unit price is
    the policy's (its hash is checked against the previous cut), never an observed receipt,
    so each transition states it at its own cut, as GENESIS does.
    """
    return tuple(
        PaperPoolPrice(
            venue=row.venue,
            pool_id=row.pool_id,
            usd_price=row.usd_price,
            utc_ns=utc_ns,
            source=_UNIT_SOURCE,
        )
        for row in policy.pools
    )


@dataclass(frozen=True, slots=True)
class _Prepared:
    proposed: PaperTransition
    original: PaperTransition
    venue: PaperVenue
    cut: NativePaperFundingCut
    history: _NativeFlatHistory
    inputs: PaperFinancialInputs


@dataclass(frozen=True, slots=True, eq=False)
class _InitialStateCut:
    source: NativePaperFinancialSource
    runtime: NativePaperRuntime
    before: object
    task: asyncio.Task[object]
    history: _NativeFlatHistory
    controller: object
    clock: SystemClock
    configuration: object
    venues: tuple[PaperVenue, ...]
    venue_inputs: tuple[tuple[object, ...], ...]
    unit_json: bytes
    now_ns: int


def _processing_read_wait_ms(settings: Settings) -> int:
    waits = [key for key in PHASE_5_JOURNAL_KEYS if key.name == "exec.journal.db_timeout_ms"]
    if len(waits) != 1:
        raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_REGISTERED_WAIT_REQUIRED")
    read_wait_ms = settings.get(waits[0])
    if type(read_wait_ms) is not int or read_wait_ms <= 0:
        raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_REGISTERED_WAIT_REQUIRED")
    return paper_processing_wait_ms(read_wait_ms)


def _source_inputs_valid(settings: object, store: object, market: object, keys: object) -> bool:
    return (
        type(settings) is Settings
        and type(store) is ExecutionStoreRuntime
        and type(store.clock) is SystemClock
        and type(market) is BinanceMarketSource
        and type(keys) is tuple
        and bool(keys)
        and all(type(key) is InstrumentKey for key in keys)
        and len(set(keys)) == len(keys)
    )


def _only_committed_not_dispatched(ledger: ReservationLedger) -> bool:
    """OBSERVE-RESERVED-NOT-SENT-20261121: every reservation item (if any) is a committed
    approval that was never dispatched: no order binding, no lifecycle event, no conflict, and
    either still RESERVED or its EXPIRED tombstone (``expire`` tombstones only never-dispatched
    RESERVED approvals; it carries no exposure). Anything sent, filled or unknown is not flat."""
    return all(
        item.phase in (ReservationPhase.RESERVED, ReservationPhase.EXPIRED)
        and item.binding is None
        and not item.events
        and not item.conflicts
        for item in ledger.items
    )


_conserving_recheck_items = conserving_recheck_items
_one_committed_presend_recheck = one_committed_presend_recheck
_same_presend_hold = same_presend_hold


def _cut_reservations_still_reserved(
    cut_ledger: ReservationLedger, risk: ReservationLedger
) -> bool:
    """OBSERVE-RESERVED-NOT-SENT-20261121: every reservation the economic cut was computed with
    is still a RESERVED, never-dispatched approval in the current risk ledger. A cut whose
    margin covers a reservation that has since expired or been sent is not this book's flat
    state (EXPIRY-REPUBLISHES-ECONOMIC-20261122 is the open defect for the expired case)."""
    current = {item.spec.original.reservation_id: item for item in risk.items}
    for item in cut_ledger.items:
        now = current.get(item.spec.original.reservation_id)
        if (
            now is None
            or now.phase is not ReservationPhase.RESERVED
            or now.binding is not None
            or now.events
            or now.conflicts
        ):
            return False
    return True


def _reserved_margin(ledger: ReservationLedger, pool: PaperPoolLedger) -> Decimal:
    """OBSERVE-RESERVED-NOT-SENT-20261121: the margin ``pool`` holds for the committed,
    never-dispatched reservations of ``ledger``, derived as the economic cut derives it
    (paper_financial ``_pool_values``): their exact margins for this pool's segment, venue and
    margin asset. The observation leaves that margin exactly as committed."""
    return sum(
        (
            view.margin
            for view in reservation_views(ledger).views
            if not view.dispatched
            and view.key.segment is pool.segment
            and view.key.venue is pool.venue
            and view.margin_asset == pool.asset
        ),
        Decimal(0),
    )


class NativePaperFinancialSource:
    """One actual Core/public-source lifetime, with actual retained bootstrap work."""

    def __init__(
        self,
        settings: Settings,
        store: ExecutionStoreRuntime,
        market: BinanceMarketSource,
        keys: tuple[InstrumentKey, ...],
        *,
        deadline_ns: int,
        authorities: AuthoritySource | None = None,
        recovery_power: PowerStartEvidence | None = None,
    ) -> None:
        self._authorities = authorities
        if not _source_inputs_valid(settings, store, market, keys):
            raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_ORIGINAL_INPUTS_REQUIRED")
        clock = cast("SystemClock", store.clock)
        try:
            # VEN-1: the guard call sits on an earlier line than the USD-M branch.
            foreign = any(
                (
                    require_binance_segment(key.segment),
                    key.segment is not ContractVenue.USD_M,
                )[1]
                for key in keys
            )
        except ValueError:
            foreign = True
        if foreign:
            raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_ORIGINAL_INPUTS_REQUIRED")
        funding = NativePaperFunding(market, keys)
        funding.require_source(market, keys)
        if market._bundle._clock is not store.clock:
            funding.close()
            raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_ONE_SYSTEM_CLOCK_REQUIRED")
        loan: NativePaperProfileInputs | None = None
        close_loan: Callable[[], None] | None = None
        try:
            loan = load_native_paper_profile_inputs(settings, store, deadline_ns=deadline_ns)
            close_loan = loan.close
            seed = loan.seed_config(deadline_ns=deadline_ns)
            if seed.book is not RiskBook.PAPER or seed.static_positions:
                raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_PRISTINE_SEED_REQUIRED")
            selection = loan.risk_selection(deadline_ns=deadline_ns)
            guard = _BUILD_GUARD_PROFILE_NATIVE(selection, RiskBook.PAPER, clock)
            rtt_age = settings.get(DATA_VERIFY_MAX_AGE_S) * NS_PER_S
            market_age = settings.get(DATA_MAX_AGE_MARK_MS) * NS_PER_MS
            latency_source = settings.get(PAPER_LATENCY_SOURCE)
            if latency_source != "MEASURED_REST_RTT":
                raise NativePaperFinancialUnavailableError(
                    "PAPER_FINANCIAL_LATENCY_SOURCE_UNSUPPORTED"
                )
            profiles = tuple(
                native_usdm_paper_profile(
                    loan,
                    market,
                    key,
                    rtt_max_age_ns=rtt_age,
                    deadline_ns=deadline_ns,
                )
                for key in keys
            )
            if any(profile.family is not ContractFamily.CRYPTO_PERPETUAL for profile in profiles):
                raise NativePaperFinancialUnavailableError(
                    "PAPER_NATIVE_PERPETUAL_FUNDING_REQUIRED"
                )
            identity = _native_flat_policy_identity(settings, seed)
            # Original virtual_account._paper_account USD/USDT seed convention.
            # This is neither an observed FX quote nor a current conversion for ENTRY.
            policy = PaperFinancialPolicy(
                version=1,
                policy_id="NATIVE-FLAT-" + identity,
                pools=(
                    PaperPoolGenesis(
                        venue=VenueId.BINANCE,
                        segment=ContractVenue.USD_M,
                        asset="USDT",
                        seed_id="PAPER-CORE-" + identity,
                        wallet=seed.starting_equity_usd,
                        usd_price=Decimal(1),
                    ),
                ),
                instruments=tuple(
                    NativeFlatInstrumentGenesis(
                        kind="NATIVE_FLAT_POOL_V1",
                        profile=profile,
                        initial_wallet=seed.starting_equity_usd,
                    )
                    for profile in profiles
                ),
                ceilings=guard.ceilings,
                steps=guard.steps,
            )
            read_wait_ms = _processing_read_wait_ms(settings)

            def capture_core(
                owner: WriterThread, writer: WriterConnection
            ) -> tuple[WriterThread, ConfigurationGeneration]:
                return owner, _PAPER_PROFILE_CONFIGURATION_GENERATION(store, writer)

            core, generation = _PAPER_PROFILE_STARTUP_CALL(store, capture_core)
            # POLICY-IDENTITY-EXCLUDES-OBSERVATION-TIMES-20261122: paper.db's own first policy
            # when it differs from this start's only by observation times.
            stored = stored_first_policy(
                core.settings.path.parent, busy_timeout_ms=core.settings.busy_timeout_ms
            )
            if stored is not None:
                policy = _adopt_protection_default_policy(stored, policy, settings, seed)
                profiles = tuple(row.profile for row in policy.instruments)
            configured = tuple(
                PaperSettings(
                    scope=scope,
                    profiles=tuple(p for p in profiles if p.capabilities.scope == scope),
                    capital=tuple(
                        NativeFlatCapital(
                            kind="NATIVE_FLAT_POOL_V1", key=p.key, wallet=seed.starting_equity_usd
                        )
                        for p in profiles
                        if p.capabilities.scope == scope
                    ),
                    dual_side_position=False,
                    multi_assets_margin=False,
                    latency_source=cast('Literal["MEASURED_REST_RTT"]', latency_source),
                    rest_host="fapi",
                    rtt_max_age_ns=rtt_age,
                    market_max_age_ns=market_age,
                    impact_bps=settings.get(PAPER_IMPACT_COEFFICIENT),
                    queue_factor=settings.get(PAPER_QUEUE_AHEAD_FACTOR),
                    fault_rate=settings.get(PAPER_FAULT_RATE),
                    seed=settings.get(PAPER_SEED),
                    fill_model_version=1,
                    calibration="UNCALIBRATED",
                    financial_policy_sha256=policy_hash(policy),
                )
                for scope in dict.fromkeys(p.capabilities.scope for p in profiles)
            )
            loan.check_current(deadline_ns=deadline_ns)
            self._origin = _SourceOrigin(
                settings,
                store,
                core,
                generation,
                clock,
                loan,
                close_loan,
                market,
                funding,
                keys,
                policy,
                encode_financial(policy),
                configured,
                market_age,
                read_wait_ms * NS_PER_MS,
                recovery_power=recovery_power,
            )
        except BaseException:
            if close_loan is not None:
                close_loan()
            funding.close()
            raise

    def _economic_metadata_check(self) -> None:
        """Fence defining holders before registry/field access, never grant an operation."""
        _CHECK_SOURCE(self, allow_closed=True)

    def require_native_quote_consumer(
        self, repository: NativePaperRiskRepository, owner: object, name: str
    ) -> FunctionType:
        """The bound refresh/quote adapter after the actual Source/world join."""
        origin, binding = _economic_bound(self)
        runtime = binding.runtime()
        if runtime is None or runtime.repository is not repository:
            raise NativePaperFinancialUnavailableError("PAPER_QUOTE_ORIGINAL_REPOSITORY_REQUIRED")
        if type(name) is not str or name not in ("refresh", "quote"):
            raise NativePaperFinancialUnavailableError("PAPER_QUOTE_UNKNOWN_OPERATION")
        if type(owner) is tuple:
            if name != "quote" or len(owner) != _NATIVE_QUOTE_OWNER_FIELDS:
                raise NativePaperFinancialUnavailableError(
                    "PAPER_QUOTE_ORIGINAL_CONSTRUCTION_REQUIRED"
                )
            actual_source, actual_hub, actual_repository, actual_clock = owner
        else:
            if type(owner) is not native_quote_owner.NativeMarketQuotes:
                raise NativePaperFinancialUnavailableError("PAPER_QUOTE_ORIGINAL_CONSUMER_REQUIRED")
            quotes = cast("Any", owner)
            actual_source, actual_hub = quotes._source, quotes._hub
            actual_repository, actual_clock = quotes._repository, quotes._clock
        # The actual current market Source is owned by this repository's real
        # controller. It may follow the earlier bootstrap Source in the same
        # lawful lifecycle; its context names that current owner.
        native = _contract_source_context(actual_source)
        if (
            native is None
            or native.repository_owner is not repository
            or native.hub.get("_clock") is not origin.clock
            or actual_repository is not repository
            or actual_clock is not origin.clock
            or (
                actual_hub is not native.source.get("_hub")
                and not (type(owner) is tuple and actual_hub is None)
            )
        ):
            raise NativePaperFinancialUnavailableError("PAPER_QUOTE_ORIGINAL_OWNER_REQUIRED")
        return _NATIVE_QUOTE_REFRESH if name == "refresh" else _NATIVE_QUOTE_QUOTE

    def check_economic_store(self, paper: PaperRepository) -> None:
        """Authenticate the actual once-open Store even during retained FULL cleanup."""
        self._economic_metadata_check()
        origin = _CHECK_SOURCE(self, allow_closed=True)
        if len(origin.bound) != 1:
            raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_ACTUAL_STORE_REQUIRED")
        binding = origin.bound[0]
        if (
            binding.paper() is not paper
            or paper.financial is not binding.financial
            or binding.financial.source is not self
            or binding.financial.policy is not binding.financial_policy
            or paper.owner.clock is not origin.clock
        ):
            raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_ACTUAL_STORE_CHANGED")

    def _primary_lifecycle(
        self, receiver: NativePaperPrimaryReceiver, *, caller: bool
    ) -> _PrimaryLifecycle:
        origin, binding = _bound(self)
        if NativePaperPrimaryReceiver._source(receiver) is not self:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_RECEIVER_CHANGED")
        lives = _primary_query_lifecycles(binding)
        matching = tuple(life for life in lives if life.receiver is receiver)
        if len(matching) != 1 or any(
            _primary_query_busy(life) for life in lives if life is not matching[0]
        ):
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_ORIGINAL_LIFECYCLE_REQUIRED")
        life = matching[0]
        if (
            type(life) is not _PrimaryLifecycle
            or life.source() is not self
            or life.receiver is not receiver
            or life.runtime is not binding.runtime()
            or life.paper is not _paper(binding)
            or life.repository is not life.runtime.require_started_repository()
            or life.clock is not origin.clock
            or life.loop is not binding.loop
            or (caller and asyncio.current_task() is not life.caller)
        ):
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_ORIGINAL_LIFECYCLE_REQUIRED")
        if life.runtime.native_primary_boot() != life.boot_id:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_ORIGINAL_BOOT_CHANGED")
        return life

    def _primary_key_current(
        self, key: _PrimaryKey, *, caller: bool, allow_expired: bool = False
    ) -> _PrimaryLifecycle:
        if type(key) is not _PrimaryKey or type(key.lifecycle) is not _PrimaryLifecycle:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_ORIGINAL_KEY_REQUIRED")
        life = self._primary_lifecycle(key.lifecycle.receiver, caller=False)
        if (
            life.keys.get(key.key) is not key
            or life.revoked
            or key.revoked
            or life.errors
            or life.state not in {"OPEN", "FAULTED"}
            or key.task is None
            or key.task not in life.tasks
            or (caller and asyncio.current_task() is not key.task)
            or key.deadline_ns != life.deadline_ns
            or key.state not in {"READING", "WRITING"}
        ):
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_ORIGINAL_KEY_CHANGED")
        if not allow_expired and life.clock.monotonic_ns() >= key.deadline_ns:
            raise NativePaperPrimaryHorizonNotSentError(
                "PAPER_PRIMARY_QUERY_HORIZON_EXPIRED_BEFORE_QUEUE"
            )
        if key.boot_witness is not None:
            self._primary_key_boot(key, bind=False)
        return life

    def _primary_key_boot(self, key: _PrimaryKey, *, bind: bool) -> bool:
        """Same original records/engine boot, in addition to the runtime kernel read."""
        life = key.lifecycle
        origin, binding = _bound(self)
        economic = binding.economic
        if economic is None:
            if bind:
                return False
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_QUERY_ENGINE_BOOT_CHANGED")
        from trader.sys.service.paper_order_records import (  # noqa: PLC0415 -- The records module imports this module; resolved after both exist.
            _NATIVE_PAPER_JOURNAL_ISSUER,
        )

        methods = _NATIVE_PAPER_JOURNAL_ISSUER.operations
        records = economic.records
        owner = methods["_cleanup_owned"](records)
        if owner.state.engine is None or owner.state.engine() is None:
            if bind:
                return False
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_QUERY_ENGINE_BOOT_CHANGED")
        boot = methods["native_query_boot"](records)
        engine = methods["_engine"](records, owner)
        if (
            owner.runtime is not life.runtime
            or owner.repository is not life.repository
            or owner.clock is not origin.clock
            or engine._clock is not origin.clock
            or boot != life.boot_id
            or boot != life.runtime.native_primary_boot()
        ):
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_QUERY_ENGINE_BOOT_CHANGED")
        observed = (economic, records, owner, engine, boot)
        previous = key.boot_witness
        if bind:
            if previous is not None:
                raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_QUERY_ONCE_BOOT_REQUIRED")
            key.boot_witness = observed
        elif (
            previous is None
            or any(
                left is not right for left, right in zip(previous[:-1], observed[:-1], strict=True)
            )
            or previous[-1] != boot
        ):
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_QUERY_ENGINE_BOOT_CHANGED")
        return True

    async def open_primary_stage(
        self, receiver: NativePaperPrimaryReceiver, *, deadline_ns: int
    ) -> tuple[DispatchKey, ...]:
        origin, binding = _bound(self)
        caller = asyncio.current_task()
        runtime = binding.runtime()
        old = binding.primary
        if (
            NativePaperPrimaryReceiver._source(receiver) is not self
            or caller is None
            or runtime is None
            or asyncio.get_running_loop() is not binding.loop
            or binding.task is not None
            or binding.s9_started is not None
            or binding.initial_cuts
            or binding.operating_cuts
            or binding.operating_pending
            or binding.admitted
            or binding.prepared
            or _protection_operation("has_pending")(self)
            or (
                binding.economic is not None
                and (
                    binding.economic.operations
                    or binding.economic.issued
                    or binding.economic.market_pending
                    or binding.economic.failures
                )
            )
            or (
                old is not None
                and not (
                    type(old) is _PrimaryLifecycle
                    and old.state == "HELD"
                    and old.terminal is not None
                    and old.terminal.protection_only
                    and not old.tasks
                    and not old.read_queries
                    and not old.errors
                    and all(key.loan is None and key.capture is None for key in old.keys.values())
                    and all(
                        not key.resources_started or key.resources_closed
                        for key in old.keys.values()
                    )
                )
            )
            or type(deadline_ns) is not int
            or origin.clock.monotonic_ns() >= deadline_ns
        ):
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_STAGE_ORIGINAL_OPEN_REQUIRED")
        life = _PrimaryLifecycle(
            weakref.ref(self),
            receiver,
            runtime,
            runtime.require_started_repository(),
            _paper(binding),
            caller,
            binding.loop,
            origin.clock,
            runtime.native_primary_boot(),
            deadline_ns,
        )
        binding.primary = life
        ready = asyncio.Event()
        owned = binding.loop.create_task(self._open_primary_stage_owned(life, ready))
        life.tasks.add(owned)
        owned.add_done_callback(NativePaperFinancialSource._operating_observed)
        ready.set()
        try:
            outcome = await asyncio.shield(owned)
        except BaseException:
            life.revoked = True
            life.state = "FAULTED"
            raise
        if outcome.error is not None:
            raise outcome.error
        if outcome.value is not life:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_STAGE_ORIGINAL_OPEN_REQUIRED")
        self._primary_lifecycle(receiver, caller=True)
        return tuple(life.keys)

    async def _open_primary_stage_owned(
        self, life: _PrimaryLifecycle, ready: asyncio.Event
    ) -> _EconomicOutcome:
        await ready.wait()
        outcome = _EconomicOutcome()
        try:
            if (
                self._primary_lifecycle(life.receiver, caller=False) is not life
                or life.state != "OPENING"
            ):
                raise NativePaperFinancialUnavailableError(
                    "PAPER_PRIMARY_STAGE_ORIGINAL_OPEN_REQUIRED"
                )
            history = await _NATIVE_FLAT_HISTORY(life.paper, deadline_ns=life.deadline_ns)
            if cast("object", life.revoked) is not False:
                raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_STAGE_REVOKED")
            if life.clock.monotonic_ns() >= life.deadline_ns:
                raise NativePaperPrimaryHorizonNotSentError("PAPER_PRIMARY_STAGE_HORIZON_EXPIRED")
            method = PaperRepository._read_native_primary_stage
            plans = await life.paper.owner.run(
                lambda writer: method(
                    life.paper, writer, history, life.repository, deadline_ns=life.deadline_ns
                )
            )
            self._primary_lifecycle(life.receiver, caller=False)
            if cast("object", life.revoked) is not False:
                raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_STAGE_REVOKED")
            if life.clock.monotonic_ns() >= life.deadline_ns:
                raise NativePaperPrimaryHorizonNotSentError("PAPER_PRIMARY_STAGE_HORIZON_EXPIRED")
            life.keys = {key: _PrimaryKey(life, key, life.deadline_ns) for key in plans}
            life.census_fresh = True
            life.state = "OPEN"
            outcome.value = life
        except NativePaperPrimaryReadDeadlineError:
            self._stop_primary_reads(life, "READ_UNAVAILABLE")
            life.state = "OPEN"
            outcome.value = life
        except NativePaperPrimaryHorizonNotSentError:
            self._stop_primary_reads(life, "HORIZON_NOT_SENT")
            life.state = "OPEN"
            outcome.value = life
        except BaseException as failure:  # noqa: BLE001 -- Retain original physical failure through owned barrier and retirement.
            life.state = "FAULTED"
            life.errors.append(failure)
            outcome.error = failure
        finally:
            try:
                await life.paper.owner.run(lambda writer: _economic_barrier(life.paper, writer))
            except BaseException as failure:  # noqa: BLE001 -- Retain original physical failure through owned barrier and retirement.
                life.state = "FAULTED"
                life.errors.append(failure)
                if outcome.error is None:
                    outcome.error = failure
            task = asyncio.current_task()
            if task is not None:
                life.tasks.discard(task)
        return outcome

    async def verify_primary_stage_key(
        self, receiver: NativePaperPrimaryReceiver, dispatch_key: DispatchKey
    ) -> None:
        life = self._primary_lifecycle(receiver, caller=True)
        if life.state != "OPEN" or life.tasks or life.read_queries or life.errors or life.revoked:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_STAGE_ORIGINAL_OPEN_REQUIRED")
        key = life.keys.get(dispatch_key)
        if type(key) is not _PrimaryKey or key.state != "NEW":
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_STAGE_ONCE_KEY_REQUIRED")
        if life.clock.monotonic_ns() >= key.deadline_ns:
            self._stop_primary_reads(life, "HORIZON_NOT_SENT")
            return
        ready = asyncio.Event()
        owned = life.loop.create_task(self._verify_primary_key_owned(key, ready))
        key.task = owned
        key.state = "READING"
        life.tasks.add(owned)
        owned.add_done_callback(NativePaperFinancialSource._operating_observed)
        ready.set()
        try:
            outcome = await asyncio.shield(owned)
        except BaseException:
            key.revoked = life.revoked = True
            life.state = "FAULTED"
            raise
        if outcome.error is not None:
            raise outcome.error

    async def _read_primary_key_owned(
        self, key: _PrimaryKey
    ) -> tuple[PaperVenue, OrderEvidence | None, tuple[OrderEffect, ...], NativePaperSourceV2]:
        life = key.lifecycle
        self._primary_key_current(key, caller=True)
        key.resources_started = True
        await key.resources.enter_async_context(life.repository.admission(RiskBook.PAPER))
        self._primary_key_current(key, caller=True)
        method = PaperRepository._native_primary_query_plan
        planned = await life.paper.owner.run(
            lambda writer: method(
                life.paper, writer, life.repository, key.key, deadline_ns=key.deadline_ns
            )
        )
        self._primary_key_current(key, caller=True)
        root, machine, record, served, source_before = planned
        key.root, key.machine, key.record, key.served = root, machine, record, served
        origin, binding = _bound(self)
        venues = tuple(venue for venue in binding.venues if venue.scope == record.scope)
        if len(venues) != 1 or record.client_id is None:
            raise NativePaperFinancialUnavailableError(
                "PAPER_PRIMARY_QUERY_ORIGINAL_VENUE_REQUIRED"
            )
        venue = venues[0]
        loan = _PrimaryReadLoan(
            "RECEIVER",
            weakref.ref(self),
            weakref.ref(life.runtime),
            weakref.ref(life),
            weakref.ref(key),
            weakref.ref(cast("asyncio.Task[object]", asyncio.current_task())),
            weakref.ref(life.repository),
            weakref.ref(life.paper),
            venue,
            "order_by_client_id",
            record.instrument,
            record.client_id,
            key.deadline_ns,
            root,
            machine,
            served,
        )
        key.loan = loan
        try:
            reads = _protection_operation("receiver_reads")(self, loan)
            evidence = await _primary_query_order()(
                reads, record, origin.clock, deadline_ns=key.deadline_ns
            )
            self._primary_key_current(key, caller=True)
            if not key.result_received:
                raise NativePaperFinancialUnavailableError(
                    "PAPER_PRIMARY_QUERY_ACTUAL_RESULT_REQUIRED"
                )
        finally:
            key.loan = None
        if evidence is None:
            return venue, None, (), source_before
        previous = TypeAdapter(OrderRecord).validate_json(
            dict(machine.orders)[key.key], strict=True
        )
        _changed, effects = apply_evidence(previous, evidence)
        return venue, evidence, effects, source_before

    async def _write_primary_key_owned(
        self,
        key: _PrimaryKey,
        venue: PaperVenue,
        evidence: OrderEvidence,
        effects: tuple[OrderEffect, ...],
        source_before: NativePaperSourceV2,
    ) -> None:
        life = key.lifecycle
        root, machine, record, served = key.root, key.machine, key.record, key.served
        witness = key.boot_witness
        if (
            machine is None
            or record is None
            or served is None
            or key.task is None
            or witness is None
        ):
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_QUERY_ORIGINAL_PLAN_REQUIRED")
        await key.resources.enter_async_context(venue._lock)
        self._primary_key_current(key, caller=True)
        key.evidence = evidence
        note = loads_strict(note_payload(record.key, evidence))
        if type(note) is not dict:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_QUERY_ORIGINAL_NOTE_REQUIRED")
        encoded = canonical_bytes(
            {
                "format": "trader.native-paper-primary-query.v1",
                "head_publication_id": machine.publication_id,
                "served_event_id": served.event_id,
                "served_audit_sequence": served.audit_sequence,
                "served_sequence": served.sequence,
                "served_revision": served.revision,
                "served_transition_sha256": sha256(
                    encode_transition(served.transition)
                ).hexdigest(),
                "dispatch_json": canonical_bytes(record.body()).decode("ascii"),
                "evidence_json": canonical_bytes(note["evidence"]).decode("ascii"),
                "effects_json": canonical_bytes(
                    loads_strict(TypeAdapter(tuple[OrderEffect, ...]).dump_json(effects))
                ).decode("ascii"),
                "fills_json": "[]",
                "projection": "trader_domain.paper_ports.project_order.v1",
                "observed_boot_id": witness[-1],
            }
        ).decode("ascii")
        members = (
            life.repository,
            weakref.ref(witness[1]),
            weakref.ref(witness[3]),
            weakref.ref(key.task),
            key,
            root,
            machine,
            record,
            evidence,
            key.deadline_ns,
            served,
            source_before,
            encoded,
        )
        key.capture = members
        key.state = "WRITING"
        key.query_attempted = True
        await life.repository.commit_primary_query_async(key)
        self._primary_key_current(key, caller=True, allow_expired=True)
        key.state = "VERIFIED"
        readback = PaperRepository._native_primary_query_readback
        try:
            await life.paper.owner.run(
                lambda writer: readback(
                    life.paper,
                    writer,
                    life.repository,
                    key.key,
                    encoded,
                    deadline_ns=key.deadline_ns,
                )
            )
        except NativePaperPrimaryReadDeadlineError:
            key.confirmation = "UNCONFIRMED"
        else:
            self._primary_key_current_after_verified(key)
            key.confirmation = (
                "CONFIRMED" if life.clock.monotonic_ns() < key.deadline_ns else "UNCONFIRMED"
            )

    async def _verify_primary_key_owned(
        self, key: _PrimaryKey, ready: asyncio.Event
    ) -> _EconomicOutcome:
        await ready.wait()
        outcome = _EconomicOutcome()
        try:
            if not self._primary_key_boot(key, bind=True):
                key.state, key.reason = "HELD", "QUERY_ENGINE_BOOT_PENDING"
                return outcome
            venue, evidence, effects, source_before = await self._read_primary_key_owned(key)
            if evidence is None:
                key.state, key.reason = "HELD", self._primary_held_read_reason(key)
            elif any(effect.kind is EffectKind.PROTECT_FILL for effect in effects):
                key.state, key.reason = "HELD", "QUERY_PROTECTION_FORMAT_PENDING"
            else:
                await self._write_primary_key_owned(key, venue, evidence, effects, source_before)
        except (
            NativePaperPrimaryReadDeadlineError,
            NativePaperPrimaryHorizonNotSentError,
            NativePaperPrimaryQueryPreQueueDeadlineError,
        ) as failure:
            self._primary_read_refusal(key, outcome, failure)
        except BaseException as failure:  # noqa: BLE001 -- Retain original physical failure through owned barrier and retirement.
            self._fault_primary_key(key, outcome, failure)
        finally:
            await self._finish_primary_key_owned(key, outcome)
        return outcome

    async def _finish_primary_key_owned(self, key: _PrimaryKey, outcome: _EconomicOutcome) -> None:
        life = key.lifecycle
        try:
            await life.paper.owner.run(lambda writer: _economic_barrier(life.paper, writer))
            failure = outcome.error
            if life.repository._works or (failure is not None and key.query_attempted):
                await life.runtime._retire_primary_failure()
                if not life.runtime._primary_physical_reaped():
                    raise NativePaperFinancialUnavailableError(
                        "PAPER_PRIMARY_QUERY_PHYSICAL_RETIREMENT_DEBT"
                    )
            if failure is not None and key.query_attempted:
                outcome.error = self._primary_publication_failure(key, failure, reaped=True)
            await key.resources.aclose()
            key.resources_closed = True
            life.repository.release_primary_query_disposition(key)
            key.capture = None
            key.boot_witness = None
        except BaseException as failure:  # noqa: BLE001 -- Retain original physical failure through owned barrier and retirement.
            key.state = "FAULTED"
            life.state = "FAULTED"
            life.errors.append(failure)
            if outcome.error is None:
                outcome.error = failure
            if key.query_attempted:
                original = outcome.error
                try:
                    await life.runtime._retire_primary_failure()
                    outcome.error = self._primary_publication_failure(
                        key,
                        original,
                        reaped=life.runtime._primary_physical_reaped(),
                    )
                except BaseException as retirement_error:  # noqa: BLE001 -- Keep unresolved physical custody and the original query error.
                    life.errors.append(retirement_error)
                    outcome.error = NativePaperPrimaryOutcomeUnknownError(original, None)
        if key.task is not None:
            life.tasks.discard(key.task)

    def _primary_read_refusal(
        self, key: _PrimaryKey, outcome: _EconomicOutcome, failure: BaseException
    ) -> None:
        if type(
            failure
        ) is NativePaperPrimaryQueryPreQueueDeadlineError and self._primary_original_prequeue(
            failure
        ):
            key.state, key.reason = "HELD", "HORIZON_NOT_SENT"
        elif key.state == "WRITING":
            self._fault_primary_key(key, outcome, failure)
        elif type(failure) is NativePaperPrimaryReadDeadlineError:
            self._stop_primary_reads(key.lifecycle, "READ_UNAVAILABLE")
            key.state, key.reason = "HELD", "READ_UNAVAILABLE"
        elif type(failure) is NativePaperPrimaryHorizonNotSentError:
            key.state, key.reason = "HELD", "HORIZON_NOT_SENT"
        else:
            self._fault_primary_key(key, outcome, failure)

    def _fault_primary_key(
        self, key: _PrimaryKey, outcome: _EconomicOutcome, failure: BaseException
    ) -> None:
        key.state = "FAULTED"
        key.lifecycle.state = "FAULTED"
        key.lifecycle.errors.append(failure)
        outcome.error = failure

    def _primary_original_prequeue(
        self, failure: NativePaperPrimaryQueryPreQueueDeadlineError
    ) -> bool:
        return (
            type(failure) is NativePaperPrimaryQueryPreQueueDeadlineError
            and str(failure) == "PAPER_PRIMARY_QUERY_HORIZON_EXPIRED_BEFORE_QUEUE"
        )

    def _primary_publication_failure(
        self, key: _PrimaryKey, failure: BaseException, *, reaped: bool
    ) -> NativePaperPrimaryPublicationError:
        observed: PaperPrimaryQueryDisposition | None = (
            key.lifecycle.repository.primary_query_disposition(key)
        )
        markers = () if observed is None else observed.markers
        kind = _primary_query_failure_kind(markers, reaped=reaped)
        if kind == "COMMITTED_THEN_REFUSED":
            return NativePaperPrimaryCommittedThenRefusedError(failure, observed)
        if kind == "NOT_SENT":
            return NativePaperPrimaryNotSentError(failure, observed)
        return NativePaperPrimaryOutcomeUnknownError(failure, observed)

    def _primary_key_current_after_verified(self, key: _PrimaryKey) -> None:
        life = self._primary_lifecycle(key.lifecycle.receiver, caller=False)
        if (
            life.keys.get(key.key) is not key
            or key.task is not asyncio.current_task()
            or key.state != "VERIFIED"
            or life.revoked
            or key.revoked
            or life.errors
        ):
            raise NativePaperFinancialUnavailableError(
                "PAPER_PRIMARY_QUERY_ORIGINAL_READBACK_REQUIRED"
            )
        self._primary_key_boot(key, bind=False)

    def _stop_primary_reads(self, life: _PrimaryLifecycle, reason: str) -> None:
        life.census_fresh = False
        for key in life.keys.values():
            if key.state == "NEW":
                key.state, key.reason = "HELD", reason

    def _primary_held_read_reason(self, key: _PrimaryKey) -> str:
        result = key.result
        if not key.result_received or type(result) is not VenueResult:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_QUERY_ACTUAL_RESULT_REQUIRED")
        outcome = result.outcome
        if outcome.outcome_class is OutcomeClass.NOT_SENT and outcome.rule == "paper:deadline":
            return "HORIZON_NOT_SENT"
        if (
            outcome.outcome_class is OutcomeClass.STATE_CONFLICT
            and outcome.exchange_code == _PRIMARY_ORDER_NOT_FOUND_CODE
        ):
            return "QUERY_NOT_FOUND"
        return "QUERY_NO_NATIVE_FACTS"

    def primary_read_loan(self, venue: PaperVenue) -> _PrimaryReadLoan | None:
        _origin, binding = _bound(self)
        task = asyncio.current_task()
        if task is None:
            return None
        matching = tuple(
            key.loan
            for life in _primary_query_lifecycles(binding)
            for key in life.keys.values()
            if key.task is task and key.loan is not None
        )
        if len(matching) > 1:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_QUERY_UNISSUED_LOAN")
        if not matching:
            return None
        loan, _ = self._require_primary_read_loan(matching[0])
        if loan.venue is venue:
            self.primary_read_loan_current(loan)
            return loan
        return None

    def _require_primary_read_loan(self, loan: object) -> tuple[_PrimaryReadLoan, _PrimaryKey]:
        """The loan a current primary key holds; a retired or foreign loan refuses."""
        origin = _CHECK_SOURCE(self)
        lives = () if len(origin.bound) != 1 else _primary_query_lifecycles(origin.bound[0])
        matching = tuple(held for life in lives for held in life.keys.values() if held.loan is loan)
        key = matching[0] if len(matching) == 1 else None
        if type(loan) is not _PrimaryReadLoan or key is None:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_QUERY_UNISSUED_LOAN")
        if loan.key() is not key or loan.source() is not self:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_QUERY_LOAN_CHANGED")
        return loan, key

    def primary_read_loan_current(self, captured: object) -> None:
        loan, key = self._require_primary_read_loan(captured)
        life = self._primary_key_current(key, caller=True)
        _origin, binding = _bound(self)
        if (
            loan.runtime() is not life.runtime
            or loan.lifecycle() is not life
            or loan.task() is not key.task
            or loan.repository() is not life.repository
            or loan.paper() is not life.paper
            or loan.deadline_ns != key.deadline_ns
            or not any(loan.venue is venue for venue in binding.venues)
            or _financial_root_changed(life.repository, loan.root_before)
            or life.repository.machine_snapshot() is not loan.machine_before
            or key.served is not loan.served_before
            or key.state != "READING"
            or key.result_received
        ):
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_READ_LOAN_CHANGED")

    def primary_read_loan_writer_check(
        self, captured: object, writer: WriterConnection
    ) -> Callable[[], None]:
        loan, key = self._require_primary_read_loan(captured)
        life = key.lifecycle
        if writer.transaction_active or not life.paper.owner.audit_connection_is_owned(writer):
            raise NativePaperFinancialUnavailableError(
                "PAPER_PRIMARY_QUERY_ORIGINAL_WRITER_REQUIRED"
            )
        method = PaperRepository._primary_read_check
        deadline_check = method(life.paper, writer, loan.deadline_ns)

        def check() -> None:
            # This runs in the original Writer. It must not consult a Task or
            # event loop, and the single budget checks revocation on every tick.
            issued, current = self._require_primary_read_loan(loan)
            with key.lock:
                if (
                    issued is not loan
                    or current is not key
                    or key.lifecycle is not life
                    or life.source() is not self
                    or life.keys.get(key.key) is not key
                    or key.state != "READING"
                    or key.revoked
                    or life.revoked
                    or life.state != "OPEN"
                    or life.errors
                    or key.result_received
                    or loan.lifecycle() is not life
                    or loan.repository() is not life.repository
                    or loan.paper() is not life.paper
                    or loan.task() is not key.task
                    or key.task not in life.tasks
                    or loan.deadline_ns != key.deadline_ns
                    or _financial_root_changed(life.repository, loan.root_before)
                    or life.repository.machine_snapshot() is not loan.machine_before
                    or key.served is not loan.served_before
                ):
                    raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_READ_LOAN_CHANGED")
                deadline_check()

        check()
        return check

    def primary_read_loan_result(self, captured: object, result: object) -> None:
        loan, key = self._require_primary_read_loan(captured)
        self.primary_read_loan_current(loan)
        if key.result_received or type(result) is not VenueResult:
            raise NativePaperFinancialUnavailableError(
                "PAPER_PRIMARY_QUERY_ONCE_NATIVE_RESULT_REQUIRED"
            )
        key.result, key.result_received = result, True

    def primary_query_capture(
        self, repository: NativePaperRiskRepository, handle: object, *, caller: bool
    ) -> tuple[object, ...]:
        if type(handle) is not _PrimaryKey:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_QUERY_UNISSUED_CAPTURE")
        self._primary_key_current(handle, caller=caller)
        members = handle.capture
        if type(members) is not tuple or repository is not handle.lifecycle.repository:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_QUERY_UNISSUED_CAPTURE")
        return members

    def check_primary_query_capture(
        self,
        repository: NativePaperRiskRepository,
        handle: object,
        members: tuple[object, ...],
        *,
        caller: bool,
        current: bool,
    ) -> None:
        if type(handle) is not _PrimaryKey:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_QUERY_UNISSUED_CAPTURE")
        known = handle.capture
        if (
            type(known) is not tuple
            or type(members) is not tuple
            or len(members) != len(known)
            or any(left is not right for left, right in zip(members, known, strict=True))
        ):
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_QUERY_CAPTURE_CHANGED")
        life = handle.lifecycle
        if repository is not life.repository or life.source() is not self:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_QUERY_CAPTURE_CHANGED")
        if current:
            self._primary_key_current(handle, caller=caller)
            if (
                _financial_root_changed(repository, handle.root)
                or repository.machine_snapshot() is not handle.machine
            ):
                raise NativePaperFinancialUnavailableError(
                    "PAPER_PRIMARY_QUERY_CURRENT_CAPTURE_CHANGED"
                )
        elif caller and asyncio.current_task() is not handle.task:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_QUERY_CAPTURE_CHANGED")

    async def finish_primary_stage(
        self, receiver: NativePaperPrimaryReceiver
    ) -> PaperPrimaryStageTerminal:
        life = self._primary_lifecycle(receiver, caller=True)
        if life.tasks or life.read_queries or life.errors or life.revoked or life.state != "OPEN":
            raise NativePaperFinancialUnavailableError(
                "PAPER_PRIMARY_STAGE_PHYSICAL_OR_FAILURE_DEBT"
            )
        fresh = life.census_fresh and life.clock.monotonic_ns() < life.deadline_ns
        unknown_working: tuple[DispatchKey, ...] = ()
        if fresh:
            method = PaperRepository._native_primary_stage_debts
            try:
                remaining, unknown_working = await life.paper.owner.run(
                    lambda writer: method(life.paper, writer, deadline_ns=life.deadline_ns)
                )
            except NativePaperPrimaryReadDeadlineError:
                self._stop_primary_reads(life, "READ_UNAVAILABLE")
                remaining, fresh = (), False
            else:
                self._primary_lifecycle(receiver, caller=True)
                fresh = life.census_fresh and life.clock.monotonic_ns() < life.deadline_ns
        else:
            remaining = ()
        verified = all(key.state == "VERIFIED" for key in life.keys.values())
        # An expired census is never empty authority: readiness always requires
        # a real fresh read, even when its unavailable DATA carries no rows.
        state = _primary_query_terminal_state(
            fresh=fresh, verified=verified, remaining=remaining, unknown_working=unknown_working
        )
        terminal = PaperPrimaryStageTerminal(
            state,
            remaining,
            fresh,
            tuple((key.key, key.reason) for key in life.keys.values() if key.reason is not None)
            + tuple((key, "QUERY_UNKNOWN_WORKING") for key in unknown_working),
            fresh
            and verified
            and bool(remaining)
            and all(
                effect.kind is EffectKind.PROTECT_FILL
                for debt in remaining
                for effect in debt.effects
            ),
        )
        life.state, life.terminal, life.census_fresh = state, terminal, fresh
        _origin, binding = _bound(self)
        delivery = binding.delivery_primary
        if (
            state == "READY"
            and fresh
            and not remaining
            and not unknown_working
            and delivery is not None
            and (delivery is life or (life is binding.primary and delivery.state == "HELD"))
            and not delivery.errors
            and not delivery.revoked
            and not _primary_query_busy(delivery)
        ):
            binding.delivery_primary = None
        return terminal

    def primary_stage_active(self) -> bool:
        _origin, binding = _bound(self)
        return any(_primary_query_busy(life) for life in _primary_query_lifecycles(binding))

    def primary_stage_protection_only(self) -> PaperPrimaryStageTerminal | None:
        _origin, binding = _bound(self)
        life = binding.primary
        if (
            life is None
            or life.state != "HELD"
            or life.tasks
            or life.read_queries
            or life.errors
            or life.revoked
            or binding.s9_started is not None
            or life.terminal is None
            or not life.terminal.protection_only
            or any(key.loan is not None or key.capture is not None for key in life.keys.values())
            or any(key.resources_started and not key.resources_closed for key in life.keys.values())
        ):
            return None
        return life.terminal

    def _primary_admit_s9(self) -> None:
        _origin, binding = _bound(self)
        delivery = binding.delivery_primary
        if delivery is not None and (
            delivery.state != "READY"
            or _primary_query_busy(delivery)
            or delivery.errors
            or delivery.revoked
            or delivery.terminal is None
            or not delivery.terminal.census_fresh
            or delivery.terminal.remaining
        ):
            raise NativePaperFinancialUnavailableError("PAPER_RECOVERY_ORIGINAL_CAPTURE_REQUIRED")
        life = binding.primary
        if life is None:
            return  # Original UNOPENED direct S9 retains every existing guard.
        if (
            life.state != "READY"
            or life.tasks
            or life.read_queries
            or life.errors
            or life.revoked
            or any(key.loan is not None or key.capture is not None for key in life.keys.values())
            or any(key.resources_started and not key.resources_closed for key in life.keys.values())
        ):
            raise NativePaperFinancialUnavailableError("PAPER_RECOVERY_ORIGINAL_CAPTURE_REQUIRED")
        if binding.s9_started is None:
            terminal = life.terminal
            if (
                type(terminal) is not PaperPrimaryStageTerminal
                or terminal.state != "READY"
                or not terminal.census_fresh
                or terminal.remaining
            ):
                raise NativePaperFinancialUnavailableError(
                    "PAPER_RECOVERY_ORIGINAL_CAPTURE_REQUIRED"
                )
            binding.s9_started = terminal
            life.terminal = None  # The exact registered one-use witness has moved.

    async def _quiesce_primary_stage(self, binding: _RuntimeBinding) -> None:
        lives = _primary_query_lifecycles(binding)
        for life in lives:
            life.revoked = True
            for key in life.keys.values():
                with key.lock:
                    key.revoked = True
        results = await asyncio.gather(
            *(self._join_primary_query_lifecycle(life) for life in lives), return_exceptions=True
        )
        failures = [result for result in results if isinstance(result, BaseException)]
        if len(failures) == 1:
            raise failures[0]
        if failures:
            raise BaseExceptionGroup("PAPER_PRIMARY_STAGE_RETIREMENT_FAILURES", failures)

    async def _join_primary_query_lifecycle(self, life: _PrimaryLifecycle) -> None:
        if life.tasks:
            await asyncio.gather(
                *(asyncio.shield(task) for task in tuple(life.tasks)), return_exceptions=True
            )
        if (
            life.tasks
            or life.read_queries
            or any(
                key.loan is not None
                or key.capture is not None
                or (key.resources_started and not key.resources_closed)
                for key in life.keys.values()
            )
        ):
            raise NativePaperFinancialUnavailableError(
                "PAPER_PRIMARY_STAGE_PHYSICAL_OR_FAILURE_DEBT"
            )

    def bind_entry(self, records: object, plans: object, prices: object) -> None:
        """Bind only the completed original PRIMARY actor and its actual plan owners once."""
        origin, binding = _economic_bound(self)
        if (
            binding.economic is not None
            or binding.task is not None
            or (
                binding.primary is not None
                and binding.primary.state in {"OPENING", "OPEN", "HELD", "FAULTED"}
            )
            or asyncio.get_running_loop() is not binding.loop
        ):
            raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_ONCE_ENTRY_BINDING_REQUIRED")
        owners = cast("_Owners", cast("Any", plans)._owned())
        runtime, paper = binding.runtime(), _paper(binding)
        if (
            runtime is None
            or owners.runtime is not runtime
            or owners.financial is not self
            or owners.source is not origin
            or owners.binding is not binding
            or owners.repository is not runtime.require_started_repository()
            or owners.loop is not binding.loop
            or not any(owners.venue is venue for venue in binding.venues)
        ):
            raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_SAME_PLAN_OWNER_REQUIRED")
        economic = _EconomicBinding(
            weakref.ref(records),
            weakref.ref(plans),
            owners,
            weakref.ref(prices),
            owners.venue,
            origin.funding,
        )
        actor_owner, _engine, _operations = _economic_actor(economic, source=self)
        if (
            actor_owner.repository is not owners.repository
            or actor_owner.runtime is not runtime
            or actor_owner.state.plans is not plans
            or actor_owner.clock is not origin.clock
            or owners.venue.store is not paper
        ):
            raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_SAME_PRIMARY_ACTOR_REQUIRED")
        _economic_prices(economic)
        market, wire = owners.venue.market, owners.venue.wire
        if type(market) is not PaperMarket or type(wire) is not PaperWire:
            raise NativePaperFinancialUnavailableError(
                "PAPER_ECONOMIC_ORIGINAL_MARKET_WIRE_REQUIRED"
            )
        market.view = owners.hub._view
        market.exchange_time = owners.clock_bundle._reader
        wire.samples = owners.clock_bundle._window
        # No actor Task, order permission or operation is issued by this binding.
        binding.economic = economic

    def economic_in_task(
        self,
        venue: PaperVenue,
        token: DispatchToken,
        request: OrderRequest | SettingRequest,
        deadline_ns: int,
    ) -> bool:
        origin = _CHECK_SOURCE(self)
        if len(origin.bound) != 1:
            return False
        binding = origin.bound[0]
        economic = binding.economic
        task = asyncio.current_task()
        return (
            economic is not None
            and venue is economic.venue
            and task is not None
            and task in economic.operations
            and type(economic.operations[task]) is _EconomicOperation
            and cast("_EconomicOperation", economic.operations[task]).token is token
            and cast("_EconomicOperation", economic.operations[task]).request is request
            and economic.operations[task].deadline_ns == deadline_ns
        )

    def require_primary_envelope(
        self,
        venue: PaperVenue,
        token: DispatchToken,
        request: OrderRequest,
        deadline_ns: int,
    ) -> None:
        """Authenticate the original PAPER pre-effect parent, never the envelope alone."""
        actual = _economic_operation_current(self, venue)
        record = actual.record
        if (
            actual.setting is not None
            or type(request) is not OrderRequest
            or type(token) is not DispatchToken
            or token is not actual.token
            or type(record) is not DispatchRecord
            or record.scope.book is not RiskBook.PAPER
            or record.key.purpose is not DispatchPurpose.PRIMARY
            or request.scope != record.scope
            or request.dispatch_key != record.key
            or request.envelope is None
            or deadline_ns != actual.deadline_ns
            or canonical_bytes(request.model_dump(mode="json")) != actual.request_bytes
        ):
            raise NativePaperFinancialUnavailableError(
                "PAPER_PRIMARY_ORIGINAL_PAPER_ENVELOPE_REQUIRED"
            )
        known = cast("DecisionReceipt", actual.receipt)
        if known.request.intent.book is not RiskBook.PAPER:
            raise NativePaperFinancialUnavailableError(
                "PAPER_PRIMARY_COMMITTED_PAPER_PARENT_REQUIRED"
            )

    def primary_order_data(
        self, venue: PaperVenue, token: DispatchToken, request: OrderRequest, deadline_ns: int
    ) -> OrderRequest:
        """Authenticated local Core DATA; authoritative request is never rewritten."""
        self.require_primary_envelope(venue, token, request, deadline_ns)
        operation = _economic_operation_current(self, venue)
        expected = {name: getattr(request, name) for name in OrderRequest.model_fields}
        expected["envelope"] = None
        projected = OrderRequest.model_validate(expected, strict=True)
        encoded = loads_strict(operation.request_bytes)
        if type(encoded) is not dict:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_ORIGINAL_WIRE_REQUIRED")
        encoded["envelope"] = None
        if (
            type(projected) is not OrderRequest
            or projected.envelope is not None
            or any(
                type(getattr(projected, name)) is not type(value)
                or getattr(projected, name) != value
                for name, value in expected.items()
            )
            or canonical_bytes(projected.model_dump(mode="json")) != canonical_bytes(encoded)
            or canonical_bytes(request.model_dump(mode="json")) != operation.request_bytes
        ):
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_EXACT_CORE_DATA_REQUIRED")
        return projected

    def check_economic_lock(self, venue: PaperVenue) -> None:
        operation = _physical_operation_current(self, venue)
        if not venue._lock.locked() or operation.phase.task is not asyncio.current_task():
            raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_RETAINED_LOCK_REQUIRED")

    def market_operation_clock(self, venue: PaperVenue) -> PaperOperationClock | None:
        """The MARKET operation clock: its funding cut, captured once at the first request.

        A2-CLOCK-AT-READ-20261120: PaperVenue.refresh requests it after every await, in the
        same synchronous section as its market read, so no publication it reads can be newer
        than this clock and no newer price is paired with an older cut (lesson 35).
        """
        operation = _market_task_operation(self, venue)
        if operation is None or operation.phase.reaped:
            return None
        _market_current(self, operation)
        clock = operation.phase.clock
        if clock is None and operation.phase.funding is None:
            origin = _CHECK_SOURCE(self)
            cut = origin.funding.capture(max_age_ns=origin.max_age_ns)
            origin.funding.validate(cut, max_age_ns=origin.max_age_ns)
            if cut.mono_ns >= operation.deadline_ns:
                raise NativePaperFinancialUnavailableError("PAPER_MARKET_HORIZON_REQUIRED")
            clock = PaperOperationClock(cut.utc_ns, cut.mono_ns)
            operation.phase.funding, operation.phase.clock = cut, clock
        if type(clock) is not PaperOperationClock:
            raise NativePaperFinancialUnavailableError("PAPER_MARKET_ORIGINAL_CLOCK_REQUIRED")
        return clock

    async def refresh_market(self, runtime: NativePaperRuntime, *, deadline_ns: int) -> PaperSaved:
        """Run exactly one original refresh under retained, non-send ownership."""
        return await self._observe_market(runtime, deadline_ns=deadline_ns, route="PRIMARY")

    async def observe_flat_market(
        self, runtime: NativePaperRuntime, *, deadline_ns: int
    ) -> PaperSaved:
        """Publish one genuine never-traded flat observation before risk admission.

        OBSERVE-RESERVED-NOT-SENT-20261121: the book may also hold committed reservations
        that are not dispatched yet (an approved decision before its PRIMARY order); the
        observation refreshes the market and leaves those reservations exactly as committed.
        """
        return await self._observe_market(runtime, deadline_ns=deadline_ns, route="FLAT")

    async def observe_settings_market(
        self, runtime: NativePaperRuntime, *, deadline_ns: int
    ) -> PaperSaved:
        """Observe confirmed LEVERAGE-only history before the first PRIMARY.

        The current native no-order setting supports leverage only. Unconfirmed,
        not-sent or other dispatch histories cannot use this route.
        """
        return await self._observe_market(runtime, deadline_ns=deadline_ns, route="SETTINGS")

    async def _observe_market(
        self,
        runtime: NativePaperRuntime,
        *,
        deadline_ns: int,
        route: Literal["FLAT", "SETTINGS", "PRIMARY"],
    ) -> PaperSaved:
        origin, binding = _economic_bound(self)
        economic, caller = binding.economic, asyncio.current_task()
        if (
            runtime is not binding.runtime()
            or economic is None
            or caller is None
            or asyncio.get_running_loop() is not binding.loop
            or type(deadline_ns) is not int
            or economic.operations
            or economic.issued
            or economic.market_pending
            or economic.failures
            or economic.setting_results
        ):
            raise NativePaperFinancialUnavailableError("PAPER_MARKET_BOUND_CALLER_REQUIRED")
        owner, engine, methods = _economic_actor(economic, source=self)
        repository = owner.repository
        machine = methods["_snapshot"](economic.records)
        if route == "FLAT" and (machine.orders or machine.dispatches or machine.dispatch_states):
            raise NativePaperFinancialUnavailableError("PAPER_FLAT_MARKET_NEVER_TRADED_REQUIRED")
        if route == "PRIMARY" and not machine.orders:
            raise NativePaperFinancialUnavailableError("PAPER_MARKET_EXISTING_PRIMARY_REQUIRED")
        if route == "SETTINGS":
            self._check_settings_market_machine(machine)
        _economic_prices(economic)
        now = origin.clock.monotonic_ns()
        deadline = min(deadline_ns, now + origin.read_wait_ns)
        if now >= deadline:
            raise NativePaperFinancialUnavailableError("PAPER_MARKET_HORIZON_REQUIRED")
        resources = AsyncExitStack()
        phase = _EconomicPhase(resources=resources)
        pending = _MarketPending(
            weakref.ref(self),
            economic,
            runtime,
            caller,
            economic.records,
            engine,
            economic.prices,
            repository._capture_root(),
            machine,
            repository._store,
            repository._configuration,
            deadline,
            resources,
            phase,
            route,
        )
        ready = asyncio.Event()
        task = binding.loop.create_task(self._run_market(pending, ready))
        phase.task = task
        economic.market_pending[task] = pending
        ready.set()
        try:
            remaining = (deadline - origin.clock.monotonic_ns()) / NS_PER_S
            async with asyncio.timeout(remaining):
                outcome = await asyncio.shield(task)
        except (Exception, asyncio.CancelledError, SystemExit, KeyboardInterrupt):
            phase.revoked = True
            raise
        _CHECK_SOURCE(self, allow_closed=True)
        if outcome.error is not None:
            raise outcome.error
        if type(outcome.value) is not PaperSaved:
            raise NativePaperFinancialUnavailableError("PAPER_MARKET_ACTUAL_SAVED_REQUIRED")
        return outcome.value

    def _check_flat_market_source(
        self, source: NativePaperSourceV2, machine: NativePaperMachineSnapshot
    ) -> None:
        """Refusal-only same-cut checks inside the original retained MARKET scope."""
        projection = native_paper_projection(source)
        if (
            machine.orders
            or machine.dispatches
            or machine.dispatch_states
            or any(state.contexts for state in projection.cut.states)
            or not _cut_reservations_still_reserved(
                projection.cut.inputs.reservation_ledger, projection.reservation_ledger
            )
        ):
            raise NativePaperFinancialUnavailableError(
                "PAPER_FLAT_MARKET_COMPLETE_EMPTY_CUT_REQUIRED"
            )
        self._check_unexposed_market_source(
            source, machine, projection, "PAPER_FLAT_MARKET_COMPLETE_EMPTY_CUT_REQUIRED"
        )

    @staticmethod
    def _check_settings_market_machine(machine: NativePaperMachineSnapshot) -> None:
        states = dict(machine.dispatch_states)
        if (
            machine.orders
            or not machine.dispatches
            or any(
                key.purpose is not DispatchPurpose.SETTING_LEVERAGE or states.get(key) != "OUTCOME"
                for key, _body in machine.dispatches
            )
        ):
            raise NativePaperFinancialUnavailableError(
                "PAPER_SETTINGS_MARKET_CONFIRMED_LEVERAGE_ONLY_REQUIRED"
            )

    def _check_settings_market_source(
        self,
        source: NativePaperSourceV2,
        machine: NativePaperMachineSnapshot,
        scope: VenueScope,
        root: _Root,
    ) -> None:
        self._check_settings_market_machine(machine)
        # The installed machine already contains verified setting outcomes. Decode each
        # record once here to associate the captured financial contexts with those settings;
        # the original publisher preserves their already validated parent provenance.
        records = {
            key: DispatchRecord.from_body(loads_strict(body.encode("ascii")))
            for key, body in machine.dispatches
        }
        projection = native_paper_projection(source)
        contexts = tuple(
            (state.scope, context) for state in projection.cut.states for context in state.contexts
        )
        declared = {
            engine.profile.key for state in projection.cut.states for engine in state.engines
        }
        if (
            {context.dispatch_key for _scope, context in contexts} != records.keys()
            or any(
                record.scope != scope or record.instrument not in declared
                for record in records.values()
            )
            or any(
                context_scope != records[context.dispatch_key].scope
                or context.reservation_id is not None
                for context_scope, context in contexts
            )
        ):
            raise NativePaperFinancialUnavailableError(
                "PAPER_SETTINGS_MARKET_EXACT_SETTING_CONTEXTS_REQUIRED"
            )
        self._check_unexposed_market_source(
            source, machine, projection, "PAPER_SETTINGS_MARKET_COMPLETE_UNEXPOSED_CUT_REQUIRED"
        )
        old, current = projection.cut.inputs.reservation_ledger, projection.reservation_ledger
        if not _cut_reservations_still_reserved(
            old, current
        ) and not _one_committed_presend_recheck(old, current, root.receipts):
            raise NativePaperFinancialUnavailableError(
                "PAPER_SETTINGS_MARKET_COMPLETE_UNEXPOSED_CUT_REQUIRED"
            )

    @staticmethod
    def _check_unexposed_market_source(
        source: NativePaperSourceV2,
        machine: NativePaperMachineSnapshot,
        projection: PaperNativeProjection,
        reason: str,
    ) -> None:
        cut = projection.cut
        # VEN-1: the registered guard on pool.segment precedes the USD-M branch below; a pool
        # of another venue is the same refusal as any other non-empty or foreign cut.
        try:
            _ = (*(require_binance_segment(pool.segment) for pool in cut.pools),)
        except ValueError:
            raise NativePaperFinancialUnavailableError(reason) from None
        if (
            source.risk_publication_id != machine.publication_id
            or not _only_committed_not_dispatched(projection.reservation_ledger)
            or cut.unpublished_scopes
            or cut.inputs.flows
            or cut.settlements
            or any(account.positions or account.working_entries for account in projection.accounts)
            or any(
                engine.quantity != 0 or engine.orders or engine.fills or engine.income
                for state in cut.states
                for engine in state.engines
            )
            or any(
                pool.segment is not ContractVenue.USD_M
                or pool.asset != "USDT"
                or pool.undispatched_reservation_margin
                != _reserved_margin(cut.inputs.reservation_ledger, pool)
                or any(
                    amount != 0
                    for amount in (
                        pool.posted_margin,
                        pool.pending_margin,
                        pool.isolated_debt,
                        pool.unrealized_pnl,
                    )
                )
                for pool in cut.pools
            )
        ):
            raise NativePaperFinancialUnavailableError(reason)

    async def _new_market_operation(self, pending: _MarketPending) -> _MarketOperation:
        _market_pending_current(self, pending)
        origin, _binding = _economic_bound(self)
        economic, caller, deadline, phase = (
            pending.binding,
            pending.caller,
            pending.deadline_ns,
            pending.phase,
        )
        resources = phase.resources
        if resources is None:
            raise NativePaperFinancialUnavailableError("PAPER_MARKET_RETAINED_RESOURCES_REQUIRED")
        owner, engine, methods = _economic_actor(economic, source=self)
        repository = owner.repository
        snapshot = repository.read(RiskBook.PAPER)
        if snapshot is None:
            raise NativePaperFinancialUnavailableError("PAPER_MARKET_ROOT_REQUIRED")
        read_source = await repository.capture_source_async(snapshot.stamp, deadline_ns=deadline)
        _market_pending_permission(self, pending)
        _economic_bound(self)
        _economic_actor(economic, source=self)
        _runtime, _metadata, _storage, _clock, _wait, _pins, _publisher, configured = (
            _runtime_capture(repository)
        )
        view = configured.capture()
        if view.activation is None or view.publication_id is None:
            raise NativePaperFinancialUnavailableError("PAPER_MARKET_CURRENT_ACTIVE_REQUIRED")
        # Whole-Store replay precedes the venue's actual read-time funding cut.
        # Native READ has installed its current checkpoint. Check pending permission
        # across history, then capture the operation's current predecessor.
        phase.history = await _NATIVE_FLAT_HISTORY(_paper(_binding))
        _market_pending_permission(self, pending)
        before = repository._capture_root()
        machine = methods["_snapshot"](economic.records)
        digest, backend, epoch = (
            repository._digest,
            repository._store,
            repository._configuration,
        )
        if pending.route == "FLAT":
            self._check_flat_market_source(read_source, machine)
        elif pending.route == "SETTINGS":
            self._check_settings_market_source(read_source, machine, economic.venue.scope, before)
        for key in origin.keys:
            await origin.funding.refresh(key, deadline_ns=deadline, max_age_ns=origin.max_age_ns)
            _market_pending_permission(self, pending)
        # Admission only: the funding pair is usable now. The operation clock (its funding
        # cut) is taken later by market_operation_clock, at the venue's market read
        # (A2-CLOCK-AT-READ-20261120).
        admission = origin.funding.capture(max_age_ns=origin.max_age_ns)
        origin.funding.validate(admission, max_age_ns=origin.max_age_ns)
        await resources.enter_async_context(economic.venue._lock)
        _market_pending_issued(self, pending)
        return _MarketOperation(
            weakref.ref(self),
            economic,
            caller,
            economic.records,
            engine,
            economic.prices,
            before,
            digest,
            machine,
            backend,
            configured,
            epoch,
            read_source,
            deadline,
            pending,
            phase,
        )

    async def _run_market(self, pending: _MarketPending, ready: asyncio.Event) -> _EconomicOutcome:
        await ready.wait()
        _market_pending_issued(self, pending)
        outcome = _EconomicOutcome()
        paper = pending.binding.owners.binding.paper()
        if paper is None:
            outcome.error = NativePaperFinancialUnavailableError("PAPER_MARKET_STORE_RETIRED")
            return outcome
        operation = None
        try:
            origin = _CHECK_SOURCE(self)
            remaining = pending.deadline_ns - origin.clock.monotonic_ns()
            if remaining <= 0:
                raise NativePaperFinancialUnavailableError("PAPER_MARKET_HORIZON_REQUIRED")
            _market_pending_current(self, pending)
            resources = pending.phase.resources
            if resources is None:
                raise NativePaperFinancialUnavailableError(
                    "PAPER_MARKET_RETAINED_RESOURCES_REQUIRED"
                )
            repository = pending.binding.owners.repository
            await resources.enter_async_context(repository.admission(RiskBook.PAPER))
            _market_pending_current(self, pending)
            operation = await self._new_market_operation(pending)
            _market_pending_issued(self, pending)
            task = pending.phase.task
            if task is None:
                raise NativePaperFinancialUnavailableError("PAPER_MARKET_RETAINED_TASK_REQUIRED")
            pending.binding.operations[task] = operation
            pending.binding.issued[id(operation)] = operation, ()
            _market_current(self, operation)
            outcome.value = await operation.binding.venue.refresh()
            await paper.owner.run(lambda writer: _economic_barrier(paper, writer))
            operation.phase.reaped = True
            if not operation.phase.installed:
                raise NativePaperFinancialUnavailableError("PAPER_MARKET_FULL_INSTALL_DEBT")
            await resources.aclose()
            operation.phase.resources = None
            await self._complete_primary_observed(operation, outcome.value)
        except (Exception, asyncio.CancelledError, SystemExit, KeyboardInterrupt) as error:  # noqa: BLE001 -- Retain original outcome through actual physical cleanup.
            outcome.error = error
        finally:
            try:
                _market_pending_issued(self, pending)
                await self._retire_market(pending, operation, paper)
            except (Exception, asyncio.CancelledError, SystemExit, KeyboardInterrupt) as error:  # noqa: BLE001 -- Cleanup failure remains retained physical debt.
                pending.binding.failures.append(error)
                if outcome.error is None:
                    outcome.error = error
        return outcome

    async def _retire_market(
        self,
        pending: _MarketPending,
        operation: _MarketOperation | None,
        paper: PaperRepository,
    ) -> None:
        _market_pending_issued(self, pending)
        await paper.owner.run(lambda writer: _economic_barrier(paper, writer))
        _market_pending_issued(self, pending)
        pending.phase.reaped = True
        if operation is not None:
            _market_issued(self, paper, operation)
            if (
                PaperRepository.economic_full_pending(paper, operation)
                and not operation.phase.installed
            ):
                raise NativePaperFinancialUnavailableError("PAPER_MARKET_FULL_INSTALL_DEBT")
            PaperRepository.retire_economic_operation(paper, operation)
        if pending.phase.resources is not None:
            await pending.phase.resources.aclose()
            _market_pending_issued(self, pending)
            pending.phase.resources = None
        task = pending.phase.task
        if operation is not None:
            if task is not None:
                pending.binding.operations.pop(task, None)
            self._retire_primary_completion(operation)
            pending.binding.issued.pop(id(operation), None)
        if task is not None:
            pending.binding.market_pending.pop(task, None)

    def setting_operation_clock(self, venue: PaperVenue) -> PaperOperationClock | None:
        """The read-time funding/clock pair for every actual economic write.

        The existing method name remains the venue's call ABI. PRIMARY and
        PROTECTION use the same pair as SYSTEM, after the awaited Store load.
        Durable duplicates return before this reader and need no new observation.
        """
        operation = _economic_operation_current(self, venue)
        origin = _CHECK_SOURCE(self)
        if operation.phase.funding is not None or operation.phase.clock is not None:
            raise NativePaperFinancialUnavailableError(
                "PAPER_ECONOMIC_ORIGINAL_FUNDING_CUT_REQUIRED"
            )
        # Pair the actual funding cut with the synchronous venue market read, after
        # the awaited operation lookup and Store load, as for MARKET refresh.
        cut = origin.funding.capture(max_age_ns=origin.max_age_ns)
        origin.funding.validate(cut, max_age_ns=origin.max_age_ns)
        operation.phase.funding = cut
        return PaperOperationClock(cut.utc_ns, cut.mono_ns)

    async def submit_protection(
        self,
        venue: PaperVenue,
        token: DispatchToken,
        request: AlgoRequest | OrderRequest | CancelRequest,
        *,
        deadline_ns: int,
    ) -> object:
        if paper_entry_cancel.in_stage(self, token, request):
            return await paper_entry_cancel.submit_economic(
                self, venue, token, request, deadline_ns=deadline_ns
            )
        return await _protection_operation("submit_protection")(
            self, venue, token, request, deadline_ns=deadline_ns
        )

    def protection_in_task(
        self,
        venue: PaperVenue,
        token: DispatchToken,
        request: AlgoRequest | OrderRequest | CancelRequest,
        deadline_ns: int,
    ) -> bool:
        if paper_entry_cancel.in_operation(self, venue, token, request, deadline_ns):
            return True
        return cast(
            "bool",
            _protection_operation("protection_in_task")(self, venue, token, request, deadline_ns),
        )

    def require_protection_envelope(
        self,
        venue: PaperVenue,
        token: DispatchToken,
        request: AlgoRequest | OrderRequest | CancelRequest,
        deadline_ns: int,
    ) -> None:
        if paper_entry_cancel.in_operation(self, venue, token, request, deadline_ns):
            return
        _protection_operation("require_protection_envelope")(
            self, venue, token, request, deadline_ns
        )

    def protection_algo_data(
        self, venue: PaperVenue, token: DispatchToken, request: AlgoRequest, deadline_ns: int
    ) -> AlgoRequest:
        return cast(
            "AlgoRequest",
            _protection_operation("protection_algo_data")(self, venue, token, request, deadline_ns),
        )

    def protection_order_data(
        self, venue: PaperVenue, token: DispatchToken, request: OrderRequest, deadline_ns: int
    ) -> OrderRequest:
        return cast(
            "OrderRequest",
            _protection_operation("protection_order_data")(
                self, venue, token, request, deadline_ns
            ),
        )

    def require_protection_checkpoint(
        self, captured: object, writer: WriterConnection
    ) -> dict[str, Any]:
        return cast(
            "dict[str, Any]",
            _protection_operation("require_protection_checkpoint")(self, captured, writer),
        )

    def protection_checkpoint_delivery(
        self, captured: object, writer: WriterConnection
    ) -> ProtectionCheckpointDeliveryData | None:
        return cast(
            "ProtectionCheckpointDeliveryData | None",
            _protection_operation("checkpoint_delivery")(self, captured, writer),
        )

    def protection_checkpoint_read_deadline(
        self, captured: object, writer: WriterConnection
    ) -> int:
        return cast(
            "int", _protection_operation("checkpoint_read_deadline")(self, captured, writer)
        )

    def protection_stage_for(self, actor: object, *, cleanup: bool = False) -> object:
        return _protection_operation("protection_stage")(actor, cleanup=cleanup)

    async def checkpoint_protection_for(self, actor: object, desk: object, trade_id: str) -> None:
        await _protection_operation("checkpoint_protection")(actor, desk, trade_id)

    def protection_outcome_payload(self, actor: object, proof: object, *, deadline_ns: int) -> str:
        return cast(
            "str", _protection_operation("outcome_payload")(actor, proof, deadline_ns=deadline_ns)
        )

    def protection_cover_kind(self) -> type[object]:
        return cast("type[object]", _protection_operation("protection_cover_kind")())

    def construct_protection(
        self, runtime: NativePaperRuntime, clock_bundle: object, market: object
    ) -> object:
        return _protection_operation("construct_protection")(self, runtime, clock_bundle, market)

    def require_protection_producer(self, runtime: NativePaperRuntime, producer: object) -> object:
        return _protection_operation("require_protection")(self, runtime, producer)

    def capture_economic_clock(self, venue: PaperVenue, clock: PaperOperationClock) -> None:
        operation = _economic_operation_current(self, venue)
        if type(clock) is not PaperOperationClock or operation.phase.clock is not None:
            raise NativePaperFinancialUnavailableError(
                "PAPER_ECONOMIC_ONCE_OPERATION_CLOCK_REQUIRED"
            )
        if operation.setting is not None:
            held = _setting_parent(operation)
            approval = None if held.answer is None else held.answer.approval
        else:
            known = cast("DecisionReceipt", operation.receipt)
            approval = known.answer.approval
        if (
            approval is None
            or (
                operation.protection is None
                and operation.entry_cancel is None
                and clock.now_utc_ns() >= approval.valid_until_utc_ns
            )
            or clock.monotonic_ns() >= operation.deadline_ns
        ):
            raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_ORIGINAL_APPROVAL_EXPIRED")
        operation.phase.clock = clock

    def context(self, key: DispatchKey) -> PaperIntentContext:
        _origin, _binding = _economic_bound(self)
        economic: _EconomicBinding | None = _protection_operation("select_economic")(self)
        if economic is None:
            raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_ENTRY_NOT_BOUND")
        operation = _economic_operation_current(self, economic.venue)
        record = cast("DispatchRecord", operation.record)
        if operation.setting is not None:
            held = _setting_parent(operation)
            approval = None if held.answer is None else held.answer.approval
            if (
                approval is None
                or approval.provenance is None
                or type(key) is not DispatchKey
                or key != record.key
            ):
                raise NativePaperFinancialUnavailableError(
                    "PAPER_SETTING_ORIGINAL_PROVENANCE_REQUIRED"
                )
            return PaperIntentContext(
                dispatch_key=key,
                origin=record.origin.value,
                limit_set_hash=approval.limit_set_hash,
                verdict_id=approval.verdict_hash,
                reservation_id=None,
                strategy_version_id=held.intent.strategy_version_id,
                decision_id=held.intent.decision_id,
            )
        known = cast("DecisionReceipt", operation.receipt)
        original_intent = known.request.intent
        if type(original_intent) is not TradeIntent:
            raise NativePaperFinancialUnavailableError(
                "PAPER_ECONOMIC_ORIGINAL_PROVENANCE_REQUIRED"
            )
        if type(key) is not DispatchKey or key != record.key:
            raise NativePaperFinancialUnavailableError(
                "PAPER_ECONOMIC_EXACT_APPROVED_DISPATCH_REQUIRED"
            )
        approval = known.answer.approval
        if approval is None or approval.provenance is None:
            raise NativePaperFinancialUnavailableError(
                "PAPER_ECONOMIC_ORIGINAL_PROVENANCE_REQUIRED"
            )
        return PaperIntentContext(
            dispatch_key=key,
            origin=record.origin.value,
            limit_set_hash=approval.limit_set_hash,
            verdict_id=approval.verdict_hash,
            reservation_id=approval.reservation_id if operation.protection is None else None,
            strategy_version_id=original_intent.strategy_version_id,
            decision_id=original_intent.decision_id,
        )

    def _economic_contract_price(self, key: InstrumentKey) -> PaperContractPrint | None:
        _origin, _binding = _economic_bound(self)
        economic: _EconomicBinding | None = _protection_operation("select_economic")(self)
        if economic is None:
            return None
        _physical_operation_current(self, economic.venue)
        methods = _economic_prices(economic)
        return cast("PaperContractPrint | None", methods["latest"](economic.prices, key))

    def check_economic_operation(
        self, paper: PaperRepository, venue: PaperVenue, operation: object, writer: WriterConnection
    ) -> None:
        actual = _economic_issued(self, paper, operation)
        if (
            actual.binding.venue is not venue
            or writer.transaction_active
            or not paper.owner.audit_connection_is_owned(writer)
        ):
            raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_ORIGINAL_WORKER_REQUIRED")
        _economic_worker_current(self, actual, writer)

    def economic_predecessor(
        self, paper: PaperRepository, operation: object, writer: WriterConnection
    ) -> tuple[object, str, object, object]:
        actual = _economic_issued(self, paper, operation)
        self.check_economic_operation(paper, actual.binding.venue, actual, writer)
        if actual.phase.physical is not None:
            raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_ALREADY_PHYSICAL")
        return actual.before, actual.previous_digest, actual.backend, actual.machine_before

    async def economic_operation(self, venue: PaperVenue, identity: str) -> PaperSaved | None:
        operation = _physical_operation_current(self, venue)
        _origin, binding = _economic_bound(self)
        paper = _paper(binding)
        result = await PaperRepository.native_economic_operation(paper, venue, identity, operation)
        _physical_operation_current(self, venue)
        return result

    def check_economic_retirement(self, paper: PaperRepository, operation: object) -> None:
        actual = _economic_issued(self, paper, operation)
        phase = actual.phase
        if (
            not phase.reaped
            or (phase.physical is not None and not phase.installed)
            or phase.task is not asyncio.current_task()
        ):
            raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_UNREAPED_PHYSICAL_DEBT")

    def account_economic_commit(
        self,
        paper: PaperRepository,
        operation: object,
        receipt: object,
        writer: WriterConnection,
    ) -> None:
        """Account and install original committed truth without renewed observer permission."""
        actual = _economic_issued(self, paper, operation)
        if writer.transaction_active or not paper.owner.audit_connection_is_owned(writer):
            raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_POSTFULL_WRITER_REQUIRED")
        # Original Store verifier authenticates the actual receipt BEFORE members.
        values = PaperRepository.verify_economic_commit(paper, receipt)
        if (
            values[0] is not actual.before
            or values[1] != actual.previous_digest
            or values[-2] is not writer
            or values[-1] is not actual.backend
            or (actual.phase.physical is not None and actual.phase.physical is not receipt)
        ):
            raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_PHYSICAL_OPERATION_CHANGED")
        actual.phase.physical = receipt
        repository = actual.binding.owners.repository
        repository._account_economic_physical(receipt)
        if type(receipt) is not _NativeEconomicCommit:
            raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_ACTUAL_COMMIT_REQUIRED")
        venue = actual.binding.venue
        # This is the original Venue installation on the same actual Writer.
        # Its captured operation clock is DATA, not a new freshness grant.
        _economic_venue_binding(self, venue, allow_closed=True)
        PaperVenue._install(venue, receipt.full.saved)
        if venue._saved is not receipt.full.saved:
            raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_ORIGINAL_INSTALL_REQUIRED")
        actual.phase.installed = True

    def economic_install_clock(
        self, venue: PaperVenue, saved: PaperSaved
    ) -> PaperOperationClock | None:
        origin = _CHECK_SOURCE(self, allow_closed=True)
        if len(origin.bound) != 1:
            return None
        binding = origin.bound[0]
        if not _protection_operation("economic_bindings")(self):
            return None
        economic: _EconomicBinding | None = _protection_operation("select_economic")(
            self, saved=saved
        )
        if economic is None or venue is not economic.venue:
            raise NativePaperFinancialUnavailableError(
                "PAPER_ECONOMIC_ORIGINAL_INSTALL_VENUE_REQUIRED"
            )
        found = tuple(
            operation
            for operation, _witness in economic.issued.values()
            if operation.phase.physical is not None
            and type(operation.phase.physical) is _NativeEconomicCommit
            and operation.phase.physical.full.saved is saved
        )
        if len(found) != 1:
            raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_ISSUED_INSTALL_REQUIRED")
        actual = _economic_issued(self, _paper(binding), found[0])
        if type(actual.phase.clock) is not PaperOperationClock:
            raise NativePaperFinancialUnavailableError(
                "PAPER_ECONOMIC_ORIGINAL_OPERATION_CLOCK_REQUIRED"
            )
        return actual.phase.clock

    def economic_installed(self, venue: PaperVenue, saved: PaperSaved) -> None:
        origin = _CHECK_SOURCE(self, allow_closed=True)
        if len(origin.bound) != 1:
            raise NativePaperFinancialUnavailableError(
                "PAPER_ECONOMIC_INSTALLED_OPERATION_REQUIRED"
            )
        binding = origin.bound[0]
        economic: _EconomicBinding | None = _protection_operation("select_economic")(
            self, saved=saved
        )
        if economic is None:
            raise NativePaperFinancialUnavailableError(
                "PAPER_ECONOMIC_INSTALLED_OPERATION_REQUIRED"
            )
        task = asyncio.current_task()
        actual = None if task is None else economic.operations.get(task)
        if type(actual) not in {_EconomicOperation, _MarketOperation}:
            raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_INSTALLED_TASK_REQUIRED")
        actual = _economic_issued(self, _paper(binding), actual)
        if (
            venue is not economic.venue
            or not actual.phase.installed
            or venue._saved is not saved
            or type(actual.phase.physical) is not _NativeEconomicCommit
            or actual.phase.physical.full.saved is not saved
        ):
            raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_PHYSICAL_INSTALL_DEBT")

    async def submit_economic(  # noqa: C901, PLR0912, PLR0915 -- Keep original caller/cut/lock transfer within one retained operation.
        self, venue: PaperVenue, token: DispatchToken, request: OrderRequest, *, deadline_ns: int
    ) -> VenueResult[VenueOrder]:
        origin, binding = _economic_bound(self)
        economic = binding.economic
        if (
            economic is None
            or economic.venue is not venue
            or economic.operations
            or economic.issued
            or economic.failures
            or economic.setting_results
            or type(token) is not DispatchToken
            or type(request) is not OrderRequest
            or type(deadline_ns) is not int
            or token.key != request.dispatch_key
            or token.key.purpose is not DispatchPurpose.PRIMARY
        ):
            raise NativePaperFinancialUnavailableError(
                "PAPER_ECONOMIC_ACTUAL_PRIMARY_CALL_REQUIRED"
            )
        owner, engine, methods = _economic_actor(economic, source=self)
        caller, actor_lease = methods["_task"](economic.records, owner, engine)
        if actor_lease.recovery:
            raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_RECOVERY_CANNOT_SEND")
        repository = owner.repository
        machine = methods["_snapshot"](economic.records)
        if _setting_unconfirmed(machine, request.key):
            raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_SETTING_OUTCOME_UNCONFIRMED")
        body = dict(machine.dispatches).get(token.key)
        if body is None or dict(machine.dispatch_states).get(token.key) != "SENT":
            raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_ACTUAL_TX2_REQUIRED")
        record = DispatchRecord.from_body(loads_strict(body.encode("ascii")))
        if (record.key, canonical_bytes(record.body())) not in actor_lease.entries:
            raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_ORIGINAL_TX1_TASK_REQUIRED")
        row = engine._row(WriteOperation.ORDER_NEW, record.scope.segment)
        command = _dispatch_bind(
            WriteOperation.ORDER_NEW, row, request, record, venue, engine._boot_id
        )
        if command != request:
            raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_ORIGINAL_COMMAND_CHANGED")
        _cutoff, latest_sign = send_window(record, engine.bounds)
        # Capture the caller's actual original bound once, before any admission await.
        deadline = min(deadline_ns, latest_sign)
        read_deadline = min(deadline, origin.clock.monotonic_ns() + origin.read_wait_ns)
        if origin.clock.monotonic_ns() >= read_deadline:
            raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_ORIGINAL_HORIZON_EXPIRED")
        resources = AsyncExitStack()
        transferred = False
        try:
            await resources.enter_async_context(repository.admission(RiskBook.PAPER))
            current_caller, current_lease = methods["_task"](economic.records, owner, engine)
            if current_caller is not caller or current_lease is not actor_lease:
                raise NativePaperFinancialUnavailableError(
                    "PAPER_ECONOMIC_CALLER_CHANGED_BEFORE_READ"
                )
            snapshot = repository.read(RiskBook.PAPER)
            if snapshot is None:
                raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_FINANCIAL_ROOT_REQUIRED")
            read_source = await repository.capture_source_async(
                snapshot.stamp, deadline_ns=read_deadline
            )
            _runtime, _metadata, _storage, _clock, _wait, _pins, _publisher, configured = (
                _runtime_capture(repository)
            )
            # Original READ installed the actual same-caller configuration association.
            view = configured.capture()
            if view.activation is None or view.publication_id is None:
                raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_CURRENT_ACTIVE_REQUIRED")
            before = repository._capture_root()
            machine = methods["_snapshot"](economic.records)
            if _setting_unconfirmed(machine, request.key):
                raise NativePaperFinancialUnavailableError(
                    "PAPER_ECONOMIC_SETTING_OUTCOME_UNCONFIRMED"
                )
            if (
                dict(machine.dispatches).get(record.key) != body
                or dict(machine.dispatch_states).get(record.key) != "SENT"
            ):
                raise NativePaperFinancialUnavailableError(
                    "PAPER_ECONOMIC_SENT_CHANGED_DURING_READ"
                )
            known = _economic_known(before, record)
            current_caller, current_lease = methods["_task"](economic.records, owner, engine)
            if current_caller is not caller or current_lease is not actor_lease:
                raise NativePaperFinancialUnavailableError(
                    "PAPER_ECONOMIC_CALLER_CHANGED_AFTER_READ"
                )
            for key in origin.keys:
                await origin.funding.refresh(
                    key,
                    deadline_ns=read_deadline,
                    max_age_ns=origin.max_age_ns,
                )
            await resources.enter_async_context(venue._lock)
            phase = _EconomicPhase(resources=resources)
            operation = _EconomicOperation(
                weakref.ref(self),
                economic,
                caller,
                actor_lease,
                economic.records,
                engine,
                economic.prices,
                before,
                repository._digest,
                machine,
                repository._store,
                configured,
                repository._configuration,
                record,
                request,
                canonical_bytes(request.model_dump(mode="json")),
                token,
                known,
                "",  # receipt_fingerprint: inert field kept for the protection Source.
                read_source,
                deadline,
                phase,
            )
            ready = asyncio.Event()
            task = binding.loop.create_task(self._run_economic(operation, ready))
            phase.task = task
            economic.operations[task] = operation
            economic.issued[id(operation)] = operation, ()
            transferred = True
            ready.set()
            try:
                outcome = await asyncio.shield(task)
            except BaseException:
                # This revokes permission only. The actual worker/resources remain retained.
                phase.revoked = True
                raise
            if outcome.error is not None:
                raise outcome.error
            if type(outcome.value) is not VenueResult:
                raise NativePaperFinancialUnavailableError(
                    "PAPER_ECONOMIC_ORIGINAL_VENUE_RESULT_REQUIRED"
                )
            return cast("VenueResult[VenueOrder]", outcome.value)
        finally:
            if not transferred:
                await resources.aclose()

    async def submit_setting(  # noqa: C901, PLR0912, PLR0915 -- Keep original caller/cut/lock transfer within one retained operation.
        self, venue: PaperVenue, token: DispatchToken, request: SettingRequest, *, deadline_ns: int
    ) -> VenueResult[VenueConfig]:
        origin, binding = _economic_bound(self)
        economic = binding.economic
        if (
            economic is None
            or economic.venue is not venue
            or economic.operations
            or economic.issued
            or economic.failures
            or type(token) is not DispatchToken
            or type(request) is not SettingRequest
            or type(deadline_ns) is not int
            or token.key != request.dispatch_key
            or token.key.purpose is not DispatchPurpose.SETTING_LEVERAGE
        ):
            raise NativePaperFinancialUnavailableError("PAPER_SETTING_ACTUAL_SYSTEM_CALL_REQUIRED")
        owner, engine, methods = _economic_actor(economic, source=self)
        caller, actor_lease = methods["_task"](economic.records, owner, engine)
        if actor_lease.recovery or not actor_lease.system:
            raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_RECOVERY_CANNOT_SEND")
        stage = methods["_system_stage"](economic.records, owner, caller)
        repository = owner.repository
        machine = methods["_snapshot"](economic.records)
        body = dict(machine.dispatches).get(token.key)
        if body is None or dict(machine.dispatch_states).get(token.key) != "SENT":
            raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_ACTUAL_TX2_REQUIRED")
        record = DispatchRecord.from_body(loads_strict(body.encode("ascii")))
        if (record.key, canonical_bytes(record.body())) not in actor_lease.entries:
            raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_ORIGINAL_TX1_TASK_REQUIRED")
        row = engine._row(WriteOperation.LEVERAGE, record.scope.segment)
        command = _dispatch_bind(
            WriteOperation.LEVERAGE, row, request, record, venue, engine._boot_id
        )
        if command != request:
            raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_ORIGINAL_COMMAND_CHANGED")
        _cutoff, latest_sign = send_window(record, engine.bounds)
        # Capture the caller's actual original bound once, before any admission await.
        deadline = min(deadline_ns, latest_sign)
        read_deadline = min(deadline, origin.clock.monotonic_ns() + origin.read_wait_ns)
        if origin.clock.monotonic_ns() >= read_deadline:
            raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_ORIGINAL_HORIZON_EXPIRED")
        resources = AsyncExitStack()
        transferred = False
        try:
            await resources.enter_async_context(repository.admission(RiskBook.PAPER))
            current_caller, current_lease = methods["_task"](economic.records, owner, engine)
            if current_caller is not caller or current_lease is not actor_lease:
                raise NativePaperFinancialUnavailableError(
                    "PAPER_ECONOMIC_CALLER_CHANGED_BEFORE_READ"
                )
            snapshot = repository.read(RiskBook.PAPER)
            if snapshot is None:
                raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_FINANCIAL_ROOT_REQUIRED")
            read_source = await repository.capture_source_async(
                snapshot.stamp, deadline_ns=read_deadline
            )
            _runtime, _metadata, _storage, _clock, _wait, _pins, _publisher, configured = (
                _runtime_capture(repository)
            )
            # Original READ installed the actual same-caller configuration association.
            view = configured.capture()
            if view.activation is None or view.publication_id is None:
                raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_CURRENT_ACTIVE_REQUIRED")
            before = repository._capture_root()
            machine = methods["_snapshot"](economic.records)
            if (
                dict(machine.dispatches).get(record.key) != body
                or dict(machine.dispatch_states).get(record.key) != "SENT"
            ):
                raise NativePaperFinancialUnavailableError(
                    "PAPER_ECONOMIC_SENT_CHANGED_DURING_READ"
                )
            known = stage.inputs.held
            current_caller, current_lease = methods["_task"](economic.records, owner, engine)
            if current_caller is not caller or current_lease is not actor_lease:
                raise NativePaperFinancialUnavailableError(
                    "PAPER_ECONOMIC_CALLER_CHANGED_AFTER_READ"
                )
            for key in origin.keys:
                await origin.funding.refresh(
                    key,
                    deadline_ns=read_deadline,
                    max_age_ns=origin.max_age_ns,
                )
            await resources.enter_async_context(venue._lock)
            phase = _EconomicPhase(resources=resources)
            operation = _EconomicOperation(
                weakref.ref(self),
                economic,
                caller,
                actor_lease,
                economic.records,
                engine,
                economic.prices,
                before,
                repository._digest,
                machine,
                repository._store,
                configured,
                repository._configuration,
                record,
                request,
                canonical_bytes(request.model_dump(mode="json")),
                token,
                known,
                "",  # receipt_fingerprint: inert field kept for the protection Source.
                read_source,
                deadline,
                phase,
                setting=stage,
            )
            ready = asyncio.Event()
            task = binding.loop.create_task(self._run_economic(operation, ready))
            phase.task = task
            economic.operations[task] = operation
            economic.issued[id(operation)] = operation, ()
            transferred = True
            ready.set()
            try:
                outcome = await asyncio.shield(task)
            except BaseException:
                # This revokes permission only. The actual worker/resources remain retained.
                phase.revoked = True
                raise
            if outcome.error is not None:
                raise outcome.error
            if type(outcome.value) is not VenueResult:
                raise NativePaperFinancialUnavailableError(
                    "PAPER_ECONOMIC_ORIGINAL_VENUE_RESULT_REQUIRED"
                )
            return cast("VenueResult[VenueConfig]", outcome.value)
        finally:
            if not transferred:
                await resources.aclose()

    def _primary_completion(
        self, operation: _EconomicOperation | _MarketOperation
    ) -> _PrimaryCompletion:
        """Issue only after original FULL/install/barrier, never from a result DTO."""
        origin = _CHECK_SOURCE(self, allow_closed=True)
        paper = _paper(origin.bound[0])
        actual = self._delivery_operation(paper, operation)
        physical = actual.phase.physical
        if (
            (
                isinstance(actual, _EconomicOperation)
                and (actual.setting is not None or actual.protection is not None)
            )
            or actual.phase.task is not asyncio.current_task()
            or not actual.phase.reaped
            or not actual.phase.installed
            or type(physical) is not _NativeEconomicCommit
            or actual.phase.primary is not None
        ):
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_ACTUAL_REAPED_FULL_REQUIRED")
        PaperRepository.verify_economic_commit(paper, physical)
        _economic_venue_binding(self, actual.binding.venue, allow_closed=True)
        iterator = actual.binding.venue.events()
        if type(iterator) is not AsyncGeneratorType:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_ORIGINAL_GENERATOR_REQUIRED")
        runtime = origin.bound[0].runtime()
        if runtime is None:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_RUNTIME_RETIRED")
        # A finite bookkeeping observation, never a new/renewed send window.
        runtime.require_current_metadata()
        deadline = (
            actual.deadline_ns
            if isinstance(actual, _MarketOperation) or actual.entry_cancel is not None
            else origin.clock.monotonic_ns()
            + min(origin.read_wait_ns, runtime._report_wait * NS_PER_MS)
        )
        progress = _PrimaryProgress()
        completed = _PrimaryCompletion(
            actual, physical, physical.full.saved, iterator, deadline, progress
        )
        actual.phase.primary = completed
        actual.binding.primary_results[id(actual)] = completed
        return completed

    def _check_primary_completion(self, value: object) -> _PrimaryCompletion:
        if type(value) is not _PrimaryCompletion:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_UNISSUED_COMPLETION")
        if (
            value.operation.phase.primary is not value
            or value.operation.binding.primary_results.get(id(value.operation)) is not value
        ):
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_COMPLETION_CHANGED")
        origin = _CHECK_SOURCE(self, allow_closed=True)
        paper = _paper(origin.bound[0])
        self._delivery_operation(paper, value.operation)
        if value.saved is not value.physical.full.saved:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_COMPLETION_SAVED_CHANGED")
        return value

    def _delivery_operation(
        self, paper: PaperRepository, operation: object
    ) -> _EconomicOperation | _MarketOperation:
        if isinstance(operation, _MarketOperation):
            return _market_issued(self, paper, operation)
        return _economic_issued(self, paper, operation)

    def bind_protection_delivery(self, captured: object, borrower: asyncio.Task[object]) -> None:
        if not isinstance(captured, _ProtectionDelivery):
            raise NativePaperFinancialUnavailableError("PAPER_PROTECTION_DELIVERY_REQUIRED")
        received = self._check_primary_reception(captured.reception)
        if (
            received.completion.progress.delivery is not captured
            or asyncio.current_task() is not received.completion.operation.phase.task
            or captured.borrower is not None
            or not captured.active
        ):
            raise NativePaperFinancialUnavailableError("PAPER_PROTECTION_SINGLE_BORROWER_REQUIRED")
        captured.borrower = borrower

    def protection_delivery_lent(self, captured: object) -> bool:
        if not isinstance(captured, _ProtectionDelivery):
            return False
        completed = captured.reception.completion
        task = completed.operation.phase.task
        return (
            captured.active
            and completed.progress.delivery is captured
            and completed.progress.pending is captured.reception
            and captured.borrower is not None
            and not captured.borrower.done()
            and task is not None
            and not task.done()
        )

    def check_protection_delivery(
        self, captured: object, writer: WriterConnection
    ) -> ProtectionCheckpointDeliveryData:
        from trader.store.repos.paper_protection import ProtectionCheckpointDeliveryData  # noqa: PLC0415 -- Store DATA completes before delivery.

        self.require_protection_delivery_current(captured)
        captured = cast("_ProtectionDelivery", captured)
        received = self._check_primary_reception(captured.reception)
        completed = received.completion
        operation = completed.operation
        origin = _CHECK_SOURCE(self)
        paper = _paper(origin.bound[0])
        self.check_primary_delivery(paper, operation.binding.venue, operation, writer)
        if (
            operation.phase.revoked
            or origin.clock.monotonic_ns() >= captured.deadline_ns
            or not isinstance(received.event, (OrderEvent, AlgoEvent))
        ):
            raise NativePaperFinancialUnavailableError(
                "PAPER_PROTECTION_DELIVERY_HORIZON_OR_OWNER_CHANGED"
            )
        return ProtectionCheckpointDeliveryData(
            captured,
            operation.binding.venue.scope,
            received.saved,
            received.ordinal,
            received.evidence_json,
            captured.deadline_ns,
        )

    def require_protection_delivery_current(self, captured: object) -> None:
        if not isinstance(captured, _ProtectionDelivery) or not self.protection_delivery_lent(
            captured
        ):
            raise NativePaperFinancialUnavailableError("PAPER_PROTECTION_LENT_DELIVERY_REQUIRED")
        self._check_primary_reception(captured.reception)
        self._delivery_permission(captured.reception.completion)

    def _delivery_permission(self, completed: _PrimaryCompletion) -> None:
        operation = completed.operation
        if (
            operation.phase.revoked
            or operation.caller.done()
            or operation.caller.cancelling()
            or _CHECK_SOURCE(self).clock.monotonic_ns() >= completed.deadline_ns
        ):
            raise NativePaperFinancialUnavailableError("PAPER_DELIVERY_REVOKED_OR_EXPIRED")

    def primary_delivery_owner(
        self, paper: PaperRepository, venue: object, *, caller: bool
    ) -> tuple[_EconomicOperation | _MarketOperation, object]:
        origin = _CHECK_SOURCE(self, allow_closed=True)
        if len(origin.bound) != 1 or _paper(origin.bound[0]) is not paper:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_ACTUAL_STORE_REQUIRED")
        economic = origin.bound[0].economic
        task = asyncio.current_task() if caller else None
        actual = None if economic is None or task is None else economic.operations.get(task)
        if (
            not isinstance(actual, (_EconomicOperation, _MarketOperation))
            or actual.binding.venue is not venue
        ):
            raise NativePaperFinancialUnavailableError(
                "PAPER_PRIMARY_RETAINED_DELIVERY_TASK_REQUIRED"
            )
        self._check_primary_completion(actual.phase.primary)
        _economic_venue_binding(self, actual.binding.venue, allow_closed=True)
        return actual, actual.binding.venue.scope

    def check_primary_delivery(
        self,
        paper: PaperRepository,
        venue: object,
        operation: object,
        writer: WriterConnection,
    ) -> None:
        actual = self._delivery_operation(paper, operation)
        completed = self._check_primary_completion(actual.phase.primary)
        if (
            actual.binding.venue is not venue
            or completed.operation is not actual
            or actual.phase.task is None
            or actual.phase.task.done()
            or not actual.phase.reaped
            or not actual.phase.installed
            or writer.transaction_active
            or not paper.owner.audit_connection_is_owned(writer)
        ):
            raise NativePaperFinancialUnavailableError(
                "PAPER_PRIMARY_ORIGINAL_DELIVERY_OWNER_REQUIRED"
            )
        _economic_venue_binding(self, actual.binding.venue, allow_closed=True)

    async def primary_event_window(self, venue: PaperVenue) -> object:
        origin = _CHECK_SOURCE(self, allow_closed=True)
        paper = _paper(origin.bound[0])
        operation, _scope = self.primary_delivery_owner(paper, venue, caller=True)
        completed = self._check_primary_completion(operation.phase.primary)
        result = await PaperRepository._native_event_window(paper, venue)
        _CHECK_SOURCE(self, allow_closed=True)
        self.primary_delivery_owner(paper, venue, caller=True)
        result = PaperRepository._check_native_event_window(paper, result, operation)
        completed.progress.window = result
        return result

    def primary_event_window_parts(
        self, venue: PaperVenue, window: object
    ) -> tuple[tuple[int, int] | None, tuple[PaperSaved, ...]]:
        origin = _CHECK_SOURCE(self, allow_closed=True)
        paper = _paper(origin.bound[0])
        operation, _scope = self.primary_delivery_owner(paper, venue, caller=True)
        completed = self._check_primary_completion(operation.phase.primary)
        result = PaperRepository._check_native_event_window(paper, window, operation)
        if completed.progress.window is not result:
            raise NativePaperFinancialUnavailableError(
                "PAPER_PRIMARY_CURRENT_EVENT_WINDOW_REQUIRED"
            )
        return result.cursor, result.batches

    async def primary_event_cursor(self, venue: PaperVenue) -> tuple[int, int] | None:
        origin = _CHECK_SOURCE(self, allow_closed=True)
        paper = _paper(origin.bound[0])
        operation, _scope = self.primary_delivery_owner(paper, venue, caller=True)
        completed = self._check_primary_completion(operation.phase.primary)
        if completed.progress.pending is not None:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_UNACCOUNTED_EVENT_CANNOT_ACK")
        cursor = await PaperRepository._native_event_cursor(paper, venue)
        _CHECK_SOURCE(self, allow_closed=True)
        self.primary_delivery_owner(paper, venue, caller=True)
        original_cursor, batches = self.primary_event_window_parts(venue, completed.progress.window)
        indices = tuple(
            index
            for index, saved in enumerate(batches)
            if saved.sequence == completed.progress.last_saved_sequence
        )
        initial_revision = 0 if original_cursor is None else original_cursor[1]
        if len(indices) != 1 or cursor != (
            completed.progress.last_saved_sequence,
            initial_revision + indices[0] + 1,
        ):
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_ACTUAL_EVENT_CURSOR_CHANGED")
        return cursor

    def primary_event_received(
        self,
        venue: PaperVenue,
        window: object,
        saved: PaperSaved,
        ordinal: int,
        event: UserEvent,
    ) -> None:
        origin = _CHECK_SOURCE(self, allow_closed=True)
        paper = _paper(origin.bound[0])
        operation, _scope = self.primary_delivery_owner(paper, venue, caller=True)
        completed = self._check_primary_completion(operation.phase.primary)
        _cursor, batches = self.primary_event_window_parts(venue, window)
        if (
            type(completed.iterator) is not AsyncGeneratorType
            or not completed.iterator.ag_running
            or completed.progress.pending is not None
            or not any(saved is batch for batch in batches)
            or type(ordinal) is not int
            or not 0 <= ordinal < len(saved.transition.events)
        ):
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_ACTUAL_RECEPTION_REQUIRED")
        delivery = saved.transition.events[ordinal]
        before = loads_strict(TypeAdapter[UserEvent](UserEvent).dump_json(delivery.event))
        received = loads_strict(TypeAdapter[UserEvent](UserEvent).dump_json(event))
        if type(before) is not dict or type(received) is not dict:
            raise NativePaperFinancialUnavailableError(
                "PAPER_PRIMARY_ORIGINAL_EVENT_MODEL_REQUIRED"
            )
        before_stamp, received_stamp = before.pop("stamp"), received.pop("stamp")
        if type(before_stamp) is not dict or type(received_stamp) is not dict:
            raise NativePaperFinancialUnavailableError(
                "PAPER_PRIMARY_ORIGINAL_EVENT_STAMP_REQUIRED"
            )
        if (
            before != received
            or before_stamp["scope"] != received_stamp["scope"]
            or before_stamp["event_time_ms"] != received_stamp["event_time_ms"]
            or before_stamp["transaction_time_ms"] != received_stamp["transaction_time_ms"]
            or event.stamp.received_utc_ns < delivery.due_utc_ns
        ):
            raise NativePaperFinancialUnavailableError(
                "PAPER_PRIMARY_RECEIVED_EVENT_LINEAGE_CHANGED"
            )
        captured = _PrimaryReception(
            completed,
            cast("_NativePaperEventWindow", window),
            saved,
            ordinal,
            event,
            canonical_bytes(loads_strict(TypeAdapter[UserEvent](UserEvent).dump_json(event))),
        )
        completed.progress.received_sequence = saved.sequence
        completed.progress.received_ordinal = ordinal
        completed.progress.pending = captured

    def primary_batch_completed(self, venue: PaperVenue, window: object, saved: PaperSaved) -> None:
        origin = _CHECK_SOURCE(self, allow_closed=True)
        paper = _paper(origin.bound[0])
        operation, _scope = self.primary_delivery_owner(paper, venue, caller=True)
        completed = self._check_primary_completion(operation.phase.primary)
        _cursor, batches = self.primary_event_window_parts(venue, window)
        if (
            type(completed.iterator) is not AsyncGeneratorType
            or not completed.iterator.ag_running
            or not any(saved is batch for batch in batches)
            or completed.progress.pending is not None
            or (
                saved.transition.events
                and (
                    completed.progress.received_sequence != saved.sequence
                    or completed.progress.last_ordinal != len(saved.transition.events) - 1
                )
            )
        ):
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_UNACCOUNTED_BATCH_CANNOT_ACK")
        completed.progress.last_saved_sequence = saved.sequence

    def _check_primary_reception(self, value: object) -> _PrimaryReception:
        if type(value) is not _PrimaryReception:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_UNISSUED_RECEPTION")
        completed = self._check_primary_completion(value.completion)
        if completed.progress.pending is not value:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_CURRENT_RECEPTION_REQUIRED")
        origin = _CHECK_SOURCE(self, allow_closed=True)
        paper = _paper(origin.bound[0])
        PaperRepository._check_native_event_window(paper, value.window, completed.operation)
        return value

    def primary_observation_saved(self, reception: object) -> PaperSaved:
        return self._check_primary_reception(reception).saved

    def primary_observation_capture(
        self, repository: NativePaperRiskRepository, reception: object, *, caller: bool
    ) -> tuple[object, ...]:
        received = self._check_primary_reception(reception)
        completed, event = received.completion, received.event
        operation = completed.operation
        if (
            type(event) is not OrderEvent
            or operation.binding.owners.repository is not repository
            or (caller and asyncio.current_task() is not operation.phase.task)
        ):
            raise NativePaperFinancialUnavailableError(
                "PAPER_PRIMARY_ORIGINAL_OBSERVATION_OWNER_REQUIRED"
            )
        _economic_actor(operation.binding, source=self, worker=True)
        machine = repository.machine_snapshot()
        root = repository._capture_root()
        records = tuple(
            DispatchRecord.from_body(loads_strict(body.encode("ascii")))
            for _key, body in machine.dispatches
        )
        matching = tuple(
            record
            for record in records
            if (
                record.client_id == event.client_id
                and record.instrument == event.key
                and record.scope == event.stamp.scope
                and record.key.purpose is DispatchPurpose.PRIMARY
            )
        )
        if len(matching) != 1:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_UNOWNED_EVENT_RETAINS_CURSOR")
        record = matching[0]
        completed.progress.record_keys.add(record.key)
        old = dict(machine.orders).get(record.key)
        if old is None or dict(machine.dispatch_states).get(record.key) != "SENT":
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_ACTUAL_SENT_ORDER_REQUIRED")
        evidence = OrderEvidence(
            EvidenceSource.STREAM,
            record.scope,
            record.instrument,
            record.family,
            cast("str", record.client_id),
            event.stamp.received_mono_ns,
            event=event,
        )
        previous = TypeAdapter(OrderRecord).validate_json(old, strict=True)
        _changed, effects = apply_evidence(previous, evidence)
        note = loads_strict(note_payload(record.key, evidence))
        if type(note) is not dict:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_ORIGINAL_EVENT_NOTE_REQUIRED")
        body_hash = _primary_delivery_hash(received.saved, received.ordinal)
        duplicate = body_hash in completed.progress.event_hashes
        fills = (
            (event.trade_id,)
            if event.execution_type == "TRADE"
            and event.trade_id is not None
            and event.trade_id not in completed.progress.fill_ids
            and _changed.cumulative_quantity > previous.cumulative_quantity
            else ()
        )
        physical = completed.physical
        publication = cast("PaperRiskPublication", physical.publication)
        payload = {
            "format": "trader.native-paper-primary-observed.v1",
            "economic_publication_id": publication.event_id,
            "economic_event_id": physical.source.economic_event_id,
            "economic_audit_sequence": physical.source.economic_audit_sequence,
            "economic_cut_sha256": publication.value.economic_cut_sha256,
            "transition_event_id": received.saved.event_id,
            "transition_audit_sequence": received.saved.audit_sequence,
            "transition_sha256": sha256(encode_transition(received.saved.transition)).hexdigest(),
            "dispatch_json": canonical_bytes(record.body()).decode("ascii"),
            "saved_sequence": received.saved.sequence,
            "event_ordinal": received.ordinal,
            "event_count": len(received.saved.transition.events),
            "events_sha256": _primary_events_hash(received.saved),
            "previous_observation_id": completed.progress.publication_id,
            "evidence_json": canonical_bytes(note["evidence"]).decode("ascii"),
            "effects_json": canonical_bytes(
                loads_strict(TypeAdapter(tuple[OrderEffect, ...]).dump_json(effects))
            ).decode("ascii"),
            "fill_ids_json": canonical_bytes(fills).decode("ascii"),
            "disposition": "DUPLICATE" if duplicate else "APPLIED",
        }
        if operation.phase.task is None:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_RETAINED_TASK_RETIRED")
        return (
            repository,
            weakref.ref(operation.actor),
            weakref.ref(operation.engine),
            weakref.ref(operation.phase.task),
            completed,
            root,
            machine,
            record,
            evidence,
            completed.deadline_ns,
            received,
            canonical_bytes(payload).decode("ascii"),
        )

    def check_primary_observed_capture(
        self,
        repository: NativePaperRiskRepository,
        reception: object,
        members: tuple[object, ...],
        *,
        caller: bool,
        current: bool,
    ) -> None:
        received = self._check_primary_reception(reception)
        completed = received.completion
        operation = completed.operation
        if type(members) is not tuple or len(members) != len(_PRIMARY_CAPTURE_FIELDS):
            raise NativePaperFinancialUnavailableError(
                "PAPER_PRIMARY_ORIGINAL_CAPTURE_MEMBERS_REQUIRED"
            )
        if any(type(members[index]) is not weakref.ReferenceType for index in (1, 2, 3)):
            raise NativePaperFinancialUnavailableError(
                "PAPER_PRIMARY_ORIGINAL_CAPTURE_BORROWS_REQUIRED"
            )
        actor, engine, task = (cast("Any", members[index])() for index in (1, 2, 3))
        if (
            members[0] is not repository
            or repository is not operation.binding.owners.repository
            or actor is not operation.actor
            or engine is not operation.engine
            or task is not operation.phase.task
            or members[4] is not completed
            or members[10] is not received
            or members[9] != completed.deadline_ns
            or (caller and asyncio.current_task() is not task)
            or (current and _financial_root_changed(repository, members[5]))
            or (current and repository.machine_snapshot() is not members[6])
        ):
            raise NativePaperFinancialUnavailableError(
                "PAPER_PRIMARY_CAPTURE_OWNER_CURRENTNESS_CHANGED"
            )
        _economic_actor(operation.binding, source=self, worker=True)

    def _primary_delivery_query_stage(
        self, completed: _PrimaryCompletion
    ) -> tuple[_PrimaryLifecycle, _RuntimeBinding]:
        """A live delivery owns this read stage; public startup admission stays separate."""
        origin, binding = _bound(self)
        paper = _paper(binding)
        received = self._check_primary_reception(completed.progress.pending)
        operation, _scope = self.primary_delivery_owner(
            paper, completed.operation.binding.venue, caller=True
        )
        runtime, caller = binding.runtime(), asyncio.current_task()
        if (
            received.completion is not completed
            or operation is not completed.operation
            or runtime is None
            or caller is None
            or caller is not operation.phase.task
            or asyncio.get_running_loop() is not binding.loop
            or runtime._clock is not origin.clock
            or type(completed.deadline_ns) is not int
            or origin.clock.monotonic_ns() >= completed.deadline_ns
            or _protection_operation("has_pending")(self)
            or any(
                prior.state not in {"READY", "HELD"}
                or prior.errors
                or prior.revoked
                or _primary_query_busy(prior)
                for prior in _primary_query_lifecycles(binding)
            )
        ):
            raise NativePaperFinancialUnavailableError(
                "PAPER_PRIMARY_DELIVERY_QUERY_OWNER_REQUIRED"
            )
        actor, engine, _methods = _economic_actor(operation.binding, source=self, worker=True)
        boot = runtime.native_primary_boot()
        if (
            actor.runtime is not runtime
            or actor.repository is not runtime.require_started_repository()
            or actor.clock is not origin.clock
            or engine._clock is not origin.clock
            or engine._boot_id != boot
        ):
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_QUERY_ENGINE_BOOT_CHANGED")
        receiver = NativePaperPrimaryReceiver(runtime)
        life = _PrimaryLifecycle(
            weakref.ref(self),
            receiver,
            runtime,
            runtime.require_started_repository(),
            paper,
            caller,
            binding.loop,
            origin.clock,
            boot,
            completed.deadline_ns,
        )
        binding.delivery_primary = life
        return life, binding

    async def _verify_protected_primary_delivery(
        self, completed: _PrimaryCompletion, key: DispatchKey, publication_id: str
    ) -> None:
        """Original QUERY and whole-debt FULL must finish before this delivery advances."""
        life, binding = self._primary_delivery_query_stage(completed)
        ready: asyncio.Event | None = None
        owned: asyncio.Task[_EconomicOutcome] | None = None
        try:
            ready = asyncio.Event()
            owned = life.loop.create_task(self._open_primary_stage_owned(life, ready))
            life.tasks.add(owned)
            owned.add_done_callback(NativePaperFinancialSource._operating_observed)
            ready.set()
            outcome = await asyncio.shield(owned)
            if outcome.error is not None:
                raise outcome.error
            if outcome.value is not life:
                raise NativePaperFinancialUnavailableError(
                    "PAPER_PRIMARY_DELIVERY_QUERY_OPEN_REQUIRED"
                )
            self._primary_lifecycle(life.receiver, caller=True)
            if key in life.keys:
                await self.verify_primary_stage_key(life.receiver, key)
            terminal = await self.finish_primary_stage(life.receiver)
            if not terminal.census_fresh or any(
                debt.publication_id == publication_id for debt in terminal.remaining
            ):
                raise NativePaperFinancialUnavailableError(
                    "PAPER_PRIMARY_DELIVERY_WHOLE_EFFECT_DEBT"
                )
        except BaseException as error:
            life.revoked = True
            life.state = "FAULTED"
            if ready is not None:
                ready.set()
            try:
                try:
                    await self._quiesce_primary_stage(binding)
                finally:
                    if owned is not None:
                        await asyncio.gather(asyncio.shield(owned), return_exceptions=True)
            except BaseException as cleanup:
                completed.operation.binding.failures.append(cleanup)
                error.add_note("PAPER_PRIMARY_DELIVERY_QUERY_RETIREMENT: " + type(cleanup).__name__)
                raise error from cleanup
            raise

    async def _observe_reception(
        self, completed: _PrimaryCompletion, received: _PrimaryReception
    ) -> None:
        event = received.event
        repository = completed.operation.binding.owners.repository
        primary = (
            None
            if type(event) is not OrderEvent
            else next(
                (
                    record
                    for _key, body in repository.machine_snapshot().dispatches
                    for record in (DispatchRecord.from_body(loads_strict(body.encode("ascii"))),)
                    if record.client_id == event.client_id
                    and record.instrument == event.key
                    and record.scope == event.stamp.scope
                    and record.key.purpose is DispatchPurpose.PRIMARY
                ),
                None,
            )
        )
        if primary is not None and isinstance(event, OrderEvent):
            applied = await repository.commit_primary_observed_async(received)
            _CHECK_SOURCE(self, allow_closed=True)
            machine = repository.machine_snapshot()
            completed.progress.publication_id = machine.publication_id
            completed.progress.order_steps += 1
            event_debts: tuple[PaperPrimaryEffectDebt, ...] = ()
            if applied:
                # Every STREAM event can owe VERIFY_ORDER, including zero-fill
                # NEW/ACK. A replayed TRADE may already exist in the cash ledger;
                # consume this publication's actual original FULL debt.
                event_debts = tuple(
                    debt
                    for debt in await self.primary_effect_debts(
                        completed.operation.actor, deadline_ns=completed.deadline_ns
                    )
                    if debt.publication_id == machine.publication_id
                    and debt.dispatch_key == primary.key
                    and debt.event_ordinal == received.ordinal
                    and debt.saved_sequence == received.saved.sequence
                )
            if (
                applied
                and event.execution_type == "TRADE"
                and event.trade_id is not None
                and event.trade_id not in completed.progress.fill_ids
                and any(
                    effect.kind is EffectKind.PROTECT_FILL
                    for debt in event_debts
                    for effect in debt.effects
                )
            ):
                completed.progress.fill_ids.add(event.trade_id)
                runtime = _CHECK_SOURCE(self).bound[0].runtime()
                if runtime is None:
                    raise NativePaperFinancialUnavailableError("PAPER_PROTECTION_RUNTIME_RETIRED")
                await runtime.require_native_protection().protect_primary(
                    machine.publication_id,
                    received.ordinal,
                    deadline_ns=completed.deadline_ns,
                )
                await self._verify_protected_primary_delivery(
                    completed, primary.key, machine.publication_id
                )
            elif event_debts:
                # Zero new fill does not erase VERIFY_ORDER or another real
                # whole-debt obligation; the original QUERY/FULL still closes it.
                await self._verify_protected_primary_delivery(
                    completed, primary.key, machine.publication_id
                )
            elif (
                applied
                and event.execution_type != "TRADE"
                and event.status
                in {
                    OrderStatus.CANCELED,
                    OrderStatus.EXPIRED,
                    OrderStatus.EXPIRED_IN_MATCH,
                    OrderStatus.REJECTED,
                }
            ):
                # Terminal receipts without a new fill still owe real QUERY/effect closure.
                await self._verify_protected_primary_delivery(
                    completed, primary.key, machine.publication_id
                )
        elif isinstance(event, (OrderEvent, AlgoEvent)):
            runtime = _CHECK_SOURCE(self).bound[0].runtime()
            if runtime is None:
                raise NativePaperFinancialUnavailableError("PAPER_PROTECTION_RUNTIME_RETIRED")
            delivery = _ProtectionDelivery(received, completed.deadline_ns)
            completed.progress.delivery = delivery
            failure: BaseException | None = None
            try:
                await runtime.require_native_protection().receive_market(delivery)
            except BaseException as error:
                failure = error
                raise
            finally:
                await self._return_delivery_loan(completed, delivery, failure)
        elif type(event) is not AccountEvent:
            raise NativePaperFinancialUnavailableError(
                "PAPER_PRIMARY_UNACCOUNTED_EVENT_RETAINS_CURSOR"
            )

    async def _return_delivery_loan(
        self,
        completed: _PrimaryCompletion,
        delivery: _ProtectionDelivery,
        failure: BaseException | None,
    ) -> None:
        paper = _paper(_CHECK_SOURCE(self, allow_closed=True).bound[0])
        try:
            await paper.owner.run(lambda writer: _economic_barrier(paper, writer))
        except BaseException as cleanup:
            completed.operation.binding.failures.append(cleanup)
            if failure is None:
                raise
        else:
            delivery.active = False
            completed.progress.delivery = None

    async def _complete_primary_observed(
        self, operation: _EconomicOperation | _MarketOperation, actual_result: object | None
    ) -> None:
        completed = self._primary_completion(operation)
        iterator = cast("Any", completed.iterator)
        repository = operation.binding.owners.repository
        failure: BaseException | None = None
        try:
            async for event in iterator:
                _CHECK_SOURCE(self, allow_closed=True)
                received = self._check_primary_reception(completed.progress.pending)
                if received.event is not event:
                    raise NativePaperFinancialUnavailableError(
                        "PAPER_PRIMARY_ORIGINAL_YIELD_REQUIRED"
                    )
                await self._observe_reception(completed, received)
                self._delivery_permission(completed)
                # AccountEvent has already been matched to its actual generated
                # batch/received body; original _sync verified its financial FULL.
                completed.progress.event_hashes.add(
                    _primary_delivery_hash(received.saved, received.ordinal)
                )
                completed.progress.last_ordinal = received.ordinal
                completed.progress.pending = None
            if (
                isinstance(operation, _EconomicOperation) and completed.progress.order_steps == 0
            ) or completed.progress.last_saved_sequence < completed.saved.sequence:
                raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_MISSING_OBSERVATION_DEBT")
            completed.progress.finished = True
            machine = repository.machine_snapshot()
            for key in completed.progress.record_keys:
                raw = dict(machine.dispatches).get(key)
                if raw is None:
                    raise NativePaperFinancialUnavailableError(
                        "PAPER_PRIMARY_COMPLETED_RECORD_LOST"
                    )
                proof = _PrimaryObservedOutcome(raw.encode("ascii"), machine, actual_result)
                operation.binding.primary_outcomes[key] = proof
        except BaseException as error:
            failure = error
            raise
        finally:
            try:
                await iterator.aclose()
            except BaseException as cleanup:
                operation.binding.failures.append(cleanup)
                if failure is None:
                    raise

    async def primary_effect_debts(
        self, actor: object, *, deadline_ns: int
    ) -> tuple[PaperPrimaryEffectDebt, ...]:
        origin, binding = _economic_bound(self)
        economic, task = binding.economic, asyncio.current_task()
        if economic is None or actor is not economic.records or task is None:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_EFFECT_OWNER_REQUIRED")
        owner, _engine, methods = _economic_actor(economic, source=self)
        now = origin.clock.monotonic_ns()
        if type(deadline_ns) is not int or now >= deadline_ns:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_EFFECT_HORIZON_REQUIRED")
        deadline = min(deadline_ns, now + origin.read_wait_ns)
        paper = _paper(binding)
        original = PaperRepository._native_primary_effects
        async with asyncio.timeout((deadline - now) / 1_000_000_000):
            # The physical read must see one admitted financial/machine publication.
            # Its original deadline also bounds waiting for admission; no query retries.
            async with owner.repository.admission(RiskBook.PAPER):
                _economic_bound(self)
                _economic_actor(economic, source=self)
                before = owner.repository._capture_root()
                machine = methods["_snapshot"](actor)
                result = await paper.owner.run(lambda writer: original(paper, writer, machine))
                _economic_bound(self)
                _economic_actor(economic, source=self)
                if (
                    asyncio.current_task() is not task
                    or _financial_root_changed(owner.repository, before)
                    or methods["_snapshot"](actor) is not machine
                    or origin.clock.monotonic_ns() >= deadline
                ):
                    raise NativePaperFinancialUnavailableError(
                        "PAPER_PRIMARY_EFFECT_RETURN_CHANGED"
                    )
                return result

    def primary_observed_state(
        self, actor: object, record: DispatchRecord, evidence: OrderEvidence
    ) -> OrderState | None:
        _origin, binding = _economic_bound(self)
        economic = binding.economic
        if economic is None or economic.records is not actor or type(record) is not DispatchRecord:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_COMPLETED_ACTOR_REQUIRED")
        owner, _engine, _methods = _economic_actor(economic, source=self, worker=True)
        proof = economic.primary_outcomes.get(record.key)
        if proof is None:
            return None
        if type(proof) is not _PrimaryObservedOutcome:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_UNISSUED_COMPLETED_STATE")
        if canonical_bytes(record.body()) != proof.record_json:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_COMPLETED_STATE_CHANGED")
        if type(evidence) is not OrderEvidence:
            raise NativePaperFinancialUnavailableError(
                "PAPER_PRIMARY_ORIGINAL_RESULT_DATA_REQUIRED"
            )
        if (evidence.scope, evidence.key, evidence.client_id) != (
            record.scope,
            record.instrument,
            record.client_id,
        ):
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_RESULT_SCOPE_CHANGED")
        actual_result = proof.result
        if type(actual_result) is not VenueResult or type(evidence.result) is not VenueResult:
            return None
        machine = owner.repository.machine_snapshot()
        if dict(machine.dispatches).get(record.key) != proof.record_json.decode("ascii"):
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_CURRENT_RECORD_CHANGED")
        order = dict(machine.orders).get(record.key)
        if order is None:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_CURRENT_ORDER_REQUIRED")
        state = TypeAdapter(OrderRecord).validate_json(order, strict=True).state
        return None if state in {OrderState.CREATED, OrderState.SENT, OrderState.UNKNOWN} else state

    def _retire_primary_completion(self, operation: _EconomicOperation | _MarketOperation) -> None:
        _CHECK_SOURCE(self, allow_closed=True)
        completed = operation.phase.primary
        if completed is None:
            return
        if operation.binding.primary_results.get(id(operation)) is not completed:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_COMPLETION_RETIRE_CHANGED")
        operation.binding.primary_results.pop(id(operation))
        operation.phase.primary = None

    async def _run_economic(  # noqa: C901, PLR0912, PLR0915 -- Keep original physical worker/retirement and distinct terminal cancel outcome together.
        self, operation: _EconomicOperation, ready: asyncio.Event
    ) -> _EconomicOutcome:
        await ready.wait()
        outcome = _EconomicOutcome()
        paper = operation.binding.owners.binding.paper()
        if paper is None:
            outcome.error = NativePaperFinancialUnavailableError("PAPER_ECONOMIC_STORE_RETIRED")
            return outcome
        try:
            _economic_operation_current(self, operation.binding.venue)
            if operation.entry_cancel is not None:
                outcome.value = await paper_entry_cancel.dispatch_economic(operation)
            elif operation.protection is not None:
                outcome.value = await _protection_operation("dispatch_economic")(operation)
                if operation.phase.physical is not None:
                    _protection_operation("retain_outcome")(operation, outcome.value)
            elif operation.setting is None:
                outcome.value = await _dispatch_write(
                    operation.binding.venue,
                    WriteOperation.ORDER_NEW,
                    cast("DispatchToken", operation.token),
                    cast("OrderRequest", operation.request),
                    operation.deadline_ns,
                )
            else:
                outcome.value = await _dispatch_write(
                    operation.binding.venue,
                    WriteOperation.LEVERAGE,
                    cast("DispatchToken", operation.token),
                    cast("SettingRequest", operation.request),
                    operation.deadline_ns,
                )
                if operation.phase.physical is not None:
                    self._retain_setting_result(operation, outcome.value)
        except (Exception, asyncio.CancelledError, SystemExit, KeyboardInterrupt) as error:  # noqa: BLE001 -- Same original error is carried through actual cleanup, then raised by its observer.
            outcome.error = error
        finally:
            try:
                # Same original worker barrier is actual physical retirement, not waiter exit.
                await paper.owner.run(lambda writer: _economic_barrier(paper, writer))
                operation.phase.reaped = True
                _CHECK_SOURCE(self, allow_closed=True)
                if (
                    operation.setting is None
                    and operation.protection is None
                    and operation.phase.physical is not None
                ):
                    if operation.phase.resources is not None:
                        await operation.phase.resources.aclose()
                        operation.phase.resources = None
                    await self._complete_primary_observed(operation, outcome.value)
                if operation.entry_cancel is not None and operation.phase.physical is not None:
                    # Genuine terminal QUERY/whole V2 returned, while the original
                    # physical receipt still lives. Carry DATA, never its authority.
                    paper_entry_cancel.retain_outcome(operation)
                if (
                    PaperRepository.economic_full_pending(paper, operation)
                    and not operation.phase.installed
                ):
                    raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_FULL_INSTALL_DEBT")
                PaperRepository.retire_economic_operation(paper, operation)
                if operation.phase.resources is not None:
                    await operation.phase.resources.aclose()
                    operation.phase.resources = None
                task = operation.phase.task
                if task is not None:
                    operation.binding.operations.pop(task, None)
                _CHECK_SOURCE(self, allow_closed=True)
                if operation.protection is None:
                    self._retire_primary_completion(operation)
                operation.binding.issued.pop(id(operation), None)
            except (
                Exception,  # noqa: BLE001 -- Actual cleanup failure remains retained debt, never success.
                asyncio.CancelledError,
                SystemExit,
                KeyboardInterrupt,
            ) as cleanup_error:
                operation.binding.failures.append(cleanup_error)
                if outcome.error is None:
                    outcome.error = cleanup_error
        return outcome

    def _check_primary_core_data(
        self, operation: _EconomicOperation, transition: PaperTransition
    ) -> None:
        if operation.entry_cancel is not None:
            paper_entry_cancel.check_core_data(operation, transition)
            return
        if operation.protection is not None:
            _protection_operation("check_core_data")(self, operation, transition)
            return
        if operation.setting is not None or transition.reply_kind != "ORDER":
            return
        original = cast("OrderRequest", operation.request)
        expected = self.primary_order_data(
            operation.binding.venue,
            cast("DispatchToken", operation.token),
            original,
            operation.deadline_ns,
        )
        rows = tuple(
            row
            for engine in transition.state.engines
            for row in engine.orders
            if row.request.dispatch_key == original.dispatch_key
        )
        if (
            len(rows) != 1
            or rows[0].request != expected
            or canonical_bytes(rows[0].request.model_dump(mode="json"))
            != canonical_bytes(expected.model_dump(mode="json"))
        ):
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_SAVED_CORE_DATA_CHANGED")

    def enroll_economic(self, venue: PaperVenue, transition: PaperTransition) -> None:
        market = _market_task_operation(self, venue)
        if market is not None:
            _market_current(self, market)
            if (
                type(transition) is not PaperTransition
                or transition.operation != "MARKET"
                or transition.scope != venue.scope
                or market.phase.clock is None
                or transition.utc_ns != market.phase.clock.now_utc_ns()
                or market.phase.transition is not None
            ):
                raise NativePaperFinancialUnavailableError(
                    "PAPER_MARKET_ORIGINAL_TRANSITION_REQUIRED"
                )
            market.phase.transition = transition
            return
        operation = _economic_operation_current(self, venue)
        clock = operation.phase.clock
        if (
            type(transition) is not PaperTransition
            or transition.operation
            != (
                "CANCEL_ORDER"
                if operation.entry_cancel is not None
                else _protection_operation("transition_operation")(operation)
                if operation.protection is not None
                else "SUBMIT_ORDER"
                if operation.setting is None
                else "LEVERAGE"
            )
            or transition.scope != venue.scope
            or clock is None
            or transition.utc_ns != clock.now_utc_ns()
            or operation.phase.transition is not None
        ):
            raise NativePaperFinancialUnavailableError(
                "PAPER_ECONOMIC_ORIGINAL_TRANSITION_REQUIRED"
            )
        self._check_primary_core_data(operation, transition)
        operation.phase.transition = transition

    def economic_commit_operation(
        self, paper: PaperRepository, original: PaperTransition, proposed: PaperTransition
    ) -> _EconomicOperation | _MarketOperation:
        operation = _economic_transition_operation(self, original)
        if operation is None or operation.phase.transition is not original:
            raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_ISSUED_TRANSITION_REQUIRED")
        _economic_issued(self, paper, operation)
        _physical_operation_current(self, operation.binding.venue)
        if operation.phase.proposed is not None:
            raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_TRANSITION_BODY_CHANGED")
        operation.phase.proposed = proposed
        return operation

    async def _prepare_economic_commit(
        self,
        paper: PaperRepository,
        operation: _EconomicOperation | _MarketOperation,
        original: PaperTransition,
        proposed: PaperTransition,
    ) -> None:
        if type(operation) is _MarketOperation:
            await self._prepare_market_commit(paper, operation, original, proposed)
            return
        if not isinstance(operation, _EconomicOperation):
            raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_ISSUED_OPERATION_REQUIRED")
        origin, binding = _economic_bound(self)
        _economic_issued(self, paper, operation)
        _economic_operation_current(self, operation.binding.venue)
        if operation.phase.proposed is not proposed or operation.phase.transition is not original:
            raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_EXACT_PREPARATION_REQUIRED")
        await _core_generation(origin)
        history = await _NATIVE_FLAT_HISTORY(paper)
        _economic_operation_current(self, operation.binding.venue)
        if (
            history.financial is None
            or history.risk is None
            or history.risk != operation.read_source
        ):
            raise NativePaperFinancialUnavailableError(
                "PAPER_ECONOMIC_ORIGINAL_CURRENT_HISTORY_REQUIRED"
            )
        projection = native_paper_projection(cast("Any", operation.read_source))
        if history.financial != projection.cut:
            raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_SAME_FINANCIAL_CUT_REQUIRED")
        if operation.setting is None:
            known = cast("DecisionReceipt", operation.receipt)
            if known.context is None:
                raise NativePaperFinancialUnavailableError(
                    "PAPER_ECONOMIC_ORIGINAL_DECISION_CONTEXT_REQUIRED"
                )
            decoded = bound_decision_context(known.context)  # DECODE-ONCE-AT-BOUNDARY-20261121
            approval = known.answer.approval
            if approval is None or approval.provenance is None:
                raise NativePaperFinancialUnavailableError(
                    "PAPER_ECONOMIC_ORIGINAL_APPROVAL_REQUIRED"
                )
            financial = PaperIntentFinancial(
                dispatch_key=cast("DispatchRecord", operation.record).key,
                is_fast=decoded.payload.decision.policy.fast,
                declared_stop=approval.provenance.declared_stop,
            )
        else:
            held = _setting_parent(operation)
            approval = None if held.answer is None else held.answer.approval
            if approval is None or approval.provenance is None:
                raise NativePaperFinancialUnavailableError(
                    "PAPER_SETTING_ORIGINAL_FINANCIAL_PARENT_REQUIRED"
                )
            stage = cast("Any", operation.setting)
            financial = PaperIntentFinancial(
                dispatch_key=cast("DispatchRecord", operation.record).key,
                is_fast=stage.inputs.inputs.is_fast,
                declared_stop=approval.provenance.declared_stop,
            )
        previous = history.financial.inputs
        existing = tuple(
            row for row in previous.intents if row.dispatch_key == financial.dispatch_key
        )
        if existing and existing != (financial,):
            raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_ORIGINAL_INTENT_CHANGED")
        # ECONOMIC-WRITE-PAIR-AT-READ-20261124: the venue's synchronous read
        # captured this cut with its operation clock. A later capture would mix
        # funding from a different instant with the proposed transition's time.
        cut = operation.phase.funding
        if cut is None or cut.utc_ns != proposed.utc_ns:
            raise NativePaperFinancialUnavailableError(
                "PAPER_ECONOMIC_ORIGINAL_OPERATION_CUT_CHANGED"
            )
        origin.funding.validate(cut, max_age_ns=origin.max_age_ns)
        inputs = PaperFinancialInputs(
            utc_ns=proposed.utc_ns,
            source="NATIVE_ORIGINAL_PROTECTION_SENT_OPERATION"
            if operation.protection is not None
            else "NATIVE_ORIGINAL_PRIMARY_SENT_OPERATION"
            if operation.setting is None
            else "NATIVE_ORIGINAL_SYSTEM_SETTING_SENT_OPERATION",
            prices=_unit_pool_prices(origin.policy, proposed.utc_ns),
            funding=cut.forecasts,
            intents=previous.intents if existing else (*previous.intents, financial),
            reservation_ledger=projection.reservation_ledger,
            flows=previous.flows,
            day_openings=previous.day_openings,
            registered_authorities=previous.registered_authorities,
        )
        _economic_operation_current(self, operation.binding.venue)
        operation.phase.history, operation.phase.funding = history, cut
        binding.prepared[id(proposed)] = _Prepared(
            proposed, original, operation.binding.venue, cut, history, inputs
        )

    async def _prepare_market_commit(
        self,
        paper: PaperRepository,
        operation: _MarketOperation,
        original: PaperTransition,
        proposed: PaperTransition,
    ) -> None:
        origin, binding = _economic_bound(self)
        _market_issued(self, paper, operation)
        _market_current(self, operation)
        if operation.phase.proposed is not proposed or operation.phase.transition is not original:
            raise NativePaperFinancialUnavailableError("PAPER_MARKET_EXACT_PREPARATION_REQUIRED")
        await _core_generation(origin)
        history = operation.phase.history
        _market_current(self, operation)
        projection = native_paper_projection(cast("Any", operation.read_source))
        if (
            history is None
            or history.financial is None
            or history.risk is None
            or history.risk != operation.read_source
            or history.financial != projection.cut
        ):
            raise NativePaperFinancialUnavailableError("PAPER_MARKET_SAME_CURRENT_HISTORY_REQUIRED")
        cut = operation.phase.funding
        if cut is None or cut.utc_ns != proposed.utc_ns:
            raise NativePaperFinancialUnavailableError("PAPER_MARKET_ORIGINAL_CUT_REQUIRED")
        origin.funding.validate(cut, max_age_ns=origin.max_age_ns)
        previous = history.financial.inputs
        inputs = PaperFinancialInputs(
            utc_ns=cut.utc_ns,
            source="NATIVE_ORIGINAL_MARKET_REFRESH",
            prices=_unit_pool_prices(origin.policy, cut.utc_ns),
            funding=cut.forecasts,
            intents=previous.intents,
            reservation_ledger=projection.reservation_ledger,
            flows=previous.flows,
            day_openings=previous.day_openings,
            registered_authorities=registered_authorities_of(self._authorities),
        )
        operation.phase.history = history
        binding.prepared[id(proposed)] = _Prepared(
            proposed, original, operation.binding.venue, cut, history, inputs
        )

    @property
    def policy(self) -> PaperFinancialPolicy:
        origin = _CHECK_SOURCE(self)
        return origin.policy

    def require_policy(self, policy: PaperFinancialPolicy) -> None:
        origin = _CHECK_SOURCE(self)
        if policy != origin.policy:
            raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_ORIGINAL_POLICY_REQUIRED")

    def capture(self, transition: PaperTransition) -> PaperFinancialInputs:
        origin, binding = _bound(self)
        prepared = binding.prepared.get(id(transition))
        if prepared is None or prepared.proposed is not transition:
            raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_ISSUED_TRANSITION_REQUIRED")
        _core_metadata(origin)
        _validate_current_funding(origin, prepared.cut)
        operation = _economic_transition_operation(self, transition)
        if operation is not None:
            _physical_operation_current(self, operation.binding.venue)
            if (
                operation.phase.clock is None
                or transition.utc_ns != operation.phase.clock.now_utc_ns()
            ):
                raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_ORIGINAL_CLOCK_CHANGED")
            return copy_financial_inputs(prepared.inputs)
        if transition.utc_ns != prepared.cut.utc_ns:
            raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_ORIGINAL_CUT_CHANGED")
        return copy_financial_inputs(prepared.inputs)

    def prepare_runtime(
        self,
        runtime: NativePaperRuntime,
        paper: PaperRepository,
        configuration: NativePaperConfiguration,
    ) -> None:
        """Bind the actual once-open result before GR1, never an observed Risk root."""
        origin = _CHECK_SOURCE(self)
        _core_metadata(origin)
        if (
            origin.bound
            or runtime._settings is not origin.settings
            or runtime.require_opened_configuration_store() is not origin.store
            or runtime._open_source is not self
            or runtime._open_policy is not origin.policy
            or runtime._paper is not paper
            or runtime._configuration_load is not configuration
            or paper.owner.clock is not origin.clock
            or paper.financial is None
            or paper.financial.source is not self
            or paper._financial_scopes != tuple(row.scope for row in origin.settings_by_scope)
        ):
            raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_ACTUAL_OPEN_REQUIRED")
        origin.loan.check_runtime_configuration(
            configuration,
            deadline_ns=origin.clock.monotonic_ns() + origin.read_wait_ns,
        )
        origin.bound.append(
            _RuntimeBinding(
                weakref.ref(runtime),
                weakref.ref(paper),
                configuration,
                paper.financial,
                paper.financial.policy,
                runtime._loop,
            )
        )

    async def bootstrap(self) -> None:
        """Actual same-loop GENESIS work, retained by the original startup worker."""
        origin, binding = _bound(self)
        task = asyncio.current_task()
        if (
            task is None
            or asyncio.get_running_loop() is not binding.loop
            or binding.task is not None
        ):
            raise NativePaperFinancialUnavailableError(
                "PAPER_FINANCIAL_ORIGINAL_BOOTSTRAP_TASK_REQUIRED"
            )
        binding.task = weakref.ref(cast("asyncio.Task[object]", task))
        paper = _paper(binding)
        try:
            await _core_generation(origin)
            history = await _NATIVE_FLAT_HISTORY(paper)
            if _existing_economic_history(history):
                await self._restore_existing_history(history)
                return
            _pristine_history(history)
            for key in origin.keys:
                await origin.funding.refresh(
                    key,
                    deadline_ns=origin.clock.monotonic_ns() + origin.read_wait_ns,
                    max_age_ns=origin.max_age_ns,
                )
                _task(self)
            # This genuine cut precedes construction of each original transition.
            # Existing transitions are never restamped to the current clock.
            cut = origin.funding.capture(max_age_ns=origin.max_age_ns)
            for settings in origin.settings_by_scope:
                _task(self)
                _validate_current_funding(origin, cut)

                def construct(
                    writer: WriterConnection, settings: PaperSettings = settings
                ) -> PaperVenue:
                    if writer.transaction_active or not paper.owner.audit_connection_is_owned(
                        writer
                    ):
                        raise NativePaperFinancialUnavailableError(
                            "PAPER_FINANCIAL_ORIGINAL_WRITER_REQUIRED"
                        )
                    origin.funding.require_source(origin.market, origin.keys)
                    hub, bundle = origin.market._hub_required(), origin.market._bundle
                    return PaperVenue(
                        settings,
                        PaperMarket(
                            hub._view,
                            origin.clock,
                            bundle._reader,
                            _EconomicContractPrices(weakref.ref(self)),
                        ),
                        PaperWire(bundle._window, HashFaultSource()),
                        paper,
                        self,
                        AsyncioWaiter(origin.clock),
                        financial_store=paper,
                    )

                venue = await paper.owner.run(construct)
                _task(self)
                binding.venues.append(venue)
                binding.cut = cut
                async with venue._lock:
                    await venue._genesis(PaperOperationClock(cut.utc_ns, cut.mono_ns))
                _task(self)
                binding.cut = None
            await _core_generation(origin)
            _validate_current_funding(origin, cut)
        finally:
            binding.admitted.clear()
            binding.prepared.clear()
            binding.cut = None
            binding.task = None

    async def _restore_existing_history(self, history: _NativeFlatHistory) -> None:
        """Restore only the complete original paired history; never issue GENESIS."""
        origin, binding = _task(self)
        paper = _paper(binding)
        _complete_restore_history(history, origin.settings_by_scope)
        for key in origin.keys:
            await origin.funding.refresh(
                key,
                deadline_ns=origin.clock.monotonic_ns() + origin.read_wait_ns,
                max_age_ns=origin.max_age_ns,
            )
            _task(self)
        cut = origin.funding.capture(max_age_ns=origin.max_age_ns)
        await _core_generation(origin)
        _task(self)

        def restore(writer: WriterConnection) -> tuple[PaperVenue, ...]:
            if writer.transaction_active or not paper.owner.audit_connection_is_owned(writer):
                raise NativePaperFinancialUnavailableError(
                    "PAPER_FINANCIAL_ORIGINAL_WRITER_REQUIRED"
                )
            _NATIVE_FLAT_CHECK_HISTORY(paper, history, writer)
            _complete_restore_history(history, origin.settings_by_scope)
            origin.funding.validate(cut, max_age_ns=origin.max_age_ns)
            origin.funding.require_source(origin.market, origin.keys)
            hub, bundle = origin.market._hub_required(), origin.market._bundle
            venues = []
            for settings, saved in zip(origin.settings_by_scope, history.latest, strict=True):
                if saved is None or saved.transition.utc_ns > cut.utc_ns:
                    raise NativePaperFinancialUnavailableError(
                        "PAPER_FINANCIAL_RESTORE_CHRONOLOGY_REQUIRED"
                    )
                _NATIVE_FLAT_CHECK_HISTORY(paper, history, writer)
                venue = PaperVenue(
                    settings,
                    PaperMarket(
                        hub._view,
                        origin.clock,
                        bundle._reader,
                        _EconomicContractPrices(weakref.ref(self)),
                    ),
                    PaperWire(bundle._window, HashFaultSource()),
                    paper,
                    self,
                    AsyncioWaiter(origin.clock),
                    financial_store=paper,
                )
                _initial_local_state(venue, saved)
                if _initial_venue_inputs(venue)[8] is not saved:
                    raise NativePaperFinancialUnavailableError(
                        "PAPER_FINANCIAL_RESTORE_ORIGINAL_SAVED_REQUIRED"
                    )
                venues.append(venue)
            _NATIVE_FLAT_CHECK_HISTORY(paper, history, writer)
            return tuple(venues)

        venues = await paper.owner.run(restore)
        _task(self)
        await _core_generation(origin)
        _task(self)
        origin.funding.validate(cut, max_age_ns=origin.max_age_ns)
        for venue, saved in zip(venues, history.latest, strict=True):
            _initial_local_state(venue, saved)
        binding.venues.extend(venues)
        binding.restored_history = history
        binding.restored_cut = cut

    def check_restored_runtime(
        self, runtime: NativePaperRuntime, repository: NativePaperRiskRepository
    ) -> None:
        """Failure-only final same-history join, before Runtime exposes its owner."""
        origin, binding = _bound(self)
        if binding.runtime() is not runtime:
            raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_ORIGINAL_RUNTIME_REQUIRED")
        history = binding.restored_history
        if history is None:
            return
        restored = binding.restored_cut
        if restored is None:
            raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_RESTORE_CLOCK_CUT_REQUIRED")
        # FRESH-FACTS-AT-RESTORE-20261121: the restore cut was taken before the risk
        # initialisation (measured 4392 ms old here, DIAG-PATH-c0b69cd3-B); the final age check
        # judges a fresh production observation and cut instead, same 4000 ms limit, and the
        # funding period must still be the restored one.
        cut = _fresh_restore_cut(origin, binding)
        same_restore_period(restored, cut)
        origin.funding.validate(cut, max_age_ns=origin.max_age_ns)
        paper = _paper(binding)
        original = PaperRepository._check_native_restored_history
        _complete_restore_history(history, origin.settings_by_scope)
        if len(binding.venues) != len(history.latest):
            raise NativePaperFinancialUnavailableError(
                "PAPER_FINANCIAL_COMPLETE_RESTORE_ACTORS_REQUIRED"
            )

        def check(writer: WriterConnection) -> None:
            origin.funding.validate(cut, max_age_ns=origin.max_age_ns)
            original(paper, writer, history, repository)
            for venue, saved in zip(binding.venues, history.latest, strict=True):
                _initial_local_state(venue, saved)
                if _initial_venue_inputs(venue)[8] is not saved:
                    raise NativePaperFinancialUnavailableError(
                        "PAPER_FINANCIAL_RESTORE_ORIGINAL_SAVED_REQUIRED"
                    )

        # RESTORE-JOIN-ONCE-IN-JOB-20261122 (measured DIAG-REOPEN2-0d06a6e0-B, trader-test):
        # this one Writer job took 18325 ms of the 30000 ms start bound on the reopen. It ran
        # the final join twice (9130 + 8984 ms) with only read-only RAM comparisons between
        # (SIMPLIFY-SELF-TAMPER-FENCES-20261119: validated once), and outside the publish-job
        # replay scope, so each of its four root decodes replayed the stored decision context
        # again (8 full context replays, 12369 ms on the reopen; the same graph snapshot took
        # 4087 ms here against 1741 ms in the job-scoped restore read). The job has no await.
        paper.owner.call(_in_job_scope(check))
        _bound(self)

    async def read_system_origin(
        self, actor: object, key: DispatchKey, expected_machine: object, *, deadline_ns: int
    ) -> tuple[DispatchRecord, str]:
        """Actual verified origin DATA for an already issued non-SEND recovery role."""
        origin, binding = _economic_bound(self)
        economic = binding.economic
        task = asyncio.current_task()
        if economic is None or actor is not economic.records or task is None:
            raise NativePaperFinancialUnavailableError(
                "PAPER_SYSTEM_ORIGINAL_RECOVERY_ACTOR_REQUIRED"
            )
        owner, _engine, methods = _economic_actor(economic, source=self)
        lease = methods["_system_recovery_task"](actor, owner, task)
        now = origin.clock.monotonic_ns()
        if type(deadline_ns) is not int or now >= deadline_ns:
            raise NativePaperFinancialUnavailableError(
                "PAPER_SYSTEM_RECOVERY_ORIGINAL_HORIZON_REQUIRED"
            )
        paper = _paper(binding)
        method = PaperRepository._native_system_origin
        before = owner.repository._capture_root()
        if methods["_snapshot"](actor) is not expected_machine:
            raise NativePaperFinancialUnavailableError(
                "PAPER_SYSTEM_RECOVERY_ACTUAL_MACHINE_REQUIRED"
            )
        async with asyncio.timeout((deadline_ns - now) / 1_000_000_000):
            result = await paper.owner.run(
                lambda writer: method(paper, writer, key, expected_machine)
            )
        if (
            asyncio.current_task() is not task
            or methods["_system_recovery_task"](actor, owner, task) is not lease
            or _financial_root_changed(owner.repository, before)
            or methods["_snapshot"](actor) is not expected_machine
            or origin.clock.monotonic_ns() >= deadline_ns
            or type(result) is not tuple
            or len(result) != len(("record", "origin_json"))
            or type(result[0]) is not DispatchRecord
            or type(result[1]) is not str
        ):
            raise NativePaperFinancialUnavailableError("PAPER_SYSTEM_RECOVERY_RETURN_CHANGED")
        return result

    def settings_reads(self, venue: PaperVenue) -> _SettingsReadScope:
        """An original owned read scope, not a contextlib-donated method wrapper."""
        return _SettingsReadScope(self, venue)

    def _retain_setting_result(self, operation: _EconomicOperation, result: object) -> None:
        """Keep the actual original result and physical FULL, never a report label."""
        if (
            operation.setting is None
            or type(result) is not VenueResult
            or type(result.snapshot) is not VenueConfig
            or not result.outcome.data_trustworthy
            or type(operation.phase.physical) is not _NativeEconomicCommit
            or not operation.phase.installed
        ):
            raise NativePaperFinancialUnavailableError("PAPER_SETTING_ACTUAL_FULL_RESULT_REQUIRED")
        paper = _paper(_CHECK_SOURCE(self).bound[0])
        receipt = operation.phase.physical
        PaperRepository.verify_economic_commit(paper, receipt)
        saved = receipt.full.saved
        request = cast("SettingRequest", operation.request)
        if (
            saved.transition.operation != "LEVERAGE"
            or saved.transition.scope != request.scope
            or saved.transition.operation_id
            != operation.binding.venue._dispatch_id(request.dispatch_key)
            or saved.transition.reply_kind != "CONFIG"
            or VenueConfig.model_validate_json(saved.transition.reply_json, strict=True)
            != result.snapshot
        ):
            raise NativePaperFinancialUnavailableError(
                "PAPER_SETTING_ORIGINAL_SAVED_RESULT_CHANGED"
            )
        publication = receipt.publication
        if type(publication) is not PaperRiskPublication:
            raise NativePaperFinancialUnavailableError("PAPER_SETTING_ACTUAL_PUBLICATION_REQUIRED")
        body = canonical_bytes(publication.value.model_dump())
        proof = _SettingResult(
            operation, cast("VenueResult[VenueConfig]", result), receipt, saved, publication, body
        )
        operation.binding.setting_results[id(operation.setting)] = (
            proof,
            (operation, result, receipt, saved, publication, body),
        )

    async def setting_symbol_config(
        self, venue: PaperVenue, key: InstrumentKey, *, deadline_ns: int
    ) -> VenueResult[VenueConfig]:
        context = _setting_read_current(self, venue)
        if context is None:
            raise NativePaperFinancialUnavailableError("PAPER_SETTING_READ_CONTEXT_REQUIRED")
        _economic_venue_binding(self, venue)
        result = await venue.symbol_config(key, deadline_ns=deadline_ns)
        _setting_read_current(self, venue)
        pending = context.binding.setting_results.get(id(context.stage))
        if pending is not None:
            proof = pending[0]
            if (
                proof.readback_saved is None
                or proof.readback_saved.event_id != proof.saved.event_id
                or encode_transition(proof.readback_saved.transition)
                != encode_transition(proof.saved.transition)
                or type(result) is not VenueResult
                or type(result.snapshot) is not VenueConfig
                or not result.outcome.data_trustworthy
                or result.snapshot != proof.result.snapshot
            ):
                raise NativePaperFinancialUnavailableError(
                    "PAPER_SETTING_ORIGINAL_READBACK_REQUIRED"
                )
            proof.readback = result
        return result

    def finish_setting(self, venue: PaperVenue, audit: SettingAuditEntry) -> object:
        context = _setting_read_current(self, venue)
        if context is None:
            raise NativePaperFinancialUnavailableError("PAPER_SETTING_READ_CONTEXT_REQUIRED")
        pending = context.binding.setting_results.get(id(context.stage))
        if pending is None:
            raise NativePaperFinancialUnavailableError("PAPER_SETTING_ORIGINAL_RESULT_UNAVAILABLE")
        proof = pending[0]
        from trader.execution.settings_writes import (  # noqa: PLC0415 -- Actual audit record type.
            SettingAuditEntry,
        )
        from trader.execution.system import SystemStatus  # noqa: PLC0415

        if type(audit) is not SettingAuditEntry:
            raise NativePaperFinancialUnavailableError("PAPER_SETTING_ORIGINAL_AUDIT_REQUIRED")
        request = cast("SettingRequest", proof.operation.request)
        if (
            audit.key != request.key
            or audit.operation is not WriteOperation.LEVERAGE
            or audit.leverage != request.leverage
            or audit.margin_type is not None
            or audit.status is not SystemStatus.RECORDED
            or audit.exchange_code != proof.result.outcome.exchange_code
            or proof.readback is None
        ):
            raise NativePaperFinancialUnavailableError(
                "PAPER_SETTING_AUDIT_RESULT_READBACK_CHANGED"
            )
        proof.audit = audit
        self.setting_outcome_details(proof)
        return proof

    def setting_outcome_details(self, candidate: object) -> tuple[DispatchRecord, str]:
        _origin, binding = _economic_bound(self)
        if binding.economic is None:
            raise NativePaperFinancialUnavailableError("PAPER_SETTING_UNISSUED_OUTCOME")
        _setting_read_current(self, binding.economic.venue)
        return self.setting_outcome_metadata(candidate)

    def setting_outcome_metadata(self, candidate: object) -> tuple[DispatchRecord, str]:
        _origin, binding = _economic_bound(self)
        economic = binding.economic
        if economic is None or type(candidate) is not _SettingResult:
            raise NativePaperFinancialUnavailableError("PAPER_SETTING_UNISSUED_OUTCOME")
        proof = candidate
        operation = proof.operation
        task = operation.caller
        context = economic.setting_reads.get(task)
        if (
            type(context) is not _SettingRead
            or context.binding is not economic
            or context.source() is not self
            or context.task() is not task
            or operation.binding is not economic
            or operation.actor is not economic.records
        ):
            raise NativePaperFinancialUnavailableError("PAPER_SETTING_READ_UNISSUED_CONTEXT")
        pending = economic.setting_results.get(id(operation.setting))
        if (
            operation.setting is not context.stage
            or pending is None
            or pending[0] is not proof
            or proof.readback is None
            or proof.audit is None
            or not operation.phase.reaped
            or not operation.phase.installed
        ):
            raise NativePaperFinancialUnavailableError("PAPER_SETTING_OUTCOME_CUSTODY_CHANGED")
        if proof.physical.publication is not proof.publication:
            raise NativePaperFinancialUnavailableError("PAPER_SETTING_PHYSICAL_PUBLICATION_CHANGED")
        value = proof.publication.value
        if value.operation != "ECONOMIC" or value.economic_event_id is None:
            raise NativePaperFinancialUnavailableError(
                "PAPER_SETTING_ORIGINAL_ECONOMIC_PUBLICATION_REQUIRED"
            )
        # This is the actual combined ECONOMIC publication, not Saved.event_id.
        payload = canonical_bytes(
            {
                "format": "trader.native-setting-outcome.v1",
                "setting_publication_id": proof.publication.event_id,
                "economic_event_id": value.economic_event_id,
                "economic_audit_sequence": value.economic_audit_sequence,
                "economic_cut_sha256": value.economic_cut_sha256,
                "result_json": canonical_bytes(
                    loads_strict(
                        TypeAdapter(VenueResult[VenueConfig]).dump_json(
                            proof.result, warnings="error"
                        )
                    )
                ).decode("ascii"),
                "readback_json": canonical_bytes(
                    loads_strict(
                        TypeAdapter(VenueResult[VenueConfig]).dump_json(
                            proof.readback, warnings="error"
                        )
                    )
                ).decode("ascii"),
                "audit_json": canonical_bytes(
                    loads_strict(
                        TypeAdapter(type(proof.audit)).dump_json(proof.audit, warnings="error")
                    )
                ).decode("ascii"),
            }
        ).decode("ascii")
        return cast("DispatchRecord", operation.record), payload

    def retire_setting(self, candidate: object) -> None:
        record, _payload = self.setting_outcome_details(candidate)
        proof = cast("_SettingResult", candidate)
        owner, _engine, methods = _economic_actor(proof.operation.binding, source=self)
        machine = methods["_snapshot"](proof.operation.binding.records)
        if dict(machine.dispatch_states).get(record.key) != "OUTCOME":
            raise NativePaperFinancialUnavailableError("PAPER_SETTING_OUTCOME_FULL_UNCONFIRMED")
        if owner.repository.machine_snapshot() is not machine:
            raise NativePaperFinancialUnavailableError("PAPER_SETTING_OUTCOME_MACHINE_CHANGED")
        del proof.operation.binding.setting_results[id(proof.operation.setting)]

    async def latest(self, venue: PaperVenue) -> PaperSaved | None:
        if _protection_operation("query_current")(self, venue) is not None:
            return cast("PaperSaved", await _protection_operation("query_latest")(self, venue))
        if (
            _economic_task_operation(self, venue) is not None
            or _market_task_operation(self, venue) is not None
        ):
            operation = _physical_operation_current(self, venue)
            origin = _CHECK_SOURCE(self)
            paper = _paper(origin.bound[0])

            def read(writer: WriterConnection) -> PaperSaved | None:
                self.check_economic_operation(paper, venue, operation, writer)
                return PaperRepository.latest(paper, venue.scope)

            result = await paper.owner.run(read)
            _physical_operation_current(self, venue)
            return result
        setting = _setting_read_current(self, venue, optional=True)
        if setting is not None:
            _origin, binding = _bound(self)
            paper = _paper(binding)
            owner, _engine, _methods = _economic_actor(setting.binding, source=self)
            before = owner.repository._capture_root()

            def read_setting(writer: WriterConnection) -> PaperSaved | None:
                PaperRepository._home(writer)
                return PaperRepository.latest(paper, venue.scope)

            result = await paper.owner.run(read_setting)
            _setting_read_current(self, venue)
            current = owner.repository._capture_root()
            if current.head != before.head or any(
                getattr(current, name) is not getattr(before, name)
                for name in ("books", "receipts", "contexts", "records")
            ):
                raise NativePaperFinancialUnavailableError(
                    "PAPER_SETTING_READ_FINANCIAL_ROOT_CHANGED"
                )
            pending = setting.binding.setting_results.get(id(setting.stage))
            if pending is not None:
                pending[0].readback_saved = result
            return result
        _origin, binding = _venue(self, venue)
        paper = _paper(binding)
        return await paper.owner.run(lambda _writer: paper.latest(venue.scope))

    async def install(self, venue: PaperVenue, saved: PaperSaved) -> None:
        if _protection_operation("query_current")(self, venue) is not None:
            await _protection_operation("query_install")(self, venue, saved)
            return
        setting = _setting_read_current(self, venue, optional=True)
        _origin, binding = _bound(self) if setting is not None else _venue(self, venue)
        paper = _paper(binding)

        def install(writer: WriterConnection) -> None:
            if writer.transaction_active or not paper.owner.audit_connection_is_owned(writer):
                raise NativePaperFinancialUnavailableError(
                    "PAPER_FINANCIAL_COMMITTED_INSTALL_REQUIRED"
                )
            current = paper.latest(venue.scope)
            if current is None or current != saved:
                raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_CURRENT_SAVED_REQUIRED")
            venue._install(current)

        await paper.owner.run(install)
        _venue(self, venue)

    def retired_installed(self, paper: PaperRepository, saved: PaperSaved) -> None:
        """The bound venue's installed row follows a RESERVATION_RETIRED row of this Store.

        EXPIRY-REPUBLISHES-ECONOMIC-20261122: the expiry or NOT_SENT FULL committed that row on
        this Store's Writer, under the PAPER admission lease (no venue operation sits between
        its load and its commit). A venue that has not loaded its state loads it later.
        """
        origin = _CHECK_SOURCE(self, allow_closed=True)
        for binding in origin.bound:
            if binding.paper() is not paper:
                continue
            for venue in binding.venues:
                if venue.scope == saved.transition.scope and venue._saved is not None:
                    venue.adopt_retired(saved)

    def enroll(self, venue: PaperVenue, transition: PaperTransition) -> None:
        origin, binding = _venue(self, venue)
        cut = binding.cut
        if (
            cut is None
            or transition.operation != "GENESIS"
            or transition.operation_id != "GENESIS"
            or transition.scope != venue.scope
            or transition.utc_ns != cut.utc_ns
            or id(transition) in binding.admitted
        ):
            raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_ORIGINAL_GENESIS_REQUIRED")
        _validate_current_funding(origin, cut)
        binding.admitted[id(transition)] = venue, transition, cut

    def retire_transition(self, transition: PaperTransition) -> None:
        origin = _CHECK_SOURCE(self, allow_closed=True)
        if len(origin.bound) != 1:
            return
        binding = origin.bound[0]
        admitted = binding.admitted.get(id(transition))
        if admitted is not None and admitted[1] is transition:
            del binding.admitted[id(transition)]

    async def prepare_commit(
        self,
        paper: PaperRepository,
        original: PaperTransition,
        proposed: PaperTransition,
    ) -> None:
        operation = _economic_transition_operation(self, original)
        if operation is not None:
            await self._prepare_economic_commit(paper, operation, original, proposed)
            return
        origin, binding = _task(self)
        admitted = binding.admitted.get(id(original))
        if (
            _paper(binding) is not paper
            or admitted is None
            or admitted[1] is not original
            or id(proposed) in binding.prepared
        ):
            raise NativePaperFinancialUnavailableError(
                "PAPER_FINANCIAL_ORIGINAL_VENUE_TRANSITION_REQUIRED"
            )
        venue, _transition, cut = admitted
        _venue(self, venue)
        await _core_generation(origin)
        history = await _NATIVE_FLAT_HISTORY(paper)
        _pristine_history(history)
        if history.risk is not None:
            raise NativePaperFinancialUnavailableError(
                "PAPER_FINANCIAL_EXISTING_ROOT_CANNOT_REGENESIS"
            )
        _task(self)
        _validate_current_funding(origin, cut)
        inputs = PaperFinancialInputs(
            utc_ns=cut.utc_ns,
            source="NATIVE_CORE_AND_PUBLIC_FUNDING_GENESIS",
            prices=_unit_pool_prices(origin.policy, cut.utc_ns),
            funding=cut.forecasts,
            intents=(),
            reservation_ledger=ReservationLedger(RiskBook.PAPER),
            flows=(),
            day_openings=(),
            registered_authorities={},
        )
        binding.prepared[id(proposed)] = _Prepared(proposed, original, venue, cut, history, inputs)

    def before_full(
        self,
        paper: PaperRepository,
        proposed: PaperTransition,
        writer: WriterConnection,
    ) -> None:
        operation = _economic_transition_operation(self, proposed)
        if operation is not None:
            self.check_economic_operation(paper, operation.binding.venue, operation, writer)
        origin, binding = _bound(self)
        prepared = binding.prepared.get(id(proposed))
        if _paper(binding) is not paper or prepared is None or prepared.proposed is not proposed:
            raise NativePaperFinancialUnavailableError(
                "PAPER_FINANCIAL_ACTUAL_PREPARATION_REQUIRED"
            )
        _core_metadata(origin)
        if operation is not None:
            # The original Core observation runs off-loop on this actual worker;
            # it does not create a cross-database transaction or renew the cut.
            configured = _native_configuration_source(binding.configuration)
            configured.check_generation(deadline_ns=operation.deadline_ns)
            _economic_worker_current(self, operation, writer)
        _NATIVE_FLAT_CHECK_HISTORY(paper, prepared.history, writer)
        _validate_current_funding(origin, prepared.cut)

    async def after_full(self, proposed: PaperTransition) -> None:
        operation = _economic_transition_operation(self, proposed, allow_closed=True)
        if operation is not None:
            physical = operation.phase.physical
            if type(physical) is not _NativeEconomicCommit or not operation.phase.installed:
                raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_COMMITTED_INSTALL_DEBT")
            self.economic_installed(operation.binding.venue, physical.full.saved)
            return
        origin, binding = _task(self)
        prepared = binding.prepared.get(id(proposed))
        if prepared is None or prepared.proposed is not proposed:
            raise NativePaperFinancialUnavailableError(
                "PAPER_FINANCIAL_ACTUAL_FULL_PREPARATION_REQUIRED"
            )
        # A failed observation here cannot erase the original FULL or accounting.
        await _core_generation(origin)
        _validate_current_funding(origin, prepared.cut)

    def finish_commit(self, proposed: PaperTransition) -> None:
        origin = _CHECK_SOURCE(self, allow_closed=True)
        if len(origin.bound) == 1:
            prepared = origin.bound[0].prepared.get(id(proposed))
            if prepared is not None and prepared.proposed is proposed:
                del origin.bound[0].prepared[id(proposed)]

    async def restore_initial_state(  # noqa: C901, PLR0912, PLR0915 -- One original actor/census/physical-custody scope.
        self, runtime: NativePaperRuntime
    ) -> tuple[RiskState, ...]:
        """Derive initial S9 only from complete original local PAPER reconciliation."""
        origin, binding = _bound(self)
        if binding.runtime() is not runtime or binding.task is not None or binding.initial_cuts:
            raise NativePaperFinancialUnavailableError(
                "PAPER_INITIAL_STATE_ORIGINAL_RUNTIME_REQUIRED"
            )
        NativePaperFinancialSource._primary_admit_s9(self)
        task = asyncio.current_task()
        if task is None or asyncio.get_running_loop() is not binding.loop:
            raise NativePaperFinancialUnavailableError("PAPER_INITIAL_STATE_ORIGINAL_TASK_REQUIRED")
        repository = runtime.require_started_repository()
        paper = _paper(binding)
        binding.task = weakref.ref(cast("asyncio.Task[object]", task))
        cut = None
        locks = AsyncExitStack()
        try:
            await locks.enter_async_context(repository.admission(RiskBook.PAPER))
            await _core_generation(origin)
            expected_scopes = tuple(row.scope for row in origin.settings_by_scope)
            if (
                len(binding.venues) != len(expected_scopes)
                or tuple(row.scope for row in binding.venues) != expected_scopes
            ):
                raise NativePaperFinancialUnavailableError(
                    "PAPER_INITIAL_STATE_COMPLETE_ACTORS_REQUIRED"
                )
            for venue in binding.venues:
                _venue(self, venue)
                await locks.enter_async_context(venue._lock)
                _venue(self, venue)
            history = await _NATIVE_FLAT_HISTORY(paper)
            _task(self)
            _pristine_history(history)
            if (
                history.risk is None
                or history.financial is None
                or any(saved is None for saved in history.latest)
            ):
                raise NativePaperFinancialUnavailableError(
                    "PAPER_INITIAL_STATE_COMPLETE_GR1_REQUIRED"
                )
            for venue, saved in zip(binding.venues, history.latest, strict=True):
                _initial_local_state(venue, saved)
            before = repository._capture_root()
            book = before.books[RiskBook.PAPER]
            if {row.scope for row in book.states} != {
                RiskScope.aggregate(),
                *(RiskScope.of_venue(scope.venue_id) for scope in expected_scopes),
            }:
                raise NativePaperFinancialUnavailableError(
                    "PAPER_INITIAL_STATE_COMPLETE_SLOTS_REQUIRED"
                )
            now = RepositoryClock(repository).now_utc_ns()
            if (
                now is None
                or _financial_root_changed(repository, before)
                or before.records
                or before.receipts
                or before.contexts
                or before.head != GENESIS_HASH
                or book.revision != 0
                or book.ledger.revision != 0
                or book.ledger.items
                or book.cash_holds
                or book.virtual is not None
                or history.risk.risk_revision != 0
                or history.risk.risk_audit_head != GENESIS_HASH
                or history.risk.reservation_ledger != book.ledger
                or any(
                    row.status is not StateStatus.UNRESTORED
                    or row.day.day_key != now // DAY_NS
                    or row.last_observed_ns > now
                    for row in book.states
                )
            ):
                raise NativePaperFinancialUnavailableError(
                    "PAPER_INITIAL_STATE_PRISTINE_CURRENT_DAY_REQUIRED"
                )
            projection = native_paper_projection(history.risk)
            if encode_financial(projection.policy) != origin.policy_bytes:
                raise NativePaperFinancialUnavailableError("PAPER_INITIAL_STATE_POLICY_CHANGED")
            if any(
                row.wallet != row.seed
                or row.available_cash != row.seed
                or row.posted_margin != 0
                or row.pending_margin != 0
                or row.undispatched_reservation_margin != 0
                for row in projection.cut.pools
            ):
                raise NativePaperFinancialUnavailableError(
                    "PAPER_INITIAL_STATE_ZERO_OBLIGATIONS_REQUIRED"
                )
            facts_kind, restore = BookFacts, restore_book
            assets = {pool.asset for pool in projection.policy.pools}
            if len(assets) != 1:
                raise NativePaperFinancialUnavailableError(
                    "PAPER_INITIAL_STATE_ORIGINAL_UNIT_REQUIRED"
                )
            equity_asset = next(iter(assets))
            transitions = []
            for state in book.states:
                equity = (
                    projection.reference_equity
                    if state.scope.venue is None
                    else sum(
                        (
                            Fraction(pool.wallet) * Fraction(pool.usd_price)
                            for pool in projection.policy.pools
                            if pool.venue is state.scope.venue
                        ),
                        Fraction(0),
                    )
                )
                transition = restore(
                    StateTransition(state=state),
                    facts=facts_kind(
                        corrected_now_ns=now,
                        reconciled=True,
                        equity_asset=equity_asset,
                        equity_now=_down(equity),
                        unrealized_now=Decimal(0),
                        unrealized_at_midnight=None,
                        income=(),
                    ),
                )
                if transition.events or transition.state.status is not StateStatus.RESTORED:
                    raise NativePaperFinancialUnavailableError(
                        "PAPER_INITIAL_STATE_ORIGINAL_RESTORE_REFUSED"
                    )
                transitions.append(transition)
            records: list[RiskEventRecord | RiskStateRecord] = []
            head = before.head
            for transition in transitions:
                batch = transition_records(transition, at_utc_ns=now, prev_hash=head)
                records.extend(batch)
                head = batch[-1].record_hash
            unit = PreparedStateEvents(
                repository._current(before, RiskBook.PAPER),
                tuple(row.state for row in transitions),
                tuple(records),
            )
            raw = canonical_bytes(
                TypeAdapter(PreparedStateEvents).dump_python(
                    unit, mode="json", exclude_computed_fields=True
                )
            )
            cut = _InitialStateCut(
                self,
                runtime,
                before,
                cast("asyncio.Task[object]", task),
                history,
                repository._clock_controller,
                origin.clock,
                repository._configuration,
                tuple(binding.venues),
                tuple(_initial_venue_inputs(venue) for venue in binding.venues),
                raw,
                now,
            )
            binding.initial_cuts[cut] = (
                self,
                runtime,
                before,
                task,
                history,
                cut.controller,
                origin.clock,
                cut.configuration,
                cut.venues,
                cut.venue_inputs,
                raw,
                now,
            )
            result = await repository._restore_initial_async(cut)
            _task(self)
            await _core_generation(origin)
        except BaseException:
            # The same retained worker still owns SQL. Do not release source
            # custody/actor locks while an observer's cancellation is retiring it.
            if runtime._closed and not runtime._job.physical_reaped:
                await asyncio.shield(runtime._begin_retirement())
            raise
        else:
            return result.states_after
        finally:
            await locks.aclose()
            if cut is not None:
                binding.initial_cuts.pop(cut, None)
            binding.task = None

    def initial_state_unit(
        self, cut: object, work: NativePaperWork, writer: WriterConnection
    ) -> PreparedStateEvents:
        """Authenticate original issued facts in the actual Writer, before FULL effects."""
        origin, binding = _bound(self)
        if type(cut) is not _InitialStateCut:
            raise NativePaperFinancialUnavailableError("PAPER_INITIAL_STATE_ISSUED_CUT_REQUIRED")
        original = binding.initial_cuts.get(cut)
        actual = (
            cut.source,
            cut.runtime,
            cut.before,
            cut.task,
            cut.history,
            cut.controller,
            cut.clock,
            cut.configuration,
            cut.venues,
            cut.venue_inputs,
            cut.unit_json,
        )
        if (
            original is None
            or any(left is not right for left, right in zip(original[:11], actual, strict=True))
            or type(cut.now_ns) is not int
            or cut.now_ns != original[11]
            or cut.source is not self
            or binding.runtime() is not cut.runtime
            or binding.task is None
            or binding.task() is not cut.task
            or work._initial_state is not cut
            or work._before is not cut.before
            or work._task is not cut.task
            or cut.runtime.repository is not work._owner
            or cut.controller is not work._controller
            or cut.clock is not work._clock
            or cut.clock is not origin.clock
            or cut.configuration is not work._config
            or tuple(binding.venues) != cut.venues
            or not all(venue._lock.locked() for venue in binding.venues)
        ):
            raise NativePaperFinancialUnavailableError("PAPER_INITIAL_STATE_CUT_OWNER_CHANGED")
        for venue, inputs, saved in zip(
            cut.venues, cut.venue_inputs, cut.history.latest, strict=True
        ):
            current = _initial_venue_inputs(venue)
            if any(left is not right for left, right in zip(inputs, current, strict=True)):
                raise NativePaperFinancialUnavailableError("PAPER_INITIAL_STATE_ACTOR_CHANGED")
            _initial_local_state(venue, saved)
        _NATIVE_FLAT_CHECK_HISTORY(_paper(binding), cut.history, writer)
        return TypeAdapter(PreparedStateEvents).validate_json(cut.unit_json, strict=True)

    @staticmethod
    def _operating_definition(
        source: NativePaperFinancialSource, *, allow_closed: bool = False
    ) -> paper_recovery.NativePaperRecoveryOperations:
        """The recovery DATA operations; a closed source serves only cleanup."""
        if allow_closed:
            origin = _CHECK_SOURCE(source, allow_closed=True)
            if len(origin.bound) != 1:
                raise NativePaperFinancialUnavailableError(
                    "PAPER_RECOVERY_ORIGINAL_CAPTURE_REQUIRED"
                )
        else:
            _bound(source)
        return paper_recovery._NATIVE_OPERATING_RECOVERY_COMPLETION

    @staticmethod
    def _operating_pending_current(
        source: NativePaperFinancialSource, pending: _OperatingRecoveryPending
    ) -> None:
        origin, binding = _task(source)
        task = asyncio.current_task()
        if task is None:
            raise NativePaperFinancialUnavailableError(
                "PAPER_RECOVERY_CURRENT_COMPLETE_JOIN_REQUIRED"
            )
        NativePaperFinancialSource._operating_pending_issued(binding, task, pending)
        if (
            pending.runtime is not binding.runtime()
            or pending.revoked
            or pending.error is not None
            or origin.clock.monotonic_ns() >= pending.deadline_ns
            or pending.caller.cancelled()
            or pending.caller.cancelling()
        ):
            raise NativePaperFinancialUnavailableError(
                "PAPER_RECOVERY_CURRENT_COMPLETE_JOIN_REQUIRED"
            )

    @staticmethod
    def _operating_pending_issued(
        binding: _RuntimeBinding, task: asyncio.Task[object], pending: _OperatingRecoveryPending
    ) -> None:
        row = binding.operating_pending.get(task)
        if type(pending) is not _OperatingRecoveryPending or row is None or row[0] is not pending:
            raise NativePaperFinancialUnavailableError("PAPER_RECOVERY_ORIGINAL_CAPTURE_REQUIRED")

    @staticmethod
    def _operating_observed(task: asyncio.Task[object]) -> None:
        # Retrieve an orphaned original outcome; no retry or synthetic success.
        if not task.cancelled():
            task.exception()

    async def restore_startup_state(
        self, runtime: NativePaperRuntime, *, deadline_ns: int
    ) -> tuple[RiskState, ...]:
        """Choose from a retained physical census, then recapture through the original restore."""
        NativePaperFinancialSource._operating_definition(self)
        origin, binding = _bound(self)
        caller = asyncio.current_task()
        if (
            binding.runtime() is not runtime
            or asyncio.get_running_loop() is not binding.loop
            or caller is None
            or type(deadline_ns) is not int
            or origin.clock.monotonic_ns() >= deadline_ns
            or binding.task is not None
            or binding.initial_cuts
            or binding.operating_pending
            or binding.operating_cuts
            or _protection_operation("has_pending")(self)
            or (
                binding.economic is not None
                and (
                    binding.economic.operations
                    or binding.economic.market_pending
                    or binding.economic.issued
                )
            )
        ):
            raise NativePaperFinancialUnavailableError("PAPER_RECOVERY_ORIGINAL_CAPTURE_REQUIRED")
        NativePaperFinancialSource._primary_admit_s9(self)
        repository = runtime.require_started_repository()
        _kind, capture, _storage = _require_native_paper_system_execution(
            _NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION, "_operating_runtime_operations"
        )()
        actual, metadata, storage, *_rest = capture(repository)
        if actual is not runtime:
            raise NativePaperFinancialUnavailableError("PAPER_RECOVERY_ORIGINAL_CAPTURE_REQUIRED")
        pending = _OperatingRecoveryPending(
            runtime,
            cast("asyncio.Task[object]", caller),
            deadline_ns,
            metadata,
            storage,
            storage["_job"],
        )
        task = asyncio.create_task(self._select_startup_owned(pending))
        binding.operating_pending[task] = (
            pending,
            (runtime, caller, deadline_ns, metadata, storage, pending.job, pending.resources),
        )
        task.add_done_callback(NativePaperFinancialSource._operating_observed)
        try:
            outcome = await asyncio.shield(task)
            if type(outcome) is not _EconomicOutcome:
                raise NativePaperFinancialUnavailableError(
                    "PAPER_RECOVERY_ORIGINAL_OUTCOME_REQUIRED"
                )
            if outcome.error is not None:
                raise outcome.error
            if (
                type(outcome.value) is not str
                or outcome.value not in ("INITIAL", "OPERATING")
                or pending.revoked
                or pending.error is not None
                or caller.cancelling()
                or origin.clock.monotonic_ns() >= deadline_ns
            ):
                raise NativePaperFinancialUnavailableError(
                    "PAPER_STARTUP_ORIGINAL_SELECTION_REQUIRED"
                )
            selected = outcome.value
        except BaseException:
            pending.revoked = True
            raise

        # Selection carries no cut or permission. Each unchanged operation reads
        # and validates its actual predecessor again; a race can only refuse.
        if selected == "INITIAL":
            return await NativePaperFinancialSource.restore_initial_state(self, runtime)
        return await NativePaperFinancialSource.restore_operating_state(
            self, runtime, deadline_ns=deadline_ns
        )

    async def _read_startup_mode(self, pending: _OperatingRecoveryPending) -> str:
        """Read complete current disk/RAM lineage without modifying or granting it."""
        _origin, binding = _task(self)
        NativePaperFinancialSource._operating_pending_current(self, pending)
        paper = _paper(binding)
        repository = pending.runtime.require_started_repository()
        history = await _NATIVE_FLAT_HISTORY(paper)
        NativePaperFinancialSource._operating_pending_current(self, pending)
        before = repository._capture_root()

        def read(
            writer: WriterConnection,
        ) -> tuple[
            NativePaperMachineSnapshot,
            tuple[PaperPrimaryEffectDebt, ...],
            tuple[DispatchKey, ...],
            NativePaperProtectionCensus,
        ]:
            return PaperRepository._read_native_operating_recovery(
                paper, writer, history, repository, deadline_ns=pending.deadline_ns
            )

        # READ-CENSUS-IN-JOB-SCOPE-20261122 (measured DIAG-SERVICE3-77a980c4-B, trader-test: this
        # read and the operating read ran their final join outside the publish-job replay scope,
        # 9.1 s each against 3.2 s for the same join in check_restored_runtime's scoped job).
        machine, effects, unresolved, _protection = await paper.owner.run(_in_job_scope(read))
        NativePaperFinancialSource._operating_pending_current(self, pending)
        if (
            _financial_root_changed(repository, before)
            or repository.machine_snapshot() is not machine
        ):
            raise NativePaperFinancialUnavailableError(
                "PAPER_RECOVERY_CURRENT_COMPLETE_JOIN_REQUIRED"
            )
        # The original Writer reader has authenticated every required Saved,
        # risk/financial pair and exact machine projection. Missing is not empty.
        if (
            history.risk is None
            or history.financial is None
            or any(saved is None for saved in history.latest)
        ):
            raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_COMPLETE_HISTORY_REQUIRED")
        if (
            history.risk.risk_revision == 0
            and not _existing_economic_history(history)
            and not machine.orders
            and not machine.dispatches
            and not machine.dispatch_states
            and not effects
            and not unresolved
        ):
            _pristine_history(history)
            return "INITIAL"
        return "OPERATING"

    async def _select_startup_owned(self, pending: _OperatingRecoveryPending) -> _EconomicOutcome:
        """Retain the read and original physical barrier even after observer withdrawal."""
        origin = _CHECK_SOURCE(self, allow_closed=True)
        if len(origin.bound) != 1:
            raise NativePaperFinancialUnavailableError("PAPER_RECOVERY_ORIGINAL_CAPTURE_REQUIRED")
        binding = origin.bound[0]
        task = asyncio.current_task()
        if task is None:
            raise NativePaperFinancialUnavailableError("PAPER_RECOVERY_ORIGINAL_CAPTURE_REQUIRED")
        NativePaperFinancialSource._operating_pending_issued(binding, task, pending)
        binding.task = weakref.ref(cast("asyncio.Task[object]", task))
        selected = None
        error = None
        try:
            selected = await NativePaperFinancialSource._read_startup_mode(self, pending)
        except BaseException as failure:  # noqa: BLE001 -- Preserve the actual read failure until its original Writer barrier retires.
            error = failure
        try:
            await NativePaperFinancialSource._retire_operating_recovery(self, pending, None)
        except BaseException as cleanup_error:  # noqa: BLE001 -- Physical cleanup debt never becomes a restore selection.
            pending.error = cleanup_error
            if error is None:
                error = cleanup_error
        outcome = _EconomicOutcome()
        outcome.error = error
        outcome.value = selected
        return outcome

    def outcomes(self, book: RiskBook) -> tuple[TradeOutcome, ...]:
        """The original completed Source/STATE result, reused by the native collector."""
        _origin, binding = _bound(self)
        runtime = binding.runtime()
        if book is not RiskBook.PAPER or runtime is None:
            raise CollectorUnavailable("PAPER_OUTCOME_CURRENT_NATIVE_SOURCE_REQUIRED")
        repository = runtime.require_started_repository()
        source = repository._source
        completed = source.economic_source.validated_originals()[0].completed_roundtrips
        if completed == ():
            return ()
        projection = binding.outcome_projection
        current = repository.read(book)
        if (
            completed is None
            or projection is None
            or not _same_completed_roundtrips(projection[0], completed)
            or current is None
            or any(
                outcome.trade_ref not in state.outcomes_seen
                for outcome in projection[1]
                for state in current.states
                if outcome.key.venue in state.scope.venues
            )
        ):
            raise CollectorUnavailable("PAPER_OUTCOME_CURRENT_STATE_FULL_REQUIRED")
        return projection[1]

    async def restore_operating_state(
        self, runtime: NativePaperRuntime, *, deadline_ns: int, observe_only: bool = False
    ) -> tuple[RiskState, ...]:
        """Retain the actual census/STATE task; cancellation never releases its locks."""
        NativePaperFinancialSource._operating_definition(self)
        origin, binding = _bound(self)
        caller = asyncio.current_task()
        if (
            binding.runtime() is not runtime
            or asyncio.get_running_loop() is not binding.loop
            or caller is None
            or type(deadline_ns) is not int
            or origin.clock.monotonic_ns() >= deadline_ns
            or binding.task is not None
            or binding.initial_cuts
            or binding.operating_pending
            or binding.operating_cuts
            or _protection_operation("has_pending")(self)
            or (
                binding.economic is not None
                and (
                    binding.economic.operations
                    or binding.economic.market_pending
                    or binding.economic.issued
                )
            )
        ):
            raise NativePaperFinancialUnavailableError("PAPER_RECOVERY_ORIGINAL_CAPTURE_REQUIRED")
        NativePaperFinancialSource._primary_admit_s9(self)
        repository = runtime.require_started_repository()
        _kind, capture, _storage = _require_native_paper_system_execution(
            _NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION, "_operating_runtime_operations"
        )()
        actual, metadata, storage, *_rest = capture(repository)
        if actual is not runtime:
            raise NativePaperFinancialUnavailableError("PAPER_RECOVERY_ORIGINAL_CAPTURE_REQUIRED")
        pending = _OperatingRecoveryPending(
            runtime,
            cast("asyncio.Task[object]", caller),
            deadline_ns,
            metadata,
            storage,
            storage["_job"],
            observe_only=observe_only,
        )
        task = asyncio.create_task(self._restore_operating_owned(pending))
        binding.operating_pending[task] = (
            pending,
            (runtime, caller, deadline_ns, metadata, storage, pending.job, pending.resources),
        )
        task.add_done_callback(NativePaperFinancialSource._operating_observed)
        try:
            outcome = await asyncio.shield(task)
            if type(outcome) is not _EconomicOutcome:
                raise NativePaperFinancialUnavailableError(
                    "PAPER_RECOVERY_ORIGINAL_OUTCOME_REQUIRED"
                )
            if outcome.error is not None:
                raise outcome.error
            return cast("tuple[RiskState, ...]", outcome.value)
        except BaseException:
            pending.revoked = True
            raise

    def _issue_operating_cut(
        self,
        pending: _OperatingRecoveryPending,
        history: _NativeFlatHistory,
        read_result: tuple[
            WriterConnection,
            NativePaperMachineSnapshot,
            tuple[PaperPrimaryEffectDebt, ...],
            tuple[DispatchKey, ...],
            NativePaperProtectionCensus,
            tuple[TradeOutcome, ...],
        ],
        before: _Root,
    ) -> paper_recovery.NativePaperRecoveryCut:
        origin, binding = _task(self)
        NativePaperFinancialSource._operating_pending_current(self, pending)
        runtime = pending.runtime
        repository = runtime.require_started_repository()
        task = asyncio.current_task()
        if task is None:
            raise NativePaperFinancialUnavailableError("PAPER_RECOVERY_ORIGINAL_CAPTURE_REQUIRED")
        writer, machine, effects, unresolved, protection, outcomes = read_result
        if repository.machine_snapshot() is not machine:
            raise NativePaperFinancialUnavailableError(
                "PAPER_RECOVERY_CURRENT_COMPLETE_JOIN_REQUIRED"
            )
        for venue, saved in zip(binding.venues, history.latest, strict=True):
            _initial_local_state(venue, saved)
        now = RepositoryClock(repository).now_utc_ns()
        if now is None or _financial_root_changed(repository, before):
            raise NativePaperFinancialUnavailableError(
                "PAPER_RECOVERY_CURRENT_COMPLETE_JOIN_REQUIRED"
            )
        book = before.books[RiskBook.PAPER]
        operations = NativePaperFinancialSource._operating_definition(self)
        # The book's cash holds are an append-only history (one per committed entry); the
        # OUTSTANDING ones are those whose reservation still retains units, by the original
        # selector the native book snapshot itself uses (memory_store._cash_views). A hold
        # whose reservation retired (NOT_SENT, released, expired) holds no cash.
        cash_holds = _cash_views(book)
        cash_requirements: list[OpeningCashRequirement] = []
        for view in cash_holds:
            retained = tuple(
                item
                for item in book.ledger.items
                if item.spec.original.reservation_id == view.reservation_id
                and item.retained_units > 0
            )
            originals = tuple(
                hold
                for hold in book.cash_holds
                if hold.requirement.reservation_spec.original.reservation_id == view.reservation_id
            )
            if len(retained) != 1 or len(originals) != 1:
                raise NativePaperFinancialUnavailableError(
                    "PAPER_RECOVERY_CURRENT_COMPLETE_JOIN_REQUIRED"
                )
            requirement = _owned_requirement(before, originals[0], retained[0])
            if requirement is None:
                raise NativePaperFinancialUnavailableError(
                    "PAPER_RECOVERY_CURRENT_COMPLETE_JOIN_REQUIRED"
                )
            cash_requirements.append(requirement)
        selection = binding.configuration.risk_selection()
        limits = selection.configured_limits
        caps = binding.financial_policy.ceilings.values
        daily_cap, drawdown_cap, total_cap = (
            caps[CeilingKey.DAILY_LOSS],
            caps[CeilingKey.DRAWDOWN_FLATTEN],
            caps[CeilingKey.TOTAL_LOSS],
        )
        if not all(type(value) is Decimal for value in (daily_cap, drawdown_cap, total_cap)):
            raise NativePaperFinancialUnavailableError(
                "PAPER_OBSERVATION_CURRENT_CEILINGS_REQUIRED"
            )
        risk_policy = RiskPolicy(
            daily_loss_fraction=min(limits.daily_loss_fraction, cast("Decimal", daily_cap)),
            max_drawdown_fraction=min(limits.max_drawdown_fraction, cast("Decimal", drawdown_cap)),
            total_loss_fraction=cast("Decimal", total_cap),
            loss_velocity_fraction=limits.loss_velocity_fraction,
            loss_velocity_window_s=limits.loss_velocity_window_s,
            max_consecutive_losses=limits.max_consecutive_losses,
            data_outage_trip_s=limits.data_outage_trip_s,
            data_outage_trip_episodes=limits.data_outage_trip_episodes,
            ai_invalid_trip_count=limits.ai_invalid_trip_count,
            ai_malformed_trip_count=limits.ai_malformed_trip_count,
            engine_fault_trip_count=limits.engine_fault_trip_count,
            flatten_drawdown=False,
        )
        per_trade = caps[CeilingKey.RISK_PER_TRADE]
        if type(per_trade) is not Decimal:
            raise NativePaperFinancialUnavailableError(
                "PAPER_OUTCOME_CURRENT_KELLY_CEILING_REQUIRED"
            )
        terms = kelly_terms(limits, selection.method)
        terms = replace(terms, max_fraction=min(terms.max_fraction, per_trade))
        observation = operations.observation(
            history,
            machine,
            repository._current(before, RiskBook.PAPER),
            book.states,
            cash_holds,
            effects,
            unresolved,
            now,
            protection,
            cash_requirements=tuple(cash_requirements),
            observe_only=pending.observe_only,
            risk_policy=risk_policy,
            outcomes=outcomes,
            kelly_terms=terms,
        )
        arguments = (
            self,
            runtime,
            repository,
            before,
            task,
            writer,
            repository._clock_controller,
            origin.clock,
            repository._configuration,
            tuple(binding.venues),
            tuple(_initial_venue_inputs(venue) for venue in binding.venues),
            observation,
        )
        _paper(binding)  # The Store must not have retired.
        candidate = operations.cut(*arguments, b"", pending.deadline_ns)
        unit = operations.prepare(candidate)
        raw = canonical_bytes(
            TypeAdapter(PreparedStateEvents).dump_python(
                unit, mode="json", exclude_computed_fields=True
            )
        )
        cut = operations.cut(*arguments, raw, pending.deadline_ns)
        binding.operating_cuts[cut] = (
            tuple(getattr(cut, name) for name in operations.fields),
            tuple(getattr(observation, name) for name in operations.observation_fields),
        )
        return cut

    async def _retire_operating_recovery(
        self, pending: _OperatingRecoveryPending, cut: paper_recovery.NativePaperRecoveryCut | None
    ) -> None:
        origin = _CHECK_SOURCE(self, allow_closed=True)
        if len(origin.bound) != 1:
            raise NativePaperFinancialUnavailableError("PAPER_RECOVERY_ORIGINAL_CAPTURE_REQUIRED")
        binding = origin.bound[0]
        task = asyncio.current_task()
        if task is None:
            raise NativePaperFinancialUnavailableError("PAPER_RECOVERY_ORIGINAL_CAPTURE_REQUIRED")
        NativePaperFinancialSource._operating_pending_issued(binding, task, pending)
        runtime, paper = pending.runtime, _paper(binding)
        _kind, _capture, storage_operation = _require_native_paper_system_execution(
            _NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION, "_operating_runtime_operations"
        )()
        storage = storage_operation(pending.metadata, runtime)
        if storage.get("_job") is not pending.job:
            raise NativePaperFinancialUnavailableError(
                "PAPER_RECOVERY_CURRENT_COMPLETE_JOIN_REQUIRED"
            )
        job = cast("RetainedJob[object]", pending.job)
        # A terminal callback is not executor reap. On withdrawal the
        # original retirement owns that barrier before these locks release.
        if (storage.get("_closed") is True or job.uncollected) and not job.physical_reaped:
            await asyncio.shield(runtime._begin_retirement())
            if not job.physical_reaped:
                raise NativePaperFinancialUnavailableError(
                    "PAPER_RECOVERY_PHYSICAL_RETIREMENT_DEBT"
                )
        await paper.owner.run(lambda writer: _economic_barrier(paper, writer))
        NativePaperFinancialSource._operating_definition(self, allow_closed=True)
        await pending.resources.aclose()
        if cut is not None:
            binding.operating_cuts.pop(cut, None)
        binding.task = None
        binding.operating_pending.pop(task, None)

    async def _read_operating_recovery(
        self, pending: _OperatingRecoveryPending
    ) -> paper_recovery.NativePaperRecoveryCut:
        origin, binding = _task(self)
        NativePaperFinancialSource._operating_pending_current(self, pending)
        runtime = pending.runtime
        paper = _paper(binding)
        repository = runtime.require_started_repository()
        NativePaperFinancialSource._operating_pending_current(self, pending)
        await pending.resources.enter_async_context(repository.admission(RiskBook.PAPER))
        NativePaperFinancialSource._operating_pending_current(self, pending)
        await _core_generation(origin)
        expected_scopes = tuple(row.scope for row in origin.settings_by_scope)
        if tuple(venue.scope for venue in binding.venues) != expected_scopes:
            raise NativePaperFinancialUnavailableError(
                "PAPER_RECOVERY_CURRENT_COMPLETE_JOIN_REQUIRED"
            )
        for venue in binding.venues:
            _initial_venue_inputs(venue)
            _venue(self, venue)
            await pending.resources.enter_async_context(venue._lock)
            NativePaperFinancialSource._operating_pending_current(self, pending)
            _venue(self, venue)
        history = await _NATIVE_FLAT_HISTORY(paper)
        NativePaperFinancialSource._operating_pending_current(self, pending)
        before = repository._capture_root()

        def read(
            writer: WriterConnection,
        ) -> tuple[
            WriterConnection,
            NativePaperMachineSnapshot,
            tuple[PaperPrimaryEffectDebt, ...],
            tuple[DispatchKey, ...],
            NativePaperProtectionCensus,
            tuple[TradeOutcome, ...],
        ]:
            machine, effects, unresolved, protection = (
                PaperRepository._read_native_operating_recovery(
                    paper, writer, history, repository, deadline_ns=pending.deadline_ns
                )
            )
            if history.financial is None:
                raise paper_recovery.NativePaperRecoveryHeldError(
                    "PAPER_OUTCOME_COMPLETE_FINANCIAL_HISTORY_REQUIRED"
                )
            outcomes = _completed_trade_outcomes(before, history.financial, machine)
            return writer, machine, effects, unresolved, protection, outcomes

        # READ-CENSUS-IN-JOB-SCOPE-20261122: the same one-job publish replay scope (no await).
        writer, machine, effects, unresolved, protection, outcomes = await paper.owner.run(
            _in_job_scope(read)
        )
        NativePaperFinancialSource._operating_pending_current(self, pending)
        return NativePaperFinancialSource._issue_operating_cut(
            self,
            pending,
            history,
            (writer, machine, effects, unresolved, protection, outcomes),
            before,
        )

    async def _restore_operating_owned(
        self, pending: _OperatingRecoveryPending
    ) -> _EconomicOutcome:
        # close() retains this exact pending binding. Even withdrawal before
        # the first admission await must reach the original cleanup/barrier.
        origin = _CHECK_SOURCE(self, allow_closed=True)
        if len(origin.bound) != 1:
            raise NativePaperFinancialUnavailableError("PAPER_RECOVERY_ORIGINAL_CAPTURE_REQUIRED")
        binding = origin.bound[0]
        task = asyncio.current_task()
        if task is None:
            raise NativePaperFinancialUnavailableError("PAPER_RECOVERY_ORIGINAL_CAPTURE_REQUIRED")
        NativePaperFinancialSource._operating_pending_issued(binding, task, pending)
        runtime = pending.runtime
        binding.task = weakref.ref(cast("asyncio.Task[object]", task))
        cut = None
        result = None
        error = None
        try:
            cut = await NativePaperFinancialSource._read_operating_recovery(self, pending)
            repository = runtime.require_started_repository()
            NativePaperFinancialSource._operating_pending_current(self, pending)
            result = await repository._restore_operating_async(cut, deadline_ns=pending.deadline_ns)
            completed = cut.observation.history.financial
            if completed is not None and completed.completed_roundtrips is not None:
                binding.outcome_projection = (
                    completed.completed_roundtrips,
                    cut.observation.outcomes or (),
                )
            NativePaperFinancialSource._operating_pending_current(self, pending)
            await _core_generation(origin)
            if not pending.observe_only:
                await self._record_operating_recovery(origin, binding, pending)
        except BaseException as failure:  # noqa: BLE001 -- Retain the original interrupt/outcome until the actual physical barrier retires.
            error = failure
        try:
            await NativePaperFinancialSource._retire_operating_recovery(self, pending, cut)
        except BaseException as cleanup_error:  # noqa: BLE001 -- A cleanup failure remains debt; never masks the original physical outcome.
            pending.error = cleanup_error
            if error is None:
                error = cleanup_error
        # DATA-only existing outcome box: never raise SystemExit/KeyboardInterrupt
        # on this hidden retained Task. The original observing caller raises it.
        outcome = _EconomicOutcome()
        if error is None and result is None:
            error = NativePaperFinancialUnavailableError(
                "PAPER_RECOVERY_ACTUAL_STATE_FULL_REQUIRED"
            )
        outcome.error = error
        if result is not None:
            outcome.value = result.states_after
        return outcome

    async def _record_operating_recovery(
        self,
        origin: _SourceOrigin,
        binding: _RuntimeBinding,
        pending: _OperatingRecoveryPending,
    ) -> None:
        """Associate the just-completed STATE FULL with original Core metadata FULL.

        A STATE publication is not the whole startup/S11 or protection receipt.
        Its missing outage/protection/venue facts therefore remain UNKNOWN.
        This runs inside the original retained recovery task before its loans retire.
        """
        publication = _paper(binding)._risk_publication
        if publication is None:
            raise NativePaperFinancialUnavailableError("PAPER_RECOVERY_METADATA_STATE_REQUIRED")
        power, outage = origin.recovery_power, None
        if power is not None:
            restart = power.restart
            if restart.boot_class is not None and restart.window is not None:
                outage = OutageRecord(boot_class=restart.boot_class, window=restart.window)
        value = RecoveryObservation(
            recovery_id="PAPER_STATE:" + publication.event_id,
            publication_id=publication.event_id,
            power=power,
            outage=outage,
        )

        def check() -> None:
            if pending.revoked or origin.clock.monotonic_ns() >= pending.deadline_ns:
                raise NativePaperFinancialUnavailableError(
                    "PAPER_RECOVERY_METADATA_ORIGINAL_HORIZON_RETIRED"
                )

        def write(writer: WriterConnection) -> str:
            def before_write() -> None:
                check()
                current = _PAPER_PROFILE_CONFIGURATION_GENERATION(origin.store, writer)
                if current != origin.generation:
                    raise NativePaperFinancialUnavailableError(
                        "PAPER_FINANCIAL_CORE_CONFIGURATION_CHANGED"
                    )
                check()

            return publish_recovery_observation(
                writer, origin.clock, value, check=check, before_write=before_write
            )

        await origin.core.run(write)

    def operating_state_unit(
        self, cut: object, work: NativePaperWork, writer: WriterConnection
    ) -> PreparedStateEvents:
        """Same issued physical census on the real Writer, before calculation and FULL."""
        operations = NativePaperFinancialSource._operating_definition(self)
        origin, binding = _bound(self)
        if type(cut) is not operations.cut:
            raise NativePaperFinancialUnavailableError("PAPER_RECOVERY_ISSUED_CUT_REQUIRED")
        original = binding.operating_cuts.get(cut)
        if original is None:
            raise NativePaperFinancialUnavailableError("PAPER_RECOVERY_ISSUED_CUT_REQUIRED")
        actual = tuple(getattr(cut, name) for name in operations.fields)
        observed = cut.observation
        if (
            type(observed) is not operations.observation
            or any(
                left is not right
                for left, right in zip(cast("tuple[object, ...]", original[0]), actual, strict=True)
            )
            or any(
                left is not right
                for left, right in zip(
                    cast("tuple[object, ...]", original[1]),
                    tuple(getattr(observed, name) for name in operations.observation_fields),
                    strict=True,
                )
            )
        ):
            raise NativePaperFinancialUnavailableError("PAPER_RECOVERY_ORIGINAL_CAPTURE_REQUIRED")
        captured = cut
        pending_entry = binding.operating_pending.get(captured.task)
        if pending_entry is None:
            raise NativePaperFinancialUnavailableError(
                "PAPER_RECOVERY_CURRENT_COMPLETE_JOIN_REQUIRED"
            )
        pending = pending_entry[0]
        NativePaperFinancialSource._operating_pending_issued(binding, captured.task, pending)
        if (
            pending.revoked
            or pending.error is not None
            or captured.source is not self
            or binding.runtime() is not captured.runtime
            or binding.task is None
            or binding.task() is not captured.task
            or captured.repository is not work._owner
            # PRICE-MOVES-LIMIT-ORDERS-20261119: the cut's Root (taken before its awaited
            # census read) and the work's Root (taken when the work was issued) may differ only
            # by a clock/market publication; the same financial content is the join.
            or not same_financial_root(cast("_Root", captured.before), work._before)
            or captured.task is not work._task
            or captured.writer is not writer
            or captured.controller is not work._controller
            or captured.clock is not work._clock
            or captured.clock is not origin.clock
            or captured.configuration is not work._config
            or work._capture.operating_state is not cut
            or work._capture.operating_deadline_ns != captured.deadline_ns
            or origin.clock.monotonic_ns() >= captured.deadline_ns
            or not _paper(binding).owner.audit_connection_is_owned(writer)
            or tuple(binding.venues) != captured.venues
        ):
            raise NativePaperFinancialUnavailableError(
                "PAPER_RECOVERY_CURRENT_COMPLETE_JOIN_REQUIRED"
            )
        work.check(caller=False)
        work._operating_execution_current()
        for venue, inputs, saved in zip(
            captured.venues, captured.venue_inputs, captured.observation.history.latest, strict=True
        ):
            current = _initial_venue_inputs(venue)
            if (
                any(left is not right for left, right in zip(inputs, current, strict=True))
                or not venue._lock.locked()
            ):
                raise NativePaperFinancialUnavailableError(
                    "PAPER_RECOVERY_CURRENT_COMPLETE_JOIN_REQUIRED"
                )
            _initial_local_state(venue, saved)
        paper = _paper(binding)
        PaperRepository._check_native_operating_recovery(
            paper,
            writer,
            captured.observation.history,
            captured.repository,
            captured.observation.machine,
            cast("tuple[PaperPrimaryEffectDebt, ...]", captured.observation.pending_effects),
            captured.observation.unresolved_dispatches,
            protection=(captured.observation.protection, captured.deadline_ns),
        )
        unit = operations.prepare(captured)
        raw = canonical_bytes(
            TypeAdapter(PreparedStateEvents).dump_python(
                unit, mode="json", exclude_computed_fields=True
            )
        )
        if raw != captured.unit_json:
            raise NativePaperFinancialUnavailableError(
                "PAPER_RECOVERY_CURRENT_COMPLETE_JOIN_REQUIRED"
            )
        return unit

    async def quiesce_economic(self) -> None:
        origin = _CHECK_SOURCE(self, allow_closed=True)
        if len(origin.bound) != 1:
            return
        binding = origin.bound[0]
        runtime = binding.runtime()
        if runtime is not None and runtime._protection is not None:
            await cast("NativePaperProtection", runtime._protection).close()
        else:
            await _protection_operation("quiesce")(self)
        await NativePaperFinancialSource._quiesce_primary_stage(self, binding)
        operating_tasks = tuple(binding.operating_pending)
        if operating_tasks:
            await asyncio.gather(*(asyncio.shield(task) for task in operating_tasks))
        if binding.operating_pending or binding.operating_cuts:
            raise NativePaperFinancialUnavailableError("PAPER_RECOVERY_PHYSICAL_RETIREMENT_DEBT")
        economic = origin.bound[0].economic
        if economic is None:
            return
        tasks = tuple(dict.fromkeys((*economic.operations, *economic.market_pending)))
        if tasks:
            await asyncio.gather(*(asyncio.shield(task) for task in tasks))
        if economic.operations or economic.issued or economic.market_pending or economic.failures:
            raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_UNRETIRED_OPERATION_DEBT")

    def close(self) -> None:
        origin = _CHECK_SOURCE(self, allow_closed=True)
        origin.closed[0] = True
        retained = bool(_protection_operation("close_pending")(self))
        for binding in origin.bound:
            for life in _primary_query_lifecycles(binding):
                life.revoked = True
                for key in life.keys.values():
                    with key.lock:
                        key.revoked = True
                retained = retained or bool(
                    life.tasks
                    or life.read_queries
                    or any(
                        key.loan is not None
                        or key.capture is not None
                        or (key.resources_started and not key.resources_closed)
                        for key in life.keys.values()
                    )
                )
            for operating_pending, _witness in binding.operating_pending.values():
                if type(operating_pending) is not _OperatingRecoveryPending:
                    raise NativePaperFinancialUnavailableError(
                        "PAPER_RECOVERY_ORIGINAL_CAPTURE_REQUIRED"
                    )
                operating_pending.revoked = True
            retained = retained or bool(binding.operating_pending or binding.operating_cuts)
            economic = binding.economic
            if economic is not None:
                for operation in economic.operations.values():
                    operation.phase.revoked = True
                for pending in economic.market_pending.values():
                    pending.phase.revoked = True
                retained = retained or bool(
                    economic.operations
                    or economic.issued
                    or economic.market_pending
                    or economic.failures
                )
        origin.close_loan()
        origin.funding.close()
        if not retained:
            origin.bound.clear()


def _validate_current_funding(origin: _SourceOrigin, original: NativePaperFundingCut) -> None:
    """Recheck current source facts without renewing the issued cut or operation deadline."""
    origin.funding.validate_current_period(original, max_age_ns=origin.max_age_ns)


def _fresh_restore_cut(origin: _SourceOrigin, binding: _RuntimeBinding) -> NativePaperFundingCut:
    """FRESH-FACTS-AT-RESTORE-20261121: one fresh production funding observation and cut.

    Called on the startup worker (never on the loop, never under the PAPER admission lease):
    the same refresh and capture the bootstrap ran, executed on the runtime's own loop.
    """
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        pass
    else:
        raise NativePaperFinancialUnavailableError("PAPER_RESTORE_FRESH_OBSERVATION_ON_LOOP")

    async def observe() -> NativePaperFundingCut:
        for key in origin.keys:
            await origin.funding.refresh(
                key,
                deadline_ns=origin.clock.monotonic_ns() + origin.read_wait_ns,
                max_age_ns=origin.max_age_ns,
            )
        return origin.funding.capture(max_age_ns=origin.max_age_ns)

    return asyncio.run_coroutine_threadsafe(observe(), binding.loop).result()


def _native_flat_policy_identity(settings: Settings, seed: VirtualAccountConfig) -> str:
    """The original complete settings/version/seed fingerprint, without exclusions."""
    return sha256(
        canonical_bytes(
            {
                "settings": _SETTINGS_VALUE_IDENTITY(settings).decode("ascii"),
                "versions": dict(settings.versions),
                "seed": {
                    "key": seed.origin.key,
                    "version": seed.origin.version,
                    "source": seed.origin.source,
                },
            }
        )
    ).hexdigest()


_PROTECTION_DEFAULT_BEFORE_UPGRADE_MS = 10_000
_PROTECTION_DEFAULT_AFTER_UPGRADE_MS = 35_000


def _adopt_protection_default_policy(
    stored: PaperFinancialPolicy,
    fresh: PaperFinancialPolicy,
    settings: Settings,
    seed: VirtualAccountConfig,
) -> PaperFinancialPolicy:
    """Recognize only the measured absent-row protection default10s to35s upgrade.

    Recompute the exact old fingerprint with every other value, version and seed
    origin retained. No arbitrary identifier change or financial delta qualifies;
    the original byte comparison still checks every financial field and returns
    the unchanged stored policy, never a new seed or a rewritten history.
    """
    if (
        stored.policy_id != fresh.policy_id
        and settings.get(PROTECT_VERIFY_DEADLINE_MS) == _PROTECTION_DEFAULT_AFTER_UPGRADE_MS
        and settings.version_of(PROTECT_VERIFY_DEADLINE_MS) == DEFAULT_VERSION
        and len(stored.pools) == len(fresh.pools) == 1
    ):
        current_identity = _native_flat_policy_identity(settings, seed)
        if (
            fresh.policy_id == "NATIVE-FLAT-" + current_identity
            and fresh.pools[0].seed_id == "PAPER-CORE-" + current_identity
        ):
            previous_values = dict(settings.values)
            previous_values[PROTECT_VERIFY_DEADLINE_MS.name] = _PROTECTION_DEFAULT_BEFORE_UPGRADE_MS
            previous_settings = replace(settings, values=MappingProxyType(previous_values))
            previous_identity = _native_flat_policy_identity(previous_settings, seed)
            if (
                stored.policy_id == "NATIVE-FLAT-" + previous_identity
                and stored.pools[0].seed_id == "PAPER-CORE-" + previous_identity
            ):
                fresh = fresh.model_copy(
                    update={
                        "policy_id": stored.policy_id,
                        "pools": (
                            fresh.pools[0].model_copy(update={"seed_id": stored.pools[0].seed_id}),
                        ),
                    }
                )
    return _adopt_stored_policy(stored, fresh)


def _adopt_stored_policy(
    stored: PaperFinancialPolicy, fresh: PaperFinancialPolicy
) -> PaperFinancialPolicy:
    """POLICY-IDENTITY-EXCLUDES-OBSERVATION-TIMES-20261122: keep paper.db's own policy.

    This start's policy may differ from the stored one only by its observation times,
    ceilings.as_of_ns and instruments[].profile.latency_ns (no financial calculation reads
    either through the policy: venue cores use the venue's own measured RTT); any other
    difference keeps the audited-bindings refusal.
    """
    if len(stored.instruments) != len(fresh.instruments):
        raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_AUDITED_BINDINGS_CHANGED")
    timed = fresh.model_copy(
        update={
            "ceilings": replace(fresh.ceilings, as_of_ns=stored.ceilings.as_of_ns),
            "instruments": tuple(
                row.model_copy(
                    update={
                        "profile": row.profile.model_copy(
                            update={"latency_ns": old.profile.latency_ns}
                        )
                    }
                )
                for row, old in zip(fresh.instruments, stored.instruments, strict=True)
            ),
        }
    )
    if encode_financial(timed) != encode_financial(stored):
        raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_AUDITED_BINDINGS_CHANGED")
    return stored


def _initial_venue_inputs(venue: PaperVenue) -> tuple[object, ...]:
    """The venue's wiring fields and its installed Saved/state, read as plain DATA."""
    return (
        venue.settings,
        venue.market,
        venue.wire,
        venue.store,
        venue.intents,
        venue.waiter,
        venue.financial_store,
        venue._lock,
        venue._saved,
        venue._state,
    )


def _initial_local_state(venue: PaperVenue, saved: PaperSaved | None) -> None:
    """Compare the venue's installed RAM state with the saved disk row."""
    local_saved, local_state = venue._saved, venue._state
    if (
        saved is None
        or local_saved is None
        or local_state is None
        or type(saved) is not PaperSaved
        or type(local_saved) is not PaperSaved
        or type(local_state) is not PaperState
        or local_saved != saved
        or local_state.scope != venue.scope
        or encode_state(local_state) != encode_state(saved.transition.state)
    ):
        raise NativePaperFinancialUnavailableError(
            "PAPER_INITIAL_STATE_LOCAL_RECONCILIATION_CHANGED"
        )


def _check_source(
    source: NativePaperFinancialSource, *, allow_closed: bool = False
) -> _SourceOrigin:
    """The source's constructed origin; a closed source refuses unless cleanup asks."""
    if type(source) is not NativePaperFinancialSource:
        raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_ORIGINAL_CONSTRUCTOR_REQUIRED")
    origin = getattr(source, "_origin", None)
    if type(origin) is not _SourceOrigin:
        raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_UNISSUED_SOURCE")
    if origin.closed[0] and not allow_closed:
        raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_SOURCE_CLOSED")
    return origin


def load_native_flat_financial_source(
    settings: Settings,
    store: ExecutionStoreRuntime,
    market: BinanceMarketSource,
    keys: tuple[InstrumentKey, ...],
    *,
    deadline_ns: int,
    authorities: AuthoritySource | None = None,
    recovery_power: PowerStartEvidence | None = None,
) -> NativePaperFinancialSource:
    return NativePaperFinancialSource(
        settings,
        store,
        market,
        keys,
        deadline_ns=deadline_ns,
        authorities=authorities,
        recovery_power=recovery_power,
    )


# SHIM-UNTIL-S17: the Store declaration and paper_protection_source use this name.
_CHECK_SOURCE = _check_source


def _core_metadata(origin: _SourceOrigin) -> None:
    if not _NATIVE_FLAT_GENERATION_CURRENT(
        origin.store, origin.core, origin.generation.lifetime, origin.clock
    ):
        raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_ORIGINAL_CORE_LIFETIME_CHANGED")
    origin.funding.require_source(origin.market, origin.keys)


def _bound(source: NativePaperFinancialSource) -> tuple[_SourceOrigin, _RuntimeBinding]:
    origin = _CHECK_SOURCE(source)
    _core_metadata(origin)
    if len(origin.bound) != 1:
        raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_RUNTIME_NOT_BOUND")
    binding = origin.bound[0]
    runtime, paper = binding.runtime(), binding.paper()
    if runtime is None or paper is None:
        raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_ORIGINAL_RUNTIME_RETIRED")
    runtime.require_current_metadata()
    return origin, binding


def _paper(binding: _RuntimeBinding) -> PaperRepository:
    paper = binding.paper()
    if paper is None:
        raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_ORIGINAL_PAPER_RETIRED")
    return paper


def _task(source: NativePaperFinancialSource) -> tuple[_SourceOrigin, _RuntimeBinding]:
    origin, binding = _bound(source)
    if (
        asyncio.get_running_loop() is not binding.loop
        or binding.task is None
        or binding.task() is not asyncio.current_task()
    ):
        raise NativePaperFinancialUnavailableError(
            "PAPER_FINANCIAL_ORIGINAL_BOOTSTRAP_TASK_REQUIRED"
        )
    return origin, binding


def _venue(
    source: NativePaperFinancialSource, venue: PaperVenue
) -> tuple[_SourceOrigin, _RuntimeBinding]:
    origin, binding = _task(source)
    if not any(venue is actual for actual in binding.venues):
        raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_ORIGINAL_VENUE_REQUIRED")
    return origin, binding


async def _core_generation(origin: _SourceOrigin) -> None:
    _core_metadata(origin)

    def read(writer: WriterConnection) -> ConfigurationGeneration:
        return _PAPER_PROFILE_CONFIGURATION_GENERATION(origin.store, writer)

    current = await origin.core.run(read)
    _core_metadata(origin)
    if current != origin.generation:
        raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_CORE_CONFIGURATION_CHANGED")


def _primary_events_hash(saved: PaperSaved) -> str:
    return sha256(
        canonical_bytes(
            loads_strict(TypeAdapter(tuple[PaperDelivery, ...]).dump_json(saved.transition.events))
        )
    ).hexdigest()


def _primary_delivery_hash(saved: PaperSaved, ordinal: int) -> str:
    return (
        saved.event_id
        + ":"
        + sha256(
            canonical_bytes(
                loads_strict(
                    TypeAdapter[UserEvent](UserEvent).dump_json(
                        saved.transition.events[ordinal].event
                    )
                )
            )
        ).hexdigest()
    )


def _existing_economic_history(history: _NativeFlatHistory) -> bool:
    if type(history) is not _NativeFlatHistory:
        raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_COMPLETE_HISTORY_REQUIRED")
    return any(
        saved is not None and (saved.revision != 1 or saved.transition.operation != "GENESIS")
        for saved in history.latest
    )


def _complete_restore_history(
    history: _NativeFlatHistory, settings: tuple[PaperSettings, ...]
) -> None:
    if (
        type(history) is not _NativeFlatHistory
        or history.scopes != tuple(row.scope for row in settings)
        or len(history.latest) != len(settings)
        or any(saved is None for saved in history.latest)
        or history.financial is None
        or history.risk is None
    ):
        raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_COMPLETE_RESTORE_PAIR_REQUIRED")


def _pristine_history(history: _NativeFlatHistory) -> None:
    # UNKNOWN is never interpreted as an empty ledger. The original same-Writer
    # census supplies every scope and has already verified mirrors/audit/pairs.
    if type(history) is not _NativeFlatHistory or len(history.scopes) != len(history.latest):
        raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_COMPLETE_HISTORY_REQUIRED")
    for saved in history.latest:
        if saved is None:
            continue
        transition = saved.transition
        if (
            saved.revision != 1
            or transition.operation != "GENESIS"
            or transition.operation_id != "GENESIS"
            or transition.expected_revision != 0
            or transition.orders
            or transition.fills
            or transition.events
            or transition.state.contexts
            or transition.state.wire_counter
        ):
            raise NativePaperFinancialUnavailableError(
                "PAPER_FINANCIAL_ENTRY_RESTORE_ADAPTER_UNAVAILABLE"
            )
        for row in transition.state.engines:
            allocation = row.native_allocation
            if (
                allocation is None
                or allocation.selected_leverage is not None
                or allocation.principal != 0
                or row.collateral != 0
                or row.quantity != 0
                or row.orders
                or row.algos
                or row.fills
                or row.income
                or row.funding_ids
                or row.budget
                or row.entry_price is not None
                or row.frame is not None
            ):
                raise NativePaperFinancialUnavailableError(
                    "PAPER_FINANCIAL_PRISTINE_GENESIS_REQUIRED"
                )
    cut = history.financial
    if cut is None:
        if any(row is not None for row in history.latest) or history.risk is not None:
            raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_ORIGINAL_PAIR_REQUIRED")
    elif (
        cut.inputs.intents
        or cut.inputs.reservation_ledger.items
        or cut.inputs.flows
        or cut.inputs.day_openings
        or cut.inputs.registered_authorities
        or cut.fill_ids
        or cut.income_ids
        or cut.settlements
    ):
        raise NativePaperFinancialUnavailableError(
            "PAPER_FINANCIAL_EXISTING_OBLIGATIONS_REQUIRE_ORIGINAL_ADAPTER"
        )
    if history.risk is not None and any(row is None for row in history.latest):
        raise NativePaperFinancialUnavailableError(
            "PAPER_FINANCIAL_RISK_ROOT_WITH_INCOMPLETE_GENESIS"
        )


def _economic_venue_binding(
    source: NativePaperFinancialSource, venue: PaperVenue, *, allow_closed: bool = False
) -> None:
    origin = _CHECK_SOURCE(source, allow_closed=allow_closed)
    if len(origin.bound) != 1:
        raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_VENUE_BINDING_REQUIRED")
    if not any(venue is owned for owned in origin.bound[0].venues):
        raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_ORIGINAL_VENUE_BINDING_CHANGED")


def _economic_bound(source: NativePaperFinancialSource) -> tuple[_SourceOrigin, _RuntimeBinding]:
    return _bound(source)


def _economic_borrow(reference: weakref.ReferenceType[object]) -> object:
    if type(reference) is not weakref.ReferenceType:
        raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_ORIGINAL_BORROW_REQUIRED")
    value = reference()
    if value is None:
        raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_BORROWED_OWNER_RETIRED")
    return value


def _economic_prices(binding: _EconomicBinding) -> dict[str, FunctionType]:
    """The bound contract-price owner's operations, after its own source join."""
    from trader.sys.service.paper_contract_prices import (  # noqa: PLC0415 -- Price owner imports this module's service package; no import-time cycle.
        NativePaperContractPrices,
    )

    originals = {
        name: cast("FunctionType", getattr(NativePaperContractPrices, name))
        for name in ("__init__", "latest", "require_source", "close")
    }
    owner = binding.owners
    originals["require_source"](binding.prices, owner.market, clock_bundle=owner.clock_bundle)
    return originals


def _economic_actor(
    binding: _EconomicBinding,
    *,
    source: NativePaperFinancialSource,
    worker: bool = False,
) -> tuple[_ActorOwner, ExecEngine, Mapping[str, FunctionType]]:
    _economic_venue_binding(source, binding.venue)
    protection = _protection_operation("actor_operations")(binding)
    if protection is not None:
        return cast("tuple[_ActorOwner, ExecEngine, Mapping[str, FunctionType]]", protection)
    from trader.sys.service.paper_order_records import (  # noqa: PLC0415 -- The records module imports this module; resolved after both exist.
        _NATIVE_PAPER_JOURNAL_ISSUER,
    )

    operations = _NATIVE_PAPER_JOURNAL_ISSUER.operations
    actor = binding.records
    owner = operations["_retiring_owned" if worker else "_owned"](actor)
    engine = operations["_engine"](actor, owner)
    if engine._writes is not binding.venue:
        raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_ORIGINAL_VENUE_WRITER_REQUIRED")
    return owner, engine, operations


def _setting_read_current(
    source: NativePaperFinancialSource, venue: PaperVenue, *, optional: bool = False
) -> _SettingRead | None:
    _origin, binding = _economic_bound(source)
    economic = binding.economic
    task = asyncio.current_task()
    context = None if economic is None or task is None else economic.setting_reads.get(task)
    if context is None and optional:
        return None
    if (
        economic is None
        or task is None
        or type(context) is not _SettingRead
        or context.binding is not economic
        or context.source() is not source
        or context.task() is not task
        or economic.venue is not venue
    ):
        raise NativePaperFinancialUnavailableError("PAPER_SETTING_READ_UNISSUED_CONTEXT")
    owner, _engine, methods = _economic_actor(economic, source=source)
    if methods["_system_stage"](economic.records, owner, task) is not context.stage:
        raise NativePaperFinancialUnavailableError("PAPER_SETTING_READ_ORIGINAL_STAGE_CHANGED")
    return context


def _economic_task_operation(
    source: NativePaperFinancialSource, venue: PaperVenue
) -> _EconomicOperation | None:
    origin = _CHECK_SOURCE(source)
    if len(origin.bound) != 1:
        return None
    economic: _EconomicBinding | None = _protection_operation("select_economic")(source)
    if economic is None:
        return None
    if venue is not economic.venue:
        return None
    task = asyncio.current_task()
    actual = None if task is None else economic.operations.get(task)
    return actual if type(actual) is _EconomicOperation else None


def _economic_transition_operation(
    source: NativePaperFinancialSource, transition: PaperTransition, *, allow_closed: bool = False
) -> _EconomicOperation | _MarketOperation | None:
    origin = _CHECK_SOURCE(source, allow_closed=allow_closed)
    if len(origin.bound) != 1:
        return None
    binding = origin.bound[0]
    matches = tuple(
        operation
        for economic in cast(
            "tuple[_EconomicBinding, ...]", _protection_operation("economic_bindings")(source)
        )
        for operation, _witness in economic.issued.values()
        if operation.phase.transition is transition or operation.phase.proposed is transition
    )
    if not matches:
        return None
    if len(matches) != 1:
        raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_AMBIGUOUS_TRANSITION")
    return _economic_issued(source, _paper(binding), matches[0])


def _economic_store_method(paper: PaperRepository, name: str) -> FunctionType:
    """SHIM-UNTIL-S10: paper_protection_source reads Store methods by name."""
    return cast("FunctionType", getattr(type(paper), name))


def _economic_barrier(paper: PaperRepository, writer: WriterConnection) -> None:
    paper._home(writer)
    if writer.transaction_active:
        raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_PHYSICAL_BARRIER_REQUIRED")


def _financial_root_changed(repository: NativePaperRiskRepository, before: object) -> bool:
    """Financial Root content moved; a volatile clock/market publication never counts.

    Callers pair this with the machine CAS (or the predecessor digest), which
    changes on every journal or economic FULL even when these parts do not.
    """
    current, previous = repository._capture_root(), cast("_Root", before)
    return current.head != previous.head or any(
        getattr(current, name) is not getattr(previous, name) for name in _FINANCIAL_ROOT_PARTS
    )


@overload
def _economic_issued(
    source: NativePaperFinancialSource, paper: PaperRepository, operation: _EconomicOperation
) -> _EconomicOperation: ...


@overload
def _economic_issued(
    source: NativePaperFinancialSource, paper: PaperRepository, operation: _MarketOperation
) -> _MarketOperation: ...


@overload
def _economic_issued(
    source: NativePaperFinancialSource, paper: PaperRepository, operation: object
) -> _EconomicOperation | _MarketOperation: ...


def _economic_issued(
    source: NativePaperFinancialSource, paper: PaperRepository, operation: object
) -> _EconomicOperation | _MarketOperation:
    """Closed operation custody only; no caller freshness or executable grant."""
    if type(operation) is _MarketOperation:
        return _market_issued(source, paper, operation)
    origin = _CHECK_SOURCE(source, allow_closed=True)
    if len(origin.bound) != 1 or type(operation) is not _EconomicOperation:
        raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_ISSUED_OPERATION_REQUIRED")
    binding = origin.bound[0]
    economic: _EconomicBinding | None = _protection_operation("select_economic")(source, operation)
    if economic is None or binding.paper() is not paper:
        raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_SAME_STORE_REQUIRED")
    issued = economic.issued.get(id(operation))
    if (
        issued is None
        or issued[0] is not operation
        or operation.source() is not source
        or operation.binding is not economic
    ):
        raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_OPERATION_ORIGIN_CHANGED")
    return operation


def _economic_worker_current(
    source: NativePaperFinancialSource,
    operation: _EconomicOperation | _MarketOperation,
    writer: WriterConnection,
) -> None:
    """Recheck the captured caller on the worker; never infer a worker Task grant."""
    if type(operation) is _MarketOperation:
        _market_current(source, operation, writer=writer)
        return
    if not isinstance(operation, _EconomicOperation):
        raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_ISSUED_OPERATION_REQUIRED")
    origin, _binding = _economic_bound(source)
    if _protection_operation("select_economic")(source, operation) is not operation.binding:
        raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_OWNER_CHANGED")
    actor_owner, _engine, _methods = _economic_actor(operation.binding, source=source, worker=True)
    if operation.entry_cancel is not None:
        paper_entry_cancel.check_operation(operation)
    if operation.protection is not None:
        _protection_operation("check_economic_stage")(source, operation)
    if operation.setting is not None:
        _setting_parent_worker(operation, writer)
    repository = actor_owner.repository
    if repository.machine_snapshot() is not operation.machine_before:
        raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_INSTALLED_MACHINE_CHANGED")
    if (
        operation.phase.revoked
        or operation.caller.done()
        or operation.caller.cancelling()
        or origin.clock.monotonic_ns() >= operation.deadline_ns
        or actor_owner.state.tasks.get(operation.caller) is not operation.actor_lease
        or _financial_root_changed(repository, operation.before)
        or repository._digest != operation.previous_digest
        or repository._configuration is not operation.configuration_epoch
        or repository.paper_configuration(RiskBook.PAPER) is not operation.configuration
        or not operation.binding.venue._lock.locked()
    ):
        raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_PREEFFECT_CURRENTNESS_LOST")
    if (
        operation.setting is None
        and operation.protection is None
        and operation.entry_cancel is None
        and _primary_dispatch_restriction(operation, repository, origin.clock) is not None
    ):
        raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_CURRENT_RESTRICTION")


def _primary_dispatch_restriction(
    operation: _EconomicOperation, repository: NativePaperRiskRepository, clock: SystemClock
) -> str | None:
    """What NOW forbids this PRIMARY dispatch at its TX2 send point, by content (OQ6).

    The same dispatch subset the TX1 lease, claim and Work run (commit_admission's
    current_restriction): a usable clock, the approval's validity, the CURRENT global and
    symbol quality verdicts and the scope's kill state, on the Root the Writer sees now with
    one corrected moment sampled here. It is None for an answer that is not an executable risk
    increase, and it is never called for protection, setting, cancel, O2 or RESTART work, so
    NO_TRADE never blocks a protective stop. The price band is the entry planner's own cap at
    TX1 (check_entry_cap); the order is a LIMIT, so a later move never fills it beyond that limit.
    """
    known = cast("DecisionReceipt", operation.receipt)
    if known.answer.verdict.effect is not IntentEffect.RISK_INCREASING:
        return None  # A reducing or protective answer is never restricted here.
    binding = known.context
    if binding is None:
        return "DECISION_CONTEXT_REQUIRED"
    context = bound_decision_context(binding)  # DECODE-ONCE-AT-BOUNDARY-20261121
    if type(context) is not DecisionContextV3:
        # As at TX1: an approval without its retained v3 context refuses its dispatch.
        return "DECISION_CONTEXT_REQUIRED"
    current = repository._capture_root()
    return current_restriction(context, known.answer, current, commit_moment(current, clock))


def _economic_operation_current(
    source: NativePaperFinancialSource, venue: PaperVenue
) -> _EconomicOperation:
    origin, binding = _economic_bound(source)
    economic: _EconomicBinding | None = _protection_operation("select_economic")(source)
    task = asyncio.current_task()
    if economic is None or venue is not economic.venue or task is None:
        raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_ACTUAL_OPERATION_REQUIRED")
    operation = economic.operations.get(task)
    if type(operation) is not _EconomicOperation:
        raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_UNISSUED_OPERATION")
    _economic_issued(source, _paper(binding), operation)
    _economic_venue_binding(source, venue)
    if (
        operation.phase.task is not task
        or operation.phase.revoked
        or operation.caller.done()
        or operation.caller.cancelling()
        or origin.clock.monotonic_ns() >= operation.deadline_ns
        or not venue._lock.locked()
    ):
        raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_OPERATION_REVOKED")
    if operation.entry_cancel is not None:
        paper_entry_cancel.check_operation(operation)
    if operation.protection is not None:
        _protection_operation("check_economic_stage")(source, operation)
    actor_owner, _engine, _methods = _economic_actor(economic, source=source)
    # An economic FULL keeps the financial Root parts and the risk digest but
    # always installs a new machine snapshot, so the machine CAS is what sees a
    # fill (the operation's own included, as the old Root-pointer check did).
    if (
        actor_owner.state.tasks.get(operation.caller) is not operation.actor_lease
        or _financial_root_changed(actor_owner.repository, operation.before)
        or actor_owner.repository._digest != operation.previous_digest
        or actor_owner.repository.machine_snapshot() is not operation.machine_before
    ):
        raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_ORIGINAL_CALLER_OR_ROOT_CHANGED")
    return operation


# SHIM-UNTIL-S10: paper_protection_source reads these field names.
_ECONOMIC_OPERATION_FIELDS = tuple(_EconomicOperation.__annotations__)


def _market_pending_issued(source: NativePaperFinancialSource, pending: object) -> _MarketPending:
    origin = _CHECK_SOURCE(source, allow_closed=True)
    if type(pending) is not _MarketPending or len(origin.bound) != 1:
        raise NativePaperFinancialUnavailableError("PAPER_MARKET_ISSUED_PENDING_REQUIRED")
    task = pending.phase.task
    if (
        task is None
        or pending.source() is not source
        or origin.bound[0].economic is not pending.binding
        or origin.bound[0].runtime() is not pending.runtime
        or pending.binding.market_pending.get(task) is not pending
    ):
        raise NativePaperFinancialUnavailableError("PAPER_MARKET_PENDING_ORIGIN_CHANGED")
    return pending


def _market_pending_permission(source: NativePaperFinancialSource, pending: _MarketPending) -> None:
    _market_pending_issued(source, pending)
    origin, binding = _economic_bound(source)
    owner, _engine, _methods = _economic_actor(pending.binding, source=source)
    if (
        binding.runtime() is not pending.runtime
        or pending.phase.task is not asyncio.current_task()
        or pending.caller.done()
        or pending.caller.cancelling()
        or pending.phase.revoked
        or origin.clock.monotonic_ns() >= pending.deadline_ns
        or owner.repository._configuration is not pending.epoch
    ):
        raise NativePaperFinancialUnavailableError("PAPER_MARKET_ADMISSION_CHANGED")


def _market_pending_current(source: NativePaperFinancialSource, pending: _MarketPending) -> None:
    _market_pending_permission(source, pending)
    owner, _engine, methods = _economic_actor(pending.binding, source=source)
    if (
        _financial_root_changed(owner.repository, pending.before)
        or methods["_snapshot"](pending.actor) is not pending.machine
    ):
        raise NativePaperFinancialUnavailableError("PAPER_MARKET_ADMISSION_CHANGED")


def _market_task_operation(
    source: NativePaperFinancialSource, venue: PaperVenue
) -> _MarketOperation | None:
    origin = _CHECK_SOURCE(source)
    if len(origin.bound) != 1 or origin.bound[0].economic is None:
        return None
    economic = origin.bound[0].economic
    if economic.venue is not venue:
        return None
    task = asyncio.current_task()
    actual = None if task is None else economic.operations.get(task)
    return actual if type(actual) is _MarketOperation else None


def _market_issued(
    source: NativePaperFinancialSource, paper: PaperRepository, operation: object
) -> _MarketOperation:
    origin = _CHECK_SOURCE(source, allow_closed=True)
    if type(operation) is not _MarketOperation or len(origin.bound) != 1:
        raise NativePaperFinancialUnavailableError("PAPER_MARKET_ISSUED_OPERATION_REQUIRED")
    binding = origin.bound[0]
    economic = binding.economic
    if economic is None or binding.paper() is not paper:
        raise NativePaperFinancialUnavailableError("PAPER_MARKET_SAME_STORE_REQUIRED")
    issued = economic.issued.get(id(operation))
    if (
        issued is None
        or issued[0] is not operation
        or operation.source() is not source
        or operation.binding is not economic
    ):
        raise NativePaperFinancialUnavailableError("PAPER_MARKET_OPERATION_ORIGIN_CHANGED")
    _market_pending_issued(source, operation.pending)
    if operation.pending.phase is not operation.phase:
        raise NativePaperFinancialUnavailableError("PAPER_MARKET_PENDING_OPERATION_CHANGED")
    return operation


def _market_current(
    source: NativePaperFinancialSource,
    operation: _MarketOperation,
    *,
    writer: WriterConnection | None = None,
) -> None:
    origin, binding = _economic_bound(source)
    _market_issued(source, _paper(binding), operation)
    owner, _engine, _methods = _economic_actor(
        operation.binding, source=source, worker=writer is not None
    )
    repository = owner.repository
    _economic_prices(operation.binding)
    if writer is not None:
        if writer.transaction_active or not _paper(binding).owner.audit_connection_is_owned(writer):
            raise NativePaperFinancialUnavailableError("PAPER_MARKET_ORIGINAL_WRITER_REQUIRED")
    elif operation.phase.task is not asyncio.current_task():
        raise NativePaperFinancialUnavailableError("PAPER_MARKET_RETAINED_TASK_REQUIRED")
    if (
        binding.economic is not operation.binding
        or operation.phase.revoked
        or operation.caller.done()
        or operation.caller.cancelling()
        or origin.clock.monotonic_ns() >= operation.deadline_ns
        or _financial_root_changed(repository, operation.before)
        or repository.machine_snapshot() is not operation.machine_before
        or repository._digest != operation.previous_digest
        or repository._configuration is not operation.configuration_epoch
        or repository.paper_configuration(RiskBook.PAPER) is not operation.configuration
        or not operation.binding.venue._lock.locked()
    ):
        raise NativePaperFinancialUnavailableError("PAPER_MARKET_PREEFFECT_CURRENTNESS_LOST")


def _physical_operation_current(
    source: NativePaperFinancialSource, venue: PaperVenue
) -> _EconomicOperation | _MarketOperation:
    market = _market_task_operation(source, venue)
    if market is not None:
        _market_current(source, market)
        return market
    return _economic_operation_current(source, venue)


def _setting_unconfirmed(machine: object, key: InstrumentKey) -> bool:
    # Called only on the actual original actor-installed machine, never DTO authority.
    snapshot = cast("NativePaperMachineSnapshot", machine)
    states = dict(snapshot.dispatch_states)
    for dispatch, body in snapshot.dispatches:
        if dispatch.purpose is DispatchPurpose.SETTING_LEVERAGE and states.get(dispatch) in {
            "CREATED",
            "SENT",
        }:
            record = DispatchRecord.from_body(loads_strict(body.encode("ascii")))
            if record.instrument == key:
                return True
    return False


def _setting_parent(operation: _EconomicOperation) -> IntakeResult:
    source = operation.source()
    if source is None or operation.setting is None:
        raise NativePaperFinancialUnavailableError("PAPER_SETTING_ACTUAL_PARENT_REQUIRED")
    owner, _engine, methods = _economic_actor(operation.binding, source=source)
    stage = cast("_SystemStage", methods["_system_stage"](operation.actor, owner, operation.caller))
    if stage is not operation.setting or operation.receipt is not stage.inputs.held:
        raise NativePaperFinancialUnavailableError("PAPER_SETTING_ORIGINAL_PARENT_CHANGED")
    return stage.inputs.held


def _setting_parent_worker(operation: _EconomicOperation, writer: WriterConnection) -> IntakeResult:
    """Original parent DATA only after actual operation and physical Writer custody."""
    source = operation.source()
    paper = operation.binding.owners.binding.paper()
    if source is None or paper is None:
        raise NativePaperFinancialUnavailableError("PAPER_SETTING_ORIGINAL_WORKER_OWNER_REQUIRED")
    _economic_issued(source, paper, operation)
    if not paper.owner.audit_connection_is_owned(writer) or operation.phase.revoked:
        raise NativePaperFinancialUnavailableError("PAPER_SETTING_ORIGINAL_WORKER_REQUIRED")
    owner, _engine, methods = _economic_actor(operation.binding, source=source, worker=True)
    context = operation.binding.setting_reads.get(operation.caller)
    if (
        type(context) is not _SettingRead
        or context.source() is not source
        or context.task() is not operation.caller
        or context.binding is not operation.binding
        or context.stage is not operation.setting
    ):
        raise NativePaperFinancialUnavailableError("PAPER_SETTING_ORIGINAL_WORKER_CONTEXT_CHANGED")
    stage = cast(
        "_SystemStage",
        methods["_system_stage"](
            operation.actor, owner, operation.caller, metadata_owner=context.stage
        ),
    )
    if operation.receipt is not stage.inputs.held:
        raise NativePaperFinancialUnavailableError("PAPER_SETTING_ORIGINAL_PARENT_CHANGED")
    return stage.inputs.held


def _economic_known(root: object, record: DispatchRecord) -> DecisionReceipt:
    """Read the original dispatched reservation/retained answer, never caller approval DATA."""
    book = cast("Any", root).books[RiskBook.PAPER]
    items = tuple(
        item
        for item in book.ledger.items
        if item.binding is not None
        and item.binding.key == record.instrument
        and item.binding.client_order_id == record.client_id
        and item.spec.original.intent_id == record.key.intent_id
    )
    if len(items) != 1:
        raise NativePaperFinancialUnavailableError(
            "PAPER_ECONOMIC_ORIGINAL_DISPATCHED_HOLD_REQUIRED"
        )
    reservation = items[0].spec.original.reservation_id
    receipts = tuple(
        receipt
        for receipt in cast("Any", root).receipts.values()
        if type(receipt) is DecisionReceipt
        and receipt.request.intent.intent_id == record.key.intent_id
        and receipt.answer.approval is not None
        and receipt.answer.approval.reservation_id == reservation
    )
    if len(receipts) != 1:
        raise NativePaperFinancialUnavailableError(
            "PAPER_ECONOMIC_ORIGINAL_APPROVAL_RECEIPT_REQUIRED"
        )
    known = receipts[0]
    approval = known.answer.approval
    if approval is None or approval.provenance is None:
        raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_SEALED_APPROVAL_REQUIRED")
    approval.verify()
    if (
        approval.book is not RiskBook.PAPER
        or approval.symbol != record.instrument.symbol
        or approval.venue is not record.scope.segment
        or approval.provenance.origin.value != record.origin.value
        or known.context is None
        or not known.records
    ):
        raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_APPROVAL_IDENTITY_CHANGED")
    anchored = cast("Any", root).contexts.get(known.records[-1].record_hash)
    if (
        anchored is None
        or anchored.context_hash != known.context.context_hash
        or anchored.context_bytes != known.context.context_bytes
        or anchored.record_bytes != known.records[-1].to_json().encode("ascii")
    ):
        raise NativePaperFinancialUnavailableError(
            "PAPER_ECONOMIC_ORIGINAL_CONTEXT_ANCHOR_REQUIRED"
        )
    return known


def _same_completed_roundtrips(
    before: tuple[PaperCompletedRoundtrip, ...], after: tuple[PaperCompletedRoundtrip, ...]
) -> bool:
    """Cash carriers move to each cut's root; unchanged completed money facts do not."""
    return len(before) == len(after) and all(
        old.net_usd_terms.fraction() == new.net_usd_terms.fraction()
        and new.model_copy(update={"net_usd_terms": old.net_usd_terms}) == old
        for old, new in zip(before, after, strict=True)
    )


def _opening_initial_risk(
    financial: PaperFinancialCut,
    row: PaperCompletedRoundtrip,
    leg: PaperRoundtripOpening,
    spec: InstrumentRiskSpec,
    stop: Decimal,
) -> Fraction:
    """EX-33/GLOSSARY R: one executed leg's initial stop distance times actual size.

    Actual fees/funding belong to terminal net PnL. A whole-position ADD sizing
    verdict, a later stop, and unfilled requested quantity never enter this amount.
    """
    engines = tuple(
        engine
        for state in financial.states
        for engine in state.engines
        if engine.profile.key == row.key
    )
    if len(engines) != 1 or spec.key != row.key:
        raise paper_recovery.NativePaperRecoveryHeldError(
            "PAPER_OUTCOME_ORIGINAL_FILL_INSTRUMENT_REQUIRED"
        )
    engine = engines[0]
    fills = tuple(
        fill
        for ordinal, fill in enumerate(engine.fills, 1)
        if f"PAPERF-{row.key.text}-{ordinal}" == leg.fill_id
    )
    if len(fills) != 1:
        raise paper_recovery.NativePaperRecoveryHeldError("PAPER_OUTCOME_ORIGINAL_FILL_REQUIRED")
    fill = fills[0]
    orders = tuple(order for order in engine.orders if order.order_id == fill.order_id)
    if (
        len(orders) != 1
        or orders[0].request.dispatch_key != leg.dispatch_key
        or orders[0].request.client_id != leg.client_order_id
        or orders[0].request.side is not row.direction
        or fill.utc_ns != leg.utc_ns
        or leg.quantity > fill.quantity
        or engine.profile.qty_unit is not spec.quantity_unit
        or spec.quantity_unit not in {QuantityUnit.BASE, QuantityUnit.CONTRACT_LINEAR}
        or Fraction(stop) % Fraction(spec.tick) != 0
    ):
        raise paper_recovery.NativePaperRecoveryHeldError(
            "PAPER_OUTCOME_ORIGINAL_FILL_STOP_JOIN_REQUIRED"
        )
    multiplier = Decimal(1) if spec.quantity_unit is QuantityUnit.BASE else spec.contract_value
    if multiplier is None or multiplier != engine.profile.contract_value:
        raise paper_recovery.NativePaperRecoveryHeldError(
            "PAPER_OUTCOME_ORIGINAL_CONTRACT_MULTIPLIER_REQUIRED"
        )
    sign = 1 if row.direction is Side.BUY else -1
    distance = sign * (Fraction(fill.price) - Fraction(stop))
    risk = distance * Fraction(leg.quantity) * Fraction(multiplier)
    if risk <= 0:
        raise paper_recovery.NativePaperRecoveryHeldError(
            "PAPER_OUTCOME_POSITIVE_INITIAL_STOP_RISK_REQUIRED"
        )
    return risk


def _initial_entry_share(
    row: PaperCompletedRoundtrip, approved_fraction: Decimal | None, approved_quantity: Decimal
) -> Fraction:
    """RK-54 retains the original NEW plan's actually filled share, including costs.

    Later fills of that same original dispatch count; ADD plans never replace the
    trade's entry equity or its initial planned fraction. Unfilled risk is absent.
    """
    if approved_fraction is None or approved_fraction <= 0 or approved_quantity <= 0:
        raise paper_recovery.NativePaperRecoveryHeldError(
            "PAPER_OUTCOME_POSITIVE_ORIGINAL_ENTRY_RISK_REQUIRED"
        )
    initial = row.opening_legs[0].dispatch_key
    filled = sum(
        (Fraction(leg.quantity) for leg in row.opening_legs if leg.dispatch_key == initial),
        Fraction(0),
    )
    if not 0 < filled <= Fraction(approved_quantity):
        raise paper_recovery.NativePaperRecoveryHeldError(
            "PAPER_OUTCOME_EXECUTED_OPENING_EXCEEDS_ORIGINAL_APPROVAL"
        )
    return Fraction(approved_fraction) * filled / Fraction(approved_quantity)


def _completed_outcome(
    row: PaperCompletedRoundtrip,
    initial_risk: Fraction,
    entry_risk_fraction: Fraction,
    strategy: str,
) -> TradeOutcome:
    """Materialize joined calculation DATA; only the existing Source/FULL publishes it."""
    if row.peak_quantity is None:
        raise paper_recovery.NativePaperRecoveryHeldError(
            "PAPER_OUTCOME_ORIGINAL_PEAK_HOLDING_REQUIRED"
        )
    if initial_risk <= 0:
        raise paper_recovery.NativePaperRecoveryHeldError(
            "PAPER_OUTCOME_POSITIVE_INITIAL_STOP_RISK_REQUIRED"
        )
    share = _on_grid(entry_risk_fraction, RATIO_QUANTUM)
    if share <= 0:
        raise paper_recovery.NativePaperRecoveryHeldError(
            "PAPER_OUTCOME_POSITIVE_ORIGINAL_ENTRY_RISK_REQUIRED"
        )
    net = cash_scalar(row.net_usd_terms)
    return TradeOutcome(
        trade_ref=row.trade_ref,
        book=RiskBook.PAPER,
        strategy_version_id=strategy,
        symbol=row.key.symbol,
        venue=row.key.segment,
        direction=PositionDirection.LONG if row.direction is Side.BUY else PositionDirection.SHORT,
        quantity=row.peak_quantity,
        risk_fraction=share,
        r_net=_on_grid(Fraction(net) / initial_risk, RATIO_QUANTUM),
        pnl_net=net,
        opened_utc_ns=row.opened_utc_ns,
        closed_utc_ns=row.closed_utc_ns,
    )


def _completed_trade_outcomes(
    root: _Root, financial: PaperFinancialCut, machine: NativePaperMachineSnapshot
) -> tuple[TradeOutcome, ...]:
    """Join completed native money facts to each leg's original admitted risk plan.

    This runs in the existing Writer census job. Restored context bytes are decoded
    there by the existing boundary reader, never on the service event loop.
    """
    completed = financial.completed_roundtrips
    if completed is None:
        raise paper_recovery.NativePaperRecoveryHeldError(
            "PAPER_OUTCOME_COMPLETE_ROUNDTRIP_HISTORY_REQUIRED"
        )
    dispatches = dict(machine.dispatches)
    dispatched: dict[DispatchKey, Fraction] = {}
    admitted: dict[str, Fraction] = {}
    outcomes = []
    for row in sorted(completed, key=lambda item: (item.closed_utc_ns, item.trade_ref)):
        planned = Fraction(0)
        entry_share: Fraction | None = None
        strategy: str | None = None
        for leg in row.opening_legs:
            raw = dispatches.get(leg.dispatch_key)
            if raw is None:
                raise paper_recovery.NativePaperRecoveryHeldError(
                    "PAPER_OUTCOME_ORIGINAL_OPENING_DISPATCH_REQUIRED"
                )
            record = DispatchRecord.from_body(loads_strict(raw.encode("ascii")))
            if (
                record.key != leg.dispatch_key
                or record.key.purpose is not DispatchPurpose.PRIMARY
                or record.scope.book is not RiskBook.PAPER
                or record.instrument != row.key
                or record.client_id != leg.client_order_id
                or record.trade_id not in {None, row.trade_ref}
                or record.side is not row.direction
                or record.quantity is None
                or record.reduce_only
                or record.safety_exit
            ):
                raise paper_recovery.NativePaperRecoveryHeldError(
                    "PAPER_OUTCOME_ORIGINAL_OPENING_IDENTITY_REQUIRED"
                )
            known = _economic_known(root, record)
            binding, approval, verdict = known.context, known.answer.approval, known.answer.verdict
            if binding is None or approval is None:
                raise paper_recovery.NativePaperRecoveryHeldError(
                    "PAPER_OUTCOME_ORIGINAL_RISK_PLAN_REQUIRED"
                )
            original = bound_decision_context(binding)
            data = original.payload.decision
            intent = data.intent
            # A NEW primary is journaled before the trade exists. Its admitted
            # intent determines the trade ID; an ADD carries that ID explicitly.
            trade_ref = (
                "trd_" + intent.intent_id.removeprefix("ti_")
                if intent.trade_ref == NEW_TRADE
                else intent.trade_ref
            )
            if (
                intent != known.request.intent
                or original.payload.expected_answer != known.answer
                or intent.instrument_key != row.key
                or trade_ref != row.trade_ref
                or (entry_share is None and intent.trade_ref != NEW_TRADE)
                or approval.side is not row.direction
                or approval.quantity != verdict.approved_quantity
                or data.inputs.now_utc_ns > leg.utc_ns
                or (strategy is not None and strategy != intent.strategy_version_id)
            ):
                raise paper_recovery.NativePaperRecoveryHeldError(
                    "PAPER_OUTCOME_ORIGINAL_STRATEGY_LINEAGE_REQUIRED"
                )
            strategy = intent.strategy_version_id
            paying = equity_for_sizing(
                data.inputs,
                RiskScope.of_venue(row.key.venue),
                data.policy.book_terms.restore(),
            )
            base = base_equity(
                paying,
                book=RiskBook.PAPER,
                stage=data.policy.live_stage,
                limits=data.limits,
                reference_capital=data.policy.reference_equity,
            )
            spec = data.inputs.instrument(row.key)
            if base <= 0 or spec is None or spec.tick != approval.price_tick:
                raise paper_recovery.NativePaperRecoveryHeldError(
                    "PAPER_OUTCOME_POSITIVE_ORIGINAL_RISK_REQUIRED"
                )
            if entry_share is None:
                entry_share = _initial_entry_share(
                    row, verdict.max_loss_fraction, approval.quantity
                )
            quantity = Fraction(leg.quantity)
            dispatched[record.key] = dispatched.get(record.key, Fraction(0)) + quantity
            admitted[approval.approval_hash] = (
                admitted.get(approval.approval_hash, Fraction(0)) + quantity
            )
            if dispatched[record.key] > Fraction(record.quantity) or admitted[
                approval.approval_hash
            ] > Fraction(approval.quantity):
                raise paper_recovery.NativePaperRecoveryHeldError(
                    "PAPER_OUTCOME_EXECUTED_OPENING_EXCEEDS_ORIGINAL_APPROVAL"
                )
            planned += _opening_initial_risk(financial, row, leg, spec, approval.stop.trigger_price)
        if entry_share is None or strategy is None or planned <= 0:
            raise paper_recovery.NativePaperRecoveryHeldError(
                "PAPER_OUTCOME_POSITIVE_ORIGINAL_RISK_REQUIRED"
            )
        outcomes.append(_completed_outcome(row, planned, entry_share, strategy))
    return tuple(outcomes)


def _primary_query_order() -> Callable[..., Awaitable[OrderEvidence | None]]:
    """SHIM-UNTIL-S11: the Store declaration records this name; it is the query tool."""
    return _query_order


def _primary_query_failure_kind(
    markers: tuple[str, ...], *, reaped: bool
) -> Literal["COMMITTED_THEN_REFUSED", "NOT_SENT", "UNKNOWN"]:
    """Pure classification DATA; only the original registry supplies product markers."""
    if "RECEIPT" in markers or "COMMITTED" in markers:
        return "COMMITTED_THEN_REFUSED"
    if reaped and (not markers or markers == ("ENTERED", "ROLLED_BACK")):
        return "NOT_SENT"
    return "UNKNOWN"


def _primary_query_terminal_state(
    *,
    fresh: bool,
    verified: bool,
    remaining: tuple[PaperPrimaryEffectDebt, ...],
    unknown_working: tuple[DispatchKey, ...],
) -> Literal["READY", "HELD"]:
    """Pure terminal DATA; Source supplies the actual original final census."""
    return "READY" if fresh and verified and not remaining and not unknown_working else "HELD"


def _native_quote_actual_adapter(
    gateway: FunctionType, kind: type[object], source_context: FunctionType
) -> FunctionType:
    error = NativePaperFinancialUnavailableError

    def actual(
        repository: NativePaperRiskRepository, owner: object, name: str
    ) -> tuple[object, ...]:
        # The Source/world join (require_native_quote_consumer) runs on every call.
        gateway(repository, owner, name)
        if type(owner) is not kind:
            raise error("PAPER_QUOTE_ORIGINAL_CONSUMER_REQUIRED")
        source, hub = cast("Any", owner)._source, cast("Any", owner)._hub
        native = source_context(source)
        if native is None or native.repository_owner is not repository:
            raise error("PAPER_QUOTE_ORIGINAL_OWNER_REQUIRED")
        read, validate = (
            type(source).quote_statistics_24h_snapshot,
            type(source)._validate_quote_statistics_24h_read,
        )
        return source, hub, read, validate

    return cast("FunctionType", actual)


def _native_quote_refresh_adapter(actual: FunctionType) -> FunctionType:
    key_kind = InstrumentKey
    native_usdm = ContractVenue.USD_M
    error = NativePaperFinancialUnavailableError

    async def refresh(
        repository: NativePaperRiskRepository, owner: object, key: InstrumentKey
    ) -> HubQuoteStatistics24hRead:
        source, hub, read, validate = actual(repository, owner, "refresh")
        if type(key) is not key_kind:
            raise error("PAPER_QUOTE_ORIGINAL_INSTRUMENT_REQUIRED")
        require_binance_segment(key.segment)
        if key.segment is not native_usdm:
            raise error("PAPER_QUOTE_ORIGINAL_INSTRUMENT_REQUIRED")
        reading: HubQuoteStatistics24hRead = await read(source, key.symbol)
        current_source, current_hub, _current_read, _current_validate = actual(
            repository, owner, "refresh"
        )
        if current_source is not source or current_hub is not hub:
            raise error("PAPER_QUOTE_ORIGINAL_OWNER_REQUIRED")
        validate(source, reading)
        return reading

    return cast("FunctionType", refresh)


def _native_quote_quote_adapter(actual: FunctionType, kind: type[object]) -> FunctionType:
    """Raw quote currency and price AS REPORTED at exchange closeTime, never trade-event time."""
    key_kind = InstrumentKey
    native_usdm = ContractVenue.USD_M
    corrected_kind, quote_kind = RepositoryClock, MarketQuote
    mark_kind, volume_kind, top_kind = MarkSample, VolumeSample, TopSample
    quality_of, liquidity_source, factor = SymbolQuality.of, LiquiditySource.MARKET_VIEW, NS_PER_MS
    del kind

    def receipt_utc(now: int, after: int, received: int | None) -> int | None:
        if received is None or received < 0 or received > after:
            return None
        converted = now - (after - received)
        return None if converted < 0 else converted

    def quote(
        repository: NativePaperRiskRepository, owner: object, key: InstrumentKey
    ) -> MarketQuote | None:
        source, hub, _read, validate = actual(repository, owner, "quote")
        if type(key) is not key_kind:
            return None
        require_binance_segment(key.segment)
        reading = cast("Any", owner)._cache.get(key.symbol) if key.segment is native_usdm else None
        if reading is None:
            return None
        validate(source, reading)
        clock = cast("Any", owner)._clock
        before = clock.monotonic_ns()
        now = corrected_kind(repository).now_utc_ns()
        after = clock.monotonic_ns()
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
        view = cast("Any", hub).view
        snapshot = view.symbol(key.symbol)
        quality = view.verdict(key.symbol)
        validate(source, reading)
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
            else top_kind(
                best_bid=top.bid,
                best_ask=top.ask,
                as_of_utc_ns=top_at,
            ),
            impact=None,
        )

    return cast("FunctionType", quote)


_NATIVE_QUOTE_ACTUAL = _native_quote_actual_adapter(
    _require_native_paper_system_execution(
        _NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION, "_native_quote_consumer_operation"
    ),
    native_quote_owner.NativeMarketQuotes,
    cast("FunctionType", _contract_source_context),
)
_NATIVE_QUOTE_REFRESH = _native_quote_refresh_adapter(_NATIVE_QUOTE_ACTUAL)
_NATIVE_QUOTE_QUOTE = _native_quote_quote_adapter(
    _NATIVE_QUOTE_ACTUAL, native_quote_owner.NativeMarketQuotes
)


def _protection_operation(name: str) -> FunctionType:
    """The protection Source operation ``name`` (late import: it imports this module)."""
    from trader.sys.service import paper_protection_source  # noqa: PLC0415 -- Imported at this module's EOF; no import-time cycle.

    return cast("FunctionType", getattr(paper_protection_source, name))
