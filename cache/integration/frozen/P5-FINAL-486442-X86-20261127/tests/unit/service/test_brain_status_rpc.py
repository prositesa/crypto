"""Real tester-UID Unix sockets with DATA role policy; native1001/1120 matrix remains open."""

from __future__ import annotations

import asyncio
import os
import socket
import struct
from typing import TYPE_CHECKING, cast

import pytest

from tests.unit.brain.short_paths import tmp_path as tmp_path  # noqa: PLC0414 -- Native short owned temporary fixture.
from tests.unit.service.test_brain_account_context import files as files  # noqa: PLC0414
from tests.unit.service.test_brain_account_status import status_files as status_files  # noqa: PLC0414
from tests.unit.service.test_brain_status_current import current_data as current_data  # noqa: PLC0414 -- Real journal/permit owner with declared installation/channel DATA.
from trader.sys.service import brain_status_rpc as rpc
from trader_domain.brain_wire import AccountStatusCheckV1
from trader_domain.canonical_json import canonical_bytes, loads_strict

if TYPE_CHECKING:
    from pathlib import Path

    from tests.unit.service.test_brain_account_status import Rig
    from tests.unit.service.test_brain_status_current import InstalledData
    from trader.sys.service.brain_status_current import CoreStatusCurrentProducer

type Data = tuple[Rig, CoreStatusCurrentProducer, InstalledData]


def body(data: Data) -> dict[str, object]:
    value = data[0]
    check = next(
        frame.body
        for session, frame in value.runtime._outbox
        if session is value.current and isinstance(frame.body, AccountStatusCheckV1)
    )
    return {
        "format": "brain.status-current.request.v1",
        "provider_id": value.current.provider_id.value,
        "start_nonce": value.current.hello.start_nonce,
        "nonce": "a" * 32,
        "check": check.model_dump(mode="json"),
    }


def frame(value: dict[str, object]) -> bytes:
    raw = canonical_bytes(value)
    return len(raw).to_bytes(4, "big") + raw


async def exchange(
    data: Data, path: Path, patch: pytest.MonkeyPatch, packet: bytes, client_uid: int | None = None
) -> tuple[bytes, bool]:
    # DATA expected-role profile only; UID/stat/SO_PEERCRED remain native.
    patch.setattr(rpc, "_CORE_UID", os.geteuid())
    patch.setattr(rpc, "_ATTESTD_UID", os.geteuid() if client_uid is None else client_uid)
    target = rpc.StatusCurrentRpc(  # guard-ok: socket framing deadline
        data[0].runtime, data[1], timeout_ms=500
    )
    loop = asyncio.get_running_loop()
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
        listener.bind(str(path))
        listener.listen(1)
        await target.start(listener)
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as peer:
                peer.setblocking(False)  # noqa: FBT003 -- Native nonblocking test socket.
                await loop.sock_connect(peer, str(path))
                if client_uid is None:
                    await loop.sock_sendall(peer, packet)
                    peer.shutdown(socket.SHUT_WR)
                result = bytearray()
                try:
                    async with asyncio.timeout(2):
                        while chunk := await loop.sock_recv(peer, 8192):
                            result.extend(chunk)
                except ConnectionResetError:
                    return bytes(result), False  # Refusal, never successful EOF proof.
                return bytes(result), True
        finally:
            await target.close()
            assert listener.fileno() == -1
            assert target._acceptor is not None
            assert target._acceptor.done()
            assert target._active is None or target._active[0].done()
            if client_uid is not None:
                assert target._active is None


def test_fresh_roundtrips_use_actual_pending_owner_and_revalidate_each_time(
    current_data: Data,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    query = body(current_data)
    for nonce in ("a" * 32, "b" * 32):
        query["nonce"] = nonce
        raw, eof = asyncio.run(
            exchange(current_data, tmp_path / nonce[0], monkeypatch, frame(query))
        )
        assert eof
        assert 0 < int.from_bytes(raw[:4], "big") == len(raw) - 4 <= 4096
        reply = cast("dict[str, object]", loads_strict(raw[4:]))
        assert set(reply) == {"format", "nonce", "identity"}
        assert (reply["format"], reply["nonce"]) == ("brain.status-current.reply.v1", nonce)
        identity = cast("dict[str, object]", reply["identity"])
        assert (identity["session_id"], identity["account_id"], identity["start_nonce"]) == (
            current_data[0].sid,
            current_data[0].account,
            current_data[0].current.hello.start_nonce,
        )
    assert current_data[2].reads == 4


@pytest.mark.parametrize(
    "fault",
    [
        "extra",
        "trailing",
        "oversize",
        "nonce",
        "operation",
        "context",
        "start",
        "session",
        "account",
        "peer",
    ],
)
def test_bad_or_noncurrent_query_returns_no_identity(
    current_data: Data,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
) -> None:
    query = body(current_data)
    check = cast("dict[str, object]", query["check"])
    if fault == "extra":
        query["uid"] = 1120
    elif fault == "nonce":
        query["nonce"] = "g" * 32
    elif fault == "operation":
        check["operation_id"] = "0" * 64
    elif fault == "context":
        check["context_sha256"] = "0" * 64
    elif fault == "start":
        query["start_nonce"] = "f" * 32
    elif fault in {"account", "session"}:
        key = "account_id" if fault == "account" else "session_id"
        old = cast("str", check[key])
        check[key] = old[:-1] + ("0" if old[-1] != "0" else "1")
    packet = frame(query)
    if fault == "trailing":
        packet += b"!"
    elif fault == "oversize":
        packet = (4097).to_bytes(4, "big")

    # A mismatched actual kernel UID is refused before reading even an empty packet.
    if fault == "peer":
        packet = b""
    raw, _eof = asyncio.run(
        exchange(
            current_data,
            tmp_path / "rpc",
            monkeypatch,
            packet,
            os.geteuid() + 1 if fault == "peer" else None,
        )
    )
    assert raw == b""
    if fault == "peer":
        assert current_data[2].reads == 0


@pytest.mark.parametrize("pid", [0, 1, 200])
def test_namespace_pid_is_metadata_and_never_a_role_grant(pid: int) -> None:
    # DATA codec control; actual cross-namespace PID0 comes from the native witness.
    native = rpc._peer_credentials(struct.pack("3i", pid, 1120, 1120))
    assert (native.pid, native.uid, native.gid) == (pid, 1120, 1120)
    other = rpc._peer_credentials(struct.pack("3i", pid, 1000, 1000))
    assert other.uid != rpc._ATTESTD_UID


@pytest.mark.parametrize(
    "record",
    [
        None,
        bytearray(12),
        b"",
        b"x" * 11,
        b"x" * 13,
        struct.pack("3i", -1, 1120, 1120),
        struct.pack("3i", 0, -1, 1120),
        struct.pack("3i", 0, 1120, -1),
    ],
)
def test_namespace_metadata_refuses_malformed_or_negative_records(record: object) -> None:
    with pytest.raises(ValueError, match="STATUS_CURRENT_RPC_REFUSED"):
        rpc._peer_credentials(cast("bytes", record))


def test_status_reader_uses_actual_native_unix_stream_and_shared_policy_stays_strict() -> None:
    from trader.sys.service.server import PeerIdentity  # noqa: PLC0415 -- Pin the independent unchanged generic Core policy.

    left, right = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
    with left, right:
        native = rpc.peer_identity(left)
        assert (native.pid, native.uid, native.gid) == (os.getpid(), os.getuid(), os.getgid())
    with (
        socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as datagram,
        pytest.raises(ValueError, match="STATUS_CURRENT_RPC_REFUSED"),
    ):
        rpc.peer_identity(datagram)
    with pytest.raises(ValueError, match="invalid native peer identity"):
        PeerIdentity(0, 1120, 1120)
