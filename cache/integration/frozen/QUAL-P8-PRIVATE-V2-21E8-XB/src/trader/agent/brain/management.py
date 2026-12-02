"""Replay the existing brain journal into the Core-owned management intake.

There is no provider queue, scheduler, position manager or trading authority here.
AI_CALL v2 is the durable result outbox. The P6 ReviewApplySink adapter owns its
atomic current-position/version/evidence/deadline check and durable intake ACK.
Repeated drain after cancellation or restart repeats that same delivery identity,
never a model call. A completed intake remains the sink's durable responsibility.
"""

from dataclasses import dataclass
from typing import Protocol

from trader.agent.brain.journal import BrainJournal, JournalBrokenError
from trader_domain.brain_management import (
    ManagementPack,
    ManagementScopeV1,
    management_pack_from_bytes,
)
from trader_domain.brain_management_context import management_result_of
from trader_domain.brain_outputs import Abstain, Parsed
from trader_domain.brain_records import (
    AiCallRecordV2,
    AiDispatchRecordV2,
    AiInvocationRecord,
    AiInvocationRecordV3,
    CheckStatus,
    JournalEntry,
    ManagementReviewRecord,
    ManagementReviewRecordV2,
)
from trader_domain.brain_wire import BrainReason
from trader_domain.canonical_json import content_id
from trader_domain.manage_review import ReviewV2
from trader_domain.management_horizon import ManagementOperationHorizonV1


@dataclass(frozen=True, slots=True)
class ManagementReviewDelivery:
    """A journal-bound result, including its explicit RE_STUDY/HOLD distinction.

    No answer means retain protection and entry HOLD. A returned answer is advice
    for normal Risk/OMS only. RE_STUDY must be acknowledged as a study lifecycle
    transition by the existing ReviewDue adapter; HOLD never schedules it.
    """

    delivery_ref: str
    scope: ManagementScopeV1
    request_id: str
    request_record_hash: str
    dispatch_record_hash: str
    invocation_record_hash: str
    result_record_hash: str
    pack_document: bytes
    answer: ReviewV2 | None
    refusal_reason: BrainReason | None
    operation_horizon: ManagementOperationHorizonV1 | None = None

    @property
    def pack(self) -> ManagementPack:
        """Original supplied DATA; the AI provider account is no exchange identity."""
        return management_pack_from_bytes(self.pack_document)


class ManagementReviewIntake(Protocol):
    """Adapter to the existing P6 ReviewApplySink/ReviewDue path.

    ``deliver`` MUST atomically compare the current owned position versions and
    evidence and the immutable deadline, and record request, versions and result
    hash with its disposition/effect. Returning acknowledges durable intake only.
    It MUST recognize the same delivery_ref across restart and concurrent drains;
    a separate read-then-apply check cannot provide this guarantee. No keys,
    model files, direct exchange calls or position ownership are supplied here.
    """

    async def deliver(self, delivery: ManagementReviewDelivery) -> None: ...


def _one(
    index: dict[tuple[type, str], tuple[int, JournalEntry]], kind: type, request_id: str
) -> tuple[int, JournalEntry]:
    matching = index.get((kind, request_id))
    if matching is None:
        raise JournalBrokenError
    return matching


class ManagementReviewResults:
    """Read-only projection of durable results; no second delivery state store."""

    def __init__(self, journal: BrainJournal) -> None:
        if type(journal) is not BrainJournal:
            raise TypeError("the started brain journal is required")
        self.journal = journal

    def pending(self) -> tuple[ManagementReviewDelivery, ...]:
        """Return stable deliveries; only the actual intake can know acknowledged ones."""
        entries = self.journal.replay()
        results: list[ManagementReviewDelivery] = []
        index: dict[tuple[type, str], tuple[int, JournalEntry]] = {}
        for position, entry in enumerate(entries):
            if isinstance(
                entry.record,
                (
                    ManagementReviewRecord,
                    AiDispatchRecordV2,
                    AiInvocationRecord,
                    AiInvocationRecordV3,
                    AiCallRecordV2,
                ),
            ):
                family = (
                    AiInvocationRecord
                    if isinstance(entry.record, (AiInvocationRecord, AiInvocationRecordV3))
                    else ManagementReviewRecord
                    if isinstance(entry.record, ManagementReviewRecord)
                    else type(entry.record)
                )
                key = (family, entry.record.request_id)
                if key in index:
                    raise JournalBrokenError
                index[key] = (position, entry)
        for completed_index, completed in enumerate(entries):
            call = completed.record
            if not isinstance(call, AiCallRecordV2):
                continue
            original_index, original = _one(index, ManagementReviewRecord, call.request_id)
            dispatched_index, dispatched = _one(index, AiDispatchRecordV2, call.request_id)
            invoked_index, invoked = _one(index, AiInvocationRecord, call.request_id)
            request, debit, invocation = original.record, dispatched.record, invoked.record
            if not (
                isinstance(request, ManagementReviewRecord)
                and isinstance(debit, AiDispatchRecordV2)
                and isinstance(invocation, (AiInvocationRecord, AiInvocationRecordV3))
            ):
                raise JournalBrokenError
            if isinstance(invocation, AiInvocationRecordV3) and (
                invocation.context.expected_charter_sha256 != debit.charter_sha256
            ):
                raise JournalBrokenError
            if not (
                original_index < dispatched_index < invoked_index < completed_index
                and request.scope == debit.scope == call.scope
                and request.request_sha256 == invocation.context.request_sha256
                and invocation.context.scope_record_hash == original.record_hash
                and invocation.context.dispatch_record_hash == dispatched.record_hash
                and invocation.context.episode_id == request.scope.episode_id
                and (request.provider_id, request.account_id, request.model_id, request.attempt)
                == (debit.provider_id, debit.account_id, debit.model_id, debit.attempt)
                == (
                    call.result.provider_id,
                    call.result.account_id,
                    call.result.model,
                    call.attempt,
                )
                and debit.prompt_sha256 == call.prompt_sha256
                and debit.at_utc_ns
                <= call.result.started_utc_ns
                <= call.result.received_utc_ns
                <= call.at_utc_ns
            ):
                raise JournalBrokenError
            parsed: Parsed | Abstain
            if call.check is CheckStatus.PARSED and call.result.output_json is not None:
                if call.at_utc_ns > call.deadline_utc_ns:
                    raise JournalBrokenError
                parsed = management_result_of(
                    management_pack_from_bytes(request.pack_document.encode("ascii")),
                    call.result.output_json,
                )
            else:
                parsed = Abstain(
                    call.check_reason or call.result.reason or BrainReason.INVALID_OUTPUT,
                    "durable review returned no usable answer",
                )
            answer = parsed.answer if isinstance(parsed, Parsed) else None
            if answer is not None and not isinstance(answer, ReviewV2):
                raise JournalBrokenError
            results.append(
                ManagementReviewDelivery(
                    delivery_ref=content_id(
                        "rvd_",
                        {
                            "request_record_hash": original.record_hash,
                            "result_record_hash": completed.record_hash,
                        },
                    ),
                    scope=request.scope,
                    request_id=call.request_id,
                    request_record_hash=original.record_hash,
                    dispatch_record_hash=dispatched.record_hash,
                    invocation_record_hash=invoked.record_hash,
                    result_record_hash=completed.record_hash,
                    pack_document=request.pack_document.encode("ascii"),
                    answer=answer,
                    refusal_reason=parsed.reason if isinstance(parsed, Abstain) else None,
                    operation_horizon=(
                        request.operation_horizon
                        if isinstance(request, ManagementReviewRecordV2)
                        else None
                    ),
                )
            )
        return tuple(results)

    async def drain(self, sink: ManagementReviewIntake) -> None:
        """Deliver outside locks; cancellation retains the same journal results."""
        for delivery in self.pending():
            await sink.deliver(delivery)
