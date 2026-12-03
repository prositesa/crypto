"""Closed read-only transport for original LearningCenter facts; no learning authority.

The native gate highwater is an integer over gate rows, not a global audit head/hash. Current
adaptation remains a separately captured observation. Original L0 models retain their own
numeric/enum codecs; the few L1-only record shapes have exact read projections below.
"""

from __future__ import annotations

from typing import Annotated, Final, Literal, Self, cast

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SerializerFunctionWrapHandler,
    StrictStr,
    StringConstraints,
    TypeAdapter,
    ValidationError,
    field_validator,
    model_serializer,
    model_validator,
)

from trader_domain.admin_wire import PortalRefusalCode
from trader_domain.canonical_json import CanonicalJsonError, canonical_bytes, loads_strict
from trader_domain.health_wire import FRAME_HEADER_BYTES, MAX_FRAME_BYTES, WireError, frame_length
from trader_domain.lab_vocab import Nanoseconds, Ref
from trader_domain.learn_adapt import (
    AdaptationSet,
    AdaptId,
    ChangeId,
    ChangeRecord,
    Proposal,
    RuleVersion,
)
from trader_domain.learn_admission import AdmissionScope, AdmissionVerdict
from trader_domain.learn_records import LearningRawDecimal
from trader_domain.learn_rollback import RollbackDecision
from trader_domain.learn_stage import PreRegistration, ProbationVerdict, Stage, StageState
from trader_domain.learn_vocab import ChangeKind, FreezeMode
from trader_domain.risk_records import Sha256Hex

LEARNING_PAGE_MAX: Final = 64
LEARNING_WIRE_VERSION: Final = 2
_Positive = Annotated[int, Field(strict=True, gt=0, le=2**63 - 1)]
_After = Sha256Hex | Literal[""]
_RequestId = Annotated[
    str, StringConstraints(strict=True, pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
]


class _Closed(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True, extra="forbid", allow_inf_nan=False)


class LearningQueryV2(_Closed):
    after_run_id: _After
    gate_audit_highwater: Nanoseconds | None
    limit: Annotated[int, Field(strict=True, ge=1, le=LEARNING_PAGE_MAX)]

    @model_validator(mode="after")
    def pinned_continuation(self) -> Self:
        if self.after_run_id and self.gate_audit_highwater is None:
            raise ValueError("a continuation retains its original gate highwater")
        return self


class LearningAuditRefV2(_Closed):
    sequence: _Positive
    row_hash: Sha256Hex
    utc_ns: Nanoseconds
    database_name: Literal["core.db"]


class LearningInputRefV2(_Closed):
    input_id: Ref
    source_event_id: Ref | None
    source_sha256: Sha256Hex | None
    original_refs: tuple[Ref, ...] | None
    audit: LearningAuditRefV2


class LearningEvidenceRefV2(_Closed):
    stage: Ref
    source: Ref
    evidence_sha256: Sha256Hex
    verdict_sha256: Sha256Hex
    reason_codes: tuple[Ref, ...]


class LearningEpochBudgetV2(_Closed):
    alpha: LearningRawDecimal
    tests: Nanoseconds
    discoveries: Nanoseconds


class LearningEpochV2(_Closed):
    lineage_id: Ref
    start_ns: Nanoseconds
    end_ns: Nanoseconds
    budget: LearningEpochBudgetV2
    pending_run_id: Sha256Hex | None


class LearningPendingActionV2(_Closed):
    input_id: Ref
    source_event_id: Ref
    source_sha256: Sha256Hex
    recorded_ns: Nanoseconds
    decision: RollbackDecision


class LearningHumanPinV2(_Closed):
    scope: AdmissionScope
    until_ns: Nanoseconds


class LearningAdaptControlV2(_Closed):
    freeze: FreezeMode | None
    baseline_set_id: AdaptId | None
    safe_holds: tuple[Ref, ...]
    pins: tuple[LearningHumanPinV2, ...]

    @model_validator(mode="after")
    def ordered_holds(self) -> Self:
        if self.safe_holds != tuple(sorted(set(self.safe_holds))):
            raise ValueError("original safe-hold causes are unique and ordered")
        return self


class LearningHumanCommandV2(_Closed):
    command_id: Ref
    rationale: Annotated[StrictStr, Field(min_length=1)]
    target_set_id: AdaptId | None
    confirmation_ref: Ref | None
    change_ref: Ref | None


class LearningGateRefV2(_Closed):
    run_id: Sha256Hex
    revision: _Positive
    state_hash: Sha256Hex


_EVENT_BASE: Final = {"event_id", "sequence", "kind", "control"}
_HUMAN_META: Final = {"authorization_audit_seq", "human_request"}
_HUMAN_KINDS: Final = {"FREEZE", "RESTORE", "UNDO"}


class LearningAdaptEventBodyV2(_Closed):
    event_id: ChangeId
    sequence: _Positive
    kind: ChangeKind | Literal["GENESIS"]
    control: LearningAdaptControlV2
    operation_id: Ref | None = None
    manifest_hash: Sha256Hex | None = None
    after_config_version: _Positive | None = None
    gate: LearningGateRefV2 | None = None
    proposal: Proposal | None = None
    change: ChangeRecord | None = None
    scope: AdmissionScope | None = None
    before_set_id: AdaptId | None = None
    after_set_id: AdaptId | None = None
    command: LearningHumanCommandV2 | None = None

    @model_validator(mode="after")
    def original_shape(self) -> Self:
        if self.change is not None:
            required = _EVENT_BASE | {
                "gate",
                "proposal",
                "change",
                "scope",
                "before_set_id",
                "after_set_id",
                "after_config_version",
            }
            if self.kind != self.change.kind:
                raise ValueError("the event retains the original change kind")
        elif self.kind == "GENESIS":
            required = _EVENT_BASE | {"manifest_hash", "after_config_version"}
            if "operation_id" in self.model_fields_set:
                required = required | {"operation_id"}
        elif self.kind == "SAFE_HOLD":
            required = _EVENT_BASE
        elif self.kind in _HUMAN_KINDS:
            required = _EVENT_BASE | {"command"}
            if self.kind != "FREEZE":
                required = required | {"after_config_version"}
        else:
            raise ValueError("the original adaptation event shape is unavailable")
        if self.model_fields_set - _HUMAN_META != required or any(
            getattr(self, name) is None for name in required
        ):
            raise ValueError("the event retains every original field and no unknown field")
        return self

    @model_serializer(mode="wrap")
    def original_fields(self, handler: SerializerFunctionWrapHandler) -> dict[str, object]:
        values = cast("dict[str, object]", handler(self))
        return {name: value for name, value in values.items() if name in self.model_fields_set}


class LearningHumanRequestV2(_Closed):
    event: LearningAdaptEventBodyV2
    target_set_id: AdaptId | None


class LearningAdaptEventV2(LearningAdaptEventBodyV2):
    authorization_audit_seq: _Positive | None = None
    human_request: LearningHumanRequestV2 | None = None

    @model_validator(mode="after")
    def original_human_binding(self) -> Self:
        provided = self.model_fields_set & _HUMAN_META
        if self.kind in _HUMAN_KINDS:
            if (
                provided != _HUMAN_META
                or self.human_request is None
                or self.authorization_audit_seq is None
            ):
                raise ValueError("the original human command audit join is unavailable")
            original = {
                name: value
                for name, value in self.model_dump(mode="json").items()
                if name not in _HUMAN_META
            }
            if self.human_request.event.model_dump(mode="json") != original:
                raise ValueError("the original human request differs from the event")
        elif provided:
            raise ValueError("this event has no original human command join")
        return self


class LearningAdaptSnapshotV2(_Closed):
    manifest: AdaptationSet | None
    config_version: Nanoseconds
    event_sequence: Nanoseconds
    # Source event_json bytes become this closed original object, not opaque JSON text.
    event_json: LearningAdaptEventV2 | None
    rule_versions: tuple[RuleVersion, ...]

    @model_validator(mode="after")
    def exact_event_sequence(self) -> Self:
        if (self.event_json is None and self.event_sequence != 0) or (
            self.event_json is not None and self.event_json.sequence != self.event_sequence
        ):
            raise ValueError("the original event sequence differs")
        return self


class LearningRunV2(_Closed):
    run_id: Sha256Hex
    revision: _Positive
    proposal_id: Ref | None
    lineage_id: Ref | None
    variant_ref: Ref | None
    stage: Stage | Ref | None
    status: Ref | None
    before_sha256: Sha256Hex | None
    stage_state: StageState | None
    audit: LearningAuditRefV2
    preregistration: PreRegistration | None
    prereg_sha256: Sha256Hex | None
    policy_sha256: Sha256Hex | None
    entry_sha256: Sha256Hex | None
    operation_id: Ref | None
    result_sha256: Sha256Hex | None
    input_refs: tuple[LearningInputRefV2, ...]
    evidence_refs: tuple[LearningEvidenceRefV2, ...] | None
    epoch: LearningEpochV2 | None
    epoch_key: Ref | None
    epoch_revision: _Positive | None
    epoch_audit: LearningAuditRefV2 | None
    window_close_ns: Nanoseconds | None
    pending_actions: tuple[LearningPendingActionV2, ...] | None
    probation: ProbationVerdict | None
    rollback: RollbackDecision | None
    admission: AdmissionVerdict | None
    original_reason_codes: tuple[Ref, ...]
    missing_reasons: tuple[Ref, ...]
    autopsy_ref: None
    autopsy_reason: Literal["EXACT_AUTOPSY_JOIN_UNAVAILABLE"]


class LearningPageV2(_Closed):
    runs: Annotated[tuple[LearningRunV2, ...], Field(max_length=LEARNING_PAGE_MAX)]
    next_cursor: _After
    has_more: bool
    scanned_count: Nanoseconds
    gate_audit_highwater: Nanoseconds
    captured_core_utc_ns: Nanoseconds
    adaptation_current: LearningAdaptSnapshotV2 | None
    adaptation_current_pointer_audit: LearningAuditRefV2 | None
    adaptation_current_control_event_audit: LearningAuditRefV2 | None
    missing_reasons: tuple[Ref, ...]
    source_payload_bytes: Nanoseconds
    row_payload_budget_bytes: Nanoseconds
    page_payload_budget_bytes: Nanoseconds

    @model_validator(mode="after")
    def original_page(self) -> Self:
        names = tuple(row.run_id for row in self.runs)
        if names != tuple(sorted(set(names))) or self.scanned_count != len(self.runs):
            raise ValueError("the original page retains run order and scanned count")
        if self.runs and self.next_cursor != self.runs[-1].run_id:
            raise ValueError("the original continuation differs from the last returned run")
        for row in self.runs:
            audits = (row.audit, row.epoch_audit, *(item.audit for item in row.input_refs))
            if any(
                audit is not None and audit.sequence > self.gate_audit_highwater for audit in audits
            ):
                raise ValueError("the historical gate facts exceed their original highwater")
        if self.source_payload_bytes > self.page_payload_budget_bytes:
            raise ValueError("the native page exceeds its source allocation")
        return self


class _Wire(_Closed):
    v: Literal[2]

    @field_validator("v", mode="before")
    @classmethod
    def native_version(cls, value: object) -> object:
        if type(value) is not int or value != LEARNING_WIRE_VERSION:
            raise ValueError("native learning wire version two is required")
        return value


class LearningReadRequestV2(_Wire):
    request_id: _RequestId
    verb: Literal["learn.status"]
    query: LearningQueryV2


class LearningReadReplyV2(_Wire):
    request_id: _RequestId
    verb: Literal["learn.status"]
    query: LearningQueryV2
    page: LearningPageV2

    @model_validator(mode="after")
    def original_query(self) -> Self:
        if len(self.page.runs) > self.query.limit or any(
            row.run_id <= self.query.after_run_id for row in self.page.runs
        ):
            raise ValueError("the reply differs from the original bounded query")
        if self.query.gate_audit_highwater is not None and (
            self.page.gate_audit_highwater != self.query.gate_audit_highwater
        ):
            raise ValueError("the reply changed its historical gate highwater")
        if not self.page.runs and self.page.next_cursor != self.query.after_run_id:
            raise ValueError("the empty source page changed its original cursor")
        if self.page.has_more and self.page.next_cursor <= self.query.after_run_id:
            raise ValueError("the native source continuation made no progress")
        return self


class LearningReadRefusedV2(_Wire):
    request_id: _RequestId | None
    verb: Literal["refused"]
    code: PortalRefusalCode
    detail: Literal["PEER_REFUSED", "SOURCE_UNAVAILABLE", "LIMIT", "BAD_REQUEST"]


LearningReadResponseV2 = LearningReadReplyV2 | LearningReadRefusedV2
_REQUEST: Final = TypeAdapter(LearningReadRequestV2)
_REPLY: Final[TypeAdapter[LearningReadResponseV2]] = TypeAdapter(
    Annotated[LearningReadResponseV2, Field(discriminator="verb")]
)


def _pack(value: _Wire) -> bytes:
    body = canonical_bytes(value.model_dump(mode="json"))
    if not 0 < len(body) <= MAX_FRAME_BYTES:
        raise WireError("learning frame size refused")
    return len(body).to_bytes(FRAME_HEADER_BYTES, "big") + body


def _decode[T: _Wire](frame: bytes, adapter: TypeAdapter[T]) -> T:
    size = frame_length(frame[:FRAME_HEADER_BYTES])
    body = frame[FRAME_HEADER_BYTES:]
    if len(body) != size:
        raise WireError("learning frame length differs")
    try:
        if canonical_bytes(loads_strict(body)) != body:
            raise WireError("noncanonical learning frame")
        result = adapter.validate_json(body, strict=True)
        if _pack(result) != frame:
            raise WireError("noncanonical learning fields")
    except (CanonicalJsonError, ValidationError, ValueError, TypeError):
        raise WireError("invalid learning read frame") from None
    else:
        return result


def encode_learning_request(value: LearningReadRequestV2) -> bytes:
    return _pack(value)


def decode_learning_request(frame: bytes) -> LearningReadRequestV2:
    return _decode(frame, _REQUEST)


def encode_learning_reply(value: LearningReadResponseV2) -> bytes:
    return _pack(value)


def decode_learning_reply(frame: bytes) -> LearningReadResponseV2:
    return _decode(frame, _REPLY)


def validate_learning_response(
    request: LearningReadRequestV2, reply: LearningReadResponseV2
) -> None:
    if reply.request_id != request.request_id or (
        isinstance(reply, LearningReadReplyV2) and reply.query != request.query
    ):
        raise WireError("the learning response belongs to another request")
