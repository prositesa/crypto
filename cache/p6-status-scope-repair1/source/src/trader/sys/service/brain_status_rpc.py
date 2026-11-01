"""Core-only STATUS endpoint; external factory owns pathname/mount policy."""

from __future__ import annotations

import asyncio
import os
import re
import socket
import stat
import sys
from dataclasses import asdict
from typing import cast

from trader.agent.brain.runtime import BrainRuntime
from trader.sys.service.brain_status_current import CoreStatusCurrentProducer
from trader.sys.service.server import REQUEST_TIMEOUT_S, peer_identity
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_wire import AccountStatusCheckV1
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.health_wire import FRAME_HEADER_BYTES

_CORE_UID, _ATTESTD_UID = 1001, 1120
_CAP = 4096
_NONCE = re.compile(r"[0-9a-f]{32}", re.ASCII)
_REQUEST = "brain.status-current.request.v1"
_REPLY = "brain.status-current.reply.v1"
_IDENTITY_FIELDS = frozenset(
    [
        "provider_id",
        "account_id",
        "session_id",
        "operation_id",
        "context_sha256",
        "runner_uid",
        "cli_version",
        "tree_sha256",
        "start_nonce",
        "boot_id",
        "time_namespace",
        "release",
        "installation_sha256",
        "measured_mono_ns",
        "expires_mono_ns",
    ]
)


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


class StatusCurrentRpc:
    def __init__(
        self, runtime: BrainRuntime, producer: CoreStatusCurrentProducer, *, timeout_ms: int
    ) -> None:
        _require(
            condition=type(runtime) is BrainRuntime and type(producer) is CoreStatusCurrentProducer
        )
        _require(condition=producer._runtime is runtime)  # noqa: SLF001 -- Exact concrete owner, never supplied metadata.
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
            peer.setblocking(False)  # noqa: FBT003 -- Native nonblocking transport.
            try:
                _require(condition=peer_identity(peer).uid == _ATTESTD_UID)
            except (OSError, ValueError):
                peer.close()
                continue
            if self._active is not None and not self._active[0].done():
                peer.close()
                continue
            self._active = asyncio.create_task(self._serve(peer)), peer

    def _query(self, data: bytes) -> bytes:
        value = loads_strict(data)
        _require(condition=type(value) is dict and canonical_bytes(value) == data)
        body = cast("dict[str, object]", value)
        _require(condition=set(body) == {"format", "provider_id", "start_nonce", "nonce", "check"})
        _require(condition=body["format"] == _REQUEST and type(body["provider_id"]) is str)
        for key in ("nonce", "start_nonce"):
            _require(
                condition=type(body[key]) is str
                and _NONCE.fullmatch(cast("str", body[key])) is not None
            )
        provider = ProviderId(cast("str", body["provider_id"]))
        check = AccountStatusCheckV1.model_validate(body["check"], strict=True)
        session = self._runtime.runner_session(provider)
        intent = self._runtime.pending_status(session, check.session_id)
        if intent is None:
            raise ValueError("STATUS_CURRENT_RPC_REFUSED")
        _require(
            condition=(
                intent.account_id,
                intent.operation_id,
                intent.context_sha256,
                intent.start_nonce,
            )
            == (check.account_id, check.operation_id, check.context_sha256, body["start_nonce"])
        )
        identity = self._producer.current(session, intent)
        facts = asdict(identity)
        _require(condition=set(facts) == _IDENTITY_FIELDS)
        facts["provider_id"] = identity.provider_id.value
        facts["release"] = loads_strict(identity.release)
        result = canonical_bytes({"format": _REPLY, "nonce": body["nonce"], "identity": facts})
        self._producer.revalidate(identity)
        _require(condition=0 < len(result) <= _CAP)
        return len(result).to_bytes(FRAME_HEADER_BYTES, "big") + result

    async def _serve(self, peer: socket.socket) -> None:
        try:
            listener = self._listener
            if listener is None:
                return
            _require(condition=self._native(listener) == self._stamp)
            native = peer_identity(peer)
            _require(condition=native.uid == _ATTESTD_UID)
            loop = asyncio.get_running_loop()
            deadline = loop.time() + self._timeout_ms / 1000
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
