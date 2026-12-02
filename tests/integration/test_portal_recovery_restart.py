"""UNRUN native Core-owner restart/read component; no S12, PAPER, S11 or epoch proof.

The same portal client/application survives an actual Core server/factory/Store
retirement and a new Writer over the same DB. Original P17 ordinary-UID role
values are DATA; real path/FD/SO_PEERCRED/EOF and paired revocation stay enabled.
This does not qualify installed UID1002, TLS or a separate Core process image.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from contextlib import AsyncExitStack
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.dash import test_http_reads as reads
from tests.unit.dash.test_core_accounts import client_quiescent
from tests.unit.service.test_admin_composition import native_admin_settings
from tests.unit.service.test_recovery_factory import binding, original_row
from tests.unit.service.test_server import FakePublicHub, health
from tests.unit.store.test_portal_recovery import _census, _publish
from trader.admin.api import portal_recovery as recovery_api
from trader.store import core_database_settings
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service import admin_composition as composition
from trader.sys.service import server
from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap
from trader_dash.core import PortalCoreClient, PortalCoreRefusedError
from trader_dash.portal_recovery_http import RECOVERY_READ_PATH
from trader_domain import admin_wire
from trader_domain.clock import SystemClock
from trader_domain.portal_devices import token_digest
from trader_domain.portal_recovery_wire import (
    RecoveryCursorV2,
    RecoveryQueryV2,
    RecoveryReadReplyV2,
    RecoveryReadRequestV2,
)

if TYPE_CHECKING:
    from pathlib import Path

    from trader.config.settings import Settings
    from trader.store.writer_thread import WriterThread

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="original Linux Core/Unix owners")
_WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


def _request(
    identity: str, *, limit: int = 64, cursor: RecoveryCursorV2 | None = None
) -> RecoveryReadRequestV2:
    return RecoveryReadRequestV2(
        v=2,
        request_id=identity,
        verb="recovery.observations",
        book="PAPER",
        query=RecoveryQueryV2(limit=limit, cursor=cursor),
    )


async def _close_store(store: ExecutionStoreRuntime) -> None:
    await asyncio.to_thread(store.close)


@dataclass
class _Core:
    store: ExecutionStoreRuntime
    writer: WriterThread
    bootstrap: ProductionExecutionBootstrap
    factory: composition.AdminServerFactory
    service: server.CoreServer
    halted: asyncio.Event
    cleanup: AsyncExitStack
    retirement: asyncio.Task[None] | None = field(default=None, repr=False)

    async def retire(self) -> None:
        self.halted.set()
        if self.retirement is None:
            self.retirement = asyncio.create_task(self.cleanup.aclose())
        # Keep the actual task owned if this functional wait expires; never
        # cancel a physical retirement or close a descriptor below a live job.
        await asyncio.wait_for(asyncio.shield(self.retirement), _WAIT_S)


async def _start_core(settings: Settings, portal: reads.HTTPData) -> _Core:
    async with AsyncExitStack() as cleanup:
        store = ExecutionStoreRuntime(SystemClock(), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        cleanup.push_async_callback(_close_store, store)
        await asyncio.to_thread(
            store.open_writer,
            core_database_settings(settings.bootstrap.data_path()),
            wait_for_dead_holder=True,
        )
        writer = store.core_writer
        bootstrap = ProductionExecutionBootstrap(settings, store)
        cleanup.push_async_callback(bootstrap.reap)
        factory = composition.AdminServerFactory(store, settings=settings, bootstrap=bootstrap)
        cleanup.push_async_callback(factory.reap)
        halted = asyncio.Event()
        factory.bind_lifetime(halted)
        endpoint = factory(
            FakePublicHub(),
            health,
            path=portal.native.path,
            socket_gid=os.getgid(),
            allowed_uids=server.CORE_PEER_UIDS,
        )
        cleanup.push_async_callback(endpoint.close)
        endpoint.bind_brain_admin(portal.native.admin)
        lifetime = factory._lifetime
        assert type(lifetime) is composition._AdminLifetime
        async with asyncio.timeout(_WAIT_S):
            await asyncio.shield(lifetime._startup)
            binding(lifetime, store)
            await endpoint.start()
        return _Core(store, writer, bootstrap, factory, endpoint, halted, cleanup.pop_all())


def _assert_seed_cut(reply: RecoveryReadReplyV2, seed: dict[str, object]) -> None:
    # Independent original publisher/audit/outbox facts, never the subject's
    # cursor-building algorithm or an inference from an opaque publication ID.
    assert reply.cut.audit_sequence == seed["audit_sequence"]
    assert reply.cut.row_hash == seed["audit_row_hash"]
    assert reply.cut.outbox_sequence == seed["outbox_sequence"]
    assert reply.cut.audit_sequence != reply.cut.outbox_sequence


def test_same_portal_client_reconnects_after_core_restart_with_retained_dual_cut(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = native_admin_settings(tmp_path)
    parent = tmp_path / "recovery-safety-parent"
    parent.mkdir(mode=0o700)
    # Genuinely absent original safety metadata is not a readiness grant.
    monkeypatch.setattr(composition, "EMERGENCY_DIRECTORY", parent / "absent")

    asyncio.run(_restart_case(tmp_path, monkeypatch, settings))


async def _restart_case(  # noqa: PLR0915 -- One real Core stop/reopen keeps the same portal and source/cursor assertions.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, settings: Settings
) -> None:
    cores: list[_Core] = []
    async with reads.http_data(tmp_path, monkeypatch) as portal:
        await portal.native.service.close()  # Retire only the helper's initial endpoint.
        client = portal.native.client
        assert type(client) is PortalCoreClient
        uid = os.geteuid()
        spec = admin_wire.PORTAL_VERB_SPECS[admin_wire.PortalVerb.RECOVERY_OBSERVATIONS]
        assert spec.peers == frozenset({0, 1002})
        with monkeypatch.context() as roles:
            # Only expected ordinary-UID role DATA changes, as in P17's
            # original native factory fixture. No peer/auth function is replaced.
            roles.setattr(admin_wire, "PORTAL_PEERS", admin_wire.PORTAL_PEERS | {uid})
            specs = {
                **admin_wire.PORTAL_VERB_SPECS,
                admin_wire.PortalVerb.RECOVERY_OBSERVATIONS: replace(
                    spec, peers=spec.peers | {uid}
                ),
            }
            roles.setattr(admin_wire, "PORTAL_VERB_SPECS", specs)
            roles.setattr(recovery_api, "PORTAL_VERB_SPECS", specs)
            try:
                first = await _start_core(settings, portal)
                cores.append(first)
                a = _publish(first.writer, "before-restart-a")
                b = _publish(first.writer, "before-restart-b")
                expected_a = original_row(first.writer, a)
                expected_b = original_row(first.writer, b)
                cookie, _csrf = await portal.pair()
                before = _census(first.writer)
                page = await client.read_recovery(_request("before-stop", limit=1))
                assert isinstance(page, RecoveryReadReplyV2)
                assert [row.model_dump(mode="json") for row in page.rows] == [expected_a]
                _assert_seed_cut(page, expected_b)
                cursor = page.next_cursor
                assert cursor is not None
                assert cursor.after_outbox_sequence == expected_a["outbox_sequence"]
                assert cursor.after_audit_sequence == expected_a["audit_sequence"]
                assert cursor.after_audit_sequence != cursor.after_outbox_sequence
                assert _census(first.writer) == before
                client_quiescent(client)

                await first.retire()
                assert first.writer.closed
                assert first.service.active_clients == 0
                assert not first.service._writers
                assert not portal.native.path.exists()
                assert portal.native.client is client
                assert not client._closed
                with pytest.raises(PortalCoreRefusedError):
                    await client.read_recovery(_request("core-gap", cursor=cursor))
                client_quiescent(client)

                second = await _start_core(settings, portal)
                cores.append(second)
                assert second.writer is not first.writer
                assert second.writer.settings.path == first.writer.settings.path
                c = _publish(second.writer, "after-restart-c")
                expected_c = original_row(second.writer, c)
                resumed_before = _census(second.writer)
                continued = await client.read_recovery(
                    _request("retained-cut", limit=2, cursor=cursor)
                )
                assert isinstance(continued, RecoveryReadReplyV2)
                assert continued.cut == page.cut
                assert [row.model_dump(mode="json") for row in continued.rows] == [expected_b]
                assert continued.next_cursor is None
                fresh = await client.read_recovery(_request("fresh-cut"))
                assert isinstance(fresh, RecoveryReadReplyV2)
                assert [row.model_dump(mode="json") for row in fresh.rows] == [
                    expected_a,
                    expected_b,
                    expected_c,
                ]
                _assert_seed_cut(fresh, expected_c)
                assert fresh.cut.outbox_sequence > page.cut.outbox_sequence
                assert fresh.rows[-1].observation.recovery_id == "after-restart-c"
                assert fresh.rows[-1].observation.publication_id == "opaque association"
                assert fresh.rows[-1].event_id == c[1][0]
                assert fresh.rows[-1].event_id != fresh.rows[-1].observation.publication_id
                assert portal.native.client is client
                assert _census(second.writer) == resumed_before
                client_quiescent(client)

                http = await reads.exchange(portal.application, RECOVERY_READ_PATH, cookie=cookie)
                assert http.status == 200
                assert json.loads(http.body)["data"]["rows"] == [
                    expected_a,
                    expected_b,
                    expected_c,
                ]
                portal.custody.revoke(token_digest(cookie.split("=", 1)[1]))
                revoked_before = _census(second.writer)
                revoked = await reads.exchange(
                    portal.application, RECOVERY_READ_PATH, cookie=cookie
                )
                assert revoked.status == 403
                assert b"after-restart-c" not in revoked.body
                assert _census(second.writer) == revoked_before
                client_quiescent(client)
            finally:
                failures: list[BaseException] = []
                for core in reversed(cores):
                    try:
                        await core.retire()
                    except BaseException as error:  # noqa: BLE001 -- Retire both actual Core owners and preserve every failure.
                        failures.append(error)
                if failures:
                    raise BaseExceptionGroup("Core restart cleanup failures", failures)
