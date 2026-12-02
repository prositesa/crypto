"""FM2 T2 maker queue facts for the existing PaperVenue/VenueCore.

This pure helper proposes a fill quantity; it books no money and issues no order.
The owning engine still applies its normal filters, financial preflight and durable
commit. A print must be allocated once across that engine's own order priority.

Rule A fills at the limit after a print strictly through it. At-price opposite
aggressor prints consume queue ahead, then fill BASE; STRESS fills only through.
BASE discounts cancellations pro rata; STRESS never discounts cancellations.
Queue ahead is rounded UP to the supplied native quantity step, using an exact
rational intermediate. This conservative lot handling never invents a fractional
lot or depends on the caller's Decimal context. No queue-position certainty is
claimed from the public book.
"""

from dataclasses import dataclass, replace
from decimal import Context, Decimal, Inexact, localcontext
from fractions import Fraction
from math import ceil
from typing import Final, Literal

from trader_domain.exchange_models import Side, to_decimal
from trader_domain.market_models import MAX_INT64
from trader_domain.paper_money import PAPER_MONEY_MAX_DIGITS, paper_decimal_text

type QueueProfile = Literal["BASE", "STRESS"]
type QueueReason = Literal["NO_FILL", "QUEUE_DEPLETED", "QUEUE_FILL", "TRADE_THROUGH"]

_EXACT: Final = Context(prec=PAPER_MONEY_MAX_DIGITS, traps=[Inexact])
_ZERO: Final = Decimal(0)


def _decimal(value: Decimal, name: str, *, positive: bool = False) -> None:
    if type(value) is not Decimal:
        raise TypeError(f"{name} must be a native Decimal")
    to_decimal(value)
    if value < 0 or (positive and not value):
        raise ValueError(f"{name} must be {'positive' if positive else 'nonnegative'}")


def _sequence(value: int) -> None:
    if type(value) is not int or not 0 <= value <= MAX_INT64:
        raise ValueError("queue sequence must be a nonnegative native int64")


def _derived_quantity(value: Decimal) -> None:
    paper_decimal_text(value)
    if value < 0:
        raise ValueError("queue quantity must be nonnegative")


def _side(value: Side) -> None:
    if type(value) is not Side or value is Side.UNKNOWN:
        raise ValueError("queue side must be BUY or SELL")


def _profile(value: object) -> None:
    if type(value) is not str or value not in {"BASE", "STRESS"}:
        raise ValueError("queue profile must be BASE or STRESS")


def _on_step(value: Decimal, step: Decimal) -> None:
    if (Fraction(value) / Fraction(step)).denominator != 1:
        raise ValueError("queue quantity must follow the original native quantity step")


def _up_to_step(value: Fraction, step: Decimal) -> Decimal:
    with localcontext(_EXACT):
        result = Decimal(ceil(value / Fraction(step))) * step
    paper_decimal_text(result)
    return result


@dataclass(frozen=True, slots=True)
class QueuePolicy:
    profile: QueueProfile
    ahead_factor: Decimal
    quantity_step: Decimal

    def __post_init__(self) -> None:
        _profile(self.profile)
        _decimal(self.ahead_factor, "ahead factor", positive=True)
        _decimal(self.quantity_step, "quantity step", positive=True)


@dataclass(frozen=True, slots=True)
class QueueOrder:
    side: Side
    limit_price: Decimal
    quantity: Decimal

    def __post_init__(self) -> None:
        _side(self.side)
        _decimal(self.limit_price, "limit price", positive=True)
        _decimal(self.quantity, "order quantity", positive=True)


@dataclass(frozen=True, slots=True)
class MakerQueue:
    """Persistable model data; book and trade sequences retain separate domains."""

    order: QueueOrder
    policy: QueuePolicy
    remaining_quantity: Decimal
    ahead_quantity: Decimal
    displayed_quantity: Decimal
    book_sequence: int
    trade_sequence: int | None

    def __post_init__(self) -> None:
        if type(self.order) is not QueueOrder or type(self.policy) is not QueuePolicy:
            raise TypeError("queue needs its typed order and policy")
        _derived_quantity(self.remaining_quantity)
        _derived_quantity(self.displayed_quantity)
        paper_decimal_text(self.ahead_quantity)
        if self.ahead_quantity < 0 or self.remaining_quantity > self.order.quantity:
            raise ValueError("queue ahead or remaining quantity is outside its domain")
        for quantity in (
            self.order.quantity,
            self.remaining_quantity,
            self.ahead_quantity,
            self.displayed_quantity,
        ):
            _on_step(quantity, self.policy.quantity_step)
        _sequence(self.book_sequence)
        if self.trade_sequence is not None:
            _sequence(self.trade_sequence)


@dataclass(frozen=True, slots=True)
class QueueStep:
    state: MakerQueue
    fill_quantity: Decimal
    reason: QueueReason


def start_queue(
    order: QueueOrder,
    policy: QueuePolicy,
    *,
    displayed_quantity: Decimal,
    book_sequence: int,
    trade_sequence: int | None,
) -> MakerQueue:
    """Place behind the observed book and any earlier own quantity added by its owner.

    The owner captures the last observed trade sequence at placement, so an old
    buffered print cannot fill a newly placed order.
    """
    _decimal(displayed_quantity, "displayed quantity")
    ahead = _up_to_step(
        Fraction(displayed_quantity) * Fraction(policy.ahead_factor), policy.quantity_step
    )
    return MakerQueue(
        order, policy, order.quantity, ahead, displayed_quantity, book_sequence, trade_sequence
    )


def apply_book(state: MakerQueue, *, sequence: int, displayed_quantity: Decimal) -> MakerQueue:
    """Apply a newer level quantity after already-accounted prints.

    Additions join behind us. Only a residual decrease is a cancellation;
    quantity removed by apply_trade has already left displayed_quantity.
    """
    _sequence(sequence)
    _decimal(displayed_quantity, "displayed quantity")
    _on_step(displayed_quantity, state.policy.quantity_step)
    if sequence <= state.book_sequence:
        raise ValueError("queue book sequence did not advance")
    ahead = state.ahead_quantity
    if (
        state.policy.profile == "BASE"
        and state.displayed_quantity
        and displayed_quantity < state.displayed_quantity
    ):
        ahead = _up_to_step(
            Fraction(ahead) * Fraction(displayed_quantity) / Fraction(state.displayed_quantity),
            state.policy.quantity_step,
        )
    return replace(
        state, ahead_quantity=ahead, displayed_quantity=displayed_quantity, book_sequence=sequence
    )


def apply_trade(
    state: MakerQueue,
    *,
    sequence: int,
    price: Decimal,
    quantity: Decimal,
    aggressor: Side,
) -> QueueStep:
    """Consume one newer original print; return DATA for normal engine preflight.

    A through-price print proves Rule A regardless of its aggressor side. A print
    at the limit consumes this queue only when its aggressor is opposite our order.
    An at-price quote with no trade is handled by apply_book and never fills.
    """
    _sequence(sequence)
    _decimal(price, "trade price", positive=True)
    _decimal(quantity, "trade quantity", positive=True)
    _on_step(quantity, state.policy.quantity_step)
    _side(aggressor)
    if state.trade_sequence is not None and sequence <= state.trade_sequence:
        raise ValueError("queue trade sequence did not advance")
    successor = replace(state, trade_sequence=sequence)
    if not state.remaining_quantity:
        return QueueStep(successor, _ZERO, "NO_FILL")
    limit = state.order.limit_price
    through = price < limit if state.order.side is Side.BUY else price > limit
    if through:
        return QueueStep(
            replace(
                successor,
                remaining_quantity=_ZERO,
                ahead_quantity=_ZERO,
                displayed_quantity=_ZERO,
            ),
            state.remaining_quantity,
            "TRADE_THROUGH",
        )
    if price != limit or aggressor is state.order.side:
        return QueueStep(successor, _ZERO, "NO_FILL")
    with localcontext(_EXACT):
        ahead = max(_ZERO, state.ahead_quantity - quantity)
        displayed = max(_ZERO, state.displayed_quantity - quantity)
        available = max(_ZERO, quantity - state.ahead_quantity)
        fill = min(state.remaining_quantity, available) if state.policy.profile == "BASE" else _ZERO
        remaining = state.remaining_quantity - fill
    successor = replace(
        successor,
        remaining_quantity=remaining,
        ahead_quantity=ahead,
        displayed_quantity=displayed,
    )
    reason: QueueReason = "NO_FILL"
    if fill:
        reason = "QUEUE_FILL"
    elif not ahead:
        reason = "QUEUE_DEPLETED"
    return QueueStep(successor, fill, reason)
