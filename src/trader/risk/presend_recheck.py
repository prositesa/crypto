"""Pure DATA association for one committed conserving unsent reservation recheck."""

from __future__ import annotations

from typing import TYPE_CHECKING

from trader.risk.memory_store import RecheckRequest, _recheck_key
from trader_domain.risk_intent import TradeIntent
from trader_domain.risk_reservations import ReservationPhase

if TYPE_CHECKING:
    from collections.abc import Mapping

    from trader.risk.memory_store import DecisionReceipt, RequestKey
    from trader_domain.risk_reservations import ReservationItem, ReservationLedger


def conserving_recheck_items(
    cut_ledger: ReservationLedger, current: ReservationLedger
) -> tuple[ReservationItem, ReservationItem, ReservationItem] | None:
    """Financial DATA for one unsent, early, conserving revoke-and-reserve transition."""
    old = {item.spec.original.reservation_id: item for item in cut_ledger.items}
    now = {item.spec.original.reservation_id: item for item in current.items}
    if cut_ledger.book is not current.book or not old.keys() <= now.keys():
        return None
    changed = [(item, now[key]) for key, item in old.items() if item != now[key]]
    added = [item for key, item in now.items() if key not in old]
    if len(changed) != 1 or len(added) != 1:
        return None
    original, retired = changed[0]
    replacement = added[0]
    at = retired.expired_at_ns
    if (
        original.phase is not ReservationPhase.RESERVED
        or retired.phase is not ReservationPhase.EXPIRED
        or replacement.phase is not ReservationPhase.RESERVED
        or at is None
        or at >= original.spec.original.valid_until_utc_ns
        or retired.spec != original.spec
        or any(
            item.binding is not None or item.events or item.conflicts
            for item in (original, retired, replacement)
        )
        or not same_presend_hold(original, replacement)
    ):
        return None
    return original, retired, replacement


def same_presend_hold(before: ReservationItem, after: ReservationItem) -> bool:
    old, new = before.spec.original, after.spec.original
    return before.spec.scope == after.spec.scope and (
        old.book,
        old.intent_id,
        old.key,
        old.trade_ref,
        old.direction,
        old.quantity,
        old.entry_price,
        old.stop_price,
        old.margin_asset,
        old.margin,
    ) == (
        new.book,
        new.intent_id,
        new.key,
        new.trade_ref,
        new.direction,
        new.quantity,
        new.entry_price,
        new.stop_price,
        new.margin_asset,
        new.margin,
    )


def one_committed_presend_recheck(
    cut_ledger: ReservationLedger,
    current: ReservationLedger,
    receipts: Mapping[RequestKey, DecisionReceipt],
    *,
    known: DecisionReceipt | None = None,
) -> bool:
    """Consume the existing committed request association; never replay or issue a recheck."""
    items = conserving_recheck_items(cut_ledger, current)
    if items is None:
        return False
    original, retired, replacement = items
    old = original.spec.original
    parents = [
        receipt
        for receipt in receipts.values()
        if receipt.answer.approval is not None
        and receipt.answer.approval.reservation_id == old.reservation_id
    ]
    if len(parents) != 1:
        return False
    prior = parents[0]
    if (
        not prior.records
        or prior.request.intent.intent_id != old.intent_id
        or prior.request.intent.book is not cut_ledger.book
    ):
        return False
    final = prior.records[-1].record_hash
    prior_intent = prior.request.intent
    if type(prior_intent) is not TradeIntent:
        return False
    successor = receipts.get(_recheck_key(prior_intent, final))
    if successor is None or not isinstance(successor.request, RecheckRequest):
        return False
    approval = successor.answer.approval
    return (
        (known is None or successor == known)
        and successor.request.prior_record_hash == final
        and successor.request.intent == prior.request.intent
        and successor.request_content == prior.request_content
        and approval is not None
        and approval.reservation_id == replacement.spec.original.reservation_id
        and successor.ledger_after == current
        and bool(successor.records)
        and successor.records[-1].at_utc_ns == retired.expired_at_ns
    )
