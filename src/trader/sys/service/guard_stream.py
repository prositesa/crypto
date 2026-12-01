"""Original SafeBox facts observed through the service's existing stream owner."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from trader.adapters.base.sbox_verbs import StreamHub
from trader_domain.risk_ports import GuardUnavailable

if TYPE_CHECKING:
    from trader.adapters.base.sbox_verbs import HubSubscription
    from trader_domain.guard_wire import GuardFacts


def _observe_completion(task: asyncio.Task[None]) -> None:
    if not task.cancelled():
        task.exception()


class NativeGuardFacts:
    """Read only complete original publications; a queued gap revokes immediately."""

    def __init__(self, hub: StreamHub) -> None:
        if type(hub) is not StreamHub:
            raise TypeError("the original native stream owner is required")
        self._hub = hub
        self._subscription: HubSubscription | None = None
        self._task: asyncio.Task[None] | None = None
        self._closed = False

    def start(self) -> None:
        if self._closed or self._task is not None:
            raise GuardUnavailable("guard stream lifetime changed")
        self._subscription = self._hub.subscribe_guard()
        self._task = asyncio.create_task(self._consume())
        self._task.add_done_callback(_observe_completion)
        self._hub.start()

    def facts(self) -> GuardFacts:
        subscription = self._subscription
        if subscription is None:
            raise GuardUnavailable("guard facts unavailable")
        # The hub publishes the validated full snapshot and each queue admission atomically.
        with self._hub._guard_publication_lock, subscription._revision_guard:  # noqa: SLF001
            facts = self._hub._guard_latest  # noqa: SLF001 -- Actual validated publication.
            if (
                self._closed
                or self._hub.closed
                or self._hub._task is None  # noqa: SLF001 -- This is the same actual stream owner.
                or self._hub._task.done()  # noqa: SLF001
                or self._task is None
                or self._task.done()
                or subscription.closed
                or facts is None
                or subscription._guard_latest is not self._hub._guard_latest_item  # noqa: SLF001
            ):
                raise GuardUnavailable("guard facts unavailable")
            return facts

    async def _consume(self) -> None:
        subscription = self._subscription
        if subscription is None:
            raise GuardUnavailable("guard stream not started")
        while True:
            await subscription.get()  # Drain the existing bounded subscription, no second queue.

    async def close(self) -> None:
        self._closed = True
        subscription = self._subscription
        if subscription is not None:
            subscription.close()
        failure: BaseException | None = None
        if self._task is not None:
            self._task.cancel()
            result = (await asyncio.gather(self._task, return_exceptions=True))[0]
            if isinstance(result, BaseException) and not isinstance(result, asyncio.CancelledError):
                failure = result
        if failure is not None:
            raise failure

    @property
    def release_ready(self) -> bool:
        return self._closed and (
            self._task is None
            or (self._task.done() and (self._task.cancelled() or self._task.exception() is None))
        )
