"""Tester-UID Unix transport; custody/expected roles are DATA, no Root/RO proof."""

from __future__ import annotations

import asyncio
import os
import socket
import struct
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from tests.safebox.attestd.test_account_status_protocol import request
from tests.unit.brain.short_paths import tmp_path as tmp_path  # noqa: PLC0414 -- Owned short path.
from trader_safebox.attestd import status_core_rpc as rpc
from trader_safebox.attestd.helper_client import HelperHeldError, _read_exact, now
from trader_safebox.attestd.status_protocol import _object
from trader_safebox.gate.attest import canonical
from trader_safebox.vault.clock import SystemClock

if TYPE_CHECKING:
    from collections.abc import Iterator


@pytest.mark.parametrize("fault", ["valid", "nonce", "trailing", "rights", "no-eof", "oversize"])
def test_real_stream_requires_nonce_closed_frame_and_actual_eof(  # noqa: PLR0915 -- One owned stream lifetime and real refusal schedules.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    clock = SystemClock()

    @contextmanager
    def directory(_name: str) -> Iterator[int]:
        fd = os.open(tmp_path, os.O_DIRECTORY | os.O_RDONLY)
        try:
            yield fd
        finally:
            os.close(fd)

    monkeypatch.setattr(rpc, "_parent", directory)  # DATA custody profile only.
    monkeypatch.setattr(rpc, "_mount_snapshot", lambda: b"MOUNT-DATA")
    monkeypatch.setattr(rpc, "_readonly_export", lambda *_a, **_k: None)
    for name in ("_CORE_UID", "_ATTESTD_UID", "_BRAINRUN_GID"):
        monkeypatch.setattr(rpc, name, os.geteuid())
    peers: list[socket.socket] = []
    native_peer = rpc._peer

    def audit(peer: socket.socket) -> bytes:
        peers.append(peer)
        return native_peer(peer)

    monkeypatch.setattr(rpc, "_peer", audit)  # Observe, never replace SO_PEERCRED.

    async def run() -> None:
        loop = asyncio.get_running_loop()
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
            path = tmp_path / "status-current.sock"
            listener.bind(str(path))
            path.chmod(0o660)
            listener.listen(1)
            listener.setblocking(False)  # noqa: FBT003 -- Native nonblocking listener.

            async def serve() -> None:
                peer, _ = await loop.sock_accept(listener)
                with peer:
                    size = int.from_bytes(
                        await _read_exact(peer, 4, now(clock) + 1_000_000_000, clock), "big"
                    )
                    body = _object(await _read_exact(peer, size, now(clock) + 1_000_000_000, clock))
                    assert await loop.sock_recv(peer, 1) == b""
                    payload = canonical(
                        {
                            "format": "brain.status-current.reply.v1",
                            "nonce": body["nonce"] if fault != "nonce" else "wrong",
                            "identity": {"DATA": True},
                        }
                    )
                    packet = len(payload).to_bytes(4, "big") + payload
                    if fault == "oversize":
                        packet = (4097).to_bytes(4, "big")
                    if fault == "trailing":
                        packet += b"!"
                    if fault == "rights":
                        fd = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY)
                        try:
                            peer.sendmsg(
                                [packet],
                                [(socket.SOL_SOCKET, socket.SCM_RIGHTS, struct.pack("i", fd))],
                            )
                        finally:
                            os.close(fd)
                    else:
                        await loop.sock_sendall(peer, packet)
                    if fault == "no-eof":
                        await asyncio.sleep(1)

            before = len(tuple(Path("/proc/self/fd").iterdir()))  # noqa: ASYNC240 -- Immediate native FD fence, no yielding.
            server = asyncio.create_task(serve())
            try:
                client = rpc.StatusCoreRpc(clock, timeout_ms=100)
                if fault == "valid":
                    assert await client.query("codex_cli", "a" * 32, request()) == {"DATA": True}
                else:
                    with pytest.raises((ValueError, OSError, RuntimeError, TimeoutError)):
                        await client.query("codex_cli", "a" * 32, request())
            finally:
                if fault != "no-eof":
                    await server
                else:
                    server.cancel()
                    await asyncio.gather(server, return_exceptions=True)
            assert len(tuple(Path("/proc/self/fd").iterdir())) == before  # noqa: ASYNC240 -- Same immediate native FD fence.
        assert peers
        assert all(peer.fileno() == -1 for peer in peers)

    asyncio.run(run())


def test_wrong_actual_kernel_peer_uid_cannot_authenticate(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        rpc, "_CORE_UID", os.geteuid() + 1
    )  # DATA expected role, native credentials untouched.
    first, second = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
    with first, second, pytest.raises(HelperHeldError, match="Core STATUS"):
        rpc._peer(first)
