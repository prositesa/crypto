"""P5 E17 core.sock routing: admin frames reach the AdminApi with the kernel uid."""

import asyncio
import os
from contextlib import suppress
from pathlib import Path

import pytest

from tests.unit.service.test_server import FakePublicHub, health, receive
from trader.sys.service import server
from trader_domain import admin_wire
from trader_domain.admin_wire import (
    AdminReply,
    AdminRequest,
    AdminVerb,
    DoneReply,
    LiveStopRequest,
    RefusalCode,
    RefusedReply,
)
from trader_domain.health_wire import FRAME_HEADER_BYTES, ErrorReply, frame_length


class RecordingAdmin:
    def __init__(self) -> None:
        self.seen: list[tuple[int, AdminRequest]] = []

    async def handle(self, uid: int, request: AdminRequest) -> AdminReply:
        self.seen.append((uid, request))
        return DoneReply(
            v=1,
            request_id=request.request_id,
            verb="done",
            of=AdminVerb(request.verb),
            audit_id=None,
            code=None,
        )


def as_peer(monkeypatch: pytest.MonkeyPatch, uid: int) -> None:
    def identity(_peer: server.PeerSocket) -> server.PeerIdentity:
        return server.PeerIdentity(1, uid, uid)

    monkeypatch.setattr(server, "peer_identity", identity)


async def admin_reply(reader: asyncio.StreamReader) -> AdminReply:
    async with asyncio.timeout(2):
        header = await reader.readexactly(FRAME_HEADER_BYTES)
        return admin_wire.decode_reply(header + await reader.readexactly(frame_length(header)))


def exchange(
    tmp_path: Path, admin: server.AdminHandler | None, frame: bytes, *, admin_answer: bool
) -> object:
    async def case() -> object:
        service = server.CoreServer(
            FakePublicHub(),
            health,
            path=tmp_path / "core.sock",
            socket_gid=os.getgid(),
            admin=admin,
        )
        await service.start()
        try:
            reader, writer = await asyncio.open_unix_connection(service.path)
            writer.write(frame)
            await writer.drain()
            reply = await (admin_reply(reader) if admin_answer else receive(reader))
            assert await reader.read() == b""
            writer.close()
            await writer.wait_closed()
            return reply
        finally:
            await service.close()

    return asyncio.run(case())


STOP = admin_wire.encode_request(LiveStopRequest(v=1, request_id="s1", verb="live.stop"))


def test_an_admin_verb_reaches_the_admin_api_with_the_kernel_uid(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    as_peer(monkeypatch, 1002)
    admin = RecordingAdmin()
    reply = exchange(tmp_path, admin, STOP, admin_answer=True)
    assert isinstance(reply, DoneReply)
    assert reply.of is AdminVerb.LIVE_STOP
    assert admin.seen == [(1002, LiveStopRequest(v=1, request_id="s1", verb="live.stop"))]


def test_without_an_admin_api_every_admin_verb_is_unavailable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    as_peer(monkeypatch, 0)
    reply = exchange(tmp_path, None, STOP, admin_answer=True)
    assert reply == RefusedReply(v=1, request_id="s1", verb="refused", code=RefusalCode.UNAVAILABLE)


def test_a_frame_of_neither_wire_gets_the_fixed_bad_request(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    as_peer(monkeypatch, 1002)
    body = b'{"request_id":"x","v":1,"verb":"live.go"}'
    frame = len(body).to_bytes(FRAME_HEADER_BYTES, "big") + body
    admin = RecordingAdmin()
    reply = exchange(tmp_path, admin, frame, admin_answer=False)
    assert isinstance(reply, ErrorReply)
    assert reply.code == "BAD_REQUEST"
    assert admin.seen == []


def test_the_trader_uid_never_reaches_the_admin_api(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    as_peer(monkeypatch, 1000)
    admin = RecordingAdmin()

    async def case() -> bytes:
        service = server.CoreServer(
            FakePublicHub(),
            health,
            path=tmp_path / "core.sock",
            socket_gid=os.getgid(),
            admin=admin,
        )
        await service.start()
        try:
            reader, writer = await asyncio.open_unix_connection(service.path)
            writer.write(STOP)
            await writer.drain()
            try:
                async with asyncio.timeout(2):
                    data = await reader.read()
            except ConnectionResetError:  # closed with the request unread: never answered
                data = b""
            writer.close()
            with suppress(ConnectionResetError):
                await writer.wait_closed()
            return data
        finally:
            await service.close()

    assert asyncio.run(case()) == b""
    assert admin.seen == []
