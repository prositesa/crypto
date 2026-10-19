"""Verified entry evidence to one native initial-margin reservation (R11).

This pure producer grants no audit, store, dispatch or LIVE authority. The
application calls it only for admitted entries; reductions and minimal safety
paths must not collect entry dependencies for it. Opening cash and entry-fee
holds remain separate integration debt: ReservationView.margin is initial margin.
"""

from decimal import Decimal

from trader_domain.contract_family import QuantityUnit
from trader_domain.exchange_models import PositionDirection, Side
from trader_domain.risk_book import RiskScope
from trader_domain.risk_inputs import InstrumentRiskSpec, ReservationView
from trader_domain.risk_intent import ENTRY_ACTIONS, NEW_TRADE, IntentEffect
from trader_domain.risk_money import contract_linear_notional, initial_margin
from trader_domain.risk_replay import DecisionContextV2
from trader_domain.risk_reservations import ReservationInputError, ReservationSpec
from trader_domain.risk_verdict import ApprovedOrderIntent, VerdictDecision
from trader_domain.venues import venue_of


def _native_margin(spec: InstrumentRiskSpec, approval: ApprovedOrderIntent) -> Decimal:
    quantity = approval.quantity
    contract_size = None
    if spec.quantity_unit is QuantityUnit.CONTRACT_INVERSE:
        contract_size = spec.contract_size
        if contract_size is None:
            raise ReservationInputError("inverse reservation needs its original contract size")
    elif spec.quantity_unit is QuantityUnit.CONTRACT_LINEAR:
        if spec.contract_value is None:
            raise ReservationInputError("linear-contract reservation needs its original value")
        # Unit-price identity converts contracts to base units exactly; 1 is not
        # a market observation. The stored reservation quantity stays in contracts.
        quantity = contract_linear_notional(quantity, spec.contract_value, Decimal(1))
    elif spec.quantity_unit is not QuantityUnit.BASE:
        raise ReservationInputError("reservation has no known native quantity rule")
    if approval.entry_price is None:
        raise ReservationInputError("reservation needs its approved worst entry price")
    return initial_margin(
        quantity=quantity,
        price=approval.entry_price,
        leverage=approval.target_leverage,
        contract_size=contract_size,
    )


def reservation_spec_from_context(
    context_bytes: bytes,
    *,
    expected_context_hash: str,
    expected_release_sha256: str,
    expected_record_bytes: bytes,
) -> ReservationSpec:
    """Map only fresh stored originals and the fully verified actual ENTRY answer.

    All references are supplied unchanged to public v2 replay. Before an atomic
    commit these may be prospective references; matching them is not durability
    or authenticated release/producer proof. This repeats pure Stage B and never
    allocates IDs, reads a clock/source, or changes a ledger.

    Raises:
        ValueError: evidence/bindings are invalid, the result is not an admitted
            entry with a fixed ID, or native units/margin cannot be represented.
    """
    if type(context_bytes) is not bytes:
        raise ReservationInputError("reservation factory requires canonical context bytes")
    context = DecisionContextV2.from_bytes(
        context_bytes, expected_context_hash=expected_context_hash
    )
    result = context.replay(
        expected_context_hash=expected_context_hash,
        expected_release_sha256=expected_release_sha256,
        expected_record_bytes=expected_record_bytes,
    )
    originals, answer = context.payload.decision, result.answer
    approval, verdict = answer.approval, answer.verdict
    if (
        approval is None
        or answer.protection_approval is not None
        or originals.intent.action not in ENTRY_ACTIONS
        or verdict.decision not in {VerdictDecision.APPROVED, VerdictDecision.APPROVED_CLIPPED}
        or verdict.effect is not IntentEffect.RISK_INCREASING
        or verdict.dry_run
        or originals.policy.dry_run
    ):
        raise ReservationInputError("reservation factory accepts only an admitted ENTRY")
    reservation_id = approval.reservation_id
    if (
        reservation_id is None
        or reservation_id != verdict.reservation_id
        or reservation_id != originals.policy.reservation_id
    ):
        raise ReservationInputError("reservation needs the original fixed reservation ID")
    spec = originals.inputs.instrument(approval.key)
    provenance = approval.provenance
    if spec is None or provenance is None or approval.entry_price is None:
        raise ReservationInputError("reservation needs the original spec and entry provenance")
    original = ReservationView(
        reservation_id=reservation_id,
        intent_id=approval.intent_id,
        book=approval.book,
        symbol=approval.symbol,
        venue=approval.venue,
        trade_ref=None
        if originals.intent.trade_ref == NEW_TRADE
        else originals.intent.trade_ref,
        direction=PositionDirection.LONG if approval.side is Side.BUY else PositionDirection.SHORT,
        quantity=approval.quantity,
        entry_price=approval.entry_price,
        stop_price=provenance.declared_stop,
        margin_asset=approval.margin_asset,
        margin=_native_margin(spec, approval),
        valid_until_utc_ns=approval.valid_until_utc_ns,
        dispatched=False,
    )
    return ReservationSpec(original, RiskScope.of_venue(venue_of(approval.venue)))
