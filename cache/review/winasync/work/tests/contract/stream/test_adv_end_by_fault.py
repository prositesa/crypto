"""ADVERSARY REPRODUCTION (review copy only): a faulted session must also end the TCP connection."""
import pytest

from tests.contract.stream.loopback_kit import fault_of_receive, loopback, run, transport_closing


def test_a_binary_frame_ends_the_tcp_connection_not_only_the_session() -> None:
    async def scenario() -> None:
        async with loopback() as kit:
            session = await kit.connect()
            peer = kit.server.latest
            await peer.send_binary(b"\x00\x01")
            await fault_of_receive(session)
            assert transport_closing(session)
            await peer.wait_finished()  # the server saw the connection end (5 s guard)
            assert not session.alive

    run(scenario())
