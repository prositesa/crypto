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
from trader_domain.canonical_json import canonical_sha256
from trader_domain.lab_retune_grid import RETUNE_GRID_POLICY
from trader_domain.promo_pin import PolicyValue, effective_values
from trader_domain.promo_stage import ProbationPolicy
from trader_domain.promotion_models import (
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
from trader_domain.promotion_policy_values import criterion_policy_values
from trader_domain.risk_intent import StrategyVersionId

if TYPE_CHECKING:
    from collections.abc import Mapping as Mapping  # noqa: PLC0414 -- Preserve the original type-only export.

    from trader.store.audit_db import AuditHead as AuditHead  # noqa: PLC0414 -- Preserve the original type-only export.
    from trader.store.repos.promotion_policy import CurrentPromotionPolicy
    from trader_domain.promotion_models import PromotionState as PromotionState  # noqa: PLC0414 -- Preserve the original type-only export.

from trader.store.promotion_policy_records import _MAX_MEMBERS as _MAX_MEMBERS  # noqa: PLC0414 -- Preserve the original private compatibility export.
from trader.store.promotion_policy_records import (
    POLICY_ACTION,
    POLICY_COMPONENT,
    Entries,
    PolicyConfigurationReference,
    PolicyLaneIdentity,
    PolicyLaneProof,
    PolicyMember,
    PolicySemanticBundle,
    PolicyStateReference,
    PromotionPolicyArtifact,
    StoredPromotionPolicy,
    lane_digest,
    lane_values,
    policy_entries,
)
from trader.store.promotion_policy_records import _ordered as _ordered  # noqa: PLC0414 -- Preserve the original private compatibility export.

__all__ = [
    "MAX_POLICY_VALUES",
    "MIN_N_FLOOR",
    "POLICY_ACTION",
    "POLICY_COMPONENT",
    "RELATIVE_LIVE_CAP",
    "RETUNE_GRID_POLICY",
    "TYPE_CHECKING",
    "Annotated",
    "Count",
    "EffectivePolicy",
    "Entries",
    "Field",
    "Final",
    "Literal",
    "OwnerReceipt",
    "PolicyConfigurationReference",
    "PolicyEntry",
    "PolicyLaneIdentity",
    "PolicyLaneProof",
    "PolicyMember",
    "PolicySemanticBundle",
    "PolicyStateReference",
    "PolicyValue",
    "ProbationPolicy",
    "PromotionModel",
    "PromotionPolicyArtifact",
    "PromotionPolicySource",
    "Ref",
    "Self",
    "Sequence",
    "Sha256",
    "SourceDocument",
    "SourceKind",
    "SourceReference",
    "StoredPromotionPolicy",
    "StrategyVersionId",
    "annotations",
    "canonical_sha256",
    "criterion_policy_values",
    "dataclass",
    "effective_values",
    "lane_digest",
    "lane_values",
    "model_validator",
    "policy_entries",
    "project_promotion_policy",
]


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
