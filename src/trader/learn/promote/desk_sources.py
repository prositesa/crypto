"""Mandatory original-owner ports for the Core promotion consumer.

These immutable DATA contracts do not authenticate their own issuer. Concrete adapters
must read the original owners and receipts; a SourceReference, constructor or healthy
boolean supplied by a request is not an implementation of an owner. The explicit unwired
implementation returns MissingOwner for every port and can never admit a promotion.
All adapters run synchronously on the admitted Core writer, without network/file I/O.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import TYPE_CHECKING, Literal, Protocol

from trader.learn.promote.models import PolicyEntry, PromotionCommand, PromotionSnapshot, SourceReference
from trader_domain.paper_readiness import ReadinessStatus
from trader_domain.promo_alloc import LossEventFlags
from trader_domain.promo_stage import MoveFacts, ProbationPolicy, Stage

if TYPE_CHECKING:
    from trader.learn.promote.models import SourceDocument
    from trader.store.connection import WriterConnection
    from trader_domain.lab_gate_report import LabGateOrigin


@dataclass(frozen=True, slots=True)
class MissingOwner:
    name: str


@dataclass(frozen=True, slots=True)
class OwnerReceipt:
    reference: SourceReference
    observed_utc_ns: int
    valid_through_utc_ns: int | None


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
    """

    receipt: OwnerReceipt
    policy_ref: str
    active_values: tuple[PolicyEntry, ...]
    producer_values: tuple[PolicyEntry, ...]
    producer_policy_ref: str
    producer_policy_sha256: str
    probation: ProbationPolicy | None


@dataclass(frozen=True, slots=True)
class ForwardMember:
    strategy: RegisteredStrategy
    paper_reference: SourceReference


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
    niche_id: str
    policy_ref: str
    policy_sha256: str
    status: ReadinessStatus
    basis: ComparisonBasis
    first_recorded_utc_ns: int | None


@dataclass(frozen=True, slots=True)
class RiskOwnerFacts:
    receipt: OwnerReceipt
    niche_id: str
    status: ReadinessStatus
    loss_flags: LossEventFlags
    account_rung_share: Decimal
    account_share_bound: Decimal


@dataclass(frozen=True, slots=True)
class LiveOwnerAuthority:
    receipt: OwnerReceipt
    version_id: str
    niche_id: str
    policy_ref: str
    facts: MoveFacts


@dataclass(frozen=True, slots=True)
class HumanPromotionApproval:
    receipt: OwnerReceipt
    version_id: str
    niche_id: str
    evidence_snapshot_id: str
    outcome: Literal["APPROVED", "REFUSED"]


@dataclass(frozen=True, slots=True)
class ProbationOwnerFacts:
    receipt: OwnerReceipt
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
    ) -> DeskOwnerFacts:
        del writer, snapshot, request, sources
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
