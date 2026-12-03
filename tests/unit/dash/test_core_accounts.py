"""Account V2 on the original client and real Unix IPC; expected role IDs are test DATA.

The scripted bridge is protocol DATA, not production CoreServer admission. Real kernel peer
credentials, protected endpoint checks, frame bytes, EOF and original client cleanup remain
unchanged. Positive replies come from the actual audited Portfolio/Core Writer read API.
Production Core1001/portal1002 roles, paired HTTP reads and factory adoption remain OPEN.
"""

from __future__ import annotations

import asyncio
import errno
import os
import sys
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Literal

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.store.conftest import clock as clock  # noqa: PLC0414 -- Pytest registration.
from tests.unit.store.conftest import data_dir as data_dir  # noqa: PLC0414 -- Pytest registration.
from tests.unit.store.e4_support import owner as owner  # noqa: PLC0414 -- Pytest registration.
from tests.unit.store.test_portal_account_reads import balance, deadline, income, query
from trader.admin.api.portal_accounts import PortalAccountReadApi
from trader.store.repos.portal_accounts import PortalAccountRepository
from trader_dash import core
from trader_domain import brain_adminwire as aw
from trader_domain import portal_account_wire as paw
from trader_domain.admin_wire import PortalRefusalCode
from trader_domain.canonical_json import canonical_bytes
from trader_domain.contract_family import ContractVenue
from trader_domain.health_wire import FRAME_HEADER_BYTES, MAX_FRAME_BYTES, frame_length
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable
    from pathlib import Path
    from types import FrameType

    from trader.store.writer_thread import WriterThread

_WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
type ReplyScript = Callable[[paw.AccountReadRequestV2, paw.AccountReadResponseV2], bytes]


async def reached(event: asyncio.Event) -> None:
    async with asyncio.timeout(_WAIT_S):
        await event.wait()


@dataclass
class AccountBridge:
    path: Path
    owner: WriterThread
    api: PortalAccountReadApi
    client: core.PortalCoreClient
    script: ReplyScript | None = None
    mode: Literal["source", "withhold"] = "source"
    received: list[paw.AccountReadRequestV2] = field(default_factory=list)
    entered: asyncio.Event = field(default_factory=asyncio.Event)
    disconnected: asyncio.Event = field(default_factory=asyncio.Event)
    tasks: set[asyncio.Task[None]] = field(default_factory=set)
    errors: list[BaseException] = field(default_factory=list)

    def accept(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        task = asyncio.create_task(self.exchange(reader, writer))
        self.tasks.add(task)
        task.add_done_callback(self.completed)

    def completed(self, task: asyncio.Task[None]) -> None:
        self.tasks.discard(task)
        if not task.cancelled() and (error := task.exception()) is not None:
            self.errors.append(error)

    async def exchange(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            async with asyncio.timeout(_WAIT_S):
                header = await reader.readexactly(FRAME_HEADER_BYTES)
                body = await reader.readexactly(frame_length(header))
                request = paw.decode_account_request(header + body)
                self.received.append(request)
                self.entered.set()
                if self.mode == "withhold":
                    # Observe the actual client's closed stream; no invented authentication.
                    assert await reader.read(1) == b""
                    self.disconnected.set()
                    return
                # 1002 here is explicitly API-role test DATA. This raw bridge does not claim
                # that its tester's native UID was admitted by the production CoreServer.
                reply = await self.api.handle(1002, request, deadline_ns=deadline(self.owner))
                encoded = (
                    paw.encode_account_reply(reply)
                    if self.script is None
                    else self.script(request, reply)
                )
                writer.write(encoded)
                await writer.drain()
        finally:
            writer.close()
            # A client deliberately refusing malformed bytes may reset its test stream.
            with suppress(ConnectionResetError, BrokenPipeError):
                async with asyncio.timeout(_WAIT_S):
                    await writer.wait_closed()


@asynccontextmanager
async def account_bridge(
    tmp_path: Path, patch: pytest.MonkeyPatch, owner: WriterThread
) -> AsyncIterator[AccountBridge]:
    path = tmp_path / "core.sock"
    api = PortalAccountReadApi(
        PortalAccountRepository(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    )
    with patch.context() as roles:
        # Only expected role constants change. _Endpoint and _peer measure actual native facts.
        roles.setattr(core, "_CORE_UID", os.geteuid())
        roles.setattr(core, "_PORTAL_UID", os.geteuid())
        value = AccountBridge(path, owner, api, core.PortalCoreClient(path))
        service = await asyncio.start_unix_server(value.accept, path=path)
        path.chmod(0o660)  # Original Core IPC requires this exact protected mode.
        observed = path.stat(follow_symlinks=False)
        try:
            yield value
        finally:
            try:
                await value.client.close()
            finally:
                service.close()
                await service.wait_closed()
                if value.tasks:
                    async with asyncio.timeout(_WAIT_S):
                        await asyncio.gather(*tuple(value.tasks))
                if path.exists():
                    remaining = path.stat(follow_symlinks=False)
                    assert (remaining.st_dev, remaining.st_ino) == (
                        observed.st_dev,
                        observed.st_ino,
                    )
                    path.unlink()
                assert not value.errors


def client_quiescent(client: core.PortalCoreClient) -> None:
    assert not client._busy
    assert client._cleanup is None
    assert client._operation is None


def test_actual_wallet_source_crosses_original_native_client_without_zero_or_conversion(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, owner: WriterThread
) -> None:
    async def scenario() -> None:
        balance(owner, "-12.125", asset="USD", segment=ContractVenue.KRAKEN_PF)
        async with account_bridge(tmp_path, monkeypatch, owner) as bridge:
            request = query()
            reply = await bridge.client.read_account(request)
            assert isinstance(reply, paw.AccountReadReplyV2)
            assert reply.query == request
            assert len(reply.rows) == 1
            assert isinstance(reply.rows[0], paw.AccountBalanceV2)
            row = reply.rows[0]
            assert row.venue_id is VenueId.KRAKEN
            assert row.margin_asset == "USD"
            assert row.wallet_balance == "-12.125"
            assert row.available_balance is None
            assert row.unrealized_pnl is None
            assert row.exchange_time_ms is None
            assert row.maker_fee is None
            assert row.taker_fee is None
            assert reply.missing_venues == (VenueId.BINANCE, VenueId.BYBIT, VenueId.OKX)
            assert bridge.received == [request]
            client_quiescent(bridge.client)

    asyncio.run(scenario())


def test_original_client_retains_verified_income_cut_across_append_and_next_request(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, owner: WriterThread
) -> None:
    async def scenario() -> None:
        for identity in range(1, 4):
            income(owner, identity, 99 + identity)
        async with account_bridge(tmp_path, monkeypatch, owner) as bridge:
            first = await bridge.client.read_account(
                query("account.income", venue=VenueId.BINANCE, start=100, end=200, limit=1)
            )
            assert isinstance(first, paw.AccountReadReplyV2)
            assert isinstance(first.rows[0], paw.AccountIncomeV2)
            assert first.rows[0].transaction_id == "income-3"
            assert first.next_cursor is not None
            income(owner, 4, 103)
            second = await bridge.client.read_account(
                query(
                    "account.income",
                    venue=VenueId.BINANCE,
                    start=100,
                    end=200,
                    limit=1,
                    cursor=first.next_cursor,
                    request_id="account-second",
                )
            )
            assert isinstance(second, paw.AccountReadReplyV2)
            assert second.cut == first.cut
            assert isinstance(second.rows[0], paw.AccountIncomeV2)
            assert second.rows[0].transaction_id == "income-2"
            assert second.rows[0].amount == "-0.000000000000000001"
            assert second.rows[0].asset == "USDC"
            assert second.rows[0].symbol is None
            assert second.next_cursor is not None
            third = await bridge.client.read_account(
                query(
                    "account.income",
                    venue=VenueId.BINANCE,
                    start=100,
                    end=200,
                    limit=1,
                    cursor=second.next_cursor,
                    request_id="account-third",
                )
            )
            assert isinstance(third, paw.AccountReadReplyV2)
            assert third.cut == first.cut
            assert isinstance(third.rows[0], paw.AccountIncomeV2)
            assert third.rows[0].transaction_id == "income-1"
            assert third.next_cursor is None
            assert len(bridge.received) == 3
            client_quiescent(bridge.client)

    asyncio.run(scenario())


def test_source_refusal_remains_explicit_through_original_client(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, owner: WriterThread
) -> None:
    async def scenario() -> None:
        async with account_bridge(tmp_path, monkeypatch, owner) as bridge:
            request = query("account.equity_series")
            reply = await bridge.client.read_account(request)
            assert isinstance(reply, paw.AccountReadRefusedV2)
            assert reply.request_id == request.request_id
            assert reply.code is PortalRefusalCode.UNAVAILABLE
            assert reply.detail == "SOURCE_UNAVAILABLE"
            client_quiescent(bridge.client)

    asyncio.run(scenario())


def packed(body: object) -> bytes:
    encoded = canonical_bytes(body)
    return len(encoded).to_bytes(FRAME_HEADER_BYTES, "big") + encoded


@pytest.mark.parametrize("attack", ["request_id", "query", "venue", "limit"])
def test_valid_cross_query_account_reply_is_refused_by_actual_native_exchange(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, owner: WriterThread, attack: str
) -> None:
    async def scenario() -> None:
        income(owner, 1, 100)

        def changed(_request: paw.AccountReadRequestV2, reply: paw.AccountReadResponseV2) -> bytes:
            assert isinstance(reply, paw.AccountReadReplyV2)
            body = reply.model_dump(mode="json")
            if attack == "request_id":
                body["request_id"] = body["query"]["request_id"] = "foreign-request"
            elif attack == "query":
                body["query"]["to_ms"] = 201
            elif attack == "venue":
                body["query"]["venue_id"] = body["rows"][0]["venue_id"] = "OKX"
                body["rows"][0]["venue"] = "OKX_SWAP"
            else:
                body["query"]["limit"] = 63
            encoded = packed(body)
            # The negative control is a valid closed reply of another exact query,
            # not malformed JSON.
            assert isinstance(paw.decode_account_reply(encoded), paw.AccountReadReplyV2)
            return encoded

        async with account_bridge(tmp_path, monkeypatch, owner) as bridge:
            bridge.script = changed
            request = query("account.income", venue=VenueId.BINANCE, start=100, end=200)
            with pytest.raises(core.PortalCoreRefusedError):
                await bridge.client.read_account(request)
            client_quiescent(bridge.client)
            bridge.script = None
            assert isinstance(await bridge.client.read_account(request), paw.AccountReadReplyV2)
            client_quiescent(bridge.client)

    asyncio.run(scenario())


@pytest.mark.parametrize("attack", ["wrong_family", "oversized", "trailing", "truncated"])
def test_original_client_refuses_wrong_family_and_real_stream_frame_failures(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, owner: WriterThread, attack: str
) -> None:
    async def scenario() -> None:
        balance(owner, "5")

        def changed(request: paw.AccountReadRequestV2, reply: paw.AccountReadResponseV2) -> bytes:
            raw = paw.encode_account_reply(reply)
            if attack == "wrong_family":
                return aw.encode_reply(
                    aw.AdminRefusedV2(
                        v=2,
                        request_id=request.request_id,
                        verb="brain.refused",
                        code="CAPABILITY_UNAVAILABLE",
                    )
                )
            if attack == "oversized":
                return (MAX_FRAME_BYTES + 1).to_bytes(FRAME_HEADER_BYTES, "big")
            if attack == "trailing":
                return raw + b"x"
            return raw[:-1]

        async with account_bridge(tmp_path, monkeypatch, owner) as bridge:
            bridge.script = changed
            with pytest.raises(core.PortalCoreRefusedError):
                await bridge.client.read_account(query())
            client_quiescent(bridge.client)
            bridge.script = None
            assert isinstance(await bridge.client.read_account(query()), paw.AccountReadReplyV2)
            client_quiescent(bridge.client)

    asyncio.run(scenario())


@pytest.mark.parametrize("retirement", ["cancel_read", "close_client"])
def test_blocked_account_read_closes_actual_stream_and_original_endpoint_descriptors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, owner: WriterThread, retirement: str
) -> None:
    async def scenario() -> None:
        endpoints: list[core._Endpoint] = []
        descriptors: list[int] = []
        code = core._Endpoint.open.__code__
        previous = sys.getprofile()

        def observed(frame: FrameType, event: str, _arg: object) -> None:
            if event == "return" and frame.f_code is code:
                endpoint = frame.f_locals.get("self")
                if isinstance(endpoint, core._Endpoint):
                    endpoints.append(endpoint)
                    descriptors.extend(fd for fd, _identity in endpoint.directories)

        async with account_bridge(tmp_path, monkeypatch, owner) as bridge:
            bridge.mode = "withhold"
            sys.setprofile(observed)
            pending = asyncio.create_task(bridge.client.read_account(query()))
            try:
                await reached(bridge.entered)
                if retirement == "cancel_read":
                    pending.cancel()
                else:
                    await bridge.client.close()
                with pytest.raises(asyncio.CancelledError):
                    await pending
                await reached(bridge.disconnected)
                client_quiescent(bridge.client)
                assert endpoints
                assert all(not endpoint.directories for endpoint in endpoints)
                assert descriptors
                for descriptor in descriptors:
                    with pytest.raises(OSError, match=rf"\[Errno {errno.EBADF}\]"):
                        os.fstat(descriptor)
            finally:
                sys.setprofile(previous)
                pending.cancel()
                await asyncio.gather(pending, return_exceptions=True)
            if retirement == "cancel_read":
                bridge.mode = "source"
                assert isinstance(await bridge.client.read_account(query()), paw.AccountReadReplyV2)
            else:
                with pytest.raises(core.PortalCoreRefusedError):
                    await bridge.client.read_account(query())

    asyncio.run(scenario())
