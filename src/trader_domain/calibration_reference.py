"""Prospective model operands and native fill association; no observed-cost invention.

BT19 reference cost is a recorded-book walk at t_m, or a real LIVE fill paired
with its PAPER twin. P12 CostEstimate is the MODEL leg only. This record keeps
its exact quote terms and notional without inventing a Decimal bps conversion,
L2 reference, bucket, quality, statistical bound or calibration label.
"""

from __future__ import annotations

from enum import StrEnum
from typing import TYPE_CHECKING, Annotated

from pydantic import Field, TypeAdapter, model_validator

from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.cost_model import (
    CostEstimate,
    CostPolicy,
    CostRequest,
    CostTableRow,
    OwnConsumption,
    estimate_cost,
)
from trader_domain.exec_journal import DispatchRecord
from trader_domain.fill_calibration import CalibBucket, OrderKind
from trader_domain.guard_wire import GateOrigin
from trader_domain.lab_vocab import LabModel, Nanoseconds, Ref
from trader_domain.paper_results import PaperResultBatch, PaperResultQuality
from trader_domain.risk_intent import IntentOrigin, RiskBook, TradeIntent
from trader_domain.venue_core import CoreFill, CoreFillAudit
from trader_domain.venues import InstrumentKey

if TYPE_CHECKING:
    from trader_domain.learn_records import ExactRatio


class CostReferenceReason(StrEnum):
    SOURCE_CUT_MISSING = "SOURCE_CUT_MISSING"
    SOURCE_NOT_AVAILABLE_AT_DECISION = "SOURCE_NOT_AVAILABLE_AT_DECISION"
    COST_ROW_NOT_AVAILABLE_AT_DECISION = "COST_ROW_NOT_AVAILABLE_AT_DECISION"
    BUCKET_MISSING = "BUCKET_MISSING"
    MANUAL = "MANUAL"
    MODEL_UNKNOWN = "MODEL_UNKNOWN"
    RESULT_UNKNOWN = "RESULT_UNKNOWN"
    RESULT_INCOMPLETE = "RESULT_INCOMPLETE"
    FILL_MISSING = "FILL_MISSING"
    FILL_AUDIT_MISSING = "FILL_AUDIT_MISSING"
    FILL_CONTEXT_MISMATCH = "FILL_CONTEXT_MISMATCH"
    FILL_OUTSIDE_QUALITY_WINDOW = "FILL_OUTSIDE_QUALITY_WINDOW"
    FILL_BEFORE_DECISION = "FILL_BEFORE_DECISION"
    BUCKET_FILL_MISMATCH = "BUCKET_FILL_MISMATCH"
    PROFILE_MISMATCH = "PROFILE_MISMATCH"
    REFERENCE_COST_UNAVAILABLE = "REFERENCE_COST_UNAVAILABLE"
    BPS_BOUNDARY_UNAVAILABLE = "BPS_BOUNDARY_UNAVAILABLE"


class CalibrationSourceCut(LabModel):
    """Original producer coordinates, not an L2 book or a producer authority."""

    source_ref: Ref
    key: InstrumentKey
    book: RiskBook
    exchange_ns: Nanoseconds
    available_utc_ns: Nanoseconds
    received_mono_ns: Nanoseconds
    book_sequence: Nanoseconds | None


class CalibrationCostInputs(LabModel):
    """The original immutable P12 inputs BEFORE dispatch, retained without recosting."""

    row: CostTableRow
    request: CostRequest
    policy: CostPolicy
    prior_consumptions: tuple[OwnConsumption, ...]


class ProspectiveCostReference(LabModel):
    reference_id: Ref
    intent: TradeIntent
    dispatch: DispatchRecord
    inputs: CalibrationCostInputs
    source_cut: CalibrationSourceCut | None
    bucket: CalibBucket | None
    estimate: CostEstimate | None
    reasons: tuple[CostReferenceReason, ...]

    @model_validator(mode="after")
    def associated(self) -> ProspectiveCostReference:
        _association(self.intent, self.dispatch, self.inputs)
        return self

    @property
    def model_quote_cost(self) -> ExactRatio | None:
        terms = None if self.estimate is None else self.estimate.terms
        return None if terms is None else terms.model_total_quote


AnnotatedSequence = Annotated[int, Field(strict=True, ge=1)]


class CostReferenceJoin(LabModel):
    """Exact MODEL/fill DATA only; missing reference/bps never becomes a sample."""

    reference: ProspectiveCostReference
    paper_event_id: Ref
    paper_sequence: AnnotatedSequence
    paper_revision: AnnotatedSequence
    quality: PaperResultQuality
    fill_index: Nanoseconds
    fill: CoreFill | None
    fill_audit: CoreFillAudit | None
    reasons: tuple[CostReferenceReason, ...]


def _dispatch_origin_matches(intent: TradeIntent, dispatch: DispatchRecord) -> bool:
    if dispatch.origin is GateOrigin.SYSTEM:
        # Original protection/close dispatch facts, never authority from this DATA.
        return dispatch.reduce_only or dispatch.safety_exit
    return dispatch.origin.value == intent.origin.value


def _association(
    intent: TradeIntent, dispatch: DispatchRecord, inputs: CalibrationCostInputs
) -> None:
    request, row = inputs.request, inputs.row
    if (
        intent.book is not RiskBook.PAPER
        or dispatch.scope.book is not RiskBook.PAPER
        or request.book is not RiskBook.PAPER
        or dispatch.key.intent_id != intent.intent_id
        or dispatch.instrument != request.epoch.key
        or row.epoch != request.epoch
        or row.quote_currency != request.quote_currency
        or intent.venue is not dispatch.instrument.segment
        or intent.symbol != dispatch.instrument.symbol
        or dispatch.family is not request.epoch.family
        or not _dispatch_origin_matches(intent, dispatch)
        or dispatch.side is None
        or dispatch.side.value != ("BUY" if request.side.value == "LONG" else "SELL")
        or (
            intent.entry_direction is not None
            and request.side is not intent.entry_direction
            and not (
                dispatch.origin is GateOrigin.SYSTEM
                and (dispatch.reduce_only or dispatch.safety_exit)
            )
        )
    ):
        raise ValueError("original PAPER intent/dispatch/model units and listing must agree")


def prepare_cost_reference(
    reference_id: str,
    intent: TradeIntent,
    dispatch: DispatchRecord,
    inputs: CalibrationCostInputs,
    *,
    source_cut: CalibrationSourceCut | None,
    bucket: CalibBucket | None,
) -> ProspectiveCostReference:
    """Call the ORIGINAL estimator once before dispatch, with explicit absent facts."""
    _association(intent, dispatch, inputs)
    reasons: list[CostReferenceReason] = []
    decision = inputs.request.decision_ns
    if source_cut is None:
        reasons.append(CostReferenceReason.SOURCE_CUT_MISSING)
    elif source_cut.key != dispatch.instrument or source_cut.book is not intent.book:
        raise ValueError("original source cut belongs to the same PAPER instrument")
    elif source_cut.available_utc_ns > decision:
        reasons.append(CostReferenceReason.SOURCE_NOT_AVAILABLE_AT_DECISION)
    if bucket is None:
        reasons.append(CostReferenceReason.BUCKET_MISSING)
    elif bucket.family is not inputs.request.epoch.family:
        raise ValueError("original bucket family differs from the model instrument epoch")
    if max(inputs.row.as_of_ns, inputs.row.available_ns) > decision:
        reasons.append(CostReferenceReason.COST_ROW_NOT_AVAILABLE_AT_DECISION)
    if intent.origin is IntentOrigin.MANUAL:
        reasons.append(CostReferenceReason.MANUAL)
    estimate = None
    if not reasons:
        estimate = estimate_cost(
            inputs.row,
            inputs.request,
            inputs.policy,
            prior_consumptions=inputs.prior_consumptions,
        )
        if estimate.status == "UNKNOWN":
            reasons.append(CostReferenceReason.MODEL_UNKNOWN)
    return ProspectiveCostReference(
        reference_id=reference_id,
        intent=intent,
        dispatch=dispatch,
        inputs=inputs,
        source_cut=source_cut,
        bucket=bucket,
        estimate=estimate,
        reasons=tuple(reasons),
    )


def _fill(
    reference: ProspectiveCostReference, result: PaperResultBatch, index: int
) -> tuple[CoreFill | None, CoreFillAudit | None, tuple[CostReferenceReason, ...]]:
    engines = tuple(
        row
        for row in result.saved.transition.state.engines
        if row.profile.key == reference.dispatch.instrument
    )
    if len(engines) != 1 or index >= len(engines[0].fills):
        return None, None, (CostReferenceReason.FILL_MISSING,)
    contexts = tuple(
        row
        for row in result.saved.transition.state.contexts
        if row.dispatch_key == reference.dispatch.key
    )
    if len(contexts) != 1 or (
        contexts[0].origin != reference.dispatch.origin.value
        or contexts[0].decision_id != reference.intent.decision_id
        or contexts[0].strategy_version_id != reference.intent.strategy_version_id
    ):
        return None, None, (CostReferenceReason.FILL_CONTEXT_MISMATCH,)
    engine = engines[0]
    fill = engine.fills[index]
    if not result.from_utc_ns <= fill.utc_ns <= result.through_utc_ns:
        return None, None, (CostReferenceReason.FILL_OUTSIDE_QUALITY_WINDOW,)
    orders = tuple(row for row in engine.orders if row.order_id == fill.order_id)
    if (
        len(orders) != 1
        or orders[0].request.dispatch_key != reference.dispatch.key
        or orders[0].request.client_id != reference.dispatch.client_id
    ):
        return None, None, (CostReferenceReason.FILL_MISSING,)
    audits = tuple(row for row in engine.fill_audits if row.fill_index == index)
    if len(audits) != 1:
        return fill, None, (CostReferenceReason.FILL_AUDIT_MISSING,)
    audit = audits[0]
    reasons = []
    if fill.utc_ns < reference.inputs.request.decision_ns:
        reasons.append(CostReferenceReason.FILL_BEFORE_DECISION)
    if reference.estimate is not None and audit.profile != reference.estimate.profile.value:
        reasons.append(CostReferenceReason.PROFILE_MISMATCH)
    bucket = reference.bucket
    if bucket is not None and (
        (bucket.order_kind is OrderKind.MAKER and not fill.maker)
        or (bucket.order_kind is OrderKind.TAKER and fill.maker)
    ):
        reasons.append(CostReferenceReason.BUCKET_FILL_MISMATCH)
    return fill, audit, tuple(reasons)


def join_cost_reference(
    reference: ProspectiveCostReference, result: PaperResultBatch, *, fill_index: int
) -> CostReferenceJoin:
    """Associate only the actual saved fill. The caller supplies the FRESH quality cut.

    No latest market read, PnL/fee reconstruction or planned-as-observed conversion
    occurs here. A later genuine t_m reference and original numeric boundary are
    needed before these facts can form a CalibrationObservation.
    """
    if type(fill_index) is not int or fill_index < 0:
        raise ValueError("original nonnegative fill index required")
    if result.saved.transition.scope != reference.dispatch.scope:
        raise ValueError("actual PAPER result belongs to the original dispatch scope")
    reasons = list(reference.reasons)
    fill, audit = None, None
    if result.quality is PaperResultQuality.UNKNOWN:
        reasons.append(CostReferenceReason.RESULT_UNKNOWN)
    elif result.quality is PaperResultQuality.INCOMPLETE:
        reasons.append(CostReferenceReason.RESULT_INCOMPLETE)
    elif reference.intent.origin is not IntentOrigin.MANUAL:
        fill, audit, missing = _fill(reference, result, fill_index)
        reasons.extend(missing)
    reasons.extend(
        (
            CostReferenceReason.REFERENCE_COST_UNAVAILABLE,
            CostReferenceReason.BPS_BOUNDARY_UNAVAILABLE,
        )
    )
    return CostReferenceJoin(
        reference=reference,
        paper_event_id=result.saved.event_id,
        paper_sequence=result.saved.sequence,
        paper_revision=result.saved.revision,
        quality=result.quality,
        fill_index=fill_index,
        fill=fill,
        fill_audit=audit,
        reasons=tuple(reasons),
    )


def encode_cost_reference(value: ProspectiveCostReference, *, max_bytes: int) -> bytes:
    if type(max_bytes) is not int or max_bytes <= 0:
        raise ValueError("explicit positive cost-reference wire budget required")
    encoded = canonical_bytes(loads_strict(TypeAdapter(ProspectiveCostReference).dump_json(value)))
    if len(encoded) > max_bytes:
        raise ValueError("prospective cost-reference payload exceeds its original budget")
    return encoded


def decode_cost_reference(raw: bytes, *, max_bytes: int) -> ProspectiveCostReference:
    if type(max_bytes) is not int or max_bytes <= 0 or type(raw) is not bytes:
        raise ValueError("bounded original cost-reference bytes required")
    if not 0 < len(raw) <= max_bytes:
        raise ValueError("prospective cost-reference payload exceeds its original budget")
    value = ProspectiveCostReference.from_bytes(raw)
    if encode_cost_reference(value, max_bytes=max_bytes) != raw:
        raise ValueError("original canonical cost-reference bytes required")
    return value
