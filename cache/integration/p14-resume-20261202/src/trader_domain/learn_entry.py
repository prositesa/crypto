"""Partial learning DATA projected from one original accepted entry and risk record.

The original publisher supplies the same TradeIntent, RiskVerdict, entry approval
and RiskCheckRecord. Canonical full-intent binding matters: intent_id deliberately
omits sizing, prices, decision and timestamps. Existing GateAnswer/approval
checks retain their original consistency rules; they do not authenticate a
publication, authorize execution or establish durable native custody here.

No risk evaluation, account read, clock or price reconstruction occurs. An original
USED trace supplies its converted request, ordered operands and actual Kelly state.
Without it, only a RISK_FRACTION request is copied; NOTIONAL_FRACTION stays unknown.
Approved risk remains the verdict's max_loss_fraction. Native operands are kept in
their own vocabulary. A recorded USED Kelly state may reference the sealed risk
record containing it; that reference neither names an earlier state row nor
establishes native ENTRY custody. No m_learn operand is invented.
The legacy None path keeps its original bytes and explicit missing facts.
P10 retains the original opening plan and planned entry; the approval's worst
entry price is never substituted for it.
"""

from __future__ import annotations

from enum import StrEnum
from typing import TYPE_CHECKING, Annotated, Literal, Self

from pydantic import Field, model_validator

from trader_domain.canonical_json import canonical_bytes
from trader_domain.exchange_models import PositionDirection, Side
from trader_domain.lab_vocab import LabModel, Nanoseconds, Ref
from trader_domain.learn_records import MultiplierRecord, Share  # noqa: TC001 -- Pydantic resolves DTO fields.
from trader_domain.risk_intent import (
    NEW_TRADE_ACTIONS,
    DecisionRef,
    IntentEffect,
    OrderKind,
    RiskBook,
    SizingBasis,
    StrategyVersionId,
    parse_intent_json,
)
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_records import Sha256Hex, content_hash, plain_object
from trader_domain.risk_sizing import KellyPhase  # noqa: TC001 -- Pydantic resolves DTO fields.
from trader_domain.risk_trace import UsedRiskMultiplier, UsedRiskTrace  # noqa: TC001 -- Pydantic resolves original DTO fields.
from trader_domain.risk_verdict import NotNegative, RiskVerdict, VerdictDecision
from trader_domain.venues import InstrumentKey  # noqa: TC001 -- Pydantic resolves DTO fields.

if TYPE_CHECKING:
    from trader_domain.risk_intent import TradeIntent
    from trader_domain.risk_records import RiskCheckRecord
    from trader_domain.risk_verdict import ApprovedOrderIntent


class EntryProjectionError(ValueError):
    """The supplied originals do not describe the same accepted opening entry."""


class EntryMissingReason(StrEnum):
    MULTIPLIER_CHAIN_NOT_RECORDED = "MULTIPLIER_CHAIN_NOT_RECORDED"
    M_LEARN_NOT_RECORDED = "M_LEARN_NOT_RECORDED"
    KELLY_PHASE_NOT_RECORDED = "KELLY_PHASE_NOT_RECORDED"
    KELLY_STATE_REF_NOT_RECORDED = "KELLY_STATE_REF_NOT_RECORDED"
    REQUESTED_RISK_REQUIRES_ORIGINAL_CONVERSION = (  # fence-guard: REAL Risk units unavailable.
        "REQUESTED_RISK_REQUIRES_ORIGINAL_CONVERSION"
    )
    APPROVED_RISK_FRACTION_NOT_RECORDED = "APPROVED_RISK_FRACTION_NOT_RECORDED"
    DECISION_ID_NOT_RECORDED = "DECISION_ID_NOT_RECORDED"
    POLICY_HASH_NOT_RECORDED = "POLICY_HASH_NOT_RECORDED"
    DERIVED_HASH_NOT_RECORDED = "DERIVED_HASH_NOT_RECORDED"
    DECISION_CONTEXT_NOT_RECORDED = "DECISION_CONTEXT_NOT_RECORDED"
    APPROVAL_PROVENANCE_NOT_RECORDED = "APPROVAL_PROVENANCE_NOT_RECORDED"


class EntryRiskProjection(LabModel):
    """Immutable partial DATA; hashes are source references, never native authority."""

    schema_version: Literal[1] = 1
    book: RiskBook
    key: InstrumentKey
    intent_id: Ref
    intent_sha256: Sha256Hex
    strategy_version_id: StrategyVersionId
    decision_id: DecisionRef | None
    verdict_hash: Sha256Hex
    approval_hash: Sha256Hex
    risk_record_hash: Sha256Hex
    risk_record_at_utc_ns: Nanoseconds
    limit_set_hash: Sha256Hex
    inputs_hash: Sha256Hex
    derived_hash: Sha256Hex | None
    policy_hash: Sha256Hex | None
    decision_context_sha256: Sha256Hex | None
    provenance_sha256: Sha256Hex | None
    requested_sizing_basis: SizingBasis
    requested_sizing_value: Share
    requested_risk_fraction: Share | None
    approved_risk_fraction: NotNegative | None
    multiplier_chain: tuple[MultiplierRecord, ...] | tuple[UsedRiskMultiplier, ...] | None
    m_learn: Annotated[NotNegative, Field(le=1)] | None
    kelly_phase: KellyPhase | None
    kelly_state_ref: Ref | None
    missing: tuple[EntryMissingReason, ...]
    used_risk_trace: UsedRiskTrace | None = Field(
        default=None, exclude_if=lambda value: value is None
    )

    @model_validator(mode="after")
    def explicit_missing(self) -> Self:
        reasons = {  # fence-guard: REAL Risk units unavailable.
            reason
            for value, reason in (
                (self.multiplier_chain, EntryMissingReason.MULTIPLIER_CHAIN_NOT_RECORDED),
                (self.m_learn, EntryMissingReason.M_LEARN_NOT_RECORDED),
                (self.kelly_phase, EntryMissingReason.KELLY_PHASE_NOT_RECORDED),
                (self.kelly_state_ref, EntryMissingReason.KELLY_STATE_REF_NOT_RECORDED),
                (
                    self.requested_risk_fraction,
                    EntryMissingReason.REQUESTED_RISK_REQUIRES_ORIGINAL_CONVERSION,
                ),
                (
                    self.approved_risk_fraction,
                    EntryMissingReason.APPROVED_RISK_FRACTION_NOT_RECORDED,
                ),
                (self.decision_id, EntryMissingReason.DECISION_ID_NOT_RECORDED),
                (self.policy_hash, EntryMissingReason.POLICY_HASH_NOT_RECORDED),
                (self.derived_hash, EntryMissingReason.DERIVED_HASH_NOT_RECORDED),
                (self.decision_context_sha256, EntryMissingReason.DECISION_CONTEXT_NOT_RECORDED),
                (self.provenance_sha256, EntryMissingReason.APPROVAL_PROVENANCE_NOT_RECORDED),
            )
            if value is None
        }
        if self.missing != tuple(reason for reason in EntryMissingReason if reason in reasons):
            raise EntryProjectionError("ENTRY_PROJECTION_MISSING_FACTS_CHANGED")
        return self


def _same_approval(
    intent: TradeIntent, verdict: RiskVerdict, approval: ApprovedOrderIntent
) -> None:
    """Original verifier _shape/_price_shape equalities, without recalculation."""
    GateAnswer(verdict=verdict, approval=approval)
    approval.verify()
    if approval.used_risk_trace != verdict.used_risk_trace:
        raise EntryProjectionError("ENTRY_APPROVAL_USED_RISK_TRACE_CHANGED")
    if (
        approval.key != intent.instrument_key
        or approval.quantity != verdict.approved_quantity
        or approval.target_leverage != verdict.effective_leverage
        or approval.target_margin_type != verdict.margin_type
        or approval.margin_asset != verdict.margin_asset
        or approval.limit_set_hash != verdict.limit_set_hash
        or approval.inputs_hash != verdict.inputs_hash
    ):
        raise EntryProjectionError("ENTRY_APPROVAL_VERDICT_FACTS_CHANGED")
    expected_side = Side.BUY if intent.entry_direction is PositionDirection.LONG else Side.SELL
    if approval.side is not expected_side:
        raise EntryProjectionError("ENTRY_APPROVAL_DIRECTION_CHANGED")
    if intent.order_kind is OrderKind.LIMIT and approval.entry_price != intent.entry_price:
        raise EntryProjectionError("ENTRY_ORIGINAL_LIMIT_PRICE_CHANGED")
    provenance = approval.provenance
    if provenance is None:
        return
    protection = intent.protection
    if protection is None or protection.stop is None:
        raise EntryProjectionError("ENTRY_ORIGINAL_STOP_UNAVAILABLE")
    if (
        provenance.origin is not intent.origin
        or provenance.reference_symbol != intent.reference_symbol
        or provenance.authority_ref != intent.authority_ref
        or provenance.authority_kind != intent.authority_kind
        or provenance.declared_stop != protection.stop.trigger_price
    ):
        raise EntryProjectionError("ENTRY_APPROVAL_PROVENANCE_CHANGED")


def project_entry(
    intent: TradeIntent,
    verdict: RiskVerdict,
    approval: ApprovedOrderIntent,
    *,
    risk_record: RiskCheckRecord,
) -> EntryRiskProjection:
    """Project originals supplied by the accepted ENTRY publisher; no admission is minted.

    The original journal/audit owner must supply ``risk_record`` from that same
    entry's retained risk_json. A caller can construct DATA and hashes; doing so
    establishes neither native origin nor acceptance. Only the source's factual
    agreement is checked here, without reading current state or rerunning Risk.
    """
    if (
        intent.action not in NEW_TRADE_ACTIONS
        or verdict.decision not in {VerdictDecision.APPROVED, VerdictDecision.APPROVED_CLIPPED}
        or verdict.effect is not IntentEffect.RISK_INCREASING
        or verdict.dry_run
        or verdict.management_action is not None
    ):
        raise EntryProjectionError("ENTRY_ACCEPTED_OPENING_VERDICT_REQUIRED")
    risk_record.verify()
    original_intent = canonical_bytes(risk_record.intent)
    if (
        canonical_bytes(plain_object(intent)) != original_intent
        or risk_record.intent_id != intent.intent_id
        or risk_record.book is not intent.book
    ):
        raise EntryProjectionError("ENTRY_ORIGINAL_FULL_INTENT_CHANGED")
    # Decode the actual recorded body through its existing public codec. The
    # caller's id alone cannot establish the full request used by the producer.
    recorded_intent = parse_intent_json(original_intent)
    if recorded_intent.intent_id != intent.intent_id:
        raise EntryProjectionError("ENTRY_ORIGINAL_INTENT_RECORD_ID_CHANGED")
    if canonical_bytes(verdict.to_record()) != canonical_bytes(risk_record.verdict):
        raise EntryProjectionError("ENTRY_ORIGINAL_VERDICT_CHANGED")
    _same_approval(recorded_intent, verdict, approval)
    sizing = recorded_intent.sizing
    if sizing is None or verdict.limit_set_hash is None:
        raise EntryProjectionError("ENTRY_ORIGINAL_SIZING_OR_LIMITS_UNAVAILABLE")
    trace = risk_record.used_risk_trace
    if trace is not None and (
        trace.strategy_version_id != recorded_intent.strategy_version_id
        or trace.requested_sizing_basis is not sizing.basis
        or trace.requested_sizing_value != sizing.value
    ):
        raise EntryProjectionError("ENTRY_ORIGINAL_USED_RISK_REQUEST_CHANGED")
    requested = (
        trace.requested_risk_fraction
        if trace is not None
        else sizing.value
        if sizing.basis is SizingBasis.RISK_FRACTION
        else None
    )
    multiplier_chain = None if trace is None else trace.multipliers
    learning_operands = (
        ()
        if trace is None
        else tuple(item.value for item in trace.multipliers if item.name == "m_learn")
    )
    if len(learning_operands) > 1:
        raise EntryProjectionError("ENTRY_ORIGINAL_M_LEARN_AMBIGUOUS")
    m_learn = learning_operands[0] if learning_operands else None
    kelly_phase = None if trace is None else trace.kelly.phase
    # The verified original record already contains the exact USED Kelly state,
    # including KERNEL_START. Refer to that recorded snapshot when there is no
    # separate state-row reference. Never write this later record hash back into
    # its own trace, and never infer a prior state row or native custody from it.
    kelly_state_ref = (
        None
        if trace is None
        else trace.kelly.state_ref
        if trace.kelly.state_ref is not None
        else risk_record.record_hash
    )
    provenance = approval.provenance
    missing: set[EntryMissingReason] = set()
    for value, reason in (  # fence-guard: REAL Risk units unavailable.
        (multiplier_chain, EntryMissingReason.MULTIPLIER_CHAIN_NOT_RECORDED),
        (m_learn, EntryMissingReason.M_LEARN_NOT_RECORDED),
        (kelly_phase, EntryMissingReason.KELLY_PHASE_NOT_RECORDED),
        (kelly_state_ref, EntryMissingReason.KELLY_STATE_REF_NOT_RECORDED),
        (requested, EntryMissingReason.REQUESTED_RISK_REQUIRES_ORIGINAL_CONVERSION),
        (verdict.max_loss_fraction, EntryMissingReason.APPROVED_RISK_FRACTION_NOT_RECORDED),
        (recorded_intent.decision_id, EntryMissingReason.DECISION_ID_NOT_RECORDED),
        (verdict.policy_hash, EntryMissingReason.POLICY_HASH_NOT_RECORDED),
        (verdict.derived_hash, EntryMissingReason.DERIVED_HASH_NOT_RECORDED),
        (risk_record.decision_context_sha256, EntryMissingReason.DECISION_CONTEXT_NOT_RECORDED),
        (provenance, EntryMissingReason.APPROVAL_PROVENANCE_NOT_RECORDED),
    ):
        if value is None:
            missing.add(reason)
    return EntryRiskProjection(
        book=recorded_intent.book,
        key=recorded_intent.instrument_key,
        intent_id=recorded_intent.intent_id,
        intent_sha256=content_hash(risk_record.intent),
        strategy_version_id=recorded_intent.strategy_version_id,
        decision_id=recorded_intent.decision_id,
        verdict_hash=verdict.verdict_hash,
        approval_hash=approval.approval_hash,
        risk_record_hash=risk_record.record_hash,
        risk_record_at_utc_ns=risk_record.at_utc_ns,
        limit_set_hash=verdict.limit_set_hash,
        inputs_hash=verdict.inputs_hash,
        derived_hash=verdict.derived_hash,
        policy_hash=verdict.policy_hash,
        decision_context_sha256=risk_record.decision_context_sha256,
        provenance_sha256=None if provenance is None else content_hash(plain_object(provenance)),
        requested_sizing_basis=sizing.basis,
        requested_sizing_value=sizing.value,
        requested_risk_fraction=requested,
        approved_risk_fraction=verdict.max_loss_fraction,
        multiplier_chain=multiplier_chain,
        m_learn=m_learn,
        kelly_phase=kelly_phase,
        kelly_state_ref=kelly_state_ref,
        missing=tuple(reason for reason in EntryMissingReason if reason in missing),
        used_risk_trace=trace,
    )
