"""OP17 quota properties of the real ReviewDue: never above the cap, FAST reviews served first.

Plan OP17 (.cache/p10-design/PLAN.md): the quota purposes FAST_REVIEW and MANAGE under
manage.review.max_per_day (24); the tests "quota properties: never above the cap, and FAST
reviews are served first"; the mutation "a FAST entry review not queued at HEAD"; the CallBudget
order ARMING > FAST_REVIEW > DISCUSSION > MANAGE > FORECAST. Hypothesis drives arbitrary
interleavings of observe, notice, run_once, drain, acknowledge_alert and restarts on the exchange
clock (UTC day boundaries included), over PAPER and LIVE books, with replies that answer, never
come, arrive late, are lost, are refused before any call, or whose preparation fails (in every run
that carries that reply, so consecutive such runs are a persistent producer defect), and checks:

* P1: the reservations of every UTC day never exceed max_per_day.
* P2: while a FAST entry awaits its first review in a book without a call in flight, a run with
  quota left reserves that book's FAST_REVIEW batch with a FAST entry at its HEAD, so a FAST batch
  is reserved before any non-FAST one due in the same run. While FAST entries wait behind their
  own book's call in flight, a MANAGE batch never takes the units they need: it is reserved only
  while the day's reservations plus those books stay below the cap. A batch is FAST_REVIEW exactly
  when its book holds such an entry, and it covers every open position of its book.
* P3: quota exhaustion never drops a FAST wake silently, and no book misses its cycle unalerted
  (REQ-11-12). The FIRST_FILL wake stays queued; every FAST book of a run without quota is left in
  the missed-cycle state with its own REVIEW_QUOTA alert (unless that book's earlier miss is still
  unresolved or its own uncertain call expires in that run; the skip is that book's alone); in a
  run that refuses every due book for want of quota (the units held for FAST entries behind their
  own book's call in flight included), every cadence-due book enters the missed state the same
  way; every book enters the missed state together with an alert; and once the UTC day rolls the
  review is served while the position is open.
* P4: a reserved call consumes quota and is never repeated. In every committed state
  reserved_today equals the reservations of its UTC day (lost, empty, late and refused calls
  included); no batch is prepared or called twice; every reservation is prepared in its own run
  (a run whose intake outbox holds a delivery the intake does not acknowledge stops before it
  reserves, so no unit is spent on a call that is certainly never sent); and a book is reserved
  again only after a new cause: a FAST entry, an event notice, the cadence or the time-stop
  notice window. A failed preparation gives back the wakes its reservation took
  (``ReviewDue._abandon``), and these are the only causes that may serve twice, each at most once
  per position: a FAST entry's FIRST_FILL wake, and a position's event wakes (a notice or the
  time-stop notice). Besides the FIRST_FILL give-back, a given-back event wake is the one
  allowed re-reservation cause per position. No FIRST_FILL wake and no event wake is ever
  journalled back beyond its one give-back, so a persistent preparation failure spends at most
  two units on a FAST entry's FIRST_FILL wake and at most one extra unit per position on its
  event wakes.

The oracle is a model the test keeps from its own operations (opened, closed and noticed
positions, the clock) and from the reservations journalled in the store; it never asks ReviewDue
which batch is due. Each property has an in-test mutant of ReviewDue (one method recompiled from
its real source with one change) that turns it RED on a concrete program, beside the positive
control of the real queue on the same program (lesson 81); the OP17 mutation has its own named
test. The doubles are those of test_review_due.py; all values are SYNTHETIC.
"""

import asyncio
import inspect
import re
import textwrap
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, replace
from enum import StrEnum
from functools import cache
from types import CodeType, FunctionType

import pytest
from hypothesis import given
from hypothesis import strategies as st

from tests.unit.position.support import FILL_NS, HOLD_NS, HOUR_NS
from tests.unit.position.test_review_due import (
    INTERVAL_NS,
    TIMEOUT_NS,
    _Clock,
    _position,
    _Producer,
    _Sink,
    _Store,
)
from trader.plans import review as review_module
from trader.plans.review import (
    DAY_NS,
    EVENT_DEDUPE_NS,
    TIME_STOP_NOTICE_NS,
    PreparedReview,
    ReviewAlert,
    ReviewBatch,
    ReviewDelivery,
    ReviewDue,
    ReviewedPosition,
    ReviewPosition,
    ReviewPurpose,
    ReviewQueueState,
    ReviewReply,
    ReviewUnavailableError,
    ReviewWake,
)
from trader_domain.manage_eval import hard_deadline, start_state
from trader_domain.manage_vocab import ExitCategory, ReviewDirective
from trader_domain.risk_intent import RiskBook

type Key = tuple[RiskBook, str]

DAY0_NS = FILL_NS // DAY_NS * DAY_NS
"""The UTC midnight that opens the day of FILL_NS."""
START_NS = FILL_NS + HOUR_NS
"""The start of the concrete programs, far from both UTC midnights of its day."""
MAX_OPS = 16
MAX_OPEN = 4
SETTLE_LIMIT = 12
"""Settle steps after a program: per FAST book at most a wait, a day roll and a run."""
BOOKS = (RiskBook.PAPER, RiskBook.LIVE)
EVENTS = tuple(w for w in ReviewWake if w not in {ReviewWake.FIRST_FILL, ReviewWake.PERIODIC})
LOSSES = frozenset({"synthetic provider reply lost", "synthetic intake reply lost"})
"""The OSError texts of the doubles: a lost provider reply and a lost intake acknowledgement."""
PREPARE_FAILURE = "synthetic pack build failure"
"""The OSError text of a failed preparation (Reply.FAILS)."""


class Reply(StrEnum):
    """What happens to one call (UNAVAILABLE: prepare refuses, so no call is sent; FAILS: prepare
    raises an OSError, not ReviewUnavailableError, so no call is sent either)."""

    ANSWER = "ANSWER"
    NONE = "NONE"
    LATE = "LATE"
    LOST = "LOST"
    UNAVAILABLE = "UNAVAILABLE"
    FAILS = "FAILS"


# ---------------------------------------------------------------------------------------------
# Programs: the operations Core, the scheduler and the operator perform on the queue
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Open:
    """Core reports a new open position of ``book``, filled ``lag_ns`` ago; ``fast`` = FAST."""

    book: RiskBook
    fast: bool
    lag_ns: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Close:
    """Core reports the ``pick``-th open position (in key order) closed."""

    pick: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Notice:
    """An event wake for the ``pick``-th open position."""

    pick: int
    reason: ReviewWake


@dataclass(frozen=True, slots=True, kw_only=True)
class Advance:
    """The exchange clock moves on by ``ns``."""

    ns: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Roll:
    """The exchange clock moves to the next UTC midnight plus ``offset_ns`` (never backwards)."""

    offset_ns: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Run:
    """One run_once; the call gets ``reply`` and the intake loses its acknowledgement or not."""

    reply: Reply
    lose_ack: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class Drain:
    """A delivery retry, with or without a lost intake acknowledgement."""

    lose_ack: bool


@dataclass(frozen=True, slots=True)
class Acknowledge:
    """The operator acknowledges the oldest alert."""


@dataclass(frozen=True, slots=True)
class Restart:
    """A new ReviewDue on the same journal (a process restart)."""


type Op = Open | Close | Notice | Advance | Roll | Run | Drain | Acknowledge | Restart


@dataclass(frozen=True, slots=True, kw_only=True)
class Program:
    cap: int
    start_ns: int
    ops: tuple[Op, ...]


# ---------------------------------------------------------------------------------------------
# The trace: what the test observed, with its own model beside it
# ---------------------------------------------------------------------------------------------


@dataclass(slots=True, kw_only=True)
class _Entry:
    """The test's model of one open position (never read from ReviewDue's slots)."""

    position: ReviewPosition
    window_ns: int
    last_review_ns: int
    awaiting_fast: bool
    noticed: bool = False
    given_back: bool = False
    """A failed preparation already gave this FAST entry's FIRST_FILL wake back (once only)."""
    events_given_back: bool = False
    """A failed preparation already gave this position's event wakes back (once only); read from
    the journal by ``_Executor._give_back``."""

    def caused(self, at_ns: int) -> bool:
        """A new reason to review since the last reservation that covered this position.

        An over-approximation of ReviewDue's causes, which is all P4 needs (a reservation must
        have a cause here; a cause here need not lead to a reservation). ReviewDue drops an event
        notice that comes within EVENT_DEDUPE_NS (30 min) of the position's last event while the
        position has no wake queued, drops its time-stop wake in the same way, and wakes for the
        time stop only in a run inside the notice window; a notice or a passed window counts here
        in every case. ``noticed`` is also set again when a failed preparation gives this
        position's event wakes back, once per position (``_Executor._give_back``): that is the one
        re-reservation cause of its event wakes. ``awaiting_fast`` is exact: the FIRST_FILL wake,
        given back once after a failed preparation. P3 reads only the exact causes: the
        FIRST_FILL wake and the cadence.
        """
        return (
            self.awaiting_fast
            or self.noticed
            or at_ns - self.last_review_ns >= INTERVAL_NS
            or self.last_review_ns < self.window_ns <= at_ns
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class RunRecord:
    """One run_once: the model before it and the journalled outcome after it.

    ``free_fast``: FAST entries awaiting their first review whose book has no call in flight;
    ``held_fast_books``: books with a call in flight that hold a FAST entry awaiting review;
    ``intake_blocked``: the intake loses its acknowledgement while the journalled outbox holds a
    delivery the drain hands to it (an open position at the answered version, before the
    prepared deadline), so the run stops at its first drain;
    ``reserved_before``: reservations already journalled on the UTC day of ``at_ns``;
    ``reserved_after``: the journalled reserved_today after the run;
    ``expiring_books``: books whose reserved call reaches its deadline at this run;
    ``caused_books``: books holding a position with a new cause (``_Entry.caused``);
    ``cadence_books``: books without a call in flight holding an open position whose review
    cadence is due (an exact cause of ReviewDue's, unlike ``caused_books``);
    ``queued_fast_after``: positions whose FIRST_FILL wake is journalled after the run;
    ``lost_fast_wakes``: FAST entries still awaiting review whose FIRST_FILL wake is gone;
    ``extra_fast_wakes``: journalled FIRST_FILL wakes of positions the model says no longer await
    their FAST review (a wake given back beyond its one give-back);
    ``extra_event_wakes``: positions a failed preparation of this run gave event wakes back
    although an earlier one already had (a give-back beyond the one per position).
    """

    at_ns: int
    settle: bool
    reserved_before: int
    reserved_after: int
    free_fast: frozenset[Key]
    held_fast_books: frozenset[RiskBook]
    intake_blocked: bool
    fast_books: frozenset[RiskBook]
    expiring_books: frozenset[RiskBook]
    open_keys: frozenset[Key]
    caused_books: frozenset[RiskBook]
    cadence_books: frozenset[RiskBook]
    missed_before: frozenset[RiskBook]
    alerts_before: frozenset[str]
    missed_after: frozenset[RiskBook]
    alerts_after: tuple[ReviewAlert, ...]
    reservations: tuple[ReviewBatch, ...]
    queued_fast_after: frozenset[Key]
    lost_fast_wakes: frozenset[Key]
    extra_fast_wakes: frozenset[Key]
    extra_event_wakes: frozenset[Key]


@dataclass(frozen=True, slots=True, kw_only=True)
class Trace:
    cap: int
    runs: tuple[RunRecord, ...]
    history: tuple[ReviewQueueState, ...]
    reservations: tuple[ReviewBatch, ...]
    prepared_refs: tuple[str, ...]
    called_refs: tuple[str, ...]
    unserved_fast: frozenset[Key]


def _trade_ref(index: int) -> str:
    return f"trd_01KR{index:022d}"


def _hold(position: ReviewPosition) -> ReviewedPosition:
    version = position.state.state_ver
    directive = ReviewDirective(
        action=None,
        category=ExitCategory.THESIS_INVALIDATED,
        state_ver=version,
        stop=None,
        reduce_fraction=None,
    )
    return ReviewedPosition(trade_ref=position.trade_ref, state_ver=version, directive=directive)


def _occupancy(
    state: ReviewQueueState | None, at_ns: int
) -> tuple[dict[RiskBook, int], frozenset[RiskBook]]:
    """Books with a reserved call before its deadline (with that deadline), and books whose
    reserved call has reached its deadline at ``at_ns``."""
    live: dict[RiskBook, int] = {}
    expiring: set[RiskBook] = set()
    for item in state.pending if state is not None else ():
        deadline = item.batch.deadline_ns if item.prepared is None else item.prepared.deadline_ns
        assert deadline is not None
        if at_ns < deadline:
            live[item.batch.book] = deadline
        else:
            expiring.add(item.batch.book)
    return live, frozenset(expiring)


def _queued_fast(state: ReviewQueueState) -> frozenset[Key]:
    """The positions whose FIRST_FILL wake is journalled in ``state``."""
    return frozenset(
        (slot.position.book, slot.position.trade_ref)
        for slot in state.slots
        if ReviewWake.FIRST_FILL in slot.wakes
    )


class _ReplyProducer(_Producer):
    """The producer double of test_review_due.py with one reply mode per call.

    It finds its own batch in the journal by reference: the parent reads ``pending[0]``, which is
    another book's call while an uncertain call of that book is still within its deadline.
    """

    def __init__(self, store: _Store, clock: _Clock) -> None:
        super().__init__(store)
        self.exchange_clock = clock
        self.reply = Reply.ANSWER
        self.asked: list[str] = []

    def _journalled(self, batch: ReviewBatch) -> PreparedReview | None:
        state = self.store.state
        assert state is not None
        (prepared,) = [p.prepared for p in state.pending if p.batch.batch_ref == batch.batch_ref]
        return prepared

    def prepare(self, batch: ReviewBatch) -> PreparedReview:
        self.asked.append(batch.batch_ref)
        assert self._journalled(batch) is None, "the reservation is journalled before prepare"
        if self.reply is Reply.UNAVAILABLE:
            raise ReviewUnavailableError("no actual strict ReviewV1 capability")
        if self.reply is Reply.FAILS:
            raise OSError(PREPARE_FAILURE)
        prepared = PreparedReview(
            batch_ref=batch.batch_ref,
            request_ref="request:" + batch.batch_ref,
            pack_ref="synthetic-pack:" + batch.batch_ref,
            pack_sha256="a" * 64,
            deadline_ns=batch.deadline_ns,
        )
        self.prepared.append(prepared)
        return prepared

    async def call(self, batch: ReviewBatch, prepared: PreparedReview) -> ReviewReply | None:
        assert self._journalled(batch) == prepared, "the prepared identity is journalled first"
        self.calls.append(batch)
        if self.reply is Reply.LOST:
            raise OSError("synthetic provider reply lost")
        if self.reply is Reply.NONE:
            return None
        if self.reply is Reply.LATE:
            assert prepared.deadline_ns is not None
            self.exchange_clock.now = max(self.exchange_clock.now, prepared.deadline_ns)
        return ReviewReply(prepared=prepared, answers=tuple(_hold(p) for p in batch.positions))


class _Executor:
    """Runs one program on one queue class and keeps the model and the run records."""

    def __init__(
        self, queue_type: type[ReviewDue], template: ReviewPosition, program: Program
    ) -> None:
        self.queue_type, self.template, self.program = queue_type, template, program
        self.clock = _Clock()
        self.clock.now = program.start_ns
        self.store = _Store()
        self.producer = _ReplyProducer(self.store, self.clock)
        self.sink = _Sink()
        self.queue = self._fresh_queue()
        self.entries: dict[Key, _Entry] = {}
        self.reserved: dict[str, ReviewBatch] = {}
        self.runs: list[RunRecord] = []
        self.sequence = 0
        self.opened = 0
        self.scanned = 0

    def _fresh_queue(self) -> ReviewDue:
        return self.queue_type(
            clock=self.clock,
            store=self.store,
            interval_ns=INTERVAL_NS,
            max_per_day=self.program.cap,
            timeout_ns=TIMEOUT_NS,
        )

    def _next_sequence(self) -> int:
        self.sequence += 1
        return self.sequence

    def _reserved_on(self, at_ns: int) -> int:
        return sum(1 for b in self.reserved.values() if b.created_ns // DAY_NS == at_ns // DAY_NS)

    def _scan(self) -> tuple[ReviewBatch, ...]:
        """The reservations journalled since the last scan; each one updates the model."""
        batches = [item.batch for s in self.store.history[self.scanned :] for item in s.pending]
        self.scanned = len(self.store.history)
        found: list[ReviewBatch] = []
        for batch in batches:
            if batch.batch_ref in self.reserved:
                continue
            self.reserved[batch.batch_ref] = batch
            found.append(batch)
            for position in batch.positions:
                entry = self.entries.get((batch.book, position.trade_ref))
                if entry is not None:
                    entry.last_review_ns = batch.created_ns
                    entry.awaiting_fast = entry.noticed = False
        return tuple(found)

    async def execute(self) -> Trace:
        for op in self.program.ops:
            await self._apply(op)
            self._scan()
        await self._settle()
        return Trace(
            cap=self.program.cap,
            runs=tuple(self.runs),
            history=tuple(self.store.history),
            reservations=tuple(self.reserved.values()),
            prepared_refs=tuple(self.producer.asked),
            called_refs=tuple(batch.batch_ref for batch in self.producer.calls),
            unserved_fast=frozenset(k for k, e in self.entries.items() if e.awaiting_fast),
        )

    async def _apply(self, op: Op) -> None:
        match op:
            case Open():
                await self._open(op)
            case Close() | Notice():
                await self._touch(op)
            case Advance(ns=ns):
                self.clock.now += ns
            case Roll(offset_ns=offset_ns):
                midnight = (self.clock.now // DAY_NS + 1) * DAY_NS
                self.clock.now = max(self.clock.now, midnight + offset_ns)
            case Run(reply=reply, lose_ack=lose_ack):
                await self._run(reply, lose_ack=lose_ack, settle=False)
            case Drain(lose_ack=lose_ack):
                await self._drain(lose_ack=lose_ack)
            case Acknowledge():
                state = self.store.state
                if state is not None and state.alerts:
                    await self.queue.acknowledge_alert(state.alerts[0].alert_ref)
            case Restart():
                self.queue = self._fresh_queue()

    async def _open(self, op: Open) -> None:
        if len(self.entries) >= MAX_OPEN:
            return
        fill_ns = self.clock.now - op.lag_ns
        position = replace(
            self.template,
            book=op.book,
            trade_ref=_trade_ref(self.opened),
            state=start_state(self.template.profile, fill_ns=fill_ns),
            fast_entry=op.fast,
        )
        self.opened += 1
        await self.queue.observe(position, sequence=self._next_sequence())
        self.entries[(op.book, position.trade_ref)] = _Entry(
            position=position,
            window_ns=hard_deadline(position.profile, position.state) - TIME_STOP_NOTICE_NS,
            last_review_ns=fill_ns,
            awaiting_fast=op.fast,
        )

    async def _touch(self, op: Close | Notice) -> None:
        if not self.entries:
            return
        key = sorted(self.entries)[op.pick % len(self.entries)]
        entry = self.entries[key]
        if isinstance(op, Close):
            closed = replace(entry.position, closed=True)
            await self.queue.observe(closed, sequence=self._next_sequence())
            del self.entries[key]
        else:
            await self.queue.notice(key[0], key[1], op.reason, sequence=self._next_sequence())
            entry.noticed = True

    def _handed_to_intake(self, delivery: ReviewDelivery, at_ns: int) -> bool:
        """The drain hands this journalled delivery to the intake: its position is open at the
        answered version and the prepared deadline has not passed."""
        assert delivery.prepared.deadline_ns is not None
        entry = self.entries.get((delivery.book, delivery.answer.trade_ref))
        return (
            entry is not None
            and entry.position.state.state_ver == delivery.answer.state_ver
            and at_ns < delivery.prepared.deadline_ns
        )

    async def _drain(self, *, lose_ack: bool) -> None:
        self.sink.lose_ack = lose_ack
        try:
            await self.queue.drain(self.sink)
        except OSError as error:
            if str(error) not in LOSSES:
                raise
        finally:
            self.sink.lose_ack = False

    async def _run(self, reply: Reply, *, lose_ack: bool, settle: bool) -> None:
        at_ns, before = self.clock.now, self.store.state
        live, expiring = _occupancy(before, at_ns)
        awaiting = frozenset(k for k, e in self.entries.items() if e.awaiting_fast)
        open_keys = frozenset(self.entries)
        caused = frozenset(k[0] for k, e in self.entries.items() if e.caused(at_ns))
        cadence = frozenset(
            k[0]
            for k, e in self.entries.items()
            if k[0] not in live and at_ns - e.last_review_ns >= INTERVAL_NS
        )
        reserved_before = self._reserved_on(at_ns)
        missed_before = frozenset(before.missed_books) if before is not None else frozenset()
        alerts_before = (
            frozenset(a.alert_ref for a in before.alerts) if before is not None else frozenset()
        )
        outbox = before.deliveries if before is not None else ()
        stuck = lose_ack and any(self._handed_to_intake(d, at_ns) for d in outbox)
        self.producer.reply, self.sink.lose_ack = reply, lose_ack
        try:
            await self.queue.run_once(self.producer, self.sink)
        except OSError as error:
            failed = reply is Reply.FAILS and str(error) == PREPARE_FAILURE
            if str(error) not in LOSSES and not failed:
                raise
        finally:
            self.sink.lose_ack = False
        reservations = self._scan()
        after = self.store.state
        assert after is not None, "run_once journals its queue state before any call"
        again = (
            self._give_back(reservations, awaiting, after) if reply is Reply.FAILS else frozenset()
        )
        still = frozenset(k for k, e in self.entries.items() if e.awaiting_fast)
        queued = _queued_fast(after)
        self.runs.append(
            RunRecord(
                at_ns=at_ns,
                settle=settle,
                reserved_before=reserved_before,
                reserved_after=after.reserved_today,
                free_fast=frozenset(k for k in awaiting if k[0] not in live),
                held_fast_books=frozenset(k[0] for k in awaiting if k[0] in live),
                intake_blocked=stuck,
                fast_books=frozenset(k[0] for k in awaiting),
                expiring_books=expiring,
                open_keys=open_keys,
                caused_books=caused,
                cadence_books=cadence,
                missed_before=missed_before,
                alerts_before=alerts_before,
                missed_after=frozenset(after.missed_books),
                alerts_after=after.alerts,
                reservations=reservations,
                queued_fast_after=queued,
                lost_fast_wakes=still - queued,
                extra_fast_wakes=queued - still,
                extra_event_wakes=again,
            )
        )

    def _give_back(
        self,
        reservations: tuple[ReviewBatch, ...],
        awaiting: frozenset[Key],
        after: ReviewQueueState,
    ) -> frozenset[Key]:
        """The model of a failed preparation (Reply.FAILS). Every reservation of the run reached
        prepare (the intake is drained before the reservation), which raised.

        * FIRST_FILL, from the model alone: each FAST entry of the batch's book that awaited its
          review before the run gets its FIRST_FILL wake back, once per entry.
        * Event wakes, read from the journal. The model over-approximates the event causes (a
          deduplicated notice counts too), so it cannot tell which event wakes the reservation
          took. The reservation cleared every wake of its book in this run, and nothing ran
          before ``_abandon`` gave wakes back. So the event wakes the journal holds on the book's
          slots after the run are exactly the given-back ones. An entry's first event give-back
          is its one allowed re-reservation cause (``noticed`` again).

        Returns the entries given event wakes back again, beyond that one give-back.
        """
        again: set[Key] = set()
        for batch in reservations:
            for key in sorted(awaiting):
                entry = self.entries.get(key)
                if key[0] is batch.book and entry is not None and not entry.given_back:
                    entry.awaiting_fast = entry.given_back = True
            for slot in after.slots:
                key = (slot.position.book, slot.position.trade_ref)
                entry = self.entries.get(key)
                events = set(slot.wakes) - {ReviewWake.FIRST_FILL}
                if key[0] is not batch.book or entry is None or not events:
                    continue
                if entry.events_given_back:
                    again.add(key)
                else:
                    entry.events_given_back = entry.noticed = True
        return frozenset(again)

    async def _settle(self) -> None:
        """After the program: wait out calls in flight, roll the UTC day when the quota is
        spent, and run with healthy replies until no FAST entry awaits its review (P3)."""
        for _ in range(SETTLE_LIMIT):
            awaiting = [k for k, e in self.entries.items() if e.awaiting_fast]
            if not awaiting:
                return
            live, _expiring = _occupancy(self.store.state, self.clock.now)
            blocked = [live[book] for book, _ref in awaiting if book in live]
            if len(blocked) == len(awaiting):
                self.clock.now = max(self.clock.now, min(blocked))
            elif self._reserved_on(self.clock.now) >= self.program.cap:
                self.clock.now = (self.clock.now // DAY_NS + 1) * DAY_NS
            else:
                await self._run(Reply.ANSWER, lose_ack=False, settle=True)


async def _execute(
    queue_type: type[ReviewDue], template: ReviewPosition, program: Program
) -> Trace:
    return await _Executor(queue_type, template, program).execute()


@cache
def _template() -> ReviewPosition:
    return _position(fast=False)


def _trace(queue_type: type[ReviewDue], program: Program) -> Trace:
    return asyncio.run(_execute(queue_type, _template(), program))


# ---------------------------------------------------------------------------------------------
# The four properties
# ---------------------------------------------------------------------------------------------


def check_p1(trace: Trace) -> None:
    """P1: the reservations of every UTC day never exceed max_per_day."""
    per_day = Counter(batch.created_ns // DAY_NS for batch in trace.reservations)
    for day, count in sorted(per_day.items()):
        assert count <= trace.cap, (
            f"P1: {count} reservations on UTC day {day}, above the cap {trace.cap}"
        )


def check_p2(trace: Trace) -> None:
    """P2: a FAST entry waiting in a free book is served first, at the HEAD of its batch, and a
    MANAGE batch never takes the units of FAST entries waiting behind their book's call."""
    for run in trace.runs:
        if run.free_fast and run.reserved_before < trace.cap and not run.intake_blocked:
            assert run.reservations, (
                f"P2: FAST entries {sorted(run.free_fast)} wait in free books with quota left "
                f"at {run.at_ns}, but nothing was reserved"
            )
        for batch in run.reservations:
            if run.free_fast:
                assert batch.purpose is ReviewPurpose.FAST_REVIEW, (
                    f"P2: a {batch.purpose} batch of {batch.book} was reserved at {run.at_ns} "
                    f"before the FAST entries {sorted(run.free_fast)}"
                )
                head = (batch.book, batch.positions[0].trade_ref)
                assert head in run.free_fast, (
                    f"P2: the HEAD {head} of the batch reserved at {run.at_ns} is not a FAST "
                    f"entry awaiting review"
                )
            fast = batch.purpose is ReviewPurpose.FAST_REVIEW
            assert fast == (batch.book in run.fast_books), (
                f"P2: a {batch.purpose} batch of {batch.book} at {run.at_ns} disagrees with the "
                f"FAST entries {sorted(run.free_fast)}"
            )
            covered = frozenset((batch.book, p.trade_ref) for p in batch.positions)
            book_keys = frozenset(key for key in run.open_keys if key[0] is batch.book)
            assert covered == book_keys, (
                f"P2: the batch of {batch.book} at {run.at_ns} covers {sorted(covered)}, not "
                f"every open position {sorted(book_keys)}"
            )
            if batch.purpose is ReviewPurpose.MANAGE:
                assert run.reserved_before + len(run.held_fast_books) < trace.cap, (
                    f"P2: a MANAGE batch of {batch.book} took the last quota units at "
                    f"{run.at_ns} while FAST entries wait behind the calls in flight of "
                    f"{sorted(run.held_fast_books)}"
                )


def _missed_only_with_an_alert(history: tuple[ReviewQueueState, ...]) -> None:
    previous: ReviewQueueState | None = None
    for state in history:
        missed = frozenset(previous.missed_books) if previous is not None else frozenset()
        known = (
            frozenset(a.alert_ref for a in previous.alerts) if previous is not None else frozenset()
        )
        for book in frozenset(state.missed_books) - missed:
            assert any(a.book is book and a.alert_ref not in known for a in state.alerts), (
                f"P3: {book} entered the missed-cycle state without an alert"
            )
        previous = state


def _refused(trace: Trace, run: RunRecord) -> bool:
    """The run refused every due book for want of quota: it reached its decision (no stuck
    intake), reserved nothing, and the units open to every purpose were spent (the units held for
    FAST entries behind their own book's call in flight count against a MANAGE batch)."""
    return (
        not run.reservations
        and not run.intake_blocked
        and run.reserved_before + len(run.held_fast_books) >= trace.cap
    )


def _alerted(run: RunRecord, book: RiskBook) -> bool:
    """``book``'s first missed cycle is alerted: by a new REVIEW_QUOTA alert of this run, or
    already (its earlier miss is still unresolved, or its own uncertain call expires in this run
    with NO_REVIEW_REPLY). The exemption is this book's alone."""
    return book in run.missed_before | run.expiring_books or any(
        a.reason == "REVIEW_QUOTA" and a.book is book and a.alert_ref not in run.alerts_before
        for a in run.alerts_after
    )


def check_p3(trace: Trace) -> None:
    """P3: quota exhaustion never drops a FAST wake silently, no book misses its cycle unalerted,
    and the FAST review is served after the UTC day roll while the position is open."""
    for run in trace.runs:
        assert not run.lost_fast_wakes, (
            f"P3: the FIRST_FILL wakes of {sorted(run.lost_fast_wakes)} were dropped unserved "
            f"at {run.at_ns}"
        )
        if _refused(trace, run):
            for book in sorted(run.cadence_books):
                assert book in run.missed_after, (
                    f"P3: the cadence-due book {book} missed its cycle at {run.at_ns} outside the "
                    f"missed-cycle state"
                )
                assert _alerted(run, book), (
                    f"P3: no REVIEW_QUOTA alert for the cadence-due book {book} at {run.at_ns}"
                )
        if not run.free_fast or run.reserved_before < trace.cap:
            continue
        assert not run.reservations, f"P3: a batch was reserved at {run.at_ns} without quota"
        if run.intake_blocked:
            # The run stopped at its stuck intake before deciding anything; the FIRST_FILL wake
            # stays queued (lost_fast_wakes above) for the next run.
            continue
        for book in sorted({key[0] for key in run.free_fast}):
            assert book in run.missed_after, (
                f"P3: the exhausted quota left the FAST book {book} at {run.at_ns} outside the "
                f"missed-cycle state"
            )
            assert _alerted(run, book), (
                f"P3: no REVIEW_QUOTA alert for the FAST book {book} at {run.at_ns}"
            )
    _missed_only_with_an_alert(trace.history)
    assert not trace.unserved_fast, (
        f"P3: the open FAST entries {sorted(trace.unserved_fast)} were never served after the "
        f"day roll"
    )


def check_p4(trace: Trace) -> None:
    """P4: a reserved call consumes quota and is never repeated."""
    seen: set[str] = set()
    per_day: Counter[int] = Counter()
    for state in trace.history:
        for batch in (item.batch for item in state.pending):
            if batch.batch_ref not in seen:
                seen.add(batch.batch_ref)
                per_day[batch.created_ns // DAY_NS] += 1
        assert state.reserved_today == per_day[state.day_index], (
            f"P4: reserved_today {state.reserved_today} on UTC day {state.day_index}, but "
            f"{per_day[state.day_index]} reservations were journalled on it"
        )
    for refs, what in ((trace.prepared_refs, "prepared"), (trace.called_refs, "called")):
        repeated = sorted(ref for ref, count in Counter(refs).items() if count > 1)
        assert not repeated, f"P4: the batches {repeated} were {what} twice"
    assert set(trace.called_refs) <= seen, "P4: a call was sent without a reservation"
    unprepared = sorted(seen - set(trace.prepared_refs))
    assert not unprepared, (
        f"P4: the reservations {unprepared} consumed quota but were never prepared"
    )
    for run in trace.runs:
        assert not run.extra_fast_wakes, (
            f"P4: the FIRST_FILL wakes of {sorted(run.extra_fast_wakes)} were given back again at "
            f"{run.at_ns}, beyond the one give-back of a failed preparation"
        )
        assert not run.extra_event_wakes, (
            f"P4: the event wakes of {sorted(run.extra_event_wakes)} were given back again at "
            f"{run.at_ns}, beyond the one give-back of a failed preparation"
        )
        for batch in run.reservations:
            assert batch.book in run.caused_books, (
                f"P4: {batch.book} was reserved again at {run.at_ns} without a new cause"
            )


CHECKS: dict[str, Callable[[Trace], None]] = {
    "P1": check_p1,
    "P2": check_p2,
    "P3": check_p3,
    "P4": check_p4,
}


# ---------------------------------------------------------------------------------------------
# The property test over arbitrary interleavings (examples from the registered profile)
# ---------------------------------------------------------------------------------------------

_LAGS = st.one_of(
    st.sampled_from((0, INTERVAL_NS, HOLD_NS - TIME_STOP_NOTICE_NS)), st.integers(0, HOLD_NS)
)
_STEPS = st.one_of(
    st.sampled_from((1, TIMEOUT_NS - 1, TIMEOUT_NS, EVENT_DEDUPE_NS, INTERVAL_NS)),
    st.integers(1, INTERVAL_NS),
)
_OPEN = st.builds(Open, book=st.sampled_from(BOOKS), fast=st.booleans(), lag_ns=_LAGS)
_HEALTHY = Run(reply=Reply.ANSWER, lose_ack=False)
_FAILING = Run(reply=Reply.FAILS, lose_ack=False)
"""A run whose preparation fails; consecutive ones are a persistent producer defect."""
_OPS: st.SearchStrategy[Op] = st.one_of(
    _OPEN,
    _OPEN,
    st.builds(Close, pick=st.integers(0, MAX_OPEN - 1)),
    st.builds(Notice, pick=st.integers(0, MAX_OPEN - 1), reason=st.sampled_from(EVENTS)),
    st.builds(Advance, ns=_STEPS),
    st.builds(Roll, offset_ns=st.sampled_from((-TIMEOUT_NS, -1, 0, 1, EVENT_DEDUPE_NS))),
    st.builds(Run, reply=st.sampled_from(tuple(Reply)), lose_ack=st.booleans()),
    st.just(_HEALTHY),
    st.just(_HEALTHY),
    st.just(_FAILING),
    st.builds(Drain, lose_ack=st.booleans()),
    st.just(Acknowledge()),
    st.just(Restart()),
)
_PROGRAMS = st.builds(
    Program,
    cap=st.one_of(st.integers(1, 3), st.just(24)),
    start_ns=st.one_of(
        st.integers(DAY0_NS, DAY0_NS + DAY_NS - 1), st.just(DAY0_NS + DAY_NS - TIMEOUT_NS // 2)
    ),
    ops=st.lists(_OPS, min_size=1, max_size=MAX_OPS).map(tuple),
)


@given(_PROGRAMS)
def test_quota_properties_hold_over_arbitrary_interleavings(program: Program) -> None:
    trace = _trace(ReviewDue, program)
    for check in CHECKS.values():
        check(trace)


# ---------------------------------------------------------------------------------------------
# Concrete programs, their goldens, and one in-test mutant of ReviewDue per property
# ---------------------------------------------------------------------------------------------


def _program(*ops: Op, cap: int = 3) -> Program:
    return Program(cap=cap, start_ns=START_NS, ops=ops)


QUOTA = _program(
    Open(book=RiskBook.PAPER, fast=True, lag_ns=0),
    _HEALTHY,
    Open(book=RiskBook.LIVE, fast=True, lag_ns=0),
    _HEALTHY,
    cap=1,
)
"""The cap is spent on PAPER's FAST entry; LIVE's FAST entry then meets an exhausted quota."""
PRIORITY = _program(
    Open(book=RiskBook.LIVE, fast=False, lag_ns=INTERVAL_NS),
    Open(book=RiskBook.PAPER, fast=True, lag_ns=0),
    _HEALTHY,
)
"""A cadence-due LIVE position and a PAPER FAST entry are due in the same run."""
UNCERTAIN = _program(
    Open(book=RiskBook.PAPER, fast=True, lag_ns=0),
    Run(reply=Reply.LOST, lose_ack=False),
    Advance(ns=TIMEOUT_NS),
    _HEALTHY,
)
"""The reply of a reserved call is lost; the next run comes at its deadline."""
FAST_ONLY = _program(Open(book=RiskBook.PAPER, fast=True, lag_ns=0), _HEALTHY)
FAST_BEHIND = _program(
    Open(book=RiskBook.PAPER, fast=False, lag_ns=0),
    Open(book=RiskBook.PAPER, fast=True, lag_ns=0),
    _HEALTHY,
)
"""A FAST entry whose trade reference sorts after a non-FAST position of its book."""
HELD = _program(
    Open(book=RiskBook.PAPER, fast=True, lag_ns=0),
    Run(reply=Reply.LOST, lose_ack=False),
    Open(book=RiskBook.PAPER, fast=True, lag_ns=0),
    Open(book=RiskBook.LIVE, fast=False, lag_ns=INTERVAL_NS),
    _HEALTHY,
    Advance(ns=TIMEOUT_NS),
    _HEALTHY,
    cap=2,
)
"""PAPER's lost call holds its book until START_NS + TIMEOUT_NS while a second PAPER FAST entry
waits behind it; a cadence-due LIVE position must not take the last unit that entry needs."""
STUCK = _program(
    Open(book=RiskBook.PAPER, fast=True, lag_ns=0),
    Run(reply=Reply.ANSWER, lose_ack=True),
    Open(book=RiskBook.LIVE, fast=True, lag_ns=0),
    Run(reply=Reply.ANSWER, lose_ack=True),
    cap=2,
)
"""PAPER's answered delivery stays in the outbox (its intake acknowledgement is lost) when LIVE's
FAST entry meets a run whose intake loses its acknowledgement again."""
EVERY_FAST_BOOK = _program(
    Open(book=RiskBook.PAPER, fast=True, lag_ns=0),
    _HEALTHY,
    Open(book=RiskBook.LIVE, fast=True, lag_ns=0),
    Open(book=RiskBook.PAPER, fast=True, lag_ns=0),
    _HEALTHY,
    cap=1,
)
"""The cap is spent on PAPER's first FAST entry; LIVE's and PAPER's next FAST entries then meet
an exhausted quota in the same run, which chooses LIVE: PAPER needs its own alert too."""
MANAGE_BESIDE_FAST = _program(
    Open(book=RiskBook.LIVE, fast=True, lag_ns=0),
    _HEALTHY,
    Open(book=RiskBook.PAPER, fast=True, lag_ns=0),
    Open(book=RiskBook.LIVE, fast=False, lag_ns=INTERVAL_NS),
    _HEALTHY,
    cap=1,
)
"""The cap is spent on LIVE's FAST entry; a PAPER FAST entry and a cadence-due LIVE position then
meet an exhausted quota in the same run, which chooses PAPER: LIVE's MANAGE cycle needs its own
alert (REQ-11-12)."""
RETRY = _program(
    Open(book=RiskBook.LIVE, fast=True, lag_ns=0),
    Open(book=RiskBook.PAPER, fast=True, lag_ns=0),
    _FAILING,
    _FAILING,
    _FAILING,
    cap=24,
)
"""A persistent preparation failure at one exchange time: LIVE's FAST batch fails, its FIRST_FILL
wake is given back once and its retry fails too; the third run reserves PAPER's FAST batch, which
fails and is retried by the settle run."""
EVENT_RETRY = _program(
    Open(book=RiskBook.PAPER, fast=False, lag_ns=0),
    Notice(pick=0, reason=ReviewWake.REGIME_FLIP),
    _FAILING,
    _FAILING,
    _FAILING,
    cap=24,
)
"""A persistent preparation failure at one exchange time on a non-FAST position woken by a regime
flip: its MANAGE batch fails, the REGIME_FLIP wake is given back once and the retry fails too;
the third run finds nothing due."""


def golden_quota(trace: Trace) -> None:
    """QUOTA: one REVIEW_QUOTA alert, then LIVE's FAST batch exactly at the next UTC midnight."""
    blocked, served = trace.runs[1], trace.runs[-1]
    assert not blocked.reservations
    assert [(a.book, a.reason) for a in blocked.alerts_after] == [(RiskBook.LIVE, "REVIEW_QUOTA")]
    assert served.settle
    assert served.at_ns == (START_NS // DAY_NS + 1) * DAY_NS
    assert [(b.book, b.purpose) for b in served.reservations] == [
        (RiskBook.LIVE, ReviewPurpose.FAST_REVIEW)
    ]
    assert not trace.unserved_fast


def golden_priority(trace: Trace) -> None:
    """PRIORITY: both books are due in the first run, and PAPER's FAST batch is reserved."""
    first = trace.runs[0]
    assert first.caused_books == frozenset(BOOKS)
    assert [(b.book, b.purpose) for b in first.reservations] == [
        (RiskBook.PAPER, ReviewPurpose.FAST_REVIEW)
    ]


def golden_uncertain(trace: Trace) -> None:
    """UNCERTAIN: one call; at its deadline it is alerted, keeps its quota and is not repeated."""
    assert len(trace.called_refs) == 1
    assert not trace.runs[1].reservations
    assert trace.history[-1].reserved_today == 1
    assert [a.reason for a in trace.history[-1].alerts] == ["NO_REVIEW_REPLY"]


def golden_held(trace: Trace) -> None:
    """HELD: LIVE's MANAGE batch is refused with REVIEW_QUOTA while PAPER's second FAST entry waits
    behind PAPER's call in flight; at that call's deadline PAPER's FAST batch takes the unit, with
    the waiting entry at its HEAD."""
    held, served = trace.runs[1], trace.runs[2]
    assert held.caused_books == frozenset(BOOKS)
    assert held.held_fast_books == frozenset({RiskBook.PAPER})
    assert held.reserved_before == 1
    assert not held.reservations
    assert [(a.book, a.reason) for a in held.alerts_after] == [(RiskBook.LIVE, "REVIEW_QUOTA")]
    assert held.queued_fast_after == frozenset({(RiskBook.PAPER, _trade_ref(1))})
    assert served.at_ns == START_NS + TIMEOUT_NS
    assert [(b.book, b.purpose) for b in served.reservations] == [
        (RiskBook.PAPER, ReviewPurpose.FAST_REVIEW)
    ]
    assert served.reservations[0].positions[0].trade_ref == _trade_ref(1)
    assert served.reserved_after == 2
    assert not trace.unserved_fast


def golden_stuck_intake(trace: Trace) -> None:
    """STUCK: the run whose intake is stuck reserves nothing, keeps LIVE's FIRST_FILL queued and the
    day's quota at 1; the next healthy run delivers PAPER's answer and serves LIVE at once."""
    stuck = trace.runs[1]
    assert stuck.intake_blocked
    assert not stuck.reservations
    assert stuck.reserved_after == 1
    assert (RiskBook.LIVE, _trade_ref(1)) in stuck.queued_fast_after
    assert len(trace.runs) == 3
    served = trace.runs[2]
    assert served.settle
    assert served.at_ns == START_NS
    assert [(b.book, b.purpose) for b in served.reservations] == [
        (RiskBook.LIVE, ReviewPurpose.FAST_REVIEW)
    ]
    assert len(trace.called_refs) == 2
    assert not trace.unserved_fast


def golden_retry(trace: Trace) -> None:
    """RETRY: LIVE's failing FAST batch is reserved twice (its FIRST_FILL wake given back once),
    then PAPER's FAST batch; the settle run serves PAPER's given-back FAST entry, and LIVE's
    FIRST_FILL wake stays cleared after its retry."""
    fast = ReviewPurpose.FAST_REVIEW
    reserved = [(b.book, b.purpose) for run in trace.runs for b in run.reservations]
    assert reserved == [
        (RiskBook.LIVE, fast),
        (RiskBook.LIVE, fast),
        (RiskBook.PAPER, fast),
        (RiskBook.PAPER, fast),
    ]
    assert trace.runs[1].queued_fast_after == frozenset({(RiskBook.PAPER, _trade_ref(1))})
    assert trace.runs[-1].settle
    assert len(trace.called_refs) == 1
    final = trace.history[-1]
    assert final.reserved_today == len(reserved)
    assert [(a.book, a.reason) for a in final.alerts] == [
        (RiskBook.LIVE, "REVIEW_PREPARE_FAILED"),
        (RiskBook.PAPER, "REVIEW_PREPARE_FAILED"),
    ]
    assert final.missed_books == (RiskBook.LIVE,)
    assert not trace.unserved_fast


def golden_event_retry(trace: Trace) -> None:
    """EVENT_RETRY: PAPER's failing MANAGE batch is reserved twice (its REGIME_FLIP wake given back
    once), then nothing is due; one REVIEW_PREPARE_FAILED alert, no provider call, and the event
    wake stays cleared after its retry."""
    manage = ReviewPurpose.MANAGE
    reserved = [[(b.book, b.purpose) for b in run.reservations] for run in trace.runs]
    assert reserved == [[(RiskBook.PAPER, manage)], [(RiskBook.PAPER, manage)], []]
    assert len(trace.prepared_refs) == 2
    assert not trace.called_refs
    final = trace.history[-1]
    assert final.reserved_today == 2
    assert [(a.book, a.reason) for a in final.alerts] == [(RiskBook.PAPER, "REVIEW_PREPARE_FAILED")]
    assert final.missed_books == (RiskBook.PAPER,)
    (slot,) = final.slots
    assert slot.wakes == ()
    assert slot.event_wakes_given_back
    assert not slot.first_fill_given_back


@dataclass(frozen=True, slots=True, kw_only=True)
class _Mutant:
    """One method of ReviewDue recompiled with ``pattern`` replaced by ``replacement`` once;
    ``red`` is the failing assertion of property ``prop`` on ``program``."""

    prop: str
    method: str
    pattern: str
    replacement: str
    program: Program
    red: str


def _mutated_method(name: str, pattern: str, replacement: str) -> FunctionType:
    """The real ``ReviewDue.<name>`` source with exactly one change, compiled in review.py's
    namespace, so a mutant never drifts from the code it mutates: an anchor that no longer
    matches exactly once fails here instead of yielding the unchanged method."""
    original = getattr(ReviewDue, name)
    assert isinstance(original, FunctionType)
    assert original.__defaults__ is None
    assert original.__kwdefaults__ is None
    lines, first = inspect.getsourcelines(original)
    source, count = re.subn(pattern, lambda _match: replacement, textwrap.dedent("".join(lines)))
    assert count == 1, f"the mutation anchor of ReviewDue.{name} matched {count} times"
    filename = inspect.getsourcefile(original)
    assert filename is not None
    module = compile("\n" * (first - 1) + source, filename, "exec")
    (code,) = [c for c in module.co_consts if isinstance(c, CodeType) and c.co_name == name]
    assert not code.co_freevars
    return FunctionType(code, vars(review_module), name)


def _mutant_queue(mutant: _Mutant) -> type[ReviewDue]:
    method = _mutated_method(mutant.method, mutant.pattern, mutant.replacement)

    class Mutant(ReviewDue):
        """ReviewDue with one mutated method."""

    setattr(Mutant, mutant.method, method)
    return Mutant


_EXPIRED_MISS = r'state = self\._miss\(state, item\.batch, "NO_REVIEW_REPLY"\)'
_QUOTA_TEST = r"state\.reserved_today \+ held >= self\._max_per_day"
_RESERVATION = (
    "async with self._lock:\n"
    "        state, expected, now = self._load()\n"
    "        before = state\n"
    "        state, batch = self._begin(state, now)\n"
    "        self._save(state, expected, now)\n"
)
_OTHER_DUE_BOOKS = (
    r"for other in sorted\(\{s\.position\.book for s in due\} - \{book\}, key=lambda b: b\.value\):"
)
MUTANTS: dict[str, _Mutant] = {
    "cap_compared_with_greater": _Mutant(
        prop="P1",
        method="_begin",
        pattern=_QUOTA_TEST,
        replacement="state.reserved_today + held > self._max_per_day",
        program=QUOTA,
        red=r"P1: 2 reservations on UTC day",
    ),
    "first_fill_priority_key_removed": _Mutant(
        prop="P2",
        method="_begin",
        pattern=r"ReviewWake\.FIRST_FILL not in s\.wakes,\s+s\.position\.book\.value,",
        replacement="s.position.book.value,",
        program=PRIORITY,
        red=r"P2: a MANAGE batch of LIVE was reserved",
    ),
    "fast_hold_removed": _Mutant(
        prop="P2",
        method="_begin",
        pattern=_QUOTA_TEST,
        replacement="state.reserved_today >= self._max_per_day",
        program=HELD,
        red=r"P2: a MANAGE batch of LIVE took the last quota units at \d+ while FAST entries",
    ),
    "intake_drained_after_reservation": _Mutant(
        prop="P4",
        method="run_once",
        pattern=r"await self\.drain\(sink\)\n    " + re.escape(_RESERVATION),
        replacement=_RESERVATION + "    await self.drain(sink)\n",
        program=STUCK,
        red=r"P4: the reservations \[.+\] consumed quota but were never prepared",
    ),
    "day_roll_not_applied": _Mutant(
        prop="P3",
        method="_load",
        pattern=r"replace\(state, day_index=now // DAY_NS, reserved_today=0\)",
        replacement="replace(state, day_index=now // DAY_NS)",
        program=QUOTA,
        red=r"P3: the open FAST entries .* were never served after the day roll",
    ),
    "uncertain_call_re_reserved": _Mutant(
        prop="P4",
        method="_begin",
        pattern=_EXPIRED_MISS,
        replacement=(
            'state = replace(self._miss(state, item.batch, "NO_REVIEW_REPLY"), slots=tuple('
            "replace(s, last_review_ns=0) if s.position.book is item.batch.book else s "
            "for s in state.slots))"
        ),
        program=UNCERTAIN,
        red=r"P4: PAPER was reserved again at \d+ without a new cause",
    ),
    "uncertain_call_refunded": _Mutant(
        prop="P4",
        method="_begin",
        pattern=_EXPIRED_MISS,
        replacement=(
            'state = replace(self._miss(state, item.batch, "NO_REVIEW_REPLY"), '
            "reserved_today=max(state.reserved_today - 1, 0))"
        ),
        program=UNCERTAIN,
        red=r"P4: reserved_today 0 on UTC day \d+, but 1 reservations",
    ),
    "second_fast_book_not_alerted": _Mutant(
        prop="P3",
        method="_begin",
        pattern=_OTHER_DUE_BOOKS,
        replacement="for other in ():",
        program=EVERY_FAST_BOOK,
        red=r"P3: the exhausted quota left the FAST book PAPER at \d+ outside the missed-cycle",
    ),
    "manage_book_not_alerted": _Mutant(
        prop="P3",
        method="_begin",
        pattern=_OTHER_DUE_BOOKS,
        replacement="for other in ():",
        program=MANAGE_BESIDE_FAST,
        red=r"P3: the cadence-due book LIVE missed its cycle at \d+ outside the missed-cycle",
    ),
    "first_fill_given_back_unbounded": _Mutant(
        prop="P4",
        method="_abandon",
        pattern=r" and not slot\.first_fill_given_back",
        replacement="",
        program=RETRY,
        red=r"P4: the FIRST_FILL wakes of \[.+\] were given back again at \d+, beyond the one",
    ),
    "event_wakes_given_back_unbounded": _Mutant(
        prop="P4",
        method="_abandon",
        pattern=r" and not slot\.event_wakes_given_back",
        replacement="",
        program=EVENT_RETRY,
        red=r"P4: the event wakes of \[.+\] were given back again at \d+, beyond the one",
    ),
}
"""The property mutants: the cap compared with '>', the FIRST_FILL priority key removed, the hold
of the units FAST entries behind a call in flight need removed, the day roll not applied, an
uncertain call re-reserved (put back in the queue) or refunded, the intake outbox drained after
the reservation (the order before the round-4 fix), a quota refusal that alerts only the book it
chose (the round-4 order: another FAST book or a cadence-due MANAGE book refused in the same run
missed its cycle with no alert), a failed preparation that gives the FIRST_FILL wake back on
every failure (the round-5 give-back of 3fd5963bb, which let one persistent failure take every
unit of the day), and one that gives the event wakes back on every failure (the same quota burn
for a position woken by an event)."""
HEAD_MUTANTS: dict[str, _Mutant] = {
    "fast_entry_not_queued": _Mutant(
        prop="P2",
        method="observe",
        pattern=r"wakes=\(ReviewWake\.FIRST_FILL,\), ",
        replacement="",
        program=FAST_ONLY,
        red=r"P2: FAST entries .* wait in free books with quota left at \d+, but nothing",
    ),
    "fast_entry_behind_the_batch_head": _Mutant(
        prop="P2",
        method="_book_batch",
        pattern=(
            r"key=lambda s: \(ReviewWake\.FIRST_FILL not in s\.wakes, s\.position\.trade_ref\)"
        ),
        replacement="key=lambda s: s.position.trade_ref",
        program=FAST_BEHIND,
        red=r"P2: the HEAD .* is not a FAST entry awaiting review",
    ),
}
"""OP17 'a FAST entry review not queued at HEAD': the first fill queues no FAST wake, or the
FAST entry is queued behind another position of its book's batch."""
GOLDENS: dict[str, tuple[Callable[[Trace], None], Program, str]] = {
    "quota": (golden_quota, QUOTA, "day_roll_not_applied"),
    "priority": (golden_priority, PRIORITY, "first_fill_priority_key_removed"),
    "uncertain": (golden_uncertain, UNCERTAIN, "uncertain_call_re_reserved"),
    "held": (golden_held, HELD, "fast_hold_removed"),
    "stuck_intake": (golden_stuck_intake, STUCK, "intake_drained_after_reservation"),
    "retry": (golden_retry, RETRY, "first_fill_given_back_unbounded"),
    "event_retry": (golden_event_retry, EVENT_RETRY, "event_wakes_given_back_unbounded"),
}
"""Each golden with its program and the property mutant that turns it RED."""


@pytest.mark.parametrize("name", sorted(GOLDENS))
def test_golden_of_the_real_queue(name: str) -> None:
    golden, program, _mutant = GOLDENS[name]
    golden(_trace(ReviewDue, program))


@pytest.mark.parametrize("name", sorted(GOLDENS))
def test_each_golden_turns_red_on_its_mutant(name: str) -> None:
    golden, program, mutant = GOLDENS[name]
    trace = _trace(_mutant_queue(MUTANTS[mutant]), program)
    with pytest.raises(AssertionError):
        golden(trace)


def test_every_property_has_a_mutant_and_the_head_mutation_has_its_own() -> None:
    assert {mutant.prop for mutant in MUTANTS.values()} == set(CHECKS)
    assert {mutant.prop for mutant in HEAD_MUTANTS.values()} == {"P2"}


@pytest.mark.parametrize("name", sorted(MUTANTS | HEAD_MUTANTS))
def test_the_real_queue_keeps_every_property_on_each_mutant_program(name: str) -> None:
    trace = _trace(ReviewDue, (MUTANTS | HEAD_MUTANTS)[name].program)
    for check in CHECKS.values():
        check(trace)


@pytest.mark.parametrize("name", sorted(MUTANTS))
def test_each_mutant_turns_its_property_red(name: str) -> None:
    mutant = MUTANTS[name]
    trace = _trace(_mutant_queue(mutant), mutant.program)
    with pytest.raises(AssertionError, match=mutant.red):
        CHECKS[mutant.prop](trace)


@pytest.mark.parametrize("name", sorted(HEAD_MUTANTS))
def test_mutant_fast_entry_review_not_queued_at_head_turns_p2_red(name: str) -> None:
    """The OP17 mutation 'a FAST entry review not queued at HEAD' is killed by P2."""
    mutant = HEAD_MUTANTS[name]
    trace = _trace(_mutant_queue(mutant), mutant.program)
    with pytest.raises(AssertionError, match=mutant.red):
        check_p2(trace)
