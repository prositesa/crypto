"""Native PAPER protection DATA and immutable dispatch/checkpoint agreement.

Only the Source's separately issued protection actor can use these records for
FULL publication.  Decoding a complete image never grants that role, proves a
venue result, or acknowledges a pending PRIMARY effect.
"""

from __future__ import annotations

# ruff: noqa: SLF001 -- Concrete same-Source native actor and actual retained Work.
import asyncio
import weakref
from dataclasses import dataclass, field, replace
from decimal import Decimal
from typing import TYPE_CHECKING, Never, cast

from pydantic import TypeAdapter

from trader.config.keys import EXEC_REPORT_WAIT_MS
from trader.execution.dispatch import AcceptanceBounds, send_window
from trader.execution.protection import Cover, TradeBinding, system_envelope
from trader.risk.commit_admission import same_financial_root
from trader.risk.inputs import RepositoryClock
from trader.risk.memory_store import EvaluationRequest, InvalidCommit, RecheckRequest
from trader.risk.native_paper import (
    NativePaperRiskRepository,
    NativePaperSystemPhase,
    native_paper_system_input_type,
)
from trader.risk.paper_protection import complete_protection_actor
from trader.store.repos.paper_protection import PaperProtectionOrigin
from trader_domain.binance_write import build_write_request, frame_sha256
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.exchange_models import OrderKind as JournalOrderKind
from trader_domain.exec_ids import DispatchPurpose
from trader_domain.exec_journal import DispatchRecord
from trader_domain.exec_machine import (
    LocalAction,
    LocalEvidence,
    OrderRecord,
    TradeFillEvidence,
    TradeRecord,
    TradeState,
    trade_step,
)
from trader_domain.exec_plan import plan_management_take_profit
from trader_domain.guard_wire import GateEffect, GateOrigin, WriteRequest, decode, encode
from trader_domain.management_command import TakeProfitRequest
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import RiskCheckRecord, plain_object
from trader_domain.venue_models import (
    AlgoRequest,
    CancelRequest,
    OrderRequest,
    OrderStore,
    OrderType,
)
from trader_domain.venue_write_binding import WriteOperation

if TYPE_CHECKING:
    from types import FunctionType

    from trader.execution.engine import ExecEngine
    from trader.execution.protection import ProtectionDesk
    from trader.risk.memory_store import DecisionReceipt, NativeRiskRepository
    from trader.risk.native_paper import (
        NativePaperMachineSnapshot,
        _NativePaperSystemInput,
    )
    from trader.sys.service.paper_protection_source import _ProtectionStage
    from trader.sys.service.paper_runtime import NativePaperRuntime
    from trader_domain.clock import Clock
    from trader_domain.exec_ids import DispatchKey
    from trader_domain.exec_machine import OrderEvidence
    from trader_domain.management_command import ManagementCommand
    from trader_domain.venue_models import VenueFill


_COVER = TypeAdapter(Cover)


def management_risk_receipt(
    repository: NativeRiskRepository, command: ManagementCommand
) -> DecisionReceipt:
    """Read the existing exact evaluation/recheck chain; never issue an approval."""
    receipt = repository.lookup(EvaluationRequest(command.intent))
    seen: set[str] = set()
    while receipt is not None:
        if not receipt.records:
            break
        check = receipt.records[-1]
        if type(check) is not RiskCheckRecord or check.record_hash in seen:
            break
        check.verify()
        seen.add(check.record_hash)
        following = repository.lookup(RecheckRequest(command.intent, check.record_hash))
        if following is None:
            if receipt.request_content != canonical_bytes(plain_object(command.intent)):
                break
            return receipt
        receipt = following
    raise InvalidCommit("PAPER_MANAGEMENT_ACTUAL_RISK_RECEIPT_REQUIRED")


def protection_cover_type() -> type[Cover]:
    """Original codec kind DATA, through the fixed protection actor declaration."""
    return Cover


def original_verify_deadline_ms(origin: PaperProtectionOrigin) -> int:
    """Read the approved durable plan's window without renewing its first-fill time.

    This is DATA only. The caller must obtain the origin through the original
    retained Store/Source observation; it grants no custody or publication role.
    """
    if type(origin) is not PaperProtectionOrigin:
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_VERIFY_INTERVAL_REQUIRED")
    start = origin.facts.now_mono_ns
    deadline = origin.facts.protection_deadline_mono_ns
    if type(start) is not int or type(deadline) is not int:
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_VERIFY_INTERVAL_REQUIRED")
    interval = deadline - start
    if interval <= 0 or interval % 1_000_000:
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_VERIFY_INTERVAL_REQUIRED")
    return interval // 1_000_000


def initial_binding(
    origin: PaperProtectionOrigin, *, current_boot_id: str, verify_deadline_ms: int
) -> tuple[TradeBinding, tuple[VenueFill, ...]]:
    """Reduce the actual first fill through the original E2 trade machine.

    Inputs are DATA: the owner must obtain ``origin`` from its retained Store
    observation and the other values from its original boot/settings producer.
    The first-fill horizon is never rebased to the time of a restart/read.
    """
    if (
        type(origin) is not PaperProtectionOrigin
        or type(current_boot_id) is not str
        or not current_boot_id
        or current_boot_id != origin.original_boot_id
        or type(verify_deadline_ms) is not int
        or verify_deadline_ms <= 0
        or origin.facts.protection_deadline_mono_ns - origin.facts.now_mono_ns
        != verify_deadline_ms * 1_000_000
        or origin.request.envelope is None
    ):
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_BOOT_AND_DEADLINE_REQUIRED")
    trade = TradeRecord(
        trade_id=origin.trade_id,
        scope=origin.order.scope,
        key=origin.order.key,
        family=origin.order.family,
        state=TradeState.PENDING_ENTRY,
        entry_client_id=origin.order.client_id,
        entry_client_ids=(origin.order.client_id,),
        entry_side=origin.approval.side,
        reference_price=origin.facts.reference_price,
        stop=origin.approval.stop,
        filled_quantity=Decimal(0),
        fill_ids=(),
        first_fill_mono_ns=None,
        protection_deadline_mono_ns=origin.first_fill_mono_ns + verify_deadline_ms * 1_000_000,
        protection_verified_mono_ns=None,
        last_reconcile_mono_ns=None,
        closing_client_id=None,
        closing_order_id=None,
        entry_to_stop_window_ns=None,
        slippage_bps=None,
        verification_latency_ns=None,
    )
    trade, _effects = trade_step(trade, TradeFillEvidence(origin.fills, origin.first_fill_mono_ns))
    if (
        trade.filled_quantity != origin.order.cumulative_quantity
        or trade.first_fill_mono_ns != origin.first_fill_mono_ns
        or not trade.fill_ids
    ):
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_TRADE_REDUCTION_REQUIRED")
    binding = TradeBinding(
        trade=trade,
        intent_id=origin.dispatch.key.intent_id,
        spec=origin.spec,
        capabilities=origin.facts.capabilities,
        envelope=system_envelope(origin.request.envelope),
        remainder_policy=origin.facts.remainder_policy,
    )
    return binding, origin.fills


def cover_bytes(cover: Cover) -> bytes:
    """Canonically encode every field of the original owned Cover DATA."""
    if type(cover) is not protection_cover_type():
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_COVER_KIND_REQUIRED")
    return canonical_bytes(loads_strict(_COVER.dump_json(cover)))


def decode_cover(
    raw: bytes, origin: PaperProtectionOrigin, *, current_boot_id: str, verify_deadline_ms: int
) -> Cover:
    """Replay original protection DATA without issuing a new verification window."""
    if type(raw) is not bytes:
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_IMAGE_REQUIRED")
    protection_cover_type()
    cover = _COVER.validate_json(raw, strict=True)
    if cover_bytes(cover) != raw:
        raise InvalidCommit("PAPER_PROTECTION_CANONICAL_IMAGE_REQUIRED")
    binding, fills = initial_binding(
        origin, current_boot_id=current_boot_id, verify_deadline_ms=verify_deadline_ms
    )
    if (
        cover.binding != binding
        or cover.fills != fills
        or cover.trade.trade_id != binding.trade.trade_id
        or cover.trade.entry_client_ids != binding.trade.entry_client_ids
        or cover.trade.first_fill_mono_ns != binding.trade.first_fill_mono_ns
        or cover.trade.protection_deadline_mono_ns != binding.trade.protection_deadline_mono_ns
        or cover.deadline_mono_ns != binding.trade.protection_deadline_mono_ns
        or cover.trade.filled_quantity != binding.trade.filled_quantity
        or not set(binding.trade.fill_ids).issubset(cover.trade.fill_ids)
        or cover.trade.stop != binding.trade.stop
    ):
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_FILL_PLAN_IMAGE_CHANGED")
    return cover


def decode_management_cover(raw: bytes, origin: PaperProtectionOrigin) -> Cover:
    """Decode the same stored cover after its current native ownership proof.

    A management read never recreates a trade or renews first-fill deadlines.
    Current stop/quantity evolution is checked by the original Store replay.
    """
    if origin.management_command is None or origin.request.envelope is None:
        raise InvalidCommit("PAPER_MANAGEMENT_ACTUAL_ORIGIN_REQUIRED")
    cover = _COVER.validate_json(raw, strict=True)
    if (
        cover_bytes(cover) != raw
        or cover.trade.trade_id != origin.trade_id
        or cover.trade.scope != origin.dispatch.scope
        or cover.trade.key != origin.spec.key
        or cover.trade.entry_side != origin.approval.side
        or cover.trade.filled_quantity != origin.order.cumulative_quantity
        or cover.fills != origin.fills
        or cover.binding.intent_id != origin.dispatch.key.intent_id
        or cover.binding.spec != origin.spec
        or cover.binding.capabilities != origin.facts.capabilities
        or cover.binding.envelope != system_envelope(origin.request.envelope)
    ):
        raise InvalidCommit("PAPER_MANAGEMENT_ACTUAL_SAVED_COVER_CHANGED")
    return cover


def check_reducing_dispatch(  # noqa: C901 -- Keep the closed role family and original canonical wire checks together.
    record: DispatchRecord,
    request: AlgoRequest | OrderRequest | CancelRequest,
    origin: PaperProtectionOrigin,
) -> None:
    """Closed SYSTEM roles and exact canonical request; never a settings exception."""
    if (
        type(record) is not DispatchRecord
        or type(origin) is not PaperProtectionOrigin
        or type(request) not in (AlgoRequest, OrderRequest, CancelRequest)
        or record.scope.book is not RiskBook.PAPER
        or record.origin is not GateOrigin.SYSTEM
        or record.scope != origin.dispatch.scope
        or record.instrument != origin.dispatch.instrument
        or record.family != origin.dispatch.family
        or record.trade_id != origin.trade_id
        or record.key.intent_id
        != (
            origin.dispatch.key.intent_id
            if origin.management_command is None
            else origin.management_command.intent.intent_id
        )
        or request.scope != record.scope
        or request.key != record.instrument
        or request.dispatch_key != record.key
    ):
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_REDUCING_SCOPE_REQUIRED")
    envelope = request.envelope if isinstance(request, (AlgoRequest, OrderRequest)) else None
    if (
        isinstance(origin.management_command, TakeProfitRequest)
        and record.key.purpose is DispatchPurpose.PROTECT_TP
    ):
        command = origin.management_command
        expected = plan_management_take_profit(
            original_request=origin.request,
            intent=command.intent,
            plan=command.plan,
            kind=command.kind,
            scope=origin.dispatch.scope,
            key=origin.spec.key,
            entry_side=origin.approval.side,
        )
        if (
            request != expected
            or record.safety_exit
            or not record.reduce_only
            or record.kind
            is not (
                JournalOrderKind.ORDER
                if isinstance(expected, OrderRequest)
                else JournalOrderKind.ALGO
            )
        ):
            raise InvalidCommit("PAPER_MANAGEMENT_EXACT_ORDINARY_TP_ROLE_REQUIRED")
    elif isinstance(request, AlgoRequest):
        # First/replacement stops now carry EX-16 safety_exit=True. Retained
        # pre-classification FULL rows remain valid with False; neither flag
        # grants scope, ownership, reducing form or canonical-wire authority.
        if (
            record.key.purpose
            not in (
                {DispatchPurpose.PROTECT_STOP}
                if origin.management_command is None
                else {DispatchPurpose.PROTECT_STOP, DispatchPurpose.PROTECT_TRAIL}
            )
            or record.kind is not JournalOrderKind.ALGO
            or not (request.reduce_only or request.close_position)
            or (origin.management_command is not None and record.safety_exit)
        ):
            raise InvalidCommit("PAPER_PROTECTION_EXACT_STOP_ROLE_REQUIRED")
    elif isinstance(request, OrderRequest):
        if origin.management_command is not None:
            if (
                record.key.purpose
                not in {DispatchPurpose.MANAGEMENT_CLOSE, DispatchPurpose.MANAGEMENT_REDUCE}
                or record.safety_exit
                or record.kind is not JournalOrderKind.ORDER
                or not request.reduce_only
                or request.order_type is not OrderType.MARKET
            ):
                raise InvalidCommit("PAPER_MANAGEMENT_EXACT_ORDINARY_EXIT_ROLE_REQUIRED")
        elif (
            record.key.purpose
            not in {
                DispatchPurpose.EMERGENCY,
                DispatchPurpose.OUTAGE_CLOSE,
                DispatchPurpose.KILL_FLATTEN,
                DispatchPurpose.LIQ_REDUCE,
                DispatchPurpose.EXCESS_CLOSE,
            }
            or record.kind is not JournalOrderKind.ORDER
            or not record.safety_exit
            or not request.reduce_only
            or request.order_type is not OrderType.MARKET
        ):
            raise InvalidCommit("PAPER_PROTECTION_EXACT_SAFETY_EXIT_ROLE_REQUIRED")
    elif (
        record.key.purpose not in {DispatchPurpose.CLEANUP, DispatchPurpose.CANCEL_ENTRY}
        or record.kind is not None
        or (origin.management_command is not None and record.safety_exit)
    ):
        raise InvalidCommit("PAPER_PROTECTION_EXACT_OWN_CANCEL_ROLE_REQUIRED")
    if isinstance(request, (AlgoRequest, OrderRequest)) and (
        envelope is None
        or envelope.origin is not GateOrigin.SYSTEM
        or envelope.effect is not GateEffect.RISK_REDUCING
        or envelope.authority_ref is not None
        or envelope.authority_kind is not None
        or envelope.worst_entry_price is not None
        or envelope.target_leverage is not None
        or envelope.margin_type is not None
        or origin.request.envelope is None
        or envelope != system_envelope(origin.request.envelope)
    ):
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_SYSTEM_ENVELOPE_REQUIRED")
    wire = decode(WriteRequest, record.canonical_request)
    rebuilt = build_write_request(
        WriteOperation.ALGO_NEW
        if isinstance(request, AlgoRequest)
        else (
            WriteOperation.ORDER_NEW
            if isinstance(request, OrderRequest)
            else (
                WriteOperation.ALGO_CANCEL
                if request.store is OrderStore.ALGO
                else WriteOperation.ORDER_CANCEL
            )
        ),
        request,
        endpoint_id=wire.endpoint_id,
        request_id=wire.request_id,
        client_id=wire.client_id,
        envelope=envelope,
    )
    if (
        encode(rebuilt) != record.canonical_request
        or frame_sha256(wire) != record.request_hash
        or record.gate_request_sha256 != record.request_hash
        or (
            isinstance(request, (AlgoRequest, OrderRequest))
            and (
                record.client_id != request.client_id
                or record.side != request.side
                or record.quantity != request.quantity
                or record.reduce_only != request.reduce_only
            )
        )
    ):
        raise InvalidCommit("PAPER_PROTECTION_IMMUTABLE_WIRE_CHANGED")


@dataclass(frozen=True, slots=True)
class _ProtectionTask:
    engine: weakref.ReferenceType[ExecEngine]
    task: weakref.ReferenceType[asyncio.Task[object]]
    entries: tuple[tuple[DispatchKey, bytes], ...] = ()
    recovery: bool = False
    system: bool = True


@dataclass(slots=True)
class _ProtectionState:
    engine: weakref.ReferenceType[ExecEngine] | None = None
    boot_id: str | None = None
    bounds: AcceptanceBounds | None = None
    ledger: _SystemLedger | None = None
    tasks: weakref.WeakKeyDictionary[asyncio.Task[object], _ProtectionTask] = field(
        default_factory=weakref.WeakKeyDictionary
    )
    captures: dict[_NativePaperSystemInput, tuple[object, ...]] = field(default_factory=dict)
    finished: weakref.WeakSet[_NativePaperSystemInput] = field(default_factory=weakref.WeakSet)


@dataclass(frozen=True, slots=True)
class _ProtectionOwner:
    runtime: NativePaperRuntime
    repository: NativePaperRiskRepository
    clock: Clock
    state: _ProtectionState


class NativePaperProtectionRecords:
    """Debt-only SYSTEM journal on the existing native publisher and physical Writer.

    There is no entry admission, settings parent, synchronous write or alternate
    database. The Source retains a specific real debt before this actor can enter
    a submission. An ordinary Engine creates the canonical TX1 and DispatchToken.
    """

    def __init__(self, runtime: NativePaperRuntime) -> None:
        repository = runtime.require_started_repository()
        runtime.require_configuration_store()
        self._owner = _ProtectionOwner(runtime, repository, runtime._clock, _ProtectionState())

    def bind_engine(self, engine: ExecEngine) -> None:
        owner = _owned(self)
        if (
            owner.state.engine is not None
            or any(
                value is not self for value in (engine._journal, engine._orders, engine._settlement)
            )
            or engine._clock is not owner.clock
            or engine._machine_port is not None
            or engine._system is not owner.state.ledger
        ):
            raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_ENGINE_BINDING_REQUIRED")
        owner.state.engine = weakref.ref(engine)
        owner.state.boot_id, owner.state.bounds = engine._boot_id, replace(engine.bounds)

    def check_available(self) -> None:
        _engine(self, _owned(self))

    def enter_primary(self, _engine: ExecEngine) -> None:
        raise InvalidCommit("PAPER_PROTECTION_CANNOT_ADMIT_PRIMARY")

    def enter_system(self, engine: ExecEngine) -> None:
        owner = _owned(self)
        if _engine(self, owner) is not engine:
            raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_ENGINE_REQUIRED")
        stage = _source_stage(self)
        task = asyncio.current_task()
        if task is None or task is not stage.caller or task in owner.state.tasks:
            raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_DEBT_TASK_REQUIRED")
        owner.state.tasks[task] = _ProtectionTask(weakref.ref(engine), weakref.ref(task))

    def leave(self, engine: ExecEngine) -> None:
        owner = _retiring_owned(self)
        task, _lease = _task(self, owner, engine)
        # Original Work retains its exact lease/capture separately through reap.
        del owner.state.tasks[task]

    def record(self, key: DispatchKey) -> DispatchRecord | None:
        body = dict(_snapshot(self).dispatches).get(key)
        return (
            None if body is None else DispatchRecord.from_body(loads_strict(body.encode("ascii")))
        )

    def order(self, key: DispatchKey) -> OrderRecord | None:
        body = dict(_snapshot(self).orders).get(key)
        return None if body is None else TypeAdapter(OrderRecord).validate_json(body, strict=True)

    def dispatch_state(self, key: DispatchKey) -> str | None:
        return dict(_snapshot(self).dispatch_states).get(key)

    def load_keys(self) -> tuple[DispatchKey, ...]:
        return tuple(key for key, _body in _snapshot(self).dispatches)

    def reserve(self, _record: DispatchRecord) -> None:
        raise InvalidCommit("PAPER_PROTECTION_ASYNC_TX1_REQUIRED")

    def claim_sent(self, _record: DispatchRecord) -> bool:
        raise InvalidCommit("PAPER_PROTECTION_ASYNC_TX2_REQUIRED")

    async def never_sent(self, _record: DispatchRecord, _observed_ns: int) -> Never:
        raise InvalidCommit("PAPER_PROTECTION_CANNOT_SETTLE_PRIMARY")

    async def observed(self, _record: DispatchRecord, _evidence: OrderEvidence) -> Never:
        raise InvalidCommit("PAPER_PROTECTION_CANNOT_OBSERVE_PRIMARY")

    def system_ledger(self) -> _SystemLedger:
        owner = _owned(self)
        if owner.state.ledger is None:
            owner.state.ledger = _SystemLedger(weakref.ref(self))
        return owner.state.ledger

    async def checkpoint_protection(self, desk: ProtectionDesk, trade_id: str) -> None:
        source, operation = _source_method(_owned(self), "checkpoint_protection_for")
        await operation(source, self, desk, trade_id)

    async def record_outcome(self) -> None:
        owner = _owned(self)
        stage = _source_stage(self)
        if stage.outcome is None:
            raise InvalidCommit("PAPER_PROTECTION_SOURCE_OUTCOME_REQUIRED")
        record = stage.outcome.record
        engine = _engine(self, owner)
        self.enter_system(engine)
        try:
            capture = _system_request(self, record, NativePaperSystemPhase.PROTECTION_OUTCOME, None)
            async with owner.repository.admission(RiskBook.PAPER):
                await owner.repository.commit_system_async(capture)
                if self.dispatch_state(record.key) != "OUTCOME":
                    raise InvalidCommit("PAPER_PROTECTION_ACTUAL_OUTCOME_FULL_REQUIRED")
        finally:
            self.leave(engine)

    async def reserve_async(self, record: DispatchRecord, *, deadline_ns: int) -> None:
        owner = _owned(self)
        engine = _engine(self, owner)
        task, lease = _task(self, owner, engine)
        if self.record(record.key) is not None:
            raise InvalidCommit("PAPER_PROTECTION_FRESH_TX1_REQUIRED")
        captured = _system_request(self, record, NativePaperSystemPhase.TX1, deadline_ns)
        async with owner.repository.admission(RiskBook.PAPER):
            if not await owner.repository.commit_system_async(captured):
                raise InvalidCommit("PAPER_PROTECTION_ACTUAL_TX1_FULL_REQUIRED")
            current_task, current_lease = _task(self, owner, engine)
            if (
                current_task is not task
                or current_lease is not lease
                or self.record(record.key) != record
                or self.dispatch_state(record.key) != "CREATED"
            ):
                raise InvalidCommit("PAPER_PROTECTION_ACTUAL_TX1_MACHINE_REQUIRED")
            owner.state.tasks[task] = replace(
                lease, entries=(*lease.entries, (record.key, canonical_bytes(record.body())))
            )

    async def claim_sent_async(self, record: DispatchRecord, *, deadline_ns: int) -> bool:
        owner = _owned(self)
        if self.record(record.key) != record:
            raise InvalidCommit("PAPER_PROTECTION_CANONICAL_TX1_REQUIRED")
        if self.dispatch_state(record.key) in {"SENT", "NOT_SENT", "OUTCOME"}:
            return False
        from trader.sys.service import paper_protection_source  # noqa: PLC0415 -- Same original Source stage; no Paper I/O spans the Core check.

        await paper_protection_source.recheck_management(_source_stage(self))
        captured = _system_request(self, record, NativePaperSystemPhase.TX2, deadline_ns)
        async with owner.repository.admission(RiskBook.PAPER):
            return await owner.repository.commit_system_async(captured)

    async def never_sent_async(self, key: DispatchKey) -> None:
        owner = _cleanup_owned(self)
        record = self.record(key)
        if record is None:
            raise InvalidCommit("PAPER_PROTECTION_ACTUAL_O2_RECORD_REQUIRED")
        if self.dispatch_state(key) == "NOT_SENT":
            return
        captured = _system_request(self, record, NativePaperSystemPhase.O2, None)
        async with owner.repository.admission(RiskBook.PAPER):
            if not await owner.repository.commit_system_async(captured):
                raise InvalidCommit("PAPER_PROTECTION_ACTUAL_O2_FULL_REQUIRED")


def _retiring_owned(actor: NativePaperProtectionRecords) -> _ProtectionOwner:
    return actor._owner


def _cleanup_owned(actor: NativePaperProtectionRecords) -> _ProtectionOwner:
    owner = actor._owner
    if owner.runtime.require_started_repository() is not owner.repository:
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_RUNTIME_CHANGED")
    owner.runtime.require_configuration_store()
    return owner


def _owned(actor: NativePaperProtectionRecords) -> _ProtectionOwner:
    return _cleanup_owned(actor)


def _engine(actor: NativePaperProtectionRecords, owner: _ProtectionOwner) -> ExecEngine:
    del actor
    engine = None if owner.state.engine is None else owner.state.engine()
    if engine is None:
        raise InvalidCommit("PAPER_PROTECTION_BOUND_ENGINE_REQUIRED")
    if engine._boot_id != owner.state.boot_id:
        raise InvalidCommit("PAPER_PROTECTION_ENGINE_BINDING_CHANGED")
    return engine


def _task(
    actor: NativePaperProtectionRecords, owner: _ProtectionOwner, engine: ExecEngine
) -> tuple[asyncio.Task[object], _ProtectionTask]:
    task = asyncio.current_task()
    lease = None if task is None else owner.state.tasks.get(task)
    if (
        task is None
        or type(lease) is not _ProtectionTask
        or _engine(actor, owner) is not engine
        or lease.task() is not task
        or lease.engine() is not engine
    ):
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_SYSTEM_TASK_REQUIRED")
    return task, lease


def _snapshot(actor: NativePaperProtectionRecords) -> NativePaperMachineSnapshot:
    return _cleanup_owned(actor).repository.machine_snapshot()


def _source_stage(
    actor: NativePaperProtectionRecords, *, cleanup: bool = False
) -> _ProtectionStage:
    source, operation = _source_method(_retiring_owned(actor), "protection_stage_for")
    return cast("_ProtectionStage", operation(source, actor, cleanup=cleanup))


def _source_method(owner: _ProtectionOwner, name: str) -> tuple[object, FunctionType]:
    source = owner.runtime._open_source
    if source is None:
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_SOURCE_METHOD_REQUIRED")
    return source, cast("FunctionType", getattr(type(source), name))


def _corrected_sample(repository: NativePaperRiskRepository) -> int | None:
    return RepositoryClock(repository).now_utc_ns()


def _system_request(  # noqa: C901, PLR0912, PLR0915 -- Original phase guards and exact closed V1/V2 origin wire stay together.
    actor: NativePaperProtectionRecords,
    record: DispatchRecord,
    phase: NativePaperSystemPhase,
    deadline_ns: int | None,
) -> _NativePaperSystemInput:
    cleanup = phase in {NativePaperSystemPhase.O2, NativePaperSystemPhase.PROTECTION_OUTCOME}
    owner = _cleanup_owned(actor) if cleanup else _owned(actor)
    engine = _engine(actor, owner)
    task, lease = _task(actor, owner, engine)
    stage = _source_stage(actor, cleanup=cleanup)
    if stage.request is None or stage.cover is None or task is not stage.caller:
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_PREPARED_REQUEST_REQUIRED")
    check_reducing_dispatch(record, stage.request, stage.origin)
    before, machine = owner.repository._capture_root(), _snapshot(actor)
    now = owner.clock.monotonic_ns()
    wait = owner.runtime._settings.get(EXEC_REPORT_WAIT_MS)
    if type(wait) is not int or wait <= 0 or owner.runtime._report_wait != wait:
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_REPORT_WAIT_REQUIRED")
    bound = now + wait * 1_000_000
    evidence = None
    if phase is NativePaperSystemPhase.TX1:
        if deadline_ns is None or record.tx2_boot_id != engine._boot_id:
            raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_TX1_HORIZON_REQUIRED")
        bound = min(bound, stage.deadline_ns, deadline_ns)
    elif phase is NativePaperSystemPhase.TX2:
        corrected = _corrected_sample(owner.repository)
        last_handoff, _last_sign = send_window(record, engine.bounds)
        if (
            deadline_ns is None
            or corrected is None
            or deadline_ns > last_handoff
            or dict(lease.entries).get(record.key) != canonical_bytes(record.body())
            or actor.record(record.key) != record
        ):
            raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_TX1_SEND_CUSTODY_REQUIRED")
        evidence = LocalEvidence(
            LocalAction.TX2_COMMITTED, now, corrected // 1_000_000, record.horizon_local_ns
        )
        bound = min(bound, stage.deadline_ns, deadline_ns)
    elif phase is NativePaperSystemPhase.O2:
        if deadline_ns is not None or actor.record(record.key) != record:
            raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_O2_BUDGET_REQUIRED")
        evidence = LocalEvidence(LocalAction.NOT_SENT, now)
    elif phase is NativePaperSystemPhase.PROTECTION_OUTCOME:
        if deadline_ns is not None or stage.outcome is None or stage.outcome.record != record:
            raise InvalidCommit("PAPER_PROTECTION_ACTUAL_OUTCOME_REQUIRED")
    else:
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_PHASE_REQUIRED")
    if (
        phase in (NativePaperSystemPhase.TX1, NativePaperSystemPhase.TX2)
        and record.key.purpose is DispatchPurpose.PROTECT_STOP
    ):
        if stage.origin.management_command is None:
            bound = min(
                bound,
                stage.origin.first_fill_mono_ns
                + stage.origin.facts.protection_deadline_mono_ns
                - stage.origin.facts.now_mono_ns,
            )
        elif stage.origin.replacement_deadline_mono_ns is None:
            raise InvalidCommit("PAPER_MANAGEMENT_ORIGINAL_REPLACEMENT_CAP_REQUIRED")
        else:
            bound = min(bound, stage.origin.replacement_deadline_mono_ns)
    if now >= bound:
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_HORIZON_EXPIRED")
    payload = {
        "format": "trader.native-paper-protection-origin.v1",
        "phase": phase.value,
        "primary_publication_id": stage.origin.publication_id,
        "event_ordinal": stage.origin.event_ordinal,
        "plan_json": stage.origin.plan_json,
        "boot_id": stage.origin.original_boot_id,
        "cover_json": cover_bytes(stage.cover).decode("ascii"),
        "request_json": canonical_bytes(stage.request.model_dump(mode="json")).decode("ascii"),
        "record_json": canonical_bytes(record.body()).decode("ascii"),
        "outcome_json": None if stage.outcome is None else stage.outcome.payload,
    }
    if stage.origin.management_command is not None:
        from trader_domain.management_command import ManagementCommand  # noqa: PLC0415 -- Single neutral command family.

        command_adapter: TypeAdapter[ManagementCommand] = TypeAdapter(ManagementCommand)

        check = stage.origin.management_risk_check
        if check is None:
            raise InvalidCommit("PAPER_MANAGEMENT_ACTUAL_RISK_RECEIPT_REQUIRED")
        payload.update(
            format="trader.native-paper-protection-origin.v2",
            management_command_json=canonical_bytes(
                loads_strict(command_adapter.dump_json(stage.origin.management_command))
            ).decode("ascii"),
            management_risk_check_json=check.to_json(),
            management_risk_prior_record_hash=stage.origin.management_risk_prior_record_hash,
            core_record_ref=stage.origin.core_record_ref,
            core_record_revision=stage.origin.core_record_revision,
            core_record_sha256=stage.origin.core_record_sha256,
            replacement_deadline_mono_ns=stage.origin.replacement_deadline_mono_ns,
        )
    origin_json = canonical_bytes(payload).decode("ascii")
    kind = native_paper_system_input_type()
    captured = kind(
        owner.repository,
        weakref.ref(actor),
        weakref.ref(engine),
        weakref.ref(task),
        lease,
        before,
        machine,
        record,
        phase,
        evidence,
        origin_json,
        stage.outcome if phase is NativePaperSystemPhase.PROTECTION_OUTCOME else None,
        bound,
    )
    owner.state.captures[captured] = ()
    return captured


def _system_capture_current(
    captured: _NativePaperSystemInput, *, caller: bool, current: bool
) -> None:
    if type(captured) is not native_paper_system_input_type():
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_CAPTURE_REQUIRED")
    if any(
        type(reference) is not weakref.ReferenceType
        for reference in (captured.actor, captured.engine, captured.task)
    ):
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_CAPTURE_REFERENCES_REQUIRED")
    actor, engine, task = captured.actor(), captured.engine(), captured.task()
    if type(actor) is not NativePaperProtectionRecords or engine is None or task is None:
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_CAPTURE_OWNERS_REQUIRED")
    owner = _cleanup_owned(actor) if current else _retiring_owned(actor)
    if (
        captured not in owner.state.captures
        or captured.repository is not owner.repository
        or (caller and asyncio.current_task() is not task)
    ):
        raise InvalidCommit("PAPER_PROTECTION_CAPTURE_RETIRED_OR_FOREIGN")
    if current and not caller:
        from trader.risk.native_paper import (  # noqa: PLC0415 -- Same defining original Work execution fence.
            _NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION,
            _require_native_paper_system_execution,
        )

        _require_native_paper_system_execution(
            _NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION, "_require_system_execution"
        )(captured)
    if current and (
        owner.state.tasks.get(task) is not captured.lease
        or not same_financial_root(owner.repository._capture_root(), captured.root)
        or _snapshot(actor) != captured.machine
        or owner.clock.monotonic_ns() >= captured.deadline_ns
    ):
        raise InvalidCommit("PAPER_PROTECTION_CURRENT_CAPTURE_CHANGED")


def _finish_system_capture(captured: _NativePaperSystemInput) -> None:
    actor = captured.actor()
    if type(actor) is not NativePaperProtectionRecords:
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_FINISH_ACTOR_REQUIRED")
    owner = _retiring_owned(actor)
    if captured in owner.state.finished:
        return
    _system_capture_current(captured, caller=False, current=False)
    del owner.state.captures[captured]
    owner.state.finished.add(captured)


def _system_outcome_json(captured: _NativePaperSystemInput) -> str:
    _system_capture_current(captured, caller=False, current=True)
    actor = captured.actor()
    if type(actor) is not NativePaperProtectionRecords:
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_OUTCOME_ACTOR_REQUIRED")
    source, operation = _source_method(_cleanup_owned(actor), "protection_outcome_payload")
    return cast("str", operation(source, actor, captured.outcome, deadline_ns=captured.deadline_ns))


@dataclass(frozen=True, slots=True)
class _SystemLedger:
    actor: weakref.ReferenceType[NativePaperProtectionRecords]

    def reserve(self, _record: DispatchRecord) -> Never:
        raise InvalidCommit("PAPER_PROTECTION_ASYNC_TX1_REQUIRED")

    def never_sent(self, _key: DispatchKey) -> Never:
        raise InvalidCommit("PAPER_PROTECTION_ASYNC_O2_REQUIRED")

    async def reserve_async(self, record: DispatchRecord, *, deadline_ns: int) -> None:
        await _ledger_actor(self).reserve_async(record, deadline_ns=deadline_ns)

    async def claim_sent_async(self, record: DispatchRecord, *, deadline_ns: int) -> bool:
        return await _ledger_actor(self).claim_sent_async(record, deadline_ns=deadline_ns)

    async def never_sent_async(self, key: DispatchKey) -> None:
        await _ledger_actor(self).never_sent_async(key)


def _ledger_actor(ledger: _SystemLedger) -> NativePaperProtectionRecords:
    actor = ledger.actor()
    if actor is None:
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_SYSTEM_LEDGER_REQUIRED")
    return actor


# Plain registration supplies the actual SYSTEM Work callbacks.
_NATIVE_PAPER_PROTECTION_ISSUER = complete_protection_actor()
