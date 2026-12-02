"""Original Linux custody debt and native ACK mismatch; no HUMAN acceptance.

Only tester role expectations are aligned. No installed path, production device,
protected credential file, accepted pairing-source adapter or LIVE action is used.
"""

from __future__ import annotations

import asyncio
import os
import sys
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.dash import test_security as original
from trader_dash import core
from trader_dash._device_state import _decode, _encode
from trader_dash.devices import CustodyHeldError, DeviceCustody
from trader_dash.pairing import PortalPairingServer
from trader_dash.promotion_revocation import PromotionDeviceRevoker
from trader_domain import promotion_revocation as wire
from trader_domain.portal_devices import token_digest
from trader_domain.portal_pairing_wire import UnpairRequest

if TYPE_CHECKING:
    from pathlib import Path

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="original Linux custody and IPC")
WAIT = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


def test_legacy_v1_codec_keeps_exact_original_bytes() -> None:
    raw = (
        b'{"devices":[],"pairing":null,"policy":{"device_idle_ms":1,"device_max_ms":1,'
        b'"max_devices":1,"pair_code_ttl_ms":1,"pair_lockout_ms":1,"pair_max_failures":1},'
        b'"revision":0,"version":1}\n'
    )
    state = _decode(raw)
    assert _encode(state) == raw
    assert state.promotion_fencing is False


def test_original_sync_revoke_and_reopen_cannot_acknowledge_pending_drain(tmp_path: Path) -> None:
    with original.owners(tmp_path) as (custody, security, clock, entropy):
        _cookie, _csrf, token = original.paired(custody, security)
        digest = token_digest(token)
        custody.enable_promotion_fencing()
        with pytest.raises(CustodyHeldError, match="PROMOTION_REVOCATION_DRAIN_REQUIRED"):
            custody.revoke(digest)
        assert custody.lookup(token) is None
        pending = custody.pending_promotion_revocations()
        assert len(pending) == 1
        assert pending[0].device_digest == digest
        custody.close()
        with DeviceCustody.open_owned(
            tmp_path / "native-custody-DATA", clock, random_bytes=entropy
        ) as reopened:
            assert reopened.pending_promotion_revocations() == pending
            with pytest.raises(CustodyHeldError, match="PROMOTION_REVOCATION_DRAIN_REQUIRED"):
                reopened.revoke(digest)
            assert reopened.lookup(token) is None


def test_native_wrong_ack_nonce_leaves_original_debt_and_never_finishes_revoke(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        with original.owners(tmp_path) as (custody, security, clock, _entropy):
            _cookie, _csrf, token = original.paired(custody, security)
            path = tmp_path / "core.sock"
            replies: list[asyncio.Task[None]] = []

            async def serve(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
                try:
                    header = await reader.readexactly(4)
                    raw = header + await reader.readexactly(int.from_bytes(header, "big"))
                    request = wire.request_frame(raw)
                    first = "0" if request.request_id[0] != "0" else "1"
                    writer.write(
                        wire.frame(
                            wire.RevocationReply(
                                action="promo.revoke.result",
                                request_id=first + request.request_id[1:],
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
                replies.append(asyncio.create_task(serve(reader, writer)))

            listener = await asyncio.start_unix_server(accept, path=path, cleanup_socket=False)
            path.chmod(0o660)
            client = core.PortalCoreClient(path)
            try:
                revoker = PromotionDeviceRevoker(custody, client)
                with pytest.raises(core.PortalCoreRefusedError):
                    await revoker.revoke(
                        token_digest(token),
                        deadline_ns=clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000,
                    )
                assert custody.lookup(token) is None
                assert len(custody.pending_promotion_revocations()) == 1
                with pytest.raises(CustodyHeldError, match="PROMOTION_REVOCATION_DRAIN_REQUIRED"):
                    custody.revoke(token_digest(token))
            finally:
                await client.close()
                listener.close()
                await listener.wait_closed()
                if replies:
                    await asyncio.gather(*replies)
                path.unlink()

    monkeypatch.setattr(core, "_CORE_UID", os.geteuid())
    monkeypatch.setattr(core, "_PORTAL_UID", os.geteuid())

    async def bounded() -> None:
        async with asyncio.timeout(WAIT):
            await run()

    asyncio.run(bounded())


def test_original_unpair_entry_without_native_drain_adapter_returns_no_success(
    tmp_path: Path,
) -> None:
    async def run() -> None:
        with original.owners(tmp_path) as (custody, security, _clock, _entropy):
            _cookie, _csrf, token = original.paired(custody, security)
            custody.enable_promotion_fencing()
            owner = PortalPairingServer(custody)
            request = UnpairRequest(v=1, verb="unpair", device_digest=token_digest(token))
            with pytest.raises(CustodyHeldError, match="PROMOTION_REVOCATION_DRAIN_REQUIRED"):
                await owner._unpair(request, asyncio.get_running_loop().time() + WAIT)
            assert custody.lookup(token) is None
            assert len(custody.pending_promotion_revocations()) == 1

    asyncio.run(run())
