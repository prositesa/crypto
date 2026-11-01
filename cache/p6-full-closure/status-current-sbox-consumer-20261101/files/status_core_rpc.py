"""Fixed authenticated Core STATUS transport; returned metadata is not authority."""

from __future__ import annotations

import asyncio
import os
import secrets
import socket
import stat
import struct
from typing import TYPE_CHECKING, cast

from trader_safebox.attestd.accounts import (
    _file_identity,
    _mount_snapshot,
    _parent,
    _readonly_export,
)
from trader_safebox.attestd.helper_client import (
    HelperHeldError,
    _close,
    _message,
    _read_exact,
    _rights,
    now,
)
from trader_safebox.attestd.status_protocol import AccountStatusRequestV1, _object
from trader_safebox.gate.attest import canonical

if TYPE_CHECKING:
    from trader_safebox.vault.clock import Clock
_CORE_UID, _ATTESTD_UID, _BRAINRUN_GID = 1001, 1120, 1110
_NAME, _CAP, _TIMEOUT_MS = "status-current.sock", 4096, 5000


def require(*, condition: bool) -> None:
    if not condition:
        raise HelperHeldError("Core STATUS observation unavailable")


def _entry(directory: int) -> tuple[int, ...]:
    info = os.stat(_NAME, dir_fd=directory, follow_symlinks=False)
    require(
        condition=stat.S_ISSOCK(info.st_mode)
        and (info.st_uid, info.st_gid) == (_CORE_UID, _BRAINRUN_GID)
        and info.st_mode == stat.S_IFSOCK | 0o660
        and info.st_nlink == 1
    )
    return _file_identity(info)


def _peer(raw: socket.socket) -> bytes:
    value = raw.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
    pid, uid, gid = struct.unpack("3i", value)
    require(condition=pid >= 0 and uid == _CORE_UID and gid >= 0)
    return value


class StatusCoreRpc:
    def __init__(self, clock: Clock, *, timeout_ms: int) -> None:
        require(condition=type(timeout_ms) is int and 0 < timeout_ms <= _TIMEOUT_MS)
        self.clock, self.timeout_ms = clock, timeout_ms

    async def query(
        self, provider: str, start_nonce: str, check: AccountStatusRequestV1
    ) -> dict[str, object]:
        require(condition=type(check) is AccountStatusRequestV1)
        check.__post_init__()
        require(condition=os.getresuid() == (_ATTESTD_UID,) * 3)
        nonce = secrets.token_hex(16)
        body = canonical(
            {
                "format": "brain.status-current.request.v1",
                "provider_id": provider,
                "start_nonce": start_nonce,
                "nonce": nonce,
                "check": {
                    "operation_version": 1,
                    "account_id": check.account_id,
                    "session_id": check.session_id,
                    "operation_id": check.operation_id,
                    "context_sha256": check.context_sha256,
                },
            }
        )
        require(condition=0 < len(body) <= _CAP)
        started = now(self.clock)
        deadline = started + self.timeout_ms * 1_000_000
        with (
            _parent("status") as directory,
            socket.socket(socket.AF_UNIX, socket.SOCK_STREAM | socket.SOCK_CLOEXEC) as raw,
        ):
            mounts = _mount_snapshot()
            _readonly_export(mounts, device=os.fstat(directory).st_dev)
            entry = _entry(directory)
            raw.setblocking(False)  # noqa: FBT003 -- Native nonblocking socket.
            loop = asyncio.get_running_loop()
            async with asyncio.timeout(self.timeout_ms / 1000):
                await loop.sock_connect(raw, f"/proc/self/fd/{directory}/{_NAME}")
                peer = _peer(raw)
                require(condition=_entry(directory) == entry)
                await loop.sock_sendall(raw, len(body).to_bytes(4, "big") + body)
                raw.shutdown(socket.SHUT_WR)
                size = int.from_bytes(await _read_exact(raw, 4, deadline, self.clock), "big")
                require(condition=0 < size <= _CAP)
                payload = await _read_exact(raw, size, deadline, self.clock)
                tail, rights, flags = await _message(raw, 1, deadline, self.clock)
                _close(_rights(rights))
                require(
                    condition=not tail and not rights and not flags & ~int(socket.MSG_CMSG_CLOEXEC)
                )
                require(
                    condition=_peer(raw) == peer
                    and _entry(directory) == entry
                    and _mount_snapshot() == mounts
                    and started <= now(self.clock) < deadline
                )
                value = _object(payload)
                require(
                    condition=set(value) == {"format", "nonce", "identity"}
                    and value["format"] == "brain.status-current.reply.v1"
                    and value["nonce"] == nonce
                    and type(value["identity"]) is dict
                )
                return cast("dict[str, object]", value["identity"])
