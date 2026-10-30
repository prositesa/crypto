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

from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum
from typing import Final

from trader.execution.protection import (
    CloseRole,
    ProtectionDesk,
    ProtectionError,
    ProtectionKeys,
    ProtectionStatus,
    TradeBinding,
)
from trader.execution.system import SystemReport, SystemWriter
from trader_domain.clock import Clock
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.exec_ids import OWN_CLIENT_ID_RE, DispatchKey, DispatchPurpose
from trader_domain.guard_wire import GateOrigin
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import KillSwitchEngaged
from trader_domain.venue_models import CancelRequest, OrderStore, VenueFill, VenueScope
from trader_domain.venues import InstrumentKey

NS_PER_SECOND: Final = 1_000_000_000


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

    def __post_init__(self) -> None:
        if type(self.kind) is not GuardJobKind or type(self.due_mono_ns) is not int:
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


@dataclass(slots=True)
class _Queue:
    jobs: list[GuardJob] = field(default_factory=list)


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
        self._polled: dict[str, int] = {}

    @property
    def desk(self) -> ProtectionDesk:
        return self._desk

    def pending(self) -> tuple[GuardJob, ...]:
        return tuple(self._queue.jobs)

    def enqueue(self, job: GuardJob) -> None:
        if type(job) is not GuardJob:
            raise ProtectionError("GUARD_JOB_REFUSED")
        self._queue.jobs.append(job)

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
            jobs.extend(
                GuardJob(kind=GuardJobKind.KILL, due_mono_ns=now, trade_id=cover.trade.trade_id)
                for cover in self._desk.covers()
                if cover.trade.scope.book is event.book
                and cover.status is not ProtectionStatus.FLAT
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

    async def run_due(self) -> tuple[GuardResult, ...]:
        """Run every due job, the most protective first (KILL, PROTECT, LIQ_REDUCE, ...)."""
        now = self._now()
        due = sorted(
            (job for job in self._queue.jobs if job.due_mono_ns <= now),
            key=lambda job: (_PRIORITY[job.kind], job.due_mono_ns),
        )
        self._queue.jobs = [job for job in self._queue.jobs if job.due_mono_ns > now]
        return tuple([await self._run(job) for job in due])

    async def _run(self, job: GuardJob) -> GuardResult:  # noqa: PLR0911 - one branch per kind
        desk = self._desk
        if job.kind is GuardJobKind.PROTECT and job.binding is not None:
            return GuardResult(job, await desk.protect(job.binding, job.fills))
        if job.kind is GuardJobKind.ENTRY_GATE_CANCEL and job.entry is not None:
            return GuardResult(job, report=await self._entry_gate_cancel(job.entry))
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

    async def _entry_gate_cancel(self, entry: EntryTarget) -> SystemReport:
        request = CancelRequest(
            scope=entry.scope,
            key=entry.key,
            dispatch_key=DispatchKey(entry.intent_id, DispatchPurpose.CANCEL_ENTRY, 0, 0),
            client_id=entry.client_id,
            venue_order_id=None,
            store=OrderStore.ORDER,
        )
        return await self._writer.submit_system(
            request,
            family=entry.family,
            envelope=None,
            origin=GateOrigin.SYSTEM,
            trade_id=None,
            safety_exit=False,
            deadline_ns=self._now() + self._keys.handoff_ms * 1_000_000,
        )

    async def poll(self) -> tuple[str, ...]:
        """Guard polling (BX-CFG-11): COIN-M protection every recon.poll_s.coinm_algo (COIN-M
        algo updates are not trusted to arrive by stream). Returns the polled trade ids."""
        now = self._now()
        interval = self._keys.coinm_algo_poll_s * NS_PER_SECOND
        polled = []
        for cover in self._desk.covers():
            trade_id = cover.trade.trade_id
            if cover.trade.scope.segment is not ContractVenue.COIN_M:
                continue
            if cover.status is ProtectionStatus.FLAT:
                continue
            last = self._polled.get(trade_id)
            if last is not None and now - last < interval:
                continue
            self._polled[trade_id] = now
            await self._desk.verify(trade_id)
            polled.append(trade_id)
        return tuple(polled)


__all__ = (
    "EntryTarget",
    "Guard",
    "GuardJob",
    "GuardJobKind",
    "GuardResult",
    "OutagePolicy",
)
