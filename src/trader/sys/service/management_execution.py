"""Normal known-entry PAPER management over the existing native P5 owner.

The logical manager supplies its original DB caller bound. Financial action
uses the command's separately saved horizon; status does not renew that horizon.
"""

from __future__ import annotations

# ruff: noqa: SLF001 -- Concrete composition of the same native Core/PAPER owners.
from hashlib import sha256
from typing import TYPE_CHECKING, cast

from trader.execution.system import SystemReport, SystemStatus
from trader.positions.manager import DispatchState, ExecutionProgress
from trader.positions.native_journal import management_record_from_bytes
from trader.risk.memory_store import InvalidCommit
from trader.sys.service import paper_financial_source as financial_source
from trader.sys.service import paper_protection_records as records_module
from trader.sys.service.management_runtime import (
    NativeManagementJournalOwner,
    NativeManagementRuntime,
    management_record_ref,
)
from trader.sys.service.paper_inputs import NativePaperInputs
from trader_domain.exchange_models import OrderStatus
from trader_domain.exec_ids import DispatchKey, DispatchPurpose, Ownership
from trader_domain.manage_vocab import ManageAction
from trader_domain.management_command import TakeProfitRequest
from trader_domain.risk_intent import IntentEffect, RiskBook
from trader_domain.risk_verdict import VerdictDecision
from trader_domain.venue_models import VenueOrder

if TYPE_CHECKING:
    from trader.risk.engine import RiskEngine
    from trader.risk.memory_store import DecisionReceipt
    from trader.sys.service.paper_protection import NativePaperProtection
    from trader_domain.exec_journal import DispatchRecord
    from trader_domain.management_command import ManagementCommand, ManagementRequest
    from trader_domain.paper_ports import PaperSaved
    from trader_domain.risk_ports import GateAnswer


class NativePaperManagementExecution:
    """Borrow the actual Core journal, Risk repository and existing PAPER SYSTEM owner."""

    def __init__(
        self,
        *,
        core: NativeManagementJournalOwner,
        protection: NativePaperProtection,
        risk: RiskEngine,
    ) -> None:
        actor = records_module._owned(protection._owner.records)
        source = risk._source
        if (
            risk._repository is not actor.repository
            or not isinstance(source, NativePaperInputs)
            or source.parts.runtime is not actor.runtime
        ):
            raise InvalidCommit("PAPER_MANAGEMENT_SAME_NATIVE_OWNERS_REQUIRED")
        self._core, self._protection, self._risk = core, protection, risk
        self._runtime: NativeManagementRuntime | None = None

    def bind_runtime(self, runtime: NativeManagementRuntime) -> None:
        if (
            self._runtime is not None
            or runtime._owner is not self._core
            or runtime._manager._execution is not self
        ):
            raise InvalidCommit("PAPER_MANAGEMENT_ORIGINAL_LOGICAL_RUNTIME_REQUIRED")
        self._runtime = runtime

    def _journal_bound(self) -> int:
        if self._runtime is None:
            raise InvalidCommit("PAPER_MANAGEMENT_ORIGINAL_LOGICAL_RUNTIME_REQUIRED")
        return self._runtime.original_journal_deadline_ns()

    def _receipt(self, command: ManagementCommand) -> DecisionReceipt:
        return records_module.management_risk_receipt(self._risk._repository, command)

    async def _status(self, command: ManagementCommand, journal_bound: int) -> ExecutionProgress:
        owner = self._protection._owner
        scope = financial_source._CHECK_SOURCE(owner.binding.source).bound[0]
        paper = financial_source._paper(scope)
        method = financial_source._economic_store_method(paper, "_read_native_management_status")
        purposes = {
            ManageAction.CLOSE: DispatchPurpose.MANAGEMENT_CLOSE,
            ManageAction.REDUCE: DispatchPurpose.MANAGEMENT_REDUCE,
            ManageAction.TIGHTEN_STOP: DispatchPurpose.PROTECT_STOP,
            ManageAction.ADD_TRAIL: DispatchPurpose.PROTECT_TRAIL,
            ManageAction.CANCEL_ENTRY: DispatchPurpose.CANCEL_ENTRY,
        }
        purpose = (
            DispatchPurpose.PROTECT_TP
            if isinstance(command, TakeProfitRequest)
            else purposes[command.step.action]
        )
        key = DispatchKey(command.intent.intent_id, purpose, 0, 0)
        operation_id = owner.binding.economic.venue._dispatch_id(key)
        state, sequence, record, saved = cast(
            "tuple[str | None, int, DispatchRecord | None, PaperSaved | None]",
            await paper.owner.run(
                lambda writer: method(
                    paper, writer, command, operation_id, deadline_ns=journal_bound
                )
            ),
        )
        if state is None or state == "NOT_SENT":
            return ExecutionProgress(
                intent_id=command.intent.intent_id,
                sequence=sequence,
                state=DispatchState.NOT_SENT,
            )
        if record is not None and saved is not None:
            orders = tuple(
                item.normal
                for item in saved.transition.orders
                if item.normal is not None and item.normal.client_id == record.client_id
            )
            if len(orders) == 1:
                return self._order_progress(command, orders[0], record, sequence)
        return ExecutionProgress(
            intent_id=command.intent.intent_id,
            sequence=sequence,
            state=DispatchState.UNKNOWN,
        )

    async def status(self, command: ManagementRequest) -> ExecutionProgress:
        return await self._status(command, self._journal_bound())

    async def status_take_profit(self, command: TakeProfitRequest) -> ExecutionProgress:
        return await self._status(command, self._journal_bound())

    async def submit(self, command: ManagementRequest, answer: GateAnswer) -> ExecutionProgress:
        return await self._submit(command, answer)

    async def submit_take_profit(
        self, command: TakeProfitRequest, answer: GateAnswer
    ) -> ExecutionProgress:
        return await self._submit(command, answer)

    async def _submit(self, command: ManagementCommand, answer: GateAnswer) -> ExecutionProgress:
        runtime = self._runtime
        if runtime is None:
            raise InvalidCommit("PAPER_MANAGEMENT_ORIGINAL_LOGICAL_RUNTIME_REQUIRED")
        bound = runtime.original_journal_deadline_ns()
        financial_task = runtime.original_financial_task()
        observed = await self._status(command, bound)
        if observed.state is not DispatchState.NOT_SENT:
            return observed
        head, document = await self._core.capture_pending(command, journal_deadline_ns=bound)
        original = management_record_from_bytes(document)
        receipt = self._receipt(command)
        if receipt.answer != answer:
            raise InvalidCommit("PAPER_MANAGEMENT_ORIGINAL_RISK_ANSWER_CHANGED")
        refreshed = await self._risk.recheck(command.intent, answer)
        verdict = refreshed.verdict
        if (
            verdict.intent_id != command.intent.intent_id
            or verdict.book is not RiskBook.PAPER
            or verdict.venue is not command.intent.venue
            or verdict.dry_run
            or verdict.effect is not IntentEffect.RISK_REDUCING
        ):
            raise InvalidCommit("PAPER_MANAGEMENT_CURRENT_REDUCING_ANSWER_REQUIRED")
        latest = self._receipt(command)
        if latest.answer != refreshed:
            raise InvalidCommit("PAPER_MANAGEMENT_CURRENT_RISK_RECEIPT_CHANGED")
        if verdict.decision is not VerdictDecision.APPROVED:
            return ExecutionProgress(
                intent_id=command.intent.intent_id,
                sequence=observed.sequence,
                state=DispatchState.REJECTED,
            )
        report, sequence = await self._protection.execute_management(
            command,
            core=self._core,
            runtime=runtime,
            financial_task=financial_task,
            entry_intent_id=original.trade.entry.intent_id,
            risk_record_hash=latest.records[-1].record_hash,
            core_record_ref=management_record_ref(head),
            core_record_revision=original.revision,
            core_record_sha256=sha256(document).hexdigest(),
            journal_deadline_ns=bound,
        )
        return self._report_progress(command, report, sequence)

    @staticmethod
    def _order_progress(
        command: ManagementCommand, order: VenueOrder, record: DispatchRecord, sequence: int
    ) -> ExecutionProgress:
        quantity = (
            command.plan.target.quantity
            if isinstance(command, TakeProfitRequest)
            else command.step.quantity
        )
        if (
            (
                not isinstance(command, TakeProfitRequest)
                and command.step.action not in {ManageAction.CLOSE, ManageAction.REDUCE}
            )
            or quantity is None
            or order.scope.book is not RiskBook.PAPER
            or order.key != command.intent.instrument_key
            or record.trade_id != command.intent.trade_ref
            or record.key.intent_id != command.intent.intent_id
            or (order.scope, order.key, order.client_id, order.side, order.quantity)
            != (record.scope, record.instrument, record.client_id, record.side, record.quantity)
            or order.ownership is not Ownership.OWN
            or order.quantity != quantity
            or order.executed_quantity > quantity
            or not order.reduce_only
        ):
            raise InvalidCommit("PAPER_MANAGEMENT_ACTUAL_ORDER_EFFECT_REQUIRED")
        state = (
            DispatchState.COMPLETED
            if order.status is OrderStatus.FILLED
            else DispatchState.REJECTED
            if order.status
            in {
                OrderStatus.REJECTED,
                OrderStatus.CANCELED,
                OrderStatus.EXPIRED,
                OrderStatus.EXPIRED_IN_MATCH,
            }
            else DispatchState.UNKNOWN
            if order.status is OrderStatus.UNKNOWN
            else DispatchState.ACKNOWLEDGED
        )
        return ExecutionProgress(
            intent_id=command.intent.intent_id,
            sequence=sequence,
            state=state,
            cumulative_filled=order.executed_quantity,
        )

    def _report_progress(
        self, command: ManagementCommand, report: SystemReport, sequence: int
    ) -> ExecutionProgress:
        if report.status in {SystemStatus.NOT_SENT, SystemStatus.REFUSED}:
            state = DispatchState.NOT_SENT
        elif (
            report.result is not None
            and report.result.outcome.data_trustworthy
            and type(report.result.snapshot) is VenueOrder
        ):
            record = self._protection._owner.records.record(report.key)
            if record is None:
                raise InvalidCommit("PAPER_MANAGEMENT_ACTUAL_OUTCOME_DISPATCH_REQUIRED")
            return self._order_progress(command, report.result.snapshot, record, sequence)
        else:
            state = DispatchState.UNKNOWN
        return ExecutionProgress(intent_id=command.intent.intent_id, sequence=sequence, state=state)
