"""Original CoreServer/Unix/client PAPER binding, with configuration protocol DATA.

No peer/authentication function is replaced. Expected role constants name the
ordinary tester only. Empty scope metadata and refusals contain no financial
facts and qualify no Store producer, production UID, TLS or deployment.
"""

from __future__ import annotations

import asyncio
import os
import sys
from contextlib import asynccontextmanager
from dataclasses import dataclass, replace
from types import MappingProxyType
from typing import TYPE_CHECKING, Literal

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.dash.test_core_paper_accounts import (
    client_quiescent,
    page_request,
    reached,
    scopes_request,
    unavailable,
)
from tests.unit.service.test_server import FakePublicHub, health
from tests.unit.service.test_server_accounts import AdminSpy, exchange
from trader.sys.service import server
from trader_dash import core
from trader_domain import admin_wire
from trader_domain import health_wire as hw
from trader_domain import portal_account_wire as paw
from trader_domain import portal_paper_wire as papw
from trader_domain.canonical_json import canonical_bytes

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="original CoreServer Linux Unix")
_WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


class ScopeMetadataHandler:
    def __init__(self) -> None:
        self.calls: list[tuple[int, papw.PaperAccountRequestV2]] = []
        self.entered, self.release, self.cancelled = (
            asyncio.Event(),
            asyncio.Event(),
            asyncio.Event(),
        )
        self.mode: Literal["source", "foreign", "hold", "late"] = "source"

    async def handle_paper_v2(
        self, uid: int, request: papw.PaperAccountRequestV2
    ) -> papw.PaperAccountResponseV2:
        self.calls.append((uid, request))
        self.entered.set()
        if self.mode in {"hold", "late"}:
            try:
                await reached(self.release)
            except asyncio.CancelledError:
                if self.mode != "late":
                    raise
                self.cancelled.set()
                await reached(self.release)
        if self.mode == "foreign":
            return unavailable(scopes_request("other-paper-exchange"))
        if isinstance(request.query, papw.PaperScopesQueryV2):
            body = canonical_bytes(
                {"schema": "paper.account.scopes.v1", "book": "PAPER", "scopes": []}
            )
            return papw.make_paper_account_reply(request, body, cut_sha256=None)
        return unavailable(request)


@dataclass
class PaperCase:
    service: server.CoreServer
    client: core.PortalCoreClient
    handler: ScopeMetadataHandler
    admin: AdminSpy
    hub: FakePublicHub

    async def quiesce(self) -> None:
        if self.service._tasks:
            async with asyncio.timeout(_WAIT_S):
                await asyncio.gather(*tuple(self.service._tasks))
        assert self.service.active_clients == 0
        assert not self.service._writers


@asynccontextmanager
async def paper_case(
    tmp_path: Path,
    patch: pytest.MonkeyPatch,
    *,
    composition: Literal["init", "bind", "absent"] = "init",
    denial: Literal["none", "paper_peer", "public_peer"] = "none",
) -> AsyncIterator[PaperCase]:
    uid = os.geteuid()
    other = next(candidate for candidate in (0, 1002) if candidate != uid)
    with patch.context() as roles:
        # Expected-role aliases are DATA. SO_PEERCRED/_peer/peer_identity remain original.
        roles.setattr(core, "_CORE_UID", uid)
        roles.setattr(core, "_PORTAL_UID", uid)
        roles.setattr(server, "CORE_PEER_UIDS", server.CORE_PEER_UIDS | {uid, other})
        rules = dict(admin_wire.VERB_RULES)
        original = rules[admin_wire.AdminVerb.ACCOUNT_SNAPSHOT]
        rules[admin_wire.AdminVerb.ACCOUNT_SNAPSHOT] = replace(
            original, peers=frozenset({other if denial == "paper_peer" else uid})
        )
        roles.setattr(admin_wire, "VERB_RULES", MappingProxyType(rules))
        handler, admin, hub = ScopeMetadataHandler(), AdminSpy(), FakePublicHub()
        service = server.CoreServer(
            hub,
            health,
            path=tmp_path / "core.sock",
            socket_gid=os.getgid(),
            allowed_uids=frozenset({other if denial == "public_peer" else uid}),
            admin=admin,
            portal_paper=handler if composition == "init" else None,
        )
        client: core.PortalCoreClient | None = None
        try:
            if composition == "bind":
                service.bind_portal_paper(handler)
                with pytest.raises(ValueError, match="before start"):
                    service.bind_portal_paper(ScopeMetadataHandler())
            await service.start()
            client = core.PortalCoreClient(service.path)
            yield PaperCase(service, client, handler, admin, hub)
        finally:
            primary = sys.exception()
            failures: list[BaseException] = []
            handler.release.set()
            if client is not None:
                try:
                    await client.close()
                except BaseException as error:  # noqa: BLE001 -- Retire original client and server independently.
                    failures.append(error)
            try:
                await service.close()
            except BaseException as error:  # noqa: BLE001 -- Never hide original server cleanup failure.
                failures.append(error)
            if failures:
                secondary = BaseExceptionGroup("PAPER CoreServer test cleanup", failures)
                if primary is not None:
                    raise primary from secondary
                raise secondary


def test_paper_reuses_original_snapshot_read_rule_without_new_permission() -> None:
    rule = admin_wire.rule_of(admin_wire.AdminVerb.ACCOUNT_SNAPSHOT.value)
    assert rule is not None
    assert rule.kind is admin_wire.VerbKind.READ
    assert rule.peers == frozenset({0, 1002})
    assert rule.confirmation is admin_wire.Confirmation.NONE


@pytest.mark.asyncio
@pytest.mark.parametrize("composition", ["init", "bind"])
async def test_original_core_server_routes_only_paper_v2_and_preserves_legacy_reads(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    composition: Literal["init", "bind"],
) -> None:
    async with paper_case(tmp_path, monkeypatch, composition=composition) as value:
        request = scopes_request()
        reply = await value.client.read_paper(request)
        assert isinstance(reply, papw.PaperAccountReplyV2)
        assert papw.paper_reply_body(reply) == canonical_bytes(
            {"schema": "paper.account.scopes.v1", "book": "PAPER", "scopes": []}
        )
        assert value.handler.calls == [(os.geteuid(), request)]
        assert value.admin.calls == []
        assert value.hub.health_reads == 0
        client_quiescent(value.client)
        old_v1 = admin_wire.AccountSnapshotRequest(
            v=1, request_id="existing-v1-account", verb="account.snapshot"
        )
        legacy = await exchange(value.service.path, admin_wire.encode_request(old_v1))
        old_response = admin_wire.decode_reply(legacy)
        assert isinstance(old_response, admin_wire.RefusedReply)
        assert old_response.request_id == old_v1.request_id
        assert value.admin.calls == [old_v1]
        old_v2 = paw.AccountReadRequestV2(
            v=2,
            request_id="existing-live-v2",
            verb="account.balances",
            book="LIVE",
            venue_id=None,
            from_ms=None,
            to_ms=None,
            limit=1,
            cursor=None,
        )
        response = paw.decode_account_reply(
            await exchange(value.service.path, paw.encode_account_request(old_v2))
        )
        assert isinstance(response, paw.AccountReadRefusedV2)
        assert response.request_id == old_v2.request_id
        assert value.handler.calls == [(os.geteuid(), request)]
        assert value.admin.calls == [old_v1]
        await value.quiesce()


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["scopes", "page"])
async def test_absent_handler_is_typed_unavailable_without_empty_financial_data(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    kind: str,
) -> None:
    async with paper_case(tmp_path, monkeypatch, composition="absent") as value:
        request = scopes_request() if kind == "scopes" else page_request()
        reply = await value.client.read_paper(request)
        assert reply == unavailable(request)
        assert isinstance(reply, papw.PaperAccountRefusedV2)
        assert reply.code == "SOURCE_UNAVAILABLE"
        assert b"body_base64url" not in papw.encode_paper_account_reply(reply)
        assert not value.handler.calls
        assert not value.admin.calls
        assert value.hub.health_reads == 0
        await value.quiesce()


@pytest.mark.asyncio
@pytest.mark.parametrize("denial", ["paper_peer", "public_peer"])
async def test_real_kernel_peer_denial_cannot_reach_paper_handler_or_admin(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    denial: Literal["paper_peer", "public_peer"],
) -> None:
    async with paper_case(tmp_path, monkeypatch, denial=denial) as value:
        if denial == "paper_peer":
            reply = await value.client.read_paper(scopes_request())
            assert isinstance(reply, papw.PaperAccountRefusedV2)
            assert reply.code == "PEER_REFUSED"
        else:
            with pytest.raises(core.PortalCoreRefusedError):
                await value.client.read_paper(scopes_request())
        assert not value.handler.calls
        assert not value.admin.calls
        assert value.hub.health_reads == 0
        client_quiescent(value.client)
        await value.quiesce()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "change",
    [
        {"v": True},
        {"v": 3},
        {"book": "LIVE"},
        {"book": None},
        {"actor": "HUMAN"},
        {"query": {"kind": "WRITE"}},
    ],
)
async def test_known_paper_snapshot_malformed_family_cannot_fall_through_to_admin(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    change: dict[str, object],
) -> None:
    request = scopes_request()
    document = {**request.model_dump(mode="json"), **change}
    body = canonical_bytes(document)
    frame = len(body).to_bytes(hw.FRAME_HEADER_BYTES, "big") + body
    async with paper_case(tmp_path, monkeypatch) as value:
        response = hw.decode_reply(await exchange(value.service.path, frame))
        assert isinstance(response, hw.ErrorReply)
        assert response.code == "BAD_REQUEST"
        assert not value.handler.calls
        assert not value.admin.calls
        assert value.hub.health_reads == 0
        await value.quiesce()


@pytest.mark.asyncio
async def test_foreign_handler_reply_is_not_published_as_a_paper_response(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async with paper_case(tmp_path, monkeypatch) as value:
        value.handler.mode = "foreign"
        with pytest.raises(core.PortalCoreRefusedError):
            await value.client.read_paper(scopes_request())
        assert len(value.handler.calls) == 1
        assert not value.admin.calls
        client_quiescent(value.client)
        await value.quiesce()


@pytest.mark.asyncio
async def test_started_and_closed_owner_cannot_be_rebound(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async with paper_case(tmp_path, monkeypatch) as value:
        with pytest.raises(ValueError, match="before start"):
            value.service.bind_portal_paper(ScopeMetadataHandler())
        await value.service.close()
        with pytest.raises(ValueError, match="before start"):
            value.service.bind_portal_paper(ScopeMetadataHandler())
        assert not value.handler.calls


@pytest.mark.asyncio
async def test_closing_core_drops_handler_result_that_finishes_after_owned_retirement_begins(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async with paper_case(tmp_path, monkeypatch) as value:
        value.handler.mode = "late"
        pending = asyncio.create_task(value.client.read_paper(scopes_request()))
        closer: asyncio.Task[None] | None = None
        pending_observed = False
        try:
            await reached(value.handler.entered)
            closer = asyncio.create_task(value.service.close())
            await reached(value.handler.cancelled)
            assert not closer.done()
            value.handler.release.set()
            with pytest.raises(core.PortalCoreRefusedError):
                await pending
            pending_observed = True
            async with asyncio.timeout(_WAIT_S):
                await closer
            assert len(value.handler.calls) == 1
            assert not value.admin.calls
            client_quiescent(value.client)
            assert value.service.active_clients == 0
            assert not value.service._writers
        finally:
            primary = sys.exception()
            failures: list[BaseException] = []
            value.handler.release.set()
            if not pending_observed:
                pending.cancel()
                try:
                    await pending
                except asyncio.CancelledError:
                    pass
                except BaseException as secondary:  # noqa: BLE001 -- Preserve the original unobserved operation error.
                    if secondary is not primary:
                        failures.append(secondary)
            if closer is not None:
                try:
                    async with asyncio.timeout(_WAIT_S):
                        await closer
                except BaseException as secondary:  # noqa: BLE001 -- Complete original retained shutdown before propagating errors.
                    if secondary is not primary:
                        failures.append(secondary)
            if failures:
                cleanup_error = BaseExceptionGroup("PAPER closing control cleanup", failures)
                if primary is not None:
                    raise primary from cleanup_error
                raise cleanup_error
