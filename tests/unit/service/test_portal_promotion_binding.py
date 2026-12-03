"""Original Core lifetime/Unix/paired catalogue refusal until a native source exists.

These controls use the real Store, bootstrap, factory, Core and paired HTTP
owners. Ordinary UID role aliases are test DATA, never installed UID1002 proof.
No substitute catalogue, registration or current approval is manufactured.
A positive original catalogue requires its native prerequisites/allocation.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.dash import test_http_reads as reads
from tests.unit.service.test_admin_account_binding import (
    native_account_factory as native_account_factory,  # noqa: PLC0414 -- Original Store/bootstrap fixture.
)
from tests.unit.service.test_server import FakePublicHub, health
from tests.unit.store.test_portal_recovery import _census
from trader.admin.api import portal_promotion as promotion_api
from trader.sys.service import admin_composition as composition
from trader.sys.service import server
from trader_domain import admin_wire
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import NS_PER_MS
from trader_domain.health_wire import FRAME_HEADER_BYTES, WireError
from trader_domain.portal_devices import token_digest
from trader_domain.portal_promotion_wire import (
    PromotionQueryV2,
    PromotionReadRefusedV2,
    PromotionReadRequestV2,
    encode_promotion_request,
)

if TYPE_CHECKING:
    from pathlib import Path

    from trader.store.runtime import ExecutionStoreRuntime
    from trader.store.writer_thread import WriterThread
    from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap
    from trader_domain.promotion_catalogue_port import PromotionCatalogueReadPort

pytestmark = pytest.mark.skipif(
    sys.platform != "linux", reason="actual original native Store owners"
)
_PATH = "/api/v2/promotion/catalogue"
type NativeFactory = tuple[
    ExecutionStoreRuntime, ProductionExecutionBootstrap, composition.AdminServerFactory
]


def request(identity: str = "promotion-binding") -> PromotionReadRequestV2:
    return PromotionReadRequestV2(
        v=2,
        request_id=identity,
        verb="promotion.catalogue",
        query=PromotionQueryV2(limit=1, cursor=None),
    )


def test_actual_factory_and_paired_get_keep_absent_native_source_unavailable(  # noqa: PLR0915 -- One same-owner native/paired/read/revoke/retirement lifetime.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, native_account_factory: NativeFactory
) -> None:
    store, bootstrap, factory = native_account_factory
    owner = store.core_writer

    async def scenario() -> None:  # noqa: PLR0915 -- Keep the actual owners held throughout transport and retirement.
        async with reads.http_data(tmp_path, monkeypatch) as value:
            await value.native.service.close()
            uid = os.geteuid()
            original = admin_wire.PORTAL_VERB_SPECS[admin_wire.PortalVerb.PROMOTION_CATALOGUE]
            assert original.peers == frozenset({0, 1002})
            assert original.kind == "read"
            assert original.confirmation is admin_wire.PortalConfirmation.NONE
            with monkeypatch.context() as roles:
                # Only the ordinary kernel UID is DATA; no native identity is replaced.
                roles.setattr(admin_wire, "PORTAL_PEERS", admin_wire.PORTAL_PEERS | {uid})
                specs = {
                    **admin_wire.PORTAL_VERB_SPECS,
                    admin_wire.PortalVerb.PROMOTION_CATALOGUE: replace(
                        original, peers=original.peers | {uid}
                    ),
                }
                roles.setattr(admin_wire, "PORTAL_VERB_SPECS", specs)
                roles.setattr(promotion_api, "PORTAL_VERB_SPECS", specs)
                halted = asyncio.Event()
                factory.bind_lifetime(halted)
                endpoint = factory(
                    FakePublicHub(),
                    health,
                    path=value.native.path,
                    socket_gid=os.getgid(),
                    allowed_uids=server.CORE_PEER_UIDS,
                )
                endpoint.bind_brain_admin(value.native.admin)
                lifetime = factory._lifetime
                assert type(lifetime) is composition._AdminLifetime
                try:
                    await asyncio.shield(lifetime._startup)
                    dispatcher = lifetime._promotion
                    assert type(dispatcher) is promotion_api.PortalPromotionDispatcher
                    assert dispatcher._api._port is None
                    assert dispatcher._api.clock is dispatcher._clock is store.clock
                    assert dispatcher._wait_ns == FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
                    assert dispatcher._api._integrity == lifetime.integrity_failed
                    assert lifetime._writer is owner
                    assert endpoint._portal_promotion is lifetime
                    assert lifetime._current()
                    await endpoint.start()
                    before_pair = _census(owner), value.observation()
                    missing = await reads.exchange(value.application, _PATH)
                    assert missing.status == 403
                    assert (_census(owner), value.observation()) == before_pair
                    cookie, _csrf = await value.pair()
                    before = _census(owner), value.observation()
                    native = await value.native.client.read_promotion(request())
                    assert isinstance(native, PromotionReadRefusedV2)
                    assert native.detail == "SOURCE_UNAVAILABLE"
                    reply = await reads.exchange(
                        value.application, _PATH + "?limit=1", cookie=cookie
                    )
                    assert reply.status == 503
                    assert reply.headers[b"cache-control"] == b"no-store"
                    body = json.loads(reply.body)
                    assert body["v"] == 2
                    assert body["verb"] == "refused"
                    assert body["request_verb"] == "promotion.catalogue"
                    assert body["code"] == "UNAVAILABLE"
                    assert body["detail"] == "SOURCE_UNAVAILABLE"
                    assert "page_base64url" not in body
                    assert (_census(owner), value.observation()) == before
                    refused = await lifetime.handle_promotion_v2(1003, request("other-peer"))
                    assert isinstance(refused, PromotionReadRefusedV2)
                    assert refused.detail == "PEER_REFUSED"
                    assert (_census(owner), value.observation()) == before
                    value.custody.revoke(token_digest(cookie.split("=", 1)[1]))
                    after_revocation = _census(owner), value.observation()
                    assert after_revocation[0] == before[0]
                    revoked = await reads.exchange(value.application, _PATH, cookie=cookie)
                    assert revoked.status == 403
                    assert (_census(owner), value.observation()) == after_revocation
                finally:
                    await endpoint.close()
                    await factory.reap()
                    await bootstrap.reap()
                assert not owner.closed
                assert lifetime._promotion is not None
                assert lifetime._promotion._closed
                after_retirement = _census(owner), value.observation()
                assert after_retirement[0] == before[0]
                retired = await lifetime.handle_promotion_v2(uid, request("retired"))
                assert isinstance(retired, PromotionReadRefusedV2)
                assert retired.detail == "SOURCE_UNAVAILABLE"
                assert (_census(owner), value.observation()) == after_retirement

    asyncio.run(scenario())


def test_original_factory_supplies_exact_captured_writer_before_any_catalogue_can_publish(
    tmp_path: Path, native_account_factory: NativeFactory
) -> None:
    store, bootstrap, _unused = native_account_factory
    owner = store.core_writer
    called: list[WriterThread] = []
    original = LookupError("synthetic original catalogue construction failure")

    def construction(writer: WriterThread) -> PromotionCatalogueReadPort:
        assert writer is owner is store.core_writer
        assert writer.clock is store.clock
        called.append(writer)
        raise original

    async def scenario() -> None:
        factory = composition.AdminServerFactory(
            store,
            settings=bootstrap._settings,
            bootstrap=bootstrap,
            promotion_catalogue_factory=construction,
        )
        halted = asyncio.Event()
        factory.bind_lifetime(halted)
        endpoint = factory(
            FakePublicHub(),
            health,
            path=tmp_path / "promotion-construction.sock",
            socket_gid=os.getgid(),
            allowed_uids=server.CORE_PEER_UIDS,
        )
        lifetime = factory._lifetime
        assert type(lifetime) is composition._AdminLifetime
        try:
            with pytest.raises(LookupError) as failed:
                await asyncio.shield(lifetime._startup)
            assert failed.value is original
            assert called == [owner]
            assert lifetime._api is None
            assert halted.is_set()
            unavailable = await lifetime.handle_promotion_v2(0, request())
            assert isinstance(unavailable, PromotionReadRefusedV2)
            assert unavailable.detail == "SOURCE_UNAVAILABLE"
        finally:
            await endpoint.close()
            with pytest.raises(BaseExceptionGroup) as retired:
                await factory.reap()
            assert retired.value.subgroup(LookupError) is not None
            await bootstrap.reap()
        assert not owner.closed

    asyncio.run(scenario())


def test_catalogue_discriminator_is_closed_without_claiming_other_promotion_families() -> None:
    encoded = encode_promotion_request(request())
    assert server._promotion_request(encoded) == request()
    body = request().model_dump(mode="python")
    for update in ({"v": 1}, {"v": True}, {"query": {"limit": True, "cursor": None}}):
        raw = canonical_bytes(body | update)
        frame = len(raw).to_bytes(FRAME_HEADER_BYTES, "big") + raw
        with pytest.raises(WireError):
            server._promotion_request(frame)
    other = canonical_bytes({"v": 3, "verb": "promotion.approve"})
    assert server._promotion_request(len(other).to_bytes(FRAME_HEADER_BYTES, "big") + other) is None
