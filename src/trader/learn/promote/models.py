"""Compatibility imports for the original promotion DATA models.

The neutral module owns every definition; this path keeps the original objects.
"""

# Same-name aliases are intentional strict type reexports of the legacy API.
# ruff: noqa: PLC0414

from __future__ import annotations

from decimal import (
    Decimal as Decimal,
)
from enum import (
    StrEnum as StrEnum,
)
from typing import (
    Annotated as Annotated,
)
from typing import (
    Literal as Literal,
)
from typing import (
    Self as Self,
)

from pydantic import (
    BaseModel as BaseModel,
)
from pydantic import (
    ConfigDict as ConfigDict,
)
from pydantic import (
    Field as Field,
)
from pydantic import (
    StrictBool as StrictBool,
)
from pydantic import (
    StrictInt as StrictInt,
)
from pydantic import (
    StrictStr as StrictStr,
)
from pydantic import (
    TypeAdapter as TypeAdapter,
)
from pydantic import (
    model_validator as model_validator,
)

from trader_domain.canonical_json import (
    canonical_bytes as canonical_bytes,
)
from trader_domain.canonical_json import (
    canonical_sha256 as canonical_sha256,
)
from trader_domain.canonical_json import (
    content_id as content_id,
)
from trader_domain.canonical_json import (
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
)
from trader_domain.promo_desk import (
    EvaluationTrigger as EvaluationTrigger,
)
from trader_domain.promo_gate import (
    RowOutcome as RowOutcome,
)
from trader_domain.promo_pin import (
    DemotionPin as DemotionPin,
)
from trader_domain.promo_pin import (
    PolicyValue as PolicyValue,
)
from trader_domain.promo_stage import (
    LIVE_TIERS as LIVE_TIERS,
)
from trader_domain.promo_stage import (
    LiveSubState as LiveSubState,
)
from trader_domain.promo_stage import (
    Stage as Stage,
)
from trader_domain.promotion_models import (
    _NATIVE_EVIDENCE_REFERENCE as _NATIVE_EVIDENCE_REFERENCE,
)
from trader_domain.promotion_models import (
    _PLAIN_REFERENCE as _PLAIN_REFERENCE,
)
from trader_domain.promotion_models import (
    _STRATEGY_REFERENCE as _STRATEGY_REFERENCE,
)
from trader_domain.promotion_models import (
    INT64_MAX as INT64_MAX,
)
from trader_domain.promotion_models import (
    MAX_CANDIDATES as MAX_CANDIDATES,
)
from trader_domain.promotion_models import (
    MAX_CRITERIA as MAX_CRITERIA,
)
from trader_domain.promotion_models import (
    MAX_DOCUMENT_BYTES as MAX_DOCUMENT_BYTES,
)
from trader_domain.promotion_models import (
    MAX_PARTICIPANTS as MAX_PARTICIPANTS,
)
from trader_domain.promotion_models import (
    MAX_PINS as MAX_PINS,
)
from trader_domain.promotion_models import (
    MAX_POLICY_VALUES as MAX_POLICY_VALUES,
)
from trader_domain.promotion_models import (
    MAX_SOURCES as MAX_SOURCES,
)
from trader_domain.promotion_models import (
    AllocationPolicy as AllocationPolicy,
)
from trader_domain.promotion_models import (
    CoreAllocationData as CoreAllocationData,
)
from trader_domain.promotion_models import (
    CoreAuditOwnerSource as CoreAuditOwnerSource,
)
from trader_domain.promotion_models import (
    CoreEvaluationContext as CoreEvaluationContext,
)
from trader_domain.promotion_models import (
    CorePromotionEvaluation as CorePromotionEvaluation,
)
from trader_domain.promotion_models import (
    CorePromotionUnavailable as CorePromotionUnavailable,
)
from trader_domain.promotion_models import (
    CoreUninitializedPromotionResult as CoreUninitializedPromotionResult,
)
from trader_domain.promotion_models import (
    Count as Count,
)
from trader_domain.promotion_models import (
    CriterionRecord as CriterionRecord,
)
from trader_domain.promotion_models import (
    CurrentOwnerEvidence as CurrentOwnerEvidence,
)
from trader_domain.promotion_models import (
    NativeOwnerSource as NativeOwnerSource,
)
from trader_domain.promotion_models import (
    ObserveStartInput as ObserveStartInput,
)
from trader_domain.promotion_models import (
    ObserveStartResult as ObserveStartResult,
)
from trader_domain.promotion_models import (
    PolicyEntry as PolicyEntry,
)
from trader_domain.promotion_models import (
    PolicyPin as PolicyPin,
)
from trader_domain.promotion_models import (
    PromotionBundleDecision as PromotionBundleDecision,
)
from trader_domain.promotion_models import (
    PromotionBundleResult as PromotionBundleResult,
)
from trader_domain.promotion_models import (
    PromotionCommand as PromotionCommand,
)
from trader_domain.promotion_models import (
    PromotionDecision as PromotionDecision,
)
from trader_domain.promotion_models import (
    PromotionEvaluation as PromotionEvaluation,
)
from trader_domain.promotion_models import (
    PromotionInput as PromotionInput,
)
from trader_domain.promotion_models import (
    PromotionModel as PromotionModel,
)
from trader_domain.promotion_models import (
    PromotionNiche as PromotionNiche,
)
from trader_domain.promotion_models import (
    PromotionParticipantChange as PromotionParticipantChange,
)
from trader_domain.promotion_models import (
    PromotionParticipantSnapshot as PromotionParticipantSnapshot,
)
from trader_domain.promotion_models import (
    PromotionResult as PromotionResult,
)
from trader_domain.promotion_models import (
    PromotionSnapshot as PromotionSnapshot,
)
from trader_domain.promotion_models import (
    PromotionStageAssignment as PromotionStageAssignment,
)
from trader_domain.promotion_models import (
    PromotionState as PromotionState,
)
from trader_domain.promotion_models import (
    PromotionUnavailable as PromotionUnavailable,
)
from trader_domain.promotion_models import (
    PromotionUninitializedResult as PromotionUninitializedResult,
)
from trader_domain.promotion_models import (
    Ref as Ref,
)
from trader_domain.promotion_models import (
    Sequence as Sequence,
)
from trader_domain.promotion_models import (
    Sha256 as Sha256,
)
from trader_domain.promotion_models import (
    Share as Share,
)
from trader_domain.promotion_models import (
    SourceDocument as SourceDocument,
)
from trader_domain.promotion_models import (
    SourceKind as SourceKind,
)
from trader_domain.promotion_models import (
    SourceReference as SourceReference,
)
from trader_domain.promotion_models import (
    StoredPromotionResult as StoredPromotionResult,
)
from trader_domain.promotion_models import (
    UninitializedPromotionResult as UninitializedPromotionResult,
)
from trader_domain.promotion_models import (
    _NativeEvidenceRef as _NativeEvidenceRef,
)
from trader_domain.promotion_models import (
    _stored_kind as _stored_kind,
)
from trader_domain.promotion_models import (
    decode_promotion_input as decode_promotion_input,
)
from trader_domain.promotion_models import (
    decode_promotion_result as decode_promotion_result,
)
from trader_domain.risk_intent import (
    StrategyVersionId as StrategyVersionId,
)
