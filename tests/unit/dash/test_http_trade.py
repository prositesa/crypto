"""Read-only Trade HTTP through the genuine Hub and protected native Core IPC."""

from __future__ import annotations

import asyncio
import json
import socket
import ssl
import sys
from functools import partial
from typing import TYPE_CHECKING
from urllib.parse import urlencode

import httpx2 as httpx
import pytest
from pydantic import ValidationError

from tests.contract.transport.tls_material import loopback_names, make_ca, make_server_certificate
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.support.portal_http_app import compose_http_app
from tests.unit.dash import test_http_reads as reads
from tests.unit.dash.test_http_market_stream import market_http
from tests.unit.marketdata import hubrig
from tests.unit.service import trade_portal_native_controls as native
from trader_dash import app as portal_app
from trader_dash import server as portal_server
from trader_dash.http_market_stream import PATH as STREAM_PATH
from trader_dash.security import PortalSecurity
from trader_domain import health_wire as wire
from trader_domain.portal_devices import DEVICE_COOKIE_NAME
from trader_domain.portal_security import PortalRequestPolicy

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable
    from pathlib import Path

    from starlette.types import ASGIApp, Receive
    from uvicorn import Server

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="actual Linux protected Unix IPC")
_SYMBOLS = "/api/v1/market/symbols"
_DETAIL = "/api/v1/market/snapshot"


def test_actual_native_trade_pages_and_detail_preserve_external_bounds_and_no_write_effects(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert wire.MAX_FRAME_BYTES == 262144
    rig = hubrig.make_hub()

    async def scenario() -> None:
        async with market_http(tmp_path, monkeypatch, rig) as (value, application, _runtime):
            cookie, _ = await value.pair()
            before = value.observation()
            rows: list[str] = []
            after: str | None = None
            revision: int | None = None
            while True:
                query = {"limit": "1"}
                if after is not None:
                    query.update(after=after, revision=str(revision))
                result = await reads.exchange(
                    application, _SYMBOLS + "?" + urlencode(query), cookie=cookie
                )
                assert result.status == 200
                assert result.headers[b"cache-control"] == b"no-store"
                assert b"set-cookie" not in result.headers
                assert len(result.body) <= wire.MAX_FRAME_BYTES
                reply = wire.TradeUniverseReply.model_validate_json(result.body, strict=True)
                page = reply.page
                assert reply.request_id == "http"
                if revision is not None:
                    assert page.revision == revision
                revision = page.revision
                assert len(page.rows) <= 1
                rows.extend(row.record.symbol for row in page.rows)
                if page.next_after is None:
                    break
                assert page.next_after == rows[-1]
                assert page.next_after != after
                after = page.next_after
            assert len(rows) > 1
            assert rows == sorted(set(rows))
            selected = rows[0]
            detail_result = await reads.exchange(
                application, _DETAIL + "?" + urlencode({"symbol": selected}), cookie=cookie
            )
            assert detail_result.status == 200
            detail = wire.TradeDetailReply.model_validate_json(detail_result.body, strict=True)
            assert detail.symbol == selected
            assert detail.detail is not None
            assert detail.detail.record.symbol == selected
            assert len(detail.detail.closed_candles) <= 120
            assert len(detail.detail.recent_trades) <= 50
            assert value.observation() == before

    hubrig.run_hub(rig, scenario)


def test_actual_listing_revision_has_one_specific_conflict_and_quote_updates_do_not_change_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rig = hubrig.make_hub()

    async def scenario() -> None:
        async with market_http(tmp_path, monkeypatch, rig) as (value, application, _runtime):
            cookie, _ = await value.pair()
            initial = await reads.exchange(application, _SYMBOLS + "?limit=1", cookie=cookie)
            assert initial.status == 200
            page = wire.TradeUniverseReply.model_validate_json(initial.body, strict=True).page
            assert page.next_after is not None
            await rig.hold(1)
            query = {"after": page.next_after, "revision": str(page.revision), "limit": "1"}
            current = await reads.exchange(
                application, _SYMBOLS + "?" + urlencode(query), cookie=cookie
            )
            assert current.status == 200
            query["revision"] = str(page.revision + 1)
            moved = await reads.exchange(
                application, _SYMBOLS + "?" + urlencode(query), cookie=cookie
            )
            assert moved.status == 409
            assert json.loads(moved.body) == {"code": "MARKET_PAGE_CHANGED"}
            assert moved.headers[b"cache-control"] == b"no-store"
            assert b"set-cookie" not in moved.headers

    hubrig.run_hub(rig, scenario)


@pytest.mark.parametrize(
    "target",
    [
        _SYMBOLS + "?limit=65",
        _SYMBOLS + "?limit=0",
        _SYMBOLS + "?limit=1&limit=2",
        _SYMBOLS + "?after=BTCUSDT",
        _SYMBOLS + "?unknown=1",
        _DETAIL,
        _DETAIL + "?symbol=",
        _DETAIL + "?symbol=BTCUSDT&symbol=ETHUSDT",
        _DETAIL + "?symbol=BTCUSDT&details=true",
    ],
)
def test_trade_external_query_rejects_before_native_io_and_still_requires_a_current_device(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, target: str
) -> None:
    async def scenario() -> None:
        async with reads.http_data(tmp_path, monkeypatch) as value:
            missing = await reads.exchange(value.application, target)
            assert missing.status == 403
            cookie, _ = await value.pair()
            before = value.observation()
            result = await reads.exchange(value.application, target, cookie=cookie)
            assert result.status == 400
            assert value.observation() == before
            assert not value.native.client._busy

    asyncio.run(scenario())


async def _wire_preceding_requests(
    client: httpx.AsyncClient, origin: str, security: PortalSecurity, client_context: ssl.SSLContext
) -> None:
    wait = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
    assert (await client.get("/healthz")).status_code == 200
    assert (await client.get(_SYMBOLS)).status_code == 403
    assert (await client.get(STREAM_PATH, params={"symbols": native.SELECTED})).status_code == 403
    assert (await client.get("/healthz", headers={"Host": "foreign.invalid"})).status_code == 400
    issued = security._custody.issue_pairing()
    headers = {"Origin": origin, "Content-Type": "application/json"}
    paired = await client.post("/api/v1/devices/pair", json={"code": issued.code}, headers=headers)
    assert paired.status_code == 200
    assert all(
        part in paired.headers["set-cookie"]
        for part in ("HttpOnly", "Secure", "SameSite=Strict", "Path=/")
    )
    token = client.cookies[DEVICE_COOKIE_NAME]
    assert type(native._document(paired.content)["csrf"]) is str
    transport = httpx.AsyncHTTPTransport(local_address="127.0.0.2", verify=client_context)
    async with httpx.AsyncClient(
        base_url=origin, transport=transport, trust_env=False, timeout=wait
    ) as denied:
        reply = await denied.get(
            _SYMBOLS,
            headers={"Cookie": f"{DEVICE_COOKIE_NAME}={token}", "X-Forwarded-For": "127.0.0.1"},
        )
        assert reply.status_code == 403
    replay = await client.post("/api/v1/devices/pair", json={"code": issued.code}, headers=headers)
    assert replay.status_code == 403
    target = "/api/v1/brains/openai/disable"
    assert (await client.post(target, json={}, headers=headers)).status_code == 403
    assert (
        await client.post(target, json={}, headers={**headers, "X-Trader-CSRF": "invalid"})
    ).status_code == 403


async def _wire_report(security: PortalSecurity | None, phase: dict[str, bool | int | str]) -> None:
    events = (
        []
        if security is None
        else [{"code": event.code.value, "status": event.status} for event in security.events()]
    )
    sys.stderr.write(
        "NATIVE_HTTP_WIRE_FACTS "
        + json.dumps(
            {"page_phase": phase, "security_events": events}, sort_keys=True, separators=(",", ":")
        )
        + "\n"
    )
    sys.stderr.flush()


async def _retire_wire_listener(
    owner: Server, listener: socket.socket, phase: dict[str, bool | int | str]
) -> Server:
    owner.should_exit = True
    await owner.shutdown(sockets=[listener])
    listener.close()
    assert listener.fileno() == -1
    assert all(connection.transport.is_closing() for connection in owner.server_state.connections)
    assert all(not server.sockets for server in owner.servers)
    phase["old_listener_retired"] = True
    phase["accepted_handlers_closing_at_shutdown"] = len(owner.server_state.connections)
    return owner


async def _wire_reuse(
    client: httpx.AsyncClient, retired_owner: Server, phase: dict[str, bool | int | str]
) -> None:
    continued = await client.get(_SYMBOLS, params={"limit": "2"})
    assert continued.status_code == 200
    assert wire.TradeUniverseReply.model_validate_json(continued.content).page.rows
    await retired_owner._wait_tasks_to_complete()
    assert not retired_owner.server_state.connections
    assert not retired_owner.server_state.tasks
    phase["old_handlers_retired_after_reuse"] = True
    phase["restart_complete"] = True


async def _start_wire_listener(
    settings: portal_server.ServerSettings,
    application: ASGIApp,
    context: ssl.SSLContext,
    listener: socket.socket,
) -> Server:
    owner = portal_server.build_server(settings, application, tls_context=context)
    owner.lifespan = owner.config.lifespan_class(owner.config)
    try:
        await owner.startup(sockets=[listener])
        assert owner.started
    except BaseException as primary:

        async def shutdown() -> None:
            await owner.shutdown(sockets=[listener])

        await native._retire((shutdown,), primary)
        raise
    return owner


async def _wire_scenario(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    rig: hubrig.HubRig,
    phase: dict[str, bool | int | str],
    request_entered: Callable[[httpx.Request], Awaitable[None]],
) -> None:
    wait = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
    material = make_server_certificate(
        tmp_path, "wire", make_ca(tmp_path, "wire"), loopback_names()
    )
    context = material.server_context()
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    client_context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    client_context.load_verify_locations(cafile=material.ca_file)
    client_context.minimum_version = ssl.TLSVersion.TLSv1_2
    async with market_http(tmp_path, monkeypatch, rig) as (value, _native_app, _runtime):
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        owner = None
        security = None
        try:
            listener.setblocking(False)  # noqa: FBT003 -- Native socket API requires a positional flag.
            native._listen(listener)
            port = listener.getsockname()[1]
            assert 1024 <= port <= 49_151
            origin = f"https://127.0.0.1:{port}"
            policy = PortalRequestPolicy(f"127.0.0.1:{port}", ("127.0.0.1",))
            security = PortalSecurity(value.custody, policy)
            application = compose_http_app(security, value.native.client)
            settings = portal_server.ServerSettings("127.0.0.1", port, value.native.path, tmp_path)
            owner = await _start_wire_listener(settings, application, context, listener)
            async with httpx.AsyncClient(
                base_url=origin,
                verify=client_context,
                trust_env=False,
                timeout=wait,
                event_hooks={"request": [request_entered]},
            ) as client:
                await _wire_preceding_requests(client, origin, security, client_context)
                expected = tuple(row.record.symbol for row in rig.hub.trade_universe().rows)
                phase["page_started"] = True
                assert await native._page(client) == expected
                phase["page_complete"] = True
                phase["restart_started"] = True
                retired_owner = await _retire_wire_listener(owner, listener, phase)
                owner = None
                listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                listener.setblocking(False)  # noqa: FBT003 -- Native nonblocking socket API.
                native._listen(listener)
                application = compose_http_app(security, value.native.client)
                owner = await _start_wire_listener(settings, application, context, listener)
                await _wire_reuse(client, retired_owner, phase)
        finally:

            async def shutdown() -> None:
                if owner is not None:
                    owner.should_exit = True
                    await owner.shutdown(sockets=[listener])

            async def close_listener() -> None:
                listener.close()

            await native._retire(
                (partial(_wire_report, security, phase), shutdown, close_listener), sys.exception()
            )


def _wire_query_observer(
    phase: dict[str, bool | int | str],
) -> Callable[[portal_app._Input], wire.TradeUniverseRequest | wire.TradeDetailRequest]:
    actual_query = portal_app._trade_query

    def observe_query(
        value: portal_app._Input,
    ) -> wire.TradeUniverseRequest | wire.TradeDetailRequest:
        if phase["page_started"]:
            phase["query_entered"] = True
        try:
            query = actual_query(value)
        except (ValueError, TypeError, UnicodeError, TimeoutError) as error:
            family = {
                ValueError: "VALUE_ERROR",
                TypeError: "TYPE_ERROR",
                TimeoutError: "TIMEOUT_ERROR",
            }.get(type(error), "UNRECORDED")
            if isinstance(error, ValidationError):
                family = "VALIDATION_ERROR"
            elif isinstance(error, UnicodeError):
                family = "UNICODE_ERROR"
            if phase["page_started"]:
                phase["query_failure_family"] = family
                trace = error.__traceback__
                while trace is not None:
                    if trace.tb_frame.f_code is actual_query.__code__:
                        phase["query_failure_line"] = trace.tb_lineno
                    trace = trace.tb_next
            raise
        if phase["page_started"]:
            phase["query_complete"] = True
        return query

    return observe_query


def test_native_httpx_paired_trade_sequence_over_real_tls_h11(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Actual wire/HTTP mechanics; own-UID DATA, not native1002/PairUnix/FD7 acceptance."""
    wait = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
    rig, http_data = native._rig()
    phase: dict[str, bool | int | str] = dict.fromkeys(
        (
            "page_started",
            "page_complete",
            "body_entered",
            "body_complete",
            "query_entered",
            "query_complete",
        ),
        False,
    )
    phase.update(
        page_iteration=0,
        query_failure_line=0,
        query_failure_family="UNRECORDED",
        after_present=False,
        revision_present=False,
        limit_present=False,
    )
    iteration = 0
    actual_body = portal_app._body

    async def observe_body(receive: Receive, limit: int) -> bytes:
        if phase["page_started"]:
            phase["body_entered"] = True
        value = await actual_body(receive, limit)
        if phase["page_started"]:
            phase["body_complete"] = True
        return value

    async def request_entered(_request: httpx.Request) -> None:
        nonlocal iteration
        if phase["page_started"]:
            iteration += 1
            phase["page_iteration"] = iteration
            fields = _request.url.params.keys()
            phase["after_present"] = "after" in fields
            phase["revision_present"] = "revision" in fields
            phase["limit_present"] = "limit" in fields
            phase["query_failure_line"] = 0
            phase["query_failure_family"] = "UNRECORDED"
            for name in ("body_entered", "body_complete", "query_entered", "query_complete"):
                phase[name] = False

    monkeypatch.setattr(portal_app, "_body", observe_body)
    monkeypatch.setattr(portal_app, "_trade_query", _wire_query_observer(phase))

    async def run() -> None:
        try:
            async with asyncio.timeout(wait):
                await rig.boot()
                await _wire_scenario(tmp_path, monkeypatch, rig, phase, request_entered)
        finally:
            await native._retire((rig.hub.stop, http_data.aclose), sys.exception())

    asyncio.run(run())
    assert rig.hub.live_tasks == 0
    assert rig.transport.live_sessions == ()
