"""Original paired-device HTTP composition; no TCP listener or launch authority.

create_app requires a selected protected Core path and opens existing native
custody in its lifespan. compose_http_app is the concrete-owner ASGI component;
ordinary-UID fixtures of it do not qualify production portal1002/deploy1003.
TLS, the launcher and provision/default ownership remain external.
One paired market stream has an independent retained lifetime.
The original six local assets use their own STATIC admission and lifetime.
"""

from __future__ import annotations

import asyncio
import inspect
import re
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path
from types import CodeType, FunctionType
from typing import TYPE_CHECKING, Final, NoReturn, cast
from urllib.parse import parse_qsl

from fastapi import FastAPI

from trader_dash import assets as asset_source
from trader_dash import core as core_source
from trader_dash import devices as device_source
from trader_dash import http_market_stream as stream_source
from trader_dash import security as security_source
from trader_dash.assets import PortalAsset, PortalAssets, PortalAssetsHeldError
from trader_dash.core import PortalCoreClient, PortalCoreRefusedError
from trader_dash.devices import CustodyHeldError, DeviceCustody, open_portal_devices
from trader_dash.http_market_stream import HTTPMarketStream, StreamHeldError
from trader_dash.pairing import PortalPairingServer
from trader_dash.security import (
    MAX_BODY_BYTES,
    PAIR_PATH,
    AdmissionReason,
    AdmissionRefusedError,
    PortalSecurity,
    PrivateDeviceReply,
    RefusalCode,
    http_source_check,
    http_source_declarations,
)
from trader_domain import brain_adminwire as aw
from trader_domain import brain_portal_view as view_source
from trader_domain import portal_security as policy
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_ids import MAX_INT64, SHA256_PATTERN
from trader_domain.brain_portal_view import PortalRead, private_view_bytes
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import SystemClock
from trader_domain.portal_devices import device_cookie_from_header
from trader_domain.portal_http_prelude import WriteMethod

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Awaitable, Sequence
    from re import Pattern

    from starlette.types import Message, Receive, Scope, Send

    type HTTPMessage = Message
    type HTTPReceive = Receive
    type HTTPSend = Send


_ABSENT: Final = object()
_BODY_TIMEOUT_S: Final = 5
_STATIC_ROUTES: Final = frozenset(
    {
        "/",
        "/static/app.d42250794fd630e17fe5eb0b353b87730f4fafc7134afc7c662623f2a20cc9da.css",
        "/static/app.ade5dd008f28f825e4a530105efc51b9564596eb0b7ec45b1ab91375151ec642.js",
        "/static/fonts/ArabicSans.ce85091f020920b65762b387b194ef59457ea5b25b760f2dcc35240a94bb8669.woff2",
        "/static/fonts/OFL.07fc70bfeb985cc1a87a8587d0a0c80bab11c86c9dc3fd95b6f0cb332f983e96.txt",
        "/static/PROVENANCE.2eb296b7f6b6dc48e2929be225390d85d956244faf4fb36287440a5b51a68776.json",
    }
)
_STATIC_OK: Final = 200
_ASSET_NEW: Final = inspect.getattr_static(PortalAssets, "__new__")
_INTEGER_CHARS: Final = len(str(MAX_INT64))
_SETTINGS_SHA: Final = re.compile(SHA256_PATTERN)
_HEADER_TOKEN: Final = cast("Pattern[str]", inspect.getattr_static(policy, "_TOKEN"))
# Engineering envelope, not an account or product-row limit. Native selectors
# still retain every original PortalRead field bound and page refusal.
_QUERY_BYTES: Final = policy.MAX_FIELD_CHARS
_HEADERS = frozenset(
    {
        "host",
        "origin",
        "sec-fetch-site",
        "content-type",
        "x-trader-csrf",
        "cookie",
        "content-length",
        "transfer-encoding",
    }
)
_QUERY_FIELDS = frozenset(PortalRead.model_fields) - {"provider_id"}
_INTEGERS = frozenset({"page_size", "expected_settings_generation"})


class PortalHTTPHeldError(RuntimeError):
    def __init__(self) -> None:
        super().__init__("PORTAL_HTTP_OWNER_HELD")


def _held(*, condition: bool) -> None:
    if not condition:
        raise PortalHTTPHeldError


@dataclass(frozen=True)
class _Operation:
    owner: object
    name: str
    raw: object = field(repr=False)
    function: FunctionType = field(repr=False)
    code: CodeType = field(repr=False)
    bindings: tuple[tuple[str, object], ...] = field(repr=False)

    @classmethod
    def of(cls, owner: object, name: str) -> _Operation:
        raw = inspect.getattr_static(owner, name, _ABSENT)
        function = raw.__func__ if type(raw) is classmethod else raw
        _held(condition=type(function) is FunctionType)
        fn = cast("FunctionType", function)
        return cls(
            owner,
            name,
            raw,
            fn,
            fn.__code__,
            tuple(
                (key, fn.__globals__.get(key, _ABSENT))
                for key in fn.__code__.co_names
                if key != "_SOURCES"
            ),
        )

    def original(self) -> FunctionType:
        if self.function.__code__ is not self.code or any(
            self.function.__globals__.get(key, _ABSENT) is not value for key, value in self.bindings
        ):
            raise PortalHTTPHeldError
        return self.function

    def check(self) -> None:
        self.original()
        _held(
            condition=(
                inspect.getattr_static(self.owner, self.name, _ABSENT) is self.raw
                and self.function.__code__ is self.code
                and all(
                    self.function.__globals__.get(key, _ABSENT) is value
                    for key, value in self.bindings
                )
            )
        )


def _asset_sources() -> None:
    """Check the fixed producer before constructor or selected bundle dispatch."""
    _held(condition=inspect.getattr_static(PortalAssets, "__new__") is _ASSET_NEW)
    _ASSET_ORIGIN.check()
    _ASSET_ORIGIN.original()()


def _security_operation(name: str) -> FunctionType:
    operation = next(row for row in _SOURCES if row.owner is PortalSecurity and row.name == name)
    operation.check()
    return operation.function


def _sources(*owners: object) -> None:
    if stream_source.STREAM_SOURCE_ROWS is not _STREAM_ROWS:
        raise PortalHTTPHeldError
    _STREAM_ORIGIN.check()
    _STREAM_ORIGIN.original()()
    _held(condition=_SAFE_HEADERS is _SAFE_RESPONSE[2] and _SAFE_BODY is _SAFE_RESPONSE[3])
    _held(condition=_HEALTH_HEADERS is _HEALTH_RESPONSE[2] and _HEALTH_RESPONSE[3] == b"")
    for function, code, bindings in _FUNCTIONS:
        if function.__code__ is not code or any(
            function.__globals__.get(key, _ABSENT) is not value for key, value in bindings
        ):
            raise PortalHTTPHeldError
    for operation in _SOURCES:
        operation.check()
        for owner in owners:
            if type(owner) is operation.owner:
                _held(
                    condition=inspect.getattr_static(owner, operation.name, _ABSENT)
                    is operation.raw
                )
    for owner in owners:
        if type(owner) is PortalSecurity:
            http_source_check(owner)


@dataclass(frozen=True)
class _Input:
    facts: policy.RequestFacts = field(repr=False)
    path: str = field(repr=False)
    query: bytes = field(repr=False)
    cookie: object = field(repr=False)
    headers: dict[str, str] = field(repr=False)

    @classmethod
    def of(cls, scope: Scope) -> _Input:
        headers: dict[str, str] = {}
        for name, value in scope["headers"]:
            key = name.decode("ascii").lower()
            if _HEADER_TOKEN.fullmatch(key) is None:
                raise ValueError("PORTAL_HEADER_GRAMMAR")
            if key in _HEADERS:
                if key in headers:
                    raise ValueError("PORTAL_DUPLICATE_HEADER")
                headers[key] = value.decode("latin-1")
        client = scope.get("client")
        if client is None or scope.get("scheme") != "https":
            raise ValueError("PORTAL_NATIVE_HTTP_METADATA")
        path = scope["path"]
        facts = policy.RequestFacts(
            method=scope["method"],
            kind=(
                policy.RequestKind.HEALTHZ
                if path == "/healthz"
                else (
                    policy.RequestKind.STATIC
                    if path in _STATIC_ROUTES
                    else (
                        policy.RequestKind.STREAM
                        if path == stream_source.PATH
                        else (
                            policy.RequestKind.WRITE
                            if path == PAIR_PATH or _disable_route(path)
                            else policy.RequestKind.READ
                        )
                    )
                )
            ),
            host=headers.get("host"),
            origin=headers.get("origin"),
            sec_fetch_site=headers.get("sec-fetch-site"),
            content_type=headers.get("content-type"),
            csrf=headers.get("x-trader-csrf"),
            client_ip=client[0],
        )
        return cls(facts, path, scope.get("query_string", b""), headers.get("cookie"), headers)


def _disable_route(path: str) -> bool:
    return (
        path.startswith("/api/v1/brains/")
        and path.endswith("/disable")
        and "/" not in path[len("/api/v1/brains/") : -len("/disable")]
    )


async def _body(receive: Receive, limit: int) -> bytes:
    body = bytearray()
    async with asyncio.timeout(_BODY_TIMEOUT_S):
        while True:
            message = await receive()
            if message["type"] != "http.request":
                raise ValueError("PORTAL_BODY_DISCONNECTED")
            part = message.get("body", b"")
            if len(body) + len(part) > limit:
                raise ValueError("PORTAL_BODY_LIMIT")
            body.extend(part)
            if not message.get("more_body", False):
                return bytes(body)


def _query(value: _Input) -> PortalRead:
    prefix = "/api/v1/brains/"
    if not value.path.startswith(prefix) or "/" in value.path[len(prefix) :]:
        raise ValueError("PORTAL_ROUTE")
    if len(value.query) > _QUERY_BYTES:
        raise ValueError("PORTAL_QUERY_LIMIT")
    fields: dict[str, object] = {"provider_id": ProviderId(value.path[len(prefix) :])}
    for key, text in parse_qsl(
        value.query.decode("ascii"),
        keep_blank_values=True,
        strict_parsing=True,
        encoding="utf-8",
        errors="strict",
    ):
        if key not in _QUERY_FIELDS or key in fields:
            raise ValueError("PORTAL_QUERY_FIELDS")
        if key in _INTEGERS:
            if not text or not text.isascii() or not text.isdecimal() or len(text) > _INTEGER_CHARS:
                raise ValueError("PORTAL_QUERY_INTEGER")
            fields[key] = int(text)
        else:
            fields[key] = text
    return PortalRead.model_validate(fields, strict=True)


@dataclass(frozen=True)
class _Reply:
    body: bytes = field(repr=False)
    status: int = 200
    pair: PrivateDeviceReply | None = field(default=None, repr=False)


class _HTTP:
    def __init__(self, security: PortalSecurity, client: PortalCoreClient) -> None:
        _sources()
        _initialize_safe_response()
        _initialize_health_response()
        _held(condition=type(security) is PortalSecurity and type(client) is PortalCoreClient)
        self._security = self._original_security = security
        self._client = self._original_client = client
        _asset_sources()
        self._assets = self._original_assets = PortalAssets()
        self._closed = self._busy = False
        self._stream_owner: HTTPMarketStream | None = None
        self._stream_storage: dict[str, object] | None = None
        self._stream_task: asyncio.Task[object] | None = None
        self._check()

    def _check(self) -> None:
        _held(
            condition=type(self) is _HTTP
            and not self._closed
            and self._security is self._original_security
            and self._client is self._original_client
            and self._assets is self._original_assets
            and type(self._assets) is PortalAssets
        )
        _sources(self, self._security, self._client)
        _security_operation("_check")(self._security)

    def begin_close(self) -> None:
        self._closed = True

    def _refuse(self, code: RefusalCode) -> NoReturn:
        _security_operation("_refuse")(self._security, code)
        raise PortalHTTPHeldError

    async def _get(self, value: _Input, receive: Receive) -> _Reply:
        with self._security.paired_read(value.facts, value.cookie):
            if (
                value.headers.get("content-length", "0") != "0"
                or "transfer-encoding" in value.headers
            ):
                self._refuse(policy.RequestRefusal.MALFORMED)
            await _body(receive, 0)
            try:
                query = _query(value)
            except (ValueError, TypeError):
                self._refuse(
                    AdmissionReason.ROUTE
                    if not value.path.startswith("/api/v1/brains/")
                    else policy.RequestRefusal.MALFORMED
                )
            self._check()
            view = await self._client.read(query)
            self._check()
            return _Reply(private_view_bytes(view))

    async def _stream(self, value: _Input, receive: Receive, send: Send) -> None:
        self._check()
        with self._security.paired_stream(value.facts, value.cookie):
            if (
                value.headers.get("content-length", "0") != "0"
                or "transfer-encoding" in value.headers
            ):
                self._refuse(policy.RequestRefusal.MALFORMED)
            symbols = stream_source.stream_query(value.query)
            await _body(receive, 0)
        self._check()
        owner = HTTPMarketStream(
            self._security, self._client, value.facts, value.cookie, self._check
        )
        self._stream_owner = owner
        storage = object.__getattribute__(owner, "__dict__")
        self._stream_storage = storage
        try:
            await owner.run(symbols, receive, send)
        finally:
            # This exact storage belongs to the genuine owner created above. Never
            # dispatch a possibly replaced method while unwinding a source refusal.
            if storage.get("_retired") is True:
                self._stream_owner = None
                self._stream_storage = None

    async def _pair(self, value: _Input, receive: Receive) -> _Reply:
        _security_operation("_initial_metadata")(self._security, value.facts, value.path, PAIR_PATH)
        if value.query:
            self._refuse(policy.RequestRefusal.MALFORMED)
        body = await _body(receive, MAX_BODY_BYTES)
        self._check()
        reply = self._security.initial_pair(value.facts, value.path, body)
        return _Reply(canonical_bytes({"csrf": reply.csrf}), pair=reply)

    async def _request(self, value: _Input, receive: Receive) -> _Reply:
        if value.path == "/healthz":
            return await self._health(value, receive)
        if value.path == PAIR_PATH:
            return await self._pair(value, receive)
        if _disable_route(value.path):
            return await self._disable(value, receive)
        return await self._get(value, receive)

    def _static_check(
        self, asset: PortalAsset | None = None, bundle: PortalAssets | None = None
    ) -> None:
        source, code, namespace, bindings = _STATIC_SOURCE
        if (
            source is not _sources
            or source.__code__ is not code
            or source.__globals__ is not namespace
            or any(namespace.get(key, _ABSENT) is not value for key, value in bindings)
        ):
            raise PortalHTTPHeldError
        source(self, self._security, self._client)
        self._check()
        _asset_sources()
        _held(condition=bundle is None or self._assets is bundle)
        if asset is not None:
            _ASSET_CHECK.original()(self._assets, asset)

    def _static_metadata(self, value: _Input) -> None:
        if (
            value.path not in _STATIC_ROUTES
            or value.query
            or value.headers.get("content-length", "0") != "0"
            or "transfer-encoding" in value.headers
        ):
            self._refuse(policy.RequestRefusal.MALFORMED)

    def _static_select(self, value: _Input, bundle: PortalAssets) -> PortalAsset:
        _HTTP_STATIC_CHECK.original()(self, bundle=bundle)
        with self._security.static(value.facts):
            _HTTP_STATIC_METADATA.original()(self, value)
            asset = _ASSET_SELECT.original()(bundle, value.path)
            _held(condition=type(asset) is PortalAsset)
            selected = cast("PortalAsset", asset)
            _HTTP_STATIC_CHECK.original()(self, selected, bundle)
            return selected

    async def _static(self, value: _Input, receive: Receive) -> _Reply:
        bundle = self._assets
        _HTTP_STATIC_CHECK.original()(self, bundle=bundle)
        with self._security.static(value.facts):
            _HTTP_STATIC_METADATA.original()(self, value)
            await _body(receive, 0)
            asset = _HTTP_STATIC_SELECT.original()(self, value, bundle)
            return _Reply(asset.body)

    async def _static_send(self, value: _Input, reply: _Reply, send: Send) -> None:
        bundle = self._assets
        asset = _HTTP_STATIC_SELECT.original()(self, value, bundle)
        _held(
            condition=reply.body is asset.body and reply.status == _STATIC_OK and reply.pair is None
        )
        headers = [
            (key.lower().encode("ascii"), item.encode("ascii"))
            for key, item in policy.response_headers(asset.kind)
        ]
        headers.extend(
            [
                (b"content-type", asset.media_type.encode("ascii")),
                (b"content-length", str(asset.size).encode("ascii")),
            ]
        )
        async with asyncio.timeout(_BODY_TIMEOUT_S):
            for message in (
                {"type": "http.response.start", "status": _STATIC_OK, "headers": headers},
                {
                    "type": "http.response.body",
                    "body": b"" if value.facts.method == "HEAD" else asset.body,
                },
            ):
                _HTTP_STATIC_CHECK.original()(self, asset, bundle)
                with self._security.static(value.facts):
                    _HTTP_STATIC_METADATA.original()(self, value)
                    await send(cast("Message", message))
                    _HTTP_STATIC_CHECK.original()(self, asset, bundle)
                    _HTTP_STATIC_METADATA.original()(self, value)

    def _health_check(self) -> None:
        self._check()
        try:
            core_source._health_sources()  # noqa: SLF001 -- Original defining wire/source check, never a cached liveness verdict.
        except ValueError:
            raise PortalHTTPHeldError from None

    async def _health(self, value: _Input, receive: Receive) -> _Reply:
        with self._security.healthz(value.facts):
            await _body(receive, 0)
            self._check()
            try:
                state = await self._client.health()
            except ValueError:
                self._check()
                return _Reply(b"", status=503)
            self._health_check()
            _held(condition=type(state) is str and state in ("STARTING", "RUNNING", "STOPPING"))
            return _Reply(b"", status=200 if state == "RUNNING" else 503)

    async def _health_send(self, value: _Input, reply: _Reply, send: Send) -> None:
        self._health_check()
        _held(condition=reply.body == b"" and reply.status in (200, 503) and reply.pair is None)
        for message in (
            {
                "type": "http.response.start",
                "status": reply.status,
                "headers": list(_HEALTH_HEADERS),
            },
            {"type": "http.response.body", "body": b""},
        ):
            self._health_check()
            with self._security.healthz(value.facts):
                await send(cast("Message", message))
            self._health_check()

    async def _health_refused(self, send: Send, status: int) -> None:
        function, code, headers, body = _HEALTH_RESPONSE
        if function.__code__ is not code:
            raise PortalHTTPHeldError
        await cast("Awaitable[None]", function(send, status, headers, body))

    async def _public_refused(self, scope: Scope, send: Send, status: int) -> None:
        if scope.get("path") == "/healthz" and status == _UNAVAILABLE:
            await cast("Awaitable[None]", _HTTP_HEALTH_REFUSED.original()(self, send, status))
        else:
            await _error(send, status)

    async def _public_failed(
        self, scope: Scope, send: Send, primary: BaseException, *, started: bool
    ) -> None:
        if scope.get("path") != "/healthz":
            await self._failed(send, primary, started=started)
        elif not started:
            try:
                await cast("Awaitable[None]", _HTTP_HEALTH_REFUSED.original()(self, send, 503))
            except BaseException as secondary:
                raise primary from secondary

    async def _static_refused(self, send: Send, status: int) -> None:
        function, code, headers, body = _SAFE_RESPONSE
        if function.__code__ is not code:
            raise PortalHTTPHeldError
        await cast("Awaitable[None]", function(send, status, headers, body))

    async def _request_refused(self, scope: Scope, send: Send, status: int) -> None:
        if scope.get("path") in _STATIC_ROUTES:
            await cast("Awaitable[None]", _HTTP_STATIC_REFUSED.original()(self, send, status))
        else:
            await cast(
                "Awaitable[None]", _HTTP_PUBLIC_REFUSED.original()(self, scope, send, status)
            )

    async def _request_failed(
        self, scope: Scope, send: Send, primary: BaseException, *, started: bool
    ) -> None:
        if scope.get("path") not in _STATIC_ROUTES:
            await cast(
                "Awaitable[None]",
                _HTTP_PUBLIC_FAILED.original()(self, scope, send, primary, started=started),
            )
            return
        if started:
            return
        try:
            try:
                _SAFE_REFUSAL.original()(self._security, AdmissionReason.OWNER_HELD)
            except AdmissionRefusedError:
                pass
            except PortalHTTPHeldError:
                BaseException.add_note(primary, "PORTAL_SECURITY_EVENT_SOURCE_HELD")
            await cast("Awaitable[None]", _HTTP_STATIC_REFUSED.original()(self, send, 503))
        except BaseException as secondary:
            if secondary is not primary:
                raise primary from secondary
            raise

    async def _disable(self, value: _Input, receive: Receive) -> _Reply:
        with self._security.paired_write(value.facts, value.cookie, WriteMethod.POST):
            if value.query:
                self._refuse(policy.RequestRefusal.MALFORMED)
            body = await _body(receive, MAX_BODY_BYTES)
            self._check()
            fields = _security_operation("_read_body")(
                self._security, body, frozenset({"if_settings_sha256"})
            )
            digest: object = fields["if_settings_sha256"]
            if type(digest) is not str or _SETTINGS_SHA.fullmatch(digest) is None:
                self._refuse(policy.RequestRefusal.MALFORMED)
            provider = ProviderId(value.path[len("/api/v1/brains/") : -len("/disable")])
            reply = await self._client.disable(
                self._security, value.facts, value.cookie, provider, digest
            )
            core_source._disable_sources()  # noqa: SLF001 -- Recheck the original closed wire after the actual cleanup await, before class/bytes consumption.
            self._check()
            if type(reply) is aw.AdminRefusedV2:
                return _Reply(_SAFE_BODY, status=409)
            return _Reply(canonical_bytes(reply.model_dump(mode="json")))

    def _pair_current(self, reply: PrivateDeviceReply) -> None:
        _held(condition=reply.set_cookie is not None)
        if reply.set_cookie is None:
            raise PortalHTTPHeldError
        token = device_cookie_from_header(reply.set_cookie.split(";", 1)[0])
        _security_operation("_private")(self._security, token, reply.csrf, include_cookie=True)

    async def _send(self, value: _Input, reply: _Reply, send: Send) -> None:
        if value.path == "/healthz":
            await self._health_send(value, reply, send)
            return
        self._check()
        headers = [
            (k.lower().encode("ascii"), v.encode("ascii"))
            for k, v in policy.response_headers(policy.ResponseKind.API)
        ]
        headers.extend(
            [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(reply.body)).encode("ascii")),
            ]
        )
        if reply.pair is not None:
            _held(condition=reply.pair.set_cookie is not None)
            headers.append((b"set-cookie", cast("str", reply.pair.set_cookie).encode("ascii")))
        for message in (
            {"type": "http.response.start", "status": reply.status, "headers": headers},
            {"type": "http.response.body", "body": reply.body},
        ):
            self._check()
            if reply.pair is None:
                if value.facts.kind is policy.RequestKind.WRITE:
                    with self._security.paired_write(value.facts, value.cookie, WriteMethod.POST):
                        await send(cast("Message", message))
                else:
                    with self._security.paired_read(value.facts, value.cookie):
                        await send(cast("Message", message))
            else:
                self._pair_current(reply.pair)
                await send(cast("Message", message))
                self._pair_current(reply.pair)
            self._check()

    def _admit(self, scope: Scope) -> _Input:
        value = _Input.of(scope)
        if value.path == "/healthz":
            with self._security.healthz(value.facts):
                if (
                    value.query
                    or value.headers.get("content-length", "0") != "0"
                    or "transfer-encoding" in value.headers
                ):
                    self._refuse(policy.RequestRefusal.MALFORMED)
        elif value.path in _STATIC_ROUTES:
            with self._security.static(value.facts):
                _HTTP_STATIC_METADATA.original()(self, value)
        elif value.path == PAIR_PATH:
            _security_operation("_initial_metadata")(
                self._security, value.facts, value.path, PAIR_PATH
            )
        elif value.path == stream_source.PATH:
            with self._security.paired_stream(value.facts, value.cookie):
                if (
                    value.headers.get("content-length", "0") != "0"
                    or "transfer-encoding" in value.headers
                ):
                    self._refuse(policy.RequestRefusal.MALFORMED)
                stream_source.stream_query(value.query)
        elif _disable_route(value.path):
            with self._security.paired_write(value.facts, value.cookie, WriteMethod.POST):
                pass
        else:
            with self._security.paired_read(value.facts, value.cookie):
                pass
        if (
            value.facts.kind is policy.RequestKind.STREAM
            and (self._stream_task is not None or self._stream_owner is not None)
        ) or (value.facts.kind is not policy.RequestKind.STREAM and self._busy):
            self._refuse(AdmissionReason.OWNER_HELD)
        return value

    async def _execute(self, value: _Input, receive: Receive, send: Send) -> None:
        if value.facts.kind is policy.RequestKind.STREAM:
            await self._stream(value, receive, send)
        elif value.facts.kind is policy.RequestKind.STATIC:
            reply = await cast(
                "Awaitable[_Reply]", _HTTP_STATIC_REQUEST.original()(self, value, receive)
            )
            await cast("Awaitable[None]", _HTTP_STATIC_SEND.original()(self, value, reply, send))
        else:
            reply = await self._request(value, receive)
            await self._send(value, reply, send)

    async def _failed(self, send: Send, primary: BaseException, *, started: bool) -> None:
        if started:
            return
        try:
            try:
                self._refuse(AdmissionReason.OWNER_HELD)
            except AdmissionRefusedError:
                pass
            except PortalHTTPHeldError:
                BaseException.add_note(primary, "PORTAL_SECURITY_EVENT_SOURCE_HELD")
            await _error(send, 503)
        except BaseException as secondary:
            if secondary is not primary:
                raise primary from secondary
            raise

    def _claim(self, value: _Input) -> bool:
        if value.facts.kind is policy.RequestKind.STREAM:
            self._stream_task = asyncio.current_task()
            _held(condition=self._stream_task is not None)
            return False
        self._busy = True
        return True

    def _release(self, *, scalar: bool) -> None:
        if scalar:
            self._busy = False
        if self._stream_task is asyncio.current_task():
            self._stream_task = None

    async def close_stream(self) -> bool:
        owner = self._stream_owner
        if owner is None:
            return True
        storage = self._stream_storage
        _held(condition=storage is object.__getattribute__(owner, "__dict__"))
        # The original closer is code/global authenticated; class replacement
        # cannot redirect shutdown, and failure retains both owner and its debt.
        close = _STREAM_CLOSE_ORIGIN.original()
        await close(owner)
        retired = storage is not None and storage.get("_retired") is True
        if retired:
            self._stream_owner = None
            self._stream_storage = None
        return retired

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            raise PortalHTTPHeldError
        started = acquired = False

        async def actual_send(message: Message) -> None:
            nonlocal started
            started = True
            await send(message)

        try:
            self._check()
            value = self._admit(scope)
            acquired = self._claim(value)
            await self._execute(value, receive, actual_send)
        except AdmissionRefusedError as error:
            if started:
                raise
            await cast(
                "Awaitable[None]",
                _HTTP_REQUEST_REFUSED.original()(self, scope, send, error.event.status),
            )
        except (
            PortalHTTPHeldError,
            PortalAssetsHeldError,
            CustodyHeldError,
            PortalCoreRefusedError,
            StreamHeldError,
        ):
            if started:
                raise
            await cast("Awaitable[None]", _HTTP_REQUEST_REFUSED.original()(self, scope, send, 503))
        except (ValueError, TypeError, UnicodeError, TimeoutError):
            if started:
                raise
            self._check()
            try:
                self._refuse(policy.RequestRefusal.MALFORMED)
            except AdmissionRefusedError as error:
                await _error(send, error.event.status)
        except BaseException as primary:
            await cast(
                "Awaitable[None]",
                _HTTP_REQUEST_FAILED.original()(self, scope, send, primary, started=started),
            )
            raise
        finally:
            self._release(scalar=acquired)


async def _error(send: Send, status: int) -> None:
    body = b'{"code":"PORTAL_REQUEST_REFUSED"}'
    headers = [
        (k.lower().encode("ascii"), v.encode("ascii"))
        for k, v in policy.response_headers(policy.ResponseKind.API)
    ]
    headers.extend(
        [
            (b"content-type", b"application/json"),
            (b"content-length", str(len(body)).encode("ascii")),
        ]
    )
    await send({"type": "http.response.start", "status": status, "headers": headers})
    await send({"type": "http.response.body", "body": body})


_SAFE_BODY: Final = b'{"code":"PORTAL_REQUEST_REFUSED"}'
_SAFE_HEADERS: Final = (
    (
        b"content-security-policy",
        (
            b"default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
            b"font-src 'self'; connect-src 'self'; manifest-src 'self'; base-uri 'none'; "
            b"form-action 'self'; frame-ancestors 'none'"
        ),
    ),
    (b"x-frame-options", b"DENY"),
    (b"x-content-type-options", b"nosniff"),
    (b"referrer-policy", b"no-referrer"),
    (b"permissions-policy", b"camera=(), microphone=(), geolocation=()"),
    (b"cross-origin-opener-policy", b"same-origin"),
    (b"cross-origin-resource-policy", b"same-origin"),
    (b"cache-control", b"no-store"),
    (b"content-type", b"application/json"),
    (b"content-length", b"33"),
)


async def _safe_error(
    send: Send, status: int, headers: tuple[tuple[bytes, bytes], ...], body: bytes
) -> None:
    await send({"type": "http.response.start", "status": status, "headers": list(headers)})
    await send({"type": "http.response.body", "body": body})


def _initialize_safe_response() -> None:
    """Qualify the retained public operands before an owner acquires any effects."""
    http_source_declarations()
    expected = (
        *(
            (key.lower().encode("ascii"), value.encode("ascii"))
            for key, value in policy.response_headers(policy.ResponseKind.API)
        ),
        (b"content-type", b"application/json"),
        (b"content-length", str(len(b'{"code":"PORTAL_REQUEST_REFUSED"}')).encode("ascii")),
    )
    http_source_declarations()
    _sources()
    function, code, headers, body = _SAFE_RESPONSE
    _held(
        condition=function is _safe_error
        and code is _safe_error.__code__
        and headers == expected
        and body == b'{"code":"PORTAL_REQUEST_REFUSED"}'
    )


def _initialize_health_response() -> None:
    http_source_declarations()
    expected = (
        *(
            (key.lower().encode("ascii"), value.encode("ascii"))
            for key, value in policy.response_headers(policy.ResponseKind.HEALTHZ)
        ),
        (b"content-type", b"application/json"),
        (b"content-length", b"0"),
    )
    http_source_declarations()
    _sources()
    function, code, headers, body = _HEALTH_RESPONSE
    _held(
        condition=function is _safe_error
        and code is _safe_error.__code__
        and headers == expected
        and body == b""
    )


def _retain(primary: BaseException | None, error: BaseException) -> BaseException:
    if primary is None:
        return error
    if error is not primary:
        BaseException.add_note(primary, "PORTAL_CLEANUP_SECONDARY:" + type(error).__name__)
        if primary.__cause__ is None:
            primary.__cause__ = error
        elif primary.__cause__ is not error:
            primary.__cause__ = BaseExceptionGroup(
                "PORTAL_CLEANUP_SECONDARIES", (primary.__cause__, error)
            )
    return primary


@dataclass(frozen=True)
class _Owned:
    path: Path = field(repr=False)
    custody: DeviceCustody = field(repr=False)
    security: PortalSecurity = field(repr=False)
    pair: PortalPairingServer = field(repr=False)
    client: PortalCoreClient = field(repr=False)
    http: _HTTP = field(repr=False)

    def check(self, runtime: _Runtime) -> None:
        _held(
            condition=all(
                type(owner) is kind
                for owner, kind in (
                    (self.custody, DeviceCustody),
                    (self.security, PortalSecurity),
                    (self.pair, PortalPairingServer),
                    (self.client, PortalCoreClient),
                    (self.http, _HTTP),
                )
            )
        )
        fields = (
            ("_path", self.path),
            ("_custody", self.custody),
            ("_pair", self.pair),
            ("_client", self.client),
            ("_http", self.http),
            ("_original_custody", self.custody),
            ("_original_pair", self.pair),
            ("_original_client", self.client),
            ("_original_http", self.http),
            ("_owned", self),
            ("_original_owned", self),
        )
        _held(
            condition=all(
                inspect.getattr_static(runtime, key, _ABSENT) is value for key, value in fields
            )
        )
        joins = (
            (self.security, "_custody", self.custody),
            (self.security, "_original_custody", self.custody),
            (self.pair, "_custody", self.custody),
            (self.pair, "_original_custody", self.custody),
            (self.http, "_security", self.security),
            (self.http, "_original_security", self.security),
            (self.http, "_client", self.client),
            (self.http, "_original_client", self.client),
            (self.client, "_path", self.path),
        )
        _held(
            condition=all(
                inspect.getattr_static(owner, key, _ABSENT) is value for owner, key, value in joins
            )
        )
        _sources(runtime, self, self.http, self.security, self.pair, self.client)


class _Runtime:
    def __init__(self, path: Path) -> None:
        _sources()
        _initialize_safe_response()
        _initialize_health_response()
        self._path = path
        self._custody: DeviceCustody | None = None
        self._pair: PortalPairingServer | None = None
        self._client: PortalCoreClient | None = None
        self._http: _HTTP | None = None
        self._original_custody: DeviceCustody | None = None
        self._original_pair: PortalPairingServer | None = None
        self._original_client: PortalCoreClient | None = None
        self._original_http: _HTTP | None = None
        self._owned: _Owned | None = None
        self._original_owned: _Owned | None = None
        self._operation: asyncio.Task[object] | None = None
        self._stream_operation: asyncio.Task[object] | None = None
        self._observer: asyncio.Task[None] | None = None
        self._closing = False
        self._failure: BaseException | None = None
        self._cleanup: asyncio.Task[None] | None = None

    def _seal(self, security: PortalSecurity) -> None:
        _held(condition=self._owned is None and self._original_owned is None)
        custody, pair, client, http = self._custody, self._pair, self._client, self._http
        if custody is None or pair is None or client is None or http is None:
            raise PortalHTTPHeldError
        value = _Owned(self._path, custody, security, pair, client, http)
        self._owned = self._original_owned = value
        value.check(self)

    def _binding(self) -> _Owned:
        _sources(self)
        owned = self._original_owned
        if type(owned) is not _Owned:
            raise PortalHTTPHeldError
        owned.check(self)
        return owned

    def _prepare(self, scope: Scope) -> _Owned:
        if self._closing or self._failure is not None:
            raise PortalHTTPHeldError
        owned = self._binding()
        _HTTP_ADMIT.original()(owned.http, scope)
        selected = (
            self._stream_operation if scope.get("path") == stream_source.PATH else self._operation
        )
        if selected is not None:
            _SAFE_REFUSAL.original()(owned.security, AdmissionReason.OWNER_HELD)
            raise PortalHTTPHeldError
        return owned

    async def _health_refused(self, send: Send, status: int) -> None:
        function, code, headers, body = _HEALTH_RESPONSE
        if function.__code__ is not code:
            raise PortalHTTPHeldError
        await cast("Awaitable[None]", function(send, status, headers, body))

    async def _refused(
        self, send: Send, error: PortalHTTPHeldError | CustodyHeldError | AdmissionRefusedError
    ) -> None:
        status = error.event.status if type(error) is AdmissionRefusedError else 503
        owned = self._original_owned
        if type(error) is not AdmissionRefusedError and type(owned) is _Owned:
            try:
                _SAFE_REFUSAL.original()(owned.security, AdmissionReason.OWNER_HELD)
            except AdmissionRefusedError:
                pass
            except PortalHTTPHeldError as event_error:
                self._failure = _retain(self._failure, event_error)
        function, code, headers, body = _SAFE_RESPONSE
        if function.__code__ is not code:
            raise PortalHTTPHeldError
        await cast("Awaitable[None]", function(send, status, headers, body))

    def _claim(self, scope: Scope, task: asyncio.Task[object]) -> None:
        if scope.get("path") == stream_source.PATH:
            self._stream_operation = task
        else:
            self._operation = task

    def _release(self, task: asyncio.Task[object] | None) -> None:
        if task is not None and self._operation is task:
            self._operation = None
        if task is not None and self._stream_operation is task:
            self._stream_operation = None

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        started = False
        task: asyncio.Task[object] | None = None

        async def actual_send(message: Message) -> None:
            nonlocal started
            started = True
            await send(message)

        try:
            _sources(self)
            owned = self._prepare(scope)
            task = asyncio.current_task()
            _held(condition=task is not None)
            self._claim(scope, cast("asyncio.Task[object]", task))
            await owned.http(scope, receive, actual_send)
            self._binding()
        except (PortalHTTPHeldError, CustodyHeldError, AdmissionRefusedError) as error:
            if started:
                raise
            if scope.get("path") == "/healthz" and (
                type(error) is not AdmissionRefusedError or error.event.status == _UNAVAILABLE
            ):
                await cast("Awaitable[None]", _RUNTIME_HEALTH_REFUSED.original()(self, send, 503))
            else:
                await cast("Awaitable[None]", _RUNTIME_REFUSED.original()(self, send, error))
        except BaseException as primary:
            if not started:
                try:
                    if scope.get("path") == "/healthz":
                        await cast(
                            "Awaitable[None]", _RUNTIME_HEALTH_REFUSED.original()(self, send, 503)
                        )
                    else:
                        await cast(
                            "Awaitable[None]",
                            _RUNTIME_REFUSED.original()(self, send, PortalHTTPHeldError()),
                        )
                except BaseException as secondary:
                    raise primary from secondary
            raise
        finally:
            self._release(task)

    async def _observe(self) -> None:
        try:
            owned = self._binding()
            await owned.pair.wait()
            self._binding()
        except asyncio.CancelledError:
            raise
        except BaseException as error:
            self._failure = _retain(self._failure, error)
            http = self._original_http
            if http is not None:
                try:
                    _HTTP_BEGIN_CLOSE.original()(http)
                except PortalHTTPHeldError as secondary:
                    self._failure = _retain(self._failure, secondary)
            raise
        else:
            self._failure = _retain(self._failure, PortalHTTPHeldError())
        _HTTP_BEGIN_CLOSE.original()(owned.http)

    async def _retire_request(self) -> bool:
        operations = tuple(
            operation
            for operation in (self._operation, self._stream_operation)
            if operation is not None
        )
        if any(operation is asyncio.current_task() for operation in operations):
            self._failure = _retain(self._failure, PortalHTTPHeldError())
            return False
        for operation in operations:
            operation.cancel()
        self._collect(await asyncio.gather(*operations, return_exceptions=True), own_cancel=True)
        return all(operation.done() for operation in operations)

    async def _finish(self) -> None:
        owned = self._original_owned
        if type(owned) is _Owned:
            try:
                owned.check(self)
            except (PortalHTTPHeldError, CustodyHeldError) as error:
                self._failure = _retain(self._failure, error)
        http = self._original_http
        if http is not None:
            self._collect(await asyncio.gather(_stop_http(http), return_exceptions=True))
        consumers_retired = await self._retire_request()
        if http is not None:
            stream_results = await asyncio.gather(http.close_stream(), return_exceptions=True)
            self._collect(stream_results)
            consumers_retired = consumers_retired and stream_results[0] is True
        for owner, operation in (
            (self._original_client, _CLIENT_CLOSE),
            (self._original_pair, _PAIR_CLOSE),
        ):
            if owner is not None:
                results = await asyncio.gather(
                    _close_original(operation, owner), return_exceptions=True
                )
                consumers_retired = consumers_retired and not any(
                    isinstance(result, BaseException) for result in results
                )
                self._collect(results)
        observer = self._observer
        if observer is not None:
            observer.cancel()
            self._collect(await asyncio.gather(observer, return_exceptions=True), own_cancel=True)
        custody = self._original_custody
        if custody is not None and consumers_retired:
            results = await asyncio.gather(
                asyncio.to_thread(_CUSTODY_CLOSE.original(), custody), return_exceptions=True
            )
            self._collect(results)
        if self._failure is not None:
            raise self._failure

    def _collect(self, results: Sequence[object], *, own_cancel: bool = False) -> None:
        for result in results:
            if isinstance(result, BaseException) and not (
                own_cancel and isinstance(result, asyncio.CancelledError)
            ):
                self._failure = _retain(self._failure, result)

    async def close(self) -> None:
        self._closing = True
        if self._operation is asyncio.current_task():
            raise PortalHTTPHeldError
        if self._cleanup is None:
            self._cleanup = asyncio.create_task(self._finish())
        primary: BaseException | None = self._failure
        while not self._cleanup.done():
            try:
                results = await asyncio.gather(
                    asyncio.shield(self._cleanup), return_exceptions=True
                )
            except asyncio.CancelledError as error:
                primary = _retain(primary, error)
            else:
                for result in results:
                    if isinstance(result, BaseException):
                        primary = _retain(primary, result)
        results = await asyncio.gather(self._cleanup, return_exceptions=True)
        for result in results:
            if isinstance(result, BaseException):
                primary = _retain(primary, result)
        if primary is not None:
            raise primary

    @asynccontextmanager
    async def lifespan(self, _app: FastAPI) -> AsyncIterator[None]:
        try:
            _sources(self)
            self._custody = self._original_custody = open_portal_devices(SystemClock())
            security = PortalSecurity(self._custody)
            self._pair = self._original_pair = PortalPairingServer(self._custody)
            self._client = self._original_client = PortalCoreClient(self._path)
            self._http = self._original_http = _HTTP(security, self._client)
            self._seal(security)
            await self._pair.start()
            self._binding()
            self._observer = asyncio.create_task(self._observe())
            yield
        except BaseException as error:
            self._failure = _retain(self._failure, error)
            raise
        finally:
            await self.close()


def _framework(owner: _HTTP | _Runtime) -> FastAPI:
    _sources(owner)
    _held(condition=type(owner) in (_HTTP, _Runtime))
    application = FastAPI(
        debug=False,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        redirect_slashes=False,
        lifespan=owner.lifespan if type(owner) is _Runtime else None,
    )
    application.mount("/", owner)
    return application


def compose_http_app(security: PortalSecurity, client: PortalCoreClient) -> FastAPI:
    """Exact-owner ASGI mechanics component, not production PairUnix admission."""
    _sources(security, client)
    return _framework(_HTTP(security, client))


def create_app(core_path: Path) -> FastAPI:
    """Native production composition; caller path DATA is not verified provision.

    The future official launcher must supply the protected selected endpoint and
    qualify TLS/peer/profile/defaults. This factory opens no listener itself.
    """
    _sources()
    _held(
        condition=type(core_path) is type(Path("/"))
        and core_path.is_absolute()
        and core_path.name == "core.sock"
    )
    return _framework(_Runtime(core_path))


async def _close_original(operation: _Operation, owner: object) -> None:
    await cast("Awaitable[None]", operation.original()(owner))


async def _stop_http(http: _HTTP) -> None:
    _HTTP_BEGIN_CLOSE.original()(http)


_SAFE_RESPONSE: Final = (
    cast("FunctionType", _safe_error),
    _safe_error.__code__,
    _SAFE_HEADERS,
    _SAFE_BODY,
)
_HEALTH_HEADERS: Final = (*_SAFE_HEADERS[:-1], (b"content-length", b"0"))
_HEALTH_RESPONSE: Final = (
    cast("FunctionType", _safe_error),
    _safe_error.__code__,
    _HEALTH_HEADERS,
    b"",
)
_UNAVAILABLE: Final = 503
_STREAM_ROWS: Final = stream_source.STREAM_SOURCE_ROWS
_STREAM_CLOSE_ORIGIN: Final = _Operation.of(HTTPMarketStream, "close")
_STREAM_ORIGIN: Final = _Operation.of(stream_source, "stream_source_check")
_SAFE_REFUSAL: Final = _Operation.of(PortalSecurity, "_refuse")
_RUNTIME_REFUSED: Final = _Operation.of(_Runtime, "_refused")
_RUNTIME_HEALTH_REFUSED: Final = _Operation.of(_Runtime, "_health_refused")
_HTTP_HEALTH_REFUSED: Final = _Operation.of(_HTTP, "_health_refused")
_HTTP_STATIC_REFUSED: Final = _Operation.of(_HTTP, "_static_refused")
_HTTP_PUBLIC_REFUSED: Final = _Operation.of(_HTTP, "_public_refused")
_HTTP_PUBLIC_FAILED: Final = _Operation.of(_HTTP, "_public_failed")
_HTTP_REQUEST_REFUSED: Final = _Operation.of(_HTTP, "_request_refused")
_HTTP_REQUEST_FAILED: Final = _Operation.of(_HTTP, "_request_failed")
_HTTP_STATIC_METADATA: Final = _Operation.of(_HTTP, "_static_metadata")
_HTTP_ADMIT: Final = _Operation.of(_HTTP, "_admit")
_HTTP_BEGIN_CLOSE: Final = _Operation.of(_HTTP, "begin_close")
_STATIC_SOURCE: Final = (
    _sources,
    _sources.__code__,
    _sources.__globals__,
    tuple(
        (key, _sources.__globals__.get(key, _ABSENT))
        for key in _sources.__code__.co_names
        if key not in ("_SOURCES", "_FUNCTIONS")
    ),
)
_ASSET_ORIGIN: Final = _Operation.of(asset_source, "_origin")
_ASSET_SELECT: Final = _Operation.of(PortalAssets, "select")
_ASSET_CHECK: Final = _Operation.of(PortalAssets, "check")
_HTTP_STATIC_CHECK: Final = _Operation.of(_HTTP, "_static_check")
_HTTP_STATIC_SELECT: Final = _Operation.of(_HTTP, "_static_select")
_HTTP_STATIC_REQUEST: Final = _Operation.of(_HTTP, "_static")
_HTTP_STATIC_SEND: Final = _Operation.of(_HTTP, "_static_send")
_CLIENT_CLOSE: Final = _Operation.of(PortalCoreClient, "close")
_PAIR_CLOSE: Final = _Operation.of(PortalPairingServer, "close")
_CUSTODY_CLOSE: Final = _Operation.of(DeviceCustody, "close")

_SOURCES: Final = tuple(
    _Operation.of(owner, name)
    for owner, names in (
        (
            PortalSecurity,
            (
                "__init__",
                "_check",
                "_read_current",
                "paired_read",
                "_stream_current",
                "paired_stream",
                "paired_write",
                "_health_current",
                "healthz",
                "_ordinary",
                "_cookie",
                "_call",
                "initial_pair",
                "_initial_metadata",
                "_metadata",
                "_read_body",
                "_private",
                "_refuse",
                "_static_current",
                "static",
                "_static_error_current",
            ),
        ),
        (PortalSecurity.paired_read, ("__wrapped__",)),
        (PortalSecurity.paired_stream, ("__wrapped__",)),
        (PortalSecurity.paired_write, ("__wrapped__",)),
        (PortalSecurity.healthz, ("__wrapped__",)),
        (
            PortalCoreClient,
            ("__init__", "read", "disable", "health", "subscribe", "begin_close", "close"),
        ),
        (core_source, ("_disable_sources", "_health_sources")),
        (stream_source, ("stream_source_check", "stream_query")),
        (
            HTTPMarketStream,
            (
                "__init__",
                "_check",
                "_deliver",
                "_watch",
                "_disconnected",
                "_wait",
                "run",
                "_finish",
                "close",
                "retired",
            ),
        ),
        (PortalPairingServer, ("__init__", "start", "wait", "close")),
        (DeviceCustody, ("close",)),
        (device_source, ("open_portal_devices",)),
        (security_source, ("http_source_check", "http_source_declarations")),
        (view_source, ("private_view_bytes",)),
        (
            _HTTP,
            (
                "__init__",
                "_check",
                "begin_close",
                "_get",
                "_stream",
                "_claim",
                "_release",
                "close_stream",
                "_request",
                "_pair",
                "_disable",
                "_health",
                "_health_check",
                "_health_send",
                "_health_refused",
                "_public_refused",
                "_public_failed",
                "_pair_current",
                "_send",
                "_admit",
                "_failed",
                "_refuse",
                "__call__",
                "_static",
                "_static_check",
                "_static_metadata",
                "_static_select",
                "_static_send",
                "_execute",
                "_static_refused",
                "_request_refused",
                "_request_failed",
            ),
        ),
        (_Owned, ("__init__", "check")),
        (
            _Runtime,
            (
                "__init__",
                "_seal",
                "_binding",
                "_prepare",
                "_claim",
                "_release",
                "_refused",
                "_health_refused",
                "__call__",
                "_observe",
                "_retire_request",
                "_finish",
                "_collect",
                "close",
                "lifespan",
            ),
        ),
        (_Runtime.lifespan, ("__wrapped__",)),
        (_Input, ("of",)),
        (PortalSecurity.static, ("__wrapped__",)),
        (PortalAssets, ("__init__", "select", "check")),
        (asset_source, ("_origin",)),
    )
    for name in names
)


_FUNCTIONS: Final = tuple(
    (
        function,
        function.__code__,
        tuple(
            (key, function.__globals__.get(key, _ABSENT))
            for key in function.__code__.co_names
            if key not in ("_SOURCES", "_FUNCTIONS")
        ),
    )
    for source in (
        _held,
        _sources,
        _security_operation,
        _disable_route,
        _body,
        _query,
        _error,
        _safe_error,
        _initialize_safe_response,
        _initialize_health_response,
        _stop_http,
        _retain,
        _framework,
        _close_original,
        _asset_sources,
    )
    for function in (cast("FunctionType", source),)
)
