"""Actual RAM/thread/loop notifications; no Store, financial source or FULL proof."""

from __future__ import annotations

import asyncio
import threading
from contextvars import ContextVar
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader.sys.service.paper_account_changes import (
    PaperAccountChanges,
    PaperAccountChangesCapacityError,
    PaperAccountChangesClosedError,
    PaperAccountChangesFailedError,
)
from trader_domain.clock import NS_PER_MS, ManualClock, SystemClock
from trader_domain.contract_family import ContractVenue
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import VenueScope
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from collections.abc import Callable
    from contextvars import Context

    from trader.sys.service.paper_account_changes import PaperAccountSubscription
    from trader_domain.clock import Clock

_WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1_000
_WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
_SCOPE = VenueScope(book=RiskBook.PAPER, venue_id=VenueId.BINANCE, segment=ContractVenue.USD_M)
_OTHER = VenueScope(book=RiskBook.PAPER, venue_id=VenueId.BINANCE, segment=ContractVenue.COIN_M)
_LIVE = VenueScope(book=RiskBook.LIVE, venue_id=VenueId.BINANCE, segment=ContractVenue.USD_M)


def horizon(clock: Clock) -> int:
    return clock.monotonic_ns() + _WAIT_NS


async def waiting(
    subscription: PaperAccountSubscription, *, after: int, deadline_ns: int, entered: asyncio.Event
) -> int:
    entered.set()
    return await subscription.wait(after=after, deadline_ns=deadline_ns)


def test_subscribe_before_read_observes_cross_thread_change_and_coalesces(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        loop = asyncio.get_running_loop()
        clock = SystemClock()
        owner = PaperAccountChanges(clock, loop=loop, max_scopes=1, max_subscribers=1)
        original_enqueue = loop.call_soon_threadsafe
        changes: list[object] = []
        writer_context: ContextVar[str] = ContextVar("paper-account-writer-test")

        def observed_enqueue(
            callback: Callable[..., object], *args: object, context: Context | None = None
        ) -> asyncio.Handle:
            # The real primitive must be callable without the owner's RAM lock.
            assert owner._lock.acquire(blocking=False)
            owner._lock.release()
            assert context is not None
            assert context.get(writer_context) is None
            changes.append(callback)
            return original_enqueue(callback, *args, context=context)

        monkeypatch.setattr(loop, "call_soon_threadsafe", observed_enqueue)
        with owner.subscribe(_SCOPE) as subscription:
            token = subscription.initial_generation

            def produce() -> None:
                writer_context.set("writer-only-context")
                for _ in range(20):
                    owner.changed(_SCOPE)

            worker = threading.Thread(target=produce)
            worker.start()
            worker.join(_WAIT_S)
            assert not worker.is_alive()
            assert len(changes) == 1
            current = await subscription.wait(after=token, deadline_ns=horizon(clock))
            assert current == token + 20
        owner.close()
        await asyncio.sleep(0)
        assert owner.failure is None

    asyncio.run(scenario())


def test_waiter_wakes_from_real_thread_and_only_its_original_scope() -> None:
    async def scenario() -> None:
        clock = SystemClock()
        owner = PaperAccountChanges(
            clock, loop=asyncio.get_running_loop(), max_scopes=2, max_subscribers=2
        )
        with owner.subscribe(_SCOPE) as current, owner.subscribe(_OTHER) as other:
            entered = asyncio.Event()
            task = asyncio.create_task(
                waiting(
                    current,
                    after=current.initial_generation,
                    deadline_ns=horizon(clock),
                    entered=entered,
                )
            )
            await asyncio.wait_for(entered.wait(), _WAIT_S)
            owner.changed(_OTHER)
            await asyncio.sleep(0)
            assert not task.done()
            worker = threading.Thread(target=owner.changed, args=(_SCOPE,))
            worker.start()
            worker.join(_WAIT_S)
            assert not worker.is_alive()
            assert await task == 1
            assert await other.wait(after=other.initial_generation, deadline_ns=horizon(clock)) == 1
        owner.close()
        await asyncio.sleep(0)

    asyncio.run(scenario())


def test_cancel_and_concurrent_wait_cleanup_keep_the_change_unconsumed() -> None:
    async def scenario() -> None:
        clock = SystemClock()
        owner = PaperAccountChanges(
            clock, loop=asyncio.get_running_loop(), max_scopes=1, max_subscribers=1
        )
        with owner.subscribe(_SCOPE) as subscription:
            entered = asyncio.Event()
            task = asyncio.create_task(
                waiting(subscription, after=0, deadline_ns=horizon(clock), entered=entered)
            )
            await asyncio.wait_for(entered.wait(), _WAIT_S)
            with pytest.raises(RuntimeError, match="WAIT_ALREADY_ACTIVE"):
                await subscription.wait(after=0, deadline_ns=horizon(clock))
            assert not task.done()
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            owner.changed(_SCOPE)
            assert await subscription.wait(after=0, deadline_ns=horizon(clock)) == 1
        owner.close()
        await asyncio.sleep(0)

    asyncio.run(scenario())


def test_original_absolute_h_is_rechecked_after_wake_without_consuming_token() -> None:
    async def scenario() -> None:
        loop = asyncio.get_running_loop()
        clock = ManualClock(1)
        owner = PaperAccountChanges(clock, loop=loop, max_scopes=1, max_subscribers=1)
        with owner.subscribe(_SCOPE) as subscription:
            cutoff = horizon(clock)
            entered = asyncio.Event()
            task = asyncio.create_task(
                waiting(subscription, after=0, deadline_ns=cutoff, entered=entered)
            )
            await asyncio.wait_for(entered.wait(), _WAIT_S)
            worker = threading.Thread(target=owner.changed, args=(_SCOPE,))
            worker.start()
            worker.join(_WAIT_S)
            assert not worker.is_alive()
            loop.call_soon(clock.advance_ns, cutoff - clock.monotonic_ns())
            with pytest.raises(TimeoutError):
                await task
            assert await subscription.wait(after=0, deadline_ns=horizon(clock)) == 1
            with pytest.raises(TimeoutError):
                await subscription.wait(after=1, deadline_ns=clock.monotonic_ns())
        owner.close()
        await asyncio.sleep(0)

    asyncio.run(scenario())


def test_cross_thread_close_wakes_existing_and_refuses_new_subscribers() -> None:
    async def scenario() -> None:
        clock = SystemClock()
        owner = PaperAccountChanges(
            clock, loop=asyncio.get_running_loop(), max_scopes=1, max_subscribers=1
        )
        with owner.subscribe(_SCOPE) as subscription:
            entered = asyncio.Event()
            task = asyncio.create_task(
                waiting(subscription, after=0, deadline_ns=horizon(clock), entered=entered)
            )
            await asyncio.wait_for(entered.wait(), _WAIT_S)
            worker = threading.Thread(target=owner.close)
            worker.start()
            worker.join(_WAIT_S)
            assert not worker.is_alive()
            with pytest.raises(PaperAccountChangesClosedError):
                await task
            with pytest.raises(PaperAccountChangesClosedError):
                owner.subscribe(_SCOPE)
        owner.close()
        assert owner.failure is None

    asyncio.run(scenario())


def test_explicit_bounds_and_only_active_scopes_are_retained() -> None:
    async def scenario() -> None:
        clock = SystemClock()
        owner = PaperAccountChanges(
            clock, loop=asyncio.get_running_loop(), max_scopes=1, max_subscribers=2
        )
        for _ in range(20):
            owner.changed(_OTHER)  # No subscriber: the next initial read covers it.
        with owner.subscribe(_SCOPE) as first:
            assert first.initial_generation == 0
            with pytest.raises(PaperAccountChangesCapacityError, match="SCOPE_LIMIT"):
                owner.subscribe(_OTHER)
            with (
                owner.subscribe(_SCOPE),
                pytest.raises(PaperAccountChangesCapacityError, match="SUBSCRIBER_LIMIT"),
            ):
                owner.subscribe(_SCOPE)
        with owner.subscribe(_OTHER) as fresh:
            assert fresh.initial_generation == 0
        owner.close()
        await asyncio.sleep(0)

    asyncio.run(scenario())


@pytest.mark.parametrize(
    ("max_scopes", "max_subscribers"), [(0, 1), (1, 0), (True, 1), (1, False), (-1, 1)]
)
def test_allocation_has_no_operating_default_and_requires_native_positive_values(
    max_scopes: int, max_subscribers: int
) -> None:
    async def scenario() -> None:
        with pytest.raises(ValueError, match="POSITIVE_RAM_LIMITS"):
            PaperAccountChanges(
                SystemClock(),
                loop=asyncio.get_running_loop(),
                max_scopes=max_scopes,
                max_subscribers=max_subscribers,
            )

    asyncio.run(scenario())


def test_enqueue_fault_does_not_escape_full_sink_and_keeps_original_cause(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        loop = asyncio.get_running_loop()
        clock = SystemClock()
        owner = PaperAccountChanges(clock, loop=loop, max_scopes=1, max_subscribers=1)
        failure = OSError("controlled loop enqueue failure")
        escaped: list[BaseException] = []
        original = loop.call_soon_threadsafe
        with owner.subscribe(_SCOPE) as subscription:
            entered = asyncio.Event()
            task = asyncio.create_task(
                waiting(subscription, after=0, deadline_ns=horizon(clock), entered=entered)
            )
            await asyncio.wait_for(entered.wait(), _WAIT_S)

            def failed_enqueue(
                _callback: object, *_args: object, **_kwargs: object
            ) -> asyncio.Handle:
                raise failure

            def producer() -> None:
                try:
                    owner.changed(_SCOPE)
                except BaseException as error:  # noqa: BLE001 -- A producer's already-saved result must not be replaced.
                    escaped.append(error)

            monkeypatch.setattr(loop, "call_soon_threadsafe", failed_enqueue)
            worker = threading.Thread(target=producer)
            worker.start()
            worker.join(_WAIT_S)
            assert not worker.is_alive()
            monkeypatch.setattr(loop, "call_soon_threadsafe", original)
            assert not escaped
            assert owner.failure is failure
            with pytest.raises(PaperAccountChangesFailedError) as observed:
                owner.raise_if_failed()
            assert observed.value.__cause__ is failure
            owner.close()  # Explicit lifecycle cleanup, never a changed/financial retry.
            with pytest.raises(PaperAccountChangesFailedError) as waiting_failure:
                await task
            assert waiting_failure.value.__cause__ is failure

    asyncio.run(scenario())


def test_closed_actual_loop_close_fault_is_retained_from_a_real_thread() -> None:
    async def construct() -> PaperAccountChanges:
        return PaperAccountChanges(
            SystemClock(), loop=asyncio.get_running_loop(), max_scopes=1, max_subscribers=1
        )

    owner = asyncio.run(construct())
    worker = threading.Thread(target=owner.close)
    worker.start()
    worker.join(_WAIT_S)
    assert not worker.is_alive()
    cause = owner.failure
    assert isinstance(cause, RuntimeError)
    with pytest.raises(PaperAccountChangesFailedError) as observed:
        owner.raise_if_failed()
    assert observed.value.__cause__ is cause


def test_scope_is_original_paper_and_owner_loop_is_captured() -> None:
    loop = asyncio.new_event_loop()
    owner = PaperAccountChanges(SystemClock(), loop=loop, max_scopes=1, max_subscribers=1)

    async def foreign_loop() -> None:
        with pytest.raises(RuntimeError, match="OWNER_LOOP"):
            owner.subscribe(_SCOPE)

    try:
        asyncio.run(foreign_loop())
    finally:
        owner.close()
        loop.run_until_complete(asyncio.sleep(0))
        loop.close()

    async def scopes() -> None:
        current = PaperAccountChanges(
            SystemClock(), loop=asyncio.get_running_loop(), max_scopes=1, max_subscribers=1
        )
        with pytest.raises(ValueError, match="ORIGINAL_PAPER_SCOPE"):
            current.subscribe(_LIVE)
        current.changed(_LIVE)
        assert isinstance(current.failure, ValueError)
        current.close()
        await asyncio.sleep(0)

    asyncio.run(scopes())
