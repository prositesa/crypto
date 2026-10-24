"""The behavioural suite of the stream seam: one set of tests, every implementation (Phase 3, T2).

``StreamTransportSuite`` is a base class, not a test module. A test module subclasses it with a
name that starts with ``Test`` and implements ``make_world``; pytest then collects every ``test_*``
method below for that implementation. Today the fake (test_fake_transport.py) runs it; task T3 runs
the same class on the real WebSocket transport and a loopback server, and anything that one passes
and the other fails is a bug in one of them.

The expectations are written from the plan (task T2) and from the wire facts of 2026-10-10, never
derived from either implementation. What is NOT in here, because only one side can show it, stays in
the tests of that side: TLS, redirects, proxies, compression, memory bounds, library keepalive.

What an implementation must provide is the ``StreamWorld``: the transport under test, a server it
can reach (``target``), a target nobody listens on (``unlisted_target``, which the transport must
refuse by policy), a ``ManualClock`` that was injected into the transport, and the server-side
actions below. The server must NOT answer control messages on its own: the suite counts frames.
"""

import asyncio
import contextlib
import gc
from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable

import pytest

from trader_domain.clock import NS_PER_MS, NS_PER_S, ManualClock
from trader_domain.stream_seam import (
    CLOSE_CODE_NORMAL,
    REFUSED_CONTROL_RATE,
    REFUSED_ORIGIN,
    REFUSED_SINGLE_READER,
    CloseInfo,
    CloseInitiator,
    ControlDialect,
    ControlMethod,
    StreamClosedError,
    StreamControl,
    StreamDeadlines,
    StreamFault,
    StreamFaultClass,
    StreamFaultPhase,
    StreamFaultReason,
    StreamFrame,
    StreamRefusedError,
    StreamSession,
    StreamTarget,
    StreamTransport,
    encode_control,
)

DEADLINES = StreamDeadlines(connect_ms=5_000, close_ms=1_000)
LONG_DEADLINES = StreamDeadlines(connect_ms=60_000, close_ms=1_000)
CONNECT_ENDS_WITHIN_S = 3
HANG_GUARD_S = 20
"""A scenario that has not finished by now is hung; the guard turns a hang into a failure."""
CHINESE_STREAM = "币安人生usdt@bookTicker"
TCP_DEATH_REASONS = {StreamFaultReason.PEER_EOF, StreamFaultReason.PEER_RESET}


class StreamWorld(ABC):
    """One test's universe. See the module docstring for what the server may and may not do."""

    @property
    @abstractmethod
    def clock(self) -> ManualClock:
        """The clock that was injected into the transport."""

    @property
    @abstractmethod
    def transport(self) -> StreamTransport:
        """The transport under test, built with ``clock``."""

    @property
    @abstractmethod
    def target(self) -> StreamTarget:
        """A target the transport may connect to and a server answers on."""

    @property
    @abstractmethod
    def unlisted_target(self) -> StreamTarget:
        """A target the transport's allow-list does not contain."""

    @abstractmethod
    async def start(self) -> None:
        """Start servers (called inside the event loop of the scenario)."""

    async def stop(self) -> None:
        """Close the transport and stop the servers."""
        await self.transport.aclose()

    async def settle(self) -> None:
        """Let tasks and I/O that are already under way make progress (a few loop turns)."""
        for _ in range(5):
            await asyncio.sleep(0)

    @abstractmethod
    async def deliver_text(self, text: str) -> None:
        """The server sends a text frame on the newest connection."""

    @abstractmethod
    async def deliver_binary(self, data: bytes) -> None:
        """The server sends a binary frame on the newest connection."""

    @abstractmethod
    async def deliver_invalid_utf8_text(self) -> None:
        """The server sends a text frame whose payload is not valid UTF-8."""

    @abstractmethod
    async def peer_close(self, code: int) -> None:
        """The server sends a Close frame with ``code`` on the newest connection."""

    @abstractmethod
    async def peer_kill_tcp(self) -> None:
        """The server drops the newest connection without a Close frame (reset or FIN)."""

    @abstractmethod
    async def received_controls(self, count: int) -> list[str]:
        """Wait until the server has received ``count`` control messages on the newest connection,
        then return the texts of ALL it has received so far, in order."""

    @abstractmethod
    async def hold_connects(self) -> None:
        """From now on a connect to ``target`` hangs: the server does not answer the upgrade."""

    @abstractmethod
    async def wait_connect_held(self) -> None:
        """Return once a connect is hanging at the server (it has reached the upgrade)."""

    @abstractmethod
    def accepted_connections(self) -> int:
        """Connections the server has accepted so far on ``target``."""

    @abstractmethod
    def unlisted_hits(self) -> int:
        """Connection attempts that reached anything behind ``unlisted_target``."""


async def connect(world: StreamWorld) -> StreamSession:
    """A session on the world's target."""
    return await world.transport.connect(world.target, DEADLINES)


def subscribe(name: str, request_id: int) -> StreamControl:
    return StreamControl(ControlMethod.SUBSCRIBE, (name,), request_id)


async def fault_of(session: StreamSession) -> StreamFault:
    """The fault that the next ``receive`` raises."""
    with pytest.raises(StreamFault) as caught:
        await session.receive()
    return caught.value


class StreamTransportSuite(ABC):
    """Subclass as ``Test<Implementation>`` and implement ``make_world``."""

    @abstractmethod
    def make_world(self) -> StreamWorld:
        """A fresh world for one scenario (nothing started yet)."""

    def run_scenario(self, scenario: Callable[[StreamWorld], Awaitable[None]]) -> None:
        """Run ``scenario`` in a fresh event loop; always stop the world; collect garbage."""

        async def main() -> None:
            world = self.make_world()
            await world.start()
            try:
                async with asyncio.timeout(HANG_GUARD_S):
                    await scenario(world)
            finally:
                await world.stop()

        asyncio.run(main())
        gc.collect()

    # --- receiving ------------------------------------------------------------------------

    def test_frames_arrive_in_order_with_a_gap_free_sequence_and_nondecreasing_stamps(self) -> None:
        texts = [f'{{"n":{number}}}' for number in range(1, 9)]

        async def scenario(world: StreamWorld) -> None:
            session = await connect(world)
            frames: list[StreamFrame] = []
            for text in texts:
                await world.deliver_text(text)
                world.clock.advance_ns(2 * NS_PER_MS)
                frames.append(await session.receive())
            assert [frame.text for frame in frames] == texts
            assert [frame.sequence for frame in frames] == [1, 2, 3, 4, 5, 6, 7, 8]
            monotonic = [frame.received_mono_ns for frame in frames]
            wall = [frame.received_utc_ns for frame in frames]
            assert monotonic == sorted(monotonic)
            assert wall == sorted(wall)
            assert monotonic[-1] > monotonic[0]

        self.run_scenario(scenario)

    def test_stamps_come_from_the_injected_clock_each_from_its_own_reading(self) -> None:
        async def scenario(world: StreamWorld) -> None:
            session = await connect(world)
            await world.deliver_text("first")
            world.clock.advance_ns(7 * NS_PER_S)
            expected_mono = world.clock.monotonic_ns()
            expected_utc = world.clock.now_utc_ns()
            first = await session.receive()
            assert (first.received_mono_ns, first.received_utc_ns) == (expected_mono, expected_utc)
            # The wall clock steps; the monotonic reading does not (an operator fixing the clock).
            await world.deliver_text("second")
            world.clock.step_utc_ns(3600 * NS_PER_S)
            second = await session.receive()
            assert second.received_mono_ns == expected_mono
            assert second.received_utc_ns == expected_utc + 3600 * NS_PER_S

        self.run_scenario(scenario)

    def test_the_counters_follow_the_frames_handed_out(self) -> None:
        texts = ["a", '{"s":"币安人生usdt"}', "ccc"]

        async def scenario(world: StreamWorld) -> None:
            session = await connect(world)
            assert (session.frames_received, session.bytes_received) == (0, 0)
            frames = []
            for text in texts:
                await world.deliver_text(text)
                frames.append(await session.receive())
            assert session.frames_received == 3
            assert session.bytes_received == sum(len(text.encode("utf-8")) for text in texts)
            assert [frame.size_bytes for frame in frames] == [len(t.encode("utf-8")) for t in texts]
            assert isinstance(session.negotiated_compression, bool)

        self.run_scenario(scenario)

    def test_a_cancelled_receive_loses_and_duplicates_nothing(self) -> None:
        texts = [f"message-{number}" for number in range(12)]

        async def scenario(world: StreamWorld) -> None:
            session = await connect(world)
            # Cancel while nothing is there to receive: a blocked receive, then a clean one.
            blocked = asyncio.create_task(session.receive())
            await world.settle()
            blocked.cancel()
            with pytest.raises(asyncio.CancelledError):
                await blocked
            for text in texts:
                await world.deliver_text(text)
            got: list[StreamFrame] = []
            rounds = 0
            while len(got) < len(texts):
                task = asyncio.create_task(session.receive())
                for _ in range(rounds % 3):
                    await asyncio.sleep(0)
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    got.append(await task)
                rounds += 1
            assert [frame.text for frame in got] == texts
            assert [frame.sequence for frame in got] == list(range(1, len(texts) + 1))
            assert session.frames_received == len(texts)

        self.run_scenario(scenario)

    # --- control messages -----------------------------------------------------------------

    def test_send_control_puts_exactly_the_encoded_text_on_the_wire(self) -> None:
        controls = [
            subscribe("btcusdt@bookTicker", 1),
            StreamControl(ControlMethod.SUBSCRIBE, (CHINESE_STREAM, "!markPrice@arr@1s"), 2),
            StreamControl(ControlMethod.UNSUBSCRIBE, ("btcusdt@bookTicker",), 3),
            StreamControl(ControlMethod.LIST_SUBSCRIPTIONS, (), 4),
        ]

        async def scenario(world: StreamWorld) -> None:
            session = await connect(world)
            for control in controls:
                await session.send_control(control)  # four at one instant: all allowed
            received = await world.received_controls(len(controls))
            assert received == [encode_control(control) for control in controls]
            assert received[0] == '{"method":"SUBSCRIBE","params":["btcusdt@bookTicker"],"id":1}'
            assert received[1] == (
                '{"method":"SUBSCRIBE","params":["币安人生usdt@bookTicker","!markPrice@arr@1s"],"id":2}'
            )
            assert received[3] == '{"method":"LIST_SUBSCRIPTIONS","id":4}'

        self.run_scenario(scenario)

    def test_send_control_puts_the_bybit_and_okx_dialects_on_the_wire(self) -> None:
        """Multi-venue plan MV5: a Bybit or OKX control goes out in its own dialect, never
        re-encoded as a Binance one (the review of MV5 found the WebSocket session doing that).
        The texts are the shapes the venues answered in the keyless capture of 2026-10-15, with
        the decimal ids this seam writes; which route a dialect may use is task MV12's."""
        controls = [
            StreamControl(ControlMethod.SUBSCRIBE, ("tickers.BTCUSDT",), 1, ControlDialect.BYBIT),
            StreamControl(ControlMethod.PING, (), 2, ControlDialect.BYBIT),
            StreamControl(
                ControlMethod.SUBSCRIBE, ("tickers:BTC-USDT-SWAP",), 3, ControlDialect.OKX
            ),
            StreamControl(ControlMethod.PING, (), 4, ControlDialect.OKX),
        ]

        async def scenario(world: StreamWorld) -> None:
            session = await connect(world)
            for control in controls:
                await session.send_control(control)  # four at one instant: all allowed
            received = await world.received_controls(len(controls))
            assert received == [encode_control(control) for control in controls]
            assert received == [
                '{"op":"subscribe","req_id":"1","args":["tickers.BTCUSDT"]}',
                '{"op":"ping"}',
                (
                    '{"id":"3","op":"subscribe","args":[{"channel":"tickers",'
                    '"instId":"BTC-USDT-SWAP"}]}'
                ),
                "ping",
            ]

        self.run_scenario(scenario)

    def test_send_control_puts_the_kraken_dialect_on_the_wire(self) -> None:
        """Kraken plan KR4: a Kraken control goes out in its own dialect, one feed and its
        products per frame, no request id (DOC "Subscribe request"; the frames the keyless probe
        of 2026-10-16 sent). Kraken has no PING message: its Ping frames are the library's."""
        controls = [
            StreamControl(ControlMethod.SUBSCRIBE, ("heartbeat",), 1, ControlDialect.KRAKEN),
            StreamControl(
                ControlMethod.SUBSCRIBE,
                ("book:PF_XBTUSD", "book:PF_ETHUSD"),
                2,
                ControlDialect.KRAKEN,
            ),
            StreamControl(
                ControlMethod.UNSUBSCRIBE, ("ticker_lite:PF_ALGOUSD",), 3, ControlDialect.KRAKEN
            ),
        ]

        async def scenario(world: StreamWorld) -> None:
            session = await connect(world)
            for control in controls:
                await session.send_control(control)
            received = await world.received_controls(len(controls))
            assert received == [encode_control(control) for control in controls]
            assert received == [
                '{"event":"subscribe","feed":"heartbeat"}',
                '{"event":"subscribe","feed":"book","product_ids":["PF_XBTUSD","PF_ETHUSD"]}',
                '{"event":"unsubscribe","feed":"ticker_lite","product_ids":["PF_ALGOUSD"]}',
            ]

        self.run_scenario(scenario)

    def test_the_fifth_control_in_one_second_is_refused_sends_nothing_and_the_window_reopens(
        self,
    ) -> None:
        async def scenario(world: StreamWorld) -> None:
            session = await connect(world)
            sent = [subscribe(f"s{number}usdt@bookTicker", number) for number in range(1, 5)]
            for control in sent:
                await session.send_control(control)
            fifth = subscribe("s5usdt@bookTicker", 5)
            with pytest.raises(StreamRefusedError) as caught:
                await session.send_control(fifth)
            assert caught.value.rule == REFUSED_CONTROL_RATE
            world.clock.advance_ns(NS_PER_S - 1)
            with pytest.raises(StreamRefusedError):
                await session.send_control(fifth)
            world.clock.advance_ns(1)  # exactly one second after the first frame
            sixth = subscribe("s6usdt@bookTicker", 6)
            await session.send_control(sixth)
            # Frames arrive in order: had a refused frame leaked, it would stand before the sixth.
            received = await world.received_controls(5)
            assert received == [encode_control(control) for control in [*sent, sixth]]

        self.run_scenario(scenario)

    def test_the_control_rate_limit_is_per_session(self) -> None:
        async def scenario(world: StreamWorld) -> None:
            first = await connect(world)
            second = await connect(world)
            for number in range(4):
                await first.send_control(subscribe(f"a{number}usdt@bookTicker", number + 1))
            with pytest.raises(StreamRefusedError):
                await first.send_control(subscribe("a4usdt@bookTicker", 5))
            for number in range(4):
                await second.send_control(subscribe(f"b{number}usdt@bookTicker", number + 1))
            with pytest.raises(StreamRefusedError):
                await second.send_control(subscribe("b4usdt@bookTicker", 5))

        self.run_scenario(scenario)

    # --- the way a connection ends --------------------------------------------------------

    @pytest.mark.parametrize("code", [1000, 1001, 1008, 1011, 4001])
    def test_receive_after_a_peer_close_raises_server_close_with_the_code_every_time(
        self, code: int
    ) -> None:
        async def scenario(world: StreamWorld) -> None:
            session = await connect(world)
            await world.peer_close(code)
            for _ in range(2):
                fault = await fault_of(session)
                assert fault.phase is StreamFaultPhase.LIVE
                assert fault.fault_class is StreamFaultClass.SERVER_CLOSE
                assert fault.reason is StreamFaultReason.SERVER_CLOSE_CODE
                assert fault.close_code == code
            with pytest.raises(StreamClosedError):
                await session.send_control(subscribe("btcusdt@bookTicker", 1))

        self.run_scenario(scenario)

    def test_frames_sent_before_a_peer_close_are_delivered_before_the_fault(self) -> None:
        async def scenario(world: StreamWorld) -> None:
            session = await connect(world)
            await world.deliver_text("one")
            await world.deliver_text("two")
            await world.peer_close(CLOSE_CODE_NORMAL)
            assert (await session.receive()).text == "one"
            assert (await session.receive()).text == "two"
            assert (await fault_of(session)).reason is StreamFaultReason.SERVER_CLOSE_CODE

        self.run_scenario(scenario)

    def test_receive_after_tcp_death_is_peer_eof_or_peer_reset_every_time(self) -> None:
        async def scenario(world: StreamWorld) -> None:
            session = await connect(world)
            await world.peer_kill_tcp()
            for _ in range(2):
                fault = await fault_of(session)
                assert fault.fault_class is StreamFaultClass.RESET
                assert fault.reason in TCP_DEATH_REASONS
                assert fault.phase is StreamFaultPhase.LIVE
            with pytest.raises(StreamClosedError):
                await session.send_control(subscribe("btcusdt@bookTicker", 1))

        self.run_scenario(scenario)

    def test_a_binary_frame_is_a_bad_frame_fault_never_skipped_and_ends_the_session(self) -> None:
        async def scenario(world: StreamWorld) -> None:
            session = await connect(world)
            await world.deliver_text("before")
            await world.deliver_binary(b"\x00\x01\x02")
            await world.deliver_text("after")
            assert (await session.receive()).text == "before"
            for _ in range(2):  # the fault is sticky: "after" is never delivered
                fault = await fault_of(session)
                assert fault.phase is StreamFaultPhase.LIVE
                assert fault.fault_class is StreamFaultClass.PROTOCOL
                assert fault.reason is StreamFaultReason.BAD_FRAME
            with pytest.raises(StreamClosedError):
                await session.send_control(subscribe("btcusdt@bookTicker", 1))

        self.run_scenario(scenario)

    def test_a_text_frame_that_is_not_utf8_is_a_bad_frame_fault(self) -> None:
        async def scenario(world: StreamWorld) -> None:
            session = await connect(world)
            await world.deliver_invalid_utf8_text()
            fault = await fault_of(session)
            assert fault.fault_class is StreamFaultClass.PROTOCOL
            assert fault.reason is StreamFaultReason.BAD_FRAME

        self.run_scenario(scenario)

    # --- closing --------------------------------------------------------------------------

    def test_close_is_idempotent_returns_close_info_and_the_session_is_then_closed(self) -> None:
        async def scenario(world: StreamWorld) -> None:
            session = await connect(world)
            first = await session.close()
            assert isinstance(first, CloseInfo)
            assert first == CloseInfo(CLOSE_CODE_NORMAL, CloseInitiator.LOCAL, clean=True)
            assert await session.close() == first
            assert await session.close() == first
            with pytest.raises(StreamClosedError):
                await session.send_control(subscribe("btcusdt@bookTicker", 1))
            with pytest.raises(StreamClosedError):
                await session.receive()

        self.run_scenario(scenario)

    def test_close_abort_close_returns_the_first_close_info_unchanged(self) -> None:
        async def scenario(world: StreamWorld) -> None:
            session = await connect(world)
            first = await session.close()
            session.abort()  # after a close, an abort changes nothing (mutant K07 of the review)
            assert await session.close() == first
            assert first == CloseInfo(CLOSE_CODE_NORMAL, CloseInitiator.LOCAL, clean=True)

        self.run_scenario(scenario)

    def test_close_after_a_peer_close_reports_the_peers_code(self) -> None:
        async def scenario(world: StreamWorld) -> None:
            session = await connect(world)
            await world.peer_close(1001)
            await fault_of(session)
            info = await session.close()
            assert info == CloseInfo(1001, CloseInitiator.PEER, clean=True)
            assert await session.close() == info

        self.run_scenario(scenario)

    def test_abort_is_idempotent_synchronous_and_never_raises(self) -> None:
        async def scenario(world: StreamWorld) -> None:
            session = await connect(world)
            session.abort()
            session.abort()
            session.abort()
            info = await session.close()
            assert info.initiator is CloseInitiator.LOCAL
            assert info.clean is False
            assert await session.close() == info
            session.abort()
            with pytest.raises(StreamClosedError):
                await session.send_control(subscribe("btcusdt@bookTicker", 1))
            with pytest.raises(StreamClosedError):
                await session.receive()

        self.run_scenario(scenario)

    def test_abort_after_the_peer_ended_the_connection_changes_nothing(self) -> None:
        async def scenario(world: StreamWorld) -> None:
            session = await connect(world)
            await world.peer_close(1008)
            first = await fault_of(session)
            session.abort()
            session.abort()
            second = await fault_of(session)
            assert (first.reason, first.close_code) == (second.reason, second.close_code)

        self.run_scenario(scenario)

    def test_abort_ends_a_waiting_receive_with_local_close_and_a_new_receive_is_closed(
        self,
    ) -> None:
        async def scenario(world: StreamWorld) -> None:
            session = await connect(world)
            waiting = asyncio.create_task(session.receive())
            await world.settle()
            session.abort()
            with pytest.raises(StreamFault) as caught:
                await waiting
            assert caught.value.reason is StreamFaultReason.LOCAL_CLOSE
            assert caught.value.phase is StreamFaultPhase.CLOSE
            with pytest.raises(StreamClosedError):
                await session.receive()

        self.run_scenario(scenario)

    # --- the transport --------------------------------------------------------------------

    def test_an_unlisted_origin_is_refused_before_any_io(self) -> None:
        async def scenario(world: StreamWorld) -> None:
            with pytest.raises(StreamRefusedError) as caught:
                await world.transport.connect(world.unlisted_target, DEADLINES)
            assert caught.value.rule == REFUSED_ORIGIN
            assert world.unlisted_hits() == 0
            assert world.accepted_connections() == 0

        self.run_scenario(scenario)

    def test_connecting_twice_gives_two_independent_sessions(self) -> None:
        async def scenario(world: StreamWorld) -> None:
            first = await connect(world)
            second = await connect(world)
            assert first is not second
            assert world.accepted_connections() == 2
            await world.deliver_text("for the newest")
            assert (await second.receive()).sequence == 1
            assert first.frames_received == 0

        self.run_scenario(scenario)

    def test_aclose_aborts_every_session_and_refuses_later_connects(self) -> None:
        async def scenario(world: StreamWorld) -> None:
            first = await connect(world)
            second = await connect(world)
            waiting = asyncio.create_task(first.receive())
            await world.settle()
            await world.transport.aclose()
            await world.transport.aclose()
            with pytest.raises(StreamFault) as caught:
                await waiting
            assert caught.value.reason is StreamFaultReason.LOCAL_CLOSE
            for session in (first, second):
                with pytest.raises(StreamClosedError):
                    await session.send_control(subscribe("btcusdt@bookTicker", 1))
                with pytest.raises(StreamClosedError):
                    await session.receive()
            with pytest.raises(StreamClosedError):
                await world.transport.connect(world.target, DEADLINES)

        self.run_scenario(scenario)

    # --- one reader, a connect that is still under way -----------------------------------

    def test_a_second_receive_while_one_waits_is_refused_and_the_first_is_undisturbed(self) -> None:
        async def scenario(world: StreamWorld) -> None:
            session = await connect(world)
            first = asyncio.create_task(session.receive())
            await world.settle()
            with pytest.raises(StreamRefusedError) as caught:
                await session.receive()
            assert caught.value.rule == REFUSED_SINGLE_READER
            await world.deliver_text("for the first reader")
            assert (await first).text == "for the first reader"
            assert session.frames_received == 1
            # the refusal left no trace: the next receive works, one at a time
            await world.deliver_text("second")
            assert (await session.receive()).sequence == 2

        self.run_scenario(scenario)

    def test_the_reader_slot_is_free_again_after_a_cancelled_receive(self) -> None:
        async def scenario(world: StreamWorld) -> None:
            session = await connect(world)
            waiting = asyncio.create_task(session.receive())
            await world.settle()
            waiting.cancel()
            with pytest.raises(asyncio.CancelledError):
                await waiting
            await world.deliver_text("after the cancel")
            assert (await session.receive()).text == "after the cancel"

        self.run_scenario(scenario)

    def test_aclose_ends_a_connect_that_is_still_under_way_with_stream_closed(self) -> None:
        async def scenario(world: StreamWorld) -> None:
            await world.hold_connects()
            pending = asyncio.create_task(world.transport.connect(world.target, LONG_DEADLINES))
            await world.wait_connect_held()
            await world.transport.aclose()
            async with asyncio.timeout(CONNECT_ENDS_WITHIN_S):  # far below the 60 s deadline
                with pytest.raises(StreamClosedError):
                    await pending
            with pytest.raises(StreamClosedError):
                await world.transport.connect(world.target, DEADLINES)

        self.run_scenario(scenario)

    def test_a_caller_that_cancels_its_connect_gets_a_cancellation_not_a_closed_error(self) -> None:
        async def scenario(world: StreamWorld) -> None:
            await world.hold_connects()
            pending = asyncio.create_task(world.transport.connect(world.target, LONG_DEADLINES))
            await world.wait_connect_held()
            pending.cancel()
            with pytest.raises(asyncio.CancelledError):
                await pending
            await world.transport.aclose()  # nothing is left under way: this returns at once

        self.run_scenario(scenario)
