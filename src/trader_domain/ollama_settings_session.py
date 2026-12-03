"""UNAPPLIED closed SETTINGS exchange DATA; models confer no HUMAN authority."""

from __future__ import annotations

from dataclasses import fields
from typing import Annotated, Literal, Protocol, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.health_wire import FRAME_HEADER_BYTES, MAX_FRAME_BYTES, frame_length
from trader_domain.ollama_settings_write import OllamaSettingsIntent
from trader_domain.portal_devices import DevicePolicy, DeviceRecord, DeviceStatus, device_status

Sha256 = Annotated[str, Field(strict=True, pattern=r"^[0-9a-f]{64}$")]
SessionId = Annotated[str, Field(strict=True, pattern=r"^[0-9a-f]{32}$")]
Count = Annotated[int, Field(strict=True, ge=0, le=(1 << 63) - 1)]
Sequence = Annotated[int, Field(strict=True, ge=1, le=(1 << 63) - 1)]


class SettingsSessionWireError(ValueError):
    def __init__(self) -> None:
        super().__init__("OLLAMA_SETTINGS_SESSION_REFUSED")


class AuthenticatedSettingsSource(Protocol):
    """Unserialized Core-owner contract; the codec can never construct this source."""

    def recheck(self) -> None: ...


class _Packet(BaseModel):
    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        strict=True,
        allow_inf_nan=False,
        hide_input_in_errors=True,
    )

    def canonical_bytes(self) -> bytes:
        return canonical_bytes(self.model_dump(mode="json"))

    @classmethod
    def from_bytes(cls, raw: object) -> Self:
        if type(raw) is not bytes or not 0 < len(raw) <= MAX_FRAME_BYTES:
            raise SettingsSessionWireError
        try:
            if canonical_bytes(loads_strict(raw)) != raw:
                raise SettingsSessionWireError
            value = cls.model_validate_json(raw, strict=True)
            if value.canonical_bytes() != raw:
                raise SettingsSessionWireError
        except ValueError:
            raise SettingsSessionWireError from None
        return value


class SettingsPairingEnvelope(_Packet):
    """Fresh original-custody projection DATA, never a serialized grant."""

    purpose: Literal["SETTINGS"]
    method: Literal["POST"]
    record: DeviceRecord
    policy: DevicePolicy
    custody_revision: Sequence
    observed_ms: Count

    @field_validator("record", "policy", mode="before")
    @classmethod
    def _complete(cls, value: object, info: object) -> object:
        native = DeviceRecord if getattr(info, "field_name", None) == "record" else DevicePolicy
        if type(value) is native:
            return value
        if type(value) is dict and set(value) == {field.name for field in fields(native)}:
            return value
        raise ValueError("complete original device and policy required")

    @model_validator(mode="after")
    def _active_at_original_observation(self) -> Self:
        if device_status(self.record, self.observed_ms, self.policy) is not DeviceStatus.ACTIVE:
            raise ValueError("original device lifetime unavailable")
        return self


class SettingsStart(_Packet):
    action: Literal["settings.ollama.start"]
    intent: OllamaSettingsIntent


class SettingsChallenge(_Packet):
    action: Literal["settings.ollama.challenge"]
    session_id: SessionId
    nonce: Annotated[Sha256, Field(repr=False)]
    intent_sha256: Sha256
    expires_mono_ns: Sequence


class SettingsConfirmation(_Packet):
    action: Literal["settings.ollama.confirm.v1"]
    session_id: SessionId
    nonce: Annotated[Sha256, Field(repr=False)]
    intent_sha256: Sha256
    device_digest: Sha256
    pairing: SettingsPairingEnvelope

    @model_validator(mode="after")
    def _same_original_device(self) -> Self:
        if self.device_digest != self.pairing.record.token_digest:
            raise ValueError("original SETTINGS device binding required")
        return self


class SettingsReply(_Packet):
    """One completed original FULL result; no runtime activation or reusable admission."""

    action: Literal["settings.ollama.written"]
    intent_sha256: Sha256
    audit_sequences: Annotated[tuple[Sequence, ...], Field(min_length=5, max_length=5)]


class SettingsUnavailable(_Packet):
    action: Literal["settings.ollama.unavailable"]
    reason: Literal["ORIGINAL_OWNER_UNAVAILABLE", "REFUSED", "VERSION_CONFLICT"]


type SettingsPacket = (
    SettingsStart | SettingsChallenge | SettingsConfirmation | SettingsReply | SettingsUnavailable
)


def packet_bytes(packet: SettingsPacket) -> bytes:
    raw = packet.canonical_bytes()
    if not 0 < len(raw) <= MAX_FRAME_BYTES:
        raise SettingsSessionWireError
    return len(raw).to_bytes(FRAME_HEADER_BYTES, "big") + raw


def decode_packet(frame: object) -> SettingsPacket:
    if type(frame) is not bytes or len(frame) < FRAME_HEADER_BYTES:
        raise SettingsSessionWireError
    try:
        if frame_length(frame[:FRAME_HEADER_BYTES]) != len(frame) - FRAME_HEADER_BYTES:
            raise SettingsSessionWireError
        raw = frame[FRAME_HEADER_BYTES:]
        value = loads_strict(raw)
        if type(value) is not dict:
            raise SettingsSessionWireError
        action = value.get("action")
        if action == "settings.ollama.start":
            return SettingsStart.from_bytes(raw)
        if action == "settings.ollama.challenge":
            return SettingsChallenge.from_bytes(raw)
        if action == "settings.ollama.confirm.v1":
            return SettingsConfirmation.from_bytes(raw)
        if action == "settings.ollama.written":
            return SettingsReply.from_bytes(raw)
        if action == "settings.ollama.unavailable":
            return SettingsUnavailable.from_bytes(raw)
    except ValueError:
        raise SettingsSessionWireError from None
    raise SettingsSessionWireError
