"""Closed promotion approval DATA and native frames; none grants LIVE authority.

The browser submits only an original proposal reference and its displayed hash.
The native portal/Core exchange owns its challenge and current device binding.
Only the Core issuer publishes PROMOTION_APPROVED_V1 after that exchange and FULL.
There is no HUMAN flag, generic admin action or approval inferred from a UID here.
"""

from __future__ import annotations

from typing import Annotated, Literal, Protocol, Self

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator

from trader_domain.canonical_json import canonical_bytes, canonical_sha256, loads_strict
from trader_domain.health_wire import FRAME_HEADER_BYTES, MAX_FRAME_BYTES, frame_length
from trader_domain.risk_intent import StrategyVersionId

Ref = Annotated[str, Field(strict=True, pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,199}$")]
Sha256 = Annotated[str, Field(strict=True, pattern=r"^[0-9a-f]{64}$")]
SessionId = Annotated[str, Field(strict=True, pattern=r"^[0-9a-f]{32}$")]
Count = Annotated[int, Field(strict=True, ge=0, le=(1 << 63) - 1)]
Sequence = Annotated[int, Field(strict=True, ge=1, le=(1 << 63) - 1)]
Target = Literal["OBSERVE", "PAPER", "SHADOW", "CONTROLLED_LIVE"]


class ApprovalWireError(ValueError):
    """A fixed refusal without request, nonce, device or other private text."""

    def __init__(self) -> None:
        super().__init__("PROMOTION_APPROVAL_DOCUMENT_REFUSED")


class ApprovalModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True, allow_inf_nan=False)

    def canonical_bytes(self) -> bytes:
        raw = canonical_bytes(self.model_dump(mode="python"))
        if not 0 < len(raw) <= MAX_FRAME_BYTES:
            raise ApprovalWireError
        return raw

    @classmethod
    def from_bytes(cls, raw: bytes) -> Self:
        if type(raw) is not bytes or not 0 < len(raw) <= MAX_FRAME_BYTES:
            raise ApprovalWireError
        try:
            document = loads_strict(raw)
            result = cls.model_validate_json(raw, strict=True)
            if canonical_bytes(document) != raw or result.canonical_bytes() != raw:
                raise ApprovalWireError
        except ValueError:
            raise ApprovalWireError from None
        return result


class ApprovalBinding(ApprovalModel):
    """The exact Core assessment and proposed effect the person is shown."""

    operation_id: Ref
    version_id: StrategyVersionId
    niche_id: Ref
    target: Target
    policy_ref: Ref
    policy_sha256: Sha256
    evidence_input_id: Ref
    evidence_sha256: Sha256
    expected_revision: Count
    expected_niche_revision: Count
    assessment_record_id: Ref
    assessment_audit_sequence: Sequence
    assessment_payload_sha256: Sha256


class ApprovalProposal(ApprovalModel):
    action: Literal["PROMOTION_APPROVAL_REQUESTED_V1"]
    artifact_id: Sha256
    binding: ApprovalBinding
    displayed_json: Annotated[str, Field(strict=True, min_length=1, max_length=MAX_FRAME_BYTES)]
    displayed_sha256: Sha256

    @model_validator(mode="after")
    def _display(self) -> Self:
        raw = self.displayed_json.encode("ascii")
        display = loads_strict(raw)
        if type(display) is not dict or canonical_bytes(display) != raw:
            raise ValueError("canonical Core display document required")
        if (
            canonical_bytes(display.get("binding")) != self.binding.canonical_bytes()
            or canonical_sha256(display) != self.displayed_sha256
            or canonical_sha256(
                {"binding": self.binding.model_dump(mode="python"), "displayed": display}
            )
            != self.artifact_id
        ):
            raise ValueError("original Core display and effect binding must agree")
        return self


class ApprovalIntent(ApprovalModel):
    """The entire browser command. No native admission field is accepted."""

    assessment_audit_sequence: Sequence
    assessment_payload_sha256: Sha256
    proposal_id: Sha256
    displayed_sha256: Sha256

    @property
    def body_sha256(self) -> str:
        return canonical_sha256(self.model_dump(mode="python"))


class ApprovalStart(ApprovalModel):
    action: Literal["promo.approve.start"]
    intent: ApprovalIntent


class ApprovalChallenge(ApprovalModel):
    action: Literal["promo.approve.challenge"]
    session_id: SessionId
    nonce: Annotated[Sha256, Field(repr=False)]
    intent_sha256: Sha256


class ApprovalConfirmation(ApprovalModel):
    """Native portal issuer response, built inside fresh paired POST admission."""

    action: Literal["promo.approve.confirm"]
    session_id: SessionId
    nonce: Annotated[Sha256, Field(repr=False)]
    intent_sha256: Sha256
    device_digest: Sha256
    method: Literal["POST"]


class ApprovalAdmissionRecord(ApprovalModel):
    """Original native issuer observations, never decoded from the browser body."""

    session_id: SessionId
    intent_sha256: Sha256
    peer_pid: Sequence
    peer_uid: Count
    peer_gid: Count
    device_digest: Sha256
    method: Literal["POST"]
    accepted_utc_ns: Count


class AdmittedPromotionRequest(Protocol):
    """Actual live native issuer access; no wire decoder creates this interface."""

    @property
    def intent(self) -> ApprovalIntent: ...

    @property
    def deadline_ns(self) -> int: ...

    def recheck(self) -> None: ...

    def observed(self) -> ApprovalAdmissionRecord: ...


class ApprovalArtifact(ApprovalModel):
    action: Literal["PROMOTION_APPROVED_V1"]
    artifact_id: Sha256
    proposal: ApprovalProposal
    admission: ApprovalAdmissionRecord

    @model_validator(mode="after")
    def _identity(self) -> Self:
        expected_intent = ApprovalIntent(
            assessment_audit_sequence=self.proposal.binding.assessment_audit_sequence,
            assessment_payload_sha256=self.proposal.binding.assessment_payload_sha256,
            proposal_id=self.proposal.artifact_id,
            displayed_sha256=self.proposal.displayed_sha256,
        )
        if self.admission.intent_sha256 != expected_intent.body_sha256:
            raise ValueError("native admission must bind this exact original displayed assessment")
        if self.artifact_id != canonical_sha256(
            {
                "proposal": self.proposal.model_dump(mode="python"),
                "admission": self.admission.model_dump(mode="python"),
            }
        ):
            raise ValueError("approval artifact must retain its original admission and proposal")
        return self


class ApprovalReceipt(ApprovalModel):
    artifact_id: Sha256
    audit_sequence: Sequence
    payload_sha256: Sha256


class ApprovalReply(ApprovalModel):
    action: Literal["promo.approve.result"]
    session_id: SessionId
    status: Literal["APPROVED", "HOLD", "REFUSED"]
    reason: Ref
    receipt: ApprovalReceipt | None

    @model_validator(mode="after")
    def _receipt(self) -> Self:
        if (self.status == "APPROVED") != (self.receipt is not None):
            raise ValueError("only a real committed approval has a receipt")
        return self


class ApprovalUnavailable(ApprovalModel):
    action: Literal["promo.approve.unavailable"]
    reason: Literal["ORIGINAL_OWNER_UNAVAILABLE"]


type ApprovalPacket = (
    ApprovalStart | ApprovalChallenge | ApprovalConfirmation | ApprovalReply | ApprovalUnavailable
)
_PACKETS = TypeAdapter[ApprovalPacket](Annotated[ApprovalPacket, Field(discriminator="action")])


def packet_bytes(packet: ApprovalPacket) -> bytes:
    raw = packet.canonical_bytes()
    return len(raw).to_bytes(FRAME_HEADER_BYTES, "big") + raw


def decode_packet(frame: bytes) -> ApprovalPacket:
    try:
        if type(frame) is not bytes:
            raise ApprovalWireError
        size = frame_length(frame[:FRAME_HEADER_BYTES])
        raw = frame[FRAME_HEADER_BYTES:]
        if len(raw) != size or canonical_bytes(loads_strict(raw)) != raw:
            raise ApprovalWireError
        packet = _PACKETS.validate_json(raw, strict=True)
        if packet.canonical_bytes() != raw:
            raise ApprovalWireError
    except ValueError:
        raise ApprovalWireError from None
    else:
        return packet
