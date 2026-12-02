"""Original six-asset STATIC ASGI admission; Linux ordinary-role DATA only.

The existing real custody/Core fixture owns every positive. No paired cookie,
CSRF, Core response or cached liveness produces these immutable local bytes.
The resource-only Runtime controls do not start or bypass native PairUnix.
"""

from __future__ import annotations

import asyncio
import gc
import os
import sys
import weakref
from contextlib import contextmanager
from dataclasses import dataclass, field
from hashlib import sha256
from html.parser import HTMLParser
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from starlette.routing import Mount

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.dash import test_http_reads as reads
from tests.unit.dash.test_app import resource_runtime
from trader_dash import app, assets, core
from trader_domain import portal_security as policy

if TYPE_CHECKING:
    from collections.abc import Iterator
    from types import FrameType
    from typing import Literal

    from fastapi import FastAPI
    from starlette.types import Message, Receive, Scope, Send

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="actual ordinary-UID Linux DATA")
HOST = ((b"host", b"172.31.0.2:8443"),)


@dataclass(frozen=True)
class Probe:
    target: str = "/"
    method: str = "GET"
    headers: tuple[tuple[bytes, bytes], ...] = HOST
    body: bytes = b""
    scheme: str = "https"
    client: str | None = "192.168.0.100"


async def probe(
    application: FastAPI,
    options: Probe | None = None,
    *,
    delivery: Send | None = None,
    receiver: Receive | None = None,
) -> reads.Result:
    options = Probe() if options is None else options
    path, _separator, query = options.target.partition("?")
    messages: list[Message] = []
    consumed = False

    async def receive() -> Message:
        nonlocal consumed
        if receiver is not None:
            return await receiver()
        if consumed:
            return {"type": "http.disconnect"}
        consumed = True
        return {"type": "http.request", "body": options.body, "more_body": False}

    async def send(message: Message) -> None:
        if delivery is not None:
            await delivery(message)
        messages.append(message)

    scope: Scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": options.method,
        "scheme": options.scheme,
        "path": path,
        "raw_path": path.encode("ascii"),
        "root_path": "",
        "query_string": query.encode("ascii"),
        "headers": list(options.headers),
        "client": None if options.client is None else (options.client, 53000),
        "server": ("172.31.0.2", 8443),
    }
    await application(scope, receive, send)
    return reads.Result(messages)


def owner(value: reads.HTTPData) -> app._HTTP:
    mount = value.application.router.routes[0]
    assert isinstance(mount, Mount)
    http = mount.app
    assert type(http) is app._HTTP
    return http


def descriptors() -> dict[int, tuple[int, int, int, str]]:
    rows: dict[int, tuple[int, int, int, str]] = {}
    for path in list(Path("/proc/self/fd").iterdir()):
        descriptor = int(path.name)
        try:
            info = os.fstat(descriptor)
            target = str(path.readlink())
        except OSError:
            continue  # The original directory iterator's temporary descriptor.
        rows[descriptor] = info.st_dev, info.st_ino, info.st_mode, target
    return rows


@contextmanager
def calls_to_original_io() -> Iterator[list[str]]:
    previous = sys.getprofile()
    codes = {
        assets.PortalAssets.select.__code__: "asset_select",
        core._Endpoint.open.__code__: "native_core_open",
        core.PortalCoreClient.read.__code__: "paired_read",
        core.PortalCoreClient.disable.__code__: "paired_write",
        core.PortalCoreClient.health.__code__: "health",
    }
    observed: list[str] = []

    def observe(frame: FrameType, event: str, _argument: object) -> None:
        if event == "call" and frame.f_code in codes:
            observed.append(codes[frame.f_code])

    sys.setprofile(observe)
    try:
        yield observed
    finally:
        sys.setprofile(previous)
    assert sys.getprofile() is previous


def exact_asset(reply: reads.Result, route: str, method: str) -> None:
    spec = next(spec for spec in assets._SPECS if spec.route == route)
    raw = (Path(assets.__file__).parent / "static").joinpath(*spec.relative).read_bytes()
    assert sha256(raw).hexdigest() == spec.sha256
    assert len(raw) == spec.size
    assert reply.status == 200
    assert reply.body == (b"" if method == "HEAD" else raw)
    expected = {
        key.lower().encode("ascii"): value.encode("ascii")
        for key, value in policy.response_headers(spec.kind)
    }
    expected[b"content-type"] = spec.media_type.encode("ascii")
    expected[b"content-length"] = str(spec.size).encode("ascii")
    assert reply.headers == expected
    assert b"set-cookie" not in reply.headers
    assert b"strict-transport-security" not in reply.headers
    assert not any(key.startswith(b"access-control-") for key in reply.headers)
    assert [row["type"] for row in reply.messages] == [
        "http.response.start",
        "http.response.body",
    ]


@pytest.mark.parametrize(
    "route",
    [
        "/",
        "/static/app.82274458f24d99a0328bdd27e9f42049bac77e4aff548f38d70b50e9d381f5c7.css",
        "/static/app.3bb28b906d247a8231d4192c21f2b65825eca893c137f56f956829c87bfec67f.js",
        "/static/fonts/ArabicSans.ce85091f020920b65762b387b194ef59457ea5b25b760f2dcc35240a94bb8669.woff2",
        "/static/fonts/OFL.07fc70bfeb985cc1a87a8587d0a0c80bab11c86c9dc3fd95b6f0cb332f983e96.txt",
        "/static/PROVENANCE.370060f94656e00be11f9dec7e85fc7f850ba23e97e764c1f003bd3290325112.json",
    ],
)
@pytest.mark.parametrize("method", ["GET", "HEAD"])
def test_real_six_assets_use_exact_static_headers_and_original_package_bytes_without_pairing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, route: str, method: str
) -> None:
    async def run() -> None:
        async with reads.http_data(tmp_path, monkeypatch) as value:
            before, fds = value.observation(), descriptors()
            with calls_to_original_io() as calls:
                reply = await probe(value.application, Probe(target=route, method=method))
            observed = value.observation(), descriptors()
            exact_asset(reply, route, method)
            assert calls
            assert set(calls) == {"asset_select"}
            assert observed == (before, fds)
            assert not owner(value)._busy

    asyncio.run(run())


class _ClaudeShell(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.inputs: list[dict[str, str | None]] = []
        self.controls: dict[str, dict[str, str | None]] = {}

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        key = values.get("id")
        if key is not None:
            self.controls[key] = values
        if tag == "input":
            self.inputs.append(values)


def test_claude_shell_offers_a_code_field_and_explains_quota_terms(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        async with reads.http_data(tmp_path, monkeypatch) as value:
            shell = await probe(value.application)
            assert shell.status == 200
            markup = shell.body.decode("utf-8")
            document = _ClaudeShell()
            document.feed(markup)
            document.close()
            code = [row for row in document.inputs if row.get("id") == "claude-signin-code"]
            assert len(code) == 1
            assert (code[0].get("type"), code[0].get("autocomplete")) == ("text", "off")
            assert "name" not in code[0]
            assert all(row.get("type") != "password" for row in document.inputs)
            assert document.controls["discussion-refresh"]["type"] == "button"
            assert "formaction" not in document.controls["discussion-refresh"]
            assert document.controls["discussions"]["aria-labelledby"] == "discussion-title"
            assert document.controls["discussion-list"]["class"] == "account-list"
            assert "قد يخالف تبديل الحساب لمواصلة الاستخدام بعد بلوغ الحصة شروط المزوّد." in markup
            assert "البرنامج لا يطلب منك كلمة مرور." in markup
            assert "اختبار اتصال حساب Claude المفعّل" in markup
            link = document.controls["claude-signin-link"]
            assert link["rel"] == "noopener noreferrer"
            assert link["referrerpolicy"] == "no-referrer"
            assert "href" not in link
            assert "hidden" in link
            assert "hidden" in document.controls["claude-signin-url"]
            copy = document.controls["claude-signin-copy"]
            assert copy["type"] == "button"
            assert "hidden" in copy

    asyncio.run(run())


@pytest.mark.parametrize(
    ("options", "status"),
    [
        (Probe(method="POST"), 405),
        (Probe(client="172.31.0.1"), 403),
        (Probe(client="192.168.0.101"), 403),
        (Probe(client=None), 400),
        (Probe(scheme="http"), 400),
        (Probe(headers=((b"host", b"172.31.0.2:8444"),)), 400),
        (Probe(headers=(*HOST, *HOST)), 400),
        (Probe(headers=(*HOST, (b"cookie", b"a"), (b"cookie", b"b"))), 400),
        (Probe(headers=(*HOST, (b"content-length", b"1")), body=b"x"), 400),
        (Probe(headers=(*HOST, (b"transfer-encoding", b"chunked"))), 400),
        (Probe(target="/?page=1"), 400),
        (Probe(body=b"x"), 400),
    ],
)
def test_original_metadata_and_zero_body_refuse_before_asset_lookup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, options: Probe, status: int
) -> None:
    async def run() -> None:
        async with reads.http_data(tmp_path, monkeypatch) as value:
            before, fds = value.observation(), descriptors()
            with calls_to_original_io() as calls:
                reply = await probe(value.application, options)
            observed = value.observation(), descriptors()
            assert reply.status == status
            assert calls == []
            assert observed == (before, fds)
            assert reply.headers[b"cache-control"] == b"no-store"
            assert b"set-cookie" not in reply.headers
            assert len([row for row in reply.messages if row["type"] == "http.response.start"]) == 1

    asyncio.run(run())


@pytest.mark.parametrize(
    "target", ["/static/app.css", "/static/../index.html", "/index.html", "/unknown"]
)
def test_unknown_and_traversal_paths_do_not_select_assets_or_escape_existing_route_policy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, target: str
) -> None:
    async def run() -> None:
        async with reads.http_data(tmp_path, monkeypatch) as value:
            cookie, _csrf = await value.pair()
            before, fds = value.observation(), descriptors()
            with calls_to_original_io() as calls:
                reply = await probe(
                    value.application,
                    Probe(target=target, headers=(*HOST, (b"cookie", cookie.encode("ascii")))),
                )
            assert reply.status == 404
            assert calls == []
            assert value.observation() == before
            assert descriptors() == fds

    asyncio.run(run())


def test_static_stays_local_after_original_core_client_is_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        async with reads.http_data(tmp_path, monkeypatch) as value:
            await value.native.client.close()
            assert value.native.client._closed
            before, fds = value.observation(), descriptors()
            with calls_to_original_io() as calls:
                reply = await probe(value.application)
            exact_asset(reply, "/", "GET")
            assert calls
            assert set(calls) == {"asset_select"}
            assert value.observation() == before
            assert descriptors() == fds

    asyncio.run(run())


def test_actual_static_send_primary_preserves_resources_and_releases_operation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        async with reads.http_data(tmp_path, monkeypatch) as value:
            primary = LookupError("synthetic actual send DATA")
            attempted: list[str] = []
            before, fds = value.observation(), descriptors()

            async def delivery(message: Message) -> None:
                attempted.append(message["type"])
                raise primary

            with pytest.raises(LookupError, match="synthetic actual send DATA") as caught:
                await probe(value.application, delivery=delivery)
            assert caught.value is primary
            assert attempted == ["http.response.start"]
            assert (value.observation(), descriptors(), owner(value)._busy) == (before, fds, False)
            exact_asset(await probe(value.application), "/", "GET")

    asyncio.run(run())


def test_backpressured_asset_has_its_own_task_while_other_assets_and_health_complete(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        async with reads.http_data(tmp_path, monkeypatch) as value:
            runtime = resource_runtime(value)
            application = app._framework(runtime)
            entered, release = asyncio.Event(), asyncio.Event()
            before, fds = value.observation(), descriptors()

            async def slow(message: Message) -> None:
                if message["type"] == "http.response.body":
                    entered.set()
                    await release.wait()

            task = asyncio.create_task(probe(application, delivery=slow))
            try:
                async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                    await entered.wait()
                    assert task in runtime._static_operations
                    assert runtime._operation is None
                    css = next(
                        spec.route for spec in assets._SPECS if spec.relative == ("app.css",)
                    )
                    reply = await probe(application, Probe(target=css))
                    exact_asset(reply, css, "GET")
                    assert (await reads.exchange(application, "/healthz")).status == 200
                    assert task in runtime._static_operations
                    assert not task.done()
                    release.set()
                    exact_asset(await task, "/", "GET")
                assert not runtime._static_operations
                assert runtime._http is not None
                assert not runtime._http._static_tasks
                assert (value.observation(), descriptors()) == (before, fds)
            finally:
                release.set()
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
                await runtime.close()

    asyncio.run(run())


def test_cancelled_actual_static_send_releases_the_same_owned_http_operation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        async with reads.http_data(tmp_path, monkeypatch) as value:
            entered, release = asyncio.Event(), asyncio.Event()
            attempted: list[str] = []
            before, fds = value.observation(), descriptors()

            async def delivery(message: Message) -> None:
                attempted.append(message["type"])
                entered.set()
                await release.wait()

            task = asyncio.create_task(probe(value.application, delivery=delivery))
            try:
                async with asyncio.timeout(3):
                    await entered.wait()
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await task
                observed = value.observation(), descriptors(), owner(value)._busy, task.done()
            finally:
                release.set()
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
            assert attempted == ["http.response.start"]
            assert observed == (before, fds, False, True)
            exact_asset(await probe(value.application), "/", "GET")

    asyncio.run(run())


def test_original_runtime_owns_static_body_wait_and_joins_it_before_actual_custody_close(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        before = descriptors()
        async with reads.http_data(tmp_path, monkeypatch) as value:
            runtime = resource_runtime(value)
            application = app._framework(runtime)
            entered, release = asyncio.Event(), asyncio.Event()
            observations: list[tuple[bool, bool]] = []

            async def receive() -> Message:
                observations.append(
                    (asyncio.current_task() in runtime._static_operations, value.custody._closed)
                )
                entered.set()
                try:
                    await release.wait()
                finally:
                    observations.append(
                        (
                            asyncio.current_task() in runtime._static_operations,
                            value.custody._closed,
                        )
                    )
                return {"type": "http.request", "body": b"", "more_body": False}

            task = asyncio.create_task(probe(application, receiver=receive))
            try:
                async with asyncio.timeout(3):
                    await entered.wait()
                await runtime.close()
                result = await asyncio.gather(task, return_exceptions=True)
                observed = (
                    task.done(),
                    runtime._operation,
                    runtime._http is not None and runtime._http._closed,
                    value.native.client._closed,
                    runtime._pair is not None and runtime._pair._closed,
                    value.custody._closed,
                    runtime._cleanup is not None and runtime._cleanup.done(),
                    not runtime._static_operations,
                )
            finally:
                release.set()
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
                await runtime.close()
            assert observations == [(True, False), (True, False)]
            assert len(result) == 1
            assert isinstance(result[0], asyncio.CancelledError)
            assert observed == (True, None, True, True, True, True, True, True)
        assert descriptors() == before

    asyncio.run(run())


def test_static_send_uses_the_original_five_second_deadline_and_retires_its_operation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        async with reads.http_data(tmp_path, monkeypatch) as value:
            release = asyncio.Event()
            attempted: list[str] = []
            before, fds = value.observation(), descriptors()

            async def delivery(message: Message) -> None:
                attempted.append(message["type"])
                await release.wait()

            task = asyncio.create_task(probe(value.application, delivery=delivery))
            try:
                async with asyncio.timeout(8):
                    result = await asyncio.gather(task, return_exceptions=True)
                observed = value.observation(), descriptors(), owner(value)._busy, task.done()
            finally:
                release.set()
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
            assert len(result) == 1
            assert isinstance(result[0], TimeoutError)
            assert attempted == ["http.response.start"]
            assert observed == (before, fds, False, True)
            exact_asset(await probe(value.application), "/", "GET")

    asyncio.run(run())


_HTTP4_DONOR_CALLS: list[str] = []
_HTTP4_DONOR_HEADERS: dict[policy.ResponseKind, tuple[tuple[str, str], ...]] = {}


def fixed_api_refusal(sent: list[Message]) -> None:
    reply = reads.Result(sent)
    assert reply.status == 503
    assert reply.body == b'{"code":"PORTAL_REQUEST_REFUSED"}'
    expected = {
        key.lower().encode("ascii"): value.encode("ascii")
        for key, value in policy.response_headers(policy.ResponseKind.API)
    }
    expected[b"content-type"] = b"application/json"
    expected[b"content-length"] = str(len(reply.body)).encode("ascii")
    assert reply.headers == expected
    assert [row["type"] for row in sent] == ["http.response.start", "http.response.body"]

    # This restores the original namespace. No native-slot-reset assertion is made.


@dataclass(slots=True, weakref_slot=True)
class RequestLifetimeMarker:
    received: int = 0
    sent: int = 0


@dataclass
class ScalarRefusals:
    rows: list[tuple[int, bool, int]] = field(default_factory=list)
    wave_ids: set[int] = field(default_factory=set)


@contextmanager
def scalar_original_refusals(runtime: app._Runtime) -> Iterator[ScalarRefusals]:
    """Never retain an exception, frame, traceback, request marker or caller closure."""
    observed = ScalarRefusals()
    previous = sys.getprofile()
    refused_code = app._Runtime._refused.__code__

    def observe(
        frame: FrameType,
        event: Literal["call", "return", "c_call", "c_return", "c_exception"],
        argument: object,
    ) -> None:
        if (
            event == "call"
            and frame.f_code is refused_code
            and frame.f_locals.get("self") is runtime
        ):
            error = frame.f_locals.get("error")
            if isinstance(error, BaseException) and id(error) not in observed.wave_ids:
                observed.wave_ids.add(id(error))
                depth = 0
                trace = error.__traceback__
                while trace is not None:
                    depth += 1
                    trace = trace.tb_next
                observed.rows.append((id(error), type(error) is app.PortalHTTPHeldError, depth))
        if previous is not None:
            previous(frame, event, argument)

    sys.setprofile(observe)
    try:
        yield observed
    finally:
        sys.setprofile(previous)
    assert sys.getprofile() is previous


async def lifetime_request(
    application: FastAPI,
    entered: asyncio.Event,
    release: asyncio.Event,
    markers: list[weakref.ReferenceType[RequestLifetimeMarker]],
) -> tuple[reads.Result, int, int]:
    marker = RequestLifetimeMarker()
    markers.append(weakref.ref(marker))

    async def receive() -> Message:
        marker.received += 1
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(_message: Message) -> None:
        marker.sent += 1
        entered.set()
        await release.wait()

    reply = await probe(application, receiver=receive, delivery=send)
    return reply, marker.received, marker.sent


@dataclass(frozen=True)
class LifetimeWave:
    results: list[tuple[reads.Result, int, int]]
    completed: bool
    identities: tuple[int, ...]
    retired: tuple[bool, ...]
    resources: tuple[object, ...]

    def check(self, index: int, expected: tuple[object, ...]) -> None:
        assert self.completed
        assert len(self.identities) == len(set(self.identities)) == 2
        assert self.retired == (True,) * (2 * index)
        assert self.resources == expected
        for reply, received, sent in self.results:
            assert type(reply) is reads.Result
            fixed_api_refusal(reply.messages)
            assert (received, sent) == (0, 2)


async def lifetime_wave(
    value: reads.HTTPData,
    application: FastAPI,
    runtime: app._Runtime,
    refusals: ScalarRefusals,
    markers: list[weakref.ReferenceType[RequestLifetimeMarker]],
    tasks_before: set[asyncio.Task[object]],
) -> LifetimeWave:
    refusals.wave_ids.clear()
    entered = [asyncio.Event(), asyncio.Event()]
    release = asyncio.Event()
    pending = [
        asyncio.create_task(lifetime_request(application, signal, release, markers))
        for signal in entered
    ]
    try:
        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
            await asyncio.gather(*(signal.wait() for signal in entered))
            # Both original typed refusals are still alive in actual sends.
            identities = tuple(refusals.wave_ids)
            release.set()
            results = await asyncio.gather(*pending)
        completed = all(task.done() for task in pending)
    finally:
        release.set()
        for task in pending:
            task.cancel()
        await asyncio.gather(*pending, return_exceptions=True)
    pending = []
    gc.collect()
    return LifetimeWave(
        results,
        completed,
        identities,
        tuple(reference() is None for reference in markers),
        (
            value.observation(),
            descriptors(),
            asyncio.all_tasks() == tasks_before,
            runtime._operation,
            runtime._failure,
            runtime._http is not None and runtime._http._busy,
        ),
    )


def test_repeated_concurrent_preentry_holds_retire_actual_request_markers_and_tracebacks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        outer_fds = descriptors()
        async with reads.http_data(tmp_path, monkeypatch) as value:
            runtime = resource_runtime(value)
            application = app._framework(runtime)
            exact_asset(await probe(application), "/", "GET")
            before, fds, tasks_before = value.observation(), descriptors(), asyncio.all_tasks()
            markers: list[weakref.ReferenceType[RequestLifetimeMarker]] = []
            runtime._closing = True
            try:
                with (
                    calls_to_original_io() as calls,
                    scalar_original_refusals(runtime) as refusals,
                ):
                    waves = [
                        await lifetime_wave(
                            value, application, runtime, refusals, markers, tasks_before
                        )
                        for _wave in range(3)
                    ]
                    observed = (), tuple(calls), tuple(refusals.rows)
                assert observed[:2] == ((), ())
                assert len(observed[2]) == 6
                assert all(typed for _identity, typed, _depth in observed[2])
                depths = tuple(depth for _identity, _typed, depth in observed[2])
                assert min(depths) > 0
                assert max(depths) == min(depths)
                for index, wave in enumerate(waves, 1):
                    wave.check(index, (before, fds, True, None, None, False))
                runtime._closing = False
                exact_asset(await probe(application), "/", "GET")
            finally:
                await runtime.close()
        assert descriptors() == outer_fds

    asyncio.run(run())
