"""Closed reducing PROMO fence frames; no pairing or HUMAN grant is represented."""

from typing import Literal

from trader_domain.health_wire import FRAME_HEADER_BYTES, frame_length
from trader_domain.promotion_approval import (
    ApprovalModel,
    ApprovalWireError,
    Count,
    SessionId,
    Sha256,
)


class RevocationRequest(ApprovalModel):
    action: Literal["promo.revoke.fence"]
    request_id: SessionId
    device_digest: Sha256
    custody_revision: Count
    deadline_ns: Count


class RevocationReply(ApprovalModel):
    action: Literal["promo.revoke.result"]
    request_id: SessionId
    device_digest: Sha256
    custody_revision: Count
    status: Literal["DRAINED", "HOLD"]


class RotationFenceRequest(ApprovalModel):
    action: Literal["promo.revoke.rotate.fence"]
    request_id: SessionId
    device_digest: Sha256
    custody_revision: Count
    deadline_ns: Count


class RotationFenceReply(ApprovalModel):
    action: Literal["promo.revoke.rotate.result"]
    request_id: SessionId
    device_digest: Sha256
    custody_revision: Count
    status: Literal["DRAINED", "HOLD"]


def frame(
    packet: RevocationRequest | RevocationReply | RotationFenceRequest | RotationFenceReply,
) -> bytes:
    raw = packet.canonical_bytes()
    return len(raw).to_bytes(FRAME_HEADER_BYTES, "big") + raw


def request_frame(raw: bytes) -> RevocationRequest:
    if (
        len(raw) < FRAME_HEADER_BYTES
        or frame_length(raw[:FRAME_HEADER_BYTES]) != len(raw) - FRAME_HEADER_BYTES
    ):
        raise ApprovalWireError
    return RevocationRequest.from_bytes(raw[FRAME_HEADER_BYTES:])


def reply_frame(raw: bytes) -> RevocationReply:
    if (
        len(raw) < FRAME_HEADER_BYTES
        or frame_length(raw[:FRAME_HEADER_BYTES]) != len(raw) - FRAME_HEADER_BYTES
    ):
        raise ApprovalWireError
    return RevocationReply.from_bytes(raw[FRAME_HEADER_BYTES:])


def rotation_request_frame(raw: bytes) -> RotationFenceRequest:
    if (
        len(raw) < FRAME_HEADER_BYTES
        or frame_length(raw[:FRAME_HEADER_BYTES]) != len(raw) - FRAME_HEADER_BYTES
    ):
        raise ApprovalWireError
    return RotationFenceRequest.from_bytes(raw[FRAME_HEADER_BYTES:])


def rotation_reply_frame(raw: bytes) -> RotationFenceReply:
    if (
        len(raw) < FRAME_HEADER_BYTES
        or frame_length(raw[:FRAME_HEADER_BYTES]) != len(raw) - FRAME_HEADER_BYTES
    ):
        raise ApprovalWireError
    return RotationFenceReply.from_bytes(raw[FRAME_HEADER_BYTES:])
