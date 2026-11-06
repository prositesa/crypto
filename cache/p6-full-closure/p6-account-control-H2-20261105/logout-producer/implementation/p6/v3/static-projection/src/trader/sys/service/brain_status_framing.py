"""Native connected-stream bytes/EOF/ancillary refusal; caller owns authentication and FD."""

from __future__ import annotations

import asyncio
import socket


def _require(*, condition: bool) -> None:
    if not condition:
        raise ValueError("STATUS_CURRENT_RPC_REFUSED")


def _ready(future: asyncio.Future[None]) -> None:
    if not future.done():
        future.set_result(None)


async def _chunk(peer: socket.socket, size: int) -> bytes:
    loop = asyncio.get_running_loop()
    while True:
        try:
            # No descriptor is accepted; ancillary truncation is a refusal too.
            raw, ancillary, flags, _ = peer.recvmsg(size, 0, socket.MSG_CMSG_CLOEXEC)
            _require(condition=not ancillary and not flags & ~int(socket.MSG_CMSG_CLOEXEC))
        except BlockingIOError:
            ready: asyncio.Future[None] = loop.create_future()
            descriptor = peer.fileno()
            loop.add_reader(descriptor, _ready, ready)
            try:
                await ready
            finally:
                loop.remove_reader(descriptor)
        else:
            return raw


async def _exact(peer: socket.socket, size: int) -> bytes:
    result = bytearray()
    while len(result) < size:
        chunk = await _chunk(peer, size - len(result))
        _require(condition=bool(chunk))
        result.extend(chunk)
    return bytes(result)
