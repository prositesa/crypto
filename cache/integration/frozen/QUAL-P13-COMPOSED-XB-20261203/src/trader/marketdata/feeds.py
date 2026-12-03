"""Bounded feeds: every queue of the hub has a maximum, a loss policy and counters.

"What happens when a consumer is slower than the producer?" The answer is decided here, once, per
feed, and is visible in the counters. There is no unbounded queue in the hub (G13 of the Phase 3
design): a feed that is full either replaces what it holds, drops its oldest item, or refuses the
new one and marks the series incomplete, and in every case the loss is COUNTED, so a slow consumer
shows up as a number in ``HubHealth`` and never as silence.

Owner document: MARKET_INTELLIGENCE.md section 3 (the data flow) and section 5.1 (candle integrity,
    MI-D03); the Phase 3 design of 2026-10-10 (rule G13 and task T10).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY.

The three policies, and what each feed of the hub uses:

* ``CONFLATE_BY_KEY``: latest wins. An item whose key is already pending replaces it (the older item
  is lost and counted as ``conflated``); when more distinct keys are pending than the feed holds,
  the oldest key is dropped (``dropped``). For book tops, mark prices and health, where only the
  newest value of a symbol matters.
* ``DROP_OLDEST_COUNTED``: a plain first-in first-out queue that, when full, discards its oldest
  item (``dropped``). For event watchers, who prefer the recent past.
* ``NEVER_DROP_MARK_INCOMPLETE``: a first-in first-out queue that NEVER discards an item it
  accepted. When it is full the new item is refused (``rejected``) and its key (the series) is
  marked INCOMPLETE; the consumer reads the marks with ``incomplete_keys`` and backfills the series
  from REST (rule MD-41). For closed candles, where a missing bar is a data fault and not a
  convenience.

A depth diff is never offered to a feed on its own: a diff that is lost breaks the ``pu`` chain of a
book, so the overflow of a symbol's depth buffer discards that whole buffer, desyncs the book and
resyncs it (task T12, counted as ``overflow_resyncs``).

``get`` waits on a future of the running event loop and is cancellation safe: a cancelled getter
loses nothing and passes its wake-up on. A feed is built outside an event loop without trouble. Not
thread safe: one owner, the asyncio loop of the hub.
"""

import asyncio
from collections import deque
from collections.abc import Callable, Hashable, Iterable
from dataclasses import dataclass
from enum import StrEnum


class FeedPolicy(StrEnum):
    """What a full feed does with a new item (see the module docstring)."""

    CONFLATE_BY_KEY = "CONFLATE_BY_KEY"
    DROP_OLDEST_COUNTED = "DROP_OLDEST_COUNTED"
    NEVER_DROP_MARK_INCOMPLETE = "NEVER_DROP_MARK_INCOMPLETE"


class PublishOutcome(StrEnum):
    """What ``publish`` did with one item."""

    QUEUED = "QUEUED"
    """Stored; nothing was lost."""
    CONFLATED = "CONFLATED"
    """Stored in place of an older item with the same key; the older item was lost."""
    DROPPED_OLDEST = "DROPPED_OLDEST"
    """Stored; the oldest item (or key) was discarded to make room."""
    REJECTED_INCOMPLETE = "REJECTED_INCOMPLETE"
    """NOT stored (the feed was full); the key was marked incomplete."""
    CLOSED = "CLOSED"
    """NOT stored: the feed is closed."""


class FeedEmptyError(Exception):
    """``get_nowait`` found nothing pending."""


class FeedClosedError(Exception):
    """The feed is closed and everything pending has been taken."""


@dataclass(frozen=True, slots=True)
class FeedCounters:
    """What a feed has done so far, as plain counts.

    While the feed was open, ``published == delivered + pending + conflated + dropped + rejected``.
    ``high_water`` is the most items ever pending at once; ``refused_closed`` counts items offered
    after ``close``.
    """

    published: int
    delivered: int
    pending: int
    conflated: int
    dropped: int
    rejected: int
    high_water: int
    refused_closed: int

    @property
    def lost(self) -> int:
        """Items that were accepted for publishing and never reached a consumer."""
        return self.conflated + self.dropped + self.rejected


def sum_feed_counters(feeds: Iterable[FeedCounters]) -> FeedCounters:
    """The counters of several feeds added up (``high_water`` is the largest of them).

    The total of a hub whose feeds are separate objects, for ``HubHealth``; the conservation law of
    ``FeedCounters`` holds for the sum when it holds for each feed.
    """
    items = list(feeds)
    return FeedCounters(
        published=sum(item.published for item in items),
        delivered=sum(item.delivered for item in items),
        pending=sum(item.pending for item in items),
        conflated=sum(item.conflated for item in items),
        dropped=sum(item.dropped for item in items),
        rejected=sum(item.rejected for item in items),
        high_water=max((item.high_water for item in items), default=0),
        refused_closed=sum(item.refused_closed for item in items),
    )


class BoundedFeed[T]:
    """A queue of at most ``maxlen`` items with a loss policy and counters.

    ``maxlen`` is a positive int (a bool is refused). ``publish`` takes the item and a key: the key
    is required by ``CONFLATE_BY_KEY`` (what "the same thing" means) and by
    ``NEVER_DROP_MARK_INCOMPLETE`` (which series to mark), and ignored by ``DROP_OLDEST_COUNTED``.
    """

    def __init__(
        self,
        maxlen: int,
        policy: FeedPolicy,
        *,
        key_of: Callable[[T], Hashable | None] | None = None,
    ) -> None:
        """Create an empty, open feed."""
        if type(maxlen) is not int or maxlen < 1:
            raise ValueError("maxlen must be an int of at least 1")
        if not isinstance(policy, FeedPolicy):
            raise TypeError("policy must be a FeedPolicy")
        self._key_of = key_of
        self._last_loss_keys: tuple[Hashable, ...] = ()
        self._maxlen = maxlen
        self._policy = policy
        self._fifo: deque[T] = deque()
        self._latest: dict[Hashable, T] = {}
        self._getters: deque[asyncio.Future[None]] = deque()
        self._incomplete: set[Hashable] = set()
        self._closed = False
        self._published = 0
        self._delivered = 0
        self._conflated = 0
        self._dropped = 0
        self._rejected = 0
        self._high_water = 0
        self._refused_closed = 0

    # -- read side ----------------------------------------------------------------------------

    @property
    def maxlen(self) -> int:
        """The most items the feed holds."""
        return self._maxlen

    @property
    def policy(self) -> FeedPolicy:
        """The loss policy."""
        return self._policy

    @property
    def closed(self) -> bool:
        """True after ``close``."""
        return self._closed

    def __len__(self) -> int:
        """How many items are pending now."""
        return len(self._latest) if self._policy is FeedPolicy.CONFLATE_BY_KEY else len(self._fifo)

    @property
    def counters(self) -> FeedCounters:
        """A snapshot of the counters."""
        return FeedCounters(
            published=self._published,
            delivered=self._delivered,
            pending=len(self),
            conflated=self._conflated,
            dropped=self._dropped,
            rejected=self._rejected,
            high_water=self._high_water,
            refused_closed=self._refused_closed,
        )

    def incomplete_keys(self) -> frozenset[Hashable]:
        """The series that lost an item because the feed was full (``NEVER_DROP`` policy)."""
        return frozenset(self._incomplete)

    @property
    def last_loss_keys(self) -> tuple[Hashable, ...]:
        """Actual keys lost by the most recent publish (when the caller supplies a key reader)."""
        return self._last_loss_keys

    def mark_incomplete(self, key: Hashable) -> None:
        """Retain a producer-observed continuity fault until explicit backfill."""
        self._incomplete.add(key)

    def notify_control(self) -> None:
        """Wake a reader for an out-of-band control without consuming a DATA queue slot."""
        self._wake_one()

    def clear_incomplete(self, key: Hashable) -> bool:
        """Forget that ``key`` is incomplete (its series was backfilled); False if it was not."""
        if key in self._incomplete:
            self._incomplete.discard(key)
            return True
        return False

    # -- producer side ------------------------------------------------------------------------

    def publish(self, item: T, key: Hashable | None = None) -> PublishOutcome:
        """Offer one item. Never blocks and never raises on overflow: the loss is counted.

        Raises:
            ValueError: the policy needs a key and none was given (a programming error).
        """
        self._last_loss_keys = ()
        if self._policy is not FeedPolicy.DROP_OLDEST_COUNTED and key is None:
            raise ValueError(f"policy {self._policy.value} needs a key")
        if self._closed:
            self._refused_closed += 1
            return PublishOutcome.CLOSED
        self._published += 1
        if self._policy is FeedPolicy.CONFLATE_BY_KEY:
            outcome = self._publish_latest(item, key)
        elif self._policy is FeedPolicy.DROP_OLDEST_COUNTED:
            outcome = self._publish_drop_oldest(item)
        else:
            outcome = self._publish_never_drop(item, key)
        self._high_water = max(self._high_water, len(self))
        if outcome is not PublishOutcome.REJECTED_INCOMPLETE:
            self._wake_one()
        return outcome

    def _publish_latest(self, item: T, key: Hashable | None) -> PublishOutcome:
        if key in self._latest:
            # move the key to the end: it is the newest, so it is the last to be dropped
            self._last_loss_keys = (key,) if key is not None else ()
            del self._latest[key]
            self._latest[key] = item
            self._conflated += 1
            return PublishOutcome.CONFLATED
        outcome = PublishOutcome.QUEUED
        if len(self._latest) >= self._maxlen:
            oldest = next(iter(self._latest))
            self._last_loss_keys = (oldest,)
            del self._latest[oldest]
            self._dropped += 1
            outcome = PublishOutcome.DROPPED_OLDEST
        self._latest[key] = item
        return outcome

    def _publish_drop_oldest(self, item: T) -> PublishOutcome:
        outcome = PublishOutcome.QUEUED
        if len(self._fifo) >= self._maxlen:
            lost_key = self._key_of(self._fifo[0]) if self._key_of is not None else None
            self._last_loss_keys = (lost_key,) if lost_key is not None else ()
            self._fifo.popleft()
            self._dropped += 1
            outcome = PublishOutcome.DROPPED_OLDEST
        self._fifo.append(item)
        return outcome

    def _publish_never_drop(self, item: T, key: Hashable | None) -> PublishOutcome:
        if len(self._fifo) >= self._maxlen:
            self._rejected += 1
            self._incomplete.add(key)
            self._last_loss_keys = (key,) if key is not None else ()
            return PublishOutcome.REJECTED_INCOMPLETE
        self._fifo.append(item)
        return PublishOutcome.QUEUED

    def close(self) -> None:
        """Close the feed: pending items stay gettable, new items are refused, getters wake up."""
        self._closed = True
        while self._getters:
            waiter = self._getters.popleft()
            if not waiter.done():
                waiter.set_result(None)

    # -- consumer side ------------------------------------------------------------------------

    def get_nowait(self, *, before: Callable[[], T | None] | None = None) -> T:
        """The oldest pending item (for ``CONFLATE_BY_KEY`` the key that has waited longest).

        Raises:
            FeedEmptyError: nothing is pending.
        """
        if before is not None:
            control = before()
            if control is not None:
                return control
        if self._policy is FeedPolicy.CONFLATE_BY_KEY:
            if not self._latest:
                raise FeedEmptyError("the feed is empty")
            oldest = next(iter(self._latest))
            item = self._latest.pop(oldest)
        else:
            if not self._fifo:
                raise FeedEmptyError("the feed is empty")
            item = self._fifo.popleft()
        self._delivered += 1
        return item

    async def get(self, *, before: Callable[[], T | None] | None = None) -> T:
        """Wait for the next item.

        Raises:
            FeedClosedError: the feed is closed and nothing is pending.
        """
        while True:
            if before is not None:
                control = before()
                if control is not None:
                    return control
            if len(self):
                return self.get_nowait()
            if self._closed:
                raise FeedClosedError("the feed is closed")
            waiter: asyncio.Future[None] = asyncio.get_running_loop().create_future()
            self._getters.append(waiter)
            try:
                await waiter
            except BaseException:
                waiter.cancel()
                if waiter in self._getters:
                    self._getters.remove(waiter)
                if (len(self) or before is not None) and not waiter.cancelled():
                    self._wake_one()  # this getter was woken for an item it will not take
                raise

    def _wake_one(self) -> None:
        while self._getters:
            waiter = self._getters.popleft()
            if not waiter.done():
                waiter.set_result(None)
                return
