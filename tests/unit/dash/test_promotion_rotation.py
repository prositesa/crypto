"""Original V3 mutation/debt and actual bounded native ACK; no HUMAN grant."""

from __future__ import annotations

import asyncio
import os
import sys
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.dash import test_security as original
from tests.unit.domain.test_portal_http_prelude import facts
from trader.sys.service.promotion_pairing import (
    NativePairingRefusedError,
    NativePromotionPairingFactory,
)
from trader.sys.service.promotion_revocation import PromotionRevocationFence
from trader_dash import core, promotion_rotation
from trader_dash._device_state import _decode, _encode
from trader_dash.devices import CustodyHeldError, DeviceCustody
from trader_dash.promotion_pairing import OriginalPromotionPairingIssuer
from trader_dash.promotion_revocation import PromotionDeviceRevoker
from trader_dash.security import CSRF_PATH, AdmissionRefusedError
from trader_domain import promotion_revocation as wire
from trader_domain.clock import NS_PER_MS
from trader_domain.portal_devices import token_digest
from trader_domain.promotion_pairing import NativeApprovalConfirmationV2

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

pytestmark = pytest.mark.skipif(
    sys.platform != "linux", reason="original custody and native source"
)
WAIT = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000


def test_reviewed_v2_codec_keeps_exact_bytes() -> None:
    raw = (
        b'{"devices":[],"pairing":null,"policy":{"device_idle_ms":1,"device_max_ms":1,'
        b'"max_devices":1,"pair_code_ttl_ms":1,"pair_lockout_ms":1,"pair_max_failures":1},'
        b'"promotion_fencing":true,"revision":1,"version":2}\n'
    )
    assert _encode(_decode(raw)) == raw


def test_sync_rotation_persists_reopen_debt_without_changing_original_csrf(tmp_path: Path) -> None:
    with original.owners(tmp_path) as (custody, security, clock, entropy):
        _cookie, csrf, token = original.paired(custody, security)
        custody.enable_promotion_fencing()
        custody.enable_promotion_current_source()
        before = custody.promotion_pairing(token)
        assert before is not None
        with pytest.raises(CustodyHeldError, match="PROMOTION_ROTATION_DRAIN_REQUIRED"):
            custody.rotate_csrf(token)
        pending = custody.pending_promotion_rotations()
        assert len(pending) == 1
        assert pending[0].custody_revision > before.custody_revision
        assert custody.check_csrf(token, csrf)
        assert custody.promotion_pairing(token) is None
        custody.close()
        with DeviceCustody.open_owned(
            tmp_path / "native-custody-DATA", clock, random_bytes=entropy
        ) as reopened:
            assert reopened.pending_promotion_rotations() == pending
            assert reopened.check_csrf(token, csrf)
            with pytest.raises(CustodyHeldError, match="PROMOTION_REVOCATION_DRAIN_REQUIRED"):
                reopened.revoke(token_digest(token))
            assert reopened.pending_promotion_rotations() == ()  # Terminal revoke wins.
            assert len(reopened.pending_promotion_revocations()) == 1


def rotation_responder(
    fence: PromotionRevocationFence,
    tasks: list[asyncio.Task[None]],
    *,
    wrong_nonce: bool,
) -> Callable[[asyncio.StreamReader, asyncio.StreamWriter], None]:
    calls = 0

    async def serve(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        nonlocal calls
        try:
            header = await reader.readexactly(4)
            request = wire.rotation_request_frame(
                header + await reader.readexactly(int.from_bytes(header, "big"))
            )
            await fence.drain_before(
                request.device_digest, request.custody_revision, deadline_ns=request.deadline_ns
            )
            calls += 1
            nonce = request.request_id
            if wrong_nonce and calls == 1:
                nonce = ("0" if nonce[0] != "0" else "1") + nonce[1:]
            writer.write(
                wire.frame(
                    wire.RotationFenceReply(
                        action="promo.revoke.rotate.result",
                        request_id=nonce,
                        device_digest=request.device_digest,
                        custody_revision=request.custody_revision,
                        status="DRAINED",
                    )
                )
            )
            await writer.drain()
        finally:
            writer.close()
            await writer.wait_closed()

    def accept(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        tasks.append(asyncio.create_task(serve(reader, writer)))

    return accept


async def rotation_case(tmp_path: Path, *, wrong_nonce: bool) -> None:
    with original.owners(tmp_path) as (custody, security, clock, _entropy):
        cookie, csrf, token = original.paired(custody, security)
        path = tmp_path / "core.sock"
        fence = PromotionRevocationFence(clock)
        tasks: list[asyncio.Task[None]] = []
        accept = rotation_responder(fence, tasks, wrong_nonce=wrong_nonce)
        listener = await asyncio.start_unix_server(accept, path=path, cleanup_socket=False)
        path.chmod(0o660)
        client = core.PortalCoreClient(path)
        revoker = PromotionDeviceRevoker(custody, client)
        OriginalPromotionPairingIssuer(custody, client, revoker)
        before = custody.promotion_pairing(token)
        assert before is not None
        try:
            if wrong_nonce:
                with pytest.raises(core.PortalCoreRefusedError):
                    await security.rotate_csrf_async(
                        facts(csrf=csrf),
                        CSRF_PATH,
                        cookie,
                        b"{}",
                        revoker=revoker,
                        deadline_ns=clock.monotonic_ns() + WAIT_NS,
                    )
                assert custody.check_csrf(token, csrf) is True
                assert len(custody.pending_promotion_rotations()) == 1
                assert custody.promotion_pairing(token) is None
            reply = await security.rotate_csrf_async(
                facts(csrf=csrf),
                CSRF_PATH,
                cookie,
                b"{}",
                revoker=revoker,
                deadline_ns=clock.monotonic_ns() + WAIT_NS,
            )
            assert custody.check_csrf(token, csrf) is False
            assert custody.check_csrf(token, reply.csrf) is True
            assert custody.pending_promotion_rotations() == ()
            after = custody.promotion_pairing(token)
            assert after is not None
            assert after.custody_revision > before.custody_revision
            fresh = fence.admit(after.record.token_digest, custody_revision=after.custody_revision)
            fresh.require_current()
            fresh.close()
        finally:
            try:
                await client.close()
            finally:
                listener.close()
                await listener.wait_closed()
                await asyncio.gather(*tasks)
                path.unlink()
                await fence.close()


@pytest.mark.parametrize("wrong_nonce", [False, True])
def test_actual_rotation_ack_preserves_new_generation_validity(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    wrong_nonce: bool,
) -> None:
    uid = os.geteuid()
    monkeypatch.setattr(core, "_CORE_UID", uid)
    monkeypatch.setattr(core, "_PORTAL_UID", uid)
    monkeypatch.setattr(promotion_rotation, "_PORTAL_UID", uid)

    async def run() -> None:
        async with asyncio.timeout(WAIT):
            await rotation_case(tmp_path, wrong_nonce=wrong_nonce)

    asyncio.run(run())


def test_original_record_expiry_is_rechecked_after_native_capture(tmp_path: Path) -> None:
    async def run() -> None:
        with original.owners(tmp_path) as (custody, security, clock, _entropy):
            _cookie, _csrf, token = original.paired(custody, security)
            custody.enable_promotion_fencing()
            custody.enable_promotion_current_source()
            snapshot = custody.promotion_pairing(token)
            assert snapshot is not None
            data = NativeApprovalConfirmationV2(
                action="promo.approve.confirm.v2",
                session_id="1" * 32,
                nonce="2" * 64,
                intent_sha256="3" * 64,
                device_digest=snapshot.record.token_digest,
                method="POST",
                pairing=snapshot,
            )
            fence = PromotionRevocationFence(clock)
            lease = fence.admit(data.device_digest, custody_revision=snapshot.custody_revision)
            # DATA-only negative boundary: an actual original source capture is
            # expired by its original idle policy, never a synthetic PASS fixture.
            deadline = clock.monotonic_ns() + snapshot.policy.device_idle_ms * NS_PER_MS + WAIT_NS
            source = NativePromotionPairingFactory().bind(
                data, clock=clock, current=lease.require_current, deadline_ns=deadline
            )
            clock.advance_ns(snapshot.policy.device_idle_ms * NS_PER_MS)
            with pytest.raises(NativePairingRefusedError):
                source.require_current(data.device_digest, deadline_ns=deadline)
            lease.close()
            await fence.close()

    asyncio.run(run())


async def deadline_case(tmp_path: Path, patch: pytest.MonkeyPatch) -> None:
    with original.owners(tmp_path) as (custody, security, clock, entropy):
        cookie, csrf, token = original.paired(custody, security)
        path = tmp_path / "core.sock"
        fence = PromotionRevocationFence(clock)
        tasks: list[asyncio.Task[None]] = []
        listener = await asyncio.start_unix_server(
            rotation_responder(fence, tasks, wrong_nonce=False),
            path=path,
            cleanup_socket=False,
        )
        path.chmod(0o660)
        client = core.PortalCoreClient(path)
        revoker = PromotionDeviceRevoker(custody, client)
        OriginalPromotionPairingIssuer(custody, client, revoker)
        deadline = clock.monotonic_ns() + WAIT_NS
        generated: list[int] = []

        def expire_during_original_entropy(count: int) -> bytes:
            raw = entropy(count)
            generated.append(count)
            clock.advance_ns(deadline - clock.monotonic_ns())
            return raw

        patch.setattr(custody, "_random_bytes", expire_during_original_entropy)
        try:
            with pytest.raises(AdmissionRefusedError):
                await security.rotate_csrf_async(
                    facts(csrf=csrf),
                    CSRF_PATH,
                    cookie,
                    b"{}",
                    revoker=revoker,
                    deadline_ns=deadline,
                )
            assert len(generated) == 1  # Actual matching ACK and original finish reached entropy.
            assert custody.check_csrf(token, csrf) is True
            assert len(custody.pending_promotion_rotations()) == 1
            assert custody.promotion_pairing(token) is None
        finally:
            try:
                await client.close()
            finally:
                listener.close()
                await listener.wait_closed()
                await asyncio.gather(*tasks)
                path.unlink()
                await fence.close()


def test_deadline_ending_during_original_entropy_keeps_old_csrf_and_pending_debt(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    uid = os.geteuid()
    monkeypatch.setattr(core, "_CORE_UID", uid)
    monkeypatch.setattr(core, "_PORTAL_UID", uid)
    monkeypatch.setattr(promotion_rotation, "_PORTAL_UID", uid)

    async def run() -> None:
        async with asyncio.timeout(WAIT):
            await deadline_case(tmp_path, monkeypatch)

    asyncio.run(run())
