"""Immutable selected Settings DATA and one shared, pinned criterion bundle.

The native repository supplies original rows or actual registry defaults. This
codec accepts no Settings object, bootstrap, account bound or approval token.
Each lane has its own original LR44 values and shares the semantic bundle hash.
Audit/state cuts prove capture; they do not alter criterion identity by themselves.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Annotated, Final, Literal, Self

from pydantic import Field, model_validator

from trader.config.promotion_keys import MIN_N_FLOOR, RELATIVE_LIVE_CAP, project_promotion_policy
from trader.learn.promote.desk_sources import EffectivePolicy, OwnerReceipt
from trader.learn.promote.models import (
    MAX_POLICY_VALUES,
    Count,
    PolicyEntry,
    PromotionModel,
    Ref,
    Sequence,
    Sha256,
    SourceDocument,
    SourceKind,
    SourceReference,
)
from trader.learn.promote.policy_values import criterion_policy_values
from trader_domain.canonical_json import canonical_sha256
from trader_domain.lab_retune_grid import RETUNE_GRID_POLICY
from trader_domain.promo_pin import PolicyValue, effective_values
from trader_domain.promo_stage import ProbationPolicy
from trader_domain.risk_intent import StrategyVersionId  # noqa: TC001 -- Pydantic resolves the native annotation at runtime.

if TYPE_CHECKING:
    from collections.abc import Mapping

    from trader.learn.promote.models import PromotionState
    from trader.store.audit_db import AuditHead
    from trader.store.repos.promotion_policy import CurrentPromotionPolicy

POLICY_ACTION: Final = "PROMOTION_POLICY_V1"
POLICY_COMPONENT = "PromotionPolicy"
_MAX_MEMBERS = RETUNE_GRID_POLICY.max_candidates
type Entries = Annotated[tuple[PolicyEntry, ...], Field(max_length=MAX_POLICY_VALUES)]


def policy_entries(values: Mapping[str, PolicyValue]) -> tuple[PolicyEntry, ...]:
    return tuple(PolicyEntry.of(key, values[key]) for key in sorted(values))


def _ordered(entries: tuple[PolicyEntry, ...]) -> None:
    keys = tuple(entry.key for entry in entries)
    if keys != tuple(sorted(set(keys))):
        raise ValueError("PROMOTION_POLICY_ORDERED_KEYS_REQUIRED")
    for entry in entries:
        entry.native()


class PolicyMember(PromotionModel):
    version_id: StrategyVersionId
    niche_id: Ref


class PolicyLaneIdentity(PolicyMember):
    effective_values_sha256: Sha256


class PolicyStateReference(PromotionModel):
    revision: Sequence
    audit_sequence: Sequence
    payload_sha256: Sha256
    record_id: Ref


class PolicyLaneProof(PromotionModel):
    registration_audit_sequence: Sequence
    registration_payload_sha256: Sha256
    content_sha256: Sha256
    state: PolicyStateReference | None


class PolicyConfigurationReference(PromotionModel):
    key: Ref
    type_name: Ref
    version: Count
    audit_sequence: Sequence | None
    payload_sha256: Sha256 | None

    @model_validator(mode="after")
    def _origin(self) -> Self:
        if (self.version == 0) != (self.audit_sequence is None and self.payload_sha256 is None) or (
            (self.audit_sequence is None) != (self.payload_sha256 is None)
        ):
            raise ValueError("PROMOTION_POLICY_CONFIGURATION_ORIGIN_REQUIRED")
        return self


class PolicySemanticBundle(PromotionModel):
    """Base H values once; no capture clocks, HOLD revisions or account rung."""

    settings_values: Entries
    min_n_floor: Sequence
    lanes: Annotated[tuple[PolicyLaneIdentity, ...], Field(min_length=1, max_length=_MAX_MEMBERS)]

    @model_validator(mode="after")
    def _shape(self) -> Self:
        _ordered(self.settings_values)
        values = {entry.key: entry.native() for entry in self.settings_values}
        if (
            any(not key.startswith("promo.") for key in values)
            or criterion_policy_values(values) != values
        ):
            raise ValueError("PROMOTION_POLICY_SELECTED_H_KEYS_REQUIRED")
        identities = tuple((lane.version_id, lane.niche_id) for lane in self.lanes)
        if identities != tuple(sorted(set(identities))) or len(
            {lane.version_id for lane in self.lanes}
        ) != len(self.lanes):
            raise ValueError("PROMOTION_POLICY_ORDERED_WHOLE_ROSTER_REQUIRED")
        return self

    @property
    def policy_sha256(self) -> str:
        return self.digest()

    @property
    def policy_ref(self) -> str:
        return "policy:" + self.policy_sha256

    def active_values(self) -> dict[str, PolicyValue]:
        values: dict[str, object] = {entry.key: entry.native() for entry in self.settings_values}
        values[MIN_N_FLOOR] = self.min_n_floor
        projection = project_promotion_policy(values)
        native = dict(projection.values)
        if projection.relative_live_cap is not None:
            native[RELATIVE_LIVE_CAP] = projection.relative_live_cap
        return native


class PromotionPolicyArtifact(PromotionModel):
    action: Literal["PROMOTION_POLICY_V1"]
    semantic: PolicySemanticBundle
    configuration: Annotated[
        tuple[PolicyConfigurationReference, ...], Field(min_length=1, max_length=MAX_POLICY_VALUES)
    ]
    lane_proofs: Annotated[
        tuple[PolicyLaneProof, ...], Field(min_length=1, max_length=_MAX_MEMBERS)
    ]
    captured_utc_ns: Count
    capture_audit_sequence: Count
    capture_audit_row_hash: Sha256

    @model_validator(mode="after")
    def _proofs(self) -> Self:
        keys = tuple(source.key for source in self.configuration)
        if keys != tuple(sorted(set(keys))) or MIN_N_FLOOR not in keys:
            raise ValueError("PROMOTION_POLICY_CONFIGURATION_ROSTER_REQUIRED")
        if len(self.lane_proofs) != len(self.semantic.lanes):
            raise ValueError("PROMOTION_POLICY_WHOLE_LANE_PROOFS_REQUIRED")
        selected = {entry.key for entry in self.semantic.settings_values}
        if not selected.issubset(keys):
            raise ValueError("PROMOTION_POLICY_ORIGINAL_SELECTED_KEYS_REQUIRED")
        if any(
            reference.audit_sequence is not None
            and reference.audit_sequence > self.capture_audit_sequence
            for reference in self.configuration
        ) or any(
            proof.registration_audit_sequence > self.capture_audit_sequence
            or (
                proof.state is not None and proof.state.audit_sequence > self.capture_audit_sequence
            )
            for proof in self.lane_proofs
        ):
            raise ValueError("PROMOTION_POLICY_CAPTURE_PREFIX_REQUIRED")
        return self


def lane_values(
    semantic: PolicySemanticBundle, state: PromotionState | None, captured_utc_ns: int
) -> tuple[PolicyEntry, ...]:
    """Use the original reducer; historical actual account bounds stay with P4."""
    values = effective_values(
        semantic.active_values(),
        () if state is None else tuple(pin.native() for pin in state.pins),
        captured_utc_ns,
    ).values
    return policy_entries(criterion_policy_values(values))


def lane_digest(values: tuple[PolicyEntry, ...]) -> str:
    _ordered(values)
    return canonical_sha256(tuple(entry.model_dump(mode="python") for entry in values))


@dataclass(frozen=True, slots=True)
class StoredPromotionPolicy:
    artifact: PromotionPolicyArtifact
    audit: AuditHead
    payload_sha256: str
    published_utc_ns: int

    @property
    def reference(self) -> SourceReference:
        return SourceReference(
            kind=SourceKind.POLICY,
            artifact_id=self.artifact.semantic.policy_ref,
            audit_sequence=self.audit.sequence,
            payload_sha256=self.payload_sha256,
        )


class PromotionPolicySource:
    """Decode the actual original POLICY document; never synthesize missing DATA."""

    @staticmethod
    def decode(document: SourceDocument) -> PromotionPolicyArtifact:
        if (
            document.reference.kind is not SourceKind.POLICY
            or document.action != POLICY_ACTION
            or document.actor != "SYSTEM"
        ):
            raise ValueError("PROMOTION_POLICY_ORIGINAL_SOURCE_REQUIRED")
        artifact = PromotionPolicyArtifact.from_bytes(document.payload_json.encode("ascii"))
        if document.reference.artifact_id != artifact.semantic.policy_ref:
            raise ValueError("PROMOTION_POLICY_ORIGINAL_IDENTITY_REQUIRED")
        return artifact

    @staticmethod
    def effective(current: CurrentPromotionPolicy) -> EffectivePolicy:
        """Project a native current read, including that lane's pinned probation."""
        values = {entry.key: entry.native() for entry in current.producer_values}
        trades, days = (
            values.get("promo.probation.min_trades"),
            values.get("promo.probation.min_days"),
        )
        if any(value is not None and type(value) is not int for value in (trades, days)):
            raise ValueError("PROMOTION_POLICY_NATIVE_PROBATION_TYPE_REQUIRED")
        probation = (
            ProbationPolicy(trades, days) if type(trades) is int and type(days) is int else None
        )
        semantic = current.stored.artifact.semantic
        return EffectivePolicy(
            receipt=OwnerReceipt(current.stored.reference, current.stored.published_utc_ns),
            policy_ref=semantic.policy_ref,
            active_values=current.active_values,
            producer_values=current.producer_values,
            producer_policy_ref=semantic.policy_ref,
            producer_policy_sha256=semantic.policy_sha256,
            probation=probation,
            min_n_floor=semantic.min_n_floor,
        )
