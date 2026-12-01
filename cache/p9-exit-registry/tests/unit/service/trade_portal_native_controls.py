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
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Literal, cast

import httpx2 as httpx
from pydantic import TypeAdapter
from starlette.routing import Mount

from tests.contract.transport.tls_material import loopback_names, make_ca, make_server_certificate
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.binance_read.scripted import response
from tests.unit.domain.market_support import FETCHED_UTC_NS
from tests.unit.marketdata import hubrig
from tests.unit.marketdata.candlekit import KlineExchange, make_history_settings
from tests.unit.marketdata.hubkit import (
    ALL_KEYS,
    DSTREAM_MARKET,
    FSTREAM_MARKET,
    ORIGINS,
    FixedJitter,
    LoggingTransport,
    RecordingSink,
    VirtualWaiter,
    target_of,
)
from tests.unit.marketdata.owned_clock_support import (
    COIN_M_ORIGIN,
    FUTURES_ORIGIN,
    OwnedTestClock,
    RestFactsTransport,
)
from tests.unit.marketdata.support import (
    NOW,
    RecordingMarketSourceWriter,
    make_policy,
    make_settings,
)
from tests.unit.marketdata.test_trade_display_owner import _hub_ticker_row
from trader.adapters.base.transport import Deadlines, HttpRequest, HttpResponse
from trader.adapters.binance import BinanceReadSettings
from trader.adapters.binance.adapter import default_budgets
from trader.adapters.binance.endpoints import SYMBOL_PARAM, HostKind
from trader.adapters.binance.market_endpoints import (
    trade_open_interest_endpoint,
    trade_ticker24h_endpoint,
)
from trader.adapters.binance.parse_stream import BinanceStreamDecoder
from trader.adapters.binance.stream_names import BinanceStreamCatalog
from trader.admin.ctl.clock_service import BinanceClockBundle
from trader.marketdata.session import HubConfig, HubParts, MarketHub
from trader.marketdata.subscriptions import ConnectionKey
from trader.sys.service.server import CoreServer
from trader_dash import app as portal_app
from trader_dash import server as portal_server
from trader_dash.devices import open_portal_devices
from trader_dash.http_market_stream import PATH as STREAM_PATH
from trader_domain import health_wire as hw
from trader_domain import portal_pairing_wire as pw
from trader_domain import trade_display as td
from trader_domain.clock import ClockOffsetPolicy, ManualClock, SystemClock
from trader_domain.contract_family import ContractVenue
from trader_domain.market_models import StreamKind, stream_host_for
from trader_domain.market_quality import DataState
from trader_domain.portal_devices import DEVICE_COOKIE_NAME, token_digest
from trader_domain.portal_security import PortalRequestPolicy

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Awaitable, Callable, Sequence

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
_TICKER = TypeAdapter(td.TradeDisplayChange)


def ticker_payload(symbol: str) -> dict[str, object]:
    return {
        "symbol": symbol,
        "pair": "BTCUSD",
        "priceChange": "100.5",
        "priceChangePercent": "0.5",
        "weightedAvgPrice": "19950.25",
        "lastPrice": "20100.5",
        "lastQty": "2",
        "openPrice": "20000",
        "highPrice": "20200",
        "lowPrice": "19800",
        "volume": "1000",
        "quoteVolume": "20000000",
        "baseVolume": "7.25",
        "openTime": 1_789_913_600_000,
        "closeTime": 1_790_000_000_000,
        "firstId": 40,
        "lastId": 80,
        "count": 41,
        "newExchangeField": "ignored",
    }


async def _retire(
    operations: Sequence[Callable[[], Awaitable[object]]], primary: BaseException | None
) -> None:
    """Join every actual owner, retaining the initiating failure and cancellation."""

    async def collect() -> list[BaseException]:
        failures: list[BaseException] = []
        for operation in operations:
            try:
                async with asyncio.timeout(WAIT):
                    await operation()
            except BaseException as error:  # noqa: BLE001 -- Attempt all owned cleanup, preserve cancellation.
                failures.append(error)
        return failures

    owned = asyncio.create_task(collect())
    while not owned.done():
        try:
            await asyncio.shield(owned)
        except asyncio.CancelledError as error:
            if primary is None:
                primary = error
    failures = owned.result()
    if failures:
        secondary = BaseExceptionGroup("native control retirement", failures)
        if primary is not None:
            primary.add_note("NATIVE_CONTROL_RETIREMENT_UNCONFIRMED")
            raise primary from secondary
        raise secondary
    if primary is not None and isinstance(primary, asyncio.CancelledError):
        raise primary


def _document(raw: bytes) -> dict[str, object]:
    def pairs(rows: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for name, value in rows:
            if name in result:
                raise ValueError("CONTROL_DUPLICATE_FIELD")
            result[name] = value
        return result

    def constant(_value: str) -> object:
        raise ValueError("CONTROL_NONFINITE_REFUSED")

    value = json.loads(raw, object_pairs_hook=pairs, parse_constant=constant)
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


def _health(rig: hubrig.HubRig) -> hw.CoreHealth:
    assert rig.hub.running
    assert rig.hub.diagnostics().crash_count == 0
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


class MarketHTTPData(RestFactsTransport):
    """Declared raw response bytes below one actual shared unsigned ReadClient."""

    def __init__(self, rest: hubrig.FakeMarketRest) -> None:
        super().__init__(rest)
        self.facts = rest
        self.display_paths: list[str] = []

    async def send(self, request: HttpRequest, deadlines: Deadlines) -> HttpResponse:
        assert request.method.value == "GET"
        assert request.origin in {FUTURES_ORIGIN, COIN_M_ORIGIN}
        assert all(
            "api-key" not in name.lower() and "apikey" not in name.lower()
            for name, _value in request.headers
        )
        query = dict(request.query)
        assert all(type(value) is str for value in query.values())
        venue = ContractVenue.USD_M if request.origin == FUTURES_ORIGIN else ContractVenue.COIN_M
        payload: object
        if request.path == trade_ticker24h_endpoint(venue).path:
            assert not query
            await self.facts._enter("display_seed", venue)
            rows = []
            for record in self.facts.records(venue):
                if record.is_trading:
                    row = ticker_payload(record.symbol)
                    row.update(
                        pair=record.pair,
                        openTime=self.facts.clock.now_utc_ns() // 1_000_000 - 86_400_000,
                        closeTime=self.facts.clock.now_utc_ns() // 1_000_000,
                    )
                    rows.append(row)
            payload = rows
        elif request.path == trade_open_interest_endpoint(venue).path:
            assert set(query) == {SYMBOL_PARAM}
            symbol = cast("str", query[SYMBOL_PARAM])
            assert self.facts.record_of(symbol).venue is venue
            await self.facts._enter("display_interest", (venue, symbol))
            payload = {
                "symbol": symbol,
                "openInterest": "25.125",
                "time": self.facts.clock.now_utc_ns() // 1_000_000,
            }
        else:
            return await super().send(request, deadlines)
        self.display_paths.append(request.path)
        raw = response(payload)
        return HttpResponse(
            status=raw.status,
            reason=raw.reason,
            http_version=raw.http_version,
            headers=raw.headers,
            body=raw.body,
            elapsed_ms=raw.elapsed_ms,
            body_available_mono_ns=self.facts.clock.monotonic_ns(),
        )


def _rig() -> tuple[hubrig.HubRig, MarketHTTPData]:
    """The existing HubRig constructor graph, built once with a single actual bundle."""
    clock = ManualClock(FETCHED_UTC_NS, NOW)
    waiter = VirtualWaiter(clock)
    settings = make_settings(book_min_levels=3, book_watch_symbols=("BTCUSDT",))
    policy = make_policy()
    events: list[str] = []
    transport = LoggingTransport(clock, events)
    for key in ALL_KEYS:
        transport.endpoint(target_of(key))
    rest = hubrig.FakeMarketRest(clock, waiter, round_trip_ns=200_000_000, universe=None)
    rest.klines = KlineExchange(clock).fetch_klines
    http = MarketHTTPData(rest)
    read_settings = BinanceReadSettings(
        futures_origin=FUTURES_ORIGIN,
        coin_m_origin=COIN_M_ORIGIN,
        clock_policy=ClockOffsetPolicy(),
        sync_clock_on_connect=False,
    )
    budgets = default_budgets(read_settings, clock)
    assert budgets[HostKind.FUTURES] is budgets[HostKind.COIN_M]
    bundle = BinanceClockBundle(
        settings=read_settings, transport=http, clock=clock, budgets=budgets, states=(), ledgers=()
    )
    owned = OwnedTestClock(
        bundle.repository,
        bundle.repository.clock_source(),
        bundle.service,
        bundle.metered_rest,
        bundle.rtt_window,
    )
    sink = RecordingSink()
    parts = HubParts(
        transport=transport,
        catalog=BinanceStreamCatalog(),
        decoder=BinanceStreamDecoder(),
        rest=bundle.metered_rest,
        clock_service=bundle.service,
        clock=clock,
        waiter=waiter,
        jitter=FixedJitter(1.0),
        rate_sink=sink,
        source_writer=RecordingMarketSourceWriter(),
        display_rest=bundle.market,
    )
    config = HubConfig(
        settings=settings, policy=policy, origins=ORIGINS, history=make_history_settings(min_days=1)
    )
    return hubrig.HubRig(
        clock=clock,
        waiter=waiter,
        driver=hubrig.QuickDriver(clock, waiter),
        transport=transport,
        events=events,
        rest=rest,
        owned_clock=owned,
        hub=MarketHub(parts, config),
        settings=settings,
        policy=policy,
        sink=sink,
        parts=parts,
        config=config,
    ), http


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
                    "e": "aggTrade",
                    "E": rig.now_ms,
                    "T": rig.now_ms,
                    "s": SELECTED,
                    "st": 2,
                    "a": 50,
                    "p": "20101.5",
                    "q": "2",
                    "f": 40,
                    "l": 41,
                    "m": True,
                },
            }
        ),
    )
    await rig.driver.advance(1_000_000)
    detail = rig.hub.trade_detail(SELECTED)
    assert detail is not None
    assert detail.recent_trades[-1].trade.aggregate_id == 50
    assert detail.open_interest is not None
    assert detail.book is not None
    assert detail.book.bids
    assert detail.book.asks
    assert detail.closed_candles


async def _wrong_native_peer(path: Path, frame: bytes) -> None:
    """Use actual CoreUID1001, denied by both original peer allowsets."""
    reader, writer = await asyncio.open_unix_connection(str(path))
    try:
        try:
            async with asyncio.timeout(WAIT):
                writer.write(frame)
                await writer.drain()
                writer.write_eof()
                assert await reader.read(1) == b""
        except (ConnectionResetError, BrokenPipeError):
            pass  # Native denial can reset unread bytes; a reply is never accepted.
    finally:

        async def close() -> None:
            writer.close()
            with contextlib.suppress(ConnectionResetError, BrokenPipeError):
                await writer.wait_closed()

        await _retire((close,), sys.exception())


async def core_role() -> dict[str, object]:  # noqa: C901, PLR0915 -- Finite commands in one owned Hub/Core lifetime.
    """Actual UID1001 listener over the real Hub, never the previous DATA read port."""
    assert os.getresuid() == (1001,) * 3
    assert os.getresgid() == (1001,) * 3
    control = await Channel.inherited(CONTROL_FD)
    rig, http_data = _rig()
    server = CoreServer(rig.hub, lambda: _health(rig), path=CORE_PATH, socket_gid=1004)
    original_watches: tuple[str, ...] = ()
    restarts = 0
    try:
        await rig.boot()
        original_watches = rig.hub.watched
        assert original_watches == ("BTCUSDT",)
        await server.start()
        page = rig.hub.trade_universe()
        assert page.rows
        assert all(row.ticker24h is not None for row in page.rows)
        assert {
            trade_ticker24h_endpoint(venue).path
            for venue in (ContractVenue.USD_M, ContractVenue.COIN_M)
        }.issubset(http_data.display_paths)
        await control.send({"ready": True, "symbols": [row.record.symbol for row in page.rows]})
        while True:
            command = _command(
                await control.receive(),
                frozenset(
                    {
                        "selected",
                        "tick",
                        "stale",
                        "recover",
                        "retired",
                        "deny_pair_peer",
                        "deny_core_peer",
                        "restart",
                        "stop",
                    }
                ),
            )
            if command == "deny_pair_peer":
                await _wrong_native_peer(
                    PAIR_PATH, pw.encode_request(pw.PairRequest(v=1, verb="pair"))
                )
            elif command == "deny_core_peer":
                await _wrong_native_peer(
                    CORE_PATH,
                    hw.encode_request(hw.HealthRequest(v=1, request_id="denied", verb="health")),
                )
            elif command == "selected":
                await _selected_data(rig)
            elif command == "tick":
                for key, symbol, tag in (
                    (FSTREAM_MARKET, "ETHUSDT", 1),
                    (DSTREAM_MARKET, SELECTED, 2),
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
            elif command == "restart":
                await server.close()
                await rig.hub.stop()
                assert rig.hub.live_tasks == 0
                assert rig.transport.live_sessions == ()
                assert not CORE_PATH.exists()  # noqa: ASYNC240 -- Native listener retirement boundary.
                await rig.boot()
                server = CoreServer(rig.hub, lambda: _health(rig), path=CORE_PATH, socket_gid=1004)
                await server.start()
                restarts += 1
            elif command == "retired":
                async with asyncio.timeout(WAIT):
                    await asyncio.gather(
                        *tuple(server._tasks)
                    )  # -- Join exact real Core workers after browser EOF/revocation.
                status = _status(rig, server)
                assert status["clients"] == status["subscriptions"] == status["borrows"] == 0
            assert rig.hub.watched == original_watches
            await control.send(_status(rig, server))
            if command == "stop":
                break
    finally:

        async def stop_hub() -> None:
            await rig.hub.stop()
            assert rig.hub.live_tasks == 0
            assert rig.transport.live_sessions == ()
            assert not CORE_PATH.exists()  # noqa: ASYNC240 -- Bounded local retirement fact.
            assert rig.hub._broker.subscriptions == 0
            assert not rig.hub._trade_selections._borrows

        await _retire((server.close, stop_hub, http_data.aclose, control.close), sys.exception())
        assert http_data.closed
    assert restarts == 1
    return {
        "role": "core",
        "real_hub": True,
        "hub_restarts": restarts,
        "financial_watches_held": True,
        "retired": True,
    }


def _listen(listener: socket.socket) -> None:
    listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    listener.bind((HOST, PORT))
    listener.listen(16)


@dataclass
class Portal:
    server: Server
    runtime: portal_app._Runtime
    application: FastAPI
    listener: socket.socket

    @classmethod
    async def start(cls) -> Portal:
        settings = portal_server.ServerSettings(HOST, PORT, CORE_PATH)
        policy = PortalRequestPolicy(f"{HOST}:{PORT}", (HOST,))
        application = portal_app.create_app(CORE_PATH, policy)
        mounted = [row.app for row in application.routes if isinstance(row, Mount)]
        assert len(mounted) == 1
        assert isinstance(mounted[0], portal_app._Runtime)
        runtime = mounted[0]
        # The native control generates this synthetic pair; production uses inherited FD7.
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.options |= ssl.OP_NO_COMPRESSION
        context.load_cert_chain(str(TLS_DIRECTORY / "cert.pem"), str(TLS_DIRECTORY / "key.pem"))
        server = portal_server.build_server(settings, application, tls_context=context)
        assert server.config.ssl is not None
        assert server.config.ssl.minimum_version == ssl.TLSVersion.TLSv1_2
        assert server.config.proxy_headers is False
        assert server.config.ws == "none"
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.setblocking(False)  # noqa: FBT003 -- Native nonblocking socket API.
        try:
            _listen(listener)
            # Same concrete Uvicorn startup/shutdown as serve(); explicit startup is an event,
            # avoiding a guessed sleep or a busy poll of Server.started.
            server.lifespan = server.config.lifespan_class(server.config)
            async with asyncio.timeout(WAIT):
                await server.startup(sockets=[listener])
            assert server.started
            assert not server.should_exit
        except BaseException as primary:

            async def close_listener() -> None:
                listener.close()

            await _retire((runtime.close, close_listener), primary)
            raise
        return cls(server, runtime, application, listener)

    async def close(self) -> None:
        async def shutdown() -> None:
            async with asyncio.timeout(WAIT):
                await self.server.shutdown(sockets=[self.listener])

        async def close_listener() -> None:
            self.listener.close()

        await _retire((shutdown, close_listener), None)
        assert not self.runtime._stream_operations  # -- Actual application owner retirement.
        assert self.runtime._cleanup is not None
        assert self.runtime._cleanup.done()
        assert not PAIR_PATH.exists()  # noqa: ASYNC240 -- Bounded local retirement fact.


async def portal_role() -> dict[str, object]:
    assert os.getresuid() == (1002,) * 3
    assert os.getresgid() == (1002,) * 3
    control = await Channel.inherited(CONTROL_FD)
    portal: Portal | None = None
    try:
        custody = open_portal_devices(SystemClock())
        custody.close()
        TLS_DIRECTORY.mkdir(mode=0o700)  # noqa: ASYNC240 -- Fresh fixed test directory only.
        material = make_server_certificate(
            TLS_DIRECTORY,
            "portal-control",
            make_ca(TLS_DIRECTORY, "portal-control"),
            loopback_names(),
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
            current, portal = portal, None
            await current.close()
            if command == "stop":
                await control.send({"retired": True})
                break
            portal = (
                await Portal.start()
            )  # Existing durable custody; never create/reset after first open.
            restarts += 1
            await control.send({"ready": True, "restarts": restarts})
    finally:

        async def close_portal() -> None:
            if portal is not None:
                await portal.close()

        await _retire((close_portal, control.close), sys.exception())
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

        async def close_writer() -> None:
            writer.close()
            await writer.wait_closed()

        await _retire((close_writer,), sys.exception())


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
        try:
            assert response.status_code == 200
        except AssertionError as primary:
            try:
                code = {
                    b'{"code":"PORTAL_REQUEST_REFUSED"}': "PORTAL_REQUEST_REFUSED",
                    b'{"code":"MARKET_PAGE_CHANGED"}': "MARKET_PAGE_CHANGED",
                }.get(response.content, "UNRECORDED")
                sys.stderr.write(
                    "NATIVE_MARKET_PAGE_REFUSAL "
                    + json.dumps(
                        {"http_status": response.status_code, "public_error_code": code},
                        sort_keys=True,
                        separators=(",", ":"),
                    )
                    + "\n"
                )
                sys.stderr.flush()
            except BaseException as diagnostic:  # noqa: BLE001 -- Preserve the actual failed-status assertion.
                previous = primary.__cause__
                raise primary from BaseExceptionGroup(
                    "public market-page diagnostic failed",
                    ([previous] if previous else []) + [diagnostic],
                )
            raise
        assert response.headers["cache-control"] == "no-store"
        page = hw.TradeUniverseReply.model_validate_json(response.content).page
        if revision is None:
            revision = page.revision
        assert page.revision == revision
        names = [row.record.symbol for row in page.rows]
        assert names
        assert names == sorted(names)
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
    assert detail is not None
    assert detail.record.symbol == SELECTED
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
    if kind is not None or body is not None:
        raise ValueError("SSE_FRAME_TRUNCATED")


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
                expected = {
                    "v",
                    "as_of_mono_ns",
                    "sequence",
                    "dropped",
                    "conflated",
                    "rejected",
                    "symbol",
                    "kind",
                    "ticker24h",
                }
                if set(payload) != expected or payload["v"] != 1 or type(payload["v"]) is not int:
                    raise ValueError("SSE_TICKER_FIELDS_REFUSED")
                for name in ("as_of_mono_ns", "sequence", "dropped", "conflated", "rejected"):
                    if (
                        type(payload[name]) is not int
                        or not 0 <= cast("int", payload[name]) <= 2**63 - 1
                    ):
                        raise ValueError("SSE_TICKER_COUNTER_REFUSED")
                change = _TICKER.validate_json(
                    json.dumps({name: payload[name] for name in ("symbol", "kind", "ticker24h")}),
                    strict=True,
                )
                assert change.kind is td.TradeDisplayKind.TICKER24H
                observed = change.ticker24h
                assert observed is not None
                assert change.symbol == observed.ticker.symbol
                assert observed.received_mono_ns >= 0
                if (
                    change.symbol in {"ETHUSDT", SELECTED}
                    and str(observed.ticker.last_price) == "20102.5"
                ):
                    assert observed.source.value == "STREAM"
                    assert observed.generation is not None
                    assert observed.generation > 0
                    assert observed.connection is not None
                    found.add(change.symbol)
                sequence = cast("int", payload["sequence"])
                counts = (
                    cast("int", payload["dropped"]),
                    cast("int", payload["conflated"]),
                    cast("int", payload["rejected"]),
                )
            else:
                raise AssertionError("UNEXPECTED_NATIVE_SSE_EVENT")
            assert sequence == last_sequence + 1
            assert all(new >= old for new, old in zip(counts, last_counts, strict=True))
            last_sequence, last_counts = sequence, counts
            if found == {"ETHUSDT", SELECTED}:
                return
    raise AssertionError("NATIVE_ALL_TABLE_TICKERS_NOT_OBSERVED")


async def deploy_role() -> dict[str, object]:  # noqa: PLR0915 -- One paired HTTPS/SSE lifecycle.
    """Actual deploy pairing peer and certificate-verifying HTTPS client."""
    assert os.getresuid() == (1003,) * 3
    assert os.getresgid() == (1003,) * 3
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
            assert health.status_code == 200
            assert health.content == b""
            assert health.headers["cache-control"] == "no-store"
            assert (await client.get("/api/v1/market/symbols")).status_code == 403
            assert (await client.get(STREAM_PATH, params={"symbols": SELECTED})).status_code == 403
            assert (
                await client.get("/healthz", headers={"Host": "foreign.invalid"})
            ).status_code == 400
            await core.request("deny_pair_peer")
            await core.request("deny_core_peer")
            issued = await _pair_request(pw.PairRequest(v=1, verb="pair"))
            assert isinstance(issued, pw.PairReply)
            headers = {"Origin": ORIGIN, "Content-Type": "application/json"}
            paired = await client.post(
                "/api/v1/devices/pair", json={"code": issued.code}, headers=headers
            )
            assert paired.status_code == 200
            cookie = paired.headers["set-cookie"]
            assert all(
                part in cookie for part in ("HttpOnly", "Secure", "SameSite=Strict", "Path=/")
            )
            token = client.cookies[DEVICE_COOKIE_NAME]
            csrf = _document(paired.content)["csrf"]
            assert type(csrf) is str
            # A different real loopback source cannot borrow an allowed address from a header.
            transport = httpx.AsyncHTTPTransport(local_address="127.0.0.2", verify=trust)
            async with httpx.AsyncClient(
                base_url=ORIGIN, transport=transport, trust_env=False, timeout=WAIT
            ) as denied_client:
                denied_ip = await denied_client.get(
                    "/api/v1/market/symbols",
                    headers={"Cookie": f"{DEVICE_COOKIE_NAME}={token}", "X-Forwarded-For": HOST},
                )
                assert denied_ip.status_code == 403
            replay = await client.post(
                "/api/v1/devices/pair", json={"code": issued.code}, headers=headers
            )
            assert replay.status_code == 403
            # A refusal before the optional Brain owner: no provider action is composed/called.
            denied = await client.post("/api/v1/brains/openai/disable", json={}, headers=headers)
            assert denied.status_code == 403
            wrong = {**headers, "X-Trader-CSRF": "invalid"}
            assert (
                await client.post("/api/v1/brains/openai/disable", json={}, headers=wrong)
            ).status_code == 403
            assert list(await _page(client)) == core_ready["symbols"]
            assert (await _detail(client)).ticker24h is not None
            assert (await portal.request("restart"))["ready"] is True
            await core.request("restart")
            assert (await client.get("/api/v1/market/symbols")).status_code == 200
            async with client.stream("GET", STREAM_PATH, params={"symbols": SELECTED}) as stream:
                assert stream.status_code == 200
                assert stream.headers["content-type"].startswith("text/event-stream")
                events = _events(stream)
                async with asyncio.timeout(WAIT):
                    kind, body = await anext(events)
                assert (
                    kind == "trade.detail"
                )  # Current retained read; no fabricated history backlog.
                hw.TradeDetailReply.model_validate_json(body)
                status = await core.request("selected")
                assert status["borrows"] == 1
                assert status["subscriptions"] == 2
                detail = await _detail(client)
                assert detail.book is not None
                assert detail.closed_candles
                assert detail.recent_trades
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
                assert isinstance(revoked, pw.UnpairReply)
                assert revoked.changed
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
        await _retire((core.close, portal.close), sys.exception())
    return {
        "role": "deploy",
        "real_pair_peer": True,
        "verified_test_tls": True,
        "actual_all_table_and_selected": True,
        "stale_receipt_preserved": True,
        "revocation_survived_restart": True,
        "retired": True,
    }


async def run_role(role: Literal["core", "portal", "deploy"]) -> dict[str, object]:
    if role == "core":
        return await core_role()
    if role == "portal":
        return await portal_role()
    if role == "deploy":
        return await deploy_role()
    raise ValueError("CLOSED_ROLE_REQUIRED")
