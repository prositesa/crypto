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
from dataclasses import dataclass, field
from types import FunctionType
from typing import TYPE_CHECKING, Any, cast

from pydantic import TypeAdapter

from trader.adapters.paper.venue import _NATIVE_FLAT_VENUE_DECLARATION, PaperVenue
from trader.admin.ctl.paper_clock_binding import native_paper_market_bundle_values
from trader.execution.system import SystemReport
from trader.risk.memory_store import InvalidCommit
from trader.risk.native_paper import (
    _NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION as _RISK_TOKEN,
)
from trader.risk.native_paper import (
    _require_native_paper_system_execution as _risk_require,
)
from trader.risk.paper_prepared import _runtime_capture, _surface
from trader.risk.prepared import _fingerprint
from trader.store.repos.paper import _NativeEconomicCommit
from trader.store.repos.paper_protection import (
    PaperProtectionOrigin,
    ProtectionCheckpointDeliveryData,
)
from trader.store.repos.paper_risk import PaperRiskPublication
from trader.sys.service import paper_financial_source as source_module
from trader.sys.service import paper_protection_records as records_module
from trader.sys.service.paper_contract_prices import NativePaperContractPrices
from trader.sys.service.paper_plans import (
    _HUB,
    _MARKET,
    _MARKET_HUB,
    _MARKET_LINKS,
    _MARKET_RISK_LINKS,
    _REPOSITORY_MARKET,
    _original,
)
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.exec_ids import DispatchPurpose, Ownership
from trader_domain.exec_journal import DispatchRecord
from trader_domain.risk_intent import RiskBook
from trader_domain.user_events import AlgoEvent, OrderEvent
from trader_domain.venue_models import AlgoRequest, CancelRequest, OrderRequest, VenueResult
from trader_domain.venue_ports import DispatchToken
from trader_domain.venue_write_binding import WriteOperation

if TYPE_CHECKING:
    from contextlib import AbstractContextManager

    from trader.admin.ctl.market_source import BinanceMarketSource
    from trader.execution.engine import ExecEngine
    from trader.execution.protection import Cover, ProtectionDesk
    from trader.marketdata.session import MarketHub
    from trader.risk.native_paper import NativePaperRiskRepository
    from trader.store.connection import WriterConnection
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
    from trader_domain.paper_ports import PaperSaved, PaperTransition
    from trader_domain.risk_inputs import BracketTable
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


@dataclass(frozen=True, slots=True, eq=False)
class _ProtectionScope:
    binding: _ProtectionBinding
    origins: dict[int, tuple[PaperProtectionOrigin, _ProtectionBinding, asyncio.Task[object]]] = field(
        default_factory=dict
    )
    stages: dict[int, tuple[object, ...]] = field(default_factory=dict)


type _ProtectionRegistration = tuple[
    _ProtectionScope,
    _ProtectionBinding,
    dict[int, tuple[PaperProtectionOrigin, _ProtectionBinding, asyncio.Task[object]]],
    dict[int, tuple[object, ...]],
]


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


@dataclass(frozen=True, slots=True, eq=False, weakref_slot=True)
class _Checkpoint:
    stage: _ProtectionStage
    image: bytes
    payload: dict[str, Any]
    payload_bytes: bytes
    root: object
    machine: object
    delivery: ProtectionCheckpointDeliveryData | None = None


@dataclass(frozen=True, slots=True, eq=False, weakref_slot=True)
class _ProtectionOutcome:
    stage: _ProtectionStage
    record: DispatchRecord
    saved: PaperSaved
    payload: str


_CHECKPOINTS: weakref.WeakKeyDictionary[_Checkpoint, tuple[object, ...]] = (
    weakref.WeakKeyDictionary()
)
_OUTCOMES: weakref.WeakKeyDictionary[_ProtectionOutcome, tuple[object, ...]] = (
    weakref.WeakKeyDictionary()
)
_MARKET_ORIGIN_ARITY = 2


_BINDINGS: weakref.WeakKeyDictionary[
    NativePaperFinancialSource, dict[VenueScope, _ProtectionRegistration]
] = weakref.WeakKeyDictionary()
_PENDING: weakref.WeakKeyDictionary[
    NativePaperFinancialSource, dict[asyncio.Task[object], tuple[object, ...]]
] = weakref.WeakKeyDictionary()


def _checked_scope(registration: _ProtectionRegistration) -> _ProtectionScope:
    scope, binding, origins, stages = registration
    if (
        type(scope) is not _ProtectionScope
        or type(binding) is not _ProtectionBinding
        or type(origins) is not dict
        or type(stages) is not dict
        or scope.binding is not binding
        or scope.origins is not origins
        or scope.stages is not stages
    ):
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_BOUND_SCOPE_REQUIRED")
    return scope


def _bound_scopes(source: NativePaperFinancialSource) -> tuple[_ProtectionScope, ...]:
    return tuple(_checked_scope(row) for row in _BINDINGS.get(source, {}).values())


def _bound_bindings(source: NativePaperFinancialSource) -> tuple[_ProtectionBinding, ...]:
    return tuple(scope.binding for scope in _bound_scopes(source))


def _binding_scope(binding: object) -> _ProtectionScope | None:
    for registered in _BINDINGS.values():
        for row in registered.values():
            scope = _checked_scope(row)
            if scope.binding is binding:
                return scope
    return None


def _require_binding_scope(binding: _ProtectionBinding) -> _ProtectionScope:
    scope = _binding_scope(binding)
    if scope is None:
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_BOUND_SCOPE_REQUIRED")
    return scope


def bind_protection(
    records: NativePaperProtectionRecords,
    *,
    clock_bundle: NativePaperClockBundle,
    market: BinanceMarketSource,
    scope: VenueScope,
) -> _ProtectionBinding:
    """Bind one genuine market/Clock/Store graph without requiring ENTRY admission."""
    _originals()
    owner = records_module._owned(records)
    source = owner.storage.get("_open_source")
    if type(source) is not source_module.NativePaperFinancialSource:
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_SOURCE_REQUIRED")
    origin, binding = source_module._economic_bound(source)
    values = native_paper_market_bundle_values(clock_bundle)
    _original(market, _MARKET)
    hub = _MARKET_HUB(market)
    _original(hub, _HUB)
    if (
        binding.runtime() is not owner.runtime
        or values["_runtime"] is not owner.runtime
        or values["_repository"] is not owner.repository
        or values["_clock"] is not owner.clock
        or market._bundle is not clock_bundle
        or market._controller is not _REPOSITORY_MARKET(owner.repository)
        or hub._clock is not owner.clock
        or source is not owner.storage.get("_open_source")
    ):
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_MARKET_CLOCK_STORE_REQUIRED")
    _MARKET_LINKS(market, hub)
    _MARKET_RISK_LINKS(market)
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
    owned_scope = _ProtectionScope(result)
    known[scope] = (owned_scope, result, owned_scope.origins, owned_scope.stages)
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
    _originals()
    owner = records_module._retiring_owned(records)
    source = owner.storage.get("_open_source")
    if type(source) is not source_module.NativePaperFinancialSource:
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_SOURCE_REQUIRED")
    task = asyncio.current_task()
    matches = tuple(
        stage
        for binding in _bound_bindings(source)
        for caller, stage in binding.stages.items()
        if binding.records is records and caller is task
    )
    if len(matches) != 1 or task is None:
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_DEBT_STAGE_REQUIRED")
    stage = matches[0]
    _stage_current(stage, cleanup=cleanup)
    return stage


def _stage_current(stage: _ProtectionStage, *, cleanup: bool = False) -> None:
    _originals()
    _STAGE_SURFACE.check()
    if type(stage) is not _ProtectionStage:
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_STAGE_REQUIRED")
    scope = _binding_scope(stage.binding)
    fixed = None if scope is None else scope.stages.get(id(stage))
    if (
        fixed is None
        or stage.delivery is not fixed[6]
        or (
            stage.delivery is not None
            and type(stage.delivery) is not ProtectionCheckpointDeliveryData
        )
    ):
        raise InvalidCommit("PAPER_PROTECTION_STAGE_DELIVERY_CHANGED")
    if any(
        before is not current
        for before, current in zip(
            fixed,
            (
                stage,
                stage.binding,
                stage.caller,
                stage.origin,
                stage.deadline_ns,
                stage.desk,
                stage.delivery,
                *(
                    ()
                    if stage.delivery is None
                    else (
                        stage.delivery.delivery,
                        stage.delivery.scope,
                        stage.delivery.saved,
                        stage.delivery.event_ordinal,
                        stage.delivery.received_event_json,
                        stage.delivery.deadline_ns,
                    )
                ),
            ),
            strict=True,
        )
    ):
        raise InvalidCommit("PAPER_PROTECTION_STAGE_ORIGIN_CHANGED")
    binding = stage.binding
    source_module._CHECK_SOURCE(binding.source, allow_closed=cleanup)
    if (
        _binding_scope(binding) is not scope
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
        if owner.clock.monotonic_ns() >= stage.deadline_ns:
            raise InvalidCommit("PAPER_PROTECTION_STAGE_HORIZON_EXPIRED")


def select_economic(
    source: NativePaperFinancialSource,
    operation: object | None = None,
    *,
    saved: PaperSaved | None = None,
) -> _EconomicBinding | None:
    """Select only an already issued own operation; ordinary ENTRY keeps its binding."""
    _originals()
    origin = source_module._CHECK_SOURCE(source, allow_closed=operation is not None)
    if len(origin.bound) != 1:
        raise InvalidCommit("PAPER_PROTECTION_ONE_SOURCE_BINDING_REQUIRED")
    if operation is not None:
        matches = tuple(
            binding.economic
            for binding in _bound_bindings(source)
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
            for binding in _bound_bindings(source)
            if task in binding.stages or task in binding.economic.operations
        )
    if len(matches) > 1:
        raise InvalidCommit("PAPER_PROTECTION_AMBIGUOUS_OPERATION_OWNER")
    return matches[0] if matches else origin.bound[0].economic


def economic_bindings(source: NativePaperFinancialSource) -> tuple[_EconomicBinding, ...]:
    _originals()
    origin = source_module._CHECK_SOURCE(source, allow_closed=True)
    if len(origin.bound) != 1:
        raise InvalidCommit("PAPER_PROTECTION_ONE_SOURCE_BINDING_REQUIRED")
    first = origin.bound[0].economic
    return (() if first is None else (first,)) + tuple(
        binding.economic for binding in _bound_bindings(source)
    )


def _risk_operation(name: str) -> FunctionType:
    resolver = _risk_require(_RISK_TOKEN, "_protection_risk_operation")
    return cast("FunctionType", resolver(name))


def protection_cover_kind() -> type[object]:
    _originals()
    return cast(
        "type[object]", _risk_operation("protection_data_operation")("protection_cover_type")()
    )


def construct_protection(
    source: NativePaperFinancialSource,
    runtime: NativePaperRuntime,
    clock_bundle: NativePaperClockBundle,
    market: BinanceMarketSource,
) -> NativePaperProtection:
    from trader.sys.service import paper_protection  # noqa: PLC0415 -- Original producer declares at EOF before its first construction.

    _originals()
    _origin, binding = source_module._economic_bound(source)
    if binding.runtime() is not runtime:
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_RUNTIME_REQUIRED")
    kind, operations = _risk_operation("protection_producer_operations")()
    if kind is not paper_protection.NativePaperProtection:
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_PRODUCER_CLASS_REQUIRED")
    producer = paper_protection.NativePaperProtection(
        runtime, clock_bundle=clock_bundle, market=market
    )
    owner = operations["_owner"](producer)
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
    _originals()
    kind, operations = _risk_operation("protection_producer_operations")()
    if type(producer) is not kind:
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_PRODUCER_REQUIRED")
    owner = operations["_owner"](producer)
    if (
        owner.binding.source is not source
        or records_module._retiring_owned(owner.records).runtime is not runtime
    ):
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_PRODUCER_GRAPH_REQUIRED")
    return cast("NativePaperProtection", producer)


def actor_operations(
    binding: _EconomicBinding,
) -> tuple[object, ExecEngine, dict[str, FunctionType]] | None:
    """Fixed original protection actor path; never a settings/ENTRY role alias."""
    _originals()
    _risk_operation("protection_data_operation")("protection_cover_type")
    issuer = records_module._NATIVE_PAPER_PROTECTION_ISSUER
    issuer.check()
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
        {name: operation for name, operation, _code, _globals in issuer.operations},
    )


async def read_origin(
    binding: _ProtectionBinding,
    publication_id: str,
    event_ordinal: int,
    *,
    deadline_ns: int,
) -> PaperProtectionOrigin:
    """Real same-Writer observation; the parent retained task must survive its waiter."""
    _originals()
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
        or _require_binding_scope(binding).stages
        or binding.closing
        or caller in binding.revoked
        or type(deadline_ns) is not int
        or origin.clock.monotonic_ns() >= deadline_ns
    ):
        raise InvalidCommit("PAPER_PROTECTION_EXCLUSIVE_ORIGINAL_READ_REQUIRED")
    paper = source_module._paper(runtime_binding)
    method = source_module._economic_store_method(paper, "_read_native_protection_origin")
    root, machine = owner.repository._capture_root(), owner.repository.machine_snapshot()
    pending[caller] = (binding, root, machine, deadline_ns)
    try:
        async with owner.repository.admission(RiskBook.PAPER):
            result = await paper.owner.run(
                lambda writer: method(
                    paper, writer, publication_id, event_ordinal, deadline_ns=deadline_ns
                )
            )
        if (
            owner.repository._capture_root() is not root
            or owner.repository.machine_snapshot() is not machine
            or type(result) is not PaperProtectionOrigin
            or result.current_publication_id != machine.publication_id
            or origin.clock.monotonic_ns() >= deadline_ns
            or caller in binding.revoked
        ):
            raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_READ_RETURN_CHANGED")
        _require_binding_scope(binding).origins[id(result)] = result, binding, caller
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
    _originals()
    operation = source_module._economic_operation_current(source, venue)
    stage = operation.protection
    if type(stage) is not _ProtectionStage:
        raise InvalidCommit("PAPER_PROTECTION_ISSUED_ECONOMIC_STAGE_REQUIRED")
    _stage_current(stage)
    if (
        type(token) is not DispatchToken
        or operation.token is not token
        or operation.request is not request
        or operation.deadline_ns != deadline_ns
        or stage.request is not request
        or operation.setting is not None
        or type(operation.record) is not DispatchRecord
        or canonical_bytes(request.model_dump(mode="json")) != operation.request_bytes
    ):
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_COMMAND_REQUIRED")
    records_module.check_reducing_dispatch(operation.record, request, stage.origin)


def protection_in_task(
    source: NativePaperFinancialSource,
    venue: PaperVenue,
    token: DispatchToken,
    request: AlgoRequest | OrderRequest | CancelRequest,
    deadline_ns: int,
) -> bool:
    _originals()
    economic = select_economic(source)
    task = asyncio.current_task()
    operation = None if economic is None or task is None else economic.operations.get(task)
    return (
        type(operation) is source_module._EconomicOperation
        and type(operation.protection) is _ProtectionStage
        and economic is not None
        and economic.venue is venue
        and operation.token is token
        and operation.request is request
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
    original = canonical_bytes(request.model_dump(mode="json"))
    expected = request.model_dump(mode="python")
    expected["envelope"] = None
    projected = AlgoRequest.model_validate(expected, strict=True)
    encoded = loads_strict(original)
    if type(encoded) is not dict:
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_ALGO_DATA_REQUIRED")
    encoded["envelope"] = None
    if (
        canonical_bytes(projected.model_dump(mode="json")) != canonical_bytes(encoded)
        or canonical_bytes(request.model_dump(mode="json")) != original
        or projected.envelope is not None
    ):
        raise InvalidCommit("PAPER_PROTECTION_EXACT_ALGO_PROJECTION_REQUIRED")
    return projected


def protection_order_data(
    source: NativePaperFinancialSource,
    venue: PaperVenue,
    token: DispatchToken,
    request: OrderRequest,
    deadline_ns: int,
) -> OrderRequest:
    require_protection_envelope(source, venue, token, request, deadline_ns)
    original = canonical_bytes(request.model_dump(mode="json"))
    expected = request.model_dump(mode="python")
    expected["envelope"] = None
    projected = OrderRequest.model_validate(expected, strict=True)
    encoded = loads_strict(original)
    if type(encoded) is not dict:
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_ORDER_DATA_REQUIRED")
    encoded["envelope"] = None
    if (
        canonical_bytes(projected.model_dump(mode="json")) != canonical_bytes(encoded)
        or canonical_bytes(request.model_dump(mode="json")) != original
        or projected.envelope is not None
        or not projected.reduce_only
    ):
        raise InvalidCommit("PAPER_PROTECTION_EXACT_REDUCING_ORDER_PROJECTION_REQUIRED")
    return projected


def transition_operation(operation: _EconomicOperation) -> str:
    _originals()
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
        or operation.request is not stage.request
        or type(record) is not DispatchRecord
        or not isinstance(request, (AlgoRequest, OrderRequest, CancelRequest))
        or canonical_bytes(request.model_dump(mode="json")) != operation.request_bytes
    ):
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_ECONOMIC_REQUEST_CHANGED")
    records_module.check_reducing_dispatch(record, request, stage.origin)


async def dispatch_economic(operation: _EconomicOperation) -> object:
    _originals()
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
    source_module._declaration(venue, _NATIVE_FLAT_VENUE_DECLARATION)
    original = source_module._economic_dispatch_originals()["_write"]
    return await original(
        venue, selected, operation.token, operation.request, operation.deadline_ns
    )


def check_core_data(
    source: NativePaperFinancialSource,
    operation: _EconomicOperation,
    transition: PaperTransition,
) -> None:
    _originals()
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
    witness = tuple(getattr(operation, name) for name in source_module._ECONOMIC_OPERATION_FIELDS)
    operation.binding.issued[id(operation)] = operation, witness
    source_module._ECONOMIC_ORIGINS[operation] = witness
    ready.set()
    return retained


async def _observe_protection_operation(
    operation: _EconomicOperation, retained: asyncio.Task[_EconomicOutcome]
) -> VenueResult[VenueAlgo | VenueOrder]:
    try:
        outcome = await asyncio.shield(retained)
        _originals()
    except BaseException:
        operation.phase.revoked = True
        raise
    if outcome.error is not None:
        raise outcome.error
    if type(outcome.value) is not VenueResult:
        raise InvalidCommit("PAPER_PROTECTION_ACTUAL_VENUE_RESULT_REQUIRED")
    return cast("VenueResult[VenueAlgo | VenueOrder]", outcome.value)


async def submit_protection(
    source: NativePaperFinancialSource,
    venue: PaperVenue,
    token: DispatchToken,
    request: AlgoRequest | OrderRequest | CancelRequest,
    *,
    deadline_ns: int,
) -> VenueResult[VenueAlgo | VenueOrder]:
    """Actual TX2 handoff into the original retained economic transaction worker."""
    _originals()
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
        or stage.request is not request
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
    originals = source_module._economic_dispatch_originals()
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
    if originals["_bind"](verb, row, request, record, venue, engine._boot_id) != request:
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_BINDING_CHANGED")
    _handoff, sign = originals["send_window"](record, engine.bounds)
    deadline = min(deadline_ns, sign, stage.deadline_ns)
    if record.key.purpose is DispatchPurpose.PROTECT_STOP:
        deadline = min(
            deadline,
            stage.origin.first_fill_mono_ns
            + stage.origin.facts.protection_deadline_mono_ns
            - stage.origin.facts.now_mono_ns,
        )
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
        await resources.enter_async_context(venue._lock)
        _stage_current(stage)
        funding = source_module._FUNDING["capture"](origin.funding, max_age_ns=origin.max_age_ns)
        phase = source_module._EconomicPhase(resources=resources, funding=funding)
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


async def begin_stage(
    binding: _ProtectionBinding,
    origin: PaperProtectionOrigin,
    desk: ProtectionDesk,
    *,
    deadline_ns: int,
    verify_deadline_ms: int,
) -> _ProtectionStage:
    _originals()
    caller = asyncio.current_task()
    scope = _binding_scope(binding)
    witness = None if scope is None else scope.origins.get(id(origin))
    if (
        caller is None
        or witness is None
        or scope is None
        or witness[0] is not origin
        or witness[1] is not binding
        or witness[2] is not caller
        or binding.stages
        or scope.stages
        or desk._checkpoint_owner is not binding.records
    ):
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_OBSERVED_ORIGIN_REQUIRED")
    _require_receiver_idle(binding.source)
    stage = _ProtectionStage(binding, caller, origin, deadline_ns, None, desk)
    scope.stages[id(stage)] = stage, binding, caller, origin, deadline_ns, desk, None
    binding.stages[caller] = stage
    del scope.origins[id(origin)]
    paper = source_module._paper(source_module._CHECK_SOURCE(binding.source).bound[0])
    method = source_module._economic_store_method(paper, "_read_native_protection_checkpoint")
    previous = await paper.owner.run(
        lambda writer: method(paper, writer, origin, deadline_ns=deadline_ns)
    )
    if previous is not None:
        actor = records_module._owned(binding.records)
        engine = records_module._engine(binding.records, actor)
        cover = records_module.decode_cover(
            previous[1],
            origin,
            current_boot_id=engine._boot_id,
            verify_deadline_ms=verify_deadline_ms,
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
    _CHECKPOINTS[capture] = tuple(
        getattr(capture, name) for name in _Checkpoint.__dataclass_fields__
    )
    method = source_module._economic_store_method(paper, "_publish_native_protection_checkpoint")
    try:
        result = await paper.owner.run(lambda writer: method(paper, writer, capture))
        if result != payload["cover_sha256"]:
            raise InvalidCommit("PAPER_PROTECTION_ACTUAL_CHECKPOINT_RETURN_REQUIRED")
    finally:
        await paper.owner.run(lambda writer: source_module._economic_barrier(paper, writer))
        _CHECKPOINTS.pop(capture, None)


def require_protection_checkpoint(
    source: NativePaperFinancialSource, captured: object, writer: WriterConnection
) -> dict[str, Any]:
    _originals()
    if type(captured) is not _Checkpoint:
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_CHECKPOINT_CAPTURE_REQUIRED")
    witness = _CHECKPOINTS.get(captured)
    if witness is None or any(
        getattr(captured, name) is not value
        for name, value in zip(_Checkpoint.__dataclass_fields__, witness, strict=True)
    ):
        raise InvalidCommit("PAPER_PROTECTION_CHECKPOINT_CAPTURE_CHANGED")
    stage = captured.stage
    _stage_current(stage)
    owner = records_module._cleanup_owned(stage.binding.records)
    paper = source_module._paper(source_module._CHECK_SOURCE(source).bound[0])
    if (
        stage.binding.source is not source
        or not paper.owner.audit_connection_is_owned(writer)
        or owner.repository._capture_root() is not captured.root
        or owner.repository.machine_snapshot() is not captured.machine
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
    _originals()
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
        or _require_binding_scope(binding).stages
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
            owner.repository._capture_root() is not root
            or owner.repository.machine_snapshot() is not machine
            or observed.current_publication_id != machine.publication_id
            or data.delivery is not captured
            or data.scope != binding.economic.venue.scope
            or origin.clock.monotonic_ns() >= data.deadline_ns
            or caller in binding.revoked
        ):
            raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_MARKET_RETURN_CHANGED")
        _require_binding_scope(binding).origins[id(observed)] = observed, binding, caller
        return observed, data
    finally:
        await paper.owner.run(lambda writer: source_module._economic_barrier(paper, writer))
        del pending[caller]


async def begin_market_stage(
    binding: _ProtectionBinding,
    captured: object,
    desk: ProtectionDesk,
    *,
    verify_deadline_ms: int,
) -> tuple[_ProtectionStage, AlgoEvent | OrderEvent, tuple[VenueFill, ...]]:
    """Adopt the actual retained MARKET delivery through original Store/Source checks."""
    observed, data = await _market_origin(binding, captured)
    stage = await begin_stage(
        binding,
        observed,
        desk,
        deadline_ns=data.deadline_ns,
        verify_deadline_ms=verify_deadline_ms,
    )
    stage.delivery = data
    _require_binding_scope(binding).stages[id(stage)] = (
        stage,
        binding,
        stage.caller,
        observed,
        stage.deadline_ns,
        desk,
        data,
        data.delivery,
        data.scope,
        data.saved,
        data.event_ordinal,
        data.received_event_json,
        data.deadline_ns,
    )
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
    _CHECKPOINTS[capture] = tuple(
        getattr(capture, name) for name in _Checkpoint.__dataclass_fields__
    )
    method = source_module._economic_store_method(paper, "_publish_native_protection_checkpoint")
    try:
        result = await paper.owner.run(lambda writer: method(paper, writer, capture))
        if result != payload["cover_sha256"]:
            raise InvalidCommit("PAPER_PROTECTION_ACTUAL_CHECKPOINT_RETURN_REQUIRED")
    finally:
        await paper.owner.run(lambda writer: source_module._economic_barrier(paper, writer))
        _CHECKPOINTS.pop(capture, None)


def prepare_request(stage: _ProtectionStage, request: object) -> None:
    _stage_current(stage)
    if (
        type(request) not in (AlgoRequest, OrderRequest, CancelRequest)
        or stage.request is not None
        or stage.cover is None
    ):
        raise InvalidCommit("PAPER_PROTECTION_ACTUAL_DESK_REQUEST_REQUIRED")
    stage.request = cast("AlgoRequest | OrderRequest | CancelRequest", request)


def retain_outcome(operation: _EconomicOperation, result: object) -> None:
    """Retain the actual installed Source FULL, including an uncertain observed reply."""
    _originals()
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
    from hashlib import sha256  # noqa: PLC0415

    from pydantic import TypeAdapter  # noqa: PLC0415 -- Typed original result DATA only.

    from trader_domain.paper_ports import encode_transition  # noqa: PLC0415

    payload = canonical_bytes(
        {
            "format": "trader.native-paper-protection-outcome.v1",
            "transition_event_id": saved.event_id,
            "transition_audit_sequence": saved.audit_sequence,
            "transition_sha256": sha256(encode_transition(saved.transition)).hexdigest(),
            "publication_id": receipt.publication.event_id,
            "reply_kind": saved.transition.reply_kind,
            "reply_json": saved.transition.reply_json,
            "observed_result_json": canonical_bytes(
                loads_strict(TypeAdapter(type(result)).dump_json(result))
            ).decode("ascii"),
        }
    ).decode("ascii")
    proof = _ProtectionOutcome(stage, operation.record, saved, payload)
    _OUTCOMES[proof] = (stage, operation.record, saved, payload, operation, result, receipt)
    stage.outcome = proof


def outcome_payload(records: NativePaperProtectionRecords, proof: object) -> str:
    _originals()
    if type(proof) is not _ProtectionOutcome:
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_OUTCOME_PROOF_REQUIRED")
    witness = _OUTCOMES.get(proof)
    if (
        witness is None
        or any(
            getattr(proof, name) is not value
            for name, value in zip(
                ("stage", "record", "saved", "payload"),
                witness[:4],
                strict=True,
            )
        )
        or proof.stage.binding.records is not records
        or proof.stage.outcome is not proof
    ):
        raise InvalidCommit("PAPER_PROTECTION_ACTUAL_OUTCOME_PROOF_CHANGED")
    _stage_current(proof.stage)
    return proof.payload


async def finish_dispatch(stage: _ProtectionStage, report: object) -> None:
    _stage_current(stage)
    if stage.outcome is not None:
        witness = _OUTCOMES.get(stage.outcome)
        if (
            type(report) is not SystemReport
            or witness is None
            or report.key != stage.outcome.record.key
            or report.result is not witness[5]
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
    if stage.outcome is not None:
        _OUTCOMES.pop(stage.outcome, None)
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
        _require_binding_scope(binding).stages.pop(id(stage), None)
    # Only this retained caller's unused loan retires, after the physical barrier.
    # A different task/binding can never clear another operation's issued origin.
    for key, (_origin, original_binding, original_caller) in tuple(_require_binding_scope(binding).origins.items()):
        if original_binding is binding and original_caller is caller:
            del _require_binding_scope(binding).origins[key]


def revoke(binding: _ProtectionBinding, task: asyncio.Task[object]) -> None:
    _originals()
    binding.revoked.add(task)
    stage = binding.stages.get(task)
    if stage is not None:
        stage.revoked = True
    for operation in binding.economic.operations.values():
        operation.phase.revoked = True


async def quiesce(source: NativePaperFinancialSource) -> None:
    _originals()
    for binding in tuple(_bound_bindings(source)):
        binding.closing = True
        stages = tuple(
            dict.fromkeys(
                (
                    *binding.stages,
                    *(caller for _origin, owner, caller in _require_binding_scope(binding).origins.values() if owner is binding),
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
            or _require_binding_scope(binding).stages
            or binding.economic.operations
            or binding.economic.issued
            or _require_binding_scope(binding).origins
            or any(owner is binding for _origin, owner, _caller in _require_binding_scope(binding).origins.values())
        ):
            raise InvalidCommit("PAPER_PROTECTION_UNRETIRED_SOURCE_DEBT")
        binding.prices.close()
    _BINDINGS.pop(source, None)


def has_pending(source: NativePaperFinancialSource) -> bool:
    _originals()
    source_module._CHECK_SOURCE(source, allow_closed=True)
    return bool(_PENDING.get(source)) or any(
        binding.stages
        or _require_binding_scope(binding).stages
        or _require_binding_scope(binding).origins
        or any(owner is binding for _origin, owner, _caller in _require_binding_scope(binding).origins.values())
        or binding.economic.operations
        or binding.economic.issued
        or records_module._retiring_owned(binding.records).state.captures
        for binding in _bound_bindings(source)
    )


def close_pending(source: NativePaperFinancialSource) -> bool:
    _originals()
    for binding in _bound_bindings(source):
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


# Operational read scope belongs to Source's actual issued key, across its ONE
# original VenueReads invocation and finally; the immutable loan remains authority.


def _receiver_loan(scope: _ReceiverQuery) -> _PrimaryReadLoan:
    _originals()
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
    _originals()
    source_module._CHECK_SOURCE(source)
    if source_module.NativePaperFinancialSource.primary_stage_active(source):
        raise InvalidCommit("PAPER_PROTECTION_PRIMARY_RECEIVER_ACTIVE")


def receiver_reads(source: NativePaperFinancialSource, captured: object) -> ProtectionReads:
    """Only the existing Source's genuine task-bound one-query loan opens this role."""
    _originals()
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
    _originals()
    _loan, key = source_module.NativePaperFinancialSource._require_primary_read_loan(
        scope.source, scope.loan
    )
    if key.active_receiver_scope is not scope or scope.reads != 1:
        raise InvalidCommit("PAPER_PRIMARY_QUERY_ACTIVE_READ_CHANGED")
    key.active_receiver_scope = None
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
    _loan, key = source_module.NativePaperFinancialSource._require_primary_read_loan(
        scope.source, loan
    )
    if scope.used or scope.reads or key.active_receiver_scope is not None:
        raise InvalidCommit("PAPER_PRIMARY_QUERY_ONE_ACTIVE_READ_REQUIRED")
    scope.used = True
    scope.reads += 1
    key.active_receiver_scope = scope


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
        _READS_SURFACE.check()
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
        _originals()
        _READS_SURFACE.check()
        stage, source, venue, deadline = _read_scope(self._binding, name, args, deadline_ns, kwargs)
        source_module._declaration(venue, _NATIVE_FLAT_VENUE_DECLARATION)
        methods = dict(_NATIVE_FLAT_VENUE_DECLARATION[1])
        operation = methods.get(name)
        if type(operation) is not FunctionType or stage.reads:
            raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_QUERY_METHOD_REQUIRED")
        _query_enter(stage)
        failure: BaseException | None = None
        try:
            result = await operation(venue, *args, deadline_ns=deadline, **kwargs)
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
    _originals()
    source_module._CHECK_SOURCE(source)
    loan = source_module.NativePaperFinancialSource.primary_read_loan(source, venue)
    if loan is not None:
        _loan, key = source_module.NativePaperFinancialSource._require_primary_read_loan(source, loan)
        scope = key.active_receiver_scope
        if scope is not None:
            if type(scope) is not _ReceiverQuery or scope.reads != 1:
                raise InvalidCommit("PAPER_PRIMARY_QUERY_ACTIVE_READ_CHANGED")
            if scope.source is not source or scope.loan is not loan:
                raise InvalidCommit("PAPER_PRIMARY_QUERY_ACTIVE_READ_CHANGED")
            _receiver_current(scope)
            return scope
    task = asyncio.current_task()
    for binding in _bound_bindings(source):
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
        or repository._capture_root() is not before
        or repository.machine_snapshot() is not machine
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
            source_module._declaration(venue, _NATIVE_FLAT_VENUE_DECLARATION)
            venue._install(saved)

    await paper.owner.run(install)
    _query_scope_current(stage)


def _originals() -> None:
    for name, operation, code, namespace in _FUNCTIONS:
        if (
            globals().get(name) is not operation
            or operation.__code__ is not code
            or operation.__globals__ is not namespace
        ):
            raise InvalidCommit("PAPER_PROTECTION_SOURCE_DEFINITION_CHANGED")
    for kind, surface in _SURFACES:
        if globals().get(kind.__name__) is not kind:
            raise InvalidCommit("PAPER_PROTECTION_SOURCE_HOLDER_CHANGED")
        surface.check()


_STAGE_SURFACE = _surface(_ProtectionStage)
_READS_SURFACE = _surface(ProtectionReads)
_SURFACES = tuple(
    (
        kind,
        _surface(
            kind,
            ("__pydantic_core_schema__", "__pydantic_validator__", "__pydantic_serializer__")
            if kind in (AlgoEvent, OrderEvent)
            else (),
        ),
    )
    for kind in (
        _ProtectionPlanOwners,
        _ProtectionBinding,
        _ProtectionScope,
        _ProtectionStage,
        _ReceiverQuery,
        _Checkpoint,
        _ProtectionOutcome,
        ProtectionReads,
        ProtectionCheckpointDeliveryData,
        TypeAdapter,
        nullcontext,
        AlgoEvent,
        OrderEvent,
        Ownership,
    )
)
_FUNCTIONS = tuple(
    (name, value, value.__code__, value.__globals__)
    for name, value in tuple(globals().items())
    if type(value) is FunctionType and value.__globals__ is globals()
)

# One defining EOF declaration: consumers cannot register a replacement helper.
_PROTECTION_SOURCE_DECLARED = source_module._DECLARE_PROTECTION_SOURCE()
