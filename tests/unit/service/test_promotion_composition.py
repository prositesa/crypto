"""Original lifetime/fence composition DATA; native HUMAN approval remains unproved."""

from __future__ import annotations

import asyncio
import os
import socket
import struct
from typing import TYPE_CHECKING, cast

import pytest
from pydantic import ValidationError

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service.test_admin_composition import native_admin_settings
from tests.unit.service.test_server import FakePublicHub, health
from trader.admin.api.api import AdminApi, AdminPorts
from trader.store import core_database_settings
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service import admin_composition as composition
from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap
from trader.sys.service.promotion_revocation import PromotionRevocationFence, PromotionRevokedError
from trader.sys.service.promotion_runtime import PromotionReadAllocation
from trader.sys.service.safety_runtime import SafetyRuntime
from trader.sys.service.server import CoreServer, PeerIdentity, PeerSocket
from trader_domain import promotion_revocation as wire
from trader_domain.clock import ManualClock, SystemClock

if TYPE_CHECKING:
    from pathlib import Path


WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
DEVICE = "a" * 64


class _Peer:
    def __init__(self, identity: PeerIdentity) -> None:
        self.identity = identity

    def getsockopt(self, level: int, option: int, size: int) -> bytes:
        assert (level, option, size) == (socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
        return struct.pack("3i", self.identity.pid, self.identity.uid, self.identity.gid)


class _Reply:
    def __init__(self) -> None:
        self.frames: list[bytes] = []

    def write(self, frame: bytes) -> None:
        self.frames.append(frame)

    async def drain(self) -> None:
        return None


async def _retire_composition_tasks(
    release: asyncio.Event,
    server: CoreServer,
    fence: PromotionRevocationFence,
    *children: asyncio.Task[bool] | asyncio.Task[None] | None,
) -> None:
    release.set()
    owned = tuple(child for child in children if child is not None)
    for child in owned:
        if not child.done():
            child.cancel()
    try:
        await asyncio.gather(*owned, return_exceptions=True)
    finally:
        try:
            await server.close()
        finally:
            await fence.close()
    assert all(child.done() for child in owned)
    assert fence.physically_retired


@pytest.mark.parametrize("fail_setup", [False, True], ids=["native-drain", "setup-refusal-cleanup"])
def test_same_reducing_owner_dispatches_rotation_without_an_approval_owner(
    tmp_path: Path, fail_setup: bool
) -> None:
    async def case() -> None:
        clock = ManualClock(1_800_000_000_000_000_000)
        fence = PromotionRevocationFence(clock)
        server = CoreServer(FakePublicHub(), health, path=tmp_path / "core.sock", socket_gid=0)
        server.bind_promotion_revocations(fence)
        peer = PeerIdentity(123, 1002, 1002)
        writer = _Reply()
        entered, cancelled, release = asyncio.Event(), asyncio.Event(), asyncio.Event()

        async def effect() -> None:
            lease = fence.admit(DEVICE, custody_revision=1)
            entered.set()
            try:
                await asyncio.Event().wait()
            finally:
                cancelled.set()
                try:
                    await release.wait()
                finally:
                    lease.close()

        task: asyncio.Task[None] | None = None
        pending: asyncio.Task[bool] | None = None
        try:
            task = asyncio.create_task(effect())
            await asyncio.wait_for(entered.wait(), WAIT_S)
            request = wire.RotationFenceRequest(
                action="promo.revoke.rotate.fence",
                # The refusal case exercises the actual setup validator after actor admission.
                request_id="invalid-session" if fail_setup else "0123456789abcdef0123456789abcdef",
                device_digest=DEVICE,
                custody_revision=1,
                deadline_ns=clock.monotonic_ns() + WAIT_NS,
            )
            pending = asyncio.create_task(
                server._promotion_revocation_frame(
                    wire.frame(request),
                    peer,
                    cast("PeerSocket", _Peer(peer)),
                    cast("asyncio.StreamWriter", writer),
                )
            )
            await asyncio.wait_for(cancelled.wait(), WAIT_S)
            assert not pending.done()
            assert writer.frames == []
            release.set()
            assert await pending
            assert task.done()
            reply = wire.rotation_reply_frame(writer.frames[0])
            assert (
                reply.request_id,
                reply.device_digest,
                reply.custody_revision,
                reply.status,
            ) == (
                "0123456789abcdef0123456789abcdef",
                DEVICE,
                1,
                "DRAINED",
            )
            with pytest.raises(PromotionRevokedError):
                fence.admit(DEVICE, custody_revision=1)
            newer = fence.admit(DEVICE, custody_revision=2)
            newer.close()
            assert server._promotion_approval is None
        finally:
            await _retire_composition_tasks(release, server, fence, pending, task)

    if fail_setup:
        with pytest.raises(ValidationError, match="request_id"):
            asyncio.run(case())
    else:
        asyncio.run(case())


def test_unbound_or_wrong_peer_reducing_frame_never_acknowledges_a_drain(tmp_path: Path) -> None:
    async def case() -> None:
        clock = ManualClock(1_800_000_000_000_000_000)
        server = CoreServer(FakePublicHub(), health, path=tmp_path / "core.sock", socket_gid=0)
        request = wire.RevocationRequest(
            action="promo.revoke.fence",
            request_id="fedcba9876543210fedcba9876543210",
            device_digest=DEVICE,
            custody_revision=1,
            deadline_ns=clock.monotonic_ns() + WAIT_NS,
        )
        writer = _Reply()
        peer = PeerIdentity(123, 1003, 1003)
        assert await server._promotion_revocation_frame(
            wire.frame(request),
            peer,
            cast("PeerSocket", _Peer(peer)),
            cast("asyncio.StreamWriter", writer),
        )
        assert writer.frames == []
        peer = PeerIdentity(124, 1002, 1002)
        assert await server._promotion_revocation_frame(
            wire.frame(request),
            peer,
            cast("PeerSocket", _Peer(peer)),
            cast("asyncio.StreamWriter", writer),
        )
        assert wire.reply_frame(writer.frames[0]).status == "HOLD"
        await server.close()

    asyncio.run(case())


def _safety_is_closed(safety: SafetyRuntime) -> bool:
    return safety._closed


def test_actual_admin_lifetime_shares_publisher_and_drains_before_safety_disposal(  # noqa: PLR0915 -- One actual startup, shared publisher, held drain and Safety disposal schedule.
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = native_admin_settings(tmp_path)
    store = ExecutionStoreRuntime(SystemClock(), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    store.open_writer(
        core_database_settings(settings.bootstrap.data_path()), wait_for_dead_holder=True
    )
    directory = settings.bootstrap.data_path() / "emergency"
    directory.mkdir(mode=0o700)
    monkeypatch.setattr(composition, "EMERGENCY_DIRECTORY", directory)
    SafetyRuntime.provision_fresh(settings, store, directory).close()
    apis: list[AdminApi] = []
    original = AdminApi.__init__

    def observe(api: AdminApi, ports: AdminPorts) -> None:
        original(api, ports)
        apis.append(api)

    # Record actual constructed APIs without substituting native owners/effects.
    monkeypatch.setattr(AdminApi, "__init__", observe)
    bootstrap = ProductionExecutionBootstrap(settings, store)
    allocation = PromotionReadAllocation(
        max_definition_bytes=262144,
        max_audit_rows=4096,
        max_origin_records=64,
        max_origin_bytes=1048576,
    )
    factory = composition.AdminServerFactory(
        store,
        settings=settings,
        bootstrap=bootstrap,
        promotion=allocation,
    )

    async def case() -> None:  # noqa: PLR0915 -- Original lifetime through held native drain and final disposal.
        factory.bind_lifetime(asyncio.Event())
        server = factory(
            FakePublicHub(),
            health,
            path=tmp_path / "core.sock",
            socket_gid=os.getgid(),
            allowed_uids=frozenset({0, 1002, 1003}),
        )
        lifetime = factory._lifetime
        assert lifetime is not None
        entered, cancelled, release = asyncio.Event(), asyncio.Event(), asyncio.Event()
        task: asyncio.Task[None] | None = None
        close: asyncio.Task[None] | None = None
        try:
            await asyncio.wait_for(asyncio.shield(lifetime._startup), WAIT_S)
            service = lifetime.promotion
            assert service is not None
            assert service.runtime is not None
            assert service.runtime.owner is store.core_writer
            assert lifetime.current_api() is lifetime._api
            api = lifetime.current_api()
            assert api is not None
            assert api._ports.promotion is service.approvals
            assert server._promotion_approval is service.handler
            assert server._promotion_revocations is service.revocations
            safety = lifetime._safety_owner
            assert safety is not None
            assert not _safety_is_closed(safety)

            async def effect() -> None:
                lease = service.revocations.admit(DEVICE, custody_revision=1)
                entered.set()
                try:
                    await asyncio.Event().wait()
                finally:
                    cancelled.set()
                    await release.wait()
                    assert not _safety_is_closed(safety)
                    assert not store.core_writer.closed
                    lease.close()

            task = asyncio.create_task(effect())
            await asyncio.wait_for(entered.wait(), WAIT_S)
            close = asyncio.create_task(factory.reap())
            await asyncio.wait_for(cancelled.wait(), WAIT_S)
            assert lifetime.current_api() is None
            assert not close.done()
            assert not _safety_is_closed(safety)
            release.set()
            await asyncio.wait_for(close, WAIT_S)
            assert _safety_is_closed(safety)
            assert not store.core_writer.closed
        finally:
            release.set()
            if task is not None:
                await asyncio.gather(task, return_exceptions=True)
            await server.close()
            await factory.reap()
            await bootstrap.reap()

    try:
        asyncio.run(case())
        assert len(apis) == 2
        assert apis[0]._ports.promotion is apis[1]._ports.promotion
    finally:
        store.close()
