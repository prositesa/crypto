"""OP17 ReviewDue event dedupe on a cleared slot: 30 minutes per position after a delivered review.

Plan OP17 (.cache/p10-design/PLAN.md): "Events, deduplicated 30 min per position", with the
cadence every manage.review.interval_s. ``ReviewDue._wake`` keeps each position's
``last_event_ns``. While the position has no wake queued (a delivered review cleared it), an
event notice that comes within EVENT_DEDUPE_NS of that time adds no wake and leaves the event time
as it was, so the book is not due before its cadence. The same notice EVENT_DEDUPE_NS after the
last event wakes the position again.

test_btc_shock_day.py sees the dedupe only through ``last_event_ns``: it never runs a review, so
its wakes are never cleared. This golden runs the cleared-slot path through real reservations,
calls and deliveries. One position is reviewed on a REGIME_FLIP notice; then a BTC_SHOCK notice
comes one nanosecond inside the 30-minute window, and two timelines continue from there:

* the cadence timeline: runs one nanosecond before the cadence and at it;
* the notice timeline: the same BTC_SHOCK notice exactly at the end of the window, and a run.

The golden runs the real ReviewDue. Each mutant turns it RED at the assertion it targets
(lesson 81):

* EVENT_DEDUPE_NS set to zero in review.py;
* ``_wake`` recompiled from its real source without the dedupe;
* ``_wake`` recompiled with the 30-minute boundary made inclusive.

The doubles of test_review_due.py are used read-only; all values are SYNTHETIC.
"""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, replace

import pytest

from tests.unit.position.support import FILL_NS
from tests.unit.position.test_review_due import (
    INTERVAL_NS,
    TIMEOUT_NS,
    _Clock,
    _position,
    _Producer,
    _Sink,
    _Store,
)
from tests.unit.position.test_review_quota_properties import _mutated_method
from tests.unit.risk.support import TRADE_ID
from trader.plans import review as review_module
from trader.plans.review import (
    EVENT_DEDUPE_NS,
    ReviewBatch,
    ReviewDue,
    ReviewPosition,
    ReviewPurpose,
    ReviewQueueState,
    ReviewWake,
)
from trader_domain.manage_eval import start_state
from trader_domain.risk_intent import RiskBook

DAILY_CAP = 24


def _far_stop() -> ReviewPosition:
    """A non-FAST PAPER position filled at FILL_NS whose hard time stop is two review intervals
    away, so its time-stop notice window comes after the cadence of the review at START."""
    position = _position(fast=False)
    stop = replace(position.profile.time_stop, hard_hold_ns=2 * INTERVAL_NS)
    profile = replace(position.profile, time_stop=stop)
    return replace(position, profile=profile, state=start_state(profile, fill_ns=FILL_NS))


@dataclass(frozen=True, slots=True, kw_only=True)
class SlotView:
    """The journalled queue fields of the position that the dedupe reads and writes."""

    wakes: tuple[ReviewWake, ...]
    last_event_ns: int | None
    last_review_ns: int


def _view(store: _Store) -> SlotView:
    state = store.state
    assert state is not None, "the review queue never committed"
    (slot,) = [s for s in state.slots if s.position.trade_ref == TRADE_ID]
    return SlotView(
        wakes=slot.wakes, last_event_ns=slot.last_event_ns, last_review_ns=slot.last_review_ns
    )


@dataclass(slots=True, kw_only=True)
class _Day:
    queue: ReviewDue
    clock: _Clock
    store: _Store
    producer: _Producer
    sink: _Sink
    start_ns: int
    reviewed: ReviewBatch | None
    sequence: int = 1

    async def notice(self, at_ns: int) -> SlotView:
        """A BTC_SHOCK notice for the position at ``at_ns``; the journalled slot after it."""
        self.clock.now = at_ns
        self.sequence += 1
        await self.queue.notice(
            RiskBook.PAPER, TRADE_ID, ReviewWake.BTC_SHOCK, sequence=self.sequence
        )
        return _view(self.store)

    async def run(self, at_ns: int) -> ReviewBatch | None:
        self.clock.now = at_ns
        return await self.queue.run_once(self.producer, self.sink)


async def _reviewed(queue_type: type[ReviewDue]) -> _Day:
    """The position is observed and gets a REGIME_FLIP notice at START (an hour after its fill);
    the run at START reserves, calls and delivers its review, which clears the slot."""
    clock, store = _Clock(), _Store()
    queue = queue_type(
        clock=clock,
        store=store,
        interval_ns=INTERVAL_NS,
        max_per_day=DAILY_CAP,
        timeout_ns=TIMEOUT_NS,
    )
    producer, sink = _Producer(store), _Sink()
    await queue.observe(_far_stop(), sequence=0)
    await queue.notice(RiskBook.PAPER, TRADE_ID, ReviewWake.REGIME_FLIP, sequence=1)
    start_ns = clock.now
    reviewed = await queue.run_once(producer, sink)
    return _Day(
        queue=queue,
        clock=clock,
        store=store,
        producer=producer,
        sink=sink,
        start_ns=start_ns,
        reviewed=reviewed,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class DedupeDay:
    """What both timelines observed (each from its own reviewed queue)."""

    start_ns: int
    reviewed: ReviewBatch | None
    delivered: int
    cleared: SlotView
    deduped: SlotView
    inside: ReviewBatch | None
    before_cadence: ReviewBatch | None
    at_cadence: ReviewBatch | None
    cadence_state: ReviewQueueState
    woken: SlotView
    at_window_end: ReviewBatch | None
    calls: int


async def _dedupe_day(queue_type: type[ReviewDue]) -> DedupeDay:
    cadence = await _reviewed(queue_type)
    start = cadence.start_ns
    delivered = len(cadence.sink.effects)
    cleared = _view(cadence.store)
    deduped = await cadence.notice(start + EVENT_DEDUPE_NS - 1)
    inside = await cadence.run(start + EVENT_DEDUPE_NS - 1)
    before_cadence = await cadence.run(start + INTERVAL_NS - 1)
    at_cadence = await cadence.run(start + INTERVAL_NS)
    assert cadence.store.state is not None
    cadence_state = cadence.store.state
    notice = await _reviewed(queue_type)
    await notice.notice(start + EVENT_DEDUPE_NS - 1)
    woken = await notice.notice(start + EVENT_DEDUPE_NS)
    at_window_end = await notice.run(start + EVENT_DEDUPE_NS)
    return DedupeDay(
        start_ns=start,
        reviewed=cadence.reviewed,
        delivered=delivered,
        cleared=cleared,
        deduped=deduped,
        inside=inside,
        before_cadence=before_cadence,
        at_cadence=at_cadence,
        cadence_state=cadence_state,
        woken=woken,
        at_window_end=at_window_end,
        calls=len(cadence.producer.calls),
    )


WOKEN_INSIDE = r"a notice inside 30 minutes of the last event woke the cleared slot"
DUE_BEFORE_CADENCE = r"the deduplicated book was due before its cadence"
NOT_WOKEN_AFTER = r"the same notice 30 minutes after the last event did not wake the slot"


def golden_dedupe(day: DedupeDay) -> None:
    """The delivered review clears the slot. A notice one nanosecond inside the window adds no
    wake and keeps the event time, and the book waits exactly for its cadence. The same notice at
    the end of the window wakes the slot, takes the new event time, and is served at once."""
    start = day.start_ns
    reviewed = day.reviewed
    assert reviewed is not None, "the REGIME_FLIP review was not reserved"
    assert reviewed.purpose is ReviewPurpose.MANAGE
    assert reviewed.created_ns == start
    assert day.delivered == 1, "the REGIME_FLIP review was not delivered"
    assert day.cleared == SlotView(wakes=(), last_event_ns=start, last_review_ns=start)
    assert day.deduped.wakes == (), f"{WOKEN_INSIDE}: {day.deduped}"
    assert day.deduped.last_event_ns == start, f"{WOKEN_INSIDE}: {day.deduped}"
    assert day.inside is None, f"{DUE_BEFORE_CADENCE}: {day.inside}"
    assert day.before_cadence is None, f"{DUE_BEFORE_CADENCE}: {day.before_cadence}"
    at_cadence = day.at_cadence
    assert at_cadence is not None, "the cadence did not reserve the book"
    assert at_cadence.purpose is ReviewPurpose.MANAGE
    assert at_cadence.created_ns == start + INTERVAL_NS
    assert day.calls == 2
    assert day.cadence_state.reserved_today == 2
    assert not day.cadence_state.alerts
    woken = day.woken
    assert woken.wakes == (ReviewWake.BTC_SHOCK,), f"{NOT_WOKEN_AFTER}: {woken}"
    assert woken.last_event_ns == start + EVENT_DEDUPE_NS, f"{NOT_WOKEN_AFTER}: {woken}"
    assert woken.last_review_ns == start
    served = day.at_window_end
    assert served is not None, f"{NOT_WOKEN_AFTER}: nothing was reserved"
    assert served.purpose is ReviewPurpose.MANAGE
    assert served.created_ns == start + EVENT_DEDUPE_NS


DEDUPE_TEST = r"if slot\.last_event_ns is not None and now - slot\.last_event_ns < EVENT_DEDUPE_NS:"
DEDUPE_BOUNDARY = r"now - slot\.last_event_ns < EVENT_DEDUPE_NS"


def _recompiled_static(method: str, pattern: str, replacement: str) -> type[ReviewDue]:
    """ReviewDue with the static ``method`` recompiled from its real source with one change."""
    function = _mutated_method(method, pattern, replacement)

    class Mutant(ReviewDue):
        """ReviewDue with one mutated static method."""

    setattr(Mutant, method, staticmethod(function))
    return Mutant


def _dedupe_zero(monkeypatch: pytest.MonkeyPatch) -> type[ReviewDue]:
    monkeypatch.setattr(review_module, "EVENT_DEDUPE_NS", 0)
    return ReviewDue


def _wake_without_dedupe(_monkeypatch: pytest.MonkeyPatch) -> type[ReviewDue]:
    return _recompiled_static("_wake", DEDUPE_TEST, "if False:")


def _boundary_inclusive(_monkeypatch: pytest.MonkeyPatch) -> type[ReviewDue]:
    return _recompiled_static(
        "_wake", DEDUPE_BOUNDARY, "now - slot.last_event_ns <= EVENT_DEDUPE_NS"
    )


MUTANTS: dict[str, tuple[Callable[[pytest.MonkeyPatch], type[ReviewDue]], str]] = {
    "event_dedupe_zero": (_dedupe_zero, WOKEN_INSIDE),
    "wake_without_dedupe": (_wake_without_dedupe, WOKEN_INSIDE),
    "dedupe_boundary_inclusive": (_boundary_inclusive, NOT_WOKEN_AFTER),
}
"""Each mutant (built on the test's monkeypatch) with the RED message of the golden: the dedupe
constant set to zero, ``_wake`` without the dedupe, and the 30-minute boundary made inclusive."""


def test_a_cleared_slot_ignores_a_notice_inside_30_minutes_and_wakes_at_30_minutes() -> None:
    golden_dedupe(asyncio.run(_dedupe_day(ReviewDue)))


@pytest.mark.parametrize("mutant", sorted(MUTANTS))
def test_each_dedupe_mutant_turns_the_golden_red(
    mutant: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    build, red = MUTANTS[mutant]
    day = asyncio.run(_dedupe_day(build(monkeypatch)))
    with pytest.raises(AssertionError, match=red):
        golden_dedupe(day)
