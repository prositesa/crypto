"""Original factory/Core/client/paired HTTP and audited recovery publication DATA.

The original FULL publisher fixture supplies opaque public observations, never
an adopted P19 recovery/resume producer. Ordinary-UID role leaves are DATA; no
installed UID1002, HUMAN grant, TLS, deployment or native qualification is given.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import sys
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.dash import test_http_reads as reads
from tests.unit.service.test_admin_account_binding import (
    native_account_factory as native_account_factory,  # noqa: PLC0414 -- Original fixture registration.
)
from tests.unit.service.test_server import FakePublicHub, health
from tests.unit.store.test_portal_recovery import _census, _publish
from trader.admin.api import portal_recovery as recovery_api
from trader.store.repos.portal_recovery import (
    PortalRecoveryRepository,
    RecoveryReadPage,
    RecoveryReadQuery,
)
from trader.sys.service import admin_composition as composition
from trader.sys.service import server
from trader_dash.core import PortalCoreClient
from trader_dash.portal_recovery_http import RECOVERY_READ_PATH
from trader_domain import admin_wire
from trader_domain.clock import NS_PER_MS
from trader_domain.portal_devices import token_digest
from trader_domain.portal_recovery_wire import (
    RecoveryQueryV2,
    RecoveryReadRefusedV2,
    RecoveryReadReplyV2,
    RecoveryReadRequestV2,
)

if TYPE_CHECKING:
    from pathlib import Path

    from trader.store.connection import WriterConnection
    from trader.store.runtime import ExecutionStoreRuntime
    from trader.store.writer_thread import WriterThread
    from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap

type NativeFactory = tuple[
    ExecutionStoreRuntime, ProductionExecutionBootstrap, composition.AdminServerFactory
]

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="original native Store/Core owners")
_WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


def request(identity: str = "recovery-factory") -> RecoveryReadRequestV2:
    return RecoveryReadRequestV2(
        v=2,
        request_id=identity,
        verb="recovery.observations",
        book="PAPER",
        query=RecoveryQueryV2(limit=64, cursor=None),
    )


def binding(
    lifetime: composition._AdminLifetime, store: ExecutionStoreRuntime
) -> PortalRecoveryRepository:
    dispatcher = lifetime._recovery
    assert type(dispatcher) is recovery_api.PortalRecoveryDispatcher
    assert type(dispatcher._api) is recovery_api.PortalRecoveryReadApi
    repository = dispatcher._api.repository
    assert type(repository) is PortalRecoveryRepository
    assert lifetime._writer is repository.owner is store.core_writer
    assert repository._clock is dispatcher._clock is dispatcher._api._clock is store.clock
    assert repository._timeout_ms == store.journal_timeout_ms == FUNCTIONAL_JOURNAL_WAIT_MS
    assert dispatcher._wait_ns == store.journal_timeout_ms * NS_PER_MS
    assert dispatcher._api._integrity == lifetime.integrity_failed
    assert lifetime._current()
    return repository


def original_row(
    owner: WriterThread, publication: tuple[int, tuple[str, ...], bytes]
) -> dict[str, object]:
    audit_sequence, events, payload = publication
    assert len(events) == 1

    def read(writer: WriterConnection) -> dict[str, object]:
        audits = writer.query(
            "SELECT row_hash,ts_utc_ns FROM audit_log WHERE seq=?", (audit_sequence,)
        )
        outbox = writer.query(
            "SELECT seq,ts_utc_ns,audit_seq FROM event_outbox WHERE event_id=?", (events[0],)
        )
        assert len(audits) == 1
        assert len(outbox) == 1
        row_hash, audit_utc_ns = audits[0]
        outbox_sequence, outbox_utc_ns, original_sequence = outbox[0]
        assert original_sequence == audit_sequence
        return {
            "outbox_sequence": outbox_sequence,
            "event_id": events[0],
            "audit_sequence": audit_sequence,
            "audit_row_hash": row_hash,
            "audit_utc_ns": audit_utc_ns,
            "outbox_utc_ns": outbox_utc_ns,
            "payload_sha256": hashlib.sha256(payload).hexdigest(),
            "observation": json.loads(payload),
        }

    return owner.call(read, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


@pytest.mark.parametrize("populated", [False, True])
def test_real_factory_core_client_and_paired_get_preserve_original_recovery(  # noqa: PLR0915 -- One original factory through native/paired reads, revocation and retirement.
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    native_account_factory: NativeFactory,
    populated: bool,
) -> None:
    store, bootstrap, factory = native_account_factory
    owner = store.core_writer
    publication = _publish(owner, "معرّف استعادة أصلي") if populated else None
    expected_rows = [] if publication is None else [original_row(owner, publication)]

    async def run() -> None:  # noqa: PLR0915 -- Keep the same concrete owners held through the full read lifetime.
        async with reads.http_data(tmp_path, monkeypatch) as value:
            await value.native.service.close()
            uid = os.geteuid()
            spec = admin_wire.PORTAL_VERB_SPECS[admin_wire.PortalVerb.RECOVERY_OBSERVATIONS]
            assert spec.peers == frozenset({0, 1002})
            assert spec.kind == "read"
            assert spec.confirmation is admin_wire.PortalConfirmation.NONE
            with monkeypatch.context() as roles:
                # Preserve the real closed table; only this ordinary OS UID is DATA.
                roles.setattr(admin_wire, "PORTAL_PEERS", admin_wire.PORTAL_PEERS | {uid})
                specs = {
                    **admin_wire.PORTAL_VERB_SPECS,
                    admin_wire.PortalVerb.RECOVERY_OBSERVATIONS: replace(
                        spec, peers=spec.peers | {uid}
                    ),
                }
                roles.setattr(admin_wire, "PORTAL_VERB_SPECS", specs)
                roles.setattr(recovery_api, "PORTAL_VERB_SPECS", specs)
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
                    repository = binding(lifetime, store)
                    assert endpoint._portal_recovery is lifetime
                    assert type(value.native.client) is PortalCoreClient
                    assert lifetime._safety is None
                    await endpoint.start()
                    missing = await reads.exchange(value.application, RECOVERY_READ_PATH)
                    assert missing.status == 403
                    assert b"recovery_id" not in missing.body
                    cookie, _csrf = await value.pair()
                    before = _census(owner), value.observation()
                    native = await value.native.client.read_recovery(request())
                    assert isinstance(native, RecoveryReadReplyV2)
                    assert [row.model_dump(mode="json") for row in native.rows] == expected_rows
                    reply = await reads.exchange(
                        value.application, RECOVERY_READ_PATH, cookie=cookie
                    )
                    assert reply.status == 200
                    assert reply.headers[b"cache-control"] == b"no-store"
                    content = json.loads(reply.body)
                    assert content["projection"] == "private-recovery/v2"
                    assert content["next_cursor"] is None
                    data = content["data"]
                    assert data["verb"] == "recovery.observations"
                    assert data["book"] == "PAPER"
                    assert data["query"] == {"limit": 64, "cursor": None}
                    assert data["rows"] == expected_rows
                    assert data["cut"] == native.cut.model_dump(mode="json")
                    assert data["as_of_utc_ns"] > 0
                    if populated:
                        observation = data["rows"][0]["observation"]
                        assert observation["recovery_id"] == "معرّف استعادة أصلي"
                        assert observation["publication_id"] == "opaque association"
                        assert observation["power"] is None
                        assert observation["outage"] is None
                    assert (_census(owner), value.observation()) == before
                    assert binding(lifetime, store) is repository
                    assert not halted.is_set()
                    value.custody.revoke(token_digest(cookie.split("=", 1)[1]))
                    revoked_before = _census(owner), value.observation()
                    revoked = await reads.exchange(
                        value.application, RECOVERY_READ_PATH, cookie=cookie
                    )
                    assert revoked.status == 403
                    assert b"recovery_id" not in revoked.body
                    assert (_census(owner), value.observation()) == revoked_before
                finally:
                    await endpoint.close()
                    await factory.reap()
                    await bootstrap.reap()
                assert not owner.closed
                after = _census(owner)
                retired = await lifetime.handle_recovery_v2(uid, request("retired-recovery"))
                assert isinstance(retired, RecoveryReadRefusedV2)
                assert retired.detail == "SOURCE_UNAVAILABLE"
                assert retired.request_verb == "recovery.observations"
                assert retired.book == "PAPER"
                assert _census(owner) == after

    asyncio.run(run())


def test_original_recovery_integrity_observer_restricts_the_same_factory_owner(
    tmp_path: Path,
    native_account_factory: NativeFactory,
) -> None:
    store, bootstrap, factory = native_account_factory
    _publish(store.core_writer)

    async def run() -> None:
        halted = asyncio.Event()
        factory.bind_lifetime(halted)
        endpoint = factory(
            FakePublicHub(),
            health,
            path=tmp_path / "recovery-integrity.sock",
            socket_gid=os.getgid(),
            allowed_uids=frozenset({0, 1002, 1003}),
        )
        lifetime = factory._lifetime
        assert type(lifetime) is composition._AdminLifetime
        try:
            await asyncio.shield(lifetime._startup)
            repository = binding(lifetime, store)
            assert isinstance(
                await lifetime.handle_recovery_v2(1002, request()), RecoveryReadReplyV2
            )
            before = _census(store.core_writer)
            # Original observer notification DATA, not forged corruption/authority.
            lifetime.integrity_failed("recovery.observations")
            assert halted.is_set()
            assert bootstrap.closed_now()
            assert lifetime._integrity_failed
            assert lifetime._withdrawn
            assert lifetime._api is None
            assert lifetime._writer is repository.owner is store.core_writer
            refused = await lifetime.handle_recovery_v2(1002, request("integrity-withdrawn"))
            assert isinstance(refused, RecoveryReadRefusedV2)
            assert refused.detail == "SOURCE_UNAVAILABLE"
            assert _census(store.core_writer) == before
        finally:
            await endpoint.close()
            await factory.reap()
            await bootstrap.reap()
        assert not store.core_writer.closed

    asyncio.run(run())


def test_factory_rechecks_current_after_original_recovery_read_completes(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    native_account_factory: NativeFactory,
) -> None:
    store, bootstrap, factory = native_account_factory
    _publish(store.core_writer)

    async def run() -> None:
        halted = asyncio.Event()
        factory.bind_lifetime(halted)
        endpoint = factory(
            FakePublicHub(),
            health,
            path=tmp_path / "recovery-current.sock",
            socket_gid=os.getgid(),
            allowed_uids=frozenset({0, 1002, 1003}),
        )
        lifetime = factory._lifetime
        assert type(lifetime) is composition._AdminLifetime
        finished, resume = asyncio.Event(), asyncio.Event()
        task = None
        try:
            await asyncio.shield(lifetime._startup)
            repository = binding(lifetime, store)
            original = repository.read

            async def suspend_completed(
                query: RecoveryReadQuery, *, deadline_ns: int
            ) -> RecoveryReadPage:
                page = await original(query, deadline_ns=deadline_ns)
                assert len(page.rows) == 1
                finished.set()
                await asyncio.wait_for(resume.wait(), _WAIT_S)
                assert store.clock.monotonic_ns() < deadline_ns
                return page

            with monkeypatch.context() as suspension:
                suspension.setattr(repository, "read", suspend_completed)
                before = _census(store.core_writer)
                task = asyncio.create_task(
                    lifetime.handle_recovery_v2(1002, request("current-after-await"))
                )
                await asyncio.wait_for(finished.wait(), _WAIT_S)
                halted.set()  # The original owner stop signal, after a genuine completed read.
                resume.set()
                reply = await asyncio.wait_for(asyncio.shield(task), _WAIT_S)
                assert isinstance(reply, RecoveryReadRefusedV2)
                assert reply.detail == "SOURCE_UNAVAILABLE"
                assert lifetime._writer is repository.owner is store.core_writer
                assert _census(store.core_writer) == before
        finally:
            resume.set()
            if task is not None and not task.done():
                await asyncio.wait_for(asyncio.shield(task), _WAIT_S)
            await endpoint.close()
            await factory.reap()
            await bootstrap.reap()
        assert not store.core_writer.closed

    asyncio.run(run())
