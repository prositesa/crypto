"""Paired HTTP stream with original Core and hub; native roles remain tester DATA."""

from __future__ import annotations

import asyncio
import json
import sys
from contextlib import asynccontextmanager, contextmanager
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING, cast

import pytest

from tests.unit.dash import test_core_market as market
from tests.unit.dash import test_http_reads as http
from tests.unit.dash import test_security as native_security
from tests.unit.marketdata import hubrig
from trader_dash import app, core
from trader_dash import http_market_stream as stream
from trader_domain import portal_security as policy
from trader_domain.portal_devices import token_digest

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable, Iterator
    from pathlib import Path
    from types import FunctionType

    from starlette.routing import Mount
    from starlette.types import Message

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="actual ordinary-UID Linux DATA")


_TEST_DONOR_CALLS: list[object] = []


def _zero_cell_donor(*_args: object, **_kwargs: object) -> bool:
    _TEST_DONOR_CALLS.append("foreign")
    return True


def _one_cell_donor_factory() -> Callable[..., None]:
    retained = object()

    def donor(*_args: object, **_kwargs: object) -> None:
        if retained is not None:
            _TEST_DONOR_CALLS.append("foreign constructor")

    return donor


@asynccontextmanager
async def stream_case(
    rig: hubrig.HubRig, path: Path, patch: pytest.MonkeyPatch
) -> AsyncIterator[http.HTTPData]:
    await rig.hold(12)
    async with http.http_data(path, patch) as data:
        with market._role_companion(patch), patch.context() as roles:
            original_stream_rows = stream._SOURCE_ROWS
            derived_rows = tuple(
                (
                    owner,
                    name,
                    function,
                    code,
                    namespace,
                    tuple(
                        (key, core._MARKET_NATIVE_GUARD) if key == "_CORE_GUARD" else (key, value)
                        for key, value in bindings
                    ),
                    closure,
                    contents,
                )
                for (
                    owner,
                    name,
                    function,
                    code,
                    namespace,
                    bindings,
                    closure,
                    contents,
                ) in original_stream_rows
            )
            check_origin = stream._CHECK_ORIGIN
            roles.setattr(
                stream,
                "_CHECK_ORIGIN",
                (
                    *check_origin[:3],
                    tuple(
                        (key, core._MARKET_NATIVE_GUARD) if key == "_CORE_GUARD" else (key, value)
                        for key, value in check_origin[3]
                    ),
                ),
            )
            derived_rows = tuple(
                (
                    owner,
                    name,
                    function,
                    code,
                    namespace,
                    tuple(
                        (key, stream._CHECK_ORIGIN) if key == "_CHECK_ORIGIN" else (key, value)
                        for key, value in bindings
                    ),
                    closure,
                    contents,
                )
                for (
                    owner,
                    name,
                    function,
                    code,
                    namespace,
                    bindings,
                    closure,
                    contents,
                ) in derived_rows
            )
            roles.setattr(stream, "_CORE_GUARD", core._MARKET_NATIVE_GUARD)
            roles.setattr(stream, "_SOURCE_ROWS", derived_rows)
            roles.setattr(stream, "STREAM_SOURCE_ROWS", derived_rows)
            roles.setattr(app, "_STREAM_ROWS", derived_rows)
            original_sources = app._SOURCES
            adapted = tuple(
                replace(
                    row,
                    bindings=tuple(
                        (key, core._MARKET_CLOSE_FACTORY)
                        if key == "_MARKET_CLOSE_FACTORY"
                        else (key, core._MARKET_NATIVE_GUARD)
                        if key == "_MARKET_NATIVE_GUARD"
                        else (key, stream._CORE_GUARD)
                        if key == "_CORE_GUARD"
                        else (key, stream._CHECK_ORIGIN)
                        if key == "_CHECK_ORIGIN"
                        else (key, value)
                        for key, value in row.bindings
                    ),
                )
                if (row.owner is core.PortalCoreClient and row.name in ("close", "subscribe"))
                or (row.owner is stream.HTTPMarketStream and row.name == "_check")
                else row
                for row in original_sources
            )
            assert len(adapted) == len(original_sources)
            assert all(
                new.raw is old.raw and new.code is old.code
                for new, old in zip(adapted, original_sources, strict=True)
            )
            roles.setattr(app, "_SOURCES", adapted)
            original_hub = data.native.service._hub
            data.native.service._hub = rig.hub
            try:
                yield data
            finally:
                try:
                    await data.native.client.close()
                finally:
                    await data.native.service.close()
                    data.native.service._hub = original_hub
    assert rig.hub._broker.subscriptions == 0


@dataclass
class Browser:
    messages: list[Message] = field(default_factory=list)
    queue: asyncio.Queue[Message] = field(default_factory=asyncio.Queue)
    started: asyncio.Event = field(default_factory=asyncio.Event)
    delivered: asyncio.Event = field(default_factory=asyncio.Event)
    block: asyncio.Event | None = None
    disconnect_secondary: BaseException | None = None
    terminal_primary: BaseException | None = None
    terminal: asyncio.Event = field(default_factory=asyncio.Event)
    terminal_block: asyncio.Event | None = None

    async def receive(self) -> Message:
        try:
            return await self.queue.get()
        except asyncio.CancelledError:
            if self.disconnect_secondary is not None:
                raise self.disconnect_secondary from None
            raise

    async def send(self, message: Message) -> None:
        if message["type"] == "http.response.start":
            self.started.set()
        if message["type"] == "http.response.body" and message.get("more_body"):
            self.delivered.set()
            if self.block is not None:
                await self.block.wait()
        if message["type"] == "http.response.body" and message.get("more_body") is False:
            self.terminal.set()
            if self.terminal_block is not None:
                await self.terminal_block.wait()
            if self.terminal_primary is not None:
                raise self.terminal_primary
        self.messages.append(message)

    async def close(self) -> None:
        await self.queue.put({"type": "http.disconnect"})

    async def run(
        self,
        data: http.HTTPData,
        cookie: str,
        *,
        query: str = "symbols=BTCUSDT",
        method: str = "GET",
        headers: tuple[tuple[bytes, bytes], ...] = (),
    ) -> None:
        await self.queue.put({"type": "http.request", "body": b"", "more_body": False})
        await http.exchange(
            data.application,
            stream.PATH + "?" + query,
            cookie=cookie,
            method=method,
            headers=headers,
            delivery=http.ASGIHooks(self.receive, self.send),
        )


async def wait(event: asyncio.Event) -> None:
    async with asyncio.timeout(3):
        await event.wait()


def test_paired_stream_actual_market_bytes_scalar_read_and_disconnect(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rig = hubrig.make_hub()

    async def scenario() -> None:
        async with stream_case(rig, tmp_path, monkeypatch) as data:
            cookie, csrf = await data.pair()
            before = data.observation()
            browser = Browser()
            task = asyncio.create_task(browser.run(data, cookie))
            try:
                await wait(browser.started)
                scalar = await http.exchange(data.application, cookie=cookie)
                assert scalar.status == 200
                await rig.hold(2)
                await wait(browser.delivered)
            finally:
                await browser.close()
                async with asyncio.timeout(3):
                    await task
            start = next(m for m in browser.messages if m["type"] == "http.response.start")
            assert start["status"] == 200
            headers = dict(start["headers"])
            assert headers[b"content-type"] == b"text/event-stream"
            assert headers[b"cache-control"] == b"no-store"
            assert b"content-length" not in headers
            assert b"set-cookie" not in headers
            chunks = [m["body"] for m in browser.messages if m.get("more_body")]
            assert chunks
            assert all(
                c.startswith(b"event: market\ndata: ") and c.endswith(b"\n\n") for c in chunks
            )
            payload = json.loads(chunks[0][20:-2])
            assert payload["verb"] == "market.update"
            assert payload["sequence"] == 1
            assert csrf.encode() not in b"".join(chunks)
            assert cookie.encode() not in b"".join(chunks)
            assert data.native.client._market_channel is None
            assert before == data.observation()

    hubrig.run_hub(rig, scenario)


@pytest.mark.parametrize(
    "query",
    ["", "symbols=", "symbols=BTCUSDT,BTCUSDT", "x=BTCUSDT", "symbols=BTCUSDT&symbols=ETHUSDT"],
)
def test_bad_query_never_reserves_native_stream(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, query: str
) -> None:
    rig = hubrig.make_hub()

    async def scenario() -> None:
        async with stream_case(rig, tmp_path, monkeypatch) as data:
            cookie, _ = await data.pair()
            browser = Browser()
            await browser.run(data, cookie, query=query)
            assert data.native.client._market_channel is None
            assert (
                next(m["status"] for m in browser.messages if m["type"] == "http.response.start")
                == 400
            )

    hubrig.run_hub(rig, scenario)


@pytest.mark.parametrize(
    "fault", ["unpaired", "head", "foreign-origin", "foreign-host", "foreign-site"]
)
def test_stream_admission_refuses_before_native_open(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    rig = hubrig.make_hub()

    async def scenario() -> None:
        async with stream_case(rig, tmp_path, monkeypatch) as data:
            cookie, _ = await data.pair()
            headers = {
                "foreign-origin": ((b"origin", b"https://foreign.invalid"),),
                "foreign-host": ((b"host", b"foreign.invalid"),),
                "foreign-site": ((b"sec-fetch-site", b"cross-site"),),
            }.get(fault, ())
            browser = Browser()
            await browser.run(
                data,
                "" if fault == "unpaired" else cookie,
                method="HEAD" if fault == "head" else "GET",
                headers=headers,
            )
            assert data.native.client._market_channel is None
            assert (
                next(m["status"] for m in browser.messages if m["type"] == "http.response.start")
                != 200
            )

    hubrig.run_hub(rig, scenario)


def test_idle_device_revocation_retires_stream_without_producer_event(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rig = hubrig.make_hub()

    async def scenario() -> None:
        async with stream_case(rig, tmp_path, monkeypatch) as data:
            cookie, _ = await data.pair()
            browser = Browser()
            task = asyncio.create_task(browser.run(data, cookie))
            await wait(browser.started)
            token = cookie.split("=", 1)[1]
            assert data.custody.revoke(token_digest(token))
            with pytest.raises(Exception, match="PORTAL_REQUEST_REFUSED"):
                async with asyncio.timeout(3):
                    await task
            assert not any(m.get("more_body") for m in browser.messages)
            assert data.native.client._market_channel is None

    hubrig.run_hub(rig, scenario)


def test_second_stream_refuses_without_disturbing_first(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rig = hubrig.make_hub()

    async def scenario() -> None:
        async with stream_case(rig, tmp_path, monkeypatch) as data:
            cookie, _ = await data.pair()
            first, second = Browser(), Browser()
            task = asyncio.create_task(first.run(data, cookie))
            try:
                await wait(first.started)
                channel = data.native.client._market_channel
                await second.run(data, cookie)
                assert (
                    next(m["status"] for m in second.messages if m["type"] == "http.response.start")
                    == 503
                )
                assert data.native.client._market_channel is channel
                await rig.hold(1)
                await wait(first.delivered)
            finally:
                await first.close()
                await task

    hubrig.run_hub(rig, scenario)


def test_slow_send_keeps_one_pull_and_disconnect_cancels_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rig = hubrig.make_hub()

    async def scenario() -> None:
        async with stream_case(rig, tmp_path, monkeypatch) as data:
            cookie, _ = await data.pair()
            browser = Browser(block=asyncio.Event())
            task = asyncio.create_task(browser.run(data, cookie))
            await wait(browser.started)
            await rig.hold(1)
            await wait(browser.delivered)
            channel = data.native.client._market_channel
            assert channel is not None
            sequence = channel._sequence
            await rig.hold(3)
            assert channel._sequence == sequence
            await browser.close()
            async with asyncio.timeout(3):
                await task
            assert data.native.client._market_channel is None

    hubrig.run_hub(rig, scenario)


def test_stream_security_kind_cannot_accept_read_facts(tmp_path: Path) -> None:
    with native_security.owners(tmp_path) as (_custody, security, _clock, _entropy):
        facts = policy.RequestFacts(
            method="GET",
            kind=policy.RequestKind.READ,
            host="172.31.0.2:8443",
            client_ip="192.168.0.100",
            origin=None,
            sec_fetch_site=None,
            content_type=None,
            csrf=None,
        )
        with (
            pytest.raises(Exception, match="PORTAL_REQUEST_REFUSED"),
            security.paired_stream(facts, None),
        ):
            raise AssertionError("read facts cannot authorize stream")


@pytest.mark.parametrize("target", ["current", "serializer"])
def test_source_change_while_send_is_blocked_never_delivers_more_market_bytes(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    target: str,
) -> None:
    rig = hubrig.make_hub()

    async def scenario() -> None:
        async with stream_case(rig, tmp_path, monkeypatch) as data:
            cookie, _ = await data.pair()
            browser = Browser(block=asyncio.Event())
            task = asyncio.create_task(browser.run(data, cookie))
            await wait(browser.started)
            await rig.hold(1)
            await wait(browser.delivered)
            function = stream._event if target == "serializer" else stream.HTTPMarketStream._check
            original = function.__code__

            def changed(*_args: object, **_kwargs: object) -> None:
                raise AssertionError("foreign delegate executed")

            try:
                function.__code__ = changed.__code__
                with pytest.raises(stream.StreamHeldError):
                    async with asyncio.timeout(3):
                        await task
            finally:
                function.__code__ = original
                await browser.close()
                await asyncio.gather(task, return_exceptions=True)
            assert data.native.client._market_channel is None
            assert not any(message.get("more_body") for message in browser.messages)

    hubrig.run_hub(rig, scenario)


@pytest.mark.parametrize("fault", ["disconnect", "cancel", "cleanup-error"])
def test_actual_stream_retirement_preserves_primary_and_explicit_cleanup_debt(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
) -> None:
    rig = hubrig.make_hub()

    async def scenario() -> None:
        async with stream_case(rig, tmp_path, monkeypatch) as data:
            cookie, _ = await data.pair()
            browser = Browser(block=asyncio.Event())
            task = asyncio.create_task(browser.run(data, cookie))
            await wait(browser.started)
            await rig.hold(1)
            await wait(browser.delivered)
            channel = data.native.client._market_channel
            assert channel is not None
            if fault == "cleanup-error":
                writer = channel._writer
                assert writer is not None
                original = writer.wait_closed

                async def refused_close() -> None:
                    await original()
                    raise OSError("TEST_CLOSE_DEBT")

                monkeypatch.setattr(writer, "wait_closed", refused_close)
                task.cancel()
                with pytest.raises(asyncio.CancelledError) as caught:
                    await task
                assert caught.value.__cause__ is not None
                assert data.native.client._market_channel is channel
                assert channel._cleanup is not None
                monkeypatch.setattr(writer, "wait_closed", original)
                # The original native close retains its failed task as debt;
                # no fresh reservation may pretend retirement completed.
                with pytest.raises(core.PortalCoreRefusedError):
                    data.native.client.subscribe(("BTCUSDT",))
            elif fault == "cancel":
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await task
                assert data.native.client._market_channel is None
            else:
                await browser.close()
                async with asyncio.timeout(3):
                    await task
                assert data.native.client._market_channel is None

    if fault == "cleanup-error":
        with pytest.raises(OSError, match="TEST_CLOSE_DEBT"):
            hubrig.run_hub(rig, scenario)
    else:
        hubrig.run_hub(rig, scenario)


async def healthy_roundtrip(data: http.HTTPData, cookie: str) -> None:
    browser = Browser()
    task = asyncio.create_task(browser.run(data, cookie))
    await wait(browser.started)
    await browser.close()
    async with asyncio.timeout(3):
        await task
    assert data.native.client._market_channel is None


def http_owner(data: http.HTTPData) -> app._HTTP:
    owner = cast("Mount", data.application.routes[-1]).app
    assert type(owner) is app._HTTP
    return owner


@pytest.mark.parametrize("fault", ["healthy", "terminal-send", "terminal-cancel"])
def test_genuine_event_eof_preserves_terminal_primary_and_actual_cleanup_secondary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    rig = hubrig.make_hub()

    async def scenario() -> None:
        async with stream_case(rig, tmp_path, monkeypatch) as data:
            cookie, _ = await data.pair()
            await healthy_roundtrip(data, cookie)
            primary: BaseException = (
                asyncio.CancelledError("TERMINAL_CANCEL")
                if fault == "terminal-cancel"
                else OSError("TERMINAL_SEND")
            )
            secondary = OSError("RECEIVE_TASK_CLEANUP")
            browser = Browser(
                terminal_primary=None if fault == "healthy" else primary,
                disconnect_secondary=None if fault == "healthy" else secondary,
            )
            with market._subscriptions() as subscriptions:
                task = asyncio.create_task(browser.run(data, cookie))
                await wait(browser.started)
                assert len(subscriptions) == 1
                owner = http_owner(data)
                held = owner._stream_owner
                assert held is not None
                channel = data.native.client._market_channel
                assert channel is not None
                descriptors = market._descriptors(channel)
                with market._channel_trace(channel) as trace:
                    subscriptions[0].close()
                    if fault == "healthy":
                        async with asyncio.timeout(3):
                            await task
                    else:
                        with pytest.raises(type(primary)) as caught:
                            async with asyncio.timeout(3):
                                await task
                        assert caught.value is primary
                        assert caught.value.__cause__ is secondary
                    trace.assert_retired(descriptors)
                assert browser.terminal.is_set()
                assert subscriptions[0].closed
                assert data.native.client._market_channel is None
                assert held._retired is True
                assert owner._stream_owner is None
            if fault == "healthy":
                assert browser.messages[-1] == {
                    "type": "http.response.body",
                    "body": b"",
                    "more_body": False,
                }
            else:
                assert not any(message.get("more_body") is False for message in browser.messages)
            await healthy_roundtrip(data, cookie)

    hubrig.run_hub(rig, scenario)


def mutation_target(fault: str) -> FunctionType:
    if fault == "error-code":
        return cast("FunctionType", stream.StreamHeldError.__init__)
    if fault in ("current-code", "current-binding"):
        return cast("FunctionType", stream.HTTPMarketStream._check)
    return cast("FunctionType", stream.HTTPMarketStream.retired)


@contextmanager
def changed_operation(
    held: stream.HTTPMarketStream, fault: str, patch: pytest.MonkeyPatch
) -> Iterator[None]:
    target = mutation_target(fault)
    original_code = target.__code__
    original_retired = stream.HTTPMarketStream.retired
    original_current = held._current
    try:
        if fault == "retired-class":
            patch.setattr(stream.HTTPMarketStream, "retired", _zero_cell_donor)
        elif fault == "current-binding":
            # _check has no cells; mutate its actual retained current operation.
            held._current = cast("Callable[[], None]", _zero_cell_donor)
        elif fault == "error-code":
            target.__code__ = _one_cell_donor_factory().__code__
        else:
            target.__code__ = _zero_cell_donor.__code__
        yield
    finally:
        target.__code__ = original_code
        patch.setattr(stream.HTTPMarketStream, "retired", original_retired)
        held._current = original_current


@pytest.mark.parametrize(
    "fault", ["retired-class", "retired-code", "error-code", "current-code", "current-binding"]
)
def test_post_await_source_refusal_never_dispatches_mutated_callable_and_restores(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    rig = hubrig.make_hub()

    async def scenario() -> None:
        async with stream_case(rig, tmp_path, monkeypatch) as data:
            cookie, _ = await data.pair()
            stream.stream_source_check()
            await healthy_roundtrip(data, cookie)
            browser = Browser(block=asyncio.Event())
            task = asyncio.create_task(browser.run(data, cookie))
            await wait(browser.started)
            await rig.hold(1)
            await wait(browser.delivered)
            owner = http_owner(data)
            held = owner._stream_owner
            assert held is not None
            channel = data.native.client._market_channel
            assert channel is not None
            descriptors = market._descriptors(channel)
            calls: list[object] = []

            donor_namespace = _zero_cell_donor.__globals__
            original_recorder = donor_namespace["_TEST_DONOR_CALLS"]
            monkeypatch.setattr(stream, "_TEST_DONOR_CALLS", calls, raising=False)
            try:
                donor_namespace["_TEST_DONOR_CALLS"] = calls
                assert donor_namespace["_TEST_DONOR_CALLS"] is calls
                assert vars(stream)["_TEST_DONOR_CALLS"] is calls
                with (
                    market._channel_trace(channel) as trace,
                    changed_operation(held, fault, monkeypatch),
                ):
                    with pytest.raises(stream.StreamHeldError):
                        async with asyncio.timeout(3):
                            await task
                    trace.assert_retired(descriptors)
            finally:
                donor_namespace["_TEST_DONOR_CALLS"] = original_recorder
                await browser.close()
                await asyncio.gather(task, return_exceptions=True)
            assert donor_namespace["_TEST_DONOR_CALLS"] is original_recorder
            assert calls == []
            assert owner._stream_owner is None
            assert data.native.client._market_channel is None
            assert not any(message.get("more_body") for message in browser.messages)
            stream.stream_source_check()
            await healthy_roundtrip(data, cookie)

    hubrig.run_hub(rig, scenario)


def test_error_constructor_code_refuses_before_first_consumer_without_donor_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    stream.stream_source_check()
    calls: list[object] = []
    monkeypatch.setattr(stream, "_TEST_DONOR_CALLS", calls, raising=False)
    donor = _one_cell_donor_factory()

    target = stream.StreamHeldError.__init__
    original = target.__code__
    try:
        target.__code__ = donor.__code__
        with pytest.raises(stream.StreamHeldError, match="PORTAL_STREAM_SOURCE_HELD"):
            stream.stream_source_check()
    finally:
        target.__code__ = original
    assert calls == []
    stream.stream_source_check()


def test_close_stream_retains_original_closer_after_class_replacement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rig = hubrig.make_hub()

    async def scenario() -> None:
        async with stream_case(rig, tmp_path, monkeypatch) as data:
            cookie, _ = await data.pair()
            await healthy_roundtrip(data, cookie)
            browser = Browser()
            task = asyncio.create_task(browser.run(data, cookie))
            await wait(browser.started)
            owner = http_owner(data)
            calls: list[object] = []
            original = stream.HTTPMarketStream.close

            async def donor(_owner: object) -> None:
                calls.append("closer")

            try:
                monkeypatch.setattr(stream.HTTPMarketStream, "close", donor)
                results = await asyncio.gather(owner.close_stream(), task, return_exceptions=True)
                assert all(
                    result is None or result is True or isinstance(result, stream.StreamHeldError)
                    for result in results
                )
            finally:
                monkeypatch.setattr(stream.HTTPMarketStream, "close", original)
                await browser.close()
                await asyncio.gather(task, return_exceptions=True)
            assert calls == []
            assert owner._stream_owner is None
            assert data.native.client._market_channel is None
            await healthy_roundtrip(data, cookie)

    hubrig.run_hub(rig, scenario)
