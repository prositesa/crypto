"""The market session (Phase 3, task T13): one task group, an idempotent start and stop, no leak.

The session is the part of the hub that owns the tasks. The user's amendment of 2026-10-10: the hub
is a long-lived component with an idempotent async start and stop that a future application
supervisor owns; ``stop`` cancels every task within a bounded time; a start after a stop works; a
cancelled owner still runs the close path. A job that crashes is counted and restarted after a
pause, never in a spin.
"""

import asyncio
from collections.abc import Awaitable, Callable

import pytest

import trader.marketdata.session as session_module
from tests.unit.marketdata.hubkit import Driver, VirtualWaiter
from tests.unit.marketdata.support import make_clock, run_async
from trader.marketdata.session import RESTART_DELAY_NS, MarketSession, SessionJob
from trader_domain.clock import NS_PER_S, ManualClock

S = NS_PER_S


class Probe:
    """Records what the jobs and the stop hook did, in order."""

    def __init__(self) -> None:
        self.log: list[str] = []
        self.alive: dict[str, bool] = {}
        self.stops: list[asyncio.Event] = []

    async def hook(self) -> None:
        self.log.append(f"stop-hook alive={sorted(name for name, up in self.alive.items() if up)}")

    def job(self, name: str) -> SessionJob:
        async def run(stop: asyncio.Event) -> None:
            self.log.append(f"{name} start")
            self.alive[name] = True
            self.stops.append(stop)
            try:
                await asyncio.Event().wait()
            finally:
                self.alive[name] = False
                self.log.append(f"{name} end")

        return SessionJob(name, run)


def make_session(
    jobs: list[SessionJob], hook: Callable[[], Awaitable[None]]
) -> tuple[MarketSession, ManualClock, Driver]:
    clock = make_clock()
    waiter = VirtualWaiter(clock)
    return MarketSession(jobs, hook, clock, waiter), clock, Driver(clock, waiter)


def test_the_bounds_of_the_session_are_the_planned_numbers() -> None:
    """Review B-15 (T13-73): a stop that gives up after 4 s would report tasks that need up to 30 s
    (three rounds of ten seconds in the supervisor)."""
    assert session_module.STOP_WAIT_S == 40
    assert RESTART_DELAY_NS == 5 * S
    assert session_module.MAINTENANCE_TICK_NS == 1 * S
    assert session_module.RESUBSCRIBE_PAUSE_NS == 5 * S
    assert session_module.RESUBSCRIBE_MIN_INTERVAL_NS == 60 * S


def test_start_runs_every_job_once_and_is_idempotent() -> None:
    probe = Probe()
    session, _, _ = make_session([probe.job("a"), probe.job("b")], probe.hook)

    async def main() -> None:
        before = session.running
        await session.start()
        await session.start()
        await asyncio.sleep(0)
        assert (before, session.running) == (False, True)
        assert probe.log.count("a start") == 1
        assert probe.log.count("b start") == 1
        assert session.live_tasks == 3  # the runner and two jobs
        await session.stop()

    run_async(main())


def test_stop_runs_the_hook_first_then_cancels_the_jobs_and_leaves_nothing() -> None:
    probe = Probe()
    session, _, _ = make_session([probe.job("a"), probe.job("b")], probe.hook)

    async def main() -> None:
        await session.start()
        await asyncio.sleep(0)
        await session.stop()
        assert session.live_tasks == 0
        assert not session.running
        await session.stop()  # a second stop is a no-op

    run_async(main())
    hook_at = probe.log.index("stop-hook alive=['a', 'b']")  # the jobs were still up when it ran
    assert hook_at < probe.log.index("a end")
    assert hook_at < probe.log.index("b end")
    assert probe.log.count("stop-hook alive=['a', 'b']") == 1
    assert session.leaked_tasks == 0


def test_stopping_a_session_that_never_started_does_nothing() -> None:
    probe = Probe()
    session, _, _ = make_session([probe.job("a")], probe.hook)

    async def main() -> None:
        await session.stop()

    run_async(main())
    assert probe.log == []


def test_the_jobs_get_the_stop_event_and_it_is_set_when_the_session_stops() -> None:
    probe = Probe()
    session, _, _ = make_session([probe.job("a")], probe.hook)

    async def main() -> None:
        await session.start()
        await asyncio.sleep(0)
        (event,) = probe.stops
        assert not event.is_set()
        await session.stop()
        assert event.is_set()

    run_async(main())


def test_a_start_after_a_stop_makes_a_new_run() -> None:
    probe = Probe()
    session, _, _ = make_session([probe.job("a")], probe.hook)

    async def main() -> None:
        await session.start()
        await asyncio.sleep(0)
        await session.stop()
        await session.start()
        await asyncio.sleep(0)
        assert session.running
        assert probe.log.count("a start") == 2
        assert probe.stops[0] is not probe.stops[1]
        await session.stop()

    run_async(main())
    assert probe.log.count("a end") == 2
    assert sum(1 for line in probe.log if line.startswith("stop-hook")) == 2


def test_the_context_manager_starts_and_stops() -> None:
    probe = Probe()
    session, _, _ = make_session([probe.job("a")], probe.hook)

    async def main() -> None:
        async with session as entered:
            assert entered is session
            await asyncio.sleep(0)
            assert session.running
        assert session.live_tasks == 0

    run_async(main())


def test_start_and_stop_may_be_called_from_different_tasks() -> None:
    probe = Probe()
    session, _, _ = make_session([probe.job("a"), probe.job("b")], probe.hook)

    async def main() -> None:
        await asyncio.create_task(session.start())
        await asyncio.sleep(0)
        await asyncio.create_task(session.stop())
        assert session.live_tasks == 0

    run_async(main())
    assert session.crashes.count == 0  # the group was entered and left by one task


def test_a_cancelled_runner_still_runs_the_close_path() -> None:
    probe = Probe()
    session, _, _ = make_session([probe.job("a")], probe.hook)

    async def main() -> None:
        await session.start()
        await asyncio.sleep(0)
        runner = session._runner
        assert runner is not None
        runner.cancel()
        await asyncio.gather(runner, return_exceptions=True)
        assert session.live_tasks == 0

    run_async(main())
    assert any(line.startswith("stop-hook") for line in probe.log)
    assert "a end" in probe.log


def test_a_cancelled_owner_leaves_nothing_behind() -> None:
    probe = Probe()
    session, _, _ = make_session([probe.job("a")], probe.hook)

    async def owner() -> None:
        async with session:
            await asyncio.Event().wait()

    async def main() -> None:
        task = asyncio.create_task(owner())
        await asyncio.sleep(0.01)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        assert session.live_tasks == 0

    run_async(main())
    assert any(line.startswith("stop-hook") for line in probe.log)


@pytest.mark.parametrize("turns", range(8))
def test_an_owner_cancelled_at_any_point_of_the_start_leaves_nothing_behind(turns: int) -> None:
    """Review F1 (concurrency): ``__aexit__`` never runs when ``__aenter__`` is cancelled."""
    probe = Probe()
    session, _, _ = make_session([probe.job("a"), probe.job("b")], probe.hook)

    async def owner() -> None:
        async with session:
            await asyncio.Event().wait()

    async def main() -> None:
        task = asyncio.create_task(owner())
        for _ in range(turns):
            await asyncio.sleep(0)  # the cancellation lands one step further each time
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        assert session.live_tasks == 0
        assert not session.running
        assert session.leaked_tasks == 0
        assert session.crashes.count == 0
        await asyncio.sleep(0)  # and nothing wakes up afterwards
        assert session.live_tasks == 0

    run_async(main())
    hooks = [line for line in probe.log if line.startswith("stop-hook")]
    assert len(hooks) == (1 if turns else 0)  # the close path ran once, unless nothing began
    for name in ("a", "b"):
        assert probe.log.count(f"{name} end") == probe.log.count(f"{name} start")


def test_a_start_cancelled_while_the_group_comes_up_is_wound_down_by_the_cancelled_start() -> None:
    probe = Probe()
    session, _, _ = make_session([probe.job("a")], probe.hook)

    async def owner() -> None:
        await session.start()

    async def main() -> None:
        task = asyncio.create_task(owner())
        await asyncio.sleep(0)  # the owner is suspended inside start(), waiting for the group
        coming_up = session.running
        assert coming_up
        task.cancel()
        with pytest.raises(asyncio.CancelledError):  # the cancellation is not swallowed
            await task
        wound_down = not session.running
        assert wound_down
        assert session.live_tasks == 0
        await session.start()  # a start after the cancelled one makes a new run
        await asyncio.sleep(0)
        running_again = session.running
        assert running_again
        await session.stop()
        assert session.live_tasks == 0

    run_async(main())
    assert probe.log.count("stop-hook alive=[]") + probe.log.count("stop-hook alive=['a']") == 2


# --- crashes -----------------------------------------------------------------------------------


def test_a_job_that_crashes_is_counted_sampled_and_restarted_after_the_pause() -> None:
    attempts: list[int] = []

    async def flaky(stop: asyncio.Event) -> None:
        del stop
        attempts.append(1)
        if len(attempts) == 1:
            raise RuntimeError("a bug")
        await asyncio.Event().wait()

    probe = Probe()
    session, clock, driver = make_session([SessionJob("flaky", flaky)], probe.hook)

    async def main() -> None:
        await session.start()
        await driver.settle()
        assert len(attempts) == 1
        assert session.crashes.count == 1
        await driver.advance(RESTART_DELAY_NS - S)
        assert len(attempts) == 1  # still pausing
        await driver.advance(2 * S)
        assert len(attempts) == 2  # restarted
        await session.stop()

    run_async(main())
    assert session.crashes.samples == ("flaky: RuntimeError",)
    assert session.job_restarts == {"flaky": 1}
    assert clock.monotonic_ns() > 0


def test_a_job_that_always_crashes_is_restarted_every_five_seconds_and_never_in_a_spin() -> None:
    attempts: list[int] = []

    async def broken(stop: asyncio.Event) -> None:
        del stop
        attempts.append(1)
        raise ValueError("always")

    probe = Probe()
    session, _, driver = make_session([SessionJob("broken", broken)], probe.hook)

    async def main() -> None:
        await session.start()
        await driver.seconds(60)
        await session.stop()

    run_async(main())
    assert 11 <= len(attempts) <= 13  # one start and one restart every five seconds
    assert session.crashes.count == len(attempts)
    assert len(session.crashes.samples) == 1  # the same note is kept once


def test_a_job_that_returns_is_not_restarted() -> None:
    attempts: list[int] = []

    async def once(stop: asyncio.Event) -> None:
        del stop
        attempts.append(1)

    probe = Probe()
    session, _, driver = make_session([SessionJob("once", once)], probe.hook)

    async def main() -> None:
        await session.start()
        await driver.seconds(30)
        await session.stop()

    run_async(main())
    assert attempts == [1]
    assert session.crashes.count == 0


def test_a_job_that_crashes_while_the_session_stops_is_not_restarted() -> None:
    attempts: list[int] = []

    async def late(stop: asyncio.Event) -> None:
        attempts.append(1)
        await stop.wait()
        raise RuntimeError("while stopping")

    probe = Probe()
    session, _, driver = make_session([SessionJob("late", late)], probe.hook)

    async def main() -> None:
        await session.start()
        await driver.settle()
        await session.stop()
        await driver.seconds(30)

    run_async(main())
    assert attempts == [1]


def test_a_stop_hook_that_raises_is_counted_and_the_stop_goes_on() -> None:
    probe = Probe()

    async def failing() -> None:
        raise RuntimeError("hook")

    session, _, _ = make_session([probe.job("a")], failing)

    async def main() -> None:
        await session.start()
        await asyncio.sleep(0)
        await session.stop()
        assert session.live_tasks == 0

    run_async(main())
    assert session.crashes.samples == ("stop: RuntimeError",)
    assert "a end" in probe.log


def test_a_runner_that_cannot_be_stopped_is_reported_not_waited_for_forever(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(session_module, "STOP_WAIT_S", 0.05)
    release = asyncio.Event
    holder: dict[str, asyncio.Event] = {}

    async def stubborn(stop: asyncio.Event) -> None:
        del stop
        holder["release"] = release()
        while not holder["release"].is_set():
            try:
                await holder["release"].wait()
            except asyncio.CancelledError:
                continue  # a job that does not obey: the stop must not wait for it for ever

    probe = Probe()
    session, _, _ = make_session([SessionJob("stubborn", stubborn)], probe.hook)

    async def main() -> None:
        await session.start()
        await asyncio.sleep(0)
        await session.stop()
        assert session.leaked_tasks == 1
        holder["release"].set()  # let the test end cleanly
        await asyncio.sleep(0.05)

    run_async(main())


def test_a_session_whose_stop_hook_ignores_the_stop_is_cancelled_after_the_bound(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Mutant M39 of the concurrency review: ``stop`` never cancelled a runner that ignored the
    stop event, so the second phase of the bound (cancel, then wait again) was untested."""
    monkeypatch.setattr(session_module, "STOP_WAIT_S", 0.05)
    probe = Probe()

    async def blocking_hook() -> None:
        await asyncio.Event().wait()  # never returns on its own; a cancellation ends it

    session, _, _ = make_session([probe.job("a")], blocking_hook)

    async def main() -> None:
        await session.start()
        await asyncio.sleep(0)
        await session.stop()
        assert session.leaked_tasks == 0  # the cancel ended the runner inside the second bound
        assert session.live_tasks == 0
        assert not session.running
        assert "a end" in probe.log  # and the job under it was ended too

    run_async(main())
