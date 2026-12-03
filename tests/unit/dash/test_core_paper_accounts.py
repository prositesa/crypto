"""Original Unix client transport with explicit PAPER protocol TEST DATA only.

Scope-discovery bytes below contain no financial balances, positions, orders or
fills. Native peer/path/frame/EOF/retirement checks are real; this is neither a
registered PAPER producer nor production-role or financial acceptance evidence.
"""

from __future__ import annotations

import asyncio
import os
import sys
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Literal

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader_dash import core
from trader_domain import brain_adminwire as aw
from trader_domain import portal_paper_wire as wire
from trader_domain.canonical_json import canonical_bytes
from trader_domain.contract_family import ContractVenue
from trader_domain.health_wire import FRAME_HEADER_BYTES, MAX_FRAME_BYTES, frame_length
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import VenueScope
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable
    from pathlib import Path

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="original Linux Unix client")
_WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
type ReplyScript = Callable[[wire.PaperAccountRequestV2], bytes]


def scopes_request(request_id: str = "paper-scopes-test") -> wire.PaperAccountRequestV2:
    return wire.PaperAccountRequestV2(
        v=2,
        request_id=request_id,
        verb="account.snapshot",
        book="PAPER",
        query=wire.PaperScopesQueryV2(kind="SCOPES"),
    )


def page_request(request_id: str = "paper-page-test") -> wire.PaperAccountRequestV2:
    return wire.PaperAccountRequestV2(
        v=2,
        request_id=request_id,
        verb="account.snapshot",
        book="PAPER",
        query=wire.PaperPageQueryV2(
            kind="PAGE",
            scope=VenueScope(
                book=RiskBook.PAPER, venue_id=VenueId.BINANCE, segment=ContractVenue.USD_M
            ),
            after_sequence=0,
            limit=1,
            expected_cut_sha256=None,
        ),
    )


def unavailable(request: wire.PaperAccountRequestV2) -> wire.PaperAccountRefusedV2:
    return wire.PaperAccountRefusedV2(
        v=2,
        request_id=request.request_id,
        verb="refused",
        book="PAPER",
        query_sha256=request.query_sha256(),
        code="SOURCE_UNAVAILABLE",
    )


def scopes_reply(request: wire.PaperAccountRequestV2) -> bytes:
    # Closed configuration metadata TEST DATA; no financial page is manufactured.
    body = canonical_bytes({"schema": "paper.account.scopes.v1", "book": "PAPER", "scopes": []})
    return wire.encode_paper_account_reply(
        wire.make_paper_account_reply(request, body, cut_sha256=None)
    )


async def reached(event: asyncio.Event) -> None:
    async with asyncio.timeout(_WAIT_S):
        await event.wait()


def client_quiescent(client: core.PortalCoreClient) -> None:
    assert not client._busy
    assert client._cleanup is None
    assert client._operation is None


@dataclass
class PaperBridge:
    path: Path
    client: core.PortalCoreClient
    script: ReplyScript | None = None
    mode: Literal["reply", "withhold"] = "reply"
    hold: bool = False
    received: list[wire.PaperAccountRequestV2] = field(default_factory=list)
    entered: asyncio.Event = field(default_factory=asyncio.Event)
    release: asyncio.Event = field(default_factory=asyncio.Event)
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
                request = wire.decode_paper_account_request(header + body)
                self.received.append(request)
                self.entered.set()
                if self.mode == "withhold":
                    assert await reader.read(1) == b""
                    self.disconnected.set()
                    return
                if self.hold:
                    await self.release.wait()
                encoded = (
                    wire.encode_paper_account_reply(unavailable(request))
                    if self.script is None
                    else self.script(request)
                )
                writer.write(encoded)
                await writer.drain()
        finally:
            writer.close()
            # Malformed scripted frames may reset this bounded TEST DATA stream.
            with suppress(ConnectionResetError, BrokenPipeError):
                async with asyncio.timeout(_WAIT_S):
                    await writer.wait_closed()


@asynccontextmanager
async def paper_bridge(
    tmp_path: Path,
    patch: pytest.MonkeyPatch,
    *,
    transport: tuple[Path, core.PortalCoreClient] | None = None,
) -> AsyncIterator[PaperBridge]:
    path = tmp_path / "core.sock" if transport is None else transport[0]
    with patch.context() as roles:
        # Role aliases are TEST DATA. _Endpoint/_peer and kernel credentials stay original.
        roles.setattr(core, "_CORE_UID", os.geteuid())
        roles.setattr(core, "_PORTAL_UID", os.geteuid())
        client = core.PortalCoreClient(path) if transport is None else transport[1]
        value = PaperBridge(path, client)
        service: asyncio.AbstractServer | None = None
        observed: os.stat_result | None = None
        try:
            service = await asyncio.start_unix_server(value.accept, path=path)
            observed = path.stat(follow_symlinks=False)
            path.chmod(0o660)
            yield value
        finally:
            primary = sys.exception()
            failures: list[BaseException] = []
            value.release.set()
            try:
                await client.close()
            except BaseException as error:  # noqa: BLE001 -- Finish all independently owned cleanup before propagating failures.
                failures.append(error)
            try:
                if service is not None:
                    service.close()
                    async with asyncio.timeout(_WAIT_S):
                        await service.wait_closed()
                if value.tasks:
                    async with asyncio.timeout(_WAIT_S):
                        await asyncio.gather(*tuple(value.tasks), return_exceptions=True)
                if path.exists():
                    remaining = path.stat(follow_symlinks=False)
                    assert observed is not None, "original socket identity was not captured"
                    assert (remaining.st_dev, remaining.st_ino) == (
                        observed.st_dev,
                        observed.st_ino,
                    )
                    path.unlink()
            except BaseException as error:  # noqa: BLE001 -- Keep socket/task retirement errors visible.
                failures.append(error)
            failures.extend(value.errors)
            if failures:
                secondary = BaseExceptionGroup("PAPER TEST DATA transport cleanup", failures)
                if primary is not None:
                    raise primary from secondary
                raise secondary


def test_original_private_client_forwards_scopes_bytes_and_typed_unavailable(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        async with paper_bridge(tmp_path, monkeypatch) as bridge:
            bridge.script = scopes_reply
            request = scopes_request()
            reply = await bridge.client.read_paper(request)
            assert isinstance(reply, wire.PaperAccountReplyV2)
            assert wire.paper_reply_body(reply) == canonical_bytes(
                {"schema": "paper.account.scopes.v1", "book": "PAPER", "scopes": []}
            )
            assert reply.request_id == request.request_id
            assert reply.query == request.query
            assert reply.book == "PAPER"
            assert bridge.received == [request]
            client_quiescent(bridge.client)
            bridge.script = None
            request = page_request()
            assert await bridge.client.read_paper(request) == unavailable(request)
            client_quiescent(bridge.client)

    asyncio.run(run())


@pytest.mark.parametrize(
    "attack", ["wrong_id", "wrong_query", "wrong_family", "oversized", "trailing", "truncated"]
)
def test_paper_family_correlation_framing_and_eof_reject_then_reuse(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    attack: str,
) -> None:
    def altered(request: wire.PaperAccountRequestV2) -> bytes:
        raw = wire.encode_paper_account_reply(unavailable(request))
        if attack == "wrong_id":
            return wire.encode_paper_account_reply(
                unavailable(scopes_request("other-paper-request"))
            )
        if attack == "wrong_query":
            return wire.encode_paper_account_reply(unavailable(page_request(request.request_id)))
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
        return raw + b"x" if attack == "trailing" else raw[:-1]

    async def run() -> None:
        async with paper_bridge(tmp_path, monkeypatch) as bridge:
            bridge.script = altered
            with pytest.raises(core.PortalCoreRefusedError):
                await bridge.client.read_paper(scopes_request())
            client_quiescent(bridge.client)
            bridge.script = None
            request = scopes_request()
            assert await bridge.client.read_paper(request) == unavailable(request)
            client_quiescent(bridge.client)

    asyncio.run(run())


@pytest.mark.parametrize("retirement", ["cancel", "close"])
def test_blocked_paper_read_retires_original_stream_and_request(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    retirement: str,
) -> None:
    async def run() -> None:
        async with paper_bridge(tmp_path, monkeypatch) as bridge:
            bridge.mode = "withhold"
            pending = asyncio.create_task(bridge.client.read_paper(scopes_request()))
            try:
                await reached(bridge.entered)
                if retirement == "cancel":
                    pending.cancel()
                else:
                    await bridge.client.close()
                with pytest.raises(asyncio.CancelledError):
                    await pending
                await reached(bridge.disconnected)
                client_quiescent(bridge.client)
            finally:
                primary = sys.exception()
                pending.cancel()
                try:
                    await pending
                except asyncio.CancelledError:
                    pass
                except BaseException as secondary:
                    if primary is not None and primary is not secondary:
                        raise primary from secondary
                    raise
            if retirement == "cancel":
                bridge.mode = "reply"
                assert await bridge.client.read_paper(scopes_request()) == unavailable(
                    scopes_request()
                )
            else:
                assert bridge.client._closed
                with pytest.raises(core.PortalCoreRefusedError):
                    await bridge.client.read_paper(scopes_request())

    asyncio.run(run())
