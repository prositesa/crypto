"""Closed native PAPER bootstrap and retained original economic source.

The actual Core/public producer owns policy, seed and funding provenance. Only
an original PRIMARY or distinct SETTING actor Task with actual SENT/P4 custody
may request its bounded native operation. Physical FULL accounting/install
survives observer withdrawal; no ACK, default runtime or LIVE grant is issued.
"""

# ruff: noqa: SLF001, TRY301 -- Fixed original composition; cleanup retains real loan failures.

from __future__ import annotations

import asyncio
import sys
import weakref
from contextlib import AsyncExitStack
from dataclasses import dataclass, field
from decimal import Decimal
from fractions import Fraction
from hashlib import sha256
from threading import Lock
from types import AsyncGeneratorType, FunctionType, MethodType, ModuleType, TracebackType
from typing import TYPE_CHECKING, Any, ClassVar, Literal, cast, overload

from pydantic import TypeAdapter

from trader.adapters.paper.market import PaperMarket
from trader.adapters.paper.settings import PaperSettings
from trader.adapters.paper.state import PaperOperationClock
from trader.adapters.paper.venue import (
    _NATIVE_FLAT_VENUE_DECLARATION,
    _NATIVE_PAPER_ECONOMIC_VENUE_CODES,
    PaperVenue,
)
from trader.adapters.paper.wire import HashFaultSource, PaperWire
from trader.admin.ctl.market_real_wiring import AsyncioWaiter
from trader.admin.ctl.market_source import BinanceMarketSource
from trader.admin.ctl.virtual_account import _LOCAL_FUNCTIONS
from trader.admin.ctl.virtual_account import _LOCAL_FUNCTIONS as _SEGMENT_LOCAL_FUNCTIONS
from trader.admin.ctl.virtual_account import _NATIVE_GLOBALS as _SEGMENT_NATIVE_GLOBALS
from trader.config.keys import (
    DATA_MAX_AGE_MARK_MS,
    DATA_VERIFY_MAX_AGE_S,
    PAPER_FAULT_RATE,
    PAPER_IMPACT_COEFFICIENT,
    PAPER_LATENCY_SOURCE,
    PAPER_QUEUE_AHEAD_FACTOR,
    PAPER_SEED,
    PHASE_5_JOURNAL_KEYS,
)
from trader.config.settings import Settings
from trader.execution.dispatch import (
    _DISPATCH_BINDING_CHECK,
    _DISPATCH_BINDING_CHECK_ROLE,
    _DISPATCH_BINDING_KIND,
    _DISPATCH_BINDING_LAYOUT,
    _DISPATCH_BINDING_ORIGINALS,
    _DispatchBindingOriginals,
    send_window,
)
from trader.execution.dispatch import (
    _bind as _dispatch_bind,
)
from trader.execution.dispatch import (
    _write as _dispatch_write,
)
from trader.execution.tools import query_order as _query_order
from trader.recon.recovery import _NATIVE_PAPER_RESTORE_ORIGINALS
from trader.risk import native_paper as native_quote_owner
from trader.risk.inputs import MarketQuote, RepositoryClock
from trader.risk.memory_store import DecisionReceipt, InvalidCommit, PreparedStateEvents
from trader.risk.native_paper import (
    _JOURNAL_ISSUER_CHECK,
    _JOURNAL_ISSUER_CLASS,
    _NATIVE_PAPER_JOURNAL_ORIGINALS,
    _NATIVE_PAPER_READ_ORIGINALS,
    _NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION,
    NativePaperPrimaryQueryPreQueueDeadlineError,
    _economic_backend_originals,
    _journal_issuer_definition,
    _journal_repository_definition,
    _native_paper_issuer,
    _OriginCheck,
    _require_native_paper_system_execution,
)
from trader.risk.paper_config import PaperConfigurationUnavailable, _native_configuration_source
from trader.risk.paper_prepared import _entry_plan_metadata, _runtime_capture, _surface
from trader.risk.prepared import _fingerprint
from trader.store.repos.base import RepositoryError
from trader.store.repos.paper import (
    _DECLARE_NATIVE_FLAT_SOURCE,
    _NATIVE_FLAT_CHECK_HISTORY,
    _NATIVE_FLAT_HISTORY,
    PaperRepository,
    _NativeEconomicCommit,
    _NativeFlatHistory,
    _NativePaperEventWindow,
)
from trader.store.repos.paper_risk import NativePaperPrimaryReadDeadlineError, PaperRiskPublication
from trader.store.runtime import (
    _NATIVE_FLAT_GENERATION_CURRENT,
    _PAPER_PROFILE_CONFIGURATION_GENERATION,
    _PAPER_PROFILE_STARTUP_CALL,
    ConfigurationGeneration,
    ExecutionStoreRuntime,
)
from trader.sys.service import paper_recovery
from trader.sys.service.paper_configuration import (
    _SETTINGS_VALUE_IDENTITY,
    NativePaperConfiguration,
)
from trader.sys.service.paper_funding import (
    _HUB,
    _OWNER_METHODS,
    NativePaperFunding,
    NativePaperFundingCut,
)
from trader.sys.service.paper_profiles import (
    _CHECK as _CHECK_PROFILE,
)
from trader.sys.service.paper_profiles import (
    NativePaperProfileInputs,
    load_native_paper_profile_inputs,
    native_usdm_paper_profile,
)
from trader.sys.service.paper_runtime import (
    _NATIVE_FLAT_RUNTIME_DECLARATION,
    NativePaperRuntime,
)
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import NS_PER_MS, NS_PER_S, SystemClock
from trader_domain.contract_family import ContractFamily, ContractVenue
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
from trader_domain.outcomes import OutcomeClass
from trader_domain.paper_financial import (
    PaperFinancialInputs,
    PaperFinancialPolicy,
    PaperIntentFinancial,
    PaperPoolGenesis,
    PaperPoolPrice,
    copy_financial_inputs,
    encode_financial,
    native_paper_projection,
    policy_hash,
)
from trader_domain.paper_native_flat import NativeFlatCapital, NativeFlatInstrumentGenesis
from trader_domain.paper_ports import (
    _NATIVE_PAPER_STATE_CODECS,
    PaperContractPrint,
    PaperDelivery,
    PaperIntentContext,
    PaperSaved,
    PaperTransition,
    encode_transition,
)
from trader_domain.risk_book import RiskScope, _down
from trader_domain.risk_inputs import (
    LiquiditySource,
    MarkSample,
    SymbolQuality,
    TopSample,
    VolumeSample,
)
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import GENESIS_HASH
from trader_domain.risk_replay import decode_decision_context
from trader_domain.risk_reservations import ReservationLedger
from trader_domain.risk_state import (
    DAY_NS,
    RiskState,
    StateStatus,
    StateTransition,
    transition_records,
)
from trader_domain.user_events import AccountEvent, OrderEvent, UserEvent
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
from trader_domain.venues import InstrumentKey, VenueId

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from trader.execution.engine import ExecEngine
    from trader.execution.intake import IntakeResult
    from trader.execution.settings_writes import SettingAuditEntry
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
    from trader.sys.service.paper_order_records import _ActorOwner, _SystemStage
    from trader.sys.service.paper_plans import _Owners
    from trader.sys.service.paper_protection_source import _ProtectionPlanOwners, _ProtectionStage
    from trader.sys.service.retained_job import RetainedJob
    from trader_domain.market_models import HubQuoteStatistics24hRead
    from trader_domain.risk_inputs import NativePaperSourceV2
    from trader_domain.risk_records import RiskEventRecord, RiskStateRecord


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


class NativePaperFinancialUnavailableError(ValueError):
    """Actual provenance/lifetime/current facts unavailable; never an empty fallback."""


_FUNDING = dict(_OWNER_METHODS)
_guard_profile_candidate = dict(_LOCAL_FUNCTIONS)["_BUILD_GUARD_PROFILE_NATIVE"]
if type(_guard_profile_candidate) is not FunctionType:
    raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_ORIGINAL_INPUTS_REQUIRED")
_GUARD_PROFILE = _guard_profile_candidate
del _guard_profile_candidate
_UNIT_SOURCE = "ORIGINAL_VIRTUAL_USD_SEED_ACCOUNTING_UNIT"


def _class_declaration(declaration: tuple[object, ...]) -> None:
    kind, methods, absent = declaration
    if not isinstance(kind, type) or not isinstance(methods, tuple):
        raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_ORIGINAL_KIND_REQUIRED")
    for name, original in methods:
        if vars(kind).get(name, absent) is not original:
            raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_ORIGINAL_METHOD_CHANGED")


def _declaration(owner: object, declaration: tuple[object, ...]) -> None:
    _class_declaration(declaration)
    kind, methods, absent = declaration
    if type(owner) is not kind or not isinstance(methods, tuple):
        raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_ORIGINAL_KIND_REQUIRED")
    for name, original in methods:
        if original is absent or isinstance(original, (property, classmethod)):
            continue
        actual = getattr(owner, name, None)
        if isinstance(original, staticmethod):
            if actual is not original.__func__:
                raise NativePaperFinancialUnavailableError(
                    "PAPER_FINANCIAL_ORIGINAL_METHOD_CHANGED"
                )
        elif (
            type(actual) is not MethodType
            or actual.__self__ is not owner
            or actual.__func__ is not original
        ):
            raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_ORIGINAL_METHOD_CHANGED")


class _NoEntryContext:
    def context(self, key: DispatchKey) -> PaperIntentContext:  # noqa: ARG002 -- Preserve the original protocol signature; no ENTRY context exists.
        raise NativePaperFinancialUnavailableError("PAPER_ORIGINAL_ENTRY_ADAPTER_UNAVAILABLE")


class _NoContractPrice:
    def latest(self, _key: InstrumentKey) -> PaperContractPrint | None:
        return None


class _NoEntryWaiter:
    async def wait_until(self, deadline_mono_ns: int) -> None:  # noqa: ARG002 -- Preserve the original protocol signature; this port never grants ENTRY.
        raise NativePaperFinancialUnavailableError("PAPER_ORIGINAL_ENTRY_ADAPTER_UNAVAILABLE")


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
    venue_inputs: dict[int, tuple[object, ...]] = field(default_factory=dict)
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
    s9_started: PaperPrimaryStageTerminal | None = None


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
    declaration: object
    venue_inputs: tuple[object, ...]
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


_PRIMARY_RECEIVERS: weakref.WeakKeyDictionary[
    NativePaperPrimaryReceiver,
    tuple[
        weakref.ReferenceType[NativePaperFinancialSource],
        weakref.ReferenceType[NativePaperRuntime],
        SystemClock,
    ],
] = weakref.WeakKeyDictionary()
_PRIMARY_READ_LOANS: weakref.WeakKeyDictionary[_PrimaryReadLoan, tuple[object, ...]] = (
    weakref.WeakKeyDictionary()
)
_PRIMARY_QUERY_CAPTURES: dict[int, tuple[object, ...]] = {}


class NativePaperPrimaryReceiver:
    """The actual Source-owned startup query lifecycle on the same Runtime/Writer."""

    def __init__(self, runtime: NativePaperRuntime) -> None:
        _economic_originals()
        if type(self) is not NativePaperPrimaryReceiver or self in _PRIMARY_RECEIVERS:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_ORIGINAL_RECEIVER_REQUIRED")
        if type(runtime) is not NativePaperRuntime:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_ORIGINAL_RUNTIME_REQUIRED")
        _declaration(runtime, _NATIVE_FLAT_RUNTIME_DECLARATION)
        runtime.require_current_metadata()
        source = runtime._open_source
        if type(source) is not NativePaperFinancialSource:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_ORIGINAL_SOURCE_REQUIRED")
        origin, binding = _bound(source)
        if binding.runtime() is not runtime or runtime._clock is not origin.clock:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_ORIGINAL_RUNTIME_REQUIRED")
        _PRIMARY_RECEIVERS[self] = (weakref.ref(source), weakref.ref(runtime), origin.clock)

    def _source(self) -> NativePaperFinancialSource:
        _economic_originals()
        if type(self) is not NativePaperPrimaryReceiver or self not in _PRIMARY_RECEIVERS:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_UNISSUED_RECEIVER")
        ref_source, ref_runtime, clock = _PRIMARY_RECEIVERS[self]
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
    funding: NativePaperFundingCut
    clock: PaperOperationClock
    clock_utc_ns: int
    clock_mono_ns: int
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
    operation: _EconomicOperation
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


@dataclass(frozen=True, slots=True, weakref_slot=True, eq=False)
class _PrimaryObservedOutcome:
    record_json: bytes
    machine: object
    result: object | None


_PRIMARY_OUTCOMES: weakref.WeakKeyDictionary[_PrimaryObservedOutcome, tuple[object, ...]] = (
    weakref.WeakKeyDictionary()
)


_PRIMARY_COMPLETIONS: weakref.WeakKeyDictionary[_PrimaryCompletion, tuple[object, ...]] = (
    weakref.WeakKeyDictionary()
)
_PRIMARY_RECEPTIONS: weakref.WeakKeyDictionary[_PrimaryReception, tuple[object, ...]] = (
    weakref.WeakKeyDictionary()
)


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
        _economic_originals()
        _origin, binding = _economic_bound(self.source)
        economic = binding.economic
        if economic is None or economic.venue is not self.venue or self.context is not None:
            raise NativePaperFinancialUnavailableError("PAPER_SETTING_READ_ORIGINAL_VENUE_REQUIRED")
        owner, _engine, methods = _economic_actor(economic, source=self.source)
        task = asyncio.current_task()
        if task is None or task in economic.setting_reads:
            raise NativePaperFinancialUnavailableError("PAPER_SETTING_READ_FRESH_TASK_REQUIRED")
        stage = methods["_system_stage"](economic.records, owner, task)
        _SETTING_READ_SURFACE.check()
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
        _economic_originals()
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
        _economic_originals()
        source = self.source()
        if source is None:
            raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_PRICE_SOURCE_RETIRED")
        return source._economic_contract_price(key)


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


class NativePaperFinancialSource:
    """One actual Core/public-source lifetime, with actual retained bootstrap work."""

    _native_quote_consumer_carrier: ClassVar[MethodType]

    def __init__(
        self,
        settings: Settings,
        store: ExecutionStoreRuntime,
        market: BinanceMarketSource,
        keys: tuple[InstrumentKey, ...],
        *,
        deadline_ns: int,
        seal: object,
    ) -> None:
        if (
            seal is not _SOURCE_SEAL
            or hasattr(self, "_origin")
            or type(settings) is not Settings
            or type(store) is not ExecutionStoreRuntime
            or type(store.clock) is not SystemClock
            or type(market) is not BinanceMarketSource
            or type(keys) is not tuple
            or not keys
            or any(type(key) is not InstrumentKey for key in keys)
            or len(set(keys)) != len(keys)
            or (
                (require_binance_segment := self._segment_guard),
                any(
                    (
                        require_binance_segment(key.segment),
                        key.segment is not ContractVenue.USD_M,
                    )[1]
                    for key in keys
                ),
            )[1]
        ):
            raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_ORIGINAL_INPUTS_REQUIRED")
        if vars(NativePaperFunding).get("__init__") is not _FUNDING["__init__"]:
            raise NativePaperFinancialUnavailableError(
                "PAPER_FINANCIAL_FUNDING_CONSTRUCTOR_CHANGED"
            )
        funding = NativePaperFunding(market, keys)
        _FUNDING["require_source"](funding, market, keys)
        if market._bundle._clock is not store.clock:
            _FUNDING["close"](funding)
            raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_ONE_SYSTEM_CLOCK_REQUIRED")
        loan: NativePaperProfileInputs | None = None
        close_loan: Callable[[], None] | None = None
        try:
            loan = load_native_paper_profile_inputs(settings, store, deadline_ns=deadline_ns)
            _CHECK_PROFILE(loan)
            close_loan = loan.close
            seed = loan.seed_config(deadline_ns=deadline_ns)
            if seed.book is not RiskBook.PAPER or seed.static_positions:
                raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_PRISTINE_SEED_REQUIRED")
            selection = loan.risk_selection(deadline_ns=deadline_ns)
            guard = _GUARD_PROFILE(selection, RiskBook.PAPER, store.clock)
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
            identity = sha256(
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
            waits = [
                key for key in PHASE_5_JOURNAL_KEYS if key.name == "exec.journal.db_timeout_ms"
            ]
            if len(waits) != 1:
                raise NativePaperFinancialUnavailableError(
                    "PAPER_FINANCIAL_REGISTERED_WAIT_REQUIRED"
                )
            read_wait_ms = settings.get(waits[0])
            if type(read_wait_ms) is not int or read_wait_ms <= 0:
                raise NativePaperFinancialUnavailableError(
                    "PAPER_FINANCIAL_REGISTERED_WAIT_REQUIRED"
                )

            def capture_core(
                owner: WriterThread, writer: WriterConnection
            ) -> tuple[WriterThread, ConfigurationGeneration]:
                return owner, _PAPER_PROFILE_CONFIGURATION_GENERATION(store, writer)

            core, generation = _PAPER_PROFILE_STARTUP_CALL(store, capture_core)
            loan.check_current(deadline_ns=deadline_ns)
            self._origin = _SourceOrigin(
                settings,
                store,
                core,
                generation,
                store.clock,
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
            )
        except BaseException:
            if close_loan is not None:
                close_loan()
            _FUNDING["close"](funding)
            raise

    def _economic_metadata_check(self) -> None:
        """Fence defining holders before registry/field access, never grant an operation."""
        _economic_originals()
        _CHECK_SOURCE(self, allow_closed=True)

    def require_native_quote_consumer(
        self, repository: NativePaperRiskRepository, owner: object, name: str
    ) -> FunctionType:
        """Original public DATA callbacks only after the issued Source/world join."""
        _economic_originals()
        _CHECK_SOURCE(self)
        carrier = self.__class__._native_quote_consumer_carrier
        # The existing Source Surface roots this exact readonly MethodType
        # pointer before payload reads. It is metadata, never a caller receipt.
        function = carrier.__func__
        payload = carrier.__self__
        tuple_constructor: type[tuple[object, ...]] = ().__class__
        if payload.__class__ is not tuple:
            raise NativePaperFinancialUnavailableError("PAPER_QUOTE_ORIGINAL_CONSUMER_REQUIRED")
        expected = payload[0]
        if (
            function is not expected[0]
            or function.__code__ is not expected[1]
            or function.__globals__ is not expected[2]
            or function.__closure__ is not expected[3]
            or True
            in tuple_constructor(
                cell.cell_contents is not values.__next__()
                for values in (expected[4].__iter__(),)
                for cell in function.__closure__ or ()
            )
            or function.__defaults__ is not expected[5]
            or function.__kwdefaults__ is not expected[6]
        ):
            raise payload[1]("PAPER_QUOTE_ORIGINAL_CONSUMER_REQUIRED")
        selected: FunctionType = carrier(self, repository, owner, name)
        return selected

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
        _economic_originals()
        origin, binding = _bound(self)
        if NativePaperPrimaryReceiver._source(receiver) is not self:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_RECEIVER_CHANGED")
        life = binding.primary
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
        _economic_originals()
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
        _journal_issuer_definition()
        module = sys.modules.get("trader.sys.service.paper_order_records")
        if type(module) is not ModuleType:
            raise NativePaperFinancialUnavailableError(
                "PAPER_PRIMARY_QUERY_ORIGINAL_RECORDS_REQUIRED"
            )
        issuer = vars(module).get("_NATIVE_PAPER_JOURNAL_ISSUER")
        if type(issuer) is not _JOURNAL_ISSUER_CLASS:
            raise NativePaperFinancialUnavailableError(
                "PAPER_PRIMARY_QUERY_ORIGINAL_RECORDS_REQUIRED"
            )
        _JOURNAL_ISSUER_CHECK(issuer)
        methods = {name: fn for name, fn, _code, _globals in issuer.operations}
        records = economic.records
        if type(records) is not issuer.actor:
            raise NativePaperFinancialUnavailableError(
                "PAPER_PRIMARY_QUERY_ORIGINAL_RECORDS_REQUIRED"
            )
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
        _economic_originals()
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
            method = _economic_store_method(life.paper, "_read_native_primary_stage")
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
        if life.state != "OPEN" or life.tasks or life.errors or life.revoked:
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
        method = _economic_store_method(life.paper, "_native_primary_query_plan")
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
            _NATIVE_FLAT_VENUE_DECLARATION,
            binding.venue_inputs[id(venue)],
            "order_by_client_id",
            record.instrument,
            record.client_id,
            key.deadline_ns,
            root,
            machine,
            served,
        )
        witness = tuple(getattr(loan, name) for name in _PrimaryReadLoan.__annotations__)
        _PRIMARY_READ_LOANS[loan] = witness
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
            _PRIMARY_READ_LOANS.pop(loan, None)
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
        _PRIMARY_QUERY_CAPTURES[id(key)] = members
        key.state = "WRITING"
        originals = {name: fn for name, fn, _code, _globals in _NATIVE_PAPER_JOURNAL_ORIGINALS}
        key.query_attempted = True
        await originals["commit_primary_query_async"](life.repository, key)
        self._primary_key_current(key, caller=True, allow_expired=True)
        key.state = "VERIFIED"
        readback = _economic_store_method(life.paper, "_native_primary_query_readback")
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
            originals = {name: fn for name, fn, _code, _globals in _NATIVE_PAPER_JOURNAL_ORIGINALS}
            originals["release_primary_query_disposition"](life.repository, key)
            _PRIMARY_QUERY_CAPTURES.pop(id(key), None)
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
        originals = {name: fn for name, fn, _code, _globals in _NATIVE_PAPER_JOURNAL_ORIGINALS}
        trace = failure.__traceback__
        if trace is None:
            return False
        while trace.tb_next is not None:
            trace = trace.tb_next
        return (
            type(failure) is NativePaperPrimaryQueryPreQueueDeadlineError
            and str(failure) == "PAPER_PRIMARY_QUERY_HORIZON_EXPIRED_BEFORE_QUEUE"
            and trace.tb_frame.f_code is originals["commit_primary_query_async"].__code__
        )

    def _primary_publication_failure(
        self, key: _PrimaryKey, failure: BaseException, *, reaped: bool
    ) -> NativePaperPrimaryPublicationError:
        originals = {name: fn for name, fn, _code, _globals in _NATIVE_PAPER_JOURNAL_ORIGINALS}
        observed: PaperPrimaryQueryDisposition | None = originals["primary_query_disposition"](
            key.lifecycle.repository, key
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
        _economic_originals()
        _origin, binding = _bound(self)
        life, task = binding.primary, asyncio.current_task()
        if life is None or task is None:
            return None
        for key in life.keys.values():
            if key.task is task and key.loan is not None:
                loan, _ = self._require_primary_read_loan(key.loan)
                if loan.venue is venue:
                    self.primary_read_loan_current(loan)
                    return loan
        return None

    def _require_primary_read_loan(self, loan: object) -> tuple[_PrimaryReadLoan, _PrimaryKey]:
        _economic_originals()
        _CHECK_SOURCE(self)
        if type(loan) is not _PrimaryReadLoan:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_QUERY_UNISSUED_LOAN")
        witness = _PRIMARY_READ_LOANS.get(loan)
        if witness is None:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_QUERY_UNISSUED_LOAN")
        values = tuple(getattr(loan, name) for name in _PrimaryReadLoan.__annotations__)
        if any(actual is not original for actual, original in zip(values, witness, strict=True)):
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_QUERY_LOAN_CHANGED")
        key = loan.key()
        if type(key) is not _PrimaryKey or key.loan is not loan or loan.source() is not self:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_QUERY_LOAN_CHANGED")
        return loan, key

    def primary_read_loan_current(self, captured: object) -> None:
        loan, key = self._require_primary_read_loan(captured)
        life = self._primary_key_current(key, caller=True)
        _origin, binding = _bound(self)
        _declaration(loan.venue, _NATIVE_FLAT_VENUE_DECLARATION)
        if (
            cast("object", loan.role) != "RECEIVER"
            or cast("object", loan.method) != "order_by_client_id"
            or loan.runtime() is not life.runtime
            or loan.lifecycle() is not life
            or loan.task() is not key.task
            or loan.repository() is not life.repository
            or loan.paper() is not life.paper
            or loan.deadline_ns != key.deadline_ns
            or loan.declaration is not _NATIVE_FLAT_VENUE_DECLARATION
            or binding.venue_inputs.get(id(loan.venue)) is not loan.venue_inputs
            or not any(loan.venue is venue for venue in binding.venues)
            or life.repository._capture_root() is not loan.root_before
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
        method = _economic_store_method(life.paper, "_primary_read_check")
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
                    or life.repository._capture_root() is not loan.root_before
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
        _economic_originals()
        if type(handle) is not _PrimaryKey:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_QUERY_UNISSUED_CAPTURE")
        self._primary_key_current(handle, caller=caller)
        members = _PRIMARY_QUERY_CAPTURES.get(id(handle))
        if (
            members is None
            or members is not handle.capture
            or repository is not handle.lifecycle.repository
        ):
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
        _economic_originals()
        if type(handle) is not _PrimaryKey:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_QUERY_UNISSUED_CAPTURE")
        known = _PRIMARY_QUERY_CAPTURES.get(id(handle))
        if (
            known is None
            or known is not handle.capture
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
                repository._capture_root() is not handle.root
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
        if life.tasks or life.errors or life.revoked or life.state != "OPEN":
            raise NativePaperFinancialUnavailableError(
                "PAPER_PRIMARY_STAGE_PHYSICAL_OR_FAILURE_DEBT"
            )
        fresh = life.census_fresh and life.clock.monotonic_ns() < life.deadline_ns
        unknown_working: tuple[DispatchKey, ...] = ()
        if fresh:
            method = _economic_store_method(life.paper, "_native_primary_stage_debts")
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
        return terminal

    def primary_stage_active(self) -> bool:
        _economic_originals()
        _origin, binding = _bound(self)
        life = binding.primary
        return life is not None and (
            life.state in {"OPENING", "OPEN"}
            or bool(life.tasks)
            or any(key.loan is not None for key in life.keys.values())
            or any(
                key.capture is not None or (key.resources_started and not key.resources_closed)
                for key in life.keys.values()
            )
        )

    def primary_stage_protection_only(self) -> PaperPrimaryStageTerminal | None:
        _economic_originals()
        _origin, binding = _bound(self)
        life = binding.primary
        if (
            life is None
            or life.state != "HELD"
            or life.tasks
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
        _economic_originals()
        _origin, binding = _bound(self)
        life = binding.primary
        if life is None:
            return  # Original UNOPENED direct S9 retains every existing guard.
        if (
            life.state != "READY"
            or life.tasks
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
        life = binding.primary
        if life is None:
            return
        life.revoked = True
        for key in life.keys.values():
            with key.lock:
                key.revoked = True
        if life.tasks:
            await asyncio.gather(
                *(asyncio.shield(task) for task in tuple(life.tasks)), return_exceptions=True
            )
        if life.tasks or any(
            key.loan is not None
            or key.capture is not None
            or (key.resources_started and not key.resources_closed)
            for key in life.keys.values()
        ):
            raise NativePaperFinancialUnavailableError(
                "PAPER_PRIMARY_STAGE_PHYSICAL_OR_FAILURE_DEBT"
            )

    def bind_entry(self, records: object, plans: object, prices: object) -> None:
        """Bind only the completed original PRIMARY actor and its actual plan owners once."""
        _economic_originals()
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
        metadata = _entry_plan_metadata()
        metadata.check()
        if type(plans) is not metadata.surface.cls:
            raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_ORIGINAL_PLAN_REQUIRED")
        # The defining completed metadata fences this original method BEFORE binding.
        owned = dict(metadata.surface.slots).get("_owned")
        if type(owned) is not FunctionType:
            raise NativePaperFinancialUnavailableError(
                "PAPER_ECONOMIC_ORIGINAL_PLAN_OWNER_REQUIRED"
            )
        owners = cast("_Owners", owned(plans))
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
        namespace = object.__getattribute__(owners.venue, "__dict__")
        market = namespace["market"]
        wire = namespace["wire"]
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
        _economic_originals()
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
            or canonical_bytes(cast("OrderRequest", actual.request).model_dump(mode="json"))
            != actual.request_bytes
        ):
            raise NativePaperFinancialUnavailableError(
                "PAPER_PRIMARY_ORIGINAL_PAPER_ENVELOPE_REQUIRED"
            )
        known = cast("DecisionReceipt", actual.receipt)
        if (
            known.request.intent.book is not RiskBook.PAPER
            or _fingerprint(known) != actual.receipt_fingerprint
        ):
            raise NativePaperFinancialUnavailableError(
                "PAPER_PRIMARY_COMMITTED_PAPER_PARENT_REQUIRED"
            )

    def primary_order_data(
        self, venue: PaperVenue, token: DispatchToken, request: OrderRequest, deadline_ns: int
    ) -> OrderRequest:
        """Authenticated local Core DATA; authoritative request is never rewritten."""
        _economic_originals()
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
        operation = _market_task_operation(self, venue)
        if operation is None:
            return None
        _market_current(self, operation)
        clock = operation.phase.clock
        if type(clock) is not PaperOperationClock:
            raise NativePaperFinancialUnavailableError("PAPER_MARKET_ORIGINAL_CLOCK_REQUIRED")
        return clock

    async def refresh_market(self, runtime: NativePaperRuntime, *, deadline_ns: int) -> PaperSaved:
        """Run exactly one original refresh under retained, non-send ownership."""
        _economic_originals()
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
        if not machine.orders:
            raise NativePaperFinancialUnavailableError("PAPER_MARKET_EXISTING_PRIMARY_REQUIRED")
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
        )
        ready = asyncio.Event()
        task = binding.loop.create_task(self._run_market(pending, ready))
        phase.task = task
        witness = tuple(getattr(pending, name) for name in _MARKET_PENDING_FIELDS)
        economic.market_pending[task] = pending
        _MARKET_PENDING_ORIGINS[pending] = (*witness, task)
        ready.set()
        try:
            remaining = (deadline - origin.clock.monotonic_ns()) / NS_PER_S
            async with asyncio.timeout(remaining):
                outcome = await asyncio.shield(task)
        except (Exception, asyncio.CancelledError, SystemExit, KeyboardInterrupt):
            _economic_originals()
            phase.revoked = True
            raise
        _economic_originals()
        _CHECK_SOURCE(self, allow_closed=True)
        if outcome.error is not None:
            raise outcome.error
        if type(outcome.value) is not PaperSaved:
            raise NativePaperFinancialUnavailableError("PAPER_MARKET_ACTUAL_SAVED_REQUIRED")
        return outcome.value

    async def observe_flat_market(
        self, runtime: NativePaperRuntime, *, deadline_ns: int
    ) -> PaperSaved:
        """Publish one genuine never-traded flat observation before risk admission."""
        _economic_originals()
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
        if machine.orders or machine.dispatches or machine.dispatch_states:
            raise NativePaperFinancialUnavailableError("PAPER_FLAT_MARKET_NEVER_TRADED_REQUIRED")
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
        )
        ready = asyncio.Event()
        task = binding.loop.create_task(self._run_market(pending, ready))
        phase.task = task
        witness = tuple(getattr(pending, name) for name in _MARKET_PENDING_FIELDS)
        economic.market_pending[task] = pending
        _MARKET_PENDING_ORIGINS[pending] = (*witness, task)
        ready.set()
        try:
            remaining = (deadline - origin.clock.monotonic_ns()) / NS_PER_S
            async with asyncio.timeout(remaining):
                outcome = await asyncio.shield(task)
        except (Exception, asyncio.CancelledError, SystemExit, KeyboardInterrupt):
            _economic_originals()
            phase.revoked = True
            raise
        _economic_originals()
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
        _economic_originals()
        projection = native_paper_projection(source)
        cut = projection.cut
        # VEN-1: the registered guard on pool.segment precedes the USD-M branch below; a pool
        # of another venue is the same refusal as any other non-empty or foreign cut.
        require_binance_segment = self._segment_guard
        try:
            _ = (*(require_binance_segment(pool.segment) for pool in cut.pools),)
        except ValueError:
            raise NativePaperFinancialUnavailableError(
                "PAPER_FLAT_MARKET_COMPLETE_EMPTY_CUT_REQUIRED"
            ) from None
        if (
            machine.orders
            or machine.dispatches
            or machine.dispatch_states
            or source.risk_publication_id != machine.publication_id
            or projection.reservation_ledger.items
            or cut.unpublished_scopes
            or cut.inputs.flows
            or cut.settlements
            or any(account.positions or account.working_entries for account in projection.accounts)
            or any(state.contexts for state in cut.states)
            or any(
                engine.quantity != 0 or engine.orders or engine.fills or engine.income
                for state in cut.states
                for engine in state.engines
            )
            or any(
                pool.segment is not ContractVenue.USD_M
                or pool.asset != "USDT"
                or any(
                    amount != 0
                    for amount in (
                        pool.posted_margin,
                        pool.pending_margin,
                        pool.undispatched_reservation_margin,
                        pool.isolated_debt,
                        pool.unrealized_pnl,
                    )
                )
                for pool in cut.pools
            )
        ):
            raise NativePaperFinancialUnavailableError(
                "PAPER_FLAT_MARKET_COMPLETE_EMPTY_CUT_REQUIRED"
            )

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
        before = repository._capture_root()
        machine = methods["_snapshot"](economic.records)
        digest, backend, epoch = (
            repository._digest,
            repository._store,
            repository._configuration,
        )
        if not machine.orders:
            self._check_flat_market_source(read_source, machine)
        for key in origin.keys:
            await _FUNDING["refresh"](
                origin.funding, key, deadline_ns=deadline, max_age_ns=origin.max_age_ns
            )
            _market_pending_permission(self, pending)
        cut = _FUNDING["capture"](origin.funding, max_age_ns=origin.max_age_ns)
        _FUNDING["validate"](origin.funding, cut, max_age_ns=origin.max_age_ns)
        await resources.enter_async_context(economic.venue._lock)
        _economic_originals()
        _market_pending_issued(self, pending)
        kind = _market_clock_definition()
        clock = kind(cut.utc_ns, cut.mono_ns)
        phase.funding, phase.clock = cut, clock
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
            cut,
            clock,
            cut.utc_ns,
            cut.mono_ns,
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
            witness = tuple(getattr(operation, name) for name in _MARKET_OPERATION_FIELDS)
            task = pending.phase.task
            if task is None:
                raise NativePaperFinancialUnavailableError("PAPER_MARKET_RETAINED_TASK_REQUIRED")
            pending.binding.operations[task] = operation
            pending.binding.issued[id(operation)] = operation, witness
            _MARKET_ORIGINS[operation] = witness
            _market_current(self, operation)
            outcome.value = await operation.binding.venue.refresh()
        except (Exception, asyncio.CancelledError, SystemExit, KeyboardInterrupt) as error:  # noqa: BLE001 -- Retain original outcome through actual physical cleanup.
            _economic_originals()
            outcome.error = error
        finally:
            try:
                _market_pending_issued(self, pending)
                await self._retire_market(pending, operation, paper)
            except (Exception, asyncio.CancelledError, SystemExit, KeyboardInterrupt) as error:  # noqa: BLE001 -- Cleanup failure remains retained physical debt.
                _economic_originals()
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
                _economic_store_method(paper, "economic_full_pending")(paper, operation)
                and not operation.phase.installed
            ):
                raise NativePaperFinancialUnavailableError("PAPER_MARKET_FULL_INSTALL_DEBT")
            _economic_store_method(paper, "retire_economic_operation")(paper, operation)
        if pending.phase.resources is not None:
            await pending.phase.resources.aclose()
            _market_pending_issued(self, pending)
            pending.phase.resources = None
        task = pending.phase.task
        if operation is not None:
            if task is not None:
                pending.binding.operations.pop(task, None)
            pending.binding.issued.pop(id(operation), None)
            _MARKET_ORIGINS.pop(operation, None)
        if task is not None:
            pending.binding.market_pending.pop(task, None)
        _MARKET_PENDING_ORIGINS.pop(pending, None)

    def setting_operation_clock(self, venue: PaperVenue) -> PaperOperationClock | None:
        operation = _economic_operation_current(self, venue)
        if operation.setting is None:
            return None
        cut = operation.phase.funding
        origin = _CHECK_SOURCE(self)
        if cut is None or operation.phase.clock is not None:
            raise NativePaperFinancialUnavailableError(
                "PAPER_SETTING_ORIGINAL_FUNDING_CUT_REQUIRED"
            )
        _FUNDING["validate"](origin.funding, cut, max_age_ns=origin.max_age_ns)
        return PaperOperationClock(cut.utc_ns, cut.mono_ns)

    async def submit_protection(
        self,
        venue: PaperVenue,
        token: DispatchToken,
        request: AlgoRequest | OrderRequest | CancelRequest,
        *,
        deadline_ns: int,
    ) -> object:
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

    def protection_outcome_payload(self, actor: object, proof: object) -> str:
        return cast("str", _protection_operation("outcome_payload")(actor, proof))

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
            or (operation.protection is None and clock.now_utc_ns() >= approval.valid_until_utc_ns)
            or clock.monotonic_ns() >= operation.deadline_ns
        ):
            raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_ORIGINAL_APPROVAL_EXPIRED")
        operation.phase.clock = clock

    def context(self, key: DispatchKey) -> PaperIntentContext:
        _economic_originals()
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
        if (
            type(key) is not DispatchKey
            or key != record.key
            or _fingerprint(known) != operation.receipt_fingerprint
        ):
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
            strategy_version_id=known.request.intent.strategy_version_id,
            decision_id=known.request.intent.decision_id,
        )

    def _economic_contract_price(self, key: InstrumentKey) -> PaperContractPrint | None:
        _economic_originals()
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
        result = await _economic_store_method(paper, "native_economic_operation")(
            paper, venue, identity, operation
        )
        _physical_operation_current(self, venue)
        return cast("PaperSaved | None", result)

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
        values = _economic_store_method(paper, "verify_economic_commit")(paper, receipt)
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
        _journal_repository_definition(repository)
        originals = {name: fn for name, fn, _code, _globals in _NATIVE_PAPER_READ_ORIGINALS}
        originals["_account_economic_physical"](repository, receipt)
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
        _economic_originals()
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
        _economic_originals()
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
        _economic_originals()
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
        originals = _economic_dispatch_originals()
        bind = originals["_bind"]
        row = engine._row(WriteOperation.ORDER_NEW, record.scope.segment)
        command = bind(WriteOperation.ORDER_NEW, row, request, record, venue, engine._boot_id)
        if command != request:
            raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_ORIGINAL_COMMAND_CHANGED")
        _cutoff, latest_sign = originals["send_window"](record, engine.bounds)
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
                await _FUNDING["refresh"](
                    origin.funding,
                    key,
                    deadline_ns=read_deadline,
                    max_age_ns=origin.max_age_ns,
                )
            await resources.enter_async_context(venue._lock)
            _economic_originals()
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
                _fingerprint(known),
                read_source,
                deadline,
                phase,
            )
            ready = asyncio.Event()
            task = binding.loop.create_task(self._run_economic(operation, ready))
            phase.task = task
            economic.operations[task] = operation
            witness = tuple(getattr(operation, name) for name in _ECONOMIC_OPERATION_FIELDS)
            economic.issued[id(operation)] = operation, witness
            _ECONOMIC_ORIGINS[operation] = witness
            transferred = True
            ready.set()
            try:
                outcome = await asyncio.shield(task)
                _economic_originals()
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
        _economic_originals()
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
        originals = _economic_dispatch_originals()
        bind = originals["_bind"]
        row = engine._row(WriteOperation.LEVERAGE, record.scope.segment)
        command = bind(WriteOperation.LEVERAGE, row, request, record, venue, engine._boot_id)
        if command != request:
            raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_ORIGINAL_COMMAND_CHANGED")
        _cutoff, latest_sign = originals["send_window"](record, engine.bounds)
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
                await _FUNDING["refresh"](
                    origin.funding,
                    key,
                    deadline_ns=read_deadline,
                    max_age_ns=origin.max_age_ns,
                )
            await resources.enter_async_context(venue._lock)
            _economic_originals()
            funding = _FUNDING["capture"](origin.funding, max_age_ns=origin.max_age_ns)
            phase = _EconomicPhase(resources=resources, funding=funding)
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
                _setting_parent_fingerprint(stage),
                read_source,
                deadline,
                phase,
                setting=stage,
            )
            ready = asyncio.Event()
            task = binding.loop.create_task(self._run_economic(operation, ready))
            phase.task = task
            economic.operations[task] = operation
            witness = tuple(getattr(operation, name) for name in _ECONOMIC_OPERATION_FIELDS)
            economic.issued[id(operation)] = operation, witness
            _ECONOMIC_ORIGINS[operation] = witness
            transferred = True
            ready.set()
            try:
                outcome = await asyncio.shield(task)
                _economic_originals()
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

    def _primary_completion(self, operation: _EconomicOperation) -> _PrimaryCompletion:
        """Issue only after original FULL/install/barrier, never from a result DTO."""
        _economic_originals()
        origin = _CHECK_SOURCE(self, allow_closed=True)
        paper = _paper(origin.bound[0])
        actual = _economic_issued(self, paper, operation)
        physical = actual.phase.physical
        if (
            actual.setting is not None
            or actual.phase.task is not asyncio.current_task()
            or not actual.phase.reaped
            or not actual.phase.installed
            or type(physical) is not _NativeEconomicCommit
            or actual.phase.primary is not None
        ):
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_ACTUAL_REAPED_FULL_REQUIRED")
        _economic_store_method(paper, "verify_economic_commit")(paper, physical)
        _economic_venue_binding(self, actual.binding.venue, allow_closed=True)
        method = dict(_NATIVE_FLAT_VENUE_DECLARATION[1])["events"]
        if type(method) is not FunctionType:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_ORIGINAL_EVENTS_REQUIRED")
        iterator = method(actual.binding.venue)
        if type(iterator) is not AsyncGeneratorType or iterator.ag_code is not method.__code__:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_ORIGINAL_GENERATOR_REQUIRED")
        runtime = origin.bound[0].runtime()
        if runtime is None:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_RUNTIME_RETIRED")
        # A finite bookkeeping observation, never a new/renewed send window.
        runtime.require_current_metadata()
        deadline = origin.clock.monotonic_ns() + min(
            origin.read_wait_ns, runtime._report_wait * NS_PER_MS
        )
        progress = _PrimaryProgress()
        completed = _PrimaryCompletion(
            actual, physical, physical.full.saved, iterator, deadline, progress
        )
        _PRIMARY_COMPLETIONS[completed] = (
            weakref.ref(self),
            weakref.ref(actual),
            weakref.ref(physical),
            weakref.ref(iterator),
            weakref.ref(progress),
            deadline,
        )
        actual.phase.primary = completed
        actual.binding.primary_results[id(actual)] = completed
        return completed

    def _check_primary_completion(self, value: object) -> _PrimaryCompletion:
        _economic_originals()
        if type(value) is not _PrimaryCompletion:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_UNISSUED_COMPLETION")
        witness = _PRIMARY_COMPLETIONS.get(value)
        if (
            witness is None
            or cast("Any", witness[0])() is not self
            or cast("Any", witness[1])() is not value.operation
            or cast("Any", witness[2])() is not value.physical
            or cast("Any", witness[3])() is not value.iterator
            or cast("Any", witness[4])() is not value.progress
            or value.deadline_ns != witness[5]
            or value.operation.phase.primary is not value
            or value.operation.binding.primary_results.get(id(value.operation)) is not value
        ):
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_COMPLETION_CHANGED")
        origin = _CHECK_SOURCE(self, allow_closed=True)
        paper = _paper(origin.bound[0])
        _economic_issued(self, paper, value.operation)
        _economic_store_method(paper, "verify_economic_commit")(paper, value.physical)
        if value.saved is not value.physical.full.saved:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_COMPLETION_SAVED_CHANGED")
        return cast("_PrimaryCompletion", value)

    def primary_delivery_owner(
        self, paper: PaperRepository, venue: object, *, caller: bool
    ) -> tuple[_EconomicOperation, object]:
        _economic_originals()
        origin = _CHECK_SOURCE(self, allow_closed=True)
        if len(origin.bound) != 1 or _paper(origin.bound[0]) is not paper:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_ACTUAL_STORE_REQUIRED")
        economic = origin.bound[0].economic
        task = asyncio.current_task() if caller else None
        actual = None if economic is None or task is None else economic.operations.get(task)
        if type(actual) is not _EconomicOperation or actual.binding.venue is not venue:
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
        actual = _economic_issued(self, paper, operation)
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
        result = await _economic_store_method(paper, "_native_event_window")(paper, venue)
        _economic_originals()
        _CHECK_SOURCE(self, allow_closed=True)
        self.primary_delivery_owner(paper, venue, caller=True)
        result = _economic_store_method(paper, "_check_native_event_window")(
            paper, result, operation
        )
        completed.progress.window = result
        return result

    def primary_event_window_parts(
        self, venue: PaperVenue, window: object
    ) -> tuple[tuple[int, int] | None, tuple[PaperSaved, ...]]:
        origin = _CHECK_SOURCE(self, allow_closed=True)
        paper = _paper(origin.bound[0])
        operation, _scope = self.primary_delivery_owner(paper, venue, caller=True)
        completed = self._check_primary_completion(operation.phase.primary)
        result = _economic_store_method(paper, "_check_native_event_window")(
            paper, window, operation
        )
        if completed.progress.window is not result:
            raise NativePaperFinancialUnavailableError(
                "PAPER_PRIMARY_CURRENT_EVENT_WINDOW_REQUIRED"
            )
        checked = cast("_NativePaperEventWindow", result)
        return checked.cursor, checked.batches

    async def primary_event_cursor(self, venue: PaperVenue) -> tuple[int, int] | None:
        origin = _CHECK_SOURCE(self, allow_closed=True)
        paper = _paper(origin.bound[0])
        operation, _scope = self.primary_delivery_owner(paper, venue, caller=True)
        completed = self._check_primary_completion(operation.phase.primary)
        if completed.progress.pending is not None:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_UNACCOUNTED_EVENT_CANNOT_ACK")
        cursor = await _economic_store_method(paper, "_native_event_cursor")(paper, venue)
        _economic_originals()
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
        return cast("tuple[int, int]", cursor)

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
        _PRIMARY_RECEPTIONS[captured] = (
            weakref.ref(completed),
            weakref.ref(window),
            saved.event_id,
            ordinal,
            captured.evidence_json,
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
        _economic_originals()
        if type(value) is not _PrimaryReception:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_UNISSUED_RECEPTION")
        witness = _PRIMARY_RECEPTIONS.get(value)
        if (
            witness is None
            or cast("Any", witness[0])() is not value.completion
            or cast("Any", witness[1])() is not value.window
            or witness[2] != value.saved.event_id
            or witness[3] != value.ordinal
            or witness[4] != value.evidence_json
            or value.evidence_json
            != canonical_bytes(
                loads_strict(TypeAdapter[UserEvent](UserEvent).dump_json(value.event))
            )
        ):
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_RECEPTION_CHANGED")
        completed = self._check_primary_completion(value.completion)
        if completed.progress.pending is not value:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_CURRENT_RECEPTION_REQUIRED")
        origin = _CHECK_SOURCE(self, allow_closed=True)
        paper = _paper(origin.bound[0])
        _economic_store_method(paper, "_check_native_event_window")(
            paper, value.window, completed.operation
        )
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
        _journal_repository_definition(repository)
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
        _journal_repository_definition(repository)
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
            or (current and repository._capture_root() is not members[5])
            or (current and repository.machine_snapshot() is not members[6])
        ):
            raise NativePaperFinancialUnavailableError(
                "PAPER_PRIMARY_CAPTURE_OWNER_CURRENTNESS_CHANGED"
            )
        _economic_actor(operation.binding, source=self, worker=True)
        if current:
            actual = self.primary_observation_capture(repository, received, caller=caller)
            if (
                canonical_bytes(cast("DispatchRecord", members[7]).body())
                != canonical_bytes(cast("DispatchRecord", actual[7]).body())
                or members[11] != actual[11]
            ):
                raise NativePaperFinancialUnavailableError(
                    "PAPER_PRIMARY_ORIGINAL_CAPTURE_DATA_CHANGED"
                )

    async def _complete_primary_observed(
        self, operation: _EconomicOperation, actual_result: object | None
    ) -> None:
        completed = self._primary_completion(operation)
        iterator = cast("Any", completed.iterator)
        repository = operation.binding.owners.repository
        try:
            async for event in iterator:
                _economic_originals()
                _CHECK_SOURCE(self, allow_closed=True)
                received = self._check_primary_reception(completed.progress.pending)
                if received.event is not event:
                    raise NativePaperFinancialUnavailableError(
                        "PAPER_PRIMARY_ORIGINAL_YIELD_REQUIRED"
                    )
                if type(event) is OrderEvent:
                    originals = {
                        name: fn for name, fn, _code, _globals in _NATIVE_PAPER_JOURNAL_ORIGINALS
                    }
                    await originals["commit_primary_observed_async"](repository, received)
                    _economic_originals()
                    _CHECK_SOURCE(self, allow_closed=True)
                    _journal_repository_definition(repository)
                    machine = repository.machine_snapshot()
                    completed.progress.publication_id = machine.publication_id
                    completed.progress.order_steps += 1
                    if event.execution_type == "TRADE" and event.trade_id is not None:
                        completed.progress.fill_ids.add(event.trade_id)
                elif type(event) is not AccountEvent:
                    raise NativePaperFinancialUnavailableError(
                        "PAPER_PRIMARY_UNACCOUNTED_EVENT_RETAINS_CURSOR"
                    )
                # AccountEvent has already been matched to its actual generated
                # batch/received body; original _sync verified its financial FULL.
                completed.progress.event_hashes.add(
                    _primary_delivery_hash(received.saved, received.ordinal)
                )
                completed.progress.last_ordinal = received.ordinal
                completed.progress.pending = None
            if (
                completed.progress.order_steps == 0
                or completed.progress.last_saved_sequence < completed.saved.sequence
            ):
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
                _PRIMARY_OUTCOMES[proof] = (
                    weakref.ref(self),
                    weakref.ref(operation.actor),
                    weakref.ref(operation.engine),
                    proof.record_json,
                    proof.machine,
                    proof.result,
                )
                operation.binding.primary_outcomes[key] = proof
        finally:
            await iterator.aclose()

    async def primary_effect_debts(
        self, actor: object, *, deadline_ns: int
    ) -> tuple[PaperPrimaryEffectDebt, ...]:
        origin, binding = _economic_bound(self)
        economic, task = binding.economic, asyncio.current_task()
        if economic is None or actor is not economic.records or task is None:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_EFFECT_OWNER_REQUIRED")
        owner, _engine, methods = _economic_actor(economic, source=self)
        before = owner.repository._capture_root()
        machine = methods["_snapshot"](actor)
        now = origin.clock.monotonic_ns()
        if type(deadline_ns) is not int or now >= deadline_ns:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_EFFECT_HORIZON_REQUIRED")
        deadline = min(deadline_ns, now + origin.read_wait_ns)
        paper = _paper(binding)
        original = _economic_store_method(paper, "_native_primary_effects")
        async with asyncio.timeout((deadline - now) / 1_000_000_000):
            result = await paper.owner.run(lambda writer: original(paper, writer, machine))
        _economic_bound(self)
        _economic_actor(economic, source=self)
        if (
            asyncio.current_task() is not task
            or owner.repository._capture_root() is not before
            or methods["_snapshot"](actor) is not machine
            or origin.clock.monotonic_ns() >= deadline
        ):
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_EFFECT_RETURN_CHANGED")
        return cast("tuple[PaperPrimaryEffectDebt, ...]", result)

    def primary_observed_state(
        self, actor: object, record: DispatchRecord, evidence: OrderEvidence
    ) -> OrderState | None:
        _economic_originals()
        _origin, binding = _economic_bound(self)
        economic = binding.economic
        if economic is None or economic.records is not actor or type(record) is not DispatchRecord:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_COMPLETED_ACTOR_REQUIRED")
        owner, engine, _methods = _economic_actor(economic, source=self, worker=True)
        proof = economic.primary_outcomes.get(record.key)
        if proof is None:
            return None
        if type(proof) is not _PrimaryObservedOutcome:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_UNISSUED_COMPLETED_STATE")
        witness = _PRIMARY_OUTCOMES.get(proof)
        if (
            witness is None
            or cast("Any", witness[0])() is not self
            or cast("Any", witness[1])() is not actor
            or cast("Any", witness[2])() is not engine
            or proof.record_json != witness[3]
            or proof.machine is not witness[4]
            or proof.result is not witness[5]
            or canonical_bytes(record.body()) != proof.record_json
        ):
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
        if (
            evidence.result.outcome is not actual_result.outcome
            or evidence.result.snapshot is not actual_result.snapshot
        ):
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_ORIGINAL_RETURN_CHANGED")
        machine = owner.repository.machine_snapshot()
        if dict(machine.dispatches).get(record.key) != proof.record_json.decode("ascii"):
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_CURRENT_RECORD_CHANGED")
        order = dict(machine.orders).get(record.key)
        if order is None:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_CURRENT_ORDER_REQUIRED")
        state = TypeAdapter(OrderRecord).validate_json(order, strict=True).state
        return None if state in {OrderState.CREATED, OrderState.SENT, OrderState.UNKNOWN} else state

    def _retire_primary_completion(self, operation: _EconomicOperation) -> None:
        _economic_originals()
        _CHECK_SOURCE(self, allow_closed=True)
        completed = operation.phase.primary
        if completed is None:
            return
        if operation.binding.primary_results.get(id(operation)) is not completed:
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_COMPLETION_RETIRE_CHANGED")
        operation.binding.primary_results.pop(id(operation))
        _PRIMARY_COMPLETIONS.pop(completed, None)
        operation.phase.primary = None

    async def _run_economic(  # noqa: C901, PLR0912 -- Preserve original worker/retirement and add protection outcome.
        self, operation: _EconomicOperation, ready: asyncio.Event
    ) -> _EconomicOutcome:
        await ready.wait()
        _economic_originals()
        outcome = _EconomicOutcome()
        paper = operation.binding.owners.binding.paper()
        if paper is None:
            outcome.error = NativePaperFinancialUnavailableError("PAPER_ECONOMIC_STORE_RETIRED")
            return outcome
        try:
            _economic_operation_current(self, operation.binding.venue)
            if operation.protection is not None:
                outcome.value = await _protection_operation("dispatch_economic")(operation)
                if operation.phase.physical is not None:
                    _protection_operation("retain_outcome")(operation, outcome.value)
            elif operation.setting is None:
                outcome.value = await _economic_dispatch_originals()["_write"](
                    operation.binding.venue,
                    WriteOperation.ORDER_NEW,
                    cast("DispatchToken", operation.token),
                    cast("OrderRequest", operation.request),
                    operation.deadline_ns,
                )
            else:
                outcome.value = await _economic_dispatch_originals()["_write"](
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
                _economic_originals()
                _CHECK_SOURCE(self, allow_closed=True)
                if (
                    operation.setting is None
                    and operation.protection is None
                    and operation.phase.physical is not None
                ):
                    await self._complete_primary_observed(operation, outcome.value)
                if (
                    _economic_store_method(paper, "economic_full_pending")(paper, operation)
                    and not operation.phase.installed
                ):
                    raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_FULL_INSTALL_DEBT")
                _economic_store_method(paper, "retire_economic_operation")(paper, operation)
                if operation.phase.resources is not None:
                    await operation.phase.resources.aclose()
                    operation.phase.resources = None
                task = operation.phase.task
                if task is not None:
                    operation.binding.operations.pop(task, None)
                _economic_originals()
                _CHECK_SOURCE(self, allow_closed=True)
                if operation.protection is None:
                    self._retire_primary_completion(operation)
                operation.binding.issued.pop(id(operation), None)
                _ECONOMIC_ORIGINS.pop(operation, None)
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
        _economic_originals()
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
                _protection_operation("transition_operation")(operation)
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
        if operation.phase.proposed is not None or encode_transition(original) != encode_transition(
            proposed
        ):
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
            decoded = decode_decision_context(
                known.context.context_bytes, expected_context_hash=known.context.context_hash
            )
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
        cut = (
            _FUNDING["capture"](origin.funding, max_age_ns=origin.max_age_ns)
            if operation.setting is None
            else operation.phase.funding
        )
        if cut is None or (operation.setting is not None and cut.utc_ns != proposed.utc_ns):
            raise NativePaperFinancialUnavailableError(
                "PAPER_SETTING_ORIGINAL_OPERATION_CUT_CHANGED"
            )
        _FUNDING["validate"](origin.funding, cut, max_age_ns=origin.max_age_ns)
        inputs = PaperFinancialInputs(
            utc_ns=proposed.utc_ns,
            source="NATIVE_ORIGINAL_PROTECTION_SENT_OPERATION"
            if operation.protection is not None
            else "NATIVE_ORIGINAL_PRIMARY_SENT_OPERATION"
            if operation.setting is None
            else "NATIVE_ORIGINAL_SYSTEM_SETTING_SENT_OPERATION",
            prices=previous.prices,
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
        history = await _NATIVE_FLAT_HISTORY(paper)
        _market_current(self, operation)
        projection = native_paper_projection(cast("Any", operation.read_source))
        if (
            history.financial is None
            or history.risk is None
            or history.risk != operation.read_source
            or history.financial != projection.cut
        ):
            raise NativePaperFinancialUnavailableError("PAPER_MARKET_SAME_CURRENT_HISTORY_REQUIRED")
        cut = operation.phase.funding
        if cut is None or cut.utc_ns != proposed.utc_ns:
            raise NativePaperFinancialUnavailableError("PAPER_MARKET_ORIGINAL_CUT_REQUIRED")
        _FUNDING["validate"](origin.funding, cut, max_age_ns=origin.max_age_ns)
        previous = history.financial.inputs
        inputs = PaperFinancialInputs(
            utc_ns=cut.utc_ns,
            source="NATIVE_ORIGINAL_MARKET_REFRESH",
            prices=previous.prices,
            funding=cut.forecasts,
            intents=previous.intents,
            reservation_ledger=projection.reservation_ledger,
            flows=previous.flows,
            day_openings=previous.day_openings,
            registered_authorities=previous.registered_authorities,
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
        if policy is not origin.policy or encode_financial(policy) != origin.policy_bytes:
            raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_ORIGINAL_POLICY_REQUIRED")

    def capture(self, transition: PaperTransition) -> PaperFinancialInputs:
        origin, binding = _bound(self)
        prepared = binding.prepared.get(id(transition))
        if prepared is None or prepared.proposed is not transition:
            raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_ISSUED_TRANSITION_REQUIRED")
        _core_metadata(origin)
        _FUNDING["validate"](origin.funding, prepared.cut, max_age_ns=origin.max_age_ns)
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
        _declaration(runtime, _NATIVE_FLAT_RUNTIME_DECLARATION)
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
            or encode_financial(paper.financial.policy) != origin.policy_bytes
            or paper._financial_scopes != tuple(row.scope for row in origin.settings_by_scope)
        ):
            raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_ACTUAL_OPEN_REQUIRED")
        _CHECK_PROFILE(origin.loan)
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
                await _FUNDING["refresh"](
                    origin.funding,
                    key,
                    deadline_ns=origin.clock.monotonic_ns() + origin.read_wait_ns,
                    max_age_ns=origin.max_age_ns,
                )
                _task(self)
            # This genuine cut precedes construction of each original transition.
            # Existing transitions are never restamped to the current clock.
            cut = _FUNDING["capture"](origin.funding, max_age_ns=origin.max_age_ns)
            for settings in origin.settings_by_scope:
                _task(self)
                _FUNDING["validate"](origin.funding, cut, max_age_ns=origin.max_age_ns)

                def construct(
                    writer: WriterConnection, settings: PaperSettings = settings
                ) -> PaperVenue:
                    if writer.transaction_active or not paper.owner.audit_connection_is_owned(
                        writer
                    ):
                        raise NativePaperFinancialUnavailableError(
                            "PAPER_FINANCIAL_ORIGINAL_WRITER_REQUIRED"
                        )
                    _economic_originals()
                    # Funding's closed graph check authenticates these actual
                    # shared native DATA owners. No market DTO grants admission.
                    _FUNDING["require_source"](origin.funding, origin.market, origin.keys)
                    hub, bundle = _HUB(origin.market), origin.market._bundle
                    _class_declaration(_NATIVE_FLAT_VENUE_DECLARATION)
                    if PaperVenue is not _NATIVE_FLAT_VENUE_DECLARATION[0]:
                        raise NativePaperFinancialUnavailableError(
                            "PAPER_FINANCIAL_ORIGINAL_VENUE_CLASS_REQUIRED"
                        )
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
                    _declaration(venue, _NATIVE_FLAT_VENUE_DECLARATION)
                    return venue

                venue = await paper.owner.run(construct)
                _task(self)
                binding.venues.append(venue)
                binding.venue_inputs[id(venue)] = (
                    venue.settings,
                    venue.market,
                    venue.wire,
                    venue.store,
                    venue.intents,
                    venue.waiter,
                    venue.financial_store,
                    venue._lock,
                )
                binding.cut = cut
                async with venue._lock:
                    await venue._genesis(PaperOperationClock(cut.utc_ns, cut.mono_ns))
                _task(self)
                binding.cut = None
            await _core_generation(origin)
            _FUNDING["validate"](origin.funding, cut, max_age_ns=origin.max_age_ns)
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
            await _FUNDING["refresh"](
                origin.funding,
                key,
                deadline_ns=origin.clock.monotonic_ns() + origin.read_wait_ns,
                max_age_ns=origin.max_age_ns,
            )
            _task(self)
        cut = _FUNDING["capture"](origin.funding, max_age_ns=origin.max_age_ns)
        await _core_generation(origin)
        _task(self)

        def restore(writer: WriterConnection) -> tuple[PaperVenue, ...]:
            if writer.transaction_active or not paper.owner.audit_connection_is_owned(writer):
                raise NativePaperFinancialUnavailableError(
                    "PAPER_FINANCIAL_ORIGINAL_WRITER_REQUIRED"
                )
            _NATIVE_FLAT_CHECK_HISTORY(paper, history, writer)
            _complete_restore_history(history, origin.settings_by_scope)
            _FUNDING["validate"](origin.funding, cut, max_age_ns=origin.max_age_ns)
            _FUNDING["require_source"](origin.funding, origin.market, origin.keys)
            _economic_originals()
            _class_declaration(_NATIVE_FLAT_VENUE_DECLARATION)
            if PaperVenue is not _NATIVE_FLAT_VENUE_DECLARATION[0]:
                raise NativePaperFinancialUnavailableError(
                    "PAPER_FINANCIAL_ORIGINAL_VENUE_CLASS_REQUIRED"
                )
            hub, bundle = _HUB(origin.market), origin.market._bundle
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
        _FUNDING["validate"](origin.funding, cut, max_age_ns=origin.max_age_ns)
        for venue, saved in zip(venues, history.latest, strict=True):
            _initial_local_state(venue, saved)
        binding.venues.extend(venues)
        for venue in venues:
            binding.venue_inputs[id(venue)] = _initial_venue_inputs(venue)[:8]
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
        cut = binding.restored_cut
        if cut is None:
            raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_RESTORE_CLOCK_CUT_REQUIRED")
        _FUNDING["validate"](origin.funding, cut, max_age_ns=origin.max_age_ns)
        _journal_repository_definition(repository)
        paper = _paper(binding)
        original = _economic_store_method(paper, "_check_native_restored_history")
        _complete_restore_history(history, origin.settings_by_scope)
        if len(binding.venues) != len(history.latest):
            raise NativePaperFinancialUnavailableError(
                "PAPER_FINANCIAL_COMPLETE_RESTORE_ACTORS_REQUIRED"
            )

        def check(writer: WriterConnection) -> None:
            _FUNDING["validate"](origin.funding, cut, max_age_ns=origin.max_age_ns)
            original(paper, writer, history, repository)
            for venue, saved in zip(binding.venues, history.latest, strict=True):
                _initial_local_state(venue, saved)
                if _initial_venue_inputs(venue)[8] is not saved:
                    raise NativePaperFinancialUnavailableError(
                        "PAPER_FINANCIAL_RESTORE_ORIGINAL_SAVED_REQUIRED"
                    )
            original(paper, writer, history, repository)

        paper.owner.call(check)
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
        method = _economic_store_method(paper, "_native_system_origin")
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
            or owner.repository._capture_root() is not before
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
        _economic_originals()
        return _SettingsReadScope(self, venue)

    def _retain_setting_result(self, operation: _EconomicOperation, result: object) -> None:
        """Keep the actual original result and physical FULL, never a report label."""
        _economic_originals()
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
        _economic_store_method(paper, "verify_economic_commit")(paper, receipt)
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
        method = dict(_NATIVE_FLAT_VENUE_DECLARATION[1])["symbol_config"]
        result = cast("VenueResult[VenueConfig]", await method(venue, key, deadline_ns=deadline_ns))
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
        from trader.execution.settings_writes import (  # noqa: PLC0415 -- Original defining completion, no donated Audit DTO.
            _NATIVE_PAPER_SETTINGS_WRITER_COMPLETION,
            _require_native_paper_settings_writer,
        )
        from trader.execution.system import SystemStatus  # noqa: PLC0415

        kinds = _require_native_paper_settings_writer(_NATIVE_PAPER_SETTINGS_WRITER_COMPLETION)
        if (
            type(kinds) is not tuple
            or len(kinds)
            != len(("SettingsWriter", "SettingTarget", "SettingsOutcome", "SettingAuditEntry"))
            or type(audit) is not kinds[-1]
        ):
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
        _economic_originals()
        _origin, binding = _economic_bound(self)
        economic = binding.economic
        _SETTING_RESULT_SURFACE.check()
        if economic is None or type(candidate) is not _SettingResult:
            raise NativePaperFinancialUnavailableError("PAPER_SETTING_UNISSUED_OUTCOME")
        proof = candidate
        operation = proof.operation
        task = operation.caller
        context = economic.setting_reads.get(task)
        _SETTING_READ_SURFACE.check()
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
            or any(
                actual is not original
                for actual, original in zip(
                    (
                        proof.operation,
                        proof.result,
                        proof.physical,
                        proof.saved,
                        proof.publication,
                        proof.publication_bytes,
                    ),
                    pending[1],
                    strict=True,
                )
            )
            or proof.readback is None
            or proof.audit is None
            or not operation.phase.reaped
            or not operation.phase.installed
        ):
            raise NativePaperFinancialUnavailableError("PAPER_SETTING_OUTCOME_CUSTODY_CHANGED")
        if (
            proof.physical.publication is not proof.publication
            or canonical_bytes(proof.publication.value.model_dump()) != proof.publication_bytes
        ):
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
                return cast(
                    "PaperSaved | None", _economic_store_method(paper, "latest")(paper, venue.scope)
                )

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
                _economic_store_method(paper, "_home")(writer)
                return cast(
                    "PaperSaved | None", _economic_store_method(paper, "latest")(paper, venue.scope)
                )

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
            _declaration(venue, _NATIVE_FLAT_VENUE_DECLARATION)
            venue._install(current)

        await paper.owner.run(install)
        _venue(self, venue)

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
        _FUNDING["validate"](origin.funding, cut, max_age_ns=origin.max_age_ns)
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
            or encode_transition(original) != encode_transition(proposed)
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
        _FUNDING["validate"](origin.funding, cut, max_age_ns=origin.max_age_ns)
        inputs = PaperFinancialInputs(
            utc_ns=cut.utc_ns,
            source="NATIVE_CORE_AND_PUBLIC_FUNDING_GENESIS",
            prices=tuple(
                PaperPoolPrice(
                    venue=row.venue,
                    pool_id=row.pool_id,
                    usd_price=row.usd_price,
                    utc_ns=cut.utc_ns,
                    source=_UNIT_SOURCE,
                )
                for row in origin.policy.pools
            ),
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
            check_generation = cast("Callable[..., None]", configured["check_generation"])
            check_generation(binding.configuration, deadline_ns=operation.deadline_ns)
            _economic_worker_current(self, operation, writer)
        _NATIVE_FLAT_CHECK_HISTORY(paper, prepared.history, writer)
        _FUNDING["validate"](origin.funding, prepared.cut, max_age_ns=origin.max_age_ns)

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
        _FUNDING["validate"](origin.funding, prepared.cut, max_age_ns=origin.max_age_ns)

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
                _initial_venue_inputs(venue)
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
                or repository._capture_root() is not before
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
            facts_kind, restore, namespace, code, globals_before = _NATIVE_PAPER_RESTORE_ORIGINALS
            if (
                restore.__code__ is not code
                or set(vars(facts_kind)) != {name for name, _value in namespace}
                or any(vars(facts_kind).get(name) is not value for name, value in namespace)
                or any(restore.__globals__.get(name) is not value for name, value in globals_before)
            ):
                raise NativePaperFinancialUnavailableError(
                    "PAPER_INITIAL_STATE_ORIGINAL_RESTORE_REQUIRED"
                )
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
        """The existing physical issuer authenticates the Store guard BEFORE invocation."""
        _economic_backend_originals()
        _require_native_paper_system_execution(
            _NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION, "_operating_runtime_operations"
        )()
        if allow_closed:
            origin = _CHECK_SOURCE(source, allow_closed=True)
            if len(origin.bound) != 1:
                raise NativePaperFinancialUnavailableError(
                    "PAPER_RECOVERY_ORIGINAL_CAPTURE_REQUIRED"
                )
            binding = origin.bound[0]
        else:
            _origin, binding = _bound(source)
        paper = _paper(binding)
        issuer = _native_paper_issuer()
        if type(paper) is not issuer.kind:
            raise NativePaperFinancialUnavailableError("PAPER_RECOVERY_ORIGINAL_CAPTURE_REQUIRED")
        backend = object.__getattribute__(paper, "__dict__").get("_native_backend")
        issuer._authenticate(paper, backend, _OriginCheck.PHYSICAL)
        original = next(
            (
                fn
                for name, fn, _code, _globals, bound in issuer.economic
                if name == "_NATIVE_OPERATING_RECOVERY_CANONICAL" and not bound
            ),
            None,
        )
        module = sys.modules.get("trader.sys.service.paper_recovery")
        if (
            type(original) is not FunctionType
            or type(module) is not ModuleType
            or module is not paper_recovery
        ):
            raise NativePaperFinancialUnavailableError("PAPER_RECOVERY_ORIGINAL_CAPTURE_REQUIRED")
        try:
            return cast(
                "paper_recovery.NativePaperRecoveryOperations",
                original(vars(module).get("_NATIVE_OPERATING_RECOVERY_COMPLETION")),
            )
        except RepositoryError as error:
            raise NativePaperFinancialUnavailableError(str(error)) from error

    @staticmethod
    def _operating_pending_current(
        source: NativePaperFinancialSource, pending: _OperatingRecoveryPending
    ) -> None:
        _economic_originals()
        _require_native_paper_system_execution(
            _NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION, "_operating_runtime_operations"
        )()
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
        _economic_originals()
        row = binding.operating_pending.get(task)
        if (
            type(pending) is not _OperatingRecoveryPending
            or row is None
            or row[0] is not pending
            or any(
                left is not right
                for left, right in zip(
                    row[1],
                    (
                        pending.runtime,
                        pending.caller,
                        pending.deadline_ns,
                        pending.metadata,
                        pending.storage,
                        pending.job,
                        pending.resources,
                    ),
                    strict=True,
                )
            )
        ):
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
        _economic_originals()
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
        _kind, capture, _storage, _check = _require_native_paper_system_execution(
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
            _economic_originals()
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
        _economic_originals()
        _origin, binding = _task(self)
        NativePaperFinancialSource._operating_pending_current(self, pending)
        paper = _paper(binding)
        repository = pending.runtime.require_started_repository()
        history = await _NATIVE_FLAT_HISTORY(paper)
        NativePaperFinancialSource._operating_pending_current(self, pending)
        _journal_repository_definition(repository)
        before = repository._capture_root()

        def read(
            writer: WriterConnection,
        ) -> tuple[
            NativePaperMachineSnapshot,
            tuple[PaperPrimaryEffectDebt, ...],
            tuple[DispatchKey, ...],
            NativePaperProtectionCensus,
        ]:
            return cast(
                "tuple[NativePaperMachineSnapshot, tuple[PaperPrimaryEffectDebt, ...], "
                "tuple[DispatchKey, ...], NativePaperProtectionCensus]",
                _economic_store_method(paper, "_read_native_operating_recovery")(
                    paper, writer, history, repository, deadline_ns=pending.deadline_ns
                ),
            )

        machine, effects, unresolved, _protection = await paper.owner.run(read)
        NativePaperFinancialSource._operating_pending_current(self, pending)
        if repository._capture_root() is not before or repository.machine_snapshot() is not machine:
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
        _economic_originals()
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
        _economic_originals()
        outcome = _EconomicOutcome()
        outcome.error = error
        outcome.value = selected
        return outcome

    async def restore_operating_state(
        self, runtime: NativePaperRuntime, *, deadline_ns: int
    ) -> tuple[RiskState, ...]:
        """Retain the actual census/STATE task; cancellation never releases its locks."""
        _economic_originals()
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
        _kind, capture, _storage, _check = _require_native_paper_system_execution(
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
        task = asyncio.create_task(self._restore_operating_owned(pending))
        binding.operating_pending[task] = (
            pending,
            (runtime, caller, deadline_ns, metadata, storage, pending.job, pending.resources),
        )
        task.add_done_callback(NativePaperFinancialSource._operating_observed)
        try:
            outcome = await asyncio.shield(task)
            _economic_originals()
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
        ],
        before: _Root,
    ) -> paper_recovery.NativePaperRecoveryCut:
        _economic_originals()
        origin, binding = _task(self)
        NativePaperFinancialSource._operating_pending_current(self, pending)
        runtime = pending.runtime
        repository = runtime.require_started_repository()
        _journal_repository_definition(repository)
        task = asyncio.current_task()
        if task is None:
            raise NativePaperFinancialUnavailableError("PAPER_RECOVERY_ORIGINAL_CAPTURE_REQUIRED")
        writer, machine, effects, unresolved, protection = read_result
        if repository.machine_snapshot() is not machine:
            raise NativePaperFinancialUnavailableError(
                "PAPER_RECOVERY_CURRENT_COMPLETE_JOIN_REQUIRED"
            )
        for venue, saved in zip(binding.venues, history.latest, strict=True):
            _initial_local_state(venue, saved)
        now = RepositoryClock(repository).now_utc_ns()
        if now is None or repository._capture_root() is not before:
            raise NativePaperFinancialUnavailableError(
                "PAPER_RECOVERY_CURRENT_COMPLETE_JOIN_REQUIRED"
            )
        book = before.books[RiskBook.PAPER]
        operations = NativePaperFinancialSource._operating_definition(self)
        observation = operations.observation(
            history,
            machine,
            repository._current(before, RiskBook.PAPER),
            book.states,
            tuple(book.cash_holds),
            effects,
            unresolved,
            now,
            protection,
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
        paper = _paper(binding)
        cover_kind = _economic_store_method(paper, "_native_protection_cover_type")(paper)
        if vars(paper_recovery).get("Cover") is not cover_kind:
            raise NativePaperFinancialUnavailableError(
                "PAPER_RECOVERY_ORIGINAL_COVER_KIND_REQUIRED"
            )
        candidate = operations.cut(*arguments, b"", pending.deadline_ns)
        unit = operations.prepare(candidate)
        raw = canonical_bytes(
            TypeAdapter(PreparedStateEvents).dump_python(
                unit, mode="json", exclude_computed_fields=True
            )
        )
        cut = operations.cut(*arguments, raw, pending.deadline_ns)
        # Authenticate class/slots/hash BEFORE registry membership or fields.
        operations.check(cut)
        binding.operating_cuts[cut] = (
            tuple(getattr(cut, name) for name in operations.fields),
            tuple(getattr(observation, name) for name in operations.observation_fields),
        )
        return cut

    async def _retire_operating_recovery(
        self, pending: _OperatingRecoveryPending, cut: paper_recovery.NativePaperRecoveryCut | None
    ) -> None:
        _economic_originals()
        origin = _CHECK_SOURCE(self, allow_closed=True)
        if len(origin.bound) != 1:
            raise NativePaperFinancialUnavailableError("PAPER_RECOVERY_ORIGINAL_CAPTURE_REQUIRED")
        binding = origin.bound[0]
        task = asyncio.current_task()
        if task is None:
            raise NativePaperFinancialUnavailableError("PAPER_RECOVERY_ORIGINAL_CAPTURE_REQUIRED")
        NativePaperFinancialSource._operating_pending_issued(binding, task, pending)
        runtime, paper = pending.runtime, _paper(binding)
        kind, _capture, storage_operation, check_metadata = _require_native_paper_system_execution(
            _NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION, "_operating_runtime_operations"
        )()
        if type(pending.metadata) is not kind:
            raise NativePaperFinancialUnavailableError("PAPER_RECOVERY_ORIGINAL_CAPTURE_REQUIRED")
        storage = storage_operation(pending.metadata, runtime)
        check_metadata(pending.metadata)
        if storage is not pending.storage or storage.get("_job") is not pending.job:
            raise NativePaperFinancialUnavailableError(
                "PAPER_RECOVERY_CURRENT_COMPLETE_JOIN_REQUIRED"
            )
        surfaces = pending.metadata.system_worker
        if surfaces is None or type(pending.job) is not surfaces[0].cls:
            raise NativePaperFinancialUnavailableError(
                "PAPER_RECOVERY_CURRENT_COMPLETE_JOIN_REQUIRED"
            )
        for surface in surfaces:
            surface.check()
        job = cast("RetainedJob[object]", pending.job)
        # A terminal callback is not executor reap. On withdrawal the
        # original retirement owns that barrier before these locks release.
        if (storage.get("_closed") is True or job.uncollected) and not job.physical_reaped:
            retire = dict(pending.metadata.runtime.slots).get("_begin_retirement")
            if type(retire) is not FunctionType:
                raise NativePaperFinancialUnavailableError(
                    "PAPER_RECOVERY_ORIGINAL_CAPTURE_REQUIRED"
                )
            await asyncio.shield(retire(runtime))
            if not job.physical_reaped:
                raise NativePaperFinancialUnavailableError(
                    "PAPER_RECOVERY_PHYSICAL_RETIREMENT_DEBT"
                )
        await paper.owner.run(lambda writer: _economic_barrier(paper, writer))
        operations = NativePaperFinancialSource._operating_definition(self, allow_closed=True)
        if cut is not None:
            operations.check(cut)
        await pending.resources.aclose()
        if cut is not None:
            binding.operating_cuts.pop(cut, None)
        binding.task = None
        binding.operating_pending.pop(task, None)

    async def _read_operating_recovery(
        self, pending: _OperatingRecoveryPending
    ) -> paper_recovery.NativePaperRecoveryCut:
        _economic_originals()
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
        _journal_repository_definition(repository)
        before = repository._capture_root()

        def read(
            writer: WriterConnection,
        ) -> tuple[
            WriterConnection,
            NativePaperMachineSnapshot,
            tuple[PaperPrimaryEffectDebt, ...],
            tuple[DispatchKey, ...],
            NativePaperProtectionCensus,
        ]:
            machine, effects, unresolved, protection = _economic_store_method(
                paper, "_read_native_operating_recovery"
            )(paper, writer, history, repository, deadline_ns=pending.deadline_ns)
            return writer, machine, effects, unresolved, protection

        writer, machine, effects, unresolved, protection = await paper.owner.run(read)
        NativePaperFinancialSource._operating_pending_current(self, pending)
        _economic_originals()
        return NativePaperFinancialSource._issue_operating_cut(
            self, pending, history, (writer, machine, effects, unresolved, protection), before
        )

    async def _restore_operating_owned(
        self, pending: _OperatingRecoveryPending
    ) -> _EconomicOutcome:
        _economic_originals()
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
            _economic_originals()
            cut = await NativePaperFinancialSource._read_operating_recovery(self, pending)
            repository = runtime.require_started_repository()
            NativePaperFinancialSource._operating_pending_current(self, pending)
            _journal_repository_definition(repository)
            result = await repository._restore_operating_async(cut, deadline_ns=pending.deadline_ns)
            NativePaperFinancialSource._operating_pending_current(self, pending)
            await _core_generation(origin)
        except BaseException as failure:  # noqa: BLE001 -- Retain the original interrupt/outcome until the actual physical barrier retires.
            error = failure
        try:
            _economic_originals()
            await NativePaperFinancialSource._retire_operating_recovery(self, pending, cut)
        except BaseException as cleanup_error:  # noqa: BLE001 -- A cleanup failure remains debt; never masks the original physical outcome.
            pending.error = cleanup_error
            if error is None:
                error = cleanup_error
        # DATA-only existing outcome box: never raise SystemExit/KeyboardInterrupt
        # on this hidden retained Task. The original observing caller raises it.
        _economic_originals()
        outcome = _EconomicOutcome()
        if error is None and result is None:
            error = NativePaperFinancialUnavailableError(
                "PAPER_RECOVERY_ACTUAL_STATE_FULL_REQUIRED"
            )
        outcome.error = error
        if result is not None:
            outcome.value = result.states_after
        return outcome

    def operating_state_unit(
        self, cut: object, work: NativePaperWork, writer: WriterConnection
    ) -> PreparedStateEvents:
        """Same issued physical census on the real Writer, before calculation and FULL."""
        _economic_originals()
        operations = NativePaperFinancialSource._operating_definition(self)
        try:
            operations.check(cut)
        except RepositoryError as error:
            raise NativePaperFinancialUnavailableError(str(error)) from error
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
            or captured.before is not work._before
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
        _require_native_paper_system_execution(
            _NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION, "_operating_runtime_operations"
        )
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
        _economic_store_method(paper, "_check_native_operating_recovery")(
            paper,
            writer,
            captured.observation.history,
            captured.repository,
            captured.observation.machine,
            captured.observation.pending_effects,
            captured.observation.unresolved_dispatches,
            protection=(captured.observation.protection, captured.deadline_ns),
        )
        cover_kind = _economic_store_method(paper, "_native_protection_cover_type")(paper)
        if vars(paper_recovery).get("Cover") is not cover_kind:
            raise NativePaperFinancialUnavailableError(
                "PAPER_RECOVERY_ORIGINAL_COVER_KIND_REQUIRED"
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
        _economic_originals()
        origin = _CHECK_SOURCE(self, allow_closed=True)
        if len(origin.bound) != 1:
            return
        await _protection_operation("quiesce")(self)
        binding = origin.bound[0]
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
        _economic_originals()
        if economic.operations or economic.issued or economic.market_pending or economic.failures:
            raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_UNRETIRED_OPERATION_DEBT")

    def close(self) -> None:
        origin = _CHECK_SOURCE(self, allow_closed=True)
        origin.closed[0] = True
        retained = bool(_protection_operation("close_pending")(self))
        for binding in origin.bound:
            life = binding.primary
            if life is not None:
                life.revoked = True
                for key in life.keys.values():
                    with key.lock:
                        key.revoked = True
                retained = retained or bool(
                    life.tasks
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
        _FUNDING["close"](origin.funding)
        if not retained:
            origin.bound.clear()

    (_segment_root_record,) = (
        expected for name, expected in _SEGMENT_LOCAL_FUNCTIONS if name == "_PAPER_SEGMENT_ROOT"
    )
    _segment_configuration = (
        _segment_root_record,
        _SEGMENT_LOCAL_FUNCTIONS,
        _SEGMENT_NATIVE_GLOBALS,
        (type, FunctionType, tuple, dict, str, len, any, zip, ValueError),
        NativePaperFinancialUnavailableError,
        "PAPER_FINANCIAL_ORIGINAL_INPUTS_REQUIRED",
        PaperConfigurationUnavailable,
    )
    del _segment_root_record

    def _segment_guard(self, segment: ContractVenue) -> ContractVenue:
        """Delegate only the earlier original guard held by the existing VA owner."""
        root, local_table, global_table, primitives, refusal, scope_code, root_error = (
            self.__class__.__dict__["_segment_configuration"]
        )
        (
            kind_of,
            function_kind,
            tuple_kind,
            dict_kind,
            str_kind,
            length_of,
            any_true,
            paired,
            value_error,
        ) = primitives
        own_role = self.__class__.__dict__["_segment_helper_shape"]
        operation = own_role[0]
        if (
            operation.__code__ is not own_role[1]
            or operation.__globals__ is not own_role[2]
            or operation.__closure__ is not own_role[3]
            or operation.__defaults__ is not own_role[5]
            or operation.__kwdefaults__ is not own_role[6]
            or any_true(
                cell.cell_contents is not value
                for cell, value in paired(operation.__closure__ or (), own_role[4], strict=True)
            )
        ):
            raise refusal("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
        root_size, early_size, role_size, roles_size, binding_size = 2, 7, 7, 4, 3
        if (
            kind_of(root) is not tuple_kind
            or length_of(root) != root_size
            or kind_of(root[0]) is not tuple_kind
            or length_of(root[0]) != early_size
            or kind_of(root[0][0]) is not tuple_kind
            or length_of(root[0][0]) != roles_size
            or any_true(
                kind_of(role) is not tuple_kind
                or length_of(role) != role_size
                or kind_of(role[0]) is not function_kind
                for role in root[0][0]
            )
            or kind_of(root[0][2]) is not dict_kind
            or kind_of(root[0][3]) is not dict_kind
            or kind_of(root[0][4]) is not tuple_kind
            or kind_of(root[1]) is not tuple_kind
            or any_true(
                kind_of(binding) is not tuple_kind
                or length_of(binding) != binding_size
                or kind_of(binding[0]) is not dict_kind
                or kind_of(binding[1]) is not str_kind
                for binding in (*root[0][4], *root[1])
            )
        ):
            raise refusal("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
        early, bindings = root
        roles, declared, defining_scope, home, primitive_bindings, guard_row, absent = early
        if (
            home.get("_PAPER_SEGMENT_EARLY") is not early
            or home.get("_PAPER_SEGMENT_ROOT") is not root
            or home.get("_LOCAL_FUNCTIONS") is not local_table
            or home.get("_NATIVE_GLOBALS") is not global_table
            or not any_true(row is guard_row for row in global_table)
            or roles[0][0] is not guard_row[2]
            or defining_scope.get("_NATIVE_SEGMENT_SUPPLIER") is not declared
            or defining_scope.get("_native_segment_operations") is not roles[1][0]
            or home.get("_original_native_functions") is not roles[2][0]
            or home.get("_original_ordering_fields") is not roles[3][0]
            or any_true(
                scope.get(key, absent) is not value
                for scope, key, value in (*primitive_bindings, *bindings)
            )
            or any_true(
                current.__code__ is not code
                or current.__globals__ is not scope
                or current.__closure__ is not cells
                or current.__defaults__ is not defaults
                or current.__kwdefaults__ is not keywords
                or length_of(current.__closure__ or ()) != length_of(values)
                or any_true(
                    cell.cell_contents is not value
                    for cell, value in paired(current.__closure__ or (), values, strict=True)
                )
                for current, code, scope, cells, values, defaults, keywords in roles
            )
        ):
            raise refusal("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
        check, getter = roles[2][0], roles[1][0]
        try:
            check()
            guard, _model = getter()
        except (value_error, root_error) as cause:
            raise refusal("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED") from cause
        if guard is not roles[0][0]:
            raise refusal("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
        try:
            result: ContractVenue = guard(segment)
        except value_error:
            raise refusal(scope_code) from None
        return result

    _segment_helper_shape = (
        _segment_guard,
        _segment_guard.__code__,
        _segment_guard.__globals__,
        _segment_guard.__closure__,
        tuple(cell.cell_contents for cell in _segment_guard.__closure__ or ()),
        _segment_guard.__defaults__,
        _segment_guard.__kwdefaults__,
    )


_SOURCE_SEAL = object()


def _initial_venue_inputs(venue: PaperVenue) -> tuple[object, ...]:
    names = (
        "settings",
        "market",
        "wire",
        "store",
        "intents",
        "waiter",
        "financial_store",
        "_lock",
        "_saved",
        "_state",
    )
    kind = _NATIVE_FLAT_VENUE_DECLARATION[0]
    # The original concrete Venue has only object as its base and keeps these
    # fields in its instance dictionary. Refuse descriptors BEFORE binding them.
    if kind.__bases__ != (object,) or any(name in vars(kind) for name in names):
        raise NativePaperFinancialUnavailableError(
            "PAPER_INITIAL_STATE_ORIGINAL_ACTOR_FIELDS_REQUIRED"
        )
    _declaration(venue, _NATIVE_FLAT_VENUE_DECLARATION)
    return tuple(getattr(venue, name) for name in names)


def _initial_local_state(venue: PaperVenue, saved: PaperSaved | None) -> None:
    """Compare original installed DATA, retaining original actor/record custody."""
    _initial_venue_inputs(venue)  # Refuse field descriptors BEFORE these reads.
    local_saved, local_state = venue._saved, venue._state
    kind, encoder, decoder, declaration = _NATIVE_PAPER_STATE_CODECS
    if (
        encoder[0].__code__ is not encoder[1]
        or decoder[0].__code__ is not decoder[1]
        or any(vars(kind).get(name) is not original for name, original in declaration)
    ):
        raise NativePaperFinancialUnavailableError("PAPER_INITIAL_STATE_ORIGINAL_CODEC_REQUIRED")
    if (
        saved is None
        or local_saved is None
        or local_state is None
        or type(saved) is not PaperSaved
        or type(local_saved) is not PaperSaved
        or type(local_state) is not kind
        or local_saved != saved
        or local_state.scope != venue.scope
        or encoder[0](local_state) != encoder[0](saved.transition.state)
    ):
        raise NativePaperFinancialUnavailableError(
            "PAPER_INITIAL_STATE_LOCAL_RECONCILIATION_CHANGED"
        )


def _make_source_factory() -> tuple[
    Callable[..., NativePaperFinancialSource], Callable[..., _SourceOrigin]
]:
    kind, constructor = NativePaperFinancialSource, NativePaperFinancialSource.__init__
    absent = object()
    methods = tuple(
        (name, method)
        for name, method in vars(kind).items()
        if isinstance(method, (FunctionType, staticmethod, classmethod, property))
    )
    special = tuple(
        (name, vars(kind).get(name, absent))
        for name in (
            "__getattribute__",
            "__getattr__",
            "__new__",
            "__setattr__",
            "__delattr__",
            "__class__",
        )
    )
    completed: weakref.WeakKeyDictionary[
        NativePaperFinancialSource, weakref.ReferenceType[_SourceOrigin]
    ] = weakref.WeakKeyDictionary()

    primary_fixed = tuple(
        (name, globals()[name])
        for name in (
            "_PRIMARY_RECEIVERS",
            "_PRIMARY_READ_LOANS",
            "_PRIMARY_QUERY_CAPTURES",
        )
    )

    segment_kind = NativePaperFinancialSource
    segment_fields = vars
    segment_shape = segment_fields(segment_kind)["_segment_helper_shape"]
    segment_function = segment_fields(segment_kind)["_segment_guard"]
    if type(segment_function) is not FunctionType:
        raise NativePaperFinancialUnavailableError("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
    (
        segment_original,
        segment_code,
        segment_namespace,
        segment_cells,
        segment_values,
        segment_defaults,
        segment_keywords,
    ) = segment_shape
    segment_configuration = segment_fields(segment_kind)["_segment_configuration"]
    segment_class = segment_fields(segment_kind).get("__class__")
    segment_any = any
    segment_paired = zip

    def check(source: NativePaperFinancialSource, *, allow_closed: bool = False) -> _SourceOrigin:
        if any(globals().get(name) is not value for name, value in primary_fixed):
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_ORIGINAL_REGISTRIES_REQUIRED")
        if (
            type(source) is not kind
            or (
                segment_function is not segment_original
                or segment_fields(segment_kind).get("_segment_helper_shape") is not segment_shape
                or segment_fields(segment_kind).get("_segment_configuration")
                is not segment_configuration
                or segment_fields(segment_kind).get("__class__") is not segment_class
                or segment_fields(segment_kind).get("_segment_guard") is not segment_original
                or segment_function.__code__ is not segment_code
                or segment_function.__globals__ is not segment_namespace
                or segment_function.__closure__ is not segment_cells
                or segment_function.__defaults__ is not segment_defaults
                or segment_function.__kwdefaults__ is not segment_keywords
                or segment_any(
                    cell.cell_contents is not value
                    for cell, value in segment_paired(
                        segment_function.__closure__ or (), segment_values, strict=True
                    )
                )
            )
            or any(vars(kind).get(name, absent) is not value for name, value in methods + special)
        ):
            raise NativePaperFinancialUnavailableError(
                "PAPER_FINANCIAL_ORIGINAL_CONSTRUCTOR_REQUIRED"
            )
        for name, original in methods:
            if isinstance(original, FunctionType):
                actual = getattr(source, name, None)
                if (
                    type(actual) is not MethodType
                    or actual.__self__ is not source
                    or actual.__func__ is not original
                ):
                    raise NativePaperFinancialUnavailableError(
                        "PAPER_FINANCIAL_ORIGINAL_METHOD_REQUIRED"
                    )
        witness = completed.get(source)
        origin = getattr(source, "_origin", None)
        if witness is None or witness() is not origin or type(origin) is not _SourceOrigin:
            raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_UNISSUED_SOURCE")
        if origin.closed[0] and not allow_closed:
            raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_SOURCE_CLOSED")
        return origin

    def load(
        settings: Settings,
        store: ExecutionStoreRuntime,
        market: BinanceMarketSource,
        keys: tuple[InstrumentKey, ...],
        *,
        deadline_ns: int,
    ) -> NativePaperFinancialSource:
        if (
            vars(kind).get("__init__") is not constructor
            or (
                segment_function is not segment_original
                or segment_fields(segment_kind).get("_segment_helper_shape") is not segment_shape
                or segment_fields(segment_kind).get("_segment_configuration")
                is not segment_configuration
                or segment_fields(segment_kind).get("__class__") is not segment_class
                or segment_fields(segment_kind).get("_segment_guard") is not segment_original
                or segment_function.__code__ is not segment_code
                or segment_function.__globals__ is not segment_namespace
                or segment_function.__closure__ is not segment_cells
                or segment_function.__defaults__ is not segment_defaults
                or segment_function.__kwdefaults__ is not segment_keywords
                or segment_any(
                    cell.cell_contents is not value
                    for cell, value in segment_paired(
                        segment_function.__closure__ or (), segment_values, strict=True
                    )
                )
            )
            or any(
                vars(kind).get(name, absent) is not original for name, original in methods + special
            )
        ):
            raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_CONSTRUCTOR_CHANGED")
        source = kind(settings, store, market, keys, deadline_ns=deadline_ns, seal=_SOURCE_SEAL)
        completed[source] = weakref.ref(source._origin)
        check(source)
        return source

    return load, check


load_native_flat_financial_source, _CHECK_SOURCE = _make_source_factory()


def _core_metadata(origin: _SourceOrigin) -> None:
    if (
        not _NATIVE_FLAT_GENERATION_CURRENT(
            origin.store, origin.core, origin.generation.lifetime, origin.clock
        )
        or encode_financial(origin.policy) != origin.policy_bytes
    ):
        raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_ORIGINAL_CORE_LIFETIME_CHANGED")
    _FUNDING["require_source"](origin.funding, origin.market, origin.keys)


def _bound(source: NativePaperFinancialSource) -> tuple[_SourceOrigin, _RuntimeBinding]:
    origin = _CHECK_SOURCE(source)
    _core_metadata(origin)
    if len(origin.bound) != 1:
        raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_RUNTIME_NOT_BOUND")
    binding = origin.bound[0]
    runtime, paper = binding.runtime(), binding.paper()
    if runtime is None or paper is None:
        raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_ORIGINAL_RUNTIME_RETIRED")
    _declaration(runtime, _NATIVE_FLAT_RUNTIME_DECLARATION)
    runtime.require_current_metadata()
    if (
        runtime.require_opened_configuration_store() is not origin.store
        or runtime._paper is not paper
        or runtime._open_source is not source
        or runtime._open_policy is not origin.policy
        or runtime._settings is not origin.settings
        or paper.financial is not binding.financial
        or binding.financial.source is not source
        or binding.financial.policy is not binding.financial_policy
        or encode_financial(binding.financial.policy) != origin.policy_bytes
        or paper._financial_scopes != tuple(row.scope for row in origin.settings_by_scope)
    ):
        raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_ORIGINAL_RUNTIME_CHANGED")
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
    _declaration(venue, _NATIVE_FLAT_VENUE_DECLARATION)
    actual_inputs = (
        venue.settings,
        venue.market,
        venue.wire,
        venue.store,
        venue.intents,
        venue.waiter,
        venue.financial_store,
        venue._lock,
    )
    captured = binding.venue_inputs.get(id(venue))
    if (
        not any(venue is actual for actual in binding.venues)
        or venue.store is not _paper(binding)
        or venue.financial_store is not _paper(binding)
        or not any(venue.settings == settings for settings in origin.settings_by_scope)
        or captured is None
        or len(captured) != len(actual_inputs)
        or any(
            before is not current for before, current in zip(captured, actual_inputs, strict=True)
        )
        or venue.market.clock is not origin.clock
    ):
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


def _require_source_policy(
    source: NativePaperFinancialSource, policy: PaperFinancialPolicy
) -> None:
    origin = _CHECK_SOURCE(source)
    if policy is origin.policy:
        if encode_financial(policy) != origin.policy_bytes:
            raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_ORIGINAL_POLICY_REQUIRED")
        return
    current, binding = _bound(source)
    if (
        current is not origin
        or policy is not binding.financial_policy
        or encode_financial(policy) != origin.policy_bytes
    ):
        raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_ORIGINAL_POLICY_REQUIRED")


def _economic_venue_binding(
    source: NativePaperFinancialSource, venue: PaperVenue, *, allow_closed: bool = False
) -> None:
    _economic_originals()
    for operation, code, namespace in _NATIVE_PAPER_ECONOMIC_VENUE_CODES:
        if operation.__code__ is not code or operation.__globals__ is not namespace:
            raise NativePaperFinancialUnavailableError(
                "PAPER_ECONOMIC_ORIGINAL_VENUE_CODE_REQUIRED"
            )
    origin = _CHECK_SOURCE(source, allow_closed=allow_closed)
    if len(origin.bound) != 1:
        raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_VENUE_BINDING_REQUIRED")
    binding = origin.bound[0]
    original = binding.venue_inputs.get(id(venue))
    # Reuse the original defining field-descriptor fence before any field read.
    settings, market, wire, store, intents, waiter, financial, lock, _saved, _state = (
        _initial_venue_inputs(venue)
    )
    actual = (settings, market, wire, store, intents, waiter, financial, lock)
    if (
        type(original) is not tuple
        or len(original) != len(actual)
        or any(before is not after for before, after in zip(original, actual, strict=True))
        or not any(venue is owned for owned in binding.venues)
    ):
        raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_ORIGINAL_VENUE_BINDING_CHANGED")


def _economic_bound(source: NativePaperFinancialSource) -> tuple[_SourceOrigin, _RuntimeBinding]:
    _economic_originals()
    origin = _CHECK_SOURCE(source)
    if len(origin.bound) == 1:
        runtime = origin.bound[0].runtime()
        _class_declaration(_NATIVE_FLAT_RUNTIME_DECLARATION)
        if type(runtime) is not _NATIVE_FLAT_RUNTIME_DECLARATION[0]:
            raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_ORIGINAL_RUNTIME_REQUIRED")
        namespace = object.__getattribute__(runtime, "__dict__")
        repository = namespace.get("repository")
        if repository is not None:
            _journal_repository_definition(repository)
    return _bound(source)


def _economic_borrow(reference: weakref.ReferenceType[object]) -> object:
    if type(reference) is not weakref.ReferenceType:
        raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_ORIGINAL_BORROW_REQUIRED")
    value = reference()
    if value is None:
        raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_BORROWED_OWNER_RETIRED")
    return value


def _economic_originals() -> None:
    for name, kind, surface in _ECONOMIC_HOLDERS:
        if globals().get(name) is not kind:
            raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_ORIGINAL_HOLDER_REQUIRED")
        try:
            surface.check()
        except InvalidCommit as error:
            if str(error) != "PAPER_PREPARATION_ORIGINAL_CLASS_REQUIRED":
                raise
            # Typed Source boundary for a changed defining holder. Not chained: formatting the
            # check frame's _Surface argument renders whole fn.__globals__ (measured 4.2 GB).
            raise NativePaperFinancialUnavailableError(
                "PAPER_ECONOMIC_ORIGINAL_SURFACE_REQUIRED"
            ) from None


def _economic_prices(binding: _EconomicBinding) -> dict[str, FunctionType]:
    """Consume the defining price producer's originals before any lookup/callback."""
    _economic_originals()
    module = sys.modules.get("trader.sys.service.paper_contract_prices")
    if type(module) is not ModuleType:
        raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_NATIVE_PRICE_OWNER_UNAVAILABLE")
    namespace = vars(module)
    kind = namespace.get("_NATIVE_CONTRACT_PRICE_KIND")
    layout = namespace.get("_NATIVE_CONTRACT_PRICE_LAYOUT")
    methods = namespace.get("_NATIVE_CONTRACT_PRICE_METHODS")
    if (
        type(kind) is not type
        or namespace.get("NativePaperContractPrices") is not kind
        or type(binding.prices) is not kind
        or type(layout) is not tuple
        or len(layout) != len(("mro", "namespace", "lookups"))
        or type(methods) is not tuple
    ):
        raise NativePaperFinancialUnavailableError(
            "PAPER_ECONOMIC_ORIGINAL_PRICE_DEFINITION_REQUIRED"
        )
    mro, declared, lookups = layout
    actual, expected = vars(kind), dict(declared)
    if (
        kind.__mro__ != mro
        or any(actual.get(name) is not original for name, original in declared)
        or any(
            name not in expected
            and not (
                name == "__slotnames__"
                and type(value) is list
                and all(type(item) is str for item in value)
                and tuple(value) == tuple(expected.get("__slots__", ()))
            )
            for name, value in actual.items()
        )
        or any(vars(base).get(name) is not value for base, name, value in lookups)
    ):
        raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_ORIGINAL_PRICE_LAYOUT_REQUIRED")
    originals: dict[str, FunctionType] = {}
    for name, operation, code, globals_ in methods:
        if (
            type(operation) is not FunctionType
            or operation.__code__ is not code
            or operation.__globals__ is not globals_
            or globals_ is not namespace
            or actual.get(name) is not operation
        ):
            raise NativePaperFinancialUnavailableError(
                "PAPER_ECONOMIC_ORIGINAL_PRICE_METHOD_REQUIRED"
            )
        originals[name] = cast("FunctionType", operation)
    if tuple(originals) != ("__init__", "latest", "require_source", "close"):
        raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_COMPLETE_PRICE_METHODS_REQUIRED")
    owner = binding.owners
    originals["require_source"](binding.prices, owner.market, clock_bundle=owner.clock_bundle)
    return originals


def _economic_actor(
    binding: _EconomicBinding,
    *,
    source: NativePaperFinancialSource,
    worker: bool = False,
) -> tuple[_ActorOwner, ExecEngine, dict[str, FunctionType]]:
    _economic_originals()
    _economic_venue_binding(source, binding.venue)
    protection = _protection_operation("actor_operations")(binding)
    if protection is not None:
        return cast("tuple[_ActorOwner, ExecEngine, dict[str, FunctionType]]", protection)
    _journal_issuer_definition()
    module = sys.modules.get("trader.sys.service.paper_order_records")
    if type(module) is not ModuleType:
        raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_ORIGINAL_ACTOR_MODULE_REQUIRED")
    issuer = vars(module).get("_NATIVE_PAPER_JOURNAL_ISSUER")
    if type(issuer) is not _JOURNAL_ISSUER_CLASS:
        raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_ORIGINAL_ACTOR_ISSUER_REQUIRED")
    _JOURNAL_ISSUER_CHECK(issuer)
    operations = {name: operation for name, operation, _code, _globals in issuer.operations}
    actor = binding.records
    if type(actor) is not issuer.actor:
        raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_ACTUAL_PRIMARY_ACTOR_REQUIRED")
    owner = operations["_retiring_owned" if worker else "_owned"](actor)
    _journal_repository_definition(owner.repository)
    engine = operations["_engine"](actor, owner)
    if worker:
        admission_module = sys.modules.get("trader.sys.service.paper_entry")
        if type(admission_module) is not ModuleType:
            raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_HANDOFF_DEFINITION_REQUIRED")
        admission_namespace = vars(admission_module)
        original = admission_namespace.get("_PAPER_VENUE_HANDOFF_ORIGINAL")
        if type(original) is not tuple or len(original) != len(("function", "code", "globals")):
            raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_HANDOFF_ORIGINAL_REQUIRED")
        check, code, globals_ = original
        if (
            type(check) is not FunctionType
            or check.__code__ is not code
            or check.__globals__ is not globals_
            or globals_ is not admission_namespace
            or admission_namespace.get("_venue_handoff_owner") is not check
        ):
            raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_HANDOFF_ORIGINAL_CHANGED")
        admitted = cast("FunctionType", check)(owner.admission)
        if admitted.repository is not owner.repository or admitted.runtime is not owner.runtime:
            raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_HANDOFF_OWNER_CHANGED")
    if object.__getattribute__(engine, "__dict__").get("_writes") is not binding.venue:
        raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_ORIGINAL_VENUE_WRITER_REQUIRED")
    return owner, engine, operations


def _setting_read_current(
    source: NativePaperFinancialSource, venue: PaperVenue, *, optional: bool = False
) -> _SettingRead | None:
    _economic_originals()
    _origin, binding = _economic_bound(source)
    economic = binding.economic
    task = asyncio.current_task()
    context = None if economic is None or task is None else economic.setting_reads.get(task)
    if context is None and optional:
        return None
    _SETTING_READ_SURFACE.check()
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
    _economic_originals()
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
    _economic_originals()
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


def _economic_dispatch_originals() -> dict[str, FunctionType]:
    kind = _DISPATCH_BINDING_KIND
    if (
        kind is not _DispatchBindingOriginals
        or type(_DISPATCH_BINDING_ORIGINALS) is not kind
        or any(vars(kind).get(name) is not original for name, original in _DISPATCH_BINDING_LAYOUT)
    ):
        raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_DISPATCH_DEFINITION_REQUIRED")
    operation, code, namespace, closure, contents = _DISPATCH_BINDING_CHECK_ROLE
    original_slot = vars(kind).get("check")
    if (
        type(operation) is not FunctionType
        or type(original_slot) is not staticmethod
        or operation.__code__ is not code
        or operation.__globals__ is not namespace
        or operation.__closure__ is not closure
        or any(
            cell.cell_contents is not original
            for cell, original in zip(closure or (), contents, strict=True)
        )
        or original_slot.__func__ is not operation
        or operation is not _DISPATCH_BINDING_CHECK
        or namespace.get("_DISPATCH_BINDING_CHECK") is not operation
    ):
        raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_DISPATCH_CHECKER_REQUIRED")
    # This actual defining closure rejects a substituted holder/getter/tuple
    # before returning the defining originals. The tuple itself is not authority.
    roles = cast("FunctionType", operation)(_DISPATCH_BINDING_ORIGINALS)
    originals = {name: function for name, function, _code, _globals in roles}
    if originals != {
        "_bind": _dispatch_bind,
        "send_window": send_window,
        "_write": _dispatch_write,
    }:
        raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_DISPATCH_ALIAS_CHANGED")
    return cast("dict[str, FunctionType]", originals)


def _economic_store_method(paper: PaperRepository, name: str) -> FunctionType:
    _economic_backend_originals()
    issuer = _native_paper_issuer()
    if type(paper) is not issuer.kind:
        raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_ORIGINAL_STORE_KIND_REQUIRED")
    backend = object.__getattribute__(paper, "__dict__").get("_native_backend")
    issuer._authenticate(paper, backend, _OriginCheck.PHYSICAL)
    originals = {role: method for role, method, _code, _globals, bound in issuer.economic if bound}
    method = originals.get(name)
    if type(method) is not FunctionType:
        raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_ORIGINAL_STORE_METHOD_REQUIRED")
    return method


def _economic_barrier(paper: PaperRepository, writer: WriterConnection) -> None:
    _economic_store_method(paper, "_home")(writer)
    if writer.transaction_active:
        raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_PHYSICAL_BARRIER_REQUIRED")


# Only original submit_economic installs a completed operation here. The
# binding's reachable pending map alone is DATA and cannot mint an operation.
# Actual pending loans deliberately retain their graph until explicit physical
# retirement; the same original cleanup removes this witness after that barrier.
_ECONOMIC_ORIGINS: weakref.WeakKeyDictionary[_EconomicOperation, tuple[object, ...]] = (
    weakref.WeakKeyDictionary()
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
    _economic_originals()
    if type(operation) is _MarketOperation:
        return _market_issued(source, paper, operation)
    origin = _CHECK_SOURCE(source, allow_closed=True)
    if len(origin.bound) != 1 or type(operation) is not _EconomicOperation:
        raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_ISSUED_OPERATION_REQUIRED")
    binding = origin.bound[0]
    economic: _EconomicBinding | None = _protection_operation("select_economic")(source, operation)
    if economic is None or binding.paper() is not paper:
        raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_SAME_STORE_REQUIRED")
    witness = economic.issued.get(id(operation))
    if (
        witness is None
        or witness[0] is not operation
        or _ECONOMIC_ORIGINS.get(operation) is not witness[1]
        or operation.source() is not source
        or operation.binding is not economic
        or len(witness[1]) != len(_ECONOMIC_OPERATION_FIELDS)
        or any(
            original is not current
            for original, current in zip(
                witness[1],
                tuple(getattr(operation, name) for name in _ECONOMIC_OPERATION_FIELDS),
                strict=True,
            )
        )
    ):
        raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_OPERATION_ORIGIN_CHANGED")
    return operation


def _economic_worker_current(
    source: NativePaperFinancialSource,
    operation: _EconomicOperation | _MarketOperation,
    writer: WriterConnection,
) -> None:
    """Recheck captured original caller on the worker; never infer a worker Task grant."""
    _economic_originals()
    if type(operation) is _MarketOperation:
        _market_current(source, operation, writer=writer)
        return
    if not isinstance(operation, _EconomicOperation):
        raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_ISSUED_OPERATION_REQUIRED")
    origin, _binding = _economic_bound(source)
    if _protection_operation("select_economic")(source, operation) is not operation.binding:
        raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_OWNER_CHANGED")
    actor_owner, _engine, _methods = _economic_actor(operation.binding, source=source, worker=True)
    if operation.protection is not None:
        _protection_operation("check_economic_stage")(source, operation)
    if (
        operation.setting is None
        and operation.protection is None
        and (
            type(operation.request) is not OrderRequest
            or canonical_bytes(operation.request.model_dump(mode="json")) != operation.request_bytes
        )
    ):
        raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_ORIGINAL_REQUEST_CHANGED")
    repository = actor_owner.repository
    _journal_repository_definition(repository)
    if repository.machine_snapshot() is not operation.machine_before:
        raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_INSTALLED_MACHINE_CHANGED")
    if (
        operation.phase.revoked
        or operation.caller.done()
        or operation.caller.cancelling()
        or origin.clock.monotonic_ns() >= operation.deadline_ns
        or actor_owner.state.tasks.get(operation.caller) is not operation.actor_lease
        or repository._capture_root() is not operation.before
        or repository._store is not operation.backend
        or repository._digest != operation.previous_digest
        or repository._configuration is not operation.configuration_epoch
        or repository.paper_configuration(RiskBook.PAPER) is not operation.configuration
        or not operation.binding.venue._lock.locked()
        or (
            _operation_parent_fingerprint(operation)
            if operation.setting is None
            else _setting_parent_worker_fingerprint(operation, writer)
        )
        != operation.receipt_fingerprint
    ):
        raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_PREEFFECT_CURRENTNESS_LOST")


def _economic_operation_current(
    source: NativePaperFinancialSource, venue: PaperVenue
) -> _EconomicOperation:
    _economic_originals()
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
    witness = economic.issued.get(id(operation))
    if (
        witness is None
        or witness[0] is not operation
        or any(
            before is not current
            for before, current in zip(
                witness[1],
                tuple(getattr(operation, name) for name in _ECONOMIC_OPERATION_FIELDS),
                strict=True,
            )
        )
        or operation.source() is not source
        or operation.binding is not economic
        or operation.phase.task is not task
        or operation.phase.revoked
        or operation.caller.done()
        or operation.caller.cancelling()
        or origin.clock.monotonic_ns() >= operation.deadline_ns
        or not venue._lock.locked()
    ):
        raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_OPERATION_REVOKED")
    if operation.protection is not None:
        _protection_operation("check_economic_stage")(source, operation)
    if (
        operation.setting is None
        and operation.protection is None
        and (
            type(operation.request) is not OrderRequest
            or canonical_bytes(operation.request.model_dump(mode="json")) != operation.request_bytes
        )
    ):
        raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_ORIGINAL_REQUEST_CHANGED")
    actor_owner, _engine, _methods = _economic_actor(economic, source=source)
    if (
        actor_owner.state.tasks.get(operation.caller) is not operation.actor_lease
        or actor_owner.repository._capture_root() is not operation.before
        or actor_owner.repository._store is not operation.backend
        or actor_owner.repository._digest != operation.previous_digest
        or _operation_parent_fingerprint(operation) != operation.receipt_fingerprint
    ):
        raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_ORIGINAL_CALLER_OR_ROOT_CHANGED")
    return operation


_ECONOMIC_OPERATION_FIELDS = tuple(_EconomicOperation.__annotations__)
_MARKET_OPERATION_FIELDS = tuple(_MarketOperation.__annotations__)
_MARKET_PENDING_FIELDS = tuple(_MarketPending.__annotations__)
_MARKET_PENDING_ORIGINS: weakref.WeakKeyDictionary[_MarketPending, tuple[object, ...]] = (
    weakref.WeakKeyDictionary()
)
_MARKET_ORIGINS: weakref.WeakKeyDictionary[_MarketOperation, tuple[object, ...]] = (
    weakref.WeakKeyDictionary()
)


def _market_pending_issued(source: NativePaperFinancialSource, pending: object) -> _MarketPending:
    _economic_originals()
    origin = _CHECK_SOURCE(source, allow_closed=True)
    if type(pending) is not _MarketPending or len(origin.bound) != 1:
        raise NativePaperFinancialUnavailableError("PAPER_MARKET_ISSUED_PENDING_REQUIRED")
    witness = _MARKET_PENDING_ORIGINS.get(pending)
    if (
        witness is None
        or len(witness) != len(_MARKET_PENDING_FIELDS) + 1
        or any(
            a is not b
            for a, b in zip(
                witness[:-1],
                tuple(getattr(pending, name) for name in _MARKET_PENDING_FIELDS),
                strict=True,
            )
        )
        or pending.source() is not source
        or origin.bound[0].economic is not pending.binding
        or origin.bound[0].runtime() is not pending.runtime
        or pending.phase.task is not witness[-1]
        or pending.phase.resources is not pending.resources
        or pending.binding.market_pending.get(cast("asyncio.Task[object]", witness[-1]))
        is not pending
    ):
        raise NativePaperFinancialUnavailableError("PAPER_MARKET_PENDING_ORIGIN_CHANGED")
    return pending


def _market_pending_permission(source: NativePaperFinancialSource, pending: _MarketPending) -> None:
    _market_pending_issued(source, pending)
    origin, binding = _economic_bound(source)
    owner, engine, _methods = _economic_actor(pending.binding, source=source)
    repository = owner.repository
    if (
        binding.runtime() is not pending.runtime
        or pending.phase.task is not asyncio.current_task()
        or pending.caller.done()
        or pending.caller.cancelling()
        or pending.phase.revoked
        or origin.clock.monotonic_ns() >= pending.deadline_ns
        or engine is not pending.engine
        or pending.binding.records is not pending.actor
        or pending.binding.prices is not pending.prices
        or repository._store is not pending.backend
        or repository._configuration is not pending.epoch
    ):
        raise NativePaperFinancialUnavailableError("PAPER_MARKET_ADMISSION_CHANGED")


def _market_pending_current(source: NativePaperFinancialSource, pending: _MarketPending) -> None:
    _market_pending_permission(source, pending)
    owner, _engine, methods = _economic_actor(pending.binding, source=source)
    if (
        owner.repository._capture_root() is not pending.before
        or methods["_snapshot"](pending.actor) is not pending.machine
    ):
        raise NativePaperFinancialUnavailableError("PAPER_MARKET_ADMISSION_CHANGED")


def _market_task_operation(
    source: NativePaperFinancialSource, venue: PaperVenue
) -> _MarketOperation | None:
    _economic_originals()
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
    _economic_originals()
    origin = _CHECK_SOURCE(source, allow_closed=True)
    if type(operation) is not _MarketOperation or len(origin.bound) != 1:
        raise NativePaperFinancialUnavailableError("PAPER_MARKET_ISSUED_OPERATION_REQUIRED")
    binding = origin.bound[0]
    economic = binding.economic
    if economic is None or binding.paper() is not paper:
        raise NativePaperFinancialUnavailableError("PAPER_MARKET_SAME_STORE_REQUIRED")
    witness = economic.issued.get(id(operation))
    if (
        witness is None
        or witness[0] is not operation
        or _MARKET_ORIGINS.get(operation) is not witness[1]
        or operation.source() is not source
        or operation.binding is not economic
        or len(witness[1]) != len(_MARKET_OPERATION_FIELDS)
        or any(
            a is not b
            for a, b in zip(
                witness[1],
                tuple(getattr(operation, name) for name in _MARKET_OPERATION_FIELDS),
                strict=True,
            )
        )
    ):
        raise NativePaperFinancialUnavailableError("PAPER_MARKET_OPERATION_ORIGIN_CHANGED")
    _market_pending_issued(source, operation.pending)
    if (
        operation.pending.phase is not operation.phase
        or operation.pending.binding is not operation.binding
        or operation.pending.caller is not operation.caller
        or operation.pending.deadline_ns != operation.deadline_ns
    ):
        raise NativePaperFinancialUnavailableError("PAPER_MARKET_PENDING_OPERATION_CHANGED")
    kind = _market_clock_definition()
    if type(operation.clock) is not kind:
        raise NativePaperFinancialUnavailableError("PAPER_MARKET_ORIGINAL_CLOCK_CHANGED")
    clock_values = object.__getattribute__(operation.clock, "__dict__")
    if (
        operation.phase.clock is not operation.clock
        or operation.phase.funding is not operation.funding
        or type(clock_values) is not dict
        or set(clock_values) != {"utc_ns", "mono_ns"}
        or type(clock_values["utc_ns"]) is not int
        or type(clock_values["mono_ns"]) is not int
        or clock_values["utc_ns"] != operation.clock_utc_ns
        or clock_values["mono_ns"] != operation.clock_mono_ns
    ):
        raise NativePaperFinancialUnavailableError("PAPER_MARKET_ORIGINAL_CLOCK_CHANGED")
    return operation


def _market_clock_definition() -> type[PaperOperationClock]:
    """Authenticate the defining completion before any new constructor/getter."""
    module = sys.modules.get("trader.adapters.paper.state")
    if type(module) is not ModuleType:
        raise NativePaperFinancialUnavailableError("PAPER_MARKET_CLOCK_DEFINITION_REQUIRED")
    namespace = vars(module)
    role = namespace.get("_NATIVE_PAPER_OPERATION_CLOCK_ROLE")
    completion = namespace.get("_NATIVE_PAPER_OPERATION_CLOCK_COMPLETION")
    if type(role) is not tuple or len(role) != len(
        ("function", "code", "globals", "closure", "contents")
    ):
        raise NativePaperFinancialUnavailableError("PAPER_MARKET_CLOCK_DEFINITION_REQUIRED")
    require, code, original_globals, closure, contents = role
    if type(require) is not FunctionType:
        raise NativePaperFinancialUnavailableError("PAPER_MARKET_CLOCK_DEFINITION_REQUIRED")
    check = require
    if (
        namespace.get("_require_native_paper_operation_clock") is not check
        or check.__code__ is not code
        or check.__globals__ is not original_globals
        or original_globals is not namespace
        or check.__closure__ is not closure
        or type(contents) is not tuple
        or len(closure or ()) != len(contents)
        or any(
            cell.cell_contents is not value
            for cell, value in zip(closure or (), contents, strict=True)
        )
    ):
        raise NativePaperFinancialUnavailableError("PAPER_MARKET_CLOCK_DEFINITION_REQUIRED")
    kind = check(completion)
    if kind is not PaperOperationClock:
        raise NativePaperFinancialUnavailableError("PAPER_MARKET_ORIGINAL_CLOCK_ALIAS_REQUIRED")
    return kind


def _market_current(
    source: NativePaperFinancialSource,
    operation: _MarketOperation,
    *,
    writer: WriterConnection | None = None,
) -> None:
    origin, binding = _economic_bound(source)
    _market_issued(source, _paper(binding), operation)
    _economic_venue_binding(source, operation.binding.venue)
    owner, engine, _methods = _economic_actor(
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
        or engine is not operation.engine
        or operation.binding.records is not operation.actor
        or operation.binding.prices is not operation.prices
        or operation.phase.revoked
        or operation.caller.done()
        or operation.caller.cancelling()
        or origin.clock.monotonic_ns() >= operation.deadline_ns
        or repository._capture_root() is not operation.before
        or repository.machine_snapshot() is not operation.machine_before
        or repository._digest != operation.previous_digest
        or repository._store is not operation.backend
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


_SETTING_READ_SURFACE = _surface(_SettingRead)
_SETTING_RESULT_SURFACE = _surface(_SettingResult)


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
    _SETTING_READ_SURFACE.check()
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


def _setting_parent_worker_fingerprint(
    operation: _EconomicOperation, writer: WriterConnection
) -> str:
    _setting_parent_worker(operation, writer)
    return _setting_parent_fingerprint(cast("_SystemStage", operation.setting))


def _setting_parent_fingerprint(stage: _SystemStage) -> str:
    held = stage.inputs.held
    if held.answer is None:
        raise NativePaperFinancialUnavailableError("PAPER_SETTING_PARENT_ANSWER_REQUIRED")
    return sha256(
        canonical_bytes(
            {
                "intent": loads_strict(held.intent.model_dump_json().encode("utf-8")),
                "answer": loads_strict(held.answer.model_dump_json().encode("utf-8")),
                "policy_hash": stage.inputs.inputs.policy_hash,
                "is_fast": stage.inputs.inputs.is_fast,
            }
        )
    ).hexdigest()


def _operation_parent_fingerprint(operation: _EconomicOperation) -> str:
    if operation.setting is None:
        return _fingerprint(cast("DecisionReceipt", operation.receipt))
    _setting_parent(operation)
    return _setting_parent_fingerprint(cast("_SystemStage", operation.setting))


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


def _make_primary_query_order() -> Callable[[], Callable[..., Awaitable[OrderEvidence | None]]]:
    module = sys.modules["trader.execution.tools"]
    namespace = vars(module)
    operation = _query_order
    role = (
        operation.__code__,
        operation.__globals__,
        operation.__closure__,
        tuple(cell.cell_contents for cell in operation.__closure__ or ()),
        operation.__defaults__,
        operation.__kwdefaults__,
    )
    aliases = tuple(
        (name, namespace[name])
        for name in (
            "VenueResult",
            "VenueOrder",
            "OrderEvidence",
            "EvidenceSource",
            "OutcomeClass",
            "ToolError",
        )
    )

    def require() -> Callable[..., Awaitable[OrderEvidence | None]]:
        if (
            sys.modules.get("trader.execution.tools") is not module
            or namespace.get("query_order") is not operation
            or _query_order is not operation
            or operation.__code__ is not role[0]
            or operation.__globals__ is not role[1]
            or operation.__closure__ is not role[2]
            or operation.__defaults__ is not role[4]
            or operation.__kwdefaults__ is not role[5]
            or any(
                cell.cell_contents is not value
                for cell, value in zip(operation.__closure__ or (), role[3], strict=True)
            )
            or any(namespace.get(name) is not value for name, value in aliases)
        ):
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_QUERY_ORIGINAL_TOOL_REQUIRED")
        return operation

    return require


_primary_query_order = _make_primary_query_order()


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


def _financial_read_origin(operation: str) -> tuple[object, ...]:
    """The parent-declared native PAPER read origin, exactly as the Service checks it.

    It reads only the lower package's own defining table, never a Hub instance, so a
    consumer-side capture cannot authenticate a donated reader on both sides.
    """
    import sys  # noqa: PLC0415 -- Fixed own-package defining origin only.
    from types import FunctionType, ModuleType  # noqa: PLC0415 -- Builtin types before module fields.
    from typing import cast  # noqa: PLC0415 -- Typed fixed metadata after original guards.

    from trader import marketdata as parent  # noqa: PLC0415 -- Same-package lower origin; no Core backedge.

    if type(parent) is not ModuleType or sys.modules.get("trader.marketdata") is not parent:
        raise RuntimeError("PAPER_READ_DEFINING_ORIGIN_REQUIRED")
    home = vars(parent)
    rows = home.get("_NATIVE_PAPER_READ_ORIGIN_OPERATIONS")
    definitions = home.get("_NATIVE_PAPER_READ_ORIGIN_DEFINITIONS")
    if type(rows) is not tuple or type(definitions) is not tuple:
        raise RuntimeError("PAPER_READ_DEFINING_ORIGIN_REQUIRED")
    expected = {
        "_declare_native_paper_universe_read_origin",
        "_declare_native_paper_hub_read_origin",
        "_require_native_paper_universe_read_origin",
        "_require_native_paper_hub_read_origin",
    }
    operations: dict[str, FunctionType] = {}
    helpers = set()
    absent = object()
    for table, exported in ((rows, True), (definitions, False)):
        for row in table:
            if (
                type(row) is not tuple
                or len(row) != len(("name", "role"))
                or type(row[0]) is not str
            ):
                raise RuntimeError("PAPER_READ_DEFINING_ORIGIN_REQUIRED")
            name, role = row
            if type(role) is not tuple or len(role) != len(
                (
                    "function",
                    "code",
                    "namespace",
                    "cells",
                    "values",
                    "defaults",
                    "kwdefaults",
                    "kwitems",
                )
            ):
                raise RuntimeError("PAPER_READ_DEFINING_ORIGIN_REQUIRED")
            fn, code, namespace, cells, values, defaults, kwdefaults, kwitems = role
            if (
                type(fn) is not FunctionType
                or fn.__code__ is not code
                or fn.__globals__ is not namespace
                or namespace is not home
                or fn.__closure__ is not cells
                or type(values) is not tuple
                or len(fn.__closure__ or ()) != len(values)
                or any(
                    c.cell_contents is not v
                    for c, v in zip(fn.__closure__ or (), values, strict=True)
                )
                or fn.__defaults__ is not defaults
                or fn.__kwdefaults__ is not kwdefaults
                or type(kwitems) is not tuple
                or len(fn.__kwdefaults__ or {}) != len(kwitems)
                or any((fn.__kwdefaults__ or {}).get(n, absent) is not v for n, v in kwitems)
                or home.get(name) is not fn
            ):
                raise RuntimeError("PAPER_READ_DEFINING_ORIGIN_REQUIRED")
            if exported:
                if name in operations:
                    raise RuntimeError("PAPER_READ_DEFINING_ORIGIN_REQUIRED")
                operations[name] = cast("FunctionType", fn)
            else:
                if name in helpers:
                    raise RuntimeError("PAPER_READ_DEFINING_ORIGIN_REQUIRED")
                helpers.add(name)
    if operations.keys() != expected or helpers != {
        "_paper_read_function_role",
        "_paper_read_check_role",
        "_paper_read_parent_current",
        "_paper_read_declare",
        "_paper_read_require",
    }:
        raise RuntimeError("PAPER_READ_DEFINING_ORIGIN_REQUIRED")
    return cast("tuple[object, ...]", operations[operation]())


def _native_quote_actual_adapter(
    gateway: FunctionType, kind: type[object], source_context: FunctionType
) -> FunctionType:
    raw_type, raw_vars = type, vars
    function_kind = FunctionType
    error = NativePaperFinancialUnavailableError
    source_slot, hub_slot = (raw_vars(kind)[name] for name in ("_source", "_hub"))

    def actual(
        repository: NativePaperRiskRepository, owner: object, name: str
    ) -> tuple[object, ...]:
        # Authentic issued Source + earlier Native kind BEFORE any owner fields.
        gateway(repository, owner, name)
        if raw_type(owner) is not kind:
            raise error("PAPER_QUOTE_ORIGINAL_CONSUMER_REQUIRED")
        source, hub = source_slot.__get__(owner, kind), hub_slot.__get__(owner, kind)
        native = source_context(source)
        if native is None or native.repository_owner is not repository:
            raise error("PAPER_QUOTE_ORIGINAL_OWNER_REQUIRED")
        callbacks = raw_vars(raw_type(source))
        read, validate = (
            callbacks["quote_statistics_24h_snapshot"],
            callbacks["_validate_quote_statistics_24h_read"],
        )
        if raw_type(read) is not function_kind or raw_type(validate) is not function_kind:
            raise error("PAPER_QUOTE_ORIGINAL_CALLBACK_REQUIRED")
        return source, hub, read, validate

    if actual.__class__ is not FunctionType:
        raise error("PAPER_QUOTE_ORIGINAL_CALLBACK_REQUIRED")
    return actual


def _native_quote_refresh_adapter(
    actual: FunctionType, segment_supplier: FunctionType
) -> FunctionType:
    raw_type, key_kind = type, InstrumentKey
    native_usdm = ContractVenue.USD_M
    error = NativePaperFinancialUnavailableError

    async def refresh(
        repository: NativePaperRiskRepository, owner: object, key: InstrumentKey
    ) -> HubQuoteStatistics24hRead:
        source, hub, read, validate = actual(repository, owner, "refresh")
        if raw_type(key) is not key_kind:
            raise error("PAPER_QUOTE_ORIGINAL_INSTRUMENT_REQUIRED")
        require_binance_segment = segment_supplier()
        require_binance_segment(key.segment)
        if key.segment is not native_usdm:
            raise error("PAPER_QUOTE_ORIGINAL_INSTRUMENT_REQUIRED")
        reading: HubQuoteStatistics24hRead = await read(source, key.symbol)
        current_source, current_hub, current_read, current_validate = actual(
            repository, owner, "refresh"
        )
        if (
            current_source is not source
            or current_hub is not hub
            or current_read is not read
            or current_validate is not validate
        ):
            raise error("PAPER_QUOTE_ORIGINAL_OWNER_REQUIRED")
        validate(source, reading)
        return reading

    if refresh.__class__ is not FunctionType:
        raise error("PAPER_QUOTE_ORIGINAL_CALLBACK_REQUIRED")
    return refresh


def _native_quote_view_adapter(
    read_origin: Callable[[str], tuple[object, ...]] = _financial_read_origin,
) -> FunctionType:
    """The original Hub View ``symbol``/``verdict`` through the parent-declared read origin."""
    raw_type, raw_dict, function_kind = type, dict, FunctionType
    view_reader, error = "view_reads", NativePaperFinancialUnavailableError

    def view_reads(hub: object, view: object) -> tuple[FunctionType, FunctionType]:
        # The parent HUB read origin rechecks its declared completion surfaces first; the
        # View reader frozen in that declaration then authenticates the original View class
        # and both callbacks BEFORE either is retrieved or dispatched.
        origin = read_origin("_require_native_paper_hub_read_origin")
        completion = origin[6]
        surfaces = cast(
            "tuple[tuple[object, object, tuple[tuple[str, object], ...], object], ...]",
            origin[9],
        )
        reader: object = None
        for owner, _lineage, image, _access in surfaces:
            if owner is raw_type(completion):
                reader = raw_dict(image).get(view_reader)
        if raw_type(reader) is not function_kind:
            raise error("PAPER_QUOTE_ORIGINAL_CALLBACK_REQUIRED")
        actual_view, symbol, verdict = cast(
            "Callable[[object, object], tuple[object, FunctionType, FunctionType]]", reader
        )(completion, hub)
        if actual_view is not view:
            raise error("PAPER_QUOTE_ORIGINAL_OWNER_REQUIRED")
        return symbol, verdict

    if view_reads.__class__ is not FunctionType:
        raise error("PAPER_QUOTE_ORIGINAL_CALLBACK_REQUIRED")
    return view_reads


def _native_quote_quote_adapter(
    actual: FunctionType,
    kind: type[object],
    segment_supplier: FunctionType,
    view_reads: FunctionType,
) -> FunctionType:
    """Raw quote currency and price AS REPORTED at exchange closeTime, never trade-event time."""
    raw_type, raw_vars, raw_get = type, vars, object.__getattribute__
    key_kind = InstrumentKey
    native_usdm = ContractVenue.USD_M
    error = NativePaperFinancialUnavailableError
    cache_slot, clock_slot = (raw_vars(kind)[name] for name in ("_cache", "_clock"))
    corrected_kind, quote_kind = RepositoryClock, MarketQuote
    mark_kind, volume_kind, top_kind = MarkSample, VolumeSample, TopSample
    quality_of, liquidity_source, factor = SymbolQuality.of, LiquiditySource.MARKET_VIEW, NS_PER_MS

    def receipt_utc(now: int, after: int, received: int | None) -> int | None:
        if received is None or received < 0 or received > after:
            return None
        converted = now - (after - received)
        return None if converted < 0 else converted

    def quote(
        repository: NativePaperRiskRepository, owner: object, key: InstrumentKey
    ) -> MarketQuote | None:
        source, hub, _read, validate = actual(repository, owner, "quote")
        if raw_type(key) is not key_kind:
            return None
        require_binance_segment = segment_supplier()
        require_binance_segment(key.segment)
        reading = (
            cache_slot.__get__(owner, kind).get(key.symbol) if key.segment is native_usdm else None
        )
        if reading is None:
            return None
        validate(source, reading)
        clock = clock_slot.__get__(owner, kind)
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
        # Each actual validator crosses the existing defining Hub/state bridge.
        validate(source, reading)
        view_property = raw_vars(raw_type(hub))["view"]
        view = view_property.fget(hub)
        validate(source, reading)
        if raw_get(hub, "__dict__").get("_view") is not view:
            raise error("PAPER_QUOTE_ORIGINAL_OWNER_REQUIRED")
        # Original View slots are authenticated before retrieval, then the retained one runs.
        read_symbol, _read_verdict = view_reads(hub, view)
        snapshot = read_symbol(view, key.symbol)
        validate(source, reading)
        if raw_get(hub, "__dict__").get("_view") is not view:
            raise error("PAPER_QUOTE_ORIGINAL_OWNER_REQUIRED")
        _read_symbol, read_verdict = view_reads(hub, view)
        quality = read_verdict(view, key.symbol)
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

    if quote.__class__ is not FunctionType:
        raise error("PAPER_QUOTE_ORIGINAL_CALLBACK_REQUIRED")
    return quote


def _native_quote_operation(name: str) -> FunctionType:
    """Read only original Native DATA operations through the existing Source declaration."""
    _economic_originals()
    carrier = NativePaperFinancialSource.__dict__["_native_quote_consumer_carrier"]
    role, token = carrier.__self__[2:4]
    original = role[0]
    if (
        type(original) is not FunctionType
        or original.__code__ is not role[1]
        or original.__globals__ is not role[2]
        or original.__closure__ is not role[3]
        or original.__defaults__ is not role[5]
        or original.__kwdefaults__ is not role[6]
        or len(original.__closure__ or ()) != len(role[4])
        or any(
            cell.cell_contents is not value
            for cell, value in zip(original.__closure__ or (), role[4], strict=True)
        )
        or type(name) is not str
        or name not in ("_native_market_quotes", "_native_market_quote_operation")
    ):
        raise NativePaperFinancialUnavailableError("PAPER_QUOTE_ORIGINAL_CONSUMER_REQUIRED")
    result: FunctionType = original(token, name)
    return result


def _native_quote_consumer_functions(
    namespace: dict[str, Any], kind: type[object]
) -> tuple[FunctionType, ...]:
    functions = tuple(
        fn
        for name, fn in namespace.items()
        if type(fn) is FunctionType
        and (
            name.startswith("_native_quote_")
            or name in ("_native_market_quotes", "_native_market_quote_operation")
        )
    ) + tuple(fn for fn in vars(kind).values() if type(fn) is FunctionType)
    retained = list(functions)
    # A finite defining metadata walk, not an owner/loan/issuance registry.
    for fn in retained:
        for cell in fn.__closure__ or ():
            child = cell.cell_contents
            if type(child) is FunctionType and all(child is not old for old in retained):
                retained.append(child)
    return tuple(retained)


def _native_quote_consumer_function(candidate: object) -> FunctionType:
    if type(candidate) is not FunctionType:
        raise NativePaperFinancialUnavailableError("PAPER_QUOTE_ORIGINAL_CONSUMER_REQUIRED")
    return candidate


def _make_native_quote_consumer_carrier(
    functions: Callable[
        [dict[str, Any], type[object]], tuple[FunctionType, ...]
    ] = _native_quote_consumer_functions,
    defining: Callable[[object], FunctionType] = _native_quote_consumer_function,
    actual_reading: Callable[..., FunctionType] = _native_quote_actual_adapter,
    refreshing: Callable[..., FunctionType] = _native_quote_refresh_adapter,
    quoting: Callable[..., FunctionType] = _native_quote_quote_adapter,
    viewing: Callable[[], FunctionType] = _native_quote_view_adapter,
) -> MethodType:
    """Capture lower defining metadata before this actual Source is declared.

    This existing Source completion roots its retained metadata after this EOF.
    Pre-first-Source import donation is NOT qualified by this snapshot alone;
    the earlier original Native counterpart remains a required dependency.
    """
    raw_type, every, paired, size = type, all, zip, len
    tuple_kind, text_kind = tuple, str
    error = NativePaperFinancialUnavailableError
    native_require = _require_native_paper_system_execution
    native_token = _NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION
    # Earlier Native completion authenticates its kind BEFORE this class lookup.
    native_require(native_token, "_native_market_quote_operation")
    gateway = native_require(native_token, "_native_quote_consumer_operation")
    segment_supplier = native_require(native_token, "_native_quote_segment_guard")
    kind = native_quote_owner.NativeMarketQuotes
    namespace = vars(native_quote_owner)
    surface = _surface(kind, tuple(kind.__annotations__))
    format_surfaces = tuple(
        _surface(model)
        for model in (
            RepositoryClock,
            MarketQuote,
            MarkSample,
            VolumeSample,
            TopSample,
            SymbolQuality,
        )
    )
    retained = functions(namespace, kind)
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
        for fn in retained
    )
    absent = object()
    operands = tuple(
        (name, namespace.get(name, absent))
        for name in (
            "NativeMarketQuotes",
            "_native_market_quotes",
            "_native_market_quote_operation",
            "type",
            "vars",
            "tuple",
            "len",
            "any",
            "all",
            "zip",
            "object",
            "FunctionType",
            "RepositoryClock",
            "_NATIVE_REPOSITORY_CLOCK_CLASS",
            "_NATIVE_REPOSITORY_CLOCK_LAYOUT",
            "_NATIVE_REPOSITORY_CLOCK_METHODS",
            "NativeQuoteUnavailableError",
            "asyncio",
            "NS_PER_MS",
            "ContractVenue",
            "InstrumentKey",
            "MarketQuote",
            "SymbolQuality",
            "MarkSample",
            "VolumeSample",
            "TopSample",
            "LiquiditySource",
            "native_paper_source",
        )
    )
    slots = tuple(vars(kind)[name] for name in ("_source", "_hub", "_repository", "_clock"))
    source_context = sys.modules["trader.admin.ctl.market_source"].__dict__[
        "_CONTRACT_SOURCE_CONTEXT"
    ]
    actual = actual_reading(gateway, kind, source_context)
    refresh, quote = (
        refreshing(actual, segment_supplier),
        quoting(actual, kind, segment_supplier, viewing()),
    )
    adapter_functions = functions(
        {"_native_quote_refresh": refresh, "_native_quote_quote": quote}, kind
    )
    adapter_roles = tuple(
        (
            fn,
            fn.__code__,
            fn.__globals__,
            fn.__closure__,
            tuple(cell.cell_contents for cell in fn.__closure__ or ()),
            fn.__defaults__,
            fn.__kwdefaults__,
        )
        for fn in (*adapter_functions, defining(native_require))
    )
    context_role = (
        source_context,
        source_context.__code__,
        source_context.__globals__,
        source_context.__closure__,
        tuple(cell.cell_contents for cell in source_context.__closure__ or ()),
        source_context.__defaults__,
        source_context.__kwdefaults__,
    )

    def require(
        _metadata: object,
        source: NativePaperFinancialSource,
        repository: NativePaperRiskRepository,
        owner: object,
        name: str,
    ) -> FunctionType:
        origin, binding = _economic_bound(source)
        runtime = binding.runtime()
        if runtime is None or runtime.repository is not repository:
            raise error("PAPER_QUOTE_ORIGINAL_REPOSITORY_REQUIRED")
        if raw_type(name) is not text_kind or name not in ("refresh", "quote"):
            raise error("PAPER_QUOTE_UNKNOWN_OPERATION")
        native_require(native_token, "_native_market_quote_operation")
        if (
            native_quote_owner.NativeMarketQuotes is not kind
            or not every(namespace.get(key, absent) is value for key, value in operands)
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
                for fn, code, home, cells, values, defaults, keywords in (
                    *roles,
                    *adapter_roles,
                    context_role,
                )
            )
        ):
            raise error("PAPER_QUOTE_ORIGINAL_CONSUMER_REQUIRED")
        surface.check()
        for model in format_surfaces:
            model.check()
        if raw_type(owner) is tuple_kind:
            if name != "quote" or owner.__class__ is not tuple_kind or size(owner) != size(slots):
                raise error("PAPER_QUOTE_ORIGINAL_CONSTRUCTION_REQUIRED")
            actual_source, actual_hub, actual_repository, actual_clock = owner
        else:
            if raw_type(owner) is not kind:
                raise error("PAPER_QUOTE_ORIGINAL_CONSUMER_REQUIRED")
            actual_source, actual_hub, actual_repository, actual_clock = (
                slot.__get__(owner, kind) for slot in slots
            )
        # The actual current market Source is owned by this repository's real
        # controller. It may follow the earlier bootstrap Source in the same
        # lawful lifecycle; the original context authenticates that current
        # owner before any candidate Source class/getter/callback lookup.
        native = source_context(actual_source)
        if (
            native is None
            or native.repository_owner is not repository
            or native.hub.get("_clock") is not origin.clock
            or actual_repository is not repository
            or actual_clock is not origin.clock
            or (
                actual_hub is not native.source.get("_hub")
                and not (raw_type(owner) is tuple_kind and actual_hub is None)
            )
        ):
            raise error("PAPER_QUOTE_ORIGINAL_OWNER_REQUIRED")
        return refresh if name == "refresh" else quote

    original = defining(require)
    record = (
        original,
        original.__code__,
        original.__globals__,
        original.__closure__,
        tuple(cell.cell_contents for cell in original.__closure__ or ()),
        original.__defaults__,
        original.__kwdefaults__,
    )
    native_role = (
        native_require,
        native_require.__code__,
        native_require.__globals__,
        native_require.__closure__,
        tuple(cell.cell_contents for cell in native_require.__closure__ or ()),
        native_require.__defaults__,
        native_require.__kwdefaults__,
    )
    return MethodType(original, (record, error, native_role, native_token))


NativePaperFinancialSource._native_quote_consumer_carrier = _make_native_quote_consumer_carrier()
del (
    _make_native_quote_consumer_carrier,
    _native_quote_consumer_functions,
    _native_quote_consumer_function,
    _native_quote_actual_adapter,
    _native_quote_refresh_adapter,
    _native_quote_quote_adapter,
    _native_quote_view_adapter,
    _financial_read_origin,
)


_ECONOMIC_HOLDERS = tuple(
    (
        name,
        kind,
        _surface(kind, (*tuple(kind.__annotations__), "__hash__", "__eq__")),
    )
    for name, kind in (
        ("_SourceOrigin", _SourceOrigin),
        ("_RuntimeBinding", _RuntimeBinding),
        ("NativePaperPrimaryHorizonNotSentError", NativePaperPrimaryHorizonNotSentError),
        ("NativePaperPrimaryPublicationError", NativePaperPrimaryPublicationError),
        (
            "NativePaperPrimaryCommittedThenRefusedError",
            NativePaperPrimaryCommittedThenRefusedError,
        ),
        ("NativePaperPrimaryNotSentError", NativePaperPrimaryNotSentError),
        ("NativePaperPrimaryOutcomeUnknownError", NativePaperPrimaryOutcomeUnknownError),
        ("_PrimaryReadLoan", _PrimaryReadLoan),
        ("_PrimaryKey", _PrimaryKey),
        ("_PrimaryLifecycle", _PrimaryLifecycle),
        ("PaperPrimaryStageTerminal", PaperPrimaryStageTerminal),
        ("NativePaperPrimaryReceiver", NativePaperPrimaryReceiver),
        ("_OperatingRecoveryPending", _OperatingRecoveryPending),
        ("_EconomicBinding", _EconomicBinding),
        ("_EconomicOperation", _EconomicOperation),
        ("_MarketOperation", _MarketOperation),
        ("_MarketPending", _MarketPending),
        ("_EconomicPhase", _EconomicPhase),
        ("_PrimaryProgress", _PrimaryProgress),
        ("_PrimaryCompletion", _PrimaryCompletion),
        ("_PrimaryReception", _PrimaryReception),
        ("_PrimaryObservedOutcome", _PrimaryObservedOutcome),
        ("_EconomicOutcome", _EconomicOutcome),
        ("_SettingRead", _SettingRead),
        ("_SettingsReadScope", _SettingsReadScope),
        ("_SettingResult", _SettingResult),
        ("_EconomicContractPrices", _EconomicContractPrices),
        ("NativePaperFinancialSource", NativePaperFinancialSource),
    )
)


# The canonical loaded defining module is an address to this closed constructor
# registry. There is no caller registration, callback/type argument or first-use latch.


def _make_protection_operations() -> tuple[Callable[[], object], Callable[[str], FunctionType]]:
    issued: list[tuple[object, object, tuple[Any, ...], tuple[tuple[str, object], ...]]] = []
    frame = sys._getframe

    def declare() -> object:
        module = sys.modules.get("trader.sys.service.paper_protection_source")
        if type(module) is not ModuleType or issued:
            raise NativePaperFinancialUnavailableError(
                "PAPER_PROTECTION_ONCE_SOURCE_DECLARATION_REQUIRED"
            )
        namespace = vars(module)
        caller = frame(1)
        if (
            caller.f_globals is not namespace
            or caller.f_code.co_name != "<module>"
            or "_PROTECTION_SOURCE_DECLARED" in namespace
        ):
            raise NativePaperFinancialUnavailableError(
                "PAPER_PROTECTION_DEFINING_SOURCE_EOF_REQUIRED"
            )
        functions = tuple(
            (name, fn, fn.__code__, fn.__globals__)
            for name, fn in namespace.items()
            if type(fn) is FunctionType and (fn.__globals__ is namespace or name == "_risk_require")
        )
        if not any(name == "_originals" for name, *_rest in functions):
            raise NativePaperFinancialUnavailableError("PAPER_PROTECTION_COMPLETE_SOURCE_REQUIRED")
        marker = object()
        fixed = tuple(
            (name, namespace[name])
            for name in (
                "_BINDINGS",
                "_PENDING",
                "_ORIGINS",
                "_STAGES",
                "_CHECKPOINTS",
                "_OUTCOMES",
                "_FUNCTIONS",
                "_SURFACES",
                "_STAGE_SURFACE",
                "_READS_SURFACE",
                "_RECEIVER_QUERIES",
                "source_module",
                "records_module",
                "_RISK_TOKEN",
            )
        )
        issued.append((marker, module, functions, fixed))
        return marker

    def operation(name: str) -> FunctionType:
        module = sys.modules.get("trader.sys.service.paper_protection_source")
        if type(module) is not ModuleType or len(issued) != 1 or issued[0][1] is not module:
            raise NativePaperFinancialUnavailableError(
                "PAPER_PROTECTION_ORIGINAL_SOURCE_HELPER_REQUIRED"
            )
        marker, _module, functions, fixed = issued[0]
        namespace = vars(module)
        if namespace.get("_PROTECTION_SOURCE_DECLARED") is not marker or any(
            namespace.get(label) is not value for label, value in fixed
        ):
            raise NativePaperFinancialUnavailableError("PAPER_PROTECTION_SOURCE_COMPLETION_CHANGED")
        for label, fn, code, globals_ in functions:
            if (
                type(fn) is not FunctionType
                or fn.__code__ is not code
                or fn.__globals__ is not globals_
                or namespace.get(label) is not fn
            ):
                raise NativePaperFinancialUnavailableError(
                    "PAPER_PROTECTION_ORIGINAL_SOURCE_OPERATION_CHANGED"
                )
        originals = {label: fn for label, fn, _code, _globals in functions}
        originals["_originals"]()
        if name not in originals:
            raise NativePaperFinancialUnavailableError("PAPER_PROTECTION_UNKNOWN_SOURCE_OPERATION")
        return cast("FunctionType", originals[name])

    return declare, operation


_DECLARE_PROTECTION_SOURCE, _protection_operation = _make_protection_operations()

_NATIVE_FLAT_SOURCE_PORTS = _DECLARE_NATIVE_FLAT_SOURCE()

from trader.sys.service import paper_protection_source as _protection_source_definition  # noqa: E402, F401 -- Complete the fixed helper after Source ports exist.
