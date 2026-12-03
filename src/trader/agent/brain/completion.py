"""Physical original ordinary-call bindings for the existing Core consumer.

This verifies DATA agreement. Only the actual authenticated native producer
after its successful owned close supplies a completion; hashes alone do not.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_records import (
    AiCallPlannedRecord,
    AiDispatchRecordV3,
    AiInvocationRecordV3,
    CandidateRecord,
    CycleStartedRecordV3,
    EpisodeOpenedRecord,
)
from trader_domain.brain_wire import CallPurpose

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
        or not isinstance(started[1].record, CycleStartedRecordV3)
        or started[1].record.cycle_id != debit.cycle_id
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
