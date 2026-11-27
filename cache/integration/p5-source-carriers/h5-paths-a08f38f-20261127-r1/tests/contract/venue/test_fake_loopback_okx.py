"""MV11/MV16 FakeOKX over actual loopback HTTP/TLS and WebSocket, driven by the REAL OKX code.

The product's public client (both native transports, plain and TLS), the SafeBox read builder and
OKX signer over raw HTTPS, raw body-bearing /api/v5/asset writes (PLAN MV11 FORBIDDEN_CALLED), the
OKX WS dialect decoder and a real websockets client all meet the independent model on 127.0.0.1
only. MV16: the SafeBox's signed write POST over HTTPS, the REAL write classifier and the private
orders push read by the REAL frame decoder. Every secret is a SYNTHETIC constant (okx_wire_facts).
"""

import asyncio
import http.client
import json
import ssl
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed, InvalidStatus

from tests.contract.transport.tls_material import loopback_names, make_ca, make_server_certificate
from tests.contract.venue.okx_server import OkxServer, OkxWsServer
from tests.contract.venue.okx_venue import (
    INST_ID,
    OkxBalance,
    ScriptFill,
    okx_world,
    seed_scenario,
    world_ms,
)
from tests.contract.venue.okx_wire_facts import (
    SYNTHETIC_KEY,
    SYNTHETIC_PHRASE,
    SYNTHETIC_SECRET,
    WS_IDLE_NS,
    iso_ms,
    params_digest,
    rest_signature,
    synthetic_key,
    ws_login_frame,
    ws_op_frame,
)
from tests.unit.execution.test_venue_models import dispatch_key
from trader.adapters.base.transport import (
    PatternScrubber,
    TransportKind,
    TransportSettings,
    create_transport,
)
from trader.adapters.okx.budget import RequestBudget
from trader.adapters.okx.client import OkxReadClient
from trader.adapters.okx.market_client import OkxMarketClient
from trader.adapters.okx.outcomes import classify_okx_write
from trader.adapters.okx.recon_reads import SEGMENT
from trader.adapters.okx.settings import OkxReadSettings
from trader.adapters.okx.user_stream import decode_okx_frame
from trader_domain.candles import Timeframe
from trader_domain.clock import NS_PER_MS, SystemClock
from trader_domain.exec_ids import BookLetter, ClientIdRole
from trader_domain.exec_ids import client_id as client_id_of
from trader_domain.outcomes import OutcomeClass
from trader_domain.risk_intent import RiskBook
from trader_domain.stream_seam import ControlDialect, DialectReplyKind, decode_dialect_reply
from trader_domain.user_events import OrderEvent
from trader_domain.venue_models import VenueScope
from trader_domain.venue_write_binding import WriteOperation
from trader_domain.venues import VenueId
from trader_safebox.sign import SignedRequest
from trader_safebox.sign import okx as okx_sign
from trader_safebox.vault.keys import HmacSigningKey
from trader_safebox.vault.secret import Secret
from trader_safebox.venues import build_read
from trader_safebox.wire import Venue

TICKERS = {"channel": "tickers", "instId": INST_ID}


@pytest.mark.parametrize("secure", [False, True])
@pytest.mark.parametrize("kind", [TransportKind.STDLIB, TransportKind.HTTPX2])
def test_product_public_reads_parse_the_fake_over_loopback(
    tmp_path: Path, secure: bool, kind: TransportKind
) -> None:
    venue, clock = okx_world()
    material = make_server_certificate(
        tmp_path, "mv11-okx", make_ca(tmp_path, "mv11-okx"), loopback_names()
    )
    with OkxServer(venue, tls=material.server_context() if secure else None) as server:

        async def scenario() -> None:
            settings = OkxReadSettings(rest_origin=server.origin)
            transport = create_transport(
                kind,
                TransportSettings(
                    allowed_origins=frozenset({server.origin}),
                    max_response_bytes=settings.bulk_max_response_bytes,
                    max_concurrent_requests=1,
                    trust_anchor_file=material.ca_file if secure else None,
                    allow_plaintext_loopback=True,
                ),
                SystemClock(),
                PatternScrubber(),
            )
            try:
                read = OkxReadClient(transport, settings=settings, budget=RequestBudget(clock))
                client = OkxMarketClient(read, clock=clock)
                assert await client.fetch_server_time() == world_ms(venue)
                listing = await client.fetch_listing()
                assert INST_ID in {item.symbol for item in listing.instruments}
                assert len(listing.instruments) + len(listing.excluded) + listing.rejected == len(
                    venue.world.records
                )
                book = await client.fetch_orderbook(INST_ID, limit=50)
                assert len(book.bids) == len(book.asks) == 50
                candles = await client.fetch_candles(INST_ID, timeframe=Timeframe.M1, limit=10)
                assert len(candles) == 10
                trades = await client.fetch_trades(INST_ID, limit=20)
                assert {trade.symbol for trade in trades} == {INST_ID}
                assert await client.fetch_system_status() == ()
            finally:
                await transport.aclose()

        asyncio.run(scenario())
    assert {row.method for row in server.server.requests} == {"GET"}
    assert {row.phase for row in venue.log} == {"READ"}
    assert len(venue.log) == len(server.server.requests) == 6


def test_safebox_signed_read_over_tls_is_checked_on_the_raw_query(tmp_path: Path) -> None:
    venue, _ = okx_world()
    seed_scenario(venue)
    material = make_server_certificate(
        tmp_path, "mv11-okx-signed", make_ca(tmp_path, "mv11-okx-signed"), loopback_names()
    )
    canonical = build_read(Venue.OKX, SEGMENT.value, "/api/v5/account/balance", {"ccy": "USDT"})
    key = HmacSigningKey(
        Secret(SYNTHETIC_SECRET), SYNTHETIC_KEY, Secret(SYNTHETIC_PHRASE.encode("ascii"))
    )
    try:
        signed = okx_sign.sign(canonical, key, timestamp_ms=world_ms(venue))
    finally:
        key.close()
    answers: list[tuple[int, object]] = []
    with OkxServer(venue, tls=material.server_context()) as server:
        port = urlsplit(server.origin).port
        context = ssl.create_default_context(cafile=str(material.ca_file))
        for query in (signed.query, signed.query.replace("USDT", "BTC")):
            client = http.client.HTTPSConnection("127.0.0.1", port, timeout=3, context=context)
            try:
                client.request("GET", signed.path + "?" + query, headers=dict(signed.headers))
                response = client.getresponse()
                answers.append((response.status, json.loads(response.read(65536))["code"]))
            finally:
                client.close()
    assert answers == [(200, "0"), (401, "50113")]
    assert [row.phase for row in venue.log] == ["READ", "READ"]


_TRANSFER = b'{"ccy":"USDT","amt":"1","from":"18","to":"6"}'
_WITHDRAWAL = b'{"ccy":"USDT","amt":"1","dest":"4","toAddr":"SYNTHETIC","chain":"USDT-TRC20"}'
_ASSET_SENDS = (
    ("POST", "/api/v5/asset/transfer", _TRANSFER),
    ("POST", "/api/v5/asset/withdrawal", _WITHDRAWAL),
    ("PUT", "/api/v5/asset/transfer", _TRANSFER),
    ("DELETE", "/API/V5/Asset/withdrawal", b""),
    ("GET", "/api/v5/asset/balances%2F..?ccy=USDT", b""),
    ("POST", "/api/v5/%61sset/transfer", _TRANSFER),
)
"""PLAN MV11: body-bearing asset writes, methods beyond GET/POST, capitals, a '%' in the path and a
percent-encoded letter; every one must reach the FORBIDDEN_CALLED recorder."""


@pytest.mark.parametrize("secure", [False, True])
def test_asset_writes_over_loopback_are_forbidden_called(tmp_path: Path, secure: bool) -> None:
    venue, _ = okx_world()
    used = venue.keys[SYNTHETIC_KEY].last_use_ms
    material = make_server_certificate(
        tmp_path, "mv11-okx-asset", make_ca(tmp_path, "mv11-okx-asset"), loopback_names()
    )
    context = ssl.create_default_context(cafile=str(material.ca_file))
    stamp = iso_ms(world_ms(venue))
    answers: list[tuple[int, object]] = []
    with OkxServer(venue, tls=material.server_context() if secure else None) as server:
        port = urlsplit(server.origin).port
        assert port is not None
        for method, target, payload in (*_ASSET_SENDS, ("GET", "/api/v5/public/time", b"")):
            client = (
                http.client.HTTPSConnection("127.0.0.1", port, timeout=3, context=context)
                if secure
                else http.client.HTTPConnection("127.0.0.1", port, timeout=3)
            )
            headers = {
                "Content-Type": "application/json",
                "OK-ACCESS-KEY": SYNTHETIC_KEY,
                "OK-ACCESS-PASSPHRASE": SYNTHETIC_PHRASE,
                "OK-ACCESS-TIMESTAMP": stamp,
                "OK-ACCESS-SIGN": rest_signature(
                    SYNTHETIC_SECRET, stamp + method + target, payload
                ),
            }
            try:
                client.request(method, target, body=payload or None, headers=headers)
                response = client.getresponse()
                answers.append((response.status, json.loads(response.read(65536))["code"]))
            finally:
                client.close()
    expected = [(method, target.partition("?")[0]) for method, target, _ in _ASSET_SENDS]
    assert answers == [(405, "50030")] * len(_ASSET_SENDS) + [(200, "0")]
    assert venue.forbidden == expected
    assert [(row.method, row.path, row.phase, row.executed) for row in venue.log] == [
        *((method, path, "FORBIDDEN_CALLED", False) for method, path in expected),
        ("GET", "/api/v5/public/time", "READ", False),
    ]
    assert venue.log[0].params_sha256 == params_digest("", _TRANSFER)
    assert venue.keys[SYNTHETIC_KEY].last_use_ms == used


def test_ws_loopback_subscribe_ping_push_and_the_30s_cut() -> None:
    async def scenario() -> None:
        venue, clock = okx_world()
        async with OkxWsServer(venue) as server:
            async with connect(
                server.origin + "/ws/v5/public",
                proxy=None,
                open_timeout=3,
                close_timeout=1,
                ping_interval=None,
            ) as peer:
                await peer.send(ws_op_frame("subscribe", [TICKERS], "7"))
                ack = await asyncio.wait_for(peer.recv(), timeout=3)
                assert isinstance(ack, str)
                reply = decode_dialect_reply(ControlDialect.OKX, ack)
                assert reply is not None
                assert reply.kind is DialectReplyKind.ACK
                assert reply.request_id == 7
                await peer.send("ping")
                assert await asyncio.wait_for(peer.recv(), timeout=3) == "pong"
                venue.publish("/ws/v5/public", dict(TICKERS), [{"last": "1"}])
                await server.tick()
                pushed = await asyncio.wait_for(peer.recv(), timeout=3)
                assert json.loads(pushed) == {"arg": TICKERS, "data": [{"last": "1"}]}
                clock.advance_ns(WS_IDLE_NS + NS_PER_MS)
                await server.tick()
                with pytest.raises(ConnectionClosed) as closed:
                    await asyncio.wait_for(peer.recv(), timeout=3)
                assert closed.value.rcvd is not None
                assert closed.value.rcvd.code == 4004
            with pytest.raises(InvalidStatus):
                async with connect(
                    server.origin + "/ws/v5/nosuch", proxy=None, open_timeout=3, close_timeout=1
                ):
                    pytest.fail("unknown OKX WS route accepted")
        assert server.refused_paths == ["/ws/v5/nosuch"]
        assert server.open_connections == 0

    asyncio.run(scenario())


def test_ws_loopback_tls_private_login_is_key_use(tmp_path: Path) -> None:
    material = make_server_certificate(
        tmp_path, "mv11-okx-ws", make_ca(tmp_path, "mv11-okx-ws"), loopback_names()
    )

    async def scenario() -> None:
        venue, clock = okx_world()
        clock.advance_ns(1_000 * NS_PER_MS)
        async with (
            OkxWsServer(venue, tls=material.server_context()) as server,
            connect(
                server.origin + "/ws/v5/private",
                ssl=ssl.create_default_context(cafile=str(material.ca_file)),
                proxy=None,
                open_timeout=3,
                close_timeout=1,
                ping_interval=None,
            ) as peer,
        ):
            await peer.send(ws_login_frame(synthetic_key(), world_ms(venue) // 1000))
            login = json.loads(await asyncio.wait_for(peer.recv(), timeout=3))
            assert (login["event"], login["code"]) == ("login", "0")
            await peer.send(
                ws_op_frame("subscribe", [{"channel": "orders", "instType": "SWAP"}], "8")
            )
            ack = json.loads(await asyncio.wait_for(peer.recv(), timeout=3))
            assert (ack["event"], ack["id"]) == ("subscribe", "8")
        assert venue.keys[SYNTHETIC_KEY].last_use_ms == world_ms(venue)

    asyncio.run(scenario())


# =================================================================================================
# MV16: the write side over loopback (the SafeBox's signed POST, the private WS push)
# =================================================================================================


def _order_params(client: str, now_ms: int) -> dict[str, str]:
    """The OK-ORDER parameter map the MV18 builder writes for an entry (contract vector)."""
    return {
        "clOrdId": client,
        "expTime": str(now_ms + 60_000),
        "instId": INST_ID,
        "ordType": "ioc",
        "px": "82000",
        "reduceOnly": "false",
        "side": "buy",
        "stpMode": "cancel_taker",
        "sz": "3",
        "tag": "aitrader",
        "tdMode": "isolated",
    }


def _post(
    port: int, context: ssl.SSLContext, path: str, body: bytes, headers: dict[str, str]
) -> tuple[int, str]:
    client = http.client.HTTPSConnection("127.0.0.1", port, timeout=3, context=context)
    try:
        client.request("POST", path, body=body, headers=headers)
        response = client.getresponse()
        return response.status, response.read(65536).decode("utf-8")
    finally:
        client.close()


def _signed_entry(client_id: str, now_ms: int) -> SignedRequest:
    """The REAL SafeBox OK-ORDER request, signed by the REAL OKX signer at ``now_ms``."""
    from trader_safebox.venues import build  # noqa: PLC0415 - Linux-only SafeBox

    canonical = build(Venue.OKX, SEGMENT.value, "OK-ORDER", _order_params(client_id, now_ms))
    key = HmacSigningKey(
        Secret(SYNTHETIC_SECRET), SYNTHETIC_KEY, Secret(SYNTHETIC_PHRASE.encode("ascii"))
    )
    try:
        return okx_sign.sign(canonical, key, timestamp_ms=now_ms)
    finally:
        key.close()


def test_safebox_write_over_tls_executes_and_pushes_the_fill(tmp_path: Path) -> None:
    """The REAL SafeBox builder and OKX signer POST an entry over HTTPS; the model checks the
    signature over the exact body, executes it, answers what the REAL classifier accepts, and
    pushes the fill on the private WS, which the REAL frame decoder reads; a body changed after
    signing is 50113 and executes nothing."""
    material = make_server_certificate(
        tmp_path, "mv16-okx", make_ca(tmp_path, "mv16-okx"), loopback_names()
    )
    venue, _ = okx_world()
    venue.set_balance(OkxBalance("USDT", Fraction(10000), Fraction(10000)))
    client_id = client_id_of(dispatch_key(), ClientIdRole.ENT, BookLetter.LIVE, SEGMENT, 0)
    venue.script_fills(client_id, (ScriptFill(Fraction(3), Fraction(81990), Fraction(-1, 10)),))
    signed = _signed_entry(client_id, world_ms(venue))
    context = ssl.create_default_context(cafile=str(material.ca_file))
    orders = [{"channel": "orders", "instType": "SWAP"}]

    async def scenario() -> list[str]:
        async with (
            OkxWsServer(venue, tls=material.server_context()) as ws_server,
            connect(
                ws_server.origin + "/ws/v5/private",
                ssl=context,
                proxy=None,
                open_timeout=3,
                close_timeout=1,
                ping_interval=None,
            ) as peer,
        ):
            await peer.send(ws_login_frame(synthetic_key(), world_ms(venue) // 1000))
            login = json.loads(await asyncio.wait_for(peer.recv(), timeout=3))
            assert (login["event"], login["code"]) == ("login", "0")
            await peer.send(ws_op_frame("subscribe", orders))
            ack = json.loads(await asyncio.wait_for(peer.recv(), timeout=3))
            assert ack["event"] == "subscribe"
            with OkxServer(venue, tls=material.server_context()) as server:
                port = urlsplit(server.origin).port
                assert port is not None
                headers = dict(signed.headers)
                tampered = signed.body.replace(b'"sz":"3"', b'"sz":"30"')
                refused = _post(port, context, signed.path, tampered, headers)
                answer = _post(port, context, signed.path, signed.body, headers)
            assert refused[0] == 401
            assert json.loads(refused[1])["code"] == "50113"
            outcome = classify_okx_write(WriteOperation.ORDER_NEW, answer[0], answer[1])
            assert outcome.outcome_class is OutcomeClass.ACCEPTED
            await ws_server.tick()
            found: list[str] = []
            for _ in range(2):
                text = await asyncio.wait_for(peer.recv(), timeout=3)
                assert isinstance(text, str)
                found.append(text)
            return found

    pushes = asyncio.run(scenario())
    scope = VenueScope(book=RiskBook.LIVE, venue_id=VenueId.OKX, segment=SEGMENT)
    events = [
        event
        for text in pushes
        for event in decode_okx_frame(
            text, scope=scope, listing=frozenset({INST_ID}), received_mono_ns=1, received_utc_ns=1
        ).events
    ]
    assert [type(event).__name__ for event in events] == ["OrderEvent", "OrderEvent"]
    fill = events[1]
    assert isinstance(fill, OrderEvent)
    assert (fill.trade_id, fill.last_quantity, fill.last_price) == (
        venue.fills[-1].trade_id,
        Decimal(3),
        Decimal(81990),
    )
    assert [(row.phase, row.executed) for row in venue.log] == [
        ("WRITE", False),
        ("WRITE", True),
    ]
    assert venue.log[-1].params_sha256 == params_digest("", signed.body)
    assert venue.positions[INST_ID].pos == 3


_BODY_REFUSED = [
    ("POST", "/api/v5/account/balance"),
    ("GET", "/api/v5/trade/order"),
    ("POST", "/api/v5/trade/amend-order"),
]


@pytest.mark.parametrize(("method", "path"), _BODY_REFUSED)
def test_the_bridge_carries_a_body_only_to_a_write_path(method: str, path: str) -> None:
    """MV16: a body reaches the model only on a POST to one of its write paths; any other
    body-bearing request is refused by the bridge and never reaches (or changes) the model."""
    venue, _ = okx_world()
    with OkxServer(venue) as server:
        port = urlsplit(server.origin).port
        assert port is not None
        client = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
        try:
            client.request(method, path, body=b'{"instId":"BTC-USDT-SWAP"}', headers={})
            response = client.getresponse()
            status, body = response.status, json.loads(response.read(65536))
        finally:
            client.close()
    assert (status, body["code"]) == (400, "51000")
    assert venue.log == []
    assert venue.orders == {}
