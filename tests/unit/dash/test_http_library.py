"""Paired private metadata GETs over original custody/Core/ASGI lifetimes.

The native fixture remains real, but the catalogue never asks Core or Store.
Ordinary-UID mechanics do not qualify native deployment or browser behavior.
"""

from __future__ import annotations

import asyncio
import json
import sys
from typing import TYPE_CHECKING
from urllib.parse import urlencode

import pytest

from tests.unit.dash import test_http_reads as reads
from tests.unit.dash import test_portal_library as library_data
from trader_dash import app
from trader_dash.portal_library import PortalLibrary
from trader_dash.portal_library_http import library_cursor_token
from trader_dash.security import AdmissionRefusedError
from trader_domain.health_wire import MAX_FRAME_BYTES
from trader_domain.portal_devices import token_digest
from trader_domain.portal_library import (
    LibraryCard,
    LibraryFilters,
    LibraryPage,
    LibraryQuery,
    LibraryResource,
)

if TYPE_CHECKING:
    from pathlib import Path

    from starlette.types import Message

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="actual Linux paired HTTP")
_CARDS = "/api/v2/library/cards"
_METHODS = "/api/v2/library/methods"


@pytest.fixture
def installed_library(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    return library_data.install_library(tmp_path, monkeypatch)


@pytest.mark.parametrize("resource", ["cards", "methods"])
def test_paired_query_returns_exact_original_metadata_without_read_side_effects(
    installed_library: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    resource: LibraryResource,
) -> None:
    assert installed_library.is_file()

    async def run() -> None:
        async with reads.http_data(tmp_path, monkeypatch) as value:
            cookie, _csrf = await value.pair()
            catalogue = PortalLibrary()
            application = app._framework(
                app._HTTP(value.security, value.native.client, catalogue=catalogue)
            )
            before = value.observation()
            expected = catalogue.query(LibraryQuery(resource=resource, limit=1))
            reply = await reads.exchange(
                application, f"/api/v2/library/{resource}?limit=1", cookie=cookie
            )
            assert reply.status == 200
            assert len(reply.body) <= 262_144
            assert LibraryPage.model_validate_json(reply.body, strict=True) == expected
            assert reply.headers[b"cache-control"] == b"no-store"
            assert reply.headers[b"x-frame-options"] == b"DENY"
            assert b"set-cookie" not in reply.headers
            assert not any(name.startswith(b"access-control-") for name in reply.headers)
            for private_path in ("/private/library.json", "/portal/library.json"):
                private = await reads.exchange(application, private_path, cookie=cookie)
                assert private.status == 404
                assert b'"cards"' not in private.body
            assert before == value.observation()

    asyncio.run(run())


def test_cursor_scope_version_resource_and_limit_reduction_use_original_catalogue(
    installed_library: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert installed_library.is_file()

    async def run() -> None:
        async with reads.http_data(tmp_path, monkeypatch) as value:
            cookie, _csrf = await value.pair()
            catalogue = PortalLibrary()
            application = app._framework(
                app._HTTP(value.security, value.native.client, catalogue=catalogue)
            )
            original = catalogue.query(LibraryQuery(resource="cards", limit=1)).rows[0]
            assert isinstance(original, LibraryCard)
            first = catalogue.query(
                LibraryQuery(
                    resource="cards", filters=LibraryFilters(batch=original.batch), limit=2
                )
            )
            cursor = first.next_cursor
            assert cursor is not None
            token = library_cursor_token(cursor)
            assert token is not None
            before = value.observation()
            reply = await reads.exchange(
                application, _CARDS + "?" + urlencode({"cursor": token, "limit": 1}), cookie=cookie
            )
            assert reply.status == 200
            page = LibraryPage.model_validate_json(reply.body, strict=True)
            assert page == catalogue.query(
                LibraryQuery(resource="cards", filters=cursor.filters, cursor=cursor, limit=1)
            )
            assert len(page.rows) == 1
            assert page.rows[0] not in first.rows
            for target in (
                _METHODS + "?" + urlencode({"cursor": token}),
                _CARDS + "?" + urlencode({"cursor": token, "q": "changed scope DATA"}),
                _CARDS + "?version=" + ("0" * 64),
            ):
                refused = await reads.exchange(application, target, cookie=cookie)
                assert refused.status == 409
                assert json.loads(refused.body) == {
                    "projection": "private-library/v1",
                    "code": "CURSOR_CHANGED",
                }
            assert value.observation() == before

    asyncio.run(run())


@pytest.mark.parametrize(
    "query",
    [
        "limit=0",
        "limit=129",
        "limit=01",
        "limit=1&limit=2",
        "resource=methods",
        "after_id=anything",
        "cursor=abc=",
        "cursor=!!",
        "q=%GG",
        "q=%FF",
        "unknown=x",
    ],
)
def test_closed_http_selectors_refuse_without_native_read_or_mutation(
    installed_library: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, query: str
) -> None:
    assert installed_library.is_file()

    async def run() -> None:
        async with reads.http_data(tmp_path, monkeypatch) as value:
            cookie, _csrf = await value.pair()
            application = app._framework(
                app._HTTP(value.security, value.native.client, catalogue=PortalLibrary())
            )
            before = value.observation()
            reply = await reads.exchange(application, _CARDS + "?" + query, cookie=cookie)
            assert reply.status == 400
            assert value.observation() == before

    asyncio.run(run())


def test_missing_catalogue_is_unavailable_and_full_wrapper_overflow_returns_no_rows(
    installed_library: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert installed_library.is_file()

    async def run() -> None:
        async with reads.http_data(tmp_path, monkeypatch) as value:
            cookie, _csrf = await value.pair()
            before = value.observation()
            unavailable = await reads.exchange(
                value.application, _CARDS + "?limit=1", cookie=cookie
            )
            assert unavailable.status == 503
            assert json.loads(unavailable.body) == {
                "projection": "private-library/v1",
                "code": "UNAVAILABLE",
            }
            application = app._framework(
                app._HTTP(value.security, value.native.client, catalogue=PortalLibrary())
            )
            # A real empty search still retains its complete original filter in
            # the wrapper. No fabricated row or fake over-budget catalogue.
            reply = await reads.exchange(
                application, _CARDS + "?q=" + "z" * MAX_FRAME_BYTES, cookie=cookie
            )
            assert reply.status == 413
            assert json.loads(reply.body) == {"projection": "private-library/v1", "code": "LIMIT"}
            assert value.observation() == before

    asyncio.run(run())


@pytest.mark.parametrize(
    "failure", ["missing-cookie", "HEAD", "POST", "body", "revoked", "retired"]
)
def test_private_catalogue_retains_original_method_body_cookie_and_lifetime_checks(
    installed_library: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    assert installed_library.is_file()

    async def run() -> None:
        async with reads.http_data(tmp_path, monkeypatch) as value:
            cookie, _csrf = await value.pair()
            owner = app._HTTP(value.security, value.native.client, catalogue=PortalLibrary())
            application = app._framework(owner)
            if failure == "revoked":
                value.custody.revoke(token_digest(cookie.split("=", 1)[1]))
            elif failure == "retired":
                owner.begin_close()
            before = value.observation()
            reply = await reads.exchange(
                application,
                _CARDS + "?limit=1",
                method=failure if failure in {"HEAD", "POST"} else "GET",
                cookie=None if failure == "missing-cookie" else cookie,
                body=b"x" if failure == "body" else b"",
            )
            assert reply.status == (
                405
                if failure in {"HEAD", "POST"}
                else 400
                if failure == "body"
                else 503
                if failure == "retired"
                else 403
            )
            assert b'"rows"' not in reply.body
            assert value.observation() == before

    asyncio.run(run())


def test_original_revocation_after_status_prevents_private_library_body(
    installed_library: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert installed_library.is_file()

    async def run() -> None:
        async with reads.http_data(tmp_path, monkeypatch) as value:
            cookie, _csrf = await value.pair()
            application = app._framework(
                app._HTTP(value.security, value.native.client, catalogue=PortalLibrary())
            )
            sent: list[Message] = []

            async def revoke(message: Message) -> None:
                sent.append(message)
                if message["type"] == "http.response.start":
                    value.custody.revoke(token_digest(cookie.split("=", 1)[1]))

            with pytest.raises(AdmissionRefusedError):
                await reads.exchange(
                    application, _CARDS + "?limit=1", cookie=cookie, delivery=revoke
                )
            assert tuple(message["type"] for message in sent) == ("http.response.start",)
            assert value.native.client._cleanup is None
            assert not value.native.client._busy

    asyncio.run(run())
