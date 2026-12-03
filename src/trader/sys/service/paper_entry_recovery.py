"""Concrete original PAPER -> Core ENTRY recovery, with one owned metadata job.

The original financial request owns its receiver and financial result. This
owner borrows the existing Core/PAPER Writers and never starts a financial Task,
writer, ledger or queue. Every page keeps the requesting operation's absolute H.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING

from trader.learn.record.entry import EntryUsedReceiver
from trader.learn.record.recovery import EntryUsedRecovery
from trader.store.repos.events import MAX_EVENT_BATCH
from trader.store.repos.learn_entry import LearnEntryRepository, entry_source_anchor
from trader.sys.service.paper_entry_used import (
    EntryUsedRecoveryHeldError,
    EntryUsedUnavailableError,
)
from trader_domain.clock import NS_PER_S

if TYPE_CHECKING:
    from trader.store.audit_db import AuditHead
    from trader.store.repos.learn_entry import (
        EntrySourceAnchor,
        EntrySourceHole,
        StoredEntrySourceProgress,
        StoredEntryUsed,
    )
    from trader.store.repos.paper import PaperRepository
    from trader.store.repos.paper_entry_used import EntryUsedSourcePage
    from trader.store.writer_thread import WriterThread
    from trader.sys.service.paper_entry_used import (
        EntryUsedGenerationSnapshot,
        EntryUsedRecoveryCut,
    )
    from trader.sys.service.paper_execution import NativePaperExecution
    from trader_domain.exec_journal import DispatchRecord
    from trader_domain.risk_intent import TradeIntent
    from trader_domain.risk_records import RiskCheckRecord
    from trader_domain.risk_verdict import ApprovedOrderIntent, RiskVerdict


@dataclass(frozen=True, slots=True, kw_only=True)
class EntryUsedAllocation:
    max_source_bytes: int
    max_audit_rows: int
    max_audit_bytes: int
    max_page_rows: int
    max_page_bytes: int


@dataclass(frozen=True, slots=True)
class EntryUsedRecoveryObservation:
    """Small original references, not a READY flag or financial permission."""

    source_path: str
    core_audit: AuditHead | None
    through: EntrySourceAnchor | None
    captured_head: EntrySourceAnchor | None
    held: EntrySourceHole | None
    paper_ack: tuple[int, int] | None
    cut: EntryUsedRecoveryCut | None
    error: BaseException | None


class NativePaperEntryUsed:
    """One concrete Core receiver/recovery graph, bound to the service's one actor."""

    def __init__(self, core: WriterThread, *, allocation: EntryUsedAllocation | None) -> None:
        if allocation is None:
            raise EntryUsedUnavailableError("ENTRY_USED_RESOURCE_ALLOCATION_UNAVAILABLE")
        self.core, self.allocation = core, allocation
        # Original constructors validate each explicit native positive resource
        # bound. No test constant or product default is substituted here.
        self.repository = LearnEntryRepository(
            core,
            max_source_bytes=allocation.max_source_bytes,
            max_audit_rows=allocation.max_audit_rows,
            max_audit_bytes=allocation.max_audit_bytes,
        )
        self.original_receiver = EntryUsedReceiver(self.repository)
        self.recovery = EntryUsedRecovery(
            self.repository,
            max_page_rows=allocation.max_page_rows,
            max_page_bytes=allocation.max_page_bytes,
        )
        if allocation.max_page_rows > MAX_EVENT_BATCH:
            raise EntryUsedUnavailableError("ENTRY_USED_ORIGINAL_SOURCE_ROW_ALLOCATION_REFUSED")
        self.receiver = _NativeEntryUsedReceiver(self)
        self._coordinator: NativePaperEntryRecovery | None = None
        self._request_error: BaseException | None = None

    def bind(
        self, native: NativePaperExecution, paper: PaperRepository
    ) -> NativePaperEntryRecovery:
        current = self._coordinator
        if current is not None:
            if current.native is not native or current.paper is not paper:
                raise EntryUsedUnavailableError("ENTRY_USED_RECOVERY_LIFETIME_ALREADY_BOUND")
            return current
        if paper.owner.clock is not self.core.clock:
            raise EntryUsedUnavailableError("ENTRY_USED_SAME_ORIGINAL_CLOCK_REQUIRED")
        self._coordinator = NativePaperEntryRecovery(self, native, paper)
        return self._coordinator

    @property
    def observation(self) -> EntryUsedRecoveryObservation | None:
        current = self._coordinator
        return None if current is None else current.observation

    def record_error(self, error: BaseException) -> None:
        self._request_error = error
        current = self._coordinator
        if current is not None:
            current.record_error(error)

    def request(self, *, deadline_ns: int) -> None:
        current = self._coordinator
        if current is None:
            raise EntryUsedUnavailableError("ENTRY_USED_ORIGINAL_ACTOR_NOT_BOUND")
        current.request(deadline_ns=deadline_ns)

    async def recover(self, *, deadline_ns: int) -> EntryUsedRecoveryObservation:
        current = self._coordinator
        if current is None:
            raise EntryUsedUnavailableError("ENTRY_USED_ORIGINAL_ACTOR_NOT_BOUND")
        return await current.recover(deadline_ns=deadline_ns)

    def stop(self) -> None:
        if self._coordinator is not None:
            self._coordinator.stop()

    async def quiesce(self) -> None:
        if self._coordinator is not None:
            await self._coordinator.quiesce()


class _NativeEntryUsedReceiver:
    def __init__(self, owner: NativePaperEntryUsed) -> None:
        self.owner = owner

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
    ) -> StoredEntryUsed:
        stored = await self.owner.original_receiver.retain(
            intent=intent,
            verdict=verdict,
            approval=approval,
            risk_record=risk_record,
            dispatch=dispatch,
            origin_json=origin_json,
            deadline_ns=deadline_ns,
        )
        # Core FULL is actual and the original financial Future is already
        # terminal. Schedule only one coalesced metadata job; never await an
        # auxiliary ACK/fsync before returning this genuine retained receipt.
        try:
            self.owner.request(deadline_ns=deadline_ns)
        except Exception as error:  # noqa: BLE001 -- Preserve actual Core receipt and expose auxiliary debt without changing financial outcome.
            self.owner.record_error(error)
        return stored


class NativePaperEntryRecovery:
    def __init__(
        self, owner: NativePaperEntryUsed, native: NativePaperExecution, paper: PaperRepository
    ) -> None:
        self.owner, self.native, self.paper = owner, native, paper
        self._loop = asyncio.get_running_loop()
        self.source_path = paper.owner.settings.path.as_posix()
        if native.entry_used_generation_snapshot().source_path != self.source_path:
            raise EntryUsedUnavailableError("ENTRY_USED_ORIGINAL_PAPER_NAMESPACE_REQUIRED")
        self._task: asyncio.Task[EntryUsedRecoveryObservation] | None = None
        self._stopped = False
        self._uncertain = False
        self._deadline_ns: int | None = None
        self.observation: EntryUsedRecoveryObservation | None = None

    def _is_stopped(self) -> bool:
        return self._stopped

    def _current(self) -> None:
        if asyncio.get_running_loop() is not self._loop:
            raise EntryUsedUnavailableError("ENTRY_USED_RECOVERY_LOOP_CHANGED")

    def _remaining(self, deadline_ns: int) -> int:
        now = self.owner.core.clock.monotonic_ns()
        if type(deadline_ns) is not int or type(now) is not int or now < 0:
            raise EntryUsedUnavailableError("ENTRY_USED_ORIGINAL_HORIZON_REQUIRED")
        remaining = deadline_ns - now
        if remaining <= 0:
            raise TimeoutError("ENTRY_USED_RECOVERY_ORIGINAL_DEADLINE_EXPIRED")
        return remaining

    def record_error(self, error: BaseException) -> None:
        # SAME native owner and its coalesced debt; this is never a Risk refusal.
        self.native._record_entry_used_debt(error)  # noqa: SLF001 -- Concrete integration with the original actor's released frontier.

    def _observe(self, task: asyncio.Task[EntryUsedRecoveryObservation]) -> None:
        if task.cancelled():
            self._uncertain = True
            self.record_error(EntryUsedUnavailableError("ENTRY_USED_RECOVERY_TASK_CANCELLED"))
        else:
            error = task.exception()
            if error is not None:
                self.record_error(error)

    def request(self, *, deadline_ns: int) -> asyncio.Task[EntryUsedRecoveryObservation] | None:
        self._current()
        if self._is_stopped():
            return None
        if self._uncertain:
            raise EntryUsedUnavailableError("ENTRY_USED_RECOVERY_RETIREMENT_UNCONFIRMED")
        task = self._task
        if task is not None and not task.done():
            return task  # Coalesce, preserving this actual owner's original H.
        self._remaining(deadline_ns)
        task = self._loop.create_task(self._run(deadline_ns), name="paper-entry-used-recovery")
        task.add_done_callback(self._observe)
        self._task = task
        self._deadline_ns = deadline_ns
        return task

    async def recover(self, *, deadline_ns: int) -> EntryUsedRecoveryObservation:
        # Re-observing the SAME operation returns its retained real outcome,
        # even after H. A later actual ENTRY request may start a new operation.
        task = self._task if self._deadline_ns == deadline_ns else None
        if task is None:
            task = self.request(deadline_ns=deadline_ns)
        if task is None:
            raise EntryUsedUnavailableError("ENTRY_USED_RECOVERY_STOPPED")
        if task.done():
            return task.result()  # Return actual retained outcome, not new expired I/O.
        async with asyncio.timeout(self._remaining(deadline_ns) / NS_PER_S):
            return await asyncio.shield(task)  # Observer cancellation never cancels the owner.

    def stop(self) -> None:
        self._current()
        self._stopped = True

    async def quiesce(self) -> None:
        self.stop()
        task = self._task
        if task is not None:
            await asyncio.shield(task)
        if self._uncertain:
            raise EntryUsedUnavailableError("ENTRY_USED_RECOVERY_RETIREMENT_UNCONFIRMED")

    def _observation(
        self,
        progress: StoredEntrySourceProgress | None,
        ack: tuple[int, int] | None,
        *,
        cut: EntryUsedRecoveryCut | None = None,
        error: BaseException | None = None,
    ) -> EntryUsedRecoveryObservation:
        result = EntryUsedRecoveryObservation(
            self.source_path,
            None if progress is None else progress.audit,
            None if progress is None else progress.through,
            None if progress is None else progress.captured_head,
            None if progress is None else progress.held,
            ack,
            cut,
            error,
        )
        self.observation = result
        return result

    async def _ack(
        self, progress: StoredEntrySourceProgress, deadline_ns: int
    ) -> tuple[int, int] | None:
        cursor = await self.paper.entry_used_cursor(deadline_ns=deadline_ns)
        through = progress.through_sequence
        if through == 0 or (cursor is not None and cursor[0] >= through):
            return cursor
        if self._is_stopped():
            return cursor  # No NEW metadata write after the owner starts retiring.
        return await self.paper.entry_used_acknowledge(
            through=through,
            expected_revision=None if cursor is None else cursor[1],
            deadline_ns=deadline_ns,
        )

    def _clear(
        self,
        snapshot: EntryUsedGenerationSnapshot,
        page: EntryUsedSourcePage,
        progress: StoredEntrySourceProgress,
        ack: tuple[int, int] | None,
    ) -> EntryUsedRecoveryCut | None:
        try:
            return self.native.clear_entry_used_replay(
                snapshot, page=page, progress=progress, paper_ack=ack
            )
        except EntryUsedRecoveryHeldError:
            if self.native.entry_used_generation_snapshot() != snapshot:
                return None  # A real new completion requires another tail inside SAME H.
            raise

    async def _held(
        self,
        progress: StoredEntrySourceProgress,
        page: EntryUsedSourcePage,
        deadline_ns: int,
    ) -> EntryUsedRecoveryObservation:
        hole = progress.held
        if hole is None or not page.rows or entry_source_anchor(page.rows[0].event) != hole.event:
            raise EntryUsedRecoveryHeldError("ENTRY_USED_SOURCE_HOLE_CHANGED")
        ack = await self._ack(progress, deadline_ns)
        error = EntryUsedRecoveryHeldError("ENTRY_USED_SOURCE_HOLE:" + hole.reason)
        self.record_error(error)
        return self._observation(progress, ack, error=error)

    async def _completed(
        self,
        progress: StoredEntrySourceProgress,
        page: EntryUsedSourcePage,
        snapshot: EntryUsedGenerationSnapshot,
        deadline_ns: int,
    ) -> EntryUsedRecoveryObservation | None:
        # Reuse actual verified capture from Core FULL, not retain_page(oldPage,
        # expected=current), which has a different request hash/after anchor.
        if (
            progress.through != entry_source_anchor(page.source_head_event)
            or progress.captured_head != progress.through
        ):
            raise EntryUsedRecoveryHeldError("ENTRY_USED_COMPLETED_SOURCE_HEAD_CHANGED")
        original_after = 0 if progress.after is None else progress.after.sequence
        if progress.through_sequence - original_after > self.owner.allocation.max_page_rows:
            raise EntryUsedUnavailableError("ENTRY_USED_COMPLETED_PAGE_ALLOCATION_REQUIRED")
        original = await self.paper.entry_used_page(
            after_sequence=original_after,
            limit=self.owner.allocation.max_page_rows,
            deadline_ns=deadline_ns,
        )
        if self._is_stopped():
            return self._observation(progress, None)
        if entry_source_anchor(original.source_head_event) != progress.captured_head:
            if original.source_head_sequence > progress.through_sequence:
                return None  # Real new tail, not a busy retry or renewed deadline.
            raise EntryUsedRecoveryHeldError("ENTRY_USED_COMPLETED_SOURCE_CHANGED")
        ack = await self._ack(progress, deadline_ns)
        self._observation(progress, ack)
        if self._is_stopped():
            return self.observation
        cut = self._clear(snapshot, original, progress, ack)
        return None if cut is None else self._observation(progress, ack, cut=cut)

    @staticmethod
    def _forward(after: int, progress: StoredEntrySourceProgress) -> None:
        if progress.through_sequence <= after:
            raise EntryUsedRecoveryHeldError("ENTRY_USED_SOURCE_NO_FORWARD_PROGRESS")

    async def _traverse(self, deadline_ns: int) -> EntryUsedRecoveryObservation:
        self._remaining(deadline_ns)
        # Core checkpoint is authoritative even if PAPER's cursor is higher.
        progress = await self.owner.recovery.capture(
            source_path=Path(self.source_path), deadline_ns=deadline_ns
        )
        ack = None
        self._observation(progress, ack)
        while not self._is_stopped():
            self._remaining(deadline_ns)
            snapshot = self.native.entry_used_generation_snapshot()  # BEFORE Page.
            after = 0 if progress is None else progress.through_sequence
            page = await self.paper.entry_used_page(
                after_sequence=after,
                limit=self.owner.allocation.max_page_rows,
                deadline_ns=deadline_ns,
            )
            if self._is_stopped():
                break
            if progress is not None and entry_source_anchor(page.after_event) != progress.through:
                raise EntryUsedRecoveryHeldError("ENTRY_USED_SOURCE_PREFIX_CHANGED")
            if progress is not None and progress.held is not None:
                return await self._held(progress, page, deadline_ns)
            if progress is not None and not page.rows:
                completed = await self._completed(progress, page, snapshot, deadline_ns)
                if completed is not None:
                    return completed
                continue
            retained = await self.owner.recovery.retain_page(
                page, expected=progress, deadline_ns=deadline_ns
            )
            progress = retained.progress  # Actual Core FULL before any source ACK.
            self._observation(progress, ack)
            if self._is_stopped():
                break
            ack = await self._ack(progress, deadline_ns)
            self._observation(progress, ack)
            if self._is_stopped():
                break
            if progress.held is not None:
                error = EntryUsedRecoveryHeldError("ENTRY_USED_SOURCE_HOLE:" + progress.held.reason)
                self.record_error(error)
                return self._observation(progress, ack, error=error)
            if progress.exhausted and page.exhausted:
                cut = self._clear(snapshot, page, progress, ack)
                if cut is None:
                    continue
                return self._observation(progress, ack, cut=cut)
            self._forward(after, progress)
        return self._observation(progress, ack)

    async def _run(self, deadline_ns: int) -> EntryUsedRecoveryObservation:
        try:
            return await self._traverse(deadline_ns)
        except asyncio.CancelledError:
            # Observers shield this Task. Unexpected owner cancellation is not
            # physical retirement proof for a may-complete Core/PAPER write.
            self._uncertain = True
            raise
        except Exception as error:  # noqa: BLE001 -- Auxiliary failure stays visible debt, never financial refusal.
            self.record_error(error)
            if self.observation is None:
                return self._observation(None, None, error=error)
            self.observation = replace(self.observation, error=error)
            return self.observation
