"""Core-only STATUS endpoint; external factory owns pathname/mount policy."""

from __future__ import annotations

import asyncio
import os
import socket
import stat
import struct
import sys
from typing import NamedTuple

from trader.agent.brain.runtime import BrainRuntime
from trader.sys.service.brain_status_current import CoreStatusCurrentProducer
from trader.sys.service.brain_status_framing import _chunk, _exact
from trader.sys.service.brain_status_query import _CAP, StatusCurrentQuery, _require
from trader.sys.service.server import REQUEST_TIMEOUT_S
from trader_domain.health_wire import FRAME_HEADER_BYTES

_CORE_UID, _ATTESTD_UID = 1001, 1120
_PEER = struct.Struct("3i")


class _CurrentPeer(NamedTuple):
    pid: int
    uid: int
    gid: int


def _peer_credentials(raw: bytes) -> _CurrentPeer:
    # Kernel PID0 denotes a peer outside this PID namespace; it is not a UID grant.
    _require(condition=type(raw) is bytes and len(raw) == _PEER.size)
    native = _CurrentPeer(*_PEER.unpack(raw))
    _require(condition=all(value >= 0 for value in native))
    return native


def peer_identity(peer: socket.socket) -> _CurrentPeer:
    """STATUS-only native credentials; its caller still requires exact UID1120."""
    _require(condition=type(peer) is socket.socket and peer.family == socket.AF_UNIX)
    _require(condition=peer.getsockopt(socket.SOL_SOCKET, socket.SO_TYPE) == socket.SOCK_STREAM)
    return _peer_credentials(peer.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, _PEER.size))


class StatusCurrentRpc:
    def __init__(
        self, runtime: BrainRuntime, producer: CoreStatusCurrentProducer, *, timeout_ms: int
    ) -> None:
        _require(
            condition=type(runtime) is BrainRuntime and type(producer) is CoreStatusCurrentProducer
        )
        self._query_owner = StatusCurrentQuery(runtime, producer)
        _require(condition=type(timeout_ms) is int and 0 < timeout_ms <= REQUEST_TIMEOUT_S * 1000)
        self._runtime, self._producer, self._timeout_ms = runtime, producer, timeout_ms
        self._listener: socket.socket | None = None
        self._stamp: tuple[int, ...] | None = None
        self._acceptor: asyncio.Task[None] | None = None
        self._active: tuple[asyncio.Task[None], socket.socket] | None = None
        self._closed = False

    def _native(self, listener: socket.socket) -> tuple[int, ...]:
        _require(condition=sys.platform == "linux" and os.geteuid() == _CORE_UID)
        _require(condition=type(listener) is socket.socket)
        info = os.fstat(listener.fileno())
        _require(condition=stat.S_ISSOCK(info.st_mode) and info.st_uid == _CORE_UID)
        _require(
            condition=listener.family == socket.AF_UNIX
            and listener.getsockopt(socket.SOL_SOCKET, socket.SO_TYPE) == socket.SOCK_STREAM
        )
        _require(condition=listener.getsockopt(socket.SOL_SOCKET, socket.SO_ACCEPTCONN) == 1)
        return info.st_dev, info.st_ino, info.st_uid, info.st_gid, info.st_mode

    async def start(self, listener: socket.socket) -> None:
        _require(condition=not self._closed and self._listener is None)
        stamp = self._native(listener)
        listener.setblocking(False)  # noqa: FBT003 -- Native nonblocking transport.
        self._listener, self._stamp = listener, stamp
        self._acceptor = asyncio.create_task(self._accept())

    async def _accept(self) -> None:
        listener = self._listener
        if listener is None:
            raise ValueError("STATUS_CURRENT_RPC_REFUSED")
        loop = asyncio.get_running_loop()
        while True:
            peer, _ = await loop.sock_accept(listener)
            deadline = loop.time() + self._timeout_ms / 1000
            peer.setblocking(False)  # noqa: FBT003 -- Native nonblocking transport.
            try:
                _require(condition=peer_identity(peer).uid == _ATTESTD_UID)
                if self._active is not None and not self._active[0].done():
                    peer.close()
                else:
                    self._active = asyncio.create_task(self._serve(peer, deadline)), peer
            except (OSError, ValueError):
                peer.close()
            # Every accepted FD is now closed or owned before yielding/cancellation.
            await asyncio.sleep(0)

    def _query(self, data: bytes) -> bytes:
        return self._query_owner.query(data)

    async def _serve(self, peer: socket.socket, deadline: float) -> None:
        try:
            listener = self._listener
            if listener is None:
                return
            _require(condition=self._native(listener) == self._stamp)
            native = peer_identity(peer)
            _require(condition=native.uid == _ATTESTD_UID)
            loop = asyncio.get_running_loop()
            async with asyncio.timeout_at(deadline):
                size = int.from_bytes(await _exact(peer, FRAME_HEADER_BYTES), "big")
                _require(condition=0 < size <= _CAP)
                data = await _exact(peer, size)
                _require(condition=await _chunk(peer, 1) == b"")
                result = self._query(data)
                _require(
                    condition=loop.time() < deadline
                    and not self._closed
                    and self._acceptor is not None
                    and not self._acceptor.done()
                )
                _require(
                    condition=peer_identity(peer) == native
                    and self._native(listener) == self._stamp
                )
                await loop.sock_sendall(peer, result)
        except (OSError, ValueError, RuntimeError, TimeoutError):
            pass  # No refused/malformed/stale query returns authority or error text.
        finally:
            peer.close()

    async def close(self) -> None:
        self._closed = True
        tasks = []
        if self._acceptor is not None:
            tasks.append(self._acceptor)
        if self._active is not None:
            tasks.append(self._active[0])
        for task in tasks:
            task.cancel()
        try:
            await asyncio.gather(*tasks, return_exceptions=True)
        finally:
            if self._active is not None:
                self._active[1].close()
            if self._listener is not None:
                self._listener.close()
