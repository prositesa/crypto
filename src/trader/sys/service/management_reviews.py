"""ONE normal-PAPER review scheduler over ReviewDue/Core Audit/P9's retained job.

No model/profile, pack, invocation, horizon or intake receipt is invented here.
Owned producers supply those actual inputs. Missing inputs retain HOLD. V2
results go only through the existing normalized outbox/intake, never a V1 reply.
"""

from __future__ import annotations

# ruff: noqa: SLF001 -- Concrete composition of the same Core manager/queue state machine.
import asyncio
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Protocol

from trader.agent.brain.management import ManagementReviewResults
from trader.agent.brain.runtime import BrainJob
from trader.plans.review import (
    PreparedReview,
    ReviewBatch,
    ReviewPosition,
    ReviewQueueState,
    ReviewUnavailableError,
)
from trader.sys.service.management_review_intake import _bound_receipt, _receipt
from trader.sys.service.management_review_journal import NativeReviewQueueOwner
from trader.sys.service.management_review_receipt import (
    IntakeDisposition,
    ManagementReviewIntakeReceipt,
    management_review_intake_from_bytes,
)
from trader.sys.service.management_runtime import (
    NativeManagementBusyError,
    _states,
    join_management_original,
    management_record_ref,
)
from trader_domain.brain_management_context import PreparedManagementContext
from trader_domain.brain_records import ManagementReviewRecordV2
from trader_domain.brain_wire import ManagementCallRequest, request_sha256
from trader_domain.canonical_json import content_id
from trader_domain.manage_review import ReviewV2Action
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from trader.agent.brain.management import ManagementReviewDelivery, ManagementReviewIntake
    from trader.agent.brain.runtime import BrainRuntime, CallReceipt
    from trader.config.settings import Settings
    from trader.plans.review import ReviewDue
    from trader.positions.manager import ExchangeClock, ManagementRecord
    from trader.store.audit_db import AuditHead
    from trader.store.connection import WriterConnection
    from trader.sys.service.brain_account_context import ContextIdentity
    from trader.sys.service.management_runtime import (
        NativeManagementJournalOwner,
        NativeManagementRuntime,
    )
    from trader_domain.management_horizon import ManagementOperationHorizonV1


class OwnedReviewFacts(Protocol):
    def position(self, record: ManagementRecord) -> ReviewPosition | None:
        """Pure owned snapshot (including genuine FAST origin); no I/O in Core TX."""
        ...


class OwnedManagementReviewContext(Protocol):
    async def prepare(
        self, batch: ReviewBatch, horizon: ManagementOperationHorizonV1
    ) -> BrainJob | None:
        """Actual pack/model/profile/invocation, using the already saved original H.

        The real producer owns any retained facts/context I/O. This is not a
        provider call; only the concrete BrainRuntime submits the same job.
        Returning OR raising requires that producer's original native work to
        be collected and its owned workers/pipes reaped. Coroutine completion
        alone is not physical evidence. Production composition must supply this
        actual contract; there is no implemented normal producer on this base.
        """
        ...


@dataclass(slots=True)
class _OriginalCall:
    batch: ReviewBatch
    job: BrainJob
    future: asyncio.Future[CallReceipt]


@dataclass(frozen=True, slots=True)
class _ReviewOperation:
    key: tuple[ManagementOperationHorizonV1 | None, int]
    caller: asyncio.Task[object]
    task: asyncio.Task[ReviewBatch | None]


def _observe_operation(task: asyncio.Task[ReviewBatch | None]) -> None:
    if not task.cancelled():
        task.exception()


def _same_position(position: ReviewPosition, record: ManagementRecord) -> bool:
    return (
        position.book is RiskBook.PAPER
        and position.trade_ref == record.trade.trade_ref
        and position.key == record.trade.entry.instrument_key
        and position.profile == record.trade.profile
        and position.state == record.state
        and position.funding_model is record.trade.funding_model
        and position.closed is record.closed
    )


def _bound_job(batch: ReviewBatch, job: BrainJob) -> PreparedReview:
    if (
        type(job) is not BrainJob
        or type(job.request) is not ManagementCallRequest
        or type(job.management) is not PreparedManagementContext
        or batch.operation_horizon is None
        or job.management.operation_horizon != batch.operation_horizon
        or job.management.request != job.request
        or job.invocation is None
    ):
        raise ReviewUnavailableError(
            "actual management context/profile/original horizon unavailable"
        )
    pack, request = job.management.pack, job.request
    versions = {row.trade_ref: row.state.state_ver for row in batch.positions}
    facts = {
        row.trade_ref: (row.key, row.profile.side, row.state.quantity, row.state.stop)
        for row in batch.positions
    }
    if (
        pack.native_document().book is not batch.book
        or {row.trade_ref: row.state_ver for row in request.scope.positions} != versions
        or {
            row.trade_ref: (row.instrument, row.side, row.quantity, row.current_stop)
            for row in pack.native_document().positions
        }
        != facts
        or request.scope.original_request_ref != batch.operation_horizon.original_request_ref
    ):
        raise ReviewUnavailableError("actual full management batch/context differs")
    return PreparedReview(
        batch_ref=batch.batch_ref,
        request_ref=request.request_id,
        pack_ref=pack.pack_ref,
        pack_sha256=pack.pack_sha256,
        deadline_ns=None,
    )


def _intake_receipts(
    writer: WriterConnection,
    core: NativeManagementJournalOwner,
    delivery: ManagementReviewDelivery,
) -> tuple[AuditHead, ManagementReviewIntakeReceipt] | None:
    """Read the actual closed same-FULL receipt, never infer it from an event ref."""
    found = _receipt(writer, core, delivery)
    if found is None:
        return None
    head, raw = found
    receipt = management_review_intake_from_bytes(raw)
    states = {
        management_record_ref(state_head): record
        for state_head, _raw, record in _states(writer, core._clock)
    }
    for row in receipt.positions:
        if row.disposition is IntakeDisposition.HELD:
            continue
        before = states.get(row.before_record_ref or "")
        after = states.get(row.after_record_ref or "")
        if (
            before is None
            or after is None
            or before.trade.trade_ref != row.trade_ref
            or before.state.state_ver != row.state_ver
            or after.trade != before.trade
            or after.revision != before.revision + 1
            or after.event_ref != delivery.delivery_ref
            or tuple(item.command.intent.intent_id for item in after.pending[len(before.pending) :])
            != row.pending_ids
        ):
            raise ReviewUnavailableError("actual same-FULL intake state references differ")
    return head, receipt


def _finish_management(
    due: ReviewDue,
    state: ReviewQueueState,
    batch: ReviewBatch,
    prepared: PreparedReview,
    delivery: ManagementReviewDelivery,
    receipts: tuple[AuditHead, ManagementReviewIntakeReceipt] | None,
) -> ReviewQueueState:
    """Closed V2 completion DATA; the native Writer verifies real Audit receipts.

    This path never constructs a ReviewReply, directive or trading authority.
    The original normalized RE_STUDY remains distinct and needs its actual
    recorded study lifecycle. Missing receipt keeps the reservation HOLD.
    """
    horizon = batch.operation_horizon
    if horizon is None or horizon != delivery.operation_horizon:
        raise ReviewUnavailableError("original management horizon unavailable")
    if not any(row.batch.batch_ref == batch.batch_ref for row in state.pending):
        return state
    if delivery.delivery_ref != content_id(
        "rvd_",
        {
            "request_record_hash": delivery.request_record_hash,
            "result_record_hash": delivery.result_record_hash,
        },
    ):
        raise ValueError("original normalized delivery identity required")
    versions = {row.trade_ref: row.state.state_ver for row in batch.positions}
    if (
        prepared.batch_ref != batch.batch_ref
        or prepared.deadline_ns is not None
        or prepared.request_ref != delivery.request_id
        or prepared.pack_ref != delivery.scope.pack_ref
        or prepared.pack_sha256 != delivery.scope.pack_sha256
        or delivery.scope.original_request_ref != horizon.original_request_ref
        or delivery.pack.native_document().book is not batch.book
        or {row.trade_ref: row.state_ver for row in delivery.scope.positions} != versions
    ):
        raise ValueError("actual V2 completion does not bind the reserved full batch")
    answer = delivery.answer
    if (
        answer is None
        or {row.trade_ref for row in answer.positions} != set(versions)
        or receipts is None
    ):
        return state
    _head, actual_receipt = receipts
    _bound_receipt(actual_receipt, delivery)
    accepted = {row.trade_ref: row for row in actual_receipt.positions}
    for row in answer.positions:
        receipt = accepted.get(row.trade_ref)
        if receipt is None:
            return state
        if receipt.state_ver != row.state_ver:
            raise ValueError("actual intake receipt does not bind the original position")
        # A review_requested bool never proves a real same-FULL study lifecycle.
        if receipt.disposition is IntakeDisposition.HELD or (
            row.action is ReviewV2Action.RE_STUDY
            and receipt.disposition is not IntakeDisposition.STUDY_PENDING
        ):
            return state
    return due._complete_management(state, batch, prepared)


class NativePaperManagementReviews:
    """Borrow one actual manager/brain; persist ONE queue in its original Core DB."""

    def __init__(  # noqa: PLR0913 -- Actual borrowed composition owners, no substitute authority.
        self,
        *,
        core: NativeManagementJournalOwner,
        management: NativeManagementRuntime,
        brain: BrainRuntime,
        exchange_clock: ExchangeClock,
        settings: Settings,
        facts: OwnedReviewFacts,
        contexts: OwnedManagementReviewContext,
        intake: ManagementReviewIntake,
    ) -> None:
        if management._owner is not core:
            raise ValueError("the same actual Core manager owner is required")
        self.core, self.management, self.brain = core, management, brain
        self.facts, self.contexts, self.intake = facts, contexts, intake
        self.queue = NativeReviewQueueOwner(core=core, clock=exchange_clock, settings=settings)
        self.results = ManagementReviewResults(brain.journal)
        self._original: _OriginalCall | None = None
        self._operation: _ReviewOperation | None = None
        self._closed = False

    def _admission_closed(self) -> bool:
        """Read actual lifecycle state again after an await, never a quiescence proof."""
        return self._closed

    def _observe(
        self, due: ReviewDue, state: ReviewQueueState, now: int, writer: WriterConnection
    ) -> ReviewQueueState:
        for head, _raw, record in _states(writer, self.core._clock):
            if (
                record.trade.entry.book is not RiskBook.PAPER
                or head.sequence <= state.source_sequence
            ):
                continue
            position = self.facts.position(record)
            if position is None or not _same_position(position, record):
                raise ReviewUnavailableError(
                    "actual original management position facts unavailable"
                )
            state = due._observed(state, position, head.sequence, now)
        return state

    async def _complete(self, *, journal_deadline_ns: int) -> ReviewQueueState:
        # The actual intake alone performs atomic currentness/effect/ACK. A
        # return does not manufacture a receipt: Core's actual Audit is checked.
        await self.results.drain(self.intake)
        deliveries = self.results.pending()

        def finish(
            due: ReviewDue,
            state: ReviewQueueState,
            _now: int,
            _mono: int,
            identity: ContextIdentity | None,
            writer: WriterConnection,
        ) -> ReviewQueueState:
            state = self._observe(due, state, _now, writer)
            for pending in state.pending:
                if pending.batch.operation_horizon is None or pending.prepared is None:
                    continue
                for delivery in deliveries:
                    if pending.prepared.request_ref == delivery.request_id:
                        # This closure runs only on the original Writer below;
                        # receipt bytes are supplied by that same callback.
                        receipts = _intake_receipts(writer, self.core, delivery)
                        state = _finish_management(
                            due, state, pending.batch, pending.prepared, delivery, receipts
                        )
            if identity is not None:
                state = due._expire_management(
                    state,
                    monotonic_ns=_mono,
                    boot_id=identity.boot_id,
                    time_namespace=identity.time_namespace,
                )
            return state

        return await self.queue.transact(
            ("complete", tuple(row.delivery_ref for row in deliveries)),
            finish,
            deadline_ns=journal_deadline_ns,
        )

    async def tick(
        self,
        *,
        operation_horizon: ManagementOperationHorizonV1 | None,
        journal_deadline_ns: int,
    ) -> ReviewBatch | None:
        if self._admission_closed():
            raise RuntimeError("management review owner is closed")
        caller = asyncio.current_task()
        if caller is None:
            raise RuntimeError("management review requires its actual caller task")
        key = (operation_horizon, journal_deadline_ns)
        operation = self._operation
        if operation is None:
            task = asyncio.get_running_loop().create_task(
                self._tick(operation_horizon, journal_deadline_ns), eager_start=False
            )
            operation = _ReviewOperation(key, caller, task)
            self._operation = operation
            task.add_done_callback(_observe_operation)
        elif operation.key != key or operation.caller is not caller:
            raise NativeManagementBusyError("MANAGEMENT_RUNTIME_COMPLETION_UNCOLLECTED")
        try:
            result = await asyncio.shield(operation.task)
        except asyncio.CancelledError:
            # The SAME owned coroutine keeps preparation/Writer/P9 custody.
            # close or this original observer can collect it; no task is lost.
            raise
        except BaseException:
            try:
                await join_management_original(operation.task)
            finally:
                self._retire(operation)
            raise
        if not self._admission_closed():
            self._retire(operation)
        return result

    def _retire(self, operation: _ReviewOperation) -> None:
        if self._operation is operation:
            self._operation = None

    async def _tick(
        self, operation_horizon: ManagementOperationHorizonV1 | None, journal_deadline_ns: int
    ) -> ReviewBatch | None:
        if self._admission_closed():
            return None
        if operation_horizon is None:
            await self._complete(journal_deadline_ns=journal_deadline_ns)
            return None
        batch = await self._reserve(operation_horizon, journal_deadline_ns=journal_deadline_ns)
        if self._admission_closed():
            return None
        # The first queue callback above durably captures this original H with
        # its reservation. Intake/context/provider I/O follows that FULL only.
        completed = await self._complete(journal_deadline_ns=journal_deadline_ns)
        if (
            self._admission_closed()
            or batch is None
            or not any(row.batch == batch for row in completed.pending)
        ):
            return None
        return await self._submit(batch, operation_horizon, journal_deadline_ns=journal_deadline_ns)

    async def _reserve(
        self, operation_horizon: ManagementOperationHorizonV1, *, journal_deadline_ns: int
    ) -> ReviewBatch | None:
        selected: ReviewBatch | None = None

        def reserve(
            due: ReviewDue,
            state: ReviewQueueState,
            now: int,
            mono: int,
            identity: ContextIdentity | None,
            writer: WriterConnection,
        ) -> ReviewQueueState:
            nonlocal selected
            state = self._observe(due, state, now, writer)
            if identity is not None:
                state = due._expire_management(
                    state,
                    monotonic_ns=mono,
                    boot_id=identity.boot_id,
                    time_namespace=identity.time_namespace,
                )
            state, selected = due._begin_management(state, now, operation_horizon)
            if selected is not None and selected.book is not RiskBook.PAPER:
                raise ReviewUnavailableError("normal PAPER review owner cannot submit another book")
            return state

        await self.queue.transact(
            ("reserve", operation_horizon.original_request_ref),
            reserve,
            deadline_ns=journal_deadline_ns,
            operation_horizon=operation_horizon,
        )
        return selected

    async def _submit(
        self,
        batch: ReviewBatch,
        operation_horizon: ManagementOperationHorizonV1,
        *,
        journal_deadline_ns: int,
    ) -> ReviewBatch | None:
        if self._admission_closed():
            return None
        job = await self.contexts.prepare(batch, operation_horizon)
        if self._admission_closed():
            return None
        if job is None or not self.brain.available:
            await self._unavailable(batch, journal_deadline_ns=journal_deadline_ns)
            return batch
        prepared = _bound_job(batch, job)
        request = job.request
        if type(request) is not ManagementCallRequest:
            raise ReviewUnavailableError("actual management request unavailable")
        await self._save_prepared(batch, prepared, journal_deadline_ns=journal_deadline_ns)
        if self._admission_closed():
            return None
        # A durable original from a prior lifetime is never resubmitted, even
        # if it had not reached debit. Only the same live Future is collectable.
        existing = self.brain.management_review_submission(prepared.request_ref)
        if existing is not None:
            record = existing.record
            if (
                not isinstance(record, ManagementReviewRecordV2)
                or record.operation_horizon != operation_horizon
                or record.scope != request.scope
                or record.request_sha256 != request_sha256(request)
            ):
                raise ReviewUnavailableError("original durable management context unavailable")
            return batch
        future = self.brain.submit_management_review_job(job)
        # There is no await between actual submission and retaining its Future.
        # Once submitted it remains this operation's responsibility during close.
        self._original = _OriginalCall(batch, job, future)
        await asyncio.shield(future)
        await self._complete(journal_deadline_ns=journal_deadline_ns)
        self._original = None
        return batch

    async def _unavailable(self, batch: ReviewBatch, *, journal_deadline_ns: int) -> None:
        def miss(
            due: ReviewDue,
            state: ReviewQueueState,
            _now: int,
            _mono: int,
            _identity: ContextIdentity | None,
            _writer: WriterConnection,
        ) -> ReviewQueueState:
            # Keep the durable original reservation; restart cannot call again.
            return due._miss(state, batch, "REVIEW_UNAVAILABLE")

        await self.queue.transact(
            ("unavailable", batch.batch_ref),
            miss,
            deadline_ns=journal_deadline_ns,
        )

    async def _save_prepared(
        self, batch: ReviewBatch, prepared: PreparedReview, *, journal_deadline_ns: int
    ) -> None:
        def save(
            due: ReviewDue,
            state: ReviewQueueState,
            _now: int,
            _mono: int,
            _identity: ContextIdentity | None,
            _writer: WriterConnection,
        ) -> ReviewQueueState:
            due._bound(batch, prepared)
            matching = tuple(row for row in state.pending if row.batch.batch_ref == batch.batch_ref)
            if len(matching) != 1 or matching[0].batch != batch:
                raise ReviewUnavailableError("original reserved management batch changed")
            return replace(
                state,
                pending=tuple(
                    replace(row, prepared=prepared)
                    if row.batch.batch_ref == batch.batch_ref
                    else row
                    for row in state.pending
                ),
            )

        await self.queue.transact(
            ("prepared", batch.batch_ref, prepared.request_ref),
            save,
            deadline_ns=journal_deadline_ns,
            operation_horizon=batch.operation_horizon,
        )

    async def close(self, *, journal_deadline_ns: int) -> None:
        """Quiesce ONLY this owned coroutine before borrowed owners may close.

        P9 retains physical invocation custody; this method does not close the
        borrowed Brain/Core or infer physical success from a Future.done flag.
        The original observation bound is never turned into an AI horizon.
        """
        if type(journal_deadline_ns) is not int or journal_deadline_ns <= 0:
            raise ValueError("original Core observation bound required")
        self._closed = True
        operation = self._operation
        if operation is not None:
            try:
                await join_management_original(operation.task)
            finally:
                self._retire(operation)
