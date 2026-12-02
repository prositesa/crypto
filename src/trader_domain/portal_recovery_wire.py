"""Closed PAPER recovery publication transport over the original bounded Core framing.

Nested facts are the original RecoveryObservation, decoded by its original codec.
Opaque associations, audit cuts and publication rows confer no S11 or resume authority.
"""

from __future__ import annotations

import hashlib
from typing import Annotated, Final, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    PlainSerializer,
    PlainValidator,
    StringConstraints,
    TypeAdapter,
    ValidationError,
    field_validator,
    model_validator,
)

from trader_domain.admin_wire import PortalRefusalCode
from trader_domain.canonical_json import CanonicalJsonError, canonical_bytes, loads_strict
from trader_domain.health_wire import FRAME_HEADER_BYTES, MAX_FRAME_BYTES, WireError, frame_length
from trader_domain.portal_account_wire import ACCOUNT_PAGE_MAX
from trader_domain.recovery_record import (
    RecoveryObservation,
    decode_recovery_observation,
    encode_recovery_observation,
    recovery_observation_payload,
)
from trader_domain.risk_records import GENESIS_HASH, Sha256Hex

RECOVERY_PAGE_MAX: Final = ACCOUNT_PAGE_MAX
RECOVERY_WIRE_VERSION: Final = 2
_Nat = Annotated[int, Field(strict=True, ge=0, le=2**63 - 1)]
_Positive = Annotated[int, Field(strict=True, gt=0, le=2**63 - 1)]
_RequestId = Annotated[
    str, StringConstraints(strict=True, pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
]


def _original_observation(value: object) -> RecoveryObservation:
    if isinstance(value, RecoveryObservation):
        return value
    # Validate original UNTRUSTED fields before Pydantic could discard/coerce any.
    return decode_recovery_observation(canonical_bytes(value), max_bytes=MAX_FRAME_BYTES)


_Observation = Annotated[
    RecoveryObservation,
    PlainValidator(_original_observation, json_schema_input_type=RecoveryObservation),
    PlainSerializer(recovery_observation_payload, return_type=dict[str, object]),
]


class _Closed(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True, extra="forbid", allow_inf_nan=False)


class RecoveryAuditCutV2(_Closed):
    audit_sequence: _Nat
    row_hash: Sha256Hex
    outbox_sequence: _Nat

    @model_validator(mode="after")
    def original_empty_cut(self) -> Self:
        if self.audit_sequence == 0 and (
            self.row_hash != GENESIS_HASH or self.outbox_sequence != 0
        ):
            raise ValueError("an empty audit cut retains genesis and an empty outbox")
        return self


class RecoveryCursorV2(_Closed):
    cut: RecoveryAuditCutV2
    after_outbox_sequence: _Positive
    after_audit_sequence: _Positive

    @model_validator(mode="after")
    def inside_original_cut(self) -> Self:
        if (
            self.after_outbox_sequence > self.cut.outbox_sequence
            or self.after_audit_sequence > self.cut.audit_sequence
        ):
            raise ValueError("the continuation must stay inside both original source cuts")
        return self


class RecoveryQueryV2(_Closed):
    limit: Annotated[int, Field(strict=True, ge=1, le=RECOVERY_PAGE_MAX)]
    cursor: RecoveryCursorV2 | None


class RecoveryObservationRowV2(_Closed):
    outbox_sequence: _Positive
    event_id: Sha256Hex
    audit_sequence: _Positive
    audit_row_hash: Sha256Hex
    audit_utc_ns: _Nat
    outbox_utc_ns: _Nat
    payload_sha256: Sha256Hex
    observation: _Observation

    @model_validator(mode="after")
    def original_payload_hash(self) -> Self:
        payload = encode_recovery_observation(self.observation, max_bytes=MAX_FRAME_BYTES)
        if hashlib.sha256(payload).hexdigest() != self.payload_sha256:
            raise ValueError("the native observation must retain its original payload hash")
        return self


class _Wire(_Closed):
    v: Literal[2]

    @field_validator("v", mode="before")
    @classmethod
    def native_version(cls, value: object) -> object:
        if type(value) is not int or value != RECOVERY_WIRE_VERSION:
            raise ValueError("native recovery wire version two is required")
        return value


class RecoveryReadRequestV2(_Wire):
    request_id: _RequestId
    verb: Literal["recovery.observations"]
    book: Literal["PAPER"]
    query: RecoveryQueryV2


class RecoveryReadReplyV2(_Wire):
    request_id: _RequestId
    verb: Literal["recovery.observations"]
    book: Literal["PAPER"]
    query: RecoveryQueryV2
    as_of_utc_ns: _Nat
    cut: RecoveryAuditCutV2
    rows: Annotated[tuple[RecoveryObservationRowV2, ...], Field(max_length=RECOVERY_PAGE_MAX)]
    next_cursor: RecoveryCursorV2 | None

    @model_validator(mode="after")
    def original_page(self) -> Self:
        if len(self.rows) > self.query.limit:
            raise ValueError("the publication page exceeds its requested resource limit")
        after = 0
        if self.query.cursor is not None:
            if self.cut != self.query.cursor.cut:
                raise ValueError("the publication page changed its original dual cut")
            after = self.query.cursor.after_outbox_sequence
        for row in self.rows:
            if (
                not after < row.outbox_sequence <= self.cut.outbox_sequence
                or row.audit_sequence > self.cut.audit_sequence
            ):
                raise ValueError("publication rows must retain original outbox order and cuts")
            after = row.outbox_sequence
        if self.next_cursor is not None and (
            not self.rows
            or self.next_cursor.cut != self.cut
            or self.next_cursor.after_outbox_sequence != self.rows[-1].outbox_sequence
            or self.next_cursor.after_audit_sequence != self.rows[-1].audit_sequence
        ):
            raise ValueError("the continuation must bind both original refs of the last row")
        return self


class RecoveryReadRefusedV2(_Wire):
    request_id: _RequestId | None
    verb: Literal["refused"]
    request_verb: Literal["recovery.observations"]
    book: Literal["PAPER"]
    code: PortalRefusalCode
    detail: Literal["SOURCE_UNAVAILABLE", "CURSOR_CHANGED", "LIMIT", "PEER_REFUSED", "BAD_REQUEST"]

    @model_validator(mode="after")
    def original_refusal_code(self) -> Self:
        expected = {
            "SOURCE_UNAVAILABLE": PortalRefusalCode.UNAVAILABLE,
            "CURSOR_CHANGED": PortalRefusalCode.UNAVAILABLE,
            "LIMIT": PortalRefusalCode.LIMIT,
            "PEER_REFUSED": PortalRefusalCode.PEER_REFUSED,
            "BAD_REQUEST": PortalRefusalCode.BAD_REQUEST,
        }
        if self.code is not expected[self.detail]:
            raise ValueError("the recovery refusal detail differs from its original code")
        return self


RecoveryReadResponseV2 = RecoveryReadReplyV2 | RecoveryReadRefusedV2
_REQUEST: Final = TypeAdapter(RecoveryReadRequestV2)
_REPLY: Final[TypeAdapter[RecoveryReadResponseV2]] = TypeAdapter(
    Annotated[RecoveryReadResponseV2, Field(discriminator="verb")]
)


def _pack(value: _Wire) -> bytes:
    # Python mode preserves original Decimal/enum facts for the one canonical encoder.
    body = canonical_bytes(value.model_dump(mode="python"))
    if not 0 < len(body) <= MAX_FRAME_BYTES:
        raise WireError("recovery frame size refused")
    return len(body).to_bytes(FRAME_HEADER_BYTES, "big") + body


def _decode[T: _Wire](frame: bytes, adapter: TypeAdapter[T]) -> T:
    if type(frame) is not bytes:
        raise WireError("recovery frame must be native bytes")
    size = frame_length(frame[:FRAME_HEADER_BYTES])
    body = frame[FRAME_HEADER_BYTES:]
    if len(body) != size:
        raise WireError("recovery frame length differs")
    try:
        if canonical_bytes(loads_strict(body)) != body:
            raise WireError("noncanonical recovery frame")
        result = adapter.validate_json(body, strict=True)
        if _pack(result) != frame:
            raise WireError("noncanonical recovery fields")
    except (CanonicalJsonError, ValidationError, ValueError, TypeError):
        raise WireError("invalid recovery read frame") from None
    else:
        return result


def encode_recovery_request(value: RecoveryReadRequestV2) -> bytes:
    return _pack(value)


def decode_recovery_request(frame: bytes) -> RecoveryReadRequestV2:
    return _decode(frame, _REQUEST)


def encode_recovery_reply(value: RecoveryReadResponseV2) -> bytes:
    return _pack(value)


def decode_recovery_reply(frame: bytes) -> RecoveryReadResponseV2:
    return _decode(frame, _REPLY)


def validate_recovery_response(
    request: RecoveryReadRequestV2, reply: RecoveryReadResponseV2
) -> None:
    if reply.request_id != request.request_id or (
        isinstance(reply, RecoveryReadReplyV2) and reply.query != request.query
    ):
        raise WireError("the recovery response belongs to another request")
