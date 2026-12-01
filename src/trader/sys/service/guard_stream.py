"""Original SafeBox facts observed through the service's existing stream owner."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from trader.adapters.base.sbox_verbs import (
    LinkFailureError,
    SboxGateReader,
    StreamHub,
    StreamItem,
    StreamItemKind,
    VerbRefusedError,
)
from trader.sys.service.gate_timeouts import GateTimeoutRefusedError, GateTimeouts
from trader_domain.risk_ports import GuardUnavailable

if TYPE_CHECKING:
    from trader.adapters.base.sbox_verbs import HubSubscription
    from trader_domain.guard_wire import CeilingView, GuardFacts


def _observe_completion(task: asyncio.Task[None]) -> None:
    if not task.cancelled():
        task.exception()


class NativeGuardFacts:
    """Read only complete original publications; a queued gap revokes immediately."""

    def __init__(
        self,
        hub: StreamHub,
        *,
        reader: SboxGateReader | None = None,
        timeouts: GateTimeouts | None = None,
    ) -> None:
        if type(hub) is not StreamHub:
            raise TypeError("the original native stream owner is required")
        if (reader is None) != (timeouts is None) or (
            reader is not None
            and (
                type(reader) is not SboxGateReader
                or type(timeouts) is not GateTimeouts
                or reader._clock is not hub._clock  # noqa: SLF001 -- One clock owns both actual channels.
                or timeouts.clock is not hub._clock  # noqa: SLF001
            )
        ):
            raise TypeError("the original ceiling reader and clock are required")
        self._hub = hub
        self._reader = reader
        self._timeouts = timeouts
        self._ceilings: CeilingView | None = None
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

    def facts_with_receipt(self) -> tuple[GuardFacts, int]:
        """The same current frame and its Core monotonic receive time, not its source age."""
        subscription = self._subscription
        if subscription is None:
            raise GuardUnavailable("guard facts unavailable")
        with self._hub._guard_publication_lock, subscription._revision_guard:  # noqa: SLF001
            facts = self.facts()
            item = self._hub._guard_latest_item  # noqa: SLF001 -- Same locked publication.
            if item is None or type(item.received_mono_ns) is not int:
                raise GuardUnavailable("guard frame receipt unavailable")
            return facts, item.received_mono_ns

    def ceilings(self) -> CeilingView:
        subscription = self._subscription
        if subscription is None:
            raise GuardUnavailable("guard ceilings unavailable")
        with self._hub._guard_publication_lock, subscription._revision_guard:  # noqa: SLF001
            latest = self._hub._guard_latest  # noqa: SLF001 -- The same validated facts.
            view = self._ceilings
            if (
                self._closed
                or self._hub.closed
                or self._hub._task is None  # noqa: SLF001
                or self._hub._task.done()  # noqa: SLF001
                or self._task is None
                or self._task.done()
                or subscription.closed
                or latest is None
                or view is None
                or subscription._guard_latest is not self._hub._guard_latest_item  # noqa: SLF001
                or latest.ceiling_set_sha256 != view.sha256
            ):
                raise GuardUnavailable("guard ceilings unavailable")
            return view

    async def _consume(self) -> None:
        subscription = self._subscription
        if subscription is None:
            raise GuardUnavailable("guard stream not started")
        while True:
            item = await subscription.get()  # Drain the existing subscription, no second queue.
            if not isinstance(item, StreamItem) or item.kind is not StreamItemKind.FRAME:
                continue
            reader, timeouts = self._reader, self._timeouts
            if reader is None or timeouts is None:
                continue
            with self._hub._guard_publication_lock, subscription._revision_guard:  # noqa: SLF001
                latest = self._hub._guard_latest  # noqa: SLF001
                if (
                    latest is None
                    or subscription._guard_latest is not self._hub._guard_latest_item  # noqa: SLF001
                    or (
                        self._ceilings is not None
                        and self._ceilings.sha256 == latest.ceiling_set_sha256
                    )
                ):
                    continue
                expected = latest.ceiling_set_sha256
            try:
                view = await reader.ceiling_view(deadline_ns=timeouts.read_deadline_ns())
            except (LinkFailureError, VerbRefusedError, GateTimeoutRefusedError, TimeoutError):
                continue  # The original unavailable input stays UNKNOWN until a real later frame.
            with self._hub._guard_publication_lock, subscription._revision_guard:  # noqa: SLF001
                latest = self._hub._guard_latest  # noqa: SLF001
                if (
                    not self._closed
                    and not subscription.closed
                    and latest is not None
                    and subscription._guard_latest is self._hub._guard_latest_item  # noqa: SLF001
                    and latest.ceiling_set_sha256 == expected == view.sha256
                ):
                    self._ceilings = view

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
