"""Make-before-break rotation of a connection (task T11), driven by a virtual clock.

The exchange cuts a connection after 24 hours; the hub replaces it at ``stream.rotate_after_h``
without a gap: the replacement subscribes and must deliver a canary frame before the books of its
generation take over, and only then is the old connection closed. UNVERIFIED live (it needs 23
hours of a real connection): these tests set the age to one hour and drive the clock.
"""

import asyncio
from collections.abc import Awaitable, Callable

from tests.unit.marketdata.hubkit import (
    ALL_KEYS,
    FSTREAM_MARKET,
    FSTREAM_PUBLIC,
    RecordingHook,
    Rig,
    S,
    book_ticker_text,
    make_rig,
)
from tests.unit.marketdata.support import run_async
from trader.marketdata.link import HealthFlag, LinkFailure, LinkFailureKind
from trader.marketdata.rotation import ROTATION_DEADLINE_NS, ROTATION_RETRY_NS
from trader_domain.market_models import StreamHost
from trader_domain.market_quality import DataState, LinkPhase, evaluate_connection

HOUR = 3600 * S
MARKET = "fstream.test/market/stream"
PUBLIC = "fstream.test/public/stream"


def rotating_rig(**overrides: object) -> Rig:
    return make_rig(settings_overrides={"rotate_after_h": 1, **overrides})


def run(rig: Rig, scenario: Callable[[], Awaitable[None]], watched: tuple[str, ...] = ()) -> None:
    async def main() -> None:
        rig.carry(list(watched))
        async with rig.supervisor:
            await scenario()

    run_async(main())


def state(rig: Rig, key: object) -> DataState:
    result = evaluate_connection(rig.facts(key), rig.policy, rig.clock.monotonic_ns())  # type: ignore[arg-type]
    return result.state


async def until_rotation_starts(rig: Rig) -> None:
    """Keep every link alive until three seconds before the market link is one hour live."""
    await rig.hold(1)
    started = rig.transport.attempts(FSTREAM_MARKET)[0]  # it went live a quarter of a second later
    await rig.hold((started + HOUR - 3 * S - rig.clock.monotonic_ns()) / S, step_s=5)


def index(rig: Rig, event: str) -> int:
    assert event in rig.events, (event, rig.events)
    return rig.events.index(event)


# --- the whole rotation ------------------------------------------------------------------------


def test_the_old_connection_closes_only_after_the_replacement_delivered_and_books_are_ready() -> (
    None
):
    rig = rotating_rig()
    fresh_throughout: list[DataState] = []
    mark_age_ms: list[int] = []

    async def scenario() -> None:
        await until_rotation_starts(rig)
        assert len(rig.endpoint(FSTREAM_MARKET).peers) == 1
        for _ in range(40):  # 40 seconds around the moment of the rotation, a canary every second
            rig.push_canary()
            await rig.driver.seconds(1)
            fresh_throughout.append(state(rig, FSTREAM_MARKET))
            mark = rig.store.snapshot("BTCUSDT")
            assert mark is not None
            assert mark.mark is not None
            mark_age_ms.append(rig.now_ms - mark.mark.event_ms)  # the marks keep arriving
        assert len(rig.endpoint(FSTREAM_MARKET).peers) == 2
        status = rig.status(FSTREAM_MARKET)
        assert status.generation == 2
        assert (status.rotations.started, status.rotations.switched) == (1, 1)
        assert status.phase is LinkPhase.LIVE
        assert status.attempts_1h == 2  # both replacements took their turn in the host budget

    run(rig, scenario)
    first, second = f"{MARKET}#1", f"{MARKET}#2"
    assert (
        index(rig, f"connect {first}")
        < index(rig, f"connect {second}")
        < index(rig, "prepare fstream/market g2")
        < index(rig, "commit fstream/market g2")
        < index(rig, f"close {first}")
    )
    assert f"close {second}" not in rig.events  # the new connection is the one that stays
    # no gap: the link never looked disconnected while it was replaced
    assert set(fresh_throughout) == {DataState.FRESH}
    assert max(mark_age_ms) <= 1000  # and the marks of the store were never older than a second
    # a rotation is not a reconnect: nothing was lost, nothing counted, nothing unproven
    assert rig.listener.lost == []
    assert rig.supervisor.reconnect_times() == ()
    assert rig.store.counters.connection_downs <= 2  # only the two stops at the end
    assert rig.listener.live.count(("fstream/market", 1)) == 1
    assert ("fstream/market", 2) not in rig.listener.live  # the link did not become live again
    assert (
        rig.hook.calls[:2]
        == [
            ("prepare", "fstream/market", 2),
            ("commit", "fstream/market", 2),
        ]
        or ("prepare", "fstream/market", 2) in rig.hook.calls
    )


def test_the_replacement_is_not_made_active_before_it_has_delivered() -> None:
    """With nothing pushed to the replacement the old connection stays and nothing is committed."""
    rig = rotating_rig()
    states: list[LinkPhase] = []

    async def scenario() -> None:
        await until_rotation_starts(rig)
        old = rig.endpoint(FSTREAM_MARKET).peers[0]
        for _ in range(8):  # only the OLD connection carries canary frames
            old.push_text(rig.canary_text(FSTREAM_MARKET))
            rig.push_canary(FSTREAM_PUBLIC)
            await rig.driver.seconds(1)
            states.append(rig.status(FSTREAM_MARKET).phase)
        assert len(rig.endpoint(FSTREAM_MARKET).peers) == 2  # the replacement is open
        assert not [call for call in rig.hook.calls if call[1] == "fstream/market"]
        assert f"close {MARKET}#1" not in rig.events
        assert rig.status(FSTREAM_MARKET).generation == 1

    run(rig, scenario)
    assert set(states) == {LinkPhase.LIVE}


def test_a_replacement_that_never_delivers_is_given_up_and_the_old_connection_keeps_serving() -> (
    None
):
    rig = rotating_rig()

    async def scenario() -> None:
        await until_rotation_starts(rig)
        old = rig.endpoint(FSTREAM_MARKET).peers[0]
        for _ in range(30):
            old.push_text(rig.canary_text(FSTREAM_MARKET))
            rig.push_canary(FSTREAM_PUBLIC)
            await rig.driver.seconds(1)
        status = rig.status(FSTREAM_MARKET)
        assert status.generation == 1
        assert (status.rotations.started, status.rotations.abandoned) == (1, 1)
        assert status.phase is LinkPhase.LIVE

    run(rig, scenario)
    assert ("discard", "fstream/market", 2) in rig.hook.calls
    assert ("commit", "fstream/market", 2) not in rig.hook.calls
    assert f"close {MARKET}#1" not in rig.events
    assert f"abort {MARKET}#2" in rig.events  # the unproven replacement is torn down
    assert rig.listener.lost == []  # the old connection never failed


def test_after_an_abandoned_rotation_the_link_tries_again_five_minutes_later_and_succeeds() -> None:
    rig = rotating_rig()
    rig.endpoint(FSTREAM_MARKET)  # the replacement connect will be refused once

    async def scenario() -> None:
        await until_rotation_starts(rig)
        rig.endpoint(FSTREAM_MARKET).refuse_handshake(503, times=1)
        await rig.hold(60)
        status = rig.status(FSTREAM_MARKET)
        assert (status.rotations.started, status.rotations.abandoned) == (1, 1)
        assert status.generation == 1
        assert ("discard", "fstream/market", 2) in rig.hook.calls
        assert len(rig.endpoint(FSTREAM_MARKET).peers) == 1
        await rig.hold(ROTATION_RETRY_NS / S)
        await rig.hold(30)
        status = rig.status(FSTREAM_MARKET)
        assert (status.rotations.started, status.rotations.switched) == (2, 1)
        assert status.generation == 3  # generation 2 never connected, 3 took over

    run(rig, scenario)
    assert rig.listener.lost == []
    assert rig.supervisor.reconnect_times() == ()
    attempts = rig.transport.attempts(FSTREAM_MARKET)
    assert len(attempts) == 3  # the first connection, the refused replacement, the good one


BAN_S = 7200


def refused_upgrades_during_a_limit(status: int) -> tuple[Rig, int, list[int]]:
    """From three seconds before the rotations, every host answers every upgrade ``status`` with a
    Retry-After of two hours; the old connections keep serving. The upgrade attempts of every link
    in the two hours (seconds after the limit began) are returned."""
    rig = rotating_rig()
    began: list[int] = []

    async def scenario() -> None:
        await until_rotation_starts(rig)
        for key in ALL_KEYS:
            rig.endpoint(key).refuse_handshake(status, retry_after_s=BAN_S, times=None)
        began.append(rig.clock.monotonic_ns())
        await rig.hold(BAN_S - 60, step_s=5)
        for key in (FSTREAM_PUBLIC, FSTREAM_MARKET):
            assert rig.status(key).phase is LinkPhase.LIVE  # the old connections serve throughout

    run(rig, scenario)
    offsets = sorted(
        (stamp - began[0]) // S
        for key in ALL_KEYS
        for stamp in rig.transport.attempts(key)
        if stamp >= began[0]
    )
    return rig, began[0], offsets


def test_a_ban_answered_to_a_replacement_stops_every_upgrade_until_it_ends() -> None:
    """Hardening finding H3-F1: a 418 with Retry-After 7200 answered to the replacement of a
    rotation was dropped; every link sent an upgrade every 300 s into the ban (48 in two hours),
    the rate limit sink was never told (so REST did not stop) and no flag was raised."""
    rig, began, offsets = refused_upgrades_during_a_limit(418)
    assert offsets, "the rotations never tried"
    assert len(offsets) <= len(ALL_KEYS)  # at most the attempts under way before the first 418
    assert offsets[-1] - offsets[0] <= 2, offsets  # and nothing at all after it, for two hours
    assert rig.sink.throttles
    assert len(rig.sink.throttles) == len(offsets)  # every refused upgrade is reported, once
    assert {(status, after) for _, status, after in rig.sink.throttles} == {(418, BAN_S)}
    assert HealthFlag.RATE_LIMITED in rig.supervisor.flags()
    budget = rig.supervisor._shared.budget
    assert budget.earliest(StreamHost.FSTREAM, began).at_mono_ns >= began + BAN_S * S
    assert budget.earliest(StreamHost.DSTREAM, began).at_mono_ns >= began + BAN_S * S
    assert rig.supervisor.reconnect_times() == ()  # a rotation is not a reconnect


def test_a_429_answered_to_a_replacement_waits_its_retry_after_not_five_minutes() -> None:
    rig, _, offsets = refused_upgrades_during_a_limit(429)
    assert 0 < len(offsets) <= len(ALL_KEYS)  # one try per link, then the Retry-After holds
    assert offsets[-1] - offsets[0] <= 2 * len(ALL_KEYS), offsets
    assert len(rig.sink.throttles) == len(offsets)
    assert {(status, after) for _, status, after in rig.sink.throttles} == {(429, BAN_S)}
    assert HealthFlag.RATE_LIMITED in rig.supervisor.flags()


def test_a_replacement_refused_with_403_raises_the_hard_flag_and_counts_no_reconnect() -> None:
    rig = rotating_rig()

    async def scenario() -> None:
        await until_rotation_starts(rig)
        rig.endpoint(FSTREAM_MARKET).refuse_handshake(403, times=1)
        await rig.hold(60)
        assert rig.status(FSTREAM_MARKET).rotations.abandoned == 1
        assert HealthFlag.HANDSHAKE_REFUSED in rig.supervisor.flags()

    run(rig, scenario)
    assert rig.sink.throttles == []  # a 403 on the upgrade is a refusal, not a rate limit
    assert rig.supervisor.reconnect_times() == ()


def test_a_rotation_takes_its_turn_at_the_host_and_gives_up_when_the_cap_says_an_hour() -> None:
    rig = rotating_rig(reconnect_max_per_h=3)

    async def scenario() -> None:
        await until_rotation_starts(rig)
        budget = rig.supervisor._shared.budget
        for _ in range(3):  # other attempts have used up the hour
            budget.record(StreamHost.FSTREAM, rig.clock.monotonic_ns())
        await rig.hold(30)
        for key in (FSTREAM_PUBLIC, FSTREAM_MARKET):
            status = rig.status(key)
            assert (status.rotations.started, status.rotations.abandoned) == (1, 1)
            assert status.generation == 1
            assert status.phase is LinkPhase.LIVE
            assert len(rig.endpoint(key).peers) == 1  # no replacement was ever connected
        assert rig.supervisor.cap_waits() >= 1

    run(rig, scenario)
    assert rig.listener.lost == []


def test_a_handover_that_is_not_ready_gives_the_rotation_up() -> None:
    rig = make_rig(settings_overrides={"rotate_after_h": 1}, prepare_ready=False)

    async def scenario() -> None:
        await until_rotation_starts(rig)
        await rig.hold(30)
        status = rig.status(FSTREAM_MARKET)
        assert status.generation == 1
        assert status.rotations.abandoned == 1

    run(rig, scenario)
    assert ("prepare", "fstream/market", 2) in rig.hook.calls
    assert ("discard", "fstream/market", 2) in rig.hook.calls
    assert ("commit", "fstream/market", 2) not in rig.hook.calls
    assert f"close {MARKET}#1" not in rig.events


class Blocking(RecordingHook):
    """A hook whose books never get ready."""

    async def prepare(self, link: str, generation: int) -> bool:
        self.calls.append(("prepare", link, generation))
        await asyncio.Event().wait()
        return True


def test_a_handover_that_never_finishes_is_given_up_at_the_deadline() -> None:
    rig = make_rig(settings_overrides={"rotate_after_h": 1}, hook_class=Blocking)

    async def scenario() -> None:
        await until_rotation_starts(rig)
        await rig.hold(ROTATION_DEADLINE_NS / S + 20)
        status = rig.status(FSTREAM_MARKET)
        assert status.generation == 1
        assert status.rotations.abandoned == 1
        assert status.phase is LinkPhase.LIVE

    run(rig, scenario)
    assert f"close {MARKET}#1" not in rig.events
    assert rig.supervisor.live_tasks == 0  # the blocked hook call was cancelled, not left behind


def test_losing_the_old_connection_during_a_rotation_ends_it_and_the_link_reconnects() -> None:
    rig = rotating_rig()

    async def scenario() -> None:
        await until_rotation_starts(rig)
        await rig.hold(4)
        assert len(rig.endpoint(FSTREAM_MARKET).peers) == 2
        rig.endpoint(FSTREAM_MARKET).peers[0].reset_peer()
        await rig.hold(10)
        assert rig.status(FSTREAM_MARKET).phase is LinkPhase.LIVE

    run(rig, scenario)
    lost = [failure.kind for name, _, failure in rig.listener.lost if name == "fstream/market"]
    assert lost == [LinkFailureKind.NETWORK]
    assert ("discard", "fstream/market", 2) in rig.hook.calls or (
        "commit",
        "fstream/market",
        2,
    ) not in rig.hook.calls
    assert rig.supervisor.reconnect_times() != ()  # this one IS a reconnect


def test_duplicates_during_the_overlap_are_harmless() -> None:
    rig = rotating_rig()

    def open_peers() -> list[object]:
        return [peer for peer in rig.endpoint(FSTREAM_PUBLIC).peers if not peer.closed]

    async def scenario() -> None:
        await until_rotation_starts(rig)
        for _ in range(40):  # wait, with the other link alive, until the public link has a twin
            if len(open_peers()) == 2:
                break
            rig.push_canary(FSTREAM_MARKET)
            await rig.driver.seconds(0.5)
        assert len(open_peers()) == 2
        row = book_ticker_text("BTCUSDT", 5_000_000, rig.now_ms, stream="!bookTicker")
        for peer in rig.endpoint(FSTREAM_PUBLIC).peers:
            if not peer.closed:
                peer.push_text(row)  # the same update twice, over two connections
        await rig.driver.seconds(1)
        snapshot = rig.store.snapshot("BTCUSDT")
        assert snapshot is not None
        assert snapshot.top is not None
        assert snapshot.top.update_id == 5_000_000
        assert rig.store.counters.duplicate_tops >= 1  # the second copy was recognised
        await rig.hold(10)  # the rotation completes
        assert rig.status(FSTREAM_PUBLIC).rotations.switched == 1

    run(rig, scenario)


def test_three_hours_of_rotations_are_not_a_reconnect_storm() -> None:
    rig = rotating_rig()

    async def scenario() -> None:
        await rig.hold(3 * 3600 + 120, step_s=10)
        for key in (FSTREAM_PUBLIC, FSTREAM_MARKET):
            status = rig.status(key)
            assert status.rotations.switched == 3
            assert status.phase is LinkPhase.LIVE
            assert status.reconnects_1h == 0

    run(rig, scenario)
    assert rig.listener.lost == []
    assert rig.supervisor.reconnect_times() == ()
    assert rig.supervisor.flags() == frozenset()


def test_the_rotation_is_requested_one_tick_after_the_connection_is_one_hour_live() -> None:
    rig = rotating_rig()

    async def scenario() -> None:
        await rig.hold(1)
        live_at = rig.facts(FSTREAM_MARKET).acked_mono_ns
        assert live_at is not None
        await rig.hold((live_at + HOUR - 2 * S - rig.clock.monotonic_ns()) / S, step_s=5)
        assert len(rig.endpoint(FSTREAM_MARKET).peers) == 1
        await rig.hold(4.5, step_s=1)
        second = rig.transport.attempts(FSTREAM_MARKET)[1]
        assert live_at + HOUR <= second <= live_at + HOUR + S

    run(rig, scenario)


def test_a_failure_of_the_new_connection_during_the_old_close_is_noticed_at_once() -> None:
    """Concurrency review F4: ``_serve`` kept waiting for the OLD connection after the hand-over,
    so the end of the NEW one went unnoticed until the old close returned (up to the deadline)."""
    rig = rotating_rig()
    gate = asyncio.Event()
    lost_before_the_old_close_ended: list[tuple[str, int]] = []

    async def scenario() -> None:
        await until_rotation_starts(rig)
        [old] = [session for session in rig.transport.logged if session.label == f"{MARKET}#1"]
        real_close = old.close

        async def slow_close() -> object:
            await gate.wait()
            return await real_close()

        old.close = slow_close  # type: ignore[method-assign,assignment]
        for _ in range(20):  # a canary a second until the replacement has taken over
            rig.push_canary()
            await rig.driver.seconds(1)
            if rig.status(FSTREAM_MARKET).generation == 2:
                break
        assert rig.status(FSTREAM_MARKET).generation == 2
        assert ("commit", "fstream/market", 2) in rig.hook.calls  # handed over, the old close waits
        assert f"close {MARKET}#1" not in rig.events  # (it logs only when it gets past the gate)
        rig.endpoint(FSTREAM_MARKET).peers[-1].reset_peer()  # the NEW connection dies
        await rig.driver.seconds(1)
        lost_before_the_old_close_ended.extend((link, gen) for link, gen, _ in rig.listener.lost)
        gate.set()
        await rig.driver.seconds(3)
        assert rig.status(FSTREAM_MARKET).phase is LinkPhase.LIVE  # and the link recovered

    run(rig, scenario)
    assert lost_before_the_old_close_ended == [("fstream/market", 2)]


# --- the hand-over refuses a connection that died meanwhile (concurrency review F7, M46) ---------


async def still_connected() -> LinkFailure:
    await asyncio.sleep(3600)
    return LinkFailure(LinkFailureKind.NETWORK, "test: never reached")


def finished_connection_task() -> asyncio.Task[LinkFailure]:
    async def done() -> LinkFailure:
        return LinkFailure(LinkFailureKind.NETWORK, "test: the connection ended")

    return asyncio.ensure_future(done())


def test_a_hand_over_is_refused_when_the_replacement_has_already_died() -> None:
    rig = rotating_rig()

    async def scenario() -> None:
        await rig.hold(2)  # the links connect
        runner = rig.supervisor._runners[FSTREAM_MARKET]
        old = runner._current
        assert old is not None
        new = runner._new_connection(
            runner.policy.replacement(rig.clock.monotonic_ns()), replacement=True
        )
        new.task = finished_connection_task()
        await new.task
        cycle = runner.schedule.start(rig.clock.monotonic_ns())
        assert await runner._hand_over(cycle, old, new) is False
        assert runner._current is old  # nothing switched
        assert ("commit", "fstream/market", new.generation) not in rig.hook.calls

    run(rig, scenario)


def test_a_hand_over_is_refused_when_the_old_connection_has_already_died() -> None:
    rig = rotating_rig()

    async def scenario() -> None:
        await rig.hold(2)  # the links connect
        runner = rig.supervisor._runners[FSTREAM_MARKET]
        real = runner._current
        assert real is not None
        now = rig.clock.monotonic_ns()
        old = runner._new_connection(runner.policy.replacement(now), replacement=False)
        old.task = finished_connection_task()
        await old.task
        new = runner._new_connection(runner.policy.replacement(now), replacement=True)
        new.task = asyncio.ensure_future(still_connected())
        try:
            cycle = runner.schedule.start(now)
            assert await runner._hand_over(cycle, old, new) is False
            assert runner._current is real
            assert ("commit", "fstream/market", new.generation) not in rig.hook.calls
        finally:
            new.task.cancel()

    run(rig, scenario)
