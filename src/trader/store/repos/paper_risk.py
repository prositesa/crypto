"""Closed combined PAPER publication event over the original paper.db audit.

The codec is DATA only. The actual one-writer publisher/replayer must verify its
native predecessor, risk records and original economic publication independently.
No venue transition, approval or durability is inferred from a parsed payload.
"""

from hashlib import sha256
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StrictInt, StrictStr, model_validator

from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.exec_journal import DispatchRecord
from trader_domain.risk_intent import RiskBook

PAPER_RISK_EVENT_KIND = "PAPER_RISK_PUBLICATION_V1"
Digest = Annotated[StrictStr, Field(pattern=r"^[0-9a-f]{64}$")]
SequenceNumber = Annotated[StrictInt, Field(ge=1)]


def _canonical_text(value: str) -> bytes:
    encoded = value.encode("ascii")
    if canonical_bytes(loads_strict(encoded)) != encoded:
        raise ValueError("PAPER_RISK_CANONICAL_BYTES_REQUIRED")
    return encoded


class PaperRiskEvent(BaseModel):
    """Exact original native publication references; never runtime authority."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    format: Literal["trader.paper-risk-publication.v1"]
    operation: Literal["GENESIS", "RISK", "ENTRY", "LIFECYCLE", "JOURNAL", "ECONOMIC"]
    parent_publication_id: Digest | None
    policy_sha256: Digest
    economic_event_id: Digest
    economic_audit_sequence: SequenceNumber
    economic_cut_sha256: Digest
    risk_codec: Literal["ROOT", "STEP", "UNCHANGED"]
    risk_json: StrictStr | None
    risk_payload_sha256: Digest | None
    risk_audit_sequences: tuple[SequenceNumber, ...]
    dispatch_previous_sha256: Digest | None
    dispatch_json: StrictStr | None
    effects: dict[StrictStr, object] = Field(max_length=0)

    @model_validator(mode="after")
    def closed_bindings(self) -> Self:
        genesis = self.operation == "GENESIS"
        if genesis != (self.parent_publication_id is None):
            raise ValueError("PAPER_RISK_PARENT_BINDING_REQUIRED")
        if genesis != (self.risk_codec == "ROOT"):
            raise ValueError("PAPER_RISK_GENESIS_CODEC_REQUIRED")
        if self.risk_codec == "UNCHANGED":
            if (
                self.risk_json is not None
                or self.risk_payload_sha256 is not None
                or self.risk_audit_sequences
            ):
                raise ValueError("PAPER_RISK_UNCHANGED_CANNOT_CARRY_MUTATION")
        elif (
            self.risk_json is None
            or sha256(_canonical_text(self.risk_json)).hexdigest() != self.risk_payload_sha256
        ):
            raise ValueError("PAPER_RISK_PAYLOAD_HASH_CHANGED")
        if tuple(sorted(set(self.risk_audit_sequences))) != self.risk_audit_sequences:
            raise ValueError("PAPER_RISK_RECORD_SEQUENCE_CHANGED")
        if self.dispatch_json is None:
            if self.dispatch_previous_sha256 is not None:
                raise ValueError("PAPER_RISK_DISPATCH_PREDECESSOR_WITHOUT_RECORD")
            if self.operation == "ENTRY":
                raise ValueError("PAPER_RISK_ENTRY_RECORD_REQUIRED")
        else:
            raw = _canonical_text(self.dispatch_json)
            record = DispatchRecord.from_body(loads_strict(raw))
            if record.scope.book is not RiskBook.PAPER or canonical_bytes(record.body()) != raw:
                raise ValueError("PAPER_RISK_ORIGINAL_PAPER_DISPATCH_REQUIRED")
            if genesis:
                raise ValueError("PAPER_RISK_GENESIS_CANNOT_DISPATCH")
        return self

    def to_bytes(self) -> bytes:
        if type(self) is not PaperRiskEvent:
            raise TypeError("PAPER_RISK_EXACT_EVENT_REQUIRED")
        checked = PaperRiskEvent.model_validate_json(self.model_dump_json(), strict=True)
        return canonical_bytes(checked.model_dump(mode="json"))

    @classmethod
    def from_bytes(cls, data: bytes) -> Self:
        value = cls.model_validate_json(data, strict=True)
        if value.to_bytes() != data:
            raise ValueError("PAPER_RISK_EVENT_CANONICAL_BYTES_REQUIRED")
        return value
