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
    from trader.store.audit_db import AuditHead
    from trader.store.repos.paper_entry_used import EntryUsedSourcePage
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


class EntryUsedRecoveryHeldError(EntryUsedUnavailableError):
    """Current resource generation and durable source/Core references do not join."""


@dataclass(frozen=True, slots=True)
class EntryUsedGenerationSnapshot:
    epoch: str
    revision: int
    source_path: str


class EntryUsedAnchorPort(Protocol):
    @property
    def sequence(self) -> int: ...
    @property
    def event_id(self) -> str: ...
    @property
    def kind(self) -> str: ...
    @property
    def audit_sequence(self) -> int: ...


class EntryUsedCoreProgressPort(Protocol):
    """Readonly view of P14's actual StoredEntrySourceProgress, not another DTO."""

    @property
    def source_path(self) -> str: ...
    @property
    def after(self) -> EntryUsedAnchorPort | None: ...
    @property
    def captured_head(self) -> EntryUsedAnchorPort | None: ...
    @property
    def through(self) -> EntryUsedAnchorPort | None: ...
    @property
    def held(self) -> object | None: ...
    @property
    def request_sha256(self) -> str: ...
    @property
    def audit(self) -> AuditHead: ...


type EntryUsedAnchorRef = tuple[int, str, str, int]


@dataclass(frozen=True, slots=True)
class EntryUsedNonemptyRecoveryCut:
    source_path: str
    source_after: EntryUsedAnchorRef | None
    source_head: EntryUsedAnchorRef
    core_audit: AuditHead
    request_sha256: str
    paper_ack: tuple[int, int]


@dataclass(frozen=True, slots=True)
class EntryUsedEmptyRecoveryCut:
    """Measured empty source plus actual Core progress FULL; no fictional ACK0."""

    source_path: str
    core_audit: AuditHead
    request_sha256: str


type EntryUsedRecoveryCut = EntryUsedNonemptyRecoveryCut | EntryUsedEmptyRecoveryCut


def _anchor(value: EntryUsedAnchorPort | None) -> EntryUsedAnchorRef | None:
    return (
        None
        if value is None
        else (value.sequence, value.event_id, value.kind, value.audit_sequence)
    )


_SHA256_HEX_LENGTH = 64


def _digest(value: str) -> bool:
    return len(value) == _SHA256_HEX_LENGTH and all(part in "0123456789abcdef" for part in value)


def joined_entry_used_recovery_cut(
    current: EntryUsedGenerationSnapshot,
    snapshot: EntryUsedGenerationSnapshot,
    *,
    page: EntryUsedSourcePage,
    progress: EntryUsedCoreProgressPort | None,
    paper_ack: tuple[int, int] | None,
) -> EntryUsedRecoveryCut:
    """Pure join of original producer references, never financial authority.

    The concrete recovery caller captures the native snapshot BEFORE reading
    Page, retains that Page through P14's actual Core owner, then supplies the
    actual original PAPER ACK. No queried/clock facts or payloads are retained.
    """
    if snapshot != current:
        raise EntryUsedRecoveryHeldError("ENTRY_USED_RECOVERY_GENERATION_CHANGED")
    if progress is None:
        raise EntryUsedRecoveryHeldError("ENTRY_USED_RECOVERY_CORE_PROGRESS_UNAVAILABLE")
    if (
        page.database_path.as_posix() != current.source_path
        or progress.source_path != current.source_path
    ):
        raise EntryUsedRecoveryHeldError("ENTRY_USED_RECOVERY_SOURCE_CHANGED")
    audit = progress.audit
    if (
        audit.database_name != "core.db"
        or type(audit.sequence) is not int
        or audit.sequence <= 0
        or not _digest(audit.row_hash)
        or not _digest(progress.request_sha256)
    ):
        raise EntryUsedRecoveryHeldError("ENTRY_USED_RECOVERY_CORE_AUDIT_UNAVAILABLE")
    after, head = _anchor(page.after_event), _anchor(page.source_head_event)
    if progress.held is not None:
        raise EntryUsedRecoveryHeldError("ENTRY_USED_RECOVERY_SOURCE_HOLE")
    if (
        _anchor(progress.after) != after
        or _anchor(progress.captured_head) != head
        or _anchor(progress.through) != head
    ):
        raise EntryUsedRecoveryHeldError("ENTRY_USED_RECOVERY_CORE_ANCHOR_CHANGED")
    if head is None:
        if (
            page.after_sequence != 0
            or page.through_sequence != 0
            or after is not None
            or page.rows
            or paper_ack is not None
        ):
            raise EntryUsedRecoveryHeldError("ENTRY_USED_RECOVERY_EMPTY_PREFIX_CHANGED")
        return EntryUsedEmptyRecoveryCut(current.source_path, audit, progress.request_sha256)
    if (
        page.after_sequence != (0 if after is None else after[0])
        or page.through_sequence != head[0]
    ):
        raise EntryUsedRecoveryHeldError("ENTRY_USED_RECOVERY_PAGE_PARTIAL")
    if (
        paper_ack is None
        or type(paper_ack[0]) is not int
        or type(paper_ack[1]) is not int
        or paper_ack[0] < head[0]
        or paper_ack[1] < 1
    ):
        raise EntryUsedRecoveryHeldError("ENTRY_USED_RECOVERY_PAPER_ACK_BEHIND")
    return EntryUsedNonemptyRecoveryCut(
        current.source_path, after, head, audit, progress.request_sha256, paper_ack
    )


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

    A successful unrelated receipt cannot clear it. The completion itself has
    no PAPER outbox ordinal. Only a joined current generation and actual
    contiguous source/Core acknowledgment can settle this obligation.
    """

    scope: VenueScope
    last_error: BaseException | None
    generation: EntryUsedGenerationSnapshot
    full_replay_needed: bool = True
    oldest_source_coordinate: None = None
    last_clear: EntryUsedRecoveryCut | None = None


class _CompletionSlot(Protocol):
    completion: EntryUsedCompletion | None

    def retain_completion(self, completion: EntryUsedCompletion) -> None: ...


@dataclass(slots=True)
class EntryUsedCell[T]:
    financial: asyncio.Future[T]
    receiver: EntryUsedReceiver[object]
    clock: Clock
    mark_completion: Callable[[], None]
    completion: EntryUsedCompletion | None = None
    receipt: object | None = None
    financial_error: BaseException | None = None
    error: BaseException | None = None
    retry_error: BaseException | None = None
    observed: bool = False

    def retain_completion(self, completion: EntryUsedCompletion) -> None:
        self.completion = completion
        # The actual owner advances while the original operation is still
        # running, before its financial Future or any auxiliary await publishes.
        self.mark_completion()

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
        cell.retain_completion(EntryUsedCompletion(origin_json, committed, deadline_ns))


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
