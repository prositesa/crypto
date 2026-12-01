"""Real tester-owned Unix stream/pipe controls; framing conveys no peer or authority proof."""

import array
import asyncio
import os
import socket
from pathlib import Path

import pytest

from trader.sys.service import brain_status_framing as framing


def test_native_fragmented_bytes_and_clean_eof_leave_socket_owned_by_caller() -> None:
    async def case() -> None:
        reader, writer = socket.socketpair()
        with reader, writer:
            reader.setblocking(False)  # noqa: FBT003 -- Native nonblocking receive.
            writer.sendall(b"ab")
            task = asyncio.create_task(framing._exact(reader, 4))
            entered = asyncio.Event()
            handle = asyncio.get_running_loop().call_soon(entered.set)
            try:
                async with asyncio.timeout(2):
                    await entered.wait()
                    assert not task.done()
                    writer.sendall(b"cd")
                    assert await task == b"abcd"
                    writer.shutdown(socket.SHUT_WR)
                    assert await framing._chunk(reader, 1) == b""
                assert reader.fileno() >= 0
                os.fstat(reader.fileno())
            finally:
                handle.cancel()
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    asyncio.run(case())


@pytest.mark.parametrize("payload", [b"", b"a", b"abc"])
def test_exact_refuses_eof_before_all_bytes_without_closing_callers_fd(payload: bytes) -> None:
    async def case() -> None:
        reader, writer = socket.socketpair()
        with reader, writer:
            reader.setblocking(False)  # noqa: FBT003 -- Native nonblocking receive.
            writer.sendall(payload)
            writer.shutdown(socket.SHUT_WR)
            async with asyncio.timeout(2):
                with pytest.raises(ValueError, match="STATUS_CURRENT_RPC_REFUSED"):
                    await framing._exact(reader, 4)
            assert reader.fileno() >= 0

    asyncio.run(case())


def test_native_rights_are_refused_without_accepting_owned_descriptor() -> None:
    before = set(Path("/proc/self/fd").iterdir())

    async def case() -> None:
        reader, writer = socket.socketpair()
        with reader, writer:
            reader.setblocking(False)  # noqa: FBT003 -- Native nonblocking receive.
            read_fd, write_fd = os.pipe()
            try:
                assert (
                    writer.sendmsg(
                        [b"x"],
                        [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array("i", [read_fd]))],
                    )
                    == 1
                )
                async with asyncio.timeout(2):
                    with pytest.raises(ValueError, match="STATUS_CURRENT_RPC_REFUSED"):
                        await framing._chunk(reader, 1)
                os.fstat(read_fd)
                os.fstat(write_fd)
            finally:
                os.close(read_fd)
                os.close(write_fd)

    asyncio.run(case())
    assert set(Path("/proc/self/fd").iterdir()) == before


def test_cancellation_joins_read_and_removes_native_reader_registration() -> None:
    async def case() -> None:
        loop = asyncio.get_running_loop()
        reader, _writer = socket.socketpair()
        with reader, _writer:
            reader.setblocking(False)  # noqa: FBT003 -- Native nonblocking receive.
            task = asyncio.create_task(framing._chunk(reader, 1))
            entered = asyncio.Event()
            handle = loop.call_soon(entered.set)
            try:
                async with asyncio.timeout(2):
                    await entered.wait()
                    assert not task.done()
                    task.cancel()
                    await asyncio.gather(task, return_exceptions=True)
                assert task.cancelled()
                assert loop.remove_reader(reader.fileno()) is False
                assert reader.fileno() >= 0
            finally:
                handle.cancel()
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    asyncio.run(case())
