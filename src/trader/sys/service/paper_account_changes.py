"""Bounded PAPER read invalidations; transport generations are never financial revisions.

The original producer calls changed after its own durable FULL. This owner does
not establish that fact, read a Store, carry money, or grant any authority. One
owner-loop callback coalesces dirty active scopes; a separate one-shot close
callback can wake subscribers independently of a producer's scheduling handoff.
No callback captures a retired scope. Failed scheduling is sticky continuity
debt in one error slot, never an exception returned to the producer's FULL.
"""

from __future__ import annotations

# ruff: noqa: SLF001 -- This bounded owner and its subscriptions share one exact RAM lifetime.
import asyncio
from contextvars import Context
from dataclasses import dataclass, field
from threading import Lock
from typing import TYPE_CHECKING, Final, Self

from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import VenueScope

if TYPE_CHECKING:
    from types import TracebackType

    from trader_domain.clock import Clock

_MAX_GENERATION: Final = (1 << 63) - 1
_NS_PER_S: Final = 1_000_000_000


class PaperAccountChangesClosedError(RuntimeError):
    """The local subscription/owner ended; a fresh owner/read is required."""


class PaperAccountChangesFailedError(RuntimeError):
    """Local continuity failed; the original scheduling cause is retained."""


class PaperAccountChangesCapacityError(ValueError):
    """The caller's explicit RAM allocation is exhausted."""


@dataclass
class _Scope:
    scope: VenueScope
    generation: int = 0
    dirty: bool = False
    subscriptions: set[PaperAccountSubscription] = field(default_factory=set)


class PaperAccountSubscription:
    """Subscribe before the initial fresh read, then wait using its captured token.

    Tokens belong only to this subscription lifetime. They are not a durable
    sequence, cut, epoch, receipt, financial revision, readiness or authority.
    Only the captured owner loop may enter, wait or close this subscription.
    """

    def __init__(self, owner: PaperAccountChanges, state: _Scope) -> None:
        self._owner, self._state = owner, state
        self._initial_generation = state.generation
        self._closed = False
        self._waiting: asyncio.Future[None] | None = None
        self._wait_after = 0

    @property
    def initial_generation(self) -> int:
        return self._initial_generation

    def __enter__(self) -> Self:
        self._owner._same_loop()
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()

    async def wait(self, *, after: int, deadline_ns: int) -> int:
        """Wait under the original absolute H; cancellation keeps the token unconsumed."""
        return await self._owner._wait(self, after=after, deadline_ns=deadline_ns)

    def close(self) -> None:
        self._owner._unsubscribe(self)


class PaperAccountChanges:
    """One RAM-only read-notification sink with caller-owned loop/resources.

    subscribe and subscription operations are owner-loop-only. changed and
    close accept cross-thread calls and never raise into a producer's Saved/FULL
    result. failure is one sticky actual cause; no automatic enqueue retry occurs.
    A failed loop may be unable to wake a waiter: its original H still bounds
    observation, and wait/raise_if_failed exposes continuity failure, not empty data.
    """

    def __init__(
        self,
        clock: Clock,
        *,
        loop: asyncio.AbstractEventLoop,
        max_scopes: int,
        max_subscribers: int,
    ) -> None:
        if any(type(value) is not int or value <= 0 for value in (max_scopes, max_subscribers)):
            raise ValueError("PAPER_ACCOUNT_POSITIVE_RAM_LIMITS_REQUIRED")
        self._clock, self._loop = clock, loop
        self._callback_context = Context()
        self._max_scopes, self._max_subscribers = max_scopes, max_subscribers
        self._lock = Lock()
        self._scopes: dict[VenueScope, _Scope] = {}
        self._subscribers = 0
        self._closed = self._change_pending = self._close_requested = False
        self._failure: BaseException | None = None

    def _same_loop(self) -> None:
        if asyncio.get_running_loop() is not self._loop:
            raise RuntimeError("PAPER_ACCOUNT_OWNER_LOOP_REQUIRED")

    @staticmethod
    def _scope(scope: object) -> None:
        if not isinstance(scope, VenueScope) or scope.book is not RiskBook.PAPER:
            raise ValueError("PAPER_ACCOUNT_ORIGINAL_PAPER_SCOPE_REQUIRED")

    @property
    def failure(self) -> BaseException | None:
        with self._lock:
            return self._failure

    def raise_if_failed(self) -> None:
        failure = self.failure
        if failure is not None:
            raise PaperAccountChangesFailedError("PAPER_ACCOUNT_CONTINUITY_FAILED") from failure

    def _fail(self, failure: BaseException) -> None:
        # Retain the actual cause, not the producer's potentially large stack.
        failure.__traceback__ = None
        with self._lock:
            if self._failure is None:
                self._failure = failure
            self._closed = True

    def changed(self, scope: VenueScope) -> None:
        """After-FULL borrowed sink: bounded RAM and one enqueue, never I/O or retry."""
        try:
            with self._lock:
                if bool(self._closed):
                    return
            self._scope(scope)
            enqueue = False
            with self._lock:
                if self._closed:
                    return
                state = self._scopes.get(scope)
                if state is None:
                    return  # The next subscriber always begins with a fresh read.
                if state.generation == _MAX_GENERATION:
                    raise OverflowError("PAPER_ACCOUNT_LOCAL_GENERATION_EXHAUSTED")  # noqa: TRY301 -- Continuity failure must not escape the producer FULL.
                state.generation += 1
                state.dirty = True
                if not self._change_pending:
                    self._change_pending = enqueue = True
            if enqueue:
                self._loop.call_soon_threadsafe(
                    self._dispatch_changes, context=self._callback_context
                )
        except BaseException as failure:  # noqa: BLE001 -- Saved/FULL already belongs to its original producer.
            self._fail(failure)

    def close(self) -> None:
        """Stop admission immediately; one independent owner-loop callback wakes waiters."""
        try:
            with self._lock:
                if self._close_requested:
                    return
                self._closed = self._close_requested = True
            self._loop.call_soon_threadsafe(self._dispatch_close, context=self._callback_context)
        except BaseException as failure:  # noqa: BLE001 -- The real enqueue fault stays in the bounded error port.
            self._fail(failure)

    def subscribe(self, scope: VenueScope) -> PaperAccountSubscription:
        self._same_loop()
        self._scope(scope)
        with self._lock:
            if self._failure is not None:
                raise PaperAccountChangesFailedError(
                    "PAPER_ACCOUNT_CONTINUITY_FAILED"
                ) from self._failure
            if self._closed:
                raise PaperAccountChangesClosedError("PAPER_ACCOUNT_OWNER_CLOSED")
            if self._subscribers >= self._max_subscribers:
                raise PaperAccountChangesCapacityError("PAPER_ACCOUNT_SUBSCRIBER_LIMIT")
            state = self._scopes.get(scope)
            if state is None:
                if len(self._scopes) >= self._max_scopes:
                    raise PaperAccountChangesCapacityError("PAPER_ACCOUNT_SCOPE_LIMIT")
                state = _Scope(scope)
                self._scopes[scope] = state
            subscription = PaperAccountSubscription(self, state)
            state.subscriptions.add(subscription)
            self._subscribers += 1
            return subscription

    def _status(self, subscription: PaperAccountSubscription, after: int) -> int:
        if self._failure is not None:
            raise PaperAccountChangesFailedError(
                "PAPER_ACCOUNT_CONTINUITY_FAILED"
            ) from self._failure
        state = subscription._state
        if self._closed or subscription._closed or self._scopes.get(state.scope) is not state:
            raise PaperAccountChangesClosedError("PAPER_ACCOUNT_SUBSCRIPTION_CLOSED")
        if after > state.generation:
            raise ValueError("PAPER_ACCOUNT_LOCAL_TOKEN_AHEAD")
        return state.generation

    def _seconds(self, deadline_ns: int) -> float:
        if type(deadline_ns) is not int or deadline_ns <= 0:
            raise ValueError("PAPER_ACCOUNT_ABSOLUTE_H_REQUIRED")
        now = self._clock.monotonic_ns()
        if type(now) is not int or now < 0:
            raise ValueError("PAPER_ACCOUNT_NATIVE_CLOCK_REQUIRED")
        if now >= deadline_ns:
            raise TimeoutError("PAPER_ACCOUNT_DEADLINE_EXPIRED")
        return (deadline_ns - now) / _NS_PER_S

    async def _wait(
        self, subscription: PaperAccountSubscription, *, after: int, deadline_ns: int
    ) -> int:
        self._same_loop()
        if type(after) is not int or not 0 <= after <= _MAX_GENERATION:
            raise ValueError("PAPER_ACCOUNT_LOCAL_TOKEN_REQUIRED")
        self.raise_if_failed()
        seconds = self._seconds(deadline_ns)
        future: asyncio.Future[None] = self._loop.create_future()
        try:
            with self._lock:
                current = self._status(subscription, after)
                if subscription._waiting is not None:
                    raise RuntimeError("PAPER_ACCOUNT_WAIT_ALREADY_ACTIVE")
                if current == after:
                    subscription._waiting, subscription._wait_after = future, after
            if current != after:
                self._seconds(deadline_ns)
                return current
            try:
                async with asyncio.timeout(seconds):
                    await future
            except TimeoutError:
                self.raise_if_failed()
                raise
            self.raise_if_failed()
            self._seconds(deadline_ns)
            with self._lock:
                return self._status(subscription, after)
        finally:
            with self._lock:
                if subscription._waiting is future:
                    subscription._waiting = None
            if not future.done():
                future.cancel()

    def _closed_waiters(self) -> list[asyncio.Future[None]]:
        waiters = []
        for state in self._scopes.values():
            for subscription in state.subscriptions:
                subscription._closed = True
                if subscription._waiting is not None:
                    waiters.append(subscription._waiting)
            state.subscriptions.clear()
        self._scopes.clear()
        self._subscribers = 0
        return waiters

    def _wake(self, waiters: list[asyncio.Future[None]]) -> None:
        for future in waiters:
            if not future.done():
                try:
                    future.set_result(None)
                except BaseException as failure:  # noqa: BLE001 -- No loop fault is silently treated as continuity.
                    self._fail(failure)

    def _dispatch_changes(self) -> None:
        try:
            self._same_loop()
            with self._lock:
                self._change_pending = False
                if self._closed:
                    waiters = self._closed_waiters()
                else:
                    waiters = []
                    for state in self._scopes.values():
                        if state.dirty:
                            state.dirty = False
                            for subscription in state.subscriptions:
                                future = subscription._waiting
                                if (
                                    future is not None
                                    and subscription._wait_after != state.generation
                                ):
                                    waiters.append(future)
            self._wake(waiters)
        except BaseException as failure:  # noqa: BLE001 -- Keep the original callback fault in one bounded port.
            self._fail(failure)

    def _dispatch_close(self) -> None:
        try:
            self._same_loop()
            with self._lock:
                waiters = self._closed_waiters()
            self._wake(waiters)
        except BaseException as failure:  # noqa: BLE001 -- Keep actual cross-thread close debt visible.
            self._fail(failure)

    def _unsubscribe(self, subscription: PaperAccountSubscription) -> None:
        self._same_loop()
        with self._lock:
            subscription._closed = True
            state = subscription._state
            if self._scopes.get(state.scope) is state and subscription in state.subscriptions:
                state.subscriptions.remove(subscription)
                self._subscribers -= 1
                if not state.subscriptions:
                    del self._scopes[state.scope]
            future = subscription._waiting
        if future is not None:
            self._wake([future])
