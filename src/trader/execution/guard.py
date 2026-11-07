"""P5 E12 Guard: the protective jobs that act without the AI and never raise risk.

Jobs (P5 E12; EXECUTION 9.4, EX-77; RISK H5-07):

- PROTECT: the first fill of an entry or add; the ProtectionDesk places and verifies the stop;
- BACKSTOP: the mark at or beyond the stop's trigger with no ALGO_UPDATE progress for
  protect.backstop.breach_hold_s gives a reduce-only close (role bkp);
- BREACH_ACTION: an account breach action closes the trade reduce-only (role brc);
- ENTRY_GATE_CANCEL: a resting entry whose entry gate closed is canceled by its own client id;
- OUTAGE_POLICY: HOLD_PROTECTED keeps every protected trade as it is and keeps verifying (the
  AI_NONE scenario keeps protection); an unprotected one follows the desk's escalation;
- LIQ_REDUCE (H5-07): a reduce-only reduction by protect.liq.reduce_fraction (role lqr);
- KILL: the KillCommand made from the KillSwitchEngaged outbox event: our resting entries are
  canceled by client id (C-23, after both stores were listed by the caller), and every own
  trade of that book is closed reduce-only (role kfl) when the trip says flatten.

The Guard never evaluates risk (AR-P-05-GUARD: it imports nothing of trader.risk, directly or
indirectly), never adds margin (isAutoAddMargin false: it has no margin verb at all), never
touches a foreign order or position, never uses allOpenOrders or countdownCancelAll and runs no
dead-man switch (deadman.* stays inert). COIN-M protection is polled every
recon.poll_s.coinm_algo. Every write is the ExecEngine's (ExecEngine.submit_system).
"""

# ruff: noqa: SLF001 -- Shared executor preserves the original Guard's private work ownership.
import asyncio
from dataclasses import dataclass, field, replace
from decimal import Decimal
from enum import StrEnum
from typing import Final

from trader.execution.protection import (
    MAX_COVER_ATTEMPTS,
    CloseRole,
    ProtectionDesk,
    ProtectionError,
    ProtectionKeys,
    ProtectionStatus,
    TradeBinding,
    cancel_settled,
)
from trader.execution.system import SystemReport, SystemWriter, send_class
from trader_domain.clock import Clock
from trader_domain.contract_family import ContractFamily
from trader_domain.exec_ids import OWN_CLIENT_ID_RE, DispatchKey, DispatchPurpose
from trader_domain.guard_wire import GateOrigin
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import KillSwitchEngaged
from trader_domain.venue_models import CancelRequest, OrderStore, VenueFill, VenueScope
from trader_domain.venues import InstrumentKey

NS_PER_SECOND: Final = 1_000_000_000
MAX_JOB_FAULTS: Final = 3
"""A job that raised is kept and run again at most this many times, then dropped with an
incident; it never takes another due job down with it."""


class GuardJobKind(StrEnum):
    PROTECT = "PROTECT"
    BACKSTOP = "BACKSTOP"
    BREACH_ACTION = "BREACH_ACTION"
    ENTRY_GATE_CANCEL = "ENTRY_GATE_CANCEL"
    OUTAGE_POLICY = "OUTAGE_POLICY"
    LIQ_REDUCE = "LIQ_REDUCE"
    KILL = "KILL"


_PRIORITY: Final = {
    GuardJobKind.KILL: 0,
    GuardJobKind.PROTECT: 1,
    GuardJobKind.LIQ_REDUCE: 2,
    GuardJobKind.BACKSTOP: 3,
    GuardJobKind.BREACH_ACTION: 4,
    GuardJobKind.ENTRY_GATE_CANCEL: 5,
    GuardJobKind.OUTAGE_POLICY: 6,
}


class OutagePolicy(StrEnum):
    """The AI outage policy the Guard implements: protected trades are held, never closed."""

    HOLD_PROTECTED = "HOLD_PROTECTED"


@dataclass(frozen=True, slots=True, kw_only=True)
class EntryTarget:
    """One own resting entry the Guard may cancel by its own client id."""

    intent_id: str
    scope: VenueScope
    key: InstrumentKey
    family: ContractFamily
    client_id: str

    def __post_init__(self) -> None:
        if (
            type(self.client_id) is not str
            or OWN_CLIENT_ID_RE.fullmatch(self.client_id) is None
            or self.scope.segment is not self.key.segment
        ):
            raise ProtectionError("GUARD_ENTRY_TARGET_REFUSED")
        DispatchKey(self.intent_id, DispatchPurpose.CANCEL_ENTRY, 0, 0)


@dataclass(frozen=True, slots=True, kw_only=True)
class GuardJob:
    """One due protective job; the payload each kind needs, nothing else."""

    kind: GuardJobKind
    due_mono_ns: int = 0
    trade_id: str | None = None
    binding: TradeBinding | None = None
    fills: tuple[VenueFill, ...] = ()
    mark: Decimal | None = None
    entry: EntryTarget | None = None
    faults: int = 0

    def __post_init__(self) -> None:
        if (
            type(self.kind) is not GuardJobKind
            or type(self.due_mono_ns) is not int
            or type(self.faults) is not int
            or self.faults < 0
        ):
            raise ProtectionError("GUARD_JOB_REFUSED")
        needs_trade = self.kind in {
            GuardJobKind.BACKSTOP,
            GuardJobKind.BREACH_ACTION,
            GuardJobKind.OUTAGE_POLICY,
            GuardJobKind.LIQ_REDUCE,
            GuardJobKind.KILL,
        }
        if (
            (needs_trade and self.trade_id is None)
            or (self.kind is GuardJobKind.PROTECT and self.binding is None)
            or (self.kind is GuardJobKind.BACKSTOP and self.mark is None)
            or (self.kind is GuardJobKind.ENTRY_GATE_CANCEL and self.entry is None)
        ):
            raise ProtectionError("GUARD_JOB_REFUSED")


@dataclass(frozen=True, slots=True)
class GuardResult:
    job: GuardJob
    status: ProtectionStatus | None = None
    report: SystemReport | None = None
    code: RiskCode | None = None
    error: str | None = None


@dataclass(frozen=True, slots=True, eq=False)
class GuardWork:
    """Original work references, never an authorization or retirement verdict."""

    task: asyncio.Task[object] | None
    jobs: tuple[GuardJob, ...] = ()
    trades: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class GuardWorkSnapshot:
    owner: "Guard"
    queued: tuple[GuardJob, ...]
    active: tuple[GuardWork, ...]
    uncertain: tuple[GuardWork, ...]
    faulted: tuple[GuardWork, ...]


@dataclass(slots=True)
class _Queue:
    jobs: list["_Occurrence"] = field(default_factory=list)


@dataclass(frozen=True, slots=True, eq=False)
class _Occurrence:
    """One original queue entry, including repeated references to the same job."""

    job: GuardJob


class Guard:
    """The protective job runner: PROTECT, BACKSTOP, BREACH_ACTION, ENTRY_GATE_CANCEL,
    OUTAGE_POLICY (HOLD_PROTECTED), LIQ_REDUCE and KILL."""

    def __init__(
        self,
        *,
        clock: Clock,
        desk: ProtectionDesk,
        writer: SystemWriter,
        keys: ProtectionKeys,
        outage_policy: OutagePolicy = OutagePolicy.HOLD_PROTECTED,
    ) -> None:
        if (
            type(desk) is not ProtectionDesk
            or type(keys) is not ProtectionKeys
            or type(outage_policy) is not OutagePolicy
        ):
            raise ProtectionError("GUARD_COMPOSITION_REFUSED")
        self._clock = clock
        self._desk = desk
        self._writer = writer
        self._keys = keys
        self._outage = outage_policy
        self._queue = _Queue()
        self._batch_coordinator: GuardBatchCoordinator | None = None
        self._active_work: list[GuardWork] = []
        self._uncertain_work: list[GuardWork] = []
        # Values retain every key's actual objects: Python identity cannot be reused.
        self._faulted_work: dict[tuple[object, ...], GuardWork] = {}
        self._polled: dict[str, int] = {}
        self._entry_attempts: dict[str, int] = {}
        self.incidents: list[str] = []

    @property
    def desk(self) -> ProtectionDesk:
        return self._desk

    def pending(self) -> tuple[GuardJob, ...]:
        return tuple(entry.job for entry in self._queue.jobs)

    def work_snapshot(self) -> GuardWorkSnapshot:
        return GuardWorkSnapshot(
            self,
            self.pending(),
            tuple(self._active_work),
            tuple(self._uncertain_work),
            tuple(self._faulted_work.values()),
        )

    def _retain_fault(self, work: GuardWork, *, occurrence: _Occurrence | None = None) -> None:
        # Poll/default identity dedup is unchanged. A popped queue occurrence is
        # retained itself, so distinct enqueues cannot collapse or reuse its id.
        key = id(work.task), tuple(id(job) for job in work.jobs), work.trades, occurrence
        self._faulted_work.setdefault(key, work)

    def enqueue(self, job: GuardJob) -> None:
        if type(job) is not GuardJob:
            raise ProtectionError("GUARD_JOB_REFUSED")
        self._queue.jobs.append(_Occurrence(job))

    def kill_command(
        self, event: KillSwitchEngaged, entries: tuple[EntryTarget, ...]
    ) -> tuple[GuardJob, ...]:
        """The KillCommand of one KillSwitchEngaged outbox event (the caller listed both stores
        and hands in our resting entries; foreign orders never reach this list)."""
        if type(event) is not KillSwitchEngaged:
            raise ProtectionError("GUARD_KILL_EVENT_REFUSED")
        now = self._now()
        jobs = [
            GuardJob(kind=GuardJobKind.ENTRY_GATE_CANCEL, due_mono_ns=now, entry=entry)
            for entry in entries
            if entry.scope.book is event.book
        ]
        if event.flatten:
            # A trade whose whole-position close is already in flight gets no KILL job: one
            # close of a trade is in flight at a time (the desk would only verify it anyway).
            jobs.extend(
                GuardJob(kind=GuardJobKind.KILL, due_mono_ns=now, trade_id=cover.trade.trade_id)
                for cover in self._desk.covers()
                if cover.trade.scope.book is event.book
                and cover.status not in {ProtectionStatus.FLAT, ProtectionStatus.CLOSING}
            )
        for job in jobs:
            self.enqueue(job)
        return tuple(jobs)

    def outage(self, book: RiskBook) -> tuple[GuardJob, ...]:
        """The AI outage policy for one book: one OUTAGE_POLICY job per open own trade."""
        now = self._now()
        jobs = tuple(
            GuardJob(
                kind=GuardJobKind.OUTAGE_POLICY, due_mono_ns=now, trade_id=cover.trade.trade_id
            )
            for cover in self._desk.covers()
            if cover.trade.scope.book is book and cover.status is not ProtectionStatus.FLAT
        )
        for job in jobs:
            self.enqueue(job)
        return jobs

    def _now(self) -> int:
        value = self._clock.monotonic_ns()
        if type(value) is not int or value < 0:
            raise ProtectionError("GUARD_CLOCK_REFUSED")
        return value

    def _later(self) -> int:
        return self._now() + self._keys.handoff_ms * 1_000_000

    async def run_due(self) -> tuple[GuardResult, ...]:
        """Run every due job, the most protective first (KILL, PROTECT, LIQ_REDUCE, ...).

        Each job runs in its own fault boundary: a job that raises is recorded as an incident
        and kept (run again later, at most MAX_JOB_FAULTS times); every other due job still
        runs, so one trade's fault never stops another trade's protection."""
        coordinator = self._batch_coordinator
        if coordinator is not None:
            return tuple(result for owner, result in await coordinator.run_due() if owner is self)
        return tuple(row.result for row in await _execute_due((self,)))

    async def _run(self, job: GuardJob) -> GuardResult:  # noqa: PLR0911 - one branch per kind
        desk = self._desk
        if job.kind is GuardJobKind.PROTECT and job.binding is not None:
            return GuardResult(job, await desk.protect(job.binding, job.fills))
        if job.kind is GuardJobKind.ENTRY_GATE_CANCEL and job.entry is not None:
            return GuardResult(job, report=await self._entry_gate_cancel(job, job.entry))
        trade_id = job.trade_id
        if trade_id is None:
            raise ProtectionError("GUARD_JOB_REFUSED")
        if job.kind is GuardJobKind.BACKSTOP and job.mark is not None:
            return GuardResult(job, await desk.observe_mark(trade_id, job.mark))
        if job.kind is GuardJobKind.BREACH_ACTION:
            return GuardResult(job, await desk.emergency(trade_id, CloseRole.BREACH))
        if job.kind is GuardJobKind.LIQ_REDUCE:
            fraction = self._keys.liq_reduce_fraction
            return GuardResult(
                job, await desk.emergency(trade_id, CloseRole.LIQ_REDUCE, fraction=fraction)
            )
        if job.kind is GuardJobKind.KILL:
            return GuardResult(job, await desk.emergency(trade_id, CloseRole.KILL))
        if job.kind is GuardJobKind.OUTAGE_POLICY:
            # HOLD_PROTECTED: verify only; a verified trade is never closed for an AI outage.
            return GuardResult(job, await desk.verify(trade_id))
        raise ProtectionError("GUARD_JOB_REFUSED")

    async def _entry_gate_cancel(self, job: GuardJob, entry: EntryTarget) -> SystemReport | None:
        """Cancel one resting entry by its own client id. A cancel that never left (a NOT_SENT
        row, a local or race refusal, NOT_READY) goes again under its NEXT attempt: one
        immediate retry, then the job is kept for later. One that may be in flight is never
        sent again (DUPLICATE of a CREATED or SENT row), and a categorical refusal is final."""
        report: SystemReport | None = None
        for _ in range(2):
            attempt = self._entry_attempts.get(entry.intent_id, 0)
            if attempt > MAX_COVER_ATTEMPTS:
                self.incidents.append("GUARD_ENTRY_CANCEL_ATTEMPTS_EXHAUSTED")
                return report
            request = CancelRequest(
                scope=entry.scope,
                key=entry.key,
                dispatch_key=DispatchKey(entry.intent_id, DispatchPurpose.CANCEL_ENTRY, attempt, 0),
                client_id=entry.client_id,
                venue_order_id=None,
                store=OrderStore.ORDER,
            )
            report = await self._writer.submit_system(
                request,
                family=entry.family,
                envelope=None,
                origin=GateOrigin.SYSTEM,
                trade_id=None,
                safety_exit=False,
                deadline_ns=self._later(),
            )
            settled = cancel_settled(report)
            if settled is True:
                return report
            self.incidents.append(f"GUARD_ENTRY_CANCEL_{send_class(report).value}")
            if settled is None:
                return report
            self._entry_attempts[entry.intent_id] = attempt + 1
        # Still not executed: the job stays owed and runs again (a resting entry stays live
        # only until the cancel leaves).
        self.enqueue(replace(job, due_mono_ns=self._later()))
        return report

    async def poll(self) -> tuple[str, ...]:
        """Guard polling (BX-CFG-11): COIN-M protection every recon.poll_s.coinm_algo (COIN-M
        algo updates are not trusted to arrive by stream). The test is the venue's declared
        capability, not a branch over the segments: every venue whose algo push is not proven
        (``algo_push`` false, the conservative default and COIN-M's) is polled. Returns the
        polled trade ids."""
        now = self._now()
        interval = self._keys.coinm_algo_poll_s * NS_PER_SECOND
        polled = []
        for cover in self._desk.covers():
            trade_id = cover.trade.trade_id
            if cover.binding.capabilities.algo_push:
                continue
            if cover.status is ProtectionStatus.FLAT:
                continue
            last = self._polled.get(trade_id)
            if last is not None and now - last < interval:
                continue
            self._polled[trade_id] = now
            work = GuardWork(asyncio.current_task(), trades=(trade_id,))
            self._active_work.append(work)
            completed = False
            faulted = False
            try:
                try:
                    await self._desk.verify(trade_id)
                    completed = True
                except Exception as error:  # noqa: BLE001 - one trade's fault never stops the poll
                    faulted = True
                    self.incidents.append(f"GUARD_POLL_FAULT:{type(error).__name__}")
                    continue
            finally:
                self._active_work.remove(work)
                if faulted:
                    self._retain_fault(work)
                elif not completed:
                    self._uncertain_work.append(work)
            polled.append(trade_id)
        return tuple(polled)


@dataclass(slots=True)
class _DueBatch:
    owner: Guard
    remaining: tuple[_Occurrence, ...]
    work: GuardWork


@dataclass(frozen=True, slots=True)
class _Completed:
    owner: Guard
    occurrence: _Occurrence
    result: GuardResult


@dataclass(slots=True, eq=False)
class _BatchObserver:
    """Actual overlapping call metadata, not a runnable queue or permission."""

    targets: tuple[_Occurrence, ...]
    results: list[_Completed] = field(default_factory=list)


async def _execute_due(
    guards: tuple[Guard, ...], coordinator: "GuardBatchCoordinator | None" = None
) -> tuple[_Completed, ...]:
    batches: list[_DueBatch] = []
    results: list[_Completed] = []
    try:
        # All original popped work is visible on its owner before the first await.
        for owner in guards:
            now = owner._now()
            due = tuple(
                sorted(
                    (entry for entry in owner._queue.jobs if entry.job.due_mono_ns <= now),
                    key=lambda entry: (_PRIORITY[entry.job.kind], entry.job.due_mono_ns),
                )
            )
            owner._queue.jobs = [
                entry for entry in owner._queue.jobs if entry.job.due_mono_ns > now
            ]
            if not due:
                continue
            work = GuardWork(asyncio.current_task(), tuple(entry.job for entry in due))
            owner._active_work.append(work)
            batches.append(_DueBatch(owner, due, work))
        if coordinator is not None:
            coordinator._inflight = tuple(
                (batch.owner, entry) for batch in batches for entry in batch.remaining
            )
        # This temporary view orders the original queue occurrences; it owns no queue.
        ordered = sorted(
            ((batch, entry) for batch in batches for entry in batch.remaining),
            key=lambda item: (_PRIORITY[item[1].job.kind], item[1].job.due_mono_ns),
        )
        for batch, entry in ordered:
            if coordinator is not None:
                coordinator.check()
            owner, job, work = batch.owner, entry.job, batch.work
            try:
                result = await owner._run(job)
            except Exception as error:  # noqa: BLE001 - Original per-job fault boundary.
                code = f"GUARD_JOB_FAULT:{job.kind.value}:{type(error).__name__}"
                owner.incidents.append(code)
                if job.faults + 1 < MAX_JOB_FAULTS:
                    owner.enqueue(replace(job, due_mono_ns=owner._later(), faults=job.faults + 1))
                else:
                    owner.incidents.append(f"GUARD_JOB_DROPPED:{job.kind.value}")
                    owner._retain_fault(GuardWork(work.task, (job,)), occurrence=entry)
                result = GuardResult(job, error=code)
            completed = _Completed(owner, entry, result)
            results.append(completed)
            occurrence_at = batch.remaining.index(entry)
            batch.remaining = batch.remaining[:occurrence_at] + batch.remaining[occurrence_at + 1 :]
            replacement = GuardWork(work.task, tuple(item.job for item in batch.remaining))
            owner._active_work[owner._active_work.index(work)] = replacement
            batch.work = replacement
            if coordinator is not None:
                coordinator._completed(completed)
                coordinator._inflight = tuple(
                    (remaining.owner, item) for remaining in batches for item in remaining.remaining
                )
    finally:
        for batch in batches:
            batch.owner._active_work.remove(batch.work)
            if batch.remaining:
                batch.owner._uncertain_work.append(
                    GuardWork(batch.work.task, tuple(entry.job for entry in batch.remaining))
                )
    return tuple(results)


class GuardBatchCoordinator:
    """One finite scheduler shared by group and original primitive callers.

    It creates no Task and grants no authority. Only overlapping actual callers
    retain completed result references, until those calls themselves quiesce.
    """

    def __init__(self, guards: tuple[Guard, ...], clock: Clock) -> None:
        if type(guards) is not tuple or not guards or clock is None:
            raise ProtectionError("GUARD_BATCH_BINDING_REFUSED")
        captured: list[tuple[Guard, ProtectionDesk, SystemWriter, ProtectionKeys]] = []
        for guard in guards:
            if (
                type(guard) is not Guard
                or guard._batch_coordinator is not None
                or guard._active_work
                or guard._clock is not clock
                or guard._desk._clock is not clock
                or guard._desk._writer is not guard._writer
                or any(guard is row[0] or guard._desk is row[1] for row in captured)
            ):
                raise ProtectionError("GUARD_BATCH_BINDING_REFUSED")
            captured.append((guard, guard._desk, guard._writer, guard._keys))
        self._clock, self._bindings = clock, tuple(captured)
        self._lock = asyncio.Lock()
        self._owner: asyncio.Task[object] | None = None
        self._inflight: tuple[tuple[Guard, _Occurrence], ...] = ()
        self._observers: list[_BatchObserver] = []
        self._executing_observer: _BatchObserver | None = None
        for guard in guards:
            guard._batch_coordinator = self

    def check(self) -> None:
        for guard, desk, writer, keys in self._bindings:
            if (
                guard._batch_coordinator is not self
                or guard._desk is not desk
                or guard._writer is not writer
                or guard._keys is not keys
                or guard._clock is not self._clock
                or desk._clock is not self._clock
                or desk._writer is not writer
            ):
                raise ProtectionError("GUARD_BATCH_OWNER_CHANGED")

    def _completed(self, row: _Completed) -> None:
        # Completion belongs to each actual overlapping call immediately, even
        # when a later occurrence suspends and its physical batch is cancelled.
        for observer in self._observers:
            if observer is self._executing_observer or row.occurrence in observer.targets:
                observer.results.append(row)

    async def run_due(self) -> tuple[tuple[Guard, GuardResult], ...]:
        self.check()
        task = asyncio.current_task()
        if task is None or task is self._owner:
            raise ProtectionError("GUARD_BATCH_REENTRANT")
        guards = tuple(row[0] for row in self._bindings)
        targets: list[_Occurrence] = []
        waiting: list[tuple[Guard, GuardWork]] = []
        for guard in guards:
            now = guard._now()
            entries = tuple(entry for entry in guard._queue.jobs if entry.job.due_mono_ns <= now)
            entries += tuple(entry for owner, entry in self._inflight if owner is guard)
            targets.extend(entries)
            if entries:
                work = GuardWork(task, tuple(entry.job for entry in entries))
                waiting.append((guard, work))
        observer = _BatchObserver(tuple(targets))
        self._observers.append(observer)
        for guard, work in waiting:
            guard._active_work.append(work)
        try:
            async with self._lock:
                self.check()
                self._owner = task
                self._executing_observer = observer
                for guard, work in waiting:
                    guard._active_work.remove(work)
                waiting.clear()
                try:
                    await _execute_due(guards, self)
                    return tuple((row.owner, row.result) for row in observer.results)
                finally:
                    self._owner = None
                    self._executing_observer = None
                    self._inflight = ()
        finally:
            for guard, work in waiting:
                guard._active_work.remove(work)
            self._observers.remove(observer)


__all__ = (
    "EntryTarget",
    "Guard",
    "GuardBatchCoordinator",
    "GuardJob",
    "GuardJobKind",
    "GuardResult",
    "GuardWork",
    "GuardWorkSnapshot",
    "OutagePolicy",
)
