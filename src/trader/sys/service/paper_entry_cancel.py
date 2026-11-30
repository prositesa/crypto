"""Cancel a real zero-fill PAPER entry when its actual market gate closes.

This uses the original primary actor, SYSTEM journal, economic FULL and terminal
QUERY/effect completion. No filled protection origin or new entry approval is
created, and a possibly sent cancel is never resent.
"""

from __future__ import annotations

# ruff: noqa: SLF001 -- Existing same-package native actor and physical operation ABI.
import asyncio
import weakref
from contextlib import AsyncExitStack
from dataclasses import dataclass
from hashlib import sha256
from typing import TYPE_CHECKING, cast

from pydantic import TypeAdapter

from trader.execution.dispatch import _bind, _write, send_window
from trader.risk.commit_admission import same_financial_root
from trader.risk.memory_store import InvalidCommit
from trader.risk.native_paper import (
    NativePaperSystemPhase,
    _NativePaperSystemInput,
    native_cancel_data,
)
from trader.risk.paper_prepared import _runtime_capture
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_machine import LocalAction, LocalEvidence, OrderRecord, OrderState
from trader_domain.guard_wire import GateOrigin
from trader_domain.outcomes import ClassifiedWriteOutcome
from trader_domain.paper_ports import encode_transition
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import CancelRequest, OrderStore, VenueOrder
from trader_domain.venue_write_binding import WriteOperation

if TYPE_CHECKING:
    from trader.adapters.paper.venue import PaperVenue
    from trader.marketdata.session import MarketHub
    from trader.sys.service.paper_financial_source import (
        NativePaperFinancialSource,
        _EconomicOperation,
    )
    from trader.sys.service.paper_order_records import NativePaperOrderRecords, _ActorOwner
    from trader_domain.exec_journal import DispatchRecord
    from trader_domain.paper_ports import PaperTransition
    from trader_domain.venue_ports import DispatchToken


@dataclass(slots=True)
class EntryCancelStage:
    actor: NativePaperOrderRecords
    source: NativePaperFinancialSource
    task: asyncio.Task[object]
    primary: DispatchRecord
    initial: OrderRecord
    request: CancelRequest
    deadline_ns: int
    operation: _EconomicOperation | None = None
    outcome_data: tuple[str, str, int, str] | None = None
    revoked: bool = False


@dataclass(slots=True)
class MakerCancelStage(EntryCancelStage):
    maker_plan_json: str = ""
    reason: str = "TTL"


def _order_json(order: OrderRecord | None) -> str:
    if order is None:
        raise InvalidCommit("PAPER_ENTRY_CANCEL_ACTUAL_ORDER_REQUIRED")
    return canonical_bytes(loads_strict(TypeAdapter(OrderRecord).dump_json(order))).decode("ascii")


def _owner(actor: NativePaperOrderRecords) -> _ActorOwner:
    from trader.sys.service import paper_order_records as records  # noqa: PLC0415 -- The actor imports this stage type during its own definition.

    return records._cleanup_owned(actor)


def stage_current(
    actor: NativePaperOrderRecords,
    task: asyncio.Task[object],
    *,
    terminal: bool = False,
) -> EntryCancelStage:
    owner = _owner(actor)
    stage = owner.state.entry_cancels.get(task)
    current = None if stage is None else actor.order(stage.primary.key)
    if (
        stage is None
        or stage.actor is not actor
        or stage.task is not task
        or stage.revoked
        or owner.clock.monotonic_ns() >= stage.deadline_ns
        or actor.record(stage.primary.key) != stage.primary
        or current is None
        or (
            current.scope,
            current.key,
            current.family,
            current.client_id,
            current.order_id,
            current.quantity,
            current.cumulative_quantity,
        )
        != (
            stage.initial.scope,
            stage.initial.key,
            stage.initial.family,
            stage.initial.client_id,
            stage.initial.order_id,
            stage.initial.quantity,
            stage.initial.cumulative_quantity,
        )
        or current.state
        not in (
            {OrderState.ACKED, OrderState.PARTIALLY_FILLED, OrderState.CANCELED}
            if terminal and isinstance(stage, MakerCancelStage)
            else {OrderState.ACKED, OrderState.PARTIALLY_FILLED}
            if isinstance(stage, MakerCancelStage)
            else {OrderState.ACKED, OrderState.CANCELED}
            if terminal
            else {OrderState.ACKED}
        )
    ):
        raise InvalidCommit("PAPER_ENTRY_CANCEL_ORIGINAL_ZERO_FILL_TARGET_CHANGED")
    return stage


async def cancel_closed_entries(
    actor: NativePaperOrderRecords,
    source: NativePaperFinancialSource,
    hub: MarketHub,
    *,
    deadline_ns: int,
) -> None:
    from trader.sys.service import paper_financial_source as financial  # noqa: PLC0415 -- The completed Source invokes this existing native producer.

    owner = _owner(actor)
    task = asyncio.current_task()
    if task is None or owner.runtime._open_source is not source:
        raise InvalidCommit("PAPER_ENTRY_CANCEL_ORIGINAL_SOURCE_TASK_REQUIRED")
    origin, binding = financial._economic_bound(source)
    economic = binding.economic
    if economic is None or economic.records is not actor:
        raise InvalidCommit("PAPER_ENTRY_CANCEL_ORIGINAL_PRIMARY_ACTOR_REQUIRED")
    for key, body in tuple(owner.repository.machine_snapshot().orders):
        if key.purpose is not DispatchPurpose.PRIMARY:
            continue
        order = TypeAdapter(OrderRecord).validate_json(body, strict=True)
        if (
            order.state is not OrderState.ACKED
            or order.cumulative_quantity != 0
            or order.order_id is None
            or hub.view.verdict(order.key.symbol).gate_open
        ):
            continue
        primary = actor.record(key)
        if primary is None or primary.scope.book is not RiskBook.PAPER:
            raise InvalidCommit("PAPER_ENTRY_CANCEL_ORIGINAL_PRIMARY_REQUIRED")
        cancel_key = DispatchKey(key.intent_id, DispatchPurpose.CANCEL_ENTRY, 0, 0)
        if actor.dispatch_state(cancel_key) is not None:
            continue  # CREATED/SENT/OUTCOME is never permission to resend an uncertain cancel.
        if origin.clock.monotonic_ns() >= deadline_ns:
            raise TimeoutError("PAPER_ENTRY_CANCEL_DEADLINE_EXPIRED")
        request = CancelRequest(
            scope=primary.scope,
            key=primary.instrument,
            dispatch_key=cancel_key,
            client_id=order.client_id,
            venue_order_id=None,
            store=OrderStore.ORDER,
        )
        if task in owner.state.entry_cancels:
            raise InvalidCommit("PAPER_ENTRY_CANCEL_PREVIOUS_PHYSICAL_DEBT")
        stage = EntryCancelStage(actor, source, task, primary, order, request, deadline_ns)
        owner.state.entry_cancels[task] = stage
        await _cancel_one(stage)


async def _cancel_one(stage: EntryCancelStage) -> None:
    from trader.sys.service import paper_financial_source as financial  # noqa: PLC0415 -- Original Source owns the ordinary unavailable outcome.
    from trader.sys.service import paper_order_records as records  # noqa: PLC0415 -- Reuse original actor after composition.

    actor, task = stage.actor, stage.task
    owner = _owner(actor)
    engine = records._engine(actor, owner)
    request, primary, deadline_ns = stage.request, stage.primary, stage.deadline_ns
    cancel_key = request.dispatch_key
    try:
        report = await engine.submit_system(
            request,
            family=primary.family,
            envelope=None,
            origin=GateOrigin.SYSTEM,
            trade_id=None,
            safety_exit=True,
            deadline_ns=deadline_ns,
        )
        operation = stage.operation
        if operation is None:
            code = None if report.code is None else report.code.value
            outcome = None if report.result is None else report.result.outcome
            guard = outcome.guard_code if isinstance(outcome, ClassifiedWriteOutcome) else None
            raise financial.NativePaperFinancialUnavailableError(
                f"PAPER_ENTRY_CANCEL_ECONOMIC_HANDOFF_NOT_REACHED/{report.status.value}/{code}/"
                f"{None if outcome is None else outcome.outcome_class.value}/"
                f"{None if outcome is None else outcome.rule}/{guard}"
            )
        if operation.phase.physical is not None:
            actor.enter_entry_cancel_outcome(engine)
            try:
                record = actor.record(cancel_key)
                if record is None:
                    raise InvalidCommit("PAPER_ENTRY_CANCEL_ACTUAL_RECORD_REQUIRED")
                captured = capture(actor, record, NativePaperSystemPhase.PROTECTION_OUTCOME, None)
                async with owner.repository.admission(RiskBook.PAPER):
                    await owner.repository.commit_system_async(captured)
            finally:
                actor.leave(engine)
    finally:
        operation = stage.operation
        if operation is not None and operation.phase.task is not None:
            from trader.sys.service.paper_protection import _join_market_retirement  # noqa: PLC0415 -- Reuse original physical loan-return behavior, not a new deadline.

            await _join_market_retirement(cast("asyncio.Task[None]", operation.phase.task))
        if _pending_system_work(stage):
            stage.revoked = True  # Retain only a real native Work's outstanding lifetime.
        else:
            owner.state.entry_cancels.pop(task, None)


async def cancel_maker_child(
    actor: NativePaperOrderRecords,
    source: NativePaperFinancialSource,
    primary: DispatchRecord,
    *,
    deadline_ns: int,
) -> None:
    """Cancel one actual protected maker child through the original SYSTEM owner."""
    from trader.risk.paper_maker_cancel import maker_cancel_due, original_plan  # noqa: PLC0415 -- Original native custody or late module cycle.
    from trader_domain.venue_models import OrderRequest, Tif  # noqa: PLC0415 -- Original native custody or late module cycle.

    owner = _owner(actor)
    actual, text = await source.read_primary_origin(actor, primary.key, deadline_ns=deadline_ns)
    plan = original_plan(text)
    planned = TypeAdapter(OrderRequest).validate_json(plan["request_json"], strict=True)
    initial = actor.order(primary.key)
    if (
        actual != primary
        or primary.scope.book is not RiskBook.PAPER
        or planned.tif is not Tif.GTX
        or initial is None
        or initial.state not in {OrderState.ACKED, OrderState.PARTIALLY_FILLED}
        or initial.order_id is None
        or initial.cumulative_quantity >= initial.quantity
    ):
        raise InvalidCommit("PAPER_MAKER_CANCEL_ACTUAL_WORKING_CHILD_REQUIRED")
    debts = await source.primary_effect_debts(actor, deadline_ns=deadline_ns)
    if any(debt.dispatch_key == primary.key for debt in debts):
        raise InvalidCommit("PAPER_MAKER_PARTIAL_PROTECTION_MUST_COMPLETE_BEFORE_CANCEL")
    cancel_key = DispatchKey(
        primary.key.intent_id, DispatchPurpose.CANCEL_ENTRY, 0, primary.key.slice
    )
    if actor.dispatch_state(cancel_key) is not None:
        raise InvalidCommit("PAPER_MAKER_CANCEL_ALREADY_COMMITTED_NEEDS_RECONCILIATION")
    request = CancelRequest(
        scope=primary.scope,
        key=primary.instrument,
        dispatch_key=cancel_key,
        client_id=primary.client_id,
        venue_order_id=None,
        store=OrderStore.ORDER,
    )
    due = maker_cancel_due(text, primary)
    reason = "TTL" if owner.clock.monotonic_ns() >= due else "STOP"

    async def run() -> None:
        task = asyncio.current_task()
        if task is None:
            raise InvalidCommit("PAPER_MAKER_CANCEL_ORIGINAL_TASK_REQUIRED")
        stage = MakerCancelStage(
            actor,
            source,
            task,
            primary,
            initial,
            request,
            deadline_ns,
            maker_plan_json=text,
            reason=reason,
        )
        owner.state.entry_cancels[task] = stage
        await _cancel_one(stage)

    child = asyncio.create_task(run())
    try:
        await asyncio.shield(child)
    except BaseException as original:
        # Observer cancellation never abandons a possibly committed cancel or
        # its terminal QUERY/physical retirement. Keep the original failure.
        try:
            await asyncio.shield(child)
        except BaseException as cleanup:
            if cleanup is not original:
                raise original from cleanup
        raise


def capture(
    actor: NativePaperOrderRecords,
    record: DispatchRecord,
    phase: NativePaperSystemPhase,
    deadline_ns: int | None,
) -> _NativePaperSystemInput:
    from trader.sys.service import paper_order_records as records  # noqa: PLC0415 -- Original completed actor ABI.

    owner = _owner(actor)
    engine = records._engine(actor, owner)
    task, lease = records._task(actor, owner, engine)
    stage = stage_current(actor, task, terminal=phase is NativePaperSystemPhase.PROTECTION_OUTCOME)
    now = owner.clock.monotonic_ns()
    bound = stage.deadline_ns
    evidence = None
    if not lease.system or record.key != stage.request.dispatch_key:
        raise InvalidCommit("PAPER_ENTRY_CANCEL_ORIGINAL_SYSTEM_TASK_REQUIRED")
    if phase is NativePaperSystemPhase.TX1:
        if deadline_ns is None or actor.record(record.key) is not None:
            raise InvalidCommit("PAPER_ENTRY_CANCEL_FRESH_TX1_REQUIRED")
        bound = min(bound, deadline_ns)
    elif phase is NativePaperSystemPhase.TX2:
        corrected = records._corrected_sample(owner.repository)
        last_handoff, _sign = send_window(record, engine.bounds)
        if (
            deadline_ns is None
            or corrected is None
            or deadline_ns > last_handoff
            or actor.record(record.key) != record
            or dict(lease.entries).get(record.key) != canonical_bytes(record.body())
        ):
            raise InvalidCommit("PAPER_ENTRY_CANCEL_ORIGINAL_TX1_SEND_REQUIRED")
        bound = min(bound, deadline_ns)
        evidence = LocalEvidence(
            LocalAction.TX2_COMMITTED, now, corrected // 1_000_000, record.horizon_local_ns
        )
    elif phase is NativePaperSystemPhase.O2:
        if deadline_ns is not None or actor.record(record.key) != record:
            raise InvalidCommit("PAPER_ENTRY_CANCEL_ORIGINAL_O2_REQUIRED")
        evidence = LocalEvidence(LocalAction.NOT_SENT, now)
    elif phase is not NativePaperSystemPhase.PROTECTION_OUTCOME or deadline_ns is not None:
        raise InvalidCommit("PAPER_ENTRY_CANCEL_CLOSED_PHASE_REQUIRED")
    current = actor.order(stage.primary.key)
    document = {
        "format": "trader.native-paper-maker-cancel-origin.v1"
        if isinstance(stage, MakerCancelStage)
        else "trader.native-paper-entry-cancel-origin.v1",
        "phase": phase.value,
        "primary_json": canonical_bytes(stage.primary.body()).decode("ascii"),
        "initial_order_json": _order_json(stage.initial),
        "current_order_json": _order_json(current),
        "request_json": canonical_bytes(stage.request.model_dump(mode="json")).decode("ascii"),
        "record_json": canonical_bytes(record.body()).decode("ascii"),
        "outcome_json": _outcome(stage)
        if phase is NativePaperSystemPhase.PROTECTION_OUTCOME
        else None,
    }
    if isinstance(stage, MakerCancelStage):
        document.update(maker_plan_json=stage.maker_plan_json, reason=stage.reason)
    origin = canonical_bytes(document).decode("ascii")
    native_cancel_data(origin)
    return _NativePaperSystemInput(
        owner.repository,
        weakref.ref(actor),
        weakref.ref(engine),
        weakref.ref(task),
        lease,
        owner.repository._capture_root(),
        owner.repository.machine_snapshot(),
        record,
        phase,
        evidence,
        origin,
        stage.operation if phase is NativePaperSystemPhase.PROTECTION_OUTCOME else None,
        bound,
    )


def capture_current(captured: _NativePaperSystemInput, *, caller: bool, current: bool) -> None:
    actor, task, engine = captured.actor(), captured.task(), captured.engine()
    if actor is None or task is None or engine is None:
        raise InvalidCommit("PAPER_ENTRY_CANCEL_ORIGINAL_CAPTURE_OWNER_REQUIRED")
    actual = cast("NativePaperOrderRecords", actor)
    owner = _owner(actual)
    stage = owner.state.entry_cancels.get(task)
    if (
        stage is None
        or stage.actor is not actual
        or stage.task is not task
        or owner.repository is not captured.repository
        or (caller and asyncio.current_task() is not task)
    ):
        raise InvalidCommit("PAPER_ENTRY_CANCEL_CAPTURE_RETIRED_OR_FOREIGN")
    if current:
        stage_current(
            actual, task, terminal=captured.phase is NativePaperSystemPhase.PROTECTION_OUTCOME
        )
        if (
            owner.state.tasks.get(task) is not captured.lease
            or not same_financial_root(owner.repository._capture_root(), captured.root)
            or owner.repository.machine_snapshot() != captured.machine
            or owner.clock.monotonic_ns() >= captured.deadline_ns
        ):
            raise InvalidCommit("PAPER_ENTRY_CANCEL_CURRENT_CAPTURE_CHANGED")


def _pending_system_work(
    stage: EntryCancelStage, *, retiring: _NativePaperSystemInput | None = None
) -> bool:
    """Actual native Work custody only; a request DTO never counts as pending work."""
    for work in stage.actor._owner.repository._works:
        captured = work._capture.system
        if (
            isinstance(captured, _NativePaperSystemInput)
            and captured is not retiring
            and captured.actor() is stage.actor
            and captured.task() is stage.task
            and captured.record.key.purpose is DispatchPurpose.CANCEL_ENTRY
        ):
            return True
    return False


def finish_capture(captured: _NativePaperSystemInput) -> None:
    """Cleanup after the original native physical retirement; grants no completion.

    The native publisher/backend already reaped and retired this Work before
    invoking the actor's finish callback. Its actual repository Work row remains
    until the caller returns. No DTO issuance or idempotence registry is needed.
    """
    actor, task = captured.actor(), captured.task()
    if actor is None or task is None:
        return
    owner = cast("NativePaperOrderRecords", actor)._owner
    stage = owner.state.entry_cancels.get(task)
    if stage is not None and stage.revoked and not _pending_system_work(stage, retiring=captured):
        owner.state.entry_cancels.pop(task, None)


def retain_outcome(operation: _EconomicOperation) -> None:
    """Copy actual immutable FULL facts before original physical retirement."""
    from trader.store.repos.paper import PaperRepository, _NativeEconomicCommit  # noqa: PLC0415 -- Same physical commit verifier used by the existing reducing producer.
    from trader.store.repos.paper_risk import PaperRiskPublication  # noqa: PLC0415 -- Actual original verified publication DATA.

    stage = operation.entry_cancel
    paper = operation.binding.owners.binding.paper()
    if stage is None or stage.operation is not operation or paper is None:
        raise InvalidCommit("PAPER_ENTRY_CANCEL_ORIGINAL_OUTCOME_OPERATION_REQUIRED")
    physical = operation.phase.physical
    PaperRepository.verify_economic_commit(paper, physical)
    if not isinstance(physical, _NativeEconomicCommit):
        raise InvalidCommit("PAPER_ENTRY_CANCEL_ACTUAL_RECEIPT_REQUIRED")
    publication = physical.publication
    if not isinstance(publication, PaperRiskPublication):
        raise InvalidCommit("PAPER_ENTRY_CANCEL_ACTUAL_PUBLICATION_REQUIRED")
    saved = physical.full.saved
    check_core_data(operation, saved.transition)
    stage.outcome_data = (
        publication.event_id,
        saved.event_id,
        saved.sequence,
        sha256(encode_transition(saved.transition)).hexdigest(),
    )


def _outcome(stage: EntryCancelStage) -> str:
    from trader.sys.service import paper_financial_source as financial  # noqa: PLC0415 -- Actual retained Task result, including a failed terminal QUERY.

    operation = stage.operation
    if operation is None or not operation.phase.reaped or not operation.phase.installed:
        raise InvalidCommit("PAPER_ENTRY_CANCEL_ACTUAL_REAPED_FULL_REQUIRED")
    retained = operation.phase.task
    if retained is None or not retained.done() or retained.cancelled():
        raise InvalidCommit("PAPER_ENTRY_CANCEL_PHYSICAL_RESULT_STILL_OWED")
    completed = retained.result()
    if not isinstance(completed, financial._EconomicOutcome):
        raise InvalidCommit("PAPER_ENTRY_CANCEL_ORIGINAL_WORK_RESULT_REQUIRED")
    if completed.error is not None:
        raise completed.error
    facts = stage.outcome_data
    if facts is None:
        raise InvalidCommit("PAPER_ENTRY_CANCEL_ORIGINAL_VERIFIED_FULL_FACTS_REQUIRED")
    order = stage.actor.order(stage.primary.key)
    if (
        order is None
        or order.state is not OrderState.CANCELED
        or order.cumulative_quantity
        != (stage.initial.cumulative_quantity if isinstance(stage, MakerCancelStage) else 0)
    ):
        raise InvalidCommit("PAPER_ENTRY_CANCEL_REAL_TERMINAL_QUERY_STILL_OWED")
    # These are historical DATA copied while the original receipt was live.
    # Its registry lifetime is not extended or queried after native retirement.
    return canonical_bytes(
        {
            "publication_id": facts[0],
            "saved_event_id": facts[1],
            "saved_sequence": facts[2],
            "transition_sha256": facts[3],
            "primary_order_json": _order_json(order),
        }
    ).decode("ascii")


def require_outcome_entry(actor: NativePaperOrderRecords, task: asyncio.Task[object]) -> None:
    stage = stage_current(actor, task, terminal=True)
    _outcome(stage)
    if actor.dispatch_state(stage.request.dispatch_key) != "SENT":
        raise InvalidCommit("PAPER_ENTRY_CANCEL_ORIGINAL_SENT_OUTCOME_REQUIRED")


def outcome_json(captured: _NativePaperSystemInput) -> str:
    capture_current(captured, caller=False, current=True)
    actor, task = captured.actor(), captured.task()
    if actor is None or task is None:
        raise InvalidCommit("PAPER_ENTRY_CANCEL_OUTCOME_OWNER_REQUIRED")
    stage = _owner(cast("NativePaperOrderRecords", actor)).state.entry_cancels[task]
    if captured.outcome is not stage.operation:
        raise InvalidCommit("PAPER_ENTRY_CANCEL_ORIGINAL_OUTCOME_REQUIRED")
    return _outcome(stage)


def in_stage(source: NativePaperFinancialSource, token: DispatchToken, request: object) -> bool:
    from trader.sys.service import paper_financial_source as financial  # noqa: PLC0415 -- Original completed native Source ABI.

    if (
        not isinstance(request, CancelRequest)
        or token.key.purpose is not DispatchPurpose.CANCEL_ENTRY
    ):
        return False
    _origin, binding = financial._economic_bound(source)
    economic, task = binding.economic, asyncio.current_task()
    if economic is None or task is None:
        return False
    actor = cast("NativePaperOrderRecords", economic.records)
    stage = _owner(actor).state.entry_cancels.get(task)
    return stage is not None and stage.source is source and stage.request == request


def in_operation(
    source: NativePaperFinancialSource,
    venue: PaperVenue,
    token: DispatchToken,
    request: object,
    deadline_ns: int,
) -> bool:
    from trader.sys.service import paper_financial_source as financial  # noqa: PLC0415 -- Original completed native Source ABI.

    _origin, binding = financial._economic_bound(source)
    economic, task = binding.economic, asyncio.current_task()
    operation = None if economic is None or task is None else economic.operations.get(task)
    if (
        operation is None
        or not isinstance(operation, financial._EconomicOperation)
        or operation.entry_cancel is None
    ):
        return False
    check_operation(operation)
    if (
        operation.binding.venue is not venue
        or operation.token is not token
        or operation.request != request
        or deadline_ns > operation.deadline_ns
    ):
        raise InvalidCommit("PAPER_ENTRY_CANCEL_ORIGINAL_OPERATION_CHANGED")
    return True


def check_operation(operation: _EconomicOperation) -> None:
    stage = operation.entry_cancel
    if stage is None or stage.operation is not operation:
        raise InvalidCommit("PAPER_ENTRY_CANCEL_ORIGINAL_OPERATION_REQUIRED")
    stage_current(stage.actor, operation.caller, terminal=operation.phase.physical is not None)
    if operation.request != stage.request or operation.deadline_ns > stage.deadline_ns:
        raise InvalidCommit("PAPER_ENTRY_CANCEL_ORIGINAL_REQUEST_DEADLINE_CHANGED")


def check_core_data(operation: _EconomicOperation, transition: PaperTransition) -> None:
    stage = operation.entry_cancel
    if stage is None or transition.reply_kind != "ORDER":
        raise InvalidCommit("PAPER_ENTRY_CANCEL_ORIGINAL_TRANSITION_REQUIRED")
    actual = VenueOrder.model_validate_json(transition.reply_json, strict=True)
    if (
        actual.client_id != stage.initial.client_id
        or actual.order_id != stage.initial.order_id
        or actual.scope != stage.initial.scope
        or actual.key != stage.initial.key
        or actual.executed_quantity
        != (stage.initial.cumulative_quantity if isinstance(stage, MakerCancelStage) else 0)
        or actual.status.value != "CANCELED"
    ):
        raise InvalidCommit("PAPER_ENTRY_CANCEL_ACTUAL_CANCELED_TARGET_REQUIRED")


async def submit_economic(
    source: NativePaperFinancialSource,
    venue: PaperVenue,
    token: DispatchToken,
    request: object,
    *,
    deadline_ns: int,
) -> object:
    from trader.sys.service import paper_financial_source as financial  # noqa: PLC0415 -- Reuse original retained economic worker and physical publisher.
    from trader.sys.service import paper_order_records as records  # noqa: PLC0415 -- Reuse original SYSTEM Task and TX1/TX2 custody.
    from trader.sys.service.paper_protection_source import (  # noqa: PLC0415 -- These existing helpers only retain/observe the original economic worker.
        _observe_protection_operation,
        _retain_protection_operation,
    )

    origin, binding = financial._economic_bound(source)
    economic = binding.economic
    if (
        economic is None
        or economic.venue is not venue
        or economic.operations
        or economic.issued
        or economic.failures
    ):
        raise InvalidCommit("PAPER_ENTRY_CANCEL_ORIGINAL_IDLE_ECONOMIC_OWNER_REQUIRED")
    actor = cast("NativePaperOrderRecords", economic.records)
    owner = _owner(actor)
    engine = records._engine(actor, owner)
    caller, lease = records._task(actor, owner, engine)
    stage = stage_current(actor, caller)
    record = actor.record(token.key)
    if (
        not lease.system
        or lease.recovery
        or request != stage.request
        or record is None
        or actor.dispatch_state(token.key) != "SENT"
        or dict(lease.entries).get(token.key) != canonical_bytes(record.body())
    ):
        raise InvalidCommit("PAPER_ENTRY_CANCEL_ACTUAL_TX2_HANDOFF_REQUIRED")
    verb = WriteOperation.ORDER_CANCEL
    if (
        _bind(
            verb,
            engine._row(verb, record.scope.segment),
            stage.request,
            record,
            venue,
            engine._boot_id,
        )
        != request
    ):
        raise InvalidCommit("PAPER_ENTRY_CANCEL_CANONICAL_TARGET_CHANGED")
    _handoff, sign = send_window(record, engine.bounds)
    deadline = min(deadline_ns, sign, stage.deadline_ns)
    read_deadline = min(deadline, origin.clock.monotonic_ns() + origin.read_wait_ns)
    resources, transferred = AsyncExitStack(), False
    try:
        await resources.enter_async_context(owner.repository.admission(RiskBook.PAPER))
        stage_current(actor, caller)
        snapshot = owner.repository.read(RiskBook.PAPER)
        if snapshot is None:
            raise InvalidCommit("PAPER_ENTRY_CANCEL_CURRENT_FINANCIAL_ROOT_REQUIRED")
        read_source = await owner.repository.capture_source_async(
            snapshot.stamp, deadline_ns=read_deadline
        )
        _runtime, _metadata, _storage, _clock, _wait, _pins, _publisher, configured = (
            _runtime_capture(owner.repository)
        )
        before = owner.repository._capture_root()
        machine = owner.repository.machine_snapshot()
        known = financial._economic_known(before, stage.primary)
        if actor.record(record.key) != record or actor.dispatch_state(record.key) != "SENT":
            raise InvalidCommit("PAPER_ENTRY_CANCEL_TX2_CHANGED_DURING_READ")
        for key in origin.keys:
            await origin.funding.refresh(
                key, deadline_ns=read_deadline, max_age_ns=origin.max_age_ns
            )
        await resources.enter_async_context(venue._lock)
        stage_current(actor, caller)
        phase = financial._EconomicPhase(resources=resources)
        operation = financial._EconomicOperation(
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
            stage.request,
            canonical_bytes(stage.request.model_dump(mode="json")),
            token,
            known,
            "",
            read_source,
            deadline,
            phase,
            entry_cancel=stage,
        )
        stage.operation = operation
        retained = _retain_protection_operation(source, operation, binding)
        transferred = True
        return await _observe_protection_operation(operation, retained)
    finally:
        if not transferred:
            await resources.aclose()


async def dispatch_economic(operation: _EconomicOperation) -> object:
    check_operation(operation)
    stage = operation.entry_cancel
    if stage is None:
        raise InvalidCommit("PAPER_ENTRY_CANCEL_ORIGINAL_STAGE_REQUIRED")
    return await _write(
        operation.binding.venue,
        WriteOperation.ORDER_CANCEL,
        cast("DispatchToken", operation.token),
        stage.request,
        operation.deadline_ns,
    )
