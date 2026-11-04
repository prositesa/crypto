"""MV11 FakeBybit over actual loopback HTTP/TLS and WebSocket, driven by the product's own clients.

The REST rows run the MV7 ``BybitMarketClient`` over both real transports (plain and TLS, with the
retained throwaway CA); the stream row runs the MV7 topic catalog, the MV5 control encoder and the
MV7 frame decoder against a loopback ``/v5/public/linear`` session (DOC v5/ws/connect; LIVE
ws_control.json). No byte leaves 127.0.0.1.
"""

import asyncio
import http.client
import json
import ssl
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from websockets.asyncio.client import ClientConnection, connect
from websockets.exceptions import ConnectionClosed, InvalidStatus

from tests.contract.transport.tls_material import loopback_names, make_ca, make_server_certificate
from tests.contract.venue.bybit_server import BybitServer, BybitStreamServer
from tests.contract.venue.bybit_venue import QUERY_API, bybit_world
from tests.contract.venue.bybit_wire_facts import IDLE_CUT_NS, PUBLIC_LINEAR_PATH, signed_get
from trader.adapters.base.transport import PatternScrubber, TransportKind, create_transport
from trader.adapters.bybit.client import BybitReadClient
from trader.adapters.bybit.market_client import BybitMarketClient
from trader.adapters.bybit.settings import BybitReadSettings
from trader.adapters.bybit.stream_catalog import BybitTopic, TopicKind, plan_controls
from trader.adapters.bybit.stream_codec import BybitTickerEvent, decode_frame
from trader_domain.clock import SystemClock
from trader_domain.stream_seam import (
    ControlDialect,
    ControlMethod,
    DialectReply,
    DialectReplyKind,
    StreamControl,
    encode_control,
)

GUARD_S = 5.0


@pytest.mark.parametrize("secure", [False, True])
@pytest.mark.parametrize("kind", [TransportKind.STDLIB, TransportKind.HTTPX2])
def test_real_market_client_reads_the_fake_over_loopback(
    tmp_path: Path, secure: bool, kind: TransportKind
) -> None:
    venue, _ = bybit_world()
    material = make_server_certificate(
        tmp_path, "mv11-bybit", make_ca(tmp_path, "mv11-bybit"), loopback_names()
    )
    with BybitServer(venue, tls=material.server_context() if secure else None) as server:

        async def scenario() -> None:
            settings = BybitReadSettings(rest_origin=server.origin)
            clock = SystemClock()
            transport = create_transport(
                kind,
                settings.transport_settings(
                    trust_anchor_file=material.ca_file if secure else None,
                    allow_plaintext_loopback=True,
                ),
                clock,
                PatternScrubber(),
            )
            client = BybitMarketClient(
                BybitReadClient(
                    settings=settings, transport=transport, budget=settings.request_budget(clock)
                ),
                clock=clock,
            )
            try:
                assert await client.fetch_server_time() == venue.server_ms()
                listing = await client.fetch_listing()
                assert len(listing.instruments) + len(listing.excluded) == len(venue.instruments)
                assert (await client.fetch_ticker("BTCUSDT")).symbol == "BTCUSDT"
                assert len((await client.fetch_orderbook("BTCUSDT", 50)).bids) == 50
            finally:
                await transport.aclose()

        asyncio.run(scenario())
    assert [row.method for row in server.server.requests] == ["GET"] * 4
    assert [(row.phase, row.executed) for row in venue.log] == [("READ", False)] * 4


_FORBIDDEN_SENDS = (
    ("POST", "/v5/asset/transfer/inter-transfer"),
    ("PATCH", "/v5/asset/transfer/inter-transfer"),
    ("POST", "/V5/Asset/withdraw:create"),
    ("POST", "/v5/%61sset/withdraw/create"),
    ("PUT", "/v5/user/update-api"),
)
"""JSON-body writes; PATCH, a ':' in the path, capitals and a percent-encoded letter are wire
texts no BybitRequest admits, so they must reach the recorder before any parse."""


def test_raw_signed_read_and_forbidden_write_over_tls(tmp_path: Path) -> None:
    """DOC v5/guide headers over TLS; PLAN MV11 FORBIDDEN_CALLED for JSON-body asset/user writes."""
    venue, _ = bybit_world()
    material = make_server_certificate(
        tmp_path, "mv11-bybit-raw", make_ca(tmp_path, "mv11-bybit-raw"), loopback_names()
    )
    context = ssl.create_default_context(cafile=str(material.ca_file))
    with BybitServer(venue, tls=material.server_context()) as server:
        port = urlsplit(server.origin).port
        read = signed_get(QUERY_API, (), timestamp_ms=venue.server_ms())
        client = http.client.HTTPSConnection("127.0.0.1", port, timeout=3, context=context)
        try:
            client.request("GET", read.path, headers=dict(read.headers))
            response = client.getresponse()
            answer = json.loads(response.read(65536))
            assert (response.status, answer["retCode"]) == (200, 0)
            assert answer["result"]["apiKey"] == read.header("X-BAPI-API-KEY")
            assert response.getheader("X-Bapi-Limit") == "10"
        finally:
            client.close()
        for method, path in _FORBIDDEN_SENDS:
            client = http.client.HTTPSConnection("127.0.0.1", port, timeout=3, context=context)
            try:
                client.request(
                    method,
                    path,
                    body=b'{"coin":"USDT","amount":"1"}',
                    headers={"Content-Type": "application/json"},
                )
                response = client.getresponse()
                assert (response.status, response.read(65536)) == (405, b"")
            finally:
                client.close()
    assert [(row.method, row.path, row.phase, row.executed) for row in venue.log] == [
        ("GET", QUERY_API, "READ", False),
        *((method, path, "FORBIDDEN_CALLED", False) for method, path in _FORBIDDEN_SENDS),
    ]


@pytest.mark.parametrize("secure", [False, True])
def test_public_stream_over_loopback_websocket(tmp_path: Path, secure: bool) -> None:
    """Subscribe, snapshot, delta, ping/pong and the 10-minute idle cut, with the real codec."""
    venue, clock = bybit_world()
    material = make_server_certificate(
        tmp_path, "mv11-bybit-ws", make_ca(tmp_path, "mv11-bybit-ws"), loopback_names()
    )
    context = ssl.create_default_context(cafile=str(material.ca_file)) if secure else None

    async def receive(socket: ClientConnection) -> object:
        async with asyncio.timeout(GUARD_S):
            text = await socket.recv()
        assert isinstance(text, str)
        return decode_frame(text)

    async def scenario() -> None:
        server = BybitStreamServer(venue, tls=material if secure else None)
        await server.start()
        try:
            async with connect(
                server.origin + PUBLIC_LINEAR_PATH,
                ssl=context,
                compression=None,
                ping_interval=None,
            ) as socket:
                (control,) = plan_controls(
                    [BybitTopic(TopicKind.TICKERS, "BTCUSDT").name], first_request_id=1
                )
                await socket.send(encode_control(control))
                ack = await receive(socket)
                assert isinstance(ack, DialectReply)
                assert (ack.kind, ack.request_id) == (DialectReplyKind.ACK, 1)
                snapshot = await receive(socket)
                assert isinstance(snapshot, BybitTickerEvent)
                venue.publish_ticker("BTCUSDT", {"bid1Price": "82266.00"})
                await server.pump()
                delta = await receive(socket)
                assert isinstance(delta, BybitTickerEvent)
                assert set(delta.fields) == {"bid_price"}
                ping = StreamControl(ControlMethod.PING, (), 2, ControlDialect.BYBIT)
                await socket.send(encode_control(ping))
                pong = await receive(socket)
                assert isinstance(pong, DialectReply)
                assert pong.kind is DialectReplyKind.PONG
                clock.advance_ns(IDLE_CUT_NS)
                await server.pump()
                with pytest.raises(ConnectionClosed):
                    await receive(socket)
        finally:
            await server.stop()

    asyncio.run(scenario())
    (session,) = venue.streams
    assert (session.closed, session.close_code) == (True, 1000)


def test_stream_refuses_any_other_route() -> None:
    venue, _ = bybit_world()

    async def scenario() -> None:
        server = BybitStreamServer(venue)
        await server.start()
        try:
            with pytest.raises(InvalidStatus):
                async with asyncio.timeout(GUARD_S):
                    await connect(server.origin + "/v5/private", compression=None)
        finally:
            await server.stop()
        assert server.refused_paths == ["/v5/private"]

    asyncio.run(scenario())
    assert venue.streams == []
