"""Canonical external inputs and durable snapshots for the existing learning kernels.

The source Store binds every input to its original event/audit. These records describe that
binding; their hashes and fields alone grant no authority or permission to activate anything.
"""

import hashlib
from dataclasses import replace
from typing import Annotated, Literal, Self

from pydantic import Field, StrictInt, model_validator

from trader_domain.canonical_json import canonical_bytes
from trader_domain.lab_vocab import LabModel, Nanoseconds, Ref
from trader_domain.learn_adapt import ParamSpec, ProposalId
from trader_domain.learn_admission import AdmissionFacts, AdmissionPolicy, AdmissionVerdict
from trader_domain.learn_gate import (
    GatePolicy,
    GridPoint,
    PairedEpisode,
    PaperVerdict,
    SlippageEvidence,
    StudyVerdict,
)
from trader_domain.learn_queue import QueueEntry
from trader_domain.learn_records import LearningRawDecimal
from trader_domain.learn_rollback import ProbationFacts, RollbackDecision, RollbackPolicy
from trader_domain.learn_seq import ELondBudget
from trader_domain.learn_stage import (
    EvidenceBook,
    PreRegistration,
    ProbationRecord,
    ReplayResult,
    StageEvidence,
    StagePolicy,
    StageState,
)
from trader_domain.risk_records import Sha256Hex, plain_object

Count = Annotated[StrictInt, Field(ge=1)]
Lag = Annotated[StrictInt, Field(ge=0)]


class FeatureUse(LabModel):
    name: Ref
    classification: Literal["OBSERVED", "ESTIMATE"]


class GatePolicies(LabModel):
    """Frozen code/config policy content and the rule's static feature catalogue projection."""

    gate: GatePolicy
    stage: StagePolicy
    admission: AdmissionPolicy
    rollback: RollbackPolicy
    specs: tuple[ParamSpec, ...]
    trigger_features: tuple[FeatureUse, ...]
    epoch_days: Count

    @model_validator(mode="after")
    def _names(self) -> Self:
        for names in (
            tuple(item.name for item in self.specs),
            tuple(item.name for item in self.trigger_features),
        ):
            if names != tuple(sorted(set(names))):
                raise ValueError("policy specs and features have distinct sorted names")
        return self

    @property
    def content_hash(self) -> str:
        content = self.model_dump(mode="python")
        for name in ("gate", "stage", "admission", "rollback"):
            content[name].pop("policy_hash")
        return hashlib.sha256(canonical_bytes(plain_object(content))).hexdigest()

    def require_bound(self) -> None:
        digest = self.content_hash
        if any(
            item.policy_hash != digest
            for item in (self.gate, self.stage, self.admission, self.rollback)
        ):
            raise ValueError("gate policies are bound to their actual frozen content")

    def bind(self) -> Self:
        """Compose config-owned parts with their content identity before registration."""
        digest = self.content_hash
        return type(self)(
            gate=GatePolicy(**(self.gate.model_dump() | {"policy_hash": digest})),
            stage=StagePolicy(**(self.stage.model_dump() | {"policy_hash": digest})),
            admission=AdmissionPolicy(**(self.admission.model_dump() | {"policy_hash": digest})),
            rollback=replace(self.rollback, policy_hash=digest),
            specs=self.specs,
            trigger_features=self.trigger_features,
            epoch_days=self.epoch_days,
        )

    @property
    def uses_estimate_features(self) -> bool:
        return any(item.classification == "ESTIMATE" for item in self.trigger_features)


class BudgetState(LabModel):
    alpha: LearningRawDecimal
    tests: Nanoseconds
    discoveries: Nanoseconds

    def budget(self) -> ELondBudget:
        return ELondBudget(self.alpha, self.tests, self.discoveries)

    @classmethod
    def of(cls, budget: ELondBudget) -> Self:
        return cls(alpha=budget.alpha, tests=budget.tests, discoveries=budget.discoveries)


class EpochState(LabModel):
    lineage_id: Ref
    start_ns: Nanoseconds
    end_ns: Nanoseconds
    budget: BudgetState
    pending_run_id: Sha256Hex | None


class RegisterInput(LabModel):
    kind: Literal["REGISTER"]
    entry: QueueEntry
    prereg: PreRegistration
    variant_ref: Ref
    policies: GatePolicies
    before_hash: Sha256Hex
    window_close_ns: Nanoseconds


class ReplayInput(LabModel):
    """P12's original verified batch/job/seal adapter supplies these computed facts."""

    kind: Literal["REPLAY"]
    batch_id: Sha256Hex
    job_sha256: Sha256Hex
    seal_sha256: Sha256Hex
    result: ReplayResult


class ShadowInput(LabModel):
    kind: Literal["SHADOW"]
    episodes: tuple[PairedEpisode, ...]
    overlap_lags: Lag | None
    grid_point: GridPoint
    neighbour_centres: tuple[LearningRawDecimal | None, ...] | None
    long_mean: LearningRawDecimal | None
    recent_mean: LearningRawDecimal | None


class PaperInput(LabModel):
    kind: Literal["PAPER"]
    episodes: tuple[PairedEpisode, ...]
    overlap_lags: Lag | None
    slippage: SlippageEvidence | None
    predicted_trades_per_day: LearningRawDecimal | None
    protection_incidents: Nanoseconds | None
    admission: AdmissionFacts
    before_hash: Sha256Hex


class AdmissionInput(LabModel):
    kind: Literal["ADMISSION"]
    facts: AdmissionFacts
    before_hash: Sha256Hex


class ProbationInput(LabModel):
    kind: Literal["PROBATION"]
    proposal_id: ProposalId
    variant_ref: Ref
    record: ProbationRecord
    facts: ProbationFacts


class MonitorInput(LabModel):
    kind: Literal["MONITOR"]
    proposal_id: ProposalId
    variant_ref: Ref
    facts: ProbationFacts


type GatePayload = Annotated[
    RegisterInput
    | ReplayInput
    | ShadowInput
    | PaperInput
    | AdmissionInput
    | ProbationInput
    | MonitorInput,
    Field(discriminator="kind"),
]


class GateInput(LabModel):
    input_id: Ref
    run_id: Sha256Hex
    source_event_id: Ref
    source_sha256: Sha256Hex
    recorded_ns: Nanoseconds
    source: EvidenceBook
    original_refs: Annotated[tuple[Ref, ...], Field(min_length=1)]
    payload: GatePayload


class PendingGateAction(LabModel):
    """An unacknowledged measured effect and the original immutable input that requested it."""

    input_id: Ref
    source_event_id: Ref
    source_sha256: Sha256Hex
    recorded_ns: Nanoseconds
    decision: RollbackDecision


class GateRun(LabModel):
    schema_version: Literal[1] = 1
    run_id: Sha256Hex
    proposal_id: ProposalId
    before_hash: Sha256Hex
    entry: QueueEntry
    prereg: PreRegistration
    window_close_ns: Nanoseconds
    variant_ref: Ref
    policies: GatePolicies
    epoch_key: Ref
    budget_before: BudgetState
    stage: StageState
    evidence: tuple[StageEvidence, ...]
    input_ids: tuple[Ref, ...]
    study: StudyVerdict | None
    study_input: ShadowInput | None
    paper: PaperVerdict | None
    admission: AdmissionVerdict | None
    admission_facts: AdmissionFacts | None
    rollback: RollbackDecision | None
    pending_actions: tuple[PendingGateAction, ...] = ()
    status: Literal["WAITING", "READY", "REFUSED", "ROLLBACK_REQUIRED", "SAFE_HOLD"]


class GateResult(LabModel):
    operation_id: Ref
    run_revision: Count
    epoch_revision: Count
    run: GateRun
    epoch: EpochState


def run_identity(prereg: PreRegistration, variant_ref: str) -> str:
    return hashlib.sha256(
        canonical_bytes({"prereg_hash": prereg.prereg_hash, "variant_ref": variant_ref})
    ).hexdigest()
