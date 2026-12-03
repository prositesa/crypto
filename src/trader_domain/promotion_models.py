"""Strict durable PromotionDesk DATA; references are never gate or HUMAN authority.

The repository loads each source from its original Core audit row. The desk must
decode that owner's actual document and judge it; a SourceReference grants nothing.
"""

from __future__ import annotations

from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictInt,
    StrictStr,
    TypeAdapter,
    model_validator,
)

from trader_domain.canonical_json import canonical_bytes, canonical_sha256, content_id, loads_strict
from trader_domain.lab_retune_grid import RETUNE_GRID_POLICY
from trader_domain.lab_vocab import Ref as LearnRef
from trader_domain.learn_monitor import MonitorObservation, PendingGateAction
from trader_domain.learn_monitor_policy import MonitorPolicyPacket
from trader_domain.promo_alloc import AllocPolicy
from trader_domain.promo_criteria import Gate
from trader_domain.promo_desk import DeskVerdict, EvaluationTrigger
from trader_domain.promo_gate import RowOutcome
from trader_domain.promo_pin import DemotionPin, PolicyValue
from trader_domain.promo_stage import LIVE_TIERS, LiveSubState, Stage
from trader_domain.risk_intent import StrategyVersionId

MAX_DOCUMENT_BYTES = 262_144
MAX_CANDIDATES = RETUNE_GRID_POLICY.max_candidates
MAX_PARTICIPANTS = 2 * MAX_CANDIDATES + 1  # Requested and original niche rosters plus incumbent.
MAX_CRITERIA = 128
MAX_PINS = 32
MAX_POLICY_VALUES = 256
INT64_MAX = (1 << 63) - 1
Ref = Annotated[StrictStr, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,199}$")]
Sha256 = Annotated[StrictStr, Field(pattern=r"^[0-9a-f]{64}$")]
Count = Annotated[StrictInt, Field(ge=0, le=INT64_MAX)]
Sequence = Annotated[StrictInt, Field(ge=1, le=INT64_MAX)]
Share = Annotated[Decimal, Field(ge=0, le=1, allow_inf_nan=False)]
_PLAIN_REFERENCE = TypeAdapter(Ref)
_NativeEvidenceRef = Annotated[StrictStr, Field(min_length=1, max_length=200)]
_NATIVE_EVIDENCE_REFERENCE = TypeAdapter(_NativeEvidenceRef)
_STRATEGY_REFERENCE: TypeAdapter[str] = TypeAdapter(Ref | StrategyVersionId)


class PromotionModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True, allow_inf_nan=False)

    def canonical_bytes(self) -> bytes:
        raw = canonical_bytes(self.model_dump(mode="python"))
        if len(raw) > MAX_DOCUMENT_BYTES:
            raise ValueError("PROMOTION_DOCUMENT_TOO_LARGE")
        return raw

    def digest(self) -> str:
        return canonical_sha256(self.model_dump(mode="python"))

    @classmethod
    def from_bytes(cls, raw: bytes) -> Self:
        if type(raw) is not bytes or not 0 < len(raw) <= MAX_DOCUMENT_BYTES:
            raise ValueError("PROMOTION_DOCUMENT_BYTES_REFUSED")
        decoded = loads_strict(raw)
        if type(decoded) is not dict or canonical_bytes(decoded) != raw:
            raise ValueError("PROMOTION_DOCUMENT_CANONICAL_REQUIRED")
        result = cls.model_validate_json(raw, strict=True)
        if result.canonical_bytes() != raw:
            raise ValueError("PROMOTION_DOCUMENT_ROUNDTRIP_REFUSED")
        return result


class SourceKind(StrEnum):
    FAMILY = "FAMILY"
    STRATEGY = "STRATEGY"
    POLICY = "POLICY"
    LAB_GATE = "LAB_GATE"
    PAPER_GATE = "PAPER_GATE"
    OBSERVE = "OBSERVE"
    OBSERVE_READINESS = "OBSERVE_READINESS"
    SHADOW = "SHADOW"
    RISK = "RISK"
    LIVE_AUTHORITY = "LIVE_AUTHORITY"
    HUMAN_APPROVAL = "HUMAN_APPROVAL"
    MONITOR = "MONITOR"
    EVAL_INTERVAL = "EVAL_INTERVAL"


# One original registration and PAPER artifact per whole-cohort member, plus
# the bounded shared/current owner coordinates. The roster is never truncated.
MAX_SOURCES = 2 * MAX_CANDIDATES + len(SourceKind)


class SourceReference(PromotionModel):
    kind: SourceKind
    artifact_id: Ref | StrategyVersionId | _NativeEvidenceRef
    audit_sequence: Sequence
    payload_sha256: Sha256

    @model_validator(mode="after")
    def _artifact(self) -> Self:
        if self.kind in (SourceKind.PAPER_GATE, SourceKind.OBSERVE, SourceKind.SHADOW):
            # Original P13 artifact IDs are opaque bounded strings, including
            # native @/#/slash coordinates. This does not relax generic refs.
            _NATIVE_EVIDENCE_REFERENCE.validate_python(self.artifact_id, strict=True)
        elif self.kind is SourceKind.STRATEGY:
            _STRATEGY_REFERENCE.validate_python(self.artifact_id, strict=True)
        else:
            _PLAIN_REFERENCE.validate_python(self.artifact_id, strict=True)
        return self


class SourceDocument(PromotionModel):
    """Original verified audit document; decoded by the owning desk adapter."""

    reference: SourceReference
    action: Ref
    actor: Ref
    payload_json: StrictStr

    @model_validator(mode="after")
    def _original(self) -> Self:
        raw = self.payload_json.encode("ascii")
        if len(raw) > MAX_DOCUMENT_BYTES:
            raise ValueError("PROMOTION_SOURCE_TOO_LARGE")
        decoded = loads_strict(raw)
        if type(decoded) is not dict or canonical_bytes(decoded) != raw:
            raise ValueError("PROMOTION_SOURCE_CANONICAL_REQUIRED")
        if canonical_sha256(decoded) != self.reference.payload_sha256:
            raise ValueError("PROMOTION_SOURCE_HASH_MISMATCH")
        return self


class AllocationPolicy(PromotionModel):
    controlled_live_cap: Share
    full_live_cap: Share
    champion_share: Share
    max_concurrent_challengers: Sequence

    @classmethod
    def of(cls, policy: AllocPolicy) -> Self:
        return cls(
            controlled_live_cap=policy.controlled_live_cap,
            full_live_cap=policy.full_live_cap,
            champion_share=policy.champion_share,
            max_concurrent_challengers=policy.max_concurrent_challengers,
        )

    def native(self) -> AllocPolicy:
        return AllocPolicy(
            self.controlled_live_cap,
            self.full_live_cap,
            self.champion_share,
            self.max_concurrent_challengers,
        )

    @model_validator(mode="after")
    def _policy(self) -> Self:
        self.native()
        return self


class PolicyEntry(PromotionModel):
    """Preserve the native Decimal/int/bool/text distinction across strict JSON."""

    key: Ref
    kind: Literal["DECIMAL", "INT", "BOOL", "TEXT"]
    value: StrictStr | StrictInt | StrictBool

    @classmethod
    def of(cls, key: str, value: PolicyValue) -> Self:
        kind: Literal["DECIMAL", "INT", "BOOL", "TEXT"]
        encoded: str | int | bool
        if type(value) is Decimal:
            kind, encoded = "DECIMAL", canonical_bytes(value).decode("ascii")[1:-1]
        elif type(value) is bool:
            kind, encoded = "BOOL", value
        elif type(value) is int:
            kind, encoded = "INT", value
        elif isinstance(value, str):
            kind, encoded = "TEXT", value
        else:
            raise TypeError("PROMOTION_POLICY_VALUE_TYPE_REFUSED")
        return cls(key=key, kind=kind, value=encoded)

    def native(self) -> PolicyValue:
        value = self.value
        if self.kind == "DECIMAL" and type(value) is str:
            result = Decimal(value)
            if not result.is_finite() or canonical_bytes(result) != canonical_bytes(value):
                raise ValueError("PROMOTION_PIN_DECIMAL_REFUSED")
            return result
        if self.kind == "INT" and type(value) is int:
            return value
        if self.kind == "BOOL" and type(value) is bool:
            return value
        if self.kind == "TEXT" and type(value) is str:
            return value
        raise ValueError("PROMOTION_PIN_TYPE_REFUSED")


class PolicyPin(PromotionModel):
    policy_ref: Ref
    values: Annotated[tuple[PolicyEntry, ...], Field(max_length=MAX_POLICY_VALUES)]
    demoted_at_ns: Count
    horizon_ns: Count

    @classmethod
    def of(cls, pin: DemotionPin) -> Self:
        return cls(
            policy_ref=pin.policy_ref,
            values=tuple(PolicyEntry.of(key, pin.values[key]) for key in sorted(pin.values)),
            demoted_at_ns=pin.demoted_at_ns,
            horizon_ns=pin.horizon_ns,
        )

    def native(self) -> DemotionPin:
        return DemotionPin(
            self.policy_ref,
            {entry.key: entry.native() for entry in self.values},
            self.demoted_at_ns,
            self.horizon_ns,
        )

    @property
    def pin_id(self) -> str:
        return content_id("dmp_", self.model_dump(mode="python"))

    @model_validator(mode="after")
    def _pin(self) -> Self:
        keys = tuple(entry.key for entry in self.values)
        if keys != tuple(sorted(set(keys))):
            raise ValueError("PROMOTION_PIN_KEYS_REFUSED")
        self.native()
        return self


class CoreAuditOwnerSource(PromotionModel):
    kind: Literal["CORE_AUDIT"] = "CORE_AUDIT"
    reference: SourceReference


class NativeOwnerSource(PromotionModel):
    """An original native receipt; its coordinate is never invented as a Core audit row."""

    kind: Literal["NATIVE_OWNER"] = "NATIVE_OWNER"
    namespace: StrictStr
    source_kind: StrictStr
    receipt_json: StrictStr
    receipt_sha256: Sha256

    @model_validator(mode="after")
    def _receipt(self) -> Self:
        if not self.namespace or not self.source_kind:
            raise ValueError("PROMOTION_NATIVE_OWNER_COORDINATE_REQUIRED")
        raw = self.receipt_json.encode("ascii")
        if not 0 < len(raw) <= MAX_DOCUMENT_BYTES:
            raise ValueError("PROMOTION_NATIVE_RECEIPT_SIZE_REFUSED")
        decoded = loads_strict(raw)
        if type(decoded) is not dict or canonical_bytes(decoded) != raw:
            raise ValueError("PROMOTION_NATIVE_RECEIPT_CANONICAL_REQUIRED")
        if canonical_sha256(decoded) != self.receipt_sha256:
            raise ValueError("PROMOTION_NATIVE_RECEIPT_HASH_MISMATCH")
        return self


class PromotionMonitorRegistration(PromotionModel):
    """Actual published PROMOTE and owner-published effective monitor policy DATA."""

    operation_id: Ref
    promotion_operation_id: Ref
    promotion_input_id: Ref
    prm_record_id: Ref
    version_id: StrategyVersionId
    niche_id: Ref
    promotion_policy_ref: Ref
    registered_version_revision: Sequence
    registered_niche_revision: Sequence
    audit_sequence: Sequence
    payload_sha256: Sha256
    audit_record_hash: Sha256
    promoted_utc_ns: Count
    policy_packet: MonitorPolicyPacket
    pins: Annotated[tuple[PolicyPin, ...], Field(max_length=MAX_PINS)]


class PromotionPendingEffect(PromotionModel):
    """Exact native action and original operations; no state write is an effect ACK."""

    monitor_operation_id: Ref
    registration_operation_id: Ref
    policy_packet_sha256: Sha256
    source: CoreAuditOwnerSource | NativeOwnerSource
    action: PendingGateAction


class PromotionMonitorMetadata(PromotionModel):
    operation: Literal["REGISTER", "OBSERVE", "ACK"]
    missing_owners: Annotated[tuple[LearnRef, ...], Field(max_length=MAX_SOURCES)] = ()
    policy_packet: MonitorPolicyPacket | None = Field(default=None, exclude_if=lambda v: v is None)
    observation: MonitorObservation | None = Field(default=None, exclude_if=lambda v: v is None)
    source: CoreAuditOwnerSource | NativeOwnerSource | None = Field(
        default=None, exclude_if=lambda v: v is None
    )

    @model_validator(mode="after")
    def _missing(self) -> Self:
        if self.missing_owners != tuple(sorted(set(self.missing_owners))):
            raise ValueError("PROMOTION_MONITOR_MISSING_OWNERS_REFUSED")
        if (self.observation is None) != (self.source is None):
            raise ValueError("PROMOTION_MONITOR_ORIGINAL_SOURCE_REQUIRED")
        return self


class PromotionState(PromotionModel):
    version_id: StrategyVersionId
    niche_id: Ref
    stage: Stage
    stage_entered_ns: Count
    policy_ref: Ref
    # New zero-order LAB/OBSERVE assignments use explicit absence. PAPER/SHADOW's
    # relative book factor is independent of any account-budget cap. Existing
    # records keep their exact supplied values and canonical member set.
    allocation_applied: Share | None
    alloc_policy_in_force: AllocationPolicy | None
    persistence_count: Count = 0
    previous_counted_ns: Count | None = None
    last_demotion_ns: Count | None = None
    sub_state: LiveSubState | None = None
    pins: Annotated[tuple[PolicyPin, ...], Field(max_length=MAX_PINS)] = ()
    monitor_registration: PromotionMonitorRegistration | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    pending_effects: tuple[PromotionPendingEffect, ...] = Field(
        default=(), exclude_if=lambda value: not value
    )

    @model_validator(mode="after")
    def _state(self) -> Self:
        if self.stage not in LIVE_TIERS and self.sub_state is not None:
            raise ValueError("PROMOTION_NONLIVE_SUBSTATE_REFUSED")
        if self.stage in LIVE_TIERS and self.sub_state is None:
            raise ValueError("PROMOTION_LIVE_SUBSTATE_REQUIRED")
        if self.stage in LIVE_TIERS and (
            self.allocation_applied is None or self.alloc_policy_in_force is None
        ):
            raise ValueError("PROMOTION_LIVE_ALLOCATION_REQUIRED")
        if self.last_demotion_ns is not None and self.last_demotion_ns < max(
            (pin.demoted_at_ns for pin in self.pins), default=0
        ):
            raise ValueError("PROMOTION_LAST_DEMOTION_MISMATCH")
        registration = self.monitor_registration
        if registration is not None and (registration.version_id, registration.niche_id) != (
            self.version_id,
            self.niche_id,
        ):
            raise ValueError("PROMOTION_MONITOR_REGISTRATION_IDENTITY_MISMATCH")
        inputs = tuple(item.action.input_id for item in self.pending_effects)
        if len(set(inputs)) != len(inputs):
            raise ValueError("PROMOTION_MONITOR_PENDING_INPUT_REPEATED")
        return self


class PromotionNiche(PromotionModel):
    niche_id: Ref
    champion_id: StrategyVersionId | None = None
    challenger_ids: Annotated[tuple[StrategyVersionId, ...], Field(max_length=MAX_CANDIDATES)] = ()

    @model_validator(mode="after")
    def _roster(self) -> Self:
        if self.challenger_ids != tuple(sorted(set(self.challenger_ids))):
            raise ValueError("PROMOTION_CHALLENGER_ROSTER_REFUSED")
        if self.champion_id is not None and self.champion_id in self.challenger_ids:
            raise ValueError("PROMOTION_CHAMPION_IS_CHALLENGER")
        return self


class PromotionInput(PromotionModel):
    version_id: StrategyVersionId
    niche_id: Ref
    trigger: EvaluationTrigger
    gate: Gate
    policy_ref: Ref
    recorded_ns: Count
    family_id: Ref
    candidate_ids: Annotated[
        tuple[StrategyVersionId, ...], Field(min_length=1, max_length=MAX_CANDIDATES)
    ]
    sources: Annotated[tuple[SourceReference, ...], Field(min_length=1, max_length=MAX_SOURCES)]

    @model_validator(mode="after")
    def _sources(self) -> Self:
        if self.candidate_ids != tuple(sorted(set(self.candidate_ids))):
            raise ValueError("PROMOTION_CANDIDATE_ROSTER_REFUSED")
        if self.version_id not in self.candidate_ids:
            raise ValueError("PROMOTION_CANDIDATE_NOT_REGISTERED")
        families = tuple(source for source in self.sources if source.kind is SourceKind.FAMILY)
        if len(families) != 1 or families[0].artifact_id != self.family_id:
            raise ValueError("PROMOTION_ORIGINAL_FAMILY_REFERENCE_REQUIRED")
        references = tuple((source.kind, source.audit_sequence) for source in self.sources)
        if len(set(references)) != len(references):
            raise ValueError("PROMOTION_DUPLICATE_SOURCE")
        return self

    @property
    def input_id(self) -> str:
        return content_id("pmi_", self.model_dump(mode="python"))

    @property
    def evidence_snapshot_id(self) -> str:
        return content_id("evs_", self.model_dump(mode="python"))


class ObserveStartInput(PromotionModel):
    """Request an actual zero-order OBSERVE start, never a statistical gate PASS.

    Missing references remain explicit. The Core desk must load the original
    registration, current policy and whole forward family before the bootstrap
    assignment. Legacy readiness references remain historical DATA; this edge
    creates no order, statistical verdict or financial admission.
    """

    kind: Literal["START_OBSERVE"] = "START_OBSERVE"
    version_id: StrategyVersionId
    niche_id: Ref
    policy_ref: Ref
    recorded_ns: Count
    family_id: Ref | None
    candidate_ids: Annotated[
        tuple[StrategyVersionId, ...], Field(min_length=1, max_length=MAX_CANDIDATES)
    ]
    registration_ref: Ref | StrategyVersionId | None
    readiness_ref: Ref | None
    sources: Annotated[tuple[SourceReference, ...], Field(max_length=MAX_SOURCES)]

    @model_validator(mode="after")
    def _references(self) -> Self:
        if self.candidate_ids != tuple(sorted(set(self.candidate_ids))):
            raise ValueError("PROMOTION_CANDIDATE_ROSTER_REFUSED")
        if self.version_id not in self.candidate_ids:
            raise ValueError("PROMOTION_CANDIDATE_NOT_REGISTERED")
        if (
            self.registration_ref is not None
            and "@" in self.registration_ref
            and self.registration_ref != self.version_id
        ):
            raise ValueError("PROMOTION_BOOTSTRAP_STRATEGY_REFERENCE_MISMATCH")
        references = tuple((source.kind, source.audit_sequence) for source in self.sources)
        if len(set(references)) != len(references):
            raise ValueError("PROMOTION_DUPLICATE_SOURCE")
        for kind, expected in (
            (SourceKind.STRATEGY, self.registration_ref),
            (SourceKind.FAMILY, self.family_id),
            (SourceKind.POLICY, self.policy_ref),
            (SourceKind.OBSERVE_READINESS, self.readiness_ref),
        ):
            matches = tuple(source for source in self.sources if source.kind is kind)
            if kind is SourceKind.STRATEGY:
                # The whole cohort carries every member's original registration.
                # Only the candidate's named registration is this bootstrap ref.
                selected = tuple(source for source in matches if source.artifact_id == expected)
                if len(selected) > 1 or (expected is not None and matches and not selected):
                    raise ValueError("PROMOTION_BOOTSTRAP_SOURCE_REFERENCE_MISMATCH")
            elif len(matches) > 1 or (matches and matches[0].artifact_id != expected):
                raise ValueError("PROMOTION_BOOTSTRAP_SOURCE_REFERENCE_MISMATCH")
        return self

    @property
    def trigger(self) -> EvaluationTrigger:
        return EvaluationTrigger.STRATEGY_EVALUATION

    @property
    def input_id(self) -> str:
        return content_id("pmi_", self.model_dump(mode="python"))

    @property
    def evidence_snapshot_id(self) -> str:
        return content_id("evs_", self.model_dump(mode="python"))


class PromotionMonitorInput(PromotionModel):
    """A native monitor request identifies sources, never supplies policy or a decision."""

    kind: Literal["PROMOTION_MONITOR_V1"] = "PROMOTION_MONITOR_V1"
    operation: Literal["REGISTER", "OBSERVE", "ACK"]
    version_id: StrategyVersionId
    niche_id: Ref
    policy_ref: Ref
    recorded_ns: Count
    promotion_operation_id: Ref
    observation_ref: LearnRef | None = Field(default=None, exclude_if=lambda value: value is None)
    pending_input_id: LearnRef | None = Field(default=None, exclude_if=lambda value: value is None)

    @model_validator(mode="after")
    def _operation(self) -> Self:
        if (self.operation == "OBSERVE") != (self.observation_ref is not None):
            raise ValueError("PROMOTION_MONITOR_OBSERVATION_REFERENCE_REQUIRED")
        if (self.operation == "ACK") != (self.pending_input_id is not None):
            raise ValueError("PROMOTION_MONITOR_PENDING_REFERENCE_REQUIRED")
        return self

    @property
    def candidate_ids(self) -> tuple[str, ...]:
        return (self.version_id,)

    @property
    def sources(self) -> tuple[SourceReference, ...]:
        # Actual owner ports independently load the original policy/observation.
        return ()

    @property
    def trigger(self) -> EvaluationTrigger:
        return EvaluationTrigger.STRATEGY_EVALUATION

    @property
    def input_id(self) -> str:
        return content_id("pmi_", self.model_dump(mode="python"))

    @property
    def evidence_snapshot_id(self) -> str:
        return content_id("evs_", self.model_dump(mode="python"))


class CriterionRecord(PromotionModel):
    name: Ref
    required: StrictBool
    floor_applied: StrictBool
    observed: Decimal | None
    bound: Decimal | None
    outcome: RowOutcome


class CurrentOwnerEvidence(PromotionModel):
    """The exact native current-owner projection judged by this operation.

    projection_sha256 identifies only projection_json. It never replaces the
    original upstream receipt hash or proves owner authority.
    """

    owner: Literal["RISK", "LIVE_AUTHORITY", "HUMAN_APPROVAL", "PROBATION"]
    source: CoreAuditOwnerSource | NativeOwnerSource
    freshness: Literal["CURRENT", "STALE", "UNKNOWN"]
    source_clock_ref: StrictStr | None
    rechecked_utc_ns: Count
    deadline_ns: Count
    projection_json: StrictStr
    projection_sha256: Sha256

    @model_validator(mode="after")
    def _projection(self) -> Self:
        expected = {
            "RISK": SourceKind.RISK,
            "LIVE_AUTHORITY": SourceKind.LIVE_AUTHORITY,
            "HUMAN_APPROVAL": SourceKind.HUMAN_APPROVAL,
            "PROBATION": SourceKind.MONITOR,
        }
        if isinstance(self.source, CoreAuditOwnerSource) and (
            self.source.reference.kind is not expected[self.owner]
        ):
            raise ValueError("PROMOTION_CURRENT_OWNER_KIND_MISMATCH")
        raw = self.projection_json.encode("ascii")
        if not 0 < len(raw) <= MAX_DOCUMENT_BYTES:
            raise ValueError("PROMOTION_CURRENT_PROJECTION_SIZE_REFUSED")
        decoded = loads_strict(raw)
        if type(decoded) is not dict or canonical_bytes(decoded) != raw:
            raise ValueError("PROMOTION_CURRENT_PROJECTION_CANONICAL_REQUIRED")
        if canonical_sha256(decoded) != self.projection_sha256:
            raise ValueError("PROMOTION_CURRENT_PROJECTION_HASH_MISMATCH")
        if self.source_clock_ref is not None and not self.source_clock_ref:
            raise ValueError("PROMOTION_CURRENT_SOURCE_CLOCK_EMPTY")
        return self


class CoreAllocationData(PromotionModel):
    """Original P6 allocation DATA, never complementary shares computed by the Desk."""

    purpose: Literal["ENTER_PROBATION", "COMPLETE_PROBATION"]
    version_id: StrategyVersionId
    niche_id: Ref
    policy_ref: Ref
    champion_id: StrategyVersionId | None
    account_rung_ref: StrictStr
    strategy_share: Share
    champion_share: Share | None


class CoreEvaluationContext(PromotionModel):
    """Versioned current facts; missing or stale owner DATA cannot become a PASS."""

    kind: Literal["CORE_CONTEXT_V2"] = "CORE_CONTEXT_V2"
    rechecked_utc_ns: Count
    deadline_ns: Count
    current_owners: Annotated[tuple[CurrentOwnerEvidence, ...], Field(max_length=4)]
    missing_owners: Annotated[tuple[Ref, ...], Field(max_length=MAX_SOURCES)]
    allocation: CoreAllocationData | None

    @model_validator(mode="after")
    def _owners(self) -> Self:
        owners = tuple(owner.owner for owner in self.current_owners)
        if owners != tuple(sorted(set(owners))):
            raise ValueError("PROMOTION_CURRENT_OWNERS_REFUSED")
        if self.missing_owners != tuple(sorted(set(self.missing_owners))):
            raise ValueError("PROMOTION_MISSING_OWNERS_REFUSED")
        if any(owner.deadline_ns != self.deadline_ns for owner in self.current_owners):
            raise ValueError("PROMOTION_CURRENT_OWNER_DEADLINE_MISMATCH")
        self.canonical_bytes()
        return self


class PromotionEvaluation(PromotionModel):
    version_id: StrategyVersionId
    from_stage: Stage
    requested_stage: Stage
    stage_after: Stage
    trigger: EvaluationTrigger
    policy_ref: Ref
    evidence_snapshot_id: Ref
    rows: Annotated[tuple[CriterionRecord, ...], Field(max_length=MAX_CRITERIA)]
    verdict: DeskVerdict
    reason: Ref
    actor: Literal["SYSTEM"] = "SYSTEM"
    pins_used: tuple[Ref, ...] = ()
    overridden_keys: tuple[Ref, ...] = ()
    waivers: tuple[Ref, ...] = ()
    monitor: PromotionMonitorMetadata | None = Field(
        default=None, exclude_if=lambda value: value is None
    )

    @property
    def record_id(self) -> str:
        return content_id("prm_", self.model_dump(mode="python"))


class CorePromotionEvaluation(PromotionEvaluation):
    kind: Literal["CORE_EVALUATION_V2"] = "CORE_EVALUATION_V2"
    context: CoreEvaluationContext


class PromotionDecision(PromotionModel):
    state: PromotionState
    niche: PromotionNiche
    # Core first: the base serializer must never discard a current-owner context.
    record: CorePromotionEvaluation | PromotionEvaluation

    @model_validator(mode="after")
    def _identity(self) -> Self:
        if (
            self.record.version_id != self.state.version_id
            or self.niche.niche_id != self.state.niche_id
            or self.record.stage_after is not self.state.stage
            or (
                self.record.policy_ref != self.state.policy_ref
                and self.record.verdict not in (DeskVerdict.HOLD, DeskVerdict.REJECT)
            )
        ):
            raise ValueError("PROMOTION_DECISION_IDENTITIES_DIFFER")
        return self


class PromotionParticipantSnapshot(PromotionModel):
    """An actual same-niche roster member; a missing state remains explicitly absent."""

    version_id: StrategyVersionId
    revision: Count
    state: PromotionState | None

    @model_validator(mode="after")
    def _state(self) -> Self:
        if (self.revision == 0) != (self.state is None) or (
            self.state is not None and self.state.version_id != self.version_id
        ):
            raise ValueError("PROMOTION_PARTICIPANT_SNAPSHOT_MISMATCH")
        return self


class PromotionParticipantChange(PromotionModel):
    """A synchronous desk's explicit update of an existing original roster member."""

    expected_revision: Annotated[StrictInt, Field(ge=1, lt=INT64_MAX)]
    state: PromotionState
    verdict: DeskVerdict
    reason: Ref

    @property
    def revision(self) -> int:
        return self.expected_revision + 1


class PromotionBundleDecision(PromotionDecision):
    """One bounded allocation/exit cut; participant updates never promote another version."""

    kind: Literal["PARTICIPANT_BUNDLE"] = "PARTICIPANT_BUNDLE"
    participants: Annotated[
        tuple[PromotionParticipantChange, ...], Field(min_length=1, max_length=MAX_PARTICIPANTS)
    ]

    @model_validator(mode="after")
    def _participants(self) -> Self:
        identities = tuple(participant.state.version_id for participant in self.participants)
        if identities != tuple(sorted(set(identities))) or self.state.version_id in identities:
            raise ValueError("PROMOTION_PARTICIPANT_ROSTER_REFUSED")
        if any(
            participant.state.niche_id != self.state.niche_id for participant in self.participants
        ):
            raise ValueError("PROMOTION_PARTICIPANT_NICHE_MISMATCH")
        return self


class PromotionSnapshot(PromotionModel):
    revision: Count
    niche_revision: Count
    state: PromotionState | None
    niche: PromotionNiche | None
    participants: Annotated[
        tuple[PromotionParticipantSnapshot, ...], Field(max_length=MAX_PARTICIPANTS)
    ] = ()

    @model_validator(mode="after")
    def _revisions(self) -> Self:
        if (self.revision == 0) != (self.state is None) or (self.niche_revision == 0) != (
            self.niche is None
        ):
            raise ValueError("PROMOTION_SNAPSHOT_REVISION_MISMATCH")
        identities = tuple(participant.version_id for participant in self.participants)
        if identities != tuple(sorted(set(identities))):
            raise ValueError("PROMOTION_PARTICIPANT_ROSTER_REFUSED")
        if self.state is not None and self.state.version_id in identities:
            raise ValueError("PROMOTION_PARTICIPANT_IS_CANDIDATE")
        if any(
            participant.state is not None
            and (self.niche is None or participant.state.niche_id != self.niche.niche_id)
            for participant in self.participants
        ):
            raise ValueError("PROMOTION_PARTICIPANT_NICHE_MISMATCH")
        return self


class PromotionStageAssignment(PromotionModel):
    """Read-only original persisted stage DATA, never an economic or LIVE approval.

    The historical stage label is preserved. Consumers apply canonical_stage
    only when interpreting it. All timestamps are original Core UTC nanoseconds;
    the read neither creates an account/twin nor judges health or GO LIVE.
    """

    version_id: StrategyVersionId
    niche_id: Ref
    stage: Stage
    stage_entered_ns: Count
    revision: Sequence
    current_niche_revision: Sequence
    original_audit_sequence: Sequence
    payload_sha256: Sha256
    prm_record_id: Annotated[StrictStr, Field(pattern=r"^prm_[0-9A-HJKMNP-TV-Z]{26}$")]
    observed_utc_ns: Count


class PromotionResult(PromotionModel):
    operation_id: Ref
    input_id: Ref
    revision: Sequence
    niche_revision: Sequence
    decision: PromotionDecision
    audit_sequence: Sequence


class PromotionMonitorResult(PromotionResult):
    kind: Literal["PROMOTION_MONITOR_V1"] = "PROMOTION_MONITOR_V1"


class ObserveStartResult(PromotionResult):
    """The original stored result of START_OBSERVE, including a held LAB assignment."""

    kind: Literal["START_OBSERVE"] = "START_OBSERVE"


class PromotionBundleResult(PromotionResult):
    kind: Literal["PARTICIPANT_BUNDLE"] = "PARTICIPANT_BUNDLE"
    decision: PromotionBundleDecision


class PromotionUnavailable(PromotionModel):
    """An evaluator cannot construct a real initial state from its actual owner facts."""

    reason: Ref
    missing_owners: Annotated[tuple[Ref, ...], Field(min_length=1, max_length=MAX_SOURCES)]

    @model_validator(mode="after")
    def _owners(self) -> Self:
        if self.missing_owners != tuple(sorted(set(self.missing_owners))):
            raise ValueError("PROMOTION_MISSING_OWNERS_REFUSED")
        return self


class CorePromotionUnavailable(PromotionUnavailable):
    kind: Literal["CORE_UNAVAILABLE_V2"] = "CORE_UNAVAILABLE_V2"
    context: CoreEvaluationContext


class PromotionUninitializedResult(PromotionModel):
    """A durable unavailable result has no invented stage, allocation or niche effect."""

    operation_id: Ref
    input_id: Ref
    version_id: StrategyVersionId
    niche_id: Ref
    revision: Literal[0] = 0
    niche_revision: Count
    verdict: Literal[DeskVerdict.HOLD] = DeskVerdict.HOLD
    reason: Ref
    missing_owners: Annotated[tuple[Ref, ...], Field(min_length=1, max_length=MAX_SOURCES)]
    observed_utc_ns: Count
    audit_sequence: Sequence

    @model_validator(mode="after")
    def _owners(self) -> Self:
        PromotionUnavailable(reason=self.reason, missing_owners=self.missing_owners)
        return self

    @property
    def record_id(self) -> str:
        return content_id("prm_", self.model_dump(mode="python"))


class UninitializedPromotionResult(PromotionUninitializedResult):
    kind: Literal["UNINITIALIZED_HOLD"] = "UNINITIALIZED_HOLD"


class CoreUninitializedPromotionResult(PromotionUninitializedResult):
    kind: Literal["CORE_UNINITIALIZED_HOLD_V2"] = "CORE_UNINITIALIZED_HOLD_V2"
    context: CoreEvaluationContext


class PromotionMonitorUninitializedResult(PromotionUninitializedResult):
    kind: Literal["PROMOTION_MONITOR_UNINITIALIZED_V1"] = "PROMOTION_MONITOR_UNINITIALIZED_V1"


type PromotionCommand = PromotionInput | ObserveStartInput
type StoredPromotionCommand = PromotionCommand | PromotionMonitorInput
type StoredPromotionResult = (
    PromotionResult
    | PromotionMonitorResult
    | PromotionMonitorUninitializedResult
    | ObserveStartResult
    | PromotionBundleResult
    | UninitializedPromotionResult
    | CoreUninitializedPromotionResult
)


def _stored_kind(raw: bytes) -> object:
    if type(raw) is not bytes or not 0 < len(raw) <= MAX_DOCUMENT_BYTES:
        raise ValueError("PROMOTION_DOCUMENT_BYTES_REFUSED")
    decoded = loads_strict(raw)
    if type(decoded) is not dict:
        raise ValueError("PROMOTION_DOCUMENT_OBJECT_REQUIRED")
    return decoded.get("kind")


def decode_promotion_input(raw: bytes) -> PromotionCommand:
    """Read historical gate inputs unchanged; bootstrap has its own explicit format."""
    kind = _stored_kind(raw)
    if kind is None:
        return PromotionInput.from_bytes(raw)
    if kind == "START_OBSERVE":
        return ObserveStartInput.from_bytes(raw)
    raise ValueError("PROMOTION_INPUT_KIND_REFUSED")


def decode_promotion_result(raw: bytes) -> StoredPromotionResult:
    """Keep the original canonical identity of every stored result format."""
    kind = _stored_kind(raw)
    if kind is None:
        return PromotionResult.from_bytes(raw)
    if kind in ("PROMOTION_MONITOR_V1", "PROMOTION_MONITOR_UNINITIALIZED_V1"):
        return _monitor_result(raw, kind)
    if kind == "START_OBSERVE":
        return ObserveStartResult.from_bytes(raw)
    if kind == "PARTICIPANT_BUNDLE":
        return PromotionBundleResult.from_bytes(raw)
    if kind == "UNINITIALIZED_HOLD":
        return UninitializedPromotionResult.from_bytes(raw)
    if kind == "CORE_UNINITIALIZED_HOLD_V2":
        return CoreUninitializedPromotionResult.from_bytes(raw)
    raise ValueError("PROMOTION_RESULT_KIND_REFUSED")


def _monitor_result(
    raw: bytes, kind: object
) -> PromotionMonitorResult | PromotionMonitorUninitializedResult:
    if kind == "PROMOTION_MONITOR_V1":
        return PromotionMonitorResult.from_bytes(raw)
    return PromotionMonitorUninitializedResult.from_bytes(raw)
