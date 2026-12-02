"""Paired SSE over real MarketHub/Core sockets; ordinary role leaves remain test DATA."""

from __future__ import annotations

import asyncio
import json
import sys
from contextlib import asynccontextmanager
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.dash import test_http_reads as reads
from tests.unit.dash.test_app import resource_runtime
from tests.unit.marketdata import hubrig
from tests.unit.marketdata.test_trade_display_owner import _HubDisplayRest
from trader.marketdata.session import MarketHub
from trader_dash import app
from trader_dash.http_market_stream import PATH
from trader_dash.security import AdmissionRefusedError

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from fastapi import FastAPI
    from starlette.types import Message

_WAIT = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="actual Linux AF_UNIX resources")


def trade_hub() -> hubrig.HubRig:
    """Supply the actual display owner's read port before starting the real Hub."""
    rig = hubrig.make_hub()
    rig.parts = replace(rig.parts, display_rest=_HubDisplayRest(rig))
    rig.hub = MarketHub(rig.parts, rig.config)
    return rig


@dataclass
class Browser:
    messages: list[Message] = field(default_factory=list)
    started: asyncio.Event = field(default_factory=asyncio.Event)
    disconnected: asyncio.Event = field(default_factory=asyncio.Event)
    updates: asyncio.Queue[bytes] = field(default_factory=asyncio.Queue)
    details: asyncio.Queue[bytes] = field(default_factory=asyncio.Queue)
    block: asyncio.Event | None = None
    blocked: asyncio.Event = field(default_factory=asyncio.Event)
    consumed: bool = False

    async def receive(self) -> Message:
        if not self.consumed:
            self.consumed = True
            return {"type": "http.request", "body": b"", "more_body": False}
        await self.disconnected.wait()
        return {"type": "http.disconnect"}

    async def send(self, message: Message) -> None:
        self.messages.append(message)
        if message["type"] == "http.response.start":
            self.started.set()
        elif message.get("body"):
            if self.block is not None:
                self.blocked.set()
                await self.block.wait()
            if message["body"].startswith(b"event: market\n"):
                self.updates.put_nowait(message["body"])
            else:
                self.details.put_nowait(message["body"])

    def start(
        self, application: FastAPI, cookie: str, *, symbol: str = "BTCUSDT"
    ) -> asyncio.Task[reads.Result]:
        return asyncio.create_task(
            reads.exchange(
                application,
                PATH + "?symbols=" + symbol,
                cookie=cookie,
                delivery=reads.ASGIHooks(receive=self.receive, send=self.send),
            )
        )


@asynccontextmanager
async def market_http(
    tmp_path: Path, patch: pytest.MonkeyPatch, rig: hubrig.HubRig
) -> AsyncIterator[tuple[reads.HTTPData, FastAPI, app._Runtime]]:
    await rig.hold(12)
    async with reads.http_data(tmp_path, patch) as value:
        original = value.native.service._hub
        value.native.service._hub = rig.hub
        runtime = resource_runtime(value)
        application = app._framework(runtime)
        try:
            yield value, application, runtime
        finally:
            await runtime.close()
            value.native.service._hub = original


async def _retired(value: reads.HTTPData) -> None:
    async with asyncio.timeout(_WAIT):
        await asyncio.gather(*tuple(value.native.service._tasks))


async def _join[T](task: asyncio.Task[T]) -> None:
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)


def test_real_paired_sse_frames_and_scalar_health_coexist_then_disconnect_retires(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rig = trade_hub()

    async def scenario() -> None:
        async with market_http(tmp_path, monkeypatch, rig) as (value, application, runtime):
            cookie, _csrf = await value.pair()
            before = value.observation()
            browser = Browser()
            task = browser.start(application, cookie)
            try:
                async with asyncio.timeout(_WAIT):
                    await browser.started.wait()
                    assert browser.messages[0]["status"] == 200
                    headers = dict(browser.messages[0]["headers"])
                    assert headers[b"content-type"] == b"text/event-stream"
                    assert headers[b"cache-control"] == b"no-store"
                    assert b"set-cookie" not in headers
                    assert task in runtime._stream_operations
                    health = await reads.exchange(application, "/healthz")
                    assert health.status == 200
                    assert task in runtime._stream_operations
                    await rig.hold(1)
                    frame = await browser.updates.get()
                    assert frame.startswith(b"event: market\ndata: ")
                    assert frame.endswith(b"\n\n")
                    payload = json.loads(frame.removeprefix(b"event: market\ndata: ").strip())
                    assert payload["verb"] == "market.update"
                    assert payload["sequence"] == 1
                    assert payload["row"] is None or payload["row"]["symbol"] == "BTCUSDT"
                    assert cookie.encode() not in frame
                    browser.disconnected.set()
                    await task
                assert not runtime._stream_operations
                assert value.native.client._market_channel is None
                await _retired(value)
                assert rig.hub._broker.subscriptions == 0
                assert value.observation() == before
            finally:
                browser.disconnected.set()
                await _join(task)

    hubrig.run_hub(rig, scenario)


@pytest.mark.parametrize("blocked", [False, True])
def test_real_durable_revoke_closes_idle_or_backpressured_stream_before_another_send(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    blocked: bool,
) -> None:
    rig = trade_hub()

    async def scenario() -> None:
        async with market_http(tmp_path, monkeypatch, rig) as (value, application, runtime):
            cookie, _csrf = await value.pair()
            browser = Browser(block=asyncio.Event() if blocked else None)
            task = browser.start(application, cookie)
            try:
                async with asyncio.timeout(_WAIT):
                    await browser.started.wait()
                    if blocked:
                        await rig.hold(1)
                        await browser.blocked.wait()
                    sent = len(browser.messages)
                    record = value.custody.records()[0]
                    assert value.custody.revoke(record.token_digest)
                    with pytest.raises(AdmissionRefusedError):
                        await task
                assert len(browser.messages) == sent
                assert browser.updates.empty()
                assert not runtime._stream_operations
                assert value.native.client._market_channel is None
                await _retired(value)
                assert rig.hub._broker.subscriptions == 0
                denied = await reads.exchange(application, PATH + "?symbols=BTCUSDT", cookie=cookie)
                assert denied.status == 403
            finally:
                if browser.block is not None:
                    browser.block.set()
                browser.disconnected.set()
                await _join(task)

    hubrig.run_hub(rig, scenario)


@pytest.mark.parametrize(
    "query",
    [
        "",
        "?symbols=",
        "?symbols=BTCUSDT,BTCUSDT",
        "?symbols=BTCUSDT&symbols=ETHUSDT",
        "?other=BTCUSDT",
    ],
)
def test_bad_external_symbol_queries_refuse_before_subscribing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    query: str,
) -> None:
    rig = trade_hub()

    async def scenario() -> None:
        async with market_http(tmp_path, monkeypatch, rig) as (value, application, _runtime):
            cookie, _csrf = await value.pair()
            before = value.observation()
            reply = await reads.exchange(application, PATH + query, cookie=cookie)
            assert reply.status == 400
            assert value.native.client._market_channel is None
            assert rig.hub._broker.subscriptions == 0
            assert value.observation() == before

    hubrig.run_hub(rig, scenario)


def test_stream_requires_current_cookie_and_same_origin_and_one_reservation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rig = trade_hub()

    async def scenario() -> None:
        async with market_http(tmp_path, monkeypatch, rig) as (value, application, _runtime):
            missing = await reads.exchange(application, PATH + "?symbols=BTCUSDT")
            assert missing.status == 403
            cookie, _csrf = await value.pair()
            foreign = await reads.exchange(
                application,
                PATH + "?symbols=BTCUSDT",
                cookie=cookie,
                headers=((b"origin", b"https://foreign.invalid"),),
            )
            assert foreign.status == 403
            browsers = [Browser() for _ in range(app.MAX_STREAMS)]
            tasks = [browser.start(application, cookie) for browser in browsers]
            try:
                async with asyncio.timeout(_WAIT):
                    await asyncio.gather(*(browser.started.wait() for browser in browsers))
                    await asyncio.gather(*(browser.details.get() for browser in browsers))
                    duplicate = await reads.exchange(
                        application, PATH + "?symbols=BTCUSDT", cookie=cookie
                    )
                    assert duplicate.status == 503
                    assert rig.hub._broker.subscriptions == 2 * app.MAX_STREAMS
                    for browser in browsers:
                        browser.disconnected.set()
                    await asyncio.gather(*tasks)
                assert value.native.client._market_channel is None
            finally:
                for browser in browsers:
                    browser.disconnected.set()
                await asyncio.gather(*(_join(task) for task in tasks))

    hubrig.run_hub(rig, scenario)


def test_two_actual_devices_have_distinct_channels_and_revocation_is_isolated(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rig = trade_hub()

    async def scenario() -> None:
        async with market_http(tmp_path, monkeypatch, rig) as (value, application, runtime):
            first_cookie, _ = await value.pair()
            first_record = value.custody.records()[0]
            second_cookie, _ = await value.pair()
            assert first_cookie != second_cookie
            browsers = [Browser(), Browser()]
            tasks = [
                browser.start(application, cookie)
                for browser, cookie in zip(browsers, (first_cookie, second_cookie), strict=True)
            ]
            try:
                async with asyncio.timeout(_WAIT):
                    await asyncio.gather(*(browser.details.get() for browser in browsers))
                    http = runtime._http
                    assert http is not None
                    owners = tuple(http._stream_owners.values())
                    assert len(owners) == 2
                    assert owners[0]._client is not owners[1]._client
                    assert owners[0]._channel is not owners[1]._channel
                    assert all(owner._client is not value.native.client for owner in owners)
                    assert value.custody.revoke(first_record.token_digest)
                    with pytest.raises(AdmissionRefusedError):
                        await tasks[0]
                    assert not tasks[1].done()
                    assert tasks[1] in runtime._stream_operations
                    assert len(http._stream_owners) == 1
                    await rig.hold(1)
                    await browsers[1].updates.get()
                    browsers[1].disconnected.set()
                    await tasks[1]
                await _retired(value)
                assert not http._stream_owners
                assert not runtime._stream_operations
                assert rig.hub._broker.subscriptions == 0
            finally:
                for browser in browsers:
                    browser.disconnected.set()
                await asyncio.gather(*(_join(task) for task in tasks))

    hubrig.run_hub(rig, scenario)


def test_abort_and_select_reserves_a_new_native_channel_while_old_task_retires(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rig = trade_hub()

    async def scenario() -> None:
        async with market_http(tmp_path, monkeypatch, rig) as (value, application, runtime):
            cookie, _ = await value.pair()
            old = Browser(block=asyncio.Event())
            old_task = old.start(application, cookie)
            replacement = Browser()
            replacement_task: asyncio.Task[reads.Result] | None = None
            try:
                async with asyncio.timeout(_WAIT):
                    await old.blocked.wait()
                    http = runtime._http
                    assert http is not None
                    old_owner = http._stream_owners[old_task]
                    old_task.cancel()
                    replacement_task = replacement.start(application, cookie, symbol="ETHUSDT")
                    first = await replacement.details.get()
                    assert replacement.messages[0]["status"] == 200
                    assert b'"symbol":"ETHUSDT"' in first
                    await asyncio.gather(old_task, return_exceptions=True)
                    assert old_owner.retired()
                    assert old_task not in http._stream_owners
                    assert replacement_task in http._stream_owners
                    assert http._stream_owners[replacement_task]._client is not old_owner._client
                    replacement.disconnected.set()
                    await replacement_task
                await _retired(value)
                assert not runtime._stream_operations
                assert not http._stream_owners
                assert rig.hub._broker.subscriptions == 0
            finally:
                assert old.block is not None
                old.block.set()
                old.disconnected.set()
                replacement.disconnected.set()
                await _join(old_task)
                if replacement_task is not None:
                    await _join(replacement_task)

    hubrig.run_hub(rig, scenario)
