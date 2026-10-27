"""Bounded feeds: three loss policies, counters, cancellation safety (task T10).

Every queue of the hub has a maximum, a policy and counters. The tests pin what each policy keeps
and what it loses, that every loss is counted (the conservation law of ``FeedCounters``), that the
NEVER_DROP policy never discards an accepted item, and that ``get`` neither loses nor duplicates
an item when a getter is cancelled.
"""

import asyncio
import contextlib
from typing import Any, Final

import pytest

from tests.unit.marketdata.support import run_async
from trader.marketdata.feeds import (
    BoundedFeed,
    FeedClosedError,
    FeedCounters,
    FeedEmptyError,
    FeedPolicy,
    PublishOutcome,
    sum_feed_counters,
)

KEY = "BTCUSDT"
LCG_MULTIPLIER: Final = 6_364_136_223_846_793_005
LCG_INCREMENT: Final = 1_442_695_040_888_963_407
LCG_MODULUS: Final = 2**64


def pseudo_random(seed: int, count: int) -> list[int]:
    """A fixed pseudo-random sequence (a linear congruential generator): same run every time."""
    values = []
    state = seed
    for _ in range(count):
        state = (state * LCG_MULTIPLIER + LCG_INCREMENT) % LCG_MODULUS
        values.append(state >> 33)
    return values


def drain(feed: BoundedFeed[Any]) -> list[Any]:
    items = []
    while len(feed):
        items.append(feed.get_nowait())
    return items


# --- construction ------------------------------------------------------------------------------


@pytest.mark.parametrize("bad", [0, -1, True, 1.5, "3", None])
def test_maxlen_must_be_a_positive_int(bad: Any) -> None:
    with pytest.raises(ValueError, match="maxlen"):
        BoundedFeed(bad, FeedPolicy.DROP_OLDEST_COUNTED)


def test_the_policy_must_be_a_feed_policy() -> None:
    with pytest.raises(TypeError):
        BoundedFeed(3, "DROP_OLDEST_COUNTED")  # type: ignore[arg-type]


def test_a_new_feed_is_open_empty_and_counts_nothing() -> None:
    feed: BoundedFeed[int] = BoundedFeed(3, FeedPolicy.DROP_OLDEST_COUNTED)
    assert (feed.maxlen, feed.policy, feed.closed, len(feed)) == (
        3,
        FeedPolicy.DROP_OLDEST_COUNTED,
        False,
        0,
    )
    assert feed.counters == FeedCounters(0, 0, 0, 0, 0, 0, 0, 0)
    assert feed.incomplete_keys() == frozenset()


def test_a_key_is_required_where_the_policy_needs_one() -> None:
    for policy in (FeedPolicy.CONFLATE_BY_KEY, FeedPolicy.NEVER_DROP_MARK_INCOMPLETE):
        keyed: BoundedFeed[int] = BoundedFeed(2, policy)
        with pytest.raises(ValueError, match="needs a key"):
            keyed.publish(1)
    unkeyed: BoundedFeed[int] = BoundedFeed(2, FeedPolicy.DROP_OLDEST_COUNTED)
    unkeyed.publish(1)  # no key needed


# --- DROP_OLDEST_COUNTED -----------------------------------------------------------------------


def test_drop_oldest_keeps_the_newest_items_in_order_and_counts_the_loss() -> None:
    feed: BoundedFeed[int] = BoundedFeed(3, FeedPolicy.DROP_OLDEST_COUNTED)
    outcomes = [feed.publish(number) for number in range(1, 6)]
    assert outcomes == [PublishOutcome.QUEUED] * 3 + [PublishOutcome.DROPPED_OLDEST] * 2
    assert drain(feed) == [3, 4, 5]
    counters = feed.counters
    assert (counters.published, counters.dropped, counters.delivered) == (5, 2, 3)
    assert (counters.conflated, counters.rejected, counters.pending) == (0, 0, 0)
    assert counters.high_water == 3


def test_drop_oldest_ignores_the_key() -> None:
    feed: BoundedFeed[str] = BoundedFeed(2, FeedPolicy.DROP_OLDEST_COUNTED)
    feed.publish("a", KEY)
    feed.publish("b", KEY)
    assert drain(feed) == ["a", "b"]


# --- CONFLATE_BY_KEY ---------------------------------------------------------------------------


def test_conflation_keeps_the_newest_value_of_a_key_and_counts_the_older_one() -> None:
    feed: BoundedFeed[str] = BoundedFeed(5, FeedPolicy.CONFLATE_BY_KEY)
    assert feed.publish("a1", "A") is PublishOutcome.QUEUED
    assert feed.publish("b1", "B") is PublishOutcome.QUEUED
    assert feed.publish("a2", "A") is PublishOutcome.CONFLATED
    assert feed.publish("a3", "A") is PublishOutcome.CONFLATED
    assert drain(feed) == ["b1", "a3"]  # the newest A is the last to be served
    counters = feed.counters
    assert (counters.published, counters.conflated, counters.dropped) == (4, 2, 0)
    assert counters.lost == 2


def test_conflation_does_not_use_capacity_and_never_drops_a_key_for_a_repeat() -> None:
    feed: BoundedFeed[int] = BoundedFeed(2, FeedPolicy.CONFLATE_BY_KEY)
    for number in range(10):
        feed.publish(number, "A" if number % 2 == 0 else "B")
    assert len(feed) == 2
    counters = feed.counters
    assert (counters.conflated, counters.dropped) == (8, 0)
    assert drain(feed) == [8, 9]


def test_more_distinct_keys_than_the_feed_holds_drop_the_oldest_key() -> None:
    feed: BoundedFeed[str] = BoundedFeed(2, FeedPolicy.CONFLATE_BY_KEY)
    assert feed.publish("a", "A") is PublishOutcome.QUEUED
    assert feed.publish("b", "B") is PublishOutcome.QUEUED
    assert feed.publish("c", "C") is PublishOutcome.DROPPED_OLDEST
    assert drain(feed) == ["b", "c"]
    assert feed.counters.dropped == 1


# --- NEVER_DROP_MARK_INCOMPLETE ----------------------------------------------------------------


def test_never_drop_refuses_the_new_item_when_full_and_marks_the_series_incomplete() -> None:
    feed: BoundedFeed[str] = BoundedFeed(2, FeedPolicy.NEVER_DROP_MARK_INCOMPLETE)
    series = ("BTCUSDT", "15m")
    assert feed.publish("bar1", series) is PublishOutcome.QUEUED
    assert feed.publish("bar2", series) is PublishOutcome.QUEUED
    assert feed.publish("bar3", series) is PublishOutcome.REJECTED_INCOMPLETE
    assert feed.incomplete_keys() == frozenset({series})
    assert drain(feed) == ["bar1", "bar2"]  # what was accepted is still there, in order
    counters = feed.counters
    assert (counters.rejected, counters.dropped, counters.conflated) == (1, 0, 0)
    assert counters.published == counters.delivered + counters.rejected


def test_an_accepted_item_is_never_discarded_however_long_the_feed_stays_full() -> None:
    feed: BoundedFeed[int] = BoundedFeed(3, FeedPolicy.NEVER_DROP_MARK_INCOMPLETE)
    for number in range(100):
        feed.publish(number, ("S", number % 4))
    assert drain(feed) == [0, 1, 2]
    assert feed.counters.dropped == 0
    assert feed.counters.rejected == 97
    assert feed.incomplete_keys() == {("S", 0), ("S", 1), ("S", 2), ("S", 3)}


def test_the_incomplete_mark_stays_until_the_series_is_cleared() -> None:
    feed: BoundedFeed[int] = BoundedFeed(1, FeedPolicy.NEVER_DROP_MARK_INCOMPLETE)
    feed.publish(1, "A")
    assert feed.publish(2, "A") is PublishOutcome.REJECTED_INCOMPLETE
    assert drain(feed) == [1]
    assert feed.publish(3, "A") is PublishOutcome.QUEUED  # room again, mark remains
    assert feed.incomplete_keys() == {"A"}
    assert feed.clear_incomplete("A") is True
    assert feed.clear_incomplete("A") is False
    assert feed.incomplete_keys() == frozenset()


def test_the_incomplete_keys_cannot_be_changed_through_the_returned_set() -> None:
    feed: BoundedFeed[int] = BoundedFeed(1, FeedPolicy.NEVER_DROP_MARK_INCOMPLETE)
    feed.publish(1, "A")
    feed.publish(2, "A")
    keys = feed.incomplete_keys()
    assert isinstance(keys, frozenset)
    assert feed.incomplete_keys() == {"A"}


# --- counters ----------------------------------------------------------------------------------


@pytest.mark.parametrize("policy", list(FeedPolicy))
def test_every_item_is_either_delivered_pending_or_counted_as_lost(policy: FeedPolicy) -> None:
    feed: BoundedFeed[int] = BoundedFeed(4, policy)
    for step, number in enumerate(pseudo_random(7, 500)):
        if number % 10 < 6:
            feed.publish(step, number % 6)
        elif len(feed):
            feed.get_nowait()
        counters = feed.counters
        assert counters.published == (
            counters.delivered
            + counters.pending
            + counters.conflated
            + counters.dropped
            + counters.rejected
        )
        assert counters.pending <= feed.maxlen
        assert counters.high_water <= feed.maxlen
    assert feed.counters.published > 0


def test_the_high_water_mark_is_the_most_ever_pending() -> None:
    feed: BoundedFeed[int] = BoundedFeed(10, FeedPolicy.DROP_OLDEST_COUNTED)
    for number in range(6):
        feed.publish(number)
    drain(feed)
    feed.publish(1)
    assert feed.counters.high_water == 6


def test_the_counters_of_several_feeds_add_up() -> None:
    first: BoundedFeed[int] = BoundedFeed(1, FeedPolicy.DROP_OLDEST_COUNTED)
    second: BoundedFeed[int] = BoundedFeed(2, FeedPolicy.CONFLATE_BY_KEY)
    for number in range(3):
        first.publish(number)
        second.publish(number, "K")
    total = sum_feed_counters([first.counters, second.counters])
    assert (total.published, total.dropped, total.conflated) == (6, 2, 2)
    assert total.pending == 2
    assert total.high_water == 1
    assert sum_feed_counters([]) == FeedCounters(0, 0, 0, 0, 0, 0, 0, 0)


def test_get_nowait_on_an_empty_feed_raises() -> None:
    for policy in FeedPolicy:
        with pytest.raises(FeedEmptyError):
            BoundedFeed[int](2, policy).get_nowait()


# --- waiting for items -------------------------------------------------------------------------


def test_get_returns_a_pending_item_at_once_and_waits_for_a_missing_one() -> None:
    async def scenario() -> list[int]:
        feed: BoundedFeed[int] = BoundedFeed(3, FeedPolicy.DROP_OLDEST_COUNTED)
        feed.publish(1)
        got = [await feed.get()]
        waiter = asyncio.create_task(feed.get())
        await asyncio.sleep(0)
        assert not waiter.done()
        feed.publish(2)
        async with asyncio.timeout(1):
            got.append(await waiter)
        return got

    assert run_async(scenario()) == [1, 2]


def test_getters_are_served_in_the_order_they_asked() -> None:
    async def scenario() -> list[int]:
        feed: BoundedFeed[int] = BoundedFeed(5, FeedPolicy.DROP_OLDEST_COUNTED)
        tasks = [asyncio.create_task(feed.get()) for _ in range(3)]
        await asyncio.sleep(0)
        for number in (10, 20, 30):
            feed.publish(number)
        async with asyncio.timeout(1):
            return [await task for task in tasks]

    assert run_async(scenario()) == [10, 20, 30]


def test_a_getter_cancelled_while_waiting_loses_nothing() -> None:
    async def scenario() -> tuple[list[int], int]:
        feed: BoundedFeed[int] = BoundedFeed(5, FeedPolicy.DROP_OLDEST_COUNTED)
        first = asyncio.create_task(feed.get())
        await asyncio.sleep(0)
        first.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await first
        feed.publish(1)
        async with asyncio.timeout(1):
            item = await feed.get()
        return [item], feed.counters.pending

    assert run_async(scenario()) == ([1], 0)


def test_a_wakeup_meant_for_a_cancelled_getter_goes_to_the_next_one() -> None:
    async def scenario() -> int:
        feed: BoundedFeed[int] = BoundedFeed(5, FeedPolicy.DROP_OLDEST_COUNTED)
        first = asyncio.create_task(feed.get())
        second = asyncio.create_task(feed.get())
        await asyncio.sleep(0)
        feed.publish(7)  # wakes the first getter ...
        first.cancel()  # ... which is cancelled before it ran
        with contextlib.suppress(asyncio.CancelledError):
            await first
        async with asyncio.timeout(1):  # the item is not stranded: the second getter takes it
            return await second

    assert run_async(scenario()) == 7


def test_conflation_wakes_a_waiting_getter_with_the_newest_value() -> None:
    async def scenario() -> str:
        feed: BoundedFeed[str] = BoundedFeed(2, FeedPolicy.CONFLATE_BY_KEY)
        waiter = asyncio.create_task(feed.get())
        await asyncio.sleep(0)
        feed.publish("old", "A")
        feed.publish("new", "A")
        async with asyncio.timeout(1):
            return await waiter

    # the getter was woken by the first publish and takes what is there when it runs
    assert run_async(scenario()) == "new"


def test_close_lets_pending_items_be_taken_then_raises_and_wakes_getters() -> None:
    async def scenario() -> tuple[list[int], bool, PublishOutcome]:
        feed: BoundedFeed[int] = BoundedFeed(3, FeedPolicy.DROP_OLDEST_COUNTED)
        feed.publish(1)
        waiting: BoundedFeed[int] = BoundedFeed(3, FeedPolicy.DROP_OLDEST_COUNTED)
        getter = asyncio.create_task(waiting.get())
        await asyncio.sleep(0)
        waiting.close()
        woke = False
        with contextlib.suppress(FeedClosedError):
            async with asyncio.timeout(1):
                await getter
        woke = getter.done()
        feed.close()
        taken = [await feed.get()]
        with pytest.raises(FeedClosedError):
            await feed.get()
        return taken, woke, feed.publish(2)

    assert run_async(scenario()) == ([1], True, PublishOutcome.CLOSED)


def test_publishing_to_a_closed_feed_is_refused_and_counted() -> None:
    feed: BoundedFeed[int] = BoundedFeed(3, FeedPolicy.DROP_OLDEST_COUNTED)
    feed.close()
    assert feed.closed
    assert feed.publish(1) is PublishOutcome.CLOSED
    counters = feed.counters
    assert (counters.published, counters.refused_closed, counters.pending) == (0, 1, 0)


def test_a_feed_is_built_outside_an_event_loop_and_used_in_two_loops() -> None:
    feed: BoundedFeed[int] = BoundedFeed(3, FeedPolicy.DROP_OLDEST_COUNTED)
    feed.publish(1)

    async def take() -> int:
        return await feed.get()

    assert run_async(take()) == 1
    feed.publish(2)
    assert run_async(take()) == 2
