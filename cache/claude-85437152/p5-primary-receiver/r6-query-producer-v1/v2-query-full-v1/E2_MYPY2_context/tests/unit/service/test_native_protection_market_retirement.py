"""Real asyncio lifetime controls; no financial owner, delivery or ACK is fabricated."""

import asyncio

import pytest

from trader.sys.service.paper_protection import _join_market_retirement


def test_repeated_observer_cancellation_cannot_release_child_cleanup() -> None:
    async def run() -> None:
        started, cleanup, release = asyncio.Event(), asyncio.Event(), asyncio.Event()
        finished: list[str] = []

        async def child() -> None:
            try:
                started.set()
            finally:
                cleanup.set()
                await release.wait()
                finished.append("retired")

        retained = asyncio.create_task(child())
        await started.wait()
        await cleanup.wait()
        observer = asyncio.create_task(_join_market_retirement(retained))
        try:
            for _ in range(3):
                await asyncio.sleep(0.001)
                observer.cancel()
                await asyncio.sleep(0.001)
                assert not observer.done()
                assert not retained.done()
                assert retained.cancelling() == 0
                assert not finished
        finally:
            release.set()
            await observer
            await retained
        assert finished == ["retired"]

    asyncio.run(run())


def test_child_failure_does_not_replace_original_lender_error() -> None:
    async def run() -> None:
        entered, release = asyncio.Event(), asyncio.Event()
        original, child_error = RuntimeError("original"), ValueError("child")

        async def child() -> None:
            entered.set()
            await release.wait()
            raise child_error

        retained = asyncio.create_task(child())
        await entered.wait()

        async def observer() -> None:
            try:
                raise original
            except RuntimeError:
                await _join_market_retirement(retained)
                raise

        waiting = asyncio.create_task(observer())
        await asyncio.sleep(0)
        waiting.cancel()
        await asyncio.sleep(0)
        assert not waiting.done()
        release.set()
        with pytest.raises(RuntimeError) as caught:
            await waiting
        assert caught.value is original
        assert retained.done()
        assert retained.exception() is child_error

    asyncio.run(run())


def test_cancelled_child_must_finish_its_actual_finally() -> None:
    async def run() -> None:
        started, cleanup, release = asyncio.Event(), asyncio.Event(), asyncio.Event()
        finished: list[str] = []

        async def child() -> None:
            try:
                started.set()
                await asyncio.Event().wait()
            finally:
                cleanup.set()
                await release.wait()
                finished.append("retired")

        retained = asyncio.create_task(child())
        await started.wait()
        retained.cancel()
        await cleanup.wait()
        observer = asyncio.create_task(_join_market_retirement(retained))
        try:
            await asyncio.sleep(0)
            assert not observer.done()
            assert not retained.done()
        finally:
            release.set()
            await observer
        assert retained.cancelled()
        assert finished == ["retired"]

    asyncio.run(run())


@pytest.mark.parametrize("fails", [False, True])
def test_already_finished_child_is_observed_without_restart(fails: bool) -> None:
    async def run() -> None:
        calls: list[str] = []
        error = ValueError("retained")

        async def child() -> None:
            calls.append("once")
            if fails:
                raise error

        retained = asyncio.create_task(child())
        await asyncio.gather(retained, return_exceptions=True)
        assert retained.done()
        await _join_market_retirement(retained)
        assert calls == ["once"]
        assert retained.exception() is (error if fails else None)

    asyncio.run(run())
