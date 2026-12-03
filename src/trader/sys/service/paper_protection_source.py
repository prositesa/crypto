"""Distinct debt-bound native PAPER Source custody for protection.

No supplied approval, readiness flag, fabricated position, or completed-effect
ACK enters this boundary. The original SYSTEM publisher owns TX1/TX2/O2 and the
original economic Source owns the subsequent paired PAPER/financial FULL.
"""

from __future__ import annotations

# ruff: noqa: SLF001 -- Concrete same-Source retained operation composition.
import asyncio
import weakref
from contextlib import AsyncExitStack, nullcontext
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING, Any, cast

from pydantic import TypeAdapter

from trader.admin.ctl.paper_clock_binding import native_paper_market_bundle_values
from trader.execution.dispatch import _bind, send_window
from trader.execution.dispatch import _write as _dispatch_write
from trader.execution.system import SystemReport
from trader.risk.commit_admission import same_financial_root
from trader.risk.memory_store import InvalidCommit
from trader.risk.paper_prepared import _runtime_capture
from trader.risk.prepared import _fingerprint
from trader.store.repos.paper import _NativeEconomicCommit
from trader.store.repos.paper_protection import (
    PaperProtectionOrigin,
    ProtectionCheckpointDeliveryData,
    read_recovery_outcome,
)
from trader.store.repos.paper_risk import PaperRiskPublication
from trader.sys.service import paper_financial_source as source_module
from trader.sys.service import paper_protection_records as records_module
from trader.sys.service.paper_contract_prices import NativePaperContractPrices
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import NS_PER_MS
from trader_domain.exec_ids import DispatchPurpose, Ownership
from trader_domain.exec_journal import DispatchRecord
from trader_domain.exec_machine import AlgoState, EvidenceSource, apply_algo_evidence
from trader_domain.manage_vocab import ManageAction
from trader_domain.paper_ports import PaperIntentContext
from trader_domain.paper_protection import (
    PaperStopAdjustmentPreparation,
    stop_adjustment_preparation_bytes,
)
from trader_domain.risk_intent import IntentEffect, RiskBook
from trader_domain.risk_verdict import RiskVerdict, VerdictDecision
from trader_domain.user_events import AlgoEvent, OrderEvent
from trader_domain.venue_models import AlgoRequest, CancelRequest, OrderRequest, VenueResult
from trader_domain.venue_ports import DispatchToken
from trader_domain.venue_write_binding import WriteOperation

if TYPE_CHECKING:
    from collections.abc import Mapping
    from contextlib import AbstractContextManager
    from types import FunctionType

    from trader.adapters.paper.venue import PaperVenue
    from trader.admin.ctl.market_source import BinanceMarketSource
    from trader.execution.engine import ExecEngine
    from trader.execution.protection import Cover, ProtectionDesk
    from trader.marketdata.session import MarketHub
    from trader.risk.memory_store import _Root
    from trader.risk.native_paper import NativePaperRiskRepository
    from trader.risk.paper_config import NativePaperConfigurationOwner
    from trader.store.connection import WriterConnection
    from trader.sys.service.management_runtime import (
        NativeManagementAdmission,
        NativeManagementJournalOwner,
    )
    from trader.sys.service.paper_clock import NativePaperClockBundle
    from trader.sys.service.paper_financial_source import (
        NativePaperFinancialSource,
        _EconomicBinding,
        _EconomicOperation,
        _EconomicOutcome,
        _PrimaryReadLoan,
        _RuntimeBinding,
    )
    from trader.sys.service.paper_protection import NativePaperProtection
    from trader.sys.service.paper_protection_records import NativePaperProtectionRecords
    from trader.sys.service.paper_runtime import NativePaperRuntime
    from trader_domain.exec_ids import DispatchKey
    from trader_domain.exec_machine import TradeCommandEvidence, TradeRecord
    from trader_domain.management_command import ManagementRequest
    from trader_domain.paper_ports import PaperSaved, PaperTransition
    from trader_domain.risk_inputs import BracketTable, NativePaperSourceV2
    from trader_domain.venue_models import (
        VenueAlgo,
        VenueBalance,
        VenueConfig,
        VenueFill,
        VenueIncome,
        VenueOrder,
        VenuePosition,
        VenueScope,
    )
    from trader_domain.venues import InstrumentKey


@dataclass(frozen=True, slots=True)
class _ProtectionPlanOwners:
    """Only the original market/clock fields consumed by economic price checks."""

    market: BinanceMarketSource
    clock_bundle: NativePaperClockBundle
    hub: MarketHub
    binding: _RuntimeBinding
    repository: NativePaperRiskRepository


@dataclass(slots=True)
class _ProtectionBinding:
    source: NativePaperFinancialSource
    records: NativePaperProtectionRecords
    prices: NativePaperContractPrices
    owners: _ProtectionPlanOwners
    economic: _EconomicBinding
    stages: dict[asyncio.Task[object], _ProtectionStage] = field(default_factory=dict)
    failures: list[BaseException] = field(default_factory=list)
    closing: bool = False
    revoked: weakref.WeakSet[asyncio.Task[object]] = field(default_factory=weakref.WeakSet)
    origins: dict[asyncio.Task[object], PaperProtectionOrigin] = field(default_factory=dict)


@dataclass(slots=True)
class _ProtectionStage:
    binding: _ProtectionBinding
    caller: asyncio.Task[object]
    origin: PaperProtectionOrigin
    deadline_ns: int
    cover: Cover | None
    desk: ProtectionDesk
    request: AlgoRequest | OrderRequest | CancelRequest | None = None
    revoked: bool = False
    reads: int = 0
    outcome: _ProtectionOutcome | None = None
    delivery: ProtectionCheckpointDeliveryData | None = None
    management_core: NativeManagementJournalOwner | None = None
    management_admission: NativeManagementAdmission | None = None
    journal_deadline_ns: int | None = None
    adjustment: PaperStopAdjustmentPreparation | None = None


@dataclass(frozen=True, slots=True, eq=False, weakref_slot=True)
class _Checkpoint:
    stage: _ProtectionStage
    image: bytes
    payload: dict[str, Any]
    payload_bytes: bytes
    root: _Root
    machine: object
    delivery: ProtectionCheckpointDeliveryData | None = None
    active: list[bool] = field(default_factory=lambda: [True])


@dataclass(frozen=True, slots=True, eq=False)
class _AdjustmentPreparation:
    stage: _ProtectionStage
    preparation: PaperStopAdjustmentPreparation
    preparation_bytes: bytes
    active: list[bool] = field(default_factory=lambda: [True])


@dataclass(frozen=True, slots=True, eq=False, weakref_slot=True)
class _ProtectionOutcome:
    stage: _ProtectionStage
    record: DispatchRecord
    saved: PaperSaved
    payload: str
    result: object


_MARKET_ORIGIN_ARITY = 2


_BINDINGS: weakref.WeakKeyDictionary[
    NativePaperFinancialSource, dict[VenueScope, _ProtectionBinding]
] = weakref.WeakKeyDictionary()
_PENDING: weakref.WeakKeyDictionary[
    NativePaperFinancialSource, dict[asyncio.Task[object], tuple[object, ...]]
] = weakref.WeakKeyDictionary()


def bind_protection(
    records: NativePaperProtectionRecords,
    *,
    clock_bundle: NativePaperClockBundle,
    market: BinanceMarketSource,
    scope: VenueScope,
) -> _ProtectionBinding:
    """Bind one genuine market/Clock/Store graph without requiring ENTRY admission."""
    owner = records_module._owned(records)
    source = owner.runtime._open_source
    if type(source) is not source_module.NativePaperFinancialSource:
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_SOURCE_REQUIRED")
    origin, binding = source_module._economic_bound(source)
    values = native_paper_market_bundle_values(clock_bundle)
    hub = market._hub_required()
    if (
        binding.runtime() is not owner.runtime
        or values["_runtime"] is not owner.runtime
        or values["_repository"] is not owner.repository
        or values["_clock"] is not owner.clock
        or market._bundle is not clock_bundle
        or market._controller is not owner.repository.market_source()
        or hub._clock is not owner.clock
        or source is not owner.runtime._open_source
    ):
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_MARKET_CLOCK_STORE_REQUIRED")
    venues = tuple(venue for venue in binding.venues if venue.scope == scope)
    if len(venues) != 1 or scope.book is not RiskBook.PAPER:
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_OWNED_VENUE_REQUIRED")
    venue = venues[0]
    source_module._economic_venue_binding(source, venue)
    known = _BINDINGS.setdefault(source, {})
    if scope in known:
        raise InvalidCommit("PAPER_PROTECTION_ONCE_BOUND_SCOPE_REQUIRED")
    prices = NativePaperContractPrices(market, clock_bundle=clock_bundle)
    owners = _ProtectionPlanOwners(market, clock_bundle, hub, binding, owner.repository)
    economic = source_module._EconomicBinding(
        weakref.ref(records),
        weakref.ref(records),
        owners,
        weakref.ref(prices),
        venue,
        origin.funding,
    )
    result = _ProtectionBinding(source, records, prices, owners, economic)
    known[scope] = result
    try:
        source_module._economic_prices(economic)
    except BaseException:
        del known[scope]
        prices.close()
        raise
    # Actual original producers replace only the pre-bootstrap refusing DATA ports.
    venue.market.view = hub._view
    venue.market.exchange_time = clock_bundle._reader
    venue.wire.samples = clock_bundle._window
    return result


def protection_stage(
    records: NativePaperProtectionRecords, *, cleanup: bool = False
) -> _ProtectionStage:
    owner = records_module._retiring_owned(records)
    source = owner.runtime._open_source
    if type(source) is not source_module.NativePaperFinancialSource:
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_SOURCE_REQUIRED")
    task = asyncio.current_task()
    matches = tuple(
        stage
        for binding in _BINDINGS.get(source, {}).values()
        for caller, stage in binding.stages.items()
        if binding.records is records and caller is task
    )
    if len(matches) != 1 or task is None:
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_DEBT_STAGE_REQUIRED")
    stage = matches[0]
    _stage_current(stage, cleanup=cleanup)
    return stage


def _stage_current(
    stage: _ProtectionStage, *, cleanup: bool = False, deadline_ns: int | None = None
) -> None:
    if type(stage) is not _ProtectionStage:
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_STAGE_REQUIRED")
    binding = stage.binding
    source_module._CHECK_SOURCE(binding.source, allow_closed=cleanup)
    if (
        _BINDINGS.get(binding.source, {}).get(binding.economic.venue.scope) is not binding
        or binding.stages.get(stage.caller) is not stage
        or stage.desk._checkpoint_owner is not binding.records
        or (stage.cover is not None and stage.desk.cover(stage.origin.trade_id) is not stage.cover)
        or (
            not cleanup
            and (
                stage.revoked
                or stage.caller in binding.revoked
                or binding.closing
                or stage.caller.done()
            )
        )
    ):
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_STAGE_CHANGED")
    if not cleanup:
        owner = records_module._cleanup_owned(binding.records)
        bound = stage.deadline_ns if deadline_ns is None else deadline_ns
        if owner.clock.monotonic_ns() >= bound:
            raise InvalidCommit("PAPER_PROTECTION_STAGE_HORIZON_EXPIRED")


def select_economic(
    source: NativePaperFinancialSource,
    operation: object | None = None,
    *,
    saved: PaperSaved | None = None,
) -> _EconomicBinding | None:
    """Select only an already issued own operation; ordinary ENTRY keeps its binding."""
    origin = source_module._CHECK_SOURCE(source, allow_closed=operation is not None)
    if len(origin.bound) != 1:
        raise InvalidCommit("PAPER_PROTECTION_ONE_SOURCE_BINDING_REQUIRED")
    if operation is not None:
        matches = tuple(
            binding.economic
            for binding in _BINDINGS.get(source, {}).values()
            if binding.economic.issued.get(id(operation), (None,))[0] is operation
        )
    elif saved is not None:
        matches = tuple(
            binding
            for binding in economic_bindings(source)
            if any(
                type(issued.phase.physical) is _NativeEconomicCommit
                and issued.phase.physical.full.saved is saved
                for issued, _witness in binding.issued.values()
            )
        )
    else:
        task = asyncio.current_task()
        matches = tuple(
            binding.economic
            for binding in _BINDINGS.get(source, {}).values()
            if task in binding.stages or task in binding.economic.operations
        )
    if len(matches) > 1:
        raise InvalidCommit("PAPER_PROTECTION_AMBIGUOUS_OPERATION_OWNER")
    return matches[0] if matches else origin.bound[0].economic


def economic_bindings(source: NativePaperFinancialSource) -> tuple[_EconomicBinding, ...]:
    origin = source_module._CHECK_SOURCE(source, allow_closed=True)
    if len(origin.bound) != 1:
        raise InvalidCommit("PAPER_PROTECTION_ONE_SOURCE_BINDING_REQUIRED")
    first = origin.bound[0].economic
    return (() if first is None else (first,)) + tuple(
        binding.economic for binding in _BINDINGS.get(source, {}).values()
    )


def protection_cover_kind() -> type[object]:
    return records_module.protection_cover_type()


def construct_protection(
    source: NativePaperFinancialSource,
    runtime: NativePaperRuntime,
    clock_bundle: NativePaperClockBundle,
    market: BinanceMarketSource,
) -> NativePaperProtection:
    from trader.sys.service import paper_protection  # noqa: PLC0415 -- Original producer declares at EOF before its first construction.

    _origin, binding = source_module._economic_bound(source)
    if binding.runtime() is not runtime:
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_RUNTIME_REQUIRED")
    producer = paper_protection.NativePaperProtection(
        runtime, clock_bundle=clock_bundle, market=market
    )
    owner = paper_protection._owner(producer)
    if (
        owner.binding.source is not source
        or records_module._retiring_owned(owner.records).runtime is not runtime
    ):
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_PRODUCER_GRAPH_REQUIRED")
    return producer


def require_protection(
    source: NativePaperFinancialSource,
    runtime: NativePaperRuntime,
    producer: object,
) -> NativePaperProtection:
    from trader.sys.service import paper_protection  # noqa: PLC0415 -- Avoid the producer/Source import cycle.

    if not isinstance(producer, paper_protection.NativePaperProtection):
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_PRODUCER_REQUIRED")
    owner = paper_protection._owner(producer)
    if (
        owner.binding.source is not source
        or records_module._retiring_owned(owner.records).runtime is not runtime
    ):
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_PRODUCER_GRAPH_REQUIRED")
    return producer


def actor_operations(
    binding: _EconomicBinding,
) -> tuple[object, ExecEngine, Mapping[str, FunctionType]] | None:
    """Fixed original protection actor path; never a settings/ENTRY role alias."""
    issuer = records_module._NATIVE_PAPER_PROTECTION_ISSUER
    if type(binding.records) is not issuer.actor:
        return None
    actor = cast("NativePaperProtectionRecords", binding.records)
    owner = records_module._cleanup_owned(actor)
    engine = records_module._engine(actor, owner)
    if engine._writes is not binding.venue:
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_VENUE_WRITER_REQUIRED")
    return (
        owner,
        engine,
        issuer.operations,
    )


async def read_origin(  # noqa: PLR0913 -- Original Core row metadata and immutable Risk predecessor are explicit, without a parallel DTO.
    binding: _ProtectionBinding,
    publication_id: str | None,
    event_ordinal: int | None,
    *,
    deadline_ns: int,
    management_command: ManagementRequest | None = None,
    risk_record_hash: str | None = None,
    core_record_ref: str | None = None,
    core_record_revision: int | None = None,
    core_record_sha256: str | None = None,
    replacement_deadline_mono_ns: int | None = None,
) -> PaperProtectionOrigin:
    """Real same-Writer observation; the parent retained task must survive its waiter."""
    source = binding.source
    origin, runtime_binding = source_module._economic_bound(source)
    owner = records_module._owned(binding.records)
    caller = asyncio.current_task()
    pending = _PENDING.setdefault(source, {})
    if (
        caller is None
        or pending
        or runtime_binding.operating_pending
        or runtime_binding.operating_cuts
        or binding.stages
        or binding.closing
        or caller in binding.revoked
        or type(deadline_ns) is not int
        or origin.clock.monotonic_ns() >= deadline_ns
    ):
        raise InvalidCommit("PAPER_PROTECTION_EXCLUSIVE_ORIGINAL_READ_REQUIRED")
    paper = source_module._paper(runtime_binding)
    management = management_command is not None
    if management and any(
        value is None
        for value in (risk_record_hash, core_record_ref, core_record_revision, core_record_sha256)
    ):
        raise InvalidCommit("PAPER_MANAGEMENT_ORIGINAL_CORE_RISK_CAPTURE_REQUIRED")
    method = source_module._economic_store_method(
        paper,
        "_read_native_management_origin" if management else "_read_native_protection_origin",
    )
    root, machine = owner.repository._capture_root(), owner.repository.machine_snapshot()
    pending[caller] = (binding, root, machine, deadline_ns)
    try:
        async with owner.repository.admission(RiskBook.PAPER):
            result = await paper.owner.run(
                lambda writer: (
                    method(
                        paper,
                        writer,
                        management_command,
                        risk_record_hash=risk_record_hash,
                        core_record_ref=core_record_ref,
                        core_record_revision=core_record_revision,
                        core_record_sha256=core_record_sha256,
                        replacement_deadline_mono_ns=replacement_deadline_mono_ns,
                        deadline_ns=deadline_ns,
                    )
                    if management
                    else method(
                        paper, writer, publication_id, event_ordinal, deadline_ns=deadline_ns
                    )
                )
            )
        if (
            not same_financial_root(owner.repository._capture_root(), root)
            or owner.repository.machine_snapshot() != machine
            or type(result) is not PaperProtectionOrigin
            or result.current_publication_id != machine.publication_id
            or origin.clock.monotonic_ns() >= deadline_ns
            or caller in binding.revoked
        ):
            raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_READ_RETURN_CHANGED")
        binding.origins[caller] = result
        return result
    finally:
        # Actual queue barrier, even on cancellation; parent never cancels this
        # retained task merely because its observer withdrew.
        await paper.owner.run(lambda writer: source_module._economic_barrier(paper, writer))
        del pending[caller]


def require_protection_envelope(
    source: NativePaperFinancialSource,
    venue: PaperVenue,
    token: DispatchToken,
    request: AlgoRequest | OrderRequest | CancelRequest,
    deadline_ns: int,
) -> None:
    operation = source_module._economic_operation_current(source, venue)
    stage = operation.protection
    if type(stage) is not _ProtectionStage:
        raise InvalidCommit("PAPER_PROTECTION_ISSUED_ECONOMIC_STAGE_REQUIRED")
    _stage_current(stage)
    if (
        type(token) is not DispatchToken
        or operation.token is not token
        or operation.deadline_ns != deadline_ns
        or stage.request is None
        or operation.setting is not None
        or type(operation.record) is not DispatchRecord
    ):
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_COMMAND_REQUIRED")
    records_module.check_reducing_dispatch(operation.record, request, stage.origin)


def protection_in_task(
    source: NativePaperFinancialSource,
    venue: PaperVenue,
    token: DispatchToken,
    request: AlgoRequest | OrderRequest | CancelRequest,  # noqa: ARG001 -- Keep call ABI; request DATA does not select the retained resource owner.
    deadline_ns: int,
) -> bool:
    economic = select_economic(source)
    task = asyncio.current_task()
    operation = None if economic is None or task is None else economic.operations.get(task)
    return (
        type(operation) is source_module._EconomicOperation
        and type(operation.protection) is _ProtectionStage
        and economic is not None
        and economic.venue is venue
        and operation.token is token
        and operation.protection.request is not None
        and operation.deadline_ns == deadline_ns
    )


def protection_algo_data(
    source: NativePaperFinancialSource,
    venue: PaperVenue,
    token: DispatchToken,
    request: AlgoRequest,
    deadline_ns: int,
) -> AlgoRequest:
    require_protection_envelope(source, venue, token, request, deadline_ns)
    expected = dict(request)
    expected["envelope"] = None
    return AlgoRequest.model_validate(expected, strict=True)


def protection_order_data(
    source: NativePaperFinancialSource,
    venue: PaperVenue,
    token: DispatchToken,
    request: OrderRequest,
    deadline_ns: int,
) -> OrderRequest:
    require_protection_envelope(source, venue, token, request, deadline_ns)
    expected = dict(request)
    expected["envelope"] = None
    return OrderRequest.model_validate(expected, strict=True)


def transition_operation(operation: _EconomicOperation) -> str:
    if type(operation.protection) is not _ProtectionStage:
        raise InvalidCommit("PAPER_PROTECTION_ISSUED_STAGE_REQUIRED")
    request = operation.request
    if type(request) is AlgoRequest:
        return "SUBMIT_ALGO"
    if type(request) is OrderRequest:
        return "SUBMIT_ORDER"
    if type(request) is CancelRequest:
        return "CANCEL_ALGO" if request.store.value == "ALGO" else "CANCEL_ORDER"
    raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_REDUCING_REQUEST_REQUIRED")


def check_economic_stage(source: NativePaperFinancialSource, operation: _EconomicOperation) -> None:
    """Worker and loop checks use the same issued parent; no Task lookup on Writer."""
    stage = operation.protection
    if type(stage) is not _ProtectionStage:
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_ECONOMIC_STAGE_REQUIRED")
    _stage_current(stage)
    request, record = operation.request, operation.record
    if (
        stage.binding.source is not source
        or operation.binding is not stage.binding.economic
        or operation.caller is not stage.caller
        or stage.request is None
        or type(record) is not DispatchRecord
        or not isinstance(request, (AlgoRequest, OrderRequest, CancelRequest))
    ):
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_ECONOMIC_REQUEST_CHANGED")
    records_module.check_reducing_dispatch(record, request, stage.origin)
    require_management_admission(stage, caller=operation.caller)


def require_management_admission(stage: _ProtectionStage, *, caller: asyncio.Task[object]) -> None:
    """Check only new management action authority, including on the PAPER Writer."""
    if stage.origin.management_command is None:
        return
    admission = stage.management_admission
    if admission is None or caller is not stage.caller:
        raise InvalidCommit("PAPER_MANAGEMENT_ORIGINAL_ADMISSION_REQUIRED")
    admission.require_current(caller=caller)


def claim_economic_stage(source: NativePaperFinancialSource, operation: _EconomicOperation) -> None:
    """Accept this retained attempt after its actual final PAPER pre-effect checks.

    The caller is the existing economic_predecessor Writer callback immediately
    before the original PAPER transaction. This short metadata claim performs
    no I/O and cannot turn a later FULL/error into a NOT_SENT or ACK.
    """
    stage = operation.protection
    if type(stage) is not _ProtectionStage or stage.binding.source is not source:
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_ECONOMIC_STAGE_REQUIRED")
    if stage.origin.management_command is not None:
        require_management_admission(stage, caller=operation.caller)
        admission = stage.management_admission
        if admission is None:
            raise InvalidCommit("PAPER_MANAGEMENT_ORIGINAL_ADMISSION_REQUIRED")
        admission.claim(operation, caller=operation.caller)


async def dispatch_economic(operation: _EconomicOperation) -> object:
    stage = operation.protection
    if type(stage) is not _ProtectionStage:
        raise InvalidCommit("PAPER_PROTECTION_ISSUED_STAGE_REQUIRED")
    source, venue = stage.binding.source, operation.binding.venue
    token, request = operation.token, operation.request
    if type(token) is not DispatchToken or not isinstance(
        request, (AlgoRequest, OrderRequest, CancelRequest)
    ):
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_TYPED_OPERATION_REQUIRED")
    require_protection_envelope(source, venue, token, request, operation.deadline_ns)
    selected = {
        "SUBMIT_ALGO": WriteOperation.ALGO_NEW,
        "SUBMIT_ORDER": WriteOperation.ORDER_NEW,
        "CANCEL_ALGO": WriteOperation.ALGO_CANCEL,
        "CANCEL_ORDER": WriteOperation.ORDER_CANCEL,
    }[transition_operation(operation)]
    return await _dispatch_write(venue, selected, token, request, operation.deadline_ns)


def check_core_data(
    source: NativePaperFinancialSource,
    operation: _EconomicOperation,
    transition: PaperTransition,
) -> None:
    request = operation.request
    token = operation.token
    if type(token) is not DispatchToken:
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_DISPATCH_TOKEN_REQUIRED")
    expected: AlgoRequest | OrderRequest
    actual: tuple[AlgoRequest | OrderRequest, ...]
    if type(request) is CancelRequest or transition.reply_kind == "NONE":
        return
    if type(request) is AlgoRequest:
        expected = protection_algo_data(
            source, operation.binding.venue, token, request, operation.deadline_ns
        )
        actual = tuple(
            row.request
            for engine in transition.state.engines
            for row in engine.algos
            if row.request.dispatch_key == request.dispatch_key
        )
    elif type(request) is OrderRequest:
        expected = protection_order_data(
            source, operation.binding.venue, token, request, operation.deadline_ns
        )
        actual = tuple(
            row.request
            for engine in transition.state.engines
            for row in engine.orders
            if row.request.dispatch_key == request.dispatch_key
        )
    else:
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_CORE_DATA_REQUIRED")
    if actual != (expected,):
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_CORE_PROJECTION_CHANGED")


async def _capture_send_read(
    stage: _ProtectionStage,
    record: DispatchRecord,
    body: str,
    caller: asyncio.Task[object],
    lease: object,
    read_deadline: int,
) -> tuple[Any, ...]:
    _stage_current(stage)
    owner = records_module._owned(stage.binding.records)
    actor = stage.binding.records
    engine = records_module._engine(actor, owner)
    origin = source_module._CHECK_SOURCE(stage.binding.source)
    snapshot = owner.repository.read(RiskBook.PAPER)
    if snapshot is None or origin.clock.monotonic_ns() >= read_deadline:
        raise InvalidCommit("PAPER_PROTECTION_CURRENT_FINANCIAL_ROOT_REQUIRED")
    read_source = await owner.repository.capture_source_async(
        snapshot.stamp, deadline_ns=read_deadline
    )
    _runtime, _metadata, _storage, _clock, _wait, _pins, _publisher, configured = _runtime_capture(
        owner.repository
    )
    before = owner.repository._capture_root()
    machine = owner.repository.machine_snapshot()
    if (
        dict(machine.dispatches).get(record.key) != body
        or dict(machine.dispatch_states).get(record.key) != "SENT"
        or records_module._task(actor, owner, engine) != (caller, lease)
    ):
        raise InvalidCommit("PAPER_PROTECTION_TX2_CHANGED_DURING_READ")
    # This is the historical original entry receipt retained by the same
    # Root, not a new entry approval and not an unexpired-entry requirement.
    known = source_module._economic_known(before, stage.origin.dispatch)
    if known.answer.approval != stage.origin.approval:
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_SEALED_PARENT_REQUIRED")
    for key in origin.keys:
        await source_module._FUNDING["refresh"](
            origin.funding, key, deadline_ns=read_deadline, max_age_ns=origin.max_age_ns
        )
    return before, machine, read_source, configured, known


def _retain_protection_operation(
    source: NativePaperFinancialSource,
    operation: _EconomicOperation,
    runtime_binding: _RuntimeBinding,
) -> asyncio.Task[_EconomicOutcome]:
    ready = asyncio.Event()
    retained = runtime_binding.loop.create_task(source._run_economic(operation, ready))
    operation.phase.task = retained
    operation.binding.operations[retained] = operation
    operation.binding.issued[id(operation)] = operation, ()
    ready.set()
    return retained


async def _observe_protection_operation(
    operation: _EconomicOperation, retained: asyncio.Task[_EconomicOutcome]
) -> VenueResult[VenueAlgo | VenueOrder]:
    try:
        outcome = await asyncio.shield(retained)
    except BaseException:
        operation.phase.revoked = True
        raise
    if outcome.error is not None:
        raise outcome.error
    if type(outcome.value) is not VenueResult:
        raise InvalidCommit("PAPER_PROTECTION_ACTUAL_VENUE_RESULT_REQUIRED")
    return cast("VenueResult[VenueAlgo | VenueOrder]", outcome.value)


def management_position_matches(
    command: ManagementRequest,
    previous: tuple[TradeRecord, ...],
    current: tuple[TradeRecord, ...],
) -> bool:
    """Compare only this native position's actual governing ownership/cover facts."""
    key = command.intent.instrument_key
    before = tuple(trade for trade in previous if trade.key == key)
    after = tuple(trade for trade in current if trade.key == key)
    if len(before) != 1 or len(after) != 1:
        return False
    left, right = before[0], after[0]
    quantity = command.step.quantity
    if (
        quantity is None
        or quantity > right.open_quantity
        or (command.step.action is ManageAction.CLOSE and quantity != right.open_quantity)
        or (command.step.action is ManageAction.REDUCE and quantity >= right.open_quantity)
    ):
        return False
    return (
        left.trade_id == right.trade_id == command.intent.trade_ref
        and left.scope == right.scope
        and right.scope.book is command.intent.book
        and left.family is right.family
        and left.entry_side is right.entry_side
        and left.entry_client_ids == right.entry_client_ids
        and left.open_quantity == right.open_quantity
        and left.stop == right.stop
    )


async def _recapture_management_handoff(  # noqa: PLR0913 -- Existing exact request/claim/read budget and Source observations stay explicit.
    stage: _ProtectionStage,
    record: DispatchRecord,
    body: str,
    caller: asyncio.Task[object],
    lease: object,
    read_deadline: int,
    *,
    resources: AsyncExitStack,
    previous_source: NativePaperSourceV2,
    previous_configured: NativePaperConfigurationOwner,
) -> tuple[Any, ...]:
    command = stage.origin.management_command
    if command is None:
        raise InvalidCommit("PAPER_MANAGEMENT_ORIGINAL_COMMAND_REQUIRED")
    owner = records_module._owned(stage.binding.records)
    prior_epoch = owner.repository._configuration
    prior_inputs = previous_configured._inputs
    # No foreign Paper admission/venue lock spans Core's actual Writer I/O.
    await resources.aclose()
    await recheck_management(stage)
    await resources.enter_async_context(owner.repository.admission(RiskBook.PAPER))
    fresh = await _capture_send_read(stage, record, body, caller, lease, read_deadline)
    _before, _machine, current_source, configured, _known = fresh
    if (
        configured is not previous_configured
        or owner.repository._configuration is not prior_epoch
        or configured._inputs != prior_inputs
    ):
        raise InvalidCommit("PAPER_MANAGEMENT_HANDOFF_CONFIGURATION_CHANGED")
    receipt = records_module.management_risk_receipt(owner.repository, command)
    verdict = receipt.answer.verdict
    if (
        receipt.records[-1] != stage.origin.management_risk_check
        or verdict.decision is not VerdictDecision.APPROVED
        or verdict.effect is not IntentEffect.RISK_REDUCING
        or verdict.dry_run
        or not management_position_matches(
            command, previous_source.owned_trades, current_source.owned_trades
        )
    ):
        raise InvalidCommit("PAPER_MANAGEMENT_HANDOFF_GOVERNING_FACTS_CHANGED")
    return fresh


async def submit_protection(  # noqa: PLR0915 -- Keep original send cap and exact retained-resource transfer together.
    source: NativePaperFinancialSource,
    venue: PaperVenue,
    token: DispatchToken,
    request: AlgoRequest | OrderRequest | CancelRequest,
    *,
    deadline_ns: int,
) -> VenueResult[VenueAlgo | VenueOrder]:
    """Actual TX2 handoff into the original retained economic transaction worker."""
    origin, runtime_binding = source_module._economic_bound(source)
    economic = select_economic(source)
    if economic is None or economic.venue is not venue:
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_ECONOMIC_BINDING_REQUIRED")
    actor = cast("NativePaperProtectionRecords", economic.records)
    stage = protection_stage(actor)
    owner = records_module._owned(actor)
    engine = records_module._engine(actor, owner)
    caller, lease = records_module._task(actor, owner, engine)
    if (
        economic.operations
        or economic.issued
        or economic.failures
        or runtime_binding.operating_pending
        or runtime_binding.operating_cuts
        or type(token) is not DispatchToken
        or token.key != request.dispatch_key
        or stage.request is None
        or caller is not stage.caller
        or type(deadline_ns) is not int
    ):
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_TX2_TASK_REQUIRED")
    machine = owner.repository.machine_snapshot()
    body = dict(machine.dispatches).get(token.key)
    if body is None or dict(machine.dispatch_states).get(token.key) != "SENT":
        raise InvalidCommit("PAPER_PROTECTION_ACTUAL_TX2_REQUIRED")
    record = DispatchRecord.from_body(loads_strict(body.encode("ascii")))
    records_module.check_reducing_dispatch(record, request, stage.origin)
    if dict(lease.entries).get(record.key) != canonical_bytes(record.body()):
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_TX1_TASK_REQUIRED")
    verb = (
        WriteOperation.ALGO_NEW
        if isinstance(request, AlgoRequest)
        else (
            WriteOperation.ORDER_NEW
            if isinstance(request, OrderRequest)
            else (
                WriteOperation.ALGO_CANCEL
                if request.store.value == "ALGO"
                else WriteOperation.ORDER_CANCEL
            )
        )
    )
    row = engine._row(verb, record.scope.segment)
    if _bind(verb, row, request, record, venue, engine._boot_id) != request:
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_BINDING_CHANGED")
    _handoff, sign = send_window(record, engine.bounds)
    deadline = min(deadline_ns, sign, stage.deadline_ns)
    if record.key.purpose is DispatchPurpose.PROTECT_STOP:
        if stage.origin.management_command is None:
            deadline = min(
                deadline,
                stage.origin.first_fill_mono_ns
                + stage.origin.facts.protection_deadline_mono_ns
                - stage.origin.facts.now_mono_ns,
            )
        elif stage.origin.replacement_deadline_mono_ns is None:
            raise InvalidCommit("PAPER_MANAGEMENT_ORIGINAL_REPLACEMENT_CAP_REQUIRED")
        else:
            deadline = min(deadline, stage.origin.replacement_deadline_mono_ns)
    read_deadline = min(deadline, origin.clock.monotonic_ns() + origin.read_wait_ns)
    resources, transferred = AsyncExitStack(), False
    try:
        await resources.enter_async_context(owner.repository.admission(RiskBook.PAPER))
        _stage_current(stage)
        before, machine, read_source, configured, known = await _capture_send_read(
            stage,
            record,
            body,
            caller,
            lease,
            read_deadline,
        )
        command = stage.origin.management_command
        if command is not None:
            before, machine, read_source, configured, known = await _recapture_management_handoff(
                stage,
                record,
                body,
                caller,
                lease,
                read_deadline,
                resources=resources,
                previous_source=read_source,
                previous_configured=configured,
            )
        await resources.enter_async_context(venue._lock)
        _stage_current(stage)
        phase = source_module._EconomicPhase(resources=resources)
        operation = source_module._EconomicOperation(
            weakref.ref(source),
            economic,
            caller,
            lease,
            actor,
            engine,
            economic.prices,
            before,
            owner.repository._digest,
            machine,
            owner.repository._store,
            configured,
            owner.repository._configuration,
            record,
            request,
            canonical_bytes(request.model_dump(mode="json")),
            token,
            known,
            _fingerprint(known),
            read_source,
            deadline,
            phase,
            protection=stage,
        )
        retained = _retain_protection_operation(source, operation, runtime_binding)
        transferred = True
        return await _observe_protection_operation(operation, retained)
    finally:
        if not transferred:
            await resources.aclose()


async def begin_stage(  # noqa: PLR0913 -- Existing owned command/Core admission and original bounds remain explicit.
    binding: _ProtectionBinding,
    origin: PaperProtectionOrigin,
    desk: ProtectionDesk,
    *,
    deadline_ns: int,
    verify_deadline_ms: int,
    management_core: NativeManagementJournalOwner | None = None,
    management_admission: NativeManagementAdmission | None = None,
    journal_deadline_ns: int | None = None,
) -> _ProtectionStage:
    caller = asyncio.current_task()
    if (
        caller is None
        or binding.origins.get(caller) != origin
        or binding.stages
        or desk._checkpoint_owner is not binding.records
    ):
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_OBSERVED_ORIGIN_REQUIRED")
    _require_receiver_idle(binding.source)
    if origin.management_command is not None and (
        management_core is None or management_admission is None or journal_deadline_ns is None
    ):
        raise InvalidCommit("PAPER_MANAGEMENT_ORIGINAL_LOGICAL_CALL_REQUIRED")
    stage = _ProtectionStage(
        binding,
        caller,
        origin,
        deadline_ns,
        None,
        desk,
        management_core=management_core,
        management_admission=management_admission,
        journal_deadline_ns=journal_deadline_ns,
    )
    binding.stages[caller] = stage
    del binding.origins[caller]
    paper = source_module._paper(source_module._CHECK_SOURCE(binding.source).bound[0])
    method = source_module._economic_store_method(paper, "_read_native_protection_checkpoint")
    previous = await paper.owner.run(
        lambda writer: method(
            paper,
            writer,
            origin,
            deadline_ns=deadline_ns if journal_deadline_ns is None else journal_deadline_ns,
        )
    )
    if previous is not None:
        actor = records_module._owned(binding.records)
        engine = records_module._engine(binding.records, actor)
        cover = (
            records_module.decode_management_cover(previous[1], origin)
            if origin.management_command is not None
            else records_module.decode_cover(
                previous[1],
                origin,
                current_boot_id=engine._boot_id,
                verify_deadline_ms=verify_deadline_ms,
            )
        )
        if (
            desk._covers.get(origin.trade_id) is not None
            and records_module.cover_bytes(desk.cover(origin.trade_id)) != previous[1]
        ):
            raise InvalidCommit("PAPER_PROTECTION_IN_MEMORY_CHECKPOINT_CHANGED")
        desk._covers[origin.trade_id] = cover
        stage.cover = cover
    _stage_current(stage)
    return stage


async def recheck_management(stage: _ProtectionStage) -> None:
    """Same Core owner checks its original row outside every Paper Writer wait."""
    command = stage.origin.management_command
    if command is None:
        return
    _stage_current(stage)
    require_management_admission(stage, caller=stage.caller)
    core, reference, bound = (
        stage.management_core,
        stage.origin.core_record_ref,
        stage.journal_deadline_ns,
    )
    if core is None or reference is None or bound is None:
        raise InvalidCommit("PAPER_MANAGEMENT_ORIGINAL_LOGICAL_CALL_REQUIRED")
    await core.recheck_pending(command, reference, journal_deadline_ns=bound)
    _stage_current(stage)
    require_management_admission(stage, caller=stage.caller)


def management_intent_context(
    stage: _ProtectionStage, key: DispatchKey
) -> PaperIntentContext | None:
    command, check = stage.origin.management_command, stage.origin.management_risk_check
    if command is None:
        return None
    _stage_current(stage)
    if check is None or key.intent_id != command.intent.intent_id:
        raise InvalidCommit("PAPER_MANAGEMENT_EXACT_RISK_CONTEXT_REQUIRED")
    verdict = RiskVerdict.from_record(check.verdict)
    return PaperIntentContext(
        dispatch_key=key,
        origin="SYSTEM",
        limit_set_hash=verdict.limit_set_hash,
        verdict_id=verdict.verdict_hash,
        reservation_id=None,
        strategy_version_id=command.intent.strategy_version_id,
        decision_id=command.intent.decision_id,
    )


def management_sequence(stage: _ProtectionStage) -> int:
    """The actual same-Writer publication coordinate, never a manufactured ACK."""
    _stage_current(stage, cleanup=True)
    paper = source_module._paper(
        source_module._CHECK_SOURCE(stage.binding.source, allow_closed=True).bound[0]
    )
    current = paper._risk_publication
    if current is None:
        raise InvalidCommit("PAPER_MANAGEMENT_ACTUAL_PUBLICATION_REQUIRED")
    return current.audit_sequence


def adjustment_preparation(
    source: NativePaperFinancialSource, captured: object, writer: WriterConnection
) -> PaperStopAdjustmentPreparation:
    """Read original retained DATA without renewing new-action admission."""
    if type(captured) is not _AdjustmentPreparation or not captured.active[0]:
        raise InvalidCommit("PAPER_MANAGEMENT_ORIGINAL_ADJUSTMENT_CAPTURE_REQUIRED")
    stage = captured.stage
    _stage_current(stage, cleanup=True)
    paper = source_module._paper(source_module._CHECK_SOURCE(source, allow_closed=True).bound[0])
    if (
        stage.binding.source is not source
        or not paper.owner.audit_connection_is_owned(writer)
        or stop_adjustment_preparation_bytes(captured.preparation) != captured.preparation_bytes
        or stage.origin.management_command != captured.preparation.management_command
        or stage.origin.core_record_ref != captured.preparation.core_record_ref
        or stage.origin.core_record_revision != captured.preparation.core_record_revision
        or stage.origin.core_record_sha256 != captured.preparation.core_record_sha256
    ):
        raise InvalidCommit("PAPER_MANAGEMENT_ORIGINAL_ADJUSTMENT_CAPTURE_CHANGED")
    return captured.preparation


def check_adjustment_preparation(
    source: NativePaperFinancialSource, captured: object, writer: WriterConnection
) -> PaperStopAdjustmentPreparation:
    """Only synchronous metadata/clock checks run inside the preparation FULL."""
    preparation = adjustment_preparation(source, captured, writer)
    assert isinstance(captured, _AdjustmentPreparation)
    stage = captured.stage
    _stage_current(stage)
    require_management_admission(stage, caller=stage.caller)
    core, cover = stage.management_core, stage.cover
    if (
        core is None
        or cover is None
        or records_module.cover_bytes(cover).decode("ascii") != preparation.before_cover_json
        or cover.trade != preparation.before
        or stage.desk._keys.replace_max_gap_ms != preparation.replace_max_gap_ms
        or core._clock.monotonic_ns() >= preparation.replacement_deadline_mono_ns
    ):
        raise InvalidCommit("PAPER_MANAGEMENT_ADJUSTMENT_GOVERNING_FACTS_CHANGED")
    return preparation


def adjustment_read_deadline(
    source: NativePaperFinancialSource, captured: object, writer: WriterConnection
) -> int:
    adjustment_preparation(source, captured, writer)
    assert isinstance(captured, _AdjustmentPreparation)
    bound = captured.stage.journal_deadline_ns
    if bound is None:
        raise InvalidCommit("PAPER_MANAGEMENT_ORIGINAL_JOURNAL_BOUND_REQUIRED")
    return bound


def _install_adjustment(
    stage: _ProtectionStage,
    preparation: PaperStopAdjustmentPreparation,
    before: TradeRecord,
    evidence: TradeCommandEvidence,
    moved: TradeRecord,
) -> int:
    if (
        preparation.before != before
        or preparation.evidence != evidence
        or preparation.moved != moved
        or preparation.management_risk_check != stage.origin.management_risk_check
        or preparation.core_record_ref != stage.origin.core_record_ref
        or preparation.core_record_revision != stage.origin.core_record_revision
        or preparation.core_record_sha256 != stage.origin.core_record_sha256
    ):
        raise InvalidCommit("PAPER_MANAGEMENT_ORIGINAL_ADJUSTMENT_PREPARATION_CHANGED")
    stage.adjustment = preparation
    stage.origin = replace(
        stage.origin, replacement_deadline_mono_ns=preparation.replacement_deadline_mono_ns
    )
    return preparation.replacement_deadline_mono_ns


async def checkpoint_adjustment(
    records: NativePaperProtectionRecords,
    desk: ProtectionDesk,
    before: TradeRecord,
    evidence: TradeCommandEvidence,
    moved: TradeRecord,
    *,
    deadline_ns: int,
) -> int:
    """Save factual preparation once, before changing the cover or native I/O.

    The caller releases Desk ownership around this Core/PAPER I/O. A returned
    cap never substitutes fresh admission or evidence of a native effect.
    """
    stage = protection_stage(records, cleanup=True)
    command = stage.origin.management_command
    core, admission, bound = (
        stage.management_core,
        stage.management_admission,
        stage.journal_deadline_ns,
    )
    cover = stage.cover
    if (
        desk is not stage.desk
        or command is None
        or command.step.action is not ManageAction.TIGHTEN_STOP
        or command.operation_horizon is None
        or core is None
        or admission is None
        or bound is None
        or cover is None
        or before.trade_id != stage.origin.trade_id
    ):
        raise InvalidCommit("PAPER_MANAGEMENT_ACTUAL_ADJUSTMENT_OWNER_REQUIRED")
    source = stage.binding.source
    paper = source_module._paper(source_module._CHECK_SOURCE(source, allow_closed=True).bound[0])
    read = source_module._economic_store_method(paper, "_read_native_management_adjustment")
    existing = await paper.owner.run(lambda writer: read(paper, writer, command, deadline_ns=bound))
    if existing is not None:
        preparation = cast("tuple[object, PaperStopAdjustmentPreparation]", existing)[1]
        return _install_adjustment(stage, preparation, before, evidence, moved)
    _stage_current(stage)
    await recheck_management(stage)
    check, reference, revision, digest = (
        stage.origin.management_risk_check,
        stage.origin.core_record_ref,
        stage.origin.core_record_revision,
        stage.origin.core_record_sha256,
    )
    if check is None or reference is None or revision is None or digest is None:
        raise InvalidCommit("PAPER_MANAGEMENT_ORIGINAL_ADJUSTMENT_BINDING_REQUIRED")
    # Actual Core-Writer measurement, freshly checked above; no FS read on Core
    # or inside FULL, and no historical entry boot/namespace is substituted.
    measured = admission._measured
    prepared = core._clock.monotonic_ns()
    gap = desk._keys.replace_max_gap_ms
    if (
        type(deadline_ns) is not int
        or prepared >= deadline_ns
        or deadline_ns > prepared + gap * NS_PER_MS
    ):
        raise InvalidCommit("PAPER_MANAGEMENT_REGISTERED_REPLACEMENT_WINDOW_REQUIRED")
    preparation = PaperStopAdjustmentPreparation(
        primary_publication_id=stage.origin.publication_id,
        event_ordinal=stage.origin.event_ordinal,
        before_cover_json=records_module.cover_bytes(cover).decode("ascii"),
        before=before,
        evidence=evidence,
        moved=moved,
        management_command=command,
        management_risk_check=check,
        management_risk_prior_record_hash=stage.origin.management_risk_prior_record_hash,
        core_record_ref=reference,
        core_record_revision=revision,
        core_record_sha256=digest,
        prepared_mono_ns=prepared,
        boot_id=measured.boot_id,
        time_namespace=measured.time_namespace,
        replace_max_gap_ms=gap,
        window_deadline_mono_ns=deadline_ns,
        replacement_deadline_mono_ns=min(command.operation_horizon.deadline_mono_ns, deadline_ns),
    )
    captured = _AdjustmentPreparation(
        stage, preparation, stop_adjustment_preparation_bytes(preparation)
    )
    method = source_module._economic_store_method(paper, "_prepare_native_management_adjustment")
    try:
        result = await paper.owner.run(lambda writer: method(paper, writer, captured))
        stored = cast("tuple[object, PaperStopAdjustmentPreparation]", result)[1]
        if stored != preparation:
            raise InvalidCommit("PAPER_MANAGEMENT_ORIGINAL_ADJUSTMENT_FULL_CHANGED")
        return _install_adjustment(stage, stored, before, evidence, moved)
    finally:
        await paper.owner.run(lambda writer: source_module._economic_barrier(paper, writer))
        captured.active[0] = False


async def checkpoint_protection(
    records: NativePaperProtectionRecords,
    desk: ProtectionDesk,
    trade_id: str,
) -> None:
    from hashlib import sha256  # noqa: PLC0415 -- Canonical DATA digest, no filesystem input.

    stage = protection_stage(records)
    if desk is not stage.desk or trade_id != stage.origin.trade_id:
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_DESK_CHECKPOINT_REQUIRED")
    cover = desk.cover(trade_id)
    if stage.cover is None:
        stage.cover = cover
    _stage_current(stage)
    image = records_module.cover_bytes(cover)
    owner = records_module._owned(records)
    source = stage.binding.source
    paper = source_module._paper(source_module._CHECK_SOURCE(source).bound[0])
    read = source_module._economic_store_method(paper, "_read_native_protection_checkpoint")
    previous = await paper.owner.run(
        lambda writer: read(paper, writer, stage.origin, deadline_ns=stage.deadline_ns)
    )
    current = owner.repository.machine_snapshot()
    payload = {
        "format": "trader.native-paper-protection-checkpoint.v1",
        "primary_publication_id": stage.origin.publication_id,
        "event_ordinal": stage.origin.event_ordinal,
        "source_publication_id": current.publication_id,
        "trade_id": trade_id,
        "boot_id": stage.origin.original_boot_id,
        "cover_json": image.decode("ascii"),
        "cover_sha256": sha256(image).hexdigest(),
        "previous_cover_sha256": None if previous is None else previous[0],
    }
    capture = _Checkpoint(
        stage, image, payload, canonical_bytes(payload), owner.repository._capture_root(), current
    )
    method = source_module._economic_store_method(paper, "_publish_native_protection_checkpoint")
    try:
        result = await paper.owner.run(lambda writer: method(paper, writer, capture))
        if result != payload["cover_sha256"]:
            raise InvalidCommit("PAPER_PROTECTION_ACTUAL_CHECKPOINT_RETURN_REQUIRED")
    finally:
        await paper.owner.run(lambda writer: source_module._economic_barrier(paper, writer))
        capture.active[0] = False


def require_protection_checkpoint(
    source: NativePaperFinancialSource, captured: object, writer: WriterConnection
) -> dict[str, Any]:
    if type(captured) is not _Checkpoint:
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_CHECKPOINT_CAPTURE_REQUIRED")
    if not captured.active[0]:
        raise InvalidCommit("PAPER_PROTECTION_CHECKPOINT_RETIRED")
    stage = captured.stage
    _stage_current(stage)
    if stage.delivery is not None:
        source.require_protection_delivery_current(stage.delivery.delivery)
    owner = records_module._cleanup_owned(stage.binding.records)
    paper = source_module._paper(source_module._CHECK_SOURCE(source).bound[0])
    if (
        stage.binding.source is not source
        or not paper.owner.audit_connection_is_owned(writer)
        or not same_financial_root(owner.repository._capture_root(), captured.root)
        or owner.repository.machine_snapshot() != captured.machine
        or stage.cover is None
        or records_module.cover_bytes(stage.cover) != captured.image
        or canonical_bytes(captured.payload) != captured.payload_bytes
    ):
        raise InvalidCommit("PAPER_PROTECTION_CURRENT_CHECKPOINT_OWNER_CHANGED")
    return dict(captured.payload)


def checkpoint_read_deadline(
    source: NativePaperFinancialSource, captured: object, writer: WriterConnection
) -> int:
    require_protection_checkpoint(source, captured, writer)
    return cast("_Checkpoint", captured).stage.deadline_ns


def checkpoint_delivery(
    source: NativePaperFinancialSource, captured: object, writer: WriterConnection
) -> ProtectionCheckpointDeliveryData | None:
    """Original terminal issuance only; intermediate checkpoints never consume delivery."""
    require_protection_checkpoint(source, captured, writer)
    if type(captured) is not _Checkpoint:
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_CHECKPOINT_CAPTURE_REQUIRED")
    data = captured.delivery
    if data is not None and (
        type(data) is not ProtectionCheckpointDeliveryData
        or captured.stage.delivery is not data
        or data.deadline_ns != captured.stage.deadline_ns
    ):
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_TERMINAL_DELIVERY_REQUIRED")
    return data


async def _market_origin(
    binding: _ProtectionBinding, captured: object
) -> tuple[PaperProtectionOrigin, ProtectionCheckpointDeliveryData]:
    """The existing retained read lifetime, with a genuine reception-owned deadline."""
    source = binding.source
    origin, runtime_binding = source_module._economic_bound(source)
    owner = records_module._owned(binding.records)
    caller = asyncio.current_task()
    pending = _PENDING.setdefault(source, {})
    if (
        caller is None
        or pending
        or runtime_binding.operating_pending
        or runtime_binding.operating_cuts
        or binding.stages
        or binding.closing
        or caller in binding.revoked
    ):
        raise InvalidCommit("PAPER_PROTECTION_EXCLUSIVE_ORIGINAL_READ_REQUIRED")
    paper = source_module._paper(runtime_binding)
    method = source_module._economic_store_method(paper, "_read_native_protection_delivery")
    root, machine = owner.repository._capture_root(), owner.repository.machine_snapshot()
    pending[caller] = binding, root, machine, captured
    try:
        async with owner.repository.admission(RiskBook.PAPER):
            result = await paper.owner.run(lambda writer: method(paper, writer, captured))
        if (
            type(result) is not tuple
            or len(result) != _MARKET_ORIGIN_ARITY
            or type(result[0]) is not PaperProtectionOrigin
            or type(result[1]) is not ProtectionCheckpointDeliveryData
        ):
            raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_MARKET_DELIVERY_REQUIRED")
        observed, data = result
        if (
            not same_financial_root(owner.repository._capture_root(), root)
            or owner.repository.machine_snapshot() != machine
            or observed.current_publication_id != machine.publication_id
            or data.delivery is not captured
            or data.scope != binding.economic.venue.scope
            or origin.clock.monotonic_ns() >= data.deadline_ns
            or caller in binding.revoked
        ):
            raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_MARKET_RETURN_CHANGED")
        binding.origins[caller] = observed
        return observed, data
    finally:
        await paper.owner.run(lambda writer: source_module._economic_barrier(paper, writer))
        del pending[caller]


async def delivery_receipt(binding: _ProtectionBinding, captured: object) -> str | None:
    """Reuse a previously committed terminal receipt after an interrupted cursor ACK."""
    owner = records_module._owned(binding.records)
    paper = source_module._paper(source_module._CHECK_SOURCE(binding.source).bound[0])
    root, machine = owner.repository._capture_root(), owner.repository.machine_snapshot()
    async with owner.repository.admission(RiskBook.PAPER):
        result = await paper.owner.run(
            lambda writer: paper._read_native_protection_delivery_receipt(writer, captured)
        )
    if (
        not same_financial_root(owner.repository._capture_root(), root)
        or owner.repository.machine_snapshot() != machine
    ):
        raise InvalidCommit("PAPER_PROTECTION_DELIVERY_RECEIPT_PARENT_CHANGED")
    return result


async def begin_market_stage(
    binding: _ProtectionBinding,
    captured: object,
    desk: ProtectionDesk,
) -> tuple[_ProtectionStage, AlgoEvent | OrderEvent, tuple[VenueFill, ...]]:
    """Adopt the actual retained MARKET delivery through original Store/Source checks."""
    observed, data = await _market_origin(binding, captured)
    stage = await begin_stage(
        binding,
        observed,
        desk,
        deadline_ns=data.deadline_ns,
        verify_deadline_ms=records_module.original_verify_deadline_ms(observed),
    )
    stage.delivery = data
    _stage_current(stage)
    event: AlgoEvent | OrderEvent = TypeAdapter(AlgoEvent | OrderEvent).validate_json(
        data.received_event_json, strict=True
    )
    if event.stamp.scope != data.scope:
        raise InvalidCommit("PAPER_PROTECTION_DELIVERY_EVENT_SCOPE_CHANGED")
    return stage, event, _market_stage_fills(stage, data, event)


def _market_stage_fills(
    stage: _ProtectionStage,
    data: ProtectionCheckpointDeliveryData,
    event: AlgoEvent | OrderEvent,
) -> tuple[VenueFill, ...]:
    """The original Saved contains the complete native fill ledger, not only deltas."""
    identity: str | None
    if type(event) is OrderEvent:
        identity = event.order_id
    elif type(event) is AlgoEvent:
        identity = event.child_order_id
    else:
        raise InvalidCommit("PAPER_PROTECTION_ACTUAL_DELIVERY_EVENT_REQUIRED")
    if identity is None:
        return ()
    fills: list[VenueFill] = []
    for row in data.saved.transition.fills:
        _stage_current(stage)
        fill = row.fill
        if fill.order_id != identity:
            continue
        if (
            fill.scope != data.scope
            or fill.key != stage.origin.dispatch.instrument
            or fill.ownership is not Ownership.OWN
        ):
            raise InvalidCommit("PAPER_PROTECTION_ACTUAL_OWN_DELIVERY_FILL_REQUIRED")
        fills.append(fill)
    _stage_current(stage)
    return tuple(fills)


async def finish_market_stage(stage: _ProtectionStage, captured: object) -> None:
    """Persist terminal delivery only after the original service's Desk handler returns."""
    from hashlib import sha256  # noqa: PLC0415 -- Canonical DATA only.

    _stage_current(stage)
    data = stage.delivery
    if data is None or data.delivery is not captured or stage.caller is not asyncio.current_task():
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_FINISHED_MARKET_STAGE_REQUIRED")
    owner = records_module._owned(stage.binding.records)
    source = stage.binding.source
    paper = source_module._paper(source_module._CHECK_SOURCE(source).bound[0])
    source_, check = records_module._source_method(owner, "check_protection_delivery")
    if source_ is not source:
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_SOURCE_REQUIRED")
    # This original method owns its read budget. It is outside checkpoint FULL,
    # and the Store completion repeats it in its own sequential budget before ACK.
    await paper.owner.run(lambda writer: check(source, captured, writer))
    _stage_current(stage)
    cover = stage.desk.cover(stage.origin.trade_id)
    if stage.cover is None:
        stage.cover = cover
    image = records_module.cover_bytes(cover)
    read = source_module._economic_store_method(paper, "_read_native_protection_checkpoint")
    previous = await paper.owner.run(
        lambda writer: read(paper, writer, stage.origin, deadline_ns=stage.deadline_ns)
    )
    current = owner.repository.machine_snapshot()
    payload = {
        "format": "trader.native-paper-protection-checkpoint.v1",
        "primary_publication_id": stage.origin.publication_id,
        "event_ordinal": stage.origin.event_ordinal,
        "source_publication_id": current.publication_id,
        "trade_id": stage.origin.trade_id,
        "boot_id": stage.origin.original_boot_id,
        "cover_json": image.decode("ascii"),
        "cover_sha256": sha256(image).hexdigest(),
        "previous_cover_sha256": None if previous is None else previous[0],
    }
    capture = _Checkpoint(
        stage,
        image,
        payload,
        canonical_bytes(payload),
        owner.repository._capture_root(),
        current,
        data,
    )
    method = source_module._economic_store_method(paper, "_publish_native_protection_checkpoint")
    try:
        result = await paper.owner.run(lambda writer: method(paper, writer, capture))
        if result != payload["cover_sha256"]:
            raise InvalidCommit("PAPER_PROTECTION_ACTUAL_CHECKPOINT_RETURN_REQUIRED")
    finally:
        await paper.owner.run(lambda writer: source_module._economic_barrier(paper, writer))
        capture.active[0] = False


def prepare_request(stage: _ProtectionStage, request: object) -> None:
    _stage_current(stage)
    if (
        type(request) not in (AlgoRequest, OrderRequest, CancelRequest)
        or stage.request is not None
        or stage.cover is None
    ):
        raise InvalidCommit("PAPER_PROTECTION_ACTUAL_DESK_REQUEST_REQUIRED")
    stage.request = cast("AlgoRequest | OrderRequest | CancelRequest", request)


async def recover_stop(stage: _ProtectionStage) -> None:
    """Query the original id and restore its paired FULL projection, never resend."""
    _stage_current(stage)
    cover = stage.cover
    if cover is None or cover.algo is None:
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_RECOVERY_COVER_REQUIRED")
    actor = stage.binding.records
    request = cover.algo.request
    record = actor.record(request.dispatch_key)
    if record is None:
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_RECOVERY_RECORD_REQUIRED")
    recovered_state = actor.dispatch_state(record.key)
    if recovered_state not in {"SENT", "OUTCOME"}:
        return  # Original Guard still decides; the closed-debt S9 gate is unchanged.
    records_module.check_reducing_dispatch(record, request, stage.origin)
    prepare_request(stage, request)
    result = await ProtectionReads(stage.binding).algo_by_client_id(
        record.instrument, request.client_id, deadline_ns=stage.deadline_ns
    )
    _stage_current(stage)
    row = result.snapshot
    if (
        not result.outcome.data_trustworthy
        or row is None
        or (row.scope, row.key, row.client_id)
        != (record.scope, record.instrument, record.client_id)
    ):
        raise InvalidCommit("PAPER_PROTECTION_RECOVERY_QUERY_UNAVAILABLE")
    paper = source_module._paper(source_module._CHECK_SOURCE(stage.binding.source).bound[0])
    saved, publication_id, transition_sha256, sent = await paper.owner.run(
        lambda writer: read_recovery_outcome(
            paper,
            writer,
            record,
            stage.binding.economic.venue._dispatch_id(record.key),
            deadline_ns=stage.deadline_ns,
        )
    )
    _stage_current(stage)
    if actor.record(record.key) != record or actor.dispatch_state(record.key) != recovered_state:
        raise InvalidCommit("PAPER_PROTECTION_RECOVERY_SENT_CHANGED")
    # Reapply the actual historical TX2, never now as a replacement send stamp.
    if cover.algo.state is AlgoState.CREATED:
        cover.algo, _effects = apply_algo_evidence(cover.algo, sent)
    if recovered_state == "SENT":
        from pydantic import TypeAdapter  # noqa: PLC0415 -- Same native-result codec as the original producer.

        payload = canonical_bytes(
            {
                "format": "trader.native-paper-protection-outcome.v1",
                "transition_event_id": saved.event_id,
                "transition_audit_sequence": saved.audit_sequence,
                "transition_sha256": transition_sha256,
                "publication_id": publication_id,
                "reply_kind": saved.transition.reply_kind,
                "reply_json": saved.transition.reply_json,
                "observed_result_json": canonical_bytes(
                    loads_strict(TypeAdapter(type(result)).dump_json(result))
                ).decode("ascii"),
            }
        ).decode("ascii")
        stage.outcome = _ProtectionOutcome(stage, record, saved, payload, result)
        # The unchanged native SYSTEM publisher repeats the complete actual
        # Saved/financial ancestry join inside its own Writer FULL.
        await actor.record_outcome()
        _stage_current(stage)
    retire_request(stage)
    await stage.desk._algo_result(cover, result, EvidenceSource.QUERY)
    _stage_current(stage)


def retain_outcome(operation: _EconomicOperation, result: object) -> None:
    """Retain the actual installed Source FULL, including an uncertain observed reply."""
    stage = operation.protection
    if type(stage) is not _ProtectionStage or type(operation.record) is not DispatchRecord:
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_OUTCOME_OPERATION_REQUIRED")
    receipt = operation.phase.physical
    if receipt is None:
        return
    if type(receipt) is not _NativeEconomicCommit or not operation.phase.installed:
        raise InvalidCommit("PAPER_PROTECTION_ACTUAL_INSTALLED_FULL_REQUIRED")
    source = stage.binding.source
    paper = source_module._paper(source_module._CHECK_SOURCE(source).bound[0])
    source_module._economic_store_method(paper, "verify_economic_commit")(paper, receipt)
    if type(receipt.publication) is not PaperRiskPublication or type(result) is not VenueResult:
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_PUBLICATION_RESULT_REQUIRED")
    saved = receipt.full.saved
    if saved.transition.operation_id != operation.binding.venue._dispatch_id(operation.record.key):
        raise InvalidCommit("PAPER_PROTECTION_ACTUAL_SAVED_DISPATCH_CHANGED")
    from pydantic import TypeAdapter  # noqa: PLC0415 -- Typed original result DATA only.

    payload = canonical_bytes(
        {
            "format": "trader.native-paper-protection-outcome.v1",
            "transition_event_id": saved.event_id,
            "transition_audit_sequence": saved.audit_sequence,
            "transition_sha256": receipt.full.transition_sha256,
            "publication_id": receipt.publication.event_id,
            "reply_kind": saved.transition.reply_kind,
            "reply_json": saved.transition.reply_json,
            "observed_result_json": canonical_bytes(
                loads_strict(TypeAdapter(type(result)).dump_json(result))
            ).decode("ascii"),
        }
    ).decode("ascii")
    proof = _ProtectionOutcome(stage, operation.record, saved, payload, result)
    stage.outcome = proof


def outcome_payload(
    records: NativePaperProtectionRecords, proof: object, *, deadline_ns: int
) -> str:
    if type(proof) is not _ProtectionOutcome:
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_OUTCOME_PROOF_REQUIRED")
    if proof.stage.binding.records is not records or proof.stage.outcome is not proof:
        raise InvalidCommit("PAPER_PROTECTION_ACTUAL_OUTCOME_PROOF_CHANGED")
    # This is the already completed FULL's durable truth, under its captured
    # PROTECTION_OUTCOME report budget; it grants no new wire/stage permission.
    _stage_current(proof.stage, deadline_ns=deadline_ns)
    return proof.payload


async def finish_dispatch(stage: _ProtectionStage, report: object) -> None:
    _stage_current(
        stage,
        cleanup=stage.origin.management_command is not None and stage.outcome is not None,
    )
    if stage.outcome is not None:
        if (
            type(report) is not SystemReport
            or report.key != stage.outcome.record.key
            or report.result is not stage.outcome.result
        ):
            raise InvalidCommit("PAPER_PROTECTION_ACTUAL_REPORT_RESULT_CHANGED")
        await stage.binding.records.record_outcome()


def retire_request(stage: _ProtectionStage) -> None:
    _stage_current(stage, cleanup=True)
    # A retained economic operation or journal capture still owns its original
    # request/proof; no observer's finally block can release it early.
    if (
        stage.binding.economic.operations
        or records_module._retiring_owned(stage.binding.records).state.captures
    ):
        stage.revoked = True
        return
    stage.outcome = None
    stage.request = None


async def retire_stage(binding: _ProtectionBinding, stage: _ProtectionStage | None) -> None:
    caller = asyncio.current_task()
    if stage is not None and stage.caller is not caller:
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_RETIRING_CALLER_REQUIRED")
    if stage is None:
        stage = None if caller is None else binding.stages.get(caller)
    paper = source_module._paper(
        source_module._CHECK_SOURCE(binding.source, allow_closed=True).bound[0]
    )
    tasks = tuple(binding.economic.operations)
    if tasks:
        await asyncio.gather(*(asyncio.shield(task) for task in tasks), return_exceptions=True)
    await paper.owner.run(lambda writer: source_module._economic_barrier(paper, writer))
    if (
        binding.economic.operations
        or binding.economic.issued
        or records_module._retiring_owned(binding.records).state.captures
    ):
        raise InvalidCommit("PAPER_PROTECTION_PHYSICAL_RETIREMENT_DEBT")
    if stage is not None:
        retire_request(stage)
        binding.stages.pop(stage.caller, None)
    # Only this retained caller's unused loan retires, after the physical barrier.
    # A different task/binding can never clear another operation's issued origin.
    if caller is not None:
        binding.origins.pop(caller, None)


def revoke(binding: _ProtectionBinding, task: asyncio.Task[object]) -> None:
    binding.revoked.add(task)
    stage = binding.stages.get(task)
    if stage is not None:
        stage.revoked = True
    for operation in binding.economic.operations.values():
        operation.phase.revoked = True


async def quiesce(source: NativePaperFinancialSource) -> None:
    for binding in tuple(_BINDINGS.get(source, {}).values()):
        binding.closing = True
        stages = tuple(
            dict.fromkeys(
                (
                    *binding.stages,
                    *binding.origins,
                    *(
                        task
                        for task, entry in _PENDING.get(source, {}).items()
                        if entry[0] is binding
                    ),
                )
            )
        )
        for task in stages:
            revoke(binding, task)
        if stages:
            await asyncio.gather(*(asyncio.shield(task) for task in stages), return_exceptions=True)
        if (
            binding.stages
            or binding.economic.operations
            or binding.economic.issued
            or binding.origins
        ):
            raise InvalidCommit("PAPER_PROTECTION_UNRETIRED_SOURCE_DEBT")
        binding.prices.close()
    _BINDINGS.pop(source, None)


def has_pending(source: NativePaperFinancialSource) -> bool:
    source_module._CHECK_SOURCE(source, allow_closed=True)
    return bool(_PENDING.get(source)) or any(
        binding.stages
        or binding.origins
        or binding.economic.operations
        or binding.economic.issued
        or records_module._retiring_owned(binding.records).state.captures
        for binding in _BINDINGS.get(source, {}).values()
    )


def close_pending(source: NativePaperFinancialSource) -> bool:
    for binding in _BINDINGS.get(source, {}).values():
        binding.closing = True
        for task in tuple(binding.stages):
            revoke(binding, task)
    return has_pending(source)


@dataclass(slots=True, weakref_slot=True, eq=False)
class _ReceiverQuery:
    source: NativePaperFinancialSource
    loan: object
    reads: int = 0
    used: bool = False
    queries: dict[object, _ReceiverQuery] | None = field(default=None, init=False, repr=False)


# The actual primary lifecycle owns active loans. The scope retains its chosen map only
# across the one VenueReads invocation, so finally can retire it after revocation.


def _receiver_loan(scope: _ReceiverQuery) -> _PrimaryReadLoan:
    if type(scope) is not _ReceiverQuery:
        raise InvalidCommit("PAPER_PRIMARY_QUERY_ORIGINAL_READ_SCOPE_REQUIRED")
    source_module._CHECK_SOURCE(scope.source, allow_closed=True)
    loan, _key = source_module.NativePaperFinancialSource._require_primary_read_loan(
        scope.source, scope.loan
    )
    return loan


def _receiver_current(scope: _ReceiverQuery) -> _PrimaryReadLoan:
    loan = _receiver_loan(scope)
    source_module.NativePaperFinancialSource.primary_read_loan_current(scope.source, loan)
    return loan


def _require_receiver_idle(source: NativePaperFinancialSource) -> None:
    source_module._CHECK_SOURCE(source)
    if source_module.NativePaperFinancialSource.primary_stage_active(source):
        raise InvalidCommit("PAPER_PROTECTION_PRIMARY_RECEIVER_ACTIVE")


def receiver_reads(source: NativePaperFinancialSource, captured: object) -> ProtectionReads:
    """Only the existing Source's genuine task-bound one-query loan opens this role."""
    source_module._CHECK_SOURCE(source)
    loan, _key = source_module.NativePaperFinancialSource._require_primary_read_loan(
        source, captured
    )
    source_module.NativePaperFinancialSource.primary_read_loan_current(source, loan)
    return ProtectionReads(_ReceiverQuery(source, loan))


def _query_scope_current(scope: _ProtectionStage | _ReceiverQuery) -> None:
    if type(scope) is _ReceiverQuery:
        _receiver_current(scope)
    elif type(scope) is _ProtectionStage:
        _stage_current(scope)
    else:
        raise InvalidCommit("PAPER_PRIMARY_QUERY_ORIGINAL_READ_SCOPE_REQUIRED")


def _query_read_budget(
    source: NativePaperFinancialSource,
    scope: _ProtectionStage | _ReceiverQuery,
    writer: WriterConnection,
) -> AbstractContextManager[None]:
    if type(scope) is not _ReceiverQuery:
        return nullcontext()
    loan = _receiver_loan(scope)
    if scope.source is not source:
        raise InvalidCommit("PAPER_PRIMARY_QUERY_ORIGINAL_READ_SCOPE_REQUIRED")
    check = source_module.NativePaperFinancialSource.primary_read_loan_writer_check(
        source, loan, writer
    )
    return writer.read_budget(check)


def _query_saved(scope: _ProtectionStage | _ReceiverQuery, saved: object) -> None:
    if type(scope) is _ReceiverQuery:
        loan = _receiver_loan(scope)
        if type(saved) is not type(loan.served_before) or saved != loan.served_before:
            raise InvalidCommit("PAPER_PRIMARY_QUERY_ORIGINAL_SERVED_REQUIRED")


def _query_scope_retire(scope: _ReceiverQuery) -> None:
    queries = scope.queries
    if queries is None or queries.get(scope.loan) is not scope or scope.reads != 1:
        raise InvalidCommit("PAPER_PRIMARY_QUERY_ACTIVE_READ_CHANGED")
    del queries[scope.loan]
    scope.queries = None
    scope.reads -= 1


def _query_scope_closed(scope: _ReceiverQuery, error: BaseException | None) -> None:
    try:
        _query_scope_retire(scope)
    except BaseException as cleanup:
        if error is None:
            raise
        error.add_note("PAPER_PRIMARY_QUERY_ACTIVE_SCOPE_RETIREMENT: " + type(cleanup).__name__)


def _query_enter(scope: _ProtectionStage | _ReceiverQuery) -> None:
    if type(scope) is not _ReceiverQuery:
        scope.reads += 1
        return
    loan = _receiver_current(scope)
    life = loan.lifecycle()
    if life is None:
        raise InvalidCommit("PAPER_PRIMARY_QUERY_ORIGINAL_READ_SCOPE_REQUIRED")
    queries = life.read_queries
    if scope.used or scope.reads or loan in queries:
        raise InvalidCommit("PAPER_PRIMARY_QUERY_ONE_ACTIVE_READ_REQUIRED")
    scope.used = True
    scope.reads += 1
    scope.queries = queries
    queries[loan] = scope


def _query_exit(scope: _ProtectionStage | _ReceiverQuery, error: BaseException | None) -> None:
    if type(scope) is _ReceiverQuery:
        _query_scope_closed(scope, error)
    else:
        scope.reads -= 1


def _query_result(
    source: NativePaperFinancialSource, scope: _ProtectionStage | _ReceiverQuery, result: object
) -> None:
    _query_scope_current(scope)
    if type(result) is not VenueResult:
        raise InvalidCommit("PAPER_PROTECTION_ACTUAL_QUERY_RESULT_REQUIRED")
    if type(scope) is _ReceiverQuery:
        loan = _receiver_current(scope)
        # No caller/source-current check follows consumption of this actual native result.
        source_module.NativePaperFinancialSource.primary_read_loan_result(source, loan, result)


def _read_scope(
    binding: _ProtectionBinding | _ReceiverQuery,
    name: str,
    args: tuple[object, ...],
    deadline_ns: int,
    kwargs: dict[str, int | None],
) -> tuple[_ProtectionStage | _ReceiverQuery, NativePaperFinancialSource, PaperVenue, int]:
    if type(binding) is _ReceiverQuery:
        loan = _receiver_current(binding)
        if (
            name != loan.method
            or args != (loan.instrument, loan.client_id)
            or kwargs
            or type(deadline_ns) is not int
        ):
            raise InvalidCommit("PAPER_PRIMARY_QUERY_ORIGINAL_METHOD_REQUIRED")
        return binding, binding.source, loan.venue, min(deadline_ns, loan.deadline_ns)
    if type(binding) is not _ProtectionBinding:
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_QUERY_METHOD_REQUIRED")
    stage = protection_stage(binding.records)
    venue = binding.economic.venue
    source_module._economic_venue_binding(binding.source, venue)
    return stage, binding.source, venue, min(deadline_ns, stage.deadline_ns)


class ProtectionReads:
    """Original VenueReads under an actual task-bound debt/Source query loan."""

    def __init__(self, binding: _ProtectionBinding | _ReceiverQuery) -> None:
        self._binding = binding

    @property
    def scope(self) -> VenueScope:
        binding = self._binding
        if type(binding) is _ReceiverQuery:
            return _receiver_current(binding).venue.scope
        if type(binding) is not _ProtectionBinding:
            raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_QUERY_METHOD_REQUIRED")
        return binding.economic.venue.scope

    async def positions(
        self, key: InstrumentKey | None, *, deadline_ns: int
    ) -> VenueResult[tuple[VenuePosition, ...]]:
        return cast(
            "VenueResult[tuple[VenuePosition, ...]]",
            await self._read("positions", (key,), deadline_ns),
        )

    async def working_orders(
        self, key: InstrumentKey | None, *, deadline_ns: int
    ) -> VenueResult[tuple[VenueOrder, ...]]:
        return cast(
            "VenueResult[tuple[VenueOrder, ...]]",
            await self._read("working_orders", (key,), deadline_ns),
        )

    async def working_algos(
        self, key: InstrumentKey | None, *, deadline_ns: int
    ) -> VenueResult[tuple[VenueAlgo, ...]]:
        return cast(
            "VenueResult[tuple[VenueAlgo, ...]]",
            await self._read("working_algos", (key,), deadline_ns),
        )

    async def algo_by_client_id(
        self, key: InstrumentKey, client_id: str, *, deadline_ns: int
    ) -> VenueResult[VenueAlgo]:
        return cast(
            "VenueResult[VenueAlgo]",
            await self._read("algo_by_client_id", (key, client_id), deadline_ns),
        )

    async def order_by_client_id(
        self, key: InstrumentKey, client_id: str, *, deadline_ns: int
    ) -> VenueResult[VenueOrder]:
        return cast(
            "VenueResult[VenueOrder]",
            await self._read("order_by_client_id", (key, client_id), deadline_ns),
        )

    async def balances(self, *, deadline_ns: int) -> VenueResult[tuple[VenueBalance, ...]]:
        return cast(
            "VenueResult[tuple[VenueBalance, ...]]", await self._read("balances", (), deadline_ns)
        )

    async def fills_since(
        self, key: InstrumentKey, since_ms: int, *, until_ms: int | None, deadline_ns: int
    ) -> VenueResult[tuple[VenueFill, ...]]:
        return cast(
            "VenueResult[tuple[VenueFill, ...]]",
            await self._read("fills_since", (key, since_ms), deadline_ns, until_ms=until_ms),
        )

    async def orders_since(
        self, key: InstrumentKey, since_ms: int, *, until_ms: int | None, deadline_ns: int
    ) -> VenueResult[tuple[VenueOrder, ...]]:
        return cast(
            "VenueResult[tuple[VenueOrder, ...]]",
            await self._read("orders_since", (key, since_ms), deadline_ns, until_ms=until_ms),
        )

    async def algos_since(
        self, key: InstrumentKey, since_ms: int, *, until_ms: int | None, deadline_ns: int
    ) -> VenueResult[tuple[VenueAlgo, ...]]:
        return cast(
            "VenueResult[tuple[VenueAlgo, ...]]",
            await self._read("algos_since", (key, since_ms), deadline_ns, until_ms=until_ms),
        )

    async def liquidations_since(
        self, key: InstrumentKey | None, since_ms: int, *, until_ms: int | None, deadline_ns: int
    ) -> VenueResult[tuple[VenueFill, ...]]:
        return cast(
            "VenueResult[tuple[VenueFill, ...]]",
            await self._read("liquidations_since", (key, since_ms), deadline_ns, until_ms=until_ms),
        )

    async def income_window(
        self, start_ms: int, end_ms: int, *, deadline_ns: int
    ) -> VenueResult[tuple[VenueIncome, ...]]:
        return cast(
            "VenueResult[tuple[VenueIncome, ...]]",
            await self._read("income_window", (start_ms, end_ms), deadline_ns),
        )

    async def symbol_config(
        self, key: InstrumentKey, *, deadline_ns: int
    ) -> VenueResult[VenueConfig]:
        return cast(
            "VenueResult[VenueConfig]", await self._read("symbol_config", (key,), deadline_ns)
        )

    async def account_config(self, *, deadline_ns: int) -> VenueResult[VenueConfig]:
        return cast("VenueResult[VenueConfig]", await self._read("account_config", (), deadline_ns))

    async def position_mode(self, *, deadline_ns: int) -> VenueResult[VenueConfig]:
        return cast("VenueResult[VenueConfig]", await self._read("position_mode", (), deadline_ns))

    async def asset_mode(self, *, deadline_ns: int) -> VenueResult[VenueConfig]:
        return cast("VenueResult[VenueConfig]", await self._read("asset_mode", (), deadline_ns))

    async def trading_status(
        self, key: InstrumentKey | None, *, deadline_ns: int
    ) -> VenueResult[VenueConfig]:
        return cast(
            "VenueResult[VenueConfig]", await self._read("trading_status", (key,), deadline_ns)
        )

    async def brackets(self, key: InstrumentKey, *, deadline_ns: int) -> VenueResult[BracketTable]:
        return cast("VenueResult[BracketTable]", await self._read("brackets", (key,), deadline_ns))

    async def commission(self, key: InstrumentKey, *, deadline_ns: int) -> VenueResult[VenueConfig]:
        return cast("VenueResult[VenueConfig]", await self._read("commission", (key,), deadline_ns))

    async def _read(
        self, name: str, args: tuple[object, ...], deadline_ns: int, **kwargs: int | None
    ) -> object:
        stage, source, venue, deadline = _read_scope(self._binding, name, args, deadline_ns, kwargs)
        operation = getattr(venue, name)
        if stage.reads:
            raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_QUERY_METHOD_REQUIRED")
        _query_enter(stage)
        failure: BaseException | None = None
        try:
            result = await operation(*args, deadline_ns=deadline, **kwargs)
            _query_result(source, stage, result)
        except BaseException as error:
            failure = error
            raise
        else:
            return result
        finally:
            _query_exit(stage, failure)


def query_current(
    source: NativePaperFinancialSource, venue: PaperVenue
) -> _ProtectionStage | _ReceiverQuery | None:
    source_module._CHECK_SOURCE(source)
    loan = source_module.NativePaperFinancialSource.primary_read_loan(source, venue)
    if loan is not None:
        life = loan.lifecycle()
        if life is None:
            raise InvalidCommit("PAPER_PRIMARY_QUERY_ORIGINAL_READ_SCOPE_REQUIRED")
        scope = life.read_queries.get(loan)
        if scope is not None:
            if type(scope) is not _ReceiverQuery or scope.reads != 1:
                raise InvalidCommit("PAPER_PRIMARY_QUERY_ACTIVE_READ_CHANGED")
            if scope.source is not source or scope.loan is not loan:
                raise InvalidCommit("PAPER_PRIMARY_QUERY_ACTIVE_READ_CHANGED")
            _receiver_current(scope)
            return scope
    task = asyncio.current_task()
    for binding in _BINDINGS.get(source, {}).values():
        stage = None if task is None else binding.stages.get(task)
        if stage is not None and stage.reads and binding.economic.venue is venue:
            _stage_current(stage)
            return stage
    return None


async def query_latest(source: NativePaperFinancialSource, venue: PaperVenue) -> PaperSaved:
    stage = query_current(source, venue)
    if stage is None:
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_QUERY_LOAN_REQUIRED")
    if type(stage) is _ReceiverQuery:
        repository = _receiver_current(stage).repository()
        if repository is None:
            raise InvalidCommit("PAPER_PRIMARY_QUERY_ORIGINAL_READ_SCOPE_REQUIRED")
    elif type(stage) is _ProtectionStage:
        repository = records_module._owned(stage.binding.records).repository
    else:
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_QUERY_LOAN_REQUIRED")
    paper = source_module._paper(source_module._CHECK_SOURCE(source).bound[0])
    before, machine = repository._capture_root(), repository.machine_snapshot()
    method = source_module._economic_store_method(paper, "latest")

    def read(writer: WriterConnection) -> PaperSaved | None:
        with _query_read_budget(source, stage, writer):
            current = method(paper, venue.scope)
            _query_saved(stage, current)
            return cast("PaperSaved | None", current)

    result = await paper.owner.run(read)
    _query_scope_current(stage)
    if (
        result is None
        or not same_financial_root(repository._capture_root(), before)
        or repository.machine_snapshot() != machine
    ):
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_QUERY_SAVED_REQUIRED")
    return result


async def query_install(
    source: NativePaperFinancialSource, venue: PaperVenue, saved: PaperSaved
) -> None:
    stage = query_current(source, venue)
    if stage is None:
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_QUERY_LOAN_REQUIRED")
    paper = source_module._paper(source_module._CHECK_SOURCE(source).bound[0])
    method = source_module._economic_store_method(paper, "latest")

    def install(writer: WriterConnection) -> None:
        with _query_read_budget(source, stage, writer):
            if (
                not paper.owner.audit_connection_is_owned(writer)
                or method(paper, venue.scope) != saved
            ):
                raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_QUERY_INSTALL_REQUIRED")
            _query_saved(stage, saved)
            venue._install(saved)

    await paper.owner.run(install)
    _query_scope_current(stage)
