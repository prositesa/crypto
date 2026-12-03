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
from trader_domain.promotion_models import _NATIVE_EVIDENCE_REFERENCE as _NATIVE_EVIDENCE_REFERENCE  # noqa: PLC0414 -- Preserve the original private compatibility export.
from trader_domain.promotion_models import _PLAIN_REFERENCE as _PLAIN_REFERENCE  # noqa: PLC0414 -- Preserve the original private compatibility export.
from trader_domain.promotion_models import _STRATEGY_REFERENCE as _STRATEGY_REFERENCE  # noqa: PLC0414 -- Preserve the original private compatibility export.
from trader_domain.promotion_models import (
    INT64_MAX,
    MAX_CANDIDATES,
    MAX_CRITERIA,
    MAX_DOCUMENT_BYTES,
    MAX_PARTICIPANTS,
    MAX_PINS,
    MAX_POLICY_VALUES,
    MAX_SOURCES,
    AllocationPolicy,
    CoreAllocationData,
    CoreAuditOwnerSource,
    CoreEvaluationContext,
    CorePromotionEvaluation,
    CorePromotionUnavailable,
    CoreUninitializedPromotionResult,
    Count,
    CriterionRecord,
    CurrentOwnerEvidence,
    NativeOwnerSource,
    ObserveStartInput,
    ObserveStartResult,
    PolicyEntry,
    PolicyPin,
    PromotionBundleDecision,
    PromotionBundleResult,
    PromotionCommand,
    PromotionDecision,
    PromotionEvaluation,
    PromotionInput,
    PromotionModel,
    PromotionMonitorInput,
    PromotionMonitorMetadata,
    PromotionMonitorRegistration,
    PromotionMonitorResult,
    PromotionMonitorUninitializedResult,
    PromotionNiche,
    PromotionParticipantChange,
    PromotionParticipantSnapshot,
    PromotionPendingEffect,
    PromotionResult,
    PromotionSnapshot,
    PromotionStageAssignment,
    PromotionState,
    PromotionUnavailable,
    PromotionUninitializedResult,
    Ref,
    Sequence,
    Sha256,
    Share,
    SourceDocument,
    SourceKind,
    SourceReference,
    StoredPromotionCommand,
    StoredPromotionResult,
    UninitializedPromotionResult,
    decode_promotion_input,
    decode_promotion_result,
)
from trader_domain.promotion_models import _monitor_result as _monitor_result  # noqa: PLC0414 -- Preserve the original private compatibility export.
from trader_domain.promotion_models import _NativeEvidenceRef as _NativeEvidenceRef  # noqa: PLC0414 -- Preserve the original private compatibility export.
from trader_domain.promotion_models import _stored_kind as _stored_kind  # noqa: PLC0414 -- Preserve the original private compatibility export.
from trader_domain.risk_intent import StrategyVersionId

__all__ = [
    "INT64_MAX",
    "LIVE_TIERS",
    "MAX_CANDIDATES",
    "MAX_CRITERIA",
    "MAX_DOCUMENT_BYTES",
    "MAX_PARTICIPANTS",
    "MAX_PINS",
    "MAX_POLICY_VALUES",
    "MAX_SOURCES",
    "RETUNE_GRID_POLICY",
    "AllocPolicy",
    "AllocationPolicy",
    "Annotated",
    "BaseModel",
    "ConfigDict",
    "CoreAllocationData",
    "CoreAuditOwnerSource",
    "CoreEvaluationContext",
    "CorePromotionEvaluation",
    "CorePromotionUnavailable",
    "CoreUninitializedPromotionResult",
    "Count",
    "CriterionRecord",
    "CurrentOwnerEvidence",
    "Decimal",
    "DemotionPin",
    "DeskVerdict",
    "EvaluationTrigger",
    "Field",
    "Gate",
    "LearnRef",
    "Literal",
    "LiveSubState",
    "MonitorObservation",
    "MonitorPolicyPacket",
    "NativeOwnerSource",
    "ObserveStartInput",
    "ObserveStartResult",
    "PendingGateAction",
    "PolicyEntry",
    "PolicyPin",
    "PolicyValue",
    "PromotionBundleDecision",
    "PromotionBundleResult",
    "PromotionCommand",
    "PromotionDecision",
    "PromotionEvaluation",
    "PromotionInput",
    "PromotionModel",
    "PromotionMonitorInput",
    "PromotionMonitorMetadata",
    "PromotionMonitorRegistration",
    "PromotionMonitorResult",
    "PromotionMonitorUninitializedResult",
    "PromotionNiche",
    "PromotionParticipantChange",
    "PromotionParticipantSnapshot",
    "PromotionPendingEffect",
    "PromotionResult",
    "PromotionSnapshot",
    "PromotionStageAssignment",
    "PromotionState",
    "PromotionUnavailable",
    "PromotionUninitializedResult",
    "Ref",
    "RowOutcome",
    "Self",
    "Sequence",
    "Sha256",
    "Share",
    "SourceDocument",
    "SourceKind",
    "SourceReference",
    "Stage",
    "StoredPromotionCommand",
    "StoredPromotionResult",
    "StrEnum",
    "StrategyVersionId",
    "StrictBool",
    "StrictInt",
    "StrictStr",
    "TypeAdapter",
    "UninitializedPromotionResult",
    "annotations",
    "canonical_bytes",
    "canonical_sha256",
    "content_id",
    "decode_promotion_input",
    "decode_promotion_result",
    "loads_strict",
    "model_validator",
]
