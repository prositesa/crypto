"""Original paired-device HTTP composition; no TCP listener or launch authority.

create_app requires a selected protected Core path and opens existing native
custody in its lifespan. Ordinary-UID ASGI fixtures stay in tests/support;
they do not qualify production portal1002/deploy1003.
The HTTPS launcher owns TLS; the paired market relay owns its native stream lifetime.
The original six local assets use their own STATIC admission and lifetime.
"""

from __future__ import annotations

import asyncio
import os
import re
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Final, NoReturn, cast
from urllib.parse import parse_qsl

from fastapi import FastAPI
from pydantic import BaseModel, ConfigDict

from trader_dash.assets import PortalAsset, PortalAssets, PortalAssetsHeldError
from trader_dash.core import PortalCoreClient, PortalCoreRefusedError, PortalPageChangedError
from trader_dash.devices import CustodyHeldError, DeviceCustody, open_portal_devices
from trader_dash.http_market_stream import PATH as STREAM_PATH
from trader_dash.http_market_stream import HTTPMarketStream, StreamHeldError, stream_query
from trader_dash.http_portal_stream import PATH as PORTAL_STREAM_PATH
from trader_dash.http_portal_stream import HTTPPortalStream, portal_stream_scope
from trader_dash.pairing import PortalPairingServer
from trader_dash.paper_account_http import (
    PAPER_ACCOUNT_READ_ROUTES,
    paper_account_http_query,
    paper_account_http_response,
)
from trader_dash.portal_account_http import (
    ACCOUNT_READ_ROUTES,
    account_http_query,
    account_http_response,
)
from trader_dash.portal_bundle import PORTAL_ROUTES, PortalBundle
from trader_dash.portal_learning_http import (
    LEARNING_READ_PATH,
    learning_http_query,
    learning_http_response,
)
from trader_dash.portal_library import PortalLibrary
from trader_dash.portal_library_http import (
    LIBRARY_READ_ROUTES,
    library_http_query,
    library_http_response,
)
from trader_dash.portal_promotion_http import (
    PROMOTION_READ_PATH,
    promotion_http_query,
    promotion_http_response,
)
from trader_dash.portal_recovery_http import (
    RECOVERY_READ_PATH,
    recovery_http_query,
    recovery_http_response,
)
from trader_dash.portal_status_http import (
    STATUS_READ_ROUTES,
    status_http_query,
    status_http_response,
)
from trader_dash.security import (
    MAX_BODY_BYTES,
    PAIR_PATH,
    AdmissionReason,
    AdmissionRefusedError,
    PortalSecurity,
    PrivateDeviceReply,
    RefusalCode,
)
from trader_domain import brain_adminwire as aw
from trader_domain import health_wire as hw
from trader_domain import portal_security as policy
from trader_domain.brain_catalog import PLANS_OF, ProviderId, VendorPlan
from trader_domain.brain_ids import (
    ACCOUNT_ID_PATTERN,
    MAX_INT64,
    SHA256_PATTERN,
    SIGNIN_SESSION_ID_PATTERN,
)
from trader_domain.brain_portal_view import DiscussionRead, PortalRead, private_view_bytes
from trader_domain.brain_records import AdminVerb, SwitchReason
from trader_domain.brain_wire import PASTE_CODE_MAX_CHARS, PasteCode
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import SystemClock
from trader_domain.portal_devices import device_cookie_from_header
from trader_domain.portal_http_prelude import WriteMethod

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Awaitable, Sequence

    from starlette.types import Message, Receive, Scope, Send

_BODY_TIMEOUT_S: Final = 5
_STATIC_ROUTES: Final = (
    frozenset(
        {
            "/",
            "/static/app.82274458f24d99a0328bdd27e9f42049bac77e4aff548f38d70b50e9d381f5c7.css",
            "/static/app.3f204915348ea0ef79eb1a6c723de21fc97682b1c08d5eb0b4d0cb8fcc460b63.js",
            "/static/fonts/ArabicSans.ce85091f020920b65762b387b194ef59457ea5b25b760f2dcc35240a94bb8669.woff2",
            "/static/fonts/OFL.07fc70bfeb985cc1a87a8587d0a0c80bab11c86c9dc3fd95b6f0cb332f983e96.txt",
            "/static/PROVENANCE.b28839e1f10f0a170b8984f04bf38f673967a48a780f41df0b104668ed515917.json",
        }
    )
    | PORTAL_ROUTES
)
_STATIC_OK: Final = 200
_MARKET_READ_ROUTES: Final = frozenset({"/api/v1/market/symbols", "/api/v1/market/snapshot"})
MAX_STREAMS: Final = 4
_MAX_STATIC_REQUESTS: Final = 8
_INTEGER_CHARS: Final = len(str(MAX_INT64))
_SETTINGS_SHA: Final = re.compile(SHA256_PATTERN)
_HEADER_TOKEN: Final = policy._TOKEN  # noqa: SLF001 -- Shared external HTTP header grammar.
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
        "last-event-id",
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


_CLAUDE_VIEW = "/api/v1/brains/claude_cli"
_CLAUDE_PREFIX = _CLAUDE_VIEW + "/"
_CLAUDE_PROJECTION = "private-portal/v2"
_ACCOUNT_ID = re.compile(ACCOUNT_ID_PATTERN)
_SIGNIN_ID = re.compile(SIGNIN_SESSION_ID_PATTERN)
# A JSON string may encode each character of the native limit as one Unicode escape.
_CODE_BODY_BYTES = len(b'{"code":""}') + len(rb"\u0021") * PASTE_CODE_MAX_CHARS
_SETTINGS_FIELD = "if_settings_sha256"
_CLAUDE_WRITES = {
    "accounts": AdminVerb.ACCOUNT_ADD,
    "enable": AdminVerb.PROVIDER_ENABLE,
    "test": AdminVerb.TEST,
}
_CLAUDE_ACCOUNT_WRITES = {
    "signin": AdminVerb.SIGNIN_START,
    "activate": AdminVerb.ACCOUNT_ACTIVATE,
    "signout": AdminVerb.ACCOUNT_SIGNOUT,
}
_CLAUDE_SIGNIN_WRITES = {"code": AdminVerb.SIGNIN_CODE, "cancel": AdminVerb.SIGNIN_CANCEL}
_CLAUDE_FIELDS = {
    AdminVerb.ACCOUNT_ADD: frozenset({"plan"}),
    AdminVerb.ACCOUNT_ACTIVATE: frozenset({"switch_reason"}),
    AdminVerb.PROVIDER_ENABLE: frozenset({_SETTINGS_FIELD}),
    AdminVerb.TEST: frozenset({_SETTINGS_FIELD}),
}


class _ClaudeSignInCodeBody(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True)

    code: PasteCode


@dataclass(frozen=True, slots=True)
class _ClaudeRoute:
    verb: AdminVerb
    account_id: str | None = field(default=None, repr=False)
    session_id: str | None = field(default=None, repr=False)

    @property
    def method(self) -> WriteMethod:
        return WriteMethod.DELETE if self.verb is AdminVerb.ACCOUNT_REMOVE else WriteMethod.POST


def _claude_route(path: str) -> _ClaudeRoute | None:
    if not path.startswith(_CLAUDE_PREFIX):
        return None
    match path[len(_CLAUDE_PREFIX) :].split("/"):
        case [end] if end in _CLAUDE_WRITES:
            return _ClaudeRoute(_CLAUDE_WRITES[end])
        case ["accounts", account] if _ACCOUNT_ID.fullmatch(account):
            return _ClaudeRoute(AdminVerb.ACCOUNT_REMOVE, account_id=account)
        case ["accounts", account, end] if end in _CLAUDE_ACCOUNT_WRITES and _ACCOUNT_ID.fullmatch(
            account
        ):
            return _ClaudeRoute(_CLAUDE_ACCOUNT_WRITES[end], account_id=account)
        case ["signin", session, end] if end in _CLAUDE_SIGNIN_WRITES and _SIGNIN_ID.fullmatch(
            session
        ):
            return _ClaudeRoute(_CLAUDE_SIGNIN_WRITES[end], session_id=session)
    return None


@dataclass(frozen=True)
class _Input:
    facts: policy.RequestFacts = field(repr=False)
    path: str = field(repr=False)
    query: bytes = field(repr=False)
    cookie: object = field(repr=False)
    headers: dict[str, str] = field(repr=False)
    claude: _ClaudeRoute | None = field(repr=False)
    write_method: WriteMethod | None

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
        claude = _claude_route(path)
        write_method = (
            WriteMethod.POST
            if _disable_route(path)
            else (claude.method if claude is not None else None)
        )
        facts = policy.RequestFacts(
            method=scope["method"],
            kind=(
                policy.RequestKind.HEALTHZ
                if path == "/healthz"
                else (
                    policy.RequestKind.STATIC
                    if path in _STATIC_ROUTES
                    else (
                        policy.RequestKind.WRITE
                        if path == PAIR_PATH or write_method is not None
                        else (
                            policy.RequestKind.STREAM
                            if _stream_route(path, scope.get("query_string", b""))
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
        return cls(
            facts,
            path,
            scope.get("query_string", b""),
            headers.get("cookie"),
            headers,
            claude,
            write_method,
        )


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


def _stream_route(path: object, query: bytes) -> bool:
    if path == PORTAL_STREAM_PATH:
        return True
    if path == STREAM_PATH:
        return True
    if path != _CLAUDE_VIEW:
        return False
    try:
        return ("stream", "signin") in _read_selectors(query)
    except ValueError:
        return False


def _read_selectors(query: bytes) -> list[tuple[str, str]]:
    if len(query) > _QUERY_BYTES:
        raise ValueError("PORTAL_QUERY_LIMIT")
    return parse_qsl(
        query.decode("ascii"),
        keep_blank_values=True,
        strict_parsing=True,
        encoding="utf-8",
        errors="strict",
    )


def _signin_scope(query: bytes) -> tuple[str, str]:
    rows = _read_selectors(query)
    fields = dict(rows)
    if len(rows) != len(fields) or fields.keys() != {"stream", "account_id", "session_id"}:
        raise ValueError("PORTAL_SIGNIN_SCOPE")
    account, session = fields["account_id"], fields["session_id"]
    if fields["stream"] != "signin" or not (
        _ACCOUNT_ID.fullmatch(account) and _SIGNIN_ID.fullmatch(session)
    ):
        raise ValueError("PORTAL_SIGNIN_SCOPE")
    return account, session


def _discussion_query(query: bytes) -> DiscussionRead:
    pairs = _read_selectors(query)
    if not pairs:
        return DiscussionRead()
    if len(pairs) != 1 or pairs[0][0] != "limit":
        raise ValueError("DISCUSSION_QUERY")
    text = pairs[0][1]
    if not text.isascii() or not text.isdigit() or text.startswith("0"):
        raise ValueError("DISCUSSION_QUERY")
    return DiscussionRead(limit=int(text))


def _query(value: _Input) -> tuple[PortalRead, bool]:
    prefix = "/api/v1/brains/"
    if not value.path.startswith(prefix) or "/" in value.path[len(prefix) :]:
        raise ValueError("PORTAL_ROUTE")
    fields: dict[str, object] = {"provider_id": ProviderId(value.path[len(prefix) :])}
    snapshot = False
    for key, text in _read_selectors(value.query):
        if key == "projection":
            if snapshot or value.path != _CLAUDE_VIEW or text != _CLAUDE_PROJECTION:
                raise ValueError("PORTAL_QUERY_PROJECTION")
            snapshot = True
            continue
        if key not in _QUERY_FIELDS or key in fields:
            raise ValueError("PORTAL_QUERY_FIELDS")
        if key in _INTEGERS:
            if not text or not text.isascii() or not text.isdecimal() or len(text) > _INTEGER_CHARS:
                raise ValueError("PORTAL_QUERY_INTEGER")
            fields[key] = int(text)
        else:
            fields[key] = text
    return PortalRead.model_validate(fields, strict=True), snapshot


def _trade_query(value: _Input) -> hw.TradeUniverseRequest | hw.TradeDetailRequest:
    if len(value.query) > _QUERY_BYTES:
        raise ValueError("PORTAL_QUERY_LIMIT")
    allowed = (
        {"after", "revision", "limit"} if value.path == "/api/v1/market/symbols" else {"symbol"}
    )
    fields: dict[str, object] = {}
    for key, text in parse_qsl(
        value.query.decode("ascii"),
        keep_blank_values=True,
        strict_parsing=True,
        encoding="utf-8",
        errors="strict",
        max_num_fields=3,
    ):
        if key not in allowed or key in fields:
            raise ValueError("PORTAL_QUERY_FIELDS")
        if key in {"revision", "limit"}:
            if not text or not text.isascii() or not text.isdecimal() or len(text) > _INTEGER_CHARS:
                raise ValueError("PORTAL_QUERY_INTEGER")
            fields[key] = int(text)
        else:
            fields[key] = text
    if value.path == "/api/v1/market/symbols":
        return hw.TradeUniverseRequest.model_validate(
            {"v": 1, "request_id": "http", "verb": "trade.universe", **fields},
            strict=True,
        )
    return hw.TradeDetailRequest.model_validate(
        {"v": 1, "request_id": "http", "verb": "trade.detail", **fields},
        strict=True,
    )


@dataclass(frozen=True)
class _Reply:
    body: bytes = field(repr=False)
    status: int = 200
    pair: PrivateDeviceReply | None = field(default=None, repr=False)
    asset: PortalAsset | None = field(default=None, repr=False)


class _HTTP:
    def __init__(
        self,
        security: PortalSecurity,
        client: PortalCoreClient,
        *,
        catalogue: PortalLibrary | None = None,
    ) -> None:
        _held(condition=type(security) is PortalSecurity and type(client) is PortalCoreClient)
        self._security = security
        self._client = client
        self._assets = PortalAssets()
        self._portal_assets: PortalBundle | None = None
        self._catalogue = catalogue
        self._closed = self._busy = False
        self._stream_owners: dict[asyncio.Task[object], HTTPMarketStream] = {}
        self._stream_tasks: set[asyncio.Task[object]] = set()
        self._static_tasks: set[asyncio.Task[object]] = set()
        self._check()

    def _check(self) -> None:
        _held(condition=not self._closed)

    def begin_close(self) -> None:
        self._closed = True

    def _refuse(self, code: RefusalCode) -> NoReturn:
        self._security._refuse(code)  # noqa: SLF001 -- Same actual request security owner.
        raise PortalHTTPHeldError

    async def _get(self, value: _Input, receive: Receive) -> _Reply:
        with self._security.paired_read(value.facts, value.cookie):
            if (
                value.headers.get("content-length", "0") != "0"
                or "transfer-encoding" in value.headers
            ):
                self._refuse(policy.RequestRefusal.MALFORMED)
            await _body(receive, 0)
            if value.path == "/api/v1/decisions":
                try:
                    discussion_query = _discussion_query(value.query)
                except (ValueError, TypeError):
                    self._refuse(policy.RequestRefusal.MALFORMED)
                self._check()
                discussion = await self._client.read_discussions(discussion_query)
                self._check()
                return _Reply(
                    canonical_bytes(
                        {
                            "projection": "private-discussion/v1",
                            "view": discussion.model_dump(mode="json"),
                        }
                    )
                )
            try:
                query, snapshot = _query(value)
            except (ValueError, TypeError):
                self._refuse(
                    AdmissionReason.ROUTE
                    if not value.path.startswith("/api/v1/brains/")
                    else policy.RequestRefusal.MALFORMED
                )
            self._check()
            if snapshot:
                view, provider_state = await self._client.read_snapshot(query)
                self._check()
                return _Reply(
                    canonical_bytes(
                        {
                            "projection": _CLAUDE_PROJECTION,
                            "view": view.model_dump(mode="json"),
                            "provider_state": (
                                None
                                if provider_state is None
                                else provider_state.model_dump(mode="json")
                            ),
                        }
                    )
                )
            view = await self._client.read(query)
            self._check()
            return _Reply(private_view_bytes(view))

    async def _pair(self, value: _Input, receive: Receive) -> _Reply:
        self._security._initial_metadata(value.facts, value.path, PAIR_PATH)  # noqa: SLF001 -- Concrete same-service resource and request owner.
        if value.query:
            self._refuse(policy.RequestRefusal.MALFORMED)
        body = await _body(receive, MAX_BODY_BYTES)
        self._check()
        reply = self._security.initial_pair(value.facts, value.path, body)
        return _Reply(canonical_bytes({"csrf": reply.csrf}), pair=reply)

    async def _trade_get(self, value: _Input, receive: Receive) -> _Reply:
        with self._security.paired_read(value.facts, value.cookie):
            if (
                value.headers.get("content-length", "0") != "0"
                or "transfer-encoding" in value.headers
            ):
                self._refuse(policy.RequestRefusal.MALFORMED)
            await _body(receive, 0)
            query = _trade_query(value)
            self._check()
            if isinstance(query, hw.TradeUniverseRequest):
                try:
                    page = await self._client.trade_universe(
                        after=query.after, revision=query.revision, limit=query.limit
                    )
                except PortalPageChangedError:
                    self._check()
                    return _Reply(canonical_bytes({"code": "MARKET_PAGE_CHANGED"}), status=409)
                reply: hw.TradeUniverseReply | hw.TradeDetailReply = hw.TradeUniverseReply(
                    v=1,
                    request_id="http",
                    verb="trade.universe",
                    page=page,
                )
            else:
                detail = await self._client.trade_detail(query.symbol)
                reply = hw.TradeDetailReply(
                    v=1, request_id="http", verb="trade.detail", symbol=query.symbol, detail=detail
                )
            self._check()
            body = canonical_bytes(reply.model_dump(mode="python"))
            _held(condition=0 < len(body) <= hw.MAX_FRAME_BYTES)
            return _Reply(body)

    async def _paper_get(self, value: _Input, receive: Receive) -> _Reply:
        with self._security.paired_read(value.facts, value.cookie):
            if (
                value.headers.get("content-length", "0") != "0"
                or "transfer-encoding" in value.headers
            ):
                self._refuse(policy.RequestRefusal.MALFORMED)
            await _body(receive, 0)
            request = paper_account_http_query(
                value.path, value.query, request_id=os.urandom(16).hex()
            )
            self._check()
            response = await self._client.read_paper(request)
            self._check()
            status, body = paper_account_http_response(request, response)
            return _Reply(body, status=status)

    async def _account_get(self, value: _Input, receive: Receive) -> _Reply:
        with self._security.paired_read(value.facts, value.cookie):
            if (
                value.headers.get("content-length", "0") != "0"
                or "transfer-encoding" in value.headers
            ):
                self._refuse(policy.RequestRefusal.MALFORMED)
            await _body(receive, 0)
            request = account_http_query(value.path, value.query, request_id=os.urandom(16).hex())
            self._check()
            response = await self._client.read_account(request)
            self._check()
            status, body = account_http_response(request, response)
            return _Reply(body, status=status)

    async def _request(self, value: _Input, receive: Receive) -> _Reply:  # noqa: C901, PLR0911 -- One closed branch per original read/action family.
        if value.path in PAPER_ACCOUNT_READ_ROUTES:
            return await self._paper_get(value, receive)
        if value.path in LIBRARY_READ_ROUTES:
            return await self._library_get(value, receive)
        if value.path in STATUS_READ_ROUTES:
            return await self._status_get(value, receive)
        if value.path == RECOVERY_READ_PATH:
            return await self._recovery_get(value, receive)
        if value.path == LEARNING_READ_PATH:
            return await self._learning_get(value, receive)
        if value.path == PROMOTION_READ_PATH:
            return await self._promotion_get(value, receive)
        if value.path in ACCOUNT_READ_ROUTES:
            return await self._account_get(value, receive)
        if value.path in _MARKET_READ_ROUTES:
            return await self._trade_get(value, receive)
        if value.path == "/healthz":
            return await self._health(value, receive)
        if value.path == PAIR_PATH:
            return await self._pair(value, receive)
        if _disable_route(value.path):
            return await self._disable(value, receive)
        if value.claude is not None:
            return await self._claude_write(value, value.claude, receive)
        return await self._get(value, receive)

    async def _library_get(self, value: _Input, receive: Receive) -> _Reply:
        with self._security.paired_read(value.facts, value.cookie):
            if (
                value.headers.get("content-length", "0") != "0"
                or "transfer-encoding" in value.headers
            ):
                self._refuse(policy.RequestRefusal.MALFORMED)
            await _body(receive, 0)
            query = library_http_query(value.path, value.query)
            self._check()
            status, body = library_http_response(self._catalogue, query)
            self._check()
            return _Reply(body, status=status)

    async def _status_get(self, value: _Input, receive: Receive) -> _Reply:
        with self._security.paired_read(value.facts, value.cookie):
            if (
                value.headers.get("content-length", "0") != "0"
                or "transfer-encoding" in value.headers
            ):
                self._refuse(policy.RequestRefusal.MALFORMED)
            await _body(receive, 0)
            request = status_http_query(value.path, value.query, request_id=os.urandom(16).hex())
            self._check()
            response = await self._client.read_status(request)
            self._check()
            status, body = status_http_response(request, response)
            return _Reply(body, status=status)

    async def _learning_get(self, value: _Input, receive: Receive) -> _Reply:
        with self._security.paired_read(value.facts, value.cookie):
            if (
                value.headers.get("content-length", "0") != "0"
                or "transfer-encoding" in value.headers
            ):
                self._refuse(policy.RequestRefusal.MALFORMED)
            await _body(receive, 0)
            request = learning_http_query(value.query, request_id=os.urandom(16).hex())
            self._check()
            response = await self._client.read_learning(request)
            self._check()
            status, body = learning_http_response(request, response)
            return _Reply(body, status=status)

    async def _promotion_get(self, value: _Input, receive: Receive) -> _Reply:
        with self._security.paired_read(value.facts, value.cookie):
            if (
                value.headers.get("content-length", "0") != "0"
                or "transfer-encoding" in value.headers
            ):
                self._refuse(policy.RequestRefusal.MALFORMED)
            await _body(receive, 0)
            request = promotion_http_query(value.path, value.query, request_id=os.urandom(16).hex())
            self._check()
            response = await self._client.read_promotion(request)
            self._check()
            status, body = promotion_http_response(request, response)
            return _Reply(body, status=status)

    async def _recovery_get(self, value: _Input, receive: Receive) -> _Reply:
        with self._security.paired_read(value.facts, value.cookie):
            if (
                value.headers.get("content-length", "0") != "0"
                or "transfer-encoding" in value.headers
            ):
                self._refuse(policy.RequestRefusal.MALFORMED)
            await _body(receive, 0)
            request = recovery_http_query(value.query, request_id=os.urandom(16).hex())
            self._check()
            response = await self._client.read_recovery(request)
            self._check()
            status, body = recovery_http_response(request, response)
            return _Reply(body, status=status)

    def _static_metadata(self, value: _Input) -> None:
        if (
            value.path not in _STATIC_ROUTES
            or value.query
            or value.headers.get("content-length", "0") != "0"
            or "transfer-encoding" in value.headers
        ):
            self._refuse(policy.RequestRefusal.MALFORMED)

    def _static_select(self, value: _Input, bundle: PortalAssets | PortalBundle) -> PortalAsset:
        self._check()
        with self._security.static(value.facts):
            _HTTP._static_metadata(self, value)
            asset = bundle.select(value.path)
            _held(condition=type(asset) is PortalAsset)
            selected = cast("PortalAsset", asset)
            self._check()
            return selected

    async def _static(self, value: _Input, receive: Receive) -> _Reply:
        self._check()
        with self._security.static(value.facts):
            _HTTP._static_metadata(self, value)
            await _body(receive, 0)
            self._check()
            bundle: PortalAssets | PortalBundle = self._assets
            if value.path in PORTAL_ROUTES:
                if self._portal_assets is None:
                    self._portal_assets = PortalBundle()
                bundle = self._portal_assets
            asset = _HTTP._static_select(self, value, bundle)
            return _Reply(asset.body, asset=asset)

    async def _static_send(self, value: _Input, reply: _Reply, send: Send) -> None:
        asset = reply.asset
        if asset is None:
            raise PortalHTTPHeldError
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
                self._check()
                with self._security.static(value.facts):
                    _HTTP._static_metadata(self, value)
                    await send(cast("Message", message))
                    self._check()
                    _HTTP._static_metadata(self, value)

    async def _health(self, value: _Input, receive: Receive) -> _Reply:
        with self._security.healthz(value.facts):
            await _body(receive, 0)
            self._check()
            try:
                state = await self._client.health()
            except ValueError:
                self._check()
                return _Reply(b"", status=503)
            self._check()
            _held(condition=type(state) is str and state in ("STARTING", "RUNNING", "STOPPING"))
            return _Reply(b"", status=200 if state == "RUNNING" else 503)

    async def _health_send(self, value: _Input, reply: _Reply, send: Send) -> None:
        self._check()
        _held(condition=reply.body == b"" and reply.status in (200, 503) and reply.pair is None)
        for message in (
            {
                "type": "http.response.start",
                "status": reply.status,
                "headers": list(_HEALTH_HEADERS),
            },
            {"type": "http.response.body", "body": b""},
        ):
            self._check()
            with self._security.healthz(value.facts):
                await send(cast("Message", message))
            self._check()

    async def _health_refused(self, send: Send, status: int) -> None:
        await _safe_error(send, status, _HEALTH_HEADERS, b"")

    async def _public_refused(self, scope: Scope, send: Send, status: int) -> None:
        if scope.get("path") == "/healthz" and status == _UNAVAILABLE:
            await cast("Awaitable[None]", _HTTP._health_refused(self, send, status))
        else:
            await _error(send, status)

    async def _public_failed(
        self, scope: Scope, send: Send, primary: BaseException, *, started: bool
    ) -> None:
        if scope.get("path") != "/healthz":
            await self._failed(send, primary, started=started)
        elif not started:
            try:
                await cast("Awaitable[None]", _HTTP._health_refused(self, send, 503))
            except BaseException as secondary:
                raise primary from secondary

    async def _static_refused(self, send: Send, status: int) -> None:
        await _safe_error(send, status, _SAFE_HEADERS, _SAFE_BODY)

    async def _request_refused(self, scope: Scope, send: Send, status: int) -> None:
        if scope.get("path") in _STATIC_ROUTES:
            await cast("Awaitable[None]", _HTTP._static_refused(self, send, status))
        else:
            await cast("Awaitable[None]", _HTTP._public_refused(self, scope, send, status))

    async def _request_failed(
        self, scope: Scope, send: Send, primary: BaseException, *, started: bool
    ) -> None:
        if scope.get("path") not in _STATIC_ROUTES:
            await cast(
                "Awaitable[None]",
                _HTTP._public_failed(self, scope, send, primary, started=started),
            )
            return
        if started:
            return
        try:
            try:
                self._security._refuse(AdmissionReason.OWNER_HELD)  # noqa: SLF001 -- Concrete same-service resource and request owner.
            except AdmissionRefusedError:
                pass
            except PortalHTTPHeldError:
                BaseException.add_note(primary, "PORTAL_SECURITY_EVENT_SOURCE_HELD")
            await cast("Awaitable[None]", _HTTP._static_refused(self, send, 503))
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
            fields = self._security._read_body(body, frozenset({"if_settings_sha256"}))  # noqa: SLF001 -- Concrete same-service resource and request owner.
            digest: object = fields["if_settings_sha256"]
            if type(digest) is not str or _SETTINGS_SHA.fullmatch(digest) is None:
                self._refuse(policy.RequestRefusal.MALFORMED)
            provider = ProviderId(value.path[len("/api/v1/brains/") : -len("/disable")])
            reply = await self._client.disable(
                self._security, value.facts, value.cookie, provider, digest
            )
            self._check()
            if type(reply) is aw.AdminRefusedV2:
                return _Reply(_SAFE_BODY, status=409)
            return _Reply(canonical_bytes(reply.model_dump(mode="json")))

    async def _claude_write(self, value: _Input, route: _ClaudeRoute, receive: Receive) -> _Reply:
        with self._security.paired_write(value.facts, value.cookie, route.method):
            if value.query:
                self._refuse(policy.RequestRefusal.MALFORMED)
            fields = await self._claude_fields(route.verb, receive)
            self._check()
            if route.account_id is not None:
                fields["account_id"] = route.account_id
            if route.session_id is not None:
                fields["session_id"] = route.session_id
            reply = await self._client.claude_write(
                self._security, value.facts, value.cookie, route.verb, fields
            )
            self._check()
            if isinstance(reply, aw.AdminRefusedV2):
                if reply.code in {"CAPABILITY_UNAVAILABLE", "RUNNER_UNAVAILABLE"}:
                    return _Reply(canonical_bytes({"error": "UNAVAILABLE"}), status=409)
                return _Reply(_SAFE_BODY, status=409)
            return _Reply(canonical_bytes(reply.model_dump(mode="json")))

    async def _claude_fields(self, verb: AdminVerb, receive: Receive) -> dict[str, object]:
        if verb is AdminVerb.SIGNIN_CODE:
            body = await _body(receive, _CODE_BODY_BYTES)
            try:
                parsed = _ClaudeSignInCodeBody.model_validate(loads_strict(body))
            except ValueError:
                # A JSON or model error may contain input. Refuse outside the exception scope.
                pass
            else:
                return {"code": parsed.code}
            self._refuse(policy.RequestRefusal.MALFORMED)

        body = await _body(receive, MAX_BODY_BYTES)
        fields = self._security._read_body(  # noqa: SLF001 -- Original closed HTTP body decoder.
            body, _CLAUDE_FIELDS.get(verb, frozenset())
        )
        if verb is AdminVerb.ACCOUNT_ADD:
            plan = VendorPlan(cast("str", fields["plan"]))
            if plan not in PLANS_OF[ProviderId.CLAUDE_CLI]:
                self._refuse(policy.RequestRefusal.MALFORMED)
            fields["plan"] = plan
        elif verb is AdminVerb.ACCOUNT_ACTIVATE:
            fields["switch_reason"] = SwitchReason(cast("str", fields["switch_reason"]))
        elif verb in {AdminVerb.PROVIDER_ENABLE, AdminVerb.TEST}:
            digest = fields[_SETTINGS_FIELD]
            if type(digest) is not str or _SETTINGS_SHA.fullmatch(digest) is None:
                self._refuse(policy.RequestRefusal.MALFORMED)
        return fields

    def _pair_current(self, reply: PrivateDeviceReply) -> None:
        _held(condition=reply.set_cookie is not None)
        if reply.set_cookie is None:
            raise PortalHTTPHeldError
        token = device_cookie_from_header(reply.set_cookie.split(";", 1)[0])
        self._security._private(token, reply.csrf, include_cookie=True)  # noqa: SLF001 -- Concrete same-service resource and request owner.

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
                if value.write_method is not None:
                    with self._security.paired_write(value.facts, value.cookie, value.write_method):
                        await send(cast("Message", message))
                else:
                    with self._security.paired_read(value.facts, value.cookie):
                        await send(cast("Message", message))
            else:
                self._pair_current(reply.pair)
                await send(cast("Message", message))
                self._pair_current(reply.pair)
            self._check()

    async def _portal_stream(self, value: _Input, receive: Receive, send: Send) -> None:
        with self._security.paired_stream(value.facts, value.cookie):
            if (
                value.headers.get("content-length", "0") != "0"
                or "transfer-encoding" in value.headers
            ):
                self._refuse(policy.RequestRefusal.MALFORMED)
            scope = portal_stream_scope(value.query)
            await _body(receive, 0)
        self._check()
        task = asyncio.current_task()
        _held(condition=task is not None and task in self._stream_tasks)
        owner = HTTPPortalStream(
            self._security, self._client, value.facts, value.cookie, self._check
        )
        self._stream_owners[cast("asyncio.Task[object]", task)] = owner
        try:
            await owner.run_paper(
                scope, receive, send, last_event_id=value.headers.get("last-event-id")
            )
        finally:
            if owner.retired():
                self._stream_owners.pop(cast("asyncio.Task[object]", task))

    async def _stream(self, value: _Input, receive: Receive, send: Send) -> None:
        if value.path == PORTAL_STREAM_PATH:
            await self._portal_stream(value, receive, send)
            return
        with self._security.paired_stream(value.facts, value.cookie):
            if (
                value.headers.get("content-length", "0") != "0"
                or "transfer-encoding" in value.headers
            ):
                self._refuse(policy.RequestRefusal.MALFORMED)
            scope = _signin_scope(value.query) if value.path == _CLAUDE_VIEW else None
            symbols = () if scope is not None else stream_query(value.query)
            await _body(receive, 0)
        self._check()
        task = asyncio.current_task()
        _held(condition=task is not None and task in self._stream_tasks)
        owner = HTTPMarketStream(
            self._security,
            self._client,
            value.facts,
            value.cookie,
            self._check,
            details=scope is None,
        )
        self._stream_owners[cast("asyncio.Task[object]", task)] = owner
        try:
            if scope is None:
                await owner.run(symbols, receive, send)
            else:
                await owner.run_signin(*scope, receive, send)
        finally:
            if owner.retired():
                self._stream_owners.pop(cast("asyncio.Task[object]", task))

    async def close_stream(self) -> None:
        owners = tuple(self._stream_owners.items())
        results = await asyncio.gather(
            *(owner.close() for _, owner in owners), return_exceptions=True
        )
        for task, owner in owners:
            if owner.retired():
                self._stream_owners.pop(task, None)
                self._stream_tasks.discard(task)
        for result in results:
            if isinstance(result, BaseException):
                raise result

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
        elif value.facts.kind is policy.RequestKind.STREAM:
            with self._security.paired_stream(value.facts, value.cookie):
                pass
        elif value.path in _STATIC_ROUTES:
            with self._security.static(value.facts):
                _HTTP._static_metadata(self, value)
        elif value.path == PAIR_PATH:
            self._security._initial_metadata(value.facts, value.path, PAIR_PATH)  # noqa: SLF001 -- Concrete same-service resource and request owner.
        elif value.write_method is not None:
            with self._security.paired_write(value.facts, value.cookie, value.write_method):
                pass
        else:
            with self._security.paired_read(value.facts, value.cookie):
                pass
        if value.facts.kind is policy.RequestKind.STREAM:
            occupied = len(self._stream_tasks) >= MAX_STREAMS
        elif value.path in _STATIC_ROUTES:
            occupied = len(self._static_tasks) >= _MAX_STATIC_REQUESTS
        else:
            occupied = self._busy
        if occupied:
            self._refuse(AdmissionReason.OWNER_HELD)
        return value

    async def _execute(self, value: _Input, receive: Receive, send: Send) -> None:
        if value.facts.kind is policy.RequestKind.STREAM:
            await self._stream(value, receive, send)
        elif value.facts.kind is policy.RequestKind.STATIC:
            reply = await cast("Awaitable[_Reply]", _HTTP._static(self, value, receive))
            await cast("Awaitable[None]", _HTTP._static_send(self, value, reply, send))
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

    def _acquire(self, value: _Input) -> bool:
        if value.facts.kind is policy.RequestKind.STREAM:
            task = asyncio.current_task()
            _held(condition=task is not None)
            self._stream_tasks.add(cast("asyncio.Task[object]", task))
            return False
        if value.path in _STATIC_ROUTES:
            task = asyncio.current_task()
            _held(condition=task is not None)
            self._static_tasks.add(cast("asyncio.Task[object]", task))
            return False
        self._busy = True
        return True

    def _release(self, *, scalar: bool) -> None:
        if scalar:
            self._busy = False
        task = asyncio.current_task()
        if task is not None:
            self._static_tasks.discard(task)
            if task not in self._stream_owners:
                self._stream_tasks.discard(task)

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
            acquired = self._acquire(value)
            await self._execute(value, receive, actual_send)
        except AdmissionRefusedError as error:
            if started:
                raise
            await cast(
                "Awaitable[None]",
                _HTTP._request_refused(self, scope, send, error.event.status),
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
            await cast("Awaitable[None]", _HTTP._request_refused(self, scope, send, 503))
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
                _HTTP._request_failed(self, scope, send, primary, started=started),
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
    security: PortalSecurity = field(repr=False)
    pair: PortalPairingServer = field(repr=False)
    http: _HTTP = field(repr=False)


class _Runtime:
    def __init__(
        self, path: Path, request_policy: policy.PortalRequestPolicy = policy.DEFAULT_REQUEST_POLICY
    ) -> None:
        self._path = path
        self._request_policy = request_policy
        self._custody: DeviceCustody | None = None
        self._pair: PortalPairingServer | None = None
        self._client: PortalCoreClient | None = None
        self._http: _HTTP | None = None
        self._owned: _Owned | None = None
        self._operation: asyncio.Task[object] | None = None
        self._stream_operations: set[asyncio.Task[object]] = set()
        self._static_operations: set[asyncio.Task[object]] = set()
        self._observer: asyncio.Task[None] | None = None
        self._closing = False
        self._failure: BaseException | None = None
        self._cleanup: asyncio.Task[None] | None = None

    def _seal(self, security: PortalSecurity) -> None:
        _held(condition=self._owned is None)
        custody, pair, client, http = self._custody, self._pair, self._client, self._http
        if custody is None or pair is None or client is None or http is None:
            raise PortalHTTPHeldError
        self._owned = _Owned(security, pair, http)

    def _binding(self) -> _Owned:
        owned = self._owned
        if owned is None:
            raise PortalHTTPHeldError
        return owned

    def _prepare(self, scope: Scope) -> _Owned:
        if self._closing or self._failure is not None:
            raise PortalHTTPHeldError
        owned = self._binding()
        _HTTP._admit(owned.http, scope)  # noqa: SLF001 -- Concrete same-service resource and request owner.
        path = scope.get("path")
        if _stream_route(path, scope.get("query_string", b"")):
            occupied = len(self._stream_operations) >= MAX_STREAMS
        elif path in _STATIC_ROUTES:
            occupied = len(self._static_operations) >= _MAX_STATIC_REQUESTS
        else:
            occupied = self._operation is not None
        if occupied:
            owned.security._refuse(AdmissionReason.OWNER_HELD)  # noqa: SLF001 -- Concrete same-service resource and request owner.
            raise PortalHTTPHeldError
        return owned

    async def _health_refused(self, send: Send, status: int) -> None:
        await _safe_error(send, status, _HEALTH_HEADERS, b"")

    async def _refused(
        self, send: Send, error: PortalHTTPHeldError | CustodyHeldError | AdmissionRefusedError
    ) -> None:
        status = error.event.status if type(error) is AdmissionRefusedError else 503
        owned = self._owned
        if type(error) is not AdmissionRefusedError and owned is not None:
            try:
                owned.security._refuse(AdmissionReason.OWNER_HELD)  # noqa: SLF001 -- Concrete same-service resource and request owner.
            except AdmissionRefusedError:
                pass
            except PortalHTTPHeldError as event_error:
                self._failure = _retain(self._failure, event_error)
        await _safe_error(send, status, _SAFE_HEADERS, _SAFE_BODY)

    def _publish(self, scope: Scope, task: asyncio.Task[object]) -> None:
        if _stream_route(scope.get("path"), scope.get("query_string", b"")):
            self._stream_operations.add(task)
        elif scope.get("path") in _STATIC_ROUTES:
            self._static_operations.add(task)
        else:
            self._operation = task

    def _unpublish(self, task: asyncio.Task[object] | None) -> None:
        if task is not None and self._operation is task:
            self._operation = None
        if task is not None:
            self._stream_operations.discard(task)
            self._static_operations.discard(task)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        started = False
        task: asyncio.Task[object] | None = None

        async def actual_send(message: Message) -> None:
            nonlocal started
            started = True
            await send(message)

        try:
            owned = self._prepare(scope)
            task = asyncio.current_task()
            _held(condition=task is not None)
            self._publish(scope, cast("asyncio.Task[object]", task))
            await owned.http(scope, receive, actual_send)
            self._binding()
        except (PortalHTTPHeldError, CustodyHeldError, AdmissionRefusedError) as error:
            if started:
                raise
            if scope.get("path") == "/healthz" and (
                type(error) is not AdmissionRefusedError or error.event.status == _UNAVAILABLE
            ):
                await cast("Awaitable[None]", _Runtime._health_refused(self, send, 503))
            else:
                await cast("Awaitable[None]", _Runtime._refused(self, send, error))
        except BaseException as primary:
            if not started:
                try:
                    if scope.get("path") == "/healthz":
                        await cast("Awaitable[None]", _Runtime._health_refused(self, send, 503))
                    else:
                        await cast(
                            "Awaitable[None]",
                            _Runtime._refused(self, send, PortalHTTPHeldError()),
                        )
                except BaseException as secondary:
                    raise primary from secondary
            raise
        finally:
            self._unpublish(task)

    async def _observe(self) -> None:
        try:
            owned = self._binding()
            await owned.pair.wait()
            self._binding()
        except asyncio.CancelledError:
            raise
        except BaseException as error:
            self._failure = _retain(self._failure, error)
            http = self._http
            if http is not None:
                try:
                    _HTTP.begin_close(http)
                except PortalHTTPHeldError as secondary:
                    self._failure = _retain(self._failure, secondary)
            raise
        else:
            self._failure = _retain(self._failure, PortalHTTPHeldError())
        _HTTP.begin_close(owned.http)

    async def _retire_request(self) -> bool:
        operations = tuple(
            operation
            for operation in (self._operation, *self._stream_operations, *self._static_operations)
            if operation is not None
        )
        if asyncio.current_task() in operations:
            self._failure = _retain(self._failure, PortalHTTPHeldError())
            return False
        for operation in operations:
            operation.cancel()
        self._collect(await asyncio.gather(*operations, return_exceptions=True), own_cancel=True)
        return all(operation.done() for operation in operations)

    async def _finish(self) -> None:
        http = self._http
        if http is not None:
            self._collect(await asyncio.gather(_stop_http(http), return_exceptions=True))
        consumers_retired = await self._retire_request()
        if http is not None:
            results = await asyncio.gather(http.close_stream(), return_exceptions=True)
            consumers_retired = consumers_retired and not any(
                isinstance(result, BaseException) for result in results
            )
            self._collect(results)
        for owner in (self._client, self._pair):
            if owner is not None:
                results = await asyncio.gather(owner.close(), return_exceptions=True)
                consumers_retired = consumers_retired and not any(
                    isinstance(result, BaseException) for result in results
                )
                self._collect(results)
        observer = self._observer
        if observer is not None:
            observer.cancel()
            self._collect(await asyncio.gather(observer, return_exceptions=True), own_cancel=True)
        custody = self._custody
        if custody is not None and consumers_retired:
            results = await asyncio.gather(asyncio.to_thread(custody.close), return_exceptions=True)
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
        if asyncio.current_task() in (
            self._operation,
            *self._stream_operations,
            *self._static_operations,
        ):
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
            self._custody = open_portal_devices(SystemClock())
            security = PortalSecurity(self._custody, self._request_policy)
            self._pair = PortalPairingServer(self._custody)
            self._client = PortalCoreClient(self._path)
            self._http = _HTTP(security, self._client, catalogue=PortalLibrary())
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


def create_app(
    core_path: Path, request_policy: policy.PortalRequestPolicy = policy.DEFAULT_REQUEST_POLICY
) -> FastAPI:
    """Native production composition; caller path DATA is not verified provision.

    The official HTTPS launcher supplies the protected selected endpoint and
    validated Host/client policy. Native custody and peer checks remain here.
    """
    _held(
        condition=type(core_path) is type(Path("/"))
        and core_path.is_absolute()
        and core_path.name == "core.sock"
    )
    return _framework(_Runtime(core_path, request_policy))


async def _stop_http(http: _HTTP) -> None:
    _HTTP.begin_close(http)


_HEALTH_HEADERS: Final = (*_SAFE_HEADERS[:-1], (b"content-length", b"0"))
_UNAVAILABLE: Final = 503
