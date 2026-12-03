"""Normal-entry management state on the existing Core Writer and audit chain.

The DB deadline bounds admission and observation, not the physical transaction
or an execution command's original horizon. Once retained, a Writer operation
may finish FULL after an observer times out; its own result remains collectable.
This owner grants no send authority and never closes its borrowed Store/Writer.
"""

# ruff: noqa: SLF001 -- Runtime and journal share their original lifecycle within this module.
from __future__ import annotations

import asyncio
import threading
import weakref
from contextlib import asynccontextmanager
from copy import deepcopy
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal, TypedDict, cast, overload

from pydantic import TypeAdapter

from trader.config.keys import PHASE_5_JOURNAL_KEYS
from trader.positions.manager import EventKind, ExecutionAvailability, PositionManager
from trader.positions.native_journal import (
    MANAGEMENT_STATE_ACTION,
    ManagementJournalConflictError,
    ManagementJournalWireError,
    NativeManagementJournal,
    management_record_from_bytes,
)
from trader.store.audit_db import AuditContext, AuditHead, AuditLog
from trader.store.migrate import require_full
from trader.store.repos.position_management import rows_with_heads
from trader_domain.brain_ids import EvidenceRef
from trader_domain.canonical_json import loads_strict
from trader_domain.clock import NS_PER_MS, NS_PER_S
from trader_domain.contract_family import ContractVenue
from trader_domain.manage_vocab import ManageAction
from trader_domain.risk_intent import RiskBook, TradeRef

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Awaitable, Callable
    from decimal import Decimal

    from trader.config.settings import Settings
    from trader.positions.manager import (
        ExchangeClock,
        ExecutionProgress,
        ManagedTrade,
        ManagementEvent,
        ManagementExecutionPort,
        ManagementOpeningFillCut,
        ManagementRecord,
    )
    from trader.store.connection import WriterConnection
    from trader.store.runtime import ExecutionStoreRuntime
    from trader.sys.service.brain_account_context import ContextIdentity, ContextIdentityReader
    from trader.sys.service.paper_execution import NativePaperExecution
    from trader_domain.clock import Clock
    from trader_domain.manage_vocab import TpSlice
    from trader_domain.management_command import ManagementRequest
    from trader_domain.management_horizon import ManagementOperationHorizonV1
    from trader_domain.risk_ports import RiskGate


class _OpeningOptions(TypedDict, total=False):
    opening_fills: ManagementOpeningFillCut
    take_profit: TpSlice


type _JournalResult = (
    bytes
    | tuple[AuditHead, bytes]
    | tuple[str, ...]
    | ContextIdentity
    | NativeManagementAdmission
    | None
)


def _check_busy_code(code: object) -> None:
    if type(code) is not str or code not in {
        "MANAGEMENT_JOURNAL_COMPLETION_UNCOLLECTED",
        "MANAGEMENT_RUNTIME_COMPLETION_UNCOLLECTED",
        "MANAGEMENT_OBSERVATION_COMPLETION_UNCOLLECTED",
    }:
        raise ValueError("closed management BUSY code required")


class NativeManagementBusyError(RuntimeError):
    """A foreign actual job still owns its original collectable outcome."""

    def __init__(
        self,
        code: Literal[
            "MANAGEMENT_JOURNAL_COMPLETION_UNCOLLECTED",
            "MANAGEMENT_RUNTIME_COMPLETION_UNCOLLECTED",
            "MANAGEMENT_OBSERVATION_COMPLETION_UNCOLLECTED",
        ],
    ) -> None:
        _check_busy_code(code)
        self.code = code
        super().__init__(code)


@dataclass(frozen=True, slots=True)
class NativeManagementReviewOutcome:
    """The actual whole-scope intake result, never a fabricated trade snapshot."""

    receipt_document: bytes
    receipt_record_ref: EvidenceRef

    def __post_init__(self) -> None:
        if type(self.receipt_document) is not bytes:
            raise TypeError("immutable actual intake receipt bytes required")
        TypeAdapter(EvidenceRef).validate_python(self.receipt_record_ref, strict=True)


type _ManagementResult = ManagementRecord | NativeManagementReviewOutcome
_REVIEW_CALL_KEY_LENGTH = 3


def _observe[T](task: asyncio.Task[T]) -> None:
    if not task.cancelled():
        task.exception()


async def join_management_original[T](job: asyncio.Task[T]) -> T:
    """Collect the supplied original child despite repeated observer cancellation.

    No Task, replacement operation or clock bound is created here. The child
    keeps its original deadline and physical fate. Callers retain their original
    error and identity-retire only this captured child/key in their own slot.
    """
    while not job.done():
        try:
            await asyncio.shield(job)
        except asyncio.CancelledError:
            continue
        except BaseException:
            if not job.done():
                raise
    return job.result()


def _states(
    writer: WriterConnection, clock: Clock
) -> tuple[tuple[AuditHead, bytes, ManagementRecord], ...]:
    previous: dict[str, ManagementRecord] = {}
    found: list[tuple[AuditHead, bytes, ManagementRecord]] = []
    for head, action, document in rows_with_heads(
        writer, clock, prefix="execution.position-management."
    ):
        if action != MANAGEMENT_STATE_ACTION:
            raise ManagementJournalWireError("unknown management journal action")
        record = management_record_from_bytes(document)
        prior = previous.get(record.trade.trade_ref)
        if record.revision != (0 if prior is None else prior.revision + 1):
            raise ManagementJournalWireError("management journal revision sequence changed")
        if prior is not None and record.trade != prior.trade:
            raise ManagementJournalWireError("management journal frozen trade changed")
        previous[record.trade.trade_ref] = record
        found.append((head, document, record))
    return tuple(found)


def _saved(writer: WriterConnection, clock: Clock, trade_ref: str) -> bytes | None:
    found: bytes | None = None
    for _head, document, record in _states(writer, clock):
        if record.trade.trade_ref == trade_ref:
            found = document
    return found


def management_record_ref(head: AuditHead) -> str:
    """Render actual row metadata as EvidenceRef DATA, never as an approval."""
    return f"{head.database_name}:{head.sequence}:{head.row_hash}"


def _governing(record: ManagementRecord) -> tuple[object, ...]:
    state = record.state
    return (
        record.trade,
        record.trade.profile.side,
        state.state_ver,
        state.quantity,
        state.stop,
        state.tp_filled,
        state.exchange_trail_placed,
        state.hard_deadline_ns,
        record.closed,
        record.wind_down,
        record.availability,
    )


def _pending(command: ManagementRequest, record: ManagementRecord) -> None:
    entry = record.trade.entry
    intent = command.intent
    if (
        record.trade.trade_ref != intent.trade_ref
        or entry.book is not intent.book
        or entry.venue is not intent.venue
        or entry.symbol != intent.symbol
        or entry.reference_symbol != intent.reference_symbol
    ):
        raise ManagementJournalConflictError("MANAGEMENT_PENDING_SCOPE_CHANGED")
    pending = next(
        (item for item in record.pending if item.command.intent.intent_id == intent.intent_id), None
    )
    if pending is None:
        reason = (
            "MANAGEMENT_ALREADY_COMPLETED"
            if intent.intent_id in record.completed_ids
            else "MANAGEMENT_NOT_PENDING"
        )
        raise ManagementJournalConflictError(reason)
    if pending.command != command:
        raise ManagementJournalConflictError("MANAGEMENT_PENDING_COMMAND_CHANGED")
    if (
        record.state.state_ver != command.state_ver
        or record.availability is not ExecutionAvailability.ACTIVE
        or (record.closed and command.step.action is not ManageAction.CANCEL_ENTRY)
    ):
        raise ManagementJournalConflictError("MANAGEMENT_PENDING_STATE_CHANGED")


class NativeManagementAdmission:
    """One issued operation's revocable admission, never a second state view.

    Only the original Core callback installs this object. Its row/command are
    immutable origin DATA; currentness comes from the SAME owner's governing
    writes revoking the object before their FULL can become visible.

    ``claim`` linearizes acceptance of one already retained physical attempt,
    under the same short metadata lock as issuance/revocation. It is not a FULL,
    an ACK, a NOT_SENT proof or atomicity between Core and PAPER databases.
    The physical owner must put it at its final pre-effect admission point and
    retain the original task/result/debt after acceptance. No I/O may run while
    this metadata lock is held. Existing status/outcome reads do not call it.
    """

    def __init__(  # noqa: PLR0913 -- Retain the actual issued origin and original task association, not a replacement DTO.
        self,
        owner: NativeManagementJournalOwner,
        runtime: NativeManagementRuntime,
        *,
        parent: asyncio.Task[object],
        child: asyncio.Task[object],
        command: ManagementRequest,
        reference: str,
        document: bytes,
        record: ManagementRecord,
        measured: ContextIdentity,
    ) -> None:
        self._owner, self._runtime = owner, runtime
        self._parent, self._child = parent, child
        self._command, self._reference = command, reference
        self._document, self._record = document, record
        self._measured = measured
        self._revoked = self._retired = False
        self._operation: object | None = None

    def _require_locked(self, caller: asyncio.Task[object]) -> None:
        owner, runtime = self._owner, self._runtime
        if (
            owner._admission is not self
            or self._revoked
            or self._retired
            or owner._closed
            or runtime._closed
            or runtime._owner is not owner
            or runtime._job is not self._parent
            or caller is not self._child
            or self._parent.done()
            or self._parent.cancelling()
            or self._child.done()
            or self._child.cancelling()
        ):
            raise ManagementJournalConflictError("MANAGEMENT_ADMISSION_UNAVAILABLE")
        # measure() was done by this admission's original Core Writer callback,
        # outside its transaction. No filesystem read occurs on Core/PAPER here.
        owner._original_horizon(self._command, self._measured)

    def require_current(self, *, caller: asyncio.Task[object]) -> None:
        """Check NEW action admission without Task lookup, I/O or a renewed cap."""
        with self._owner._admission_lock:
            self._require_locked(caller)

    def claim(self, operation: object, *, caller: asyncio.Task[object]) -> None:
        """Accept only this one actual retained physical operation at its gate.

        Revocation before this metadata point refuses admission. Revocation
        afterward never supplies a fate: the physical owner still observes its
        original task/FULL. Another operation cannot reuse this acceptance.
        """
        if operation is None:
            raise ManagementJournalConflictError("MANAGEMENT_ACTUAL_OPERATION_REQUIRED")
        with self._owner._admission_lock:
            self._require_locked(caller)
            if self._operation is not None and self._operation is not operation:
                raise ManagementJournalConflictError("MANAGEMENT_OPERATION_ALREADY_CLAIMED")
            self._operation = operation

    def release(self) -> None:
        """Retire this exact admission after original physical cleanup.

        The original owner calls this after its actual retained operation is
        terminal, including errors. It does not change command fate or either
        ledger. A late finally cannot clear a later admission.
        """
        with self._owner._admission_lock:
            self._retired = True
            if self._owner._admission is self:
                self._owner._admission = None


class NativeManagementJournalOwner:
    """One retained async job over the original Core Writer's own executor.

    Same-key observers collect the original operation; a different operation is
    BUSY until that outcome is observed. No lock spans a Writer wait or I/O.
    close stops admission and retains cleanup if its observing caller cancels.
    """

    def __init__(
        self,
        settings: Settings,
        store: ExecutionStoreRuntime,
        *,
        identity: ContextIdentityReader | None = None,
    ) -> None:
        registered = tuple(
            key for key in PHASE_5_JOURNAL_KEYS if key.name == "exec.journal.db_timeout_ms"
        )
        if len(registered) != 1:
            raise ValueError("MANAGEMENT_REGISTERED_JOURNAL_WAIT_REQUIRED")
        wait = settings.get(registered[0])
        if type(wait) is not int or wait <= 0:
            raise ValueError("MANAGEMENT_REGISTERED_JOURNAL_WAIT_REQUIRED")
        snapshot = store.health_snapshot()
        if snapshot is None:
            raise RuntimeError("MANAGEMENT_CORE_WRITER_UNAVAILABLE")
        self._store, self._clock, self._writer = store, snapshot[0], snapshot[1]
        self._wait_ms = wait
        self._identity = identity
        self._loop = asyncio.get_running_loop()
        self._job: asyncio.Task[_JournalResult] | None = None
        self._key: tuple[object, ...] | None = None
        self._caller: asyncio.Task[object] | None = None
        self._closed = False
        self._cleanup: asyncio.Task[None] | None = None
        self._admission_lock = threading.Lock()
        self._admission: NativeManagementAdmission | None = None
        self._native_execution: weakref.ReferenceType[NativePaperExecution] | None = None

    def bind_native_execution(self, execution: NativePaperExecution) -> None:
        """Share the paired PAPER owner's existing turn; never create a financial task."""
        self._same_loop()
        if (
            execution._management is None
            or execution._management._owner is not self
            or execution._origin.store is not self._store
            or execution._loop is not self._loop
        ):
            raise RuntimeError("MANAGEMENT_PAIRED_NATIVE_EXECUTION_REQUIRED")
        if self._native_execution is not None and self._native_execution() is not execution:
            raise RuntimeError("MANAGEMENT_NATIVE_EXECUTION_OWNER_CHANGED")
        self._native_execution = weakref.ref(execution)

    @asynccontextmanager
    async def native_sequence(self) -> AsyncIterator[None]:
        """Retain actual operation ownership, with no mutex held across I/O."""
        if self._native_execution is None:
            yield
            return
        execution = self._native_execution()
        if execution is None:
            raise RuntimeError("MANAGEMENT_NATIVE_EXECUTION_RELEASED")
        async with execution._operation_turn():
            yield

    def _same_loop(self) -> None:
        if asyncio.get_running_loop() is not self._loop:
            raise RuntimeError("MANAGEMENT_LOOP_CHANGED")

    def _admit(self, deadline_ns: int) -> None:
        snapshot = self._store.health_snapshot()
        if snapshot is None or snapshot[0] is not self._clock or snapshot[1] is not self._writer:
            raise RuntimeError("MANAGEMENT_CORE_WRITER_UNAVAILABLE")
        self._remaining(deadline_ns)

    def _remaining(self, deadline_ns: int) -> float:
        now = self._clock.monotonic_ns()
        if type(deadline_ns) is not int or deadline_ns <= 0 or type(now) is not int or now < 0:
            raise ValueError("MANAGEMENT_ORIGINAL_JOURNAL_DEADLINE_REQUIRED")
        if now >= deadline_ns:
            raise TimeoutError("MANAGEMENT_JOURNAL_OBSERVATION_EXPIRED")
        return min(deadline_ns - now, self._wait_ms * NS_PER_MS) / NS_PER_S

    def _retire(self, job: asyncio.Task[_JournalResult], key: tuple[object, ...] | None) -> None:
        if self._job is job and self._key == key:
            self._job = self._key = self._caller = None

    @overload
    async def _run(
        self,
        key: tuple[object, ...],
        operation: Callable[[WriterConnection], NativeManagementAdmission],
        deadline_ns: int,
    ) -> NativeManagementAdmission: ...

    @overload
    async def _run(
        self,
        key: tuple[object, ...],
        operation: Callable[[WriterConnection], bytes | None],
        deadline_ns: int,
    ) -> bytes | None: ...

    @overload
    async def _run(
        self,
        key: tuple[object, ...],
        operation: Callable[[WriterConnection], tuple[str, ...]],
        deadline_ns: int,
    ) -> tuple[str, ...]: ...

    @overload
    async def _run(
        self,
        key: tuple[object, ...],
        operation: Callable[[WriterConnection], tuple[AuditHead, bytes]],
        deadline_ns: int,
    ) -> tuple[AuditHead, bytes]: ...

    @overload
    async def _run(
        self,
        key: tuple[object, ...],
        operation: Callable[[WriterConnection], ContextIdentity],
        deadline_ns: int,
        *,
        after_collect: Callable[[ContextIdentity], None],
    ) -> ContextIdentity: ...

    async def _run(
        self,
        key: tuple[object, ...],
        operation: Callable[[WriterConnection], _JournalResult],
        deadline_ns: int,
        *,
        after_collect: Callable[[ContextIdentity], None] | None = None,
    ) -> _JournalResult:
        self._same_loop()
        if type(deadline_ns) is not int or deadline_ns <= 0:
            raise ValueError("MANAGEMENT_ORIGINAL_JOURNAL_DEADLINE_REQUIRED")
        if self._closed:
            raise RuntimeError("MANAGEMENT_JOURNAL_CLOSED")
        if self._job is None:
            self._admit(deadline_ns)
            self._key = key
            self._caller = asyncio.current_task()
            self._job = self._loop.create_task(self._writer.run(operation), eager_start=False)
            self._job.add_done_callback(_observe)
        elif self._key != key:
            raise NativeManagementBusyError("MANAGEMENT_JOURNAL_COMPLETION_UNCOLLECTED")
        job, captured_key = self._job, self._key
        if not job.done():
            async with asyncio.timeout(self._remaining(deadline_ns)):
                try:
                    await asyncio.shield(job)
                except Exception:
                    if not job.done():
                        raise
                    # Retrieve the original error below, retiring only this job.
        try:
            result = job.result()
            if after_collect is not None:
                after_collect(cast("ContextIdentity", result))
            return result
        finally:
            self._retire(job, captured_key)

    def _measured_identity(self) -> ContextIdentity:
        if self._identity is None:
            raise RuntimeError("MANAGEMENT_CONTEXT_IDENTITY_UNAVAILABLE")
        # The callback runs on the SAME existing Writer worker, before entering
        # its transaction or snapshot. No native filesystem I/O runs on Core.
        return self._identity.measure()

    def _original_horizon(self, command: ManagementRequest, measured: ContextIdentity) -> None:
        horizon = command.operation_horizon
        if (
            horizon is None
            or horizon.remaining_ns(
                monotonic_ns=self._clock.monotonic_ns(),
                boot_id=measured.boot_id,
                time_namespace=measured.time_namespace,
            )
            is None
        ):
            raise ManagementJournalConflictError("MANAGEMENT_ORIGINAL_HORIZON_UNAVAILABLE")

    async def capture_pending(
        self, command: ManagementRequest, *, journal_deadline_ns: int
    ) -> tuple[AuditHead, bytes]:
        """Capture actual current pending DATA; collection is not send authority."""
        captured = deepcopy(command)

        def capture(writer: WriterConnection) -> tuple[AuditHead, bytes]:
            measured = self._measured_identity()
            with writer.transaction():
                states = _states(writer, self._clock)
                found = next(
                    (
                        item
                        for item in reversed(states)
                        if item[2].trade.trade_ref == captured.intent.trade_ref
                    ),
                    None,
                )
                if found is None:
                    raise ManagementJournalConflictError("MANAGEMENT_NOT_PENDING")
                head, document, record = found
                _pending(captured, record)
                self._original_horizon(captured, measured)
                return head, document

        return await self._run(
            ("capture", captured, journal_deadline_ns), capture, journal_deadline_ns
        )

    async def recheck_pending(
        self,
        command: ManagementRequest,
        core_record_ref: str,
        *,
        journal_deadline_ns: int,
    ) -> None:
        """Recheck Core facts for a new action, without changing either ledger.

        The actual Paper caller resolves existing status/completion first. This
        check is not a Paper admission or atomicity across the two databases.
        """
        captured = deepcopy(command)
        reference = TypeAdapter(EvidenceRef).validate_python(core_record_ref, strict=True)

        def recheck(writer: WriterConnection) -> ContextIdentity:
            measured = self._measured_identity()
            with writer.transaction():
                states = _states(writer, self._clock)
                original = next(
                    (item for item in states if management_record_ref(item[0]) == reference), None
                )
                current = next(
                    (
                        item
                        for item in reversed(states)
                        if item[2].trade.trade_ref == captured.intent.trade_ref
                    ),
                    None,
                )
                if original is None or current is None:
                    raise ManagementJournalConflictError("MANAGEMENT_ORIGINAL_ROW_UNAVAILABLE")
                _pending(captured, original[2])
                _pending(captured, current[2])
                if _governing(original[2]) != _governing(current[2]):
                    raise ManagementJournalConflictError("MANAGEMENT_GOVERNING_FACTS_CHANGED")
                self._original_horizon(captured, measured)
                return measured

        await self._run(
            ("recheck", captured, reference, journal_deadline_ns),
            recheck,
            journal_deadline_ns,
            after_collect=lambda measured: self._original_horizon(captured, measured),
        )

    async def read_state(self, trade_ref: str, *, deadline_ns: int) -> bytes | None:
        TypeAdapter(TradeRef).validate_python(trade_ref, strict=True)
        return await self._run(
            ("read", trade_ref, deadline_ns),
            lambda writer: _saved(writer, self._clock, trade_ref),
            deadline_ns,
        )

    async def read_recovery_refs(
        self,
        *,
        book: RiskBook,
        segment: ContractVenue,
        deadline_ns: int,
    ) -> tuple[str, ...]:
        async with self.native_sequence():
            return await self._read_recovery_refs_current(
                book=book, segment=segment, deadline_ns=deadline_ns
            )

    async def _read_recovery_refs_current(
        self,
        *,
        book: RiskBook,
        segment: ContractVenue,
        deadline_ns: int,
    ) -> tuple[str, ...]:
        """Derive open/pending refs from the SAME audited latest Core states.

        A closed record with pending outcomes remains included even if its symbol
        left the current watchlist. Positions and Covers are not its index or an
        admission. The actual native book/listing segment bounds this DATA read.
        """
        if type(book) is not RiskBook or type(segment) is not ContractVenue:
            raise TypeError("native recovery book and listing segment required")

        def read(writer: WriterConnection) -> tuple[str, ...]:
            latest: dict[str, ManagementRecord] = {}
            for _head, _document, record in _states(writer, self._clock):
                latest[record.trade.trade_ref] = record
            return tuple(
                sorted(
                    reference
                    for reference, record in latest.items()
                    if record.trade.entry.book is book
                    and record.trade.entry.instrument_key.segment is segment
                    and (
                        record.pending
                        or not record.closed
                        or (
                            book is RiskBook.PAPER
                            and record.external_fills is not None
                            and bool(record.external_fills.unresolved_take_profits)
                        )
                    )
                )
            )

        try:
            return await self._run(("recovery-refs", book, segment, deadline_ns), read, deadline_ns)
        except BaseException as original:
            # An observing timeout must not strand this caller's own READ behind
            # the next generation. A foreign BUSY keeps its original owner.
            if self._caller is asyncio.current_task():
                try:
                    await self.drain_original()
                except BaseException as physical:
                    if physical is original:
                        raise
                    raise BaseExceptionGroup(
                        "management refs and original Writer operation failed", [original, physical]
                    ) from None
            raise

    async def admit_pending(
        self,
        command: ManagementRequest,
        core_record_ref: str,
        *,
        runtime: NativeManagementRuntime,
        financial_task: asyncio.Task[object],
        journal_deadline_ns: int,
    ) -> NativeManagementAdmission:
        """Issue one admission inside the actual original-row validation job.

        Call only for a new physical attempt after resolving existing status.
        ``runtime`` is the adapter's actual bound runtime, not a boolean grant.
        No PAPER/venue lock may span this existing Core Writer wait.
        """
        self._same_loop()
        child, parent = asyncio.current_task(), financial_task
        if (
            runtime._owner is not self
            or runtime._closed
            or runtime._job is not parent
            or parent.done()
            or child is None
        ):
            raise ManagementJournalConflictError("MANAGEMENT_FINANCIAL_OPERATION_REQUIRED")
        captured = deepcopy(command)
        reference = TypeAdapter(EvidenceRef).validate_python(core_record_ref, strict=True)

        def admit(writer: WriterConnection) -> NativeManagementAdmission:
            measured = self._measured_identity()
            with writer.transaction():
                states = _states(writer, self._clock)
                original = next(
                    (item for item in states if management_record_ref(item[0]) == reference), None
                )
                current = next(
                    (
                        item
                        for item in reversed(states)
                        if item[2].trade.trade_ref == captured.intent.trade_ref
                    ),
                    None,
                )
                if original is None or current is None:
                    raise ManagementJournalConflictError("MANAGEMENT_ORIGINAL_ROW_UNAVAILABLE")
                _pending(captured, original[2])
                _pending(captured, current[2])
                if _governing(original[2]) != _governing(current[2]):
                    raise ManagementJournalConflictError("MANAGEMENT_GOVERNING_FACTS_CHANGED")
                self._original_horizon(captured, measured)
                with self._admission_lock:
                    if (
                        self._closed
                        or runtime._closed
                        or runtime._job is not parent
                        or parent.done()
                        or parent.cancelling()
                        or child.done()
                        or child.cancelling()
                    ):
                        raise ManagementJournalConflictError(
                            "MANAGEMENT_FINANCIAL_OPERATION_REQUIRED"
                        )
                    prior = self._admission
                    if prior is not None:
                        if (
                            prior._parent is not parent
                            or prior._child is not child
                            or prior._command != captured
                            or prior._reference != reference
                        ):
                            raise ManagementJournalConflictError("MANAGEMENT_ADMISSION_UNCOLLECTED")
                        prior._require_locked(child)
                        return prior
                    issued = NativeManagementAdmission(
                        self,
                        runtime,
                        parent=parent,
                        child=child,
                        command=captured,
                        reference=reference,
                        document=original[1],
                        record=original[2],
                        measured=measured,
                    )
                    # Publish BEFORE this callback returns/collection awaits.
                    # The lock covers only metadata, never transaction I/O.
                    self._admission = issued
                    return issued

        admission = await self._run(
            ("admit", captured, reference, runtime, parent, child, journal_deadline_ns),
            admit,
            journal_deadline_ns,
        )
        admission.require_current(caller=child)
        return admission

    def _revoke_governing(self, supplied: ManagementRecord) -> None:
        """One validated writer's metadata change, before its FULL visibility."""
        with self._admission_lock:
            admission = self._admission
            if admission is None or admission._command.intent.trade_ref != supplied.trade.trade_ref:
                return
            try:
                _pending(admission._command, supplied)
            except ManagementJournalConflictError:
                admission._revoked = True
            else:
                if _governing(admission._record) != _governing(supplied):
                    admission._revoked = True

    def _retire_financial(self, job: asyncio.Task[object]) -> None:
        with self._admission_lock:
            admission = self._admission
            if admission is not None and admission._parent is job:
                admission._revoked = True
                # A claimed physical attempt retains its own terminal cleanup.
                # Parent completion alone is not a NOT_SENT/physical-fate proof.
                if admission._operation is None:
                    admission._retired = True
                    self._admission = None

    def _append_state(
        self, writer: WriterConnection, expected_revision: int | None, document: bytes
    ) -> AuditHead:
        """The SAME state CAS/append inside an already owned original FULL.

        No transaction or worker is created here. Intake can append its actual
        receipt and this exact state/pending in the same original transaction.
        """
        if not writer.transaction_active:
            raise ManagementJournalConflictError("MANAGEMENT_ORIGINAL_FULL_REQUIRED")
        if type(document) is not bytes:
            raise TypeError("immutable management journal bytes required")
        supplied = management_record_from_bytes(document)
        if expected_revision is None:
            if supplied.revision != 0:
                raise ValueError("a new management trade starts at revision0")
        elif (
            type(expected_revision) is not int
            or expected_revision < 0
            or supplied.revision != expected_revision + 1
        ):
            raise ValueError("a management commit advances exactly one revision")
        saved = _saved(writer, self._clock, supplied.trade.trade_ref)
        previous = None if saved is None else management_record_from_bytes(saved)
        actual = None if previous is None else previous.revision
        if actual != expected_revision:
            raise ManagementJournalConflictError("actual Core journal revision changed")
        if previous is not None and previous.trade != supplied.trade:
            raise ValueError("frozen normal-entry trade changed")
        # A failed/uncertain FULL may leave this admission revoked. That
        # is a visible held attempt, not a new fate or automatic retry.
        self._revoke_governing(supplied)
        return AuditLog(writer, self._clock).append_pending(
            MANAGEMENT_STATE_ACTION,
            loads_strict(document),
            AuditContext("SYSTEM", "execution.position-management", supplied.trade.entry.book),
            input_ref=supplied.event_ref,
        )

    async def write_state(
        self, expected_revision: int | None, document: bytes, *, deadline_ns: int
    ) -> None:
        if type(document) is not bytes:
            raise TypeError("immutable management journal bytes required")
        supplied = management_record_from_bytes(document)
        if expected_revision is None:
            if supplied.revision != 0:
                raise ValueError("a new management trade starts at revision0")
        elif (
            type(expected_revision) is not int
            or expected_revision < 0
            or supplied.revision != expected_revision + 1
        ):
            raise ValueError("a management commit advances exactly one revision")

        def write(writer: WriterConnection) -> None:
            require_full(writer)
            with writer.transaction():
                self._append_state(writer, expected_revision, document)

        await self._run(("write", expected_revision, document, deadline_ns), write, deadline_ns)

    async def _drain(self) -> None:
        job, key = self._job, self._key
        if job is not None:
            try:
                try:
                    await asyncio.shield(job)
                except BaseException as original:
                    try:
                        await join_management_original(job)
                    except BaseException as physical:
                        if physical is original:
                            raise
                        raise BaseExceptionGroup(
                            "journal drain caller and original Writer operation failed",
                            [original, physical],
                        ) from None
                    raise
            finally:
                # Repeated cancellation cannot expose a live Writer as free.
                # A different current child/key remains with its actual owner.
                if job.done():
                    self._retire(job, key)

    async def drain_original(self) -> None:
        """Lifecycle-only: finish this actual caller's retained Writer operation.

        The logical manager uses this only after its coroutine has exited. No
        different caller's operation or bytes become the current call's result.
        Ordinary admission stays open, and the borrowed resources stay owned.
        """
        self._same_loop()
        if self._job is not None and self._caller is not asyncio.current_task():
            raise RuntimeError("MANAGEMENT_ORIGINAL_OPERATION_OWNED_ELSEWHERE")
        await self._drain()

    async def close(self) -> None:
        """Observe actual completion; never close the borrowed Writer or Store."""
        self._same_loop()
        self._closed = True
        if self._cleanup is None:
            self._cleanup = self._loop.create_task(self._drain(), eager_start=False)
            self._cleanup.add_done_callback(_observe)
        await asyncio.shield(self._cleanup)

    @property
    def uncollected(self) -> bool:
        return self._job is not None

    @property
    def pending(self) -> bool:
        return self._job is not None and not self._job.done()

    @property
    def release_ready(self) -> bool:
        with self._admission_lock:
            physical_retired = self._admission is None
        return (
            self._closed
            and self._job is None
            and self._cleanup is not None
            and self._cleanup.done()
            and physical_retired
        )


class NativeManagementRuntime:
    """Retain one financial call and one observation of the same PositionManager.

    This runtime takes ownership of the supplied journal owner. The composition
    root must stop using that owner's public journal methods directly. Physical
    draining additionally checks the actual initiating Task, so an unrelated
    caller's completion is never collected as this logical operation's outcome.
    Different observation delivery is BUSY, without an in-memory queue: its
    actual durable source retains it for explicit redelivery. Native shortening
    still requires an actual durable source/advice identity before an API exists.
    """

    def __init__(
        self,
        *,
        journal_owner: NativeManagementJournalOwner,
        clock: ExchangeClock,
        risk: RiskGate,
        execution: ManagementExecutionPort,
        stop_interval_ns: int,
    ) -> None:
        journal_owner._same_loop()
        if journal_owner.uncollected or journal_owner._closed:
            raise RuntimeError("MANAGEMENT_RUNTIME_OWNER_BUSY_OR_CLOSED")
        self._owner = journal_owner
        self._manager = PositionManager(
            clock=clock,
            risk=risk,
            execution=execution,
            journal=NativeManagementJournal(journal_owner),
            stop_interval_ns=stop_interval_ns,
        )
        self._job: asyncio.Task[_ManagementResult] | None = None
        self._key: tuple[object, ...] | None = None
        self._observation_job: asyncio.Task[ManagementRecord] | None = None
        self._observation_key: tuple[object, ...] | None = None
        self._closed = False
        self._cleanup: asyncio.Task[None] | None = None

    async def _finish_original(self) -> None:
        if self._owner._job is None or self._owner._caller is asyncio.current_task():
            await self._owner.drain_original()

    async def _invoke_financial[T: _ManagementResult](
        self, operation: Callable[[], Awaitable[T]]
    ) -> T:
        async with self._owner.native_sequence():
            return await self._invoke(operation)

    async def _invoke[T: _ManagementResult](self, operation: Callable[[], Awaitable[T]]) -> T:
        try:
            result = await operation()
        except BaseException as original:
            try:
                await self._finish_original()
            except BaseException as physical:
                if physical is original:
                    raise
                raise BaseExceptionGroup(
                    "management call and original Writer operation failed", [original, physical]
                ) from None
            raise
        else:
            await self._finish_original()
            return result

    def _retire(self, job: asyncio.Task[object], key: tuple[object, ...] | None) -> None:
        self._owner._retire_financial(job)
        if self._job is job and self._key == key:
            self._job = self._key = None

    def _retire_observation(
        self, job: asyncio.Task[ManagementRecord], key: tuple[object, ...] | None
    ) -> None:
        if self._observation_job is job and self._observation_key == key:
            self._observation_job = self._observation_key = None

    def original_journal_deadline_ns(self) -> int:
        """Actual active financial call metadata, without new timing authority."""
        self.original_financial_task()
        key = self._key
        if key is None:
            raise RuntimeError("MANAGEMENT_ORIGINAL_CALL_CONTEXT_UNAVAILABLE")
        deadline = key[2]
        if type(deadline) is not int or deadline <= 0:
            raise ValueError("MANAGEMENT_ORIGINAL_JOURNAL_DEADLINE_REQUIRED")
        return deadline

    def original_financial_task(self) -> asyncio.Task[object]:
        """Capture the existing financial caller before its retained child starts."""
        self._owner._same_loop()
        job = self._job
        caller = asyncio.current_task()
        if caller is None:
            raise RuntimeError("MANAGEMENT_ORIGINAL_CALL_CONTEXT_UNAVAILABLE")
        if job is None:
            raise RuntimeError("MANAGEMENT_ORIGINAL_CALL_CONTEXT_UNAVAILABLE")
        if caller is not job or self._key is None:
            raise RuntimeError("MANAGEMENT_ORIGINAL_CALL_CONTEXT_UNAVAILABLE")
        return job

    async def _call[T: _ManagementResult](
        self,
        key: tuple[object, ...],
        operation: Callable[[], Awaitable[T]] | None,
        journal_deadline_ns: int,
    ) -> T:
        self._owner._same_loop()
        if type(journal_deadline_ns) is not int or journal_deadline_ns <= 0:
            raise ValueError("MANAGEMENT_ORIGINAL_JOURNAL_DEADLINE_REQUIRED")
        if self._closed:
            raise RuntimeError("MANAGEMENT_RUNTIME_CLOSED")
        if self._job is None:
            if operation is None:
                raise NativeManagementBusyError("MANAGEMENT_RUNTIME_COMPLETION_UNCOLLECTED")
            self._owner._admit(journal_deadline_ns)
            self._key = key
            self._job = self._owner._loop.create_task(
                self._invoke_financial(operation), eager_start=False
            )
            self._job.add_done_callback(_observe)
        elif self._key != key:
            raise NativeManagementBusyError("MANAGEMENT_RUNTIME_COMPLETION_UNCOLLECTED")
        job, captured_key = self._job, self._key
        if not job.done():
            async with asyncio.timeout(self._owner._remaining(journal_deadline_ns)):
                try:
                    await asyncio.shield(job)
                except Exception:
                    if not job.done():
                        raise
        try:
            # The exact original key owns this closed result type. This is a
            # typing bridge for the ONE slot, not a record/answer conversion.
            return cast("T", job.result())
        finally:
            self._retire(job, captured_key)

    async def collect_review_intake(self, descriptor: object) -> NativeManagementReviewOutcome:
        """Collect exactly the retained normalized intake, without a new callback/bound."""
        key = self._key
        if (
            self._job is None
            or key is None
            or len(key) != _REVIEW_CALL_KEY_LENGTH
            or key[0] != "review-intake"
            or key[1] != descriptor
            or type(key[2]) is not int
        ):
            raise NativeManagementBusyError("MANAGEMENT_RUNTIME_COMPLETION_UNCOLLECTED")
        result: NativeManagementReviewOutcome = await self._call(key, None, key[2])
        if type(result) is not NativeManagementReviewOutcome:
            raise RuntimeError("MANAGEMENT_REVIEW_ORIGINAL_OUTCOME_TYPE_CHANGED")
        return result

    async def dispatch_prepared(
        self,
        trade_ref: str,
        event_ref: str,
        intent_ids: tuple[str, ...],
        *,
        journal_deadline_ns: int,
    ) -> ManagementRecord:
        """Original NEW same-FULL IDs, in existing order, within the actual financial task.

        Existing receipt delivery uses recover/status first instead. The normal
        intake owns this same _call across FULL and first-send, so another
        recovery cannot attempt these IDs in that admission gap.
        """

        async def dispatch() -> ManagementRecord:
            record = await self._manager.snapshot_async(
                trade_ref, journal_deadline_ns=journal_deadline_ns
            )
            for intent_id in intent_ids:
                pending = self._manager._pending(record, intent_id)
                if pending is not None and pending.command.event_ref != event_ref:
                    raise ManagementJournalConflictError(
                        "MANAGEMENT_PREPARED_ORIGINAL_EVENT_CHANGED"
                    )
                record = await self._manager._send_decided(
                    record, intent_id, journal_deadline_ns=journal_deadline_ns
                )
            return record

        if asyncio.current_task() is self._job:
            self.original_financial_task()
            return await dispatch()
        # An outside invocation is already a durable/redelivered request, not
        # proof of NEW FULL ownership. Resolve actual status before any Risk.
        return await self._call(
            ("dispatch-prepared", (trade_ref, event_ref, intent_ids), journal_deadline_ns),
            lambda: self._manager.recover(trade_ref, journal_deadline_ns=journal_deadline_ns),
            journal_deadline_ns,
        )

    async def _observe_call(
        self,
        key: tuple[object, ...],
        operation: Callable[[], Awaitable[ManagementRecord]],
        journal_deadline_ns: int,
    ) -> ManagementRecord:
        self._owner._same_loop()
        if type(journal_deadline_ns) is not int or journal_deadline_ns <= 0:
            raise ValueError("MANAGEMENT_ORIGINAL_JOURNAL_DEADLINE_REQUIRED")
        if self._closed:
            raise RuntimeError("MANAGEMENT_RUNTIME_CLOSED")
        if self._observation_job is None:
            self._owner._admit(journal_deadline_ns)
            self._observation_key = key
            self._observation_job = self._owner._loop.create_task(
                self._invoke(operation), eager_start=False
            )
            self._observation_job.add_done_callback(_observe)
        elif self._observation_key != key:
            raise NativeManagementBusyError("MANAGEMENT_OBSERVATION_COMPLETION_UNCOLLECTED")
        job, captured_key = self._observation_job, self._observation_key
        if not job.done():
            async with asyncio.timeout(self._owner._remaining(journal_deadline_ns)):
                try:
                    await asyncio.shield(job)
                except Exception:
                    if not job.done():
                        raise
        try:
            return job.result()
        finally:
            self._retire_observation(job, captured_key)

    async def open(
        self,
        trade: ManagedTrade,
        *,
        journal_deadline_ns: int,
        opening_fills: ManagementOpeningFillCut | None = None,
        take_profit: TpSlice | None = None,
    ) -> ManagementRecord:
        captured, cut, target = deepcopy((trade, opening_fills, take_profit))
        options: _OpeningOptions = {}
        if cut is not None:
            options["opening_fills"] = cut
        if target is not None:
            options["take_profit"] = target
        key: tuple[object, ...] = ("open", captured, journal_deadline_ns)
        if options:
            key = (*key, cut, target)
        return await self._call(
            key,
            lambda: self._manager.open(
                captured,
                journal_deadline_ns=journal_deadline_ns,
                **options,
            ),
            journal_deadline_ns,
        )

    async def handle(
        self,
        event: ManagementEvent,
        *,
        journal_deadline_ns: int,
        operation_horizon: ManagementOperationHorizonV1 | None = None,
    ) -> ManagementRecord:
        captured = deepcopy(event)
        return await self._call(
            ("handle", captured, journal_deadline_ns, operation_horizon),
            lambda: self._manager.handle(
                captured,
                journal_deadline_ns=journal_deadline_ns,
                operation_horizon=operation_horizon,
            ),
            journal_deadline_ns,
        )

    async def recover(self, trade_ref: str, *, journal_deadline_ns: int) -> ManagementRecord:
        return await self._call(
            ("recover", trade_ref, journal_deadline_ns),
            lambda: self._manager.recover(trade_ref, journal_deadline_ns=journal_deadline_ns),
            journal_deadline_ns,
        )

    async def observe_external_fills(
        self,
        trade_ref: str,
        cut: ManagementOpeningFillCut,
        *,
        take_profit: TpSlice | None = None,
        journal_deadline_ns: int,
    ) -> ManagementRecord:
        """Observe the same cumulative external-fill FULL through the retained slot."""
        captured, target = deepcopy((cut, take_profit))
        return await self._observe_call(
            ("external_fills", trade_ref, captured, target, journal_deadline_ns),
            lambda: self._manager.observe_external_fills(
                trade_ref,
                captured,
                take_profit=target,
                journal_deadline_ns=journal_deadline_ns,
            ),
            journal_deadline_ns,
        )

    async def filled(
        self,
        trade_ref: str,
        *,
        sequence: int,
        event_ref: str,
        quantity: Decimal,
        take_profit: TpSlice | None = None,
        journal_deadline_ns: int,
    ) -> ManagementRecord:
        """Apply the original owned fill; BUSY requires durable source redelivery."""
        return await self._observe_call(
            ("filled", trade_ref, sequence, event_ref, quantity, take_profit, journal_deadline_ns),
            lambda: self._manager.filled(
                trade_ref,
                sequence=sequence,
                event_ref=event_ref,
                quantity=quantity,
                take_profit=take_profit,
                journal_deadline_ns=journal_deadline_ns,
            ),
            journal_deadline_ns,
        )

    async def progress(
        self, trade_ref: str, progress: ExecutionProgress, *, journal_deadline_ns: int
    ) -> ManagementRecord:
        captured = deepcopy(progress)
        return await self._observe_call(
            ("progress", trade_ref, captured, journal_deadline_ns),
            lambda: self._manager.progress(
                trade_ref, captured, journal_deadline_ns=journal_deadline_ns
            ),
            journal_deadline_ns,
        )

    async def snapshot_async(self, trade_ref: str, *, journal_deadline_ns: int) -> ManagementRecord:
        """Read the actual saved state; a snapshot grants no state transition."""
        return await self._observe_call(
            ("snapshot", trade_ref, journal_deadline_ns),
            lambda: self._manager.snapshot_async(
                trade_ref, journal_deadline_ns=journal_deadline_ns
            ),
            journal_deadline_ns,
        )

    async def observe_guard(
        self, event: ManagementEvent, *, journal_deadline_ns: int
    ) -> ManagementRecord:
        if event.availability is ExecutionAvailability.ACTIVE and event.kind not in {
            EventKind.PROTECTION_MISSING,
            EventKind.STOP_TRIGGERED,
        }:
            raise ValueError("MANAGEMENT_OBSERVATION_MAY_DISPATCH")
        captured = deepcopy(event)
        return await self._observe_call(
            ("guard", captured, journal_deadline_ns),
            lambda: self._manager.handle(captured, journal_deadline_ns=journal_deadline_ns),
            journal_deadline_ns,
        )

    async def _drain_close(self) -> None:
        job, key = self._job, self._key
        observation, observation_key = self._observation_job, self._observation_key
        jobs = tuple(item for item in (job, observation) if item is not None)
        errors: list[BaseException] = []
        try:
            outcomes = await asyncio.gather(*jobs, return_exceptions=True)
            for outcome in outcomes:
                if isinstance(outcome, BaseException) and all(outcome is not old for old in errors):
                    errors.append(outcome)
            try:
                await self._owner.close()
            except BaseException as cleanup:  # noqa: BLE001 -- Preserve independent physical cleanup failure.
                if all(cleanup is not old for old in errors):
                    errors.append(cleanup)
        finally:
            if job is not None:
                self._retire(job, key)
            if observation is not None:
                self._retire_observation(observation, observation_key)
        if len(errors) == 1:
            raise errors[0]
        if errors:
            raise BaseExceptionGroup("management calls and journal cleanup failed", errors)

    async def close(self) -> None:
        self._owner._same_loop()
        self._closed = True
        if self._cleanup is None:
            self._cleanup = self._owner._loop.create_task(self._drain_close(), eager_start=False)
            self._cleanup.add_done_callback(_observe)
        await asyncio.shield(self._cleanup)

    @property
    def uncollected(self) -> bool:
        return self._job is not None or self._observation_job is not None

    @property
    def pending(self) -> bool:
        return (self._job is not None and not self._job.done()) or (
            self._observation_job is not None and not self._observation_job.done()
        )

    @property
    def release_ready(self) -> bool:
        return (
            self._closed
            and self._job is None
            and self._observation_job is None
            and self._cleanup is not None
            and self._cleanup.done()
            and self._owner.release_ready
        )
