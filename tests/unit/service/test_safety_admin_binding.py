"""Actual Store/EJ/server files and lifecycle; UID/business ports explicitly DATA.

The existing allowed-peer unit seam tests task draining, not SO_PEERCRED, Core1001,
Root/consent approval or target behavior. No effect/engine owner is composed.
"""

import asyncio
import os
from collections.abc import Callable
from pathlib import Path
from types import MethodType

import pytest

from tests.unit.service.test_safety_runtime import Inputs, inventory
from tests.unit.service.test_safety_runtime import inputs as inputs  # noqa: PLC0414
from tests.unit.service.test_server import FakePublicHub, allow_unit_peer, health, receive
from trader.admin.api.api import AdminApi
from trader.sys.service import admin_composition as composition
from trader.sys.service.admin_reads import StoreAdminReads
from trader.sys.service.safety_runtime import SafetyRuntime
from trader.sys.service.server import CORE_PEER_UIDS, CoreServer
from trader_domain.admin_wire import LiveStatusRequest, ReadReply, RefusedReply
from trader_domain.exec_journal import SinkFailureError
from trader_domain.health_wire import Subscribed, SubscribeRequest, encode_request


def factory(inputs: Inputs, monkeypatch: pytest.MonkeyPatch) -> composition.AdminServerFactory:
    settings, store, directory = inputs
    monkeypatch.setattr(composition, "EMERGENCY_DIRECTORY", directory)
    return composition.AdminServerFactory(store, settings=settings)


def create(factory: composition.AdminServerFactory, path: Path, hub: FakePublicHub) -> CoreServer:
    return factory(hub, health, path=path, socket_gid=os.getgid(), allowed_uids=CORE_PEER_UIDS)


def safety_of(server: CoreServer) -> SafetyRuntime:
    callback = server._owned_shutdown
    assert isinstance(callback, MethodType)
    owner = callback.__self__
    assert type(owner) is SafetyRuntime
    return owner


def prove_held_health_and_close(server: CoreServer) -> None:
    """Unavailable safety is visible while the actual public endpoint stays usable."""

    async def case() -> None:
        try:
            assert type(server) is CoreServer
            assert server._owned_shutdown is None
            assert server._before_shutdown is None
            assert server._health().preflight_state == "SAFETY_HELD"
            api = server._admin
            assert type(api) is AdminApi
            reads = api._ports.reads
            assert type(reads) is StoreAdminReads
            assert reads._authority is None
            assert api._ports.desk is None
            assert api._ports.resumer is None
            reply = await api.handle(
                1002, LiveStatusRequest(v=1, request_id="held-data", verb="live.status")
            )
            assert isinstance(reply, RefusedReply)
            await server.start()
            assert server.path.is_socket()
        finally:
            await server.close()
        await server.close()

    asyncio.run(case())
    assert not server.path.exists()


def test_actual_deferred_owner_live_read_and_endpoint_close_preserves_borrowed_store(
    inputs: Inputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings, store, directory = inputs
    build = factory(inputs, monkeypatch)
    unexpected = None
    try:
        with pytest.raises(FileNotFoundError):
            unexpected = SafetyRuntime.open_existing(settings, store, directory)
    finally:
        if unexpected is not None:
            unexpected.close()
    assert list(directory.iterdir()) == []
    prove_held_health_and_close(create(build, directory.parent / "a.sock", FakePublicHub()))
    assert list(directory.iterdir()) == []
    SafetyRuntime.provision_fresh(settings, store, directory).close()
    server = create(build, directory.parent / "a.sock", FakePublicHub())
    assert type(server) is CoreServer
    owner = safety_of(server)
    api = server._admin
    assert type(api) is AdminApi
    reads = api._ports.reads
    assert type(reads) is StoreAdminReads
    assert reads._authority is owner.control.authority
    reply = asyncio.run(
        api.handle(1002, LiveStatusRequest(v=1, request_id="data", verb="live.status"))
    )
    assert isinstance(reply, ReadReply)
    assert dict(reply.rows[0]) == {
        "live_authorized": False,
        "stop_live_this_process": False,
        "emergency_this_process": False,
    }
    ej = owner.emergency

    async def case() -> None:
        await server.start()
        assert server.path.is_socket()
        await server.close()
        await server.close()

    asyncio.run(case())
    assert not server.path.exists()
    assert ej._closed
    assert store.core_writer.clock is store.clock
    SafetyRuntime.open_existing(settings, store, directory).close()


@pytest.mark.parametrize("phase", ["constructor", "start", "adoption"])
def test_factory_and_start_failure_release_actual_safety_without_healing_or_closing_store(
    inputs: Inputs, monkeypatch: pytest.MonkeyPatch, phase: str
) -> None:
    settings, store, directory = inputs
    SafetyRuntime.provision_fresh(settings, store, directory).close()
    build = factory(inputs, monkeypatch)
    path = directory.parent / "fail.sock"
    if phase == "constructor":
        with pytest.raises(ValueError, match="socket_gid"):
            build(FakePublicHub(), health, path=path, socket_gid=-1, allowed_uids=CORE_PEER_UIDS)
    elif phase == "adoption":

        def reject(
            _server: CoreServer,
            _callback: object,
            *,
            before: Callable[[], None] | None = None,  # noqa: ARG001 -- Actual caller keyword.
        ) -> None:
            raise RuntimeError("DATA adoption failed")

        monkeypatch.setattr(CoreServer, "own_shutdown", reject)
        with pytest.raises(RuntimeError, match="DATA adoption failed"):
            create(build, path, FakePublicHub())
    else:
        server = create(build, path, FakePublicHub())
        path.write_bytes(b"foreign DATA")

        async def case() -> None:
            try:
                with pytest.raises(FileExistsError):
                    await server.start()
            finally:
                await server.close()

        asyncio.run(case())
        assert path.read_bytes() == b"foreign DATA"
    assert store.core_writer.clock is store.clock
    SafetyRuntime.open_existing(settings, store, directory).close()


def test_cancelled_close_drains_real_subscription_before_ram_end_fallback_and_ej(
    inputs: Inputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings, store, directory = inputs
    SafetyRuntime.provision_fresh(settings, store, directory).close()
    hub = FakePublicHub()
    server = create(factory(inputs, monkeypatch), directory.parent / "s.sock", hub)
    owner = safety_of(server)
    state, ej = owner.control.authority, owner.emergency
    real_close = owner.close
    events: list[tuple[int, int, int, bool]] = []

    def close() -> None:
        events.append(
            (server.active_clients, len(server._writers), hub.broker.subscriptions, ej._closed)
        )
        real_close()

    server._owned_shutdown = close  # DATA observation of the already-adopted actual close.
    allow_unit_peer(monkeypatch)

    async def case() -> None:
        await server.start()
        reader, writer = await asyncio.open_unix_connection(server.path)
        try:
            writer.write(
                encode_request(
                    SubscribeRequest(
                        v=1, request_id="s", verb="market.subscribe", symbols=("BTCUSDT",)
                    )
                )
            )
            await writer.drain()
            assert isinstance(await receive(reader), Subscribed)
            original = server._close_owned
            started, release = asyncio.Event(), asyncio.Event()

            async def wait_then_close() -> None:
                started.set()
                await release.wait()
                await original()

            monkeypatch.setattr(server, "_close_owned", wait_then_close)
            closing = asyncio.create_task(server.close())
            await started.wait()
            closing.cancel()
            release.set()
            with pytest.raises(asyncio.CancelledError):
                await closing
            assert await reader.read() == b""
            await server.close()
        finally:
            writer.close()
            await writer.wait_closed()
            await server.close()

    asyncio.run(case())
    assert events == [(0, 0, 0, False)]
    assert not state.live_authorized
    assert ej._closed
    assert store.core_writer.clock is store.clock


def test_shutdown_registration_is_single_before_start_and_callback_clears_before_error(
    tmp_path: Path,
) -> None:
    server = CoreServer(FakePublicHub(), health, path=tmp_path / "r.sock", socket_gid=os.getgid())
    calls: list[str] = []

    def close() -> None:
        calls.append("owned")
        raise OSError("DATA owned close failed")

    server.own_shutdown(close)
    with pytest.raises(RuntimeError, match="already registered"):
        server.own_shutdown(close)

    async def case() -> None:
        await server.start()
        with pytest.raises(RuntimeError, match="started"):
            server.own_shutdown(close)
        with pytest.raises(OSError, match="DATA owned close failed"):
            await server.close()
        with pytest.raises(OSError, match="DATA owned close failed"):
            await server.close()
        assert server.shutdown_debt

    asyncio.run(case())
    assert calls == ["owned"]
    assert not server.path.exists()


@pytest.mark.parametrize("damage", ["corrupt", "alias"])
def test_foreign_companion_never_heals_and_borrowed_store_survives(
    inputs: Inputs, monkeypatch: pytest.MonkeyPatch, damage: str
) -> None:
    settings, store, directory = inputs
    SafetyRuntime.provision_fresh(settings, store, directory).close()
    head = directory / ".control-notes.head"
    if damage == "corrupt":
        head.write_bytes(b"!")
    else:
        os.link(head, directory / "foreign-alias")
    before = inventory(directory)
    unexpected = None
    try:
        with pytest.raises(
            SinkFailureError, match=r"CONTROL_FALLBACK_UNAVAILABLE|JOURNAL_FILE_REFUSED"
        ):
            unexpected = SafetyRuntime.open_existing(settings, store, directory)
    finally:
        if unexpected is not None:
            unexpected.close()
    assert inventory(directory) == before
    prove_held_health_and_close(
        create(factory(inputs, monkeypatch), directory.parent / "c.sock", FakePublicHub())
    )
    assert inventory(directory) == before
    assert store.core_writer.clock is store.clock
