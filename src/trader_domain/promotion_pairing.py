"""Original device lifetime DATA in one explicitly versioned native confirmation.

This is no admission by itself. Only the live paired issuer constructs it; Core
binds it to its actual peer/challenge/body and reducing mutation fence.
"""

from dataclasses import fields
from typing import Annotated, Literal, Self

from pydantic import Field, field_validator, model_validator

from trader_domain.health_wire import FRAME_HEADER_BYTES, frame_length
from trader_domain.portal_devices import DevicePolicy, DeviceRecord, DeviceStatus, device_status
from trader_domain.promotion_approval import (
    ApprovalModel,
    ApprovalWireError,
    Count,
    Sequence,
    SessionId,
    Sha256,
)


class NativePairingSnapshot(ApprovalModel):
    record: DeviceRecord
    policy: DevicePolicy
    custody_revision: Sequence
    observed_ms: Count

    @model_validator(mode="after")
    def _lifetime(self) -> Self:
        if device_status(self.record, self.observed_ms, self.policy) is not DeviceStatus.ACTIVE:
            raise ValueError("original active lifetime required at confirmation")
        return self

    @field_validator("record", "policy", mode="before")
    @classmethod
    def _complete(cls, value: object, info: object) -> object:
        # Native dataclasses have defaults; the wire must never fill them in.
        name = getattr(info, "field_name", None)
        native = DeviceRecord if name == "record" else DevicePolicy
        if type(value) is dict and set(value) == {field.name for field in fields(native)}:
            return value
        if type(value) is native:
            return value
        raise ValueError("complete original device and policy required")


class NativeApprovalConfirmationV2(ApprovalModel):
    action: Literal["promo.approve.confirm.v2"]
    session_id: SessionId
    nonce: Annotated[Sha256, Field(repr=False)]
    intent_sha256: Sha256
    device_digest: Sha256
    method: Literal["POST"]
    pairing: NativePairingSnapshot

    @model_validator(mode="after")
    def _device(self) -> Self:
        if self.device_digest != self.pairing.record.token_digest:
            raise ValueError("original device binding required")
        return self


def confirmation_frame(packet: NativeApprovalConfirmationV2) -> bytes:
    raw = packet.canonical_bytes()
    return len(raw).to_bytes(FRAME_HEADER_BYTES, "big") + raw


def decode_confirmation(raw: bytes) -> NativeApprovalConfirmationV2:
    if (
        len(raw) < FRAME_HEADER_BYTES
        or frame_length(raw[:FRAME_HEADER_BYTES]) != len(raw) - FRAME_HEADER_BYTES
    ):
        raise ApprovalWireError
    return NativeApprovalConfirmationV2.from_bytes(raw[FRAME_HEADER_BYTES:])
