from pathlib import Path

p = Path("tests/contract/stream/test_ws_transport_live.py")
s = p.read_text(encoding="utf-8")
marker = "# --- receiving under cancellation, a stalled consumer ------------------------------------------\n"
assert s.count(marker) == 1
addition = '''def test_a_binary_frame_ends_the_tcp_connection_and_the_server_sees_it_end() -> None:
    """Review mutant 1: without the abort the fault was reported and the TCP stayed open."""

    async def scenario() -> None:
        async with loopback() as kit:
            session = await kit.connect()
            peer = kit.server.latest
            await peer.send_binary(b"\x00\x01")
            fault = await fault_of_receive(session)
            assert fault.reason is StreamFaultReason.BAD_FRAME
            assert transport_closing(session)
            await peer.wait_finished()  # the server saw the connection end
            await session.wait_closed()
            assert not session.alive

    run(scenario())


def test_close_returns_only_when_the_library_has_seen_the_connection_end() -> None:
    """Review mutant 2: without the wait the state was still CLOSING when ``close`` returned."""

    async def scenario() -> None:
        async with loopback() as kit:
            session = await kit.connect()
            await session.close()
            assert not session.alive
            assert transport_closing(session)

    run(scenario())


def test_aclose_returns_only_when_every_session_has_ended() -> None:
    """Review mutant 3: ``aclose`` must wait for the library, not just abort the sockets."""

    async def scenario() -> None:
        async with loopback() as kit:
            sessions = [await kit.connect(), await kit.connect(StreamRoute.MARKET)]
            await kit.transport.aclose()
            assert [session.alive for session in sessions] == [False, False]
            assert all(transport_closing(session) for session in sessions)

    run(scenario())


'''
s = s.replace(marker, addition + marker, 1)
p.write_text(s, encoding="utf-8", newline="\n")
