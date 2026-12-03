"""The Trading Center's management-state rows (L0): one row per managed trade with its open
management orders, and the review queue's rows per book and per position.

Owner document: the Phase 10-11 plan of 2026-10-15 (.cache/p10-design/PLAN.md), task OP18 Files
    ("the Trading Center management-state views") and its final verifier V (``ctl manage
    status``); master-prompt M§62 (Trading Center: open positions, orders, execution, entry,
    current price, PnL, risk, protection).
Filled in: Phase 11 (AR-P-11), task OP18: the typed rows only. Their producers are pure
    projections, ``trader.positions.view.position_row`` (one journalled OP16 record) and
    ``trader.plans.review_view.review_rows`` (one OP17 queue snapshot). Serving them (``ctl manage
    status``, an admin verb, the portal) and joining a position with its review stay BLOCKED on the
    E17 read surface and the trader.sys composition; nothing here serves, reads or composes.

What the rows say, field by field, and what they never say:

* ``ManagedPositionRow`` is one trade as its OP16 journal record holds it: the identity and the
  entry (venue and symbol of the original entry intent; side, entry price, entry stop and entry
  quantity of the ExitProfile frozen at entry), the live state (the remaining quantity, the stop
  IN FORCE, whether the one exchange trailing order is placed, the best and worst marks since the
  fill with their exchange times and their R, the hard deadline in force, the state version, the
  P5 execution availability, wind-down and closed), the risk (the R in USD of the remaining
  quantity, ``manage_eval.risk_usd``) and the open management orders.
* ``current_price``, ``current_r``, ``unrealised_pnl`` and ``pnl_unit`` are all ``None`` unless the
  caller passes an OBSERVED mark: a row never invents a price, an R or a PnL, and has no balance
  field. The PnL is P4's own ``risk_money.linear_pnl`` in the quote asset, never a second formula.
* An order's ``dispatch_state`` is transport progress (OP16 ``DispatchState``): PREPARED, UNKNOWN
  or ACKNOWLEDGED is NOT a venue effect, and only ``cumulative_filled`` reports observed fills.
  A pending NOT_SENT remains visible until recovery proves its status; COMPLETED and REJECTED
  are terminal and cannot be open orders.
* The review rows carry the queue's day-wide quota (``reserved_today`` of ``max_per_day``: one unit
  per reserved batch of any book), each book's open batches, whether its cycle is missed and its
  missed-cycle alerts, and per position its last review, its queued wakes and when its periodic
  cadence is due.

The closed sets ``DISPATCH_STATES``, ``EXECUTION_AVAILABILITIES``, ``REVIEW_PURPOSES`` and
``REVIEW_WAKES`` spell, in definition order, the values of the Core enums ``DispatchState``,
``ExecutionAvailability`` (trader.positions.manager), ``ReviewPurpose`` and ``ReviewWake``
(trader.plans.review), which L0 may not import (AR-D-01); the unit tests compare them with those
enums so a drift on either side turns RED.

Fail closed: a malformed row raises ``ValueError`` (a wrong type ``TypeError``) at construction.
A row is DATA: it authenticates no producer, proves no venue effect and grants no authority.
No I/O, no clock, no randomness, no float.
"""

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from fractions import Fraction
from typing import Annotated, Final, Literal

from pydantic import Field, TypeAdapter

from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import PositionDirection, Symbol
from trader_domain.manage_vocab import ManageAction, ManageReason, TakeProfitKind, TpSlice
from trader_domain.risk_intent import MAX_REF_CHARS, NEW_TRADE, RiskBook, TradeRef

DISPATCH_STATES: Final = (
    "PREPARED",
    "UNKNOWN",
    "ACKNOWLEDGED",
    "COMPLETED",
    "REJECTED",
    "NOT_SENT",
)
"""The values of ``trader.positions.manager.DispatchState``, in its order (OP16)."""
EXECUTION_AVAILABILITIES: Final = ("ACTIVE", "EMERGENCY", "FROZEN", "QUARANTINED", "UNPROTECTED")
"""The values of ``trader.positions.manager.ExecutionAvailability``, in its order (OP16)."""
REVIEW_PURPOSES: Final = ("FAST_REVIEW", "MANAGE")
"""The values of ``trader.plans.review.ReviewPurpose``, in its order (OP17)."""
REVIEW_WAKES: Final = (
    "FIRST_FILL",
    "MFE",
    "MAE",
    "REGIME_FLIP",
    "BTC_SHOCK",
    "FUNDING_ALERT",
    "TIME_STOP_SOON",
    "CORRELATION_DRIFT",
    "LIQUIDATION_BURST",
    "PERIODIC",
)
"""The values of ``trader.plans.review.ReviewWake``, in its order (OP17)."""
REVIEW_BOOKS: Final = frozenset({RiskBook.PAPER, RiskBook.LIVE})
"""The books a brain review belongs to (OP17 ``ReviewPosition``: actual PAPER/LIVE books only)."""


class PnlUnit(StrEnum):
    """What an unrealised PnL is counted in (P4 ``risk_money``)."""

    QUOTE = "QUOTE"
    """A linear contract's quote asset (``linear_pnl``)."""


# ---------------------------------------------------------------------------------------------
# Checks
# ---------------------------------------------------------------------------------------------


def _whole(value: int, what: str) -> None:
    if type(value) is not int or value < 0:
        raise ValueError(f"{what} is a native nonnegative int")


def _flag(value: object, what: str) -> None:
    if type(value) is not bool:
        raise TypeError(f"{what} is a native bool")


def _reference(value: str, what: str) -> None:
    if (
        type(value) is not str
        or not value
        or len(value) > MAX_REF_CHARS
        or any(not "!" <= char <= "~" for char in value)
    ):
        raise ValueError(f"{what} is a nonempty bounded printable ASCII reference")


def _trade(value: str) -> None:
    TypeAdapter(TradeRef).validate_python(value)
    if value == NEW_TRADE:
        raise ValueError("a row names an actual trade")


def _finite(value: Decimal, what: str) -> None:
    if type(value) is not Decimal or not value.is_finite():
        raise ValueError(f"{what} is a finite native Decimal")


def _positive(value: Decimal, what: str) -> None:
    _finite(value, what)
    if value <= 0:
        raise ValueError(f"{what} is above zero")


def _not_negative(value: Decimal, what: str) -> None:
    _finite(value, what)
    if value < 0:
        raise ValueError(f"{what} is not negative")


def _ratio(value: Fraction, what: str) -> None:
    if type(value) is not Fraction:
        raise TypeError(f"{what} is an exact native Fraction")


def _member(value: str, values: tuple[str, ...], what: str) -> None:
    if type(value) is not str or value not in values:
        raise ValueError(f"{what} is one of {', '.join(values)}")


def _review_book(value: RiskBook) -> None:
    if type(value) is not RiskBook or value not in REVIEW_BOOKS:
        raise ValueError("a review row belongs to an actual PAPER or LIVE book")


# ---------------------------------------------------------------------------------------------
# Position rows
# ---------------------------------------------------------------------------------------------


def _order_progress(
    dispatch_state: str, state_ver: int, cumulative_filled: Decimal, created_ns: int
) -> None:
    _member(dispatch_state, DISPATCH_STATES, "the dispatch state")
    if dispatch_state in {"COMPLETED", "REJECTED"}:
        raise ValueError("a terminal dispatch is never an open order")
    _whole(state_ver, "the order's state version")
    _not_negative(cumulative_filled, "the cumulative filled quantity")
    _whole(created_ns, "the decision time")


@dataclass(frozen=True, slots=True, kw_only=True)
class ManagementOrderRow:
    """One open management order of a trade, as its journal holds it (OP16 ``PendingAction``):
    the intent id, the OP15 action and reason, the transport state (a ``DispatchState`` value,
    never a venue effect by itself), the state version it was decided at, the cumulative quantity
    P5 reported filled and when it was decided (exchange time)."""

    intent_id: str
    action: ManageAction
    reason: ManageReason
    dispatch_state: str
    state_ver: int
    cumulative_filled: Decimal
    created_ns: int

    def __post_init__(self) -> None:
        """Native members, a known dispatch state and nonnegative counts."""
        _reference(self.intent_id, "the intent id")
        if type(self.action) is not ManageAction or type(self.reason) is not ManageReason:
            raise TypeError("an order row has a native ManageAction and ManageReason")
        _order_progress(
            self.dispatch_state, self.state_ver, self.cumulative_filled, self.created_ns
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class ManagementTakeProfitOrderRow:
    """An original TP order's actual target/kind and observed transport progress.

    A TP has no invented OP15 action or reason. Its original planner target is
    DATA; an ACK or an open row does not complete that target.
    """

    intent_id: str
    target: TpSlice
    kind: TakeProfitKind
    dispatch_state: str
    state_ver: int
    cumulative_filled: Decimal
    created_ns: int

    def __post_init__(self) -> None:
        _reference(self.intent_id, "the intent id")
        if type(self.target) is not TpSlice or type(self.kind) is not TakeProfitKind:
            raise TypeError("a TP row has its native original target and execution kind")
        _order_progress(
            self.dispatch_state, self.state_ver, self.cumulative_filled, self.created_ns
        )
        if self.cumulative_filled > self.target.quantity:
            raise ValueError("actual TP fills cannot exceed the original planned order")


@dataclass(frozen=True, slots=True, kw_only=True)
class ManagedPositionRow:
    """One managed trade's Trading Center row (see the module docstring for every field).

    ``remaining_quantity`` is zero exactly when the trade is ``closed`` (a closed record keeps its
    last open state, the row its actual remaining zero). Quantities are base units of a linear
    contract (``ManageFilters``). ``stop`` is the stop in force,
    ``entry_stop`` the one that defined R at entry. The four current fields are all present or
    all ``None``.
    """

    trade_ref: str
    book: RiskBook
    venue: ContractVenue
    symbol: str
    side: PositionDirection
    entry_price: Decimal
    entry_stop: Decimal
    entry_quantity: Decimal
    remaining_quantity: Decimal
    stop: Decimal
    exchange_trail_placed: bool
    best_mark: Decimal
    best_at_ns: int
    best_r: Fraction
    worst_mark: Decimal
    worst_at_ns: int
    worst_r: Fraction
    hard_deadline_ns: int
    state_ver: int
    availability: str
    wind_down: bool
    closed: bool
    risk_usd: Fraction
    orders: tuple[ManagementOrderRow | ManagementTakeProfitOrderRow, ...]
    current_price: Decimal | None = None
    current_r: Fraction | None = None
    unrealised_pnl: Decimal | None = None
    pnl_unit: PnlUnit | None = None

    def __post_init__(self) -> None:
        """The identity, the entry, the live state, the orders and the current fields."""
        self._check_entry()
        self._check_state()
        self._check_orders()
        self._check_current()

    def _check_entry(self) -> None:
        _trade(self.trade_ref)
        if type(self.book) is not RiskBook or type(self.venue) is not ContractVenue:
            raise TypeError("a position row has a native RiskBook and ContractVenue")
        TypeAdapter(Symbol).validate_python(self.symbol)
        if type(self.side) is not PositionDirection or self.side is PositionDirection.FLAT:
            raise ValueError("a managed trade is LONG or SHORT")
        _positive(self.entry_price, "the entry price")
        _positive(self.entry_stop, "the entry stop")
        _positive(self.entry_quantity, "the entry quantity")
        long = self.side is PositionDirection.LONG
        if not (self.entry_stop < self.entry_price if long else self.entry_stop > self.entry_price):
            raise ValueError("the entry stop lies on the loss side of the entry price")

    def _check_state(self) -> None:
        _not_negative(self.remaining_quantity, "the remaining quantity")
        _flag(self.closed, "closed")
        if self.remaining_quantity > self.entry_quantity:
            raise ValueError("management never holds more than the entry quantity")
        if (self.remaining_quantity == 0) != self.closed:
            raise ValueError("the remaining quantity is zero exactly when the trade is closed")
        _positive(self.stop, "the stop in force")
        _flag(self.exchange_trail_placed, "exchange_trail_placed")
        _flag(self.wind_down, "wind_down")
        for mark, at_ns, r, what in (
            (self.best_mark, self.best_at_ns, self.best_r, "the best mark"),
            (self.worst_mark, self.worst_at_ns, self.worst_r, "the worst mark"),
        ):
            _positive(mark, what)
            _whole(at_ns, f"the time of {what}")
            _ratio(r, f"the R of {what}")
        _whole(self.hard_deadline_ns, "the hard deadline")
        _whole(self.state_ver, "the state version")
        _member(self.availability, EXECUTION_AVAILABILITIES, "the execution availability")
        _ratio(self.risk_usd, "the remaining R in USD")
        if self.risk_usd < 0:
            raise ValueError("the remaining R in USD is not negative")

    def _check_orders(self) -> None:
        if type(self.orders) is not tuple or any(
            type(order) not in {ManagementOrderRow, ManagementTakeProfitOrderRow}
            for order in self.orders
        ):
            raise TypeError("the orders are a tuple of native management or TP order rows")
        if len({order.intent_id for order in self.orders}) != len(self.orders):
            raise ValueError("an open order is listed once")

    def _check_current(self) -> None:
        current = (self.current_price, self.current_r, self.unrealised_pnl, self.pnl_unit)
        if any(value is None for value in current) != all(value is None for value in current):
            raise ValueError("price, R, PnL and its unit come together from one observed mark")
        if self.current_price is not None:
            _positive(self.current_price, "the observed mark")
        if self.current_r is not None:
            _ratio(self.current_r, "the current R")
        if self.unrealised_pnl is not None:
            _finite(self.unrealised_pnl, "the unrealised PnL")
        if self.pnl_unit is not None and type(self.pnl_unit) is not PnlUnit:
            raise TypeError("the PnL unit is a native PnlUnit")


# ---------------------------------------------------------------------------------------------
# Review rows
# ---------------------------------------------------------------------------------------------


def _absent_deadline_clock(value: object) -> bool:
    return value is None


@dataclass(frozen=True, slots=True, kw_only=True)
class ReviewBatchRow:
    """One reserved review batch of a book: its reference, its quota purpose (a
    ``ReviewPurpose`` value), the deadline in force (the prepared request's once it is prepared)
    and whether the real producer prepared it (an unprepared one sent no provider call)."""

    batch_ref: str
    purpose: str
    deadline_ns: int
    prepared: bool
    deadline_clock: Annotated[
        Literal["CORE_UTC"] | None, Field(exclude_if=_absent_deadline_clock)
    ] = None

    def __post_init__(self) -> None:
        """A reference, a known purpose, a time and a flag."""
        _reference(self.batch_ref, "the batch reference")
        _member(self.purpose, REVIEW_PURPOSES, "the review purpose")
        _whole(self.deadline_ns, "the batch deadline")
        _flag(self.prepared, "prepared")
        if self.deadline_clock is not None and self.deadline_clock != "CORE_UTC":
            raise ValueError("the explicit native review display clock is CORE_UTC")


@dataclass(frozen=True, slots=True, kw_only=True)
class ReviewAlertRow:
    """One missed-cycle alert of a book (OP17 ``ReviewAlert``): why the cycle of ``batch_ref``
    was missed (REVIEW_QUOTA, NO_REVIEW_REPLY, ...)."""

    reason: str
    batch_ref: str

    def __post_init__(self) -> None:
        """Two references."""
        _reference(self.reason, "the alert reason")
        _reference(self.batch_ref, "the batch reference")


@dataclass(frozen=True, slots=True, kw_only=True)
class ReviewBookRow:
    """One book of the review queue: the queue's day-wide quota (``reserved_today`` units of
    ``max_per_day``, shared by every book), the book's open batches, whether its current cycle
    is missed and its missed-cycle alerts, each in journal order."""

    book: RiskBook
    reserved_today: int
    max_per_day: int
    batches: tuple[ReviewBatchRow, ...]
    missed: bool
    alerts: tuple[ReviewAlertRow, ...]

    def __post_init__(self) -> None:
        """A review book, a positive cap, native rows and distinct batches."""
        _review_book(self.book)
        _whole(self.reserved_today, "the units reserved today")
        _whole(self.max_per_day, "the daily review cap")
        if self.max_per_day == 0:
            raise ValueError("the daily review cap is positive")
        _flag(self.missed, "missed")
        if type(self.batches) is not tuple or any(
            type(batch) is not ReviewBatchRow for batch in self.batches
        ):
            raise TypeError("the batches are a tuple of native ReviewBatchRow")
        if len({batch.batch_ref for batch in self.batches}) != len(self.batches):
            raise ValueError("a batch is listed once")
        if type(self.alerts) is not tuple or any(
            type(alert) is not ReviewAlertRow for alert in self.alerts
        ):
            raise TypeError("the alerts are a tuple of native ReviewAlertRow")


@dataclass(frozen=True, slots=True, kw_only=True)
class ReviewPositionRow:
    """One open position in the review queue: when it was last reviewed (its fill before the
    first review), its queued wakes (``ReviewWake`` values, in that order) and when its periodic
    cadence is due (the last review plus ``manage.review`` interval)."""

    book: RiskBook
    trade_ref: str
    last_review_ns: int
    wakes: tuple[str, ...]
    cadence_due_ns: int

    def __post_init__(self) -> None:
        """A review book, an actual trade, known distinct ordered wakes, a later due time."""
        _review_book(self.book)
        _trade(self.trade_ref)
        _whole(self.last_review_ns, "the last review time")
        if type(self.wakes) is not tuple or any(type(wake) is not str for wake in self.wakes):
            raise TypeError("the wakes are a tuple of str")
        if self.wakes != tuple(wake for wake in REVIEW_WAKES if wake in self.wakes):
            raise ValueError("the wakes are distinct ReviewWake values in their order")
        _whole(self.cadence_due_ns, "the cadence due time")
        if self.cadence_due_ns <= self.last_review_ns:
            raise ValueError("the cadence falls due after the last review")
