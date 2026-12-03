"""Real native catalogue registration, factory, Unix read and paired HTTP DATA.

Original RuleVersion/set publication and strategy registration are fixture DATA
through their Core FULL repositories. Metadata reads use the real Core default
factory and its same-owner repositories. Registration's explicit allocation is
TEST DATA; no current stage, HUMAN approval, PAPER effect or installed UID is proven.
Kernel peer checks and paired admission remain the original implementations.
"""

from __future__ import annotations

import asyncio
import os
import sys
from dataclasses import replace
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.dash import test_http_reads as reads
from tests.unit.learn import test_adapt as data
from tests.unit.learn.runtime.test_adapt_runtime import genesis
from tests.unit.learn.runtime.test_rule_version_custody import _publish
from tests.unit.service.test_admin_account_binding import (
    native_account_factory as native_account_factory,  # noqa: PLC0414 -- Original Store/bootstrap fixture.
)
from tests.unit.service.test_server import FakePublicHub, health
from tests.unit.store.test_portal_recovery import _census
from trader.admin.api import portal_promotion as promotion_api
from trader.learn.promote.catalogue_port import OriginalPromotionCatalogue
from trader.store.repos.promotion import PromotionRepository
from trader.store.repos.strategy import StrategyRepository
from trader.sys.service import admin_composition as composition
from trader.sys.service import server
from trader.sys.service.promotion_reads import original_promotion_catalogue
from trader_domain import admin_wire
from trader_domain.candles import Timeframe
from trader_domain.canonical_json import canonical_bytes, canonical_sha256
from trader_domain.clock import NS_PER_MS
from trader_domain.exchange_models import PositionDirection
from trader_domain.health_wire import MAX_FRAME_BYTES
from trader_domain.learn_adapt import ParamValue
from trader_domain.portal_devices import token_digest
from trader_domain.portal_promotion_wire import (
    PromotionQueryV2,
    PromotionReadRefusedV2,
    PromotionReadReplyV2,
    PromotionReadRequestV2,
    promotion_next_cursor,
    promotion_page_bytes,
    promotion_source_byte_budget,
)
from trader_domain.strategy_definition import CodeRuleDefinition, CodeSourcePin

if TYPE_CHECKING:
    from pathlib import Path

    from trader.store.runtime import ExecutionStoreRuntime
    from trader.store.writer_thread import WriterThread
    from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap
    from trader_domain.learn_adapt import RuleVersion

pytestmark = pytest.mark.skipif(
    sys.platform != "linux", reason="actual original native Store/Core/Unix owners"
)
_PATH = "/api/v2/promotion/catalogue"
type NativeFactory = tuple[
    ExecutionStoreRuntime, ProductionExecutionBootstrap, composition.AdminServerFactory
]


def _definition(rule: RuleVersion) -> CodeRuleDefinition:
    return CodeRuleDefinition(
        strategy_id="fixture_rule",
        major=1,
        minor=0,
        rule_version_id=rule.rule_version_id,
        change_class=rule.change_class,
        kind="CODE_RULE",
        llm_agent=None,
        source_pins=(CodeSourcePin(path="fixtures/code_rule.py", sha256="a" * 64),),
        lineage_id=rule.lineage_id,
        side=PositionDirection.LONG,
        timeframe=Timeframe.M1,
        param_specs=(),
        param_values=rule.params,
        n_choices=(1,),
        operation_refs=("operation:fixture:0",),
        objective_ref=rule.objective_ref,
        setup_ref=rule.setup_ref,
        universe_ref=rule.universe_ref,
        hypothesis_ref=rule.hypothesis_ref,
        risk_plan_ref=rule.risk_plan_ref,
        invalidation_ref=rule.invalidation_ref,
    )


def _deadline(owner: WriterThread) -> int:
    return owner.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS


def test_original_native_factory_registration_reaches_unix_and_paired_http(  # noqa: PLR0915 -- One original publication/factory/read/revoke/retirement lifetime.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, native_account_factory: NativeFactory
) -> None:
    store, bootstrap, template = native_account_factory
    owner = store.core_writer
    rule = data.changed(
        data.version(),
        params=(ParamValue(name="n", value=Decimal(1)),),
        spec_hash=canonical_sha256(()),
    )
    manifest = genesis()
    _publish(owner, manifest, (rule,))

    async def scenario() -> None:  # noqa: PLR0915 -- Hold actual concrete owners through transport and retirement.
        definition = _definition(rule)
        receipt = await StrategyRepository(owner, max_definition_bytes=MAX_FRAME_BYTES).register(
            definition,
            adapt_set_id=manifest.adapt_set_id,
            parent_strategy_version_id=None,
            deadline_ns=_deadline(owner),
        )
        registration = receipt.registration
        assert receipt.definition_bytes == definition.content_bytes()
        assert registration.rule_source.rule_version_id == rule.rule_version_id
        assert registration.rule_source.manifest_sha256 == manifest.digest()
        factory = composition.AdminServerFactory(
            store,
            settings=template._settings,
            bootstrap=bootstrap,
        )
        assert factory._promotion_catalogue_factory is original_promotion_catalogue
        async with reads.http_data(tmp_path, monkeypatch) as value:
            await value.native.service.close()
            uid = os.geteuid()
            original = admin_wire.PORTAL_VERB_SPECS[admin_wire.PortalVerb.PROMOTION_CATALOGUE]
            assert original.peers == frozenset({0, 1002})
            assert original.kind == "read"
            assert original.confirmation is admin_wire.PortalConfirmation.NONE
            with monkeypatch.context() as roles:
                # The ordinary kernel UID role is TEST DATA; no peer is substituted.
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
                    source = dispatcher._api._port
                    assert type(source) is OriginalPromotionCatalogue
                    assert lifetime._promotion_factory is original_promotion_catalogue
                    assert type(source.repository) is PromotionRepository
                    assert source.repository.owner is owner is store.core_writer
                    registrar = source.repository.strategies
                    assert type(registrar) is StrategyRepository
                    assert registrar.owner is owner
                    assert registrar.clock is source.repository.clock
                    assert registrar.max_definition_bytes == MAX_FRAME_BYTES
                    assert source.repository.clock is dispatcher._api.clock is store.clock
                    assert dispatcher._wait_ns == FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
                    assert lifetime._writer is owner
                    assert endpoint._portal_promotion is lifetime
                    assert lifetime._current()
                    await endpoint.start()
                    missing = await reads.exchange(value.application, _PATH)
                    assert missing.status == 403
                    cookie, _csrf = await value.pair()
                    before = _census(owner), value.observation()
                    cut = before[0][0]
                    query = PromotionQueryV2(limit=1, cursor=None)
                    request = PromotionReadRequestV2(
                        v=2,
                        request_id="promotion-native-positive",
                        verb="promotion.catalogue",
                        query=query,
                    )
                    allocation = promotion_source_byte_budget(request)
                    page = await source.repository.catalogue(
                        cut=cut,
                        after=None,
                        limit=1,
                        max_bytes=allocation,
                        deadline_ns=_deadline(owner),
                    )
                    assert page.cut == cut
                    assert page.cut.database_name == "core.db"
                    assert page.cut.sequence >= registration.audit_sequence > 0
                    assert len(page.cut.row_hash) == 64
                    (item,) = page.items
                    assert item.registration == registration
                    assert item.registration.strategy_version_id == (
                        "fixture_rule@v1.0#" + definition.content_sha256()[:8]
                    )
                    # LAB is registration origin metadata; there is no current state.
                    assert item.registration.origin_stage == "LAB"
                    assert item.snapshot.state is None
                    assert item.snapshot.niche is None
                    assert item.snapshot.revision == item.snapshot.niche_revision == 0
                    assert item.snapshot.participants == ()
                    assert item.latest_primary_assessment is item.state_origin is None
                    assert item.origins == ()
                    assert page.has_more is False
                    frozen_cursor = canonical_bytes(
                        {
                            "cut": {
                                "database_name": cut.database_name,
                                "sequence": cut.sequence,
                                "row_hash": cut.row_hash,
                            },
                            "after": None,
                        }
                    )
                    original_bytes = await source.read_catalogue(
                        cursor=frozen_cursor,
                        limit=1,
                        max_bytes=allocation,
                        deadline_ns=_deadline(owner),
                    )
                    assert original_bytes == page.canonical_bytes()
                    native = await value.native.client.read_promotion(request)
                    assert isinstance(native, PromotionReadReplyV2)
                    assert native.request_id == request.request_id
                    assert native.query == query
                    assert promotion_page_bytes(native) == original_bytes
                    assert promotion_next_cursor(native) is None
                    reply = await reads.exchange(
                        value.application, _PATH + "?limit=1", cookie=cookie
                    )
                    assert reply.status == 200
                    assert reply.headers[b"cache-control"] == b"no-store"
                    assert b"set-cookie" not in reply.headers
                    delivered = PromotionReadReplyV2.model_validate_json(reply.body, strict=True)
                    assert delivered.query == query
                    assert promotion_page_bytes(delivered) == original_bytes
                    assert promotion_next_cursor(delivered) is None
                    assert (_census(owner), value.observation()) == before
                    assert not halted.is_set()
                    value.custody.revoke(token_digest(cookie.split("=", 1)[1]))
                    after_revocation = value.observation()
                    revoked = await reads.exchange(value.application, _PATH, cookie=cookie)
                    assert revoked.status == 403
                    assert b"page_base64url" not in revoked.body
                    assert _census(owner) == before[0]
                    assert value.observation() == after_revocation
                finally:
                    await endpoint.close()
                    await factory.reap()
                    await bootstrap.reap()
                assert not owner.closed
                assert lifetime._promotion is not None
                assert lifetime._promotion._closed
                retired = await lifetime.handle_promotion_v2(uid, request)
                assert isinstance(retired, PromotionReadRefusedV2)
                assert retired.detail == "SOURCE_UNAVAILABLE"
                assert _census(owner) == before[0]

    asyncio.run(scenario())
