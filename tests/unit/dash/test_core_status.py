"""Original V1 status API/Store across native Unix IPC; ordinary role IDs are DATA.

The actual fixture financial publisher and AuthorityState grant no HUMAN consent.
This does not qualify production UID1001/1002, factory lifetime or GO LIVE.
"""

from __future__ import annotations

import asyncio
import os
import sys
from contextlib import asynccontextmanager
from dataclasses import dataclass, replace
from types import MappingProxyType
from typing import TYPE_CHECKING

import pytest

from tests.unit.dash.test_core_accounts import client_quiescent, reached
from tests.unit.dash.test_portal_status_http import query
from tests.unit.execution.test_reservations_handoff import handoff_rig
from tests.unit.service.test_admin_live_status import _authority, _changes
from tests.unit.service.test_server import FakePublicHub, health
from trader.admin.api import api as admin_api
from trader.sys.service import server
from trader.sys.service.admin_composition import compose_admin
from trader_dash import core
from trader_domain import admin_wire as sw
from trader_domain.canonical_json import canonical_bytes
from trader_domain.health_wire import MAX_FRAME_BYTES, WireError

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from tests.unit.execution.test_reservations_handoff import HandoffRig
    from trader.sys.control.authority import AuthorityState

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="original Linux Core Unix IPC")


class ObservedStatusApi(admin_api.AdminApi):
    """Observe/suspend AFTER the genuine API read, without substituting its result."""

    def __init__(self, ports: admin_api.AdminPorts) -> None:
        super().__init__(ports)
        self.calls: list[tuple[int, sw.AdminRequest]] = []
        self.block = False
        self.omit_last_field = False
        self.entered = asyncio.Event()
        self.release = asyncio.Event()

    async def handle(self, uid: int, request: sw.AdminRequest) -> sw.AdminReply:
        self.calls.append((uid, request))
        result = await super().handle(uid, request)
        if self.omit_last_field and isinstance(result, sw.ReadReply):
            # Negative external-frame DATA after the genuine read, never a positive producer.
            result = sw.ReadReply(
                v=1,
                request_id=result.request_id,
                verb=result.verb,
                as_of_utc_ns=result.as_of_utc_ns,
                rows=tuple(row[:-1] for row in result.rows),
            )
        self.entered.set()
        if self.block:
            await reached(self.release)
        return result


@dataclass
class StatusCase:
    service: server.CoreServer
    client: core.PortalCoreClient
    api: ObservedStatusApi
    authority: AuthorityState
    rig: HandoffRig


@asynccontextmanager
async def status_case(
    tmp_path: Path,
    patch: pytest.MonkeyPatch,
    rig: HandoffRig,
    *,
    transport: tuple[Path, core.PortalCoreClient] | None = None,
    absent: bool = False,
) -> AsyncIterator[StatusCase]:
    uid = os.geteuid()
    with patch.context() as roles:
        # Expected role tables only; native SO_PEERCRED/path/FD operations remain original.
        roles.setattr(core, "_CORE_UID", uid)
        roles.setattr(core, "_PORTAL_UID", uid)
        if uid == sw.TRADER_UID:
            roles.setattr(sw, "TRADER_UID", 1009)  # Ordinary tester represents portal, not trader.
        rules = dict(sw.VERB_RULES)
        for verb in (sw.AdminVerb.LIVE_STATUS, sw.AdminVerb.RISK_STATUS):
            rules[verb] = replace(rules[verb], peers=rules[verb].peers | {uid})
        scoped = MappingProxyType(rules)
        roles.setattr(sw, "VERB_RULES", scoped)
        roles.setattr(admin_api, "_RULES", scoped)
        authority = _authority(rig.runtime.core_writer)
        original = compose_admin(rig.runtime, authority=authority, publication=rig.durable)
        api = ObservedStatusApi(original._ports)
        path = tmp_path / "core.sock" if transport is None else transport[0]
        service = server.CoreServer(
            FakePublicHub(),
            health,
            path=path,
            socket_gid=os.getgid(),
            allowed_uids=frozenset({uid}),
            admin=None if absent else api,
        )
        await service.start()
        client = core.PortalCoreClient(path) if transport is None else transport[1]
        value = StatusCase(service, client, api, authority, rig)
        try:
            yield value
        finally:
            api.release.set()
            try:
                await client.close()
            finally:
                await service.close()


def test_original_core_reads_authority_and_durable_live_publication_without_effect(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with handoff_rig(tmp_path / "financial") as rig:

        async def case() -> None:
            async with status_case(tmp_path, monkeypatch, rig) as value:
                before = _changes(rig.runtime.core_writer)
                live = await value.client.read_status(query())
                assert isinstance(live, sw.ReadReply)
                assert live.rows == (
                    (
                        ("live_authorized", False),
                        ("stop_live_this_process", False),
                        ("emergency_this_process", False),
                    ),
                )
                risk_request = query("risk")
                risk = await value.client.read_status(risk_request)
                assert isinstance(risk, sw.ReadReply)
                assert risk.rows == (
                    (
                        ("book", "LIVE"),
                        ("scope", "AGGREGATE"),
                        ("venue_id", None),
                        ("durable", True),
                        ("status", "RESTORED"),
                        ("day_latched", False),
                        ("trip_count", 0),
                        ("last_observed_ns", rig.world.inputs.now_utc_ns),
                    ),
                )
                assert risk.as_of_utc_ns == rig.runtime.clock.now_utc_ns()
                assert value.api.calls == [(os.geteuid(), query()), (os.geteuid(), risk_request)]
                assert _changes(rig.runtime.core_writer) == before
                client_quiescent(value.client)

        asyncio.run(case())


def test_absent_original_admin_is_unavailable_not_empty_status(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with handoff_rig(tmp_path / "financial") as rig:

        async def case() -> None:
            async with status_case(tmp_path, monkeypatch, rig, absent=True) as value:
                request = query()
                reply = await value.client.read_status(request)
                assert reply == sw.RefusedReply(
                    v=1,
                    request_id=request.request_id,
                    verb="refused",
                    code=sw.RefusalCode.UNAVAILABLE,
                )
                assert value.api.calls == []
                client_quiescent(value.client)

        asyncio.run(case())


@pytest.mark.parametrize("action", ["cancel", "close"])
def test_inflight_original_read_cancellation_or_client_close_finishes_cleanup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, action: str
) -> None:
    with handoff_rig(tmp_path / "financial") as rig:

        async def case() -> None:
            async with status_case(tmp_path, monkeypatch, rig) as value:
                value.api.block = True
                pending = asyncio.create_task(value.client.read_status(query("risk")))
                await reached(value.api.entered)
                if action == "cancel":
                    pending.cancel()
                else:
                    await value.client.close()
                try:
                    with pytest.raises(asyncio.CancelledError):
                        await pending
                    client_quiescent(value.client)
                finally:
                    value.api.release.set()

        asyncio.run(case())


def test_closed_status_client_refuses_before_opening_endpoint(tmp_path: Path) -> None:
    async def case() -> None:
        client = core.PortalCoreClient(tmp_path / "core.sock")
        await client.close()
        try:
            with pytest.raises(core.PortalCoreRefusedError):
                await client.read_status(query())
        finally:
            await client.close()

    asyncio.run(case())


@pytest.mark.parametrize("fault", ["trailing", "truncated", "oversized", "wrong-family"])
def test_original_status_decoder_refuses_foreign_or_malformed_frames(fault: str) -> None:
    request = query()
    body = canonical_bytes(
        {"v": 1, "request_id": request.request_id, "verb": "refused", "code": "UNAVAILABLE"}
    )
    frame = len(body).to_bytes(4, "big") + body
    if fault == "trailing":
        frame += b"x"
    elif fault == "truncated":
        frame = frame[:-1]
    elif fault == "oversized":
        frame = (MAX_FRAME_BYTES + 1).to_bytes(4, "big") + b"x"
    else:
        body = canonical_bytes(
            {"v": 2, "request_id": request.request_id, "verb": "refused", "code": "UNAVAILABLE"}
        )
        frame = len(body).to_bytes(4, "big") + body
    with pytest.raises(WireError):
        core._read_response(request, frame)
