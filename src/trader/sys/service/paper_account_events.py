"""Native PAPER invalidation feed over the original borrowed changes owner.

Rows carry local generations only. Heartbeats carry no financial facts/freshness.
The caller supplies every resource/policy value and the original scoped read port;
this leaf creates no Store, worker, clock, poller, broker or financial operation.
"""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, Self

from trader.sys.service.paper_account_changes import (
    PaperAccountChanges,
    PaperAccountChangesClosedError,
)
from trader_domain.admin_wire import VERB_RULES, AccountUpdate, AdminVerb, Confirmation, VerbKind
from trader_domain.clock import NS_PER_S
from trader_domain.portal_paper_events_wire import (
    PaperAccountSubscribeV2,
    paper_change_update,
    paper_heartbeat_update,
)
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Awaitable, Callable
    from types import TracebackType

    from trader.sys.service.paper_account_changes import PaperAccountSubscription
    from trader_domain.clock import Clock
    from trader_domain.venue_models import VenueScope


class PaperAccountEventsUnavailableError(RuntimeError):
    """The original service lifetime is no longer current; never an empty account."""


class PaperAccountEventsUnknownScopeError(ValueError):
    """The requested native PAPER scope is absent from the original admitted set."""


class PaperAccountEventStream:
    """One subscribed scope, one pending next and its retained retirement future."""

    def __init__(
        self,
        owner: PaperAccountEvents,
        request: PaperAccountSubscribeV2,
        watch: PaperAccountSubscription,
        deadline_ns: int,
    ) -> None:
        self._owner, self._request, self._watch = owner, request, watch
        self._admission_deadline = deadline_ns
        self._generation = watch.initial_generation
        self._sequence = 0
        self._pending = self._closed = self._watch_closed = False
        self._retired: asyncio.Future[None] = owner._loop.create_future()  # noqa: SLF001 -- This stream is retained by its one exact event owner.

    def _current(self, deadline_ns: int | None = None) -> None:
        self._owner._current(deadline_ns)  # noqa: SLF001 -- Same original owner/lifetime and immutable caller horizon.
        # Reuse the original manager's current subscription checks, never copy them.
        changes = self._owner._changes  # noqa: SLF001 -- The event owner borrows exactly this manager.
        with changes._lock:  # noqa: SLF001 -- Original brief RAM lock; no await, callback or I/O occurs inside.
            changes._status(self._watch, self._generation)  # noqa: SLF001 -- Original closed/failure/scope/token checks under their original lock.
        if self._closed:
            raise PaperAccountChangesClosedError("PAPER_ACCOUNT_EVENT_STREAM_CLOSED")

    def _settled(self) -> None:
        if self._closed and self._watch_closed and not self._pending:
            if not self._retired.done():
                self._retired.set_result(None)
            self._owner._streams.discard(self)  # noqa: SLF001 -- Retain the original owner references until this exact stream retires.
            self._owner._settled()  # noqa: SLF001 -- Same actual owner's bounded shutdown future.

    def close(self) -> None:
        """Wake a pending wait; retain this stream until its finally has run."""
        self._owner._same_loop()  # noqa: SLF001 -- Subscription operations belong to this exact owner loop.
        self._closed = True
        if not self._watch_closed:
            self._watch.close()
            self._watch_closed = True
        self._settled()

    async def aclose(self) -> None:
        self.close()
        # Caller cancellation never cancels the actual retirement future.
        await asyncio.shield(self._retired)

    async def __aenter__(self) -> Self:
        self._current(self._admission_deadline)
        return self

    async def __aexit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        await self.aclose()

    async def next(self) -> AccountUpdate:
        """ACK first, then a changed generation or an actual empty-row timeout heartbeat."""
        self._owner._same_loop()  # noqa: SLF001 -- One original notification loop, no worker/secondary scheduler.
        if self._pending:
            raise RuntimeError("PAPER_ACCOUNT_EVENT_NEXT_ALREADY_ACTIVE")
        self._pending = True
        try:
            if self._sequence == 0:
                self._current(self._admission_deadline)
                update = paper_change_update(
                    self._request,
                    seq=0,
                    as_of_utc_ns=self._owner._clock.now_utc_ns(),  # noqa: SLF001 -- Original borrowed Clock, never an exchange/account timestamp.
                    generation=self._generation,
                )
                self._current(self._admission_deadline)
            else:
                self._current()
                deadline = self._owner._now() + self._owner._heartbeat_ns  # noqa: SLF001 -- Exact caller-supplied heartbeat allocation on the same original Clock.
                try:
                    generation = await self._watch.wait(
                        after=self._generation, deadline_ns=deadline
                    )
                except TimeoutError:
                    # Timeout is expected here; do not turn its elapsed H into fresh money.
                    self._current()
                    update = paper_heartbeat_update(
                        self._request,
                        seq=self._sequence,
                        as_of_utc_ns=self._owner._clock.now_utc_ns(),  # noqa: SLF001 -- Original process observation only.
                    )
                    self._current()
                else:
                    self._current(deadline)
                    update = paper_change_update(
                        self._request,
                        seq=self._sequence,
                        as_of_utc_ns=self._owner._clock.now_utc_ns(),  # noqa: SLF001 -- Raw original UTC; no financial timestamp/order inference.
                        generation=generation,
                    )
                    self._current(deadline)
                    # No await between accepting this token and returning its metadata.
                    self._generation = generation
        except asyncio.CancelledError:
            # Original watch.wait leaves its token unconsumed; caller may resume this stream.
            raise
        except BaseException as primary:
            try:
                self.close()
            except BaseException as cleanup:  # noqa: BLE001 -- Keep cancellation/primary and every actual cleanup failure visible.
                raise BaseExceptionGroup(
                    "PAPER account event and retirement failed", [primary, cleanup]
                ) from None
            raise
        else:
            self._sequence += 1
            return update
        finally:
            self._pending = False
            self._settled()


class PaperAccountEvents:
    """Borrow same-owner notifications and scope admission with explicit native inputs."""

    def __init__(
        self,
        changes: PaperAccountChanges,
        clock: Clock,
        *,
        current: Callable[[], bool],
        admitted_scopes: Callable[[int], Awaitable[tuple[VenueScope, ...]]],
        request_wait_ns: int,
        heartbeat_ns: int,
        max_scopes: int,
    ) -> None:
        if changes._clock is not clock:  # noqa: SLF001 -- Original manager and feed MUST share the exact Clock reference.
            raise ValueError("PAPER_ACCOUNT_EVENT_ORIGINAL_OWNER_REQUIRED")
        if any(
            type(value) is not int or value <= 0
            for value in (request_wait_ns, heartbeat_ns, max_scopes)
        ):
            raise ValueError("PAPER_ACCOUNT_EVENT_POSITIVE_INPUTS_REQUIRED")
        self._changes, self._clock = changes, clock
        self._loop = changes._loop  # noqa: SLF001 -- Borrow only the manager's original owner loop; create none.
        self._is_current, self._admitted_scopes = current, admitted_scopes
        self._request_wait_ns, self._heartbeat_ns, self._max_scopes = (
            request_wait_ns,
            heartbeat_ns,
            max_scopes,
        )
        self._closed = False
        self._admissions = 0
        self._streams: set[PaperAccountEventStream] = set()
        self._retired: asyncio.Future[None] = self._loop.create_future()

    def _same_loop(self) -> None:
        if asyncio.get_running_loop() is not self._loop:
            raise RuntimeError("PAPER_ACCOUNT_EVENT_OWNER_LOOP_REQUIRED")

    def _now(self) -> int:
        now = self._clock.monotonic_ns()
        if type(now) is not int or now < 0:
            raise ValueError("PAPER_ACCOUNT_EVENT_NATIVE_CLOCK_REQUIRED")
        return now

    def _current(self, deadline_ns: int | None = None) -> None:
        self._same_loop()
        if self._closed or self._is_current() is not True:
            raise PaperAccountEventsUnavailableError("PAPER_ACCOUNT_EVENT_OWNER_UNAVAILABLE")
        self._changes.raise_if_failed()
        if deadline_ns is not None:
            if type(deadline_ns) is not int or deadline_ns <= 0:
                raise ValueError("PAPER_ACCOUNT_EVENT_ABSOLUTE_H_REQUIRED")
            if self._now() >= deadline_ns:
                raise TimeoutError("PAPER_ACCOUNT_EVENT_DEADLINE_EXPIRED")

    def _settled(self) -> None:
        if self._closed and not self._admissions and not self._streams and not self._retired.done():
            self._retired.set_result(None)

    def close(self) -> None:
        """Stop new admissions; wake all borrowed watches without closing their manager."""
        self._same_loop()
        self._closed = True
        errors: list[BaseException] = []
        for stream in tuple(self._streams):
            try:
                stream.close()
            except BaseException as error:  # noqa: BLE001 -- Attempt every independent watch retirement even on cancellation.
                errors.append(error)
        self._settled()
        if errors:
            raise BaseExceptionGroup("PAPER account event retirement failed", errors)

    async def aclose(self) -> None:
        self.close()
        await asyncio.shield(self._retired)

    @asynccontextmanager
    async def open(
        self, uid: int, request: PaperAccountSubscribeV2, *, deadline_ns: int
    ) -> AsyncIterator[PaperAccountEventStream]:
        """Original kernel READ admission; subscribe before ACK and caller's fresh read."""
        self._same_loop()
        rule = VERB_RULES[AdminVerb.ACCOUNT_SUBSCRIBE]
        if rule.kind is not VerbKind.READ or rule.confirmation is not Confirmation.NONE:
            raise PaperAccountEventsUnavailableError("PAPER_ACCOUNT_SUBSCRIBE_READ_RULE_REQUIRED")
        if type(uid) is not int or uid not in rule.peers:
            raise PermissionError("PAPER_ACCOUNT_SUBSCRIBE_PEER_REFUSED")
        self._current(deadline_ns)
        horizon = min(deadline_ns, self._now() + self._request_wait_ns)
        self._current(horizon)
        self._admissions += 1
        stream = None
        watch = None
        try:
            seconds = (horizon - self._now()) / NS_PER_S
            if seconds <= 0:
                raise TimeoutError("PAPER_ACCOUNT_EVENT_DEADLINE_EXPIRED")
            async with asyncio.timeout(seconds):
                scopes = await self._admitted_scopes(horizon)
            self._current(horizon)
            if (
                len(scopes) > self._max_scopes
                or any(scope.book is not RiskBook.PAPER for scope in scopes)
                or len(set(scopes)) != len(scopes)
            ):
                raise ValueError("PAPER_ACCOUNT_EVENT_NATIVE_SCOPES_REQUIRED")
            if request.scope not in scopes:
                raise PaperAccountEventsUnknownScopeError("PAPER_ACCOUNT_EVENT_SCOPE_UNAVAILABLE")
            watch = self._changes.subscribe(request.scope)
            stream = PaperAccountEventStream(self, request, watch, horizon)
            self._streams.add(stream)
            self._current(horizon)
            yield stream
        finally:
            try:
                if stream is not None:
                    await stream.aclose()
                elif watch is not None:
                    watch.close()
            finally:
                self._admissions -= 1
                self._settled()
