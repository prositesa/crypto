"""Actual Unix confirmation/Writer FULL drain mechanics; no native HUMAN acceptance.

The existing controlled PairingData reader and ordinary tester role expectations
remain explicitly unqualified. No production token, installed endpoint or accepted
OriginalPairingSource is supplied. The effect uses the original FULL repository;
its genuinely absent proposal stays absent, never a synthetic APPROVED artifact.
"""

from __future__ import annotations

import asyncio
import os
import sys
import threading
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.dash import test_security as original
from tests.unit.domain.test_portal_http_prelude import facts
from tests.unit.service import test_server as public_data
from tests.unit.service.test_promotion_approval import PairingData, intent
from trader.store import core_database_settings
from trader.store.audit_db import AuditLog
from trader.store.repos.promotion_approval import PromotionApprovalRepository
from trader.store.writer_thread import WriterThread
from trader.sys.service import promotion_session, server
from trader.sys.service.promotion_revocation import (
    PromotionDrainHeldError,
    PromotionRevocationFence,
    PromotionRevokedError,
)
from trader_dash import core
from trader_dash.devices import CustodyHeldError
from trader_dash.promotion_revocation import PromotionDeviceRevoker
from trader_dash.security import AdmissionRefusedError
from trader_domain.clock import ManualClock
from trader_domain.portal_devices import token_digest

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from trader.store.connection import WriterConnection
    from trader_dash.devices import DeviceCustody, OriginalPromotionDrain, PromotionRevocationTicket
    from trader_domain.promotion_approval import ApprovalIntent, ApprovalProposal

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="original Unix IPC and Core FULL")
WAIT = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000


class AbsentProposal:
    def __init__(self, owner: WriterThread) -> None:
        self.owner, self.calls = owner, 0

    def pending(
        self, writer: WriterConnection, value: ApprovalIntent, *, deadline_ns: int
    ) -> ApprovalProposal | None:
        del value, deadline_ns
        assert self.owner.audit_connection_is_owned(writer)
        assert writer.transaction_active
        self.calls += 1
        return None


class WriterGate:
    def __init__(self) -> None:
        self.entered, self.draining = asyncio.Event(), asyncio.Event()
        self.release = threading.Event()
        self.collected = asyncio.Event()


def observe_writer_completion(
    writer: WriterThread, custody: DeviceCustody, gate: WriterGate, patch: pytest.MonkeyPatch
) -> None:
    actual_run, actual_finish = writer.run, custody.finish_promotion_revocation

    async def run[T](operation: Callable[[WriterConnection], T]) -> T:
        try:
            return await actual_run(operation)
        finally:
            gate.collected.set()

    def finish(ticket: PromotionRevocationTicket, source: OriginalPromotionDrain) -> bool:
        assert gate.collected.is_set(), (
            "native ACK cannot finish custody before original Writer collection"
        )
        return actual_finish(ticket, source)

    patch.setattr(writer, "run", run)
    patch.setattr(custody, "finish_promotion_revocation", finish)


def make_handler(
    writer: WriterThread,
    custody: DeviceCustody,
    token: str,
    gate: WriterGate,
    patch: pytest.MonkeyPatch,
    clock: ManualClock,
) -> tuple[promotion_session.NativePromotionApproval, AbsentProposal]:
    proposals = AbsentProposal(writer)
    observe_writer_completion(writer, custody, gate, patch)
    repository = PromotionApprovalRepository(writer, proposals)
    loop, main_thread = asyncio.get_running_loop(), threading.get_ident()

    class QueuedPairing(PairingData):
        def require_current(self, device_digest: str, *, deadline_ns: int) -> None:
            super().require_current(device_digest, deadline_ns=deadline_ns)
            if threading.get_ident() != main_thread:
                loop.call_soon_threadsafe(gate.entered.set)
                if not gate.release.wait(WAIT):
                    raise RuntimeError("controlled Writer gate was not released")

    handler = promotion_session.NativePromotionApproval(
        repository, pairing=QueuedPairing(custody, token, clock)
    )
    actual_quiesce = handler.revocations._quiesce

    async def quiesce(tasks: tuple[asyncio.Task[object], ...]) -> None:
        gate.draining.set()
        await actual_quiesce(tasks)

    patch.setattr(handler.revocations, "_quiesce", quiesce)
    return handler, proposals


def verify_blocked(custody: DeviceCustody, token: str, task: asyncio.Task[bool]) -> None:
    assert not task.done()
    assert custody.lookup(token) is None
    assert len(custody.pending_promotion_revocations()) == 1
    # Actual custody reads stay available during the native drain.
    assert custody.records()[0].revoked
    with pytest.raises(CustodyHeldError, match="PROMOTION_REVOCATION_DRAIN_REQUIRED"):
        custody.revoke(token_digest(token))


def verify_replay(
    custody: DeviceCustody, handler: promotion_session.NativePromotionApproval, token: str
) -> None:
    assert custody.revoke(token_digest(token)) is False
    with pytest.raises(PromotionRevokedError):
        handler.revocations.admit(token_digest(token))


async def confirmed_case(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with original.owners(tmp_path) as (custody, security, clock, _entropy):
        cookie, csrf, token = original.paired(custody, security)
        database = tmp_path / "core-data"
        database.mkdir(mode=0o700)
        writer = WriterThread(
            core_database_settings(database, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS),
            clock,
        )
        gate = WriterGate()
        handler, proposals = make_handler(writer, custody, token, gate, monkeypatch, clock)
        before = writer.call(
            lambda connection: AuditLog(connection, clock).head(),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
        allowed = server.CORE_PEER_UIDS | {os.geteuid()}
        monkeypatch.setattr(server, "CORE_PEER_UIDS", allowed)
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
        approval = asyncio.create_task(
            client.approve_promotion(security, facts(csrf=csrf), cookie, intent())
        )
        revocation: asyncio.Task[bool] | None = None
        try:
            await gate.entered.wait()  # Original admitted Writer job, before its FULL block.
            assert client._busy
            revocation = asyncio.create_task(
                revoker.revoke(token_digest(token), deadline_ns=clock.monotonic_ns() + WAIT_NS)
            )
            await (
                gate.draining.wait()
            )  # Core block marked and actual session task is being drained.
            verify_blocked(custody, token, revocation)
            gate.release.set()
            assert await revocation is True
            outcome = (await asyncio.gather(approval, return_exceptions=True))[0]
            assert isinstance(outcome, (core.PortalCoreRefusedError, AdmissionRefusedError))
            assert proposals.calls == 0
            assert custody.pending_promotion_revocations() == ()
            assert not handler.revocations.debt
            assert (
                writer.call(
                    lambda connection: AuditLog(connection, clock).verify(),
                    wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                )
                == before
            )
            assert (
                await revoker.revoke(
                    token_digest(token), deadline_ns=clock.monotonic_ns() + WAIT_NS
                )
                is False
            )
            verify_replay(custody, handler, token)
        finally:
            gate.release.set()
            tasks = (approval,) if revocation is None else (approval, revocation)
            for task in tasks:
                if not task.done():
                    task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            try:
                await client.close()
            finally:
                try:
                    await service.close()
                finally:
                    writer.close()


def test_actual_paired_client_revoke_waits_for_original_confirmed_writer_before_success(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    uid = os.geteuid()
    monkeypatch.setattr(core, "_CORE_UID", uid)
    monkeypatch.setattr(core, "_PORTAL_UID", uid)
    monkeypatch.setattr(server, "PORTAL_PEER_UID", uid)
    monkeypatch.setattr(promotion_session, "_PORTAL_UID", uid)

    async def bounded() -> None:
        async with asyncio.timeout(WAIT):
            await confirmed_case(tmp_path, monkeypatch)

    asyncio.run(bounded())


def test_unknown_core_drain_is_retained_as_debt_and_never_acknowledged(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        owner = PromotionRevocationFence(ManualClock(0))

        async def failed(_tasks: tuple[asyncio.Task[object], ...]) -> None:
            raise PromotionDrainHeldError

        monkeypatch.setattr(owner, "_quiesce", failed)
        for _ in range(2):
            with pytest.raises(PromotionDrainHeldError):
                await owner.drain("1" * 64, deadline_ns=WAIT_NS)
            assert owner.debt
        with pytest.raises(PromotionDrainHeldError):
            await owner.close()

    asyncio.run(run())
