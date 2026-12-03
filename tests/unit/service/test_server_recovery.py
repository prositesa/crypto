"""Original Core/Unix/client recovery reads; ordinary expected role IDs are test DATA."""

from __future__ import annotations

import asyncio
import os
import sys
from contextlib import asynccontextmanager
from dataclasses import dataclass, field, replace
from types import MappingProxyType
from typing import TYPE_CHECKING, Literal

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.dash.test_core_accounts import client_quiescent, reached
from tests.unit.domain.test_portal_recovery_wire import _request
from tests.unit.service.test_server import FakePublicHub, health
from tests.unit.service.test_server_accounts import AdminSpy, exchange
from tests.unit.store.conftest import clock as clock  # noqa: PLC0414 -- Native fixture registration.
from tests.unit.store.conftest import data_dir as data_dir  # noqa: PLC0414 -- Native fixture registration.
from tests.unit.store.e4_support import owner as owner  # noqa: PLC0414 -- Original Writer fixture.
from tests.unit.store.test_portal_recovery import _census, _publish
from trader.admin.api import portal_recovery as recovery_api
from trader.store.repos.portal_recovery import PortalRecoveryRepository
from trader.sys.service import server
from trader_dash import core
from trader_domain import admin_wire
from trader_domain import health_wire as hw
from trader_domain import portal_recovery_wire as prw
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import NS_PER_MS, ManualClock

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from trader.store.writer_thread import WriterThread

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="original Linux Unix IPC")
_WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
_WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


class ObservedApi(recovery_api.PortalRecoveryReadApi):
    def __init__(self, owner: WriterThread) -> None:
        super().__init__(PortalRecoveryRepository(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS))
        self.calls: list[tuple[int, prw.RecoveryReadRequestV2, int]] = []
        self.mode: Literal["source", "late", "hold"] = "source"
        self.entered, self.release = asyncio.Event(), asyncio.Event()

    async def handle(
        self, uid: int, request: prw.RecoveryReadRequestV2, *, deadline_ns: int
    ) -> prw.RecoveryReadResponseV2:
        self.calls.append((uid, request, deadline_ns))
        self.entered.set()
        if self.mode == "hold":
            await reached(self.release)
        result = await super().handle(uid, request, deadline_ns=deadline_ns)
        if self.mode == "late":
            assert isinstance(result, prw.RecoveryReadReplyV2)
            original_clock = self.repository.owner.clock
            assert isinstance(original_clock, ManualClock)
            original_clock.advance_ns(deadline_ns - original_clock.monotonic_ns())
        return result


@dataclass
class RecoveryCase:
    service: server.CoreServer
    client: core.PortalCoreClient
    dispatcher: recovery_api.PortalRecoveryDispatcher
    api: ObservedApi
    admin: AdminSpy
    hub: FakePublicHub
    clients: list[asyncio.Task[prw.RecoveryReadResponseV2]] = field(default_factory=list)

    async def quiesce(self) -> None:
        if self.service._tasks:
            async with asyncio.timeout(_WAIT_S):
                await asyncio.gather(*tuple(self.service._tasks))
        assert self.service.active_clients == 0
        assert not self.service._writers


@asynccontextmanager
async def recovery_case(
    tmp_path: Path,
    patch: pytest.MonkeyPatch,
    owner: WriterThread,
    *,
    composition: Literal["init", "bind", "absent"] = "init",
    denied: bool = False,
) -> AsyncIterator[RecoveryCase]:
    uid = os.geteuid()
    other = next(value for value in (0, 1002) if value != uid)
    with patch.context() as roles:
        # Expected role constants are DATA. Endpoint, SO_PEERCRED and EOF run unchanged.
        roles.setattr(core, "_CORE_UID", uid)
        roles.setattr(core, "_PORTAL_UID", uid)
        roles.setattr(server, "CORE_PEER_UIDS", server.CORE_PEER_UIDS | {uid, other})
        roles.setattr(admin_wire, "PORTAL_PEERS", admin_wire.PORTAL_PEERS | {uid, other})
        specs = dict(admin_wire.PORTAL_VERB_SPECS)
        key = admin_wire.PortalVerb.RECOVERY_OBSERVATIONS
        specs[key] = replace(specs[key], peers=frozenset({other if denied else uid}))
        original_policy = MappingProxyType(specs)
        roles.setattr(admin_wire, "PORTAL_VERB_SPECS", original_policy)
        roles.setattr(recovery_api, "PORTAL_VERB_SPECS", original_policy)
        api = ObservedApi(owner)
        dispatcher = recovery_api.PortalRecoveryDispatcher(api, request_wait_ns=_WAIT_NS)
        admin, hub = AdminSpy(), FakePublicHub()
        service = server.CoreServer(
            hub,
            health,
            path=tmp_path / "core.sock",
            socket_gid=os.getgid(),
            allowed_uids=frozenset({uid}),
            admin=admin,
            portal_recovery=dispatcher if composition == "init" else None,
        )
        if composition == "bind":
            service.bind_portal_recovery(dispatcher)
        await service.start()
        value = RecoveryCase(
            service, core.PortalCoreClient(service.path), dispatcher, api, admin, hub
        )
        try:
            yield value
        finally:
            try:
                api.release.set()
                await value.client.close()
            finally:
                dispatcher.close()
                await service.close()
                if value.clients:
                    async with asyncio.timeout(_WAIT_S):
                        await asyncio.gather(*value.clients, return_exceptions=True)


@pytest.mark.asyncio
@pytest.mark.parametrize("composition", ["init", "bind"])
@pytest.mark.parametrize("populated", [False, True])
async def test_original_core_reads_exact_source_and_known_empty_without_side_effects(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    owner: WriterThread,
    composition: Literal["init", "bind"],
    populated: bool,
) -> None:
    published = _publish(owner) if populated else None
    before = _census(owner)
    async with recovery_case(tmp_path, monkeypatch, owner, composition=composition) as value:
        request = _request()
        deadline = owner.clock.monotonic_ns() + _WAIT_NS
        response = await value.client.read_recovery(request)
        assert isinstance(response, prw.RecoveryReadReplyV2)
        assert response.query == request.query
        assert len(response.rows) == int(populated)
        if published is not None:
            assert response.rows[0].event_id == published[1][0]
            assert response.rows[0].audit_sequence == published[0]
            assert response.rows[0].observation.power is None
        assert value.api.calls == [(os.geteuid(), request, deadline)]
        assert value.admin.calls == []
        assert value.hub.health_reads == 0
        assert _census(owner) == before
        await value.quiesce()
        client_quiescent(value.client)


@pytest.mark.asyncio
@pytest.mark.parametrize("denial", ["peer", "absent"])
async def test_uncomposed_and_unadmitted_reads_do_not_reach_source_or_admin(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, owner: WriterThread, denial: str
) -> None:
    async with recovery_case(
        tmp_path,
        monkeypatch,
        owner,
        composition="absent" if denial == "absent" else "init",
        denied=denial == "peer",
    ) as value:
        result = await value.client.read_recovery(_request())
        assert isinstance(result, prw.RecoveryReadRefusedV2)
        assert result.detail == ("PEER_REFUSED" if denial == "peer" else "SOURCE_UNAVAILABLE")
        assert not value.api.calls
        assert not value.admin.calls
        await value.quiesce()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "change",
    [{"v": 1}, {"v": True}, {"book": "LIVE"}, {"verb": "recovery.resume"}, {"actor": "HUMAN"}],
)
async def test_known_recovery_family_never_falls_back_to_another_decoder(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    owner: WriterThread,
    change: dict[str, object],
) -> None:
    async with recovery_case(tmp_path, monkeypatch, owner) as value:
        body = canonical_bytes({**_request().model_dump(mode="python"), **change})
        frame = len(body).to_bytes(hw.FRAME_HEADER_BYTES, "big") + body
        response = hw.decode_reply(await exchange(value.service.path, frame))
        assert isinstance(response, hw.ErrorReply)
        assert response.code == "BAD_REQUEST"
        assert not value.api.calls
        assert not value.admin.calls
        await value.quiesce()


@pytest.mark.asyncio
async def test_completed_original_projection_cannot_extend_its_native_deadline(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, owner: WriterThread
) -> None:
    _publish(owner)
    async with recovery_case(tmp_path, monkeypatch, owner) as value:
        value.api.mode = "late"
        before = owner.clock.monotonic_ns()
        response = await value.client.read_recovery(_request())
        assert isinstance(response, prw.RecoveryReadRefusedV2)
        assert response.detail == "SOURCE_UNAVAILABLE"
        assert owner.clock.monotonic_ns() == before + _WAIT_NS
        await value.quiesce()


@pytest.mark.asyncio
async def test_client_cancellation_closes_original_exchange_and_owner_is_settled(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, owner: WriterThread
) -> None:
    _publish(owner)
    async with recovery_case(tmp_path, monkeypatch, owner) as value:
        value.api.mode = "hold"
        request = asyncio.create_task(value.client.read_recovery(_request()))
        value.clients.append(request)
        await reached(value.api.entered)
        request.cancel()
        with pytest.raises(asyncio.CancelledError):
            await request
        client_quiescent(value.client)
        value.api.release.set()
        await value.quiesce()
        assert not owner.closed
