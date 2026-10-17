"""The WebSocket stream transport against loopback servers (Phase 3, task T3): a live connection.

How a connection ends (a FIN, a TCP reset, a protocol violation by the server), how a message that
arrives in pieces is one frame, how ``close`` and ``abort`` end a session even when the peer never
answers or the caller is cancelled, how flow control bounds a consumer that does not read, how
``aclose`` leaves no session and no socket behind, and what the library logs. The shared behavioural
suite and the upgrade are in test_ws_transport.py. Texts are SYNTHETIC.
"""

import asyncio
import logging
import warnings

import pytest

from tests.contract.stream.loopback_kit import (
    LONG_CLOSE_DEADLINES,
    SHORT_CLOSE_DEADLINES,
    fault_of_receive,
    library_debug_logging,
    loopback,
    run,
    settings_for,
    subscribe,
    transport_closing,
)
from tests.contract.stream.scripted_server import (
    OP_CONT,
    OP_PING,
    OP_TEXT,
    RSV1_BIT,
    RawMode,
    RawWsServer,
    ScriptedWsServer,
    raw_frame,
    refusal,
)
from trader.adapters.base.transport.ws_transport import WebSocketStreamTransport
from trader_domain.clock import ManualClock
from trader_domain.stream_seam import (
    CloseInfo,
    CloseInitiator,
    StreamClosedError,
    StreamFault,
    StreamFaultClass,
    StreamFaultPhase,
    StreamFaultReason,
    StreamRoute,
    StreamTarget,
)

SIXTEEN_KIB = 16 * 1024
TWO_MIB = 2 * 1024 * 1024
FLOW_CONTROL_WAIT_S = 0.3
CLOSE_ELAPSED_MIN_S = 0.25
CLOSE_ELAPSED_MAX_S = 3.0
CANCEL_PROBE_S = 0.1


class MarkingScrubber:
    """A scrubber that proves it was used: it wraps every text it is given."""

    def scrub(self, text: str) -> str:
        return f"<{text}>"


# --- how a live connection ends ---------------------------------------------------------------


def test_a_fin_without_a_close_frame_is_peer_eof_with_the_abnormal_close_code() -> None:
    async def scenario() -> None:
        async with loopback() as kit:
            session = await kit.connect()
            kit.server.latest.fin()
            fault = await fault_of_receive(session)
            assert (fault.phase, fault.fault_class) == (
                StreamFaultPhase.LIVE,
                StreamFaultClass.RESET,
            )
            assert (fault.reason, fault.close_code) == (StreamFaultReason.PEER_EOF, 1006)
            assert await session.close() == CloseInfo(1006, CloseInitiator.PEER, clean=False)

    run(scenario())


def test_a_tcp_reset_is_peer_reset_and_is_never_judged_by_the_windows_error_number() -> None:
    raw = RawWsServer(RawMode.RESET_AFTER_FRAME)
    raw.start()

    async def scenario() -> StreamFault:
        async with loopback(ScriptedWsServer(), origin=raw.origin) as kit:
            session = await kit.connect(origin=raw.origin)
            assert (await session.receive()).text == "hello"
            return await fault_of_receive(session)

    fault = run(scenario())
    raw.join()
    assert (fault.reason, fault.close_code) == (StreamFaultReason.PEER_RESET, 1006)
    assert fault.fault_class is StreamFaultClass.RESET


@pytest.mark.parametrize(
    "frame",
    [
        raw_frame(OP_TEXT, b"x", rsv=RSV1_BIT),  # reserved bits set, no extension negotiated
        raw_frame(0x3, b"x"),  # an opcode that does not exist
        raw_frame(OP_PING, b"x", fin=False),  # a fragmented control frame
        raw_frame(OP_PING, b"x" * 200),  # a control frame over 125 bytes
        raw_frame(OP_CONT, b"x"),  # a continuation with nothing to continue
    ],
    ids=["reserved-bits", "bad-opcode", "fragmented-ping", "long-ping", "lone-continuation"],
)
def test_a_protocol_violation_by_the_server_is_protocol_error_1002_and_ends_the_session(
    frame: bytes,
) -> None:
    async def scenario() -> None:
        async with loopback() as kit:
            session = await kit.connect()
            kit.server.latest.write_raw(frame)
            for _ in range(2):  # sticky
                fault = await fault_of_receive(session)
                assert (fault.phase, fault.fault_class) == (
                    StreamFaultPhase.LIVE,
                    StreamFaultClass.PROTOCOL,
                )
                assert (fault.reason, fault.close_code) == (StreamFaultReason.PROTOCOL_ERROR, 1002)
            with pytest.raises(StreamClosedError):
                await session.send_control(subscribe("btcusdt@bookTicker", 1))

    run(scenario())


def test_a_message_that_arrives_in_fragments_is_one_frame() -> None:
    async def scenario() -> None:
        async with loopback() as kit:
            session = await kit.connect()
            peer = kit.server.latest
            peer.write_raw(raw_frame(OP_TEXT, b"hel", fin=False))
            await asyncio.sleep(0.01)
            peer.write_raw(raw_frame(OP_CONT, b"lo", fin=True))
            frame = await session.receive()
            assert (frame.text, frame.sequence, frame.size_bytes) == ("hello", 1, 5)

    run(scenario())


def test_a_text_frame_split_across_socket_writes_is_one_frame_with_its_utf8_size() -> None:
    text = "split-币安人生"

    async def scenario() -> None:
        async with loopback() as kit:
            session = await kit.connect()
            whole = raw_frame(OP_TEXT, text.encode("utf-8"))
            peer = kit.server.latest
            peer.write_raw(whole[:5])
            await asyncio.sleep(0.01)
            peer.write_raw(whole[5:])
            frame = await session.receive()
            assert (frame.text, frame.size_bytes) == (text, len(text.encode("utf-8")))

    run(scenario())


# --- closing ---------------------------------------------------------------------------------


def test_close_puts_code_1000_on_the_wire_and_the_server_sees_a_normal_end() -> None:
    async def scenario() -> None:
        async with loopback() as kit:
            session = await kit.connect()
            peer = kit.server.latest
            info = await session.close()
            assert info == CloseInfo(1000, CloseInitiator.LOCAL, clean=True)
            await peer.wait_finished()
            received = peer.connection.protocol.close_rcvd
            assert received is not None
            assert received.code == 1000

    run(scenario())


def test_close_against_a_peer_that_never_answers_returns_within_close_ms_and_aborts() -> None:
    raw = RawWsServer(RawMode.NEVER_ANSWER_CLOSE)
    raw.start()

    async def scenario() -> tuple[CloseInfo, float]:
        async with loopback(ScriptedWsServer(), origin=raw.origin) as kit:
            session = await kit.connect(origin=raw.origin, deadlines=SHORT_CLOSE_DEADLINES)
            loop = asyncio.get_running_loop()
            started = loop.time()
            info = await session.close()
            elapsed = loop.time() - started
            assert transport_closing(session)
            assert await session.close() == info
            return info, elapsed

    info, elapsed = run(scenario())
    raw.join()
    assert info == CloseInfo(None, CloseInitiator.LOCAL, clean=False)
    assert CLOSE_ELAPSED_MIN_S <= elapsed < CLOSE_ELAPSED_MAX_S
    assert raw.observed.saw_close_frame
    assert raw.observed.saw_end


def test_a_cancelled_close_still_aborts_the_socket() -> None:
    raw = RawWsServer(RawMode.NEVER_ANSWER_CLOSE)
    raw.start()

    async def scenario() -> None:
        async with loopback(ScriptedWsServer(), origin=raw.origin) as kit:
            session = await kit.connect(origin=raw.origin, deadlines=LONG_CLOSE_DEADLINES)
            closing = asyncio.create_task(session.close())
            await asyncio.sleep(CANCEL_PROBE_S)
            assert not closing.done()  # waiting for the Close frame that never comes
            closing.cancel()
            with pytest.raises(asyncio.CancelledError):
                await closing
            assert transport_closing(session)  # not left in CLOSING with the socket open
            assert session.ended
            with pytest.raises(StreamClosedError):
                await session.receive()

    run(scenario())
    raw.join()
    assert raw.observed.saw_close_frame
    assert raw.observed.saw_end


def test_two_closes_at_once_return_the_same_info() -> None:
    async def scenario() -> None:
        async with loopback() as kit:
            session = await kit.connect()
            first, second = await asyncio.gather(session.close(), session.close())
            assert first == second == CloseInfo(1000, CloseInitiator.LOCAL, clean=True)

    run(scenario())


def test_abort_while_a_close_is_waiting_ends_it_at_once() -> None:
    raw = RawWsServer(RawMode.NEVER_ANSWER_CLOSE)
    raw.start()

    async def scenario() -> None:
        async with loopback(ScriptedWsServer(), origin=raw.origin) as kit:
            session = await kit.connect(origin=raw.origin, deadlines=LONG_CLOSE_DEADLINES)
            closing = asyncio.create_task(session.close())
            await asyncio.sleep(0.05)
            session.abort()
            info = await asyncio.wait_for(closing, 2)
            assert info.initiator is CloseInitiator.LOCAL
            assert info.clean is False

    run(scenario())
    raw.join()


# --- receiving under cancellation, a stalled consumer ------------------------------------------


def test_receive_cancelled_over_and_over_loses_and_duplicates_nothing_in_200_messages() -> None:
    count = 200

    async def scenario() -> None:
        async with loopback() as kit:
            session = await kit.connect()
            peer = kit.server.latest

            for number in range(count):
                await peer.send_text(str(number))
            got: list[int] = []
            cancels = 0
            rounds = 0
            while len(got) < count:
                task = asyncio.create_task(session.receive())
                for _ in range(rounds % 3):  # cancel before, during and after the first step
                    await asyncio.sleep(0)
                task.cancel()
                try:
                    got.append(int((await task).text))
                except asyncio.CancelledError:
                    cancels += 1
                rounds += 1
            assert got == list(range(count))
            assert session.frames_received == count
            assert cancels > 0  # the cancellation path really ran

    run(scenario())


def test_a_stalled_consumer_is_bounded_and_nothing_is_lost_when_it_starts_reading() -> None:
    frames = 200  # 3.2 MB in all: more than the library queue and the socket buffers can hold

    async def scenario() -> None:
        async with loopback() as kit:
            session = await kit.connect()
            peer = kit.server.latest
            sent = 0

            async def blast() -> None:
                nonlocal sent
                for number in range(frames):
                    await peer.send_text(f"{number:06d}" + "x" * (SIXTEEN_KIB - 6))
                    sent += 1

            blaster = asyncio.create_task(blast())
            await asyncio.sleep(FLOW_CONTROL_WAIT_S)  # nobody reads: the library stops reading
            assert not blaster.done()  # the server is held back by flow control, not buffered
            assert sent * SIXTEEN_KIB < TWO_MIB
            blocked_at = sent
            await asyncio.sleep(0.05)
            assert sent == blocked_at  # and it stays held back
            got = [(await session.receive()).text[:6] for _ in range(frames)]
            await blaster
            assert got == [f"{number:06d}" for number in range(frames)]

    run(scenario())


# --- aclose ---------------------------------------------------------------------------------


def test_aclose_while_a_connect_is_under_way_leaves_no_session_and_no_socket() -> None:
    async def scenario() -> None:
        server = ScriptedWsServer(hold_upgrade=True, accept_after_hold=True)
        async with loopback(server) as kit:
            pending = asyncio.create_task(kit.connect())
            await server.wait_requests(1)
            await kit.transport.aclose()
            server.release()
            with pytest.raises(StreamClosedError):
                await pending
            [peer] = server.peers
            await peer.wait_finished()  # the server saw the connection end
            assert kit.transport.live_session_count == 0

    run(scenario())


def test_aclose_ends_every_session_and_the_server_sees_every_connection_end() -> None:
    async def scenario() -> None:
        async with loopback() as kit:
            await kit.connect()
            await kit.connect(StreamRoute.MARKET)
            assert kit.transport.live_session_count == 2
            await kit.transport.aclose()
            for peer in kit.server.peers:
                await peer.wait_finished()
            assert kit.transport.live_session_count == 0

    run(scenario())


def test_a_session_that_ended_is_forgotten_by_the_next_connect() -> None:
    async def scenario() -> None:
        async with loopback(max_sessions=1) as kit:
            first = await kit.connect()
            await first.close()
            await first.wait_closed()
            assert kit.transport._sessions == [first]  # still listed: nothing pruned it yet
            second = await kit.connect()  # would be refused by the ceiling if first were kept
            assert second is not first
            assert kit.transport._sessions == [second]  # the ended one is gone

    run(scenario())


CYCLES = 10


@pytest.mark.parametrize("ending", ["close", "peer_close", "abort"])
def test_the_list_of_sessions_does_not_grow_over_many_connect_and_end_cycles(ending: str) -> None:
    """Every collection has a bound (G13): a hub that reconnects for days keeps no ended session,
    each of which holds a closed library connection and its receive queue."""

    async def scenario() -> None:
        async with loopback() as kit:
            for _ in range(CYCLES):
                session = await kit.connect()
                if ending == "close":
                    await session.close()
                elif ending == "peer_close":
                    await kit.server.latest.close(1000)
                    await fault_of_receive(session)
                    await session.wait_closed()
                else:
                    session.abort()
                    await session.wait_closed()
                assert not session.alive
                assert kit.transport._sessions == [session]  # only the one just ended is listed
            await kit.connect()
            assert len(kit.transport._sessions) == 1  # the next connect pruned every ended one
            assert kit.transport.live_session_count == 1
            await kit.transport.aclose()
            assert kit.transport._sessions == []  # aclose forgets the sessions it has ended
            assert kit.transport.live_session_count == 0

    run(scenario())


def test_aclose_forgets_ended_sessions_and_keeps_none() -> None:
    async def scenario() -> None:
        async with loopback() as kit:
            ended = await kit.connect()
            await ended.close()
            await ended.wait_closed()
            await kit.connect()
            await kit.connect(StreamRoute.MARKET)
            await kit.transport.aclose()
            assert kit.transport._sessions == []

    run(scenario())


# --- scrubber, logging, warnings -------------------------------------------------------------


def test_every_fault_text_goes_through_the_scrubber() -> None:
    async def scenario() -> StreamFault:
        server = ScriptedWsServer(script=refusal(403))
        await server.start()
        transport = WebSocketStreamTransport(
            settings_for(server.origin), ManualClock(0), MarkingScrubber()
        )
        try:
            with pytest.raises(StreamFault) as refused:
                await transport.connect(
                    StreamTarget(server.origin, StreamRoute.PUBLIC), SHORT_CLOSE_DEADLINES
                )
            return refused.value
        finally:
            await transport.aclose()
            await server.stop()

    assert run(scenario()).detail == "<upgrade answered with HTTP 403>"


def test_the_library_logger_is_left_alone_and_our_code_logs_nothing_at_debug(
    caplog: pytest.LogCaptureFixture,
) -> None:
    library = logging.getLogger("websockets")
    client = logging.getLogger("websockets.client")
    before = (library.level, list(library.handlers), client.level, list(client.handlers))
    caplog.set_level(logging.DEBUG, logger="trader")

    async def scenario() -> None:
        async with loopback() as kit:
            session = await kit.connect()
            await session.send_control(subscribe("btcusdt@bookTicker", 1))
            await kit.server.latest.send_text("frame")
            await session.receive()
            assert library_debug_logging(session) is False  # it would log every frame
            await session.close()

    run(scenario())
    after = (library.level, list(library.handlers), client.level, list(client.handlers))
    assert after == before
    assert [record for record in caplog.records if record.name.startswith("trader")] == []


def test_a_clean_run_raises_no_warning() -> None:
    async def scenario() -> None:
        async with loopback() as kit:
            session = await kit.connect()
            await kit.server.latest.close(1001)
            await fault_of_receive(session)

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        run(scenario())
