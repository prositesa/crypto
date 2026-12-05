"""OP18 virtual power-cut day: one SYNTHETIC 24 h exchange-clock day with 3 router reboots, driven
through the real ``PositionManager`` and the real ``ReviewDue``.

Owner document: the Phase 10-11 plan (.cache/p10-design/PLAN.md), OP18 ("A virtual 24 h power-cut
day with 3 router reboots"; Process kills TP-F, virtual only; the Assertions "no duplicate order and
no re-fire; expiry is honoured; protection comes first on recovery") and OP17 ("No answer means
HOLD, and code exits keep running. An alert is raised at the first missed cycle"); AGENTS lessons
3, 5 and 6 (no production clock, no busy spin, no nested process).

This is NOT the E19 real-kill harness: no process is killed, no router reboots, nothing touches a
disk. A power cut is ``PowerCutError`` raised at one durable boundary inside the real manager (by
the journal right after it persisted a commit, or by the venue right after it applied a write),
together with the cancellation of a review call that is in flight. A reboot discards the
``PositionManager`` and the ``ReviewDue``, keeps their durable stores (the journal double of
``test_manager_runtime``, the queue store of ``test_review_due``) and the venue double, builds new
instances and calls ``recover()`` and ``drain()`` before any new event.

The day runs on the real ``ManualClock`` in 15 min ticks (the exchange clock; nothing waits for
real time and nothing spins). One PAPER long (entry 100, stop 98, 10 units,
a 20 h hard time stop with the soft one off, the plan's one exchange trailing order); funding every
8 h from 04:20, whose 04:20 rate is adversely hard (inside its window the manager would close) and
the others small; reviews every 4 h (manage.review.interval_s 14400), at most 24 a day, with a
120 s reply budget. The cuts:

- cut-1 at 00:15, K1: after the trail's PREPARED commit, before its submit. While down (00:30) the
  mark-stream gap D3: the venue sees a dip to 98.80 that the manager never sees.
- cut-2 at 04:00, K2 and K4: the break-even stop is ACKNOWLEDGED, the review reduction decided in
  the same evaluation is applied by the venue and its reply is lost; the 04:00 review call is
  reserved and in flight, its reply lost. While down (04:15) the funding time D2 of 04:20 passes
  with its whole window.
- cut-3 at 19:30, K3: a review reduction between its progress commits (half filled and journalled;
  the venue fills the rest while down). While down (19:45-20:15) the hard time stop D1 of 20:00.

The review provider is not back yet after the second reboot (one call with no answer), so the
outage misses two cycles in a row. No stop and reduction pair is stranded here (the reduction of
cut-2 was sent; the 429 stranding pattern belongs to test_crash_day_faults). The handle's
re-prepare of a stale later step (``PositionManager._send_decided``) never acts on this day
(static trace, no run): the venue answers a protective order ACKNOWLEDGED, so no stop or trail
moves ``state_ver`` inside a handle, and every exit is the last step its decision sends (K2's
reduction follows its acknowledged stop; K3's reduction and the 20:30 CLOSE decide alone), so K1
to K4 land on the same durable boundaries.

Each assertion is a plain ``check_*`` function and each has a manager or queue variant below that
turns that check RED (lesson 81); ``test_power_cut_day_reaches_every_kill_point`` pins which kill
points and downtime events fired. The expiry check has one variant per clause, each RED message
pinned: the host clock opens the funding window early (tick 13), a manager that ignores the end
of the window closes on the stale publication after a reboot (tick 18), the host clock on a day
with a harmless 04:20 rate reaches the time stop before the deadline (tick 76), and a manager that
only settles at its first post-reboot evaluation closes one evaluation late (tick 83). All numbers
are SYNTHETIC. Host evidence of the boundaries only: not OP18 acceptance (arm64, container and the
thorough run stay with the coordinator).
The reductions at 04:00 and 19:30 are SYNTHETIC thesis-invalidated review deliveries, independent
of the periodic ReviewDue calls whose loss is tested. K19's producer migration retains the
numeric boundary pins for official Linux remeasurement; they are UNMEASURED on this changed
producer until that run completes.
"""

import asyncio
import functools
import hashlib
from collections.abc import Callable
from copy import deepcopy
from dataclasses import dataclass, field, replace
from decimal import ROUND_DOWN, Decimal
from enum import StrEnum
from typing import Any

import pytest

from tests.unit.position.support import HOUR_NS, STEP, make_facts, make_profile
from tests.unit.position.test_manager_runtime import _Journal, _Risk, _trade
from tests.unit.position.test_review_due import _Store
from tests.unit.risk.support import TRADE_ID, intent_document
from trader.plans.review import (
    PreparedReview,
    ReviewBatch,
    ReviewDelivery,
    ReviewDue,
    ReviewedPosition,
    ReviewPosition,
    ReviewProducer,
    ReviewQueueState,
    ReviewReply,
    ReviewSink,
)
from trader.positions.manager import (
    DispatchState,
    EventKind,
    ExchangeClock,
    ExecutionAvailability,
    ExecutionProgress,
    ManagedTrade,
    ManagementEvent,
    ManagementRecord,
    ManagementRequest,
    PositionManager,
)
from trader_domain.clock import NS_PER_S, ManualClock
from trader_domain.manage_eval import decide_manage
from trader_domain.manage_params import KEY_TRAIL_MIN_INTERVAL_S, MANAGE_FIXED_NUMBERS
from trader_domain.manage_vocab import (
    ExitCategory,
    FundingFacts,
    ManageAction,
    ManageDecision,
    ManageReason,
    ManageStep,
    ReviewDirective,
    TimeStopSpec,
)
from trader_domain.management_horizon import ManagementOperationHorizonV1
from trader_domain.risk_intent import TradeIntent
from trader_domain.risk_ports import GateAnswer

D = Decimal
DAY_START_NS = 1_760_054_400 * NS_PER_S
"""2025-10-10 00:00:00 UTC on the exchange clock (SYNTHETIC)."""
TICK_NS = 900 * NS_PER_S
DAY_TICKS = 96
HARD_HOLD_NS = 20 * HOUR_NS
DEADLINE_NS = DAY_START_NS + HARD_HOLD_NS
STOP_INTERVAL_NS = int(MANAGE_FIXED_NUMBERS[KEY_TRAIL_MIN_INTERVAL_S]) * NS_PER_S
REVIEW_INTERVAL_NS = 14_400 * NS_PER_S
REVIEW_TIMEOUT_NS = 120 * NS_PER_S
REVIEWS_PER_DAY = 24
HOST_SKEW_NS = HOUR_NS
"""The host-clock mutant's router wall clock runs an hour ahead (an unsynchronised RTC)."""
FUNDING_INTERVAL_NS = 8 * HOUR_NS
FUNDING_TIMES = tuple(
    DAY_START_NS + 4 * HOUR_NS + 1_200 * NS_PER_S + n * FUNDING_INTERVAL_NS for n in range(4)
)
"""04:20, 12:20, 20:20 and 04:20 the next day."""
FUNDING_RATES = (D("0.006"), D("0.0001"), D("0.0001"), D("0.0001"))
"""The 04:20 rate pays 0.6 percent of the notional: above phi_hard R_usd for this long."""
HARMLESS_RATES = (D("0.0001"),) * len(FUNDING_TIMES)
"""The day of the deadline mutant: a harmless 04:20 rate, so no funding close can come first.
The product never evaluates inside the 04:20 window (it is down at 04:15), so its decisions are
the same on both days."""

CUTS: dict[int, tuple[str, int]] = {1: ("cut-1", 3), 16: ("cut-2", 18), 78: ("cut-3", 82)}
"""Cut tick -> (name, reboot tick)."""
BOOT_TICKS = frozenset({0, *(back for _, back in CUTS.values())})
K1_TICK, K2_TICK, K3_TICK = 1, 16, 78
SILENT_BOOT = 3
"""The boot in which the first review call gets no answer (the provider is not back yet)."""
REDUCE_AT = {16: D("0.3"), 78: D("0.3")}
"""SYNTHETIC thesis-invalidated review reductions, each supplied at exactly one tick."""

WAVE = (D("0.40"), D("0.80"), D("1.20"), D("0.90"), D("0.50"), D("1.00"), D("1.40"), D("1.10"))
SET_MARKS = {
    0: "100.00",
    1: "100.40",
    2: "98.80",
    16: "102.00",
    17: "101.60",
    78: "101.50",
    79: "101.20",
    80: "100.90",
    81: "101.10",
}
"""The ticks the story needs: the unseen dip (2), +1R (16), the K3 and down marks."""

EXITS = frozenset({ManageAction.CLOSE, ManageAction.REDUCE})
PROTECTIVE = frozenset({ManageAction.TIGHTEN_STOP, ManageAction.ADD_TRAIL})
AFTER_PROTECTION = frozenset({ManageAction.REDUCE, ManageAction.ADD_TRAIL})
"""On recovery these come after every pending protective stop (the fixed stop is the
protection; the one trailing order never replaces it)."""
TERMINAL = frozenset({DispatchState.COMPLETED, DispatchState.REJECTED, DispatchState.NOT_SENT})


def _mark(tick: int) -> Decimal:
    """Below +1R before 04:00, between 101.20 and 102.20 after it (above the break-even stop,
    below the trail start +1.5R), flat after the time stop."""
    if tick in SET_MARKS:
        return D(SET_MARKS[tick])
    if tick < K2_TICK:
        return D("100.20") + WAVE[tick % len(WAVE)]
    if tick < CUTS[K3_TICK][1]:
        return D("100.80") + WAVE[tick % len(WAVE)]
    return D("101.00")


MARKS = tuple(_mark(tick) for tick in range(DAY_TICKS + 1))


def _at(tick: int) -> int:
    return DAY_START_NS + tick * TICK_NS


def _published(now: int, rates: tuple[Decimal, ...] = FUNDING_RATES) -> FundingFacts:
    """The exchange's current funding publication: the next funding time after ``now``."""
    index = next(i for i, moment in enumerate(FUNDING_TIMES) if moment > now)
    moment = FUNDING_TIMES[index]
    return FundingFacts(
        rate=rates[index],
        funding_time_ns=moment,
        following_time_ns=moment + FUNDING_INTERVAL_NS,
    )


def _day_trade() -> ManagedTrade:
    entry = TradeIntent.model_validate(
        intent_document(
            entry_price="100",
            created_utc_ns=DAY_START_NS - 1,
            protection={
                "stop": {"trigger_price": "98", "working_type": "MARK_PRICE"},
                "take_profits": [],
                "trailing": None,
            },
        )
    )
    profile = make_profile(
        time_stop=TimeStopSpec(
            hard_hold_ns=HARD_HOLD_NS,
            soft_fraction=D("0.5"),
            soft_mfe_r=D(0),
            expiry_close_ns=None,
        ),
    )
    return replace(_trade(), entry=entry, profile=profile, fill_ns=DAY_START_NS)


# ---------------------------------------------------------------------------------------------
# The trace, the power cut and the clocks
# ---------------------------------------------------------------------------------------------


class PowerCutError(Exception):
    """The router loses power at one durable boundary; ``point`` names the kill point."""

    def __init__(self, point: str) -> None:
        super().__init__(f"synthetic power cut at {point}")
        self.point = point


@dataclass(slots=True)
class _Trace:
    """Where the day is: every double logs against the boot, the tick and the driver segment."""

    boot: int = 0
    tick: int = 0
    segment: int = 0
    kind: str = "open"

    def begin(self, kind: str) -> None:
        self.segment += 1
        self.kind = kind


class _ExchangeClock:
    """``ExchangeClock`` and ``ReviewClock`` over the real ``ManualClock``: exchange time only."""

    def __init__(self, manual: ManualClock) -> None:
        self.manual = manual

    def corrected_utc_ns(self) -> int:
        return self.manual.now_utc_ns()

    def reach(self, at_ns: int) -> None:
        self.manual.advance_ns(at_ns - self.manual.now_utc_ns())


class _HostClock:
    """The router's host wall clock (only the host-clock mutant reads it)."""

    def __init__(self, exchange: ExchangeClock) -> None:
        self.exchange = exchange

    def corrected_utc_ns(self) -> int:
        return self.exchange.corrected_utc_ns() + HOST_SKEW_NS


# ---------------------------------------------------------------------------------------------
# The venue double (it never reboots)
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class PortEntry:
    """One venue observation, in call order, with the boot, tick and driver segment."""

    boot: int
    tick: int
    segment: int
    kind: str
    op: str
    intent_id: str
    action: ManageAction | None
    refire: bool = False
    detail: str = ""


@dataclass(frozen=True, slots=True, kw_only=True)
class Fill:
    tick: int
    source: str
    quantity: Decimal


class _Venue:
    """``ManagementExecutionPort`` double: one long, its exchange stop and trailing order, and an
    idempotent order book keyed by intent id (``truth``). A protective order is answered
    ACKNOWLEDGED (the algo order is NEW); its confirmation is the truth that ``status`` and the
    user stream (``report``) return. Armed by the driver: ``lose_reply`` (K2: an exit is applied,
    then the power cut loses its reply) and ``split_next_exit`` (K3: the exit fills half at once
    and the rest at the venue's next mark). Its own mark stream runs while the router is down."""

    def __init__(self, trace: _Trace, *, quantity: Decimal, stop: Decimal) -> None:
        self.trace = trace
        self.position = quantity
        self.stop = stop
        self.trail_placed = False
        self.mark: Decimal | None = None
        self.truth: dict[str, ExecutionProgress] = {}
        self.actions: dict[str, ManageAction] = {}
        self.emitted: dict[str, int] = {}
        self.remaining: dict[str, Decimal] = {}
        self.writes: list[str] = []
        self.log: list[PortEntry] = []
        self.fills: list[Fill] = []
        self.lose_reply: frozenset[ManageAction] = frozenset()
        self.split_next_exit = False

    def _note(
        self,
        op: str,
        intent_id: str,
        action: ManageAction | None,
        *,
        refire: bool = False,
        detail: str = "",
    ) -> None:
        trace = self.trace
        self.log.append(
            PortEntry(
                boot=trace.boot,
                tick=trace.tick,
                segment=trace.segment,
                kind=trace.kind,
                op=op,
                intent_id=intent_id,
                action=action,
                refire=refire,
                detail=detail,
            )
        )

    def _emit(self, progress: ExecutionProgress) -> ExecutionProgress:
        sequence = self.emitted.get(progress.intent_id, -1) + 1
        self.emitted[progress.intent_id] = sequence
        return replace(progress, sequence=sequence)

    def _fill(self, intent_id: str, quantity: Decimal) -> None:
        action = self.actions[intent_id]
        self.position -= quantity
        self.fills.append(Fill(tick=self.trace.tick, source=action.value, quantity=quantity))
        self._note("fill", intent_id, action, detail=str(quantity))

    def on_mark(self, mark: Decimal) -> None:
        """The venue's own mark: a split exit completes, then the exchange stop may fire."""
        self.mark = mark
        for intent_id, rest in tuple(self.remaining.items()):
            del self.remaining[intent_id]
            quantity = min(rest, self.position)
            self._fill(intent_id, quantity)
            done = self.truth[intent_id]
            self.truth[intent_id] = replace(
                done,
                state=DispatchState.COMPLETED,
                cumulative_filled=done.cumulative_filled + quantity,
            )
        if self.position > 0 and mark <= self.stop:
            self.fills.append(Fill(tick=self.trace.tick, source="STOP", quantity=self.position))
            self._note("stop_fill", "", None, detail=str(self.position))
            self.position = D(0)

    async def submit(self, command: ManagementRequest, answer: GateAnswer) -> ExecutionProgress:
        intent_id = command.intent.intent_id
        action = command.step.action
        held = intent_id in self.truth
        bound = answer.verdict.intent_id == intent_id
        self._note("submit", intent_id, action, refire=held, detail="" if bound else "ANSWER")
        if held:
            return self._emit(self.truth[intent_id])
        self.writes.append(intent_id)
        self.actions[intent_id] = action
        reply = self._execute(intent_id, command.step)
        self.truth[intent_id] = reply
        if action in self.lose_reply:
            self._note("lost", intent_id, action)
            raise PowerCutError("K2")
        if action in PROTECTIVE and reply.state is DispatchState.COMPLETED:
            reply = ExecutionProgress(
                intent_id=intent_id, sequence=0, state=DispatchState.ACKNOWLEDGED
            )
        return self._emit(reply)

    async def status(self, command: ManagementRequest) -> ExecutionProgress:
        intent_id = command.intent.intent_id
        self._note("status", intent_id, self.actions.get(intent_id))
        truth = self.truth.get(intent_id)
        if truth is None:
            return self._emit(
                ExecutionProgress(intent_id=intent_id, sequence=0, state=DispatchState.NOT_SENT)
            )
        return self._emit(truth)

    def report(self, intent_id: str) -> ExecutionProgress:
        """The user stream's latest report of one order."""
        self._note("report", intent_id, self.actions[intent_id])
        return self._emit(self.truth[intent_id])

    def _execute(self, intent_id: str, step: ManageStep) -> ExecutionProgress:
        if step.action in PROTECTIVE:
            return self._protect(intent_id, step)
        rejected = ExecutionProgress(intent_id=intent_id, sequence=0, state=DispatchState.REJECTED)
        if step.action not in EXITS or step.quantity is None:
            return rejected
        quantity = min(step.quantity, self.position)
        if quantity <= 0:
            return rejected
        state = DispatchState.COMPLETED
        if self.split_next_exit:
            self.split_next_exit = False
            first = (quantity / 2).quantize(STEP, rounding=ROUND_DOWN)
            self.remaining[intent_id] = quantity - first
            quantity, state = first, DispatchState.ACKNOWLEDGED
        self._fill(intent_id, quantity)
        return ExecutionProgress(
            intent_id=intent_id, sequence=0, state=state, cumulative_filled=quantity
        )

    def _protect(self, intent_id: str, step: ManageStep) -> ExecutionProgress:
        rejected = ExecutionProgress(intent_id=intent_id, sequence=0, state=DispatchState.REJECTED)
        if self.position <= 0 or self.mark is None:
            return rejected
        if step.action is ManageAction.ADD_TRAIL:
            if self.trail_placed:
                return rejected
            self.trail_placed = True
            return ExecutionProgress(
                intent_id=intent_id,
                sequence=0,
                state=DispatchState.COMPLETED,
                confirmed_trail=True,
            )
        if step.stop is None or not self.stop < step.stop < self.mark:
            return rejected
        self.stop = step.stop
        return ExecutionProgress(
            intent_id=intent_id,
            sequence=0,
            state=DispatchState.COMPLETED,
            confirmed_stop=step.stop,
        )


# ---------------------------------------------------------------------------------------------
# The durable journal, the review provider and the review intake
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Commit:
    """One persisted journal snapshot and where the day was when it was persisted."""

    boot: int
    tick: int
    segment: int
    review_in_flight: bool
    record: ManagementRecord


class _DayJournal(_Journal):
    """The durable management journal (``test_manager_runtime``'s double) that tags each commit
    and, when armed, fires a power cut right AFTER persisting the first commit its predicate
    matches (K1: a PREPARED action; K3: the first progress of a partial exit)."""

    def __init__(self, trace: _Trace, in_flight: Callable[[], bool]) -> None:
        super().__init__()
        self.trace = trace
        self.in_flight = in_flight
        self.commits: list[Commit] = []
        self.cut_when: tuple[str, Callable[[ManagementRecord], bool]] | None = None
        self.fired: list[tuple[str, ManagementRecord]] = []

    def commit(self, expected_revision: int | None, record: ManagementRecord) -> None:
        super().commit(expected_revision, record)
        trace = self.trace
        self.commits.append(
            Commit(
                boot=trace.boot,
                tick=trace.tick,
                segment=trace.segment,
                review_in_flight=self.in_flight(),
                record=deepcopy(record),
            )
        )
        armed = self.cut_when
        if armed is not None and armed[1](record):
            self.cut_when = None
            self.fired.append((armed[0], deepcopy(record)))
            raise PowerCutError(armed[0])


def _prepared(record: ManagementRecord) -> bool:
    return any(p.state is DispatchState.PREPARED for p in record.pending)


def _partial_exit_progress(record: ManagementRecord) -> bool:
    return any(
        p.state is DispatchState.ACKNOWLEDGED
        and p.command.step.action in EXITS
        and p.command.step.quantity is not None
        and 0 < p.cumulative_filled < p.command.step.quantity
        for p in record.pending
    )


class Reply(StrEnum):
    OPEN = "OPEN"
    """The call is in flight."""
    ANSWERED = "ANSWERED"
    SILENT = "SILENT"
    """No answer: the provider is not back yet."""
    CUT = "CUT"
    """The power cut lost the reply."""


@dataclass(slots=True, kw_only=True)
class Call:
    boot: int
    tick: int
    batch_ref: str
    reply: Reply = Reply.OPEN


class _Gate:
    """Holds one review call in flight until the power cut cancels it (never released)."""

    def __init__(self) -> None:
        self.started = asyncio.Event()
        self.release = asyncio.Event()


class _Provider:
    """``ReviewProducer`` double: a real-shaped ``PreparedReview`` per batch and a HOLD reply per
    captured position. No provider, pack or ReviewV1 claim. ``gate`` (armed for the K4 tick) keeps
    one call in flight; ``silent`` counts calls that get no answer."""

    def __init__(self, trace: _Trace) -> None:
        self.trace = trace
        self.calls: list[Call] = []
        self.gate: _Gate | None = None
        self.silent = 0

    def prepare(self, batch: ReviewBatch) -> PreparedReview:
        return PreparedReview(
            batch_ref=batch.batch_ref,
            request_ref="request:" + batch.batch_ref,
            pack_ref="synthetic-pack:" + batch.batch_ref,
            pack_sha256=hashlib.sha256(batch.batch_ref.encode("ascii")).hexdigest(),
            deadline_ns=batch.deadline_ns,
        )

    async def call(self, batch: ReviewBatch, prepared: PreparedReview) -> ReviewReply | None:
        call = Call(boot=self.trace.boot, tick=self.trace.tick, batch_ref=batch.batch_ref)
        self.calls.append(call)
        gate, self.gate = self.gate, None
        if gate is not None:
            gate.started.set()
            await gate.release.wait()
        if self.silent:
            self.silent -= 1
            call.reply = Reply.SILENT
            return None
        call.reply = Reply.ANSWERED
        return ReviewReply(prepared=prepared, answers=tuple(_hold(p) for p in batch.positions))

    def in_flight(self) -> Call | None:
        return next((c for c in self.calls if c.reply is Reply.OPEN), None)


def _hold(position: ReviewPosition) -> ReviewedPosition:
    version = position.state.state_ver
    return ReviewedPosition(
        trade_ref=position.trade_ref,
        state_ver=version,
        directive=ReviewDirective(
            action=None,
            category=ExitCategory.REGIME_CHANGE,
            state_ver=version,
            stop=None,
            reduce_fraction=None,
        ),
    )


class _Intake:
    """``ReviewSink`` double: the journalled intake outbox, idempotent by ``delivery_ref``.
    Applying a review through ``PositionManager.handle(REVIEW)`` is covered by the unit tests."""

    def __init__(self, trace: _Trace) -> None:
        self.trace = trace
        self.attempts: list[tuple[int, str]] = []
        self.effects: dict[str, ReviewDelivery] = {}

    async def deliver(self, delivery: ReviewDelivery) -> None:
        self.attempts.append((self.trace.tick, delivery.delivery_ref))
        self.effects.setdefault(delivery.delivery_ref, deepcopy(delivery))


def _review_position(record: ManagementRecord) -> ReviewPosition:
    trade = record.trade
    return ReviewPosition(
        book=trade.entry.book,
        trade_ref=trade.trade_ref,
        key=trade.entry.instrument_key,
        profile=trade.profile,
        funding_model=trade.funding_model,
        state=record.state,
        fast_entry=True,
        closed=record.closed,
    )


# ---------------------------------------------------------------------------------------------
# The mutants: manager and queue variants, each turning one check RED (lesson 81)
# ---------------------------------------------------------------------------------------------


def _never_reserved() -> bool:
    return False


class _ReductionFirstOnRecover(PositionManager):
    """Mutant: the product's recover, walking the pending actions in reverse (the reduction
    before the stop)."""

    async def recover(
        self, trade_ref: str, *, journal_deadline_ns: int | None = None
    ) -> ManagementRecord:
        del journal_deadline_ns  # This historical fault uses the synchronous journal double.
        record = self._load(trade_ref)
        for old in reversed(record.pending):
            intent_id = old.command.intent.intent_id
            progress = await self._execution.status(old.command)
            if progress.intent_id != intent_id:
                raise ValueError("status answered a different intent")
            if progress.state is DispatchState.NOT_SENT:
                if (
                    old.state is DispatchState.ACKNOWLEDGED
                    or old.cumulative_filled
                    or progress.cumulative_filled
                    or progress.confirmed_stop is not None
                    or progress.confirmed_trail
                ):
                    raise ValueError("NOT_SENT contradicts observed effects")
                if old.command.state_ver != record.state.state_ver or record.closed:
                    record = self._apply(record, progress)
                elif record.availability is ExecutionAvailability.ACTIVE:
                    record = await self._submit(record, intent_id)
            else:
                record = self._apply(record, progress, expected_intent_id=intent_id)
        return deepcopy(record)


class _RefireOnRecover(PositionManager):
    """Mutant: recover resends every pending action without reading its status first."""

    async def recover(
        self, trade_ref: str, *, journal_deadline_ns: int | None = None
    ) -> ManagementRecord:
        del journal_deadline_ns  # This historical fault uses the synchronous journal double.
        record = self._load(trade_ref)
        for old in tuple(record.pending):
            record = await self._submit(record, old.command.intent.intent_id)
        return deepcopy(record)


class _ReadsHostClock(PositionManager):
    """Mutant: the manager evaluates expiry on the router's host clock, an hour ahead."""

    def __init__(self, *, clock: ExchangeClock, **kwargs: Any) -> None:
        super().__init__(clock=_HostClock(clock), **kwargs)


class _IgnoresFundingWindowEnd(PositionManager):
    """Mutant: the manager takes a funding publication whose time has passed as still ahead (it
    ignores the end of the window [T_f - lead, T_f)), so the stale publication carried by the
    first evaluation after a reboot closes the trade."""

    async def handle(
        self,
        event: ManagementEvent,
        *,
        journal_deadline_ns: int | None = None,
        operation_horizon: ManagementOperationHorizonV1 | None = None,
    ) -> ManagementRecord:
        funding = event.facts.funding
        now = self._clock.corrected_utc_ns()
        if isinstance(funding, FundingFacts) and funding.funding_time_ns <= now:
            ahead = replace(funding, funding_time_ns=now + 1)
            event = replace(event, facts=replace(event.facts, funding=ahead))
        if operation_horizon is not None:
            return await super().handle(
                event,
                journal_deadline_ns=journal_deadline_ns,
                operation_horizon=operation_horizon,
            )
        if journal_deadline_ns is None:
            return await super().handle(event)
        return await super().handle(event, journal_deadline_ns=journal_deadline_ns)


class _SettlesFirstAfterRecover(PositionManager):
    """Mutant: the first handle after recover() only settles (it journals the event's mark on the
    product's no-decision path) and decides from the next event, so the time stop that elapsed
    while down slips past the first evaluation after the reboot."""

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.settling = False

    async def recover(
        self, trade_ref: str, *, journal_deadline_ns: int | None = None
    ) -> ManagementRecord:
        record = (
            await super().recover(trade_ref)
            if journal_deadline_ns is None
            else await super().recover(trade_ref, journal_deadline_ns=journal_deadline_ns)
        )
        self.settling = True
        return record

    async def handle(
        self,
        event: ManagementEvent,
        *,
        journal_deadline_ns: int | None = None,
        operation_horizon: ManagementOperationHorizonV1 | None = None,
    ) -> ManagementRecord:
        if self.settling:
            self.settling = False
            event = replace(event, availability=ExecutionAvailability.FROZEN)
        if operation_horizon is not None:
            return await super().handle(
                event,
                journal_deadline_ns=journal_deadline_ns,
                operation_horizon=operation_horizon,
            )
        if journal_deadline_ns is None:
            return await super().handle(event)
        return await super().handle(event, journal_deadline_ns=journal_deadline_ns)


class _ExitsWaitForReview(PositionManager):
    """Mutant: an exit decided while the book has a reserved review call waits for the review."""

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.reserved: Callable[[], bool] = _never_reserved

    async def _submit(
        self,
        record: ManagementRecord,
        intent_id: str,
        *,
        journal_deadline_ns: int | None = None,
    ) -> ManagementRecord:
        pending = next(p for p in record.pending if p.command.intent.intent_id == intent_id)
        if pending.command.step.action in EXITS and self.reserved():
            return record
        if journal_deadline_ns is None:
            return await super()._submit(record, intent_id)
        return await super()._submit(record, intent_id, journal_deadline_ns=journal_deadline_ns)


class _ReservationNeverExpires(ReviewDue):
    """Mutant: a reserved call whose reply was lost is never closed by its deadline."""

    def _begin(
        self, state: ReviewQueueState, now: int
    ) -> tuple[ReviewQueueState, ReviewBatch | None]:
        held = state.pending
        state, batch = super()._begin(replace(state, pending=()), now)
        return replace(state, pending=(*held, *state.pending)), batch


class _RecallsUncertainCall(ReviewDue):
    """Mutant: after a restart the queue sends each reserved call whose reply was lost again."""

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.recalled: set[str] = set()

    async def run_once(self, producer: ReviewProducer, sink: ReviewSink) -> ReviewBatch | None:
        for item in self.snapshot().pending:
            if item.prepared is not None and item.batch.batch_ref not in self.recalled:
                self.recalled.add(item.batch.batch_ref)
                await producer.call(deepcopy(item.batch), deepcopy(item.prepared))
        return await super().run_once(producer, sink)


class _AlertsEveryMiss(ReviewDue):
    """Mutant: every missed cycle raises a new alert (no first-miss latch per book)."""

    @staticmethod
    def _miss(state: ReviewQueueState, batch: ReviewBatch, reason: str) -> ReviewQueueState:
        return ReviewDue._miss(replace(state, missed_books=()), batch, reason)


@dataclass(frozen=True, slots=True, kw_only=True)
class Variant:
    name: str
    manager: type[PositionManager] = PositionManager
    queue: type[ReviewDue] = ReviewDue
    rates: tuple[Decimal, ...] = FUNDING_RATES
    """The funding rates of the day (only the deadline mutant and its control change them)."""


VARIANTS = {
    variant.name: variant
    for variant in (
        Variant(name="product"),
        Variant(name="harmless-funding", rates=HARMLESS_RATES),
        Variant(name="reduction-first", manager=_ReductionFirstOnRecover),
        Variant(name="refire", manager=_RefireOnRecover),
        Variant(name="host-clock", manager=_ReadsHostClock),
        Variant(name="host-clock-harmless-funding", manager=_ReadsHostClock, rates=HARMLESS_RATES),
        Variant(name="ignores-window-end", manager=_IgnoresFundingWindowEnd),
        Variant(name="settles-first", manager=_SettlesFirstAfterRecover),
        Variant(name="exits-wait", manager=_ExitsWaitForReview),
        Variant(name="never-expires", queue=_ReservationNeverExpires),
        Variant(name="recalls", queue=_RecallsUncertainCall),
        Variant(name="alerts-every-miss", queue=_AlertsEveryMiss),
    )
}


# ---------------------------------------------------------------------------------------------
# The day and its driver
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Evaluation:
    """One management evaluation: its exchange time and the funding publication it carried."""

    boot: int
    tick: int
    segment: int
    exchange_ns: int
    event_ref: str
    funding_ns: int
    first_in_boot: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class CutRecord:
    name: str
    tick: int
    points: tuple[str, ...]
    journal_pending: tuple[tuple[ManageAction, DispatchState], ...]
    record: ManagementRecord
    in_flight_batch: str | None
    reserved: tuple[str, ...]
    """The queue's reserved calls (prepared, no reply) in the durable store at the cut."""


@dataclass(slots=True, kw_only=True)
class Downtime:
    after: str
    start_ns: int
    end_ns: int
    marks: list[Decimal] = field(default_factory=list)
    """The marks the venue saw while the manager's mark stream was down (the gap)."""


@dataclass(slots=True, kw_only=True)
class DayRun:
    variant: str
    trace: _Trace
    venue: _Venue
    journal: _DayJournal
    store: _Store
    provider: _Provider
    intake: _Intake
    boots: list[int] = field(default_factory=list)
    cuts: list[CutRecord] = field(default_factory=list)
    downtimes: list[Downtime] = field(default_factory=list)
    evaluations: list[Evaluation] = field(default_factory=list)


class _Day:
    """The driver. The exchange clock, the durable stores and the venue outlive every instance."""

    def __init__(self, variant: Variant) -> None:
        trace = _Trace()
        self.variant = variant
        self.clock = _ExchangeClock(ManualClock(start_utc_ns=DAY_START_NS))
        self.trade = _day_trade()
        provider = _Provider(trace)
        self.run = DayRun(
            variant=variant.name,
            trace=trace,
            venue=_Venue(trace, quantity=self.trade.profile.quantity, stop=self.trade.profile.stop),
            journal=_DayJournal(trace, lambda: provider.in_flight() is not None),
            store=_Store(),
            provider=provider,
            intake=_Intake(trace),
        )
        self.manager: PositionManager | None = None
        self.queue: ReviewDue | None = None
        self.review_task: asyncio.Task[ReviewBatch | None] | None = None
        self.sequence = 0
        self.source = 0
        self.first_evaluation = False
        self.publication: FundingFacts | None = None

    def _manager(self) -> PositionManager:
        if self.manager is None:
            raise RuntimeError("the router is down")
        return self.manager

    def _queue(self) -> ReviewDue:
        if self.queue is None:
            raise RuntimeError("the router is down")
        return self.queue

    def _reserved(self) -> bool:
        state = self.run.store.state
        return state is not None and any(p.prepared is not None for p in state.pending)

    async def play(self) -> DayRun:
        run = self.run
        for tick in range(DAY_TICKS + 1):
            run.trace.tick = tick
            self.clock.reach(_at(tick))
            run.venue.on_mark(MARKS[tick])
            if self.manager is None:
                if tick not in BOOT_TICKS:
                    run.downtimes[-1].marks.append(MARKS[tick])
                    continue
                await self._boot(tick)
            await self._tick(tick)
        return run

    async def _boot(self, tick: int) -> None:
        """A cold start opens the trade; a reboot recovers and drains before any new event."""
        run = self.run
        run.trace.boot += 1
        run.boots.append(tick)
        manager = self.variant.manager(
            clock=self.clock,
            risk=_Risk(run.journal),
            execution=run.venue,
            journal=run.journal,
            stop_interval_ns=STOP_INTERVAL_NS,
        )
        if isinstance(manager, _ExitsWaitForReview):
            manager.reserved = self._reserved
        queue = self.variant.queue(
            clock=self.clock,
            store=run.store,
            interval_ns=REVIEW_INTERVAL_NS,
            max_per_day=REVIEWS_PER_DAY,
            timeout_ns=REVIEW_TIMEOUT_NS,
        )
        self.manager, self.queue = manager, queue
        self.first_evaluation = True
        if not tick:
            run.trace.begin("open")
            await manager.open(self.trade)
            return
        run.trace.begin("recover")
        await manager.recover(TRADE_ID)
        run.trace.begin("drain")
        await queue.drain(run.intake)
        if run.trace.boot == SILENT_BOOT:
            run.provider.silent = 1

    def _arm(self, tick: int) -> None:
        run = self.run
        if tick == K1_TICK:
            run.journal.cut_when = ("K1", _prepared)
        if tick == K2_TICK:
            run.venue.lose_reply = EXITS
            run.provider.gate = _Gate()
        if tick == K3_TICK:
            run.journal.cut_when = ("K3", _partial_exit_progress)
            run.venue.split_next_exit = True

    async def _tick(self, tick: int) -> None:
        self._arm(tick)
        points: list[str] = []
        try:
            await self._stream()
            if tick == K2_TICK:
                await self._review_in_flight()
            if tick:
                await self._evaluate(tick)
            await self._observe()
            if self.review_task is None:
                await self._review()
        except PowerCutError as cut:
            points.append(cut.point)
        if tick in CUTS:
            await self._cut(tick, points)
        elif points:
            raise RuntimeError(f"a power cut fired outside its scheduled tick {tick}: {points}")

    async def _stream(self) -> None:
        """The user stream: what the venue confirmed since the manager last heard of it."""
        manager, venue = self._manager(), self.run.venue
        for item in manager.snapshot(TRADE_ID).pending:
            intent_id = item.command.intent.intent_id
            truth = venue.truth.get(intent_id)
            if truth is None or (truth.state, truth.cumulative_filled) == (
                item.state,
                item.cumulative_filled,
            ):
                continue
            self.run.trace.begin("stream")
            await manager.progress(TRADE_ID, venue.report(intent_id))

    async def _review_in_flight(self) -> None:
        """K4: start the due review and let it reach the provider; the call stays in flight."""
        gate = self.run.provider.gate
        if gate is None:
            return
        self.run.trace.begin("review")
        task = asyncio.create_task(self._queue().run_once(self.run.provider, self.run.intake))
        self.review_task = task
        waiter = asyncio.create_task(gate.started.wait())
        await asyncio.wait((task, waiter), return_when=asyncio.FIRST_COMPLETED)
        if not waiter.done():
            waiter.cancel()
            await asyncio.wait((waiter,))

    def _funding(self, now: int) -> FundingFacts:
        """The market source restarts from its last persisted publication: the first evaluation
        after a reboot carries it (stale once its funding time passed while down)."""
        if self.publication is None or not self.first_evaluation:
            self.publication = _published(now, self.variant.rates)
        return self.publication

    async def _evaluate(self, tick: int) -> None:
        manager = self._manager()
        record = manager.snapshot(TRADE_ID)
        if record.closed:
            return
        now = _at(tick)
        funding = self._funding(now)
        share = REDUCE_AT.get(tick)
        self.sequence += 1
        event = ManagementEvent(
            trade_ref=TRADE_ID,
            sequence=self.sequence,
            event_ref=f"pcd:{tick}",
            kind=EventKind.REVIEW if share is not None else EventKind.MARK,
            expected_state_ver=record.state.state_ver,
            facts=make_facts(now_ns=now, mark=MARKS[tick], funding=funding),
            availability=ExecutionAvailability.ACTIVE,
            review=ReviewDirective(
                action=ManageAction.REDUCE,
                category=ExitCategory.THESIS_INVALIDATED,
                state_ver=record.state.state_ver,
                stop=None,
                reduce_fraction=share,
            )
            if share is not None
            else None,
        )
        trace = self.run.trace
        trace.begin("handle")
        self.run.evaluations.append(
            Evaluation(
                boot=trace.boot,
                tick=tick,
                segment=trace.segment,
                exchange_ns=now,
                event_ref=event.event_ref,
                funding_ns=funding.funding_time_ns,
                first_in_boot=self.first_evaluation,
            )
        )
        self.first_evaluation = False
        await manager.handle(event)

    async def _observe(self) -> None:
        record = self._manager().snapshot(TRADE_ID)
        self.source += 1
        self.run.trace.begin("observe")
        await self._queue().observe(_review_position(record), sequence=self.source)

    async def _review(self) -> None:
        self.run.trace.begin("review")
        await self._queue().run_once(self.run.provider, self.run.intake)

    async def _cut(self, tick: int, points: list[str]) -> None:
        """The power cut: the in-flight review call is lost, both instances are discarded."""
        run = self.run
        call = run.provider.in_flight()
        task, self.review_task = self.review_task, None
        if task is not None:
            task.cancel()
            await asyncio.wait((task,))
            failure = None if task.cancelled() else task.exception()
            if failure is not None:
                raise RuntimeError("the review task failed before the power cut") from failure
        if call is not None:
            call.reply = Reply.CUT
            points.append("K4")
        state = run.store.state
        pending = state.pending if state is not None else ()
        record = run.journal.rows[TRADE_ID]
        name, back = CUTS[tick]
        run.cuts.append(
            CutRecord(
                name=name,
                tick=tick,
                points=tuple(points),
                journal_pending=tuple((p.command.step.action, p.state) for p in record.pending),
                record=deepcopy(record),
                in_flight_batch=call.batch_ref if call is not None else None,
                reserved=tuple(p.batch.batch_ref for p in pending if p.prepared is not None),
            )
        )
        run.downtimes.append(Downtime(after=name, start_ns=_at(tick), end_ns=_at(back)))
        run.journal.cut_when = None
        run.venue.lose_reply = frozenset()
        run.venue.split_next_exit = False
        run.provider.gate = None
        self.manager, self.queue = None, None


@functools.cache
def _day(name: str) -> DayRun:
    """One SYNTHETIC day per variant and test process; the checks and pins only read it."""
    return asyncio.run(_Day(VARIANTS[name]).play())


# ---------------------------------------------------------------------------------------------
# Derived views
# ---------------------------------------------------------------------------------------------


def _actions(run: DayRun) -> dict[str, ManageAction]:
    """The management action of every intent the journal ever held (a status read carries only
    the id)."""
    return {
        p.command.intent.intent_id: p.command.step.action
        for commit in run.journal.commits
        for p in commit.record.pending
    }


def _first_commits(run: DayRun) -> dict[str, Commit]:
    """The commit that first journalled each intent: the evaluation that decided it."""
    first: dict[str, Commit] = {}
    for commit in run.journal.commits:
        for p in commit.record.pending:
            first.setdefault(p.command.intent.intent_id, commit)
    return first


def _decisions(run: DayRun) -> dict[str, ManageDecision]:
    """event_ref -> the decision its evaluation committed (later commits keep both fields)."""
    found: dict[str, ManageDecision] = {}
    for commit in run.journal.commits:
        if commit.record.decision is not None:
            found.setdefault(commit.record.event_ref, commit.record.decision)
    return found


# ---------------------------------------------------------------------------------------------
# The checks (each has its own message; each has a mutant below)
# ---------------------------------------------------------------------------------------------


def check_protection_first(run: DayRun) -> None:
    """Protection comes first on every recovery: each recover reads and settles every pending
    protective stop before it touches a reduction or the trail (a CLOSE, which PM-8 sends first
    because it flattens, is exempt)."""
    actions = _actions(run)
    touched: dict[int, list[ManageAction]] = {}
    for entry in run.venue.log:
        if entry.kind == "recover" and entry.op in {"status", "submit"}:
            touched.setdefault(entry.segment, []).append(actions[entry.intent_id])
    for order in touched.values():
        others = [index for index, action in enumerate(order) if action in AFTER_PROTECTION]
        late = [a for a in order[others[0] :] if a is ManageAction.TIGHTEN_STOP] if others else []
        assert not late, f"a recovery touched a reduction or the trail before protection: {order}"


def check_no_duplicate_or_refire(run: DayRun) -> None:
    """No duplicate venue order and no re-fire across reboots, by intent id."""
    writes = run.venue.writes
    duplicates = sorted({i for i in writes if writes.count(i) > 1})
    assert not duplicates, f"duplicate venue order for intent ids {duplicates}"
    refired = [(e.tick, e.intent_id) for e in run.venue.log if e.op == "submit" and e.refire]
    assert not refired, f"re-fire of an intent id the venue already holds: {refired}"


def check_expiry_on_exchange_clock(run: DayRun) -> None:
    """Expiry is honoured on the exchange clock: a clocked exit fires only inside its exchange
    window (a funding close in [T_f - lead, T_f), a time stop at or after the deadline), and the
    time stop that elapsed while down closes once, at the first evaluation after the reboot.

    In this driver the first evaluation of a boot is the one at its reboot tick, so "once",
    "the first evaluation of its boot" and "at the end of the downtime" are one clause, checked
    together; each clause has its own variant below (the RED of each is pinned)."""
    decisions = _decisions(run)
    lead_ns = run.journal.rows[TRADE_ID].trade.profile.funding.lead_s * NS_PER_S
    closes: list[Evaluation] = []
    for evaluation in run.evaluations:
        decision = decisions.get(evaluation.event_ref)
        reasons = {s.reason for s in decision.steps} if decision is not None else set()
        if ManageReason.FUNDING_AVOIDANCE in reasons:
            opened = evaluation.funding_ns - lead_ns
            assert opened <= evaluation.exchange_ns < evaluation.funding_ns, (
                f"a clocked exit fired outside its exchange-clock time: FUNDING_AVOIDANCE at tick "
                f"{evaluation.tick} for the funding at {evaluation.funding_ns}"
            )
        if ManageReason.TIME_STOP_HIT in reasons:
            assert evaluation.exchange_ns >= DEADLINE_NS, (
                f"a clocked exit fired outside its exchange-clock time: TIME_STOP_HIT at tick "
                f"{evaluation.tick}, before the deadline"
            )
            closes.append(evaluation)
    # A precondition of the day's schedule, not an oracle: no variant moves a cut, so nothing
    # here can turn it RED. ``test_power_cut_day_reaches_every_downtime_event`` pins it; it is
    # kept only so ``down[0]`` below names the one downtime the deadline elapsed in.
    down = [d for d in run.downtimes if d.start_ns < DEADLINE_NS < d.end_ns]
    assert len(down) == 1, "precondition: the hard deadline did not elapse while down"
    found = [(c.tick, c.first_in_boot) for c in closes]
    assert [(c.first_in_boot, c.exchange_ns) for c in closes] == [(True, down[0].end_ns)], (
        f"the time stop that elapsed while down closed at (tick, first evaluation of its boot) "
        f"{found}, not once at the first evaluation after the reboot"
    )


def check_every_action_terminal(run: DayRun) -> None:
    """Every pending action is terminal by the end of the day: the journal's management actions,
    the venue's orders and the queue's reserved calls and deliveries."""
    record = run.journal.rows[TRADE_ID]
    remaining = [(p.command.step.action, p.state) for p in record.pending]
    assert not remaining, f"management actions are still pending at the end: {remaining}"
    missing = sorted(set(_actions(run)) - set(record.completed_ids))
    assert not missing, f"management actions without a terminal state: {missing}"
    working = sorted(i for i, p in run.venue.truth.items() if p.state not in TERMINAL)
    assert not working, f"venue orders still working at the end: {working}"
    queue = run.store.state
    assert queue is not None, "the review queue never committed"
    reserved = [p.batch.batch_ref for p in queue.pending]
    assert not reserved, f"a reserved review call never ended: {reserved}"
    undelivered = [d.delivery_ref for d in queue.deliveries]
    assert not undelivered, f"review deliveries were never drained: {undelivered}"


def check_lost_review_never_recalled(run: DayRun) -> None:
    """A provider review whose reply was lost is never called again after a reboot."""
    refs = [c.batch_ref for c in run.provider.calls]
    repeated = sorted({r for r in refs if refs.count(r) > 1})
    assert not repeated, f"a review call was sent to the provider again: {repeated}"
    for cut in run.cuts:
        again = [c.tick for c in run.provider.calls if c.batch_ref == cut.in_flight_batch]
        assert all(tick <= cut.tick for tick in again), (
            f"the review call lost at {cut.name} was sent to the provider again at ticks {again}"
        )


def check_first_miss_alerted_once(run: DayRun) -> None:
    """The first missed review cycle of the outage is alerted, exactly once."""
    lost = [c.in_flight_batch for c in run.cuts if c.in_flight_batch is not None]
    assert lost, "no review call was in flight at a power cut"
    queue = run.store.state
    assert queue is not None, "the review queue never committed"
    alerts = [(a.batch_ref, a.reason) for a in queue.alerts]
    assert len(alerts) == 1, f"the review outage raised {len(alerts)} alerts, not exactly one"
    assert alerts == [(lost[0], "NO_REVIEW_REPLY")], f"the alert is not the first miss: {alerts}"


def check_exits_never_wait_for_review(run: DayRun) -> None:
    """Decided exits never wait for another review: every CLOSE or REDUCE is sent in the
    evaluation that decided it, one of them while a periodic review call was in flight."""
    actions = _actions(run)
    first = _first_commits(run)
    sent: dict[str, int] = {}
    for entry in run.venue.log:
        if entry.op == "submit":
            sent.setdefault(entry.intent_id, entry.segment)
    exits = [i for i, a in actions.items() if a in EXITS]
    waited = [(first[i].tick, actions[i]) for i in exits if sent.get(i) != first[i].segment]
    assert not waited, f"a decided exit waited: not sent in its deciding evaluation {waited}"
    during = [i for i in exits if first[i].review_in_flight]
    assert during, "no decided exit was recorded while a periodic review call was in flight"


CHECKS: tuple[Callable[[DayRun], None], ...] = (
    check_protection_first,
    check_no_duplicate_or_refire,
    check_expiry_on_exchange_clock,
    check_every_action_terminal,
    check_lost_review_never_recalled,
    check_first_miss_alerted_once,
    check_exits_never_wait_for_review,
)


def test_power_cut_day_holds_every_assertion() -> None:
    run = _day("product")
    for check in CHECKS:
        check(run)


def test_power_cut_day_reaches_every_kill_point() -> None:
    """Pins the kill points the SYNTHETIC day actually fired, so no check passes vacuously."""
    run = _day("product")
    stop, trail = ManageAction.TIGHTEN_STOP, ManageAction.ADD_TRAIL
    reduce = ManageAction.REDUCE
    prepared, acked = DispatchState.PREPARED, DispatchState.ACKNOWLEDGED
    # Three reboots, each cut at its kill points.
    assert run.boots == [0, 3, 18, 82]
    assert [(c.name, c.tick, c.points) for c in run.cuts] == [
        ("cut-1", 1, ("K1",)),
        ("cut-2", 16, ("K2", "K4")),
        ("cut-3", 78, ("K3",)),
    ]
    assert [c.journal_pending for c in run.cuts] == [
        ((trail, prepared),),
        ((stop, acked), (reduce, prepared)),
        ((reduce, acked),),
    ]
    # K1: the PREPARED commit was persisted and the venue saw nothing before the cut.
    assert [point for point, _ in run.journal.fired] == ["K1", "K3"]
    assert not [e for e in run.venue.log if e.boot == 1]
    # K2: the venue applied the reduction and its reply was lost.
    assert [(e.tick, e.action) for e in run.venue.log if e.op == "lost"] == [(16, reduce)]
    # K3: the first progress commit of the split reduction; the rest filled while down.
    k3 = run.journal.fired[1][1]
    assert [
        (p.command.step.action, p.state, p.cumulative_filled, p.command.step.quantity)
        for p in k3.pending
    ] == [(reduce, acked, D("1.050"), D("2.1"))]
    assert [(f.tick, f.source, f.quantity) for f in run.venue.fills] == [
        (16, "REDUCE", D(3)),
        (78, "REDUCE", D("1.050")),
        (79, "REDUCE", D("1.050")),
        (82, "CLOSE", D("4.900")),
    ]
    # K4: the reserved call was in flight at cut-2; the next boot's first call got no answer.
    lost = run.cuts[1].in_flight_batch
    assert lost is not None
    assert run.cuts[1].reserved == (lost,)
    assert [(c.boot, c.tick, c.reply) for c in run.provider.calls] == [
        (1, 0, Reply.ANSWERED),
        (2, 16, Reply.CUT),
        (3, 18, Reply.SILENT),
        (3, 34, Reply.ANSWERED),
        (3, 50, Reply.ANSWERED),
        (3, 66, Reply.ANSWERED),
    ]
    assert run.provider.calls[1].batch_ref == lost
    assert len(run.intake.effects) == 4


def test_power_cut_day_reaches_every_downtime_event() -> None:
    """Pins the downtime events: the mark-stream gap (D3), a funding time with its whole window
    (D2) and the hard deadline (D1), each inside a downtime (D1 inside exactly one, the schedule
    precondition of ``check_expiry_on_exchange_clock``)."""
    run = _day("product")
    assert [(d.after, d.marks) for d in run.downtimes] == [
        ("cut-1", [D("98.80")]),
        ("cut-2", [D("101.60")]),
        ("cut-3", [D("101.20"), D("100.90"), D("101.10")]),
    ]
    # D3: the manager never evaluated the dip the venue saw in the gap.
    assert min(MARKS[e.tick] for e in run.evaluations) > D("98.80")
    lead_ns = run.journal.rows[TRADE_ID].trade.profile.funding.lead_s * NS_PER_S
    second, third = run.downtimes[1], run.downtimes[2]
    assert second.start_ns < FUNDING_TIMES[0] - lead_ns
    assert FUNDING_TIMES[0] < second.end_ns
    assert third.start_ns < DEADLINE_NS < third.end_ns
    spanning = [d.after for d in run.downtimes if d.start_ns < DEADLINE_NS < d.end_ns]
    assert spanning == ["cut-3"]
    # The first evaluation of each boot carries the persisted (stale) publication.
    assert [(e.tick, e.funding_ns) for e in run.evaluations if e.first_in_boot] == [
        (1, FUNDING_TIMES[0]),
        (3, FUNDING_TIMES[0]),
        (18, FUNDING_TIMES[0]),
        (82, FUNDING_TIMES[2]),
    ]
    # D2 mattered: up inside its window, the manager would have closed for the funding.
    held = run.cuts[1].record
    missed = decide_manage(
        held.trade.profile,
        held.state,
        make_facts(now_ns=_at(17), mark=MARKS[17], funding=_published(_at(17))),
        held.trade.filters,
    )
    assert ManageReason.FUNDING_AVOIDANCE in {s.reason for s in missed.steps}


def test_power_cut_day_recovers_protection_first_and_ends_flat() -> None:
    """Pins every recovery, the exits decided during the in-flight review and the day's end."""
    run = _day("product")
    actions = _actions(run)
    stop, trail = ManageAction.TIGHTEN_STOP, ManageAction.ADD_TRAIL
    reduce, close = ManageAction.REDUCE, ManageAction.CLOSE
    recovered: dict[int, list[tuple[str, ManageAction]]] = {}
    for entry in run.venue.log:
        if entry.kind == "recover" and entry.op in {"status", "submit"}:
            recovered.setdefault(entry.boot, []).append((entry.op, actions[entry.intent_id]))
    assert recovered == {
        2: [("status", trail), ("submit", trail)],
        3: [("status", stop), ("status", reduce)],
        4: [("status", reduce)],
    }
    first = _first_commits(run)
    assert sorted((c.tick, actions[i]) for i, c in first.items() if c.review_in_flight) == [
        (16, reduce),
        (16, stop),
    ]
    assert [(e.tick, actions[e.intent_id]) for e in run.venue.log if e.op == "report"] == [
        (3, trail)
    ]
    assert sorted(a.value for a in actions.values()) == [
        trail.value,
        close.value,
        reduce.value,
        reduce.value,
        stop.value,
    ]
    record = run.journal.rows[TRADE_ID]
    assert record.closed
    assert record.state.state_ver == 6
    assert len(record.completed_ids) == 5
    assert run.venue.position == 0
    assert run.venue.stop == D("100.27")
    assert run.venue.trail_placed


# ---------------------------------------------------------------------------------------------
# Mutants: each turns one check RED (lesson 81)
# ---------------------------------------------------------------------------------------------


def _red(name: str, check: Callable[[DayRun], None], match: str) -> None:
    run = _day(name)
    with pytest.raises(AssertionError, match=match):
        check(run)


def test_mutant_recovering_the_reduction_before_the_stop_is_red() -> None:
    _red("reduction-first", check_protection_first, r"before protection")


def test_mutant_resending_on_recover_without_status_is_red() -> None:
    _red("refire", check_no_duplicate_or_refire, r"re-fire of an intent id")


def test_mutant_reading_the_host_clock_is_red() -> None:
    """The opening of the funding window: an hour ahead, the host clock is inside [04:10, 04:20)
    at exchange 03:15 (tick 13), where the 04:20 rate closes the 10 units (0.006 x 10 x 101.20 =
    6.072 >= phi_hard R_usd = 5), long before the deadline."""
    _red(
        "host-clock",
        check_expiry_on_exchange_clock,
        r"outside its exchange-clock time: FUNDING_AVOIDANCE at tick 13 for the funding at "
        rf"{FUNDING_TIMES[0]}",
    )


def test_mutant_ignoring_the_end_of_the_funding_window_is_red() -> None:
    """The end of the funding window: the first evaluation after the second reboot (04:30, tick
    18) carries the stale 04:20 publication; taken as still ahead it closes the 7 units (0.006 x
    7 x 102.00 = 4.284 >= phi_hard R_usd = 3.5) after the funding time."""
    _red(
        "ignores-window-end",
        check_expiry_on_exchange_clock,
        r"outside its exchange-clock time: FUNDING_AVOIDANCE at tick 18 for the funding at "
        rf"{FUNDING_TIMES[0]}",
    )


def test_mutant_reaching_the_time_stop_on_the_host_clock_is_red() -> None:
    """The deadline (never earlier, never on the host clock): on the day with a harmless 04:20
    rate no funding close comes first, and the host clock reaches the 20:00 deadline at exchange
    19:00 (tick 76) while the router is up. The control: the product on that day makes the same
    decisions as on the product day and holds the check, so the RED is the clock's."""
    control = _day("harmless-funding")
    assert _decisions(control) == _decisions(_day("product"))
    check_expiry_on_exchange_clock(control)
    _red(
        "host-clock-harmless-funding",
        check_expiry_on_exchange_clock,
        r"outside its exchange-clock time: TIME_STOP_HIT at tick 76, before the deadline",
    )


def test_mutant_settling_at_the_first_evaluation_after_a_reboot_is_red() -> None:
    """Once, at the first evaluation after the reboot: the deadline elapsed while down, and the
    manager that only settles at its first post-reboot evaluation (20:30, tick 82) closes one
    evaluation late (20:45, tick 83)."""
    _red(
        "settles-first",
        check_expiry_on_exchange_clock,
        r"closed at \(tick, first evaluation of its boot\) \[\(83, False\)\], not once at the "
        r"first evaluation after the reboot",
    )


def test_mutant_whose_reserved_call_never_expires_is_red() -> None:
    _red("never-expires", check_every_action_terminal, r"reserved review call never ended")


def test_mutant_recalling_the_lost_review_after_a_reboot_is_red() -> None:
    _red("recalls", check_lost_review_never_recalled, r"sent to the provider again")


def test_mutant_alerting_every_missed_cycle_is_red() -> None:
    _red("alerts-every-miss", check_first_miss_alerted_once, r"not exactly one")


def test_mutant_holding_exits_for_a_reserved_review_is_red() -> None:
    _red("exits-wait", check_exits_never_wait_for_review, r"a decided exit waited")
