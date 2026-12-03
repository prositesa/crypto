"""Actual original paired producer -> native codec -> Core FULL, still HOLD.

Ordinary tester peers prove Linux mechanics only. The actual proposal is absent;
no fake successful assessment, synthetic admission callback or HUMAN is supplied.
"""

from __future__ import annotations

import asyncio
import os
import sys
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.dash import test_security as original
from tests.unit.domain.test_portal_http_prelude import facts
from tests.unit.service import test_server as public_data
from tests.unit.service.test_promotion_approval import intent
from tests.unit.service.test_promotion_revocation import AbsentProposal
from trader.store import core_database_settings
from trader.store.audit_db import AuditLog
from trader.store.repos.promotion_approval import PromotionApprovalRepository
from trader.store.writer_thread import WriterThread
from trader.sys.service import promotion_session, server
from trader.sys.service.promotion_pairing import NativePromotionPairingFactory
from trader.sys.service.promotion_revocation import PromotionRevocationFence, PromotionRevokedError
from trader_dash import core
from trader_dash.promotion_pairing import OriginalPromotionPairingIssuer
from trader_dash.promotion_revocation import PromotionDeviceRevoker
from trader_domain.clock import ManualClock
from trader_domain.promotion_approval import ApprovalReply

if TYPE_CHECKING:
    from pathlib import Path

pytestmark = pytest.mark.skipif(
    sys.platform != "linux", reason="original native source and Core FULL"
)
WAIT = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000


async def native_case(tmp_path: Path, patch: pytest.MonkeyPatch) -> None:
    with original.owners(tmp_path) as (custody, security, clock, _entropy):
        cookie, csrf, _token = original.paired(custody, security)
        database = tmp_path / "core-data"
        database.mkdir(mode=0o700)
        writer = WriterThread(
            core_database_settings(database, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), clock
        )
        proposals = AbsentProposal(writer)
        repository = PromotionApprovalRepository(writer, proposals)
        fence = PromotionRevocationFence(clock)
        handler = promotion_session.NativePromotionApproval(
            repository,
            pairing=None,
            native_pairing=NativePromotionPairingFactory(),
            revocations=fence,
        )
        assert handler.revocations is fence
        allowed = server.CORE_PEER_UIDS | {os.geteuid()}
        patch.setattr(server, "CORE_PEER_UIDS", allowed)
        service = server.CoreServer(
            public_data.FakePublicHub(),
            public_data.health,
            path=tmp_path / "core.sock",
            socket_gid=os.getgid(),
            allowed_uids=allowed,
        )
        service.bind_promotion_approval(handler)
        await service.start()
        client = core.PortalCoreClient(service.path)
        revoker = PromotionDeviceRevoker(custody, client)
        OriginalPromotionPairingIssuer(custody, client, revoker)
        before = writer.call(
            lambda connection: AuditLog(connection, clock).head(),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
        try:
            reply = await client.approve_promotion(security, facts(csrf=csrf), cookie, intent())
            assert isinstance(reply, ApprovalReply)
            assert reply.status == "HOLD"
            assert reply.receipt is None
            assert (
                proposals.calls == 1
            )  # Actual source/codec/Writer checks passed, original missing stays missing.
            assert (
                writer.call(
                    lambda connection: AuditLog(connection, clock).verify(),
                    wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                )
                == before
            )
        finally:
            try:
                await client.close()
            finally:
                try:
                    await service.close()
                finally:
                    writer.close()


def test_actual_native_v2_source_reaches_original_full_without_fabricating_approval(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    uid = os.geteuid()
    monkeypatch.setattr(core, "_CORE_UID", uid)
    monkeypatch.setattr(core, "_PORTAL_UID", uid)
    monkeypatch.setattr(server, "PORTAL_PEER_UID", uid)
    monkeypatch.setattr(promotion_session, "_PORTAL_UID", uid)

    async def run() -> None:
        async with asyncio.timeout(WAIT):
            await native_case(tmp_path, monkeypatch)

    asyncio.run(run())


def test_rotation_cutoff_drains_old_confirmation_but_accepts_new_revision() -> None:
    async def run() -> None:
        fence = PromotionRevocationFence(ManualClock(0))
        entered = asyncio.Event()
        released = asyncio.Event()

        async def old_confirmation() -> None:
            lease = fence.admit("1" * 64, custody_revision=7)
            try:
                entered.set()
                await asyncio.Event().wait()
            finally:
                lease.close()
                released.set()

        old = asyncio.create_task(old_confirmation())
        await entered.wait()
        await fence.drain_before("1" * 64, 8, deadline_ns=WAIT_NS)
        assert old.done()
        assert released.is_set()
        with pytest.raises(PromotionRevokedError):
            fence.admit("1" * 64, custody_revision=7)
        fresh = fence.admit("1" * 64, custody_revision=9)
        fresh.require_current()
        fresh.close()
        await fence.drain("1" * 64, deadline_ns=WAIT_NS)
        with pytest.raises(PromotionRevokedError):
            fence.admit("1" * 64, custody_revision=10)
        await fence.close()

    async def bounded() -> None:
        async with asyncio.timeout(WAIT):
            await run()

    asyncio.run(bounded())


def test_successful_successive_rotation_collectors_retire_without_history_growth() -> None:
    async def run() -> None:
        fence = PromotionRevocationFence(ManualClock(0))
        for cutoff in (2, 4, 6, 8):
            entered = asyncio.Event()

            async def old_confirmation(revision: int, ready: asyncio.Event) -> None:
                lease = fence.admit("1" * 64, custody_revision=revision)
                try:
                    ready.set()
                    await asyncio.Event().wait()
                finally:
                    lease.close()

            old = asyncio.create_task(old_confirmation(cutoff - 1, entered))
            await entered.wait()
            await fence.drain_before("1" * 64, cutoff, deadline_ns=WAIT_NS)
            assert old.done()
            assert fence._rotation_drains == {}
            with pytest.raises(PromotionRevokedError):
                fence.admit("1" * 64, custody_revision=cutoff)
            fresh = fence.admit("1" * 64, custody_revision=cutoff + 1)
            fresh.require_current()
            fresh.close()
        await fence.close()

    async def bounded() -> None:
        async with asyncio.timeout(WAIT):
            await run()

    asyncio.run(bounded())
