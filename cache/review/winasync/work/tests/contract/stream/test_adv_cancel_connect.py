"""ADVERSARY REPRODUCTION (review copy only): a connect cancelled at each loop turn leaks no socket."""
import asyncio
import gc

import pytest

from tests.contract.stream.loopback_kit import loopback, run
from tests.contract.stream.scripted_server import ScriptedWsServer


@pytest.mark.parametrize("turns", range(10))
def test_a_connect_cancelled_after_n_loop_turns_leaves_no_connection_open(turns: int) -> None:
    async def scenario() -> None:
        async with loopback() as kit:
            task = asyncio.create_task(kit.connect())
            for _ in range(turns):
                await asyncio.sleep(0)
            task.cancel()
            try:
                session = await task
            except asyncio.CancelledError:
                assert kit.transport.live_session_count == 0
            else:
                await session.close()
            for peer in kit.server.peers:
                await asyncio.wait_for(peer.finished.wait(), 3)
        # loopback() teardown: server.stop() waits for every connection to end (5 s guard)

    run(scenario())
    gc.collect()
