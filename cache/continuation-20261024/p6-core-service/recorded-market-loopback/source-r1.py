"""L8: captured Phase3 frames cross real TCP, the native hub and public Unix IPC.

The existing HTTP/WS loopback rigs stand in for the public exchange. Recording
bytes and their October10 timestamps are unchanged; no freshness, account,
production CoreUID1001 or provider-readiness claim follows. Ordinary gate UID1000
must receive no response without sending a body. ROOT separately invokes the
same helper as genuine UID0 to prove snapshot and subscribed data over AF_UNIX.
No authentication seam, clock, decoder, hub or transport is patched.
"""

import asyncio
import json
import logging
import os
from collections.abc import Callable
from contextlib import suppress
from decimal import Decimal
from pathlib import Path
from typing import Final

from tests.contract.stream.scripted_server import ScriptedPeer, ScriptedWsServer
from tests.integration.marketdata.recording import (
    ALL_BOOK_TICKER,
    FSTREAM_PUBLIC,
    load_recording,
)
from tests.unit.binance_read.rig import loopback_rig
from tests.unit.ctl.test_market_loopback_hub import control_reply, fixed, serve_rest
from trader.admin.ctl.market_real_wiring import (
    BinanceMarketWiring,
    production_market_config,
    production_read_settings,
)
from trader.sys.service.server import CORE_PEER_UIDS, CoreServer
from trader_domain.clock import SystemClock
from trader_domain.contract_family import ContractVenue
from trader_domain.health_wire import (
    CoreHealth,
    CoreReply,
    MarketUpdate,
    SnapshotReply,
    SnapshotRequest,
    Subscribed,
    SubscribeRequest,
    decode_reply,
    encode_request,
    frame_length,
)
from trader_domain.market_models import BookTop, DataSource, StreamHost

FIRST_UPDATE: Final = 11_781_076_673_682
SECOND_UPDATE: Final = 11_781_077_016_503
FIRST_EVENT_MS: Final = 1_791_619_656_426
SECOND_EVENT_MS: Final = 1_791_619_661_438
NETWORK_BOUND_S: Final = 10
CONTROL_POLL_S: Final = 0.01
MAX_UPDATES: Final = 32
NATIVE_ALLOWED_UIDS: Final = frozenset({0, 1002, 1003})


async def _until(predicate: Callable[[], bool]) -> None:
    """Bound a condition on real transport progress; do not replace native clocks."""
    async with asyncio.timeout(NETWORK_BOUND_S):
        while not predicate():
            await asyncio.sleep(CONTROL_POLL_S)


async def _acknowledge(
    hosts: tuple[ScriptedWsServer, ScriptedWsServer],
    subscriptions: dict[ScriptedPeer, list[str]],
) -> None:
    """Reuse the existing exchange control oracle; emit no synthetic market row."""
    seen: dict[ScriptedPeer, int] = {}
    while True:
        for host in hosts:
            for peer in tuple(host.peers):
                position = seen.get(peer, 0)
                while position < len(peer.received):
                    message = peer.received[position]
                    assert isinstance(message, str)
                    response, names = control_reply(
                        json.loads(message), subscriptions.get(peer, [])
                    )
                    await peer.send_text(json.dumps(response))
                    subscriptions[peer] = names
                    position += 1
                    seen[peer] = position
        await asyncio.sleep(CONTROL_POLL_S)


async def _receive(reader: asyncio.StreamReader) -> CoreReply:
    async with asyncio.timeout(NETWORK_BOUND_S):
        header = await reader.readexactly(4)
        return decode_reply(header + await reader.readexactly(frame_length(header)))


async def _close_client(writer: asyncio.StreamWriter) -> None:
    writer.close()
    with suppress(ConnectionResetError):
        async with asyncio.timeout(NETWORK_BOUND_S):
            await writer.wait_closed()


def _assert_captured_top(top: BookTop, *, second: bool) -> None:
    """Literal oracle from existing weekend capture; no native producer computes it."""
    assert top.symbol == "BTCUSDT"
    assert top.source is DataSource.STREAM
    assert type(top.bid) is Decimal
    assert top.bid == Decimal("82784.30")
    assert top.ask == Decimal("82784.40")
    assert top.bid_qty == Decimal("10.880" if second else "10.565")
    assert top.ask_qty == Decimal("3.944" if second else "4.013")
    assert top.update_id == (SECOND_UPDATE if second else FIRST_UPDATE)
    assert top.event_ms == (SECOND_EVENT_MS if second else FIRST_EVENT_MS)
    assert top.tx_ms == (SECOND_EVENT_MS if second else FIRST_EVENT_MS)
    assert top.venue_tag == 1


async def _run_recorded_market_loopback(socket_dir: Path) -> None:
    """Actual-UID helper: UID1000 refusal; genuine0 separately proves public data.

    ROOT invokes this same frozen source under UID0. A UID1000 invocation cannot
    count as positive: it sends no IPC body and asserts EOF. The native captured
    book top still traverses the real TCP/decoder/hub before either Unix branch.
    """
    assert CORE_PEER_UIDS == NATIVE_ALLOWED_UIDS
    recording = load_recording("weekend").restricted(("BTCUSDT",))
    frames = tuple(
        frame
        for frame in recording.frames
        if frame.link == FSTREAM_PUBLIC
        and frame.stream == ALL_BOOK_TICKER
        and frame.symbol == "BTCUSDT"
    )
    first, second = frames[:2]
    assert (first.data["u"], second.data["u"]) == (FIRST_UPDATE, SECOND_UPDATE)
    assert (first.data["E"], second.data["E"]) == (FIRST_EVENT_MS, SECOND_EVENT_MS)
    hosts = (ScriptedWsServer(), ScriptedWsServer())
    subscriptions: dict[ScriptedPeer, list[str]] = {}
    clients: list[asyncio.StreamWriter] = []
    clock = SystemClock()
    uid = os.geteuid()
    allowed = uid in NATIVE_ALLOWED_UIDS
    delivered = 0
    positive = False
    with loopback_rig() as rest:
        serve_rest(rest)
        # The captured pre-window REST row cannot replace the later captured WS row.
        rest.futures.route(
            "/fapi/v1/ticker/bookTicker",
            fixed(json.dumps(recording.pre_rest[ContractVenue.USD_M]).encode("utf-8")),
        )
        await hosts[0].start()
        control: asyncio.Task[None] | None = None
        service: CoreServer | None = None
        try:
            await hosts[1].start()
            control = asyncio.create_task(_acknowledge(hosts, subscriptions))
            read = production_read_settings().model_copy(
                update={
                    "futures_origin": rest.futures.origin,
                    "spot_origin": rest.spot.origin,
                    "coin_m_origin": rest.coin_m.origin,
                }
            )
            wiring = BinanceMarketWiring(
                production_market_config(),
                read,
                stream_origins={
                    StreamHost.FSTREAM: hosts[0].origin,
                    StreamHost.DSTREAM: hosts[1].origin,
                },
                allow_plaintext_loopback=True,
            )
            async with wiring.runtime(clock) as runtime:
                hub = runtime.hub

                def state() -> CoreHealth:
                    return CoreHealth(
                        ts_utc_ns=clock.now_utc_ns(),
                        ts_mono_ns=clock.monotonic_ns(),
                        service_state="RUNNING",
                        store_state="NOT_OPEN",
                        vault_state="NOT_ASSESSED",
                        preflight_state="NOT_RUN",
                    )

                service = CoreServer(
                    hub, state, path=socket_dir / "core.sock", socket_gid=os.getegid()
                )
                await hub.start()
                try:
                    await _until(
                        lambda: any(
                            ALL_BOOK_TICKER in names
                            and peer.request.path == "/public/stream"
                            and peer in hosts[0].peers
                            for peer, names in subscriptions.items()
                        )
                    )
                    peer = next(
                        peer
                        for peer, names in subscriptions.items()
                        if peer in hosts[0].peers
                        and peer.request.path == "/public/stream"
                        and ALL_BOOK_TICKER in names
                    )
                    await peer.send_text(first.text)
                    delivered += 1

                    def first_arrived() -> bool:
                        value = hub.view.symbol("BTCUSDT")
                        return (
                            value is not None
                            and value.top is not None
                            and value.top.update_id == FIRST_UPDATE
                        )

                    await _until(first_arrived)
                    value = hub.view.symbol("BTCUSDT")
                    assert value is not None and value.top is not None
                    _assert_captured_top(value.top, second=False)
                    await service.start()
                    reader, writer = await asyncio.open_unix_connection(service.path)
                    clients.append(writer)
                    if not allowed:
                        # No frame/header/body is sent by an untrusted actual kernel UID.
                        async with asyncio.timeout(NETWORK_BOUND_S):
                            with suppress(ConnectionResetError):
                                assert await reader.read() == b""
                        assert uid not in {0, 1002, 1003}
                        if uid == 1000:
                            assert allowed is False
                    else:
                        writer.write(
                            encode_request(
                                SnapshotRequest(
                                    v=1,
                                    request_id="recorded-snapshot",
                                    verb="market.snapshot",
                                    symbols=("BTCUSDT",),
                                )
                            )
                        )
                        await writer.drain()
                        snapshot = await _receive(reader)
                        assert isinstance(snapshot, SnapshotReply)
                        assert len(snapshot.rows) == 1
                        original = snapshot.rows[0].snapshot
                        assert original is not None and original.top is not None
                        _assert_captured_top(original.top, second=False)
                        stream_reader, stream_writer = await asyncio.open_unix_connection(
                            service.path
                        )
                        clients.append(stream_writer)
                        stream_writer.write(
                            encode_request(
                                SubscribeRequest(
                                    v=1,
                                    request_id="recorded-stream",
                                    verb="market.subscribe",
                                    symbols=("BTCUSDT",),
                                )
                            )
                        )
                        await stream_writer.drain()
                        assert isinstance(await _receive(stream_reader), Subscribed)
                        await peer.send_text(second.text)
                        delivered += 1
                        last_sequence = 0
                        for _ in range(MAX_UPDATES):
                            update = await _receive(stream_reader)
                            assert isinstance(update, MarketUpdate)
                            assert update.sequence > last_sequence
                            last_sequence = update.sequence
                            if update.kind == "TOP" and update.row is not None:
                                current = update.row.snapshot
                                if (
                                    current is not None
                                    and current.top is not None
                                    and current.top.update_id == SECOND_UPDATE
                                ):
                                    _assert_captured_top(current.top, second=True)
                                    break
                        else:
                            raise AssertionError(
                                "captured TCP update never reached Unix subscriber"
                            )
                        # Publication replaces native snapshots; the first reply stays immutable.
                        _assert_captured_top(original.top, second=False)
                        positive = True
                finally:
                    for client in clients:
                        await _close_client(client)
                    await service.close()
            assert hub.live_tasks == 0
            assert service.active_clients == 0
            assert not service.path.exists()
        finally:
            if control is not None:
                control.cancel()
                await asyncio.gather(control, return_exceptions=True)
            if service is not None:
                await service.close()
            for host in hosts:
                await host.stop()
        requests = [*rest.futures.requests, *rest.coin_m.requests]
        assert requests
        assert {observed.method for observed in requests} == {"GET"}
        assert all(not observed.has_api_key_header for observed in requests)
        assert all(
            not {"signature", "timestamp", "recvWindow"} & set(observed.query)
            for observed in requests
        )
        assert rest.spot.requests == []
    for host in hosts:
        assert host.open_connections == 0
        assert all(peer.finished.is_set() for peer in host.peers)
    assert positive is allowed
    assert delivered == (2 if allowed else 1)
    logging.getLogger(__name__).info(
        "CORE-RECORDED-TCP-UNIX %s",
        json.dumps(
            {
                "actual_uid": uid,
                "allowed": allowed,
                "captured_frames_sent_over_tcp": delivered,
                "unix_positive_proven": positive,
                "timestamps_unchanged": [FIRST_EVENT_MS, SECOND_EVENT_MS],
            }
        ),
    )


def test_recorded_loopback_obeys_the_actual_kernel_uid(tmp_path: Path) -> None:
    asyncio.run(_run_recorded_market_loopback(tmp_path))
