"""Read-only, per-intent execution totals from actual committed Store fills.

Weighted-fill aggregation adapts Hummingbot TWAPExecutor's executor summary
approach (Hummingbot Foundation, Apache-2.0, commit 3351adad0a09f6a57a202219d3e52fe794672421).
This implementation includes every persisted PRIMARY child, including canceled
or replaced children, rather than retaining a second framework's tracking state.
No report changes an order state, releases a reservation or grants permission.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import ROUND_HALF_EVEN, Context, Decimal, localcontext
from fractions import Fraction
from typing import TYPE_CHECKING, Literal, Protocol

from trader_domain.contract_family import QuantityUnit, quantity_unit_of
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import InstrumentKey, VenueId

if TYPE_CHECKING:
    from trader.store.repos.execution_summary import ExecutionRows, ExecutionSummaryRepository
    from trader.store.repos.models import OrderRow, PaperOrderRow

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
    fee_convention: Literal["COST_POSITIVE"] = "COST_POSITIVE"


class ExecutionSummarySource(Protocol):
    async def read_summary(
        self,
        intent_id: str,
        book: RiskBook,
        key: InstrumentKey,
    ) -> ExecutionSummary: ...


def unavailable_summary(
    intent_id: str,
    book: RiskBook,
    key: InstrumentKey,
    error_type: str,
) -> ExecutionSummary:
    return ExecutionSummary(
        intent_id=intent_id,
        book=book,
        key=key,
        quantity_unit=quantity_unit_of(key.segment),
        requested_quantity=None,
        confirmed_filled_quantity=None,
        remaining_quantity=None,
        completion_fraction=None,
        weighted_average_price=None,
        fees=(),
        fees_complete=False,
        children=(),
        incomplete_reasons=("SUMMARY_UNAVAILABLE",),
        audit_sequence=None,
        read_error_type=error_type,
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
    integer = value.numerator * (10**scale // value.denominator)
    digits = tuple(int(char) for char in str(abs(integer)))
    return Decimal((int(integer < 0), digits, -scale))


def _quotient(value: Fraction) -> Decimal:
    with localcontext(_DISPLAY_CONTEXT):
        return Decimal(value.numerator) / Decimal(value.denominator)


def _order_index(
    rows: ExecutionRows,
) -> tuple[
    dict[str, OrderRow | PaperOrderRow],
    dict[str, list[OrderRow | PaperOrderRow]],
]:
    by_client: dict[str, OrderRow | PaperOrderRow] = {}
    by_order: dict[str, list[OrderRow | PaperOrderRow]] = {}
    for order in rows.orders:
        if (
            order.intent_id,
            order.book,
            order.venue_id,
            order.venue,
            order.symbol,
            order.purpose,
        ) != (
            rows.intent_id,
            rows.book,
            rows.key.venue,
            rows.key.segment,
            rows.key.symbol,
            "PRIMARY",
        ):
            raise ValueError("EXECUTION_SUMMARY_FOREIGN_CHILD_SCOPE")
        by_client[order.client_id] = order
        if order.order_id is not None:
            by_order.setdefault(order.order_id, []).append(order)
    return by_client, by_order


@dataclass
class _FillTotals:
    quantities: dict[str, Fraction]
    fees: dict[str, Fraction] = field(default_factory=dict)
    quantity: Fraction = Fraction(0)
    notional: Fraction = Fraction(0)
    fee_complete: bool = True
    issues: set[str] = field(default_factory=set)


def _fill_child(
    client_id: str | None,
    order_id: str,
    indices: tuple[dict[str, OrderRow | PaperOrderRow], dict[str, list[OrderRow | PaperOrderRow]]],
) -> OrderRow | PaperOrderRow | None:
    by_client, by_order = indices
    if client_id is not None:
        child = by_client.get(client_id)
        candidates = [child] if child is not None else []
    else:
        candidates = by_order.get(order_id, [])
    matches = [
        order for order in candidates if order.order_id is None or order_id == order.order_id
    ]
    return matches[0] if len(matches) == 1 else None


def _fill_totals(rows: ExecutionRows) -> _FillTotals:
    indices = _order_index(rows)
    totals = _FillTotals({order.client_id: Fraction(0) for order in rows.orders})
    identities: set[tuple[object, ...]] = set()
    for fill in rows.fills:
        if (fill.book, fill.venue_id, fill.venue, fill.symbol) != (
            rows.book,
            rows.key.venue,
            rows.key.segment,
            rows.key.symbol,
        ):
            raise ValueError("EXECUTION_SUMMARY_FOREIGN_FILL_SCOPE")
        identity = (fill.venue_id, fill.venue, fill.symbol, fill.trade_id)
        if identity in identities:
            totals.issues.add("DUPLICATE_FILL_ID")
            totals.fee_complete = False
            continue
        identities.add(identity)
        child = _fill_child(fill.client_id, fill.order_id, indices)
        if child is None or fill.ownership != "OWN":
            totals.issues.add("AMBIGUOUS_OR_FOREIGN_FILL_BINDING")
            totals.fee_complete = False
            continue
        if fill.qty <= 0 or fill.price <= 0 or fill.side != child.side:
            totals.issues.add("INCONSISTENT_FILL_FACTS")
            totals.fee_complete = False
            continue
        delta = Fraction(fill.qty)
        totals.quantities[child.client_id] += delta
        totals.quantity += delta
        totals.notional += delta * Fraction(fill.price)
        if fill.commission is None or not fill.commission_asset:
            totals.fee_complete = False
        else:
            asset = fill.commission_asset
            cost = Fraction(fill.commission)
            # LIVE OKX persists the API's cash-flow sign (charge negative).
            # The other LIVE venues and the local PAPER/SIM matcher store costs.
            if rows.book is RiskBook.LIVE and rows.key.venue is VenueId.OKX:
                cost = -cost
            totals.fees[asset] = totals.fees.get(asset, Fraction(0)) + cost
    return totals


def _requested_quantity(rows: ExecutionRows) -> Decimal | None:
    if len(rows.reservations) != 1:
        return None
    reservation = rows.reservations[0]
    if (
        reservation.intent_id,
        reservation.book,
        reservation.venue_id,
        reservation.venue,
        reservation.symbol,
    ) != (rows.intent_id, rows.book, rows.key.venue, rows.key.segment, rows.key.symbol):
        raise ValueError("EXECUTION_SUMMARY_FOREIGN_RESERVATION_SCOPE")
    return reservation.quantity if reservation.quantity > 0 else None


def summarize(rows: ExecutionRows) -> ExecutionSummary:
    """Project one exact Store snapshot; never infer a fill from an order status."""
    totals = _fill_totals(rows)
    issues, fee_complete = totals.issues, totals.fee_complete
    quantity, notional, fees = totals.quantity, totals.notional, totals.fees
    children = []
    for order in rows.orders:
        observed = _exact(totals.quantities[order.client_id])
        complete = observed == order.cum_qty
        if not complete:
            issues.add("FILL_HISTORY_INCOMPLETE")
            fee_complete = False
        if order.state in _UNRESOLVED:
            issues.add("ORDER_OUTCOME_UNRESOLVED")
        children.append(
            ChildExecutionSummary(
                order.client_id,
                order.order_id,
                order.state,
                order.qty,
                order.cum_qty,
                observed,
                complete,
            )
        )
    requested = _requested_quantity(rows)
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
        "MISSING_OR_AMBIGUOUS_APPROVED_QUANTITY",
        "ORDER_OUTCOME_UNRESOLVED",
    }
    average = _quotient(notional / quantity) if quantity > 0 and not fill_issues else None
    return ExecutionSummary(
        rows.intent_id,
        rows.book,
        rows.key,
        quantity_unit_of(rows.key.segment),
        requested,
        confirmed,
        remaining,
        completion,
        average,
        tuple(FeeTotal(asset, _exact(amount)) for asset, amount in sorted(fees.items())),
        fee_complete,
        tuple(children),
        tuple(sorted(issues)),
        rows.audit_sequence,
    )


class NativeExecutionSummaries:
    """A view of the existing Store, with no cache or second financial ledger."""

    def __init__(self, repository: ExecutionSummaryRepository) -> None:
        self._repository = repository

    async def read_summary(
        self,
        intent_id: str,
        book: RiskBook,
        key: InstrumentKey,
    ) -> ExecutionSummary:
        return summarize(await self._repository.read(intent_id, book, key))
