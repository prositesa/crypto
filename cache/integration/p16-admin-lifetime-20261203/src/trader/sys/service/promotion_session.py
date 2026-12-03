"""One closed native promotion approval exchange on the original Core socket.

Call graph: paired HTTP POST -> original PortalCoreClient issuer -> Core START ->
connection-local Core challenge -> fresh paired POST/device and same Core peer ->
CONFIRM -> same peer/deadline recheck -> original proposal/current-state read and
AuditLog FULL -> receipt. The browser never supplies a native session or admission.

The portal issuer must recheck original pairing/revocation at confirmation and
private reply consumption. CoreServer supplies its actual connected Unix socket;
no UID argument, HUMAN boolean, browser receipt or reusable grant is accepted.
The one-use nonce belongs only to this live exchange and is never audited.
"""

from __future__ import annotations

import asyncio
import hmac
import os
import socket
import struct
from typing import TYPE_CHECKING, Protocol

from trader.admin.api.api import EFFECT_BUDGET_NS
from trader.sys.service.promotion_revocation import PromotionEffectScope, PromotionRevocationFence
from trader_domain.health_wire import FRAME_HEADER_BYTES, frame_length
from trader_domain.promotion_approval import (
    AdmittedPromotionRequest,
    ApprovalAdmissionRecord,
    ApprovalChallenge,
    ApprovalConfirmation,
    ApprovalIntent,
    ApprovalReceipt,
    ApprovalReply,
    ApprovalStart,
    ApprovalUnavailable,
    ApprovalWireError,
    decode_packet,
    packet_bytes,
)
from trader_domain.promotion_pairing import NativeApprovalConfirmationV2, decode_confirmation

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.sys.service.promotion_pairing import NativePromotionPairingFactory
    from trader_domain.clock import Clock

_CREDENTIALS = struct.Struct("3i")
_SOCKET_TYPE = struct.Struct("i")
_PORTAL_UID = 1002
_NS_PER_SECOND = 1_000_000_000


class ApprovalSessionRefusedError(ValueError):
    def __init__(self) -> None:
        super().__init__("PROMOTION_NATIVE_ADMISSION_REFUSED")


class NativePeer(Protocol):
    @property
    def family(self) -> int: ...

    def getsockopt(self, level: int, option: int, buflen: int) -> bytes: ...


class ApprovalPublisher(Protocol):
    @property
    def clock(self) -> Clock: ...

    async def publish(self, source: AdmittedPromotionRequest) -> ApprovalReceipt | None:
        """Original proposal/current state and audit on the same FULL Core writer.

        A missing original proposal/admission dependency returns None. Source
        methods re-enter this actual exchange, never a browser-supplied record.
        """
        ...


class OriginalPairingSource(Protocol):
    def require_current(self, device_digest: str, *, deadline_ns: int) -> None:
        """Read original live revocation/expiry at this actual effect point.

        The owner must supply a synchronous bounded native source usable by the
        Core writer recheck. A previously serialized paired verdict, UID or the
        portal's post-reply check cannot implement this source contract.
        """
        ...


def _credentials(peer: NativePeer) -> tuple[int, int, int]:
    if peer.family != socket.AF_UNIX:
        raise ApprovalSessionRefusedError
    kind = peer.getsockopt(socket.SOL_SOCKET, socket.SO_TYPE, _SOCKET_TYPE.size)
    raw = peer.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, _CREDENTIALS.size)
    if (
        type(kind) is not bytes
        or len(kind) != _SOCKET_TYPE.size
        or _SOCKET_TYPE.unpack(kind) != (socket.SOCK_STREAM,)
        or type(raw) is not bytes
        or len(raw) != _CREDENTIALS.size
    ):
        raise ApprovalSessionRefusedError
    pid, uid, gid = _CREDENTIALS.unpack(raw)
    if pid <= 0 or uid != _PORTAL_UID or gid < 0:
        raise ApprovalSessionRefusedError
    return pid, uid, gid


class NativePromotionApproval:
    """One handler; each invocation owns its one connection-local capability.

    This handler alone cannot attest that the portal's paired HTTP issuer is
    composed. Production Core/portal dispatch and their actual source controls
    must both be adopted before this protocol is a usable approval path.
    """

    def __init__(
        self,
        publisher: ApprovalPublisher,
        *,
        pairing: OriginalPairingSource | None,
        native_pairing: NativePromotionPairingFactory | None = None,
        revocations: PromotionRevocationFence | None = None,
    ) -> None:
        if native_pairing is not None and (pairing is not None or revocations is None):
            raise ValueError("PROMOTION_NATIVE_SHARED_FENCE_REQUIRED")
        if revocations is not None and revocations.clock is not publisher.clock:
            raise ValueError("PROMOTION_ORIGINAL_CLOCK_REQUIRED")
        self.publisher, self.pairing = publisher, pairing
        self.native_pairing = native_pairing
        self.revocations = (
            revocations if revocations is not None else PromotionRevocationFence(publisher.clock)
        )

    def _confirmation(self, raw: bytes) -> ApprovalConfirmation | NativeApprovalConfirmationV2:
        if self.native_pairing is not None:
            return decode_confirmation(raw)
        legacy = decode_packet(raw)
        if not isinstance(legacy, ApprovalConfirmation):
            raise ApprovalSessionRefusedError
        return legacy

    def _source(
        self,
        confirmation: ApprovalConfirmation | NativeApprovalConfirmationV2,
        current: Callable[[], None],
        deadline_ns: int,
    ) -> OriginalPairingSource:
        if self.native_pairing is not None:
            if not isinstance(confirmation, NativeApprovalConfirmationV2):
                raise ApprovalSessionRefusedError
            return self.native_pairing.bind(
                confirmation, clock=self.publisher.clock, current=current, deadline_ns=deadline_ns
            )
        if self.pairing is None:
            raise ApprovalSessionRefusedError
        return self.pairing

    async def serve(
        self,
        peer: NativePeer,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        start: ApprovalStart,
    ) -> None:
        credentials = _credentials(peer)
        pairing = self.pairing
        native_pairing = self.native_pairing
        if pairing is None and native_pairing is None:
            # The current repository has no accepted native source for this
            # effect-point revocation read. Keep that composition gap explicit.
            writer.write(
                packet_bytes(
                    ApprovalUnavailable(
                        action="promo.approve.unavailable", reason="ORIGINAL_OWNER_UNAVAILABLE"
                    )
                )
            )
            async with asyncio.timeout(EFFECT_BUDGET_NS / _NS_PER_SECOND):
                await writer.drain()
            return
        clock = self.publisher.clock
        deadline_ns = clock.monotonic_ns() + EFFECT_BUDGET_NS
        session_id, nonce = os.urandom(16).hex(), os.urandom(32).hex()
        active = True
        effect = PromotionEffectScope(self.revocations)

        def current() -> None:
            if (
                not active
                or writer.is_closing()
                or reader.at_eof()
                or clock.monotonic_ns() >= deadline_ns
                or _credentials(peer) != credentials
            ):
                raise ApprovalSessionRefusedError
            effect.require_current()

        try:
            async with asyncio.timeout(EFFECT_BUDGET_NS / _NS_PER_SECOND):
                current()
                challenge = ApprovalChallenge(
                    action="promo.approve.challenge",
                    session_id=session_id,
                    nonce=nonce,
                    intent_sha256=start.intent.body_sha256,
                )
                writer.write(packet_bytes(challenge))
                await writer.drain()
                current()
                header = await reader.readexactly(FRAME_HEADER_BYTES)
                body = await reader.readexactly(frame_length(header))
                confirmation = self._confirmation(header + body)
                current()
                if (
                    confirmation.session_id != session_id
                    or not hmac.compare_digest(confirmation.nonce, nonce)
                    or confirmation.intent_sha256 != start.intent.body_sha256
                ):
                    raise ApprovalSessionRefusedError
                # A second confirmation is never consumed or admitted. No capability
                # is returned to the caller or retained after this invocation.
                admitted_confirmation = confirmation
                revision = (
                    confirmation.pairing.custody_revision
                    if isinstance(confirmation, NativeApprovalConfirmationV2)
                    else None
                )
                effect.admit(confirmation.device_digest, custody_revision=revision)
                pairing_source = self._source(confirmation, current, deadline_ns)
                admission_taken = False

                class CurrentAdmission:
                    @property
                    def intent(self) -> ApprovalIntent:
                        current()
                        return start.intent

                    @property
                    def deadline_ns(self) -> int:
                        current()
                        return deadline_ns

                    def recheck(self) -> None:
                        current()
                        pairing_source.require_current(
                            admitted_confirmation.device_digest, deadline_ns=deadline_ns
                        )
                        current()

                    def observed(self) -> ApprovalAdmissionRecord:
                        nonlocal admission_taken
                        self.recheck()
                        if admission_taken:
                            raise ApprovalSessionRefusedError
                        admission_taken = True
                        return ApprovalAdmissionRecord(
                            session_id=session_id,
                            intent_sha256=start.intent.body_sha256,
                            peer_pid=credentials[0],
                            peer_uid=credentials[1],
                            peer_gid=credentials[2],
                            device_digest=admitted_confirmation.device_digest,
                            method=admitted_confirmation.method,
                            accepted_utc_ns=clock.now_utc_ns(),
                        )

                current()
                receipt = await self.publisher.publish(CurrentAdmission())
                # A returned receipt is an already committed result. Do not turn
                # clock movement after that commit into a fabricated failed result.
                if writer.is_closing() or _credentials(peer) != credentials:
                    raise ApprovalSessionRefusedError
                reply = ApprovalReply(
                    action="promo.approve.result",
                    session_id=session_id,
                    status="APPROVED" if receipt is not None else "HOLD",
                    reason="ORIGINAL_APPROVAL_RECORDED"
                    if receipt
                    else "ORIGINAL_OWNER_UNAVAILABLE",
                    receipt=receipt,
                )
                writer.write(packet_bytes(reply))
                await writer.drain()
        except (ApprovalWireError, asyncio.IncompleteReadError, OSError, TimeoutError):
            raise ApprovalSessionRefusedError from None
        finally:
            active = False
            effect.close()
