"""Finite no-turn prefix DATA only; not sustained starvation or UID1001/1120 proof."""

from __future__ import annotations

import asyncio
import os
import select
import socket
from contextlib import ExitStack
from typing import TYPE_CHECKING

from tests.unit.service import test_brain_status_query as query_data
from tests.unit.service.test_brain_status_query import current_data as current_data  # noqa: PLC0414
from tests.unit.service.test_brain_status_query import files as files  # noqa: PLC0414
from tests.unit.service.test_brain_status_query import status_files as status_files  # noqa: PLC0414
from tests.unit.service.test_brain_status_query import tmp_path as tmp_path  # noqa: PLC0414
from trader.sys.service import brain_status_rpc as rpc

if TYPE_CHECKING:
    import pytest


def test_finite_backlog_yields_before_every_busy_peer_is_closed(
    current_data: query_data.Data,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(rpc, "_CORE_UID", os.geteuid())  # Expected roles DATA; kernel facts real.
    monkeypatch.setattr(rpc, "_ATTESTD_UID", os.geteuid())

    async def case() -> None:
        loop = asyncio.get_running_loop()
        target = rpc.StatusCurrentRpc(  # guard-ok: socket framing deadline
            current_data[0].runtime, current_data[1], timeout_ms=500
        )
        with ExitStack() as stack:
            listener = stack.enter_context(socket.socket(socket.AF_UNIX))
            listener.bind(str(current_data[0].root.parent / "backlog"))
            listener.listen(8)
            peers = [stack.enter_context(socket.socket(socket.AF_UNIX)) for _ in range(5)]
            for peer in peers:
                peer.settimeout(2)
                peer.connect(str(current_data[0].root.parent / "backlog"))
            peers[0].sendall(query_data.frame(query_data.body(current_data)))
            peers[0].shutdown(socket.SHUT_WR)
            peers[0].setblocking(False)  # noqa: FBT003 -- Only this client uses async receive.
            poller = select.poll()
            for peer in peers[1:]:
                poller.register(peer, select.POLLHUP)
            await target.start(listener)
            ready = asyncio.Event()
            observed: list[int] = []

            def heartbeat() -> None:
                observed.append(sum(bool(flags & select.POLLHUP) for _, flags in poller.poll(0)))
                ready.set()

            handle = loop.call_soon(heartbeat)
            try:
                raw = bytearray()
                async with asyncio.timeout(2):
                    await ready.wait()
                    while part := await loop.sock_recv(peers[0], 8192):
                        raw.extend(part)
                        assert len(raw) <= 4100
                query_data.assert_reply(current_data, bytes(raw), "a" * 32)
                assert observed[0] < 4
            finally:
                handle.cancel()
                await target.close()
                assert listener.fileno() == -1
        assert all(peer.fileno() == -1 for peer in peers)

    asyncio.run(case())
