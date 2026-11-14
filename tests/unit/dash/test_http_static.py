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
from pathlib import Path
from types import FunctionType
from typing import TYPE_CHECKING

import pytest
from starlette.routing import Mount

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.dash import test_http_reads as reads
from tests.unit.dash.test_app import resource_runtime
from trader_dash import app, assets, core, security
from trader_dash.devices import CustodyHeldError
from trader_domain import portal_security as policy

if TYPE_CHECKING:
    from collections.abc import Iterator
    from types import CodeType, FrameType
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
        "/static/app.d42250794fd630e17fe5eb0b353b87730f4fafc7134afc7c662623f2a20cc9da.css",
        "/static/app.ade5dd008f28f825e4a530105efc51b9564596eb0b7ec45b1ab91375151ec642.js",
        "/static/fonts/ArabicSans.ce85091f020920b65762b387b194ef59457ea5b25b760f2dcc35240a94bb8669.woff2",
        "/static/fonts/OFL.07fc70bfeb985cc1a87a8587d0a0c80bab11c86c9dc3fd95b6f0cb332f983e96.txt",
        "/static/PROVENANCE.2eb296b7f6b6dc48e2929be225390d85d956244faf4fb36287440a5b51a68776.json",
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
            observed = value.observation(), descriptors(), tuple(value.security.events())
            exact_asset(reply, route, method)
            assert calls
            assert set(calls) == {"asset_select"}
            assert observed == (before, fds, ())
            assert not owner(value)._busy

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


@pytest.mark.parametrize(
    "fault", ["policy", "bundle", "entry", "instance-current", "guard-code", "select-code"]
)
def test_actual_send_resumption_rejects_changed_selected_originals_without_second_start(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    async def run() -> None:
        async with reads.http_data(tmp_path, monkeypatch) as value:
            http = owner(value)
            original_bundle = http._assets
            original_entry = original_bundle.select("/")
            assert original_entry is not None
            before, fds = value.observation(), descriptors()
            attempted: list[str] = []
            foreign: list[str] = []
            namespace = vars(value.security)
            prior = dict(namespace)

            def donor(*_arguments: object) -> None:
                foreign.append("called")

            def forbidden(_self: object, _path: str) -> None:
                raise AssertionError("foreign selected code must never execute")

            saved_policy, saved_entries, saved_body, saved_guard, saved_select = (
                value.security._policy.allowed_clients,
                original_bundle._entries,
                original_entry.body,
                security._static_scope.__code__,
                assets.PortalAssets.select.__code__,
            )
            with monkeypatch.context() as mutation:
                try:

                    async def delivery(message: Message) -> None:
                        attempted.append(message["type"])
                        if message["type"] != "http.response.start":
                            return
                        if fault == "policy":
                            object.__setattr__(
                                value.security._policy, "allowed_clients", ("192.168.0.101",)
                            )
                        elif fault == "bundle":
                            original_bundle._entries = ()
                        elif fault == "entry":
                            object.__setattr__(original_entry, "body", b"changed DATA")
                        elif fault == "instance-current":
                            mutation.setitem(namespace, "_static_current", donor)
                        elif fault == "guard-code":
                            security._static_scope.__code__ = forbidden.__code__
                        else:
                            assets.PortalAssets.select.__code__ = forbidden.__code__

                    with pytest.raises(
                        (
                            app.PortalHTTPHeldError,
                            assets.PortalAssetsHeldError,
                            CustodyHeldError,
                        )
                    ):
                        await probe(value.application, delivery=delivery)
                    observed = (
                        tuple(attempted),
                        tuple(foreign),
                        value.observation(),
                        descriptors(),
                        http._busy,
                    )
                finally:
                    object.__setattr__(value.security._policy, "allowed_clients", saved_policy)
                    original_bundle._entries = saved_entries
                    object.__setattr__(original_entry, "body", saved_body)
                    security._static_scope.__code__ = saved_guard
                    assets.PortalAssets.select.__code__ = saved_select
            assert namespace.keys() == prior.keys()
            assert all(namespace[key] is value for key, value in prior.items())
            assert observed == (("http.response.start",), (), before, fds, False)
            restored = await probe(value.application)
            exact_asset(restored, "/", "GET")
            assert http._assets is original_bundle

    asyncio.run(run())


@pytest.mark.parametrize("drift", [False, True])
def test_actual_send_primary_is_preserved_under_static_postcheck_refusal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, drift: bool
) -> None:
    async def run() -> None:
        async with reads.http_data(tmp_path, monkeypatch) as value:
            primary = LookupError("synthetic actual send DATA")
            attempted: list[str] = []
            before, fds = value.observation(), descriptors()
            original = value.security._policy.allowed_clients

            async def delivery(message: Message) -> None:
                attempted.append(message["type"])
                if drift:
                    object.__setattr__(
                        value.security._policy, "allowed_clients", ("192.168.0.101",)
                    )
                raise primary

            try:
                with pytest.raises(LookupError, match="synthetic actual send DATA") as caught:
                    await probe(value.application, delivery=delivery)
                observed = value.observation(), descriptors(), owner(value)._busy
            finally:
                object.__setattr__(value.security._policy, "allowed_clients", original)
            assert caught.value is primary
            assert attempted == ["http.response.start"]
            assert observed == (before, fds, False)
            if drift:
                assert "PORTAL_STATIC_POSTCHECK_REFUSED_OR_HELD" in primary.__notes__
            exact_asset(await probe(value.application), "/", "GET")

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
                    (runtime._operation is asyncio.current_task(), value.custody._closed)
                )
                entered.set()
                try:
                    await release.wait()
                finally:
                    observations.append(
                        (runtime._operation is asyncio.current_task(), value.custody._closed)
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
                )
            finally:
                release.set()
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
                await runtime.close()
            assert observations == [(True, False), (True, False)]
            assert len(result) == 1
            assert isinstance(result[0], asyncio.CancelledError)
            assert observed == (True, None, True, True, True, True, True)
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


def header_code_donor(kind: policy.ResponseKind) -> tuple[tuple[str, str], ...]:
    _HTTP4_DONOR_CALLS.append("header-code")
    return _HTTP4_DONOR_HEADERS[kind]


@contextmanager
def header_drift(patch: pytest.MonkeyPatch, placement: str, foreign: list[str]) -> Iterator[None]:
    original = policy.response_headers
    original_code = original.__code__
    declared = {kind: original(kind) for kind in policy.ResponseKind}

    def alias_donor(kind: policy.ResponseKind) -> tuple[tuple[str, str], ...]:
        foreign.append("header-alias")
        return declared[kind]

    namespace = vars(policy)
    before = dict(namespace)
    with patch.context() as mutation:
        if placement == "alias":
            mutation.setattr(policy, "response_headers", alias_donor)
        else:
            mutation.setitem(namespace, "_HTTP4_DONOR_CALLS", foreign)
            mutation.setitem(namespace, "_HTTP4_DONOR_HEADERS", declared)
            mutation.setattr(original, "__code__", header_code_donor.__code__)
        yield
    assert policy.response_headers is original
    assert original.__code__ is original_code
    assert namespace.keys() == before.keys()
    assert all(namespace[key] is value for key, value in before.items())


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


@pytest.mark.parametrize("placement", ["alias", "code"])
@pytest.mark.parametrize("body_primary", [False, True])
def test_body_wait_header_source_hold_uses_retained_api_operands_without_foreign_callback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, placement: str, *, body_primary: bool
) -> None:
    async def run() -> None:
        async with reads.http_data(tmp_path, monkeypatch) as value:
            runtime = resource_runtime(value)
            application = app._framework(runtime)
            exact_asset(await probe(application), "/", "GET")
            before, fds = value.observation(), descriptors()
            entered, release = asyncio.Event(), asyncio.Event()
            primary = LookupError("original suspended body DATA")
            foreign: list[str] = []
            sent: list[Message] = []
            ownership: list[tuple[bool, bool]] = []

            async def receive() -> Message:
                ownership.append(
                    (runtime._operation is asyncio.current_task(), value.custody._closed)
                )
                entered.set()
                await release.wait()
                if body_primary:
                    raise primary
                return {"type": "http.request", "body": b"", "more_body": False}

            async def delivery(message: Message) -> None:
                sent.append(message)

            task = asyncio.create_task(probe(application, receiver=receive, delivery=delivery))
            try:
                async with asyncio.timeout(3):
                    await entered.wait()
                with calls_to_original_io() as calls, header_drift(monkeypatch, placement, foreign):
                    release.set()
                    async with asyncio.timeout(3):
                        result = await asyncio.gather(task, return_exceptions=True)
                    observed = (
                        tuple(foreign),
                        tuple(calls),
                        value.observation(),
                        descriptors(),
                        task.done(),
                        runtime._operation,
                        runtime._http is not None and runtime._http._busy,
                        tuple(value.security.events()),
                    )
                assert observed[:7] == ((), (), before, fds, True, None, False)
                assert ownership == [(True, False)]
                assert len(result) == 1
                if body_primary:
                    assert result[0] is primary
                    assert observed[7][-1].code is security.AdmissionReason.OWNER_HELD
                else:
                    assert isinstance(result[0], (CustodyHeldError, app.PortalHTTPHeldError))
                fixed_api_refusal(sent)
                exact_asset(await probe(application), "/", "GET")
            finally:
                release.set()
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
                await runtime.close()

    asyncio.run(run())


@contextmanager
def held_constructor_drift(patch: pytest.MonkeyPatch, foreign: list[str]) -> Iterator[None]:
    namespace = type.__getattribute__(CustodyHeldError, "__dict__")
    before = dict(namespace)
    assert "__init__" not in before
    assert "__new__" not in before

    def donor(instance: CustodyHeldError, *arguments: object) -> None:
        foreign.append("held-init")
        RuntimeError.__init__(instance, *arguments)

    with patch.context() as mutation:
        mutation.setattr(CustodyHeldError, "__init__", donor, raising=False)
        yield
    current = type.__getattribute__(CustodyHeldError, "__dict__")
    assert current.keys() == before.keys()
    assert all(current[key] is value for key, value in before.items())
    # This restores the original namespace. No native-slot-reset assertion is made.


@dataclass
class HeldProbe:
    """Only actual ASGI transport suspension DATA, no admission or readiness."""

    placement: str
    body_primary: bool
    primary: LookupError
    entered: asyncio.Event = field(default_factory=asyncio.Event)
    release: asyncio.Event = field(default_factory=asyncio.Event)
    sent: list[Message] = field(default_factory=list)

    async def receive(self) -> Message:
        if self.placement == "body":
            self.entered.set()
            await self.release.wait()
            if self.body_primary:
                raise self.primary
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(self, message: Message) -> None:
        self.sent.append(message)
        if self.placement == "send" and message["type"] == "http.response.start":
            self.entered.set()
            await self.release.wait()
            if self.body_primary:
                raise self.primary


@dataclass
class HeldErrors:
    """Bounded new-control observation, never used by the lifetime control."""

    created: list[CustodyHeldError] = field(default_factory=list)
    refused: list[CustodyHeldError] = field(default_factory=list)

    def check_handled(self, outcome: reads.Result | BaseException, *, typed: bool) -> None:
        assert type(outcome) is reads.Result
        fixed_api_refusal(outcome.messages)
        if typed:
            assert len(self.refused) == 1
            assert any(error is self.refused[0] for error in self.created)

    def check_result(
        self, outcome: reads.Result | BaseException, transport: HeldProbe, runtime: app._Runtime
    ) -> None:
        if transport.placement == "pre-entry":
            assert type(outcome) is reads.Result
            fixed_api_refusal(outcome.messages)
            assert not transport.entered.is_set()
            assert len(self.refused) == 1
            assert any(error is self.refused[0] for error in self.created)
            assert runtime._failure is None
        elif transport.body_primary:
            assert outcome is transport.primary
        else:
            assert type(outcome) is CustodyHeldError
            assert any(error is outcome for error in self.created)


@contextmanager
def original_held_errors(
    owner: security.PortalSecurity, runtime: app._Runtime
) -> Iterator[HeldErrors]:
    previous = sys.getprofile()
    create_code = security.PortalSecurity._static_error_current.__code__
    refused_code = app._Runtime._refused.__code__
    observed = HeldErrors()

    def observe(
        frame: FrameType,
        event: Literal["call", "return", "c_call", "c_return", "c_exception"],
        argument: object,
    ) -> None:
        if (
            event == "return"
            and frame.f_code is create_code
            and frame.f_locals.get("self") is owner
        ):
            error = frame.f_locals.get("held_error")
            if type(error) is CustodyHeldError:
                observed.created.append(error)
        if (
            event == "call"
            and frame.f_code is refused_code
            and frame.f_locals.get("self") is runtime
        ):
            error = frame.f_locals.get("error")
            if type(error) is CustodyHeldError:
                observed.refused.append(error)
        if previous is not None:
            previous(frame, event, argument)

    sys.setprofile(observe)
    try:
        yield observed
    finally:
        sys.setprofile(previous)
    assert sys.getprofile() is previous


@pytest.mark.parametrize("placement", ["pre-entry", "body", "send"])
@pytest.mark.parametrize("body_primary", [False, True])
def test_existing_typed_hold_never_dispatches_a_changed_held_error_constructor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, placement: str, *, body_primary: bool
) -> None:
    async def run() -> None:
        async with reads.http_data(tmp_path, monkeypatch) as value:
            runtime = resource_runtime(value)
            application = app._framework(runtime)
            exact_asset(await probe(application), "/", "GET")
            before, fds = value.observation(), descriptors()
            primary = LookupError("actual body or send primary DATA")
            transport = HeldProbe(placement=placement, body_primary=body_primary, primary=primary)
            foreign: list[str] = []

            task: asyncio.Task[reads.Result] | None = None
            try:
                if placement == "pre-entry":
                    with (
                        held_constructor_drift(monkeypatch, foreign),
                        calls_to_original_io() as calls,
                        original_held_errors(value.security, runtime) as held_observed,
                    ):
                        task = asyncio.create_task(
                            probe(application, receiver=transport.receive, delivery=transport.send)
                        )
                        async with asyncio.timeout(3):
                            result = await asyncio.gather(task, return_exceptions=True)
                        observed = tuple(foreign), tuple(calls), value.observation(), descriptors()
                else:
                    task = asyncio.create_task(
                        probe(application, receiver=transport.receive, delivery=transport.send)
                    )
                    async with asyncio.timeout(3):
                        await transport.entered.wait()
                    with (
                        held_constructor_drift(monkeypatch, foreign),
                        calls_to_original_io() as calls,
                        original_held_errors(value.security, runtime) as held_observed,
                    ):
                        transport.release.set()
                        async with asyncio.timeout(3):
                            result = await asyncio.gather(task, return_exceptions=True)
                        observed = tuple(foreign), tuple(calls), value.observation(), descriptors()
                assert observed == ((), (), before, fds)
                assert len(result) == 1
                held_observed.check_result(result[0], transport, runtime)
                if placement == "send":
                    assert [row["type"] for row in transport.sent] == ["http.response.start"]
                else:
                    fixed_api_refusal(transport.sent)
                assert task.done()
                assert runtime._operation is None
                exact_asset(await probe(application), "/", "GET")
            finally:
                transport.release.set()
                if task is not None:
                    task.cancel()
                    await asyncio.gather(task, return_exceptions=True)
                await runtime.close()

    asyncio.run(run())


def test_native_held_constructor_is_qualified_before_any_new_security_owner_fields(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        async with reads.http_data(tmp_path, monkeypatch) as value:
            exact_asset(await probe(value.application), "/", "GET")
            before, fds = value.observation(), descriptors()
            foreign: list[str] = []
            previous = sys.getprofile()
            original_code = security.PortalSecurity.__init__.__code__
            owners: list[tuple[str, ...]] = []

            def observe(frame: FrameType, event: str, _argument: object) -> None:
                if event == "return" and frame.f_code is original_code:
                    new_owner = frame.f_locals.get("self")
                    assert type(new_owner) is security.PortalSecurity
                    owners.append(tuple(vars(new_owner)))

            try:
                with held_constructor_drift(monkeypatch, foreign):
                    sys.setprofile(observe)
                    with pytest.raises(security._SourceHeldError):
                        security.PortalSecurity(value.custody)
                    observed = tuple(foreign), value.observation(), descriptors(), tuple(owners)
            finally:
                sys.setprofile(previous)
            assert observed == ((), before, fds, ((),))
            assert sys.getprofile() is previous
            # A new genuine constructor after exact namespace restoration is a native control,
            # not proof that any C slot was reset.
            fresh = security.PortalSecurity(value.custody)
            first, second = fresh._static_error_current(), fresh._static_error_current()
            assert type(first) is CustodyHeldError
            assert type(second) is CustodyHeldError
            assert first is not second
            assert "_static_held" not in vars(fresh)
            assert "_original_static_held" not in vars(fresh)
            exact_asset(await probe(value.application), "/", "GET")

    asyncio.run(run())


def test_changed_held_constructor_cannot_block_original_runtime_resource_retirement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        before = descriptors()
        async with reads.http_data(tmp_path, monkeypatch) as value:
            runtime = resource_runtime(value)
            application = app._framework(runtime)
            exact_asset(await probe(application), "/", "GET")
            transport = HeldProbe(
                placement="body", body_primary=False, primary=LookupError("unused transport DATA")
            )
            foreign: list[str] = []
            task = asyncio.create_task(
                probe(application, receiver=transport.receive, delivery=transport.send)
            )
            try:
                async with asyncio.timeout(3):
                    await transport.entered.wait()
                with (
                    held_constructor_drift(monkeypatch, foreign),
                    original_held_errors(value.security, runtime) as held_observed,
                ):
                    async with asyncio.timeout(3):
                        result = await asyncio.gather(runtime.close(), return_exceptions=True)
                    caller = await asyncio.gather(task, return_exceptions=True)
                    observed = (
                        tuple(foreign),
                        runtime._operation,
                        task.done(),
                        value.native.client._closed,
                        runtime._pair is not None and runtime._pair._closed,
                        value.custody._closed,
                        runtime._cleanup is not None and runtime._cleanup.done(),
                        runtime._failure,
                    )
                assert observed == (
                    (),
                    None,
                    True,
                    True,
                    True,
                    True,
                    True,
                    result[0],
                )
                assert len(result) == 1
                assert type(result[0]) is CustodyHeldError
                assert any(error is result[0] for error in held_observed.created)
                assert len(caller) == 1
                assert isinstance(caller[0], asyncio.CancelledError)
            finally:
                transport.release.set()
                task.cancel()
                await asyncio.gather(task, runtime.close(), return_exceptions=True)
        assert descriptors() == before

    asyncio.run(run())


@pytest.mark.parametrize("placement", ["alias", "code"])
@pytest.mark.parametrize("send_primary", [False, True])
def test_started_static_send_header_drift_keeps_primary_without_retransmitting(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, placement: str, *, send_primary: bool
) -> None:
    async def run() -> None:
        async with reads.http_data(tmp_path, monkeypatch) as value:
            runtime = resource_runtime(value)
            application = app._framework(runtime)
            exact_asset(await probe(application), "/", "GET")
            before, fds = value.observation(), descriptors()
            entered, release = asyncio.Event(), asyncio.Event()
            primary = LookupError("original suspended send DATA")
            foreign: list[str] = []
            sent: list[Message] = []

            async def delivery(message: Message) -> None:
                sent.append(message)
                entered.set()
                await release.wait()
                if send_primary:
                    raise primary

            task = asyncio.create_task(probe(application, delivery=delivery))
            try:
                async with asyncio.timeout(3):
                    await entered.wait()
                with calls_to_original_io() as calls, header_drift(monkeypatch, placement, foreign):
                    release.set()
                    async with asyncio.timeout(3):
                        result = await asyncio.gather(task, return_exceptions=True)
                    observed = (
                        tuple(foreign),
                        tuple(calls),
                        value.observation(),
                        descriptors(),
                        task.done(),
                        runtime._operation,
                        runtime._http is not None and runtime._http._busy,
                        tuple(value.security.events()),
                    )
                assert observed == ((), (), before, fds, True, None, False, ())
                assert len(result) == 1
                if send_primary:
                    assert result[0] is primary
                else:
                    assert isinstance(result[0], (CustodyHeldError, app.PortalHTTPHeldError))
                assert [row["type"] for row in sent] == ["http.response.start"]
                assert sent[0]["status"] == 200
                assert dict(sent[0]["headers"])[b"cache-control"] == b"no-store"
                exact_asset(await probe(application), "/", "GET")
            finally:
                release.set()
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
                await runtime.close()

    asyncio.run(run())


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
                observed.rows.append((id(error), type(error) is CustodyHeldError, depth))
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
            foreign: list[str] = []
            markers: list[weakref.ReferenceType[RequestLifetimeMarker]] = []
            try:
                with (
                    held_constructor_drift(monkeypatch, foreign),
                    calls_to_original_io() as calls,
                    scalar_original_refusals(runtime) as refusals,
                ):
                    waves = [
                        await lifetime_wave(
                            value, application, runtime, refusals, markers, tasks_before
                        )
                        for _wave in range(3)
                    ]
                    observed = tuple(foreign), tuple(calls), tuple(refusals.rows)
                assert observed[:2] == ((), ())
                assert len(observed[2]) == 6
                assert all(typed for _identity, typed, _depth in observed[2])
                depths = tuple(depth for _identity, _typed, depth in observed[2])
                assert min(depths) > 0
                assert max(depths) == min(depths)
                for index, wave in enumerate(waves, 1):
                    wave.check(index, (before, fds, True, None, None, False))
                exact_asset(await probe(application), "/", "GET")
            finally:
                await runtime.close()
        assert descriptors() == outer_fds

    asyncio.run(run())


_HTTP4_SOURCE_CALLS: list[str] = []


def static_scope_code_donor(_owner: object, _facts: object, _error: object) -> None:
    """Native module-function negative DATA matches the original docstring flag."""
    _HTTP4_SOURCE_CALLS.append("foreign-static-source")


class NativeCodeDonors:
    def static_body(self, _facts: object) -> Iterator[None]:
        """Native method-shaped negative DATA, not an installed product callback."""
        _HTTP4_SOURCE_CALLS.append("foreign-static-source")
        yield None

    def definition_check(self) -> None:
        _HTTP4_SOURCE_CALLS.append("foreign-definition-check")


def compatible_native_code(target: object, donor: object) -> CodeType:
    assert type(target) is FunctionType
    assert type(donor) is FunctionType
    assert target.__closure__ is None
    assert donor.__closure__ is None
    assert target.__code__.co_freevars == donor.__code__.co_freevars == ()
    assert target.__code__.co_flags == donor.__code__.co_flags
    return donor.__code__


@contextmanager
def source_code_data(
    patch: pytest.MonkeyPatch, namespace: dict[str, object], foreign: list[str]
) -> Iterator[None]:
    absent = object()
    prior = namespace.get("_HTTP4_SOURCE_CALLS", absent)
    with patch.context() as mutation:
        mutation.setitem(namespace, "_HTTP4_SOURCE_CALLS", foreign)
        yield
    assert namespace.get("_HTTP4_SOURCE_CALLS", absent) is prior


@pytest.mark.parametrize("fault", ["guard-alias", "body-code", "wrapper-closure", "guard-code"])
def test_actual_asgi_importer_rejects_static_guard_and_body_drift_before_foreign_dispatch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    async def run() -> None:
        async with reads.http_data(tmp_path, monkeypatch) as value:
            runtime = resource_runtime(value)
            application = app._framework(runtime)
            exact_asset(await probe(application), "/", "GET")
            before, fds = value.observation(), descriptors()
            foreign: list[str] = []
            transport = HeldProbe(
                placement="pre-entry", body_primary=False, primary=LookupError("unused DATA")
            )
            wrapper, original_guard, original_body = (
                security.PortalSecurity.static,
                security._HTTP_STATIC_GUARD,
                security._HTTP_STATIC_BODY.function,
            )
            closure = wrapper.__closure__
            assert closure is not None
            assert len(closure) == 1
            original_cell, original_code, guard_code = (
                closure[0].cell_contents,
                original_body.__code__,
                security._static_scope.__code__,
            )

            def generator_donor(*_arguments: object) -> Iterator[None]:
                foreign.append("foreign-static-body")
                yield None

            try:
                with (
                    monkeypatch.context() as mutation,
                    calls_to_original_io() as calls,
                    source_code_data(monkeypatch, vars(security), foreign),
                    original_held_errors(value.security, runtime) as held_observed,
                ):
                    if fault == "guard-alias":
                        replacement = [*original_guard]
                        mutation.setattr(security, "_HTTP_STATIC_GUARD", tuple(replacement))
                    elif fault == "body-code":
                        mutation.setattr(
                            original_body,
                            "__code__",
                            compatible_native_code(original_body, NativeCodeDonors.static_body),
                        )
                    elif fault == "wrapper-closure":
                        mutation.setattr(closure[0], "cell_contents", generator_donor)
                    else:
                        mutation.setattr(
                            security._static_scope,
                            "__code__",
                            compatible_native_code(security._static_scope, static_scope_code_donor),
                        )
                    task = asyncio.create_task(
                        probe(application, receiver=transport.receive, delivery=transport.send)
                    )
                    async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                        outcomes = await asyncio.gather(task, return_exceptions=True)
                    observed = (
                        tuple(foreign),
                        tuple(calls),
                        value.observation(),
                        descriptors(),
                        runtime._operation,
                        runtime._failure,
                        task.done(),
                        runtime._http is not None and runtime._http._busy,
                    )
                assert observed == ((), (), before, fds, None, None, True, False)
                assert not transport.entered.is_set()
                fixed_api_refusal(transport.sent)
                held_observed.check_handled(outcomes[0], typed=fault == "guard-code")
                assert (
                    security._HTTP_STATIC_GUARD is original_guard,
                    wrapper.__closure__ is closure,
                    closure[0].cell_contents is original_cell,
                    original_body.__code__ is original_code,
                    security._static_scope.__code__ is guard_code,
                ) == (True,) * 5
                exact_asset(await probe(application), "/", "GET")
            finally:
                await runtime.close()

    asyncio.run(run())


@contextmanager
def definition_verifier_drift(
    patch: pytest.MonkeyPatch, fault: str, foreign: list[str]
) -> Iterator[None]:
    owner = security._Definition
    original = owner.check
    original_code, original_closure = original.__code__, original.__closure__
    namespace = type.__getattribute__(owner, "__dict__")
    before = dict(namespace)

    def alias(definition: security._Definition) -> None:
        foreign.append("foreign-definition-check")
        original(definition)

    with patch.context() as mutation, source_code_data(patch, vars(security), foreign):
        if fault == "alias":
            mutation.setattr(owner, "check", alias)
        else:
            mutation.setattr(
                original,
                "__code__",
                compatible_native_code(original, NativeCodeDonors.definition_check),
            )
        yield
    current = type.__getattribute__(owner, "__dict__")
    assert current.keys() == before.keys()
    assert all(current[key] is value for key, value in before.items())
    assert owner.check is original
    assert original.__code__ is original_code
    assert original.__closure__ is original_closure


@contextmanager
def original_verifier_errors(runtime: app._Runtime) -> Iterator[HeldErrors]:
    previous = sys.getprofile()
    checker_code = security.http_source_check.__code__
    refused_code = app._Runtime._refused.__code__
    observed = HeldErrors()

    def observe(
        frame: FrameType,
        event: Literal["call", "return", "c_call", "c_return", "c_exception"],
        argument: object,
    ) -> None:
        if event == "return" and frame.f_code is checker_code:
            error = frame.f_locals.get("held_error")
            if type(error) is CustodyHeldError:
                observed.created.append(error)
        if (
            event == "call"
            and frame.f_code is refused_code
            and frame.f_locals.get("self") is runtime
        ):
            error = frame.f_locals.get("error")
            if type(error) is CustodyHeldError:
                observed.refused.append(error)
        if previous is not None:
            previous(frame, event, argument)

    sys.setprofile(observe)
    try:
        yield observed
    finally:
        sys.setprofile(previous)
    assert sys.getprofile() is previous


@pytest.mark.parametrize("fault", ["alias", "code"])
@pytest.mark.parametrize(
    ("placement", "body_primary"),
    [("pre-entry", False), ("body", False), ("body", True), ("send", False), ("send", True)],
)
def test_actual_asgi_checks_selected_definition_verifier_before_its_first_dispatch(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
    placement: str,
    *,
    body_primary: bool,
) -> None:
    async def run() -> None:
        async with reads.http_data(tmp_path, monkeypatch) as value:
            runtime = resource_runtime(value)
            application = app._framework(runtime)
            exact_asset(await probe(application), "/", "GET")
            before, fds = value.observation(), descriptors()
            foreign: list[str] = []
            transport = HeldProbe(
                placement=placement,
                body_primary=body_primary,
                primary=LookupError("actual verifier await primary DATA"),
            )
            task: asyncio.Task[reads.Result] | None = None
            try:
                if placement != "pre-entry":
                    task = asyncio.create_task(
                        probe(application, receiver=transport.receive, delivery=transport.send)
                    )
                    async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                        await transport.entered.wait()
                with (
                    definition_verifier_drift(monkeypatch, fault, foreign),
                    calls_to_original_io() as calls,
                    original_verifier_errors(runtime) as held_observed,
                ):
                    if task is None:
                        task = asyncio.create_task(
                            probe(application, receiver=transport.receive, delivery=transport.send)
                        )
                    transport.release.set()
                    async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                        outcomes = await asyncio.gather(task, return_exceptions=True)
                    observed = (
                        tuple(foreign),
                        tuple(calls),
                        value.observation(),
                        descriptors(),
                        runtime._operation,
                        runtime._failure,
                        task.done(),
                        runtime._http is not None and runtime._http._busy,
                    )
                assert observed == ((), (), before, fds, None, None, True, False)
                held_observed.check_result(outcomes[0], transport, runtime)
                if placement == "send":
                    assert [row["type"] for row in transport.sent] == ["http.response.start"]
                else:
                    fixed_api_refusal(transport.sent)
                exact_asset(await probe(application), "/", "GET")
            finally:
                transport.release.set()
                if task is not None:
                    task.cancel()
                    await asyncio.gather(task, return_exceptions=True)
                await runtime.close()

    asyncio.run(run())
