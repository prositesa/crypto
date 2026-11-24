"""Closed three-role Core/Hub/Portal control; scripted exchange and CA are DATA.

The official outer courier alone selects the three literal roles. No production
configuration, credentials, vendor connection or trading owner is composed here.
Native identity admission is exercised unchanged. This is not PAPER/default or
production trust acceptance. All test-only waits share the functional constant.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import os
import socket
import ssl
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING, Literal, cast

import httpx2 as httpx
from starlette.routing import Mount

from tests.contract.transport.tls_material import loopback_names, make_ca, make_server_certificate
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.marketdata import hubrig
from tests.unit.marketdata.candlekit import KlineExchange, make_history_settings
from tests.unit.marketdata.hubkit import DSTREAM_MARKET, FSTREAM_MARKET
from tests.unit.marketdata.test_trade_display_owner import _HubDisplayRest, _hub_ticker_row
from trader.marketdata.session import MarketHub
from trader.marketdata.subscriptions import ConnectionKey
from trader.sys.service.server import CoreServer
from trader_dash import app as portal_app
from trader_dash import server as portal_server
from trader_dash.devices import create_portal_devices
from trader_dash.http_market_stream import PATH as STREAM_PATH
from trader_domain import health_wire as hw
from trader_domain import portal_pairing_wire as pw
from trader_domain.clock import SystemClock
from trader_domain.market_models import StreamKind, stream_host_for
from trader_domain.market_quality import DataState
from trader_domain.portal_devices import DEVICE_COOKIE_NAME, token_digest
from trader_domain.portal_security import PortalRequestPolicy

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from fastapi import FastAPI
    from uvicorn import Server

    from trader_domain.trade_display import TradeSymbolDetail

WAIT = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
HOST = "127.0.0.1"
PORT = 8443
ORIGIN = f"https://{HOST}:{PORT}"
CORE_PATH = Path("/run/trader-core/core.sock")
PAIR_PATH = Path("/run/trader-portal/pair.sock")
TLS_DIRECTORY = Path("/data/portal/tls")
SELECTED = "BTCUSD_PERP"
CONTROL_LIMIT = 32 * 1024
REPORT_FD = 4
CONTROL_FD = 5
OTHER_CONTROL_FD = 6


def _document(raw: bytes) -> dict[str, object]:
    def pairs(rows: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for name, value in rows:
            if name in result:
                raise ValueError("CONTROL_DUPLICATE_FIELD")
            result[name] = value
        return result

    value = json.loads(raw, object_pairs_hook=pairs)
    if type(value) is not dict:
        raise ValueError("CONTROL_OBJECT_REQUIRED")
    return cast("dict[str, object]", value)


@dataclass
class Channel:
    """One inherited test-only socketpair; no product request or authority flag."""

    reader: asyncio.StreamReader
    writer: asyncio.StreamWriter

    @classmethod
    async def inherited(cls, descriptor: int) -> Channel:
        peer = socket.socket(fileno=descriptor)
        peer.setblocking(False)  # noqa: FBT003 -- Native nonblocking socket API.
        try:
            reader, writer = await asyncio.open_connection(sock=peer, limit=CONTROL_LIMIT + 1)
        except BaseException:
            peer.close()
            raise
        return cls(reader, writer)

    async def receive(self) -> dict[str, object]:
        async with asyncio.timeout(WAIT):
            size = int.from_bytes(await self.reader.readexactly(4), "big")
            if not 0 < size <= CONTROL_LIMIT:
                raise ValueError("CONTROL_LENGTH_REFUSED")
            return _document(await self.reader.readexactly(size))

    async def send(self, value: dict[str, object]) -> None:
        body = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
        if not 0 < len(body) <= CONTROL_LIMIT:
            raise ValueError("CONTROL_LENGTH_REFUSED")
        async with asyncio.timeout(WAIT):
            self.writer.write(len(body).to_bytes(4, "big") + body)
            await self.writer.drain()

    async def request(self, command: str) -> dict[str, object]:
        await self.send({"command": command})
        return await self.receive()

    async def close(self) -> None:
        self.writer.close()
        async with asyncio.timeout(WAIT):
            await self.writer.wait_closed()


def _command(value: dict[str, object], allowed: frozenset[str]) -> str:
    if set(value) != {"command"} or type(value["command"]) is not str:
        raise ValueError("CONTROL_COMMAND_REFUSED")
    command = value["command"]
    if command not in allowed:
        raise ValueError("CONTROL_COMMAND_REFUSED")
    return command


def _health() -> hw.CoreHealth:
    clock = SystemClock()
    return hw.CoreHealth(
        ts_utc_ns=clock.now_utc_ns(),
        ts_mono_ns=clock.monotonic_ns(),
        service_state="RUNNING",
        store_state="UNVERIFIED",
        vault_state="KEY_MISSING",
        preflight_state="WARN",
        non_flat=None,
        last_protect_verified_ns=None,
    )


def _rig() -> hubrig.HubRig:
    rig = hubrig.make_hub(
        settings_overrides={"book_watch_symbols": ("BTCUSDT",)},
        history=make_history_settings(min_days=1),
    )
    rig.rest.klines = KlineExchange(rig.clock).fetch_klines
    rig.parts = replace(rig.parts, display_rest=_HubDisplayRest(rig))
    rig.hub = MarketHub(rig.parts, rig.config)
    return rig


def _status(rig: hubrig.HubRig, server: CoreServer) -> dict[str, object]:
    # Read the actual owners; never replace or populate a product registry.
    return {
        "clients": server.active_clients,
        "subscriptions": rig.hub._broker.subscriptions,  # -- Actual retirement observation.
        "borrows": len(rig.hub._trade_selections._borrows),  # -- Actual admitted handles only.
        "financial_watches": list(rig.hub.watched),
        "as_of_mono_ns": rig.clock.monotonic_ns(),
    }


async def _selected_data(rig: hubrig.HubRig) -> None:
    await rig.hold(12)
    record = rig.record(SELECTED)
    host = stream_host_for(record.venue, rig.settings.coinm_host)
    key = ConnectionKey(host, rig.parts.catalog.route_for(host, StreamKind.AGGREGATE_TRADE))
    stream = SELECTED.lower() + "@aggTrade"
    assert any(stream in peer.subscriptions for peer in rig.peers(key))
    rig.push(
        key,
        json.dumps(
            {
                "stream": stream,
                "data": {
                    "e": "aggTrade", "E": rig.now_ms, "T": rig.now_ms, "s": SELECTED,
                    "st": 2, "a": 50, "p": "20101.5", "q": "2", "f": 40,
                    "l": 41, "m": True,
                },
            }
        ),
    )
    await rig.driver.advance(1_000_000)
    detail = rig.hub.trade_detail(SELECTED)
    assert detail is not None
    assert detail.recent_trades[-1].trade.aggregate_id == 50
    assert detail.open_interest is not None
    assert detail.book is not None and detail.book.bids and detail.book.asks
    assert detail.closed_candles


async def core_role() -> dict[str, object]:  # noqa: PLR0915 -- One owned Hub/Core lifetime.
    """Actual UID1001 listener over the real Hub, never the previous DATA read port."""
    assert os.getresuid() == (1001,) * 3 and os.getresgid() == (1001,) * 3
    control = await Channel.inherited(CONTROL_FD)
    rig = _rig()
    server = CoreServer(rig.hub, _health, path=CORE_PATH, socket_gid=1004)
    started = False
    original_watches: tuple[str, ...] = ()
    try:
        await rig.boot()
        original_watches = rig.hub.watched
        assert original_watches == ("BTCUSDT",)
        await server.start()
        started = True
        page = rig.hub.trade_universe()
        assert page.rows and all(row.ticker24h is not None for row in page.rows)
        await control.send({"ready": True, "symbols": [row.record.symbol for row in page.rows]})
        while True:
            command = _command(
                await control.receive(),
                frozenset({"selected", "tick", "stale", "recover", "retired", "stop"}),
            )
            if command == "selected":
                await _selected_data(rig)
            elif command == "tick":
                for key, symbol, tag in (
                    (FSTREAM_MARKET, "ETHUSDT", 1), (DSTREAM_MARKET, SELECTED, 2)
                ):
                    row = _hub_ticker_row(rig, symbol, tag)
                    row["c"] = "20102.5"
                    rig.push(key, json.dumps({"stream": "!ticker@arr", "data": [row]}))
                await rig.driver.advance(1_000_000)
            elif command == "stale":
                # External DATA clock advances without a new observation. It is not router time.
                await rig.driver.stall(60_000_000_000)
            elif command == "recover":
                await rig.hold(12)
            elif command == "retired":
                async with asyncio.timeout(WAIT):
                    await asyncio.gather(*tuple(server._tasks))  # -- Join exact real Core workers after browser EOF/revocation.
                status = _status(rig, server)
                assert status["clients"] == status["subscriptions"] == status["borrows"] == 0
            assert rig.hub.watched == original_watches
            await control.send(_status(rig, server))
            if command == "stop":
                break
    finally:
        try:
            if started:
                await server.close()
        finally:
            try:
                await rig.hub.stop()
                assert rig.hub.live_tasks == 0 and rig.transport.live_sessions == ()
                assert not CORE_PATH.exists()  # noqa: ASYNC240 -- Bounded local retirement fact.
                assert rig.hub._broker.subscriptions == 0  # -- Actual closed queue owner.
                assert not rig.hub._trade_selections._borrows  # -- Actual closed borrow owner.
            finally:
                await control.close()
    return {"role": "core", "real_hub": True, "financial_watches_held": True, "retired": True}


@dataclass
class Portal:
    server: Server
    runtime: portal_app._Runtime
    application: FastAPI
    listener: socket.socket

    @classmethod
    async def start(cls) -> Portal:
        settings = portal_server.ServerSettings(HOST, PORT, CORE_PATH, TLS_DIRECTORY)
        policy = PortalRequestPolicy(f"{HOST}:{PORT}", (HOST,))
        application = portal_app.create_app(CORE_PATH, policy)
        mounted = [row.app for row in application.routes if isinstance(row, Mount)]
        assert len(mounted) == 1 and isinstance(mounted[0], portal_app._Runtime)
        runtime = mounted[0]
        server = portal_server.build_server(settings, application)
        assert server.config.ssl is not None
        assert server.config.ssl.minimum_version == ssl.TLSVersion.TLSv1_2
        assert server.config.proxy_headers is False and server.config.ws == "none"
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.setblocking(False)  # noqa: FBT003 -- Native nonblocking socket API.
        try:
            listener.bind((HOST, PORT))
            listener.listen(16)
            # Same concrete Uvicorn startup/shutdown as serve(); explicit startup is an event,
            # avoiding a guessed sleep or a busy poll of Server.started.
            server.lifespan = server.config.lifespan_class(server.config)
            async with asyncio.timeout(WAIT):
                await server.startup(sockets=[listener])
            assert server.started and not server.should_exit
        except BaseException:
            listener.close()
            await runtime.close()
            raise
        return cls(server, runtime, application, listener)

    async def close(self) -> None:
        try:
            async with asyncio.timeout(WAIT):
                await self.server.shutdown(sockets=[self.listener])
        finally:
            self.listener.close()
        assert not self.runtime._stream_operations  # -- Actual application owner retirement.
        assert self.runtime._cleanup is not None and self.runtime._cleanup.done()  # -- Actual joined cleanup.
        assert not PAIR_PATH.exists()  # noqa: ASYNC240 -- Bounded local retirement fact.


async def portal_role() -> dict[str, object]:
    assert os.getresuid() == (1002,) * 3 and os.getresgid() == (1002,) * 3
    control = await Channel.inherited(CONTROL_FD)
    portal: Portal | None = None
    try:
        custody = create_portal_devices(SystemClock())
        custody.close()
        TLS_DIRECTORY.mkdir(mode=0o700)  # noqa: ASYNC240 -- Fresh fixed test directory only.
        material = make_server_certificate(
            TLS_DIRECTORY, "portal-control", make_ca(TLS_DIRECTORY, "portal-control"), loopback_names()
        )
        material.cert_file.rename(TLS_DIRECTORY / "cert.pem")
        material.key_file.rename(TLS_DIRECTORY / "key.pem")
        (TLS_DIRECTORY / "cert.pem").chmod(0o600)
        (TLS_DIRECTORY / "key.pem").chmod(0o600)
        ca_pem = material.ca_file.read_text(encoding="ascii")
        portal = await Portal.start()
        await control.send({"ready": True, "test_ca_pem": ca_pem})
        restarts = 0
        while True:
            command = _command(await control.receive(), frozenset({"restart", "stop"}))
            await portal.close()
            portal = None
            if command == "stop":
                await control.send({"retired": True})
                break
            portal = await Portal.start()  # Existing durable custody; never create/reset after first open.
            restarts += 1
            await control.send({"ready": True, "restarts": restarts})
    finally:
        try:
            if portal is not None:
                await portal.close()
        finally:
            await control.close()
    return {"role": "portal", "actual_lifespan": True, "restarts": restarts, "retired": True}


async def _pair_request(request: pw.PairingRequest) -> pw.PairingReply:
    reader, writer = await asyncio.open_unix_connection(str(PAIR_PATH))
    try:
        async with asyncio.timeout(WAIT):
            writer.write(pw.encode_request(request))
            await writer.drain()
            writer.write_eof()
            header = await reader.readexactly(pw.FRAME_HEADER_BYTES)
            body = await reader.readexactly(pw.payload_size(header))
            assert await reader.read(1) == b""
            return pw.decode_reply(header + body)
    finally:
        writer.close()
        await writer.wait_closed()


async def _page(client: httpx.AsyncClient) -> tuple[str, ...]:
    symbols: list[str] = []
    after: str | None = None
    revision: int | None = None
    while True:
        params = {"limit": "2"}
        if after is not None:
            assert revision is not None
            params.update(after=after, revision=str(revision))
        response = await client.get("/api/v1/market/symbols", params=params)
        assert response.status_code == 200
        assert response.headers["cache-control"] == "no-store"
        page = hw.TradeUniverseReply.model_validate_json(response.content).page
        if revision is None:
            revision = page.revision
        assert page.revision == revision
        names = [row.record.symbol for row in page.rows]
        assert names and names == sorted(names)
        assert not set(names) & set(symbols)
        assert all(row.ticker24h is not None for row in page.rows)
        symbols.extend(names)
        if page.next_after is None:
            return tuple(symbols)
        assert page.next_after == names[-1]
        after = page.next_after


async def _detail(client: httpx.AsyncClient) -> TradeSymbolDetail:
    response = await client.get("/api/v1/market/snapshot", params={"symbol": SELECTED})
    assert response.status_code == 200
    detail = hw.TradeDetailReply.model_validate_json(response.content).detail
    assert detail is not None and detail.record.symbol == SELECTED
    return detail


async def _events(response: httpx.Response) -> AsyncIterator[tuple[str, bytes]]:
    kind: str | None = None
    body: bytes | None = None
    async for line in response.aiter_lines():
        if line.startswith("event: "):
            assert kind is None
            kind = line.removeprefix("event: ")
        elif line.startswith("data: "):
            assert body is None
            body = line.removeprefix("data: ").encode()
        elif line == "" and kind is not None and body is not None:
            yield kind, body
            kind = body = None
        elif line and not line.startswith(":"):
            raise ValueError("SSE_FRAME_REFUSED")


async def _assert_ticks(events: AsyncIterator[tuple[str, bytes]]) -> None:
    found: set[str] = set()
    last_sequence = 0
    last_counts = (0, 0, 0)
    async with asyncio.timeout(WAIT):
        async for kind, body in events:
            if kind == "trade.detail":
                hw.TradeDetailReply.model_validate_json(body)
                continue
            if kind == "market":
                update = hw.MarketUpdate.model_validate_json(body)
                sequence = update.sequence
                counts = (update.dropped, update.conflated, update.rejected)
            elif kind == "trade.ticker":
                payload = _document(body)
                symbol = payload["symbol"]
                ticker = payload["ticker24h"]
                assert type(ticker) is dict
                nested = ticker["ticker"]
                assert type(nested) is dict
                assert type(symbol) is str
                if symbol in {"ETHUSDT", SELECTED} and nested["last_price"] == "20102.5":
                    found.add(symbol)
                sequence = cast("int", payload["sequence"])
                counts = (cast("int", payload["dropped"]), cast("int", payload["conflated"]), cast("int", payload["rejected"]))
            else:
                raise AssertionError("UNEXPECTED_NATIVE_SSE_EVENT")
            assert sequence > last_sequence
            assert all(new >= old for new, old in zip(counts, last_counts, strict=True))
            last_sequence, last_counts = sequence, counts
            if found == {"ETHUSDT", SELECTED}:
                return
    raise AssertionError("NATIVE_ALL_TABLE_TICKERS_NOT_OBSERVED")


async def deploy_role() -> dict[str, object]:  # noqa: PLR0915 -- One paired HTTPS/SSE lifecycle.
    """Actual deploy pairing peer and certificate-verifying HTTPS client."""
    assert os.getresuid() == (1003,) * 3 and os.getresgid() == (1003,) * 3
    core = await Channel.inherited(CONTROL_FD)
    portal = await Channel.inherited(OTHER_CONTROL_FD)
    try:
        core_ready, portal_ready = await asyncio.gather(core.receive(), portal.receive())
        assert core_ready["ready"] is portal_ready["ready"] is True
        ca = portal_ready["test_ca_pem"]
        assert type(ca) is str
        trust = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        trust.load_verify_locations(cadata=ca)
        trust.minimum_version = ssl.TLSVersion.TLSv1_2
        async with httpx.AsyncClient(
            base_url=ORIGIN, verify=trust, trust_env=False, timeout=WAIT
        ) as client:
            health = await client.get("/healthz")
            assert health.status_code == 200 and health.content == b""
            assert health.headers["cache-control"] == "no-store"
            assert (await client.get("/api/v1/market/symbols")).status_code == 403
            assert (await client.get(STREAM_PATH, params={"symbols": SELECTED})).status_code == 403
            assert (await client.get("/healthz", headers={"Host": "foreign.invalid"})).status_code == 400
            issued = await _pair_request(pw.PairRequest(v=1, verb="pair"))
            assert isinstance(issued, pw.PairReply)
            headers = {"Origin": ORIGIN, "Content-Type": "application/json"}
            paired = await client.post("/api/v1/devices/pair", json={"code": issued.code}, headers=headers)
            assert paired.status_code == 200
            cookie = paired.headers["set-cookie"]
            assert all(part in cookie for part in ("HttpOnly", "Secure", "SameSite=Strict", "Path=/"))
            token = client.cookies[DEVICE_COOKIE_NAME]
            csrf = _document(paired.content)["csrf"]
            assert type(csrf) is str
            replay = await client.post("/api/v1/devices/pair", json={"code": issued.code}, headers=headers)
            assert replay.status_code == 403
            # A refusal before the optional Brain owner: no provider action is composed/called.
            denied = await client.post("/api/v1/brains/openai/disable", json={}, headers=headers)
            assert denied.status_code == 403
            wrong = {**headers, "X-Trader-CSRF": "invalid"}
            assert (await client.post("/api/v1/brains/openai/disable", json={}, headers=wrong)).status_code == 403
            assert list(await _page(client)) == core_ready["symbols"]
            assert (await _detail(client)).ticker24h is not None
            assert (await portal.request("restart"))["ready"] is True
            assert (await client.get("/api/v1/market/symbols")).status_code == 200
            async with client.stream("GET", STREAM_PATH, params={"symbols": SELECTED}) as stream:
                assert stream.status_code == 200
                assert stream.headers["content-type"].startswith("text/event-stream")
                events = _events(stream)
                async with asyncio.timeout(WAIT):
                    kind, body = await anext(events)
                assert kind == "trade.detail"  # Current retained read; no fabricated history backlog.
                hw.TradeDetailReply.model_validate_json(body)
                status = await core.request("selected")
                assert status["borrows"] == 1 and status["subscriptions"] == 2
                detail = await _detail(client)
                assert detail.book is not None and detail.closed_candles and detail.recent_trades
                await core.request("tick")
                await _assert_ticks(events)
                before = await _detail(client)
                assert before.ticker24h is not None
                assert before.verdict.state in (DataState.FRESH, DataState.QUIET)
                await core.request("stale")
                stale = await _detail(client)
                if stale.ticker24h is not None:
                    assert stale.ticker24h == before.ticker24h
                    assert stale.as_of_mono_ns - stale.ticker24h.received_mono_ns >= 60_000_000_000
                assert stale.verdict.state not in (DataState.FRESH, DataState.QUIET)
                assert not stale.verdict.gate_open
                await core.request("recover")
                assert (await client.get("/healthz")).status_code == 200
                revoked = await _pair_request(
                    pw.UnpairRequest(v=1, verb="unpair", device_digest=token_digest(token))
                )
                assert isinstance(revoked, pw.UnpairReply) and revoked.changed
                # A real durable revoke terminates an idle HTTPS stream. No market frame is needed.
                async with asyncio.timeout(WAIT):
                    with contextlib.suppress(httpx.RemoteProtocolError):
                        async for _kind, _body in events:
                            pass
            await core.request("retired")
            assert (await client.get("/api/v1/market/symbols")).status_code == 403
            await portal.request("restart")
            assert (await client.get("/api/v1/market/symbols")).status_code == 403
        assert (await portal.request("stop"))["retired"] is True
        await core.request("stop")
    finally:
        await asyncio.gather(core.close(), portal.close())
    return {
        "role": "deploy", "real_pair_peer": True, "verified_test_tls": True,
        "actual_all_table_and_selected": True, "stale_receipt_preserved": True,
        "revocation_survived_restart": True, "retired": True,
    }


async def run_role(role: Literal["core", "portal", "deploy"]) -> dict[str, object]:
    if role == "core":
        return await core_role()
    if role == "portal":
        return await portal_role()
    if role == "deploy":
        return await deploy_role()
    raise ValueError("CLOSED_ROLE_REQUIRED")
