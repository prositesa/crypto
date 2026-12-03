"""Paired real HTTP/Core/feed metadata flow; no financial or production-role proof.

Original resource Runtime, custody, cookie admission and Unix peers stay real.
Configured scopes and ordinary UID role aliases are test DATA. A thread calling
changed is a cross-thread notification witness, never Writer/FULL or money data.
"""

from __future__ import annotations

import asyncio
import json
import sys
import threading
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import pytest

from tests.unit.dash import test_http_reads as reads
from tests.unit.dash import test_security as custody_data
from tests.unit.service import test_core_paper_stream as native
from trader_dash import app
from trader_dash.http_portal_stream import PATH
from trader_dash.pairing import PortalPairingServer
from trader_dash.security import PAIR_PATH, AdmissionRefusedError
from trader_domain import portal_stream as wire
from trader_domain.clock import NS_PER_MS

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from fastapi import FastAPI
    from starlette.types import Message

    from trader_dash.devices import DeviceCustody

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="actual Linux Unix/paired HTTP")
TARGET = PATH + "?topics=account&paper_venue_id=BINANCE&paper_segment=USD_M"


@dataclass
class HTTPCase:
    native: native.StreamCase
    application: FastAPI
    runtime: app._Runtime
    custody: DeviceCustody

    async def pair(self) -> tuple[str, str]:
        issued = (
            self.custody.issue_pairing()
        )  # Owned code issuance DATA, not a production operator.
        reply = await reads.exchange(
            self.application,
            PAIR_PATH,
            method="POST",
            body=json.dumps({"code": issued.code}).encode("utf-8"),
            headers=(
                (b"origin", b"https://172.31.0.2:8443"),
                (b"sec-fetch-site", b"same-origin"),
                (b"content-type", b"application/json"),
            ),
        )
        assert reply.status == 200
        assert reply.headers[b"cache-control"] == b"no-store"
        cookie = reply.headers[b"set-cookie"].decode("ascii").split(";", 1)[0]
        payload = json.loads(reply.body)
        assert list(payload) == ["csrf"]
        csrf: object = payload["csrf"]
        assert type(csrf) is str
        return cookie, csrf

    async def retired(self) -> None:
        assert not self.runtime._stream_operations
        http = self.runtime._http
        assert http is not None
        assert not http._stream_owners
        assert not http._stream_tasks
        await self.native.quiesce()


@asynccontextmanager
async def paired_case(
    tmp_path: Path, patch: pytest.MonkeyPatch, *, heartbeat_ns: int = native.WAIT_NS
) -> AsyncIterator[HTTPCase]:
    async with native.stream_case(tmp_path, patch, heartbeat_ns=heartbeat_ns) as source:
        with custody_data.owners(tmp_path) as (custody, security, _clock, _entropy):
            # Same original resource-only composition as test_app.resource_runtime.
            # PairUnix is deliberately unstarted; no production start/admission is bypassed.
            runtime = app._Runtime(source.service.path)
            runtime._custody = custody
            runtime._client = source.client
            runtime._pair = PortalPairingServer(custody)
            runtime._http = app._HTTP(security, source.client)
            runtime._seal(security)
            assert not runtime._pair._started
            try:
                yield HTTPCase(source, app._framework(runtime), runtime, custody)
            finally:
                await runtime.close()


@dataclass
class Browser:
    messages: list[Message] = field(default_factory=list)
    frames: asyncio.Queue[tuple[str, wire.StreamFrame]] = field(
        default_factory=lambda: asyncio.Queue(maxsize=8)
    )
    started: asyncio.Event = field(default_factory=asyncio.Event)
    disconnected: asyncio.Event = field(default_factory=asyncio.Event)
    blocked: asyncio.Event = field(default_factory=asyncio.Event)
    block: asyncio.Event | None = None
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
            payload = message["body"]
            assert payload.startswith(b"id: ") and payload.endswith(b"\n\n")
            identity, data = payload[:-2].split(b"\n")
            assert data.startswith(b"data: ")
            await self.frames.put((identity[4:].decode("ascii"), wire.decode_frame(data[6:])))

    def start(
        self, value: HTTPCase, cookie: str, *, last_event_id: str | None = None
    ) -> asyncio.Task[reads.Result]:
        headers = (
            () if last_event_id is None else ((b"last-event-id", last_event_id.encode("ascii")),)
        )
        return asyncio.create_task(
            reads.exchange(
                value.application,
                TARGET,
                cookie=cookie,
                headers=headers,
                delivery=reads.ASGIHooks(receive=self.receive, send=self.send),
            )
        )

    async def next(self) -> tuple[str, wire.StreamFrame]:
        async with asyncio.timeout(native.WAIT_S):
            return await self.frames.get()

    async def cleanup(self, task: asyncio.Task[reads.Result]) -> None:
        self.disconnected.set()
        if self.block is not None:
            self.block.set()
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


async def initial(browser: Browser) -> tuple[str, wire.HelloFrame, wire.SnapshotFrame]:
    hello_id, hello = await browser.next()
    snapshot_id, snapshot = await browser.next()
    assert isinstance(hello, wire.HelloFrame)
    assert isinstance(snapshot, wire.SnapshotFrame)
    assert (hello.seq, hello.topic, hello.topics) == (
        0,
        wire.StreamTopic.STREAM,
        (wire.StreamTopic.ACCOUNT,),
    )
    assert (snapshot.seq, snapshot.topic, snapshot.rows) == (
        1,
        wire.StreamTopic.ACCOUNT,
        native.metadata(0),
    )
    assert hello_id == wire.event_id(hello.epoch, 0)
    assert snapshot_id == wire.event_id(hello.epoch, 1)
    return snapshot_id, hello, snapshot


def test_paired_core_notification_reaches_ordered_sse_on_same_client_then_disconnects(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with paired_case(tmp_path, monkeypatch) as value:
            cookie, csrf = await value.pair()
            before = value.custody.revision(), value.custody.records()
            browser = Browser()
            task = browser.start(value, cookie)
            try:
                _last_id, hello, _snapshot = await initial(browser)
                start = browser.messages[0]
                assert start["status"] == 200
                headers = dict(start["headers"])
                assert headers[b"content-type"] == b"text/event-stream"
                assert headers[b"cache-control"] == b"no-store"
                assert b"set-cookie" not in headers
                http = value.runtime._http
                assert http is not None
                owner = http._stream_owners[task]
                assert owner._client is value.native.client
                assert owner._channel is value.native.client._paper_channel
                assert not owner._owned_client
                assert not value.native.client._busy
                assert task in value.runtime._stream_operations
                health = await reads.exchange(value.application, "/healthz")
                assert health.status == 200
                identity = await asyncio.to_thread(
                    native.changed_on_thread, value.native.changes, native.SCOPE
                )
                assert identity != threading.get_ident()
                event_id, delta = await browser.next()
                assert isinstance(delta, wire.DeltaFrame)
                assert (delta.seq, delta.topic, delta.rows) == (
                    2,
                    wire.StreamTopic.ACCOUNT,
                    native.metadata(1),
                )
                assert event_id == wire.event_id(hello.epoch, 2)
                assert len(value.native.binding.scope_reads) == 1
                assert value.native.admin.calls == []
                assert (value.custody.revision(), value.custody.records()) == before
                assert all(
                    cookie.encode() not in message.get("body", b"")
                    and csrf.encode() not in message.get("body", b"")
                    for message in browser.messages
                )
                browser.disconnected.set()
                async with asyncio.timeout(native.WAIT_S):
                    await task
                assert owner.retired()
                assert (
                    owner._operation
                    is owner._disconnect
                    is owner._watcher
                    is owner._channel
                    is None
                )
                await value.retired()
            finally:
                await browser.cleanup(task)

    asyncio.run(scenario())


def test_actual_native_timeout_is_sse_heartbeat_without_scope_query_or_new_snapshot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        # An explicit test-only deadline input; no production SSE policy is selected.
        async with paired_case(tmp_path, monkeypatch, heartbeat_ns=10 * NS_PER_MS) as value:
            cookie, _csrf = await value.pair()
            browser = Browser()
            task = browser.start(value, cookie)
            try:
                _last_id, hello, _snapshot = await initial(browser)
                identifier, heartbeat = await browser.next()
                assert isinstance(heartbeat, wire.HeartbeatFrame)
                assert (heartbeat.seq, heartbeat.topic) == (2, wire.StreamTopic.STREAM)
                assert identifier == wire.event_id(hello.epoch, 2)
                assert "rows" not in heartbeat.model_dump()
                assert len(value.native.binding.scope_reads) == 1
                assert value.native.admin.calls == []
                browser.disconnected.set()
                async with asyncio.timeout(native.WAIT_S):
                    await task
                await value.retired()
            finally:
                await browser.cleanup(task)

    asyncio.run(scenario())


def test_last_event_id_reconnect_opens_new_native_channel_and_fresh_snapshot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with paired_case(tmp_path, monkeypatch) as value:
            cookie, _csrf = await value.pair()
            first = Browser()
            previous = first.start(value, cookie)
            try:
                _last, old_hello, _snapshot = await initial(first)
                old_channel = value.native.client._paper_channel
                await asyncio.to_thread(
                    native.changed_on_thread, value.native.changes, native.SCOPE
                )
                last, delta = await first.next()
                assert isinstance(delta, wire.DeltaFrame)
                first.disconnected.set()
                async with asyncio.timeout(native.WAIT_S):
                    await previous
                await value.retired()
                second = Browser()
                resumed = second.start(value, cookie, last_event_id=last)
                try:
                    _new_id, hello, snapshot = await initial(second)
                    assert hello.epoch != old_hello.epoch
                    assert snapshot.rows == native.metadata(0)
                    assert value.native.client._paper_channel is not old_channel
                    assert len(value.native.binding.scope_reads) == 2
                    assert value.native.admin.calls == []
                    second.disconnected.set()
                    async with asyncio.timeout(native.WAIT_S):
                        await resumed
                    await value.retired()
                finally:
                    await second.cleanup(resumed)
            finally:
                await first.cleanup(previous)

    asyncio.run(scenario())


@pytest.mark.parametrize("blocked", [False, True])
def test_durable_revoke_retires_idle_or_backpressured_real_paper_channel(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, blocked: bool
) -> None:
    async def scenario() -> None:
        async with paired_case(tmp_path, monkeypatch) as value:
            cookie, _csrf = await value.pair()
            browser = Browser(block=asyncio.Event() if blocked else None)
            task = browser.start(value, cookie)
            try:
                if blocked:
                    async with asyncio.timeout(native.WAIT_S):
                        await browser.blocked.wait()
                else:
                    await initial(browser)
                sent = len(browser.messages)
                record = value.custody.records()[0]
                assert value.custody.revoke(record.token_digest)
                async with asyncio.timeout(native.WAIT_S):
                    with pytest.raises(AdmissionRefusedError):
                        await task
                assert len(browser.messages) == sent
                await value.retired()
                reply = await reads.exchange(value.application, TARGET, cookie=cookie)
                assert reply.status == 403
            finally:
                await browser.cleanup(task)

    asyncio.run(scenario())


@pytest.mark.parametrize(
    "query",
    [
        "?topics=account",
        "?topics=account&paper_venue_id=BINANCE&paper_segment=BYBIT_LINEAR",
        "?topics=account&paper_venue_id=BINANCE&paper_segment=USD_M&topics=account",
    ],
)
def test_bad_stream_scope_is_refused_before_native_subscription(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, query: str
) -> None:
    async def scenario() -> None:
        async with paired_case(tmp_path, monkeypatch) as value:
            cookie, _csrf = await value.pair()
            reply = await reads.exchange(value.application, PATH + query, cookie=cookie)
            assert reply.status == 400
            assert value.native.binding.calls == []
            assert value.native.client._paper_channel is None
            assert value.native.admin.calls == []
            await value.retired()

    asyncio.run(scenario())


def test_unpaired_foreign_origin_and_unknown_scope_never_emit_sse_snapshot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with paired_case(tmp_path, monkeypatch) as value:
            missing = await reads.exchange(value.application, TARGET)
            assert missing.status == 403
            cookie, _csrf = await value.pair()
            foreign = await reads.exchange(
                value.application,
                TARGET,
                cookie=cookie,
                headers=((b"origin", b"https://foreign.invalid"),),
            )
            assert foreign.status == 403
            assert value.native.binding.calls == []
            unknown = PATH + "?topics=account&paper_venue_id=BYBIT&paper_segment=BYBIT_LINEAR"
            reply = await reads.exchange(value.application, unknown, cookie=cookie)
            assert reply.status == 503
            assert b"snapshot" not in reply.body
            assert len(value.native.binding.scope_reads) == 1
            assert value.native.admin.calls == []
            await value.retired()

    asyncio.run(scenario())
