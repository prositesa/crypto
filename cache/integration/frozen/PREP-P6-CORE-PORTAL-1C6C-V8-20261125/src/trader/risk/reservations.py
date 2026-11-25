"""Verified entry evidence to one native reservation, and the ledger shell (R11).

The pure producer grants no audit, store, dispatch or LIVE authority. The
application calls it only for admitted entries; reductions and minimal safety
paths must not collect entry dependencies for it. Opening cash and entry-fee
holds remain separate integration debt: ReservationView.margin is initial margin.

The lifecycle events are the ledger shell of P4 R11 (H-1): each names exactly
one pure L0 transition and carries its original arguments. Producing them from
real order facts, and auditing them, is Phase 5 (E8, H5-08); nothing here sends.
Slice and End are the TWAP schedule's (P5 E14): one more slice order bound under its
reservation, and the end of the schedule that releases its unsent remainder.
"""

from dataclasses import dataclass
from decimal import Decimal
from typing import TYPE_CHECKING

from trader_domain.contract_family import QuantityUnit
from trader_domain.exchange_models import PositionDirection, Side
from trader_domain.risk_book import RiskScope
from trader_domain.risk_inputs import InstrumentRiskSpec, ReservationView
from trader_domain.risk_intent import ENTRY_ACTIONS, NEW_TRADE, IntentEffect
from trader_domain.risk_money import contract_linear_notional, initial_margin
from trader_domain.risk_replay import _decode_replayed_context
from trader_domain.risk_reservations import (
    ReservationEvent,
    ReservationInputError,
    ReservationLedger,
    ReservationSpec,
    ReservationTransition,
    apply_fill,
    confirm_terminal,
    end_schedule,
    mark_dispatched,
    mark_slice,
    mark_unknown,
    revoke,
)
from trader_domain.risk_verdict import ApprovedOrderIntent, VerdictDecision
from trader_domain.venues import venue_of

if TYPE_CHECKING:
    from trader_domain.risk_replay import DecisionContextV2, DecisionContextV3, ReplayedDecision


@dataclass(frozen=True, slots=True)
class Dispatch:
    """L0 mark_dispatched: fix the possible-send identity BEFORE a write; sends nothing."""

    reservation_id: str
    event: ReservationEvent


@dataclass(frozen=True, slots=True)
class Fill:
    """L0 apply_fill: one unique native fill delta, never a reconciled book transfer."""

    reservation_id: str
    event: ReservationEvent


@dataclass(frozen=True, slots=True)
class Unknown:
    """L0 mark_unknown: an unknown outcome keeps the whole reservation."""

    reservation_id: str
    event: ReservationEvent


@dataclass(frozen=True, slots=True)
class Terminal:
    """L0 confirm_terminal: final cumulative units; zero releases, filled units stay."""

    reservation_id: str
    event: ReservationEvent


@dataclass(frozen=True, slots=True)
class Revoke:
    """L0 revoke: tombstone one never-dispatched RESERVED approval at the owned time."""

    reservation_id: str
    now_utc_ns: int


@dataclass(frozen=True, slots=True)
class Slice:
    """L0 mark_slice: bind one TWAP slice order and its share BEFORE its write; sends nothing."""

    reservation_id: str
    event: ReservationEvent


@dataclass(frozen=True, slots=True)
class End:
    """L0 end_schedule: the schedule ended; its unsent remainder is released."""

    reservation_id: str
    event: ReservationEvent


type LifecycleEvent = Dispatch | Fill | Unknown | Terminal | Revoke | Slice | End


def lifecycle_transition(ledger: ReservationLedger, event: LifecycleEvent) -> ReservationTransition:
    """Propose the one L0 transition an exact event names; no audit, clock or store.

    Raises:
        ValueError: the event is not one of the exact lifecycle types, or L0
            refuses it (malformed, foreign, unknown identity, refused revoke).
    """
    if type(event) is Dispatch:
        return mark_dispatched(ledger, event.reservation_id, event.event)
    if type(event) is Fill:
        return apply_fill(ledger, event.reservation_id, event.event)
    if type(event) is Unknown:
        return mark_unknown(ledger, event.reservation_id, event.event)
    if type(event) is Terminal:
        return confirm_terminal(ledger, event.reservation_id, event.event)
    if type(event) is Revoke:
        return revoke(ledger, event.reservation_id, event.now_utc_ns)
    return _schedule_transition(ledger, event)


def _schedule_transition(ledger: ReservationLedger, event: LifecycleEvent) -> ReservationTransition:
    if type(event) is Slice:
        return mark_slice(ledger, event.reservation_id, event.event)
    if type(event) is End:
        return end_schedule(ledger, event.reservation_id, event.event)
    raise ReservationInputError("exact lifecycle event required")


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

    All references are supplied unchanged to the same checked replay stage. Before an atomic
    commit these may be prospective references; matching them is not durability
    or authenticated release/producer proof. This repeats pure Stage B and never
    allocates IDs, reads a clock/source, or changes a ledger.

    Raises:
        ValueError: evidence/bindings are invalid, the result is not an admitted
            entry with a fixed ID, or native units/margin cannot be represented.
    """
    if type(context_bytes) is not bytes:
        raise ReservationInputError("reservation factory requires canonical context bytes")
    context, result = _decode_replayed_context(
        context_bytes,
        expected_context_hash=expected_context_hash,
        expected_release_sha256=expected_release_sha256,
        expected_record_bytes=expected_record_bytes,
    )
    return _reservation_from_replayed(context, result)


def _reservation_from_replayed(
    context: "DecisionContextV2 | DecisionContextV3", result: "ReplayedDecision"
) -> ReservationSpec:
    """Pure derivation for a SAME-call byte-owned fully checked replay, never a public proof."""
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
        trade_ref=None if originals.intent.trade_ref == NEW_TRADE else originals.intent.trade_ref,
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
