"""Candidate-only LR11 planned-risk originals and actual executed entry quantities.

These records grant no trading/report authority and contain no PnL, trade R or
completed-trade claim. The original LIMIT entry and initial declared stop stay
separate from the approved worst entry and tightened executable stop. A pending
request has no risk-unit denominator. Only joined actual entry fills create one.
"""

from decimal import Decimal
from fractions import Fraction
from typing import Annotated, Literal

from pydantic import Field

from trader_domain.contract_family import ContractFamily, QuantityUnit
from trader_domain.exchange_models import Asset, PositionDirection, Side
from trader_domain.exec_ids import DispatchPurpose, Ownership
from trader_domain.initial_risk import linear_initial_risk
from trader_domain.lab_spec import JobSpec
from trader_domain.lab_vocab import LabModel, Nanoseconds, RawDecimal, Ref
from trader_domain.latency_model import Profile
from trader_domain.learn_records import MAX_EXECUTION_LEGS, ExactRatio
from trader_domain.risk_inputs import InstrumentRiskSpec
from trader_domain.risk_intent import NEW_TRADE_ACTIONS, RiskBook, TradeIntent, WorkingType
from trader_domain.risk_records import Sha256Hex, content_hash
from trader_domain.risk_verdict import ApprovedOrderIntent, RiskVerdict, VerdictDecision
from trader_domain.venue_content import core_content
from trader_domain.venue_core import CoreSnapshot
from trader_domain.venues import InstrumentKey

Positive = Annotated[RawDecimal, Field(gt=0)]


class OriginalRiskUnitCandidate(LabModel):
    job_sha256: Sha256Hex
    batch_id: Sha256Hex
    profile: Profile
    decision_ns: Nanoseconds
    key: InstrumentKey
    side: Side
    intent_id: Ref
    intent_sha256: Sha256Hex
    verdict_hash: Sha256Hex
    approval_hash: Sha256Hex
    inputs_hash: Sha256Hex
    limit_set_hash: Sha256Hex
    instrument_sha256: Sha256Hex
    instrument_as_of_ns: Nanoseconds
    planned_entry: Positive
    initial_stop: Positive
    initial_stop_working_type: WorkingType
    approved_entry: Positive
    approved_stop: Positive
    approved_quantity: Positive
    contract_multiplier: Positive
    settlement_asset: Asset


class OriginalEntryFill(LabModel):
    """The original order's fill ordinal, content identity, time and native quantity."""

    fill_index: Nanoseconds
    fill_sha256: Sha256Hex
    exchange_ns: Nanoseconds
    quantity: Positive
    price: Positive


class FilledOriginalRiskUnitCandidate(LabModel):
    original: OriginalRiskUnitCandidate
    order_id: Ref
    request_sha256: Sha256Hex
    engine_profile_ref: Ref
    snapshot_sha256: Sha256Hex
    entry_fills: Annotated[
        tuple[OriginalEntryFill, ...], Field(min_length=1, max_length=MAX_EXECUTION_LEGS)
    ]
    actual_entry_quantity: ExactRatio
    risk_unit: ExactRatio
    kind: Literal["ORIGINAL_FILLED_RISK_CANDIDATE"] = "ORIGINAL_FILLED_RISK_CANDIDATE"


def original_risk_unit_candidate(  # noqa: PLR0913 -- Eight independent original records identify this join.
    *,
    job: JobSpec,
    batch_id: str,
    profile: Profile,
    decision_ns: int,
    intent: TradeIntent,
    verdict: RiskVerdict,
    approval: ApprovedOrderIntent,
    instrument: InstrumentRiskSpec,
) -> OriginalRiskUnitCandidate:
    """Join the actual accepted originals; no approval or execution is created."""
    if (
        job.context.book is not RiskBook.BACKTEST
        or intent.book is not RiskBook.BACKTEST
        or verdict.book is not intent.book
        or approval.book is not intent.book
        or intent.action not in NEW_TRADE_ACTIONS
        or verdict.decision is VerdictDecision.REJECTED
        or verdict.intent_id != intent.intent_id
        or approval.intent_id != intent.intent_id
        or approval.verdict_hash != verdict.verdict_hash
        or approval.inputs_hash != verdict.inputs_hash
        or approval.limit_set_hash != job.context.limit_set_hash
        or verdict.limit_set_hash != approval.limit_set_hash
        or approval.quantity != verdict.approved_quantity
        or approval.key != intent.instrument_key
        or instrument.key != approval.key
        or instrument.family is not ContractFamily.CRYPTO_PERPETUAL
        or approval.family is not instrument.family
        or approval.margin_asset != instrument.margin_asset
        or instrument.as_of_utc_ns > decision_ns
        or not job.experiment.window.start_ns <= decision_ns < job.experiment.window.end_ns
    ):
        raise ValueError(
            "candidate requires the same accepted BACKTEST intent/verdict/approval/spec/job"
        )
    if (
        intent.entry_price is None
        or intent.protection is None
        or intent.protection.stop is None
        or approval.entry_price is None
    ):
        raise ValueError(
            "original planned LIMIT entry and initial stop are required, never inferred"
        )
    entry, stop = Decimal(intent.entry_price), Decimal(intent.protection.stop.trigger_price)
    expected_side = Side.BUY if intent.entry_direction is PositionDirection.LONG else Side.SELL
    if approval.side is not expected_side or (
        entry <= stop if approval.side is Side.BUY else entry >= stop
    ):
        raise ValueError("the original planned entry/initial stop retain the accepted loss side")
    if instrument.quantity_unit is QuantityUnit.BASE:
        multiplier = Decimal(1)
    elif (
        instrument.quantity_unit is QuantityUnit.CONTRACT_LINEAR
        and instrument.contract_value is not None
    ):
        multiplier = instrument.contract_value
    else:
        raise ValueError("LR11 candidate supports original linear perpetual quantity units")
    return OriginalRiskUnitCandidate(
        job_sha256=job.digest(),
        batch_id=batch_id,
        profile=profile,
        decision_ns=decision_ns,
        key=instrument.key,
        side=approval.side,
        intent_id=intent.intent_id,
        intent_sha256=content_hash(intent),
        verdict_hash=verdict.verdict_hash,
        approval_hash=approval.approval_hash,
        inputs_hash=verdict.inputs_hash,
        limit_set_hash=approval.limit_set_hash,
        instrument_sha256=content_hash(instrument),
        instrument_as_of_ns=instrument.as_of_utc_ns,
        planned_entry=entry,
        initial_stop=stop,
        initial_stop_working_type=intent.protection.stop.working_type,
        approved_entry=approval.entry_price,
        approved_stop=approval.stop.trigger_price,
        approved_quantity=approval.quantity,
        contract_multiplier=multiplier,
        settlement_asset=instrument.margin_asset,
    )


def filled_original_risk_unit_candidate(
    original: OriginalRiskUnitCandidate, snapshot: CoreSnapshot, *, order_id: str
) -> FilledOriginalRiskUnitCandidate | None:
    """LR11 on the actual joined entry-fill prefix; an unfilled request stays unknown."""
    policy = snapshot.profile.external_match or snapshot.profile.maker_queue
    if policy is None or policy.profile != original.profile.value:
        raise ValueError("actual snapshot retains the original BASE/STRESS counterfactual")
    order = next((item for item in snapshot.orders if item.order_id == order_id), None)
    if order is None:
        raise ValueError("the original entry order is absent from this actual snapshot")
    request = order.request
    if (
        request.scope.book is not RiskBook.BACKTEST
        or request.key != original.key
        or request.side is not original.side
        or request.dispatch_key.intent_id != original.intent_id
        or request.dispatch_key.purpose is not DispatchPurpose.PRIMARY
        or request.reduce_only
        or request.quantity > original.approved_quantity
        or order.ownership is not Ownership.OWN
    ):
        raise ValueError("risk-unit quantity comes from this original accepted entry order")
    if not order.fills:
        return None
    if any(
        fill.order_id != order.order_id
        or fill.liquidation
        or fill.adl
        or fill.utc_ns < original.decision_ns
        for fill in order.fills
    ):
        raise ValueError("only this actual post-decision entry fill prefix contributes quantity")
    quantity = sum((Fraction(fill.quantity) for fill in order.fills), Fraction(0))
    if not 0 < quantity <= Fraction(request.quantity):
        raise ValueError("actual entry fill quantity is positive and cannot exceed its request")
    risk = linear_initial_risk(
        planned_entry=original.planned_entry,
        initial_stop=original.initial_stop,
        quantity=quantity,
        contract_multiplier=original.contract_multiplier,
    )
    if risk <= 0:
        raise ValueError("the original planned-risk unit is positive")
    return FilledOriginalRiskUnitCandidate(
        original=original,
        order_id=order.order_id,
        request_sha256=content_hash(request),
        engine_profile_ref=snapshot.profile.profile_id,
        snapshot_sha256=content_hash(core_content(snapshot)),
        entry_fills=tuple(
            OriginalEntryFill(
                fill_index=index,
                fill_sha256=content_hash(core_content(fill)),
                exchange_ns=fill.utc_ns,
                quantity=fill.quantity,
                price=fill.price,
            )
            for index, fill in enumerate(order.fills)
        ),
        actual_entry_quantity=ExactRatio.of(quantity),
        risk_unit=ExactRatio.of(risk),
    )
