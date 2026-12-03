"""Compatibility imports for the original promotion DATA models.

The neutral module owns every definition; this path keeps the original objects.
"""

from __future__ import annotations

from decimal import (
    Decimal as Decimal,
)

from enum import (
    StrEnum as StrEnum,
)

from typing import (
    Annotated as Annotated,
    Literal as Literal,
    Self as Self,
)

from pydantic import (
    BaseModel as BaseModel,
    ConfigDict as ConfigDict,
    Field as Field,
    StrictBool as StrictBool,
    StrictInt as StrictInt,
    StrictStr as StrictStr,
    TypeAdapter as TypeAdapter,
    model_validator as model_validator,
)

from trader_domain.canonical_json import (
    canonical_bytes as canonical_bytes,
    canonical_sha256 as canonical_sha256,
    content_id as content_id,
    loads_strict as loads_strict,
)

from trader_domain.lab_retune_grid import (
    RETUNE_GRID_POLICY as RETUNE_GRID_POLICY,
)

from trader_domain.promo_alloc import (
    AllocPolicy as AllocPolicy,
)

from trader_domain.promo_criteria import (
    Gate as Gate,
)

from trader_domain.promo_desk import (
    DeskVerdict as DeskVerdict,
    EvaluationTrigger as EvaluationTrigger,
)

from trader_domain.promo_gate import (
    RowOutcome as RowOutcome,
)

from trader_domain.promo_pin import (
    DemotionPin as DemotionPin,
    PolicyValue as PolicyValue,
)

from trader_domain.promo_stage import (
    LIVE_TIERS as LIVE_TIERS,
    LiveSubState as LiveSubState,
    Stage as Stage,
)

from trader_domain.risk_intent import (
    StrategyVersionId as StrategyVersionId,
)

from trader_domain.promotion_models import (
    MAX_DOCUMENT_BYTES as MAX_DOCUMENT_BYTES,
    MAX_CANDIDATES as MAX_CANDIDATES,
    MAX_PARTICIPANTS as MAX_PARTICIPANTS,
    MAX_CRITERIA as MAX_CRITERIA,
    MAX_PINS as MAX_PINS,
    MAX_POLICY_VALUES as MAX_POLICY_VALUES,
    INT64_MAX as INT64_MAX,
    Ref as Ref,
    Sha256 as Sha256,
    Count as Count,
    Sequence as Sequence,
    Share as Share,
    _PLAIN_REFERENCE as _PLAIN_REFERENCE,
    _NativeEvidenceRef as _NativeEvidenceRef,
    _NATIVE_EVIDENCE_REFERENCE as _NATIVE_EVIDENCE_REFERENCE,
    _STRATEGY_REFERENCE as _STRATEGY_REFERENCE,
    PromotionModel as PromotionModel,
    SourceKind as SourceKind,
    MAX_SOURCES as MAX_SOURCES,
    SourceReference as SourceReference,
    SourceDocument as SourceDocument,
    AllocationPolicy as AllocationPolicy,
    PolicyEntry as PolicyEntry,
    PolicyPin as PolicyPin,
    PromotionState as PromotionState,
    PromotionNiche as PromotionNiche,
    PromotionInput as PromotionInput,
    ObserveStartInput as ObserveStartInput,
    CriterionRecord as CriterionRecord,
    CoreAuditOwnerSource as CoreAuditOwnerSource,
    NativeOwnerSource as NativeOwnerSource,
    CurrentOwnerEvidence as CurrentOwnerEvidence,
    CoreAllocationData as CoreAllocationData,
    CoreEvaluationContext as CoreEvaluationContext,
    PromotionEvaluation as PromotionEvaluation,
    CorePromotionEvaluation as CorePromotionEvaluation,
    PromotionDecision as PromotionDecision,
    PromotionParticipantSnapshot as PromotionParticipantSnapshot,
    PromotionParticipantChange as PromotionParticipantChange,
    PromotionBundleDecision as PromotionBundleDecision,
    PromotionSnapshot as PromotionSnapshot,
    PromotionStageAssignment as PromotionStageAssignment,
    PromotionResult as PromotionResult,
    ObserveStartResult as ObserveStartResult,
    PromotionBundleResult as PromotionBundleResult,
    PromotionUnavailable as PromotionUnavailable,
    CorePromotionUnavailable as CorePromotionUnavailable,
    PromotionUninitializedResult as PromotionUninitializedResult,
    UninitializedPromotionResult as UninitializedPromotionResult,
    CoreUninitializedPromotionResult as CoreUninitializedPromotionResult,
    PromotionCommand as PromotionCommand,
    StoredPromotionResult as StoredPromotionResult,
    _stored_kind as _stored_kind,
    decode_promotion_input as decode_promotion_input,
    decode_promotion_result as decode_promotion_result,
)
