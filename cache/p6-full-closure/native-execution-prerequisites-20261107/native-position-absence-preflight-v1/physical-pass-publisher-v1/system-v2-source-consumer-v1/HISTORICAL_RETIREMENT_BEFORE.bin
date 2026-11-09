"""E13 service-owned native local state, with no donated restoration snapshot.

A native inventory and its complete checkpoint are observations. Missing complete
trade/protection history refuses reconciliation; it never means a flat account.
"""

# ruff: noqa: SLF001 -- Fixed native owner/clock/lifecycle bindings, never caller authority.
from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from decimal import Decimal
from functools import partial
from hashlib import sha256
from threading import Lock, RLock, get_ident
from types import FunctionType
from typing import TYPE_CHECKING
from weakref import WeakSet

from pydantic import TypeAdapter

from trader.adapters.base.sbox_verbs import SboxGateReader
from trader.adapters.binance.recon_reads import BinanceReconReads
from trader.config.keys import REGISTERED_KEYS
from trader.config.settings import Settings
from trader.execution.engine import ExecEngine
from trader.execution.guard import Guard, GuardBatchCoordinator, GuardWorkSnapshot
from trader.execution.oms import OMS, NativeReconPreparation
from trader.execution.protection import (
    _NATIVE_RECON_CLOSE_ORIGINAL_METHODS,
    Cover,
    ProtectionDesk,
    TradeBinding,
    _NativeAlgoTargetSteps,
    _NativeReconAbsencePreparation,
    _NativeReconAlgoChainPreparation,
    _NativeReconAlgoGroupPreparation,
    _NativeReconAlgoPreparation,
    _NativeReconClosePreparation,
    _NativeReconHeldCover,
    system_envelope,
)
from trader.recon.recon import Recon, ReconKeys, _scoped_local
from trader.recon.repairs import RepairExecutor
from trader.risk.durable_repository import (
    DurableRiskRepository,
    _issue_native_recon_store,
    native_method_matches,
)
from trader.risk.durable_state import body_digest
from trader.risk.inputs import RepositoryClock
from trader.risk.memory_store import EvaluationRequest, RecheckRequest, Stale
from trader.risk.virtual_account import _owned_reading
from trader.store.journal_db import DbJournal
from trader.store.repos.execution import (
    IntentRepository,
    OwnershipSystemQueryCause,
    PositionAbsenceProof,
)
from trader.store.repos.models import FillRow, OrderRow, PositionRow
from trader.store.repos.order_machine import OrderMachineRepository
from trader.store.repos.recon_positions import NativeReportedPositions
from trader.store.repos.recon_runtime import (
    _NATIVE_TRADE_FILL_CLOSE_BYTES_ORIGINAL,
    _NATIVE_TRADE_FILL_CLOSE_ORIGINAL_METHODS,
    _NATIVE_TRADE_FILL_HISTORY_ORIGINALS,
    _SYSTEM_QUERY_INVENTORY_ORIGINAL,
    NativeAlgoChainCheckpoint,
    NativeAlgoCheckpoint,
    NativeAlgoChildStep,
    NativeAlgoGroupCheckpoint,
    NativeAlgoPending,
    NativeAlgoSourceRead,
    NativeAlgoTargetChain,
    NativeLocalCensus,
    NativePositionAbsenceData,
    NativeProtectionImage,
    NativeProtectionSnapshot,
    NativeQueryFillReception,
    NativeReconInventory,
    NativeReconRepository,
    NativeTradeCloseData,
    NativeTradeClosePending,
    NativeTradeCloseSourceRead,
    NativeTradeFillCloseData,
    NativeTradeFillHistoryCloseData,
    _check_native_trade_fill_history_definitions,
    _native_trade_close_data_bytes,
    _native_trade_fill_history_close_data_bytes,
    _query_reception_digest,
    encode_local_state,
)
from trader.store.repos.reconciliation import ReconciliationRepository
from trader.store.runtime import ExecutionStoreRuntime
from trader.store.writer_thread import WriterThread
from trader.sys.service.entry_admission import NativeEntryAdmission, _NativeStartupFence
from trader.sys.service.financial_owner import FinancialOwner
from trader.sys.service.guard_group import GuardGroup
from trader.sys.service.oms_runtime import AsyncOmsRuntime, OmsRuntime
from trader.sys.service.order_records import NativeOrderRecords
from trader.sys.service.retained_job import RetainedJob
from trader.sys.service.risk_wiring import DurableRiskPublication
from trader.sys.service.sbox_channel import NativeImageChannelProfile, NativeReadOpener
from trader.sys.service.system_query import (
    _NATIVE_SYSTEM_QUERY_ORIGINAL_METHODS,
    _NATIVE_SYSTEM_QUERY_SNAPSHOTS,
    NativeSystemQuery,
)
from trader.sys.venues.registry import RetainedAccountReader, VenueBundle, VenueRegistry
from trader.sys.venues.start import ReconStartLane, VenueStart
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.contract_family import ContractFamily, ContractVenue, QuantityUnit
from trader_domain.exchange_models import MarginType, OrderKind, Side
from trader_domain.exec_ids import DispatchPurpose, Ownership
from trader_domain.exec_journal import DispatchRecord
from trader_domain.exec_machine import (
    AlgoEffect,
    AlgoEngineEvidence,
    AlgoEvidence,
    AlgoRecord,
    AlgoState,
    EvidenceSource,
    OrderState,
    PendingOp,
    ProtectionEvidence,
    ReadObservation,
    TradeAction,
    TradeCommandEvidence,
    TradeFillEvidence,
    TradeReconcileEvidence,
    TradeRecord,
    TradeState,
    apply_algo_evidence,
    trade_step,
)
from trader_domain.exec_plan import PlanFacts
from trader_domain.exec_publication import PreparedReconPublication, ReconOrderData, _recon_bytes
from trader_domain.recon_model import (
    AccountProjection,
    AccountProjectionFacts,
    CapturedRead,
    ClientBinding,
    Quarantine,
    ReadSet,
    ReconLocalState,
    ReconPolicy,
    ReconVerdicts,
    ReportIdentity,
    build_account_state,
    compare,
)
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_inputs import InstrumentRiskSpec
from trader_domain.risk_intent import NEW_TRADE, RiskBook, parse_intent_json
from trader_domain.risk_replay import decode_decision_context
from trader_domain.risk_verdict import ApprovedOrderIntent
from trader_domain.venue_models import (
    OrderRequest,
    VenueAlgo,
    VenueFill,
    VenueOrder,
    VenuePosition,
    VenueResult,
    VenueScope,
)
from trader_domain.venues import InstrumentKey, VenueId

if TYPE_CHECKING:
    from collections.abc import Mapping

    from trader.recon.recon import (
        CorrectedTime,
        GuardSentStatus,
        LiveAuthorizationVoid,
        PermissionSource,
        ProjectionFacts,
        RateState,
        StreamControl,
        TermsSink,
    )
    from trader.risk.memory_store import DecisionReceipt, _Root
    from trader.store.connection import WriterConnection
    from trader_domain.exec_machine import OrderEvidence, OrderRecord
    from trader_domain.risk_records import JsonObject
    from trader_domain.venue_ports import VenueReads


_NATIVE_REPORTED_POSITIONS_PENDING = NativeReportedPositions.pending

_NATIVE_RECON_STORE_OPERATIONS = (
    NativeReconRepository._check,
    NativeReconRepository._record_report_owned,
    NativeReconRepository._record_query_receptions_owned,
    NativeReconRepository._publication_marker_pending,
    NativeReconRepository.inventory,
    NativeReconRepository._inventory_owned,
    NativeReconRepository._inventory_pending,
    NativeReconRepository._local_census_owned,
    NativeReconRepository.checkpoint,
    NativeReconRepository._checkpoint_owned,
    NativeReconRepository._checkpoint_pending,
    NativeReconRepository._checkpoint_read_pending,
    NativeReconRepository._fills_pending,
    NativeReconRepository._fill_observation_owned,
    NativeReconRepository._associate_trade_owned,
    NativeReconRepository._protection_checkpoint_owned,
    NativeReconRepository._protection_adjustment_owned,
    NativeReconRepository.protection_snapshots,
    NativeReconRepository._protection_snapshots_owned,
    NativeReconRepository._protection_transition_history_owned,
    NativeReconRepository._protection_snapshots_pending,
    NativeReconRepository._algo_checkpoint_pending,
    NativeReconRepository._algo_pending_owned,
    NativeReconRepository._algo_group_checkpoint_pending,
    NativeReconRepository._algo_source_read_pending,
    NativeReconRepository._algo_chain_checkpoint_pending,
    NativeReconRepository._trade_associations_pending,
    NativeReconRepository._query_fill_reception_pending,
    NativeReconRepository._position_absences_pending,
    NativeReconRepository._position_absence_proofs_pending,
    NativeReconRepository._trade_close_source_pending,
    NativeReconRepository._trade_close_checkpoint_pending,
    NativeReconRepository._trade_close_pending_owned,
    NativeReconRepository._trade_close_prepared_references_pending,
)
_OWNERSHIP_SNAPSHOT = IntentRepository.ownership_snapshot
_NATIVE_WRITER_CALL = WriterThread.call
_NATIVE_QUERY_RECEPTION_RECORD = NativeReconRepository._record_query_receptions_owned

# New group receivers use originals captured at trusted module initialization.
# Existing Source class-fence debt has an independent native causal control;
# it is not silently reclassified as measured or repaired by this new feature.
_NATIVE_ALGO_GROUP_DESK_OPERATIONS = (
    ProtectionDesk._prepare_native_recon_algo_group,
    ProtectionDesk._check_native_recon_algo_group,
    ProtectionDesk._abort_native_recon_algo_group,
    ProtectionDesk._install_native_recon_algo_group,
    ProtectionDesk._retire_native_recon_algo_group,
    ProtectionDesk._native_recon_algo_slot,
    ProtectionDesk._lock,
    ProtectionDesk.covers,
)
_NATIVE_ALGO_CHAIN_DESK_OPERATIONS = (
    ProtectionDesk._prepare_native_recon_algo_chain,
    ProtectionDesk._check_native_recon_algo_chain,
    ProtectionDesk._abort_native_recon_algo_chain,
    ProtectionDesk._install_native_recon_algo_chain,
    ProtectionDesk._retire_native_recon_algo_chain,
)
_NATIVE_ABSENCE_DESK_OPERATIONS = (
    ProtectionDesk._prepare_native_recon_absence,
    ProtectionDesk._check_native_recon_absence,
    ProtectionDesk._abort_native_recon_absence,
    ProtectionDesk._retire_native_recon_absence,
)
_NATIVE_CLOSE_DESK_OPERATIONS = _NATIVE_RECON_CLOSE_ORIGINAL_METHODS

_NATIVE_PREPARED_READ_BYTES = _recon_bytes
_NATIVE_CLOSE_DATA_BYTES = _native_trade_close_data_bytes


_NATIVE_RECON_READ_METHODS = (
    "positions",
    "working_orders",
    "working_algos",
    "order_by_client_id",
    "order_by_id",
    "algo_by_client_id",
    "orders_since",
    "algos_since",
    "fills_since",
    "liquidations_since",
    "income_window",
    "balances",
    "symbol_config",
    "account_config",
    "position_mode",
    "asset_mode",
    "trading_status",
    "brackets",
    "commission",
)


class NativeReconHeldError(ValueError):
    """A genuine native prerequisite is unavailable or changed."""


def _native_leverage(value: Decimal | None) -> int | None:
    if value is None:
        return None
    if not value.is_finite() or value != value.to_integral_value():
        raise NativeReconHeldError("RECON_NATIVE_LEVERAGE_NOT_INTEGRAL")
    return int(value)


@dataclass(frozen=True, slots=True)
class _NativeFirstCover:
    desk: ProtectionDesk
    binding: TradeBinding
    fills: tuple[VenueFill, ...]
    financial_before: str


@dataclass(frozen=True, slots=True, eq=False)
class _NativeRestoredCover:
    desk: ProtectionDesk
    cover: Cover
    snapshot: NativeProtectionSnapshot


@dataclass(frozen=True, slots=True, weakref_slot=True, eq=False)
class _NativeCoverRestoreBatch:
    source: NativeLocalStateSource
    task: asyncio.Task[object]
    root: _Root
    financial_sha256: str
    census: NativeLocalCensus
    items: tuple[_NativeRestoredCover, ...]
    unknown: tuple[NativeProtectionSnapshot, ...]


@dataclass(frozen=True, slots=True, weakref_slot=True, eq=False)
class _NativeFillReceipt:
    source: NativeLocalStateSource
    task: asyncio.Task[object]
    reader: BinanceReconReads
    result: VenueResult[tuple[VenueFill, ...]]
    received_mono_ns: int
    reception: NativeQueryFillReception | None


@dataclass(frozen=True, slots=True, eq=False)
class _NativeLocalResult:
    source: NativeLocalStateSource
    root: _Root
    financial_sha256: str
    inventory: NativeReconInventory
    checkpoint: ReconLocalState | None
    covers: tuple[NativeProtectionSnapshot, ...]
    local: ReconLocalState
    algo_pending: tuple[NativeAlgoPending, ...] = ()
    close_pending: tuple[NativeTradeClosePending, ...] = ()


@dataclass(frozen=True, slots=True, eq=False)
class _NativeLocalObservation:
    physical: _NativeLocalResult
    task: asyncio.Task[object]
    account: object
    retained_account: object


@dataclass(frozen=True, slots=True, eq=False, weakref_slot=True)
class _NativeSystemQueryContext:
    """Issued original Source custody; neither a record nor this DATA is a grant."""

    source: NativeLocalStateSource
    adapter: NativeSystemQuery
    observation: _NativeLocalObservation
    task: asyncio.Task[object]
    local: ReconLocalState
    read: ReadSet
    verdicts: ReconVerdicts
    selected: tuple[tuple[OrderRecord, OrderRecord, OrderEvidence], ...]
    step: tuple[OrderRecord, OrderRecord, OrderEvidence]
    record: DispatchRecord
    desk: ProtectionDesk
    cover: Cover
    cover_image: bytes
    clock_cut: _NativeClockCut


@dataclass(frozen=True, slots=True, eq=False)
class _NativeGuardBinding:
    """Actual consumed owners; metadata alone grants no restoration."""

    owner: object
    registry: VenueRegistry
    startup: VenueStart
    bundle: VenueBundle
    lanes: object
    group: GuardGroup
    children: tuple[tuple[VenueScope, Guard], ...]
    coordinator: GuardBatchCoordinator
    coordinator_bindings: object
    coordinator_lock: object
    guard_states: tuple[tuple[object, ...], ...]
    routes: tuple[tuple[VenueScope, RepairExecutor, Guard, ProtectionDesk, object], ...]


@dataclass(frozen=True, slots=True, eq=False)
class _NativeCapturedPass:
    source: NativeLocalStateSource
    observation: _NativeLocalObservation
    local: ReconLocalState
    read: ReadSet
    verdicts: ReconVerdicts
    targets: frozenset[InstrumentKey]
    account: object
    retained_account: object
    guard_binding: _NativeGuardBinding
    guards: tuple[tuple[VenueScope, GuardWorkSnapshot], ...]
    fill_receipts: tuple[_NativeFillReceipt, ...]
    receptions: tuple[NativeQueryFillReception, ...]
    orders: tuple[ReconOrderData, ...]
    desk_images: tuple[tuple[VenueScope, tuple[tuple[str, bytes], ...]], ...]
    clock_cut: _NativeClockCut
    market: object
    projection: _NativeProjectionCapture | None
    algos: tuple[tuple[AlgoRecord, AlgoRecord, AlgoEvidence, tuple[AlgoEffect, ...]], ...] = ()
    chains: tuple[_NativeCapturedAlgoChain, ...] = ()
    absences: tuple[_NativePositionAbsence, ...] = ()
    closes: tuple[_NativeCloseContext, ...] = ()
    system_queries: tuple[_NativeSystemQueryContext, ...] = ()


@dataclass(frozen=True, slots=True, eq=False)
class _NativeClockCut:
    source: NativeLocalStateSource
    task: asyncio.Task[object]
    clock: object
    utc_ns: int


@dataclass(frozen=True, slots=True, eq=False, weakref_slot=True)
class _NativeCapturedAlgoChild:
    source: NativeLocalStateSource
    task: asyncio.Task[object]
    read: ReadSet
    packet: CapturedRead[tuple[VenueOrder, ...]]
    packet_kind: str
    row: VenueOrder
    parent: tuple[AlgoRecord, AlgoRecord, AlgoEvidence, tuple[AlgoEffect, ...]]
    selected: tuple[AlgoRecord, AlgoRecord, AlgoEngineEvidence, tuple[AlgoEffect, ...]]


@dataclass(frozen=True, slots=True, eq=False)
class _NativeCapturedAlgoChain:
    parent: tuple[AlgoRecord, AlgoRecord, AlgoEvidence, tuple[AlgoEffect, ...]]
    child: _NativeCapturedAlgoChild


@dataclass(frozen=True, slots=True, eq=False)
class _NativeProjectionCapture:
    """Strong once-only conversion DATA, never an account/adoption permission."""

    owner: object
    opaque: object
    facts: AccountProjectionFacts
    positions: tuple[VenuePosition, ...]
    account: AccountProjection


@dataclass(frozen=True, slots=True, eq=False, weakref_slot=True)
class _NativePositionAbsence:
    """Original pass references, never caller-created absence permission."""

    source: NativeLocalStateSource
    task: asyncio.Task[object]
    observation: _NativeLocalObservation
    read: ReadSet
    clock_cut: _NativeClockCut
    projection: _NativeProjectionCapture
    before: PositionRow
    previous: PositionAbsenceProof | None


@dataclass(frozen=True, slots=True, eq=False, weakref_slot=True)
class _NativeCloseContext:
    """Original Source pass references; an equal DATA object grants nothing."""

    source: NativeLocalStateSource
    task: asyncio.Task[object]
    observation: _NativeLocalObservation
    read: ReadSet
    clock_cut: _NativeClockCut
    projection: _NativeProjectionCapture
    desk: ProtectionDesk
    cover: Cover
    position_packet: CapturedRead[tuple[VenuePosition, ...]]
    position: VenuePosition
    evidence: TradeReconcileEvidence
    fills: TradeFillEvidence | None = None
    system_fills: tuple[_NativeSystemTradeFill, ...] = ()
    historical_fills: tuple[_NativeHistoricalSystemTradeFill, ...] = ()


@dataclass(frozen=True, slots=True, eq=False)
class _NativeSystemTradeFill:
    """Actual selected SYSTEM fill references retained by an issued close context."""

    source: NativeLocalStateSource
    task: asyncio.Task[object]
    system_context: _NativeSystemQueryContext
    fill: VenueFill
    reception: NativeQueryFillReception
    before_row: OrderRow
    before_sequence: int
    before_economic_sequence: int


@dataclass(frozen=True, slots=True, eq=False)
class _NativeHistoricalSystemTradeFill:
    """Current issued observation of an unadopted, physically committed fill."""

    source: NativeLocalStateSource
    task: asyncio.Task[object]
    system_context: _NativeSystemQueryContext
    fill: VenueFill
    reception: NativeQueryFillReception
    row: FillRow
    histories: tuple[OwnershipSystemQueryCause, ...]


@dataclass(frozen=True, slots=True, eq=False)
class _NativePreparedFillClose:
    """A retained live supplier result, never a physical B2 or donated ref tuple."""

    previous: NativeProtectionSnapshot
    image: NativeProtectionImage
    prepared: _NativeReconClosePreparation
    source: NativeTradeCloseSourceRead


@dataclass(slots=True, eq=False)
class _NativePhysicalPass:
    """Strong physical ownership, not an observer-success or readiness receipt."""

    source: NativeLocalStateSource
    captured: _NativeCapturedPass
    oms: OMS
    journal: DbJournal
    checkpoint: ReconLocalState
    deadline_ns: int
    preparation: NativeReconPreparation | None = None
    receipt: _NativeCommittedPass | None = None
    finalized: _NativeFinalizedPass | None = None
    algos: tuple[
        _NativeReconAlgoPreparation
        | _NativeReconAlgoGroupPreparation
        | _NativeReconAlgoChainPreparation,
        ...,
    ] = ()
    algo_keys: tuple[str, ...] = ()
    absence_guards: tuple[_NativeReconAbsencePreparation, ...] = ()
    closes: tuple[_NativeReconClosePreparation, ...] = ()
    close_keys: tuple[str, ...] = ()
    close_proofs: tuple[NativeTradeClosePending, ...] = ()
    installed: _NativeInstalledPass | None = None


@dataclass(frozen=True, slots=True, eq=False)
class _NativeCommittedPass:
    """Issued by the original callback only after its actual transaction exits."""

    physical: _NativePhysicalPass
    writer: WriterThread
    prepared: PreparedReconPublication
    before: str
    after: str
    marker_sequence: int


@dataclass(frozen=True, slots=True, eq=False)
class _NativeFinalizedPass:
    committed: _NativeCommittedPass
    root: _Root
    financial_sha256: str


@dataclass(frozen=True, slots=True, eq=False)
class _NativeInstalledPass:
    finalized: _NativeFinalizedPass
    task: asyncio.Task[object]
    images: tuple[tuple[VenueScope, tuple[tuple[str, bytes], ...]], ...]


class NativeLocalStateSource:
    """One book/venue bound to the actual opened Store and financial publication.

    Actual captured passes retain their original native writer and transaction
    through physical completion. Missing producers and unresolved effect custody
    keep the account unavailable; persisted DATA alone grants no restoration.
    """

    def __init__(  # noqa: PLR0915 -- Capture the original owner graph and owned retirement state together.
        self,
        store: ExecutionStoreRuntime,
        financial: DurableRiskPublication,
        machine: OrderMachineRepository,
        *,
        book: RiskBook,
        venue_id: VenueId,
    ) -> None:
        if (
            type(store) is not ExecutionStoreRuntime
            or type(financial) is not DurableRiskPublication
            or type(financial.repository) is not DurableRiskRepository
            or type(machine) is not OrderMachineRepository
            or type(book) is not RiskBook
            or type(venue_id) is not VenueId
        ):
            raise TypeError("RECON_ACTUAL_NATIVE_OWNERS_REQUIRED")
        self._lock = RLock()
        self._time_lock = Lock()
        self._store, self._financial = store, financial
        # Public native metadata custody, not a bounded Writer wait on the Core loop.
        # The original native callbacks still verify FULL/file/lock ownership.
        intents = store.intents
        self._writer, self._clock = intents.owner, store.clock
        self._owner = self._writer
        self._journal: DbJournal | None = None
        self._repository, self._financial_store = financial.repository, financial._store
        self._machine, self._book, self._venue = machine, book, venue_id
        self._boot_id = machine.boot_id
        self._clock_source = self._repository.clock_source()
        self._corrected_clock = RepositoryClock(self._repository)
        self._owned_corrected_clock = self._corrected_clock
        self._corrected_policy = self._clock_source._policy
        self._last_clock_sample: _NativeClockCut | None = None
        self._captured_clock_cut: _NativeClockCut | None = None
        self._budget = store.journal_timeout_ms
        self._closed = False
        self._admission_closed = False
        self._checkpoint_failed = False
        self._observation_failed = False
        self._desk: ProtectionDesk | None = None
        self._desks: dict[VenueScope, ProtectionDesk] = {}
        self._desks_frozen = False
        self._owned_desks: tuple[tuple[VenueScope, ProtectionDesk], ...] = ()
        self._recon: Recon | None = None
        self._repair_routes: object | None = None
        self._account: RetainedAccountReader | None = None
        self._account_cache: object | None = None
        self._account_retained: object | None = None
        self._bound_settings: Settings | None = None
        self._bound_keys: ReconKeys | None = None
        self._bound_policy: object | None = None
        self._read_map: object | None = None
        self._read_graph: tuple[
            tuple[
                ContractVenue,
                BinanceReconReads,
                SboxGateReader,
                NativeReadOpener,
                NativeImageChannelProfile,
            ],
            ...,
        ] = ()
        self._execution: AsyncOmsRuntime | None = None
        self._system_query: NativeSystemQuery | None = None
        self._settings: Settings | None = None
        self._report_wait_ms: int | None = None
        self._jobs: RetainedJob[str | ReconLocalState] | None = None
        self._owned_jobs: RetainedJob[str | ReconLocalState] | None = None
        self._job_pool: ThreadPoolExecutor | None = None
        self._job_lock: asyncio.Lock | None = None
        self._last_now = -1
        self._reported_read: ReadSet | None = None
        self._physical_local: _NativeLocalResult | None = None
        self._local_observation: _NativeLocalObservation | None = None
        self._captured_pass: _NativeCapturedPass | None = None
        self._guard_binding: _NativeGuardBinding | None = None
        self._guard_binding_error: NativeReconHeldError | None = None
        self._reception_pending: list[tuple[_NativeFillReceipt, NativeQueryFillReception, int]] = []
        self._reception_recorded: WeakSet[_NativeFillReceipt] = WeakSet()
        self._reception_flush_task: asyncio.Task[None] | None = None
        self._reception_failure: BaseException | None = None
        self._pass_retirement: asyncio.Future[None] | None = None
        self._pass_observer: asyncio.Task[object] | None = None
        self._physical_pass: _NativePhysicalPass | None = None
        self._algo_completion: asyncio.Task[str] | None = None
        self._cover_restore: _NativeCoverRestoreBatch | None = None
        self._issued_cover_restores: WeakSet[_NativeCoverRestoreBatch] = WeakSet()
        self._issued_algo_children: WeakSet[_NativeCapturedAlgoChild] = WeakSet()
        self._issued_position_absences: WeakSet[_NativePositionAbsence] = WeakSet()
        self._issued_close_contexts: WeakSet[_NativeCloseContext] = WeakSet()
        self._issued_system_queries: WeakSet[_NativeSystemQueryContext] = WeakSet()
        self._native = NativeReconRepository(intents, machine, timeout_ms=self._budget)
        self._reported_positions = NativeReportedPositions(self._writer)
        self._check()

    def _check_all_desks(self) -> None:
        execution = self._execution
        if execution is None:
            if self._desks:
                raise NativeReconHeldError("RECON_ACTUAL_EXECUTION_DESKS_REQUIRED")
            return  # Original observation-only source has no effect owner.
        if not execution._registration_closed:
            raise NativeReconHeldError("RECON_SEALED_NATIVE_ACTORS_REQUIRED")
        expected = {
            scope: engine
            for scope, engine in execution._engine_scopes.items()
            if (scope.book, scope.venue_id) == (self._book, self._venue)
        }
        if (
            not expected
            or set(self._desks) != set(expected)
            or any(self._desks[scope]._writer is not engine for scope, engine in expected.items())
        ):
            raise NativeReconHeldError("RECON_COMPLETE_NATIVE_DESKS_REQUIRED")

    def _check_desks(self) -> None:
        if self._desks_frozen:
            self._check_all_desks()
        if self._desks_frozen and (
            len(self._desks) != len(self._owned_desks)
            or any(self._desks.get(scope) is not desk for scope, desk in self._owned_desks)
        ):
            raise NativeReconHeldError("RECON_NATIVE_DESK_MAP_CHANGED")

    def _check_native_repository(self) -> None:
        if (
            type(self._reported_positions) is not NativeReportedPositions
            or self._reported_positions._owner is not self._writer
            or self._reported_positions._clock is not self._clock
            or not native_method_matches(
                self._reported_positions.pending,
                self._reported_positions,
                _NATIVE_REPORTED_POSITIONS_PENDING,
            )
        ):
            raise NativeReconHeldError("RECON_NATIVE_REPORTED_POSITION_OWNER_CHANGED")
        native = self._native
        if (
            type(self._writer) is not WriterThread
            or self._writer.closed
            or not native_method_matches(self._writer.call, self._writer, _NATIVE_WRITER_CALL)
            or type(native) is not NativeReconRepository
            or native._owner is not self._writer
            or native._clock is not self._clock
            or native._schema is not self._writer.schema
            or native._machine is not self._machine
            or native._timeout_ms != self._budget
            or type(native._intents) is not IntentRepository
            or native._intents.owner is not self._writer
            or type(native._intents.journal) is not DbJournal
            or native._intents.journal.owner is not self._writer
            or native._intents.journal.timeout_ms != self._budget
            or not native_method_matches(
                native._intents.ownership_snapshot, native._intents, _OWNERSHIP_SNAPSHOT
            )
        ):
            raise NativeReconHeldError("RECON_NATIVE_REPOSITORY_OWNER_CHANGED")
        for original in _NATIVE_RECON_STORE_OPERATIONS:
            if not native_method_matches(getattr(native, original.__name__), native, original):
                raise NativeReconHeldError("RECON_NATIVE_REPOSITORY_OPERATION_CHANGED")

    def _check(self) -> None:  # noqa: C901, PLR0912 -- Preserve the original complete custody checks plus the additive frozen SYSTEM census.
        self._check_desks()
        if self._closed:
            raise NativeReconHeldError("RECON_NATIVE_SOURCE_CLOSED")
        if self._observation_failed:
            raise NativeReconHeldError("RECON_NATIVE_READ_UNCONFIRMED")
        if self._checkpoint_failed:
            raise NativeReconHeldError("RECON_PROTECTION_CHECKPOINT_UNCONFIRMED")
        if (
            self._store.clock is not self._clock
            or not native_method_matches(self.capture_fills, self, _SOURCE_ORIGINAL_CAPTURE_FILLS)
            or not native_method_matches(self.capture_pass, self, _SOURCE_ORIGINAL_CAPTURE_PASS)
            or not native_method_matches(self.retire_pass, self, _SOURCE_ORIGINAL_RETIRE_PASS)
            or not native_method_matches(
                self._prepare_native_projection,
                self,
                _SOURCE_ORIGINAL_PREPARE_NATIVE_PROJECTION,
            )
            or not native_method_matches(
                self._capture_guard_binding, self, _SOURCE_ORIGINAL_CAPTURE_GUARD_BINDING
            )
            or not native_method_matches(self._guard_work, self, _SOURCE_ORIGINAL_GUARD_WORK)
            or not native_method_matches(self._query_orders, self, _SOURCE_ORIGINAL_QUERY_ORDERS)
            or not native_method_matches(
                self._flush_receptions_owned, self, _SOURCE_ORIGINAL_FLUSH_RECEPTIONS_OWNED
            )
            or not native_method_matches(
                self._wait_receptions, self, _SOURCE_ORIGINAL_WAIT_RECEPTIONS
            )
            or self._writer.clock is not self._clock
            or self._store._core is not self._writer
            or type(self._store.journal_timeout_ms) is not int
            or self._store.journal_timeout_ms != self._budget
            or self._financial.repository is not self._repository
            or self._financial._store is not self._financial_store
            or self._financial_store.owner is not self._writer
            or self._repository.clock_source() is not self._clock_source
            or self._clock_source._clock is not self._clock
            or self._clock_source._repository is not self._repository
            or self._clock_source._policy is not self._corrected_policy
            or type(self._corrected_clock) is not RepositoryClock
            or self._corrected_clock is not self._owned_corrected_clock
            or self._corrected_clock._repository is not self._repository
            or self._corrected_clock._clock is not self._clock
            or not native_method_matches(
                self._corrected_clock.now_utc_ns, self._corrected_clock, RepositoryClock.now_utc_ns
            )
            or self._machine.owner is not self._writer
            or self._machine.clock is not self._clock
            or self._machine.boot_id != self._boot_id
            or not native_method_matches(
                self._check_native_algo_selections, self, _NATIVE_ALGO_SELECTION_CHECK
            )
            or not native_method_matches(
                self._capture_native_algo_children, self, _NATIVE_CHILD_CAPTURE
            )
            or not native_method_matches(
                self._validate_native_algo_children, self, _NATIVE_CHILD_VALIDATE
            )
            or any(
                not native_method_matches(getattr(self, method.__name__), self, method)
                for method in (
                    _SOURCE_ORIGINAL_PUBLISH_PASS,
                    _SOURCE_ORIGINAL_PROJECTION_FACTS,
                    _SOURCE_ORIGINAL_VERIFY_FULL_OWNER,
                    _SOURCE_ORIGINAL_VALIDATE_FULL_PASS,
                    _SOURCE_ORIGINAL_PUBLISH_FULL_OWNED,
                    _SOURCE_ORIGINAL_COMMIT_FULL_OWNED,
                    _SOURCE_ORIGINAL_RECON_POLICY,
                    _SOURCE_ORIGINAL_DESK_IMAGES,
                    _SOURCE_ORIGINAL_FINANCIAL_FRAME,
                    _SOURCE_ORIGINAL_CORRECTED_UTC_NS,
                    _SOURCE_ORIGINAL_CAPTURE_CLOCK_CUT,
                    _SOURCE_ORIGINAL_PREPARE_NATIVE_ALGO_BATCH,
                    _SOURCE_ORIGINAL_COMPLETE_NATIVE_ALGO_PUBLICATION,
                    _SOURCE_ORIGINAL_VALIDATE_NATIVE_ALGO_COMMIT,
                    _SOURCE_ORIGINAL_COLLECT_NATIVE_FULL_PHYSICAL,
                    _SOURCE_ORIGINAL_OBSERVE_NATIVE_ALGO_COMPLETION,
                    _SOURCE_ORIGINAL_LOAD_NATIVE_COVER_CENSUS,
                    _SOURCE_ORIGINAL_RESTORE_NATIVE_COVERS,
                    _SOURCE_ORIGINAL_VALIDATE_NATIVE_COVER_RESTORE,
                    _SOURCE_ORIGINAL_NATIVE_COVER_PROJECTION,
                    _SOURCE_ORIGINAL_CAPTURE_POSITION_ABSENCES,
                    _SOURCE_ORIGINAL_VALIDATE_POSITION_ABSENCES,
                    _SOURCE_ORIGINAL_CLOSED_POSITION_OBLIGATIONS,
                    _SOURCE_ORIGINAL_VALIDATE_ABSENCE_COMMIT,
                    _SOURCE_ORIGINAL_CAPTURE_CLOSE_CONTEXTS,
                    _SOURCE_ORIGINAL_VALIDATE_CLOSE_CAPTURES,
                    _SOURCE_ORIGINAL_VALIDATE_CLOSE_CONTEXT,
                    _SOURCE_ORIGINAL_VALIDATE_CLOSE_COMMIT,
                    _SOURCE_ORIGINAL_PREPARE_CLOSE_DATA,
                    _SOURCE_ORIGINAL_CHECK_CLOSE_PREPARATIONS,
                    _SOURCE_ORIGINAL_REQUIRE_CLOSED_COVER_PROOF,
                )
            )
        ):
            raise NativeReconHeldError("RECON_NATIVE_BINDING_CHANGED")
        self._check_native_repository()

        if self._recon is not None:
            self._check_recon()
        for desk in self._desks.values():
            self._check_desk(bound=True, desk=desk)
        jobs = self._jobs
        if jobs is not self._owned_jobs:
            raise NativeReconHeldError("RECON_NATIVE_JOB_OWNER_CHANGED")
        if jobs is not None:
            if (
                type(jobs) is not RetainedJob
                or jobs._clock is not self._clock
                or type(jobs._wait_ms) is not int
                or jobs._wait_ms != self._report_wait_ms
                or type(jobs._pool) is not ThreadPoolExecutor
                or jobs._pool is not self._job_pool
            ):
                raise NativeReconHeldError("RECON_NATIVE_JOB_BINDING_CHANGED")
            for operation, original in (
                (jobs.start, RetainedJob.start),
                (jobs.collect, RetainedJob.collect),
                (jobs._run, RetainedJob._run),
                (jobs._collect, RetainedJob._collect),
                (jobs.reap, RetainedJob.reap),
            ):
                if not native_method_matches(operation, jobs, original):
                    raise NativeReconHeldError("RECON_NATIVE_JOB_OPERATION_CHANGED")
        for system_original in _SOURCE_SYSTEM_QUERY_OPERATIONS:
            if vars(NativeLocalStateSource).get(
                system_original.__name__
            ) is not system_original or not native_method_matches(
                getattr(self, system_original.__name__), self, system_original
            ):
                raise NativeReconHeldError("RECON_SYSTEM_ORIGINAL_SOURCE_OPERATION_CHANGED")
        self._check_native_system_query()

    def bind_recon(
        self, recon: Recon, account: RetainedAccountReader, *, settings: Settings
    ) -> None:
        """Capture the actual native lane and registry reader, never a projection seed."""
        with self._lock:
            self._check()
            if self._recon is not None or type(recon) is not Recon:
                raise NativeReconHeldError("RECON_NATIVE_PASS_OWNER_REFUSED")
            if type(account) is not RetainedAccountReader:
                raise TypeError("RECON_NATIVE_REGISTRY_ACCOUNT_REQUIRED")
            if type(settings) is not Settings:
                raise TypeError("RECON_ACTUAL_SETTINGS_REQUIRED")
            expected_keys = ReconKeys.from_settings(
                settings,
                settle_window_ms=_registered_int(settings, "exec.settle_window_ms"),
                indeterminate_recheck_ms=_registered_int(settings, "exec.indeterminate.recheck_ms"),
                reduce_only_attempts=_registered_int(settings, "exec.retry.reduce_only_attempts"),
            )
            if recon._keys != expected_keys or recon._policy != expected_keys.policy():
                raise NativeReconHeldError("RECON_REGISTERED_PASS_POLICY_REQUIRED")
            self._recon, self._account = recon, account
            self._bound_keys, self._bound_policy = recon._keys, recon._policy
            self._account_cache, self._account_retained = account._held, account._last
            self._bound_settings, self._read_map = settings, recon._reads
            repairs = recon._repairs
            self._repair_routes = repairs._scoped if type(repairs) is RepairExecutor else None
            try:
                self._read_graph = _native_read_graph(recon)
                self._check_recon()
            except BaseException:
                self._observation_failed = True
                raise

    def _check_recon(self) -> None:
        recon, account = self._recon, self._account
        if (
            type(recon) is not Recon
            or type(account) is not RetainedAccountReader
            or recon._local is not self
            or recon._async_local is not self
            or recon._async_reports is not self
            or recon._pass_capture is not self
            or recon._async_publication is not self
            or recon._account is not account
            or recon._clock is not self._clock
            or recon._book is not self._book
            or recon._venue is not self._venue
            or recon._boot != self._boot_id
            or account._clock is not self._clock
            or account.venue is not self._venue
            or account._max_age_ns != recon._keys.account_max_age_ms * 1_000_000
            or account._held is not self._account_cache
            or account._last is not self._account_retained
            or recon._keys is not self._bound_keys
            or recon._policy is not self._bound_policy
            or recon._reads is not self._read_map
            or len(recon._reads) != len(self._read_graph)
        ):
            raise NativeReconHeldError("RECON_NATIVE_PASS_ACCOUNT_BINDING_CHANGED")
        for operation, owner, original in (
            (recon._run, recon, Recon._run),
            (recon._run_pass, recon, Recon._run_pass),
            (recon.position_receipts, recon, Recon.position_receipts),
            (recon.fill_receipts, recon, Recon.fill_receipts),
            (recon._capture_fill_receipt, recon, Recon._capture_fill_receipt),
            (recon._capture_position_receipt, recon, Recon._capture_position_receipt),
            (recon._judge, recon, Recon._judge),
            (recon._step_quarantines, recon, Recon._step_quarantines),
            (recon._project, recon, Recon._project),
            (recon._segment, recon, Recon._segment),
            (account.update, account, RetainedAccountReader.update),
            (account.account, account, RetainedAccountReader.account),
        ):
            if not native_method_matches(operation, owner, original):
                raise NativeReconHeldError("RECON_NATIVE_PASS_ACCOUNT_OPERATION_CHANGED")

        repairs = recon._repairs
        if repairs is not None:
            if type(repairs) is not RepairExecutor or repairs._scoped is not self._repair_routes:
                raise NativeReconHeldError("RECON_ACTUAL_SCOPED_REPAIRS_REQUIRED")
            _check_native_repair_scopes(repairs)
        elif self._desks or self._repair_routes is not None:
            raise NativeReconHeldError("RECON_ACTUAL_SCOPED_REPAIRS_REQUIRED")
        self._check_read_graph()

    def _check_read_graph(self) -> None:
        recon = self._recon
        if recon is None:
            raise NativeReconHeldError("RECON_NATIVE_PASS_OWNER_REQUIRED")
        for segment, reader, gate, opener, profile in self._read_graph:
            if (
                recon._reads.get(segment) is not reader
                or reader._reader is not gate
                or reader._clock is not self._clock
                or (reader.scope.book, reader.scope.venue_id, reader.scope.segment)
                != (self._book, self._venue, segment)
                or gate._opener is not opener
                or gate._clock is not self._clock
                or opener._clock is not self._clock
                or opener._purpose != "gate.read"
                or opener._source is not profile
                or opener._closed
                or profile._clock is not self._clock
                or profile._settings is not self._bound_settings
                or profile._closed
            ):
                raise NativeReconHeldError("RECON_NATIVE_READ_GRAPH_CHANGED")
            for name in _NATIVE_RECON_READ_METHODS:
                if not native_method_matches(
                    getattr(reader, name), reader, getattr(BinanceReconReads, name)
                ):
                    raise NativeReconHeldError("RECON_NATIVE_READ_OPERATION_CHANGED")
            for operation, owner, original in (
                (reader._get, reader, BinanceReconReads._get),
                (gate.read, gate, SboxGateReader.read),
                (opener.open, opener, NativeReadOpener.open),
                (profile.channel_profile, profile, NativeImageChannelProfile.channel_profile),
            ):
                if not native_method_matches(operation, owner, original):
                    raise NativeReconHeldError("RECON_NATIVE_READ_OPERATION_CHANGED")

    def bind_desk(self, desk: ProtectionDesk, *, execution: AsyncOmsRuntime) -> None:
        """Capture each real scoped desk privately, before this venue source starts."""
        with self._lock:
            self._check()
            if self._jobs is not None or self._desks_frozen:
                raise NativeReconHeldError("RECON_NATIVE_DESK_REGISTRATION_CLOSED")
            if type(desk) is not ProtectionDesk or type(execution) is not AsyncOmsRuntime:
                raise TypeError("RECON_ACTUAL_EXECUTION_DESK_REQUIRED")
            if self._execution is not None and self._execution is not execution:
                raise NativeReconHeldError("RECON_NATIVE_DESK_RUNTIME_CHANGED")
            self._execution = execution
            try:
                self._check_desk(bound=False, desk=desk)
                engine = desk._writer
                if type(engine) is not ExecEngine:
                    raise NativeReconHeldError("RECON_ACTUAL_DESK_ENGINE_REQUIRED")  # noqa: TRY301 -- Preserve sticky failure after a partial native binding.
                scope = engine._writes.scope
                if scope in self._desks or any(item is desk for item in self._desks.values()):
                    raise NativeReconHeldError("RECON_UNIQUE_SCOPED_DESK_REQUIRED")  # noqa: TRY301 -- A failed native binding cannot be retried into a clean source.
                desk._bind_native_checkpoint(self)
                self._desks[scope] = desk
                if self._desk is None:
                    self._desk = desk  # Retained singleton reference, never scope routing.
                self._check_desk(bound=True, desk=desk)
            except BaseException:
                self._checkpoint_failed = True
                raise

    def _check_desk(self, *, bound: bool, desk: ProtectionDesk) -> None:
        execution = self._execution
        if execution is None or type(desk) is not ProtectionDesk:
            raise NativeReconHeldError("RECON_NATIVE_DESK_UNAVAILABLE")
        engine = desk._writer
        if (
            type(engine) is not ExecEngine
            or engine not in execution._engine_actors
            or execution.borrowed_store is not self._store
            or execution._financial is not self._financial
            or execution._settings is not self._bound_settings
            or execution._clock is not self._clock
            or execution._closed
            or desk._clock is not self._clock
            or engine._settlement is not execution
            or type(engine._orders) is not NativeOrderRecords
            or engine._machine_port is not engine._orders
            or engine._orders is not execution._orders
            or engine._orders._store is not self._store
            or engine._orders._financial is not self._financial
            or engine._orders._writer is not self._writer
            or engine._orders._machine is not self._machine
            or engine._orders._kernel_boot != self._boot_id
            or desk._checkpoint_failed
        ):
            raise NativeReconHeldError("RECON_NATIVE_DESK_OWNER_CHANGED")
        engine._orders.check_engine(engine)
        scope = engine._writes.scope
        if (
            (scope.book, scope.venue_id) != (self._book, self._venue)
            or self._recon is None
            or self._recon._reads.get(scope.segment) is not desk._reads
            or (bound and self._desks.get(scope) is not desk)
            or (bound and desk._checkpoint_owner is not self)
        ):
            raise NativeReconHeldError("RECON_NATIVE_SCOPED_DESK_CHANGED")
        for operation, owner, original in (
            (desk.protect, desk, ProtectionDesk.protect),
            (desk.covers, desk, ProtectionDesk.covers),
            (desk._checkpoint, desk, ProtectionDesk._checkpoint),
            (desk.move_stop, desk, ProtectionDesk.move_stop),
            (desk._move_stop, desk, ProtectionDesk._move_stop),
            (desk._checkpoint_adjustment, desk, ProtectionDesk._checkpoint_adjustment),
            (desk._prepare_native_recon_algo, desk, ProtectionDesk._prepare_native_recon_algo),
            (desk._install_native_recon_algo, desk, ProtectionDesk._install_native_recon_algo),
            (desk._check_native_recon_algo, desk, ProtectionDesk._check_native_recon_algo),
            (desk._retire_native_recon_algo, desk, ProtectionDesk._retire_native_recon_algo),
            (desk._restore_native_recon_cover, desk, ProtectionDesk._restore_native_recon_cover),
            (desk._native_recon_algo_slot, desk, ProtectionDesk._native_recon_algo_slot),
            (engine.submit_system, engine, ExecEngine.submit_system),
        ):
            if not native_method_matches(operation, owner, original):
                raise NativeReconHeldError("RECON_NATIVE_DESK_OPERATION_CHANGED")
        for group_original in (
            *_NATIVE_ALGO_GROUP_DESK_OPERATIONS,
            *_NATIVE_ALGO_CHAIN_DESK_OPERATIONS,
            *_NATIVE_ABSENCE_DESK_OPERATIONS,
            *_NATIVE_CLOSE_DESK_OPERATIONS,
        ):
            if not native_method_matches(
                getattr(desk, group_original.__name__), desk, group_original
            ):
                raise NativeReconHeldError("RECON_NATIVE_DESK_OPERATION_CHANGED")

    async def start(self, settings: Settings) -> None:
        """Own one finite-observer native worker on the actual service loop."""
        self._check()
        if (
            self._jobs is not None
            or type(settings) is not Settings
            or (self._bound_settings is not None and settings is not self._bound_settings)
        ):
            raise NativeReconHeldError("RECON_NATIVE_LIFECYCLE_REFUSED")
        keys = tuple(key for key in REGISTERED_KEYS if key.name == "exec.report_wait_ms")
        if len(keys) != 1:
            raise NativeReconHeldError("RECON_REGISTERED_REPORT_WAIT_REQUIRED")
        wait = settings.get(keys[0])
        if type(wait) is not int or wait <= 0:
            raise NativeReconHeldError("RECON_REGISTERED_REPORT_WAIT_REQUIRED")
        self._check_all_desks()
        for desk in self._desks.values():
            self._check_desk(bound=True, desk=desk)
        self._owned_desks = tuple(self._desks.items())
        self._desks_frozen = True
        if self._execution is not None:
            self._system_query = NativeSystemQuery(self, self._execution)
            try:
                self._guard_binding = self._capture_guard_binding()
            except NativeReconHeldError as error:
                # Missing complete Guard custody is never an empty census or
                # entry/adoption permission. Preserve observation/protection
                # workers and the original failure; full publication refuses.
                self._guard_binding_error = error
        self._settings, self._report_wait_ms = settings, wait
        self._jobs = RetainedJob[str | ReconLocalState](self._clock, wait_ms=wait)
        self._owned_jobs = self._jobs
        self._job_pool = self._jobs._pool
        self._job_lock = asyncio.Lock()

    def _checkpoint_deadline(self) -> int:
        self._check()
        settings, wait = self._settings, self._report_wait_ms
        if settings is None or wait is None:
            raise NativeReconHeldError("RECON_NATIVE_LIFECYCLE_NOT_STARTED")
        keys = tuple(key for key in REGISTERED_KEYS if key.name == "exec.report_wait_ms")
        if (
            len(keys) != 1
            or type(settings.get(keys[0])) is not int
            or settings.get(keys[0]) != wait
        ):
            raise NativeReconHeldError("RECON_REGISTERED_REPORT_WAIT_CHANGED")
        return self._sample_now() + wait * 1_000_000

    def _sample_now(self) -> int:
        self._check()
        with self._time_lock:
            now = self._clock.monotonic_ns()
            if type(now) is not int or now < 0 or now < self._last_now:
                raise NativeReconHeldError("RECON_NATIVE_CLOCK_ROLLBACK")
            self._last_now = now
            return now

    def _check_original_protection_plan(self, cover: Cover) -> None:  # noqa: C901, PLR0912, PLR0915 -- Keep opening and adjustment decision provenance in the same validation chain.
        """Bind the original stop/filters to the actual committed decision context.

        Replay checks historical DATA only: it neither renews the original TTL
        nor creates an approval. Current protection adjustments remain subject
        to the original desk/trade/guard checks and actual venue verification.
        """
        histories = self._native._protection_transition_history_owned(
            self._book, self._venue, self._repository._digest
        )
        history = next((item for item in histories if item.trade_id == cover.trade.trade_id), None)
        original_cover = cover
        if history is not None and history.adjustments:
            original_cover = _COVER_CODEC.validate_json(
                history.adjustments[0].before_image, strict=True
            )
            transition = history.adjustments[-1]
            previous_cover = _COVER_CODEC.validate_json(transition.before_image, strict=True)
            expected_envelope = previous_cover.binding.envelope
            if cover.trade.stop == transition.moved.stop:
                old_trigger, new_trigger = (
                    transition.before.stop.trigger_price,
                    transition.moved.stop.trigger_price,
                )
                widening = new_trigger < old_trigger if cover.long else new_trigger > old_trigger
                if widening:
                    expected_envelope = replace(expected_envelope, declared_stop=new_trigger)
            elif cover.trade.stop != transition.before.stop:
                raise NativeReconHeldError("RECON_ADJUSTMENT_RESULT_STOP_CHANGED")
            if (
                cover.binding.envelope != expected_envelope
                or cover.trade.protection_deadline_mono_ns != transition.deadline_ns
            ):
                raise NativeReconHeldError("RECON_ADJUSTMENT_RESULT_WINDOW_CHANGED")
            for adjustment in history.adjustments:
                self._check_adjustment_decision(adjustment.evidence)
        inventory = self._native._inventory_owned(self._book, self._venue, self._repository._digest)
        row = next(
            (
                item
                for item in inventory.ownership.intents
                if item.intent_id == cover.binding.intent_id
            ),
            None,
        )
        if row is None:
            raise NativeReconHeldError("RECON_PROTECTION_ORIGINAL_INTENT_REQUIRED")
        intent = parse_intent_json(row.intent_json)
        dispatches = tuple(
            DispatchRecord.from_body(loads_strict(item.record_json.encode("ascii")))
            for item in inventory.ownership.dispatches
            if item.intent_id == intent.intent_id
            and item.client_id in cover.binding.trade.entry_client_ids
        )
        if len(dispatches) != 1:
            raise NativeReconHeldError("RECON_PROTECTION_ORIGINAL_DISPATCH_REQUIRED")
        dispatch = dispatches[0]
        raw_origin = self._machine._plan_origin_owned(dispatch.key)
        if raw_origin is None:
            raise NativeReconHeldError("RECON_PROTECTION_COMMITTED_PLAN_REQUIRED")
        document = loads_strict(raw_origin)
        if not isinstance(document, dict):
            raise NativeReconHeldError("RECON_PROTECTION_COMMITTED_PLAN_CHANGED")
        approval = TypeAdapter(ApprovedOrderIntent).validate_json(
            document["approval_json"], strict=True
        )
        spec = TypeAdapter(InstrumentRiskSpec).validate_json(document["spec_json"], strict=True)
        facts = TypeAdapter(PlanFacts).validate_json(document["facts_json"], strict=True)
        request = TypeAdapter(OrderRequest).validate_json(document["request_json"], strict=True)
        receipt = self._repository.lookup(EvaluationRequest(intent))
        seen: set[str] = set()
        while receipt is not None:
            if receipt.answer.approval == approval:
                break
            parent = receipt.records[-1].record_hash
            if parent in seen:
                raise NativeReconHeldError("RECON_PROTECTION_DECISION_CHAIN_CHANGED")
            seen.add(parent)
            receipt = self._repository.lookup(RecheckRequest(intent, parent))
        if receipt is None or receipt.context is None:
            raise NativeReconHeldError("RECON_PROTECTION_ORIGINAL_PLAN_REQUIRED")
        binding = receipt.context
        anchored = self._repository.load_context(binding.record_hash)
        if (
            anchored is None
            or anchored.context_hash != binding.context_hash
            or anchored.release_sha256 != binding.release_sha256
            or anchored.context_bytes != binding.context_bytes
        ):
            raise NativeReconHeldError("RECON_PROTECTION_PLAN_ANCHOR_CHANGED")
        context = decode_decision_context(
            anchored.context_bytes, expected_context_hash=anchored.context_hash
        )
        replayed = context.replay(
            expected_context_hash=anchored.context_hash,
            expected_release_sha256=anchored.release_sha256,
            expected_record_bytes=anchored.record_bytes,
        )
        original = context.payload.decision
        trade = cover.binding.trade
        if (
            original.intent != intent
            or replayed.answer.approval != approval
            or approval.intent_id != intent.intent_id
            or (approval.book, approval.venue, approval.symbol, approval.family, approval.side)
            != (
                trade.scope.book,
                trade.key.segment,
                trade.key.symbol,
                trade.family,
                trade.entry_side,
            )
            or original_cover.trade.stop != approval.stop
            or original.inputs.instrument(trade.key) != spec
            or spec != cover.binding.spec
            or facts.capabilities != cover.binding.capabilities
            or request.envelope is None
            or system_envelope(request.envelope) != original_cover.binding.envelope
            or facts.remainder_policy is not cover.binding.remainder_policy
            or facts.reference_price != trade.reference_price
            or facts.liquidation_price != replayed.answer.verdict.liq_price_estimate
        ):
            raise NativeReconHeldError("RECON_PROTECTION_ORIGINAL_PLAN_CHANGED")
        received = self._native._fill_observation_owned(dispatch.key, self._repository._digest)
        if (
            received.record != dispatch
            or received.order.client_id not in cover.trade.entry_client_ids
            or received.order.cumulative_quantity != cover.trade.filled_quantity
            or received.first_received_mono_ns != cover.trade.first_fill_mono_ns
            or cover.trade.reference_price != facts.reference_price
        ):
            raise NativeReconHeldError("RECON_PROTECTION_ORIGINAL_FILL_CHANGED")

    async def checkpoint_protection(self, desk: ProtectionDesk, trade_id: str) -> None:  # noqa: C901 -- Keep captured root and physical checkpoint in one owned operation.
        """Capture the actual owning cover, never caller-provided snapshot data."""
        self._check()
        self._check_desk(bound=True, desk=desk)
        if self._admission_closed:
            raise NativeReconHeldError("RECON_NATIVE_CHECKPOINT_ADMISSION_CLOSED")
        execution = self._execution
        if execution is None or get_ident() != execution._loop_thread:
            raise NativeReconHeldError("RECON_NATIVE_CHECKPOINT_THREAD_CHANGED")
        cover = desk.cover(trade_id)
        engine = desk._writer
        if (
            type(engine) is not ExecEngine
            or type(cover) is not Cover
            or cover.trade.scope != engine._writes.scope
        ):
            raise NativeReconHeldError("RECON_NATIVE_COVER_SCOPE_CHANGED")
        encoded = _cover_bytes(cover)
        image = NativeProtectionImage(
            self._book,
            self._venue,
            trade_id,
            cover.binding.intent_id,
            cover.trade.entry_client_ids,
            cover.trade.filled_quantity,
            encoded,
            self._boot_id,
        )
        deadline = self._checkpoint_deadline()
        jobs, lock = self._jobs, self._job_lock
        if jobs is None or lock is None:
            raise NativeReconHeldError("RECON_NATIVE_LIFECYCLE_NOT_STARTED")

        def abort_checkpoint() -> None:
            self._check()
            self._check_desk(bound=True, desk=desk)
            if self._sample_now() >= deadline:
                raise TimeoutError("RECON_CHECKPOINT_DEADLINE_EXPIRED")
            if desk.cover(trade_id) is not cover or _cover_bytes(cover) != encoded:
                raise NativeReconHeldError("RECON_NATIVE_COVER_CHANGED_DURING_CHECKPOINT")

        def write() -> str:
            root = self._repository._capture_root()
            abort_checkpoint()
            self._check_original_protection_plan(cover)
            with self._lock, self._repository._publication:
                if self._repository._root is not root:
                    raise NativeReconHeldError("RECON_CHECKPOINT_FINANCIAL_ROOT_CHANGED")
                abort_checkpoint()
                return self._native._protection_checkpoint_owned(
                    image, self._repository._digest, abort_check=abort_checkpoint
                )

        try:
            remaining = deadline - self._sample_now()
            if remaining <= 0:
                raise TimeoutError("RECON_CHECKPOINT_DEADLINE_EXPIRED")  # noqa: TRY301 -- All uncertain observer exits retain the same sticky debt.
            async with asyncio.timeout(remaining / 1_000_000_000), lock:
                self._check()
                jobs.start(write, deadline_ns=deadline)
                digest = await jobs.collect(deadline_ns=deadline)
                if digest != sha256(encoded).hexdigest():
                    raise NativeReconHeldError("RECON_NATIVE_CHECKPOINT_RESULT_CHANGED")  # noqa: TRY301 -- Preserve sticky uncertainty and original exception.
                self._check()
        except BaseException:
            self._checkpoint_failed = True
            raise

    def _check_adjustment_decision(self, evidence: TradeCommandEvidence) -> DecisionReceipt | None:
        """Replay the original retained management decision, without renewing it."""
        approval = evidence.protection_approval
        if approval is None:
            return None
        if not native_method_matches(
            self._repository.protection_receipt,
            self._repository,
            DurableRiskRepository.protection_receipt,
        ):
            raise NativeReconHeldError("RECON_ADJUSTMENT_RECEIPT_OPERATION_CHANGED")
        receipt = self._repository.protection_receipt(approval)
        if receipt is None or receipt.context is None:
            raise NativeReconHeldError("RECON_ADJUSTMENT_ORIGINAL_DECISION_REQUIRED")
        intent = receipt.request.intent
        binding = receipt.context
        anchored = self._repository.load_context(binding.record_hash)
        if (
            anchored is None
            or anchored.context_hash != binding.context_hash
            or anchored.release_sha256 != binding.release_sha256
            or anchored.context_bytes != binding.context_bytes
        ):
            raise NativeReconHeldError("RECON_ADJUSTMENT_DECISION_ANCHOR_CHANGED")
        context = decode_decision_context(
            anchored.context_bytes, expected_context_hash=anchored.context_hash
        )
        replayed = context.replay(
            expected_context_hash=anchored.context_hash,
            expected_release_sha256=anchored.release_sha256,
            expected_record_bytes=anchored.record_bytes,
        )
        if (
            context.payload.decision.intent != intent
            or replayed.answer.protection_approval != approval
            or intent.intent_id != approval.intent_id
        ):
            raise NativeReconHeldError("RECON_ADJUSTMENT_DECISION_REPLAY_CHANGED")
        return receipt

    def _check_new_adjustment(self, evidence: TradeCommandEvidence) -> None:
        """Fresh preparation only; archived transition replay never uses this fence."""
        self._check()
        receipt = self._check_adjustment_decision(evidence)
        approval = evidence.protection_approval
        if approval is None:
            return
        now = RepositoryClock(self._repository).now_utc_ns()
        snapshot = self._repository.read(self._book)
        if (
            type(now) is not int
            or now < 0
            or now >= approval.valid_until_utc_ns
            or receipt is None
            or snapshot is None
            or snapshot.stamp != receipt.after
            or approval.book is not self._book
        ):
            raise NativeReconHeldError("RECON_ADJUSTMENT_NEW_APPROVAL_STALE")

    async def checkpoint_adjustment(  # noqa: C901, PLR0915 -- Preserve command, root and original deadline across the single owned operation.
        self,
        desk: ProtectionDesk,
        before: TradeRecord,
        evidence: TradeCommandEvidence,
        moved: TradeRecord,
        *,
        deadline_ns: int,
    ) -> None:
        """Retain the original prepared command before any cover or venue change.

        This is not a verified replacement receipt. An approval-bearing command
        also requires replay of its original retained protection decision.
        """
        try:
            self._check()
            self._check_desk(bound=True, desk=desk)
            execution = self._execution
            if (
                self._admission_closed
                or execution is None
                or get_ident() != execution._loop_thread
                or type(before) is not TradeRecord
                or type(evidence) is not TradeCommandEvidence
                or type(moved) is not TradeRecord
                or evidence.action is not TradeAction.ADJUST
                or type(deadline_ns) is not int
            ):
                raise NativeReconHeldError("RECON_ADJUSTMENT_OWNER_CHANGED")  # noqa: TRY301 -- Every failure retains sticky checkpoint debt.
            cover = desk.cover(before.trade_id)
            if cover.trade is not before or trade_step(before, evidence)[0] != moved:
                raise NativeReconHeldError("RECON_ADJUSTMENT_COMMAND_CHANGED")  # noqa: TRY301 -- Every failure retains sticky checkpoint debt.
            approval = evidence.protection_approval
            if approval is not None and (
                approval.trade_ref != before.trade_id
                or approval.key != before.key
                or approval.family is not before.family
                or approval.held_quantity != before.open_quantity
            ):
                raise NativeReconHeldError("RECON_ADJUSTMENT_NEW_POSITION_CHANGED")  # noqa: TRY301 -- Every failure retains sticky checkpoint debt.
            encoded = _cover_bytes(cover)
            image = NativeProtectionImage(
                self._book,
                self._venue,
                before.trade_id,
                cover.binding.intent_id,
                before.entry_client_ids,
                before.filled_quantity,
                encoded,
                self._boot_id,
            )
            jobs, lock = self._jobs, self._job_lock
            if jobs is None or lock is None:
                raise NativeReconHeldError("RECON_NATIVE_LIFECYCLE_NOT_STARTED")  # noqa: TRY301 -- Every failure retains sticky checkpoint debt.

            def check() -> None:
                self._check()
                self._check_desk(bound=True, desk=desk)
                if self._sample_now() >= deadline_ns:
                    raise TimeoutError("RECON_ADJUSTMENT_ORIGINAL_DEADLINE_EXPIRED")  # noqa: TRY301 -- Every failure retains sticky checkpoint debt.
                if desk.cover(before.trade_id) is not cover or _cover_bytes(cover) != encoded:
                    raise NativeReconHeldError("RECON_ADJUSTMENT_COVER_CHANGED")  # noqa: TRY301 -- Every failure retains sticky checkpoint debt.

            def write() -> str:
                root = self._repository._capture_root()
                check()
                self._check_original_protection_plan(cover)
                self._check_new_adjustment(evidence)

                def commit_check() -> None:
                    check()
                    if self._repository._root is not root:
                        raise NativeReconHeldError("RECON_ADJUSTMENT_FINANCIAL_ROOT_CHANGED")  # noqa: TRY301 -- Keep sticky debt for every uncertain exit.
                    if approval is not None:
                        # Same captured native root under its publication lock.
                        # Do not reacquire that non-reentrant lock on the Writer.
                        now = _owned_reading(root, self._clock)[3]
                        if now >= approval.valid_until_utc_ns:
                            raise NativeReconHeldError("RECON_ADJUSTMENT_NEW_APPROVAL_STALE")  # noqa: TRY301 -- Keep sticky debt for every uncertain exit.

                with self._lock, self._repository._publication:
                    commit_check()
                    return self._native._protection_adjustment_owned(
                        image,
                        before,
                        evidence,
                        moved,
                        deadline_ns,
                        self._repository._digest,
                        abort_check=commit_check,
                    )

            remaining = deadline_ns - self._sample_now()
            if remaining <= 0:
                raise TimeoutError("RECON_ADJUSTMENT_ORIGINAL_DEADLINE_EXPIRED")  # noqa: TRY301 -- Every failure retains sticky checkpoint debt.
            async with asyncio.timeout(remaining / 1_000_000_000), lock:
                check()
                self._check_new_adjustment(evidence)
                jobs.start(write, deadline_ns=deadline_ns)
                await jobs.collect(deadline_ns=deadline_ns)
                check()
        except BaseException:
            self._checkpoint_failed = True
            raise

    async def quiesce(self) -> None:  # noqa: C901, PLR0912, PLR0915 -- Independently retire actual pass, metadata, completion task and native pool without losing failures.
        """Stop admission, retain actual work and join only this owned executor."""
        self._admission_closed = True
        jobs = self._owned_jobs
        changed = self._jobs is not jobs
        flushing = self._reception_flush_task
        failure: BaseException | None = None
        try:
            retiring = self._pass_retirement
            if retiring is not None and not retiring.done():
                if self._pass_observer is asyncio.current_task():
                    raise NativeReconHeldError("RECON_PASS_CANNOT_WAIT_FOR_OWN_RETIREMENT")
                # Wait for this pass, not the possibly long-running Supervisor
                # task. Its already-admitted responses may still produce facts.
                await asyncio.shield(retiring)
            flushing = self._reception_flush_task
            if flushing is not None:
                try:
                    await asyncio.shield(flushing)
                except asyncio.CancelledError as error:
                    if not flushing.cancelled():
                        # Observer cancellation leaves the admitted task/pool
                        # owned and live; close still refuses until real join.
                        raise
                    failure = error
                except BaseException as error:  # noqa: BLE001 -- Preserve this failure while independently retiring the pool, then rethrow.
                    failure = error
            if jobs is not None:
                completion = self._algo_completion
                if completion is not None:
                    try:
                        await asyncio.shield(completion)
                    except asyncio.CancelledError:
                        if not completion.cancelled():
                            raise
                        if failure is None:
                            failure = asyncio.CancelledError()
                    except BaseException as error:  # noqa: BLE001 -- Preserve actual failure while still reaping the native pool.
                        if failure is None:
                            failure = error
                try:
                    await jobs.reap()
                except asyncio.CancelledError:
                    raise  # Original _reaping task stays retained by this owner.
                except BaseException as error:  # noqa: BLE001 -- Preserve original failure until every independent retirement was attempted.
                    if failure is None:
                        failure = error
        finally:
            if (
                (jobs is None or jobs.physical_reaped)
                and (flushing is None or flushing.done())
                and (self._pass_retirement is None or self._pass_retirement.done())
                and (self._algo_completion is None or self._algo_completion.done())
            ):
                self._closed = True
        if failure is not None:
            raise failure
        if changed:
            raise NativeReconHeldError("RECON_NATIVE_JOB_OWNER_CHANGED")

    def _check_first_cover_deadline(self, deadline: int) -> None:
        self._check()
        if self._sample_now() >= deadline:
            raise TimeoutError("RECON_FIRST_PROTECTION_DEADLINE_EXPIRED")

    def _first_cover_owned(self, order: OrderRecord, *, deadline: int) -> _NativeFirstCover:
        """Derive a first binding from native TX1/context and original fill reception."""
        self._check_first_cover_deadline(deadline)
        before = self._repository._digest
        desk = self._desks.get(order.scope)
        if desk is None:
            raise NativeReconHeldError("RECON_FILLED_SCOPE_DESK_REQUIRED")
        self._check_desk(bound=True, desk=desk)
        inventory = self._native._inventory_owned(self._book, self._venue, before)
        dispatches = tuple(
            DispatchRecord.from_body(loads_strict(row.record_json.encode("ascii")))
            for row in inventory.ownership.dispatches
            if row.client_id == order.client_id and row.purpose == DispatchPurpose.PRIMARY.value
        )
        if len(dispatches) != 1:
            raise NativeReconHeldError("RECON_NATIVE_FIRST_DISPATCH_REQUIRED")
        dispatch = dispatches[0]
        raw = self._machine._plan_origin_owned(dispatch.key)
        if raw is None:
            raise NativeReconHeldError("RECON_PROTECTION_COMMITTED_PLAN_REQUIRED")
        document = loads_strict(raw)
        if not isinstance(document, dict):
            raise NativeReconHeldError("RECON_PROTECTION_COMMITTED_PLAN_CHANGED")
        approved = TypeAdapter(ApprovedOrderIntent).validate_json(
            document["approval_json"], strict=True
        )
        spec = TypeAdapter(InstrumentRiskSpec).validate_json(document["spec_json"], strict=True)
        facts = TypeAdapter(PlanFacts).validate_json(document["facts_json"], strict=True)
        request = TypeAdapter(OrderRequest).validate_json(document["request_json"], strict=True)
        if request.envelope is None or facts.scope != order.scope:
            raise NativeReconHeldError("RECON_NATIVE_FIRST_PLAN_SCOPE_CHANGED")
        intent_rows = tuple(
            row for row in inventory.ownership.intents if row.intent_id == dispatch.key.intent_id
        )
        if (
            len(intent_rows) != 1
            or parse_intent_json(intent_rows[0].intent_json).trade_ref != NEW_TRADE
        ):
            raise NativeReconHeldError("RECON_ADD_PROTECTION_REPLAY_REQUIRED")
        received = self._native._fill_observation_owned(dispatch.key, before)
        if received.order != order:
            raise NativeReconHeldError("RECON_NATIVE_FIRST_FILL_CHANGED")
        first = received.first_received_mono_ns
        settings = self._bound_settings
        if settings is None:
            raise NativeReconHeldError("RECON_BOUND_PROTECTION_SETTINGS_REQUIRED")
        verify_ms = _registered_int(settings, "protect.verify_deadline_ms")
        if desk._keys.verify_deadline_ms != verify_ms:
            raise NativeReconHeldError("RECON_REGISTERED_PROTECTION_DEADLINE_REQUIRED")
        fills = tuple(
            VenueFill(
                scope=VenueScope(book=row.book, venue_id=row.venue_id, segment=row.venue),
                key=InstrumentKey(row.venue, row.symbol),
                trade_id=row.trade_id,
                order_id=row.order_id,
                client_id=row.client_id,
                side=Side(row.side),
                quantity=row.qty,
                price=row.price,
                commission=row.commission,
                commission_asset=row.commission_asset,
                realized_pnl=row.realized_pnl,
                event_time_ms=row.event_time_ms,
                ownership=Ownership(row.ownership),
            )
            for row in received.fills
        )

        identity = self._native._associate_trade_owned(
            dispatch.key,
            before,
            abort_check=partial(self._check_first_cover_deadline, deadline),
        )
        # An existing durable image is never replaced with a fresh initial state.
        images = self._native._protection_snapshots_owned(self._book, self._venue, before)
        if any(image.trade_id == identity for image in images):
            raise NativeReconHeldError("RECON_EXISTING_PROTECTION_REPLAY_REQUIRED")
        trade = TradeRecord(
            trade_id=identity,
            scope=order.scope,
            key=order.key,
            family=order.family,
            state=TradeState.PENDING_ENTRY,
            entry_client_id=order.client_id,
            entry_client_ids=(order.client_id,),
            entry_side=Side(approved.side),
            reference_price=facts.reference_price,
            stop=approved.stop,
            filled_quantity=Decimal(0),
            fill_ids=(),
            first_fill_mono_ns=None,
            protection_deadline_mono_ns=first + verify_ms * 1_000_000,
            protection_verified_mono_ns=None,
            last_reconcile_mono_ns=None,
            closing_client_id=None,
            closing_order_id=None,
            entry_to_stop_window_ns=None,
            slippage_bps=None,
            verification_latency_ns=None,
        )
        trade, _effects = trade_step(trade, TradeFillEvidence(fills, first))
        binding = TradeBinding(
            trade=trade,
            intent_id=dispatch.key.intent_id,
            spec=spec,
            capabilities=facts.capabilities,
            envelope=system_envelope(request.envelope),
            remainder_policy=facts.remainder_policy,
        )
        self._check_original_protection_plan(
            Cover(
                binding=binding,
                trade=trade,
                fills=fills,
                deadline_mono_ns=trade.protection_deadline_mono_ns,
            )
        )
        self._check_first_cover_deadline(deadline)
        if self._repository._digest != before:
            raise NativeReconHeldError("RECON_FIRST_PROTECTION_PREDECESSOR_CHANGED")
        return _NativeFirstCover(desk, binding, fills, before)

    def _load_native_cover_census(self, task: asyncio.Task[object], deadline: int) -> str:
        """Retain the actual native census and original plan/fill lineage off-loop."""
        self._check_first_cover_deadline(deadline)
        root, digest = self._repository._capture_published()
        census = self._native._local_census_owned(
            self._book,
            self._venue,
            digest,
            system_journal=None if self._system_query is None else self._system_query._journal,
        )
        associations = dict(census.associations)
        items: list[_NativeRestoredCover] = []
        unknown: list[NativeProtectionSnapshot] = []
        seen: set[str] = set()
        for snapshot in census.covers:
            cover = _COVER_CODEC.validate_json(snapshot.image, strict=True)
            self._require_native_closed_cover_proof(census, snapshot, cover)
            trade = cover.trade
            desk = self._desks.get(trade.scope)
            if (
                _cover_bytes(cover) != snapshot.image
                or snapshot.trade_id != trade.trade_id
                or snapshot.intent_id != cover.binding.intent_id
                or associations.get(snapshot.intent_id) != snapshot.trade_id
                or snapshot.trade_id in seen
                or (trade.scope.book, trade.scope.venue_id) != (self._book, self._venue)
                or desk is None
                or cover.binding.trade.trade_id != trade.trade_id
                or cover.binding.trade.scope != trade.scope
                or cover.binding.trade.key != trade.key
                or cover.binding.trade.family is not trade.family
                or cover.deadline_mono_ns != trade.protection_deadline_mono_ns
                or type(trade.first_fill_mono_ns) is not int
                or type(cover.deadline_mono_ns) is not int
                or trade.first_fill_mono_ns < 0
                or cover.deadline_mono_ns <= trade.first_fill_mono_ns
                or not trade.entry_client_ids
            ):
                raise NativeReconHeldError("RECON_NATIVE_RESTORE_IMAGE_CHANGED")
            seen.add(snapshot.trade_id)
            self._check_desk(bound=True, desk=desk)
            if snapshot.boot_id != self._boot_id:
                unknown.append(snapshot)
                continue  # Historical monotonic values never enter the current boot.
            self._check_original_protection_plan(cover)
            dispatches = tuple(
                DispatchRecord.from_body(loads_strict(row.record_json.encode("ascii")))
                for row in census.inventory.ownership.dispatches
                if row.intent_id == snapshot.intent_id
                and row.client_id in trade.entry_client_ids
                and row.purpose == DispatchPurpose.PRIMARY.value
            )
            if len(dispatches) != 1:
                raise NativeReconHeldError("RECON_NATIVE_RESTORE_DISPATCH_REQUIRED")
            received = self._native._fill_observation_owned(dispatches[0].key, digest)
            actual_fills = tuple(
                VenueFill(
                    scope=VenueScope(book=row.book, venue_id=row.venue_id, segment=row.venue),
                    key=InstrumentKey(row.venue, row.symbol),
                    trade_id=row.trade_id,
                    order_id=row.order_id,
                    client_id=row.client_id,
                    side=Side(row.side),
                    quantity=row.qty,
                    price=row.price,
                    commission=row.commission,
                    commission_asset=row.commission_asset,
                    realized_pnl=row.realized_pnl,
                    event_time_ms=row.event_time_ms,
                    ownership=Ownership(row.ownership),
                )
                for row in received.fills
            )
            if (
                sorted(cover.fills, key=lambda fill: (fill.order_id, fill.trade_id))
                != sorted(actual_fills, key=lambda fill: (fill.order_id, fill.trade_id))
                or not {(fill.order_id, fill.trade_id) for fill in actual_fills}
                <= set(trade.fill_ids)
                or received.first_received_mono_ns != trade.first_fill_mono_ns
            ):
                raise NativeReconHeldError("RECON_NATIVE_RESTORE_FILLS_CHANGED")
            reductions = tuple(
                fill
                for fill in census.inventory.fills
                if (fill.order_id, fill.trade_id) in set(trade.fill_ids)
                and fill.book is trade.scope.book
                and fill.venue_id is trade.scope.venue_id
                and fill.venue is trade.key.segment
                and fill.symbol == trade.key.symbol
                and fill.side != trade.entry_side.value
                and fill.ownership == Ownership.OWN.value
            )
            if (
                set(trade.fill_ids)
                != {(fill.order_id, fill.trade_id) for fill in (*received.fills, *reductions)}
                or sum((fill.qty for fill in reductions), Decimal(0)) != trade.reduced_quantity
            ):
                raise NativeReconHeldError("RECON_NATIVE_RESTORE_REDUCTIONS_CHANGED")
            for algo in (*cover.retired, *((cover.algo,) if cover.algo is not None else ())):
                if (
                    (algo.scope, algo.key, algo.family) != (trade.scope, trade.key, trade.family)
                    or algo.entry_client_id not in trade.entry_client_ids
                    or algo.request.dispatch_key.intent_id != snapshot.intent_id
                ):
                    raise NativeReconHeldError("RECON_NATIVE_RESTORE_ALGO_CHANGED")
            if received.first_reception_boot_id != self._boot_id:
                unknown.append(snapshot)
                continue
            # A cover or machine boot cannot donate a boot to the first fill.
            # Historical STREAM notes remain boot=None and therefore unknown.
            # No age-dependent Desk transition can run from that old monotonic
            # value merely because a later cover checkpoint used this boot.
            items.append(_NativeRestoredCover(desk, cover, snapshot))
        self._check_first_cover_deadline(deadline)
        self._financial_frame(root, digest)
        # A second actual census refuses an intervening Writer mutation during
        # original decision/fill verification; no database lock spans that I/O.
        current_census = self._native._local_census_owned(
            self._book,
            self._venue,
            digest,
            system_journal=None if self._system_query is None else self._system_query._journal,
        )
        observed = replace(
            current_census.inventory.ownership,
            observed_monotonic_ns=census.inventory.ownership.observed_monotonic_ns,
            observed_utc_ns=census.inventory.ownership.observed_utc_ns,
        )
        comparable = replace(
            current_census, inventory=replace(current_census.inventory, ownership=observed)
        )
        if comparable != census:
            raise NativeReconHeldError("RECON_NATIVE_RESTORE_CENSUS_CHANGED")
        batch = _NativeCoverRestoreBatch(
            self, task, root, digest, census, tuple(items), tuple(unknown)
        )
        with self._lock:
            self._cover_restore = batch
            self._issued_cover_restores.add(batch)
        return sha256(b"".join(item.snapshot.image for item in batch.items)).hexdigest()

    def _validate_native_cover_restore(
        self, desk: ProtectionDesk, cover: Cover, receipt: object
    ) -> None:
        """Authenticate only this Source's issued original census on its pass task.

        Called while the actual sorted Desk locks are held. No I/O or await is
        permitted in validation or installation; readiness is never conferred.
        """
        batch = self._cover_restore
        if (
            type(receipt) is not _NativeCoverRestoreBatch
            or batch is not receipt
            or batch not in self._issued_cover_restores
            or batch.source is not self
            or batch.task is not asyncio.current_task()
            or self._pass_observer is not batch.task
            or batch.unknown
            or self._execution is None
            or get_ident() != self._execution._loop_thread
        ):
            raise NativeReconHeldError("RECON_NATIVE_ISSUED_CENSUS_REQUIRED")
        self._financial_frame(batch.root, batch.financial_sha256)
        self._check_desk(bound=True, desk=desk)
        selected = tuple(item for item in batch.items if item.desk is desk and item.cover is cover)
        lock = desk._locks.get(cover.trade.trade_id)
        if (
            len(selected) != 1
            or _cover_bytes(cover) != selected[0].snapshot.image
            or selected[0].snapshot.boot_id != self._boot_id
            or lock is None
            or not lock.locked()
        ):
            raise NativeReconHeldError("RECON_NATIVE_RESTORE_CUSTODY_CHANGED")

    async def _restore_native_covers(self, *, deadline: int) -> None:  # noqa: C901, PLR0912 -- Validate the complete issued batch before any installation.
        """Validate the entire retained batch before installing any missing cover."""
        if not self._desks:
            return
        task = asyncio.current_task()
        jobs, lock = self._jobs, self._job_lock
        if task is None or task is not self._pass_observer or jobs is None or lock is None:
            raise NativeReconHeldError("RECON_NATIVE_RESTORE_PASS_REQUIRED")
        acquired: list[asyncio.Lock] = []
        try:
            remaining = deadline - self._sample_now()
            if remaining <= 0:
                raise TimeoutError("RECON_NATIVE_RESTORE_DEADLINE_EXPIRED")  # noqa: TRY301 -- Every observer failure retains actual debt.
            async with asyncio.timeout(remaining / 1_000_000_000), lock:
                jobs.start(
                    partial(self._load_native_cover_census, task, deadline), deadline_ns=deadline
                )
                digest = await jobs.collect(deadline_ns=deadline)
                batch = self._cover_restore
                if (
                    batch is None
                    or batch.task is not task
                    or batch not in self._issued_cover_restores
                    or digest
                    != sha256(b"".join(item.snapshot.image for item in batch.items)).hexdigest()
                    or batch.unknown
                ):
                    raise NativeReconHeldError("RECON_NATIVE_RESTORE_UNKNOWN_OBLIGATION")  # noqa: TRY301 -- Unknown original boot never permits a partial restore.
                for item in sorted(
                    batch.items,
                    key=lambda row: (row.cover.trade.scope.segment.value, row.cover.trade.trade_id),
                ):
                    current_lock = item.desk._lock(item.cover.trade.trade_id)
                    await current_lock.acquire()
                    acquired.append(current_lock)
                self._check()
                self._check_first_cover_deadline(deadline)
                if self._execution is not None:
                    self._execution.check_local_idle()
                expected = {
                    (item.cover.trade.scope, item.cover.trade.trade_id) for item in batch.items
                }
                existing_ids = {
                    (scope, cover.trade.trade_id)
                    for scope, desk in self._owned_desks
                    for cover in desk.covers()
                }
                if not existing_ids <= expected:
                    raise NativeReconHeldError("RECON_NATIVE_RESTORE_EXTRA_COVER")  # noqa: TRY301 -- An unpersisted actual Cover cannot disappear from a claimed complete census.
                for item in batch.items:
                    self._validate_native_cover_restore(item.desk, item.cover, batch)
                    existing = item.desk._covers.get(item.cover.trade.trade_id)
                    if existing is not None and _cover_bytes(existing) != item.snapshot.image:
                        raise NativeReconHeldError("RECON_NATIVE_RESTORE_EXISTING_CHANGED")  # noqa: TRY301 -- Validate every image before the first loop mutation.
                # No await/I/O between complete validation and all installations.
                for item in batch.items:
                    if item.cover.trade.trade_id not in item.desk._covers:
                        item.desk._restore_native_recon_cover(self, item.cover, batch)
        except BaseException:
            self._observation_failed = True
            raise
        finally:
            for current_lock in reversed(acquired):
                current_lock.release()

    def _require_native_closed_cover_proof(
        self, census: NativeLocalCensus, snapshot: NativeProtectionSnapshot, cover: Cover
    ) -> None:
        if cover.trade.state is not TradeState.CLOSED:
            return
        proofs = tuple(
            item
            for item in census.close_pending
            if item.data.image.trade_id == snapshot.trade_id
            and item.data.image.intent_id == snapshot.intent_id
            and item.data.image.boot_id == snapshot.boot_id
            and item.data.image.image == snapshot.image
            and item.data.source.financial_after_sha256 == snapshot.financial_sha256
            and item.data.after == cover.trade
            and item.data.source.book is self._book
            and item.data.source.venue_id is self._venue
        )
        if len(proofs) != 1:
            raise NativeReconHeldError("RECON_NATIVE_CLOSED_COVER_PROOF_REQUIRED")

    def _native_cover_projection(
        self, census: NativeLocalCensus
    ) -> tuple[tuple[TradeRecord, ...], tuple[AlgoRecord, ...]]:
        """Project only actual bound Desk images identical to the current census."""
        trades: list[TradeRecord] = []
        algos: list[AlgoRecord] = []
        actual_ids = {
            cover.trade.trade_id for _scope, desk in self._owned_desks for cover in desk.covers()
        }
        if actual_ids != {snapshot.trade_id for snapshot in census.covers}:
            raise NativeReconHeldError("RECON_NATIVE_COVER_CENSUS_INCOMPLETE")
        for snapshot in census.covers:
            copied = _COVER_CODEC.validate_json(snapshot.image, strict=True)
            desk = self._desks.get(copied.trade.scope)
            actual = None if desk is None else desk._covers.get(snapshot.trade_id)
            if (
                desk is None
                or actual is None
                or snapshot.boot_id != self._boot_id
                or _cover_bytes(actual) != snapshot.image
                or dict(census.associations).get(snapshot.intent_id) != snapshot.trade_id
            ):
                raise NativeReconHeldError("RECON_NATIVE_RESTORED_PROJECTION_REQUIRED")
            self._check_desk(bound=True, desk=desk)
            self._require_native_closed_cover_proof(census, snapshot, actual)
            trades.append(actual.trade)
            algos.extend(actual.retired)
            if actual.algo is not None:
                algos.append(actual.algo)
        identities = [(algo.scope, algo.client_id) for algo in algos]
        if len(set(identities)) != len(identities):
            raise NativeReconHeldError("RECON_NATIVE_RESTORE_ALGO_REPEATED")
        return tuple(trades), tuple(algos)

    def _prepare_first_cover_batch(self, staged: list[_NativeFirstCover], deadline: int) -> str:
        self._check()
        if self._sample_now() >= deadline:
            raise TimeoutError("RECON_FIRST_PROTECTION_DEADLINE_EXPIRED")
        inventory = self._native._inventory_owned(self._book, self._venue, self._repository._digest)
        for order in inventory.orders:
            if order.cumulative_quantity <= 0:
                continue
            desk = self._desks.get(order.scope)
            if desk is None:
                raise NativeReconHeldError("RECON_FILLED_SCOPE_DESK_REQUIRED")
            existing = next(
                (
                    cover
                    for cover in desk.covers()
                    if order.client_id in cover.trade.entry_client_ids
                ),
                None,
            )
            if existing is not None:
                self._check_original_protection_plan(existing)
                continue
            staged.append(self._first_cover_owned(order, deadline=deadline))
        return sha256(
            b"".join(
                _cover_bytes(
                    Cover(
                        binding=item.binding,
                        trade=item.binding.trade,
                        fills=item.fills,
                        deadline_mono_ns=item.binding.trade.protection_deadline_mono_ns,
                    )
                )
                for item in staged
            )
        ).hexdigest()

    async def _protect_native_fills(self, *, deadline: int) -> None:
        """Consume original native first fills before the genuine Recon pass reads them.

        This initializes no pre-existing image, ADD, foreign boot or unknown
        history. Those remain held until their complete native replay exists.
        """
        self._check()
        if not self._desks:
            return  # Original observation-only source cannot gain a write door.
        jobs, lock = self._jobs, self._job_lock
        if jobs is None or lock is None:
            raise NativeReconHeldError("RECON_NATIVE_LIFECYCLE_NOT_STARTED")
        staged: list[_NativeFirstCover] = []

        try:
            remaining = deadline - self._sample_now()
            if remaining <= 0:
                raise TimeoutError("RECON_FIRST_PROTECTION_DEADLINE_EXPIRED")  # noqa: TRY301 -- Retain sticky observer debt on every exit.
            async with asyncio.timeout(remaining / 1_000_000_000), lock:
                jobs.start(
                    partial(self._prepare_first_cover_batch, staged, deadline), deadline_ns=deadline
                )
                digest = await jobs.collect(deadline_ns=deadline)
                expected = sha256(
                    b"".join(
                        _cover_bytes(
                            Cover(
                                binding=item.binding,
                                trade=item.binding.trade,
                                fills=item.fills,
                                deadline_mono_ns=item.binding.trade.protection_deadline_mono_ns,
                            )
                        )
                        for item in staged
                    )
                ).hexdigest()
                if digest != expected:
                    raise NativeReconHeldError("RECON_NATIVE_FIRST_COVER_RESULT_CHANGED")  # noqa: TRY301 -- Unconfirmed worker output remains held.
            for item in staged:
                self._check()
                self._check_desk(bound=True, desk=item.desk)
                if (
                    self._sample_now() >= deadline
                    or self._repository._digest != item.financial_before
                ):
                    raise NativeReconHeldError("RECON_FIRST_PROTECTION_PREDECESSOR_CHANGED")  # noqa: TRY301 -- Never publish from stale worker output.
                await item.desk.protect(item.binding, item.fills)
        except BaseException:
            self._observation_failed = True
            raise

    async def record_report(
        self,
        identity: ReportIdentity,
        local: ReconLocalState,
        read: ReadSet,
        verdicts: ReconVerdicts,
    ) -> ReportIdentity:
        """Retain native receive metadata and original report off the Core loop."""
        self._check()
        recon, task = self._recon, asyncio.current_task()
        if (
            type(identity) is not ReportIdentity
            or type(local) is not ReconLocalState
            or type(read) is not ReadSet
            or type(verdicts) is not ReconVerdicts
            or (local.book, local.venue_id) != (self._book, self._venue)
            or (read.book, read.venue_id) != (self._book, self._venue)
            or (verdicts.book, verdicts.venue_id) != (self._book, self._venue)
            or recon is None
            or task is None
            or recon._pass_task is not task
            or recon._async_reports is not self
            or recon._pass_capture is not self
            or recon._fill_receipt_read is not read
            or self._reported_read is read
            or self._admission_closed
            or type(recon._reports) is not ReconciliationRepository
            or recon._reports.owner is not self._writer
        ):
            raise NativeReconHeldError("RECON_ACTUAL_REPORT_OWNER_REQUIRED")
        reports = recon._reports
        receptions: list[NativeQueryFillReception] = []
        for reader, result, opaque in recon.fill_receipts(read):
            if (
                type(opaque) is not _NativeFillReceipt
                or opaque.source is not self
                or opaque.task is not task
                or opaque.reader is not reader
                or opaque.result is not result
            ):
                raise NativeReconHeldError("RECON_NATIVE_FILL_RECEPTION_CHANGED")
            if result.outcome.data_trustworthy and result.snapshot is not None:
                encoded = TypeAdapter(VenueResult[tuple[VenueFill, ...]]).dump_json(result)
                expected = NativeQueryFillReception(
                    reader.scope,
                    self._boot_id,
                    opaque.received_mono_ns,
                    sha256(encoded).hexdigest(),
                    result.snapshot,
                )
                if opaque.reception != expected:
                    raise NativeReconHeldError("RECON_NATIVE_FILL_RECEPTION_CHANGED")
                receptions.append(expected)
        jobs, lock = self._jobs, self._job_lock
        if jobs is None or lock is None:
            raise NativeReconHeldError("RECON_NATIVE_LIFECYCLE_NOT_STARTED")
        deadline = self._checkpoint_deadline()
        self._reported_read = read

        def write() -> str:
            # Once admitted, complete the same metadata operation even when its
            # observer leaves. It owns no financial or account publication.
            return self._native._record_report_owned(reports, identity, local, read, verdicts, ())

        try:
            await self._wait_receptions(deadline_ns=deadline)
            if any(
                result.outcome.data_trustworthy
                and result.snapshot is not None
                and opaque not in self._reception_recorded
                for _reader, result, opaque in recon.fill_receipts(read)
            ):
                raise NativeReconHeldError("RECON_NATIVE_RECEPTION_UNCONFIRMED")  # noqa: TRY301 -- Preserve sticky observation debt before rethrow.
            remaining = deadline - self._sample_now()
            if remaining <= 0:
                raise TimeoutError("RECON_REPORT_OBSERVATION_EXPIRED")  # noqa: TRY301 -- Preserve the admitted operation and sticky uncertainty.
            async with asyncio.timeout(remaining / 1_000_000_000), lock:
                self._check()
                jobs.start(write, deadline_ns=deadline)
                recorded_id = await jobs.collect(deadline_ns=deadline)
                self._check()
                if type(recorded_id) is not str or not recorded_id.startswith(
                    identity.report_id + "-a"
                ):
                    raise NativeReconHeldError("RECON_NATIVE_REPORT_RESULT_CHANGED")  # noqa: TRY301 -- An owned report is not an adoption receipt.
                return ReportIdentity(recorded_id, identity.trigger, identity.scope)
        except BaseException:
            self._observation_failed = True
            raise

    def capture_fills(
        self, reader: VenueReads, result: VenueResult[tuple[VenueFill, ...]]
    ) -> object:
        """Observe the exact native return on its original Recon task, not a later clock."""
        self._check()
        recon, task = self._recon, asyncio.current_task()
        if (
            recon is None
            or task is None
            or recon._pass_task is not task
            or recon._async_local is not self
            or type(reader) is not BinanceReconReads
            or not any(actual is reader for _, actual, _, _, _ in self._read_graph)
            or type(result) is not VenueResult
            or (
                self._admission_closed
                and (
                    self._pass_observer is not task
                    or self._pass_retirement is None
                    or self._pass_retirement.done()
                )
            )
        ):
            raise NativeReconHeldError("RECON_NATIVE_FILL_RECEPTION_OWNER_REQUIRED")
        received = self._sample_now()
        reception = None
        if result.outcome.data_trustworthy and result.snapshot is not None:
            encoded = TypeAdapter(VenueResult[tuple[VenueFill, ...]]).dump_json(result)
            reception = NativeQueryFillReception(
                reader.scope, self._boot_id, received, sha256(encoded).hexdigest(), result.snapshot
            )
        receipt = _NativeFillReceipt(self, task, reader, result, received, reception)
        if reception is not None:
            jobs, lock = self._owned_jobs, self._job_lock
            if jobs is None or lock is None:
                raise NativeReconHeldError("RECON_NATIVE_LIFECYCLE_NOT_STARTED")
            deadline = self._checkpoint_deadline()
            self._reception_pending.append((receipt, reception, deadline))
            flushing = self._reception_flush_task
            if flushing is None or flushing.done():
                self._reception_flush_task = asyncio.create_task(
                    self._flush_receptions_owned(jobs, lock, self._native, self._book, self._venue)
                )
                self._reception_flush_task.add_done_callback(self._observe_reception_flush)
        return receipt

    def _observe_reception_flush(self, task: asyncio.Task[None]) -> None:
        failure = asyncio.CancelledError() if task.cancelled() else task.exception()
        if failure is not None:
            if self._reception_failure is None:
                self._reception_failure = failure
            self._observation_failed = True

    async def _flush_receptions_owned(
        self,
        jobs: RetainedJob[str | ReconLocalState],
        lock: asyncio.Lock,
        native: NativeReconRepository,
        book: RiskBook,
        venue_id: VenueId,
    ) -> None:
        """Complete admitted historical metadata, independently of pass invalidation.

        The original single retained pool/lock is reused. Each batch keeps its
        original admission deadline; only physical completion has no observer
        timeout. This task grants neither a financial act nor an account update.
        """
        try:
            async with lock:
                while self._reception_pending:
                    batch = tuple(self._reception_pending)
                    receptions = tuple(item[1] for item in batch)
                    for receipt, reception, _deadline in batch:
                        if (
                            receipt.source is not self
                            or receipt.reception is not reception
                            or receipt.result.snapshot is not reception.fills
                            or receipt.received_mono_ns != reception.received_mono_ns
                        ):
                            raise NativeReconHeldError("RECON_NATIVE_ADMITTED_RECEPTION_CHANGED")  # noqa: TRY301 -- Preserve admitted metadata debt before rethrow.
                    expected = _query_reception_digest(receptions)
                    operation = native._record_query_receptions_owned
                    if not native_method_matches(operation, native, _NATIVE_QUERY_RECEPTION_RECORD):
                        raise NativeReconHeldError("RECON_NATIVE_RECEPTION_OPERATION_CHANGED")  # noqa: TRY301 -- Preserve admitted metadata debt before rethrow.
                    jobs.start(
                        partial(operation, book, venue_id, receptions),
                        deadline_ns=min(item[2] for item in batch),
                    )
                    # The Source-owned physical task, not a report observer.
                    # Reuse the original retained collector without closing
                    # this shared pool or renewing any operation deadline.
                    result = await jobs._collect()
                    if result != expected or len(self._reception_pending) < len(batch):
                        raise NativeReconHeldError("RECON_NATIVE_RECEPTION_RESULT_CHANGED")  # noqa: TRY301 -- Preserve admitted metadata debt before rethrow.
                    if any(
                        actual[0] is not captured[0] or actual[1] is not captured[1]
                        for actual, captured in zip(
                            self._reception_pending[: len(batch)], batch, strict=True
                        )
                    ):
                        raise NativeReconHeldError("RECON_NATIVE_RECEPTION_QUEUE_CHANGED")  # noqa: TRY301 -- Preserve admitted metadata debt before rethrow.
                    for receipt, _reception, _deadline in batch:
                        self._reception_recorded.add(receipt)
                    del self._reception_pending[: len(batch)]
        except BaseException as failure:
            if self._reception_failure is None:
                self._reception_failure = failure
            self._observation_failed = True
            raise

    async def _wait_receptions(self, *, deadline_ns: int) -> None:
        """Bound observation only; never cancel or forget the admitted metadata task."""
        task = self._reception_flush_task
        if task is not None:
            remaining = deadline_ns - self._sample_now()
            if remaining <= 0:
                raise TimeoutError("RECON_RECEPTION_OBSERVATION_EXPIRED")
            async with asyncio.timeout(remaining / 1_000_000_000):
                await asyncio.shield(task)
        if self._reception_pending or self._reception_failure is not None:
            raise NativeReconHeldError("RECON_NATIVE_RECEPTION_UNCONFIRMED")

    async def read_local_state(self) -> ReconLocalState:  # noqa: C901 -- Establish pass retirement before the first original awaited operation.
        """Observe a complete actual native read off the service loop.

        Timeout/cancellation stops observation, not the owned callback. No
        result from this read can itself authorize adoption or release a hold.
        """
        self._check()
        if self._admission_closed:
            raise NativeReconHeldError("RECON_NATIVE_READ_ADMISSION_CLOSED")
        recon, task = self._recon, asyncio.current_task()
        if recon is not None and task is not None and recon._pass_task is task:
            if self._pass_retirement is not None and not self._pass_retirement.done():
                raise NativeReconHeldError("RECON_NATIVE_PASS_ALREADY_OWNED")
            self._pass_observer = task
            self._pass_retirement = asyncio.get_running_loop().create_future()
        deadline = self._checkpoint_deadline()
        if self._execution is not None:
            self._execution.check_local_idle()
        await self._restore_native_covers(deadline=deadline)
        await self._protect_native_fills(deadline=deadline)
        jobs, lock = self._jobs, self._job_lock
        if jobs is None or lock is None:
            raise NativeReconHeldError("RECON_NATIVE_LIFECYCLE_NOT_STARTED")

        def read() -> ReconLocalState:
            self._check()
            if self._sample_now() >= deadline:
                raise TimeoutError("RECON_READ_DEADLINE_EXPIRED_BEFORE_WORK")
            return self._read_local_state(owned=True)

        try:
            remaining = deadline - self._sample_now()
            if remaining <= 0:
                raise TimeoutError("RECON_READ_DEADLINE_EXPIRED")  # noqa: TRY301 -- Observer failure retains the same owned resource.
            async with asyncio.timeout(remaining / 1_000_000_000), lock:
                self._check()
                jobs.start(read, deadline_ns=deadline)
                result = await jobs.collect(deadline_ns=deadline)
                self._check()
                if self._execution is not None:
                    self._execution.check_local_idle()
                if type(result) is not ReconLocalState:
                    raise NativeReconHeldError("RECON_NATIVE_READ_RESULT_CHANGED")  # noqa: TRY301 -- Wrong native result must remain held.
                physical, task = self._physical_local, asyncio.current_task()
                if (
                    physical is None
                    or physical.source is not self
                    or physical.local is not result
                    or task is None
                ):
                    raise NativeReconHeldError("RECON_NATIVE_LOCAL_RESULT_CHANGED")  # noqa: TRY301 -- Only the actual owned result can enter this pass.
                self._financial_frame(physical.root, physical.financial_sha256)
                account = self._account
                self._local_observation = _NativeLocalObservation(
                    physical,
                    task,
                    None if account is None else account._held.get((self._book, self._venue)),
                    None if account is None else account._last.get(self._book),
                )
                return result
        except BaseException:
            self._observation_failed = True
            raise

    def local_state(self) -> ReconLocalState:
        return self._read_local_state(owned=False)

    def _financial_frame(self, expected: _Root, digest: str) -> _Root:
        """Market/clock shells are not a new native financial predecessor."""
        current, actual = self._repository._capture_published()
        if (
            actual != digest
            or current.head != expected.head
            or current.books is not expected.books
            or current.receipts is not expected.receipts
            or current.contexts is not expected.contexts
            or current.records is not expected.records
        ):
            raise NativeReconHeldError("RECON_NATIVE_FINANCIAL_PREDECESSOR_CHANGED")
        return current

    def corrected_utc_ns(self) -> int | None:
        """Use only this native repository's original Binance corrected clock."""
        self._check()
        if self._venue is not VenueId.BINANCE or self._clock_source._source is not VenueId.BINANCE:
            return None
        before, _ = self._repository._capture_published()
        value = self._corrected_clock.now_utc_ns()
        after, _ = self._repository._capture_published()
        if before.clock is not after.clock:
            value = None  # No retry or timestamp refresh across a changed native clock.
        try:
            task = asyncio.current_task()
        except RuntimeError:
            task = None  # Read-only observation outside an event loop grants no pass cut.
        recon = self._recon
        if task is not None and recon is not None and recon._pass_task is task:
            self._last_clock_sample = (
                None if value is None else _NativeClockCut(self, task, before.clock, value)
            )
        return value

    def capture_clock_cut(self, utc_ns: int) -> None:
        """Retain the immediately preceding actual corrected read on this pass task."""
        self._check()
        recon, task, sample = self._recon, asyncio.current_task(), self._last_clock_sample
        if (
            recon is None
            or recon._corrected is not self
            or task is None
            or recon._pass_task is not task
            or sample is None
            or sample.source is not self
            or sample.task is not task
            or type(utc_ns) is not int
            or sample.utc_ns != utc_ns
        ):
            raise NativeReconHeldError("RECON_ORIGINAL_NATIVE_CLOCK_CUT_REQUIRED")
        self._captured_clock_cut = sample

    def _read_local_state(self, *, owned: bool) -> ReconLocalState:  # noqa: C901, PLR0912, PLR0915 -- Keep the original complete census and add actual SYSTEM trade joins without moving old guards.
        self._check()  # Refuse sticky observer debt before waiting on its worker lock.
        with self._lock, self._repository._publication:
            self._check()
            root = self._repository._root
            covers: tuple[NativeProtectionSnapshot, ...] = ()
            algo_pending: tuple[NativeAlgoPending, ...] = ()
            close_pending: tuple[NativeTradeClosePending, ...] = ()
            cover_trades: tuple[TradeRecord, ...] = ()
            cover_algos: tuple[AlgoRecord, ...] = ()
            if owned:
                census = self._native._local_census_owned(
                    self._book,
                    self._venue,
                    self._repository._digest,
                    system_journal=None
                    if self._system_query is None
                    else self._system_query._journal,
                )
                inventory, checkpoint = census.inventory, census.checkpoint
                covers = census.covers
                algo_pending = census.algo_pending
                close_pending = census.close_pending
                cover_trades, cover_algos = self._native_cover_projection(census)
            else:
                inventory = self._native.inventory(
                    self._book, self._venue, self._repository._digest
                )
                checkpoint = self._native.checkpoint(
                    self._book, self._venue, expected_audit=inventory.audit
                )
                algo_pending = self._native._algo_pending_owned(
                    self._book, self._venue, wait_timeout_ms=self._budget
                )
            self._check()
            if self._repository._root is not root:
                raise NativeReconHeldError("RECON_FINANCIAL_PREDECESSOR_CHANGED")
            retained_checkpoint = checkpoint
            ownership = inventory.ownership
            system_clients = set()
            for record, order in inventory.system_orders:
                self._native_system_order_cover(record, order)
                system_clients.add(order.client_id)
            trades = tuple(row for row in ownership.trades if row.venue_id is self._venue)
            conditional = tuple(
                row
                for row in ownership.orders
                if row.venue_id is self._venue and row.algo_id is not None
            )
            if checkpoint is None:
                if (
                    {row.trade_id for row in trades} - {trade.trade_id for trade in cover_trades}
                    or {row.client_id for row in conditional}
                    - {algo.client_id for algo in cover_algos}
                    or inventory.quarantines
                    or any(
                        order.cumulative_quantity > 0
                        and order.client_id
                        not in {
                            client for trade in cover_trades for client in trade.entry_client_ids
                        }
                        and order.client_id not in system_clients
                        for order in inventory.orders
                    )
                ):
                    raise NativeReconHeldError("RECON_COMPLETE_EXECUTION_HISTORY_REQUIRED")
                checkpoint = ReconLocalState(
                    book=self._book,
                    venue_id=self._venue,
                    ntc=(RiskCode.RECONCILIATION_PENDING,),
                )
            if cover_trades or cover_algos:
                native_trades = {trade.trade_id: trade for trade in checkpoint.trades}
                native_trades.update((trade.trade_id, trade) for trade in cover_trades)
                native_algos = {(algo.scope, algo.client_id): algo for algo in checkpoint.algos}
                native_algos.update(((algo.scope, algo.client_id), algo) for algo in cover_algos)
                checkpoint = replace(
                    checkpoint,
                    trades=tuple(native_trades[key] for key in sorted(native_trades)),
                    algos=tuple(
                        native_algos[key]
                        for key in sorted(
                            native_algos,
                            key=lambda value: (value[0].segment.value, value[1]),
                        )
                    ),
                )
            if not {row.trade_id for row in trades} <= {row.trade_id for row in checkpoint.trades}:
                raise NativeReconHeldError("RECON_TRADE_HISTORY_CHANGED")
            covered_clients = {
                client for trade in checkpoint.trades for client in trade.entry_client_ids
            }
            if any(
                order.cumulative_quantity > 0
                and order.client_id not in covered_clients
                and order.client_id not in system_clients
                for order in inventory.orders
            ):
                raise NativeReconHeldError("RECON_FILLED_TRADE_HISTORY_REQUIRED")
            by_trade = {row.trade_id: row for row in checkpoint.trades}
            for row in trades:
                actual = by_trade[row.trade_id]
                if (
                    row.opened_qty != actual.filled_quantity
                    or row.closed_qty != actual.reduced_quantity
                ):
                    raise NativeReconHeldError("RECON_TRADE_QUANTITIES_CHANGED")
            # A derived financial mirror is not an exchange-reported zero.
            # Keep its key under reconciliation, but never mint VenuePosition
            # or exchange update-time evidence from that declared projection.
            absent_keys = frozenset(
                InstrumentKey(row.venue, row.symbol)
                for row in ownership.positions
                if row.venue_id is self._venue
                and any(
                    observed.absence is not None and observed.row == row
                    for observed in ownership.position_history
                )
            )
            if absent_keys and (
                retained_checkpoint is None
                or any(position.key in absent_keys for position in checkpoint.positions)
                or not absent_keys <= checkpoint.tracked_keys
            ):
                raise NativeReconHeldError("RECON_DERIVED_ABSENCE_CHECKPOINT_REQUIRED")
            positions = tuple(
                VenuePosition(
                    scope=VenueScope(book=row.book, venue_id=row.venue_id, segment=row.venue),
                    key=InstrumentKey(row.venue, row.symbol),
                    family=row.family,
                    signed_quantity=row.signed_qty,
                    qty_unit=QuantityUnit(row.qty_unit),
                    entry_price=row.entry_price,
                    mark_price=row.mark_price,
                    liquidation_price=row.liquidation_price,
                    leverage=_native_leverage(row.leverage),
                    margin_type=MarginType(row.margin_type),
                    margin_asset=row.margin_asset,
                    unrealized_pnl=row.unrealized_pnl,
                    update_time_ms=row.update_time_ms,
                )
                for row in ownership.positions
                if row.venue_id is self._venue
                and InstrumentKey(row.venue, row.symbol) not in absent_keys
            )
            bindings = frozenset(
                ClientBinding(order.scope, order.key, order.client_id) for order in inventory.orders
            )
            local = replace(
                checkpoint,
                orders=inventory.orders,
                positions=positions,
                journal_clients=bindings,
                tracked_keys=frozenset(
                    {row.key for row in inventory.orders}
                    | {row.key for row in positions}
                    | absent_keys
                ),
            )
            if owned:
                self._physical_local = _NativeLocalResult(
                    self,
                    root,
                    self._repository._digest,
                    inventory,
                    retained_checkpoint,
                    covers,
                    local,
                    algo_pending,
                    close_pending,
                )
            return local

    def capture_pass(
        self,
        observed_local: ReconLocalState,
        judged_local: ReconLocalState,
        read: ReadSet,
        verdicts: ReconVerdicts,
        targets: frozenset[InstrumentKey],
    ) -> None:
        """Retain the original actual pass before its agreeing-read deque advances."""
        self._check()
        recon, observation, task = self._recon, self._local_observation, asyncio.current_task()
        if (
            observation is not None
            and self._account is not None
            and (
                self._account._held.get((self._book, self._venue)) is not observation.account
                or self._account._last.get(self._book) is not observation.retained_account
            )
        ):
            raise NativeReconHeldError("RECON_CAPTURED_ACCOUNT_PREDECESSOR_CHANGED")
        if (
            recon is None
            or observation is None
            or task is None
            or observation.task is not task
            or observation.physical.source is not self
            or observation.physical.local is not observed_local
            or recon._pass_task is not task
            or recon._pass_capture is not self
            or recon._position_receipt_read is not read
            or recon._fill_receipt_read is not read
            or self._captured_pass is not None
            or self._account is None
            or type(targets) is not frozenset
        ):
            raise NativeReconHeldError("RECON_ACTUAL_CAPTURED_PASS_REQUIRED")
        frame = self._financial_frame(
            observation.physical.root, observation.physical.financial_sha256
        )
        clock_cut = self._captured_clock_cut
        if (
            clock_cut is None
            or clock_cut.source is not self
            or clock_cut.task is not task
            or clock_cut.utc_ns != read.as_of_utc_ns
            or recon._corrected is not self
        ):
            raise NativeReconHeldError("RECON_ACTUAL_NATIVE_CLOCK_CUT_REQUIRED")
        coverage = (
            ("FULL",)
            if read.full
            else tuple(sorted(f"{key.segment.value}:{key.symbol}" for key in targets))
        )
        scoped = observed_local if read.full else _scoped_local(observed_local, targets)
        base = replace(
            scoped, previous_reads=recon._ordered_history(coverage, read.started_mono_ns)
        )
        state, compared = recon._judge(base, read, full=read.full)
        if state != judged_local or compared != verdicts:
            raise NativeReconHeldError("RECON_ORIGINAL_PASS_COMPARISON_CHANGED")
        algo_evidence: list[
            tuple[AlgoRecord, AlgoRecord, AlgoEvidence, tuple[AlgoEffect, ...]]
        ] = []
        system_contexts: list[_NativeSystemQueryContext] = []
        orders = self._query_orders(
            state,
            read,
            compared,
            observation.physical,
            algo_evidence=algo_evidence,
            system_contexts=system_contexts,
        )
        if tuple(item[1] for item in algo_evidence) != verdicts.algo_updates:
            raise NativeReconHeldError("RECON_ORIGINAL_ALGO_COMPARISON_CHANGED")
        fill_receipts: list[_NativeFillReceipt] = []
        receptions: list[NativeQueryFillReception] = []
        for reader, result, opaque in recon.fill_receipts(read):
            if (
                type(opaque) is not _NativeFillReceipt
                or opaque.source is not self
                or opaque.task is not task
                or opaque.reader is not reader
                or opaque.result is not result
            ):
                raise NativeReconHeldError("RECON_NATIVE_FILL_RECEPTION_CHANGED")
            fill_receipts.append(opaque)
            if result.outcome.data_trustworthy and result.snapshot is not None:
                reception = opaque.reception
                if (
                    type(reception) is not NativeQueryFillReception
                    or reception.fills is not result.snapshot
                    or reception.received_mono_ns != opaque.received_mono_ns
                    or reception.scope != reader.scope
                    or reception.boot_id != self._boot_id
                ):
                    raise NativeReconHeldError("RECON_NATIVE_FILL_RECEPTION_CHANGED")
                receptions.append(reception)
        guards = self._guard_work()
        guard_binding = self._guard_binding
        if guard_binding is None:
            raise NativeReconHeldError("RECON_ACTUAL_GUARD_CENSUS_UNAVAILABLE")
        projection = None
        if read.full:
            projection = self._prepare_native_projection(read, state, compared)
        parent_refs = tuple(algo_evidence)
        child_chains = self._capture_native_algo_children(parent_refs, read, task)
        absences = self._capture_native_position_absences(
            observation, read, clock_cut, projection, guards, task
        )
        closes = self._capture_native_close_contexts(
            observation,
            read,
            clock_cut,
            projection,
            guards,
            task,
            system_contexts=tuple(system_contexts),
            receptions=tuple(receptions),
        )
        self._captured_pass = _NativeCapturedPass(
            self,
            observation,
            state,
            read,
            verdicts,
            targets,
            observation.account,
            observation.retained_account,
            guard_binding,
            guards,
            tuple(fill_receipts),
            tuple(receptions),
            orders,
            self._desk_images(),
            clock_cut,
            frame.market,
            projection,
            parent_refs,
            child_chains,
            absences,
            closes,
            tuple(system_contexts),
        )
        self._validate_native_system_query_captures(self._captured_pass)

    def _capture_native_close_contexts(  # noqa: C901, PLR0912, PLR0913 -- Preserve original nil-fill path beside actual current SYSTEM reception inputs.
        self,
        observation: _NativeLocalObservation,
        read: ReadSet,
        clock_cut: _NativeClockCut,
        projection: _NativeProjectionCapture | None,
        guards: tuple[tuple[VenueScope, GuardWorkSnapshot], ...],
        task: asyncio.Task[object],
        *,
        system_contexts: tuple[_NativeSystemQueryContext, ...] = (),
        receptions: tuple[NativeQueryFillReception, ...] = (),
    ) -> tuple[_NativeCloseContext, ...]:
        if not read.full:
            return ()
        if (
            projection is None
            or task is not asyncio.current_task()
            or observation.task is not task
            or observation.physical.source is not self
            or clock_cut.source is not self
            or clock_cut.task is not task
            or clock_cut.utc_ns != read.as_of_utc_ns
            or read.boot_id != self._boot_id
        ):
            raise NativeReconHeldError("RECON_CLOSE_ACTUAL_PASS_REQUIRED")
        issued: list[_NativeCloseContext] = []
        for scope, desk in self._owned_desks:
            packet = read.segment(scope)
            if (
                packet is None
                or packet.positions is None
                or packet.positions.result.snapshot is None
            ):
                continue
            for cover in desk.covers():
                trade = cover.trade
                # This first producer supports the original closable states.
                # PENDING_ENTRY needs its genuine terminal PRIMARY QUERY and
                # new fills need their original financial publisher, not aliases.
                if trade.state not in {TradeState.CLOSING, TradeState.UNKNOWN}:
                    continue
                if trade.open_quantity > 0 and not any(
                    context.cover is cover
                    and context.desk is desk
                    and context.step[1].cumulative_quantity > context.step[0].cumulative_quantity
                    for context in system_contexts
                ):
                    continue  # Preserve the original non-SYSTEM path and prior-FULL hold.
                system_fills = (
                    self._capture_native_system_trade_fills(
                        observation, read, desk, cover, task, system_contexts, receptions
                    )
                    if trade.open_quantity > 0
                    else ()
                )
                historical_fills = (
                    self._capture_native_historical_system_trade_fills(
                        observation, read, desk, cover, task, system_contexts, receptions
                    )
                    if system_fills
                    else ()
                )
                if trade.open_quantity > 0 and not system_fills:
                    continue  # Prior-FULL or unsupported reductions remain honest debt.
                positions = tuple(
                    row for row in packet.positions.result.snapshot if row.key == trade.key
                )
                if len(positions) != 1 or positions[0].signed_quantity != 0:
                    continue  # Missing/ambiguous positions never become zero.
                if (
                    positions[0].scope != scope
                    or positions[0].family is not trade.family
                    or not packet.positions.complete
                    or not packet.positions.result.outcome.data_trustworthy
                    or packet.orders is None
                    or packet.algos is None
                    or packet.fills is None
                    or any(
                        not row.complete
                        or not row.result.outcome.data_trustworthy
                        or row.result.snapshot is None
                        for row in (packet.orders, packet.algos, packet.fills)
                    )
                    or any(
                        work.queued or work.active or work.uncertain or work.faulted
                        for _, work in guards
                    )
                ):
                    raise NativeReconHeldError("RECON_CLOSE_ORIGINAL_COMPLETE_READ_REQUIRED")
                orders, algos, fills = (
                    packet.orders.result.snapshot,
                    packet.algos.result.snapshot,
                    packet.fills.result.snapshot,
                )
                if orders is None or algos is None or fills is None:
                    raise NativeReconHeldError("RECON_CLOSE_ORIGINAL_COMPLETE_READ_REQUIRED")
                selected_orders = tuple(row for row in orders if row.key == trade.key)
                selected_algos = tuple(row for row in algos if row.key == trade.key)
                if selected_orders or selected_algos:
                    raise NativeReconHeldError("RECON_CLOSE_WORKING_OBLIGATION_OPEN")
                if not system_fills and any(row.key == trade.key for row in fills):
                    raise NativeReconHeldError("RECON_CLOSE_NATIVE_FILL_PRODUCER_REQUIRED")
                combined_inputs: tuple[
                    _NativeSystemTradeFill | _NativeHistoricalSystemTradeFill, ...
                ] = (*system_fills, *historical_fills)
                combined_fills = (
                    tuple(row for row in fills if any(row is item.fill for item in combined_inputs))
                    if historical_fills
                    else tuple(item.fill for item in system_fills)
                )
                self._check_desk(bound=True, desk=desk)
                evidence = TradeReconcileEvidence(
                    ProtectionEvidence(
                        ReadObservation(
                            scope,
                            trade.key,
                            trade.family,
                            trade.entry_client_id,
                            packet.positions.received_mono_ns,
                            VenueResult(
                                packet.positions.result.outcome,
                                positions[0],
                                native_code=packet.positions.result.native_code,
                            ),
                        ),
                        ReadObservation(
                            scope,
                            trade.key,
                            trade.family,
                            trade.entry_client_id,
                            packet.orders.received_mono_ns,
                            VenueResult(
                                packet.orders.result.outcome,
                                selected_orders,
                                native_code=packet.orders.result.native_code,
                            ),
                        ),
                        ReadObservation(
                            scope,
                            trade.key,
                            trade.family,
                            trade.entry_client_id,
                            packet.algos.received_mono_ns,
                            VenueResult(
                                packet.algos.result.outcome,
                                selected_algos,
                                native_code=packet.algos.result.native_code,
                            ),
                        ),
                        Decimal(0)
                        if system_fills
                        else (trade.open_quantity if cover.long else -trade.open_quantity),
                        read.started_mono_ns,
                        read.observed_mono_ns,
                    ),
                    None,
                    None,
                )
                context = _NativeCloseContext(
                    self,
                    task,
                    observation,
                    read,
                    clock_cut,
                    projection,
                    desk,
                    cover,
                    packet.positions,
                    positions[0],
                    evidence,
                    None
                    if not system_fills
                    else TradeFillEvidence(
                        combined_fills,
                        min(item.reception.received_mono_ns for item in combined_inputs),
                    ),
                    system_fills,
                    historical_fills,
                )
                self._issued_close_contexts.add(context)
                issued.append(context)
        return tuple(issued)

    def _capture_native_system_trade_fills(  # noqa: C901, PLR0912 -- Actual selected SYSTEM step, original reception and native beforeimage remain one issued capture.
        self,
        observation: _NativeLocalObservation,
        read: ReadSet,
        desk: ProtectionDesk,
        cover: Cover,
        task: asyncio.Task[object],
        contexts: tuple[_NativeSystemQueryContext, ...],
        receptions: tuple[NativeQueryFillReception, ...],
    ) -> tuple[_NativeSystemTradeFill, ...]:
        physical, trade = observation.physical, cover.trade
        packet = read.segment(trade.scope)
        if (
            observation.task is not task
            or physical.source is not self
            or task is not asyncio.current_task()
            or packet is None
            or packet.fills is None
            or not packet.fills.complete
            or not packet.fills.result.outcome.data_trustworthy
            or packet.fills.result.snapshot is None
        ):
            raise NativeReconHeldError("RECON_FILL_CLOSE_ACTUAL_CAPTURE_REQUIRED")
        known = {
            (row.venue, row.symbol, row.order_id, row.trade_id) for row in physical.inventory.fills
        }
        before_rows = {row.client_id: row for row in physical.inventory.ownership.orders}
        sequences = dict(physical.inventory.ownership.order_sequences)
        economic = dict(physical.inventory.ownership.order_economic_sequences)
        issued: list[_NativeSystemTradeFill] = []
        selected: set[tuple[object, ...]] = set()
        for context in contexts:
            if context.cover is not cover or context.desk is not desk:
                continue
            context.adapter.validate(context, context.record, context.step)
            before, after, _evidence = context.step
            if after.cumulative_quantity <= before.cumulative_quantity:
                continue
            record = context.record
            client_id = record.client_id
            if client_id is None:
                raise NativeReconHeldError("RECON_FILL_CLOSE_ORIGINAL_PREDECESSOR_REQUIRED")
            prior = before_rows.get(client_id)
            sequence, anchor = sequences.get(client_id), economic.get(client_id)
            if prior is None or type(sequence) is not int or type(anchor) is not int:
                raise NativeReconHeldError("RECON_FILL_CLOSE_ORIGINAL_PREDECESSOR_REQUIRED")
            for fill in packet.fills.result.snapshot:
                identity = fill.key.segment, fill.key.symbol, fill.order_id, fill.trade_id
                if fill.client_id != record.client_id or identity in known:
                    continue
                if (
                    fill.scope != trade.scope
                    or fill.key != trade.key
                    or fill.order_id != after.order_id
                    or fill.side is trade.entry_side
                    or fill.ownership is not Ownership.OWN
                    or identity in selected
                    or (fill.order_id, fill.trade_id) in trade.fill_ids
                ):
                    raise NativeReconHeldError("RECON_FILL_CLOSE_ORIGINAL_FILL_CHANGED")
                original = tuple(
                    reception
                    for reception in receptions
                    if reception.scope == fill.scope
                    and reception.boot_id == self._boot_id
                    and fill in reception.fills
                )
                if not original:
                    raise NativeReconHeldError("RECON_FILL_CLOSE_ORIGINAL_RECEPTION_REQUIRED")
                reception = min(original, key=lambda item: item.received_mono_ns)
                issued.append(
                    _NativeSystemTradeFill(
                        self, task, context, fill, reception, prior, sequence, anchor
                    )
                )
                selected.add(identity)
        for fill in packet.fills.result.snapshot:
            identity = fill.key.segment, fill.key.symbol, fill.order_id, fill.trade_id
            if fill.key == trade.key and identity not in known and identity not in selected:
                other = tuple(
                    context
                    for context in contexts
                    if context.cover is not cover
                    and context.record.scope == fill.scope
                    and context.record.client_id == fill.client_id
                    and context.step[1].order_id == fill.order_id
                    and context.step[1].cumulative_quantity > context.step[0].cumulative_quantity
                )
                if len(other) != 1:
                    raise NativeReconHeldError("RECON_FILL_CLOSE_UNCOVERED_FILL")
                other[0].adapter.validate(other[0], other[0].record, other[0].step)
        return tuple(issued)

    def _capture_native_historical_system_trade_fills(
        self,
        observation: _NativeLocalObservation,
        read: ReadSet,
        desk: ProtectionDesk,
        cover: Cover,
        task: asyncio.Task[object],
        contexts: tuple[_NativeSystemQueryContext, ...],
        receptions: tuple[NativeQueryFillReception, ...],
    ) -> tuple[_NativeHistoricalSystemTradeFill, ...]:
        _check_native_historical_system_fill_definitions()
        physical, trade = observation.physical, cover.trade
        packet = read.segment(trade.scope)
        if (
            observation.task is not task
            or physical.source is not self
            or task is not asyncio.current_task()
            or read.boot_id != self._boot_id
            or packet is None
            or packet.fills is None
            or not packet.fills.complete
            or not packet.fills.result.outcome.data_trustworthy
            or packet.fills.result.snapshot is None
        ):
            raise NativeReconHeldError("RECON_HISTORY_CLOSE_ACTUAL_CAPTURE_REQUIRED")
        inventory = physical.inventory
        selected = tuple(
            context
            for context in contexts
            if context.cover is cover
            and context.desk is desk
            and context.step[1].cumulative_quantity > context.step[0].cumulative_quantity
        )
        issued: list[_NativeHistoricalSystemTradeFill] = []
        seen: set[tuple[str, str]] = set()
        for fill in packet.fills.result.snapshot:
            if fill.key != trade.key or (fill.order_id, fill.trade_id) in trade.fill_ids:
                continue
            rows = tuple(
                row
                for row in inventory.fills
                if (row.venue_id, row.venue, row.symbol, row.order_id, row.trade_id)
                == (
                    fill.scope.venue_id,
                    fill.key.segment,
                    fill.key.symbol,
                    fill.order_id,
                    fill.trade_id,
                )
            )
            if not rows:
                continue  # Fresh fills remain owned by the original current-FULL producer.
            candidates = tuple(
                context for context in selected if context.record.client_id == fill.client_id
            )
            if not candidates:
                continue  # A different trade's physical fill cannot be borrowed by this Cover.
            if len(rows) != 1 or len(candidates) != 1:
                raise NativeReconHeldError("RECON_HISTORY_CLOSE_AMBIGUOUS_ORIGINAL_FILL")
            context, row = candidates[0], rows[0]
            context.adapter.validate(context, context.record, context.step)
            record = context.record
            causes = tuple(
                cause
                for cause in inventory.system_query_history
                if cause.client_id == fill.client_id
                and cause.after.order_id == fill.order_id
                and cause.after.cum_qty <= context.step[0].cumulative_quantity
                and cause.before.cum_qty < cause.after.cum_qty
            )
            # The exact row's audit interval is resolved in the SAME actual
            # Writer before any effect. Here only original retained references
            # and the current selected query may nominate possible causes.
            if (
                not causes
                or fill.scope != trade.scope
                or record.family is not trade.family
                or fill.ownership is not Ownership.OWN
                or fill.side is trade.entry_side
                or (fill.order_id, fill.trade_id) in seen
                or row.book is not self._book
                or row.trade_ref != trade.trade_id
                or row.client_id != record.client_id
                or row.side != fill.side.value
                or row.qty != fill.quantity
                or row.price != fill.price
                or row.commission != fill.commission
                or row.commission_asset != fill.commission_asset
                or row.realized_pnl != fill.realized_pnl
                or row.event_time_ms != fill.event_time_ms
            ):
                raise NativeReconHeldError("RECON_HISTORY_CLOSE_ORIGINAL_FILL_CHANGED")
            original = tuple(
                reception
                for reception in receptions
                if reception.scope == fill.scope
                and reception.boot_id == self._boot_id
                and any(actual is fill for actual in reception.fills)
            )
            if not original:
                raise NativeReconHeldError("RECON_HISTORY_CLOSE_CURRENT_RECEPTION_REQUIRED")
            # Retain every possible original cause. Only the real FILL audit
            # sequence in the SAME Writer can select its unique interval.
            issued.append(
                _NativeHistoricalSystemTradeFill(
                    self,
                    task,
                    context,
                    fill,
                    min(original, key=lambda item: item.received_mono_ns),
                    row,
                    causes,
                )
            )
            seen.add((fill.order_id, fill.trade_id))
        return tuple(issued)

    def _validate_native_historical_system_trade_fills(
        self, context: _NativeCloseContext, captured: _NativeCapturedPass
    ) -> None:
        _check_native_historical_system_fill_definitions()
        packet = captured.read.segment(context.cover.trade.scope)
        all_fills: tuple[_NativeSystemTradeFill | _NativeHistoricalSystemTradeFill, ...] = (
            *context.system_fills,
            *context.historical_fills,
        )
        if (
            context.fills is None
            or not context.system_fills
            or not context.historical_fills
            or packet is None
            or packet.fills is None
            or packet.fills.result.snapshot is None
            or context.fills.fills
            != tuple(
                fill
                for fill in packet.fills.result.snapshot
                if any(fill is item.fill for item in all_fills)
            )
            or len(context.fills.fills) != len(all_fills)
            or len({(item.fill.order_id, item.fill.trade_id) for item in all_fills})
            != len(all_fills)
            or context.fills.observed_mono_ns
            != min(item.reception.received_mono_ns for item in all_fills)
        ):
            raise NativeReconHeldError("RECON_HISTORY_CLOSE_CAPTURE_CHANGED")
        inventory = captured.observation.physical.inventory
        for item in context.historical_fills:
            if (
                type(item) is not _NativeHistoricalSystemTradeFill
                or item.source is not self
                or item.task is not captured.observation.task
                or not any(actual is item.system_context for actual in captured.system_queries)
                or item.system_context.cover is not context.cover
                or item.system_context.desk is not context.desk
                or not any(actual is item.row for actual in inventory.fills)
                or not item.histories
                or any(
                    not any(actual is cause for actual in inventory.system_query_history)
                    for cause in item.histories
                )
                or not any(actual is item.reception for actual in captured.receptions)
                or not any(actual is item.fill for actual in item.reception.fills)
                or item.reception.boot_id != self._boot_id
                or item.row.trade_ref != context.cover.trade.trade_id
                or (item.fill.order_id, item.fill.trade_id) in context.cover.trade.fill_ids
            ):
                raise NativeReconHeldError("RECON_HISTORY_CLOSE_CAPTURE_CHANGED")

    def _validate_native_system_trade_fills(
        self, context: _NativeCloseContext, captured: _NativeCapturedPass
    ) -> None:
        if context.fills is None:
            if context.system_fills or context.historical_fills:
                raise NativeReconHeldError("RECON_FILL_CLOSE_CAPTURE_CHANGED")
            return
        if context.historical_fills:
            self._validate_native_historical_system_trade_fills(context, captured)
        elif (
            not context.system_fills
            or context.fills.fills != tuple(item.fill for item in context.system_fills)
            or context.fills.observed_mono_ns
            != min(item.reception.received_mono_ns for item in context.system_fills)
        ):
            raise NativeReconHeldError("RECON_FILL_CLOSE_CAPTURE_CHANGED")
        physical = captured.observation.physical
        for item in context.system_fills:
            if (
                item.source is not self
                or item.task is not captured.observation.task
                or not any(actual is item.system_context for actual in captured.system_queries)
                or item.system_context.cover is not context.cover
                or item.system_context.desk is not context.desk
                or not any(original is item.reception for original in captured.receptions)
                or item.fill not in item.reception.fills
                or item.fill.client_id is None
                or not any(row is item.before_row for row in physical.inventory.ownership.orders)
                or dict(physical.inventory.ownership.order_sequences).get(item.fill.client_id)
                != item.before_sequence
                or dict(physical.inventory.ownership.order_economic_sequences).get(
                    item.fill.client_id
                )
                != item.before_economic_sequence
            ):
                raise NativeReconHeldError("RECON_FILL_CLOSE_CAPTURE_CHANGED")

    def _validate_native_close_captures(self, captured: _NativeCapturedPass) -> None:
        seen: set[tuple[VenueScope, str]] = set()
        for context in captured.closes:
            identity = context.cover.trade.scope, context.cover.trade.trade_id
            packet = captured.read.segment(context.cover.trade.scope)
            if (
                type(context) is not _NativeCloseContext
                or context not in self._issued_close_contexts
                or context.source is not self
                or context.task is not captured.observation.task
                or context.observation is not captured.observation
                or context.read is not captured.read
                or context.clock_cut is not captured.clock_cut
                or context.projection is not captured.projection
                or self._desks.get(identity[0]) is not context.desk
                or context.desk._covers.get(identity[1]) is not context.cover
                or identity in seen
                or packet is None
                or packet.positions is not context.position_packet
                or context.position_packet.result.snapshot is None
                or sum(row is context.position for row in context.position_packet.result.snapshot)
                != 1
                or context.position.signed_quantity != 0
            ):
                raise NativeReconHeldError("RECON_CLOSE_ACTUAL_CAPTURE_CHANGED")
            seen.add(identity)
            self._validate_native_system_trade_fills(context, captured)

    def _validate_native_close_context(
        self,
        desk: ProtectionDesk,
        parent: _NativeReconHeldCover,
        context: object,
        fills: TradeFillEvidence | None,
        evidence: TradeReconcileEvidence,
    ) -> None:
        lease = self._physical_pass
        if (
            lease is None
            or type(context) is not _NativeCloseContext
            or asyncio.current_task() is not self._algo_completion
            or parent.task is not self._algo_completion
            or parent.owner is not self
            or parent.desk is not desk
            or parent.cover is not context.cover
            or context.desk is not desk
            or fills is not context.fills
            or evidence is not context.evidence
            or not any(actual is context for actual in lease.captured.closes)
        ):
            raise NativeReconHeldError("RECON_CLOSE_ORIGINAL_CONTEXT_REQUIRED")
        self._check()
        self._check_recon()
        self._validate_native_close_captures(lease.captured)
        physical = lease.captured.observation.physical
        self._financial_frame(physical.root, physical.financial_sha256)
        if (
            self._captured_pass is not lease.captured
            or self._admission_closed
            or self._sample_now() >= lease.deadline_ns
            or self._desk_images() != lease.captured.desk_images
        ):
            raise NativeReconHeldError("RECON_CLOSE_PREPARATION_PREDECESSOR_CHANGED")

    def _validate_native_close_commit(
        self, desk: ProtectionDesk, prepared: _NativeReconClosePreparation, receipt: object
    ) -> None:
        lease = self._physical_pass
        if (
            lease is None
            or type(receipt) is not _NativeCommittedPass
            or receipt is not lease.receipt
            or receipt.physical is not lease
            or receipt.writer is not self._writer
            or lease.finalized is None
            or lease.finalized.committed is not receipt
            or asyncio.current_task() is not self._algo_completion
            or prepared.task is not self._algo_completion
            or prepared.owner is not self
            or prepared.desk is not desk
            or self._desks.get(prepared.cover.trade.scope) is not desk
            or desk._checkpoint_owner is not self
            or not any(context is prepared.context for context in lease.captured.closes)
            or not any(actual is prepared for actual in lease.closes)
            or len(lease.close_keys) != len(lease.closes)
            or len(lease.close_proofs) != len(lease.closes)
        ):
            raise NativeReconHeldError("RECON_CLOSE_ACTUAL_COMMIT_RECEIPT_REQUIRED")
        self._validate_native_close_captures(lease.captured)
        at = next(i for i, actual in enumerate(lease.closes) if actual is prepared)
        proof = lease.close_proofs[at]
        if prepared.fills is None:
            if type(proof.data) is not NativeTradeCloseData:
                raise NativeReconHeldError("RECON_CLOSE_ACTUAL_COMMIT_REFERENCES_CHANGED")
        else:
            context = prepared.context
            historical = type(context) is _NativeCloseContext and bool(context.historical_fills)
            expected = NativeTradeFillHistoryCloseData if historical else NativeTradeFillCloseData
            if type(proof.data) is not expected or proof.data.fills != prepared.fills:
                raise NativeReconHeldError("RECON_FILL_CLOSE_ACTUAL_COMMIT_REFERENCES_CHANGED")
        parent_key = None
        if type(prepared.parent) is not _NativeReconAbsencePreparation:
            indexes = tuple(i for i, actual in enumerate(lease.algos) if actual is prepared.parent)
            if len(indexes) != 1:
                raise NativeReconHeldError("RECON_CLOSE_ACTUAL_ALGO_PARENT_REQUIRED")
            parent_key = lease.algo_keys[indexes[0]]
        if (
            proof.data.parent_algo_key != parent_key
            or proof.data.source.book is not self._book
            or proof.data.source.venue_id is not self._venue
            or proof.key != lease.close_keys[at]
            or proof.marker_sequence != receipt.marker_sequence
            or proof.data.image.image != prepared.after_image
            or proof.data.previous.image != prepared.parent_after_image
            or proof.data.before != prepared.before
            or proof.data.after != prepared.after
            or proof.data.evidence != prepared.evidence
            or proof.data.effects != prepared.effects
            or proof.data.source.native_pass_sha256 != receipt.prepared._sha256
            or proof.data.source.financial_before_sha256 != receipt.before
            or proof.data.source.financial_after_sha256 != receipt.after
        ):
            raise NativeReconHeldError("RECON_CLOSE_ACTUAL_COMMIT_REFERENCES_CHANGED")
        self._validate_full_pass(lease, receipt.prepared)

    def _check_native_close_preparations(self, lease: _NativePhysicalPass) -> None:
        self._validate_native_close_captures(lease.captured)
        if len(lease.closes) != len(lease.captured.closes):
            raise NativeReconHeldError("RECON_CLOSE_COMPLETE_PREPARATION_REQUIRED")
        for prepared in lease.closes:
            identity = prepared.cover.trade.trade_id
            if (
                prepared.owner is not self
                or prepared.task is not self._algo_completion
                or prepared.desk._native_recon_closes.get(identity) is not prepared
                or prepared.desk._native_recon_prepared.get(identity) is not prepared.parent
                or prepared.desk._covers.get(identity) is not prepared.cover
                or prepared.desk._locks.get(identity) is not prepared.lock
                or not prepared.lock.locked()
                or _cover_bytes(prepared.cover) != prepared.before_image
                or _cover_bytes(prepared.staged) != prepared.after_image
                or not any(context is prepared.context for context in lease.captured.closes)
            ):
                raise NativeReconHeldError("RECON_CLOSE_PHYSICAL_HELD_CONTEXT_CHANGED")

    def _prepare_native_close_data(
        self, lease: _NativePhysicalPass, source: NativeTradeCloseSourceRead
    ) -> tuple[NativeTradeCloseData | _NativePreparedFillClose, ...]:
        """Validate the complete B draft batch before the first physical effect.

        Actual A keys do not exist until the original A append. Only that
        native primitive's returned key replaces the draft's DATA None later.
        """
        drafts: list[NativeTradeCloseData | _NativePreparedFillClose] = []
        self._validate_native_close_captures(lease.captured)
        for prepared in lease.closes:
            identity = prepared.cover.trade.trade_id
            if (
                prepared.owner is not self
                or prepared.task is not self._algo_completion
                or prepared.desk._native_recon_closes.get(identity) is not prepared
                or prepared.desk._native_recon_prepared.get(identity) is not prepared.parent
                or prepared.desk._covers.get(identity) is not prepared.cover
                or prepared.desk._locks.get(identity) is not prepared.lock
                or not prepared.lock.locked()
                or _cover_bytes(prepared.cover) != prepared.before_image
                or _cover_bytes(prepared.staged) != prepared.after_image
            ):
                raise NativeReconHeldError("RECON_CLOSE_PHYSICAL_HELD_CONTEXT_CHANGED")
            originals = tuple(
                snapshot
                for snapshot in lease.captured.observation.physical.covers
                if snapshot.trade_id == prepared.cover.trade.trade_id
            )
            if len(originals) != 1 or originals[0].image != prepared.before_image:
                raise NativeReconHeldError("RECON_CLOSE_NATIVE_PREDECESSOR_REQUIRED")
            previous = originals[0]
            if type(prepared.parent) is not _NativeReconAbsencePreparation:
                previous = replace(
                    previous,
                    image=prepared.parent_after_image,
                    financial_sha256=source.financial_after_sha256,
                )
            image = NativeProtectionImage(
                self._book,
                self._venue,
                prepared.after.trade_id,
                prepared.cover.binding.intent_id,
                prepared.after.entry_client_ids,
                prepared.after.filled_quantity,
                prepared.after_image,
                self._boot_id,
            )
            if prepared.fills is not None:
                # All actual Source/read/Cover/Task inputs and the original
                # once-only supplier result are checked before financial writes.
                # Physical references cannot exist until the original OMS writes;
                # no placeholder sequence or fabricated B2 is created here.
                if (
                    prepared.after.open_quantity != 0
                    or prepared.after.state is not TradeState.CLOSED
                ):
                    raise NativeReconHeldError("RECON_FILL_CLOSE_ORIGINAL_ZERO_LEDGER_REQUIRED")
                drafts.append(_NativePreparedFillClose(previous, image, prepared, source))
                continue
            draft = NativeTradeCloseData(
                previous,
                image,
                prepared.before,
                prepared.after,
                prepared.evidence,
                prepared.effects,
                source,
                None,
            )
            _NATIVE_CLOSE_DATA_BYTES(draft)
            drafts.append(draft)
        return tuple(drafts)

    def _capture_native_position_absences(
        self,
        observation: _NativeLocalObservation,
        read: ReadSet,
        clock_cut: _NativeClockCut,
        projection: _NativeProjectionCapture | None,
        guards: tuple[tuple[VenueScope, GuardWorkSnapshot], ...],
        task: asyncio.Task[object],
    ) -> tuple[_NativePositionAbsence, ...]:
        """Retain actual full-read omissions only after native obligations close."""
        if not read.full:
            return ()
        recon = self._recon
        if (
            projection is None
            or task is not asyncio.current_task()
            or recon is None
            or recon._pass_task is not task
            or recon._position_receipt_read is not read
            or observation.task is not task
            or observation.physical.source is not self
            or clock_cut.task is not task
            or clock_cut.source is not self
            or clock_cut.utc_ns != read.as_of_utc_ns
            or read.boot_id != self._boot_id
        ):
            raise NativeReconHeldError("RECON_ABSENCE_ACTUAL_PASS_REQUIRED")
        expected_scopes = {reader.scope for _, reader, *_rest in self._read_graph}
        if not expected_scopes or {packet.scope for packet in read.segments} != expected_scopes:
            raise NativeReconHeldError("RECON_ABSENCE_COMPLETE_SCOPE_REQUIRED")
        reported = {(row.scope, row.key) for row in projection.positions}
        receipts: list[_NativePositionAbsence] = []
        for before in observation.physical.inventory.ownership.positions:
            if type(before) is not PositionRow:
                raise NativeReconHeldError("RECON_ABSENCE_NATIVE_POSITION_REQUIRED")
            if before.book is not self._book or before.venue_id is not self._venue:
                continue
            scope = VenueScope(book=before.book, venue_id=before.venue_id, segment=before.venue)
            key = InstrumentKey(before.venue, before.symbol)
            if (scope, key) in reported:
                continue
            packet = read.segment(scope)
            if (
                scope not in expected_scopes
                or packet is None
                or packet.positions is None
                or not packet.positions.complete
                or not packet.positions.result.outcome.data_trustworthy
                or packet.positions.result.snapshot is None
                or any(row.key == key for row in packet.positions.result.snapshot)
            ):
                raise NativeReconHeldError("RECON_ABSENCE_ORIGINAL_COMPLETE_READ_REQUIRED")
            self._closed_native_position_obligations(before, observation.physical, read, guards)
            previous = tuple(
                item.absence
                for item in observation.physical.inventory.ownership.position_history
                if item.row == before and item.absence is not None
            )
            if len(previous) > 1:
                raise NativeReconHeldError("RECON_ABSENCE_PRIOR_PROOF_AMBIGUOUS")
            if previous and previous[0].before.signed_qty != 0:
                raise NativeReconHeldError("RECON_ABSENCE_NATIVE_CLOSURE_PRODUCER_REQUIRED")
            receipt = _NativePositionAbsence(
                self,
                task,
                observation,
                read,
                clock_cut,
                projection,
                before,
                previous[0] if previous else None,
            )
            self._issued_position_absences.add(receipt)
            receipts.append(receipt)
        return tuple(receipts)

    def _closed_native_position_obligations(
        self,
        before: PositionRow,
        physical: _NativeLocalResult,
        read: ReadSet,
        guards: tuple[tuple[VenueScope, GuardWorkSnapshot], ...],
    ) -> None:
        """Accept a real empty census; nonzero closure awaits its actual producer.

        Legacy CLOSED flags and a Cover status do not replace the original
        native trade/SYSTEM closure supplier. No reduced==filled policy is added.
        """
        scope = VenueScope(book=before.book, venue_id=before.venue_id, segment=before.venue)
        key = InstrumentKey(before.venue, before.symbol)
        inventory, local = physical.inventory, physical.local
        packet = read.segment(scope)
        if before.signed_qty != 0:
            raise NativeReconHeldError("RECON_ABSENCE_NATIVE_CLOSURE_PRODUCER_REQUIRED")
        if (
            packet is None
            or packet.orders is None
            or not packet.orders.complete
            or not packet.orders.result.outcome.data_trustworthy
            or packet.orders.result.snapshot is None
            or any(order.key == key for order in packet.orders.result.snapshot)
            or packet.algos is None
            or not packet.algos.complete
            or not packet.algos.result.outcome.data_trustworthy
            or packet.algos.result.snapshot is None
            or any(algo.key == key for algo in packet.algos.result.snapshot)
            or packet.fills is None
            or not packet.fills.complete
            or not packet.fills.result.outcome.data_trustworthy
            or packet.fills.result.snapshot is None
            or any(
                work.queued or work.active or work.uncertain or work.faulted for _, work in guards
            )
            or any(
                row.venue is before.venue and row.symbol == before.symbol
                for row in inventory.guard_jobs
            )
            or any(
                quarantine.binding.scope == scope
                and quarantine.binding.key == key
                and quarantine.entry_hold
                for quarantine in local.quarantines
            )
        ):
            raise NativeReconHeldError("RECON_ABSENCE_UNRESOLVED_WORK")
        orders = tuple(row for row in inventory.orders if row.scope == scope and row.key == key)
        terminal = {OrderState.FILLED, OrderState.CANCELED, OrderState.REJECTED, OrderState.EXPIRED}
        if any(row.state not in terminal or row.pending_op is not PendingOp.NONE for row in orders):
            raise NativeReconHeldError("RECON_ABSENCE_ORDER_OBLIGATION_OPEN")
        clients = {row.client_id for row in orders}
        if any(
            row.venue is before.venue
            and row.symbol == before.symbol
            and row.client_id not in clients
            for row in inventory.ownership.dispatches
        ):
            raise NativeReconHeldError("RECON_ABSENCE_DISPATCH_OBLIGATION_UNKNOWN")
        if (
            any(trade.scope == scope and trade.key == key for trade in local.trades)
            or any(
                row.venue is before.venue and row.symbol == before.symbol
                for row in inventory.ownership.trades
            )
            or any(
                row.venue is before.venue and row.symbol == before.symbol
                for row in inventory.ownership.trade_legs
            )
        ):
            raise NativeReconHeldError("RECON_ABSENCE_NATIVE_CLOSURE_PRODUCER_REQUIRED")
        if (
            any(order.cumulative_quantity != 0 for order in orders)
            or any(
                row.venue is before.venue and row.symbol == before.symbol for row in inventory.fills
            )
            or any(fill.key == key for fill in packet.fills.result.snapshot)
        ):
            raise NativeReconHeldError("RECON_ABSENCE_FILL_OBLIGATION_OPEN")
        for pending in physical.algo_pending:
            if any(
                step[0].scope == scope and step[0].key == key and step[3]
                for step in pending.checkpoint.effect_steps
            ):
                raise NativeReconHeldError("RECON_ABSENCE_EXTERNAL_EFFECT_UNRESOLVED")
        desk = self._desks.get(scope)
        if desk is None:
            raise NativeReconHeldError("RECON_ABSENCE_ACTUAL_DESK_REQUIRED")
        if any(cover.trade.key == key for cover in desk.covers()):
            raise NativeReconHeldError("RECON_ABSENCE_NATIVE_CLOSURE_PRODUCER_REQUIRED")

    def _validate_native_position_absences(self, captured: _NativeCapturedPass) -> None:
        """The same actual pass references remain necessary before physical effects."""
        projection = captured.projection
        expected = {
            (row.venue, row.symbol)
            for row in captured.observation.physical.inventory.ownership.positions
            if row.book is self._book
            and row.venue_id is self._venue
            and projection is not None
            and not any(
                position.key == InstrumentKey(row.venue, row.symbol)
                for position in projection.positions
            )
        }
        if expected != {(item.before.venue, item.before.symbol) for item in captured.absences}:
            raise NativeReconHeldError("RECON_ABSENCE_COMPLETE_CAPTURE_REQUIRED")
        for item in captured.absences:
            if (
                type(item) is not _NativePositionAbsence
                or item not in self._issued_position_absences
                or item.source is not self
                or item.task is not captured.observation.task
                or item.observation is not captured.observation
                or item.read is not captured.read
                or item.clock_cut is not captured.clock_cut
                or item.projection is not projection
                or item.before not in captured.observation.physical.inventory.ownership.positions
            ):
                raise NativeReconHeldError("RECON_ABSENCE_ACTUAL_CAPTURE_CHANGED")
            self._closed_native_position_obligations(
                item.before, captured.observation.physical, captured.read, captured.guards
            )
            key = InstrumentKey(item.before.venue, item.before.symbol)
            for step in (
                *captured.algos,
                *(chain.child.selected for chain in captured.chains),
            ):
                if step[0].key == key and step[0].scope.book is self._book and step[3]:
                    raise NativeReconHeldError("RECON_ABSENCE_NEW_EXTERNAL_EFFECT_UNRESOLVED")

    def _capture_native_algo_children(  # noqa: C901, PLR0912 -- One original pass owns scope, exact native packet/row selection and one engine step.
        self,
        parents: tuple[tuple[AlgoRecord, AlgoRecord, AlgoEvidence, tuple[AlgoEffect, ...]], ...],
        read: ReadSet,
        task: asyncio.Task[object],
    ) -> tuple[_NativeCapturedAlgoChain, ...]:
        if (
            not native_method_matches(
                self._capture_native_algo_children, self, _NATIVE_CHILD_CAPTURE
            )
            or task is not asyncio.current_task()
            or self._recon is None
            or self._recon._pass_task is not task
            or self._recon._position_receipt_read is not read
            or self._recon._fill_receipt_read is not read
            or read.boot_id != self._boot_id
            or (read.book, read.venue_id) != (self._book, self._venue)
        ):
            raise NativeReconHeldError("RECON_ORIGINAL_CHILD_CAPTURE_REQUIRED")
        chains: list[_NativeCapturedAlgoChain] = []
        for parent in parents:
            after = parent[1]
            if after.state is not AlgoState.TRIGGERED or after.child_order_id is None:
                continue
            segments = tuple(packet for packet in read.segments if packet.scope == after.scope)
            if len(segments) != 1:
                raise NativeReconHeldError("RECON_CHILD_ORIGINAL_SEGMENT_REQUIRED")
            segment = segments[0]
            found: list[tuple[str, CapturedRead[tuple[VenueOrder, ...]], VenueOrder]] = []
            for kind, packet in (("orders", segment.orders), ("all_orders", segment.all_orders)):
                if (
                    packet is None
                    or not packet.complete
                    or not packet.result.outcome.data_trustworthy
                ):
                    continue
                rows = packet.result.snapshot
                if rows is None:
                    continue
                if type(rows) is not tuple or any(type(row) is not VenueOrder for row in rows):
                    raise NativeReconHeldError("RECON_CHILD_ORIGINAL_ROWS_REQUIRED")
                for row in rows:
                    if row.scope != after.scope:
                        raise NativeReconHeldError("RECON_CHILD_SCOPE_CHANGED")
                    if row.order_id != after.child_order_id:
                        continue
                    if (row.key, row.family) != (after.key, after.family):
                        raise NativeReconHeldError("RECON_CHILD_INSTRUMENT_CHANGED")
                    found.append((kind, packet, row))
            if len(found) != 1:
                continue  # Absent/duplicate/ambiguous is pending, never newest-row selection.
            kind, packet, row = found[0]
            evidence = AlgoEngineEvidence(
                EvidenceSource.QUERY,
                after.scope,
                after.key,
                after.family,
                after.client_id,
                packet.received_mono_ns,
                result=VenueResult(
                    packet.result.outcome, row, native_code=packet.result.native_code
                ),
            )
            final, effects = _NATIVE_CHILD_REDUCER(after, evidence)
            child = _NativeCapturedAlgoChild(
                self, task, read, packet, kind, row, parent, (after, final, evidence, effects)
            )
            self._issued_algo_children.add(child)
            chains.append(_NativeCapturedAlgoChain(parent, child))
        return tuple(chains)

    def _check_native_system_query(self) -> NativeSystemQuery | None:  # noqa: C901, PLR0912 -- Preserve original supplier checks beside the finite defining history census.
        """Authenticate original metadata before invoking any borrowed supplier."""
        native = self._native
        for history_original, code, namespace in _NATIVE_TRADE_FILL_HISTORY_ORIGINALS:
            current = (
                vars(NativeReconRepository).get(history_original.__name__)
                if history_original.__qualname__.startswith("NativeReconRepository.")
                else namespace.get(history_original.__name__)
            )
            if (
                current is not history_original
                or history_original.__code__ is not code
                or history_original.__globals__ is not namespace
            ):
                raise NativeReconHeldError("RECON_HISTORY_CLOSE_ORIGINAL_STORE_CHANGED")
            if history_original.__qualname__.startswith(
                "NativeReconRepository."
            ) and not native_method_matches(
                getattr(native, history_original.__name__), native, history_original
            ):
                raise NativeReconHeldError("RECON_HISTORY_CLOSE_ORIGINAL_STORE_CHANGED")
        _check_native_trade_fill_history_definitions()
        for store_original in _NATIVE_TRADE_FILL_CLOSE_ORIGINAL_METHODS:
            if vars(NativeReconRepository).get(
                store_original.__name__
            ) is not store_original or not native_method_matches(
                getattr(native, store_original.__name__), native, store_original
            ):
                raise NativeReconHeldError("RECON_FILL_CLOSE_ORIGINAL_STORE_CHANGED")
        if vars(NativeReconRepository).get(
            "_system_query_inventory_pending"
        ) is not _SYSTEM_QUERY_INVENTORY_ORIGINAL or not native_method_matches(
            native._system_query_inventory_pending,
            native,
            _SYSTEM_QUERY_INVENTORY_ORIGINAL,
        ):
            raise NativeReconHeldError("RECON_SYSTEM_ORIGINAL_INVENTORY_CHANGED")
        adapter = self._system_query
        if adapter is not None and type(adapter) is not NativeSystemQuery:
            raise NativeReconHeldError("RECON_SYSTEM_ACTUAL_ADAPTER_REQUIRED")
        for name, original in _NATIVE_SYSTEM_QUERY_ORIGINAL_METHODS:
            if vars(NativeSystemQuery).get(name) is not original:
                raise NativeReconHeldError("RECON_SYSTEM_ORIGINAL_ADAPTER_CHANGED")
            if adapter is not None and not native_method_matches(
                getattr(adapter, name), adapter, original
            ):
                raise NativeReconHeldError("RECON_SYSTEM_ORIGINAL_ADAPTER_CHANGED")
        descriptor = vars(NativeSystemQuery).get("snapshots")
        if (
            type(descriptor) is not property
            or descriptor.fget is not _NATIVE_SYSTEM_QUERY_SNAPSHOTS
        ):
            raise NativeReconHeldError("RECON_SYSTEM_ORIGINAL_ADAPTER_CHANGED")
        if adapter is None:
            if self._jobs is not None and self._execution is not None:
                raise NativeReconHeldError("RECON_SYSTEM_ACTUAL_ADAPTER_REQUIRED")
            return None
        if adapter._source is not self or adapter._execution is not self._execution:
            raise NativeReconHeldError("RECON_SYSTEM_ACTUAL_ADAPTER_REQUIRED")
        adapter._check()
        return adapter

    def _native_system_order_cover(
        self, record: DispatchRecord, order: OrderRecord
    ) -> tuple[ProtectionDesk, Cover]:
        """Match a genuine reducing snapshot to its actual original trade owner."""
        desk = self._desks.get(record.scope)
        if (
            desk is None
            or record.key.purpose is DispatchPurpose.PRIMARY
            or record.kind is not OrderKind.ORDER
            or record.origin.value != "SYSTEM"
            or not record.reduce_only
            or record.quantity is None
            or record.quantity <= 0
            or record.side not in {Side.BUY, Side.SELL}
            or record.trade_id is None
            or record.tx2_boot_id != self._boot_id
            or (record.scope.book, record.scope.venue_id) != (self._book, self._venue)
            or (order.scope, order.key, order.family, order.client_id, order.quantity)
            != (record.scope, record.instrument, record.family, record.client_id, record.quantity)
        ):
            raise NativeReconHeldError("RECON_SYSTEM_ORIGINAL_REDUCING_ORDER_REQUIRED")
        self._check_desk(bound=True, desk=desk)
        matches = tuple(cover for cover in desk.covers() if cover.trade.trade_id == record.trade_id)
        if len(matches) != 1:
            raise NativeReconHeldError("RECON_SYSTEM_UNIQUE_ORIGINAL_COVER_REQUIRED")
        cover = matches[0]
        trade = cover.trade
        if (
            (trade.scope, trade.key, trade.family)
            != (record.scope, record.instrument, record.family)
            or cover.binding.intent_id != record.key.intent_id
            or record.side is trade.entry_side
            or record.client_id in trade.entry_client_ids
        ):
            raise NativeReconHeldError("RECON_SYSTEM_ORIGINAL_TRADE_BINDING_CHANGED")
        return desk, cover

    def _validate_native_system_query_context(
        self,
        adapter: NativeSystemQuery,
        context: object,
        record: DispatchRecord,
        selected: tuple[OrderRecord, OrderRecord, OrderEvidence],
    ) -> None:
        """Validate issued capture or physical custody without a worker Task fiction."""
        self._check()
        self._check_recon()
        if (
            type(context) is not _NativeSystemQueryContext
            or context not in self._issued_system_queries
            or context.source is not self
            or context.adapter is not adapter
            or adapter is not self._system_query
            or record is not context.record
            or selected is not context.step
            or not any(step is selected for step in context.selected)
        ):
            raise NativeReconHeldError("RECON_SYSTEM_ORIGINAL_CONTEXT_REQUIRED")
        observation, read = context.observation, context.read
        physical = observation.physical
        before, _after, _evidence = selected
        if (
            physical.source is not self
            or context.task is not observation.task
            or context.clock_cut.source is not self
            or context.clock_cut.task is not context.task
            or context.clock_cut.utc_ns != read.as_of_utc_ns
            or (read.book, read.venue_id, read.boot_id) != (self._book, self._venue, self._boot_id)
            or not any(
                actual is record and original == before
                for actual, original in physical.inventory.system_orders
            )
        ):
            raise NativeReconHeldError("RECON_SYSTEM_ORIGINAL_LOCAL_CAUSE_CHANGED")
        desk, cover = self._native_system_order_cover(record, before)
        if (
            desk is not context.desk
            or cover is not context.cover
            or _cover_bytes(cover) != context.cover_image
        ):
            raise NativeReconHeldError("RECON_SYSTEM_ORIGINAL_COVER_CHANGED")
        lease = self._physical_pass
        captured = (
            lease.captured
            if lease is not None and any(item is context for item in lease.captured.system_queries)
            else self._captured_pass
        )
        if captured is None:
            # Only the real capture loop can enter this phase. No worker calls
            # current_task(), and a context cannot be minted from an equal DTO.
            execution = self._execution
            if execution is None or get_ident() != execution._loop_thread:
                raise NativeReconHeldError("RECON_SYSTEM_ORIGINAL_CAPTURE_TASK_REQUIRED")
            recon, task = self._recon, asyncio.current_task()
            if (
                task is not context.task
                or recon is None
                or recon._pass_task is not task
                or recon._pass_capture is not self
                or recon._position_receipt_read is not read
                or recon._fill_receipt_read is not read
                or self._physical_local is not physical
                or self._local_observation is not observation
                or self._captured_clock_cut is not context.clock_cut
            ):
                raise NativeReconHeldError("RECON_SYSTEM_ORIGINAL_CAPTURE_TASK_REQUIRED")
        elif (
            captured.observation is not observation
            or captured.local is not context.local
            or captured.read is not read
            or captured.verdicts != context.verdicts
            or captured.clock_cut is not context.clock_cut
            or not any(item is context for item in captured.system_queries)
            or tuple((item.before, item.after, item.evidence) for item in captured.orders)
            != context.selected
        ):
            raise NativeReconHeldError("RECON_SYSTEM_CAPTURED_PASS_CHANGED")
        self._financial_frame(physical.root, physical.financial_sha256)

    def _validate_native_system_query_captures(self, captured: _NativeCapturedPass) -> None:
        """All original selected SYSTEM steps remain joined before the first effect."""
        expected = tuple(
            item for item in captured.orders if item.key.purpose is not DispatchPurpose.PRIMARY
        )
        if len(expected) != len(captured.system_queries):
            raise NativeReconHeldError("RECON_SYSTEM_COMPLETE_SELECTED_SET_REQUIRED")
        for item, context in zip(expected, captured.system_queries, strict=True):
            if (
                item.key != context.record.key
                or (item.before, item.after, item.evidence) != context.step
            ):
                raise NativeReconHeldError("RECON_SYSTEM_COMPLETE_SELECTED_SET_REQUIRED")
            context.adapter.validate(context, context.record, context.step)
            lease = self._physical_pass
            if lease is not None and lease.captured is captured:
                held = tuple(
                    parent
                    for parent in (*lease.algos, *lease.absence_guards)
                    if parent.cover is context.cover and parent.desk is context.desk
                )
                if len(held) != 1:
                    raise NativeReconHeldError("RECON_SYSTEM_ORIGINAL_HELD_COVER_REQUIRED")
                parent = held[0]
                identity = context.cover.trade.trade_id
                if (
                    parent.owner is not self
                    or parent.task is not self._algo_completion
                    or context.desk._native_recon_prepared.get(identity) is not parent
                    or context.desk._covers.get(identity) is not context.cover
                    or context.desk._locks.get(identity) is not parent.lock
                    or not parent.lock.locked()
                    or parent.before_image != context.cover_image
                ):
                    raise NativeReconHeldError("RECON_SYSTEM_ORIGINAL_HELD_COVER_CHANGED")

    def _query_orders(
        self,
        local: ReconLocalState,
        read: ReadSet,
        verdicts: ReconVerdicts,
        physical: _NativeLocalResult,
        *,
        algo_evidence: list[tuple[AlgoRecord, AlgoRecord, AlgoEvidence, tuple[AlgoEffect, ...]]]
        | None = None,
        system_contexts: list[_NativeSystemQueryContext] | None = None,
    ) -> tuple[ReconOrderData, ...]:
        """Bind the original selected evidence DATA to the already audited dispatch."""
        recon = self._recon
        if recon is None or physical.source is not self or physical is not self._physical_local:
            raise NativeReconHeldError("RECON_ACTUAL_QUERY_PASS_REQUIRED")
        selected: list[tuple[OrderRecord, OrderRecord, OrderEvidence]] = []
        if (
            compare(
                local, read, recon._policy, order_evidence=selected, algo_evidence=algo_evidence
            )
            != verdicts
        ):
            raise NativeReconHeldError("RECON_ORIGINAL_QUERY_COMPARISON_CHANGED")
        if tuple(after for _, after, _ in selected) != verdicts.order_updates:
            # A real ABSENT transition needs its original AbsenceFacts path.
            # It cannot be encoded as a fabricated normal QUERY snapshot.
            raise NativeReconHeldError("RECON_NATIVE_ABSENCE_PRODUCER_REQUIRED")
        records = tuple(
            DispatchRecord.from_body(loads_strict(row.record_json.encode("ascii")))
            for row in physical.inventory.ownership.dispatches
        )
        updates: list[ReconOrderData] = []
        selected_tuple = tuple(selected)
        for step in selected_tuple:
            before, after, evidence = step
            if before not in physical.inventory.orders:
                raise NativeReconHeldError("RECON_ORIGINAL_QUERY_ORDER_REQUIRED")
            candidates = tuple(
                record
                for record in records
                if record.client_id == before.client_id
                and record.scope == before.scope
                and record.instrument == before.key
            )
            if len(candidates) != 1:
                raise NativeReconHeldError("RECON_ORIGINAL_QUERY_DISPATCH_REQUIRED")
            record = candidates[0]
            if read.book is not RiskBook.LIVE:
                raise NativeReconHeldError("RECON_NATIVE_QUERY_PURPOSE_PRODUCER_REQUIRED")
            if record.key.purpose is not DispatchPurpose.PRIMARY:
                adapter = self._check_native_system_query()
                observation, clock_cut = self._local_observation, self._captured_clock_cut
                originals = tuple(
                    actual
                    for actual, original in physical.inventory.system_orders
                    if actual.body() == record.body() and original == before
                )
                if (
                    adapter is None
                    or observation is None
                    or observation.physical is not physical
                    or clock_cut is None
                    or system_contexts is None
                    or len(originals) != 1
                ):
                    raise NativeReconHeldError("RECON_SYSTEM_ACTUAL_CONTEXT_PRODUCER_REQUIRED")
                record = originals[0]
                desk, cover = self._native_system_order_cover(record, before)
                context = _NativeSystemQueryContext(
                    self,
                    adapter,
                    observation,
                    observation.task,
                    local,
                    read,
                    verdicts,
                    selected_tuple,
                    step,
                    record,
                    desk,
                    cover,
                    _cover_bytes(cover),
                    clock_cut,
                )
                self._issued_system_queries.add(context)
                adapter.validate(context, record, step)
                system_contexts.append(context)
            updates.append(ReconOrderData(record.key, before, after, evidence))
        return tuple(updates)

    def _validate_native_algo_children(self, lease: _NativePhysicalPass) -> None:
        if (
            not native_method_matches(
                self._validate_native_algo_children, self, _NATIVE_CHILD_VALIDATE
            )
            or lease is not self._physical_pass
            or lease.source is not self
            or (lease.receipt is None and self._captured_pass is not lease.captured)
        ):
            raise NativeReconHeldError("RECON_ORIGINAL_CHILD_LEASE_REQUIRED")
        captured = lease.captured
        expected: list[object] = []
        for chain in captured.chains:
            child = chain.child
            before, _after, evidence, _effects = child.selected
            segments = tuple(
                segment for segment in captured.read.segments if segment.scope == before.scope
            )
            result = evidence.result
            if (
                child not in self._issued_algo_children
                or child.source is not self
                or child.task is not captured.observation.task
                or child.read is not captured.read
                or child.parent is not chain.parent
                or not any(parent is chain.parent for parent in captured.algos)
                or before is not chain.parent[1]
                or len(segments) != 1
                or child.packet_kind not in {"orders", "all_orders"}
                or getattr(segments[0], child.packet_kind) is not child.packet
                or child.packet.result.snapshot is None
                or not any(row is child.row for row in child.packet.result.snapshot)
                or not child.packet.complete
                or not child.packet.result.outcome.data_trustworthy
                or evidence.source is not EvidenceSource.QUERY
                or evidence.event is not None
                or evidence.observed_mono_ns != child.packet.received_mono_ns
                or result is None
                # Original VenueResult deliberately copies its closed facts.
                # The issued child still retains the actual packet/row by
                # identity; its original reducer evidence must equal that row.
                or result.snapshot != child.row
                or result.outcome != child.packet.result.outcome
                or result.native_code != child.packet.result.native_code
                or before.child_order_id != child.row.order_id
                or (evidence.scope, evidence.key, evidence.family, evidence.client_id)
                != (before.scope, before.key, before.family, before.client_id)
                or (child.row.scope, child.row.key, child.row.family)
                != (before.scope, before.key, before.family)
                or captured.read.boot_id != self._boot_id
            ):
                raise NativeReconHeldError("RECON_ORIGINAL_CHILD_CAUSE_CHANGED")
            expected.append(child.selected)
        retained = tuple(
            child
            for stage in lease.algos
            if type(stage) is _NativeReconAlgoChainPreparation
            for _parent, children in stage.target_steps
            for child in children
        )
        if len(retained) != len(expected) or {id(value) for value in retained} != {
            id(value) for value in expected
        }:
            raise NativeReconHeldError("RECON_ORIGINAL_CHILD_STEPS_INCOMPLETE")

    def _prepare_native_projection(
        self, read: ReadSet, local: ReconLocalState, verdicts: ReconVerdicts
    ) -> _NativeProjectionCapture:
        # Actual intra-Sys type import after RuntimeInputs initialization; no
        # Protocol/name facade or donated projection can issue this receipt.
        from trader.sys.service.runtime_inputs import (  # noqa: PLC0415
            NativeBinanceProjection,
            _NativeProjectionResult,
        )

        recon, task = self._recon, asyncio.current_task()
        projection = None if recon is None else recon._projection
        if type(projection) is not NativeBinanceProjection or recon is None or task is None:
            raise NativeReconHeldError("RECON_ACTUAL_NATIVE_PROJECTION_REQUIRED")
        for operation, original in (
            (projection.prepare_native, NativeBinanceProjection.prepare_native),
            (projection.retained_facts, NativeBinanceProjection.retained_facts),
            (projection.facts, NativeBinanceProjection.facts),
        ):
            if not native_method_matches(operation, projection, original):
                raise NativeReconHeldError("RECON_NATIVE_PROJECTION_OPERATION_CHANGED")
        opaque = projection.prepare_native(read, self)
        if (
            type(opaque) is not _NativeProjectionResult
            or opaque not in projection._native_results
            or opaque.owner is not projection
            or opaque.read is not read
            or opaque.task is not task
            or opaque.source is not self
            or opaque.store is not self._store
            or opaque.financial is not self._financial
            or opaque.clock is not self._clock
            or type(opaque.facts) is not AccountProjectionFacts
            or type(opaque.positions) is not tuple
            or any(type(row) is not VenuePosition for row in opaque.positions)
        ):
            raise NativeReconHeldError("RECON_NATIVE_PROJECTION_RESULT_CHANGED")
        account = build_account_state(local, read, opaque.facts, verdicts, policy=recon._policy)
        # Conversion is once-only. The physical publication must strongly keep
        # this same opaque object and facts until its commit actually retires.
        return _NativeProjectionCapture(projection, opaque, opaque.facts, opaque.positions, account)

    def _capture_guard_binding(self) -> _NativeGuardBinding:  # noqa: C901, PLR0912, PLR0915 -- Keep the consumed startup/registry/all-scope owner chain auditable together.
        from trader.sys.service.runtime_inputs import RuntimeInputs  # noqa: PLC0415 -- Exact consumed same-layer owner after initialization.

        self._check_all_desks()
        execution, recon = self._execution, self._recon
        if execution is None or recon is None or not execution._registration_closed:
            raise NativeReconHeldError("RECON_ACTUAL_GUARD_OWNER_REQUIRED")
        engines = tuple(
            engine
            for scope, engine in execution._engine_scopes.items()
            if (scope.book, scope.venue_id) == (self._book, self._venue)
        )
        if not engines:
            raise NativeReconHeldError("RECON_ACTUAL_GUARD_ACTORS_REQUIRED")
        owner: RuntimeInputs | None = None
        for engine in engines:
            admission = engine._admission
            if type(admission) is not NativeEntryAdmission:
                raise NativeReconHeldError("RECON_ACTUAL_GUARD_STARTUP_OWNER_REQUIRED")
            fence = admission._entry_fence
            if (
                type(fence) is not _NativeStartupFence
                or admission._owned_entry_fence is not fence
                or fence._admission is not admission
                or type(fence._owner) is not RuntimeInputs
                or (owner is not None and fence._owner is not owner)
            ):
                raise NativeReconHeldError("RECON_ACTUAL_GUARD_STARTUP_OWNER_REQUIRED")
            if not native_method_matches(admission._check, admission, NativeEntryAdmission._check):
                raise NativeReconHeldError("RECON_ACTUAL_GUARD_STARTUP_OWNER_CHANGED")
            admission._check()
            owner = fence._owner
            if (
                owner._closed
                or owner.store is not self._store
                or owner.financial is not self._financial
                or owner.settings is not self._bound_settings
                or owner._execution is not execution
                or owner._admission is not admission
                or engine._intake is not owner.intake
                or owner.risk is not admission._engine
                or not native_method_matches(
                    owner.require_entry, owner, RuntimeInputs.require_entry
                )
                or not native_method_matches(fence._require, owner, RuntimeInputs.require_entry)
            ):
                raise NativeReconHeldError("RECON_ACTUAL_GUARD_STARTUP_OWNER_CHANGED")
        if owner is None:
            raise NativeReconHeldError("RECON_ACTUAL_GUARD_OWNER_REQUIRED")
        registry, startup = owner.registry, owner._startup
        if (
            type(registry) is not VenueRegistry
            or type(startup) is not VenueStart
            or startup._registry is not registry
            or startup._ports.clock is not self._clock
            or not native_method_matches(registry.bundle, registry, VenueRegistry.bundle)
        ):
            raise NativeReconHeldError("RECON_ACTUAL_GUARD_REGISTRY_REQUIRED")
        bundle = registry.bundle(self._venue)
        lane = bundle.lanes.get(self._book)
        group = bundle.guard
        if (
            type(bundle) is not VenueBundle
            or type(lane) is not ReconStartLane
            or lane._recon is not recon
            or lane._executor is not recon._repairs
            or bundle.accounts is not self._account
            or type(group) is not GuardGroup
            or group.clock is not self._clock
            or type(group._coordinator) is not GuardBatchCoordinator
            or group._coordinator._clock is not self._clock
        ):
            raise NativeReconHeldError("RECON_ACTUAL_GUARD_BUNDLE_CHANGED")
        for operation, target, original in (
            (group.work_snapshots, group, GuardGroup.work_snapshots),
            (group.pending, group, GuardGroup.pending),
            (group.run_due, group, GuardGroup.run_due),
            (group.poll, group, GuardGroup.poll),
            (group._coordinator.check, group._coordinator, GuardBatchCoordinator.check),
        ):
            if not native_method_matches(operation, target, original):
                raise NativeReconHeldError("RECON_ACTUAL_GUARD_OPERATION_CHANGED")
        group._coordinator.check()
        routes: list[tuple[VenueScope, RepairExecutor, Guard, ProtectionDesk, object]] = []
        for book, current_lane in bundle.lanes.items():
            if (
                type(current_lane) is not ReconStartLane
                or current_lane.book is not book
                or current_lane.venue_id is not self._venue
                or current_lane._recon._clock is not self._clock
                or type(current_lane._executor) is not RepairExecutor
                or current_lane._recon._repairs is not current_lane._executor
                or current_lane._executor._clock is not self._clock
                or current_lane._executor._scoped is None
            ):
                raise NativeReconHeldError("RECON_COMPLETE_GUARD_LANES_REQUIRED")
            root = current_lane._executor
            captured_routes = root._scoped
            if captured_routes is None:
                raise NativeReconHeldError("RECON_COMPLETE_GUARD_LANES_REQUIRED")
            for scope, child, writer, desk in captured_routes:
                guard = child._guard
                if (
                    (scope.book, scope.venue_id) != (book, self._venue)
                    or scope.segment not in current_lane._recon._reads
                    or child._scope_parent is not root
                    or child._clock is not self._clock
                    or child._writer is not writer
                    or child._desk is not desk
                    or type(guard) is not Guard
                    or guard._clock is not self._clock
                    or guard._writer is not writer
                    or guard._desk is not desk
                    or guard._batch_coordinator is not group._coordinator
                    or desk._writer is not writer
                    or desk._clock is not self._clock
                    or any(scope == prior[0] or guard is prior[2] for prior in routes)
                    or not native_method_matches(guard.work_snapshot, guard, Guard.work_snapshot)
                    or not native_method_matches(guard.pending, guard, Guard.pending)
                ):
                    raise NativeReconHeldError("RECON_ACTUAL_SCOPED_GUARD_CHANGED")
                if book is self._book:
                    self._check_desk(bound=True, desk=desk)
                    if self._desks.get(scope) is not desk:
                        raise NativeReconHeldError("RECON_ACTUAL_SCOPED_GUARD_CHANGED")
                routes.append((scope, child, guard, desk, writer))
        children = group.children
        if (
            type(children) is not tuple
            or len(children) != len(routes)
            or {scope for scope, _ in children} != {row[0] for row in routes}
            or any(
                not any(scope == row[0] and guard is row[2] for row in routes)
                for scope, guard in children
            )
            or {row[0] for row in routes if row[0].book is self._book} != set(self._desks)
        ):
            raise NativeReconHeldError("RECON_COMPLETE_GUARD_SCOPE_SET_REQUIRED")
        bindings = group._coordinator._bindings
        if len(bindings) != len(children) or any(
            not any(
                guard is bound_guard
                and guard._desk is desk
                and guard._writer is writer
                and guard._keys is keys
                for bound_guard, desk, writer, keys in bindings
            )
            for _, guard in children
        ):
            raise NativeReconHeldError("RECON_COMPLETE_GUARD_COORDINATOR_REQUIRED")
        guard_states = tuple(
            (
                guard,
                guard._queue,
                guard._active_work,
                guard._uncertain_work,
                guard._faulted_work,
                guard._keys,
            )
            for _, guard in children
        )
        return _NativeGuardBinding(
            owner,
            registry,
            startup,
            bundle,
            bundle.lanes,
            group,
            children,
            group._coordinator,
            bindings,
            group._coordinator._lock,
            guard_states,
            tuple(routes),
        )

    def _guard_work(self) -> tuple[tuple[VenueScope, GuardWorkSnapshot], ...]:
        self._check()
        captured = self._guard_binding
        if captured is None:
            raise NativeReconHeldError(
                "RECON_ACTUAL_GUARD_CENSUS_UNAVAILABLE"
            ) from self._guard_binding_error
        actual = self._capture_guard_binding()
        if (
            actual.owner is not captured.owner
            or actual.registry is not captured.registry
            or actual.startup is not captured.startup
            or actual.bundle is not captured.bundle
            or actual.lanes is not captured.lanes
            or actual.group is not captured.group
            or actual.children is not captured.children
            or actual.coordinator is not captured.coordinator
            or actual.coordinator_bindings is not captured.coordinator_bindings
            or actual.coordinator_lock is not captured.coordinator_lock
            or len(actual.guard_states) != len(captured.guard_states)
            or any(
                any(x is not y for x, y in zip(a, b, strict=True))
                for a, b in zip(actual.guard_states, captured.guard_states, strict=True)
            )
            or len(actual.routes) != len(captured.routes)
            or any(
                a[0] != b[0] or any(x is not y for x, y in zip(a[1:], b[1:], strict=True))
                for a, b in zip(actual.routes, captured.routes, strict=True)
            )
        ):
            raise NativeReconHeldError("RECON_ACTUAL_GUARD_CENSUS_CHANGED")
        snapshots = captured.group.work_snapshots()
        if len(snapshots) != len(captured.children) or any(
            scope != own_scope
            or type(snapshot) is not GuardWorkSnapshot
            or snapshot.owner is not guard
            for (scope, snapshot), (own_scope, guard) in zip(
                snapshots, captured.children, strict=True
            )
        ):
            raise NativeReconHeldError("RECON_COMPLETE_GUARD_SNAPSHOTS_REQUIRED")
        return tuple(
            (scope, snapshot)
            for scope, snapshot in snapshots
            if (scope.book, scope.venue_id) == (self._book, self._venue)
        )

    def retire_pass(self) -> None:
        """Retire only this task's logical references, never physical work or debt."""
        recon, task = self._recon, asyncio.current_task()
        if recon is None or task is None or recon._pass_task is not task:
            raise NativeReconHeldError("RECON_ACTUAL_PASS_RETIREMENT_REQUIRED")
        self._captured_pass = None
        self._local_observation = None
        self._physical_local = None
        retired = self._pass_retirement
        if retired is not None and not retired.done():
            retired.set_result(None)  # Logical retirement only, never pass success.
        self._pass_observer = None
        self._captured_clock_cut = None
        self._last_clock_sample = None
        physical, jobs = self._physical_pass, self._owned_jobs
        if (
            physical is not None
            and physical.finalized is not None
            and physical.installed is not None
            and (self._algo_completion is None or self._algo_completion.done())
            and jobs is not None
            and not jobs.uncollected
        ):
            self._physical_pass = None  # Actual callback and financial installation finished.

    def _verify_full_owner(self) -> None:
        """Original FULL custody only; observer expiry cannot revoke an actual COMMIT."""
        lease = self._physical_pass
        if (
            lease is None
            or lease.source is not self
            or self._owner is not self._writer
            or self._journal is not lease.journal
            or type(lease.oms) is not OMS
            or lease.oms._owner is not self._writer
            or lease.oms._journal is not lease.journal
            or not native_method_matches(
                lease.oms.verify_native_owner, lease.oms, OMS.verify_native_owner
            )
        ):
            raise NativeReconHeldError("RECON_PHYSICAL_FULL_OWNER_CHANGED")
        lease.oms.verify_native_owner()

    def _validate_full_pass(self, value: object, prepared: PreparedReconPublication) -> None:
        """Current admission before effects; immutable native receipt after physical commit."""
        if (
            type(value) is not _NativePhysicalPass
            or value is not self._physical_pass
            or value.source is not self
            or type(value.preparation) is not NativeReconPreparation
            or value.preparation.prepared is not prepared
            or not native_method_matches(
                value.preparation.check, value.preparation, NativeReconPreparation.check
            )
        ):
            raise NativeReconHeldError("RECON_PHYSICAL_PASS_BINDING_CHANGED")
        value.preparation.check(value.oms)
        receipt = value.receipt
        if receipt is not None:
            # This object is issued only after the original Writer transaction
            # exits. No account, observer, clock-age or logical-pass check here:
            # the committed financial head still must be installed in memory.
            if (
                type(receipt) is not _NativeCommittedPass
                or receipt.physical is not value
                or receipt.writer is not self._writer
                or receipt.prepared is not prepared
                or receipt.before != value.captured.observation.physical.financial_sha256
                or type(receipt.marker_sequence) is not int
                or receipt.marker_sequence <= 0
            ):
                raise NativeReconHeldError("RECON_NATIVE_COMMIT_RECEIPT_CHANGED")
            return
        self._check()
        self._check_recon()
        captured = value.captured
        physical = captured.observation.physical
        self._validate_native_system_query_captures(captured)
        self._validate_native_position_absences(captured)
        self._check_native_close_preparations(value)
        self._financial_frame(physical.root, physical.financial_sha256)
        if self._corrected_clock.now_utc_ns() is None:
            raise NativeReconHeldError("RECON_CURRENT_NATIVE_CLOCK_UNAVAILABLE")
        account, execution = self._account, self._execution
        if (
            self._captured_pass is not captured
            or self._admission_closed
            or self._sample_now() >= value.deadline_ns
            or self._desk_images() != captured.desk_images
            or account is None
            or account._held.get((self._book, self._venue)) is not captured.account
            or account._last.get(self._book) is not captured.retained_account
            or execution is None
            or execution._users
            or execution._active is not None
            or execution._cleaning is not None
            or not execution._registration_closed
            or any(
                type(job) is not RetainedJob or job.uncollected or job.last_error is not None
                for job in (
                    execution._startup,
                    execution._claims,
                    execution._reads,
                    execution._acks,
                )
            )
            or type(execution._settlement) is not FinancialOwner
            or execution._settlement.uncollected
            or execution._settlement.last_error is not None
            or type(execution._orders) is not NativeOrderRecords
            or execution._orders._recovery_task is not None
            or self._repository._entry_leases
        ):
            raise NativeReconHeldError("RECON_PHYSICAL_PASS_PREDECESSOR_CHANGED")
        guards = self._guard_work()
        if len(guards) != len(captured.guards):
            raise NativeReconHeldError("RECON_PHYSICAL_GUARD_WORK_CHANGED")
        for (scope, current), (old_scope, old) in zip(guards, captured.guards, strict=True):
            if scope != old_scope or current.owner is not old.owner:
                raise NativeReconHeldError("RECON_PHYSICAL_GUARD_WORK_CHANGED")
            for name in ("queued", "active", "uncertain", "faulted"):
                current_work, original_work = getattr(current, name), getattr(old, name)
                if len(current_work) != len(original_work) or any(
                    actual is not original
                    for actual, original in zip(current_work, original_work, strict=True)
                ):
                    raise NativeReconHeldError("RECON_PHYSICAL_GUARD_WORK_CHANGED")

    def _publish_full_owned(  # noqa: C901, PLR0915 -- All closed native transitions and source-read metadata share the original actual FULL.
        self,
        writer_owner: object,
        before: str,
        candidates: tuple[bytes, ...],
        prepared: PreparedReconPublication,
    ) -> _NativeCommittedPass:
        """Compose only typed native pending acts in one original Writer transaction."""
        lease = self._physical_pass
        if lease is None or writer_owner is not self._writer:
            raise NativeReconHeldError("RECON_PHYSICAL_WRITER_REQUIRED")
        self._check_native_algo_selections(lease)
        self._validate_native_algo_children(lease)
        self._validate_full_pass(lease, prepared)
        preparation = lease.preparation
        if preparation is None:
            raise NativeReconHeldError("RECON_NATIVE_QUERY_PREPARATION_REQUIRED")
        has_chains = any(type(stage) is _NativeReconAlgoChainPreparation for stage in lease.algos)
        has_absences = any(item.previous is None for item in lease.captured.absences)
        has_closes = bool(lease.closes)
        publication_bytes = (
            _NATIVE_PREPARED_READ_BYTES(prepared._data)
            if has_chains or has_absences or has_closes
            else None
        )
        if (
            publication_bytes is not None
            and sha256(publication_bytes).hexdigest() != prepared._sha256
        ):
            raise NativeReconHeldError("RECON_ORIGINAL_CHILD_PREPARED_BYTES_CHANGED")
        data = prepared._data if has_chains or has_absences or has_closes else prepared.data
        after = before if not candidates else body_digest(candidates[-1])
        physical = lease.captured.observation.physical
        absence_data: tuple[NativePositionAbsenceData, ...] = ()
        if has_absences:
            if publication_bytes is None:
                raise NativeReconHeldError("RECON_ABSENCE_ORIGINAL_READ_BYTES_REQUIRED")
            document = loads_strict(publication_bytes)
            if not isinstance(document, dict) or not isinstance(document.get("read"), dict):
                raise NativeReconHeldError("RECON_ABSENCE_ORIGINAL_READ_BYTES_REQUIRED")
            read_sha256 = sha256(canonical_bytes(document["read"])).hexdigest()
            absence_data = tuple(
                NativePositionAbsenceData(
                    item.before,
                    prepared._sha256,
                    read_sha256,
                    before,
                    after,
                    lease.captured.read.boot_id,
                    lease.captured.read.started_mono_ns,
                    lease.captured.read.observed_mono_ns,
                    lease.captured.clock_cut.utc_ns,
                )
                for item in lease.captured.absences
                if item.previous is None
            )

        close_source = None
        close_drafts: tuple[NativeTradeCloseData | _NativePreparedFillClose, ...] = ()
        if has_closes:
            if publication_bytes is None:
                raise NativeReconHeldError("RECON_CLOSE_ORIGINAL_READ_BYTES_REQUIRED")
            close_source = NativeTradeCloseSourceRead(
                self._book, self._venue, publication_bytes, prepared._sha256, before, after
            )
            close_drafts = self._prepare_native_close_data(lease, close_source)

        def write(writer: WriterConnection) -> _NativeCommittedPass:  # noqa: C901, PLR0912, PLR0915 -- Keep all original validation, derived rows and final marker in one physical transaction.
            self._validate_full_pass(lease, prepared)
            # These original census readers own read transactions. Run them in
            # this SAME Writer turn before BEGIN, never nested inside the FULL.
            census = self._native._local_census_owned(
                self._book,
                self._venue,
                before,
                system_journal=None if self._system_query is None else self._system_query._journal,
            )
            current = census.inventory
            old = physical.inventory
            observed = replace(
                current.ownership,
                observed_monotonic_ns=old.ownership.observed_monotonic_ns,
                observed_utc_ns=old.ownership.observed_utc_ns,
            )
            if (
                replace(current, ownership=observed, audit=old.audit) != old
                or census.checkpoint != physical.checkpoint
                or census.covers != physical.covers
                or census.algo_pending != physical.algo_pending
                or census.close_pending != physical.close_pending
            ):
                raise NativeReconHeldError("RECON_NATIVE_FULL_PREDECESSOR_CHANGED")
            with writer.transaction():
                self._validate_full_pass(lease, prepared)
                # Authenticate every old physical interval BEFORE the first
                # current-FULL effect. These are original prior facts only;
                # the fresh query/economics are still produced below unchanged.
                history_references = []
                for close_staged, draft in zip(lease.closes, close_drafts, strict=True):
                    close_context = close_staged.context
                    if (
                        type(draft) is _NativePreparedFillClose
                        and type(close_context) is _NativeCloseContext
                        and close_context.historical_fills
                    ):
                        historical = close_context.historical_fills
                        history_references.append(
                            self._native._trade_fill_history_references_pending(
                                writer,
                                draft.source,
                                TradeFillEvidence(
                                    tuple(item.fill for item in historical),
                                    min(item.reception.received_mono_ns for item in historical),
                                ),
                                current,
                            )
                        )
                    else:
                        history_references.append(())
                absence_proofs = (
                    self._native._position_absence_proofs_pending(
                        writer, self._book, self._venue, absence_data
                    )
                    if absence_data
                    else ()
                )
                lease.oms.reconciliation_pending(writer, before, candidates, preparation)
                projection = lease.captured.projection
                if projection is not None:
                    self._reported_positions.pending(
                        writer,
                        self._book,
                        self._venue,
                        tuple(packet.scope for packet in lease.captured.read.segments),
                        tuple(
                            row
                            for row in physical.inventory.ownership.positions
                            if row.venue_id is self._venue
                            and any(
                                row.venue is packet.scope.segment
                                for packet in lease.captured.read.segments
                            )
                        ),
                        projection.positions,
                        lease.captured.clock_cut.utc_ns,
                    )
                absence_references: tuple[JsonObject, ...] = ()
                if absence_proofs:
                    absence_references = self._native._position_absences_pending(
                        writer, absence_proofs
                    )
                previous = (
                    None
                    if physical.checkpoint is None
                    else sha256(encode_local_state(physical.checkpoint)).hexdigest()
                )
                self._native._checkpoint_pending(writer, lease.checkpoint, previous)
                source_sequence = None
                if has_chains and publication_bytes is not None:
                    source_sequence = self._native._algo_source_read_pending(
                        writer,
                        NativeAlgoSourceRead(
                            self._book,
                            self._venue,
                            publication_bytes,
                            prepared._sha256,
                            before,
                            after,
                        ),
                    )
                close_source_sequence = (
                    self._native._trade_close_source_pending(writer, close_source)
                    if close_source is not None
                    else None
                )
                algo_keys: list[str] = []
                for staged in lease.algos:
                    snapshots = tuple(
                        snapshot
                        for snapshot in physical.covers
                        if snapshot.trade_id == staged.cover.trade.trade_id
                    )
                    if len(snapshots) != 1 or snapshots[0].image != staged.before_image:
                        raise NativeReconHeldError("RECON_ALGO_DURABLE_PREDECESSOR_REQUIRED")
                    image = NativeProtectionImage(
                        self._book,
                        self._venue,
                        staged.cover.trade.trade_id,
                        staged.cover.binding.intent_id,
                        staged.cover.trade.entry_client_ids,
                        staged.cover.trade.filled_quantity,
                        staged.after_image,
                        self._boot_id,
                    )
                    if type(staged) is _NativeReconAlgoChainPreparation:
                        if source_sequence is None:
                            raise NativeReconHeldError("RECON_CHILD_SOURCE_PUBLICATION_REQUIRED")
                        targets: list[NativeAlgoTargetChain] = []
                        for parent, children in staged.target_steps:
                            child_data = None
                            if children:
                                if len(children) != 1:
                                    raise NativeReconHeldError(
                                        "RECON_ORIGINAL_CHILD_STEP_COUNT_CHANGED"
                                    )
                                captured_child = tuple(
                                    chain.child
                                    for chain in lease.captured.chains
                                    if chain.parent is parent
                                )
                                if (
                                    len(captured_child) != 1
                                    or captured_child[0].selected is not children[0]
                                ):
                                    raise NativeReconHeldError("RECON_ORIGINAL_CHILD_CAUSE_CHANGED")
                                child_data = NativeAlgoChildStep(
                                    *children[0], captured_child[0].packet_kind
                                )
                            targets.append(NativeAlgoTargetChain(parent, child_data))
                        algo_keys.append(
                            self._native._algo_chain_checkpoint_pending(
                                writer,
                                NativeAlgoChainCheckpoint(
                                    snapshots[0],
                                    image,
                                    tuple(targets),
                                    source_sequence,
                                    prepared._sha256,
                                    before,
                                    after,
                                ),
                            )
                        )
                    elif type(staged) is _NativeReconAlgoGroupPreparation:
                        algo_keys.append(
                            self._native._algo_group_checkpoint_pending(
                                writer,
                                NativeAlgoGroupCheckpoint(
                                    snapshots[0],
                                    image,
                                    staged.selections,
                                    prepared._sha256,
                                    before,
                                    after,
                                ),
                            )
                        )
                    elif type(staged) is _NativeReconAlgoPreparation:
                        algo_keys.append(
                            self._native._algo_checkpoint_pending(
                                writer,
                                NativeAlgoCheckpoint(
                                    snapshots[0],
                                    image,
                                    staged.selected,
                                    prepared._sha256,
                                    before,
                                    after,
                                ),
                            )
                        )
                    else:
                        raise NativeReconHeldError("RECON_ALGO_PREPARATION_TYPE_REQUIRED")
                lease.algo_keys = tuple(algo_keys)
                close_keys: list[str] = []
                for close_staged, draft, historical_references in zip(
                    lease.closes, close_drafts, history_references, strict=True
                ):
                    if close_source_sequence is None:
                        raise NativeReconHeldError("RECON_CLOSE_SOURCE_PUBLICATION_REQUIRED")
                    parent_key = None
                    close_parent = close_staged.parent
                    if type(close_parent) is not _NativeReconAbsencePreparation:
                        indexes = tuple(
                            i for i, parent in enumerate(lease.algos) if parent is close_parent
                        )
                        if len(indexes) != 1:
                            raise NativeReconHeldError("RECON_CLOSE_ACTUAL_ALGO_PARENT_REQUIRED")
                        parent_key = lease.algo_keys[indexes[0]]
                    if type(draft) is _NativePreparedFillClose:
                        if draft.prepared is not close_staged or close_staged.fills is None:
                            raise NativeReconHeldError("RECON_FILL_CLOSE_ORIGINAL_DRAFT_REQUIRED")
                        if historical_references:
                            close_context = close_staged.context
                            if type(close_context) is not _NativeCloseContext:
                                raise NativeReconHeldError(
                                    "RECON_HISTORY_CLOSE_ISSUED_CONTEXT_REQUIRED"
                                )
                            fresh = close_context.system_fills
                            references = self._native._trade_fill_close_references_pending(
                                writer,
                                draft.source,
                                TradeFillEvidence(
                                    tuple(item.fill for item in fresh),
                                    min(item.reception.received_mono_ns for item in fresh),
                                ),
                                current,
                            )
                            historical_final = NativeTradeFillHistoryCloseData(
                                draft.previous,
                                draft.image,
                                close_staged.before,
                                close_staged.after,
                                close_staged.fills,
                                close_staged.evidence,
                                close_staged.effects,
                                draft.source,
                                parent_key,
                                references,
                                historical_references,
                            )
                            _native_trade_fill_history_close_data_bytes(historical_final)
                            close_keys.append(
                                self._native._trade_fill_history_checkpoint_pending(
                                    writer, historical_final, close_source_sequence
                                )
                            )
                            continue
                        references = self._native._trade_fill_close_references_pending(
                            writer, draft.source, close_staged.fills, current
                        )
                        final = NativeTradeFillCloseData(
                            draft.previous,
                            draft.image,
                            close_staged.before,
                            close_staged.after,
                            close_staged.fills,
                            close_staged.evidence,
                            close_staged.effects,
                            draft.source,
                            parent_key,
                            references,
                        )
                        _NATIVE_TRADE_FILL_CLOSE_BYTES_ORIGINAL(final)
                        close_keys.append(
                            self._native._trade_fill_close_checkpoint_pending(
                                writer, final, close_source_sequence
                            )
                        )
                        continue
                    if type(draft) is not NativeTradeCloseData:
                        raise NativeReconHeldError("RECON_CLOSE_ORIGINAL_DRAFT_REQUIRED")
                    close_keys.append(
                        self._native._trade_close_checkpoint_pending(
                            writer,
                            replace(draft, parent_algo_key=parent_key),
                            close_source_sequence,
                        )
                    )
                lease.close_keys = tuple(close_keys)
                self._financial_store.complete_reconciliation_pending(
                    writer, before, candidates, data
                )
                for change in data.orders:
                    lease.oms._advance_machine(writer, change.key, change.before, change.evidence)
                self._validate_full_pass(lease, prepared)
                if absence_references:
                    marker = self._native._publication_marker_pending(
                        writer,
                        data.read.book,
                        prepared._sha256,
                        before,
                        after,
                        position_absence_effects=absence_references,
                    )
                else:
                    marker = self._native._publication_marker_pending(
                        writer, data.read.book, prepared._sha256, before, after
                    )
                if lease.closes:
                    lease.close_proofs = self._native._trade_close_prepared_references_pending(
                        writer, lease.close_keys, self._book, self._venue, marker
                    )
                self._validate_full_pass(lease, prepared)
            # No observer-dependent check after this point. The actual COMMIT
            # has happened, even if its original caller stopped waiting.
            return _NativeCommittedPass(lease, self._writer, prepared, before, after, marker)

        operation = self._writer.call
        if not native_method_matches(operation, self._writer, _NATIVE_WRITER_CALL):
            raise NativeReconHeldError("RECON_PHYSICAL_WRITER_OPERATION_CHANGED")
        receipt = operation(write)
        lease.receipt = receipt
        return receipt

    def _commit_full_owned(self, lease: _NativePhysicalPass) -> str:
        """The retained worker owns preparation, physical commit and frame installation."""
        self._check()
        captured = lease.captured
        preparation = lease.oms.prepare_reconciliation(
            captured.observation.physical.financial_sha256,
            captured.local,
            captured.read,
            self._recon_policy(),
            captured.verdicts,
            captured.orders,
            captured.receptions,
        )
        lease.preparation = preparation
        binding = _issue_native_recon_store(
            self._publish_full_owned,
            self._verify_full_owner,
            self._validate_full_pass,
            lease,
            self._writer,
        )
        result = self._repository.commit_reconciliation(preparation.prepared, binding)
        if isinstance(result, Stale):
            raise NativeReconHeldError("RECON_PHYSICAL_FINANCIAL_ROOT_CHANGED")
        receipt = lease.receipt
        root, digest = self._repository._capture_published()
        if receipt is None or digest != receipt.after:
            raise NativeReconHeldError("RECON_PHYSICAL_FRAME_NOT_FINALIZED")
        finalized = _NativeFinalizedPass(receipt, root, digest)
        lease.finalized = finalized
        return digest

    def _check_native_algo_selections(self, lease: _NativePhysicalPass) -> None:
        """Retain every original captured tuple exactly once, with per-Cover order.

        Pure reference checks only: no I/O, reducer replay or caller authority.
        The same check binds both original FULL and its actual install receipt.
        """
        if not native_method_matches(
            self._check_native_algo_selections, self, _NATIVE_ALGO_SELECTION_CHECK
        ):
            raise NativeReconHeldError("RECON_ALGO_ORIGINAL_SELECTION_CHECK_REQUIRED")
        original = lease.captured.algos
        retained = tuple(selection for stage in lease.algos for selection in stage.selections)
        if (
            len(retained) != len(original)
            or len({id(selection) for selection in retained}) != len(retained)
            or {id(selection) for selection in retained}
            != {id(selection) for selection in original}
        ):
            raise NativeReconHeldError("RECON_ALGO_COMPLETE_ORIGINAL_SELECTIONS_REQUIRED")
        for stage in lease.algos:
            identities = {id(selection) for selection in stage.selections}
            expected = tuple(selection for selection in original if id(selection) in identities)
            if len(expected) != len(stage.selections) or any(
                actual is not captured
                for actual, captured in zip(stage.selections, expected, strict=True)
            ):
                raise NativeReconHeldError("RECON_ALGO_ORIGINAL_SELECTION_ORDER_CHANGED")

    async def _prepare_native_algo_batch(self, lease: _NativePhysicalPass) -> None:  # noqa: C901, PLR0912, PLR0915 -- Preserve original sidecar order and one sorted actual Cover lock across both producer types.
        self._check()
        if asyncio.current_task() is not self._algo_completion or lease is not self._physical_pass:
            raise NativeReconHeldError("RECON_ALGO_PHYSICAL_TASK_REQUIRED")
        routes: dict[
            tuple[VenueScope, str],
            tuple[
                ProtectionDesk,
                Cover,
                list[tuple[AlgoRecord, AlgoRecord, AlgoEvidence, tuple[AlgoEffect, ...]]],
            ],
        ] = {}
        for selected in lease.captured.algos:
            before = selected[0]
            desk = self._desks.get(before.scope)
            if desk is None:
                raise NativeReconHeldError("RECON_ALGO_ACTUAL_DESK_REQUIRED")
            self._check_desk(bound=True, desk=desk)
            covers = tuple(
                cover
                for cover in desk.covers()
                if any(
                    (record.scope, record.key, record.family, record.client_id)
                    == (before.scope, before.key, before.family, before.client_id)
                    for record in (
                        *cover.retired,
                        *((cover.algo,) if cover.algo is not None else ()),
                    )
                )
            )
            if len(covers) != 1:
                raise NativeReconHeldError("RECON_ALGO_UNIQUE_ORIGINAL_COVER_REQUIRED")
            cover = covers[0]
            identity = cover.trade.scope, cover.trade.trade_id
            route = routes.get(identity)
            if route is None:
                routes[identity] = desk, cover, [selected]
            elif route[0] is not desk or route[1] is not cover:
                raise NativeReconHeldError("RECON_ALGO_UNIQUE_ORIGINAL_COVER_REQUIRED")
            else:
                route[2].append(selected)
        for absence in lease.captured.absences:
            scope = VenueScope(
                book=absence.before.book,
                venue_id=absence.before.venue_id,
                segment=absence.before.venue,
            )
            desk = self._desks.get(scope)
            if desk is None:
                raise NativeReconHeldError("RECON_ABSENCE_ACTUAL_DESK_REQUIRED")
            self._check_desk(bound=True, desk=desk)
            for cover in desk.covers():
                if cover.trade.key != InstrumentKey(absence.before.venue, absence.before.symbol):
                    continue
                identity = cover.trade.scope, cover.trade.trade_id
                route = routes.get(identity)
                if route is None:
                    routes[identity] = desk, cover, []
                elif route[0] is not desk or route[1] is not cover:
                    raise NativeReconHeldError("RECON_ABSENCE_UNIQUE_ORIGINAL_COVER_REQUIRED")
        for context in lease.captured.closes:
            identity = context.cover.trade.scope, context.cover.trade.trade_id
            route = routes.get(identity)
            if route is None:
                routes[identity] = context.desk, context.cover, []
            elif route[0] is not context.desk or route[1] is not context.cover:
                raise NativeReconHeldError("RECON_CLOSE_UNIQUE_ORIGINAL_COVER_REQUIRED")
        for system_context in lease.captured.system_queries:
            identity = system_context.cover.trade.scope, system_context.cover.trade.trade_id
            route = routes.get(identity)
            if route is None:
                # This original preparation is neutral lock/image custody.
                # No absence fact, proof or row is derived from its name.
                routes[identity] = system_context.desk, system_context.cover, []
            elif route[0] is not system_context.desk or route[1] is not system_context.cover:
                raise NativeReconHeldError("RECON_SYSTEM_UNIQUE_ORIGINAL_COVER_REQUIRED")
        prepared: list[
            _NativeReconAlgoPreparation
            | _NativeReconAlgoGroupPreparation
            | _NativeReconAlgoChainPreparation
        ] = []
        absence_guards: list[_NativeReconAbsencePreparation] = []
        closes: list[_NativeReconClosePreparation] = []
        try:
            for desk, cover, selections in sorted(
                routes.values(),
                key=lambda item: (item[1].trade.scope.segment.value, item[1].trade.trade_id),
            ):
                if not selections:
                    absence_guards.append(await desk._prepare_native_recon_absence(self, cover))
                    continue
                target_steps: tuple[_NativeAlgoTargetSteps, ...] = tuple(
                    (
                        parent,
                        tuple(
                            chain.child.selected
                            for chain in lease.captured.chains
                            if chain.parent is parent
                        ),
                    )
                    for parent in selections
                )
                stage: (
                    _NativeReconAlgoPreparation
                    | _NativeReconAlgoGroupPreparation
                    | _NativeReconAlgoChainPreparation
                )
                if any(children for _parent, children in target_steps):
                    stage = await desk._prepare_native_recon_algo_chain(self, cover, target_steps)
                elif len(selections) == 1:
                    stage = await desk._prepare_native_recon_algo(self, cover, selections[0])
                else:
                    stage = await desk._prepare_native_recon_algo_group(
                        self, cover, tuple(selections)
                    )
                prepared.append(stage)
            lease.algos = tuple(prepared)
            lease.absence_guards = tuple(absence_guards)
            for context in lease.captured.closes:
                parents: tuple[_NativeReconHeldCover, ...] = tuple(
                    parent
                    for parent in (*prepared, *absence_guards)
                    if parent.cover is context.cover and parent.desk is context.desk
                )
                if len(parents) != 1:
                    raise NativeReconHeldError("RECON_CLOSE_ORIGINAL_HELD_UNION_REQUIRED")  # noqa: TRY301 -- Preserve every actual parent for the original failure cleanup.
                closes.append(
                    context.desk._prepare_native_recon_close(
                        parents[0], context, context.fills, context.evidence
                    )
                )
                if context.fills is not None:
                    # This defining original checks asyncio.current_task(); it
                    # belongs on the retained completion loop, never a Writer.
                    context.desk._check_native_recon_close(closes[-1])
            lease.closes = tuple(closes)
            if closes:
                closed = {item.after.trade_id: item.after for item in closes}
                lease.checkpoint = replace(
                    lease.checkpoint,
                    trades=tuple(
                        closed.get(trade.trade_id, trade) for trade in lease.checkpoint.trades
                    ),
                )
            self._validate_native_close_captures(lease.captured)
            self._check_native_algo_selections(lease)
            self._validate_native_algo_children(lease)
            self._validate_native_position_absences(lease.captured)
            self._validate_native_system_query_captures(lease.captured)
        except BaseException as failure:
            for close in reversed(closes):
                close.desk._abort_native_recon_close(close)
            for stage in reversed(prepared):
                if any(close.parent is stage for close in closes):
                    continue
                if type(stage) is _NativeReconAlgoChainPreparation:
                    stage.desk._abort_native_recon_algo_chain(stage)
                elif type(stage) is _NativeReconAlgoGroupPreparation:
                    stage.desk._abort_native_recon_algo_group(stage)
                elif type(stage) is _NativeReconAlgoPreparation:
                    stage.desk._abort_native_recon_algo(stage)
                else:
                    raise NativeReconHeldError("RECON_ALGO_PREPARATION_TYPE_REQUIRED") from failure
            for guard in reversed(absence_guards):
                if not any(close.parent is guard for close in closes):
                    guard.desk._abort_native_recon_absence(guard)
            raise

    def _validate_native_absence_commit(
        self,
        desk: ProtectionDesk,
        prepared: _NativeReconAbsencePreparation,
        receipt: object,
    ) -> None:
        """Authenticate physical retirement without reopening observer admission."""
        lease = self._physical_pass
        if (
            lease is None
            or type(prepared) is not _NativeReconAbsencePreparation
            or type(receipt) is not _NativeCommittedPass
            or receipt is not lease.receipt
            or receipt.physical is not lease
            or lease.source is not self
            or receipt.writer is not self._writer
            or lease.finalized is None
            or lease.finalized.committed is not receipt
            or receipt.after != lease.finalized.financial_sha256
            or prepared.owner is not self
            or prepared.desk is not desk
            or self._desks.get(prepared.cover.trade.scope) is not desk
            or desk._checkpoint_owner is not self
            or asyncio.current_task() is not self._algo_completion
            or prepared.task is not self._algo_completion
            or not any(actual is prepared for actual in lease.absence_guards)
        ):
            raise NativeReconHeldError("RECON_ABSENCE_ACTUAL_COMMIT_RECEIPT_REQUIRED")
        self._validate_full_pass(lease, receipt.prepared)

    def _validate_native_algo_commit(
        self,
        desk: ProtectionDesk,
        prepared: _NativeReconAlgoPreparation
        | _NativeReconAlgoGroupPreparation
        | _NativeReconAlgoChainPreparation,
        receipt: object,
    ) -> None:
        """Actual physical custody after COMMIT, never current observer permission."""
        lease = self._physical_pass
        if (
            lease is None
            or type(receipt) is not _NativeCommittedPass
            or receipt is not lease.receipt
            or receipt.physical is not lease
            or lease.source is not self
            or lease.finalized is None
            or lease.finalized.committed is not receipt
            or receipt.writer is not self._writer
            or self._store._core is not self._writer
            or prepared.owner is not self
            or prepared.desk is not desk
            or self._desks.get(prepared.cover.trade.scope) is not desk
            or desk._checkpoint_owner is not self
            or asyncio.current_task() is not self._algo_completion
            or prepared.task is not self._algo_completion
            or not any(stage is prepared for stage in lease.algos)
            or not native_method_matches(
                self._validate_native_algo_commit,
                self,
                NativeLocalStateSource._validate_native_algo_commit,
            )
        ):
            raise NativeReconHeldError("RECON_ALGO_ACTUAL_COMMIT_RECEIPT_REQUIRED")
        self._check_native_algo_selections(lease)
        self._validate_native_algo_children(lease)
        self._validate_full_pass(lease, receipt.prepared)
        if receipt.after != lease.finalized.financial_sha256:
            raise NativeReconHeldError("RECON_ALGO_ACTUAL_COMMIT_RECEIPT_REQUIRED")

    async def _complete_native_algo_publication(self, lease: _NativePhysicalPass) -> str:  # noqa: C901, PLR0912, PLR0915 -- Preserve one actual task/lock lifetime across the closed preparation types.
        """Physical completion task owns locks, worker and installation, not its observer."""
        jobs, lock = self._owned_jobs, self._job_lock
        if jobs is None or lock is None or asyncio.current_task() is not self._algo_completion:
            raise NativeReconHeldError("RECON_ALGO_PHYSICAL_TASK_REQUIRED")
        await self._prepare_native_algo_batch(lease)
        try:
            async with lock:
                self._check()
                jobs.start(partial(self._commit_full_owned, lease), deadline_ns=lease.deadline_ns)
                result = await self._collect_native_full_physical(jobs)
                finalized = lease.finalized
                if (
                    type(result) is not str
                    or finalized is None
                    or finalized.financial_sha256 != result
                ):
                    raise NativeReconHeldError("RECON_ALGO_PHYSICAL_COMPLETION_REQUIRED")  # noqa: TRY301 -- Retain failure until physical Cover lock retirement.
                # Validate EVERY actual stage before the first no-await mutation.
                for guard in lease.absence_guards:
                    if any(close.parent is guard for close in lease.closes):
                        continue
                    guard.desk._check_native_recon_absence(guard)
                    self._validate_native_absence_commit(guard.desk, guard, lease.receipt)
                for stage in lease.algos:
                    if type(stage) is _NativeReconAlgoChainPreparation:
                        stage.desk._check_native_recon_algo_chain(stage)
                    elif type(stage) is _NativeReconAlgoGroupPreparation:
                        stage.desk._check_native_recon_algo_group(stage)
                    elif type(stage) is _NativeReconAlgoPreparation:
                        stage.desk._check_native_recon_algo(stage)
                    else:
                        raise NativeReconHeldError("RECON_ALGO_PREPARATION_TYPE_REQUIRED")  # noqa: TRY301 -- A foreign stage cannot start partial installation.
                    self._validate_native_algo_commit(stage.desk, stage, lease.receipt)
                for close in lease.closes:
                    close.desk._check_native_recon_close(close)
                    self._validate_native_close_commit(close.desk, close, lease.receipt)
                for stage in lease.algos:
                    if any(close.parent is stage for close in lease.closes):
                        continue
                    if type(stage) is _NativeReconAlgoChainPreparation:
                        stage.desk._install_native_recon_algo_chain(stage, lease.receipt)
                    elif type(stage) is _NativeReconAlgoGroupPreparation:
                        stage.desk._install_native_recon_algo_group(stage, lease.receipt)
                    elif type(stage) is _NativeReconAlgoPreparation:
                        stage.desk._install_native_recon_algo(stage, lease.receipt)
                    else:
                        raise NativeReconHeldError("RECON_ALGO_PREPARATION_TYPE_REQUIRED")  # noqa: TRY301 -- A foreign preparation cannot mint an installed image.
                for close in lease.closes:
                    close.desk._install_native_recon_close(close, lease.receipt)
                expected_images = tuple(
                    (
                        scope,
                        tuple(
                            (
                                identity,
                                next(
                                    (
                                        stage.after_image
                                        for stage in (*lease.closes, *lease.algos)
                                        if stage.cover.trade.scope == scope
                                        and stage.cover.trade.trade_id == identity
                                    ),
                                    image,
                                ),
                            )
                            for identity, image in images
                        ),
                    )
                    for scope, images in lease.captured.desk_images
                )
                if self._desk_images() != expected_images:
                    raise NativeReconHeldError("RECON_ALGO_INSTALLED_IMAGE_CHANGED")  # noqa: TRY301 -- Keep true COMMIT while holding current account publication on changed actors.
                task = asyncio.current_task()
                if task is None:
                    raise NativeReconHeldError("RECON_ALGO_PHYSICAL_TASK_REQUIRED")  # noqa: TRY301 -- Retain actual physical lock retirement on every outcome.
                lease.installed = _NativeInstalledPass(finalized, task, expected_images)
                return result
        except BaseException:
            self._checkpoint_failed = True
            raise
        finally:
            # This is the actual owned completion task, after the original
            # native callback has returned. Observer timeout never runs it.
            for close in reversed(lease.closes):
                if lease.receipt is None:
                    close.desk._abort_native_recon_close(close)
                elif lease.finalized is not None:
                    close.desk._retire_native_recon_close(close, lease.receipt)
            for stage in reversed(lease.algos):
                if any(close.parent is stage for close in lease.closes):
                    continue
                if lease.receipt is None:
                    if type(stage) is _NativeReconAlgoChainPreparation:
                        stage.desk._abort_native_recon_algo_chain(stage)
                    elif type(stage) is _NativeReconAlgoGroupPreparation:
                        stage.desk._abort_native_recon_algo_group(stage)
                    elif type(stage) is _NativeReconAlgoPreparation:
                        stage.desk._abort_native_recon_algo(stage)
                    else:
                        raise NativeReconHeldError("RECON_ALGO_PREPARATION_TYPE_REQUIRED")
                elif lease.finalized is not None:
                    if type(stage) is _NativeReconAlgoChainPreparation:
                        stage.desk._retire_native_recon_algo_chain(stage, lease.receipt)
                    elif type(stage) is _NativeReconAlgoGroupPreparation:
                        stage.desk._retire_native_recon_algo_group(stage, lease.receipt)
                    elif type(stage) is _NativeReconAlgoPreparation:
                        stage.desk._retire_native_recon_algo(stage, lease.receipt)
                    else:
                        raise NativeReconHeldError("RECON_ALGO_PREPARATION_TYPE_REQUIRED")
            for guard in reversed(lease.absence_guards):
                if any(close.parent is guard for close in lease.closes):
                    continue
                if lease.receipt is None:
                    guard.desk._abort_native_recon_absence(guard)
                elif lease.finalized is not None:
                    guard.desk._retire_native_recon_absence(guard, lease.receipt)

    async def _collect_native_full_physical(
        self, jobs: RetainedJob[str | ReconLocalState]
    ) -> str | ReconLocalState | None:
        """An explicit cancellation cannot retire a still-running original callback."""
        while True:
            try:
                return await jobs._collect()
            except asyncio.CancelledError:
                if not jobs.uncollected:
                    raise
                # Keep the SAME physical task and Cover locks. Its observer
                # normally shields it; even shutdown must drain native work.

    def _observe_native_algo_completion(self, task: asyncio.Task[str]) -> None:
        if task.cancelled() or task.exception() is not None:
            self._checkpoint_failed = True

    def _recon_policy(self) -> ReconPolicy:
        recon = self._recon
        if recon is None or recon._policy is not self._bound_policy:
            raise NativeReconHeldError("RECON_PHYSICAL_POLICY_CHANGED")
        return recon._policy

    def _desk_images(self) -> tuple[tuple[VenueScope, tuple[tuple[str, bytes], ...]], ...]:
        """Retain actual mutable cover contents, never infer them from a financial hash."""
        return tuple(
            (
                scope,
                tuple(
                    sorted(
                        (cover.binding.trade.trade_id, _cover_bytes(cover))
                        for cover in desk.covers()
                    )
                ),
            )
            for scope, desk in self._owned_desks
        )

    async def publish_pass(
        self,
        verdicts: ReconVerdicts,
        read: ReadSet,
        algos: tuple[VenueAlgo, ...],
        quarantines: tuple[Quarantine, ...],
    ) -> None:
        """Retain one actual pass through SQL completion, independently of its observer."""
        self._check()
        self._check_recon()
        captured, recon, execution = self._captured_pass, self._recon, self._execution
        task = asyncio.current_task()
        if (
            captured is None
            or recon is None
            or execution is None
            or task is None
            or captured.observation.task is not task
            or recon._pass_task is not task
            or captured.read is not read
            or captured.verdicts is not verdicts
            or self._physical_pass is not None
            or type(algos) is not tuple
            or type(quarantines) is not tuple
        ):
            raise NativeReconHeldError("RECON_ACTUAL_PUBLICATION_PASS_REQUIRED")
        execution.check_local_idle()
        physical = captured.observation.physical
        if tuple(item[1] for item in captured.algos) != verdicts.algo_updates:
            raise NativeReconHeldError("RECON_ORIGINAL_ALGO_COMPARISON_CHANGED")
        if quarantines != physical.local.quarantines:
            raise NativeReconHeldError("RECON_NATIVE_QUARANTINE_PUBLICATION_REQUIRED")
        reported_positions = (
            physical.local.positions
            if captured.projection is None
            else captured.projection.positions
        )
        # Only original issued captures with complete native closed obligations
        # can admit a missing row. DATA omission alone remains unqualified.
        self._validate_native_position_absences(captured)
        native = execution.native_composition()
        if (
            type(native) is not OmsRuntime
            or native._writer is not self._writer
            or type(native._oms) is not OMS
            or native._oms._journal is not native._journal
            or native._oms._owner is not self._writer
            or (self._journal is not None and self._journal is not native._journal)
        ):
            raise NativeReconHeldError("RECON_NATIVE_FULL_COMPOSITION_CHANGED")
        updates = {change.before.client_id: change.after for change in captured.orders}
        checkpoint = replace(
            physical.local,
            positions=reported_positions,
            tracked_keys=physical.local.tracked_keys | {row.key for row in reported_positions},
            orders=tuple(updates.get(row.client_id, row) for row in physical.local.orders),
            fill_ids=physical.local.fill_ids
            | frozenset(
                (fill.key, fill.trade_id)
                for reception in captured.receptions
                for fill in reception.fills
            ),
            quarantines=quarantines,
            algos=tuple(
                next(
                    (
                        next(
                            (
                                chain.child.selected[1]
                                for chain in captured.chains
                                if chain.parent is selected
                            ),
                            after,
                        )
                        for selected in captured.algos
                        for before, after, _evidence, _effects in (selected,)
                        if before == old
                    ),
                    old,
                )
                for old in physical.local.algos
            ),
        )
        deadline = self._checkpoint_deadline()
        self._journal = native._journal
        lease = _NativePhysicalPass(
            self, captured, native._oms, native._journal, checkpoint, deadline
        )
        self._physical_pass = lease
        jobs, lock = self._owned_jobs, self._job_lock
        if jobs is None or lock is None:
            raise NativeReconHeldError("RECON_NATIVE_LIFECYCLE_NOT_STARTED")
        try:
            await self._wait_receptions(deadline_ns=deadline)
            remaining = deadline - self._sample_now()
            if remaining <= 0:
                raise TimeoutError("RECON_PUBLICATION_OBSERVATION_EXPIRED")  # noqa: TRY301 -- Retain the actual job and sticky observer debt.
            async with asyncio.timeout(remaining / 1_000_000_000):
                self._check()
                execution.check_local_idle()
                completion = asyncio.create_task(self._complete_native_algo_publication(lease))
                self._algo_completion = completion
                completion.add_done_callback(self._observe_native_algo_completion)
                result = await asyncio.shield(completion)
                finalized = lease.finalized
                if (
                    type(result) is not str
                    or finalized is None
                    or result != finalized.financial_sha256
                ):
                    raise NativeReconHeldError("RECON_NATIVE_PUBLICATION_RESULT_CHANGED")  # noqa: TRY301 -- A changed result cannot authorize account publication.
                self._check()
                execution.check_local_idle()
                self._financial_frame(finalized.root, finalized.financial_sha256)
                if self._admission_closed:
                    raise NativeReconHeldError("RECON_PUBLISHED_ACCOUNT_PREDECESSOR_CHANGED")  # noqa: TRY301 -- Actual financial installation survives this observer refusal.
        except BaseException:
            self._observation_failed = True
            raise

    def projection_facts(self, read: ReadSet) -> AccountProjectionFacts | None:  # noqa: C901 -- Check actual account, installed physical Cover and durable effect debt together.
        """Release the once-converted facts only after current native completion."""
        from trader.sys.service.runtime_inputs import NativeBinanceProjection  # noqa: PLC0415 -- Original same-layer concrete producer, after initialization.

        self._check()
        self._check_recon()
        lease, captured, task = self._physical_pass, self._captured_pass, asyncio.current_task()
        account, execution = self._account, self._execution
        if (
            self._admission_closed
            or lease is None
            or captured is None
            or lease.captured is not captured
            or captured.read is not read
            or captured.observation.task is not task
            or lease.finalized is None
            or lease.installed is None
            or lease.receipt is not lease.finalized.committed
            or account is None
            or account._held.get((self._book, self._venue)) is not captured.account
            or account._last.get(self._book) is not captured.retained_account
            or execution is None
        ):
            raise NativeReconHeldError("RECON_CURRENT_NATIVE_ACCOUNT_PUBLICATION_REQUIRED")
        execution.check_local_idle()
        root = self._financial_frame(lease.finalized.root, lease.finalized.financial_sha256)
        if (
            root.clock is not captured.clock_cut.clock
            or root.market is not captured.market
            or self._corrected_clock.now_utc_ns() is None
        ):
            raise NativeReconHeldError("RECON_CURRENT_NATIVE_ACCOUNT_CLOCK_CONTROL_CHANGED")
        if self._desk_images() != lease.installed.images:
            raise NativeReconHeldError("RECON_CURRENT_NATIVE_ACCOUNT_PROTECTION_CHANGED")
        if any(selection[3] for stage in lease.algos for selection in stage.effect_steps) or any(
            selection[3]
            for item in captured.observation.physical.algo_pending
            for selection in item.checkpoint.effect_steps
        ):
            raise NativeReconHeldError("RECON_NATIVE_ALGO_EFFECT_RECOVERY_REQUIRED")
        current_guards = self._guard_work()
        if len(current_guards) != len(captured.guards):
            raise NativeReconHeldError("RECON_CURRENT_NATIVE_ACCOUNT_GUARDS_CHANGED")
        for (scope, current), (old_scope, old) in zip(current_guards, captured.guards, strict=True):
            if scope != old_scope or current.owner is not old.owner:
                raise NativeReconHeldError("RECON_CURRENT_NATIVE_ACCOUNT_GUARDS_CHANGED")
            for name in ("queued", "active", "uncertain", "faulted"):
                now_work, old_work = getattr(current, name), getattr(old, name)
                if len(now_work) != len(old_work) or any(
                    actual is not original
                    for actual, original in zip(now_work, old_work, strict=True)
                ):
                    raise NativeReconHeldError("RECON_CURRENT_NATIVE_ACCOUNT_GUARDS_CHANGED")
        projection = captured.projection
        if projection is None:
            return None
        owner = projection.owner
        if type(owner) is not NativeBinanceProjection or not native_method_matches(
            owner.retained_facts, owner, NativeBinanceProjection.retained_facts
        ):
            raise NativeReconHeldError("RECON_CURRENT_NATIVE_ACCOUNT_PRODUCER_CHANGED")
        facts = owner.retained_facts(read, projection.opaque)
        if facts is not projection.facts:
            raise NativeReconHeldError("RECON_CURRENT_NATIVE_ACCOUNT_FACTS_CHANGED")
        return facts

    def adopt(self, verdicts: ReconVerdicts, read: ReadSet) -> None:
        """Native mutations require the owned async pass, never this sync DATA port."""
        self._check()
        if type(verdicts) is not ReconVerdicts or type(read) is not ReadSet:
            raise TypeError("RECON_NATIVE_ADOPTION_DATA_REQUIRED")
        raise NativeReconHeldError("RECON_OWNED_ASYNC_PASS_REQUIRED")

    def update_quarantines(self, quarantines: tuple[Quarantine, ...]) -> None:
        self._check()
        if type(quarantines) is not tuple or any(
            type(row) is not Quarantine for row in quarantines
        ):
            raise TypeError("RECON_NATIVE_QUARANTINE_DATA_REQUIRED")
        raise NativeReconHeldError("RECON_OWNED_ASYNC_PASS_REQUIRED")

    def adopt_algos(self, rows: tuple[VenueAlgo, ...]) -> None:
        self._check()
        if type(rows) is not tuple or any(type(row) is not VenueAlgo for row in rows):
            raise TypeError("RECON_NATIVE_ALGO_DATA_REQUIRED")
        raise NativeReconHeldError("RECON_OWNED_ASYNC_PASS_REQUIRED")

    async def read_surviving_intents(
        self,
    ) -> tuple[tuple[VenueScope, InstrumentKey, ContractFamily, str], ...]:
        """Retain the original N13 inventory read without blocking the service loop."""
        self._check()
        if self._admission_closed:
            raise NativeReconHeldError("RECON_NATIVE_READ_ADMISSION_CLOSED")
        deadline = self._checkpoint_deadline()
        jobs, lock = self._jobs, self._job_lock
        if jobs is None or lock is None:
            raise NativeReconHeldError("RECON_NATIVE_LIFECYCLE_NOT_STARTED")
        observed: list[tuple[tuple[VenueScope, InstrumentKey, ContractFamily, str], ...]] = []

        def read() -> str:
            self._check()
            if self._sample_now() >= deadline:
                raise TimeoutError("RECON_SURVIVORS_DEADLINE_EXPIRED_BEFORE_WORK")
            result = self._read_surviving_intents(owned=True)
            observed.append(result)
            return _survivors_digest(result)

        try:
            remaining = deadline - self._sample_now()
            if remaining <= 0:
                raise TimeoutError("RECON_SURVIVORS_DEADLINE_EXPIRED")  # noqa: TRY301 -- Keep sticky observer debt and original exception.
            async with asyncio.timeout(remaining / 1_000_000_000), lock:
                self._check()
                jobs.start(read, deadline_ns=deadline)
                digest = await jobs.collect(deadline_ns=deadline)
                self._check()
                if len(observed) != 1 or digest != _survivors_digest(observed[0]):
                    raise NativeReconHeldError("RECON_SURVIVORS_RESULT_CHANGED")  # noqa: TRY301 -- Actual callback result only.
                return observed[0]
        except BaseException:
            self._observation_failed = True
            raise

    def surviving_intents(
        self,
    ) -> tuple[tuple[VenueScope, InstrumentKey, ContractFamily, str], ...]:
        return self._read_surviving_intents(owned=False)

    def _read_surviving_intents(
        self, *, owned: bool
    ) -> tuple[tuple[VenueScope, InstrumentKey, ContractFamily, str], ...]:
        self._check()  # The same sticky debt must refuse before any observer lock wait.
        with self._lock, self._repository._publication:
            self._check()
            inventory = (
                self._native._inventory_owned(self._book, self._venue, self._repository._digest)
                if owned
                else self._native.inventory(self._book, self._venue, self._repository._digest)
            )
            self._check()
            result: set[tuple[VenueScope, InstrumentKey, ContractFamily, str]] = set()
            for row in inventory.ownership.intents:
                if row.venue_id is not self._venue:
                    continue
                clients = {
                    dispatch.client_id
                    for dispatch in inventory.ownership.dispatches
                    if dispatch.intent_id == row.intent_id
                }
                matching = tuple(order for order in inventory.orders if order.client_id in clients)
                if not matching:
                    raise NativeReconHeldError("RECON_SURVIVING_INTENT_FAMILY_REQUIRED")
                result.update(
                    (order.scope, order.key, order.family, row.intent_id) for order in matching
                )
            return tuple(
                sorted(result, key=lambda item: (item[1].segment.value, item[1].symbol, item[3]))
            )

    def close(self) -> None:
        with self._lock:
            self._admission_closed = True
            if self._pass_retirement is not None and not self._pass_retirement.done():
                raise NativeReconHeldError("RECON_NATIVE_PASS_RETIREMENT_REQUIRED")
            if self._reception_flush_task is not None and not self._reception_flush_task.done():
                raise NativeReconHeldError("RECON_NATIVE_RECEPTION_REAP_REQUIRED")
            if self._algo_completion is not None and not self._algo_completion.done():
                raise NativeReconHeldError("RECON_NATIVE_ALGO_COMPLETION_REQUIRED")
            if self._owned_jobs is not None and not self._owned_jobs.physical_reaped:
                raise NativeReconHeldError("RECON_NATIVE_SOURCE_REAP_REQUIRED")
            self._closed = True  # Borrowed native owners remain open.


def _native_repair_routes(
    children: tuple[RepairExecutor, ...],
) -> tuple[tuple[VenueScope, RepairExecutor], ...]:
    """Bind routing only from the actual sealed Engine actors of one native venue."""
    if type(children) is not tuple or not children:
        raise NativeReconHeldError("RECON_NATIVE_REPAIR_CHILDREN_REQUIRED")
    routes: list[tuple[VenueScope, RepairExecutor]] = []
    root: ExecEngine | None = None
    for child in children:
        if type(child) is not RepairExecutor:
            raise NativeReconHeldError("RECON_ACTUAL_REPAIR_CHILD_REQUIRED")
        engine, desk = child._writer, child._desk
        if (
            type(engine) is not ExecEngine
            or type(desk) is not ProtectionDesk
            or desk._writer is not engine
            or child._clock is not engine._clock
            or desk._clock is not engine._clock
            or type(engine._settlement) is not AsyncOmsRuntime
            or type(engine._orders) is not NativeOrderRecords
            or engine._machine_port is not engine._orders
        ):
            raise NativeReconHeldError("RECON_NATIVE_REPAIR_ENGINE_REQUIRED")
        engine._orders.check_engine(engine)
        if not engine._settlement._registration_closed:
            raise NativeReconHeldError("RECON_SEALED_REPAIR_ACTORS_REQUIRED")
        if root is None:
            root = engine
        if (
            engine._clock is not root._clock
            or engine._journal is not root._journal
            or engine._orders is not root._orders
            or engine._settlement is not root._settlement
        ):
            raise NativeReconHeldError("RECON_SHARED_REPAIR_ROOT_REQUIRED")
        routes.append((engine._writes.scope, child))
    return tuple(routes)


def bind_native_repair_scopes(children: tuple[RepairExecutor, ...]) -> RepairExecutor:
    """Bind the actual native service owners, not caller routing facts as authority."""
    routes = _native_repair_routes(children)
    first = children[0]
    first.bind_scopes(routes)
    return first


def _check_native_repair_scopes(repairs: RepairExecutor) -> None:
    captured = repairs._scoped
    if captured is None:
        raise NativeReconHeldError("RECON_NATIVE_REPAIR_ROUTES_REQUIRED")
    routes = _native_repair_routes(tuple(row[1] for row in captured))
    if len(routes) != len(captured) or any(
        scope != actual_scope
        or child is not actual_child
        or child._writer is not writer
        or child._desk is not desk
        or child._scope_parent is not repairs
        for (scope, child), (actual_scope, actual_child, writer, desk) in zip(
            routes, captured, strict=True
        )
    ):
        raise NativeReconHeldError("RECON_NATIVE_REPAIR_ROUTES_CHANGED")


class NativeReconRuntime:
    """Concrete per-lane objects consumed by the actual aggregate startup owner.

    Construction is held and grants no restoration. The owned native adoption
    path must complete before the existing lane can release any entry refusal.
    """

    def __init__(  # noqa: PLR0913 -- Existing Recon ports remain explicit real producers.
        self,
        settings: Settings,
        store: ExecutionStoreRuntime,
        financial: DurableRiskPublication,
        machine: OrderMachineRepository,
        *,
        book: RiskBook,
        venue_id: VenueId,
        reads: Mapping[ContractVenue, VenueReads],
        corrected: CorrectedTime | None = None,
        boot_id: str,
        desk: ProtectionDesk | tuple[ProtectionDesk, ...],
        repairs: RepairExecutor,
        account: RetainedAccountReader,
        sent_status: GuardSentStatus | None = None,
        permissions: PermissionSource | None = None,
        streams: Mapping[ContractVenue, StreamControl] | None = None,
        rate: RateState | None = None,
        projection: ProjectionFacts | None = None,
        history_start_ms: int | None = None,
        live_void: LiveAuthorizationVoid | None = None,
        terms: TermsSink | None = None,
    ) -> None:
        desks = (desk,) if type(desk) is ProtectionDesk else desk
        if (
            type(settings) is not Settings
            or type(desks) is not tuple
            or not desks
            or any(type(item) is not ProtectionDesk for item in desks)
            or len({id(item) for item in desks}) != len(desks)
        ):
            raise TypeError("RECON_ACTUAL_SETTINGS_DESK_REQUIRED")
        if (
            type(repairs) is not RepairExecutor
            or repairs._clock is not store.clock
            or any(item._clock is not store.clock for item in desks)
            or len(repairs.desks) != len(desks)
            or any(not any(actual is item for actual in repairs.desks) for item in desks)
            or machine.boot_id != boot_id
        ):
            raise NativeReconHeldError("RECON_NATIVE_LANE_BINDING_REFUSED")
        if repairs._scoped is None:
            if len(desks) != 1:
                raise NativeReconHeldError("RECON_SCOPED_REPAIRS_REQUIRED")
            bind_native_repair_scopes((repairs,))
        _check_native_repair_scopes(repairs)
        self._settings, self._store = settings, store
        self._desks, self.repairs = desks, repairs
        self.local = NativeLocalStateSource(store, financial, machine, book=book, venue_id=venue_id)
        keys = ReconKeys.from_settings(
            settings,
            settle_window_ms=_registered_int(settings, "exec.settle_window_ms"),
            indeterminate_recheck_ms=_registered_int(settings, "exec.indeterminate.recheck_ms"),
            reduce_only_attempts=_registered_int(settings, "exec.retry.reduce_only_attempts"),
        )
        if (
            type(account) is not RetainedAccountReader
            or account._clock is not store.clock
            or account._max_age_ns != keys.account_max_age_ms * 1_000_000
            or account.venue is not venue_id
        ):
            raise NativeReconHeldError("RECON_REGISTRY_ACCOUNT_BINDING_REFUSED")
        self.account = account
        self.recon = Recon(
            book=book,
            venue_id=venue_id,
            reads=reads,
            clock=store.clock,
            corrected=self.local if corrected is None else corrected,
            local=self.local,
            keys=keys,
            boot_id=boot_id,
            repairs=repairs,
            reports=ReconciliationRepository(self.local._writer),
            sent_status=sent_status,
            permissions=permissions,
            streams=streams,
            rate=rate,
            projection=projection,
            account=self.account,
            history_start_ms=history_start_ms,
            live_void=live_void,
            terms=terms,
            async_local=self.local,
        )
        self.local.bind_recon(self.recon, self.account, settings=settings)
        self.lane = ReconStartLane(self.recon, repairs)

    @property
    def desks(self) -> tuple[ProtectionDesk, ...]:
        return self._desks

    @property
    def desk(self) -> ProtectionDesk:
        if len(self._desks) != 1:
            raise NativeReconHeldError("RECON_EXPLICIT_SCOPED_DESK_REQUIRED")
        return self._desks[0]

    async def start(self, *, execution: AsyncOmsRuntime) -> None:
        if self.repairs._scoped is None:
            if len(self._desks) != 1:
                raise NativeReconHeldError("RECON_SCOPED_REPAIRS_REQUIRED")
            bind_native_repair_scopes((self.repairs,))
        if len(self.repairs.desks) != len(self._desks) or any(
            not any(actual is desk for actual in self.repairs.desks) for desk in self._desks
        ):
            raise NativeReconHeldError("RECON_NATIVE_REPAIR_DESKS_CHANGED")
        for desk in self._desks:
            self.local.bind_desk(desk, execution=execution)
        await self.local.start(self._settings)

    async def tick(self) -> None:
        await self.recon.tick()

    async def close(self) -> None:
        await self.local.quiesce()


def _survivors_digest(
    rows: tuple[tuple[VenueScope, InstrumentKey, ContractFamily, str], ...],
) -> str:
    # Closed observation bytes, not a permission or adoption receipt.
    encoded = canonical_bytes(
        [
            [
                scope.book.value,
                scope.venue_id.value,
                scope.segment.value,
                key.segment.value,
                key.symbol,
                family.value,
                intent,
            ]
            for scope, key, family, intent in rows
        ]
    )
    return sha256(encoded).hexdigest()


def _registered_int(settings: Settings, name: str) -> int:
    matches = tuple(key for key in REGISTERED_KEYS if key.name == name)
    if len(matches) != 1:
        raise NativeReconHeldError("RECON_REGISTERED_SETTING_REQUIRED")
    value = settings.get(matches[0])
    if type(value) is not int:
        raise NativeReconHeldError("RECON_REGISTERED_SETTING_REQUIRED")
    return value


_COVER_CODEC = TypeAdapter(Cover)


def _cover_bytes(cover: Cover) -> bytes:
    if type(cover) is not Cover:
        raise TypeError("RECON_ACTUAL_COVER_REQUIRED")
    data = canonical_bytes(loads_strict(_COVER_CODEC.dump_json(cover)))
    copied = _COVER_CODEC.validate_json(data, strict=True)
    if canonical_bytes(loads_strict(_COVER_CODEC.dump_json(copied))) != data:
        raise NativeReconHeldError("RECON_NATIVE_COVER_CODEC_CHANGED")
    return data


def _native_read_graph(
    recon: Recon,
) -> tuple[
    tuple[
        ContractVenue,
        BinanceReconReads,
        SboxGateReader,
        NativeReadOpener,
        NativeImageChannelProfile,
    ],
    ...,
]:
    """Capture real keyless producers; an adapter-shaped DATA callback cannot stand in."""
    graph = []
    for segment, reader in recon._reads.items():
        if type(reader) is not BinanceReconReads:
            raise NativeReconHeldError("RECON_NATIVE_READ_PRODUCER_REQUIRED")
        gate = reader._reader
        if type(gate) is not SboxGateReader:
            raise NativeReconHeldError("RECON_NATIVE_KEYLESS_READER_REQUIRED")
        opener = gate._opener
        if type(opener) is not NativeReadOpener:
            raise NativeReconHeldError("RECON_NATIVE_READ_OPENER_REQUIRED")
        profile = opener._source
        if type(profile) is not NativeImageChannelProfile:
            raise NativeReconHeldError("RECON_NATIVE_READ_PROFILE_SOURCE_REQUIRED")
        graph.append((segment, reader, gate, opener, profile))
    return tuple(graph)


_NATIVE_ALGO_SELECTION_CHECK = NativeLocalStateSource._check_native_algo_selections
_NATIVE_CHILD_CAPTURE = NativeLocalStateSource._capture_native_algo_children
_NATIVE_CHILD_REDUCER = apply_algo_evidence
_NATIVE_CHILD_VALIDATE = NativeLocalStateSource._validate_native_algo_children


# Original class-defined producer functions, captured before any caller binding.
_SOURCE_ORIGINAL_CAPTURE_FILLS = NativeLocalStateSource.capture_fills
_SOURCE_ORIGINAL_CAPTURE_PASS = NativeLocalStateSource.capture_pass
_SOURCE_ORIGINAL_RETIRE_PASS = NativeLocalStateSource.retire_pass
_SOURCE_ORIGINAL_PREPARE_NATIVE_PROJECTION = NativeLocalStateSource._prepare_native_projection
_SOURCE_ORIGINAL_CAPTURE_GUARD_BINDING = NativeLocalStateSource._capture_guard_binding
_SOURCE_ORIGINAL_GUARD_WORK = NativeLocalStateSource._guard_work
_SOURCE_ORIGINAL_QUERY_ORDERS = NativeLocalStateSource._query_orders
_SOURCE_ORIGINAL_FLUSH_RECEPTIONS_OWNED = NativeLocalStateSource._flush_receptions_owned
_SOURCE_ORIGINAL_WAIT_RECEPTIONS = NativeLocalStateSource._wait_receptions
_SOURCE_ORIGINAL_PUBLISH_PASS = NativeLocalStateSource.publish_pass
_SOURCE_ORIGINAL_PROJECTION_FACTS = NativeLocalStateSource.projection_facts
_SOURCE_ORIGINAL_VERIFY_FULL_OWNER = NativeLocalStateSource._verify_full_owner
_SOURCE_ORIGINAL_VALIDATE_FULL_PASS = NativeLocalStateSource._validate_full_pass
_SOURCE_ORIGINAL_PUBLISH_FULL_OWNED = NativeLocalStateSource._publish_full_owned
_SOURCE_ORIGINAL_COMMIT_FULL_OWNED = NativeLocalStateSource._commit_full_owned
_SOURCE_ORIGINAL_RECON_POLICY = NativeLocalStateSource._recon_policy
_SOURCE_ORIGINAL_DESK_IMAGES = NativeLocalStateSource._desk_images
_SOURCE_ORIGINAL_FINANCIAL_FRAME = NativeLocalStateSource._financial_frame
_SOURCE_ORIGINAL_CORRECTED_UTC_NS = NativeLocalStateSource.corrected_utc_ns
_SOURCE_ORIGINAL_CAPTURE_CLOCK_CUT = NativeLocalStateSource.capture_clock_cut
_SOURCE_ORIGINAL_PREPARE_NATIVE_ALGO_BATCH = NativeLocalStateSource._prepare_native_algo_batch
_SOURCE_ORIGINAL_COMPLETE_NATIVE_ALGO_PUBLICATION = (
    NativeLocalStateSource._complete_native_algo_publication
)
_SOURCE_ORIGINAL_VALIDATE_NATIVE_ALGO_COMMIT = NativeLocalStateSource._validate_native_algo_commit
_SOURCE_ORIGINAL_COLLECT_NATIVE_FULL_PHYSICAL = NativeLocalStateSource._collect_native_full_physical
_SOURCE_ORIGINAL_OBSERVE_NATIVE_ALGO_COMPLETION = (
    NativeLocalStateSource._observe_native_algo_completion
)
_SOURCE_ORIGINAL_LOAD_NATIVE_COVER_CENSUS = NativeLocalStateSource._load_native_cover_census
_SOURCE_ORIGINAL_RESTORE_NATIVE_COVERS = NativeLocalStateSource._restore_native_covers
_SOURCE_ORIGINAL_VALIDATE_NATIVE_COVER_RESTORE = (
    NativeLocalStateSource._validate_native_cover_restore
)
_SOURCE_ORIGINAL_NATIVE_COVER_PROJECTION = NativeLocalStateSource._native_cover_projection
_SOURCE_ORIGINAL_CAPTURE_POSITION_ABSENCES = (
    NativeLocalStateSource._capture_native_position_absences
)
_SOURCE_ORIGINAL_VALIDATE_POSITION_ABSENCES = (
    NativeLocalStateSource._validate_native_position_absences
)
_SOURCE_ORIGINAL_CLOSED_POSITION_OBLIGATIONS = (
    NativeLocalStateSource._closed_native_position_obligations
)
_SOURCE_ORIGINAL_VALIDATE_ABSENCE_COMMIT = NativeLocalStateSource._validate_native_absence_commit

_SOURCE_ORIGINAL_CAPTURE_CLOSE_CONTEXTS = NativeLocalStateSource._capture_native_close_contexts
_SOURCE_ORIGINAL_VALIDATE_CLOSE_CAPTURES = NativeLocalStateSource._validate_native_close_captures
_SOURCE_ORIGINAL_VALIDATE_CLOSE_CONTEXT = NativeLocalStateSource._validate_native_close_context
_SOURCE_ORIGINAL_VALIDATE_CLOSE_COMMIT = NativeLocalStateSource._validate_native_close_commit

_SOURCE_ORIGINAL_PREPARE_CLOSE_DATA = NativeLocalStateSource._prepare_native_close_data

_SOURCE_ORIGINAL_CHECK_CLOSE_PREPARATIONS = NativeLocalStateSource._check_native_close_preparations

_SOURCE_ORIGINAL_REQUIRE_CLOSED_COVER_PROOF = (
    NativeLocalStateSource._require_native_closed_cover_proof
)


# Defining original Source issuer, required by the concrete SYSTEM adapter.
_SOURCE_ORIGINAL_VALIDATE_SYSTEM_QUERY_CONTEXT = (
    NativeLocalStateSource._validate_native_system_query_context
)
_SOURCE_SYSTEM_QUERY_OPERATIONS = (
    NativeLocalStateSource._check_native_system_query,
    NativeLocalStateSource._native_system_order_cover,
    _SOURCE_ORIGINAL_VALIDATE_SYSTEM_QUERY_CONTEXT,
    NativeLocalStateSource._validate_native_system_query_captures,
    NativeLocalStateSource._capture_native_system_trade_fills,
    NativeLocalStateSource._validate_native_system_trade_fills,
    NativeLocalStateSource._capture_native_historical_system_trade_fills,
    NativeLocalStateSource._validate_native_historical_system_trade_fills,
)


def _check_native_historical_system_fill_definitions() -> None:
    """Fixed defining Source DATA surfaces before any constructor or getter."""
    namespace = _SOURCE_HISTORY_FILL_NAMESPACE
    if (
        namespace is not globals()
        or namespace.get("_check_native_historical_system_fill_definitions")
        is not _SOURCE_HISTORY_FILL_CHECK
        or _SOURCE_HISTORY_FILL_CHECK.__code__ is not _SOURCE_HISTORY_FILL_CHECK_CODE
        or _SOURCE_HISTORY_FILL_CHECK.__globals__ is not namespace
        or namespace.get("_check_native_trade_fill_history_definitions")
        is not _SOURCE_HISTORY_STORE_CHECK
    ):
        raise NativeReconHeldError("RECON_HISTORY_CLOSE_ORIGINAL_SOURCE_CHANGED")
    _SOURCE_HISTORY_STORE_CHECK()
    for name, kind, mro, fields, methods in _SOURCE_HISTORY_FILL_DEFINITIONS:
        if namespace.get(name) is not kind or kind.__mro__ != mro:
            raise NativeReconHeldError("RECON_HISTORY_CLOSE_ORIGINAL_SOURCE_CHANGED")
        actual = vars(kind)
        if any(
            actual.get(name, _SOURCE_HISTORY_FILL_ABSENT) is not value for name, value in fields
        ):
            raise NativeReconHeldError("RECON_HISTORY_CLOSE_ORIGINAL_SOURCE_CHANGED")
        if any(
            function.__code__ is not code or function.__globals__ is not original_globals
            for function, code, original_globals in methods
        ):
            raise NativeReconHeldError("RECON_HISTORY_CLOSE_ORIGINAL_SOURCE_CHANGED")


_SOURCE_HISTORY_FILL_NAMESPACE = globals()
_SOURCE_HISTORY_FILL_ABSENT = object()
_SOURCE_HISTORY_FILL_CHECK = _check_native_historical_system_fill_definitions
_SOURCE_HISTORY_FILL_CHECK_CODE = _SOURCE_HISTORY_FILL_CHECK.__code__
_SOURCE_HISTORY_STORE_CHECK = _check_native_trade_fill_history_definitions
_SOURCE_HISTORY_FILL_DEFINITIONS = tuple(
    (
        kind.__name__,
        kind,
        kind.__mro__,
        tuple((name, vars(kind).get(name, _SOURCE_HISTORY_FILL_ABSENT)) for name in fields),
        tuple(
            (value, value.__code__, value.__globals__)
            for name, value in vars(kind).items()
            if name in fields and type(value) is FunctionType
        ),
    )
    for kind, fields in (
        (
            _NativeHistoricalSystemTradeFill,
            (
                "source",
                "task",
                "system_context",
                "fill",
                "reception",
                "row",
                "histories",
                "__init__",
                "__new__",
                "__getattribute__",
                "__getattr__",
                "__hash__",
                "__eq__",
                "__setattr__",
                "__delattr__",
                "__slots__",
                "__dict__",
            ),
        ),
        (
            _NativeCloseContext,
            (
                "source",
                "task",
                "observation",
                "read",
                "clock_cut",
                "projection",
                "desk",
                "cover",
                "position_packet",
                "position",
                "evidence",
                "fills",
                "system_fills",
                "historical_fills",
                "__init__",
                "__new__",
                "__getattribute__",
                "__getattr__",
                "__hash__",
                "__eq__",
                "__setattr__",
                "__delattr__",
                "__slots__",
                "__dict__",
            ),
        ),
    )
)
