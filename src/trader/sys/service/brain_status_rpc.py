"""Core-only STATUS endpoint; external factory owns pathname/mount policy."""

from __future__ import annotations

import asyncio
import os
import socket
import stat
import struct
import sys
from typing import NamedTuple, cast

from trader.agent.brain.runtime import BrainRuntime
from trader.sys.service.brain_account_operation import AccountOperationOwner
from trader.sys.service.brain_status_current import CoreStatusCurrentProducer
from trader.sys.service.brain_status_framing import _chunk, _exact
from trader.sys.service.brain_status_query import _CAP, StatusCurrentQuery, _require
from trader.sys.service.server import REQUEST_TIMEOUT_S
from trader_domain.brain_wire import (
    AccountOperationCancelAckV1,
    AccountOperationLookupCompleteV1,
    AccountOperationRequestV1,
    AccountOperationResultV1,
    WireModel,
)
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.health_wire import FRAME_HEADER_BYTES

_CORE_UID, _ATTESTD_UID = 1001, 1120
_NONCE_HEX_LEN = 32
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
        self._account_operations: AccountOperationOwner | None = None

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

    def bind_account_operations(self, owner: AccountOperationOwner) -> None:
        _require(
            condition=type(owner) is AccountOperationOwner
            and owner.runtime is self._runtime
            and owner.contexts is self._producer._contexts  # noqa: SLF001 -- Same actual protected publisher used by STATUS, no new identity port.
            and self._account_operations is None
            and not self._closed
        )
        self._account_operations = owner

    def _query(self, data: bytes, peer: socket.socket | None = None) -> bytes:
        value = loads_strict(data)
        if type(value) is not dict or not str(value.get("format", "")).startswith(
            "brain.account-operation."
        ):
            return self._query_owner.query(data)
        _require(condition=canonical_bytes(value) == data and len(data) <= _CAP)
        _require(condition=peer is not None and peer_identity(peer).uid == _ATTESTD_UID)
        owner = self._account_operations
        _require(condition=owner is not None and not self._closed)
        if owner is None or peer is None:
            raise ValueError("ACCOUNT_OPERATION_RPC_REFUSED")
        nonce = value.get("nonce")
        _require(
            condition=type(nonce) is str
            and len(nonce) == _NONCE_HEX_LEN
            and all(char in "0123456789abcdef" for char in nonce)
        )
        nonce = cast("str", nonce)
        reply: WireModel
        fmt = value.get("format")
        if fmt == "brain.account-operation.history.request.v1":
            _require(condition=set(value) == {"format", "nonce", "operation_id"})
            operation_id = value["operation_id"]
            _require(condition=type(operation_id) is str)
            reply = owner.history(cast("str", operation_id), nonce)
        elif fmt == "brain.account-operation.lookup-complete.request.v1":
            complete = AccountOperationLookupCompleteV1.model_validate_json(data)
            reply = owner.complete_lookup(peer, complete, nonce)
        elif fmt == "brain.account-operation.complete.request.v1":
            _require(condition=set(value) == {"format", "nonce", "result"})
            result = AccountOperationResultV1.model_validate_json(canonical_bytes(value["result"]))
            reply = owner.complete(peer, result, nonce)
        else:
            _require(
                condition=set(value)
                == (
                    {"format", "nonce", "request", "reason"}
                    if fmt == "brain.account-operation.cancel.request.v1"
                    else {"format", "nonce", "request"}
                )
            )
            request = AccountOperationRequestV1.model_validate_json(
                canonical_bytes(value["request"])
            )
            if fmt == "brain.account-operation.current.request.v1":
                reply = owner.current(request, nonce)
            elif fmt == "brain.account-operation.claim.request.v1":
                reply = owner.claim(request, nonce)
            elif fmt == "brain.account-operation.cancel.request.v1":
                _require(
                    condition=type(value["reason"]) is str
                    and value["reason"]
                    in {"CANCELLED", "DEADLINE", "SESSION_ENDED", "ACCOUNT_REVOKED"}
                )
                retained = owner.cancel_request(request, value["reason"])
                reply = AccountOperationCancelAckV1(
                    format="brain.account-operation.cancel.reply.v1",
                    nonce=nonce,
                    operation_id=request.operation_id,
                    state="RETAINED_REVOKED" if retained else "REVOKED",
                    root_cleanup="NOT_ASSERTED",
                )
            else:
                raise ValueError("ACCOUNT_OPERATION_RPC_REFUSED")
        body = canonical_bytes(reply.model_dump(mode="json"))
        _require(condition=len(body) <= _CAP)
        return len(body).to_bytes(FRAME_HEADER_BYTES, "big") + body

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
                result = self._query(data, peer)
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
