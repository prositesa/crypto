"""FakeStreamTransport: the shared behavioural suite, then the behaviours only the fake has.

``TestFakeTransport`` runs every test of ``StreamTransportSuite`` on the fake (task T3 runs the same
class on the real WebSocket transport). The tests after it pin what hub tests rely on the fake for:
the exchange-like acknowledgements, scripted handshake failures, stalls, ceilings and the server
cap. Texts are SYNTHETIC (worded after the captured control replies of 2026-10-10).
"""

import asyncio
import gc
import json
from collections.abc import Awaitable

import pytest

from tests.contract.stream.fakes import (
    DEFAULT_MAX_SESSIONS,
    FakeEndpoint,
    FakeStreamSession,
    FakeStreamTransport,
)
from tests.contract.stream.suite import (
    DEADLINES,
    StreamTransportSuite,
    StreamWorld,
    subscribe,
)
from trader_domain.clock import NS_PER_MS, NS_PER_S, ManualClock
from trader_domain.stream_seam import (
    CLOSE_CODE_ABNORMAL,
    CLOSE_CODE_NORMAL,
    REFUSED_ORIGIN,
    REFUSED_SESSION_CEILING,
    ControlMethod,
    StreamClosedError,
    StreamControl,
    StreamFault,
    StreamFaultClass,
    StreamFaultPhase,
    StreamFaultReason,
    StreamRefusedError,
    StreamRoute,
    StreamSession,
    StreamTarget,
    StreamTransport,
)

START_UTC_NS = 1_791_619_681_137 * NS_PER_MS
START_MONO_NS = 5 * NS_PER_S
TARGET = StreamTarget("wss://fstream.example.test", StreamRoute.PUBLIC)
MARKET_TARGET = StreamTarget("wss://fstream.example.test", StreamRoute.MARKET)


def run[T](coroutine: Awaitable[T]) -> T:
    """Run a coroutine to completion in a fresh event loop, then collect garbage."""

    async def wrapper() -> T:
        return await coroutine

    result = asyncio.run(wrapper())
    gc.collect()
    return result


class FakeWorld(StreamWorld):
    """The suite's world on the fake: one scripted endpoint that never answers by itself."""

    def __init__(self) -> None:
        self._clock = ManualClock(START_UTC_NS, start_monotonic_ns=START_MONO_NS)
        self._transport = FakeStreamTransport(self._clock)
        self._target = TARGET
        self._unlisted = StreamTarget("wss://elsewhere.example.test", StreamRoute.PUBLIC)
        self.endpoint = self._transport.endpoint(self._target)
        self.endpoint.auto_ack = False  # the suite counts frames: no acknowledgements

    async def start(self) -> None:
        """Nothing to start: the fake has no server."""

    @property
    def clock(self) -> ManualClock:
        return self._clock

    @property
    def transport(self) -> StreamTransport:
        return self._transport

    @property
    def target(self) -> StreamTarget:
        return self._target

    @property
    def unlisted_target(self) -> StreamTarget:
        return self._unlisted

    async def deliver_text(self, text: str) -> None:
        self.endpoint.latest.push_text(text)

    async def deliver_binary(self, data: bytes) -> None:
        self.endpoint.latest.push_binary(data)

    async def deliver_invalid_utf8_text(self) -> None:
        self.endpoint.latest.push_invalid_utf8()

    async def peer_close(self, code: int) -> None:
        self.endpoint.latest.close_peer(code)

    async def peer_kill_tcp(self) -> None:
        self.endpoint.latest.reset_peer()

    async def received_controls(self, count: int) -> list[str]:
        wire = self.endpoint.latest.wire
        assert len(wire) >= count
        return list(wire)

    async def hold_connects(self) -> None:
        self.endpoint.stall()

    async def wait_connect_held(self) -> None:
        await self.settle()
        assert self.endpoint.connect_attempts >= 1  # the connect reached the stalled endpoint

    def accepted_connections(self) -> int:
        return len(self.endpoint.peers)

    def unlisted_hits(self) -> int:
        return self._transport.connect_attempts - self.endpoint.connect_attempts


class TestFakeTransport(StreamTransportSuite):
    def make_world(self) -> StreamWorld:
        return FakeWorld()


def make_transport(**options: int) -> tuple[FakeStreamTransport, FakeEndpoint, ManualClock]:
    clock = ManualClock(START_UTC_NS, start_monotonic_ns=START_MONO_NS)
    transport = FakeStreamTransport(clock, **options)
    return transport, transport.endpoint(TARGET), clock


# --- the fake is a StreamTransport and a StreamSession ---------------------------------------


def test_the_fake_satisfies_the_protocols() -> None:
    transport, _, _ = make_transport()
    as_protocol: StreamTransport = transport

    async def go() -> None:
        session: StreamSession = await as_protocol.connect(TARGET, DEADLINES)
        assert isinstance(session, FakeStreamSession)
        assert (session.frames_received, session.bytes_received) == (0, 0)
        assert session.negotiated_compression is False
        await as_protocol.aclose()

    run(go())


# --- acknowledgements like the exchange's ----------------------------------------------------


def test_auto_ack_answers_everything_even_invalid_names_and_list_returns_the_set() -> None:
    transport, endpoint, _ = make_transport()
    names = ("btcusdt@bookTicker", "BTCUSDT@BOOKTICKER", "doesnotexist", "!bogus@@")

    async def go() -> list[str]:
        session = await connect_to(transport)
        await session.send_control(StreamControl(ControlMethod.SUBSCRIBE, names, 1))
        await session.send_control(StreamControl(ControlMethod.LIST_SUBSCRIPTIONS, (), 2))
        await session.send_control(
            StreamControl(ControlMethod.UNSUBSCRIBE, ("doesnotexist", "never-subscribed"), 3)
        )
        await session.send_control(StreamControl(ControlMethod.LIST_SUBSCRIPTIONS, (), 4))
        return [(await session.receive()).text for _ in range(4)]

    replies = run(go())
    assert replies[0] == '{"result":null,"id":1}'
    assert json.loads(replies[1]) == {"result": list(names), "id": 2}
    assert replies[2] == '{"result":null,"id":3}'
    assert json.loads(replies[3]) == {"result": [n for n in names if n != "doesnotexist"], "id": 4}
    assert endpoint.latest.subscriptions == [n for n in names if n != "doesnotexist"]


async def connect_to(
    transport: FakeStreamTransport, target: StreamTarget = TARGET
) -> FakeStreamSession:
    return await transport.connect(target, DEADLINES)


def test_a_duplicate_name_is_subscribed_once() -> None:
    transport, endpoint, _ = make_transport()

    async def go() -> None:
        session = await connect_to(transport)
        await session.send_control(
            StreamControl(ControlMethod.SUBSCRIBE, ("a@bookTicker", "a@bookTicker"), 1)
        )

    run(go())
    assert endpoint.latest.subscriptions == ["a@bookTicker"]


def test_a_mute_server_never_answers() -> None:
    transport, endpoint, _ = make_transport()
    endpoint.auto_ack = False

    async def go() -> None:
        session = await connect_to(transport)
        await session.send_control(subscribe("btcusdt@bookTicker", 1))
        waiting = asyncio.create_task(session.receive())
        for _ in range(5):
            await asyncio.sleep(0)
        assert not waiting.done()
        waiting.cancel()
        with pytest.raises(asyncio.CancelledError):
            await waiting

    run(go())
    assert endpoint.latest.wire == ['{"method":"SUBSCRIBE","params":["btcusdt@bookTicker"],"id":1}']


def test_silent_accept_acknowledges_a_misrouted_name_and_delivers_nothing() -> None:
    transport, endpoint, _ = make_transport()
    endpoint.serve_on_subscribe("btcusdt@bookTicker", '{"e":"bookTicker","s":"BTCUSDT"}')

    async def go() -> list[str]:
        session = await connect_to(transport)
        await session.send_control(subscribe("btcusdt@bookTicker", 1))
        await session.send_control(subscribe("btcusdt@kline_1m", 2))  # wrong route: silent
        texts = [(await session.receive()).text for _ in range(3)]
        endpoint.silent_accept()
        await session.send_control(subscribe("ethusdt@bookTicker", 3))
        texts.append((await session.receive()).text)
        waiting = asyncio.create_task(session.receive())
        for _ in range(5):
            await asyncio.sleep(0)
        assert not waiting.done()
        waiting.cancel()
        with pytest.raises(asyncio.CancelledError):
            await waiting
        return texts

    assert run(go()) == [
        '{"result":null,"id":1}',
        '{"e":"bookTicker","s":"BTCUSDT"}',  # data follows the acknowledgement of its stream
        '{"result":null,"id":2}',
        '{"result":null,"id":3}',
    ]


def test_the_server_cap_answers_with_error_code_4_and_closes_with_1008() -> None:
    transport, endpoint, _ = make_transport()
    endpoint.max_streams = 3

    async def go() -> tuple[list[str], StreamFault]:
        session = await connect_to(transport)
        await session.send_control(
            StreamControl(ControlMethod.SUBSCRIBE, ("a@bookTicker", "b@bookTicker"), 1)
        )
        await session.send_control(
            StreamControl(ControlMethod.SUBSCRIBE, ("c@bookTicker", "d@bookTicker"), 2)
        )
        texts = [(await session.receive()).text for _ in range(2)]
        with pytest.raises(StreamFault) as caught:
            await session.receive()
        return texts, caught.value

    texts, fault = run(go())
    assert texts[0] == '{"result":null,"id":1}'
    assert json.loads(texts[1]) == {"error": {"code": 4, "msg": "Too many subscriptions"}, "id": 2}
    assert (fault.reason, fault.close_code) == (StreamFaultReason.SERVER_CLOSE_CODE, 1008)
    assert endpoint.latest.subscriptions == ["a@bookTicker", "b@bookTicker"]


# --- connect-time scripts ----------------------------------------------------------------------


def test_scripted_handshake_refusals_come_in_order_then_the_connect_succeeds() -> None:
    transport, endpoint, _ = make_transport()
    endpoint.refuse_handshake(429, retry_after_s=30)
    endpoint.refuse_handshake(418, retry_after_s=120)
    endpoint.refuse_handshake(403)
    endpoint.refuse_handshake(301)

    async def go() -> list[StreamFault]:
        faults = []
        for _ in range(4):
            with pytest.raises(StreamFault) as caught:
                await connect_to(transport)
            faults.append(caught.value)
        await connect_to(transport)
        return faults

    faults = run(go())
    assert [(f.http_status, f.retry_after_s) for f in faults] == [
        (429, 30),
        (418, 120),
        (403, None),
        (301, None),
    ]
    assert [f.reason for f in faults] == [
        StreamFaultReason.HTTP_STATUS,
        StreamFaultReason.HTTP_STATUS,
        StreamFaultReason.HTTP_STATUS,
        StreamFaultReason.REDIRECT_REFUSED,
    ]
    assert all(
        (f.phase, f.fault_class) == (StreamFaultPhase.HANDSHAKE, StreamFaultClass.REFUSED)
        for f in faults
    )
    assert endpoint.connect_attempts == 5
    assert len(endpoint.peers) == 1


def test_a_refusal_with_times_none_lasts_until_cleared() -> None:
    transport, endpoint, _ = make_transport()
    endpoint.refuse_handshake(503, times=None)

    async def go() -> None:
        for _ in range(3):
            with pytest.raises(StreamFault):
                await connect_to(transport)
        endpoint.clear_failures()
        await connect_to(transport)

    run(go())
    assert endpoint.connect_attempts == 4


def test_a_scripted_fault_is_raised_fresh_each_time() -> None:
    transport, endpoint, _ = make_transport()
    fault = StreamFault(
        StreamFaultPhase.CONNECT, StreamFaultClass.TIMEOUT, StreamFaultReason.OPEN_TIMEOUT, "slow"
    )
    endpoint.fail_connect(fault, times=2)

    async def go() -> list[StreamFault]:
        raised = []
        for _ in range(2):
            with pytest.raises(StreamFault) as caught:
                await connect_to(transport)
            raised.append(caught.value)
        return raised

    first, second = run(go())
    assert first is not second
    assert first is not fault
    assert (first.reason, first.detail) == (second.reason, second.detail) == (fault.reason, "slow")


def test_a_stalled_connect_hangs_until_released() -> None:
    transport, endpoint, _ = make_transport()
    endpoint.stall()

    async def go() -> None:
        pending = asyncio.create_task(connect_to(transport))
        for _ in range(5):
            await asyncio.sleep(0)
        assert not pending.done()
        endpoint.release()
        session = await pending
        assert isinstance(session, FakeStreamSession)

    run(go())
    assert endpoint.connect_attempts == 1


def test_a_stalled_connect_ends_with_closed_when_the_transport_is_closed() -> None:
    transport, endpoint, _ = make_transport()
    endpoint.stall()

    async def go() -> None:
        pending = asyncio.create_task(connect_to(transport))
        for _ in range(5):
            await asyncio.sleep(0)
        await transport.aclose()
        with pytest.raises(StreamClosedError):
            await pending

    run(go())
    assert endpoint.peers == []


def test_a_stalled_connect_can_be_cancelled_without_leaving_a_session() -> None:
    transport, endpoint, _ = make_transport()
    endpoint.stall()

    async def go() -> None:
        pending = asyncio.create_task(connect_to(transport))
        for _ in range(5):
            await asyncio.sleep(0)
        pending.cancel()
        with pytest.raises(asyncio.CancelledError):
            await pending

    run(go())
    assert endpoint.peers == []
    assert list(transport.live_sessions) == []


# --- policy and ceilings -----------------------------------------------------------------------


def test_the_scripted_targets_are_the_allow_list_and_a_refusal_counts_no_attempt() -> None:
    transport, endpoint, _ = make_transport()

    async def go() -> None:
        with pytest.raises(StreamRefusedError) as caught:
            await connect_to(transport, MARKET_TARGET)  # same origin, other route: not scripted
        assert caught.value.rule == REFUSED_ORIGIN
        transport.endpoint(MARKET_TARGET)
        await connect_to(transport, MARKET_TARGET)

    run(go())
    assert endpoint.connect_attempts == 0
    assert transport.connect_attempts == 1


def test_the_session_ceiling_counts_live_sessions_only() -> None:
    transport, endpoint, _ = make_transport(max_sessions=2)

    async def go() -> None:
        first = await connect_to(transport)
        await connect_to(transport)
        with pytest.raises(StreamRefusedError) as caught:
            await connect_to(transport)
        assert caught.value.rule == REFUSED_SESSION_CEILING
        await first.close()
        await connect_to(transport)

    run(go())
    assert endpoint.connect_attempts == 3
    assert len(transport.sessions) == 3


def test_the_default_ceiling_is_the_engineering_bound_of_eight() -> None:
    assert DEFAULT_MAX_SESSIONS == 8
    transport, _, _ = make_transport()

    async def go() -> None:
        for _ in range(8):
            await connect_to(transport)
        with pytest.raises(StreamRefusedError):
            await connect_to(transport)

    run(go())


# --- stamps, ends and the server's view --------------------------------------------------------


def test_a_frame_is_stamped_when_it_is_received_not_when_it_is_pushed() -> None:
    transport, endpoint, clock = make_transport()

    async def go() -> None:
        session = await connect_to(transport)
        endpoint.push_text("pushed early")
        clock.advance_ns(40 * NS_PER_MS)
        frame = await session.receive()
        assert frame.received_mono_ns == START_MONO_NS + 40 * NS_PER_MS
        assert frame.received_utc_ns == START_UTC_NS + 40 * NS_PER_MS

    run(go())


def test_a_push_after_the_server_ended_the_connection_is_a_test_error() -> None:
    transport, endpoint, _ = make_transport()

    async def go() -> None:
        await connect_to(transport)
        endpoint.close_peer()
        with pytest.raises(RuntimeError, match="already ended"):
            endpoint.push_text("too late")
        with pytest.raises(RuntimeError, match="already ended"):
            endpoint.close_peer(1001)

    run(go())


def test_a_push_after_the_client_closed_is_lost_and_counted() -> None:
    transport, endpoint, _ = make_transport()

    async def go() -> None:
        session = await connect_to(transport)
        session.abort()
        endpoint.push_text("lost")
        endpoint.push_text("lost too")

    run(go())
    assert endpoint.latest.dropped_pushes == 2


def test_close_peer_defaults_to_1000_and_a_reset_is_reported_as_abnormal() -> None:
    transport, endpoint, _ = make_transport()

    async def go() -> tuple[StreamFault, StreamFault]:
        first = await connect_to(transport)
        endpoint.close_peer()
        with pytest.raises(StreamFault) as closed:
            await first.receive()
        second = await connect_to(transport)
        endpoint.reset_peer()
        with pytest.raises(StreamFault) as reset:
            await second.receive()
        return closed.value, reset.value

    closed, reset = run(go())
    assert closed.close_code == CLOSE_CODE_NORMAL
    assert (reset.reason, reset.close_code) == (StreamFaultReason.PEER_RESET, CLOSE_CODE_ABNORMAL)


def test_a_reconnect_makes_a_new_peer_and_the_control_log_spans_all_of_them() -> None:
    transport, endpoint, clock = make_transport()

    async def go() -> None:
        first = await connect_to(transport)
        await first.send_control(subscribe("a@bookTicker", 1))
        first.abort()
        clock.advance_ns(NS_PER_S)
        second = await connect_to(transport)
        await second.send_control(subscribe("b@bookTicker", 1))

    run(go())
    assert len(endpoint.peers) == 2
    assert endpoint.latest is endpoint.peers[1]
    assert [c.params for c in endpoint.control_log] == [("a@bookTicker",), ("b@bookTicker",)]


def test_there_is_no_newest_connection_before_the_first_connect() -> None:
    _, endpoint, _ = make_transport()
    with pytest.raises(RuntimeError, match="no connection"):
        endpoint.push_text("nobody listens")


def test_a_closed_session_frees_its_slot_and_a_fault_does_too() -> None:
    transport, _, _ = make_transport()

    async def go() -> None:
        first = await connect_to(transport)
        second = await connect_to(transport)
        assert len(list(transport.live_sessions)) == 2
        await first.close()
        assert list(transport.live_sessions) == [second]
        second.peer.reset_peer()
        with pytest.raises(StreamFault):
            await second.receive()
        assert list(transport.live_sessions) == []

    run(go())
