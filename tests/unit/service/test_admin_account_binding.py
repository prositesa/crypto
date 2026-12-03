"""Original production account composition; ordinary-UID HTTP roles are fixture DATA.

The real native Store, retained Admin lifetime, CoreServer, Unix peer checks,
paired HTTP admission and account source are used. Public market DATA does not
supply account facts. These controls do not qualify installed UID1002 or TLS.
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
from tests.unit.service.test_admin_composition import native_admin_settings, sequence
from tests.unit.service.test_server import FakePublicHub, health
from tests.unit.store.test_portal_account_reads import balance, query
from trader.admin.api import portal_accounts as account_api
from trader.admin.api import portal_learning as learning_api
from trader.store import core_database_settings
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service import admin_composition as composition
from trader.sys.service import server
from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap
from trader_domain import admin_wire
from trader_domain.clock import SystemClock
from trader_domain.portal_account_wire import AccountReadRefusedV2, AccountReadReplyV2
from trader_domain.portal_devices import token_digest
from trader_domain.portal_learning_wire import (
    LearningQueryV2,
    LearningReadRefusedV2,
    LearningReadRequestV2,
)

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="original native Store/Core owners")


@pytest.fixture
def native_account_factory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[
    tuple[ExecutionStoreRuntime, ProductionExecutionBootstrap, composition.AdminServerFactory]
]:
    settings = native_admin_settings(tmp_path)
    store = ExecutionStoreRuntime(SystemClock(), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    store.open_writer(
        core_database_settings(settings.bootstrap.data_path()), wait_for_dead_holder=True
    )
    try:
        # A genuinely absent safety child permits metadata reads, never authority.
        parent = tmp_path / "account-safety-parent"
        parent.mkdir(mode=0o700)
        monkeypatch.setattr(composition, "EMERGENCY_DIRECTORY", parent / "absent")
        bootstrap = ProductionExecutionBootstrap(settings, store)
        factory = composition.AdminServerFactory(
            store, settings=settings, bootstrap=bootstrap, promotion_catalogue_factory=None
        )
        yield store, bootstrap, factory
    finally:
        store.close()


def test_production_read_factories_reach_original_paired_http_and_store(  # noqa: PLR0915 -- One original factory, paired read, revocation and retirement sequence.
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    native_account_factory: tuple[
        ExecutionStoreRuntime, ProductionExecutionBootstrap, composition.AdminServerFactory
    ],
) -> None:
    store, bootstrap, factory = native_account_factory
    owner = store.core_writer
    balance(owner, "5.123456789012345678")

    async def run() -> None:  # noqa: PLR0915 -- The same concrete owners remain held through retirement.
        async with reads.http_data(tmp_path, monkeypatch) as value:
            await value.native.service.close()
            uid = os.geteuid()
            with monkeypatch.context() as roles:
                roles.setattr(admin_wire, "PORTAL_PEERS", admin_wire.PORTAL_PEERS | {uid})
                spec = admin_wire.PORTAL_VERB_SPECS[admin_wire.PortalVerb.ACCOUNT_INCOME]
                specs = {
                    **admin_wire.PORTAL_VERB_SPECS,
                    admin_wire.PortalVerb.ACCOUNT_INCOME: replace(spec, peers=spec.peers | {uid}),
                    admin_wire.PortalVerb.LEARN_STATUS: replace(
                        admin_wire.PORTAL_VERB_SPECS[admin_wire.PortalVerb.LEARN_STATUS],
                        peers=frozenset({0, 1002, uid}),
                    ),
                }
                roles.setattr(admin_wire, "PORTAL_VERB_SPECS", specs)
                roles.setattr(account_api, "PORTAL_VERB_SPECS", specs)
                roles.setattr(learning_api, "PORTAL_VERB_SPECS", specs)
                halted = asyncio.Event()
                factory.bind_lifetime(halted)
                endpoint = factory(
                    FakePublicHub(),
                    health,
                    path=value.native.path,
                    socket_gid=os.getgid(),
                    allowed_uids=server.CORE_PEER_UIDS,
                )
                lifetime = factory._lifetime
                assert type(lifetime) is composition._AdminLifetime
                endpoint.bind_brain_admin(value.native.admin)
                try:
                    await asyncio.shield(lifetime._startup)
                    assert endpoint._portal_accounts is lifetime
                    assert endpoint._portal_learning is lifetime
                    assert lifetime._writer is owner
                    assert lifetime._safety is None
                    await endpoint.start()
                    before = await asyncio.to_thread(sequence, store)
                    cookie, _csrf = await value.pair()
                    reply = await reads.exchange(
                        value.application, "/api/v2/account/balances", cookie=cookie
                    )
                    assert reply.status == 200
                    payload = json.loads(reply.body)
                    assert payload["data"]["rows"][0]["wallet_balance"] == "5.123456789012345678"
                    assert payload["data"]["rows"][0]["available_balance"] is None
                    learning = await reads.exchange(
                        value.application, "/api/v2/learning/status", cookie=cookie
                    )
                    assert learning.status == 200
                    learning_data = json.loads(learning.body)
                    assert learning_data["projection"] == "private-learning/v2"
                    assert learning_data["data"]["page"]["runs"] == []
                    assert learning_data["data"]["page"]["gate_audit_highwater"] == 0
                    assert learning_data["data"]["page"]["adaptation_current"] == {
                        "config_version": 0,
                        "event_json": None,
                        "event_sequence": 0,
                        "manifest": None,
                        "rule_versions": [],
                    }
                    assert learning_data["data"]["page"]["adaptation_current_pointer_audit"] is None
                    assert (
                        learning_data["data"]["page"]["adaptation_current_control_event_audit"]
                        is None
                    )
                    assert learning_data["data"]["page"]["missing_reasons"] == [
                        "ADAPT_CURRENT_MANIFEST_UNAVAILABLE"
                    ]
                    assert learning_data["data"]["page"]["captured_core_utc_ns"] > 0
                    assert await asyncio.to_thread(sequence, store) == before
                    assert not halted.is_set()
                    value.custody.revoke(token_digest(cookie.split("=", 1)[1]))
                    refused = await reads.exchange(
                        value.application, "/api/v2/account/balances", cookie=cookie
                    )
                    assert refused.status == 403
                    assert b"wallet_balance" not in refused.body
                    learning_refused = await reads.exchange(
                        value.application, "/api/v2/learning/status", cookie=cookie
                    )
                    assert learning_refused.status == 403
                    assert b"gate_audit_highwater" not in learning_refused.body
                finally:
                    await endpoint.close()
                    await factory.reap()
                    await bootstrap.reap()
                assert not owner.closed
                assert isinstance(
                    await lifetime.handle_account_v2(uid, query()), AccountReadRefusedV2
                )
                after_learning = await lifetime.handle_learning_v2(
                    uid,
                    LearningReadRequestV2(
                        v=2,
                        request_id="retired-learning",
                        verb="learn.status",
                        query=LearningQueryV2(after_run_id="", gate_audit_highwater=None, limit=64),
                    ),
                )
                assert isinstance(after_learning, LearningReadRefusedV2)
                assert after_learning.detail == "SOURCE_UNAVAILABLE"

    asyncio.run(run())


@pytest.mark.parametrize(
    "verb",
    ["account.balances", "account.income", "account.fills", "account.orders", "learn.status"],
)
def test_original_integrity_observer_accepts_each_new_read_and_withdraws_same_owner(
    tmp_path: Path,
    verb: str,
    native_account_factory: tuple[
        ExecutionStoreRuntime, ProductionExecutionBootstrap, composition.AdminServerFactory
    ],
) -> None:
    """An actual lifetime notification regression; the notification itself is test DATA."""
    store, bootstrap, factory = native_account_factory
    balance(store.core_writer, "5")

    async def run() -> None:
        halted = asyncio.Event()
        factory.bind_lifetime(halted)
        endpoint = factory(
            FakePublicHub(),
            health,
            path=tmp_path / "factory-account.sock",
            socket_gid=os.getgid(),
            allowed_uids=frozenset({0, 1002, 1003}),
        )
        lifetime = factory._lifetime
        assert type(lifetime) is composition._AdminLifetime
        try:
            await asyncio.shield(lifetime._startup)
            assert isinstance(await lifetime.handle_account_v2(1002, query()), AccountReadReplyV2)
            before = await asyncio.to_thread(sequence, store)
            lifetime.integrity_failed(verb)
            assert halted.is_set()
            assert bootstrap.closed_now()
            assert lifetime._integrity_failed
            assert lifetime._withdrawn
            assert lifetime._api is None
            reply = await lifetime.handle_account_v2(1002, query())
            assert isinstance(reply, AccountReadRefusedV2)
            assert reply.detail == "SOURCE_UNAVAILABLE"
            assert await asyncio.to_thread(sequence, store) == before
        finally:
            await endpoint.close()
            await factory.reap()
            await bootstrap.reap()
        assert not store.core_writer.closed

    asyncio.run(run())
