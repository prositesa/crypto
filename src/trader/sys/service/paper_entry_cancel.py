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
    native_entry_cancel_data,
)
from trader.risk.paper_prepared import _runtime_capture
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_machine import LocalAction, LocalEvidence, OrderRecord, OrderState
from trader_domain.exec_plan import PlanFacts as EntryPlanFacts
from trader_domain.exec_plan import entry_expiry_mono_ns, plan_entry_cancel
from trader_domain.guard_wire import GateOrigin
from trader_domain.outcomes import ClassifiedWriteOutcome
from trader_domain.paper_ports import encode_transition
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import CancelRequest, OrderStore, VenueOrder
from trader_domain.venue_models import Tif as EntryTif
from trader_domain.venue_write_binding import WriteOperation

if TYPE_CHECKING:
    from trader.adapters.paper.venue import PaperVenue
    from trader.execution.engine import ExecEngine
    from trader.execution.system import SystemReport
    from trader.marketdata.session import MarketHub
    from trader.sys.service.brain_account_context import ContextIdentity
    from trader.sys.service.paper_financial_source import (
        NativePaperFinancialSource,
        _EconomicOperation,
    )
    from trader.sys.service.paper_order_records import (
        NativePaperOrderRecords,
        _ActorOwner,
        _ActorTask,
    )
    from trader.sys.service.paper_plans import NativePaperPlans
    from trader_domain.exec_journal import DispatchRecord
    from trader_domain.paper_ports import PaperSaved, PaperTransition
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
    outcome_deadline_ns: int | None = None
    previous: DispatchRecord | None = None
    revoked: bool = False
    expiry: tuple[str, EntryPlanFacts, ContextIdentity, int] | None = None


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
        or (
            owner.clock.monotonic_ns() >= stage.deadline_ns
            and not (
                terminal
                and stage.operation is not None
                and stage.operation.phase.physical is not None
            )
        )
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
            (
                {OrderState.ACKED, OrderState.PARTIALLY_FILLED, OrderState.CANCELED}
                if terminal
                else {OrderState.ACKED, OrderState.PARTIALLY_FILLED}
            )
            if stage.expiry is not None
            else ({OrderState.ACKED, OrderState.CANCELED} if terminal else {OrderState.ACKED})
        )
    ):
        raise InvalidCommit("PAPER_ENTRY_CANCEL_ORIGINAL_ZERO_FILL_TARGET_CHANGED")
    return stage


async def _stored_cancel_handoff(
    actor: NativePaperOrderRecords,
    primary: DispatchRecord,
    source: NativePaperFinancialSource,
    *,
    deadline_ns: int,
    key: DispatchKey | None = None,
) -> tuple[int, str, str] | None:
    """Original durable handoff/domain, not reconstructed from current settings."""
    key = key or DispatchKey(primary.key.intent_id, DispatchPurpose.CANCEL_ENTRY, 0, 0)
    existing = actor.record(key)
    state = actor.dispatch_state(key)
    if existing is None:
        if state is not None:
            raise InvalidCommit("PAPER_ENTRY_CANCEL_DURABLE_RECORD_REQUIRED")
        return None
    if (
        existing.key != key
        or existing.scope != primary.scope
        or existing.instrument != primary.instrument
        or existing.family != primary.family
        or existing.origin is not GateOrigin.SYSTEM
    ):
        raise InvalidCommit("PAPER_ENTRY_CANCEL_DURABLE_OWNER_CHANGED")
    record, origin = await source.read_entry_cancel_origin(
        actor, key, _owner(actor).repository.machine_snapshot(), deadline_ns=deadline_ns
    )
    data, original_primary, _initial, _current, _request, original_record = (
        native_entry_cancel_data(origin)
    )
    if record != existing or original_record != existing or original_primary != primary:
        raise InvalidCommit("PAPER_ENTRY_CANCEL_ORIGINAL_TX1_CHANGED")
    cap = data.get("cancel_handoff_mono_ns")
    if cap is None:
        return None  # Legacy original timing is UNKNOWN, never current now+timeout.
    boot, namespace = data["expiry_boot_id"], data["expiry_time_namespace"]
    if type(cap) is not int or type(boot) is not str or type(namespace) is not str:
        raise InvalidCommit("PAPER_ENTRY_CANCEL_ORIGINAL_HORIZON_REQUIRED")
    return cap, boot, namespace


def _new_cancel_handoff_cap(actor: NativePaperOrderRecords, *, wait_bound: int) -> int:
    """The original P5 protective handoff policy, restricted by caller waiting only."""
    from trader.sys.service import paper_order_records as records  # noqa: PLC0415 -- Same registered ExecTiming/AcceptanceBounds as ProtectionKeys.handoff_ms.

    owner = _owner(actor)
    engine = records._engine(actor, owner)
    now = owner.clock.monotonic_ns()
    duration = engine.bounds.gate_timeout_ns
    if duration <= 0:
        raise InvalidCommit("PAPER_ENTRY_CANCEL_REGISTERED_HANDOFF_REQUIRED")
    # Native ProtectionKeys already selects timing.gate_write_timeout_ms as its
    # handoff duration. No new timing value, key, ENTRY TTL or FUNCTIONAL budget.
    return min(wait_bound, now + duration)


def _cancel_history(
    actor: NativePaperOrderRecords, primary: DispatchRecord
) -> tuple[DispatchRecord, ...]:
    rows = tuple(
        sorted(
            (
                row
                for key in actor.load_keys()
                if key.purpose is DispatchPurpose.CANCEL_ENTRY
                and key.intent_id == primary.key.intent_id
                and (row := actor.record(key)) is not None
            ),
            key=lambda row: row.key.attempt,
        )
    )
    if any(
        row.scope != primary.scope
        or row.instrument != primary.instrument
        or row.family != primary.family
        or row.key.slice != 0
        or row.key.attempt != index
        for index, row in enumerate(rows)
    ):
        raise InvalidCommit("PAPER_ENTRY_CANCEL_ORIGINAL_ATTEMPT_HISTORY_REQUIRED")
    return rows


def _entry_ttl_target(
    actor: NativePaperOrderRecords, key: DispatchKey, body: str
) -> tuple[DispatchRecord, OrderRecord] | None:
    if key.purpose is not DispatchPurpose.PRIMARY:
        return None
    order = TypeAdapter(OrderRecord).validate_json(body, strict=True)
    if (
        order.state not in {OrderState.ACKED, OrderState.PARTIALLY_FILLED}
        or order.order_id is None
        or order.cumulative_quantity >= order.quantity
    ):
        return None
    primary = actor.record(key)
    if primary is None or primary.scope.book is not RiskBook.PAPER:
        raise InvalidCommit("PAPER_ENTRY_TTL_ORIGINAL_PRIMARY_REQUIRED")
    return primary, order


async def _entry_ttl_saved(
    actor: NativePaperOrderRecords,
    source: NativePaperFinancialSource,
    primary: DispatchRecord,
    order: OrderRecord,
    measured: ContextIdentity | None,
    *,
    deadline_ns: int,
) -> tuple[str, EntryPlanFacts, ContextIdentity, int, int] | None:
    saved = await source.original_primary_plan(actor, primary, deadline_ns=deadline_ns)
    if saved is None:
        raise InvalidCommit("PAPER_ENTRY_TTL_ORIGINAL_FULL_REQUIRED")
    plan_json, facts, request = saved
    terms = facts.original_entry_terms
    if request.tif is not EntryTif.GTX or terms is None:
        return None
    if measured is None:
        raise InvalidCommit("PAPER_ENTRY_TTL_ORIGINAL_IDENTITY_READER_REQUIRED")
    if (measured.boot_id, measured.time_namespace) != (terms.boot_id, terms.time_namespace):
        raise InvalidCommit("PAPER_ENTRY_TTL_ORIGINAL_CLOCK_DOMAIN_UNAVAILABLE")
    due = entry_expiry_mono_ns(facts)
    if due is None:
        raise InvalidCommit("PAPER_ENTRY_TTL_ORIGINAL_CAP_REQUIRED")
    now = _owner(actor).clock.monotonic_ns()
    if actor.record(primary.key) != primary or actor.order(primary.key) != order:
        raise InvalidCommit("PAPER_ENTRY_TTL_ACTUAL_TARGET_CHANGED")
    return plan_json, facts, measured, now, due


async def _next_cancel_decision(
    actor: NativePaperOrderRecords,
    source: NativePaperFinancialSource,
    plans: NativePaperPlans,
    primary: DispatchRecord,
    *,
    deadline_ns: int,
) -> tuple[DispatchKey, DispatchRecord | None, ContextIdentity | None] | None:
    history = _cancel_history(actor, primary)
    previous = history[-1] if history else None
    restored = (
        None
        if previous is None
        else await _stored_cancel_handoff(
            actor, primary, source, deadline_ns=deadline_ns, key=previous.key
        )
    )
    if previous is not None and (
        actor.dispatch_state(previous.key) != "NOT_SENT" or restored is None
    ):
        return None  # Unknown SENT/categorical or legacy authority never resends.
    reader = plans._owned().entry_identity
    measured = None if reader is None else reader.measure()
    if restored is not None and (
        measured is None or restored[1:] != (measured.boot_id, measured.time_namespace)
    ):
        return None
    attempt = 0 if previous is None else previous.key.attempt + 1
    key = DispatchKey(primary.key.intent_id, DispatchPurpose.CANCEL_ENTRY, attempt, 0)
    return key, previous, measured


async def cancel_expired_entries(
    actor: NativePaperOrderRecords,
    source: NativePaperFinancialSource,
    plans: NativePaperPlans,
    *,
    deadline_ns: int,
) -> int | None:
    """Use original FULL and the existing cancel owner; never renew entry expiry."""
    from trader.sys.service import paper_financial_source as financial  # noqa: PLC0415 -- Original Source completes the economic actor before importing this stage.
    from trader.sys.service import paper_order_records as records  # noqa: PLC0415 -- Original defining actor ABI, also used by the existing cancel path.

    owner, task = _owner(actor), asyncio.current_task()
    if task is None or owner.runtime._open_source is not source:
        raise InvalidCommit("PAPER_ENTRY_TTL_ORIGINAL_SOURCE_TASK_REQUIRED")
    plan_owner = plans._owned()
    if (
        records._engine(actor, owner)._plans is not plans
        or plan_owner.runtime is not owner.runtime
        or plan_owner.financial is not source
    ):
        raise InvalidCommit("PAPER_ENTRY_TTL_ORIGINAL_PLANS_REQUIRED")
    _origin, binding = financial._economic_bound(source)
    if binding.economic is None or binding.economic.records is not actor:
        raise InvalidCommit("PAPER_ENTRY_TTL_ORIGINAL_PRIMARY_ACTOR_REQUIRED")
    if (
        binding.economic.operations
        or binding.economic.issued
        or binding.economic.market_pending
        or binding.economic.failures
        or binding.economic.setting_results
    ):
        raise InvalidCommit("PAPER_ENTRY_TTL_ORIGINAL_PHYSICAL_DEBT_REQUIRES_COLLECTION")
    next_due: int | None = None
    for key, body in tuple(owner.repository.machine_snapshot().orders):
        target = _entry_ttl_target(actor, key, body)
        if target is None:
            continue
        primary, order = target
        decision = await _next_cancel_decision(
            actor, source, plans, primary, deadline_ns=deadline_ns
        )
        if decision is None:
            continue
        cancel_key, previous, measured = decision
        # A distinct new decision follows only actual durable NOT_SENT.
        # Its one cap is captured before this request's first original FULL READ.
        cancel_cap = _new_cancel_handoff_cap(actor, wait_bound=deadline_ns)
        saved = await _entry_ttl_saved(
            actor, source, primary, order, measured, deadline_ns=cancel_cap
        )
        if saved is None:
            continue
        plan_json, facts, measured, now, due = saved
        if now < due:
            next_due = due if next_due is None else min(next_due, due)
            continue
        if now >= cancel_cap:
            raise TimeoutError("PAPER_ENTRY_CANCEL_DEADLINE_EXPIRED")
        if task in owner.state.entry_cancels:
            raise InvalidCommit("PAPER_ENTRY_CANCEL_PREVIOUS_PHYSICAL_DEBT")
        cancel = plan_entry_cancel(
            scope=primary.scope,
            key=primary.instrument,
            dispatch_key=cancel_key,
            entry_client_id=order.client_id,
        )
        stage = EntryCancelStage(
            actor,
            source,
            task,
            primary,
            order,
            cancel,
            cancel_cap,
            expiry=(plan_json, facts, measured, now),
            previous=previous,
        )
        owner.state.entry_cancels[task] = stage
        await _cancel_one(stage)
    return next_due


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


def recovered_outcome_json(
    origin_json: str,
    saved: PaperSaved,
    publication_id: str,
    *,
    current: OrderRecord | None = None,
) -> str:
    """Strict original FULL/status DATA, with no execution or physical-receipt grant."""
    _data, _primary, _initial, recorded, request, _record = native_entry_cancel_data(origin_json)
    current = recorded if current is None else current
    if current.state is not OrderState.CANCELED or (
        current.scope,
        current.key,
        current.family,
        current.client_id,
        current.order_id,
        current.quantity,
        current.cumulative_quantity,
    ) != (
        recorded.scope,
        recorded.key,
        recorded.family,
        recorded.client_id,
        recorded.order_id,
        recorded.quantity,
        recorded.cumulative_quantity,
    ):
        raise InvalidCommit("PAPER_ENTRY_CANCEL_RECOVERY_CURRENT_QUERY_REQUIRED")
    transition = saved.transition
    if transition.operation != "CANCEL_ORDER" or transition.reply_kind != "ORDER":
        raise InvalidCommit("PAPER_ENTRY_CANCEL_RECOVERY_REAL_CANCEL_FULL_REQUIRED")
    actual = VenueOrder.model_validate_json(transition.reply_json, strict=True)
    if (
        transition.scope != request.scope
        or actual.scope != current.scope
        or actual.key != current.key
        or actual.client_id != current.client_id
        or actual.order_id != current.order_id
        or actual.executed_quantity != current.cumulative_quantity
        or actual.status.value != "CANCELED"
    ):
        raise InvalidCommit("PAPER_ENTRY_CANCEL_RECOVERY_ACTUAL_TARGET_CHANGED")
    return canonical_bytes(
        {
            "publication_id": publication_id,
            "saved_event_id": saved.event_id,
            "saved_sequence": saved.sequence,
            "transition_sha256": sha256(encode_transition(transition)).hexdigest(),
            "primary_order_json": _order_json(current),
        }
    ).decode("ascii")


async def recover_cancel_outcomes(
    actor: NativePaperOrderRecords,
    source: NativePaperFinancialSource,
    *,
    deadline_ns: int,
) -> None:
    """Consume only original confirmed results after the existing real PRIMARY QUERY."""
    from trader.sys.service import paper_order_records as records  # noqa: PLC0415 -- Same original SYSTEM metadata lease and capture map.

    owner = _owner(actor)
    engine = records._engine(actor, owner)
    task = asyncio.current_task()
    if task is None:
        raise InvalidCommit("PAPER_ENTRY_CANCEL_RECOVERY_CALLER_REQUIRED")
    for key in actor.load_keys():
        if key.purpose is not DispatchPurpose.CANCEL_ENTRY or actor.dispatch_state(key) != "SENT":
            continue
        result = await source.read_entry_cancel_result(actor, key, deadline_ns=deadline_ns)
        if result is None:
            continue  # Unknown SENT stays visible; it is never resent or called NOT_SENT.
        record, raw, saved, publication = result
        data, primary, _initial, _old, _request, original = native_entry_cancel_data(raw)
        current = actor.order(primary.key)
        if original != record or current is None or current.state is not OrderState.CANCELED:
            continue
        payload = recovered_outcome_json(raw, saved, publication, current=current)
        data["phase"] = NativePaperSystemPhase.PROTECTION_OUTCOME.value
        data["current_order_json"] = _order_json(current)
        data["outcome_json"] = payload
        origin = canonical_bytes(data).decode("ascii")
        native_entry_cancel_data(origin)
        actor.enter_entry_cancel_recovery(engine, key)
        try:
            _caller, lease = records._task(actor, owner, engine)
            captured = _NativePaperSystemInput(
                owner.repository,
                weakref.ref(actor),
                weakref.ref(engine),
                weakref.ref(task),
                lease,
                owner.repository._capture_root(),
                owner.repository.machine_snapshot(),
                record,
                NativePaperSystemPhase.PROTECTION_OUTCOME,
                None,
                origin,
                saved,
                deadline_ns,
            )
            owner.state.recovery_captures[captured] = (saved, publication)
            await owner.repository.commit_system_async(captured)
            if actor.dispatch_state(key) != "OUTCOME":
                raise InvalidCommit("PAPER_ENTRY_CANCEL_RECOVERY_ACTUAL_OUTCOME_FULL_REQUIRED")
        finally:
            actor.leave(engine)


async def _record_actual_cancel_outcome(stage: EntryCancelStage) -> None:
    """Collect only the SAME completed physical result; never dispatch a venue write."""
    from trader.sys.service import paper_order_records as records  # noqa: PLC0415 -- Original metadata SYSTEM lease.

    operation = stage.operation
    if operation is None or operation.phase.physical is None:
        return
    actor = stage.actor
    if actor.dispatch_state(stage.request.dispatch_key) == "OUTCOME":
        return
    # This checks the original actual Task result/error and reaped/installed FULL,
    # not Future.done as physical evidence. No new result or send cap is supplied.
    _outcome(stage)
    owner = _owner(actor)
    engine = records._engine(actor, owner)
    actor.enter_entry_cancel_outcome(engine)
    try:
        record = actor.record(stage.request.dispatch_key)
        if record is None:
            raise InvalidCommit("PAPER_ENTRY_CANCEL_ACTUAL_RECORD_REQUIRED")
        captured = capture(actor, record, NativePaperSystemPhase.PROTECTION_OUTCOME, None)
        # Original Writer serialization and full currentness/CAS remain. No book
        # lock is held across this receipt-only metadata publication.
        await owner.repository.commit_system_async(captured)
    finally:
        actor.leave(engine)


def _require_cancel_handoff(stage: EntryCancelStage, report: SystemReport) -> None:
    from trader.sys.service import paper_financial_source as financial  # noqa: PLC0415 -- Original concrete unavailable result.

    if stage.operation is None:
        code = None if report.code is None else report.code.value
        outcome = None if report.result is None else report.result.outcome
        guard = outcome.guard_code if isinstance(outcome, ClassifiedWriteOutcome) else None
        raise financial.NativePaperFinancialUnavailableError(
            f"PAPER_ENTRY_CANCEL_ECONOMIC_HANDOFF_NOT_REACHED/{report.status.value}/{code}/"
            f"{None if outcome is None else outcome.outcome_class.value}/"
            f"{None if outcome is None else outcome.rule}/{guard}"
        )


async def _cancel_one(stage: EntryCancelStage) -> None:
    from trader.sys.service import paper_order_records as records  # noqa: PLC0415 -- Original SYSTEM actor.

    actor, task = stage.actor, stage.task
    owner = _owner(actor)
    engine = records._engine(actor, owner)
    request, primary, deadline_ns = stage.request, stage.primary, stage.deadline_ns
    cancel_key = request.dispatch_key
    failure: BaseException | None = None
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
        _require_cancel_handoff(stage, report)
    except BaseException as error:
        failure = error
        raise
    finally:
        operation = stage.operation
        try:
            if operation is not None and operation.phase.task is not None:
                from trader.sys.service.paper_protection import _join_market_retirement  # noqa: PLC0415 -- Same original physical loan return.

                await _join_market_retirement(cast("asyncio.Task[None]", operation.phase.task))
                await _record_actual_cancel_outcome(stage)
        except BaseException as cleanup:
            if operation is not None:
                operation.binding.failures.append(cleanup)
            if failure is None:
                raise
            failure.add_note(
                "PAPER_ENTRY_CANCEL_ORIGINAL_SETTLEMENT_DEBT: " + type(cleanup).__name__
            )
        finally:
            retained = None if operation is None else operation.phase.task
            completed_unconsumed = retained is not None and actor.dispatch_state(cancel_key) in {
                "CREATED",
                "SENT",
            }
            if _pending_system_work(stage) or completed_unconsumed:
                stage.revoked = True
            else:
                owner.state.entry_cancels.pop(task, None)


def _expiry_origin_fields(stage: EntryCancelStage, data: dict[str, object]) -> None:
    if stage.expiry is not None:
        plan_json, _facts, measured, observed = stage.expiry
        data.update(
            format="trader.native-paper-entry-cancel-origin.v2",
            primary_plan_json=plan_json,
            expiry_observed_mono_ns=observed,
            expiry_boot_id=measured.boot_id,
            expiry_time_namespace=measured.time_namespace,
            cancel_handoff_mono_ns=stage.deadline_ns,
        )
        if stage.previous is not None:
            data["previous_cancel_json"] = canonical_bytes(stage.previous.body()).decode("ascii")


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
    if phase is NativePaperSystemPhase.PROTECTION_OUTCOME:
        if stage.outcome_deadline_ns is None:
            raise InvalidCommit("PAPER_ENTRY_CANCEL_ORIGINAL_COLLECTION_BOUND_REQUIRED")
        bound = stage.outcome_deadline_ns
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
    data: dict[str, object] = {
        "format": "trader.native-paper-entry-cancel-origin.v1",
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
    _expiry_origin_fields(stage, data)
    origin = canonical_bytes(data).decode("ascii")
    native_entry_cancel_data(origin)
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
            or (
                owner.clock.monotonic_ns() >= captured.deadline_ns
                and not (
                    captured.phase is NativePaperSystemPhase.PROTECTION_OUTCOME
                    and stage.operation is captured.outcome
                    and stage.operation is not None
                    and stage.operation.phase.physical is not None
                )
            )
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
    completed = operation.phase.primary
    if completed is None or not completed.progress.finished:
        raise InvalidCommit("PAPER_ENTRY_CANCEL_ORIGINAL_FINISHED_COLLECTION_REQUIRED")
    stage.outcome_deadline_ns = completed.deadline_ns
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
    # An observer/send error remains on the original retained result and is
    # raised by its caller. It does not erase separately verified/reaped FULL
    # DATA. Missing collection facts below still leaves the operation as debt.
    facts = stage.outcome_data
    if facts is None:
        raise InvalidCommit("PAPER_ENTRY_CANCEL_ORIGINAL_VERIFIED_FULL_FACTS_REQUIRED")
    order = stage.actor.order(stage.primary.key)
    if (
        order is None
        or order.state is not OrderState.CANCELED
        or order.cumulative_quantity
        != (stage.initial.cumulative_quantity if stage.expiry is not None else 0)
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
        != (stage.initial.cumulative_quantity if stage.expiry is not None else 0)
        or actual.status.value != "CANCELED"
    ):
        raise InvalidCommit("PAPER_ENTRY_CANCEL_ACTUAL_CANCELED_TARGET_REQUIRED")


def require_retained_operation(operation: _EconomicOperation) -> None:
    """Require this original issued loan; no lock state or DTO grants custody."""
    stage = operation.entry_cancel
    task = operation.phase.task
    issued = operation.binding.issued.get(id(operation))
    if (
        stage is None
        or stage.operation is not operation
        or task is None
        or operation.binding.operations.get(task) is not operation
        or issued is None
        or issued[0] is not operation
        or stage.actor is not operation.actor
        or stage.source is not operation.source()
        or stage.task is not operation.caller
        or stage.request != operation.request
        or operation.request_bytes != canonical_bytes(stage.request.model_dump(mode="json"))
    ):
        raise InvalidCommit("PAPER_ENTRY_CANCEL_ORIGINAL_RETAINED_LOAN_REQUIRED")
    check_operation(operation)


def _retained_cancel_operation(
    stage: EntryCancelStage | None,
    source: NativePaperFinancialSource,
    economic: object,
    caller: asyncio.Task[object],
    request: object,
    key: DispatchKey,
) -> _EconomicOperation | None:
    """Collect the real retained operation before any new-action time/idle checks."""
    if stage is None or stage.operation is None:
        return None
    operation = stage.operation
    if (
        stage.actor is not operation.actor
        or stage.task is not caller
        or operation.caller is not caller
        or operation.source() is not source
        or operation.binding is not economic
        or stage.request != request
        or operation.request != request
        or stage.request.dispatch_key != key
    ):
        raise InvalidCommit("PAPER_ENTRY_CANCEL_RETAINED_OPERATION_CHANGED")
    return operation


def _new_cancel_handoff(
    stage: EntryCancelStage, token: DispatchToken, request: object, venue: PaperVenue
) -> tuple[ExecEngine, _ActorTask, DispatchRecord, int]:
    from trader.sys.service import paper_order_records as records  # noqa: PLC0415 -- Original Task/lease and canonical TX2 only.

    actor = stage.actor
    owner = _owner(actor)
    engine = records._engine(actor, owner)
    caller, lease = records._task(actor, owner, engine)
    record = actor.record(token.key)
    if (
        caller is not stage.task
        or not lease.system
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
    return engine, lease, record, sign


async def submit_economic(
    source: NativePaperFinancialSource,
    venue: PaperVenue,
    token: DispatchToken,
    request: object,
    *,
    deadline_ns: int,
) -> object:
    from trader.sys.service import paper_financial_source as financial  # noqa: PLC0415 -- Original Source owns the same retained economic operation.
    from trader.sys.service.paper_protection_source import (  # noqa: PLC0415 -- Collect/reap the original operation, not a replacement result wrapper.
        _observe_protection_operation,
        _retain_protection_operation,
    )

    origin, binding = financial._economic_bound(source)
    economic = binding.economic
    if economic is None or economic.venue is not venue:
        raise InvalidCommit("PAPER_ENTRY_CANCEL_ORIGINAL_IDLE_ECONOMIC_OWNER_REQUIRED")
    actor = cast("NativePaperOrderRecords", economic.records)
    owner = _owner(actor)
    caller = asyncio.current_task()
    if caller is None:
        raise InvalidCommit("PAPER_ENTRY_CANCEL_ORIGINAL_CALLER_REQUIRED")
    existing = _retained_cancel_operation(
        owner.state.entry_cancels.get(caller), source, economic, caller, request, token.key
    )
    if existing is not None:
        retained = existing.phase.task
        if retained is None:
            raise InvalidCommit("PAPER_ENTRY_CANCEL_ORIGINAL_RETAINED_TASK_REQUIRED")
        # The original observer validates its physical outcome/error. No renewed H or I/O.
        # _retain_protection_operation assigned this exact Task from _run_economic;
        # the generic phase slot erases only its static result parameter.
        return await _observe_protection_operation(
            existing, cast("asyncio.Task[financial._EconomicOutcome]", retained)
        )
    if (
        economic.operations
        or economic.issued
        or economic.market_pending
        or economic.failures
        or economic.setting_results
    ):
        raise InvalidCommit("PAPER_ENTRY_CANCEL_ORIGINAL_IDLE_ECONOMIC_OWNER_REQUIRED")
    stage = stage_current(actor, caller)
    engine, lease, record, sign = _new_cancel_handoff(stage, token, request, venue)
    deadline = min(deadline_ns, sign, stage.deadline_ns)
    read_deadline = min(deadline, origin.clock.monotonic_ns() + origin.read_wait_ns)
    resources, transferred = AsyncExitStack(), False
    try:
        # All original READ/funding I/O is outside book/venue locks.
        financial_before = owner.repository._capture_root()
        snapshot = owner.repository.read(RiskBook.PAPER)
        if snapshot is None:
            raise InvalidCommit("PAPER_ENTRY_CANCEL_CURRENT_FINANCIAL_ROOT_REQUIRED")
        read_source = await owner.repository.capture_source_async(
            snapshot.stamp, deadline_ns=read_deadline
        )
        for key in origin.keys:
            await origin.funding.refresh(
                key, deadline_ns=read_deadline, max_age_ns=origin.max_age_ns
            )
        stage_current(actor, caller)
        if (
            financial._financial_root_changed(owner.repository, financial_before)
            or actor.record(record.key) != record
            or actor.dispatch_state(record.key) != "SENT"
            or economic.operations
            or economic.issued
            or economic.market_pending
            or economic.failures
            or economic.setting_results
        ):
            raise InvalidCommit("PAPER_ENTRY_CANCEL_GOVERNING_FACTS_CHANGED_DURING_READ")
        _runtime, _metadata, _storage, _clock, _wait, _pins, _publisher, configured = (
            _runtime_capture(owner.repository)
        )
        # Recapture fresh current DATA; price/clock pointer movement alone is allowed.
        before = owner.repository._capture_root()
        machine = owner.repository.machine_snapshot()
        known = financial._economic_known(before, stage.primary)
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
        # Synchronous registration hands this SAME operation to the original native
        # Writer/FULL/CAS path before yielding. No second queue or financial writer.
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
