"""Original Unix client transport with explicitly synthetic promotion protocol DATA.

Kernel peer credentials, anchored endpoint checks, bounded frames, EOF and client
retirement are real. This scripted listener is not a registered promotion source
or a production CoreServer/UID/factory acceptance claim.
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
from tests.unit.domain.test_portal_promotion_wire import _page, _request
from trader_dash import core
from trader_domain import brain_adminwire as aw
from trader_domain import portal_promotion_wire as wire
from trader_domain.admin_wire import PortalRefusalCode
from trader_domain.health_wire import FRAME_HEADER_BYTES, MAX_FRAME_BYTES, frame_length

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable
    from pathlib import Path

pytestmark = pytest.mark.skipif(
    sys.platform != "linux", reason="original Linux Unix client mechanics"
)
_WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
type ReplyScript = Callable[[wire.PromotionReadRequestV2], bytes]


async def reached(event: asyncio.Event) -> None:
    async with asyncio.timeout(_WAIT_S):
        await event.wait()


def client_quiescent(client: core.PortalCoreClient) -> None:
    assert not client._busy
    assert client._cleanup is None
    assert client._operation is None


def unavailable(request: wire.PromotionReadRequestV2) -> wire.PromotionReadRefusedV2:
    return wire.PromotionReadRefusedV2(
        v=2,
        request_id=request.request_id,
        verb="refused",
        request_verb="promotion.catalogue",
        code=PortalRefusalCode.UNAVAILABLE,
        detail="SOURCE_UNAVAILABLE",
    )


@dataclass
class PromotionBridge:
    path: Path
    client: core.PortalCoreClient
    script: ReplyScript | None = None
    mode: Literal["reply", "withhold"] = "reply"
    hold: bool = False
    received: list[wire.PromotionReadRequestV2] = field(default_factory=list)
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
                request = wire.decode_promotion_request(header + body)
                self.received.append(request)
                self.entered.set()
                if self.mode == "withhold":
                    assert await reader.read(1) == b""
                    self.disconnected.set()
                    return
                if self.hold:
                    await self.release.wait()
                encoded = (
                    wire.encode_promotion_reply(unavailable(request))
                    if self.script is None
                    else self.script(request)
                )
                writer.write(encoded)
                await writer.drain()
        finally:
            writer.close()
            # Deliberately rejected malformed frames may reset their TEST DATA stream.
            with suppress(ConnectionResetError, BrokenPipeError):
                async with asyncio.timeout(_WAIT_S):
                    await writer.wait_closed()


@asynccontextmanager
async def promotion_bridge(
    tmp_path: Path,
    patch: pytest.MonkeyPatch,
    *,
    transport: tuple[Path, core.PortalCoreClient] | None = None,
) -> AsyncIterator[PromotionBridge]:
    path = tmp_path / "core.sock" if transport is None else transport[0]
    with patch.context() as roles:
        # Expected role IDs alone are DATA; native _Endpoint/_peer stay original.
        roles.setattr(core, "_CORE_UID", os.geteuid())
        roles.setattr(core, "_PORTAL_UID", os.geteuid())
        client = core.PortalCoreClient(path) if transport is None else transport[1]
        value = PromotionBridge(path, client)
        service = await asyncio.start_unix_server(value.accept, path=path)
        path.chmod(0o660)
        observed = path.stat(follow_symlinks=False)
        try:
            yield value
        finally:
            primary = sys.exception()
            failures: list[BaseException] = []
            value.release.set()
            try:
                await client.close()
            except BaseException as error:  # noqa: BLE001 -- Retire every owned transport resource before propagating cleanup errors.
                failures.append(error)
            try:
                service.close()
                async with asyncio.timeout(_WAIT_S):
                    await service.wait_closed()
                if value.tasks:
                    async with asyncio.timeout(_WAIT_S):
                        await asyncio.gather(*tuple(value.tasks), return_exceptions=True)
                if path.exists():
                    remaining = path.stat(follow_symlinks=False)
                    assert (remaining.st_dev, remaining.st_ino) == (
                        observed.st_dev,
                        observed.st_ino,
                    )
                    path.unlink()
            except BaseException as error:  # noqa: BLE001 -- Retire every owned transport resource before propagating cleanup errors.
                failures.append(error)
            failures.extend(value.errors)
            if failures:
                secondary = BaseExceptionGroup("promotion TEST DATA transport cleanup", failures)
                if primary is not None:
                    raise primary from secondary
                raise secondary


def test_exact_component_bytes_cross_original_client_without_source_acceptance(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = _page()

    async def run() -> None:
        async with promotion_bridge(tmp_path, monkeypatch) as bridge:

            def encoded(request: wire.PromotionReadRequestV2) -> bytes:
                return wire.encode_promotion_reply(
                    wire.promotion_reply_from_bytes(request, original)
                )

            bridge.script = encoded
            request = _request()
            reply = await bridge.client.read_promotion(request)
            assert isinstance(reply, wire.PromotionReadReplyV2)
            assert wire.promotion_page_bytes(reply) == original
            assert reply.request_id == request.request_id
            assert reply.query == request.query
            assert bridge.received == [request]
            # Native final next_after may remain present; has_more is authoritative.
            assert wire.promotion_next_cursor(reply) is None
            client_quiescent(bridge.client)
            bridge.script = None
            refused = await bridge.client.read_promotion(request)
            assert refused == unavailable(request)
            client_quiescent(bridge.client)

    asyncio.run(run())


@pytest.mark.parametrize(
    "attack", ["wrong_id", "wrong_query", "wrong_family", "oversized", "trailing", "truncated"]
)
def test_correlation_closed_family_and_real_frame_failures_retire_exchange(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, attack: str
) -> None:
    def changed(request: wire.PromotionReadRequestV2) -> bytes:
        raw = wire.encode_promotion_reply(unavailable(request))
        if attack == "wrong_id":
            other = wire.PromotionReadRequestV2(
                v=2, request_id="other-component", verb=request.verb, query=request.query
            )
            return wire.encode_promotion_reply(unavailable(other))
        if attack == "wrong_query":
            other = wire.PromotionReadRequestV2(
                v=2,
                request_id=request.request_id,
                verb=request.verb,
                query=wire.PromotionQueryV2(limit=1, cursor=None),
            )
            return wire.encode_promotion_reply(wire.promotion_reply_from_bytes(other, _page()))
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
        async with promotion_bridge(tmp_path, monkeypatch) as bridge:
            bridge.script = changed
            with pytest.raises(core.PortalCoreRefusedError):
                await bridge.client.read_promotion(_request())
            client_quiescent(bridge.client)
            bridge.script = None
            assert await bridge.client.read_promotion(_request()) == unavailable(_request())
            client_quiescent(bridge.client)

    asyncio.run(run())


@pytest.mark.parametrize("retirement", ["cancel", "close"])
def test_blocked_new_family_read_closes_actual_stream_and_retires_client(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, retirement: str
) -> None:
    async def run() -> None:
        async with promotion_bridge(tmp_path, monkeypatch) as bridge:
            bridge.mode = "withhold"
            pending = asyncio.create_task(bridge.client.read_promotion(_request()))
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
                assert await bridge.client.read_promotion(_request()) == unavailable(_request())
            else:
                assert bridge.client._closed
                with pytest.raises(core.PortalCoreRefusedError):
                    await bridge.client.read_promotion(_request())

    asyncio.run(run())
