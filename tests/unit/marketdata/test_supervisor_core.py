"""The supervisor connects, subscribes, proves a link by its canary and ends it on a fault (T11).

Everything runs on the fake stream transport and a virtual clock: no socket, no sleep. A scenario
is one coroutine; ``rig.driver`` moves time. The faults are those of the live evidence in the plan:
an error reply (fatal), a LIST that differs from the wish, an acknowledgement that is not proof,
and a server that closes, resets or sends what is not text.
"""

import asyncio
from collections.abc import Awaitable, Callable
from itertools import pairwise
from typing import Any

import pytest

from tests.unit.binance_market.support import text_of
from tests.unit.marketdata.hubkit import (
    DSTREAM_PUBLIC,
    FSTREAM_MARKET,
    FSTREAM_PUBLIC,
    MS,
    Rig,
    S,
    book_ticker_text,
    depth_text,
    error_text,
    make_rig,
    reply_text,
)
from tests.unit.marketdata.support import run_async
from trader.adapters.binance.parse_stream import BinanceStreamDecoder
from trader.marketdata.link import HealthFlag, LinkFailureKind
from trader.marketdata.subscriptions import ConnectionPlan, PlanRole, PlanSet
from trader_domain.market_quality import DataState, LinkPhase, Reason, evaluate_connection
from trader_domain.stream_seam import ControlMethod


def run(rig: Rig, scenario: Callable[[], Awaitable[None]], watched: tuple[str, ...] = ()) -> None:
    """Carry the plans of ``watched``, start the supervisor, run the scenario, always stop."""

    async def main() -> None:
        rig.carry(list(watched))
        async with rig.supervisor:
            await scenario()
        assert rig.supervisor.live_tasks == 0
        assert rig.transport.live_sessions == ()

    run_async(main())


def state_of(rig: Rig, key: Any) -> DataState:
    return evaluate_connection(rig.facts(key), rig.policy, rig.clock.monotonic_ns()).state


def reasons_of(rig: Rig, key: Any) -> tuple[Reason, ...]:
    return evaluate_connection(rig.facts(key), rig.policy, rig.clock.monotonic_ns()).reasons


# --- subscribing -------------------------------------------------------------------------------


def test_a_link_subscribes_with_the_canary_first_and_lists_after_the_last_chunk() -> None:
    rig = make_rig()

    async def scenario() -> None:
        await rig.driver.seconds(0.1)
        # one connection attempt per second per host: fstream/market goes first
        assert rig.facts(FSTREAM_MARKET).phase is LinkPhase.SUBSCRIBING
        assert rig.facts(FSTREAM_PUBLIC).phase is LinkPhase.CONNECTING
        assert state_of(rig, FSTREAM_PUBLIC) is DataState.UNKNOWN  # waiting is not dead
        await rig.driver.seconds(1.0)
        assert rig.facts(FSTREAM_PUBLIC).phase is LinkPhase.SUBSCRIBING
        assert rig.listener.live == [("fstream/market", 1)]
        await rig.driver.seconds(0.4)
        assert rig.facts(FSTREAM_PUBLIC).phase is LinkPhase.LIVE
        assert sorted(rig.listener.live) == [("fstream/market", 1), ("fstream/public", 1)]

    run(rig, scenario, ("BTCUSDT",))
    session = next(item for item in rig.transport.logged if "public" in item.label)
    controls = [control for _, control in session.control_times]
    assert [control.method for control in controls] == [
        ControlMethod.SUBSCRIBE,
        ControlMethod.LIST_SUBSCRIPTIONS,
    ]
    assert controls[0].params == ("!bookTicker", "btcusdt@bookTicker", "btcusdt@depth@100ms")
    assert [control.request_id for control in controls] == [1, 2]
    first, second = (stamp for stamp, _ in session.control_times)
    assert second - first == 250 * MS  # four control messages per second at most


def test_a_listing_and_an_acknowledgement_alone_never_make_a_link_fresh() -> None:
    """The exchange acknowledges ANY string: a misrouted name is acknowledged and silent."""
    rig = make_rig()
    seen: list[DataState] = []
    deadline = rig.policy.first_msg_deadline_ms * MS

    async def scenario() -> None:
        await rig.driver.seconds(2)
        acked = rig.facts(FSTREAM_PUBLIC).acked_mono_ns
        assert acked is not None
        while rig.clock.monotonic_ns() + S // 2 <= acked + deadline:
            await rig.driver.seconds(0.5)
            seen.append(state_of(rig, FSTREAM_PUBLIC))
        await rig.driver.advance(acked + deadline - rig.clock.monotonic_ns())
        assert Reason.AWAITING_FIRST_FRAME in reasons_of(rig, FSTREAM_PUBLIC)  # at the limit
        await rig.driver.advance(1)
        assert Reason.SUBSCRIPTION_SILENT in reasons_of(rig, FSTREAM_PUBLIC)  # one ns past it
        seen.append(state_of(rig, FSTREAM_PUBLIC))
        await rig.driver.seconds(1.5)  # the watchdog has torn the silent subscription down
        assert rig.status(FSTREAM_PUBLIC).phase is not LinkPhase.LIVE

    run(rig, scenario)
    assert DataState.FRESH not in seen
    assert set(seen) == {DataState.UNKNOWN}
    kinds = {failure.kind for link, _, failure in rig.listener.lost if link == "fstream/public"}
    assert LinkFailureKind.SUBSCRIPTION_SILENT in kinds


def test_only_a_frame_of_the_canary_stream_makes_a_link_fresh() -> None:
    rig = make_rig()

    async def scenario() -> None:
        await rig.driver.seconds(2)
        other = book_ticker_text("BTCUSDT", 1, rig.now_ms)  # a stream of the plan, not the canary
        rig.endpoint(FSTREAM_PUBLIC).push_text(other)
        await rig.driver.seconds(1)
        assert state_of(rig, FSTREAM_PUBLIC) is DataState.UNKNOWN
        assert rig.status(FSTREAM_PUBLIC).counters.book_tops == 1
        rig.push_canary(FSTREAM_PUBLIC)
        await rig.driver.settle()
        assert state_of(rig, FSTREAM_PUBLIC) is DataState.FRESH

    run(rig, scenario, ("BTCUSDT",))


def test_the_frames_of_a_long_plan_are_paced_and_the_fifth_within_a_second_never_happens() -> None:
    rig = make_rig()
    names = ("!bookTicker", *(f"aa{index}usdt@bookTicker" for index in range(260)))
    plan = ConnectionPlan(
        key=FSTREAM_PUBLIC, role=PlanRole.UNIVERSE, canary="!bookTicker", streams=names
    )
    rig.supervisor.set_plans(
        PlanSet(plans={FSTREAM_PUBLIC: plan}, issues=(), throttled_streams=frozenset())
    )

    async def scenario() -> None:
        await rig.driver.seconds(4)
        assert rig.facts(FSTREAM_PUBLIC).phase is LinkPhase.LIVE

    async def main() -> None:
        async with rig.supervisor:
            await scenario()

    run_async(main())
    session = rig.transport.logged[0]
    methods = [control.method for _, control in session.control_times]
    assert methods == [ControlMethod.SUBSCRIBE] * 6 + [ControlMethod.LIST_SUBSCRIPTIONS]
    stamps = [stamp for stamp, _ in session.control_times]
    assert all(later - earlier >= 250 * MS for earlier, later in pairwise(stamps))
    for index, stamp in enumerate(stamps):
        assert sum(1 for other in stamps if stamp <= other < stamp + S) <= 4, index
    assert rig.listener.lost == []  # the fake's own limiter refuses a fifth message: it never came


# --- the replies -------------------------------------------------------------------------------


def silent_server(rig: Rig) -> None:
    """The server of fstream/public answers nothing by itself (the test pushes the replies)."""
    rig.endpoint(FSTREAM_PUBLIC).auto_ack = False


def test_a_listing_that_differs_from_the_wish_ends_the_link_and_it_connects_again() -> None:
    rig = make_rig()
    silent_server(rig)

    async def scenario() -> None:
        await rig.driver.seconds(1.3)
        peer = rig.peer(FSTREAM_PUBLIC)
        assert len(peer.controls) == 2
        peer.push_text(reply_text(1))
        peer.push_text(reply_text(2, ["!bookTicker"]))  # btcusdt@bookTicker is missing
        await rig.driver.seconds(0.1)
        assert rig.status(FSTREAM_PUBLIC).phase is LinkPhase.RECONNECTING
        assert peer.closed
        rig.endpoint(FSTREAM_PUBLIC).auto_ack = True
        await rig.driver.seconds(3)
        assert rig.facts(FSTREAM_PUBLIC).phase is LinkPhase.LIVE

    run(rig, scenario, ("BTCUSDT",))
    lost = [failure for link, _, failure in rig.listener.lost if link == "fstream/public"]
    assert [failure.kind for failure in lost] == [LinkFailureKind.LIST_MISMATCH]
    assert "missing" in lost[0].detail
    assert len(rig.endpoint(FSTREAM_PUBLIC).peers) == 2


def test_an_error_reply_is_fatal_whatever_it_says_and_whatever_the_connection_looked_like() -> None:
    rig = make_rig()

    async def scenario() -> None:
        await rig.driver.seconds(2)
        rig.push_canary(FSTREAM_PUBLIC)
        await rig.driver.seconds(1)
        assert state_of(rig, FSTREAM_PUBLIC) is DataState.FRESH
        old = rig.peer(FSTREAM_PUBLIC)
        old.push_text(error_text(2, "Invalid request: streams must have non-zero length", 12))
        await rig.driver.seconds(0.1)
        assert old.closed
        assert state_of(rig, FSTREAM_PUBLIC) is DataState.DISCONNECTED
        await rig.driver.seconds(3)
        assert len(rig.endpoint(FSTREAM_PUBLIC).peers) == 2

    run(rig, scenario, ("BTCUSDT",))
    lost = [failure for link, _, failure in rig.listener.lost if link == "fstream/public"]
    assert [failure.kind for failure in lost] == [LinkFailureKind.ERROR_REPLY]
    assert "code 2" in lost[0].detail


def test_a_reply_with_the_wrong_id_ends_the_link() -> None:
    rig = make_rig()

    async def scenario() -> None:
        await rig.driver.seconds(2)
        rig.peer(FSTREAM_PUBLIC).push_text(reply_text(99))
        await rig.driver.seconds(0.1)

    run(rig, scenario, ("BTCUSDT",))
    lost = [failure for link, _, failure in rig.listener.lost if link == "fstream/public"]
    assert [failure.kind for failure in lost] == [LinkFailureKind.CONTROL_MISMATCH]


@pytest.mark.parametrize(
    ("action", "kind", "code"),
    [
        (lambda peer: peer.close_peer(1008), LinkFailureKind.SERVER_CLOSE, 1008),
        (lambda peer: peer.close_peer(1000), LinkFailureKind.SERVER_CLOSE, 1000),
        (lambda peer: peer.reset_peer(), LinkFailureKind.NETWORK, 1006),
        (lambda peer: peer.eof_peer(), LinkFailureKind.NETWORK, 1006),
        (lambda peer: peer.push_binary(b"\x01\x02"), LinkFailureKind.PROTOCOL, None),
        (lambda peer: peer.push_invalid_utf8(), LinkFailureKind.PROTOCOL, 1007),
    ],
)
def test_every_way_a_connection_can_end_becomes_a_failure_and_a_new_connection(
    action: Callable[[Any], None], kind: LinkFailureKind, code: int | None
) -> None:
    rig = make_rig()

    async def scenario() -> None:
        await rig.driver.seconds(2)
        action(rig.peer(FSTREAM_PUBLIC))
        await rig.driver.seconds(0.1)
        assert rig.facts(FSTREAM_PUBLIC).phase is LinkPhase.RECONNECTING  # waiting to try again
        await rig.driver.seconds(3)
        assert len(rig.endpoint(FSTREAM_PUBLIC).peers) == 2
        assert rig.facts(FSTREAM_PUBLIC).phase is LinkPhase.LIVE

    run(rig, scenario)
    lost = [(failure, generation) for link, generation, failure in rig.listener.lost]
    assert [(failure.kind, failure.close_code) for failure, _ in lost] == [(kind, code)]
    assert lost[0][1] == 1
    assert rig.supervisor.reconnect_times() != ()
    assert rig.status(FSTREAM_PUBLIC).reconnects_1h == 1


def test_the_link_is_live_only_when_the_current_wish_is_listed_not_an_older_one() -> None:
    """The wish changes while the first listing is on its way: that listing is not enough."""
    rig = make_rig()
    silent_server(rig)

    async def scenario() -> None:
        await rig.driver.seconds(1.3)
        peer = rig.peer(FSTREAM_PUBLIC)
        assert [c.request_id for c in peer.controls] == [1, 2]  # SUBSCRIBE, LIST of the old wish
        rig.carry(["BTCUSDT"])  # the wish grows before anything was answered
        await rig.driver.seconds(1)
        assert [c.request_id for c in peer.controls] == [1, 2, 3, 4]
        peer.push_text(reply_text(1))
        peer.push_text(reply_text(2, ["!bookTicker"]))  # exactly what the first LIST asked for
        await rig.driver.seconds(0.1)
        assert rig.facts(FSTREAM_PUBLIC).phase is LinkPhase.SUBSCRIBING  # but not the new wish
        peer.push_text(reply_text(3))
        peer.push_text(reply_text(4, ["!bookTicker", "btcusdt@bookTicker", "btcusdt@depth@100ms"]))
        await rig.driver.seconds(0.1)
        assert rig.facts(FSTREAM_PUBLIC).phase is LinkPhase.LIVE

    run(rig, scenario)
    assert ("fstream/public", 1) in rig.listener.live
    assert [f for link, _, f in rig.listener.lost if link == "fstream/public"] == []


# --- what a lost link takes with it ------------------------------------------------------------


def test_what_a_lost_link_delivered_becomes_unproven_and_what_other_links_delivered_stays() -> None:
    rig = make_rig()

    async def scenario() -> None:
        await rig.driver.seconds(2)
        ms = rig.now_ms
        rig.endpoint(FSTREAM_PUBLIC).push_text(
            book_ticker_text("BTCUSDT", 5, ms, stream="!bookTicker")
        )
        rig.endpoint(FSTREAM_MARKET).push_text(rig.canary_text(FSTREAM_MARKET))
        await rig.driver.seconds(0.1)
        snapshot = rig.store.snapshot("BTCUSDT")
        assert snapshot is not None
        assert snapshot.top is not None
        assert snapshot.mark is not None
        rig.peer(FSTREAM_PUBLIC).reset_peer()
        await rig.driver.seconds(0.1)
        after = rig.store.snapshot("BTCUSDT")
        assert after is not None
        assert after.top is None  # delivered over the lost link: unproven
        assert after.mark is not None  # delivered over another link: untouched
        assert rig.store.counters.connection_downs == 1

    run(rig, scenario)


def test_a_link_that_never_connected_has_nothing_to_unprove() -> None:
    rig = make_rig()
    rig.endpoint(FSTREAM_PUBLIC).refuse_handshake(503, times=2)

    async def scenario() -> None:
        await rig.driver.seconds(10)
        assert rig.store.counters.connection_downs == 0  # two failed attempts, nothing carried

    run(rig, scenario)
    kinds = [failure.kind for link, _, failure in rig.listener.lost if link == "fstream/public"]
    assert kinds == [LinkFailureKind.SERVER_ERROR, LinkFailureKind.SERVER_ERROR]


# --- counters and status -----------------------------------------------------------------------


def test_the_status_and_the_health_of_a_link_come_from_what_it_received() -> None:
    rig = make_rig()
    rig.endpoint(FSTREAM_PUBLIC).compression = True

    async def scenario() -> None:
        await rig.driver.seconds(2)
        for _ in range(3):
            rig.push_canary(FSTREAM_PUBLIC)
        rig.endpoint(FSTREAM_PUBLIC).push_text("this is not json")
        rig.endpoint(FSTREAM_PUBLIC).push_text(text_of("unknown_mini_ticker"))
        await rig.driver.seconds(1)
        status = rig.status(FSTREAM_PUBLIC)
        assert status.phase is LinkPhase.LIVE
        assert status.compression is True
        assert status.counters.canary_frames == 3
        assert status.counters.malformed == 1
        assert status.counters.unknown == 1
        assert status.counters.control_replies == 2  # the acknowledgement and the listing
        assert status.frames == 7
        assert status.sequence_gaps == 0
        assert status.last_canary_mono_ns is not None
        assert status.streams == 3
        health = {item.connection_id: item for item in rig.supervisor.health()}
        assert set(health) == {"fstream/public", "fstream/market"}
        assert health["fstream/public"].frames == 7
        assert health["fstream/public"].state is LinkPhase.LIVE
        assert health["fstream/public"].bytes_received == status.bytes_received > 0
        assert rig.store.counters.malformed_frames == 1
        assert rig.store.counters.unknown_events == 1

    run(rig, scenario, ("BTCUSDT",))


def test_a_link_that_was_never_started_shows_closed_and_the_flags_are_empty() -> None:
    rig = make_rig()
    rig.carry(["BTCUSDT"])
    assert [item.phase for item in rig.supervisor.statuses()] == [LinkPhase.CLOSED] * 2
    assert rig.supervisor.flags() == frozenset()
    assert rig.supervisor.reconnect_times() == ()
    assert not rig.supervisor.running


def test_the_depth_events_reach_the_depth_sink_with_the_connection_they_came_over() -> None:
    rig = make_rig()

    async def scenario() -> None:
        await rig.driver.seconds(2)
        text = depth_text(
            "BTCUSD_PERP",
            rig.now_ms,
            first_id=11,
            last_id=20,
            prev_id=10,
            stream="btcusd_perp@depth@100ms",
        )
        rig.endpoint(DSTREAM_PUBLIC).push_text(text)
        await rig.driver.seconds(0.1)

    run(rig, scenario, ("BTCUSD_PERP",))
    ((event, receipt, source),) = rig.depth_events
    assert event.delta.symbol == "BTCUSD_PERP"
    assert (source.name, source.generation) == ("dstream/public", 1)
    assert receipt.mono_ns > 0


class Crashing:
    """A decoder that raises on one frame text and decodes the rest."""

    def __init__(self) -> None:
        self._inner = BinanceStreamDecoder()

    def decode(self, text: str) -> Any:
        if text == "crash":
            raise RuntimeError("boom")
        return self._inner.decode(text)


def test_the_depth_sink_can_be_chosen_after_the_supervisor_was_built() -> None:
    rig = make_rig()
    seen: list[Any] = []
    rig.supervisor.set_depth_sink(lambda event, _receipt, source: seen.append((event, source.name)))

    async def scenario() -> None:
        await rig.driver.seconds(2)
        text = depth_text(
            "BTCUSD_PERP",
            rig.now_ms,
            first_id=11,
            last_id=20,
            prev_id=10,
            stream="btcusd_perp@depth@100ms",
        )
        rig.endpoint(DSTREAM_PUBLIC).push_text(text)
        await rig.driver.seconds(0.1)

    run(rig, scenario, ("BTCUSD_PERP",))
    assert [name for _, name in seen] == ["dstream/public"]
    assert rig.depth_events == []  # the sink of the rig was replaced
    rig.supervisor.set_depth_sink(None)


def test_a_frame_that_makes_the_decoder_crash_is_counted_and_the_link_starts_over() -> None:
    rig = make_rig(decoder=Crashing())

    async def scenario() -> None:
        await rig.driver.seconds(2)
        rig.endpoint(FSTREAM_PUBLIC).push_text("crash")
        await rig.driver.seconds(0.1)
        assert rig.supervisor.crashes.count == 1
        assert HealthFlag.TASK_CRASHED in rig.supervisor.flags()
        await rig.driver.seconds(3)
        assert rig.facts(FSTREAM_PUBLIC).phase is LinkPhase.LIVE

    run(rig, scenario)
    kinds = [failure.kind for link, _, failure in rig.listener.lost if link == "fstream/public"]
    assert kinds == [LinkFailureKind.INTERNAL]
    assert "RuntimeError" in rig.supervisor.crashes.samples[0]


# --- reaping (concurrency review F7, mutant M11) -----------------------------------------------


def test_reap_returns_only_when_every_cancelled_task_has_ended() -> None:
    """A task whose clean-up takes loop turns is finished when ``_reap`` returns, not before."""
    rig = make_rig()

    async def scenario() -> None:
        await rig.driver.seconds(1)
        runner = next(iter(rig.supervisor._runners.values()))
        finished: list[str] = []

        async def slow_to_end() -> None:
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                for _ in range(3):  # clean-up that needs turns of the loop
                    await asyncio.sleep(0)
                finished.append("cleaned up")
                raise

        task = asyncio.ensure_future(slow_to_end())
        await asyncio.sleep(0)
        await runner._reap([task])
        assert task.done()
        assert finished == ["cleaned up"]

    run(rig, scenario)
