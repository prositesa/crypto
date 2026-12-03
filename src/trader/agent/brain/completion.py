"""Physical original ordinary-call bindings for the existing Core consumer.

This verifies DATA agreement. Only the actual authenticated native producer
after its successful owned close supplies a completion; hashes alone do not.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_records import (
    AiCallPlannedRecord,
    AiCallRecordV3,
    AiDispatchRecordV3,
    AiInvocationRecordV3,
    ArmingOperationRecordV1,
    CandidateRecord,
    CheckStatus,
    CycleStartedRecordV3,
    EpisodeOpenedRecord,
)
from trader_domain.brain_wire import CallPurpose
from trader_domain.canonical_json import loads_strict

if TYPE_CHECKING:
    from trader_domain.brain_invocation import OriginalCallWindowV1
    from trader_domain.brain_records import JournalEntry
    from trader_domain.brain_wire import NativeCallCompletionV1


@dataclass(frozen=True, slots=True)
class OrdinaryNativeBinding:
    dispatch_hash: str
    invocation_hash: str
    invocation: AiInvocationRecordV3
    plan: AiCallPlannedRecord
    window: OriginalCallWindowV1


def ordinary_native_invoked(entries: tuple[JournalEntry, ...], debit: AiDispatchRecordV3) -> bool:
    """A durable native invocation is an unfinished permit, not retirement."""
    return (
        debit.provider_id is not ProviderId.OLLAMA
        and debit.coordinator_call_window is None
        and any(
            isinstance(entry.record, AiInvocationRecordV3)
            and entry.record.request_id == debit.request_id
            for entry in entries
        )
    )


def _scope_window(
    index: dict[str, tuple[int, JournalEntry]],
    started: tuple[int, JournalEntry],
    planned_position: int,
    plan: AiCallPlannedRecord,
    invocation: AiInvocationRecordV3,
    debit: AiDispatchRecordV3,
) -> OriginalCallWindowV1 | None:
    start = started[1].record
    if plan.arming is not None:
        if (
            isinstance(start, ArmingOperationRecordV1)
            and debit.arming == plan.arming
            and invocation.context.arming_operation_record_hash == plan.started_record_hash
            and invocation.context.scope_record_hash == plan.started_record_hash
        ):
            return start.original_call_window
        return None
    if not isinstance(start, CycleStartedRecordV3):
        return None
    if plan.episode_opened_record_hash is None:
        return (
            start.original_call_window
            if invocation.context.scope_record_hash == plan.started_record_hash
            else None
        )
    opened = index.get(plan.episode_opened_record_hash)
    scope = index.get(invocation.context.scope_record_hash or "")
    if (
        opened is None
        or not isinstance(opened[1].record, EpisodeOpenedRecord)
        or not started[0] < opened[0] < planned_position
        or scope is None
        or not isinstance(scope[1].record, CandidateRecord)
        or not started[0] < scope[0] < opened[0]
        or (scope[1].record.cycle_id, scope[1].record.episode_id, scope[1].record.symbol)
        != (debit.cycle_id, debit.episode_id, debit.symbol)
    ):
        return None
    return opened[1].record.original_call_window


def ordinary_native_binding(
    entries: tuple[JournalEntry, ...], debit: AiDispatchRecordV3
) -> OrdinaryNativeBinding | None:
    if debit.provider_id is ProviderId.OLLAMA or debit.coordinator_call_window is not None:
        return None
    index = {entry.record_hash: (position, entry) for position, entry in enumerate(entries)}
    dispatches = [(i, e) for i, e in enumerate(entries) if e.record == debit]
    invoked = [
        (i, e)
        for i, e in enumerate(entries)
        if isinstance(e.record, AiInvocationRecordV3) and e.record.request_id == debit.request_id
    ]
    planned = index.get(debit.planned_record_hash)
    if len(dispatches) != 1 or len(invoked) != 1 or planned is None:
        return None
    dispatch_position, dispatch_entry = dispatches[0]
    invocation_position, invocation_entry = invoked[0]
    invocation, plan = invocation_entry.record, planned[1].record
    if not isinstance(invocation, AiInvocationRecordV3) or not isinstance(
        plan, AiCallPlannedRecord
    ):
        return None
    request, context = plan.request, invocation.context
    started = index.get(plan.started_record_hash)
    if (
        started is None
        or not isinstance(started[1].record, (CycleStartedRecordV3, ArmingOperationRecordV1))
        or (
            started[1].record.operation_id
            if isinstance(started[1].record, ArmingOperationRecordV1)
            else started[1].record.cycle_id
        )
        != debit.cycle_id
        or (plan.arming is not None and arming_plan_operation(entries, plan) is None)
        or (plan.arming is None and isinstance(started[1].record, ArmingOperationRecordV1))
        or not started[0] < planned[0] < dispatch_position < invocation_position
        or invocation.call_payload_sha256 is None
        or context.work_declared_record_hash is not None
        or context.coordinator_declared_record_hash is not None
        or context.probe_only
        or context.dispatch_record_hash != dispatch_entry.record_hash
        or context.request_sha256 != plan.request_sha256
        or request.request_id != debit.request_id
        or request.purpose is not CallPurpose.DECISION
        or plan.coordinator_work is not None
        or (context.provider_id, context.output_schema_id, context.deadline_utc_ns)
        != (debit.provider_id, debit.output_schema_id, debit.deadline_utc_ns)
        or (request.account_id, request.model_id, request.role)
        != (debit.account_id, debit.model_id, debit.role)
    ):
        return None
    window = _scope_window(index, started, planned[0], plan, invocation, debit)
    if window is None:
        return None
    return OrdinaryNativeBinding(
        dispatch_entry.record_hash, invocation_entry.record_hash, invocation, plan, window
    )


def ordinary_completion_matches(
    entries: tuple[JournalEntry, ...],
    debit: AiDispatchRecordV3,
    completion: NativeCallCompletionV1 | None,
) -> bool:
    """Rebuild the same Core-verified completion join, never infer from expiry."""
    if completion is None:
        return False
    binding = ordinary_native_binding(entries, debit)
    return (
        binding is not None
        and binding.invocation.call_payload_sha256 == completion.call_payload_sha256
    )


def arming_plan_operation(  # noqa: PLR0911 -- Missing external journal joins fail independently without inventing proof.
    entries: tuple[JournalEntry, ...], plan: AiCallPlannedRecord
) -> ArmingOperationRecordV1 | None:
    """Join the actual operation and prior checked RISK record; DATA is not authority."""
    scope = plan.arming
    if scope is None:
        return None
    index = {entry.record_hash: (i, entry) for i, entry in enumerate(entries)}
    opened = index.get(scope.operation_record_hash)
    if opened is None or not isinstance(opened[1].record, ArmingOperationRecordV1):
        return None
    operation = opened[1].record
    if (
        plan.started_record_hash != opened[1].record_hash
        or (operation.operation_id, operation.pack_sha256, operation.pack_ref, operation.selection)
        != (plan.request.cycle_id, plan.request.pack_sha256, plan.request.pack_ref, scope.selection)
        or plan.provider_id
        not in operation.original_routing.to_routing().chains.get(plan.request.role, ())
        or plan.original_deadline
        != (operation.risk_deadline if plan.request.role is Role.RISK else operation.final_deadline)
    ):
        return None
    planned = [i for i, entry in enumerate(entries) if entry.record == plan]
    if planned and (len(planned) != 1 or opened[0] >= planned[0]):
        return None
    if plan.request.role is Role.RISK:
        return operation if scope.risk_call_record_hash is None else None
    risk = index.get(scope.risk_call_record_hash or "")
    if risk is None or not isinstance(risk[1].record, AiCallRecordV3):
        return None
    record = risk[1].record
    if (
        record.role is not Role.RISK
        or record.check is not CheckStatus.PARSED
        or record.arming is None
        or record.arming.operation_record_hash != scope.operation_record_hash
        or record.arming.selection != scope.selection
        or record.cycle_id != operation.operation_id
        or record.result.output_json is None
        or record.pack_sha256 != operation.pack_sha256
        or not opened[0] < risk[0]
        or (planned and risk[0] >= planned[0])
    ):
        return None
    annex = loads_strict(scope.annex_document.encode("ascii"))
    if not isinstance(annex, dict) or not isinstance(annex.get("arming_section"), dict):
        return None
    if annex["arming_section"].get("risk") != {
        "call_record_hash": risk[1].record_hash,
        "output_json": record.result.output_json,
    }:
        return None
    return operation
