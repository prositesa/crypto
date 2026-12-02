"""Owned Linux IPC and pairing mechanics DATA, not native HUMAN acceptance.

Role constants alone are aligned to the ordinary tester for these controls.
The kernel socket, original custody/hash-CSRF, nonce and revocation reads stay
real. No production endpoint, credential or paired-device file is accessed.
"""

from __future__ import annotations

import asyncio
import os
import socket
import sys
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.dash import test_security as original
from tests.unit.domain.test_portal_http_prelude import facts
from trader.sys.service import promotion_session as session
from trader_dash import core
from trader_dash.security import AdmissionRefusedError
from trader_domain import promotion_approval as pa
from trader_domain.portal_devices import token_digest

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from trader_dash.devices import DeviceCustody
    from trader_domain.clock import ManualClock

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="actual owned Linux IPC/custody")
WAIT = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


def intent() -> pa.ApprovalIntent:
    return pa.ApprovalIntent(
        assessment_audit_sequence=1,
        assessment_payload_sha256="1" * 64,
        proposal_id="2" * 64,
        displayed_sha256="3" * 64,
    )


async def packet(reader: asyncio.StreamReader) -> pa.ApprovalPacket:
    header = await reader.readexactly(4)
    body = await reader.readexactly(int.from_bytes(header, "big"))
    return pa.decode_packet(header + body)


@asynccontextmanager
async def connections() -> AsyncIterator[
    tuple[asyncio.StreamReader, asyncio.StreamWriter, asyncio.StreamReader, asyncio.StreamWriter]
]:
    left, right = socket.socketpair()
    writers: list[asyncio.StreamWriter] = []
    try:
        first_reader, first_writer = await asyncio.open_connection(sock=left)
        writers.append(first_writer)
        second_reader, second_writer = await asyncio.open_connection(sock=right)
        writers.append(second_writer)
        yield first_reader, first_writer, second_reader, second_writer
    finally:
        for writer in writers:
            writer.close()
        async with asyncio.timeout(WAIT):
            await asyncio.gather(*(writer.wait_closed() for writer in writers))
        left.close()
        right.close()


@dataclass
class PairingData:
    custody: DeviceCustody
    token: str
    clock: ManualClock

    def require_current(self, device_digest: str, *, deadline_ns: int) -> None:
        record = self.custody.lookup(self.token)
        if (
            record is None
            or record.token_digest != device_digest
            or self.clock.monotonic_ns() >= deadline_ns
        ):
            raise session.ApprovalSessionRefusedError


class PublisherData:
    def __init__(self, clock: ManualClock) -> None:
        self.clock = clock
        self.calls = self.observed = 0
        self.entered, self.release = asyncio.Event(), asyncio.Event()

    async def publish(self, source: pa.AdmittedPromotionRequest) -> pa.ApprovalReceipt | None:
        self.calls += 1
        self.entered.set()
        await self.release.wait()
        source.recheck()
        source.observed()
        self.observed += 1
        return None


def test_unpaired_confirmation_cannot_be_issued(tmp_path: Path) -> None:
    with original.owners(tmp_path) as (_custody, security, _clock, _entropy):
        value = intent()
        challenge = pa.ApprovalChallenge(
            action="promo.approve.challenge",
            session_id="a" * 32,
            nonce="b" * 64,
            intent_sha256=value.body_sha256,
        )
        with pytest.raises(AdmissionRefusedError):
            core._promotion_confirmation(
                security, facts(csrf="unpaired-DATA"), None, challenge, value
            )


def test_changed_body_and_revoked_real_pair_cannot_issue_confirmation(tmp_path: Path) -> None:
    with original.owners(tmp_path) as (custody, security, _clock, _entropy):
        cookie, csrf, token = original.paired(custody, security)
        value = intent()
        challenge = pa.ApprovalChallenge(
            action="promo.approve.challenge",
            session_id="a" * 32,
            nonce="b" * 64,
            intent_sha256=value.body_sha256,
        )
        changed = value.model_copy(update={"displayed_sha256": "4" * 64})
        with pytest.raises(core.PortalCoreRefusedError):
            core._promotion_confirmation(security, facts(csrf=csrf), cookie, challenge, changed)
        assert custody.revoke(token_digest(token))
        with pytest.raises(AdmissionRefusedError):
            core._promotion_confirmation(security, facts(csrf=csrf), cookie, challenge, value)


def test_missing_effect_pairing_source_never_calls_publisher(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        with original.owners(tmp_path) as (_custody, _security, clock, _entropy):
            publisher = PublisherData(clock)
            handler = session.NativePromotionApproval(publisher, pairing=None)
            async with connections() as (reader, writer, peer_reader, _peer_writer):
                await handler.serve(
                    writer.get_extra_info("socket"),
                    reader,
                    writer,
                    pa.ApprovalStart(action="promo.approve.start", intent=intent()),
                )
                reply = await packet(peer_reader)
                assert isinstance(reply, pa.ApprovalUnavailable)
                assert publisher.calls == publisher.observed == 0

    monkeypatch.setattr(session, "_PORTAL_UID", os.geteuid())
    asyncio.run(run())


def test_actual_revocation_while_effect_is_queued_refuses_before_observation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        with original.owners(tmp_path) as (custody, security, clock, _entropy):
            cookie, csrf, token = original.paired(custody, security)
            publisher = PublisherData(clock)
            handler = session.NativePromotionApproval(
                publisher, pairing=PairingData(custody, token, clock)
            )
            async with connections() as (reader, writer, peer_reader, peer_writer):
                task = asyncio.create_task(
                    handler.serve(
                        writer.get_extra_info("socket"),
                        reader,
                        writer,
                        pa.ApprovalStart(action="promo.approve.start", intent=intent()),
                    )
                )
                try:
                    challenge = await packet(peer_reader)
                    assert isinstance(challenge, pa.ApprovalChallenge)
                    peer_writer.write(
                        core._promotion_confirmation(
                            security, facts(csrf=csrf), cookie, challenge, intent()
                        )
                    )
                    await peer_writer.drain()
                    await publisher.entered.wait()
                    assert custody.revoke(token_digest(token))
                    publisher.release.set()
                    with pytest.raises(session.ApprovalSessionRefusedError):
                        await task
                    assert publisher.calls == 1
                    assert publisher.observed == 0
                finally:
                    task.cancel()
                    await asyncio.gather(task, return_exceptions=True)

    async def bounded() -> None:
        async with asyncio.timeout(WAIT):
            await run()

    monkeypatch.setattr(session, "_PORTAL_UID", os.geteuid())
    asyncio.run(bounded())


def test_confirmation_replay_on_new_native_connection_does_not_reach_publisher(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        with original.owners(tmp_path) as (custody, security, clock, _entropy):
            cookie, csrf, token = original.paired(custody, security)
            publisher = PublisherData(clock)
            handler = session.NativePromotionApproval(
                publisher, pairing=PairingData(custody, token, clock)
            )
            old_confirmation: bytes | None = None
            for _ in range(2):
                async with connections() as (reader, writer, peer_reader, peer_writer):
                    task = asyncio.create_task(
                        handler.serve(
                            writer.get_extra_info("socket"),
                            reader,
                            writer,
                            pa.ApprovalStart(action="promo.approve.start", intent=intent()),
                        )
                    )
                    try:
                        challenge = await packet(peer_reader)
                        assert isinstance(challenge, pa.ApprovalChallenge)
                        if old_confirmation is None:
                            old_confirmation = core._promotion_confirmation(
                                security, facts(csrf=csrf), cookie, challenge, intent()
                            )
                            peer_writer.close()
                            await peer_writer.wait_closed()
                            with pytest.raises(session.ApprovalSessionRefusedError):
                                await task
                        else:
                            peer_writer.write(old_confirmation)
                            await peer_writer.drain()
                            with pytest.raises(session.ApprovalSessionRefusedError):
                                await task
                    finally:
                        task.cancel()
                        await asyncio.gather(task, return_exceptions=True)
            assert publisher.calls == publisher.observed == 0

    async def bounded() -> None:
        async with asyncio.timeout(WAIT):
            await run()

    monkeypatch.setattr(session, "_PORTAL_UID", os.geteuid())
    asyncio.run(bounded())
