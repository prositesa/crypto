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
from http import HTTPStatus
from threading import Lock, RLock, get_ident
from typing import TYPE_CHECKING, cast

from pydantic import TypeAdapter

from trader.adapters.base.sbox_verbs import SboxGateReader, WriteStatusKind
from trader.adapters.binance.recon_reads import BinanceReconReads
from trader.agent.brain.management import ManagementReviewDelivery
from trader.config.keys import RECON_ACCOUNT_MAX_AGE_MS, REGISTERED_KEYS
from trader.config.settings import Settings
from trader.execution.engine import ExecEngine
from trader.execution.oms import OMS
from trader.execution.protection import Cover, ProtectionDesk, TradeBinding, system_envelope
from trader.recon.recon import Recon, ReconKeys
from trader.recon.repairs import RepairExecutor
from trader.risk.durable_repository import DurableRiskRepository, _issue_native_recon_store
from trader.risk.inputs import RepositoryClock
from trader.risk.memory_store import AdmissionStamp, EvaluationRequest, RecheckRequest, Stale
from trader.risk.recovered_management import RecoveredRiskPacket
from trader.risk.virtual_account import _owned_reading
from trader.store.journal_db import DbJournal
from trader.store.repos.execution import IntentRepository
from trader.store.repos.order_machine import OrderMachineRepository
from trader.store.repos.primary_recovery import (
    invalidate_account_position_evidence,
    record_account_position_captured,
)
from trader.store.repos.recon_runtime import (
    NativeProtectionImage,
    NativeProtectionSnapshot,
    NativeReconRepository,
)
from trader.store.repos.reconciliation import ReconciliationRepository
from trader.store.runtime import ExecutionStoreRuntime
from trader.store.writer_thread import WriterThread
from trader.sys.service.brain_account_context import ContextIdentity
from trader.sys.service.oms_runtime import AsyncOmsRuntime
from trader.sys.service.order_records import NativeOrderRecords
from trader.sys.service.recovered_management import RecoveredManagementPackSource
from trader.sys.service.recovered_risk_source import (
    read_fresh_recovered_risk_snapshot as read_recovered_risk_snapshot,
)
from trader.sys.service.retained_job import RetainedJob
from trader.sys.service.risk_wiring import DurableRiskPublication
from trader.sys.service.sbox_channel import NativeImageChannelProfile, NativeReadOpener
from trader.sys.venues.registry import RetainedAccountReader
from trader.sys.venues.start import ReconStartLane
from trader_domain.brain_management import ManagementPack, management_scope_of
from trader_domain.brain_records import ManagementReviewRecordV2
from trader_domain.brain_wire import ManagementCallRequest, request_sha256
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.contract_family import ContractFamily, ContractVenue, QuantityUnit
from trader_domain.exchange_models import MarginType, Side
from trader_domain.exec_ids import ClientIdRole, DispatchPurpose, Ownership
from trader_domain.exec_journal import DispatchRecord
from trader_domain.exec_machine import (
    TERMINAL,
    TradeAction,
    TradeCommandEvidence,
    TradeFillEvidence,
    TradeRecord,
    TradeState,
    trade_step,
)
from trader_domain.exec_plan import PlanFacts
from trader_domain.management_horizon import ManagementOperationHorizonV1
from trader_domain.recon_model import (
    CapturedRead,
    ClientBinding,
    Quarantine,
    ReadSet,
    ReconLocalState,
    ReconVerdicts,
)
from trader_domain.recovered_management import RecoveredManagementRequest
from trader_domain.recovered_primary import (
    PrimaryRecoveryError,
    RecoveredPrimary,
    RecoveredWorkingStop,
    recover_account,
    recover_primary,
)
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_inputs import InstrumentRiskSpec
from trader_domain.risk_intent import NEW_TRADE, RiskBook, parse_intent_json
from trader_domain.risk_replay import decode_decision_context
from trader_domain.risk_verdict import ApprovedOrderIntent
from trader_domain.venue_models import (
    ConfigKind,
    OrderRequest,
    VenueAlgo,
    VenueConfig,
    VenueFill,
    VenuePosition,
    VenueResult,
    VenueScope,
)
from trader_domain.venues import InstrumentKey, VenueId, require_binance_segment

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from trader.agent.brain.runtime import BrainJob, BrainRuntime, CallReceipt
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
    from trader.risk.memory_store import DecisionReceipt
    from trader.store.connection import WriterConnection
    from trader.sys.service.brain_account_context import ContextIdentityReader
    from trader_domain.account_position_freshness import AccountPositionFreshnessSnapshot
    from trader_domain.exec_machine import OrderRecord
    from trader_domain.exec_publication import PreparedReconPublication
    from trader_domain.recovered_primary import RecoveredAccountPosition
    from trader_domain.venue_ports import VenueReads


class NativeReconHeldError(ValueError):
    """A genuine native prerequisite is unavailable or changed."""


type _NativeJobResult = (
    str | ReconLocalState | ManagementPack | RecoveredRiskPacket | ContextIdentity
)

_UNBOUND_CONTEXT_IDENTITY = object()
_STARTED_UNBOUND_CONTEXT_IDENTITY = object()
_UNKNOWN_CONTEXT_IDENTITY = "RECON_ACCOUNT_CONTEXT_IDENTITY_UNKNOWN"


def _native_leverage(value: Decimal | None) -> int | None:
    if value is None:
        return None
    if not value.is_finite() or value != value.to_integral_value():
        raise NativeReconHeldError("RECON_NATIVE_LEVERAGE_NOT_INTEGRAL")
    return int(value)


@dataclass(frozen=True, slots=True)
class _NativeFirstCover:
    desk: ProtectionDesk
    cover: Cover
    financial_before: str
    restored: bool = False


@dataclass(frozen=True, slots=True, eq=False)
class _NativeFillReceipt:
    source: NativeLocalStateSource
    task: asyncio.Task[object]
    reader: BinanceReconReads
    result: VenueResult[tuple[VenueFill, ...]]
    received_mono_ns: int


@dataclass(slots=True, eq=False)
class _NativeAdoption:
    """One original captured pass retained by its actual native worker."""

    task: asyncio.Task[object]
    local: ReconLocalState
    verdicts: ReconVerdicts
    read: ReadSet
    fills: tuple[VenueFill, ...]
    deadline_ns: int
    financial_before: str
    recovered: tuple[RecoveredPrimary, ...] = ()


@dataclass(frozen=True, slots=True)
class ManagementCaptureReceipt:
    """One original packet; expiration is sampled and never grants delivery."""

    horizon: ManagementOperationHorizonV1
    producer_ref: str
    pack: ManagementPack
    expired: bool


@dataclass(slots=True)
class _ManagementCapture:
    horizon: ManagementOperationHorizonV1
    producer_ref: str
    bridge: asyncio.Future[_NativeJobResult]
    expired: bool = False
    submission_attempted: bool = False
    submission_runtime: BrainRuntime | None = None
    submission_job: BrainJob | None = None
    submission_future: asyncio.Future[CallReceipt] | None = None


@dataclass(frozen=True, slots=True)
class _RecoveredRiskCapture:
    request: RecoveredManagementRequest
    expected: AdmissionStamp
    identity: ContextIdentityReader
    bridge: asyncio.Future[_NativeJobResult]


@dataclass(slots=True)
class _ManagementIntakeCapture:
    delivery: ManagementReviewDelivery
    bridge: asyncio.Future[_NativeJobResult]
    deadline_ns: int
    observed: bool = False


class NativeLocalStateSource:
    """One book/venue bound to the actual opened Store and financial publication.

    Native observations and completed Recon query/fill adoption share the same
    Store, retained pass and FULL financial publisher. Neither grants readiness.
    """

    def __init__(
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
        self._repository, self._financial_store = financial.repository, financial._store
        self._machine, self._book, self._venue = machine, book, venue_id
        self._boot_id = machine.boot_id
        self._clock_source = self._repository.clock_source()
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
        self._read_graph: tuple[tuple[ContractVenue, BinanceReconReads], ...] = ()
        self._execution: AsyncOmsRuntime | None = None
        self._settings: Settings | None = None
        self._report_wait_ms: int | None = None
        self._jobs: RetainedJob[_NativeJobResult] | None = None
        self._owned_jobs: RetainedJob[_NativeJobResult] | None = None
        self._management_capture: _ManagementCapture | None = None
        self._recovered_risk_capture: _RecoveredRiskCapture | None = None
        self._management_intake: _ManagementIntakeCapture | None = None
        self._context_identity_reader: object = _UNBOUND_CONTEXT_IDENTITY
        self._account_observer: asyncio.Task[object] | None = None
        self._account_domain_before: ContextIdentity | None = None
        self._job_pool: ThreadPoolExecutor | None = None
        self._job_lock: asyncio.Lock | None = None
        self._last_now = -1
        self._adopting: _NativeAdoption | None = None
        self._native = NativeReconRepository(intents, machine, timeout_ms=self._budget)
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
        native = self._native
        if (
            type(self._writer) is not WriterThread
            or self._writer.closed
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
        ):
            raise NativeReconHeldError("RECON_NATIVE_REPOSITORY_OWNER_CHANGED")

    def _check(self) -> None:
        self._check_desks()
        if self._closed:
            raise NativeReconHeldError("RECON_NATIVE_SOURCE_CLOSED")
        if self._observation_failed:
            raise NativeReconHeldError("RECON_NATIVE_READ_UNCONFIRMED")
        if self._checkpoint_failed:
            raise NativeReconHeldError("RECON_PROTECTION_CHECKPOINT_UNCONFIRMED")
        if (
            self._store.clock is not self._clock
            or self._writer.clock is not self._clock
            or self._store._core is not self._writer
            or type(self._store.journal_timeout_ms) is not int
            or self._store.journal_timeout_ms != self._budget
            or self._financial.repository is not self._repository
            or self._financial._store is not self._financial_store
            or self._financial_store.owner is not self._writer
            or self._repository.clock_source() is not self._clock_source
            or self._clock_source._clock is not self._clock
            or self._machine.owner is not self._writer
            or self._machine.clock is not self._clock
            or self._machine.boot_id != self._boot_id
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
        if jobs is not None and (
            type(jobs) is not RetainedJob
            or jobs._clock is not self._clock
            or type(jobs._wait_ms) is not int
            or jobs._wait_ms != self._report_wait_ms
            or type(jobs._pool) is not ThreadPoolExecutor
            or jobs._pool is not self._job_pool
        ):
            raise NativeReconHeldError("RECON_NATIVE_JOB_BINDING_CHANGED")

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
        for segment, reader in self._read_graph:
            if (
                recon._reads.get(segment) is not reader
                or reader._clock is not self._clock
                or (reader.scope.book, reader.scope.venue_id, reader.scope.segment)
                != (self._book, self._venue, segment)
            ):
                raise NativeReconHeldError("RECON_NATIVE_READ_GRAPH_CHANGED")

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

    def bind_context_identity_reader(self, reader: ContextIdentityReader | None) -> None:
        """Bind the existing Core identity owner before the first account observation."""
        self._check()
        if self._context_identity_reader is not _UNBOUND_CONTEXT_IDENTITY:
            raise NativeReconHeldError("RECON_ACCOUNT_IDENTITY_BINDING_REFUSED")
        self._context_identity_reader = reader

    def begin_account_observation(self) -> ContextIdentityReader | None:
        """Mark the original pass before its first mode read without performing I/O."""
        self._check()
        task = asyncio.current_task()
        if task is None or self._recon is None or task is not self._recon._pass_task:
            raise NativeReconHeldError("RECON_ACCOUNT_OBSERVATION_OWNER_REQUIRED")
        if self._context_identity_reader is _UNBOUND_CONTEXT_IDENTITY:
            self._context_identity_reader = _STARTED_UNBOUND_CONTEXT_IDENTITY
        self._account_observer = task
        self._account_domain_before = None
        reader = self._context_identity_reader
        if reader is _STARTED_UNBOUND_CONTEXT_IDENTITY or reader is None:
            return None
        return cast("ContextIdentityReader", reader)

    async def sample_account_observation_identity(
        self, reader: ContextIdentityReader, *, deadline_ns: int
    ) -> ContextIdentity | None:
        """Measure the bound reader on the existing worker before the original mode read."""
        self._check()
        jobs = self._jobs
        if (
            jobs is None
            or reader is not self._context_identity_reader
            or asyncio.current_task() is not self._account_observer
            or jobs.uncollected
        ):
            raise NativeReconHeldError("RECON_ACCOUNT_IDENTITY_SAMPLE_REFUSED")

        def measure() -> ContextIdentity | str:
            try:
                return reader.measure()
            except (OSError, RuntimeError):
                return _UNKNOWN_CONTEXT_IDENTITY

        jobs.start(measure, deadline_ns=deadline_ns)
        bridge = jobs._bridge
        if bridge is None:
            raise NativeReconHeldError("RECON_ACCOUNT_IDENTITY_BRIDGE_REQUIRED")
        try:
            if not bridge.done():
                async with asyncio.timeout(jobs._seconds(deadline_ns)):
                    await asyncio.shield(bridge)
        finally:
            if bridge.done():
                async with jobs._collect_lock:
                    if jobs._bridge is bridge:
                        failure = bridge.exception()
                        if failure is not None:
                            jobs._last_error = type(failure).__name__
                        jobs._forget()
        result = bridge.result()
        if type(result) is ContextIdentity and result.boot_id == self._boot_id:
            self._account_domain_before = result
            return result
        if self._recon is not None:
            self._recon.incidents.append("RECON_ACCOUNT_IDENTITY_UNAVAILABLE")
        return None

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
        self._settings, self._report_wait_ms = settings, wait
        self._jobs = RetainedJob[_NativeJobResult](self._clock, wait_ms=wait)
        self._owned_jobs = self._jobs
        self._job_pool = self._jobs._pool
        self._job_lock = asyncio.Lock()

    async def capture_management_pack(
        self,
        *,
        producer: RecoveredManagementPackSource,
        producer_ref: str,
        horizon: ManagementOperationHorizonV1,
        identity: ContextIdentityReader,
    ) -> ManagementCaptureReceipt:
        """Capture once on the existing worker under the caller's original deadline."""
        self._check()
        jobs = self._jobs
        if self._admission_closed or jobs is None:
            raise NativeReconHeldError("RECON_MANAGEMENT_OWNER_UNAVAILABLE")
        if (
            type(producer) is not RecoveredManagementPackSource
            or producer._store is not self._store
            or producer._financial is not self._financial
            or producer._machine is not self._machine
            or producer._settings is not self._settings
            or producer._scope.book is not self._book
            or producer._scope.venue_id is not self._venue
            or (
                self._context_identity_reader is not _UNBOUND_CONTEXT_IDENTITY
                and self._context_identity_reader is not _STARTED_UNBOUND_CONTEXT_IDENTITY
                and identity is not self._context_identity_reader
            )
        ):
            raise NativeReconHeldError("RECON_MANAGEMENT_PRODUCER_OWNER_REQUIRED")
        if (
            type(producer_ref) is not str
            or not producer_ref.strip()
            or type(horizon) is not ManagementOperationHorizonV1
            or horizon.boot_id != self._boot_id
        ):
            raise NativeReconHeldError("RECON_MANAGEMENT_ORIGINAL_REQUEST_REQUIRED")
        if self._management_capture is not None or jobs.uncollected:
            raise NativeReconHeldError("RECON_MANAGEMENT_ORIGINAL_REQUEST_BUSY")
        jobs.start(
            partial(self._capture_management, producer, producer_ref, horizon, identity),
            deadline_ns=horizon.deadline_mono_ns,
        )
        bridge = jobs._bridge
        if bridge is None:
            raise NativeReconHeldError("RECON_MANAGEMENT_CAPTURE_BRIDGE_REQUIRED")
        self._management_capture = _ManagementCapture(horizon, producer_ref, bridge)
        receipt = await self.collect_management_capture(request_ref=horizon.original_request_ref)
        if receipt.expired:
            raise TimeoutError("RECON_MANAGEMENT_ORIGINAL_DEADLINE_EXPIRED")
        return receipt

    def _capture_management(
        self,
        producer: RecoveredManagementPackSource,
        producer_ref: str,
        horizon: ManagementOperationHorizonV1,
        identity: ContextIdentityReader,
    ) -> ManagementPack:
        """Check the original native clock domain before the first Store read."""
        domain = identity.measure()
        utc = self._clock.now_utc_ns()
        if (
            type(utc) is not int
            or utc < 0
            or utc >= horizon.deadline_utc_ns
            or horizon.remaining_ns(
                monotonic_ns=self._clock.monotonic_ns(),
                boot_id=domain.boot_id,
                time_namespace=domain.time_namespace,
            )
            is None
        ):
            raise NativeReconHeldError("RECON_MANAGEMENT_ORIGINAL_HORIZON_UNKNOWN")
        return producer.capture(
            producer_ref=producer_ref,
            observation_domain=(domain.boot_id, domain.time_namespace),
            identity=identity,
        )

    def completed_management_capture(self, *, request_ref: str) -> ManagementCaptureReceipt:
        """Inspect the retained original, including after its worker was reaped."""
        capture = self._management_capture
        if capture is None or request_ref != capture.horizon.original_request_ref:
            raise NativeReconHeldError("RECON_MANAGEMENT_ORIGINAL_REQUEST_UNKNOWN")
        if capture.bridge.get_loop() is not asyncio.get_running_loop():
            raise NativeReconHeldError("RECON_MANAGEMENT_LOOP_CHANGED")
        if not capture.bridge.done():
            raise NativeReconHeldError("RECON_MANAGEMENT_ORIGINAL_REQUEST_PENDING")
        result = capture.bridge.result()
        if type(result) is not ManagementPack:
            raise NativeReconHeldError("RECON_MANAGEMENT_CAPTURE_RESULT_REQUIRED")
        with self._time_lock:
            now = self._clock.monotonic_ns()
            utc = self._clock.now_utc_ns()
            if (
                type(now) is not int
                or now < 0
                or now < self._last_now
                or type(utc) is not int
                or utc < 0
            ):
                raise NativeReconHeldError("RECON_NATIVE_CLOCK_ROLLBACK")
            self._last_now = now
            capture.expired = (
                capture.expired
                or now >= capture.horizon.deadline_mono_ns
                or utc >= capture.horizon.deadline_utc_ns
            )
        return ManagementCaptureReceipt(
            capture.horizon,
            capture.producer_ref,
            result,
            capture.expired,
        )

    async def collect_management_capture(self, *, request_ref: str) -> ManagementCaptureReceipt:
        """Drain the original retained worker, retaining its packet and identity."""
        capture, jobs = self._management_capture, self._owned_jobs
        if capture is None or request_ref != capture.horizon.original_request_ref:
            raise NativeReconHeldError("RECON_MANAGEMENT_ORIGINAL_REQUEST_UNKNOWN")
        if jobs is not None:
            jobs._same_loop()
            try:
                if not capture.bridge.done():
                    async with asyncio.timeout(jobs._seconds(capture.horizon.deadline_mono_ns)):
                        await asyncio.shield(capture.bridge)
            finally:
                if capture.bridge.done():
                    async with jobs._collect_lock:
                        if jobs._bridge is capture.bridge:
                            failure = capture.bridge.exception()
                            if failure is not None:
                                jobs._last_error = type(failure).__name__
                            jobs._forget()
        return self.completed_management_capture(request_ref=request_ref)

    def submit_captured_management(  # noqa: C901, PLR0912 -- One retained submission lifecycle.
        self, *, runtime: BrainRuntime, job: BrainJob
    ) -> asyncio.Future[CallReceipt]:
        """Transfer one captured request only after P9 proves its durable original."""
        self._check()
        capture = self._management_capture
        if capture is None or self._admission_closed:
            raise NativeReconHeldError("RECON_MANAGEMENT_ORIGINAL_REQUEST_UNKNOWN")
        request = job.request
        prepared = job.management
        if type(request) is not ManagementCallRequest or prepared is None:
            raise NativeReconHeldError("RECON_MANAGEMENT_CAPTURE_BINDING_REQUIRED")
        receipt = self.completed_management_capture(
            request_ref=capture.horizon.original_request_ref
        )
        if (
            prepared.operation_horizon != capture.horizon
            or prepared.request != request
            or prepared.pack != receipt.pack
            or request.scope
            != management_scope_of(
                receipt.pack,
                original_request_ref=capture.horizon.original_request_ref,
                deadline_utc_ns=capture.horizon.deadline_utc_ns,
            )
            or request.scope.producer_ref != capture.producer_ref
        ):
            raise NativeReconHeldError("RECON_MANAGEMENT_CAPTURE_BINDING_REQUIRED")
        if not capture.submission_attempted:
            if receipt.expired:
                raise NativeReconHeldError("RECON_MANAGEMENT_ORIGINAL_DEADLINE_EXPIRED")
            if not runtime.available:
                raise NativeReconHeldError("RECON_MANAGEMENT_SUBMISSION_UNAVAILABLE")
            capture.submission_attempted = True
            capture.submission_runtime = runtime
            capture.submission_job = job
            try:
                capture.submission_future = runtime.submit_management_review_job(job)
            except Exception as error:
                raise NativeReconHeldError("RECON_MANAGEMENT_SUBMISSION_UNCERTAIN") from error
        else:
            original = capture.submission_job
            if (
                capture.submission_runtime is not runtime
                or original is None
                or original.request != request
                or original.provider_id != job.provider_id
            ):
                raise NativeReconHeldError("RECON_MANAGEMENT_SUBMISSION_OWNER_CHANGED")
        future = capture.submission_future
        if future is None:
            raise NativeReconHeldError("RECON_MANAGEMENT_SUBMISSION_UNCERTAIN")
        if future.cancelled():
            raise NativeReconHeldError("RECON_MANAGEMENT_SUBMISSION_CANCELLED")
        try:
            entry = runtime.management_review_submission(request.request_id)
        except (OSError, RuntimeError, ValueError) as error:
            raise NativeReconHeldError("RECON_MANAGEMENT_SUBMISSION_UNCONFIRMED") from error
        record = None if entry is None else entry.record
        if (
            not isinstance(record, ManagementReviewRecordV2)
            or record.operation_horizon != capture.horizon
            or record.request_id != request.request_id
            or record.provider_id != job.provider_id
            or record.account_id != request.account_id
            or record.model_id != request.model_id
            or record.attempt != job.attempt
            or record.scope != request.scope
            or record.pack_document.encode("ascii") != receipt.pack.document
            or record.request_sha256 != request_sha256(request)
        ):
            raise NativeReconHeldError("RECON_MANAGEMENT_SUBMISSION_UNCONFIRMED")
        self._management_capture = None
        return future

    def _read_recovered_risk(
        self,
        request: RecoveredManagementRequest,
        expected: AdmissionStamp,
        identity: ContextIdentityReader,
    ) -> RecoveredRiskPacket:
        """Capture actual scope evidence on this worker and the same Store Writer."""
        horizon = request.horizon
        if horizon is None:
            raise NativeReconHeldError("RECON_RECOVERED_RISK_HORIZON_REQUIRED")
        before = identity.measure()
        utc, mono = self._clock.now_utc_ns(), self._clock.monotonic_ns()
        settings = self._settings
        if settings is None:
            raise NativeReconHeldError("RECON_NATIVE_LIFECYCLE_NOT_STARTED")
        max_age_ms = settings.get(RECON_ACCOUNT_MAX_AGE_MS)
        current = evidence = None
        original_times: tuple[int, ...] = ()
        account_freshness: AccountPositionFreshnessSnapshot | None = None
        if (
            type(utc) is int
            and utc >= 0
            and horizon.remaining_ns(
                monotonic_ns=mono, boot_id=before.boot_id, time_namespace=before.time_namespace
            )
            is not None
        ):
            refs = tuple(row.trade_ref for row in request.scope.positions)

            def read(
                writer: WriterConnection,
            ) -> tuple[
                RecoveredAccountPosition | None,
                str | None,
                tuple[int, ...],
                AccountPositionFreshnessSnapshot | None,
            ]:
                actual_utc = self._clock.now_utc_ns()
                if (
                    type(actual_utc) is not int
                    or actual_utc < 0
                    or horizon.remaining_ns(
                        monotonic_ns=self._clock.monotonic_ns(),
                        boot_id=before.boot_id,
                        time_namespace=before.time_namespace,
                    )
                    is None
                ):
                    return None, None, (), None
                return read_recovered_risk_snapshot(
                    writer,
                    self._clock,
                    request.position.trade_ref,
                    refs,
                    (before.boot_id, before.time_namespace),
                    max_age_ms,
                )

            current, evidence, original_times, account_freshness = self._store.core_writer.call(
                read
            )
        after = identity.measure()
        packet_utc, packet_mono = self._clock.now_utc_ns(), self._clock.monotonic_ns()
        if after != before or any(
            age < 0 or age > max_age_ms * 1_000_000
            for age in (packet_mono - observed for observed in original_times)
        ):
            evidence = None
        return RecoveredRiskPacket(
            request=request,
            expected=expected,
            current=current,
            current_evidence_ref=evidence,
            core_utc_ns=packet_utc,
            monotonic_ns=packet_mono,
            boot_id=after.boot_id,
            time_namespace=after.time_namespace,
            audit_utc_ns=None,
            account_freshness=account_freshness,
            account_max_age_ns=max_age_ms * 1_000_000,
            oldest_scope_receipt_ns=min(original_times) if original_times else None,
        )

    async def transact(  # noqa: C901, PLR0912 -- One original delivery and owned Writer lifetime.
        self,
        delivery: ManagementReviewDelivery,
        operation: Callable[[WriterConnection], str],
    ) -> str:
        """Collect one original delivery on this source's existing retained Writer worker."""
        if type(delivery) is not ManagementReviewDelivery or not callable(operation):
            raise TypeError("RECON_MANAGEMENT_INTAKE_ORIGINAL_REQUIRED")
        capture = self._management_intake
        jobs = self._owned_jobs
        if jobs is None:
            raise NativeReconHeldError("RECON_MANAGEMENT_INTAKE_OWNER_UNAVAILABLE")
        jobs._same_loop()
        if capture is not None and capture.delivery != delivery:
            if not capture.observed:
                return "BUSY"
            capture = None
        if capture is None:
            self._check()
            if self._admission_closed:
                raise NativeReconHeldError("RECON_MANAGEMENT_INTAKE_OWNER_UNAVAILABLE")
            if jobs.uncollected:
                return "BUSY"
            deadline = self._checkpoint_deadline()
            # The Writer call is physically retained: an observer timeout must
            # not leave a queued Writer transaction behind a finished job.
            jobs.start(partial(self._writer.call, operation), deadline_ns=deadline)
            bridge = jobs._bridge
            if bridge is None:
                raise NativeReconHeldError("RECON_MANAGEMENT_INTAKE_BRIDGE_REQUIRED")
            capture = _ManagementIntakeCapture(delivery, bridge, deadline)
            self._management_intake = capture
        bridge = capture.bridge
        try:
            if not bridge.done():
                async with asyncio.timeout(jobs._seconds(capture.deadline_ns)):
                    await asyncio.shield(bridge)
        finally:
            if bridge.done():
                async with jobs._collect_lock:
                    if jobs._bridge is bridge:
                        failure = bridge.exception()
                        if failure is not None:
                            jobs._last_error = type(failure).__name__
                        jobs._forget()
        result = bridge.result()
        if type(result) is not str:
            raise NativeReconHeldError("RECON_MANAGEMENT_INTAKE_RESULT_REQUIRED")
        if result == "UNAVAILABLE":
            # The DB-only intake callback returns this only after its original
            # transaction rolled back. A later explicit drain may try the same
            # immutable delivery; no new execution horizon is issued here.
            if self._management_intake is capture:
                self._management_intake = None
        else:
            capture.observed = True
        return result

    async def collect_recovered_risk(
        self,
        request: RecoveredManagementRequest,
        expected: AdmissionStamp,
        *,
        identity: ContextIdentityReader | None,
    ) -> RecoveredRiskPacket:
        """Use the one retained worker; an interrupted original is never replaced."""
        self._check()
        jobs = self._jobs
        if (
            self._admission_closed
            or jobs is None
            or identity is None
            or type(request) is not RecoveredManagementRequest
            or type(expected) is not AdmissionStamp
            or request.horizon is None
            or request.book is not self._book
            or request.position.position.scope.venue_id is not self._venue
            or request.horizon.boot_id != self._boot_id
            or (
                self._context_identity_reader is not _UNBOUND_CONTEXT_IDENTITY
                and self._context_identity_reader is not _STARTED_UNBOUND_CONTEXT_IDENTITY
                and identity is not self._context_identity_reader
            )
        ):
            raise NativeReconHeldError("RECON_RECOVERED_RISK_ORIGINAL_UNAVAILABLE")
        capture = self._recovered_risk_capture
        if capture is not None:
            if (
                capture.request != request
                or capture.expected != expected
                or capture.identity is not identity
                or not capture.bridge.done()
            ):
                raise NativeReconHeldError("RECON_RECOVERED_RISK_ORIGINAL_BUSY")
            bridge = capture.bridge
        else:
            if jobs.uncollected:
                raise NativeReconHeldError("RECON_RECOVERED_RISK_ORIGINAL_BUSY")
            jobs.start(
                partial(self._read_recovered_risk, request, expected, identity),
                deadline_ns=request.horizon.deadline_mono_ns,
            )
            new_bridge = jobs._bridge
            if new_bridge is None:
                raise NativeReconHeldError("RECON_RECOVERED_RISK_BRIDGE_REQUIRED")
            bridge = new_bridge
            capture = _RecoveredRiskCapture(request, expected, identity, bridge)
            self._recovered_risk_capture = capture
        try:
            if not bridge.done():
                async with asyncio.timeout(jobs._seconds(request.horizon.deadline_mono_ns)):
                    await asyncio.shield(bridge)
        finally:
            if bridge.done():
                async with jobs._collect_lock:
                    if jobs._bridge is bridge:
                        failure = bridge.exception()
                        if failure is not None:
                            jobs._last_error = type(failure).__name__
                        jobs._forget()
        packet = self.completed_recovered_risk_capture(request, expected)
        # The physical packet and its receipt stamps remain unchanged. Read this
        # same Core owner's current domain and monotonic clock after collection,
        # outside the worker/Writer lock, before granting any Risk freshness.
        current_identity = identity.measure()
        decision_mono = self._clock.monotonic_ns()
        projected = replace(
            packet,
            decision_mono_ns=decision_mono,
            decision_domain=(current_identity.boot_id, current_identity.time_namespace),
        )
        self._recovered_risk_capture = None
        return projected

    def completed_recovered_risk_capture(
        self, request: RecoveredManagementRequest, expected: AdmissionStamp
    ) -> RecoveredRiskPacket:
        """Inspect a completed original; this observation is not fresh-send authority."""
        capture = self._recovered_risk_capture
        if capture is None or capture.request != request or capture.expected != expected:
            raise NativeReconHeldError("RECON_RECOVERED_RISK_ORIGINAL_UNKNOWN")
        if capture.bridge.get_loop() is not asyncio.get_running_loop():
            raise NativeReconHeldError("RECON_RECOVERED_RISK_LOOP_CHANGED")
        if not capture.bridge.done():
            raise NativeReconHeldError("RECON_RECOVERED_RISK_ORIGINAL_PENDING")
        result = capture.bridge.result()
        if type(result) is not RecoveredRiskPacket:
            raise NativeReconHeldError("RECON_RECOVERED_RISK_RESULT_REQUIRED")
        return result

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
            or received.first_evidence.observed_mono_ns != cover.trade.first_fill_mono_ns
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

    async def quiesce(self) -> None:
        """Stop admission, retain actual work and join only this owned executor."""
        self._admission_closed = True
        jobs = self._owned_jobs
        changed = self._jobs is not jobs
        try:
            if jobs is not None:
                await jobs.reap()
        finally:
            self._closed = True
        if changed:
            raise NativeReconHeldError("RECON_NATIVE_JOB_OWNER_CHANGED")

    def _check_first_cover_deadline(self, deadline: int) -> None:
        self._check()
        if self._sample_now() >= deadline:
            raise TimeoutError("RECON_FIRST_PROTECTION_DEADLINE_EXPIRED")

    def _first_cover_owned(self, order: OrderRecord, *, deadline: int) -> _NativeFirstCover:
        """Derive a first binding from native TX1 and original published fill reception."""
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
        first = (
            received.first_evidence.observed_mono_ns
            if received.first_received_mono_ns is None
            else received.first_received_mono_ns
        )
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
        cover = Cover(
            binding=binding,
            trade=trade,
            fills=fills,
            deadline_mono_ns=trade.protection_deadline_mono_ns,
        )
        image = next(
            (
                item
                for item in self._native._protection_snapshots_owned(
                    self._book, self._venue, before
                )
                if item.trade_id == identity
            ),
            None,
        )
        if image is not None:
            cover = _replayed_cover(image, cover)
        self._check_original_protection_plan(cover)
        self._check_first_cover_deadline(deadline)
        if self._repository._digest != before:
            raise NativeReconHeldError("RECON_FIRST_PROTECTION_PREDECESSOR_CHANGED")
        return _NativeFirstCover(desk, cover, before, restored=image is not None)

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
        return sha256(b"".join(_cover_bytes(item.cover) for item in staged)).hexdigest()

    async def _protect_native_fills(self, *, deadline: int) -> None:
        """Consume original native first fills before the genuine Recon pass reads them.

        Existing images retain their complete original cover and are verified
        through the same desk. ADD, foreign boot or unknown history remains held.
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
                expected = sha256(b"".join(_cover_bytes(item.cover) for item in staged)).hexdigest()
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
                cover = item.cover
                if item.restored:
                    # Install only after the original worker and predecessor checks.
                    # The real per-trade lock keeps installation and venue verification
                    # in the same operation as ProtectionDesk.protect, without its
                    # fresh-cover branch or a second blind protective order.
                    async with item.desk._lock(cover.trade.trade_id):
                        self._check()
                        self._check_desk(bound=True, desk=item.desk)
                        self._check_first_cover_deadline(deadline)
                        if self._repository._digest != item.financial_before:
                            raise NativeReconHeldError("RECON_FIRST_PROTECTION_PREDECESSOR_CHANGED")  # noqa: TRY301 -- Retain the real predecessor after waiting for its trade lock.
                        if cover.trade.trade_id in item.desk._covers:
                            raise NativeReconHeldError("RECON_PROTECTION_ALREADY_INSTALLED")  # noqa: TRY301 -- Never replace a live desk's concurrent protection.
                        item.desk._covers[cover.trade.trade_id] = cover
                        await item.desk._protect(cover.binding, cover.fills)
                else:
                    await item.desk.protect(cover.binding, cover.fills)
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
            or not any(actual is reader for _, actual in self._read_graph)
            or type(result) is not VenueResult
        ):
            raise NativeReconHeldError("RECON_NATIVE_FILL_RECEPTION_OWNER_REQUIRED")
        return _NativeFillReceipt(self, task, reader, result, self._sample_now())

    async def read_local_state(self) -> ReconLocalState:
        """Observe a complete actual native read off the service loop.

        Timeout/cancellation stops observation, not the owned callback. No
        result from this read can itself authorize adoption or release a hold.
        """
        self._check()
        if self._admission_closed:
            raise NativeReconHeldError("RECON_NATIVE_READ_ADMISSION_CLOSED")
        deadline = self._checkpoint_deadline()
        if self._execution is not None:
            self._execution.check_local_idle()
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
                return result
        except BaseException:
            self._observation_failed = True
            raise

    def local_state(self) -> ReconLocalState:
        return self._read_local_state(owned=False)

    def _read_local_state(self, *, owned: bool) -> ReconLocalState:
        self._check()  # Refuse sticky observer debt before waiting on its worker lock.
        with self._lock, self._repository._publication:
            self._check()
            root = self._repository._root
            if owned:
                census = self._native._local_census_owned(
                    self._book, self._venue, self._repository._digest
                )
                inventory, checkpoint = census.inventory, census.checkpoint
            else:
                inventory = self._native.inventory(
                    self._book, self._venue, self._repository._digest
                )
                checkpoint = self._native.checkpoint(
                    self._book, self._venue, expected_audit=inventory.audit
                )
            self._check()
            if self._repository._root is not root:
                raise NativeReconHeldError("RECON_FINANCIAL_PREDECESSOR_CHANGED")
            ownership = inventory.ownership
            trades = tuple(row for row in ownership.trades if row.venue_id is self._venue)
            conditional = tuple(
                row
                for row in ownership.orders
                if row.venue_id is self._venue and row.algo_id is not None
            )
            if checkpoint is None:
                if (
                    trades
                    or conditional
                    or inventory.quarantines
                    or any(order.cumulative_quantity > 0 for order in inventory.orders)
                ):
                    raise NativeReconHeldError("RECON_COMPLETE_EXECUTION_HISTORY_REQUIRED")
                checkpoint = ReconLocalState(
                    book=self._book,
                    venue_id=self._venue,
                    ntc=(RiskCode.RECONCILIATION_PENDING,),
                )
            if not {row.trade_id for row in trades} <= {row.trade_id for row in checkpoint.trades}:
                raise NativeReconHeldError("RECON_TRADE_HISTORY_CHANGED")
            covered_clients = {
                client for trade in checkpoint.trades for client in trade.entry_client_ids
            }
            if any(
                order.cumulative_quantity > 0 and order.client_id not in covered_clients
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
            )
            bindings = frozenset(
                ClientBinding(order.scope, order.key, order.client_id) for order in inventory.orders
            )
            observed_keys = {row.key for row in positions}
            positions += tuple(
                item.position
                for item in inventory.recovered
                if item.position.key not in observed_keys
            )
            return replace(
                checkpoint,
                orders=inventory.orders,
                positions=positions,
                journal_clients=bindings,
                recovered=inventory.recovered,
                fill_ids=checkpoint.fill_ids
                | frozenset(
                    (row.key, row.trade_id) for item in inventory.recovered for row in item.fills
                ),
                tracked_keys=frozenset(
                    {row.key for row in inventory.orders} | {row.key for row in positions}
                ),
            )

    async def _original_status(self, key: InstrumentKey, client: str, deadline: int) -> str | None:
        reader = dict(self._read_graph)[key.segment]
        gate = reader._reader
        if type(gate) is not SboxGateReader:
            raise NativeReconHeldError("RECON_LOST_PRIMARY_NATIVE_STATUS_CHANNEL_REQUIRED")
        status, actual = gate._status_opener, gate._opener
        if (
            type(status) is not NativeReadOpener
            or type(actual) is not NativeReadOpener
            or type(actual._source) is not NativeImageChannelProfile
            or status._source is not actual._source
            or actual._purpose != "gate.read"
            or status._purpose != "write.status"
            or status._clock is not self._clock
            or actual._clock is not self._clock
            or actual._source._settings is not self._bound_settings
        ):
            raise NativeReconHeldError("RECON_LOST_PRIMARY_NATIVE_STATUS_CHANNEL_REQUIRED")
        original_profile = actual._source
        receipt = await gate.write_status(client, self._boot_id, deadline_ns=deadline)
        self._check()
        if (
            reader._reader is not gate
            or gate._status_opener is not status
            or gate._opener is not actual
            or actual._source is not original_profile
            or status._source is not actual._source
            or type(actual._source) is not NativeImageChannelProfile
            or actual._source._settings is not self._bound_settings
            or status._purpose != "write.status"
            or actual._purpose != "gate.read"
            or status._clock is not self._clock
            or actual._clock is not self._clock
            or gate._clock is not self._clock
            or self._sample_now() >= deadline
            or receipt.client_id != client
        ):
            raise NativeReconHeldError("RECON_LOST_PRIMARY_ORIGINAL_SENT_REQUIRED")
        if receipt.kind is WriteStatusKind.SENT and receipt.status == HTTPStatus.OK:
            return receipt.body
        return None

    async def _working_guard_stop(
        self,
        exposure: RecoveredPrimary,
        read: ReadSet,
        deadline: int,
    ) -> RecoveredWorkingStop | None:
        packet = read.segment(exposure.order.scope)
        algos = None if packet is None else packet.algos
        if (
            algos is None
            or not algos.complete
            or not algos.result.outcome.data_trustworthy
            or algos.result.snapshot is None
        ):
            return None
        for row in algos.result.snapshot:
            cid = row.client_id
            if (
                row.key != exposure.order.key
                or cid is None
                or not cid.startswith(ClientIdRole.GPS.value)
                or row.ownership is not Ownership.OWN
            ):
                continue
            body = await self._original_status(row.key, cid, deadline)
            if body is None:
                continue
            try:
                stop = RecoveredWorkingStop(row, body)
            except PrimaryRecoveryError:
                continue
            if stop.covers(exposure.position):
                return stop
        return None

    async def observe_account_positions(  # noqa: C901, PLR0915 -- One original observation and its transaction.
        self,
        reader: VenueReads,
        positions: CapturedRead[tuple[VenuePosition, ...]],
        mode: CapturedRead[tuple[VenueConfig, ...]] | None,
        algos: CapturedRead[tuple[VenueAlgo, ...]],
        local: ReconLocalState,
        *,
        deadline_ns: int,
    ) -> None:
        """Retain the actual position/mode pair before unrelated history I/O."""
        self._check()
        recon, jobs = self._recon, self._jobs
        if (
            recon is None
            or jobs is None
            or asyncio.current_task() is not recon._pass_task
            or self._admission_closed
            or (local.book, local.venue_id) != (self._book, self._venue)
            or dict(self._read_graph).get(reader.scope.segment) is not reader
            or positions.scope != reader.scope
            or algos.scope != reader.scope
            or (reader.scope.book, reader.scope.venue_id) != (self._book, self._venue)
        ):
            raise NativeReconHeldError("RECON_ORIGINAL_POSITION_RECEPTION_REQUIRED")
        if self._book is not RiskBook.LIVE or reader.scope.venue_id is not VenueId.BINANCE:
            return
        require_binance_segment(reader.scope.segment)
        if reader.scope.segment is not ContractVenue.USD_M:
            return
        if self._context_identity_reader is _UNBOUND_CONTEXT_IDENTITY:
            self._context_identity_reader = _STARTED_UNBOUND_CONTEXT_IDENTITY
        before_domain = (
            self._account_domain_before
            if self._account_observer is asyncio.current_task()
            else None
        )
        context_reader = self._context_identity_reader
        position_ready = (
            positions.complete
            and positions.result.outcome.data_trustworthy
            and positions.result.snapshot is not None
        )
        mode_ready = (
            mode is not None
            and mode.scope == reader.scope
            and mode.complete
            and mode.result.outcome.data_trustworthy
            and mode.result.snapshot is not None
            and len(mode.result.snapshot) == 1
            and mode.result.snapshot[0].kind is ConfigKind.POSITION_MODE
            and mode.result.snapshot[0].dual_side_position is False
        )
        mode_unsupported = (
            mode is not None
            and mode.scope == reader.scope
            and mode.complete
            and mode.result.outcome.data_trustworthy
            and mode.result.snapshot is not None
            and len(mode.result.snapshot) == 1
            and mode.result.snapshot[0].kind is ConfigKind.POSITION_MODE
            and mode.result.snapshot[0].dual_side_position is True
        )
        local_items: tuple[OrderRecord | TradeRecord, ...] = (*local.orders, *local.trades)
        known = {
            (item.scope, item.key)
            for item in local_items
            if item.state not in TERMINAL and item.state is not TradeState.CLOSED
        }
        keys = (
            tuple(
                position.key
                for position in positions.result.snapshot or ()
                if (position.scope, position.key) not in known
            )
            if position_ready and mode_ready
            else ()
        )
        if jobs.uncollected:
            raise NativeReconHeldError("RECON_NATIVE_OBSERVATION_UNCOLLECTED")

        def before_mutation() -> None:
            self._check()
            if self._sample_now() >= deadline_ns:
                raise TimeoutError("RECON_POSITION_OBSERVATION_DEADLINE_EXPIRED")

        def write() -> str:
            observation_domain: tuple[str, str] | None = None
            identity_unknown = False
            if (
                before_domain is not None
                and context_reader is not _UNBOUND_CONTEXT_IDENTITY
                and context_reader is not _STARTED_UNBOUND_CONTEXT_IDENTITY
                and context_reader is not None
            ):
                try:
                    after = cast("ContextIdentityReader", context_reader).measure()
                except (OSError, RuntimeError):
                    after = None
                if after == before_domain:
                    observation_domain = (before_domain.boot_id, before_domain.time_namespace)
                else:
                    identity_unknown = True

            def transaction(writer: WriterConnection) -> str:
                before_mutation()
                with writer.transaction():
                    reason = (
                        "POSITION_UNKNOWN"
                        if not position_ready
                        else "MODE_UNSUPPORTED"
                        if mode_unsupported
                        else "MODE_UNKNOWN"
                        if not mode_ready
                        else "POSITION_ABSENT"
                    )
                    invalidate_account_position_evidence(
                        writer,
                        self._clock,
                        scope=reader.scope,
                        receive_boot_id=self._boot_id,
                        received_ns=positions.received_mono_ns,
                        reason=reason,
                        observed_keys=frozenset(keys) if position_ready and mode_ready else None,
                    )
                    for key in keys:
                        before_mutation()
                        record_account_position_captured(
                            writer,
                            self._clock,
                            positions,
                            mode,
                            self._boot_id,
                            key,
                            algos,
                            observation_domain=observation_domain,
                        )
                    before_mutation()
                return (
                    "ACCOUNT_POSITIONS_RETAINED_IDENTITY_UNKNOWN"
                    if identity_unknown
                    else "ACCOUNT_POSITIONS_RETAINED"
                )

            return self._writer.call(transaction)

        jobs.start(write, deadline_ns=deadline_ns)
        try:
            result = await jobs.collect(deadline_ns=deadline_ns)
        finally:
            if self._account_observer is asyncio.current_task():
                self._account_observer = None
                self._account_domain_before = None
        if result == "ACCOUNT_POSITIONS_RETAINED_IDENTITY_UNKNOWN":
            recon.incidents.append("RECON_ACCOUNT_IDENTITY_UNAVAILABLE")
        elif result != "ACCOUNT_POSITIONS_RETAINED":
            raise NativeReconHeldError("RECON_POSITION_OBSERVATION_RESULT_CHANGED")

    async def _recover_primary(
        self, local: ReconLocalState, read: ReadSet, fills: list[VenueFill], deadline: int
    ) -> tuple[RecoveredPrimary, ...]:
        if read.book is not RiskBook.LIVE or not read.full:
            return ()

        def belongs_to_local_order(fill: VenueFill) -> bool:
            return any(
                (order.scope, order.key, order.client_id) == (fill.scope, fill.key, fill.client_id)
                and (
                    order.order_id is None
                    or order.order_id == fill.order_id
                    or order.state not in TERMINAL
                )
                for order in local.orders
            )

        open_keys = {
            (position.scope, position.key)
            for packet in read.segments
            if packet.positions is not None
            and packet.positions.complete
            and packet.positions.result.outcome.data_trustworthy
            and packet.positions.result.snapshot is not None
            for position in packet.positions.result.snapshot
            if position.signed_quantity != 0
        }
        candidates = {
            (fill.key, fill.order_id, fill.client_id)
            for fill in fills
            if (fill.scope, fill.key) in open_keys and not belongs_to_local_order(fill)
        }
        found: list[RecoveredPrimary] = []
        for key, order_id, client in sorted(
            candidates, key=lambda row: (row[0].segment.value, row[0].symbol, row[1], row[2] or "")
        ):
            prior = next(
                (
                    row
                    for row in local.recovered
                    if row.order.key == key and row.order.order_id == order_id
                ),
                None,
            )
            original = (
                client is not None
                and client.startswith(ClientIdRole.ENT.value)
                and any(
                    row.key == key
                    and row.order_id == order_id
                    and row.client_id == client
                    and row.ownership is Ownership.OWN
                    for row in fills
                )
            )
            # A status keyed only by a reused client id can describe another order.
            original = original and not any(order.client_id == client for order in local.orders)
            body = (
                await self._original_status(key, client, deadline)
                if original
                and client is not None
                and (prior is None or prior.origin == "ORIGINAL_PRIMARY")
                else None
            )
            if prior is not None and prior.origin == "ORIGINAL_PRIMARY" and body is None:
                raise NativeReconHeldError("RECON_LOST_PRIMARY_ORIGINAL_SENT_REQUIRED")
            observed = (
                recover_primary(read, key, client, body, prior)
                if body is not None and client is not None
                else recover_account(read, key, order_id, prior)
            )
            stop = await self._working_guard_stop(observed, read, deadline)
            found.append(replace(observed, working_stop=stop))
        return tuple(found)

    def _received_executions(
        self,
        recon: Recon,
        read: ReadSet,
    ) -> tuple[list[VenueFill], list[tuple[VenueFill, int]]]:
        task = asyncio.current_task()
        if task is None or recon._pass_task is not task or recon._fill_receipt_read is not read:
            raise NativeReconHeldError("RECON_ORIGINAL_ASYNC_PASS_REQUIRED")
        original = recon.fill_receipts(read)
        captured: list[VenueFill] = []
        received: list[tuple[VenueFill, int]] = []
        for reader, result, receipt in original:
            if (
                type(receipt) is not _NativeFillReceipt
                or receipt.source is not self
                or receipt.task is not task
                or receipt.reader is not reader
                or receipt.result is not result
                or receipt.received_mono_ns > read.observed_mono_ns
            ):
                raise NativeReconHeldError("RECON_ORIGINAL_FILL_RECEPTION_REQUIRED")
            packet = next((item for item in read.segments if item.scope == reader.scope), None)
            if (
                packet is None
                or packet.fills is None
                or not packet.fills.complete
                or not result.outcome.data_trustworthy
                or result.snapshot is None
            ):
                raise NativeReconHeldError("RECON_COMPLETE_NATIVE_FILLS_REQUIRED")
            captured.extend(result.snapshot)
            received.extend((fill, receipt.received_mono_ns) for fill in result.snapshot)
        # Every financial delta below must join these genuine native executions.
        # A missing/incomplete fill response cannot be treated as an empty one.
        for packet in read.segments:
            if packet.fills is not None and packet.fills.complete and packet.fills.result.snapshot:
                matching = tuple(fill for fill in captured if fill.scope == packet.scope)
                if matching != packet.fills.result.snapshot:
                    raise NativeReconHeldError("RECON_JOINED_FILL_RECEPTION_REQUIRED")
        return captured, received

    async def observe_recovered_primary(
        self, local: ReconLocalState, read: ReadSet
    ) -> tuple[tuple[RecoveredPrimary, ...], int]:
        # Original observations may resolve a D14 before any orphan cancellation. The
        # FULL native writer separately compares them with the original durable predecessor.
        self._check()
        recon = self._recon
        if recon is None or self._admission_closed or read.boot_id != self._boot_id:
            raise NativeReconHeldError("RECON_ORIGINAL_ASYNC_PASS_REQUIRED")
        captured, _received = self._received_executions(recon, read)
        deadline = self._checkpoint_deadline()
        recovered = await self._recover_primary(local, read, captured, deadline)
        return recovered, deadline

    async def adopt_native(  # noqa: C901, PLR0915 -- Keep the actual captured pass and FULL lifetime together.
        self,
        local: ReconLocalState,
        verdicts: ReconVerdicts,
        read: ReadSet,
        *,
        deadline_ns: int | None = None,
    ) -> None:
        """Consume the original completed Recon pass through the native FULL owner.

        A cancelled report observer does not dispose or recycle its worker/pass.
        No field here grants RESTORED, an entry release or exchange-send authority.
        """
        self._check()
        recon, task = self._recon, asyncio.current_task()
        jobs, lock = self._jobs, self._job_lock
        if (
            recon is None
            or task is None
            or recon._pass_task is not task
            or jobs is None
            or lock is None
            or self._admission_closed
            or self._adopting is not None
            or read is not recon._fill_receipt_read
            or read.boot_id != self._boot_id
            or (local.book, local.venue_id) != (self._book, self._venue)
            or (read.book, read.venue_id) != (self._book, self._venue)
        ):
            raise NativeReconHeldError("RECON_ORIGINAL_ASYNC_PASS_REQUIRED")
        captured, received = self._received_executions(recon, read)
        if read.full:
            if type(deadline_ns) is not int or self._sample_now() >= deadline_ns:
                raise TimeoutError("RECON_ADOPTION_DEADLINE_EXPIRED")
            deadline = deadline_ns
        else:
            if deadline_ns is not None:
                raise NativeReconHeldError("RECON_UNEXPECTED_PREVIEW_DEADLINE")
            deadline = self._checkpoint_deadline()
        recovered = await self._recover_primary(local, read, captured, deadline)
        if any(item not in local.recovered for item in recovered):
            raise NativeReconHeldError("RECON_LOST_PRIMARY_PREVIEW_CHANGED")
        lease = _NativeAdoption(
            task,
            local,
            verdicts,
            read,
            tuple(captured),
            deadline,
            self._repository._digest,
            recovered,
        )
        self._adopting = lease

        def validate(_lease: object, prepared: PreparedReconPublication) -> None:
            # This exact worker retains the pass if its observer is cancelled.
            # Post-FULL validation must not turn that observer's sticky debt
            # into a failed Root swap after SQL has physically committed.
            if (
                self._store._closed
                or self._writer._closed
                or self._store._core is not self._writer
                or self._store.clock is not self._clock
                or self._writer.clock is not self._clock
                or self._financial.repository is not self._repository
                or self._financial._store.owner is not self._writer
            ):
                raise NativeReconHeldError("RECON_ACTUAL_ADOPTION_OWNER_CHANGED")
            if _lease is not lease or self._adopting is not lease:
                raise NativeReconHeldError("RECON_ORIGINAL_ADOPTION_JOB_REQUIRED")
            data = prepared.data
            if (
                data.local != lease.local
                or data.read != lease.read
                or data.verdicts != lease.verdicts
                or data.financial_before != lease.financial_before
                or data.recovered != lease.recovered
            ):
                raise NativeReconHeldError("RECON_ADOPTION_CAPTURE_CHANGED")

        def before_mutation() -> None:
            self._check()
            if self._adopting is not lease or self._sample_now() >= lease.deadline_ns:
                raise TimeoutError("RECON_ADOPTION_DEADLINE_EXPIRED")

        def publish() -> str:
            # The original financial repository owns its non-reentrant
            # publication lock and CAS. The source only serializes its own
            # pass; preparing before commit cannot borrow that financial lock.
            with self._lock:
                before_mutation()
                if self._repository._digest != lease.financial_before:
                    raise NativeReconHeldError("RECON_FINANCIAL_PREDECESSOR_CHANGED")
                oms = OMS(self._store.journal)
                oms.bind_order_machine(self._machine)
                prepared = oms.prepare_reconciliation(
                    local,
                    read,
                    recon._policy,
                    verdicts,
                    lease.fills,
                    lease.financial_before,
                    lease.recovered,
                )
                outcome = _issue_native_recon_store(
                    partial(
                        oms.publish_financial_reconciliation,
                        before_mutation=before_mutation,
                        received_fills=tuple(received),
                        receive_boot_id=self._boot_id,
                    ),
                    oms.verify_native_owner,
                    validate,
                    lease,
                    self._writer,
                    source=oms,
                    validator_source=self,
                )
                result = self._repository.commit_reconciliation(prepared, outcome)
                if isinstance(result, Stale):
                    raise NativeReconHeldError("RECON_FINANCIAL_CAS_LOST")
                return self._repository._digest

        try:
            async with lock:
                before_mutation()
                jobs.start(publish, deadline_ns=lease.deadline_ns)
                await jobs.collect(deadline_ns=lease.deadline_ns)
        except BaseException:
            # The original retained job must be physically reaped even if its
            # observer is cancelled or the FULL result arrives late.
            self._observation_failed = True
            raise
        finally:
            if not jobs.uncollected:
                self._adopting = None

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
        corrected: CorrectedTime,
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
            corrected=corrected,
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


def _replayed_cover(image: NativeProtectionSnapshot, original: Cover) -> Cover:
    """Decode historical DATA; the caller still replays the actual native plan.

    No saved status is current venue evidence. Retain the whole cover, including
    closing/cancellation debt, and the first-fill or durably prepared adjustment
    deadline. Neither decoding nor an old boot label grants restoration authority.
    """
    cover = _COVER_CODEC.validate_json(image.image, strict=True)
    current, first = cover.trade, original.trade
    deadline = (
        image.adjustments[-1].deadline_ns
        if image.adjustments
        else first.protection_deadline_mono_ns
    )
    if (
        image.trade_id != first.trade_id
        or image.intent_id != original.binding.intent_id
        or cover.binding.intent_id != image.intent_id
        or (
            current.trade_id,
            current.scope,
            current.key,
            current.family,
            current.entry_client_id,
            current.entry_client_ids,
            current.entry_side,
            current.reference_price,
            current.filled_quantity,
            current.first_fill_mono_ns,
        )
        != (
            first.trade_id,
            first.scope,
            first.key,
            first.family,
            first.entry_client_id,
            first.entry_client_ids,
            first.entry_side,
            first.reference_price,
            first.filled_quantity,
            first.first_fill_mono_ns,
        )
        or not set(first.fill_ids) <= set(current.fill_ids)
        or sorted(cover.fills, key=lambda fill: (fill.order_id, fill.trade_id))
        != sorted(original.fills, key=lambda fill: (fill.order_id, fill.trade_id))
        or current.protection_deadline_mono_ns != deadline
        or cover.deadline_mono_ns != deadline
    ):
        raise NativeReconHeldError("RECON_PROTECTION_IMAGE_LINEAGE_CHANGED")
    return cover


def _native_read_graph(recon: Recon) -> tuple[tuple[ContractVenue, BinanceReconReads], ...]:
    """Capture configured adapters/scope, independently of their transport seam.

    The actual adapter still parses exchange bytes. Default native transports
    retain their own endpoint/peer/image/deadline/lifetime checks; this owner
    validates the current pass and completed results rather than their classes.
    """
    graph = []
    for segment, reader in recon._reads.items():
        if type(reader) is not BinanceReconReads:
            raise NativeReconHeldError("RECON_NATIVE_READ_PRODUCER_REQUIRED")
        if reader._clock is not recon._clock or (
            reader.scope.book,
            reader.scope.venue_id,
            reader.scope.segment,
        ) != (recon._book, recon._venue, segment):
            raise NativeReconHeldError("RECON_NATIVE_READ_SCOPE_REQUIRED")
        graph.append((segment, reader))
    return tuple(graph)
