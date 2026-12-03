"""P5 E17 core.sock routing: admin frames reach the AdminApi with the kernel uid."""

import asyncio
import os
from contextlib import suppress
from pathlib import Path

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.brain.test_admin import owners, request, rows
from tests.unit.brain.test_admin import receive as brain_receive
from tests.unit.brain.test_readviews import _legacy_decision
from tests.unit.domain.test_private_discussion import large_reply
from tests.unit.service.test_execution_store import configured
from tests.unit.service.test_server import FakePublicHub, health, receive
from trader.agent.brain.readviews import BrainReadProjection
from trader.store import DatabaseSettings, SynchronousMode, core_database_settings
from trader.store.audit_db import AuditLog
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service import server
from trader.sys.service.admin_composition import compose_admin
from trader.sys.service.admin_reads import SchemaReads
from trader.sys.service.brain_admin import BrainAdmin
from trader_domain import admin_wire
from trader_domain import brain_adminwire as aw
from trader_domain.admin_wire import (
    AdminReply,
    AdminRequest,
    AdminVerb,
    DoneReply,
    LiveStopRequest,
    ReadReply,
    RefusalCode,
    RefusedReply,
    ReleaseSchemasRequest,
)
from trader_domain.brain_portal_view import DiscussionRead
from trader_domain.clock import ManualClock
from trader_domain.health_wire import (
    FRAME_HEADER_BYTES,
    ErrorReply,
    HealthReply,
    HealthRequest,
    decode_reply,
    encode_request,
    frame_length,
)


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


@pytest.mark.parametrize("uid", [0, 1002, 1003])
def test_admin_owners_do_not_replace_each_other(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, uid: int
) -> None:
    """Real owners/socket; expected kernel UID is explicit policy DATA only."""
    as_peer(monkeypatch, uid)
    admin = RecordingAdmin()

    async def run() -> None:
        with owners(tmp_path) as (_base, _clock, journal, _runtime, files, controller):
            service = server.CoreServer(
                FakePublicHub(),
                health,
                path=tmp_path / "core.sock",
                socket_gid=os.getgid(),
                admin=admin,
            )
            service.bind_brain_admin(controller)
            await service.start()
            frames = (
                STOP,
                aw.encode_request(request(files)),
                encode_request(HealthRequest(v=1, request_id="public", verb="health")),
            )
            try:
                for position, frame in enumerate(frames):
                    reader, writer = await asyncio.open_unix_connection(service.path)
                    try:
                        writer.write(frame)
                        await writer.drain()
                        if position == 0:
                            reply = await admin_reply(reader)
                            assert type(reply) is DoneReply
                            assert reply.of is AdminVerb.LIVE_STOP
                        elif position == 1:
                            if uid == 1002:
                                brain = aw.decode_reply(await brain_receive(reader))
                                assert type(brain) is aw.AdminStateV2
                                assert brain.state == "APPLIED"
                            else:
                                async with asyncio.timeout(2):
                                    assert await reader.read() == b""
                        else:
                            public = decode_reply(await brain_receive(reader))
                            assert type(public) is HealthReply
                        assert await reader.read() == b""
                    finally:
                        writer.close()
                        await writer.wait_closed()
                assert admin.seen == [
                    (uid, LiveStopRequest(v=1, request_id="s1", verb="live.stop"))
                ]
                assert len(rows(journal)) == (1 if uid == 1002 else 0)
            finally:
                await service.close()
            assert not service.path.exists()

    asyncio.run(run())


async def _release_schema_exchange(
    service: server.CoreServer, command: ReleaseSchemasRequest
) -> AdminReply:
    reader, writer = await asyncio.open_unix_connection(service.path)
    try:
        writer.write(admin_wire.encode_request(command))
        await writer.drain()
        reply = await admin_reply(reader)
        assert await reader.read() == b""
        return reply
    finally:
        writer.close()
        await writer.wait_closed()


@pytest.mark.parametrize("uid", [0, 1002, 1003])
def test_release_schema_socket_routes_original_codec_to_root_only_real_store_reads(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, uid: int
) -> None:
    """Actual Store/socket exchange; injected peer IDs are DATA, not native UID proof."""
    settings = configured(tmp_path)
    home = settings.bootstrap.data_path()
    runtime = ExecutionStoreRuntime(
        ManualClock(1_800_000_000_000_000_000), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
    )
    try:
        runtime.open_writer(core_database_settings(home), wait_for_dead_holder=True)
        runtime.open_market_schema(
            DatabaseSettings(
                path=home / "market.db",
                synchronous=SynchronousMode.NORMAL,
                busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            ),
            wait_for_dead_holder=True,
        )
        owner = runtime.core_writer
        before = owner.call(lambda writer: AuditLog(writer, runtime.clock).head().sequence)

        async def scenario() -> None:
            source = SchemaReads(runtime)
            api = await asyncio.to_thread(compose_admin, runtime, schemas=source)
            service = server.CoreServer(
                FakePublicHub(),
                health,
                path=tmp_path / "release-schema.sock",
                socket_gid=os.getgid(),
                allowed_uids=frozenset({0, 1002, 1003}),
                admin=api,
            )
            command = ReleaseSchemasRequest(
                v=1, request_id="socket-schemas", verb="release.schemas"
            )
            try:
                await service.start()
                as_peer(monkeypatch, 0)
                first = await _release_schema_exchange(service, command)
                assert type(first) is ReadReply
                assert tuple(dict(row)["database_name"] for row in first.rows) == (
                    "core.db",
                    "market.db",
                )
                with monkeypatch.context() as changed:
                    as_peer(changed, uid)
                    answer = await _release_schema_exchange(service, command)
                    if uid == 0:
                        assert type(answer) is ReadReply
                        assert answer.rows == first.rows
                    else:
                        assert answer == RefusedReply(
                            v=1,
                            request_id="socket-schemas",
                            verb="refused",
                            code=RefusalCode.PEER_REFUSED,
                        )
                restored = await _release_schema_exchange(service, command)
                assert type(restored) is ReadReply
                assert restored.rows == first.rows
            finally:
                await service.close()
                await source.reap()
            assert not service.path.exists()

        asyncio.run(scenario())
        assert owner.call(lambda writer: AuditLog(writer, runtime.clock).head().sequence) == before
    finally:
        runtime.close()


@pytest.mark.parametrize("oversized", [False, True])
def test_private_discussion_encodes_once_and_refuses_oversize_before_socket_bytes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, oversized: bool
) -> None:
    """Scalar encoding boundary; injected peer IDs and large display DATA grant no authority."""
    as_peer(monkeypatch, 1002)
    attempted: list[type[object]] = []
    original_handle = BrainAdmin.handle
    original_encode = aw.encode_reply

    def handle(owner: BrainAdmin, command: aw.AdminRequest) -> aw.AdminReply:
        reply = original_handle(owner, command)
        if oversized and isinstance(reply, aw.AdminDiscussionStateV2):
            return large_reply(reply.view, request_id=reply.request_id, query=reply.query)
        return reply

    def encode(reply: aw.AdminReply) -> bytes:
        attempted.append(type(reply))
        return original_encode(reply)

    monkeypatch.setattr(BrainAdmin, "handle", handle)
    monkeypatch.setattr(aw, "encode_reply", encode)

    async def run() -> None:
        with owners(tmp_path) as (_base, _clock, journal, _runtime, _files, controller):
            journal.append(_legacy_decision())
            controller.bind_discussion_projection(BrainReadProjection(journal.replay()))
            tip = journal.tip
            service = server.CoreServer(
                FakePublicHub(), health, path=tmp_path / "discussion.sock", socket_gid=os.getgid()
            )
            service.bind_brain_admin(controller)
            await service.start()
            try:
                reader, writer = await asyncio.open_unix_connection(service.path)
                try:
                    command = aw.AdminDiscussionReadV2(
                        v=2,
                        request_id="bounded-read",
                        verb="brain.discussion",
                        projection="private-discussion/v1",
                        query=DiscussionRead(limit=1),
                    )
                    writer.write(aw.encode_request(command))
                    await writer.drain()
                    async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                        data = await reader.read()
                    reply = aw.decode_reply(data)
                    assert reply.request_id == command.request_id
                    if oversized:
                        assert isinstance(reply, aw.AdminRefusedV2)
                        assert reply.code == "CAPABILITY_UNAVAILABLE"
                        assert attempted == [aw.AdminDiscussionStateV2, aw.AdminRefusedV2]
                    else:
                        assert isinstance(reply, aw.AdminDiscussionStateV2)
                        assert reply.view.total == 1
                        assert attempted == [aw.AdminDiscussionStateV2]
                    assert len(data) <= 262_144 + 4
                    assert journal.tip == tip
                finally:
                    writer.close()
                    await writer.wait_closed()
            finally:
                await service.close()
            assert not service.path.exists()

    asyncio.run(run())
