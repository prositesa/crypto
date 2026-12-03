"""Post-FULL learning DATA on the original retained PAPER request Task.

No task is created here. The existing execution owner creates the one request
Task before admission; its financial Future completes before auxiliary CoreAudit
work. A receipt here is receiver DATA, never financial or CoreAudit authority.
"""

from __future__ import annotations

import asyncio
from contextvars import ContextVar
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

from trader_domain.clock import NS_PER_S
from trader_domain.risk_records import RiskCheckRecord

if TYPE_CHECKING:
    from collections.abc import Callable, Coroutine, MutableSet

    from trader.risk.prepared import EntryCommitted
    from trader_domain.clock import Clock
    from trader_domain.exec_journal import DispatchRecord
    from trader_domain.risk_intent import TradeIntent
    from trader_domain.risk_verdict import ApprovedOrderIntent, RiskVerdict
    from trader_domain.venue_models import VenueScope


class EntryUsedReceiver[StoredT](Protocol):
    async def retain(
        self,
        *,
        intent: TradeIntent,
        verdict: RiskVerdict,
        approval: ApprovedOrderIntent,
        risk_record: RiskCheckRecord,
        dispatch: DispatchRecord,
        origin_json: bytes,
        deadline_ns: int,
    ) -> StoredT: ...


class EntryUsedUnavailableError(ValueError):
    """An original immutable completion lacks a required learning operand."""


@dataclass(frozen=True, slots=True)
class EntryUsedCompletion:
    origin_json: bytes
    committed: EntryCommitted
    deadline_ns: int

    @property
    def risk_record(self) -> RiskCheckRecord:
        records = self.committed.receipt.records
        if not records or not isinstance(records[-1], RiskCheckRecord):
            raise EntryUsedUnavailableError("ENTRY_USED_RISK_CHECK_UNAVAILABLE")
        return records[-1]

    @property
    def check_locator(self) -> str:
        return self.risk_record.record_hash


@dataclass(frozen=True, slots=True)
class EntryUsedReplayNeeded:
    """One bounded recovery frontier, backed by original durable PAPER ENTRY rows.

    A successful unrelated receipt cannot clear it. No source paging coordinate
    has yet been captured, so full replay remains required until a genuine
    contiguous source/Core cursor acknowledgment exists.
    """

    scope: VenueScope
    last_error: BaseException | None
    full_replay_needed: bool = True
    oldest_source_coordinate: None = None


class _CompletionSlot(Protocol):
    completion: EntryUsedCompletion | None


@dataclass(slots=True)
class EntryUsedCell[T]:
    financial: asyncio.Future[T]
    receiver: EntryUsedReceiver[object]
    clock: Clock
    completion: EntryUsedCompletion | None = None
    receipt: object | None = None
    financial_error: BaseException | None = None
    error: BaseException | None = None
    retry_error: BaseException | None = None
    observed: bool = False

    @property
    def debt(self) -> bool:
        return self.completion is not None and self.receipt is None

    @property
    def errors(self) -> tuple[BaseException, ...]:
        errors: list[BaseException] = []
        for error in (self.financial_error, self.error, self.retry_error):
            if error is not None and all(error is not seen for seen in errors):
                errors.append(error)
        return tuple(errors)

    async def deliver(self) -> None:
        original = self.completion
        if original is None or self.receipt is not None:
            return
        try:
            receipt = await _deliver_original(self.receiver, original, self.clock)
        except BaseException as error:  # noqa: BLE001 -- Retain auxiliary/financial outcomes as DATA; never alter the financial result.
            # Financial success was published independently before this await.
            # Keep original and later close-observer errors, without a queue.
            if self.error is None:
                self.error = error
            else:
                self.retry_error = error
        else:
            self.receipt = receipt


async def _deliver_original(
    receiver: EntryUsedReceiver[object], original: EntryUsedCompletion, clock: Clock
) -> object:
    dispatch = original.committed.dispatch
    answer = original.committed.receipt.answer
    if dispatch is None:
        raise EntryUsedUnavailableError("ENTRY_USED_DISPATCH_UNAVAILABLE")
    if answer.approval is None:
        raise EntryUsedUnavailableError("ENTRY_USED_APPROVAL_UNAVAILABLE")
    now = clock.monotonic_ns()
    if type(now) is not int or now < 0 or type(original.deadline_ns) is not int:
        raise EntryUsedUnavailableError("ENTRY_USED_OWNER_CLOCK_UNAVAILABLE")
    remaining = original.deadline_ns - now
    if remaining <= 0:
        raise TimeoutError("ENTRY_USED_ORIGINAL_DEADLINE_EXPIRED")
    # Only the auxiliary await is cancellable at the SAME original horizon.
    # The financial operation and its Future are already terminal. No child
    # Task is introduced around the loan/commit or this cooperative receiver.
    async with asyncio.timeout(remaining / NS_PER_S):
        receipt = await receiver.retain(
            intent=original.committed.receipt.request.intent,
            verdict=answer.verdict,
            approval=answer.approval,
            risk_record=original.risk_record,
            dispatch=dispatch,
            origin_json=original.origin_json,
            deadline_ns=original.deadline_ns,
        )
    if receipt is None:
        raise EntryUsedUnavailableError("ENTRY_USED_RETENTION_RECEIPT_UNAVAILABLE")
    return receipt


_CURRENT: ContextVar[_CompletionSlot | None] = ContextVar("paper_entry_used", default=None)


def record_entry_used(origin_json: bytes, committed: EntryCommitted, *, deadline_ns: int) -> None:
    cell = _CURRENT.get()
    if cell is not None:
        cell.completion = EntryUsedCompletion(origin_json, committed, deadline_ns)


def current_entry_used() -> EntryUsedCompletion | None:
    cell = _CURRENT.get()
    return None if cell is None else cell.completion


def observe_financial[T](future: asyncio.Future[T]) -> None:
    if not future.cancelled():
        future.exception()


async def run_entry_used_request[T](
    operation: Coroutine[object, object, T], cell: EntryUsedCell[T]
) -> EntryUsedCell[T]:
    token = _CURRENT.set(cell)
    try:
        try:
            try:
                result = await operation
            except BaseException as error:  # noqa: BLE001 -- Retain auxiliary/financial outcomes as DATA; never alter the financial result.
                cell.financial_error = error
                cell.financial.set_exception(error)
            else:
                cell.financial.set_result(result)
            # Give the already-woken financial observer its turn before even
            # beginning the auxiliary async receiver. This is one yield, not a timer.
            await asyncio.sleep(0)
            await cell.deliver()
        except BaseException as error:  # noqa: BLE001 -- Retain auxiliary/financial outcomes as DATA; never alter the financial result.
            # Forced cancellation of the owned request still preserves any
            # completed financial outcome and original completion for retirement.
            if not cell.financial.done():
                cell.financial_error = error
                cell.financial.set_exception(error)
            elif cell.error is None:
                cell.error = error
            else:
                cell.retry_error = error
    finally:
        _CURRENT.reset(token)
    return cell


def observe_entry_used_task[T](
    task: asyncio.Task[EntryUsedCell[T]],
    cell: EntryUsedCell[T],
    requests: MutableSet[asyncio.Task[object]],
    operation: Coroutine[object, object, T],
    report_debt: Callable[[BaseException], None],
) -> None:
    if task.cancelled():
        error: BaseException | None = asyncio.CancelledError()
    else:
        error = task.exception()
    if error is not None and not cell.financial.done():
        # A request cancelled before the wrapper began must close its original
        # never-awaited coroutine, not leak it or create a replacement Task.
        operation.close()
        cell.financial_error = error
        cell.financial.set_exception(error)
    debt_error = cell.retry_error if cell.retry_error is not None else cell.error
    if debt_error is not None:
        report_debt(debt_error)
    # The caller observed the financial result and the SAME task is terminal.
    # Keep only a coalesced replay frontier, not one failed payload/Task per entry.
    if cell.observed:
        requests.discard(task)
