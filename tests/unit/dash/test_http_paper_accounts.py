"""Paired HTTP and original private client; scripted PAPER replies are protocol DATA.

Only empty scope-discovery metadata and typed unavailable replies are scripted.
No financial page, original producer, production UID, TLS or deployment is claimed.
"""

from __future__ import annotations

import asyncio
import sys
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING

import pytest

from tests.unit.dash import test_http_reads as reads
from tests.unit.dash.test_core_paper_accounts import (
    client_quiescent,
    paper_bridge,
    reached,
    scopes_reply,
    unavailable,
)
from trader_dash.paper_account_http import PAPER_ACCOUNT_READ_ROUTES
from trader_dash.security import AdmissionRefusedError
from trader_domain import portal_paper_wire as wire
from trader_domain.health_wire import FRAME_HEADER_BYTES
from trader_domain.portal_devices import token_digest

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from starlette.types import Message

    from tests.unit.dash.test_core_paper_accounts import PaperBridge

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="original Linux paired HTTP/Unix")
_SCOPES = "/api/v2/paper/accounts/scopes"
_PAGE = "/api/v2/paper/accounts/snapshot?venue_id=BINANCE&segment=USD_M&after_sequence=0&limit=1"


@asynccontextmanager
async def paper_http(
    tmp_path: Path,
    patch: pytest.MonkeyPatch,
) -> AsyncIterator[tuple[reads.HTTPData, PaperBridge]]:
    async with reads.http_data(tmp_path, patch) as value:
        await value.native.service.close()
        async with paper_bridge(
            tmp_path, patch, transport=(value.native.path, value.native.client)
        ) as bridge:
            yield value, bridge


def test_same_paired_get_forwards_native_v2_scope_envelope_without_wrapper(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert frozenset({_SCOPES, "/api/v2/paper/accounts/snapshot"}) == PAPER_ACCOUNT_READ_ROUTES

    async def run() -> None:
        async with paper_http(tmp_path, monkeypatch) as (value, bridge):
            cookie, _csrf = await value.pair()
            bridge.script = scopes_reply
            before = value.observation()
            reply = await reads.exchange(value.application, _SCOPES, cookie=cookie)
            assert reply.status == 200
            assert len(bridge.received) == 1
            request = bridge.received[0]
            assert isinstance(request.query, wire.PaperScopesQueryV2)
            assert request.v == 2
            assert request.book == "PAPER"
            assert request.verb == "account.snapshot"
            assert reply.body == scopes_reply(request)[FRAME_HEADER_BYTES:]
            assert b'"projection"' not in reply.body
            assert reply.headers[b"cache-control"] == b"no-store"
            assert reply.headers[b"x-frame-options"] == b"DENY"
            assert reply.headers[b"content-type"] == b"application/json"
            assert not any(key.startswith(b"access-control-") for key in reply.headers)
            assert b"set-cookie" not in reply.headers
            client_quiescent(value.native.client)
            assert value.observation() == before

    asyncio.run(run())


def test_explicit_page_scope_preserves_typed_503_instead_of_an_empty_financial_page(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        async with paper_http(tmp_path, monkeypatch) as (value, bridge):
            cookie, _csrf = await value.pair()
            before = value.observation()
            reply = await reads.exchange(value.application, _PAGE, cookie=cookie)
            assert reply.status == 503
            assert len(bridge.received) == 1
            request = bridge.received[0]
            assert isinstance(request.query, wire.PaperPageQueryV2)
            assert request.query.scope.book.value == "PAPER"
            assert request.query.scope.venue_id.value == "BINANCE"
            assert request.query.scope.segment.value == "USD_M"
            assert request.query.after_sequence == 0
            assert request.query.limit == 1
            assert request.query.expected_cut_sha256 is None
            assert (
                reply.body
                == wire.encode_paper_account_reply(unavailable(request))[FRAME_HEADER_BYTES:]
            )
            assert b"body_base64url" not in reply.body
            assert b"balances" not in reply.body
            assert reply.headers[b"cache-control"] == b"no-store"
            client_quiescent(value.native.client)
            assert value.observation() == before

    asyncio.run(run())


@pytest.mark.parametrize(
    ("attack", "expected"),
    [
        ("missing", 403),
        ("revoked", 403),
        ("duplicate_host", 400),
        ("cross_site", 403),
        ("head", 405),
        ("post", 405),
        ("body", 400),
        ("length", 400),
        ("transfer", 400),
        ("scope_query", 400),
        ("missing_page_scope", 400),
    ],
)
def test_paper_pair_metadata_zero_body_and_closed_selectors_refuse_before_core(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    attack: str,
    expected: int,
) -> None:
    async def run() -> None:
        async with paper_http(tmp_path, monkeypatch) as (value, bridge):
            cookie, _csrf = await value.pair()
            candidate: str | None = cookie
            if attack == "missing":
                candidate = None
            elif attack == "revoked":
                value.custody.revoke(token_digest(cookie.split("=", 1)[1]))
            headers = {
                "duplicate_host": ((b"host", b"foreign-DATA"),),
                "cross_site": ((b"sec-fetch-site", b"cross-site"),),
                "length": ((b"content-length", b"2"),),
                "transfer": ((b"transfer-encoding", b"chunked"),),
            }.get(attack, ())
            target = (
                _SCOPES + "?actor=HUMAN"
                if attack == "scope_query"
                else "/api/v2/paper/accounts/snapshot"
                if attack == "missing_page_scope"
                else _SCOPES
            )
            method = {"head": "HEAD", "post": "POST"}.get(attack, "GET")
            before = value.observation()
            reply = await reads.exchange(
                value.application,
                target,
                cookie=candidate,
                method=method,
                body=b"{}" if attack == "body" else b"",
                headers=headers,
            )
            assert reply.status == expected
            assert b"body_base64url" not in reply.body
            assert bridge.received == []
            client_quiescent(value.native.client)
            assert value.observation() == before

    asyncio.run(run())


@pytest.mark.parametrize("ending", ["held_revoke", "send_revoke"])
def test_paper_actual_pair_is_rechecked_after_io_and_before_body(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ending: str,
) -> None:
    async def run() -> None:
        async with paper_http(tmp_path, monkeypatch) as (value, bridge):
            cookie, _csrf = await value.pair()
            bridge.script = scopes_reply
            sent: list[Message] = []

            async def observe(message: Message) -> None:
                sent.append(message)
                if ending == "send_revoke" and message["type"] == "http.response.start":
                    value.custody.revoke(token_digest(cookie.split("=", 1)[1]))

            hooks = reads.ASGIHooks(send=observe)
            if ending == "send_revoke":
                with pytest.raises(AdmissionRefusedError):
                    await reads.exchange(value.application, _SCOPES, cookie=cookie, delivery=hooks)
                assert [message["type"] for message in sent] == ["http.response.start"]
                assert sent[0]["status"] == 200
                assert not any(message.get("body") for message in sent)
            else:
                bridge.hold = True
                pending = asyncio.create_task(
                    reads.exchange(value.application, _SCOPES, cookie=cookie, delivery=hooks)
                )
                try:
                    await reached(bridge.entered)
                    assert len(bridge.received) == 1
                    assert sent == []
                    value.custody.revoke(token_digest(cookie.split("=", 1)[1]))
                    bridge.release.set()
                    reply = await pending
                    assert reply.status == 403
                    assert b"body_base64url" not in reply.body
                finally:
                    primary = sys.exception()
                    bridge.release.set()
                    pending.cancel()
                    try:
                        await pending
                    except asyncio.CancelledError:
                        pass
                    except BaseException as secondary:
                        if primary is not None and primary is not secondary:
                            raise primary from secondary
                        raise
            assert len(bridge.received) == 1
            client_quiescent(value.native.client)

    asyncio.run(run())
