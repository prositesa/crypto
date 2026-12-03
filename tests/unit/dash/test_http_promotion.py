"""Real paired HTTP and original client transport; promotion replies are TEST DATA.

The existing CoreServer has no native promotion catalogue bound. The scripted bridge
supplies only correlated unavailable protocol DATA. It claims no native producer,
production role admission, factory adoption or promotion acceptance.
"""

from __future__ import annotations

import asyncio
import os
import sys
from contextlib import asynccontextmanager
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from tests.unit.dash import test_http_reads as reads
from tests.unit.dash.test_core_promotion import client_quiescent, promotion_bridge, reached
from trader_dash.portal_promotion_http import MAX_PROMOTION_QUERY_BYTES, PROMOTION_READ_PATH
from trader_dash.security import AdmissionRefusedError
from trader_domain import admin_wire
from trader_domain.admin_wire import PortalRefusalCode
from trader_domain.health_wire import FRAME_HEADER_BYTES
from trader_domain.portal_devices import token_digest
from trader_domain.portal_promotion_wire import (
    PromotionQueryV2,
    PromotionReadRefusedV2,
    encode_promotion_reply,
)

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from starlette.types import Message

    from tests.unit.dash.test_core_promotion import PromotionBridge
    from trader_domain.portal_promotion_wire import PromotionReadRequestV2, PromotionReadResponseV2

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="original Linux HTTP/Core IPC")


@asynccontextmanager
async def promotion_http(
    tmp_path: Path, patch: pytest.MonkeyPatch
) -> AsyncIterator[tuple[reads.HTTPData, PromotionBridge]]:
    async with reads.http_data(tmp_path, patch) as value:
        await value.native.service.close()
        async with promotion_bridge(
            tmp_path,
            patch,
            transport=(value.native.path, value.native.client),
        ) as bridge:
            yield value, bridge


def test_original_core_without_native_source_has_bound_typed_unavailable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        async with reads.http_data(tmp_path, monkeypatch) as value:
            original = value.native.client.read_promotion
            observed: list[PromotionReadRequestV2] = []

            async def capture(request: PromotionReadRequestV2) -> PromotionReadResponseV2:
                observed.append(request)
                return await original(request)

            monkeypatch.setattr(value.native.client, "read_promotion", capture)
            cookie, _csrf = await value.pair()
            before = value.observation()
            uid = os.geteuid()
            spec = admin_wire.PORTAL_VERB_SPECS[admin_wire.PortalVerb.PROMOTION_CATALOGUE]
            assert spec.peers == frozenset({0, 1002})
            assert spec.kind == "read"
            assert spec.confirmation is admin_wire.PortalConfirmation.NONE
            assert uid not in spec.peers
            denied = await reads.exchange(
                value.application, PROMOTION_READ_PATH + "?limit=1", cookie=cookie
            )
            assert denied.status == 403
            peer_refusal = PromotionReadRefusedV2.model_validate_json(denied.body, strict=True)
            assert len(observed) == 1
            assert observed[0].query == PromotionQueryV2(limit=1, cursor=None)
            assert peer_refusal.request_id == observed[0].request_id
            assert peer_refusal.request_verb == observed[0].verb
            assert peer_refusal.code is PortalRefusalCode.PEER_REFUSED
            assert peer_refusal.detail == "PEER_REFUSED"
            assert b'"page_base64url"' not in denied.body
            client_quiescent(value.native.client)
            assert value.observation() == before
            with monkeypatch.context() as roles:
                roles.setattr(admin_wire, "PORTAL_PEERS", admin_wire.PORTAL_PEERS | {uid})
                # Ordinary UID role alias is TEST DATA; the kernel peer and socket stay real.
                roles.setattr(
                    admin_wire,
                    "PORTAL_VERB_SPECS",
                    {
                        **admin_wire.PORTAL_VERB_SPECS,
                        admin_wire.PortalVerb.PROMOTION_CATALOGUE: replace(
                            spec, peers=spec.peers | {uid}
                        ),
                    },
                )
                reply = await reads.exchange(
                    value.application, PROMOTION_READ_PATH + "?limit=1", cookie=cookie
                )
            assert reply.status == 503
            decoded = PromotionReadRefusedV2.model_validate_json(reply.body, strict=True)
            assert len(observed) == 2
            assert observed[1].query == PromotionQueryV2(limit=1, cursor=None)
            assert decoded.request_id == observed[1].request_id
            assert decoded.request_verb == observed[1].verb
            assert decoded.code is PortalRefusalCode.UNAVAILABLE
            assert decoded.detail == "SOURCE_UNAVAILABLE"
            assert b'"page_base64url"' not in reply.body
            assert reply.headers[b"cache-control"] == b"no-store"
            client_quiescent(value.native.client)
            assert value.observation() == before

    asyncio.run(run())


def test_paired_read_retains_typed_unavailable_and_ignores_foreign_origin(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        async with promotion_http(tmp_path, monkeypatch) as (value, bridge):
            cookie, _csrf = await value.pair()
            before = value.observation()
            reply = await reads.exchange(
                value.application,
                PROMOTION_READ_PATH + "?limit=1",
                cookie=cookie,
                headers=(
                    (b"origin", b"https://foreign.invalid"),
                    (b"sec-fetch-site", b"same-origin"),
                ),
            )
            assert len(bridge.received) == 1
            request = bridge.received[0]
            assert request.verb == "promotion.catalogue"
            assert request.query == PromotionQueryV2(limit=1, cursor=None)
            expected = PromotionReadRefusedV2(
                v=2,
                request_id=request.request_id,
                verb="refused",
                request_verb="promotion.catalogue",
                code=PortalRefusalCode.UNAVAILABLE,
                detail="SOURCE_UNAVAILABLE",
            )
            assert reply.status == 503
            assert reply.body == encode_promotion_reply(expected)[FRAME_HEADER_BYTES:]
            assert reply.headers[b"cache-control"] == b"no-store"
            client_quiescent(value.native.client)
            assert value.observation() == before

    asyncio.run(run())


@pytest.mark.parametrize(
    ("attack", "expected"),
    [
        ("missing", 403),
        ("revoked", 403),
        ("malformed_cookie", 403),
        ("duplicate_cookie", 403),
        ("duplicate_host", 400),
        ("cross_site", 403),
        ("head", 405),
        ("post", 405),
        ("body", 400),
        ("length", 400),
        ("transfer", 400),
        ("limit", 400),
        ("duplicate_query", 400),
        ("unowned_query", 400),
        ("bad_escape", 400),
        ("oversize_query", 400),
    ],
)
def test_pair_metadata_body_and_closed_query_refuse_before_core(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    attack: str,
    expected: int,
) -> None:
    async def run() -> None:
        async with promotion_http(tmp_path, monkeypatch) as (value, bridge):
            cookie, _csrf = await value.pair()
            candidate: str | None = cookie
            if attack == "missing":
                candidate = None
            elif attack == "revoked":
                value.custody.revoke(token_digest(cookie.split("=", 1)[1]))
            elif attack == "malformed_cookie":
                candidate = "__Host-trader_dev=bad-DATA"
            elif attack == "duplicate_cookie":
                candidate = cookie + "; " + cookie

            # exchange supplies its own Host; this case checks a real duplicate.
            headers = {
                "duplicate_host": ((b"host", b"foreign-DATA"),),
                "cross_site": ((b"sec-fetch-site", b"cross-site"),),
                "length": ((b"content-length", b"2"),),
                "transfer": ((b"transfer-encoding", b"chunked"),),
            }.get(attack, ())
            suffix = {
                "limit": "?limit=65",
                "duplicate_query": "?limit=1&limit=2",
                "unowned_query": "?actor=HUMAN",
                "bad_escape": "?cursor=%GG",
                "oversize_query": "?" + "x" * (MAX_PROMOTION_QUERY_BYTES + 1),
            }.get(attack, "")
            method = {"head": "HEAD", "post": "POST"}.get(attack, "GET")
            before = value.observation()
            reply = await reads.exchange(
                value.application,
                PROMOTION_READ_PATH + suffix,
                cookie=candidate,
                method=method,
                body=b"{}" if attack == "body" else b"",
                headers=headers,
            )
            assert reply.status == expected
            assert b"page_base64url" not in reply.body
            assert b"promotion.catalogue" not in reply.body
            assert bridge.received == []
            client_quiescent(value.native.client)
            assert value.observation() == before

    asyncio.run(run())


@pytest.mark.parametrize("ending", ["held_revoke", "send_revoke"])
def test_current_pair_rechecked_after_read_and_at_response_start(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, ending: str
) -> None:
    async def run() -> None:
        async with promotion_http(tmp_path, monkeypatch) as (value, bridge):
            cookie, _csrf = await value.pair()
            sent: list[Message] = []

            async def observe(message: Message) -> None:
                sent.append(message)
                if ending == "send_revoke" and message["type"] == "http.response.start":
                    value.custody.revoke(token_digest(cookie.split("=", 1)[1]))

            hooks = reads.ASGIHooks(send=observe)
            if ending == "send_revoke":
                with pytest.raises(AdmissionRefusedError):
                    await reads.exchange(
                        value.application,
                        PROMOTION_READ_PATH,
                        cookie=cookie,
                        delivery=hooks,
                    )
                assert [message["type"] for message in sent] == ["http.response.start"]
                assert sent[0]["status"] == 503
            else:
                bridge.hold = True
                pending = asyncio.create_task(
                    reads.exchange(
                        value.application,
                        PROMOTION_READ_PATH,
                        cookie=cookie,
                        delivery=hooks,
                    )
                )
                try:
                    await reached(bridge.entered)
                    assert len(bridge.received) == 1
                    assert sent == []
                    value.custody.revoke(token_digest(cookie.split("=", 1)[1]))
                    bridge.release.set()
                    reply = await pending
                    assert reply.status == 403
                    assert b"promotion.catalogue" not in reply.body
                    assert b"page_base64url" not in reply.body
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
            assert not any(message.get("body") for message in sent) or ending == "held_revoke"
            client_quiescent(value.native.client)

    asyncio.run(run())
