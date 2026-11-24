"""Fixed authenticated Core STATUS transport; returned metadata is not authority."""

from __future__ import annotations

import asyncio
import secrets
from typing import TYPE_CHECKING

from trader_safebox.attestd.helper_client import (
    _close,
    _message,
    _read_exact,
    _rights,
    now,
)
from trader_safebox.attestd.status_core_custody import CMSG_CLOEXEC, core_custody
from trader_safebox.attestd.status_current_wire import (
    CurrentStatusDeniedError,
    decode_reply,
    decode_reply_v2,
    denied_reply_v2,
    encode_request,
    encode_request_v2,
    reply_length,
    require,
)

if TYPE_CHECKING:
    from trader_safebox.attestd.status_protocol import (
        AccountStatusRequestV1,
        AccountStatusRequestV2,
    )
    from trader_safebox.vault.clock import Clock
_TIMEOUT_MS = 5000


class StatusCoreRpc:
    def __init__(self, clock: Clock, *, timeout_ms: int) -> None:
        require(condition=type(timeout_ms) is int and 0 < timeout_ms <= _TIMEOUT_MS)
        self.clock, self.timeout_ms = clock, timeout_ms

    async def query(
        self, provider: str, start_nonce: str, check: AccountStatusRequestV1
    ) -> dict[str, object]:
        nonce = secrets.token_hex(16)
        body = encode_request(provider, start_nonce, nonce, check)
        started = now(self.clock)
        deadline = started + self.timeout_ms * 1_000_000
        with core_custody() as custody:
            raw = custody.connection
            loop = asyncio.get_running_loop()
            async with asyncio.timeout(self.timeout_ms / 1000):
                await loop.sock_connect(raw, custody.path)
                peer = custody.peer()
                await loop.sock_sendall(raw, len(body).to_bytes(4, "big") + body)
                custody.write_eof()
                size = reply_length(await _read_exact(raw, 4, deadline, self.clock))
                payload = await _read_exact(raw, size, deadline, self.clock)
                tail, rights, flags = await _message(raw, 1, deadline, self.clock)
                _close(_rights(rights))
                require(condition=not tail and not rights and not flags & ~CMSG_CLOEXEC)
                require(condition=custody.peer() == peer and started <= now(self.clock) < deadline)
                return decode_reply(payload, nonce)

    async def query_v2(
        self, provider: str, start_nonce: str, check: AccountStatusRequestV2
    ) -> dict[str, object]:
        nonce = secrets.token_hex(16)
        body = encode_request_v2(provider, start_nonce, nonce, check)
        started = now(self.clock)
        deadline = started + self.timeout_ms * 1_000_000
        with core_custody() as custody:
            raw = custody.connection
            loop = asyncio.get_running_loop()
            async with asyncio.timeout(self.timeout_ms / 1000):
                await loop.sock_connect(raw, custody.path)
                peer = custody.peer()
                await loop.sock_sendall(raw, len(body).to_bytes(4, "big") + body)
                custody.write_eof()
                size = reply_length(await _read_exact(raw, 4, deadline, self.clock))
                payload = await _read_exact(raw, size, deadline, self.clock)
                tail, rights, flags = await _message(raw, 1, deadline, self.clock)
                _close(_rights(rights))
                require(condition=not tail and not rights and not flags & ~CMSG_CLOEXEC)
                require(condition=custody.peer() == peer and started <= now(self.clock) < deadline)
                if not denied_reply_v2(payload, provider, start_nonce, nonce, check):
                    return decode_reply_v2(payload, nonce)
        # A denial still needs the original context manager's final native
        # path/FD custody check. Raising inside its yield would skip that check.
        raise CurrentStatusDeniedError("current STATUS eligibility denied")
