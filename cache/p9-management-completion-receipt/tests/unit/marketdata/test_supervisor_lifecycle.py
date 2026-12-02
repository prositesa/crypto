"""Start, stop, plan changes and the send path of the supervisor (task T11).

The user's amendment of 2026-10-10: the hub is a long-lived component with an idempotent async start
and stop that a future application supervisor owns. These tests prove what that needs: nothing
survives ``stop``, a start after a stop works, a cancelled owner leaves nothing behind, and a change
of the watch set reaches a running connection as a difference, not as a new connection.
"""

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import replace
from typing import Any

import pytest

import trader.marketdata.supervisor as supervisor_module
from tests.unit.marketdata.hubkit import (
    DSTREAM_MARKET,
    DSTREAM_PUBLIC,
    FSTREAM_MARKET,
    FSTREAM_PUBLIC,
    Rig,
    make_rig,
)
from tests.unit.marketdata.support import run_async
from trader.marketdata.link import HealthFlag, LinkFailureKind
from trader.marketdata.subscriptions import PlanIssue, PlanIssueKind
from trader.marketdata.supervisor import ConnectionSupervisor
from trader_domain.clock import NS_PER_S
from trader_domain.market_models import StreamHost
from trader_domain.market_quality import LinkPhase
from trader_domain.stream_seam import ControlMethod

S = NS_PER_S


def run(rig: Rig, scenario: Callable[[], Awaitable[None]], watched: tuple[str, ...] = ()) -> None:
    async def main() -> None:
        rig.carry(list(watched))
        async with rig.supervisor:
            await scenario()
        assert rig.supervisor.live_tasks == 0
        assert rig.open_sessions() == 0

    run_async(main())


# --- start and stop ----------------------------------------------------------------------------


def test_start_is_idempotent_and_makes_one_set_of_links() -> None:
    rig = make_rig()

    async def main() -> None:
        rig.carry(["BTCUSDT"])
        await rig.supervisor.start()
        tasks_after_one = rig.supervisor.live_tasks
        await rig.supervisor.start()
        await rig.driver.seconds(3)
        assert rig.supervisor.running
        assert rig.supervisor.live_tasks >= tasks_after_one
        await rig.supervisor.stop()

    run_async(main())
    assert len(rig.endpoint(FSTREAM_PUBLIC).peers) == 1
    assert len(rig.endpoint(FSTREAM_MARKET).peers) == 1


def test_stop_cancels_every_task_aborts_every_session_and_is_idempotent() -> None:
    rig = make_rig()

    async def main() -> None:
        rig.carry(["BTCUSDT", "BTCUSD_PERP"])
        await rig.supervisor.start()
        await rig.driver.seconds(3)
        assert rig.supervisor.live_tasks > 0
        assert rig.open_sessions() == 4
        async with asyncio.timeout(5):  # a bounded time, real time as well
            await rig.supervisor.stop()
        assert rig.supervisor.live_tasks == 0
        assert rig.open_sessions() == 0
        assert not rig.supervisor.running
        await rig.supervisor.stop()  # a second stop is a no-op
        await rig.supervisor.stop()
        assert rig.supervisor.leaked_tasks == 0

    run_async(main())
    assert sorted(rig.listener.stopped) == [
        "dstream/market",
        "dstream/public",
        "fstream/market",
        "fstream/public",
    ]
    assert not rig.transport.closed  # the shared transport is not the supervisor's to close
    assert all(
        f"abort {label}" in rig.events
        for label in (
            "fstream.test/public/stream#1",
            "fstream.test/market/stream#1",
            "dstream.test/public/stream#1",
            "dstream.test/market/stream#1",
        )
    )


def test_a_start_after_a_stop_works_in_the_same_process() -> None:
    rig = make_rig()

    async def main() -> None:
        rig.carry([])
        await rig.supervisor.start()
        await rig.driver.seconds(3)
        await rig.supervisor.stop()
        assert rig.open_sessions() == 0
        await rig.supervisor.start()
        await rig.driver.seconds(3)
        for key in (FSTREAM_PUBLIC, FSTREAM_MARKET):
            assert rig.status(key).phase is LinkPhase.LIVE
        await rig.supervisor.stop()

    run_async(main())
    assert len(rig.endpoint(FSTREAM_PUBLIC).peers) == 2
    assert rig.supervisor.live_tasks == 0
    assert rig.supervisor.leaked_tasks == 0
    assert rig.supervisor.resumes == 0


def test_many_starts_and_stops_leave_no_task_behind() -> None:
    rig = make_rig()

    async def main() -> None:
        rig.carry(["BTCUSDT"])
        for _ in range(5):
            await rig.supervisor.start()
            await rig.driver.seconds(1.5)
            await rig.supervisor.stop()
            assert rig.supervisor.live_tasks == 0
            assert rig.open_sessions() == 0
        remaining = [task for task in asyncio.all_tasks() if task is not asyncio.current_task()]
        assert remaining == []

    run_async(main())


def test_the_context_manager_stops_the_supervisor_when_the_block_raises() -> None:
    rig = make_rig()

    async def block() -> None:
        async with rig.supervisor:
            await rig.driver.seconds(2)
            raise ValueError("in the block")

    async def main() -> None:
        rig.carry([])
        with pytest.raises(ValueError, match="in the block"):
            await block()
        assert not rig.supervisor.running
        assert rig.supervisor.live_tasks == 0

    run_async(main())
    assert rig.open_sessions() == 0


def test_a_cancelled_owner_leaves_nothing_behind_and_the_cancellation_is_not_swallowed() -> None:
    rig = make_rig()

    async def owner() -> None:
        rig.carry(["BTCUSDT"])
        async with rig.supervisor:
            await rig.driver.seconds(3)
            await asyncio.Event().wait()  # the owner lives until it is cancelled

    async def main() -> None:
        task = asyncio.create_task(owner())
        await rig.driver.seconds(4)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert task.cancelled()
        assert rig.supervisor.live_tasks == 0
        assert rig.open_sessions() == 0

    run_async(main())


def test_stop_ends_a_connect_that_is_still_in_flight() -> None:
    rig = make_rig()
    rig.endpoint(FSTREAM_PUBLIC).stall()  # the upgrade is never answered

    async def main() -> None:
        rig.carry([])
        await rig.supervisor.start()
        await rig.driver.seconds(5)
        assert rig.endpoint(FSTREAM_PUBLIC).connect_attempts == 1
        assert not rig.endpoint(FSTREAM_PUBLIC).peers
        async with asyncio.timeout(5):
            await rig.supervisor.stop()
        assert rig.supervisor.live_tasks == 0

    run_async(main())


def test_stop_during_a_backoff_wait_ends_it_at_once() -> None:
    rig = make_rig()
    rig.endpoint(FSTREAM_PUBLIC).refuse_handshake(503, times=None)

    async def main() -> None:
        rig.carry([])
        await rig.supervisor.start()
        await rig.driver.seconds(40)  # the link is waiting for its next attempt (32 s)
        async with asyncio.timeout(5):
            await rig.supervisor.stop()
        assert rig.supervisor.live_tasks == 0
        attempts = len(rig.transport.attempts(FSTREAM_PUBLIC))
        await rig.driver.seconds(300)
        assert len(rig.transport.attempts(FSTREAM_PUBLIC)) == attempts  # nothing runs any more

    run_async(main())


def test_nothing_connects_before_start_and_status_shows_closed() -> None:
    rig = make_rig()
    rig.carry(["BTCUSDT"])

    async def main() -> None:
        await rig.driver.seconds(10)

    run_async(main())
    assert rig.transport.connect_times == []
    assert {status.phase for status in rig.supervisor.statuses()} == {LinkPhase.CLOSED}


def test_the_stop_bounds_of_the_supervisor_are_the_planned_numbers() -> None:
    """Review B-04 (T11-59, T11-60): a control send waits 5 s at most; stop tries three rounds."""
    assert supervisor_module.SEND_TIMEOUT_S == 5
    assert supervisor_module.STOP_TIMEOUT_S == 10
    assert supervisor_module.STOP_ROUNDS == 3


def test_stop_asks_a_task_that_resists_three_times_and_then_counts_it_as_leaked(
    monkeypatch: Any,
) -> None:
    """Review B-04 (T11-60, T11-72): acceptance A3, a bounded stop that reports what it left."""
    monkeypatch.setattr(supervisor_module, "STOP_TIMEOUT_S", 0.05)  # real seconds per round
    rig = make_rig()
    cancels: list[int] = []

    async def main() -> None:
        release = asyncio.Event()

        async def stubborn() -> None:
            while not release.is_set():
                try:
                    await release.wait()
                except asyncio.CancelledError:
                    cancels.append(1)  # a task that does not obey

        task: asyncio.Task[None] | None = None
        try:
            rig.carry([])
            await rig.supervisor.start()
            await rig.driver.seconds(1)
            task = rig.supervisor._spawn(stubborn(), "stubborn")
            await asyncio.sleep(0)
            async with asyncio.timeout(5):
                await rig.supervisor.stop()
            assert len(cancels) == 3  # one cancellation per round, three rounds
            assert rig.supervisor.leaked_tasks == 1
            assert rig.supervisor.live_tasks == 1  # still registered: it was not forgotten
            assert rig.open_sessions() == 0
        finally:
            release.set()  # a failing assertion must not leave a task that cannot be cancelled
            if task is not None:
                await task
        assert rig.supervisor.live_tasks == 0

    run_async(main())


def test_a_task_that_resists_only_the_first_cancellation_is_not_leaked(monkeypatch: Any) -> None:
    monkeypatch.setattr(supervisor_module, "STOP_TIMEOUT_S", 0.05)
    rig = make_rig()
    cancels: list[int] = []

    async def main() -> None:
        async def reluctant() -> None:
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                cancels.append(1)  # the first cancellation is ignored ...
            await asyncio.Event().wait()  # ... the second one ends the task

        rig.carry([])
        await rig.supervisor.start()
        await rig.driver.seconds(1)
        rig.supervisor._spawn(reluctant(), "reluctant")
        await asyncio.sleep(0)
        await rig.supervisor.stop()
        assert cancels == [1]
        assert rig.supervisor.leaked_tasks == 0
        assert rig.supervisor.live_tasks == 0

    run_async(main())


# --- plans -------------------------------------------------------------------------------------


def test_a_watch_set_that_grows_reaches_the_running_connection_as_a_difference() -> None:
    rig = make_rig()

    async def scenario() -> None:
        await rig.driver.seconds(3)
        peer = rig.peer(FSTREAM_PUBLIC)
        assert peer.subscriptions == ["!bookTicker"]
        rig.carry(["BTCUSDT"])
        await rig.driver.seconds(3)
        assert peer.subscriptions == ["!bookTicker", "btcusdt@bookTicker", "btcusdt@depth@100ms"]
        market = rig.peer(FSTREAM_MARKET)
        assert "btcusdt@kline_1m" in market.subscriptions
        assert rig.status(FSTREAM_PUBLIC).phase is LinkPhase.LIVE
        assert len(rig.endpoint(FSTREAM_PUBLIC).peers) == 1  # the same connection
        methods = [control.method for control in peer.controls]
        assert methods == [
            ControlMethod.SUBSCRIBE,
            ControlMethod.LIST_SUBSCRIPTIONS,
            ControlMethod.SUBSCRIBE,
            ControlMethod.LIST_SUBSCRIPTIONS,
        ]
        assert [control.request_id for control in peer.controls] == [1, 2, 3, 4]
        assert peer.controls[2].params == ("btcusdt@bookTicker", "btcusdt@depth@100ms")

    run(rig, scenario)
    assert rig.listener.lost == []


def test_a_watch_set_that_shrinks_unsubscribes_what_is_no_longer_wanted() -> None:
    rig = make_rig()

    async def scenario() -> None:
        await rig.driver.seconds(3)
        peer = rig.peer(FSTREAM_PUBLIC)
        assert len(peer.subscriptions) == 5
        rig.carry(["BTCUSDT"])
        await rig.driver.seconds(3)
        assert peer.subscriptions == ["!bookTicker", "btcusdt@bookTicker", "btcusdt@depth@100ms"]
        unsubscribe = [c for c in peer.controls if c.method is ControlMethod.UNSUBSCRIBE]
        assert [c.params for c in unsubscribe] == [("xauusdt@bookTicker", "xauusdt@depth@100ms")]
        assert rig.status(FSTREAM_PUBLIC).phase is LinkPhase.LIVE

    run(rig, scenario, ("BTCUSDT", "XAUUSDT"))
    assert rig.listener.lost == []


def test_the_first_coin_m_symbol_starts_the_dstream_links_and_the_last_one_stops_them() -> None:
    rig = make_rig()

    async def scenario() -> None:
        await rig.driver.seconds(3)
        assert {s.connection_id for s in rig.supervisor.statuses()} == {
            "fstream/public",
            "fstream/market",
        }
        assert rig.transport.attempts(DSTREAM_PUBLIC) == []
        rig.carry(["BTCUSDT", "ETHUSD_PERP"])
        await rig.driver.seconds(3)
        assert {s.connection_id for s in rig.supervisor.statuses()} == {
            "fstream/public",
            "fstream/market",
            "dstream/public",
            "dstream/market",
        }
        for key in (DSTREAM_PUBLIC, DSTREAM_MARKET):
            assert rig.status(key).phase is LinkPhase.LIVE
        downs = rig.store.counters.connection_downs
        rig.carry(["BTCUSDT"])  # the last COIN-M symbol is no longer watched
        await rig.driver.seconds(1)
        assert {s.connection_id for s in rig.supervisor.statuses()} == {
            "fstream/public",
            "fstream/market",
        }
        assert rig.open_sessions() == 2  # the dstream sessions were aborted
        assert rig.store.counters.connection_downs == downs + 2  # and their data is unproven
        assert rig.supervisor.live_tasks > 0  # the fstream links go on

    run(rig, scenario, ("BTCUSDT",))
    assert {"dstream/public", "dstream/market"} <= set(rig.listener.stopped)
    assert "abort dstream.test/public/stream#1" in rig.events
    assert rig.listener.lost == []  # a planned stop is not a loss


def test_plans_given_before_start_are_carried_after_it() -> None:
    rig = make_rig()
    rig.carry(["BTCUSD_PERP"])
    assert not rig.supervisor.running

    async def main() -> None:
        await rig.supervisor.start()
        await rig.driver.seconds(3)
        assert {s.phase for s in rig.supervisor.statuses()} == {LinkPhase.LIVE}
        await rig.supervisor.stop()

    run_async(main())
    assert len(rig.supervisor.statuses()) == 4


def test_a_plan_changed_while_the_link_waits_is_used_by_its_next_connection() -> None:
    rig = make_rig()
    rig.endpoint(FSTREAM_PUBLIC).refuse_handshake(503, times=2)

    async def scenario() -> None:
        await rig.driver.seconds(1.5)
        rig.carry(["BTCUSDT"])  # while the public link waits for its second attempt
        await rig.driver.seconds(8)
        peer = rig.peer(FSTREAM_PUBLIC)
        assert peer.subscriptions == ["!bookTicker", "btcusdt@bookTicker", "btcusdt@depth@100ms"]
        assert list(peer.controls[0].params) == peer.subscriptions  # one message, canary first

    run(rig, scenario)


def test_a_plan_for_a_host_without_an_origin_is_refused() -> None:
    rig = make_rig()
    config = replace(rig.config, origins={StreamHost.FSTREAM: "wss://fstream.test"})
    supervisor = ConnectionSupervisor(rig.parts, config)
    plan_set = rig.plans(["BTCUSD_PERP"])
    with pytest.raises(ValueError, match="dstream"):
        supervisor.set_plans(plan_set)
    assert supervisor.statuses() == ()  # nothing was half-applied


def test_the_issues_of_the_planner_show_up_as_flags_where_the_operator_must_act() -> None:
    rig = make_rig()
    plan_set = rig.plans([])
    assert rig.supervisor.flags() == frozenset()
    issues = (
        PlanIssue(PlanIssueKind.UNLISTED_SYMBOL, None, "XYZ is not listed or not TRADING"),
        PlanIssue(PlanIssueKind.PLAN_REFUSED, FSTREAM_PUBLIC, "a plan holds at most 900 streams"),
        PlanIssue(PlanIssueKind.NO_REFERENCE_SYMBOL, DSTREAM_PUBLIC, "no reference perpetual"),
    )
    rig.supervisor.set_plans(replace(plan_set, issues=issues))
    assert rig.supervisor.plan_issues() == issues
    assert rig.supervisor.flags() == {HealthFlag.PLAN_REJECTED, HealthFlag.NO_REFERENCE_SYMBOL}
    rig.supervisor.set_plans(replace(plan_set, issues=issues[:1]))
    assert rig.supervisor.flags() == frozenset()  # an unlisted symbol is an issue, not a flag


# --- the send path -----------------------------------------------------------------------------


def test_a_control_message_that_is_not_sent_in_time_ends_the_link(monkeypatch: Any) -> None:
    monkeypatch.setattr(supervisor_module, "SEND_TIMEOUT_S", 0.05)
    rig = make_rig()

    async def never() -> None:
        await asyncio.Event().wait()

    rig.transport.send_delay = never  # every send blocks, as to a peer that stopped reading

    async def scenario() -> None:
        await rig.driver.seconds(0.5)
        await asyncio.sleep(0.3)  # real time: the timeout of 50 ms is a real one
        await rig.driver.seconds(0.1)

    run(rig, scenario)
    kinds = [failure.kind for link, _, failure in rig.listener.lost if link == "fstream/market"]
    assert kinds[:1] == [LinkFailureKind.SEND_FAILED]
    assert not rig.endpoint(FSTREAM_MARKET).peers[0].controls  # nothing was handed to the wire


def test_a_transport_that_allows_fewer_control_messages_than_the_pacing_fails_the_link() -> None:
    """With the limit at one per second the pacing of four per second is refused: the fake obeys
    the same limiter as the real transport, so the supervisor learns, and does not send blindly."""
    rig = make_rig(control_rate_per_second=1)

    async def scenario() -> None:
        await rig.driver.seconds(3)

    run(rig, scenario)
    first = [failure for link, _, failure in rig.listener.lost if link == "fstream/market"]
    assert first
    assert first[0].kind is LinkFailureKind.SEND_FAILED
    assert "control-rate" in first[0].detail
    assert HealthFlag.TASK_CRASHED not in rig.supervisor.flags()


# --- bugs of the collaborators, and a transport that hangs ---------------------------------------


class BrokenListener:
    """A listener whose every call raises."""

    def link_live(self, _link: str, _generation: int) -> None:
        raise RuntimeError("listener bug")

    def link_lost(self, _link: str, _generation: int, _failure: Any) -> None:
        raise RuntimeError("listener bug")

    def link_stopped(self, _link: str) -> None:
        raise RuntimeError("listener bug")


class BrokenSink:
    """A rate limit sink whose calls raise."""

    def record_throttle(self, _host: Any, _status: int, _retry_after_s: int | None) -> int:
        raise RuntimeError("sink bug")

    def ban(self, _retry_after_s: int | None) -> None:
        raise RuntimeError("sink bug")


def test_a_bug_in_the_listener_is_counted_and_never_stops_a_link() -> None:
    rig = make_rig()
    supervisor = ConnectionSupervisor(replace(rig.parts, listener=BrokenListener()), rig.config)
    supervisor.set_plans(rig.plans([]))

    async def main() -> None:
        async with supervisor:
            await rig.driver.seconds(3)
            assert {s.phase for s in supervisor.statuses()} == {LinkPhase.LIVE}
            rig.peer(FSTREAM_PUBLIC).reset_peer()
            await rig.driver.seconds(5)
            statuses = {s.connection_id: s for s in supervisor.statuses()}
            assert statuses["fstream/public"].phase is LinkPhase.LIVE  # it came back
            assert len(rig.endpoint(FSTREAM_PUBLIC).peers) == 2
            assert supervisor.crashes.count >= 3  # two link_live and one link_lost
            assert HealthFlag.TASK_CRASHED in supervisor.flags()
        assert supervisor.live_tasks == 0

    run_async(main())
    assert all("listener" in sample for sample in supervisor.crashes.samples)


def test_a_bug_in_the_rate_limit_sink_does_not_shorten_the_wait_nor_stop_the_link() -> None:
    rig = make_rig()
    rig.endpoint(FSTREAM_PUBLIC).refuse_handshake(429, retry_after_s=45, times=1)
    supervisor = ConnectionSupervisor(replace(rig.parts, rate_sink=BrokenSink()), rig.config)
    supervisor.set_plans(rig.plans([]))

    async def main() -> None:
        async with supervisor:
            for _ in range(12):
                rig.push_canary()
                await rig.driver.seconds(5)

    run_async(main())
    first, second = rig.transport.attempts(FSTREAM_PUBLIC)[:2]
    assert (
        second - first == 45 * S
    )  # the policy's own wait: the header is honoured without the sink
    assert supervisor.crashes.count == 1


def test_a_transport_that_never_answers_is_a_timeout_and_not_a_link_stuck_connecting(
    monkeypatch: Any,
) -> None:
    monkeypatch.setattr(supervisor_module, "DEFAULT_CONNECT_MS", 100)
    monkeypatch.setattr(supervisor_module, "CONNECT_GRACE_S", 0.05)
    rig = make_rig()
    rig.endpoint(FSTREAM_PUBLIC).stall()

    async def scenario() -> None:
        await rig.driver.seconds(
            1.1
        )  # the public link's turn comes one second after the market link
        await asyncio.sleep(0.4)  # real time: the bound is 0.15 s
        await rig.driver.seconds(0.1)

    run(rig, scenario)
    kinds = [failure.kind for link, _, failure in rig.listener.lost if link == "fstream/public"]
    assert kinds[:1] == [LinkFailureKind.TIMEOUT]
