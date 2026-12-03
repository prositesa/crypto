"""Original native PAPER channel mechanics with metadata-only Unix TEST DATA.

SO_PEERCRED/path/frame checks remain original. These controls prove neither an
actual financial producer nor production UIDs, HTTP multiplexing, TLS or deployment.
"""

from __future__ import annotations

import asyncio
import os
import sys
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.dash.test_core_paper_accounts import client_quiescent, reached, scopes_request
from trader_dash import core, paper_account_channel
from trader_domain import admin_wire
from trader_domain import portal_paper_events_wire as events
from trader_domain import portal_paper_wire as snapshots
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.contract_family import ContractVenue
from trader_domain.health_wire import FRAME_HEADER_BYTES, frame_length
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import VenueScope
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable
    from pathlib import Path

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="original native Unix channel")
_WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
type AckScript = Callable[[events.PaperAccountSubscribeV2], bytes]


def scope() -> VenueScope:
    return VenueScope(book=RiskBook.PAPER, venue_id=VenueId.BINANCE, segment=ContractVenue.USD_M)


@dataclass
class MetadataSource:
    parent: core.PortalCoreClient
    hold: bool = False
    gap: bool = False
    ack_script: AckScript | None = None
    received: list[events.PaperAccountSubscribeV2] = field(default_factory=list)
    scalars: list[snapshots.PaperAccountRequestV2] = field(default_factory=list)
    release: asyncio.Event = field(default_factory=asyncio.Event)
    disconnected: asyncio.Event = field(default_factory=asyncio.Event)
    tasks: set[asyncio.Task[None]] = field(default_factory=set)
    failures: list[BaseException] = field(default_factory=list)

    def accept(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        task = asyncio.create_task(self.exchange(reader, writer))
        self.tasks.add(task)
        task.add_done_callback(self.completed)

    def completed(self, task: asyncio.Task[None]) -> None:
        self.tasks.discard(task)
        if not task.cancelled() and (failure := task.exception()) is not None:
            self.failures.append(failure)

    async def exchange(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            async with asyncio.timeout(_WAIT_S):
                header = await reader.readexactly(FRAME_HEADER_BYTES)
                frame = header + await reader.readexactly(frame_length(header))
                document = loads_strict(frame[FRAME_HEADER_BYTES:])
                assert type(document) is dict
                if document["verb"] == "account.snapshot":
                    request = snapshots.decode_paper_account_request(frame)
                    self.scalars.append(request)
                    body = canonical_bytes(
                        {"schema": "paper.account.scopes.v1", "book": "PAPER", "scopes": []}
                    )
                    reply = snapshots.make_paper_account_reply(request, body, cut_sha256=None)
                    writer.write(snapshots.encode_paper_account_reply(reply))
                    await writer.drain()
                    return
                subscribed = events.decode_paper_subscribe(frame)
                self.received.append(subscribed)
                acknowledgement = events.paper_change_update(
                    subscribed, seq=0, as_of_utc_ns=10, generation=7
                )
                writer.write(
                    admin_wire.encode_reply(acknowledgement)
                    if self.ack_script is None
                    else self.ack_script(subscribed)
                )
                await writer.drain()
                if not self.hold:
                    await self.release.wait()
                    update = events.paper_change_update(
                        subscribed, seq=3 if self.gap else 1, as_of_utc_ns=9, generation=8
                    )
                    writer.write(admin_wire.encode_reply(update))
                    if not self.gap:
                        writer.write(
                            admin_wire.encode_reply(
                                events.paper_heartbeat_update(subscribed, seq=2, as_of_utc_ns=8)
                            )
                        )
                    await writer.drain()
                assert await reader.read(1) == b""
                self.disconnected.set()
        finally:
            writer.close()
            with suppress(ConnectionResetError, BrokenPipeError):
                async with asyncio.timeout(_WAIT_S):
                    await writer.wait_closed()


@asynccontextmanager
async def metadata_source(
    tmp_path: Path, patch: pytest.MonkeyPatch
) -> AsyncIterator[MetadataSource]:
    path = tmp_path / "core.sock"
    with patch.context() as roles:
        # Expected role IDs are DATA; all original native identity functions run.
        roles.setattr(core, "_CORE_UID", os.geteuid())
        roles.setattr(core, "_PORTAL_UID", os.geteuid())
        parent = core.PortalCoreClient(path)
        source = MetadataSource(parent)
        service: asyncio.AbstractServer | None = None
        observed: os.stat_result | None = None
        try:
            service = await asyncio.start_unix_server(source.accept, path=path)
            observed = path.stat(follow_symlinks=False)
            path.chmod(0o660)
            yield source
        finally:
            primary = sys.exception()
            failures: list[BaseException] = []
            source.release.set()
            try:
                await parent.close()
            except BaseException as error:  # noqa: BLE001 -- Complete both original owned transports before propagating failures.
                failures.append(error)
            if service is not None:
                service.close()
            try:
                if source.tasks:
                    async with asyncio.timeout(_WAIT_S):
                        await asyncio.gather(*tuple(source.tasks), return_exceptions=True)
                if service is not None:
                    async with asyncio.timeout(_WAIT_S):
                        await service.wait_closed()
                if path.exists():
                    assert observed is not None
                    remaining = path.stat(follow_symlinks=False)
                    assert (remaining.st_dev, remaining.st_ino) == (
                        observed.st_dev,
                        observed.st_ino,
                    )
                    path.unlink()
            except BaseException as error:  # noqa: BLE001 -- Keep server/path retirement failures visible.
                failures.append(error)
            failures.extend(source.failures)
            if failures:
                cleanup = BaseExceptionGroup("PAPER metadata TEST DATA cleanup", failures)
                if primary is not None:
                    raise primary from cleanup
                raise cleanup


async def observe_frame_read(
    channel: paper_account_channel.PaperAccountChannel, patch: pytest.MonkeyPatch
) -> asyncio.Event:
    entered = asyncio.Event()
    original = channel._frame_read

    async def observed() -> bytes | None:
        entered.set()
        return await original()

    # Suspension observation only; it delegates every actual native read/check.
    patch.setattr(channel, "_frame_read", observed)
    return entered


def test_active_metadata_read_does_not_occupy_same_parent_scalar_snapshot_slot(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        async with metadata_source(tmp_path, monkeypatch) as value:
            channel = value.parent.subscribe_paper(scope())
            with pytest.raises(core.PortalCoreRefusedError):
                value.parent.subscribe_paper(scope())
            async with channel:
                assert channel.acknowledgement.seq == 0
                assert (
                    events.paper_update_generation(
                        value.received[0], channel.acknowledgement, expected_seq=0
                    )
                    == 7
                )
                entered = await observe_frame_read(channel, monkeypatch)
                pending = asyncio.create_task(channel.next())
                try:
                    await reached(entered)
                    request = scopes_request()
                    reply = await value.parent.read_paper(request)
                    assert isinstance(reply, snapshots.PaperAccountReplyV2)
                    assert value.scalars == [request]
                    client_quiescent(value.parent)
                    reserved = value.parent._paper_channel
                    assert reserved is channel
                    value.release.set()
                    changed = await pending
                    assert changed.seq == 1
                    assert (
                        events.paper_update_generation(value.received[0], changed, expected_seq=1)
                        == 8
                    )
                    heartbeat = await channel.next()
                    assert heartbeat.seq == 2
                    assert heartbeat.rows == ()
                finally:
                    primary = sys.exception()
                    value.release.set()
                    if not pending.done():
                        pending.cancel()
                    try:
                        await pending
                    except asyncio.CancelledError:
                        pass
                    except BaseException as secondary:
                        if primary is None:
                            raise
                        if secondary is not primary:
                            raise primary from secondary
            await reached(value.disconnected)
            assert value.parent._paper_channel is None
            client_quiescent(value.parent)

    asyncio.run(run())


@pytest.mark.parametrize("ending", ["channel", "parent"])
def test_idle_native_metadata_operation_retires_on_original_owner_close(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ending: str,
) -> None:
    async def run() -> None:
        async with metadata_source(tmp_path, monkeypatch) as value:
            value.hold = True
            channel = value.parent.subscribe_paper(scope())
            await channel.__aenter__()
            entered = await observe_frame_read(channel, monkeypatch)
            pending = asyncio.create_task(channel.next())
            await reached(entered)
            if ending == "parent":
                await value.parent.close()
            else:
                await channel.close()
            with pytest.raises(asyncio.CancelledError):
                await pending
            await reached(value.disconnected)
            assert value.parent._paper_channel is None
            assert channel._cleanup is None
            client_quiescent(value.parent)

    asyncio.run(run())


def test_gap_in_actual_channel_sequence_refuses_and_releases_only_its_slot(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        async with metadata_source(tmp_path, monkeypatch) as value:
            value.gap = True
            channel = value.parent.subscribe_paper(scope())
            async with channel:
                value.release.set()
                with pytest.raises(core.PortalCoreRefusedError):
                    await channel.next()
            await reached(value.disconnected)
            assert value.parent._paper_channel is None
            reply = await value.parent.read_paper(scopes_request())
            assert isinstance(reply, snapshots.PaperAccountReplyV2)
            client_quiescent(value.parent)

    asyncio.run(run())


def test_bad_native_ack_is_not_published_or_left_reserved(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        async with metadata_source(tmp_path, monkeypatch) as value:
            value.hold = True
            value.ack_script = lambda request: admin_wire.encode_reply(
                events.paper_heartbeat_update(request, seq=1, as_of_utc_ns=1)
            )
            channel = value.parent.subscribe_paper(scope())
            with pytest.raises(core.PortalCoreRefusedError):
                await channel.__aenter__()
            await reached(value.disconnected)
            assert value.parent._paper_channel is None
            assert channel._cleanup is None
            client_quiescent(value.parent)

    asyncio.run(run())


def test_cancelled_close_keeps_reservation_until_actual_physical_cleanup(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        async with metadata_source(tmp_path, monkeypatch) as value:
            value.hold = True
            channel = value.parent.subscribe_paper(scope())
            await channel.__aenter__()
            entered, release = asyncio.Event(), asyncio.Event()
            original_close = paper_account_channel._close_exchange

            async def held_close(
                writer: asyncio.StreamWriter | None, endpoint: core._Endpoint
            ) -> None:
                entered.set()
                await reached(release)
                await original_close(writer, endpoint)

            monkeypatch.setattr(paper_account_channel, "_close_exchange", held_close)
            closing = asyncio.create_task(channel.close())
            observed = False
            try:
                await reached(entered)
                with pytest.raises(core.PortalCoreRefusedError):
                    value.parent.subscribe_paper(scope())
                closing.cancel()
                with pytest.raises(core.PortalCoreRefusedError):
                    value.parent.subscribe_paper(scope())
                release.set()
                with pytest.raises(asyncio.CancelledError):
                    await closing
                observed = True
                await reached(value.disconnected)
                assert value.parent._paper_channel is None
                assert channel._cleanup is None
                client_quiescent(value.parent)
            finally:
                primary = sys.exception()
                release.set()
                if not observed:
                    try:
                        await closing
                    except asyncio.CancelledError:
                        pass
                    except BaseException as secondary:
                        if primary is None:
                            raise
                        if secondary is not primary:
                            raise primary from secondary

    asyncio.run(run())
