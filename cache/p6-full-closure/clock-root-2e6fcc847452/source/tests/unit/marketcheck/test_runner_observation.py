"""The observation of a hub as a context manager, and the reads of the check (Phase 3, task T17).

``observe_hub`` is the start-up of ``collect_market_facts`` made reusable for the commands that run
the window themselves (``market watch``, ``book``, ``candles``): start the hub when nobody has, take
over the watch set, wait until it is ready, hand over the observation; leaving stops the hub only if
it was started here and gives the watch set back otherwise, whatever ended the block. The tests run
the real runner over the hub of the hub tests, with virtual time, and prove that nothing is left
behind: no task, no session.
"""

import asyncio
from typing import Final

import pytest

from tests.unit.marketcheck.test_runner import Runtime, drive, push_session, runtime_of
from tests.unit.marketdata.hubrig import HubRig, make_hub
from tests.unit.marketdata.support import run_async
from trader.sys.marketcheck.facts import RestRead
from trader.sys.marketcheck.runner import (
    CheckPlan,
    CrossCheckReads,
    HubObservation,
    Observation,
    observe_hub,
    read_cross_check,
    unread_cross_check,
)
from trader_domain.market_ports import MarketRestError, MarketRestFault

THROTTLE: Final = MarketRestError(MarketRestFault.THROTTLED, "too many requests", http_status=429)


async def settle(rig: HubRig, seconds: int = 3) -> None:
    for _ in range(seconds):
        await push_session(rig)
        await rig.hold(1)


def nothing_left(rig: HubRig) -> bool:
    return not rig.hub.running and rig.hub.live_tasks == 0 and rig.transport.live_sessions == ()


async def enter(rig: HubRig, runtime: Runtime, plan: CheckPlan) -> Observation:
    """Enter the observation while virtual time moves; the observation is returned (not left)."""
    manager = observe_hub(runtime, plan)
    task = asyncio.ensure_future(manager.__aenter__())
    return await drive(rig, task)


# --- observe_hub ----------------------------------------------------------------------------------


def test_the_observation_starts_the_hub_applies_the_watch_set_and_stops_it_on_leaving() -> None:
    rig = make_hub()
    runtime = runtime_of(rig)

    async def main() -> None:
        manager = observe_hub(runtime, CheckPlan(symbols=("BTCUSDT",)))
        assert isinstance(manager, HubObservation)
        task = asyncio.ensure_future(manager.__aenter__())
        observation = await drive(rig, task)
        assert isinstance(observation, Observation)
        assert rig.hub.running
        assert observation.watch.watched == ("BTCUSDT",)
        assert observation.watch.requested == ("BTCUSDT",)
        assert observation.runtime is runtime
        assert observation.started_mono_ns <= rig.clock.monotonic_ns()
        # BTCUSDT is USD-M: the two fstream links exist, the COIN-M ones do not
        assert set(observation.before) == {"fstream/public", "fstream/market"}
        await manager.__aexit__(None, None, None)
        assert nothing_left(rig)

    run_async(main())


def test_the_default_watch_set_is_left_to_the_hub_when_the_plan_names_nothing() -> None:
    rig = make_hub()
    runtime = runtime_of(rig)

    async def main() -> None:
        observation = await enter(rig, runtime, CheckPlan())
        assert observation.watch.requested == ()
        assert observation.watch.watched == rig.hub.watched
        assert len(observation.watch.watched) == 6  # the reference set of the small universe
        await rig.hub.stop()

    run_async(main())


def test_a_hub_that_was_running_is_not_stopped_and_gets_its_watch_set_back() -> None:
    rig = make_hub(settings_overrides={"book_watch_symbols": ("ETHUSDT",)})
    runtime = runtime_of(rig)

    async def main() -> None:
        await rig.boot(12)
        before = rig.hub.watched
        manager = observe_hub(runtime, CheckPlan(symbols=("BTCUSDT",)))
        observation = await manager.__aenter__()
        assert observation.watch.watched == ("BTCUSDT",)
        await manager.__aexit__(None, None, None)
        assert rig.hub.running  # somebody else owns it
        assert rig.hub.watched == before
        await rig.hub.stop()
        assert nothing_left(rig)

    run_async(main())


def test_an_error_inside_the_block_still_stops_a_hub_that_was_started_here() -> None:
    rig = make_hub()
    runtime = runtime_of(rig)

    class BoomError(Exception):
        pass

    async def main() -> None:
        manager = observe_hub(runtime, CheckPlan(symbols=("BTCUSDT",)))
        await drive(rig, asyncio.ensure_future(manager.__aenter__()))
        await manager.__aexit__(BoomError, BoomError(), None)
        assert nothing_left(rig)

    run_async(main())


def test_a_cancellation_while_the_hub_is_starting_stops_it_and_ends_the_entry() -> None:
    rig = make_hub()
    runtime = runtime_of(rig)

    async def main() -> None:
        manager = observe_hub(runtime, CheckPlan(symbols=("BTCUSDT",)))
        task = asyncio.ensure_future(manager.__aenter__())
        await rig.driver.advance(1_000_000_000)  # the hub is up, the wait for readiness is on
        assert rig.hub.running
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await drive(rig, task)
        assert nothing_left(rig)

    run_async(main())


def test_a_cancelled_block_stops_the_hub_when_it_is_left() -> None:
    rig = make_hub()
    runtime = runtime_of(rig)

    async def main() -> None:
        observation_cm = observe_hub(runtime, CheckPlan(symbols=("BTCUSDT",)))
        await drive(rig, asyncio.ensure_future(observation_cm.__aenter__()))

        async def body() -> None:
            await asyncio.sleep(3_600)

        inner = asyncio.ensure_future(body())
        await asyncio.sleep(0)
        inner.cancel()
        with pytest.raises(asyncio.CancelledError):
            await inner
        await observation_cm.__aexit__(asyncio.CancelledError, asyncio.CancelledError(), None)
        assert nothing_left(rig)

    run_async(main())


def test_the_facts_of_an_observation_cover_the_window_since_it_began() -> None:
    rig = make_hub()
    runtime = runtime_of(rig)

    async def main() -> None:
        manager = observe_hub(runtime, CheckPlan(symbols=("BTCUSDT",)))
        observation = await drive(rig, asyncio.ensure_future(manager.__aenter__()))
        await settle(rig, 10)
        facts = observation.facts(unread_cross_check("not read here"))
        assert 9 <= facts.observed_s <= 12
        assert facts.watch.watched == ("BTCUSDT",)
        assert facts.exchange_ms is None
        assert facts.usdm_book.failure == "not read here"
        assert all(item.window_frames <= item.frames for item in facts.connections)
        assert any(item.window_frames > 0 for item in facts.connections)
        await manager.__aexit__(None, None, None)

    run_async(main())


# --- the reads of the check -----------------------------------------------------------------------


def test_the_reads_of_the_check_are_the_time_and_the_book_tickers_of_both_hosts() -> None:
    rig = make_hub()
    runtime = runtime_of(rig)

    async def main() -> CrossCheckReads:
        return await drive(rig, asyncio.ensure_future(read_cross_check(runtime)))

    reads = run_async(main())
    assert runtime.spy.calls == ["time", "book_tickers", "book_tickers"]
    assert reads.server_time.value is not None
    assert reads.usdm_book.value is not None
    assert reads.coinm_book.value is not None
    assert reads.usdm_book.value.venue.value == "USD_M"
    assert reads.coinm_book.value.venue.value == "COIN_M"


def test_after_a_429_the_remaining_reads_are_not_sent_and_say_so() -> None:
    rig = make_hub()
    runtime = runtime_of(rig)
    runtime.spy.errors["time"] = [THROTTLE]

    async def main() -> CrossCheckReads:
        return await drive(rig, asyncio.ensure_future(read_cross_check(runtime)))

    reads = run_async(main())
    assert runtime.spy.calls == ["time"]
    assert reads.server_time.value is None
    assert reads.server_time.failure.startswith("THROTTLED")
    assert reads.server_time.attempted
    assert (reads.usdm_book.attempted, reads.coinm_book.attempted) == (False, False)


def test_reads_that_were_not_made_are_failures_with_the_sentence_and_not_a_limit() -> None:
    reads = unread_cross_check("not read: this command judges no listing")
    for read in (reads.server_time, reads.usdm_book, reads.coinm_book):
        assert isinstance(read, RestRead)
        assert read.value is None
        assert read.failure == "not read: this command judges no listing"
        assert read.attempted  # False would mean "not sent because the exchange limited us"
