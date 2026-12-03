"""OP17 ReviewDue missed cycles: no silent reservation loss, and the first missed cycle of every
book alerted (REQ-11-12).

Plan OP17 (.cache/p10-design/PLAN.md): "No answer means HOLD, and code exits keep running. An
alert is raised at the first missed cycle (REQ-11-12)"; the quota purposes FAST_REVIEW and MANAGE
under manage.review.max_per_day; the HEAD of the queue is every FAST entry right after its first
fill.

* A reservation whose preparation fails (any error of ``prepare`` other than
  ReviewUnavailableError, or a result that fails run_once's producer contract checks) is journalled
  before the original error is re-raised: the batch leaves pending, keeps its quota unit, the
  book's first missed cycle is alerted (REVIEW_PREPARE_FAILED) and the FIRST_FILL wake is given
  back, so the next run serves the FAST review at once. On the lane head before this fix the batch
  stayed pending until its deadline with every wake of its book cleared, FIRST_FILL included.
* The give-back is bounded: once per position. A persistent preparation failure of one book's
  FAST entry spends at most two units (the reservation and its one retry), and the FAST entry of
  another book is served in the run after that retry. Without the bound (3fd5963bb) the failing
  book was reserved again in every run until the day's cap, and the other book was never served.
* The event wakes the failed reservation took are given back too, once per position: a
  REGIME_FLIP notice, and the TIME_STOP_SOON wake its own run queued (its deadline is noticed
  once, so that wake never comes again). The next run serves the review they asked for. On the
  lane head before this fix both were lost: the book waited for its cadence. A persistent failure
  spends at most two units on them (the reservation and its one retry).
* A failure ``_abandon`` cannot journal stays pending until its deadline, and the run after the
  deadline records NO_REVIEW_REPLY. This covers two cases: the journal refusing ``_abandon``'s
  commit (the caller then gets the journal error, whose ``__context__`` is the original), and a
  BaseException that is not an Exception, which propagates unchanged.
* When the quota is spent, every due book gets the alert of its own first missed cycle (the
  cadence-due MANAGE book beside the FAST book the run chose included), once per book until a
  delivery.

Each golden runs the real ReviewDue on a concrete program; each has in-test ReviewDue mutants
(one method recompiled from its real source with one change, as in
test_review_quota_properties.py, or one method overridden) that turn it RED at the assertion they
target (lesson 81). The doubles of test_review_due.py are used read-only; all values are
SYNTHETIC.
"""

import asyncio
from dataclasses import dataclass, replace
from enum import StrEnum

import pytest

from tests.unit.position.support import FILL_NS
from tests.unit.position.test_review_due import (
    INTERVAL_NS,
    OTHER_TRADE,
    TIMEOUT_NS,
    _Clock,
    _position,
    _Producer,
    _Sink,
    _Store,
)
from tests.unit.position.test_review_quota_properties import _mutated_method
from tests.unit.risk.support import TRADE_ID, ULID_C
from trader.plans.review import (
    TIME_STOP_NOTICE_NS,
    PreparedReview,
    ReviewBatch,
    ReviewDue,
    ReviewPosition,
    ReviewPurpose,
    ReviewQueueState,
    ReviewWake,
)
from trader_domain.manage_eval import hard_deadline, start_state
from trader_domain.risk_intent import RiskBook

THIRD_TRADE = f"trd_{ULID_C}"
DAILY_CAP = 24
PACK_FAILURE = "synthetic pack build failure"


# ---------------------------------------------------------------------------------------------
# (1) A reservation that is never prepared
# ---------------------------------------------------------------------------------------------


class Failure(StrEnum):
    """How the preparation of the reserved batch fails (no provider call is ever sent)."""

    RAISES = "RAISES"
    """prepare raises an OSError (not ReviewUnavailableError)."""
    FOREIGN_TYPE = "FOREIGN_TYPE"
    """prepare returns a PreparedReview subclass, not the native type run_once requires."""
    UNBOUND = "UNBOUND"
    """prepare returns a PreparedReview of another batch."""


class _ForeignPrepared(PreparedReview):
    """A PreparedReview subclass: valid fields, but not the native type."""

    __slots__ = ()


class _FailingProducer(_Producer):
    """The producer double of test_review_due.py whose first preparation fails as ``failure``
    says; every later preparation is healthy."""

    def __init__(self, store: _Store, failure: Failure) -> None:
        super().__init__(store)
        self.failure: Failure | None = failure
        self.asked: list[str] = []
        self.raised: OSError | None = None

    def prepare(self, batch: ReviewBatch) -> PreparedReview:
        self.asked.append(batch.batch_ref)
        failure, self.failure = self.failure, None
        if failure is Failure.RAISES:
            error = OSError(PACK_FAILURE)
            self.raised = error
            raise error
        prepared = super().prepare(batch)
        if failure is Failure.FOREIGN_TYPE:
            return _ForeignPrepared(
                batch_ref=prepared.batch_ref,
                request_ref=prepared.request_ref,
                pack_ref=prepared.pack_ref,
                pack_sha256=prepared.pack_sha256,
                deadline_ns=prepared.deadline_ns,
            )
        if failure is Failure.UNBOUND:
            return replace(prepared, batch_ref="synthetic-foreign-batch")
        return prepared


@dataclass(frozen=True, slots=True, kw_only=True)
class FailedPreparation:
    """The run whose preparation failed, then one more run at the same exchange time."""

    error: Exception | None
    raised: OSError | None
    reservations: tuple[ReviewBatch, ...]
    after: ReviewQueueState
    next_batch: ReviewBatch | None
    final: ReviewQueueState
    asked: tuple[str, ...]
    called: tuple[str, ...]
    effects: int


def _queue(queue_type: type[ReviewDue], clock: _Clock, store: _Store, *, cap: int) -> ReviewDue:
    return queue_type(
        clock=clock, store=store, interval_ns=INTERVAL_NS, max_per_day=cap, timeout_ns=TIMEOUT_NS
    )


def _loaded(store: _Store) -> ReviewQueueState:
    state = store.load()
    assert state is not None, "the review queue never committed"
    return state


async def _failed_preparation(queue_type: type[ReviewDue], failure: Failure) -> FailedPreparation:
    """PAPER holds a FAST entry (TRADE_ID) beside a non-FAST position; the first preparation of
    its FAST_REVIEW batch fails, and the next run comes at the same exchange time."""
    clock, store = _Clock(), _Store()
    queue = _queue(queue_type, clock, store, cap=DAILY_CAP)
    producer, sink = _FailingProducer(store, failure), _Sink()
    await queue.observe(_position(fast=False, trade_ref=OTHER_TRADE), sequence=0)
    await queue.observe(_position(), sequence=1)
    error: Exception | None = None
    try:
        await queue.run_once(producer, sink)
    except (OSError, TypeError, ValueError) as raised:
        error = raised
    reserved = {item.batch.batch_ref: item.batch for s in store.history for item in s.pending}
    after = _loaded(store)
    next_batch = await queue.run_once(producer, sink)
    return FailedPreparation(
        error=error,
        raised=producer.raised,
        reservations=tuple(reserved.values()),
        after=after,
        next_batch=next_batch,
        final=_loaded(store),
        asked=tuple(producer.asked),
        called=tuple(batch.batch_ref for batch in producer.calls),
        effects=len(sink.effects),
    )


LOST_RESERVATION = r"the failed reservation is still pending"
FIRST_FILL_LOST = r"the FIRST_FILL wake was not given back"


def golden_failed_preparation(run: FailedPreparation, failure: Failure) -> None:
    """The failed preparation is journalled before its original error is re-raised, and the next
    run at the same exchange time serves the FAST review at the HEAD of its batch."""
    if failure is Failure.RAISES:
        assert run.raised is not None
        assert run.error is run.raised, f"not the original error: {run.error!r}"
    elif failure is Failure.FOREIGN_TYPE:
        assert type(run.error) is TypeError
        assert str(run.error) == "native PreparedReview required"
    else:
        assert type(run.error) is ValueError
        assert str(run.error) == "prepared review does not bind this batch and deadline"
    assert len(run.reservations) == 1, f"reservations before the next run: {run.reservations}"
    (batch,) = run.reservations
    assert batch.book is RiskBook.PAPER
    assert batch.purpose is ReviewPurpose.FAST_REVIEW
    assert [p.trade_ref for p in batch.positions] == [TRADE_ID, OTHER_TRADE]
    assert run.asked[0] == batch.batch_ref
    assert batch.batch_ref not in run.called, "a provider call was sent for the failed batch"
    after = run.after
    assert not after.pending, f"{LOST_RESERVATION}: its book waits for {batch.deadline_ns}"
    assert after.reserved_today == 1, "the reserved unit is spent, never refunded"
    assert after.missed_books == (RiskBook.PAPER,)
    assert [(a.book, a.batch_ref, a.reason) for a in after.alerts] == [
        (RiskBook.PAPER, batch.batch_ref, "REVIEW_PREPARE_FAILED")
    ]
    wakes = {s.position.trade_ref: s.wakes for s in after.slots}
    assert wakes == {TRADE_ID: (ReviewWake.FIRST_FILL,), OTHER_TRADE: ()}, (
        f"{FIRST_FILL_LOST}: {wakes}"
    )
    served = run.next_batch
    assert served is not None, "the next run did not serve the FAST review"
    assert served.book is RiskBook.PAPER
    assert served.purpose is ReviewPurpose.FAST_REVIEW
    assert served.created_ns == batch.created_ns
    assert served.positions[0].trade_ref == TRADE_ID
    assert run.asked == (batch.batch_ref, served.batch_ref)
    assert run.called == (served.batch_ref,)
    assert run.effects == len(served.positions)
    assert run.final.reserved_today == 2
    assert not run.final.pending
    assert not run.final.missed_books, "the delivery resolves the missed cycle"


ABANDON_CALL = r"await self\._abandon\(batch, taken\)"
PREPARATION_MUTANTS: dict[str, tuple[str, str, str, str]] = {
    "reservation_lost_on_failure": ("run_once", ABANDON_CALL, "pass", LOST_RESERVATION),
    "first_fill_not_given_back": (
        "_abandon",
        r"if first_fill and not slot\.first_fill_given_back:",
        "if False:",
        FIRST_FILL_LOST,
    ),
}
"""(method, pattern, replacement, the RED message): the lane-head behaviour (the error escapes
with the reservation still pending and the FIRST_FILL wake cleared), and a journalled failure that
keeps the FIRST_FILL wake cleared."""


class _FailingBook(_Producer):
    """The producer double of test_review_due.py whose every preparation of a ``failing`` book's
    batch raises an OSError (a persistent producer defect); the other book's are healthy."""

    def __init__(self, store: _Store, failing: RiskBook) -> None:
        super().__init__(store)
        self.failing = failing
        self.asked: list[str] = []
        self.raised: list[OSError] = []

    def prepare(self, batch: ReviewBatch) -> PreparedReview:
        self.asked.append(batch.batch_ref)
        if batch.book is self.failing:
            error = OSError(PACK_FAILURE)
            self.raised.append(error)
            raise error
        return super().prepare(batch)


RETRY_RUNS = 4
"""Runs at the same exchange time: the failing reservation, its one retry, the other book's FAST
review and one run with nothing due."""


@dataclass(frozen=True, slots=True, kw_only=True)
class PersistentFailure:
    """RETRY_RUNS runs at one exchange time while every preparation of LIVE's batch fails."""

    outcomes: tuple[ReviewBatch | OSError | None, ...]
    raised: tuple[OSError, ...]
    reservations: tuple[ReviewBatch, ...]
    final: ReviewQueueState
    asked: tuple[str, ...]
    called: tuple[str, ...]
    effects: int


async def _persistent_failure(queue_type: type[ReviewDue]) -> PersistentFailure:
    """cap 24: LIVE's FAST entry (TRADE_ID) sorts before PAPER's FAST entry (OTHER_TRADE), and
    every preparation of a LIVE batch fails; PAPER's are healthy."""
    clock, store = _Clock(), _Store()
    queue = _queue(queue_type, clock, store, cap=DAILY_CAP)
    producer, sink = _FailingBook(store, RiskBook.LIVE), _Sink()
    await queue.observe(_position(book=RiskBook.LIVE), sequence=0)
    await queue.observe(_position(trade_ref=OTHER_TRADE), sequence=1)
    outcomes: list[ReviewBatch | OSError | None] = []
    for _ in range(RETRY_RUNS):
        try:
            outcomes.append(await queue.run_once(producer, sink))
        except OSError as error:
            outcomes.append(error)
    reserved = {item.batch.batch_ref: item.batch for s in store.history for item in s.pending}
    return PersistentFailure(
        outcomes=tuple(outcomes),
        raised=tuple(producer.raised),
        reservations=tuple(reserved.values()),
        final=_loaded(store),
        asked=tuple(producer.asked),
        called=tuple(batch.batch_ref for batch in producer.calls),
        effects=len(sink.effects),
    )


UNBOUNDED_RETRY = r"the failing book's FAST entry was reserved again after its one retry"
FAST_STARVED = r"the other book's FAST review was not served"


def golden_persistent_failure(run: PersistentFailure) -> None:
    """LIVE's failing FAST batch spends two units (its FIRST_FILL wake given back once), then
    PAPER's FAST review is reserved and served in the next run; LIVE's first missed cycle is
    alerted once and its FIRST_FILL wake stays cleared until its cadence."""
    live = [b for b in run.reservations if b.book is RiskBook.LIVE]
    assert len(live) <= 2, f"{UNBOUNDED_RETRY}: {len(live)} LIVE units in {RETRY_RUNS} runs"
    paper = [b for b in run.reservations if b.book is RiskBook.PAPER]
    assert [b.purpose for b in paper] == [ReviewPurpose.FAST_REVIEW], f"{FAST_STARVED}: {paper}"
    assert [(b.book, b.purpose) for b in run.reservations] == [
        (RiskBook.LIVE, ReviewPurpose.FAST_REVIEW),
        (RiskBook.LIVE, ReviewPurpose.FAST_REVIEW),
        (RiskBook.PAPER, ReviewPurpose.FAST_REVIEW),
    ]
    first, retry, served, idle = run.outcomes
    assert len(run.raised) == 2
    for outcome, raised in zip((first, retry), run.raised, strict=True):
        assert outcome is raised, f"not the original error: {outcome!r}"
        assert str(raised) == PACK_FAILURE
    assert served == paper[0]
    assert idle is None
    assert run.asked == tuple(b.batch_ref for b in run.reservations)
    assert run.called == (paper[0].batch_ref,)
    assert run.effects == len(paper[0].positions)
    final = run.final
    assert final.reserved_today == len(run.reservations)
    assert not final.pending
    assert [(a.book, a.batch_ref, a.reason) for a in final.alerts] == [
        (RiskBook.LIVE, live[0].batch_ref, "REVIEW_PREPARE_FAILED")
    ]
    assert final.missed_books == (RiskBook.LIVE,)
    wakes = {(s.position.book, s.position.trade_ref): s.wakes for s in final.slots}
    assert wakes == {(RiskBook.LIVE, TRADE_ID): (), (RiskBook.PAPER, OTHER_TRADE): ()}


UNBOUNDED_GIVE_BACK = r" and not slot\.first_fill_given_back"
"""The anchor of the bound in ``_abandon``; removing it gives FIRST_FILL back on every failure,
the give-back of 3fd5963bb."""


# ---------------------------------------------------------------------------------------------
# (1b) The event wakes of a reservation that is never prepared
# ---------------------------------------------------------------------------------------------


def _far_stop(trade_ref: str) -> ReviewPosition:
    """A non-FAST PAPER position filled at FILL_NS whose hard time stop is two review intervals
    away, so its time-stop notice window is far from the runs of the event goldens."""
    position = _position(fast=False, trade_ref=trade_ref)
    stop = replace(position.profile.time_stop, hard_hold_ns=2 * INTERVAL_NS)
    profile = replace(position.profile, time_stop=stop)
    return replace(position, profile=profile, state=start_state(profile, fill_ns=FILL_NS))


EVENT_RUNS = 3
"""Runs at one exchange time inside TRADE_ID's time-stop notice window."""


@dataclass(frozen=True, slots=True, kw_only=True)
class EventFailure:
    """EVENT_RUNS runs at the start of TRADE_ID's time-stop notice window (``window_ns``), while
    OTHER_TRADE holds a REGIME_FLIP wake; the first preparation fails, or every one does."""

    window_ns: int
    deadline_ns: int
    noticed_ns: int
    outcomes: tuple[ReviewBatch | OSError | None, ...]
    reservations: tuple[ReviewBatch, ...]
    after: ReviewQueueState
    final: ReviewQueueState
    asked: tuple[str, ...]
    called: tuple[str, ...]
    effects: int


async def _event_failure(queue_type: type[ReviewDue], *, persistent: bool) -> EventFailure:
    """PAPER holds TRADE_ID (non-FAST, its 4 h time stop) and OTHER_TRADE (non-FAST, its time stop
    far away), both filled at FILL_NS. OTHER_TRADE gets a REGIME_FLIP notice an hour after the
    fill; the runs come at the first instant of TRADE_ID's time-stop notice window, before either
    cadence is due. The first preparation fails (``persistent``: every one does)."""
    clock, store = _Clock(), _Store()
    queue = _queue(queue_type, clock, store, cap=DAILY_CAP)
    producer: _FailingProducer | _FailingBook = (
        _FailingBook(store, RiskBook.PAPER)
        if persistent
        else _FailingProducer(store, Failure.RAISES)
    )
    sink = _Sink()
    expiring = _position(fast=False)
    await queue.observe(expiring, sequence=0)
    await queue.observe(_far_stop(OTHER_TRADE), sequence=1)
    noticed_ns = clock.now
    await queue.notice(RiskBook.PAPER, OTHER_TRADE, ReviewWake.REGIME_FLIP, sequence=2)
    deadline_ns = hard_deadline(expiring.profile, expiring.state)
    clock.now = deadline_ns - TIME_STOP_NOTICE_NS
    outcomes: list[ReviewBatch | OSError | None] = []
    after: ReviewQueueState | None = None
    for _ in range(EVENT_RUNS):
        try:
            outcomes.append(await queue.run_once(producer, sink))
        except OSError as error:
            outcomes.append(error)
        if after is None:
            after = _loaded(store)
    assert after is not None
    reserved = {item.batch.batch_ref: item.batch for s in store.history for item in s.pending}
    return EventFailure(
        window_ns=deadline_ns - TIME_STOP_NOTICE_NS,
        deadline_ns=deadline_ns,
        noticed_ns=noticed_ns,
        outcomes=tuple(outcomes),
        reservations=tuple(reserved.values()),
        after=after,
        final=_loaded(store),
        asked=tuple(producer.asked),
        called=tuple(batch.batch_ref for batch in producer.calls),
        effects=len(sink.effects),
    )


EVENT_WAKES_LOST = r"the event wake the failed reservation took was not given back"
TIME_STOP_LOST = r"the TIME_STOP_SOON wake the failed reservation took was not given back"
UNBOUNDED_EVENT_RETRY = r"the book was reserved again after the one retry of its event wakes"


def _check_failed_event_reservation(run: EventFailure) -> ReviewBatch:
    """The first run: one MANAGE batch of both positions at the window's start; its failure is
    journalled and both event wakes it took come back, the event times unchanged."""
    failed = run.reservations[0]
    assert failed.book is RiskBook.PAPER
    assert failed.purpose is ReviewPurpose.MANAGE
    assert failed.created_ns == run.window_ns
    assert [p.trade_ref for p in failed.positions] == [TRADE_ID, OTHER_TRADE]
    first = run.outcomes[0]
    assert isinstance(first, OSError), f"the failed preparation was not re-raised: {first!r}"
    assert str(first) == PACK_FAILURE
    assert run.asked[0] == failed.batch_ref
    assert failed.batch_ref not in run.called, "a provider call was sent for the failed batch"
    after = run.after
    assert not after.pending
    assert after.reserved_today == 1
    assert [(a.book, a.batch_ref, a.reason) for a in after.alerts] == [
        (RiskBook.PAPER, failed.batch_ref, "REVIEW_PREPARE_FAILED")
    ]
    slots = {s.position.trade_ref: s for s in after.slots}
    wakes = {ref: slot.wakes for ref, slot in slots.items()}
    assert wakes[OTHER_TRADE] == (ReviewWake.REGIME_FLIP,), f"{EVENT_WAKES_LOST}: {wakes}"
    assert wakes[TRADE_ID] == (ReviewWake.TIME_STOP_SOON,), f"{TIME_STOP_LOST}: {wakes}"
    assert all(s.event_wakes_given_back and not s.first_fill_given_back for s in slots.values())
    assert slots[TRADE_ID].noticed_deadline_ns == run.deadline_ns
    assert slots[TRADE_ID].last_event_ns == run.window_ns
    assert slots[OTHER_TRADE].last_event_ns == run.noticed_ns
    assert all(s.last_review_ns == run.window_ns for s in slots.values()), "cadence given back"
    return failed


def golden_event_wakes_kept(run: EventFailure) -> None:
    """The first preparation fails: both event wakes come back, and the next run at the same
    exchange time serves the review they asked for; then nothing is due."""
    failed = _check_failed_event_reservation(run)
    _, served, idle = run.outcomes
    assert isinstance(served, ReviewBatch), f"the event review was not served next: {served!r}"
    assert served.purpose is ReviewPurpose.MANAGE
    assert served.created_ns == failed.created_ns
    assert [p.trade_ref for p in served.positions] == [TRADE_ID, OTHER_TRADE]
    assert idle is None
    assert run.asked == (failed.batch_ref, served.batch_ref)
    assert run.called == (served.batch_ref,)
    assert run.effects == len(served.positions)
    final = run.final
    assert final.reserved_today == 2
    assert not final.pending
    assert not final.missed_books, "the delivery resolves the missed cycle"
    assert all(s.wakes == () for s in final.slots)


def golden_event_wakes_bounded(run: EventFailure) -> None:
    """Every preparation fails: the event wakes come back once, the retry spends the second unit
    and fails too, and the third run finds nothing due; one alert, no call."""
    assert len(run.reservations) <= 2, (
        f"{UNBOUNDED_EVENT_RETRY}: {len(run.reservations)} PAPER units in {EVENT_RUNS} runs"
    )
    failed = _check_failed_event_reservation(run)
    first, retry, idle = run.outcomes
    assert isinstance(retry, OSError), f"the retry was not reserved and re-raised: {retry!r}"
    assert retry is not first
    assert str(retry) == PACK_FAILURE
    assert idle is None
    assert [(b.purpose, b.created_ns) for b in run.reservations] == [
        (ReviewPurpose.MANAGE, failed.created_ns)
    ] * 2
    assert run.asked == tuple(b.batch_ref for b in run.reservations)
    assert not run.called
    assert not run.effects
    final = run.final
    assert final.reserved_today == 2
    assert not final.pending
    assert [(a.book, a.batch_ref, a.reason) for a in final.alerts] == [
        (RiskBook.PAPER, failed.batch_ref, "REVIEW_PREPARE_FAILED")
    ]
    assert final.missed_books == (RiskBook.PAPER,)
    assert all(s.wakes == () and s.event_wakes_given_back for s in final.slots)


EVENT_MUTANTS: dict[str, tuple[str, str, str, str]] = {
    "event_wakes_not_given_back": (
        "_abandon",
        r"if events and not slot\.event_wakes_given_back:",
        "if False:",
        EVENT_WAKES_LOST,
    ),
    "time_stop_soon_not_taken": (
        "_taken",
        r"noticed\[key\] != slot\.noticed_deadline_ns",
        "False",
        TIME_STOP_LOST,
    ),
}
"""(method, pattern, replacement, the RED message of golden_event_wakes_kept): the lane-head
behaviour (a failed reservation gives no event wake back), and a give-back that misses the
TIME_STOP_SOON wake its own run queued."""
UNBOUNDED_EVENT_GIVE_BACK = r" and not slot\.event_wakes_given_back"
"""The anchor of the event-wake bound in ``_abandon``; removing it gives the event wakes back on
every failure."""


# ---------------------------------------------------------------------------------------------
# (1c) A failure that _abandon cannot journal
# ---------------------------------------------------------------------------------------------


class Escape(StrEnum):
    """How the preparation of the reserved batch fails with no REVIEW_PREPARE_FAILED journalled."""

    JOURNAL_FAILS = "JOURNAL_FAILS"
    """prepare raises an OSError, and the journal then refuses the commit of ``_abandon``."""
    BASE_EXCEPTION = "BASE_EXCEPTION"
    """prepare raises ``_HaltError``, a BaseException that is not an Exception."""


class _HaltError(BaseException):
    """A test-only BaseException subclass (never KeyboardInterrupt or SystemExit)."""


JOURNAL_FAILURE = "synthetic review journal failure"
"""The OSError text of ``_Store.commit`` while ``_Store.fail`` is set (test_review_due.py)."""


class _EscapingProducer(_Producer):
    """The producer double of test_review_due.py whose first preparation fails as ``escape`` says
    (for JOURNAL_FAILS it sets ``_Store.fail`` first); every later preparation is healthy."""

    def __init__(self, store: _Store, escape: Escape) -> None:
        super().__init__(store)
        self.escape: Escape | None = escape
        self.asked: list[str] = []
        self.raised: BaseException | None = None

    def prepare(self, batch: ReviewBatch) -> PreparedReview:
        self.asked.append(batch.batch_ref)
        escape, self.escape = self.escape, None
        error: BaseException
        if escape is Escape.JOURNAL_FAILS:
            self.store.fail = True
            error = OSError(PACK_FAILURE)
        elif escape is Escape.BASE_EXCEPTION:
            error = _HaltError(PACK_FAILURE)
        else:
            return super().prepare(batch)
        self.raised = error
        raise error


@dataclass(frozen=True, slots=True, kw_only=True)
class UnjournalledFailure:
    """The run whose failure is not journalled (the journal healthy again after it), a run one
    nanosecond before the reservation's deadline, and a run at that deadline."""

    start_ns: int
    error: BaseException | None
    raised: BaseException | None
    reservations: tuple[ReviewBatch, ...]
    after: ReviewQueueState
    before_deadline: ReviewBatch | None
    held: ReviewQueueState
    at_deadline: ReviewBatch | None
    final: ReviewQueueState
    history: tuple[ReviewQueueState, ...]
    asked: tuple[str, ...]
    called: tuple[str, ...]


async def _unjournalled_failure(queue_type: type[ReviewDue], escape: Escape) -> UnjournalledFailure:
    """PAPER holds one FAST entry; the preparation of its FAST_REVIEW batch escapes as ``escape``
    says, then the clock reaches the reservation's deadline."""
    clock, store = _Clock(), _Store()
    queue = _queue(queue_type, clock, store, cap=DAILY_CAP)
    producer, sink = _EscapingProducer(store, escape), _Sink()
    await queue.observe(_position(), sequence=0)
    start_ns = clock.now
    error: BaseException | None = None
    try:
        await queue.run_once(producer, sink)
    except (OSError, _HaltError) as raised:
        error = raised
    store.fail = False
    reserved = {item.batch.batch_ref: item.batch for s in store.history for item in s.pending}
    after = _loaded(store)
    clock.now = start_ns + TIMEOUT_NS - 1
    before_deadline = await queue.run_once(producer, sink)
    held = _loaded(store)
    clock.now = start_ns + TIMEOUT_NS
    at_deadline = await queue.run_once(producer, sink)
    return UnjournalledFailure(
        start_ns=start_ns,
        error=error,
        raised=producer.raised,
        reservations=tuple(reserved.values()),
        after=after,
        before_deadline=before_deadline,
        held=held,
        at_deadline=at_deadline,
        final=_loaded(store),
        history=tuple(store.history),
        asked=tuple(producer.asked),
        called=tuple(batch.batch_ref for batch in producer.calls),
    )


JOURNAL_ERROR_LOST = r"the caller did not receive the journal error of the failed _abandon"
NOT_PENDING = r"the unjournalled reservation is not pending before its deadline"


def golden_unjournalled_failure(run: UnjournalledFailure, escape: Escape) -> None:
    """The caller gets the journal error (JOURNAL_FAILS, its ``__context__`` the identical original
    error) or the BaseException unchanged; nothing is journalled or given back, the reservation
    holds its book until its deadline, and the run at the deadline records NO_REVIEW_REPLY."""
    assert run.raised is not None
    assert str(run.raised) == PACK_FAILURE
    if escape is Escape.JOURNAL_FAILS:
        error = run.error
        assert isinstance(error, OSError), f"{JOURNAL_ERROR_LOST}: {error!r}"
        assert str(error) == JOURNAL_FAILURE, f"{JOURNAL_ERROR_LOST}: {error!r}"
        assert error.__context__ is run.raised, "the original error is not the context"
    else:
        assert type(run.raised) is _HaltError
        assert run.error is run.raised, f"not the original BaseException: {run.error!r}"
    assert len(run.reservations) == 1, f"reservations: {run.reservations}"
    (batch,) = run.reservations
    assert batch.book is RiskBook.PAPER
    assert batch.purpose is ReviewPurpose.FAST_REVIEW
    assert batch.deadline_ns == run.start_ns + TIMEOUT_NS
    after = run.after
    pending = [(p.batch.batch_ref, p.prepared) for p in after.pending]
    assert pending == [(batch.batch_ref, None)], f"{NOT_PENDING}: {pending}"
    assert after.reserved_today == 1
    assert not after.alerts, f"the failure was journalled: {after.alerts}"
    assert not after.missed_books
    assert all(s.wakes == () for s in after.slots), "a wake was given back"
    assert not any(a.reason == "REVIEW_PREPARE_FAILED" for s in run.history for a in s.alerts)
    assert run.before_deadline is None
    assert [p.batch.batch_ref for p in run.held.pending] == [batch.batch_ref]
    assert not run.held.alerts
    assert run.at_deadline is None
    final = run.final
    assert not final.pending
    assert final.reserved_today == 1
    assert [(a.book, a.batch_ref, a.reason) for a in final.alerts] == [
        (RiskBook.PAPER, batch.batch_ref, "NO_REVIEW_REPLY")
    ]
    assert final.missed_books == (RiskBook.PAPER,)
    assert run.asked == (batch.batch_ref,)
    assert not run.called


SWALLOWED_ABANDON = (
    "try:\n            await self._abandon(batch, taken)\n        except:\n            pass"
)
ESCAPE_MUTANTS: dict[Escape, tuple[str, str, str, str]] = {
    Escape.JOURNAL_FAILS: ("run_once", ABANDON_CALL, SWALLOWED_ABANDON, JOURNAL_ERROR_LOST),
    Escape.BASE_EXCEPTION: ("run_once", r"except Exception:", "except BaseException:", NOT_PENDING),
}
"""(method, pattern, replacement, the RED message) per escape: ``_abandon`` inside a bare except
that swallows its journal error (the caller then gets the original error, and the journal
holds no trace of the failure), and run_once catching BaseException (the reservation is
journalled as REVIEW_PREPARE_FAILED and leaves pending)."""


# ---------------------------------------------------------------------------------------------
# (2) The first missed cycle of every book the spent quota refuses
# ---------------------------------------------------------------------------------------------


def _cadence_due(now: int) -> ReviewPosition:
    """A LIVE position filled one review interval before ``now``: its cadence is due, it has no
    wake, and its hard time stop is far from ``now``."""
    position = _position(fast=False, trade_ref=THIRD_TRADE, book=RiskBook.LIVE)
    stop = replace(position.profile.time_stop, hard_hold_ns=2 * INTERVAL_NS)
    profile = replace(position.profile, time_stop=stop)
    return replace(position, profile=profile, state=start_state(profile, fill_ns=now - INTERVAL_NS))


@dataclass(frozen=True, slots=True, kw_only=True)
class RefusedBooks:
    """The run that spends the day's unit, then two runs the spent quota refuses."""

    served: ReviewBatch | None
    refused: tuple[ReviewBatch | None, ...]
    first: ReviewQueueState
    second: ReviewQueueState
    called: int


async def _refused_books(queue_type: type[ReviewDue]) -> RefusedBooks:
    """cap 1: LIVE's FAST entry takes the day's unit; then a PAPER FAST entry and a cadence-due
    LIVE position are due together, and the run chooses PAPER's FAST batch."""
    clock, store = _Clock(), _Store()
    queue = _queue(queue_type, clock, store, cap=1)
    producer, sink = _Producer(store), _Sink()
    await queue.observe(_position(book=RiskBook.LIVE), sequence=0)
    served = await queue.run_once(producer, sink)
    await queue.observe(_position(trade_ref=OTHER_TRADE), sequence=1)
    await queue.observe(_cadence_due(clock.now), sequence=2)
    refused_first = await queue.run_once(producer, sink)
    first = _loaded(store)
    refused_second = await queue.run_once(producer, sink)
    return RefusedBooks(
        served=served,
        refused=(refused_first, refused_second),
        first=first,
        second=_loaded(store),
        called=len(producer.calls),
    )


EVERY_BOOK = r"not every book the spent quota refused got its own alert"
ONCE_PER_BOOK = r"a later refused run alerted the same books again"


def golden_refused_books(run: RefusedBooks) -> None:
    """PAPER (FAST, chosen) and LIVE (MANAGE, cadence due) each get the alert of their own first
    missed cycle; a later refused run alerts neither again; PAPER's FIRST_FILL stays queued."""
    assert run.served is not None
    assert run.served.book is RiskBook.LIVE
    assert run.refused == (None, None)
    assert run.called == 1
    first = run.first
    assert first.reserved_today == 1
    reasons = [(a.book, a.reason) for a in first.alerts]
    assert reasons == [(RiskBook.PAPER, "REVIEW_QUOTA"), (RiskBook.LIVE, "REVIEW_QUOTA")], (
        f"{EVERY_BOOK}: {reasons}"
    )
    assert len({a.batch_ref for a in first.alerts}) == len(first.alerts)
    assert run.second.alerts == first.alerts, f"{ONCE_PER_BOOK}: {run.second.alerts}"
    assert first.missed_books == (RiskBook.PAPER, RiskBook.LIVE)
    assert run.second.missed_books == first.missed_books
    wakes = {(s.position.book, s.position.trade_ref): s.wakes for s in run.second.slots}
    assert wakes[RiskBook.PAPER, OTHER_TRADE] == (ReviewWake.FIRST_FILL,)
    assert wakes[RiskBook.LIVE, THIRD_TRADE] == ()


class _AlertsEveryMiss(ReviewDue):
    """Mutant: every missed cycle raises a new alert (no first-miss latch per book)."""

    @staticmethod
    def _miss(state: ReviewQueueState, batch: ReviewBatch, reason: str) -> ReviewQueueState:
        return ReviewDue._miss(replace(state, missed_books=()), batch, reason)


OTHER_DUE_BOOKS = (
    r"for other in sorted\(\{s\.position\.book for s in due\} - \{book\}, key=lambda b: b\.value\):"
)


def _recompiled(method: str, pattern: str, replacement: str) -> type[ReviewDue]:
    """ReviewDue with ``method`` recompiled from its real source with exactly one change."""
    function = _mutated_method(method, pattern, replacement)

    class Mutant(ReviewDue):
        """ReviewDue with one mutated method."""

    setattr(Mutant, method, function)
    return Mutant


def _refusal_mutant(name: str) -> type[ReviewDue]:
    if name == "alerts_every_miss":
        return _AlertsEveryMiss
    return _recompiled("_begin", OTHER_DUE_BOOKS, "for other in ():")


REFUSAL_MUTANTS: dict[str, str] = {
    "only_the_chosen_book_alerted": EVERY_BOOK,
    "alerts_every_miss": ONCE_PER_BOOK,
}
"""The RED message of each refusal mutant: a quota refusal that alerts only the book it chose (the
lane head), and a miss without the first-miss latch per book."""


# ---------------------------------------------------------------------------------------------
# The goldens of the real queue and their mutants
# ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize("failure", list(Failure))
def test_a_failed_preparation_is_journalled_and_the_fast_review_served_next(
    failure: Failure,
) -> None:
    golden_failed_preparation(asyncio.run(_failed_preparation(ReviewDue, failure)), failure)


@pytest.mark.parametrize("mutant", sorted(PREPARATION_MUTANTS))
@pytest.mark.parametrize("failure", list(Failure))
def test_each_failed_preparation_mutant_turns_the_golden_red(failure: Failure, mutant: str) -> None:
    method, pattern, replacement, red = PREPARATION_MUTANTS[mutant]
    queue_type = _recompiled(method, pattern, replacement)
    run = asyncio.run(_failed_preparation(queue_type, failure))
    with pytest.raises(AssertionError, match=red):
        golden_failed_preparation(run, failure)


def test_a_persistent_failure_retries_once_and_the_other_books_fast_review_is_served() -> None:
    golden_persistent_failure(asyncio.run(_persistent_failure(ReviewDue)))


def test_an_unbounded_give_back_turns_the_persistent_failure_golden_red() -> None:
    queue_type = _recompiled("_abandon", UNBOUNDED_GIVE_BACK, "")
    run = asyncio.run(_persistent_failure(queue_type))
    with pytest.raises(AssertionError, match=UNBOUNDED_RETRY):
        golden_persistent_failure(run)


def test_a_failed_preparation_gives_its_event_wakes_back_and_the_review_is_served_next() -> None:
    golden_event_wakes_kept(asyncio.run(_event_failure(ReviewDue, persistent=False)))


@pytest.mark.parametrize("mutant", sorted(EVENT_MUTANTS))
def test_each_event_wake_mutant_turns_the_golden_red(mutant: str) -> None:
    method, pattern, replacement, red = EVENT_MUTANTS[mutant]
    queue_type = _recompiled(method, pattern, replacement)
    run = asyncio.run(_event_failure(queue_type, persistent=False))
    with pytest.raises(AssertionError, match=red):
        golden_event_wakes_kept(run)


def test_a_persistent_failure_gives_the_event_wakes_back_once() -> None:
    golden_event_wakes_bounded(asyncio.run(_event_failure(ReviewDue, persistent=True)))


def test_an_unbounded_event_give_back_turns_the_bounded_golden_red() -> None:
    queue_type = _recompiled("_abandon", UNBOUNDED_EVENT_GIVE_BACK, "")
    run = asyncio.run(_event_failure(queue_type, persistent=True))
    with pytest.raises(AssertionError, match=UNBOUNDED_EVENT_RETRY):
        golden_event_wakes_bounded(run)


@pytest.mark.parametrize("escape", list(Escape))
def test_an_unjournalled_failure_stays_pending_until_its_deadline(escape: Escape) -> None:
    golden_unjournalled_failure(asyncio.run(_unjournalled_failure(ReviewDue, escape)), escape)


@pytest.mark.parametrize("escape", list(Escape))
def test_each_unjournalled_failure_mutant_turns_the_golden_red(escape: Escape) -> None:
    method, pattern, replacement, red = ESCAPE_MUTANTS[escape]
    queue_type = _recompiled(method, pattern, replacement)
    run = asyncio.run(_unjournalled_failure(queue_type, escape))
    with pytest.raises(AssertionError, match=red):
        golden_unjournalled_failure(run, escape)


def test_every_book_the_spent_quota_refuses_gets_its_first_missed_cycle_alert() -> None:
    golden_refused_books(asyncio.run(_refused_books(ReviewDue)))


@pytest.mark.parametrize("mutant", sorted(REFUSAL_MUTANTS))
def test_each_refusal_mutant_turns_the_golden_red(mutant: str) -> None:
    run = asyncio.run(_refused_books(_refusal_mutant(mutant)))
    with pytest.raises(AssertionError, match=REFUSAL_MUTANTS[mutant]):
        golden_refused_books(run)


def test_time_stop_notice_remains_the_declared_fifteen_minutes() -> None:
    assert TIME_STOP_NOTICE_NS == 900_000_000_000
