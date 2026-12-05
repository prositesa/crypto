"""Mandatory original-owner ports for the Core promotion consumer.

These immutable DATA contracts do not authenticate their own issuer. Concrete adapters
must read the original owners and receipts; a SourceReference, constructor or healthy
boolean supplied by a request is not an implementation of an owner. The explicit unwired
implementation returns MissingOwner for every port and can never admit a promotion.
All adapters run synchronously on the admitted Core writer, without network/file I/O.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal, Protocol

if TYPE_CHECKING:
    from decimal import Decimal

    from trader.learn.promote.models import (
        CoreAuditOwnerSource,
        NativeOwnerSource,
        PolicyEntry,
        PromotionCommand,
        PromotionSnapshot,
        SourceDocument,
        SourceReference,
    )
    from trader.store.connection import WriterConnection
    from trader_domain.lab_gate_report import LabGateOrigin
    from trader_domain.paper_readiness import ReadinessStatus
    from trader_domain.promo_alloc import LossEventFlags
    from trader_domain.promo_stage import MoveFacts, ProbationPolicy, Stage
    from trader_domain.promotion_approval import ApprovalReceipt


@dataclass(frozen=True, slots=True)
class MissingOwner:
    name: str


@dataclass(frozen=True, slots=True)
class OwnerReceipt:
    reference: SourceReference
    observed_utc_ns: int


@dataclass(frozen=True, slots=True)
class CurrentOwnerReceipt:
    """A direct original-owner recheck, independently loaded under this operation deadline.

    freshness and source_clock_ref are native owner's verdict/proof, never a validity
    duration invented by the Desk. Its reference need not occur in historical sources.
    """

    source: CoreAuditOwnerSource | NativeOwnerSource
    rechecked_utc_ns: int
    deadline_ns: int
    freshness: Literal["CURRENT", "STALE", "UNKNOWN"]
    source_clock_ref: str | None
    original_projection_json: str
    original_projection_sha256: str


@dataclass(frozen=True, slots=True)
class RegisteredStrategy:
    receipt: OwnerReceipt
    version_id: str
    niche_id: str
    lineage_ref: str
    spec_sha256: str
    initial_stage: Stage
    registered_utc_ns: int
    champion_ref: str | None
    lab_reference: SourceReference | None
    lab_origin: LabGateOrigin | None
    paper_reference: SourceReference | None


@dataclass(frozen=True, slots=True)
class EffectivePolicy:
    """Original active values and the actual producer's full effective projection.

    The policy owner supplies the native reference/hash. The desk invents no hash recipe.
    The projection must include the effective criteria after every active demotion pin;
    an omitted or stale value cannot be replaced with the request or a default here.
    The two historical actual-account bound aliases are separate financial DATA,
    excluded from shared criterion fingerprints; their real owner still gates LIVE.
    min_n_floor is the same owner's current class-C inv.evidence.min_n_floor;
    it is an independent argument, outside the H-policy maps and demotion pins.
    """

    receipt: OwnerReceipt
    policy_ref: str
    active_values: tuple[PolicyEntry, ...]
    producer_values: tuple[PolicyEntry, ...]
    producer_policy_ref: str
    producer_policy_sha256: str
    probation: ProbationPolicy | None
    min_n_floor: int | None


@dataclass(frozen=True, slots=True)
class ForwardMember:
    strategy: RegisteredStrategy
    paper_reference: SourceReference | None


@dataclass(frozen=True, slots=True)
class ForwardFamily:
    """The original complete eligible forward family, never a research batch/winner export."""

    receipt: OwnerReceipt
    family_id: str
    niche_id: str
    champion_id: str | None
    members: tuple[ForwardMember, ...]


@dataclass(frozen=True, slots=True)
class ComparisonBasis:
    from_utc_ns: int
    through_utc_ns: int
    cost_model_version: str
    fill_model_version: str
    calibration_version: str
    sampling_convention: str
    calendar_convention: str
    unit_convention: str
    champion_ref: str | None


@dataclass(frozen=True, slots=True)
class ForwardStageEvidence:
    """Original OBSERVE/SHADOW/readiness verdict and its actual recorded evidence cut."""

    receipt: OwnerReceipt
    version_id: str
    lineage_ref: str
    niche_id: str
    policy_ref: str
    policy_sha256: str
    status: ReadinessStatus
    basis: ComparisonBasis
    first_recorded_utc_ns: int | None
    stage_assignment_ref: str | None
    stage_entered_utc_ns: int | None
    parallel_paper_basis: ComparisonBasis | None
    fresh_n_eff: Decimal | None
    """Original measured-independent count bound to this artifact's ordered rows/window/cut.

    A concrete original-owner adapter must preserve that native measurement association;
    raw trades, a count from another stage, or request-supplied counts are not substitutes.
    """


@dataclass(frozen=True, slots=True)
class LiveAllocationPlan:
    """Original P6 allocation DATA; the desk never invents complementary shares.

    strategy_share and champion_share are the actual account shares proposed by that
    owner against its current rung. champion_share is required during a handover and
    is not the policy's strategy cap or its champion weight.
    """

    purpose: Literal["ENTER_PROBATION", "COMPLETE_PROBATION"]
    version_id: str
    niche_id: str
    policy_ref: str
    champion_id: str | None
    account_rung_ref: str
    strategy_share: Decimal
    champion_share: Decimal | None


@dataclass(frozen=True, slots=True)
class RiskOwnerFacts:
    receipt: CurrentOwnerReceipt
    niche_id: str
    status: ReadinessStatus
    loss_flags: LossEventFlags
    account_rung_share: Decimal
    account_share_bound: Decimal
    other_niche_live_shares: tuple[Decimal, ...]
    allocation: LiveAllocationPlan | None


@dataclass(frozen=True, slots=True)
class LiveOwnerAuthority:
    receipt: CurrentOwnerReceipt
    version_id: str
    niche_id: str
    policy_ref: str
    facts: MoveFacts


@dataclass(frozen=True, slots=True)
class ApprovalAssessment:
    """The stable original assessment and every field actually displayed for approval."""

    record_id: str
    audit_sequence: int
    payload_sha256: str
    operation_id: str
    version_id: str
    niche_id: str
    target: Stage
    policy_ref: str
    evidence_references: tuple[SourceReference, ...]
    expected_revision: int
    expected_niche_revision: int
    display_sha256: str


@dataclass(frozen=True, slots=True)
class HumanPromotionApproval:
    receipt: CurrentOwnerReceipt
    current_assessment: ApprovalAssessment
    approved_assessment: ApprovalAssessment
    outcome: Literal["APPROVED", "REFUSED"]
    native_receipt: ApprovalReceipt


@dataclass(frozen=True, slots=True)
class ProbationOwnerFacts:
    receipt: CurrentOwnerReceipt
    version_id: str
    entered_utc_ns: int
    closed_trades: int
    status: ReadinessStatus


@dataclass(frozen=True, slots=True)
class DeskOwnerFacts:
    registry: RegisteredStrategy | MissingOwner
    policy: EffectivePolicy | MissingOwner
    family: ForwardFamily | MissingOwner
    readiness: ForwardStageEvidence | MissingOwner
    observe: ForwardStageEvidence | MissingOwner
    shadow: ForwardStageEvidence | MissingOwner
    risk: RiskOwnerFacts | MissingOwner
    authority: LiveOwnerAuthority | MissingOwner
    approval: HumanPromotionApproval | MissingOwner
    probation: ProbationOwnerFacts | MissingOwner


class PromotionOwnerPorts(Protocol):
    def read(
        self,
        writer: WriterConnection,
        snapshot: PromotionSnapshot,
        request: PromotionCommand,
        sources: tuple[SourceDocument, ...],
        *,
        operation_id: str,
        deadline_ns: int,
    ) -> DeskOwnerFacts:
        """Read actual original owners; never reinterpret request flags as owner receipts."""
        ...


class UnwiredPromotionOwners:
    """Honest production placeholder until concrete original-owner adapters are wired."""

    def read(
        self,
        writer: WriterConnection,
        snapshot: PromotionSnapshot,
        request: PromotionCommand,
        sources: tuple[SourceDocument, ...],
        *,
        operation_id: str,
        deadline_ns: int,
    ) -> DeskOwnerFacts:
        del writer, snapshot, request, sources, operation_id, deadline_ns
        return DeskOwnerFacts(
            registry=MissingOwner("STRATEGY_REGISTRY_OWNER"),
            policy=MissingOwner("EFFECTIVE_POLICY_OWNER"),
            family=MissingOwner("FORWARD_FAMILY_OWNER"),
            readiness=MissingOwner("OBSERVE_READINESS_OWNER"),
            observe=MissingOwner("OBSERVE_EVIDENCE_OWNER"),
            shadow=MissingOwner("SHADOW_EVIDENCE_OWNER"),
            risk=MissingOwner("FRESH_P6_RISK_OWNER"),
            authority=MissingOwner("LIVE_AUTHORITY_OWNER"),
            approval=MissingOwner("HUMAN_PROMOTION_APPROVAL_OWNER"),
            probation=MissingOwner("PROBATION_OUTCOMES_OWNER"),
        )
