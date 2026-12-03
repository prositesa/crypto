"""Closed normal-review receipt on the existing Core AuditLog.

This is intake/prepare DATA, not an execution ACK or a second repository. The
real original Writer must resolve every Core/source reference and append these
bytes with its actual state/pending effects in the same FULL transaction.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from trader_domain.brain_ids import EvidenceRef, RequestId, Sha256Hex
from trader_domain.brain_management import ManagementScopeV1, ManagementTradeRef, ManagementVersion
from trader_domain.canonical_json import canonical_bytes, content_id, loads_strict
from trader_domain.management_horizon import ManagementOperationHorizonV1

INTAKE_ACTION = "execution.management-review-intake.v1"
INTAKE_PREFIX = "execution.management-review-intake."


def _absent(value: object) -> bool:
    return value is None


class IntakeDisposition(StrEnum):
    """A committed intake is never a venue fill or verified protection."""

    COMMITTED = "COMMITTED"
    HELD = "HELD"
    STUDY_PENDING = "STUDY_PENDING"


class IntakeHold(StrEnum):
    NONE = "NONE"
    NO_ANSWER = "NO_ANSWER"
    ORIGINAL_HORIZON_UNKNOWN = "ORIGINAL_HORIZON_UNKNOWN"
    ORIGINAL_HORIZON_EXPIRED = "ORIGINAL_HORIZON_EXPIRED"
    SOURCE_UNKNOWN = "SOURCE_UNKNOWN"
    EVIDENCE_UNKNOWN = "EVIDENCE_UNKNOWN"
    STATE_CHANGED = "STATE_CHANGED"
    STUDY_PRODUCER_UNKNOWN = "STUDY_PRODUCER_UNKNOWN"
    ACTION_REFUSED = "ACTION_REFUSED"


class _Closed(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True, extra="forbid", hide_input_in_errors=True)


class ManagementReviewIntakePosition(_Closed):
    trade_ref: ManagementTradeRef
    state_ver: ManagementVersion
    disposition: IntakeDisposition
    hold: IntakeHold
    before_record_ref: EvidenceRef | None
    after_record_ref: EvidenceRef | None
    pending_ids: tuple[EvidenceRef, ...]
    study_pending_ref: EvidenceRef | None = None

    @model_validator(mode="after")
    def _outcome(self) -> Self:
        if len(set(self.pending_ids)) != len(self.pending_ids):
            raise ValueError("intake references each actual pending command once")
        if self.disposition is IntakeDisposition.HELD:
            if (
                self.hold is IntakeHold.NONE
                or self.pending_ids
                or self.study_pending_ref is not None
            ):
                raise ValueError("HELD has an explicit reason and no invented effect/study")
            if self.after_record_ref is not None:
                raise ValueError("HELD does not claim a new management record")
        elif self.before_record_ref is None or self.after_record_ref is None:
            raise ValueError("a committed intake binds actual before/after Core records")
        elif self.hold is not IntakeHold.NONE:
            raise ValueError("committed intake cannot hide a missing source")
        if self.disposition is IntakeDisposition.STUDY_PENDING:
            if self.study_pending_ref is None or self.pending_ids:
                raise ValueError("study intake needs its actual same-FULL study pending reference")
        elif self.study_pending_ref is not None:
            raise ValueError("only the actual study lifecycle may carry a study pending reference")
        return self


class ManagementReviewIntakeReceipt(_Closed):
    """Original normalized identities and actual same-FULL outcomes, no raw output."""

    v: Literal[1] = 1
    delivery_ref: EvidenceRef
    request_id: RequestId
    request_record_hash: Sha256Hex
    dispatch_record_hash: Sha256Hex
    invocation_record_hash: Sha256Hex
    result_record_hash: Sha256Hex
    scope: ManagementScopeV1
    operation_horizon: Annotated[ManagementOperationHorizonV1 | None, Field(exclude_if=_absent)] = (
        None
    )
    positions: tuple[ManagementReviewIntakePosition, ...]

    @field_validator("v", mode="before")
    @classmethod
    def _version(cls, value: object) -> object:
        if type(value) is not int or value != 1:
            raise ValueError("native management intake version1 required")
        return value

    @model_validator(mode="after")
    def _bindings(self) -> Self:
        if self.delivery_ref != content_id(
            "rvd_",
            {
                "request_record_hash": self.request_record_hash,
                "result_record_hash": self.result_record_hash,
            },
        ):
            raise ValueError("intake requires the original normalized RVD identity")
        versions = {row.trade_ref: row.state_ver for row in self.scope.positions}
        if tuple(row.trade_ref for row in self.positions) != tuple(sorted(versions)):
            raise ValueError("intake outcomes preserve every scope position exactly once")
        if any(row.state_ver != versions[row.trade_ref] for row in self.positions):
            raise ValueError("intake preserves the original scope versions")
        horizon = self.operation_horizon
        if horizon is None:
            if any(row.disposition is not IntakeDisposition.HELD for row in self.positions):
                raise ValueError("an unknown original horizon cannot prepare an effect")
        elif (
            horizon.original_request_ref != self.scope.original_request_ref
            or horizon.deadline_utc_ns != self.scope.deadline_utc_ns
        ):
            raise ValueError("intake cannot replace the original operation horizon")
        return self


def management_review_intake_bytes(receipt: ManagementReviewIntakeReceipt) -> bytes:
    if type(receipt) is not ManagementReviewIntakeReceipt:
        raise TypeError("native normal-review intake receipt required")
    return canonical_bytes(receipt.model_dump(mode="json"))


def management_review_intake_from_bytes(raw: bytes) -> ManagementReviewIntakeReceipt:
    if type(raw) is not bytes:
        raise TypeError("immutable normal-review receipt bytes required")
    value = loads_strict(raw)
    if canonical_bytes(value) != raw:
        raise ValueError("canonical normal-review receipt required")
    receipt = ManagementReviewIntakeReceipt.model_validate_json(raw, strict=True)
    if management_review_intake_bytes(receipt) != raw:
        raise ValueError("normal-review receipt forbids coercion or missing/default fields")
    return receipt
