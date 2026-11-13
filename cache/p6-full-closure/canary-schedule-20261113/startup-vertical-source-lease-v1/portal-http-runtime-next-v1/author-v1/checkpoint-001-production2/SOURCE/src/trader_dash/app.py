"""Original paired-device HTTP composition; no TCP listener or launch authority.

create_app requires a selected protected Core path and opens existing native
custody in its lifespan. compose_http_app is the concrete-owner ASGI component;
ordinary-UID fixtures of it do not qualify production portal1002/deploy1003.
TLS, the launcher, provision/default ownership, assets and SSE remain external.
"""

from __future__ import annotations

import asyncio
import inspect
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path
from types import CodeType, FunctionType
from typing import TYPE_CHECKING, Final, cast
from urllib.parse import parse_qsl

from fastapi import FastAPI

from trader_dash import devices as device_source
from trader_dash.core import PortalCoreClient, PortalCoreRefusedError
from trader_dash.devices import CustodyHeldError, DeviceCustody, open_portal_devices
from trader_dash.pairing import PortalPairingServer
from trader_dash.security import (
    MAX_BODY_BYTES,
    PAIR_PATH,
    AdmissionReason,
    AdmissionRefusedError,
    PortalSecurity,
    PrivateDeviceReply,
)
from trader_domain import brain_portal_view as view_source
from trader_domain import portal_security as policy
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_portal_view import PortalRead, private_view_bytes
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import SystemClock
from trader_domain.portal_devices import device_cookie_from_header

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from starlette.types import Message, Receive, Scope, Send

_ABSENT: Final = object()
_BODY_TIMEOUT_S: Final = 5
# Engineering envelope, not an account or product-row limit. Native selectors
# still retain every original PortalRead field bound and page refusal.
_QUERY_BYTES: Final = policy.MAX_FIELD_CHARS
_HEADERS = frozenset(
    {"host", "origin", "sec-fetch-site", "content-type", "x-trader-csrf", "cookie",
     "content-length", "transfer-encoding"}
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
        return cls(owner, name, raw, fn, fn.__code__, tuple(
            (key, fn.__globals__.get(key, _ABSENT))
            for key in fn.__code__.co_names if key != "_SOURCES"
        ))

    def check(self) -> None:
        _held(condition=(
            inspect.getattr_static(self.owner, self.name, _ABSENT) is self.raw
            and self.function.__code__ is self.code
            and all(self.function.__globals__.get(key, _ABSENT) is value
                    for key, value in self.bindings)
        ))


def _sources(*owners: object) -> None:
    for operation in _SOURCES:
        operation.check()
        for owner in owners:
            if type(owner) is operation.owner:
                _held(condition=inspect.getattr_static(owner, operation.name, _ABSENT)
                      is operation.raw)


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
            if policy._TOKEN.fullmatch(key) is None:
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
            kind=policy.RequestKind.WRITE if path == PAIR_PATH else policy.RequestKind.READ,
            host=headers.get("host"), origin=headers.get("origin"),
            sec_fetch_site=headers.get("sec-fetch-site"),
            content_type=headers.get("content-type"), csrf=headers.get("x-trader-csrf"),
            client_ip=client[0],
        )
        return cls(facts, path, scope.get("query_string", b""), headers.get("cookie"), headers)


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
    if not value.path.startswith(prefix) or "/" in value.path[len(prefix):]:
        raise ValueError("PORTAL_ROUTE")
    if len(value.query) > _QUERY_BYTES:
        raise ValueError("PORTAL_QUERY_LIMIT")
    fields: dict[str, object] = {"provider_id": ProviderId(value.path[len(prefix):])}
    for key, text in parse_qsl(value.query.decode("ascii"), keep_blank_values=True,
                               strict_parsing=True, encoding="utf-8", errors="strict"):
        if key not in _QUERY_FIELDS or key in fields:
            raise ValueError("PORTAL_QUERY_FIELDS")
        if key in _INTEGERS:
            if not text or not text.isascii() or not text.isdecimal() or len(text) > 19:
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
        _held(condition=type(security) is PortalSecurity and type(client) is PortalCoreClient)
        self._security = self._original_security = security
        self._client = self._original_client = client
        self._closed = self._busy = False
        self._check()

    def _check(self) -> None:
        _held(condition=type(self) is _HTTP and not self._closed
              and self._security is self._original_security
              and self._client is self._original_client)
        _sources(self, self._security, self._client)
        self._security._check()

    def begin_close(self) -> None:
        self._closed = True

    async def _get(self, value: _Input, receive: Receive) -> _Reply:
        with self._security.paired_read(value.facts, value.cookie):
            if (value.headers.get("content-length", "0") != "0"
                    or "transfer-encoding" in value.headers):
                self._security._refuse(policy.RequestRefusal.MALFORMED)
            await _body(receive, 0)
            try:
                query = _query(value)
            except (ValueError, TypeError):
                self._security._refuse(AdmissionReason.ROUTE if not value.path.startswith(
                    "/api/v1/brains/") else policy.RequestRefusal.MALFORMED)
            self._check()
            view = await self._client.read(query)
            self._check()
            return _Reply(private_view_bytes(view))

    async def _pair(self, value: _Input, receive: Receive) -> _Reply:
        self._security._initial_metadata(value.facts, value.path, PAIR_PATH)
        if value.query:
            self._security._refuse(policy.RequestRefusal.MALFORMED)
        body = await _body(receive, MAX_BODY_BYTES)
        self._check()
        reply = self._security.initial_pair(value.facts, value.path, body)
        return _Reply(canonical_bytes({"csrf": reply.csrf}), pair=reply)

    def _pair_current(self, reply: PrivateDeviceReply) -> None:
        _held(condition=reply.set_cookie is not None)
        if reply.set_cookie is None:
            raise PortalHTTPHeldError
        token = device_cookie_from_header(reply.set_cookie.split(";", 1)[0])
        self._security._private(token, reply.csrf, include_cookie=True)

    async def _send(self, value: _Input, reply: _Reply, send: Send) -> None:
        self._check()
        headers = [(k.lower().encode("ascii"), v.encode("ascii"))
                   for k, v in policy.response_headers(policy.ResponseKind.API)]
        headers.extend([(b"content-type", b"application/json"),
                        (b"content-length", str(len(reply.body)).encode("ascii"))])
        if reply.pair is not None:
            _held(condition=reply.pair.set_cookie is not None)
            headers.append((b"set-cookie", cast("str", reply.pair.set_cookie).encode("ascii")))
        for message in (
            {"type": "http.response.start", "status": reply.status, "headers": headers},
            {"type": "http.response.body", "body": reply.body},
        ):
            self._check()
            if reply.pair is None:
                with self._security.paired_read(value.facts, value.cookie):
                    await send(cast("Message", message))
            else:
                self._pair_current(reply.pair)
                await send(cast("Message", message))
                self._pair_current(reply.pair)
            self._check()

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
            if self._busy:
                self._security._refuse(AdmissionReason.OWNER_HELD)
            value = _Input.of(scope)
            self._busy = acquired = True
            reply = await (self._pair(value, receive) if value.path == PAIR_PATH
                           else self._get(value, receive))
            await self._send(value, reply, actual_send)
        except AdmissionRefusedError as error:
            if started:
                raise
            await _error(send, error.event.status)
        except (PortalHTTPHeldError, CustodyHeldError, PortalCoreRefusedError):
            if started:
                raise
            await _error(send, 503)
        except (ValueError, TypeError, UnicodeError, TimeoutError):
            if started:
                raise
            self._check()
            try:
                self._security._refuse(policy.RequestRefusal.MALFORMED)
            except AdmissionRefusedError as error:
                await _error(send, error.event.status)
        finally:
            if acquired:
                self._busy = False


async def _error(send: Send, status: int) -> None:
    body = b'{"code":"PORTAL_REQUEST_REFUSED"}'
    headers = [(k.lower().encode("ascii"), v.encode("ascii"))
               for k, v in policy.response_headers(policy.ResponseKind.API)]
    headers.extend([(b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode("ascii"))])
    await send({"type": "http.response.start", "status": status, "headers": headers})
    await send({"type": "http.response.body", "body": body})


def _retain(primary: BaseException | None, error: BaseException) -> BaseException:
    if primary is None:
        return error
    if error is not primary:
        BaseException.add_note(primary, "PORTAL_CLEANUP_SECONDARY:" + type(error).__name__)
        if primary.__cause__ is None:
            primary.__cause__ = error
    return primary


class _Runtime:
    def __init__(self, path: Path) -> None:
        self._path = path
        self._custody: DeviceCustody | None = None
        self._pair: PortalPairingServer | None = None
        self._client: PortalCoreClient | None = None
        self._http: _HTTP | None = None
        self._observer: asyncio.Task[None] | None = None
        self._closing = False
        self._failure: BaseException | None = None
        self._cleanup: asyncio.Task[None] | None = None

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if self._closing or self._failure is not None or self._http is None:
            await _error(send, 503)
            return
        _sources(self)
        await self._http(scope, receive, send)

    async def _observe(self) -> None:
        pair = self._pair
        if pair is None:
            raise PortalHTTPHeldError
        try:
            await pair.wait()
        except asyncio.CancelledError:
            raise
        except BaseException as error:
            self._failure = _retain(self._failure, error)
        else:
            self._failure = _retain(self._failure, PortalHTTPHeldError())
        if self._http is not None:
            self._http.begin_close()

    async def _finish(self) -> None:
        if self._http is not None:
            self._http.begin_close()
        for owner, close in ((self._client, _CLIENT_CLOSE), (self._pair, _PAIR_CLOSE)):
            if owner is not None:
                try:
                    await close(owner)
                except BaseException as error:
                    self._failure = _retain(self._failure, error)
        observer = self._observer
        if observer is not None:
            observer.cancel()
            results = await asyncio.gather(observer, return_exceptions=True)
            for result in results:
                if isinstance(result, BaseException) and not isinstance(result, asyncio.CancelledError):
                    self._failure = _retain(self._failure, result)
        if self._custody is not None:
            try:
                _CUSTODY_CLOSE(self._custody)
            except BaseException as error:
                self._failure = _retain(self._failure, error)
        if self._failure is not None:
            raise self._failure

    async def close(self) -> None:
        self._closing = True
        if self._cleanup is None:
            self._cleanup = asyncio.create_task(self._finish())
        primary: BaseException | None = None
        while not self._cleanup.done():
            try:
                await asyncio.shield(self._cleanup)
            except asyncio.CancelledError as error:
                primary = _retain(primary, error)
            except BaseException as error:
                primary = _retain(primary, error)
        try:
            self._cleanup.result()
        except BaseException as error:
            primary = _retain(primary, error)
        if primary is not None:
            raise primary

    @asynccontextmanager
    async def lifespan(self, _app: FastAPI) -> AsyncIterator[None]:
        try:
            _sources(self)
            self._custody = open_portal_devices(SystemClock())
            security = PortalSecurity(self._custody)
            self._pair = PortalPairingServer(self._custody)
            self._client = PortalCoreClient(self._path)
            self._http = _HTTP(security, self._client)
            await self._pair.start()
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
    application = FastAPI(debug=False, docs_url=None, redoc_url=None, openapi_url=None,
                          redirect_slashes=False,
                          lifespan=owner.lifespan if type(owner) is _Runtime else None)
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
    _held(condition=type(core_path) is type(Path("/")) and core_path.is_absolute()
          and core_path.name == "core.sock")
    return _framework(_Runtime(core_path))


_CLIENT_CLOSE: Final = PortalCoreClient.close
_PAIR_CLOSE: Final = PortalPairingServer.close
_CUSTODY_CLOSE: Final = DeviceCustody.close

_SOURCES: Final = tuple(
    _Operation.of(owner, name)
    for owner, names in (
        (PortalSecurity, ("__init__", "_check", "_read_current", "paired_read", "_cookie",
                          "_call", "initial_pair", "_initial_metadata", "_private", "_refuse")),
        (PortalSecurity.paired_read, ("__wrapped__",)),
        (PortalCoreClient, ("__init__", "read", "begin_close", "close")),
        (PortalPairingServer, ("__init__", "start", "wait", "close")),
        (DeviceCustody, ("close",)),
        (device_source, ("open_portal_devices",)),
        (view_source, ("private_view_bytes",)),
        (_HTTP, ("__init__", "_check", "begin_close", "_get", "_pair", "_pair_current",
                  "_send", "__call__")),
        (_Runtime, ("__init__", "__call__", "_observe", "_finish", "close", "lifespan")),
        (_Runtime.lifespan, ("__wrapped__",)),
        (_Input, ("of",)),
    )
    for name in names
)
