"""Real finite wait tasks preserve errors and retire before the same service continues."""

import asyncio
from collections.abc import Awaitable

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader.sys.service.brain import BrainService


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
