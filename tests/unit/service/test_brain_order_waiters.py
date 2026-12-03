"""Real finite wait tasks preserve errors and retire before the same service continues."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Literal

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service.test_brain_daily_snapshots import service_world
from trader.marketdata.events import EventBroker, MarketEvent, MarketEventKind
from trader.marketdata.feeds import FeedClosedError, FeedPolicy
from trader.sys.service.brain import BrainService

if TYPE_CHECKING:
    from collections.abc import Awaitable
    from pathlib import Path


def _run(operation: Awaitable[None]) -> None:
    async def bounded() -> None:
        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
            await operation

    asyncio.run(bounded())


def test_completed_market_error_keeps_identity_after_the_other_waiter_retires() -> None:
    async def run() -> None:
        error = OSError("synthetic market receive failed")
        entered, retired = asyncio.Event(), asyncio.Event()

        async def market() -> object:
            raise error

        async def orders() -> object:
            entered.set()
            try:
                return await asyncio.Event().wait()
            finally:
                retired.set()

        first, second = asyncio.create_task(market()), asyncio.create_task(orders())
        await entered.wait()
        with pytest.raises(OSError, match="synthetic market receive failed") as caught:
            await BrainService._retire_market_waiters((first, second))
        assert caught.value is error
        assert first.done()
        assert second.done()
        assert retired.is_set()

    _run(run())


def test_only_the_service_own_cancellation_is_expected() -> None:
    async def run() -> None:
        first = asyncio.create_task(asyncio.Event().wait())
        second = asyncio.create_task(asyncio.Event().wait())
        await BrainService._retire_market_waiters((first, second))
        assert first.cancelled()
        assert second.cancelled()

    _run(run())


def test_preexisting_unexpected_waiter_cancellation_is_visible() -> None:
    async def run() -> None:
        first = asyncio.create_task(asyncio.Event().wait())
        second = asyncio.create_task(asyncio.Event().wait())
        first.cancel("external-cancellation")
        with pytest.raises(asyncio.CancelledError, match="external-cancellation"):
            await BrainService._retire_market_waiters((first, second))
        assert first.done()
        assert second.done()

    _run(run())


@pytest.mark.parametrize("arrival", ["event", "closed"])
def test_market_completion_during_order_wake_is_harvested_before_readiness(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, arrival: Literal["event", "closed"]
) -> None:
    async def run() -> None:
        broker = EventBroker()
        events = broker.subscribe(
            (MarketEventKind.INVALIDATED,), None, 1, FeedPolicy.NEVER_DROP_MARK_INCOMPLETE
        )
        event = MarketEvent(
            kind=MarketEventKind.INVALIDATED, as_of_mono_ns=1, detail="external unit event"
        )
        original = BrainService._finish_market_waiters
        waiters: list[asyncio.Task[object]] = []
        async with service_world(tmp_path) as given:

            async def release_before_retirement(
                owner: BrainService,
                tasks: tuple[asyncio.Task[object], ...],
                primary: BaseException | None = None,
            ) -> None:
                assert owner is given.service
                market, orders = tasks
                assert orders.done()
                assert orders.result() is True
                assert not market.done()
                assert events.pending == 0
                if arrival == "event":
                    assert broker.publish(event) == 1
                else:
                    events.close()
                # The real subscription task consumes/raises before the original
                # retirement helper harvests it. No done Future is substituted.
                await asyncio.wait((market,))
                waiters.extend(tasks)
                await original(owner, tasks, primary)

            monkeypatch.setattr(BrainService, "_finish_market_waiters", release_before_retirement)
            given.service.begin_close_orders()
            try:
                if arrival == "event":
                    assert await given.service._next_market_wake(events)
                    assert waiters[0].result() is event
                    assert events.counters.delivered == 1
                    assert events.pending == 0
                else:
                    with pytest.raises(FeedClosedError, match="the feed is closed") as caught:
                        await given.service._next_market_wake(events)
                    assert waiters[0].exception() is caught.value
                assert len(waiters) == 2
                assert all(task.done() and not task.cancelled() for task in waiters)
            finally:
                events.close()

    _run(run())
