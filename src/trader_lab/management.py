"""Consume original CRP3 exit DATA for the independent ephemeral financial worlds.

The original economic owner supplies channel/time observations. The original
management owner supplies intents and request construction. This module neither
constructs TradeIntent nor supplies a risk answer, fill, protection or DB version.
"""

from dataclasses import asdict, dataclass
from decimal import Decimal

from trader_domain.crp3_economics import Crp3ExitObservation
from trader_domain.exchange_models import AlgoStatus, OrderStatus
from trader_domain.manage_vocab import (
    REASON_CATEGORY,
    STYLE_OF,
    ManageAction,
    ManageReason,
    ManageStep,
)
from trader_domain.plan_eval import Tri
from trader_domain.risk_intent import trade_ref_of_intent
from trader_domain.risk_records import content_hash
from trader_domain.venue_core import CoreFill
from trader_domain.venue_models import AlgoType
from trader_lab.finance import ReferenceFinanceSnapshot
from trader_lab.lifecycle import ReferenceEpisodeSource, reference_lifecycle_prefix


class ManagementSourceUnavailableError(ValueError):
    """A held native position lacks its original entry/fill/protection join."""


@dataclass(frozen=True, slots=True)
class ReferenceManagementOrigin:
    """Original financial DATA, not a management state view or Core trade custody.

    The deterministic trade reference is used only after a genuine own entry
    fill. first_fill_sha256 identifies original fill content, not an exchange
    trade ID. No state version is defaulted or inferred by this source join.
    """

    episode: ReferenceEpisodeSource
    entry_client_id: str
    first_fill_index: int
    first_fill: CoreFill
    first_fill_sha256: str
    trade_ref: str
    quantity: Decimal
    stop: Decimal
    stop_order_id: str
    entry_working: bool


def held_management_origin(snapshot: ReferenceFinanceSnapshot) -> ReferenceManagementOrigin | None:
    """Join actual held quantity to its one original own entry and current fixed stop."""
    if snapshot.engine.quantity == 0:
        return None
    prefix = reference_lifecycle_prefix(snapshot)
    source = prefix.open_episode
    if prefix.issues or source is None or not source.entry_fill_indices:
        raise ManagementSourceUnavailableError("ORIGINAL_MANAGEMENT_OPEN_EPISODE_UNAVAILABLE")
    orders = tuple(
        order for order in snapshot.engine.orders if order.order_id == source.entry_order_id
    )
    stops = tuple(
        algo
        for algo in snapshot.engine.algos
        if algo.status is AlgoStatus.NEW
        and algo.request.algo_type is AlgoType.STOP_MARKET
        and algo.request.key == source.accepted.intent.instrument_key
        and algo.request.dispatch_key.intent_id == source.accepted.intent.intent_id
    )
    if len(orders) != 1 or len(stops) != 1:
        raise ManagementSourceUnavailableError(
            "ORIGINAL_MANAGEMENT_ENTRY_OR_FIXED_STOP_UNAVAILABLE"
        )
    (order,), (stop,) = orders, stops
    stop_price = stop.request.trigger_price
    if stop_price is None:
        raise ManagementSourceUnavailableError("ORIGINAL_MANAGEMENT_FIXED_STOP_PRICE_UNAVAILABLE")
    first_index = source.entry_fill_indices[0]
    first = snapshot.engine.fills[first_index]
    return ReferenceManagementOrigin(
        episode=source,
        entry_client_id=order.request.client_id,
        first_fill_index=first_index,
        first_fill=first,
        first_fill_sha256=content_hash(asdict(first)),
        trade_ref=trade_ref_of_intent(source.accepted.intent),
        quantity=snapshot.engine.quantity.copy_abs(),
        stop=stop_price,
        stop_order_id=stop.algo_id,
        entry_working=order.status in {OrderStatus.NEW, OrderStatus.PARTIALLY_FILLED},
    )


def crp3_exit_steps(
    observation: Crp3ExitObservation, *, quantity: Decimal, entry_working: bool
) -> tuple[ManageStep, ...]:
    """Map only actual original DATA exits, preserving the original close/cancel order.

    PLAN_INVALIDATED precedes TIME_STOP_HIT in the original ManageReason order.
    UNKNOWN channel DATA cannot close a held position; an independently reached
    original fill-anchored time limit can. No other PM action is inferred here.
    """
    if type(entry_working) is not bool:
        raise TypeError("entry working state is an original native bool")
    reason = (
        ManageReason.PLAN_INVALIDATED
        if observation.channel is Tri.TRUE
        else ManageReason.TIME_STOP_HIT
        if observation.time_reached
        else None
    )
    if reason is None:
        return ()
    actions = (
        (ManageAction.CLOSE, ManageAction.CANCEL_ENTRY) if entry_working else (ManageAction.CLOSE,)
    )
    return tuple(
        ManageStep(
            action=action,
            reason=reason,
            category=REASON_CATEGORY[reason],
            style=STYLE_OF[action],
            stop=None,
            quantity=None if action is ManageAction.CANCEL_ENTRY else quantity,
            activate_price=None,
            callback_rate=None,
        )
        for action in actions
    )
