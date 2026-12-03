"""Original CoreServer/client/Store chain on Unix IPC; expected role IDs are test DATA.

No native identity/authentication function is replaced. Role constants name the ordinary tester
only; production roles, factory adoption and paired HTTP acceptance remain unqualified here.
Actual native financial observations are written and audited by the original Portfolio owner.
"""

from __future__ import annotations

import asyncio
import os
from contextlib import asynccontextmanager
from dataclasses import dataclass, replace
from types import MappingProxyType
from typing import TYPE_CHECKING, Literal

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.dash.test_core_accounts import client_quiescent, reached
from tests.unit.service.test_server import FakePublicHub, health
from tests.unit.store.conftest import clock as clock  # noqa: PLC0414 -- Pytest registration.
from tests.unit.store.conftest import data_dir as data_dir  # noqa: PLC0414 -- Pytest registration.
from tests.unit.store.e4_support import owner as owner  # noqa: PLC0414 -- Pytest registration.
from tests.unit.store.test_portal_account_reads import balance, income, query
from trader.admin.api import portal_accounts as account_api
from trader.store.repos.portal_accounts import PortalAccountRepository
from trader.sys.service import server
from trader_dash import core
from trader_domain import admin_wire
from trader_domain import health_wire as hw
from trader_domain import portal_account_wire as paw
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.contract_family import ContractVenue

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from trader.store.writer_thread import WriterThread

_WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
_WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS


class ObservedApi(account_api.PortalAccountReadApi):
    def __init__(self, owner: WriterThread) -> None:
        super().__init__(PortalAccountRepository(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS))
        self.calls: list[tuple[int, paw.AccountReadRequestV2, int]] = []
        self.entered, self.release, self.finished = (
            asyncio.Event(),
            asyncio.Event(),
            asyncio.Event(),
        )
        self.cancelled = asyncio.Event()
        self.mode: Literal["source", "hold", "late"] = "source"

    async def handle(
        self, uid: int, request: paw.AccountReadRequestV2, *, deadline_ns: int
    ) -> paw.AccountReadResponseV2:
        self.calls.append((uid, request, deadline_ns))
        self.entered.set()
        try:
            if self.mode != "source":
                try:
                    await reached(self.release)
                except asyncio.CancelledError:
                    if self.mode != "late":
                        raise
                    # Unit scheduling DATA: a late read still uses the actual original API.
                    self.cancelled.set()
                    await reached(self.release)
            return await super().handle(uid, request, deadline_ns=deadline_ns)
        finally:
            self.finished.set()


class AdminSpy:
    def __init__(self) -> None:
        self.calls: list[admin_wire.AdminRequest] = []

    async def handle(self, _uid: int, request: admin_wire.AdminRequest) -> admin_wire.AdminReply:
        self.calls.append(request)
        return admin_wire.RefusedReply(
            v=1,
            request_id=request.request_id,
            verb="refused",
            code=admin_wire.RefusalCode.UNAVAILABLE,
        )


class LateProjectionApi(ObservedApi):
    """Move the actual controlled Clock only after genuine API projection/encoding completed."""

    def __init__(self, owner: WriterThread) -> None:
        super().__init__(owner)
        self.projected: paw.AccountReadReplyV2 | None = None

    async def handle(
        self, uid: int, request: paw.AccountReadRequestV2, *, deadline_ns: int
    ) -> paw.AccountReadResponseV2:
        reply = await super().handle(uid, request, deadline_ns=deadline_ns)
        assert isinstance(reply, paw.AccountReadReplyV2)
        self.projected = reply
        source_clock = self.repository.owner.clock
        assert isinstance(source_clock, ManualClock)
        remaining = deadline_ns - source_clock.monotonic_ns()
        assert remaining > 0
        source_clock.advance_ns(remaining)
        return reply


class ForeignReply:
    def __init__(self, original: server.PortalAccountDispatcher) -> None:
        self.original = original

    async def handle_account_v2(
        self, uid: int, request: paw.AccountReadRequestV2
    ) -> paw.AccountReadResponseV2:
        reply = await self.original.handle_account_v2(uid, request)
        assert isinstance(reply, paw.AccountReadReplyV2)
        foreign = query(request_id="foreign-native-query")
        return paw.AccountReadReplyV2.model_validate(
            {**reply.model_dump(), "request_id": foreign.request_id, "query": foreign}
        )


@dataclass
class AccountCase:
    service: server.CoreServer
    client: core.PortalCoreClient
    dispatcher: server.PortalAccountDispatcher
    api: ObservedApi
    admin: AdminSpy
    hub: FakePublicHub

    async def quiesce(self) -> None:
        if self.service._tasks:
            async with asyncio.timeout(_WAIT_S):
                await asyncio.gather(*tuple(self.service._tasks))
        assert self.service.active_clients == 0
        assert not self.service._writers


@asynccontextmanager
async def account_case(
    tmp_path: Path,
    patch: pytest.MonkeyPatch,
    owner: WriterThread,
    *,
    composition: Literal["init", "bind", "absent", "foreign"] = "init",
    account_peer: Literal["admitted", "unadmitted"] = "admitted",
    public_peer: Literal["admitted", "unadmitted"] = "admitted",
    api_factory: type[ObservedApi] = ObservedApi,
) -> AsyncIterator[AccountCase]:
    uid = os.geteuid()
    other = next(candidate for candidate in (0, 1002) if candidate != uid)
    expected_account = uid if account_peer == "admitted" else other
    expected_public = uid if public_peer == "admitted" else other
    with patch.context() as roles:
        roles.setattr(core, "_CORE_UID", uid)
        roles.setattr(core, "_PORTAL_UID", uid)
        roles.setattr(server, "CORE_PEER_UIDS", server.CORE_PEER_UIDS | {uid, other})
        # The closed native spec and API share the SAME role expectation test DATA. No
        # peer_identity/_peer/authorization callable or permission boolean is replaced.
        roles.setattr(admin_wire, "PORTAL_PEERS", admin_wire.PORTAL_PEERS | {uid, other})
        specs = dict(admin_wire.PORTAL_VERB_SPECS)
        specs[admin_wire.PortalVerb.ACCOUNT_INCOME] = replace(
            specs[admin_wire.PortalVerb.ACCOUNT_INCOME], peers=frozenset({expected_account})
        )
        scoped = MappingProxyType(specs)
        roles.setattr(admin_wire, "PORTAL_VERB_SPECS", scoped)
        roles.setattr(account_api, "PORTAL_VERB_SPECS", scoped)
        api = api_factory(owner)
        dispatcher = server.PortalAccountDispatcher(api, request_wait_ns=_WAIT_NS)
        selected: server.PortalAccountHandler | None = dispatcher
        if composition in {"bind", "absent"}:
            selected = None
        elif composition == "foreign":
            selected = ForeignReply(dispatcher)
        admin, hub = AdminSpy(), FakePublicHub()
        service = server.CoreServer(
            hub,
            health,
            path=tmp_path / "core.sock",
            socket_gid=os.getgid(),
            allowed_uids=frozenset({expected_public}),
            admin=admin,
            portal_accounts=selected,
        )
        if composition == "bind":
            service.bind_portal_accounts(dispatcher)
        await service.start()
        client = core.PortalCoreClient(service.path)
        try:
            yield AccountCase(service, client, dispatcher, api, admin, hub)
        finally:
            try:
                await client.close()
            finally:
                dispatcher.close()
                await service.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("composition", ["init", "bind"])
async def test_actual_account_source_reaches_original_server_and_client(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    owner: WriterThread,
    composition: Literal["init", "bind"],
) -> None:
    balance(owner, "-12.125", asset="USD", segment=ContractVenue.KRAKEN_PF)
    async with account_case(tmp_path, monkeypatch, owner, composition=composition) as value:
        request = query()
        original_deadline = owner.clock.monotonic_ns() + _WAIT_NS
        reply = await value.client.read_account(request)
        assert isinstance(reply, paw.AccountReadReplyV2)
        assert reply.query == request
        assert isinstance(reply.rows[0], paw.AccountBalanceV2)
        assert reply.rows[0].wallet_balance == "-12.125"
        assert reply.rows[0].margin_asset == "USD"
        assert reply.rows[0].exchange_time_ms is None
        assert reply.rows[0].available_balance is None
        assert value.api.calls == [(os.geteuid(), request, original_deadline)]
        assert value.admin.calls == []
        assert value.hub.health_reads == 0
        client_quiescent(value.client)
        await value.quiesce()


@pytest.mark.asyncio
async def test_actual_server_keeps_original_income_audit_cut_between_pages(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, owner: WriterThread
) -> None:
    income(owner, 1, 100)
    income(owner, 2, 101)
    async with account_case(tmp_path, monkeypatch, owner) as value:
        first = await value.client.read_account(
            query("account.income", start=100, end=200, limit=1)
        )
        assert isinstance(first, paw.AccountReadReplyV2)
        assert first.next_cursor is not None
        income(owner, 3, 102)
        second = await value.client.read_account(
            query("account.income", start=100, end=200, limit=1, cursor=first.next_cursor)
        )
        assert isinstance(second, paw.AccountReadReplyV2)
        assert second.cut == first.cut
        assert isinstance(second.rows[0], paw.AccountIncomeV2)
        assert second.rows[0].transaction_id == "income-1"
        assert second.rows[0].amount == "-0.000000000000000001"
        assert second.next_cursor is None
        await value.quiesce()


@pytest.mark.asyncio
async def test_genuine_api_reply_finishing_at_original_deadline_is_not_published(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, owner: WriterThread
) -> None:
    balance(owner, "5")
    admitted = owner.clock.monotonic_ns()
    async with account_case(tmp_path, monkeypatch, owner, api_factory=LateProjectionApi) as value:
        request = query()
        result = await value.client.read_account(request)
        assert isinstance(value.api, LateProjectionApi)
        genuine = value.api.projected
        assert isinstance(genuine, paw.AccountReadReplyV2)
        assert isinstance(genuine.rows[0], paw.AccountBalanceV2)
        assert genuine.rows[0].wallet_balance == "5"
        assert owner.clock.monotonic_ns() == admitted + _WAIT_NS
        assert value.api.calls == [(os.geteuid(), request, admitted + _WAIT_NS)]
        assert isinstance(result, paw.AccountReadRefusedV2)
        assert result.code is admin_wire.PortalRefusalCode.UNAVAILABLE
        assert result.detail == "SOURCE_UNAVAILABLE"
        client_quiescent(value.client)
        await value.quiesce()


@pytest.mark.asyncio
@pytest.mark.parametrize("denial", ["absent", "account_peer", "public_peer", "foreign"])
async def test_original_server_refuses_uncomposed_or_cross_scoped_account_reads(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, owner: WriterThread, denial: str
) -> None:
    balance(owner, "5")
    composition: Literal["init", "absent", "foreign"] = (
        "absent" if denial == "absent" else "foreign" if denial == "foreign" else "init"
    )
    async with account_case(
        tmp_path,
        monkeypatch,
        owner,
        composition=composition,
        account_peer="unadmitted" if denial == "account_peer" else "admitted",
        public_peer="unadmitted" if denial == "public_peer" else "admitted",
    ) as value:
        if denial in {"public_peer", "foreign"}:
            with pytest.raises(core.PortalCoreRefusedError):
                await value.client.read_account(query())
        else:
            reply = await value.client.read_account(query())
            assert isinstance(reply, paw.AccountReadRefusedV2)
            assert reply.code is (
                admin_wire.PortalRefusalCode.PEER_REFUSED
                if denial == "account_peer"
                else admin_wire.PortalRefusalCode.UNAVAILABLE
            )
        assert len(value.api.calls) == (1 if denial == "foreign" else 0)
        assert value.admin.calls == []
        assert value.hub.health_reads == 0
        client_quiescent(value.client)
        await value.quiesce()


async def exchange(path: Path, frame: bytes) -> bytes:
    reader, writer = await asyncio.open_unix_connection(path)
    try:
        async with asyncio.timeout(_WAIT_S):
            writer.write(frame)
            await writer.drain()
            header = await reader.readexactly(hw.FRAME_HEADER_BYTES)
            body = await reader.readexactly(hw.frame_length(header))
            assert await reader.read(1) == b""
            return header + body
    finally:
        writer.close()
        async with asyncio.timeout(_WAIT_S):
            await writer.wait_closed()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "change",
    [
        {"v": 1},
        {"v": True},
        {"limit": 65},
        {"book": "PAPER"},
        {"actor": "HUMAN"},
        {"verb": "account.unknown"},
    ],
)
async def test_malformed_account_family_is_closed_before_original_admin_fallback(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    owner: WriterThread,
    change: dict[str, object],
) -> None:
    async with account_case(tmp_path, monkeypatch, owner) as value:
        body = canonical_bytes({**query().model_dump(mode="json"), **change})
        frame = len(body).to_bytes(hw.FRAME_HEADER_BYTES, "big") + body
        reply = hw.decode_reply(await exchange(value.service.path, frame))
        assert isinstance(reply, hw.ErrorReply)
        assert reply.code == "BAD_REQUEST"
        assert value.api.calls == []
        assert value.admin.calls == []
        assert value.hub.health_reads == 0
        await value.quiesce()


@pytest.mark.asyncio
async def test_original_v1_public_and_account_routes_are_preserved(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, owner: WriterThread
) -> None:
    async with account_case(tmp_path, monkeypatch, owner) as value:
        assert await value.client.health() == "RUNNING"
        original = admin_wire.AccountSnapshotRequest(
            v=1, request_id="original-account", verb="account.snapshot"
        )
        reply = admin_wire.decode_reply(
            await exchange(value.service.path, admin_wire.encode_request(original))
        )
        assert isinstance(reply, admin_wire.RefusedReply)
        assert reply.request_id == original.request_id
        assert value.admin.calls == [original]
        assert value.api.calls == []
        await value.quiesce()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "ending", ["revoke", "deadline", "client_cancel", "server_close", "late_server_close"]
)
async def test_inflight_account_read_retains_deadline_and_cleans_original_server_lifetime(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    owner: WriterThread,
    clock: ManualClock,
    ending: str,
) -> None:
    balance(owner, "5")
    async with account_case(tmp_path, monkeypatch, owner) as value:
        value.api.mode = "hold"
        if ending == "late_server_close":
            value.api.mode = "late"
        request = query()
        original_deadline = clock.monotonic_ns() + _WAIT_NS
        pending = asyncio.create_task(value.client.read_account(request))
        try:
            await reached(value.api.entered)
            if ending == "revoke":
                value.dispatcher.close()
            elif ending == "deadline":
                clock.advance_ns(_WAIT_NS)
            elif ending == "client_cancel":
                pending.cancel()
            elif ending == "server_close":
                await value.service.close()
            else:
                closing = asyncio.create_task(value.service.close())
                try:
                    await reached(value.api.cancelled)
                finally:
                    value.api.release.set()
                    await closing
            value.api.release.set()
            if ending == "client_cancel":
                with pytest.raises(asyncio.CancelledError):
                    await pending
            elif ending in {"server_close", "late_server_close"}:
                with pytest.raises(core.PortalCoreRefusedError):
                    await pending
            else:
                reply = await pending
                assert isinstance(reply, paw.AccountReadRefusedV2)
                assert reply.code is admin_wire.PortalRefusalCode.UNAVAILABLE
            await reached(value.api.finished)
            assert value.api.calls == [(os.geteuid(), request, original_deadline)]
            await value.quiesce()
            client_quiescent(value.client)
        finally:
            value.api.release.set()
            pending.cancel()
            await asyncio.gather(pending, return_exceptions=True)


@pytest.mark.parametrize("wait", [0, -1, True, 1.0])
def test_dispatcher_requires_original_explicit_finite_wait(
    owner: WriterThread, wait: object
) -> None:
    with pytest.raises(ValueError, match="registered finite wait"):
        server.PortalAccountDispatcher(ObservedApi(owner), request_wait_ns=wait)  # type: ignore[arg-type]
