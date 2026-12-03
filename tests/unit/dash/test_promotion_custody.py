"""Original durable paired lifecycle controls; ACK/roles are component DATA only."""

from __future__ import annotations

import asyncio
import os
import sys
from typing import TYPE_CHECKING

import pytest

from tests.unit.dash import test_security as original
from tests.unit.dash.test_promotion_http import WAIT, WAIT_NS, frame, intent, peer
from tests.unit.domain.test_portal_http_prelude import facts
from trader_dash import core
from trader_dash._device_state import _decode, _encode
from trader_dash.devices import CustodyHeldError, DeviceCustody
from trader_dash.promotion_http import PortalPromotionHTTP
from trader_dash.promotion_pairing import OriginalPromotionPairingIssuer
from trader_dash.promotion_revocation import PromotionDeviceRevoker
from trader_dash.security import CSRF_PATH, AdmissionRefusedError
from trader_domain import promotion_revocation as wire
from trader_domain.clock import NS_PER_MS
from trader_domain.portal_devices import token_digest
from trader_domain.portal_http_prelude import WriteMethod
from trader_domain.promotion_approval import ApprovalUnavailable

if TYPE_CHECKING:
    from pathlib import Path

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="original ordinary-role Linux DATA")


def test_legacy_codec_and_real_expiry_do_not_create_a_current_confirmation(tmp_path: Path) -> None:
    with original.owners(tmp_path) as (custody, security, clock, _entropy):
        cookie, csrf, token = original.paired(custody, security)
        with custody._guard():
            raw = _encode(custody._load().state)
        assert b'"version":1' in raw
        assert _encode(_decode(raw)) == raw
        client = core.PortalCoreClient(tmp_path / "core.sock")
        revoker = PromotionDeviceRevoker(custody, client)
        issuer = OriginalPromotionPairingIssuer(custody, client, revoker)
        producer = PortalPromotionHTTP(security, client, issuer)
        captured = custody.promotion_pairing(token)
        assert captured is not None
        clock.advance_ns(captured.policy.device_idle_ms * NS_PER_MS)
        assert custody.promotion_pairing(token) is None
        with (
            pytest.raises(AdmissionRefusedError),
            security.paired_write(facts(csrf=csrf), cookie, WriteMethod.POST),
        ):
            pytest.fail("expired original device reached an effect")
        assert producer.client is client
        asyncio.run(client.close())


def test_actual_wrong_revoke_ack_retains_original_block_across_reopen(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with original.owners(tmp_path) as (custody, security, clock, entropy):
        _cookie, _csrf, token = original.paired(custody, security)

        async def respond(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
            request = wire.request_frame(await frame(reader))
            wrong = ("0" if request.request_id[0] != "0" else "1") + request.request_id[1:]
            writer.write(
                wire.frame(
                    wire.RevocationReply(
                        action="promo.revoke.result",
                        request_id=wrong,
                        device_digest=request.device_digest,
                        custody_revision=request.custody_revision,
                        status="DRAINED",
                    )
                )
            )
            await writer.drain()

        async def run() -> None:
            async with peer(tmp_path / "core.sock", monkeypatch, respond) as client:
                revoker = PromotionDeviceRevoker(custody, client)
                deadline = clock.monotonic_ns() + WAIT_NS
                with pytest.raises(core.PortalCoreRefusedError):
                    await revoker.revoke(token_digest(token), deadline_ns=deadline)
                assert custody.lookup(token) is None
                pending = custody.pending_promotion_revocations()
                assert len(pending) == 1
                with DeviceCustody.open_owned(
                    tmp_path / "native-custody-DATA", clock, random_bytes=entropy
                ) as reopened:
                    assert reopened.pending_promotion_revocations() == pending
                    with pytest.raises(
                        CustodyHeldError, match="PROMOTION_REVOCATION_DRAIN_REQUIRED"
                    ):
                        reopened.revoke(token_digest(token))

        async def bounded() -> None:
            async with asyncio.timeout(WAIT):
                await run()

        asyncio.run(bounded())


def test_cancelled_actual_rotation_keeps_old_csrf_and_durable_unknown_drain(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with original.owners(tmp_path) as (custody, security, clock, _entropy):
        cookie, csrf, token = original.paired(custody, security)

        async def run() -> None:
            entered = asyncio.Event()

            async def respond(reader: asyncio.StreamReader, _writer: asyncio.StreamWriter) -> None:
                request = wire.rotation_request_frame(await frame(reader))
                assert request.device_digest == token_digest(token)
                entered.set()
                assert await reader.read(1) == b""

            async with peer(tmp_path / "core.sock", monkeypatch, respond) as client:
                revoker = PromotionDeviceRevoker(custody, client)
                producer = PortalPromotionHTTP(
                    security, client, OriginalPromotionPairingIssuer(custody, client, revoker)
                )
                deadline = clock.monotonic_ns() + WAIT_NS
                task = asyncio.create_task(
                    producer.rotate_csrf(
                        facts(csrf=csrf), CSRF_PATH, cookie, b"{}", deadline_ns=deadline
                    )
                )
                await entered.wait()
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await task
                assert custody.check_csrf(token, csrf)
                assert len(custody.pending_promotion_rotations()) == 1
                assert custody.promotion_pairing(token) is None
                assert not client.promotion_revocation_debt
                with pytest.raises(CustodyHeldError, match="PROMOTION_ROTATION_DRAIN_REQUIRED"):
                    custody.rotate_csrf(token)

        async def bounded() -> None:
            async with asyncio.timeout(WAIT):
                await run()

        asyncio.run(bounded())


def test_legacy_missing_native_owner_returns_hold_without_enabling_durable_modes(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Only the expected role is fixture DATA; the original os/UID check remains real.
    monkeypatch.setattr(core, "_PORTAL_UID", os.geteuid())
    with original.owners(tmp_path) as (custody, security, _clock, _entropy):
        cookie, csrf, token = original.paired(custody, security)
        with custody._guard():
            before = _encode(custody._load().state)
        client = core.PortalCoreClient(tmp_path / "core.sock")

        async def run() -> None:
            try:
                result = await client.approve_promotion(
                    security, facts(csrf=csrf), cookie, intent()
                )
                assert isinstance(result, ApprovalUnavailable)
                assert result.reason == "ORIGINAL_OWNER_UNAVAILABLE"
                assert custody.lookup(token) is not None
                with custody._guard():
                    assert _encode(custody._load().state) == before
            finally:
                await client.close()

        async def bounded() -> None:
            async with asyncio.timeout(WAIT):
                await run()

        asyncio.run(bounded())
