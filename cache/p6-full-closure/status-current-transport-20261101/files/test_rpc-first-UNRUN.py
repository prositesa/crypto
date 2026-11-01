"""Real Unix roundtrips on tester UID; expected-role policy is explicitly DATA.

UID/stat/getsockopt are never faked. Production1001/1120 native matrix, protected
listener provisioning and SafeBox consumer/factory acceptance remain pending.
"""

from __future__ import annotations

import asyncio
import os
import socket
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, cast

import pytest

from tests.unit.brain.short_paths import tmp_path as tmp_path  # noqa: PLC0414 -- Native short owned temporary fixture.
from tests.unit.service.test_brain_status_current import current_data as current_data  # noqa: PLC0414 -- Real journal/permit owner with declared installation/channel DATA.
from trader.sys.service import brain_installation as reader
from trader.sys.service import brain_status_rpc as rpc
from trader_domain.canonical_json import canonical_bytes, loads_strict

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from tests.unit.service.test_brain_account_status import Rig
    from tests.unit.service.test_brain_status_current import InstalledData
    from trader.sys.service.brain_status_current import CoreStatusCurrentProducer

type Data = tuple[Rig, CoreStatusCurrentProducer, InstalledData]


@asynccontextmanager
async def serving(
    data: Data, path: Path, patch: pytest.MonkeyPatch
) -> AsyncIterator[rpc.StatusCurrentRpc]:
    # Test-only expected role profile, never a production constructor/caller flag.
    patch.setattr(rpc, "_CORE_UID", os.geteuid())
    patch.setattr(rpc, "_ATTESTD_UID", os.geteuid())
    target = rpc.StatusCurrentRpc(data[0].runtime, data[1], timeout_ms=500)
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
        listener.bind(str(path))
        listener.listen(1)
        try:
            await target.start(listener)
            yield target
        finally:
            await target.close()
            assert listener.fileno() == -1
            assert target._acceptor is not None and target._acceptor.done()
            assert target._active is None or target._active[0].done()


def body(data: Data) -> dict[str, object]:
    value = data[0]
    intent = value.runtime.pending_status(value.current, value.sid)
    assert intent is not None
    return {
        "format": "brain.status-current.request.v1",
        "provider_id": intent.provider_id.value,
        "start_nonce": intent.start_nonce,
        "nonce": "a" * 32,
        "check": {
            "operation_version": 1,
            "account_id": intent.account_id,
            "session_id": intent.session_id,
            "operation_id": intent.operation_id,
            "context_sha256": intent.context_sha256,
        },
    }


def frame(value: dict[str, object]) -> bytes:
    raw = canonical_bytes(value)
    return len(raw).to_bytes(4, "big") + raw


async def exchange(path: Path, packet: bytes) -> tuple[bytes, bool]:
    loop = asyncio.get_running_loop()
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as peer:
        peer.setblocking(False)
        await loop.sock_connect(peer, str(path))
        native = rpc.peer_identity(peer)
        assert (native.pid, native.uid) == (os.getpid(), os.geteuid())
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


def test_fresh_roundtrips_use_actual_pending_owner_and_revalidate_each_time(
    current_data: Data,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        async with serving(current_data, tmp_path / "rpc", monkeypatch):
            query = body(current_data)
            for nonce in ("a" * 32, "b" * 32):
                query["nonce"] = nonce
                raw, eof = await exchange(tmp_path / "rpc", frame(query))
                assert eof
                assert 0 < int.from_bytes(raw[:4], "big") == len(raw) - 4 <= 4096
                reply = cast("dict[str, object]", loads_strict(raw[4:]))
                assert set(reply) == {"format", "nonce", "identity"}
                assert (reply["format"], reply["nonce"]) == ("brain.status-current.reply.v1", nonce)
                identity = cast("dict[str, object]", reply["identity"])
                assert (
                    identity["session_id"],
                    identity["account_id"],
                    identity["start_nonce"],
                ) == (
                    current_data[0].sid,
                    current_data[0].account,
                    current_data[0].current.hello.start_nonce,
                )
            assert current_data[2].reads == 4

    asyncio.run(run())


@pytest.mark.parametrize(
    "fault",
    [
        "extra",
        "duplicate",
        "trailing",
        "oversize",
        "nonce",
        "operation",
        "context",
        "start",
        "session",
        "account",
        "expired",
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
        check[key] = cast("str", check[key])[:-1] + "Z"
    elif fault == "expired":
        current_data[0].clock.advance_ns(301_000_000_000)
    packet = frame(query)
    if fault == "duplicate":
        raw = canonical_bytes(query).replace(b'"format":', b'"format":"bad","format":', 1)
        packet = len(raw).to_bytes(4, "big") + raw
    elif fault == "trailing":
        packet += b"!"
    elif fault == "oversize":
        packet = (4097).to_bytes(4, "big")

    async def run() -> None:
        async with serving(current_data, tmp_path / "rpc", monkeypatch):
            raw, _eof = await exchange(tmp_path / "rpc", packet)
            assert raw == b""

    asyncio.run(run())


def test_changed_installation_between_current_and_revalidate_refuses(
    current_data: Data,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def changed() -> bytes:
        result = current_data[2].read()
        if current_data[2].reads == 1:
            current_data[2].release()
        return result

    monkeypatch.setattr(reader, "_protected_projection", changed)

    async def run() -> None:
        async with serving(current_data, tmp_path / "rpc", monkeypatch):
            raw, _eof = await exchange(tmp_path / "rpc", frame(body(current_data)))
            assert raw == b""

    asyncio.run(run())


def test_fixed_production_uid_refuses_actual_noncore_listener_before_adoption(
    current_data: Data, tmp_path: Path
) -> None:
    assert os.geteuid() != 1001  # Ordinary native tester precondition; no skip/fake UID.

    async def run() -> None:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
            listener.bind(str(tmp_path / "rpc"))
            listener.listen(1)
            target = rpc.StatusCurrentRpc(current_data[0].runtime, current_data[1], timeout_ms=500)
            with pytest.raises(ValueError, match="STATUS_CURRENT_RPC_REFUSED"):
                await target.start(listener)
            assert listener.fileno() >= 0
            await target.close()

    asyncio.run(run())
