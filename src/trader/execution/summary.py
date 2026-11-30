"""Read-only, per-intent execution totals from actual committed Store fills.

Weighted-fill aggregation adapts Hummingbot TWAPExecutor's executor summary
approach (Hummingbot Foundation, Apache-2.0, commit 3351adad0a09f6a57a202219d3e52fe794672421).
This implementation includes every persisted PRIMARY child, including canceled
or replaced children, rather than retaining a second framework's tracking state.
No report changes an order state, releases a reservation or grants permission.
"""

from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Context, Decimal, localcontext
from fractions import Fraction
from typing import Protocol

from trader.store.repos.execution_summary import ExecutionRows, ExecutionSummaryRepository
from trader.store.repos.models import OrderRow, PaperOrderRow
from trader_domain.contract_family import QuantityUnit, quantity_unit_of
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import InstrumentKey

_DISPLAY_CONTEXT = Context(prec=34, rounding=ROUND_HALF_EVEN)
_UNRESOLVED = frozenset({"SENT", "UNKNOWN", "ACCEPTED_PENDING"})


@dataclass(frozen=True, slots=True)
class FeeTotal:
    asset: str
    amount: Decimal


@dataclass(frozen=True, slots=True)
class ChildExecutionSummary:
    client_id: str
    order_id: str | None
    state: str
    ordered_quantity: Decimal | None
    recorded_cumulative_quantity: Decimal
    confirmed_filled_quantity: Decimal
    fill_history_complete: bool


@dataclass(frozen=True, slots=True)
class ExecutionSummary:
    """Observed quantities are native instrument units, never cross-venue totals.

    Quantities and currency totals are exact. Price and completion quotients are
    rendered once at 34 significant digits, HALF_EVEN. Missing facts stay explicit;
    confirmed fills are a lower bound while incomplete_reasons is nonempty.
    """

    intent_id: str
    book: RiskBook
    key: InstrumentKey
    quantity_unit: QuantityUnit
    requested_quantity: Decimal | None
    confirmed_filled_quantity: Decimal | None
    remaining_quantity: Decimal | None
    completion_fraction: Decimal | None
    weighted_average_price: Decimal | None
    fees: tuple[FeeTotal, ...]
    fees_complete: bool
    children: tuple[ChildExecutionSummary, ...]
    incomplete_reasons: tuple[str, ...]
    audit_sequence: int | None
    read_error_type: str | None = None


class ExecutionSummarySource(Protocol):
    async def read_summary(
        self, intent_id: str, book: RiskBook, key: InstrumentKey,
    ) -> ExecutionSummary: ...


def unavailable_summary(
    intent_id: str, book: RiskBook, key: InstrumentKey, error_type: str,
) -> ExecutionSummary:
    return ExecutionSummary(
        intent_id, book, key, quantity_unit_of(key.segment), None, None, None, None,
        None, (), False, (), ("SUMMARY_UNAVAILABLE",), None, error_type,
    )


def _exact(value: Fraction) -> Decimal:
    """Convert a terminating rational without the caller's Decimal context."""
    denominator, twos, fives = value.denominator, 0, 0
    while denominator % 2 == 0:
        denominator //= 2
        twos += 1
    while denominator % 5 == 0:
        denominator //= 5
        fives += 1
    if denominator != 1:
        raise ValueError("EXECUTION_SUMMARY_NONTERMINATING_AMOUNT")
    scale = max(twos, fives)
    integer = value.numerator * (10 ** scale // value.denominator)
    digits = tuple(int(char) for char in str(abs(integer)))
    return Decimal((int(integer < 0), digits, -scale))


def _quotient(value: Fraction) -> Decimal:
    with localcontext(_DISPLAY_CONTEXT):
        return Decimal(value.numerator) / Decimal(value.denominator)


def summarize(rows: ExecutionRows) -> ExecutionSummary:
    """Project one exact Store snapshot; never infer a fill from an order status."""
    issues: set[str] = set()
    by_client: dict[str, OrderRow | PaperOrderRow] = {}
    by_order: dict[str, list[OrderRow | PaperOrderRow]] = {}
    for order in rows.orders:
        if (order.intent_id, order.book, order.venue_id, order.venue, order.symbol,
                order.purpose) != (rows.intent_id, rows.book, rows.key.venue,
                                   rows.key.segment, rows.key.symbol, "PRIMARY"):
            raise ValueError("EXECUTION_SUMMARY_FOREIGN_CHILD_SCOPE")
        by_client[order.client_id] = order
        if order.order_id is not None:
            by_order.setdefault(order.order_id, []).append(order)
    quantities = {order.client_id: Fraction(0) for order in rows.orders}
    fees: dict[str, Fraction] = {}
    quantity, notional = Fraction(0), Fraction(0)
    fee_complete = True
    identities: set[tuple[object, ...]] = set()
    for fill in rows.fills:
        if (fill.book, fill.venue_id, fill.venue, fill.symbol) != (
            rows.book, rows.key.venue, rows.key.segment, rows.key.symbol,
        ):
            raise ValueError("EXECUTION_SUMMARY_FOREIGN_FILL_SCOPE")
        identity = (fill.venue_id, fill.venue, fill.symbol, fill.trade_id)
        if identity in identities:
            issues.add("DUPLICATE_FILL_ID")
            fee_complete = False
            continue
        identities.add(identity)
        child = by_client.get(fill.client_id) if fill.client_id is not None else None
        matches = ([child] if child is not None else []) if fill.client_id is not None else by_order.get(fill.order_id, [])
        matches = [order for order in matches if order.order_id is None or fill.order_id == order.order_id]
        if len(matches) != 1 or fill.ownership != "OWN":
            issues.add("AMBIGUOUS_OR_FOREIGN_FILL_BINDING")
            fee_complete = False
            continue
        child = matches[0]
        if fill.qty <= 0 or fill.price <= 0 or fill.side != child.side:
            issues.add("INCONSISTENT_FILL_FACTS")
            fee_complete = False
            continue
        delta = Fraction(fill.qty)
        quantities[child.client_id] += delta
        quantity += delta
        notional += delta * Fraction(fill.price)
        if fill.commission is None or not fill.commission_asset:
            fee_complete = False
        else:
            asset = fill.commission_asset
            fees[asset] = fees.get(asset, Fraction(0)) + Fraction(fill.commission)
    children = []
    for order in rows.orders:
        observed = _exact(quantities[order.client_id])
        complete = observed == order.cum_qty
        if not complete:
            issues.add("FILL_HISTORY_INCOMPLETE")
            fee_complete = False
        if order.state in _UNRESOLVED:
            issues.add("ORDER_OUTCOME_UNRESOLVED")
        children.append(ChildExecutionSummary(
            order.client_id, order.order_id, order.state, order.qty, order.cum_qty,
            observed, complete,
        ))
    requested = None
    if len(rows.reservations) == 1:
        reservation = rows.reservations[0]
        if (reservation.intent_id, reservation.book, reservation.venue_id, reservation.venue,
                reservation.symbol) != (rows.intent_id, rows.book, rows.key.venue,
                                        rows.key.segment, rows.key.symbol):
            raise ValueError("EXECUTION_SUMMARY_FOREIGN_RESERVATION_SCOPE")
        if reservation.quantity > 0:
            requested = reservation.quantity
    if requested is None:
        issues.add("MISSING_OR_AMBIGUOUS_APPROVED_QUANTITY")
    if not fee_complete:
        issues.add("FEE_CURRENCY_OR_AMOUNT_UNKNOWN")
    confirmed = _exact(quantity)
    remaining = completion = None
    quantity_issues = issues - {"FEE_CURRENCY_OR_AMOUNT_UNKNOWN"}
    if requested is not None and not quantity_issues:
        if quantity > Fraction(requested):
            issues.add("FILL_QUANTITY_ABOVE_APPROVAL")
        else:
            remaining = _exact(Fraction(requested) - quantity)
            completion = _quotient(quantity / Fraction(requested))
    fill_issues = quantity_issues - {
        "MISSING_OR_AMBIGUOUS_APPROVED_QUANTITY", "ORDER_OUTCOME_UNRESOLVED",
    }
    average = _quotient(notional / quantity) if quantity > 0 and not fill_issues else None
    return ExecutionSummary(
        rows.intent_id, rows.book, rows.key, quantity_unit_of(rows.key.segment),
        requested, confirmed, remaining, completion, average,
        tuple(FeeTotal(asset, _exact(amount)) for asset, amount in sorted(fees.items())),
        fee_complete, tuple(children), tuple(sorted(issues)), rows.audit_sequence,
    )


class NativeExecutionSummaries:
    """A view of the existing Store, with no cache or second financial ledger."""

    def __init__(self, repository: ExecutionSummaryRepository) -> None:
        self._repository = repository

    async def read_summary(
        self, intent_id: str, book: RiskBook, key: InstrumentKey,
    ) -> ExecutionSummary:
        return summarize(await self._repository.read(intent_id, book, key))
