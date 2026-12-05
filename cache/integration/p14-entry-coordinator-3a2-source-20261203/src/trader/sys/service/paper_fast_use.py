"""Read original PAPER FAST accounting without refreshing it or valuing trades.

The native financial cut already owns day-opening equity and FAST realised cash
(including its actual fees/funding). It does not yet own a complete trade census:
its net positions have no trade reference, and its reservations have no budget
class. The separate census below is therefore required, never inferred from the
number of positions/orders and never defaulted to zero. These are read DATA;
native same-writer custody and current-cut admission remain with the PAPER owner.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from typing import TYPE_CHECKING

from pydantic import TypeAdapter

from trader_domain.canonical_json import loads_strict
from trader_domain.exchange_models import OrderStatus, Side
from trader_domain.exec_ids import DispatchPurpose
from trader_domain.exec_journal import DispatchRecord
from trader_domain.exec_machine import OrderRecord, OrderState
from trader_domain.paper_cash import (
    PaperCashAmount,
    PaperCashScalarUnavailableError,
    cash_fraction,
    scalar400_exact,
)
from trader_domain.risk_inputs import (
    FastBookUse,
    IntentId,
    NativePaperDataSource,
    NativePaperSource,
    NativePaperSourceV2,
    Reference,
    TradeId,
)
from trader_domain.risk_intent import NEW_TRADE, IntentAction, RiskBook
from trader_domain.risk_reservations import ReservationPhase

if TYPE_CHECKING:
    from decimal import Decimal

    from trader.risk.memory_store import DecisionReceipt
    from trader.risk.native_paper import NativePaperMachineSnapshot, NativePaperSourceRead
    from trader_domain.exec_ids import DispatchKey
    from trader_domain.paper_ports import PaperEngineRecord
    from trader_domain.risk_intent import TradeIntent
    from trader_domain.venues import InstrumentKey

_ENTRY_REFS = TypeAdapter(tuple[IntentId | TradeId | Reference, ...])
_TERMINAL_ORDERS = frozenset(
    {
        OrderState.FILLED,
        OrderState.CANCELED,
        OrderState.EXPIRED,
        OrderState.REJECTED,
        OrderState.ABSENT,
    }
)


class PaperFastUseUnavailableError(ValueError):
    """An actual operand/bound is unavailable; never an empty FAST book."""


@dataclass(frozen=True, slots=True)
class PaperFastUseBounds:
    """Explicit caller allocations for this read, not financial limits."""

    max_venues: int
    max_open_trades: int
    max_cash_nodes: int
    max_source_chars: int
    max_journal_entries: int

    def __post_init__(self) -> None:
        if any(
            type(value) is not int or value <= 0
            for value in (
                self.max_venues,
                self.max_open_trades,
                self.max_cash_nodes,
                self.max_source_chars,
                self.max_journal_entries,
            )
        ):
            raise ValueError("PAPER_FAST_EXPLICIT_POSITIVE_READ_BOUNDS_REQUIRED")


@dataclass(frozen=True, slots=True)
class PaperFastTradeCensus:
    """Required complete original open/working/reserved FAST-trade projection.

    The original PAPER journal producer must classify by accepted intent/authority,
    retain in-flight entries, and deduplicate one trade across positions, orders
    and reservations. ``entry_refs`` keeps the producer's original accepted intent,
    reservation or published trade identity, without minting or translating IDs.
    It is the complete census, including an explicit
    empty tuple only when the actual journal proved it. ``source_sha256`` binds the
    same NativePaperDataSource (including V2 risk reservations), and the observed
    stamp must be the cut's original stamp. This value grants no native authority.
    """

    source_sha256: str
    as_of_utc_ns: int
    entry_refs: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class PaperFastFinancials:
    """The already-accounted daily cash operands; no trade-count claim."""

    source_sha256: str
    as_of_utc_ns: int
    day_start_utc_ns: int
    day_loss_usd: Decimal
    day_start_equity_usd: Decimal


def _source_size(source: NativePaperDataSource) -> int:
    economic = source.economic_source if isinstance(source, NativePaperSourceV2) else source
    texts = [economic.cut_json, economic.policy_json]
    if isinstance(source, NativePaperSourceV2):
        texts.append(source.risk_ledger_json)
        if source.recheck is not None:
            texts.extend((source.recheck.prior_answer_json, source.recheck.prior_record_json))
    return sum(len(text) for text in texts)


def paper_fast_financials(
    source: NativePaperDataSource, *, bounds: PaperFastUseBounds
) -> PaperFastFinancials:
    """Project one complete canonical cut and preserve its committed UTC stamp.

    Per-venue realised losses are floored at zero before summing, as in the
    existing FAST aggregate. Exact cash fractions are added before converting
    once through the original exact scalar codec. Unrepresentable cash stays an
    explicit error; no rounding, quote, current mark or clock is introduced.
    """
    if type(source) not in {NativePaperSource, NativePaperSourceV2}:
        raise TypeError("PAPER_FAST_ORIGINAL_NATIVE_SOURCE_REQUIRED")
    if type(bounds) is not PaperFastUseBounds:
        raise TypeError("PAPER_FAST_EXPLICIT_READ_BOUNDS_REQUIRED")
    if _source_size(source) > bounds.max_source_chars:
        raise PaperFastUseUnavailableError("PAPER_FAST_SOURCE_READ_BOUND_EXCEEDED")
    economic = source.economic_source if isinstance(source, NativePaperSourceV2) else source
    cut, policy = economic.validated_originals()
    venues = cut.account_graph.venues
    if len(venues) > bounds.max_venues:
        raise PaperFastUseUnavailableError("PAPER_FAST_VENUE_READ_BOUND_EXCEEDED")
    expected = {row.profile.capabilities.scope.venue_id for row in policy.instruments}
    if cut.account_graph.book is not RiskBook.PAPER or {v.venue for v in venues} != expected:
        raise PaperFastUseUnavailableError("PAPER_FAST_COMPLETE_BOOK_CUT_REQUIRED")
    if (
        sum(
            len(value.nodes)
            for venue in venues
            for value in (venue.day_start_equity_usd, venue.fast_realized_pnl_usd)
            if type(value) is PaperCashAmount
        )
        > bounds.max_cash_nodes
    ):
        raise PaperFastUseUnavailableError("PAPER_FAST_CASH_READ_BOUND_EXCEEDED")
    loss = sum(
        (max(Fraction(0), -cash_fraction(v.fast_realized_pnl_usd)) for v in venues),
        Fraction(0),
    )
    equity = sum((cash_fraction(v.day_start_equity_usd) for v in venues), Fraction(0))
    if equity < 0:
        raise PaperFastUseUnavailableError("PAPER_FAST_DAY_OPENING_EQUITY_NEGATIVE")
    try:
        loss_scalar = scalar400_exact(loss)
        equity_scalar = scalar400_exact(equity)
    except PaperCashScalarUnavailableError as error:
        raise PaperFastUseUnavailableError("PAPER_FAST_EXACT_CASH_SCALAR_UNAVAILABLE") from error
    return PaperFastFinancials(
        source.sha256,
        cut.inputs.utc_ns,
        cut.day_start_utc_ns,
        loss_scalar,
        equity_scalar,
    )


def _entry_reference(intent: TradeIntent, active: dict[str, bool]) -> str:
    """Retain an original identity; never translate ti_ into a published trd_."""
    if intent.trade_ref == NEW_TRADE:
        return intent.intent_id
    if intent.action is not IntentAction.ADD:
        raise PaperFastUseUnavailableError("PAPER_FAST_ACCEPTED_ENTRY_CLASSIFICATION_REQUIRED")
    if intent.trade_ref in active:
        return intent.trade_ref
    if len(active) == 1:
        # There is exactly one live original trade in this native net position.
        # ADD extends it; it cannot create a second trade or a new identity.
        return next(iter(active))
    raise PaperFastUseUnavailableError("PAPER_FAST_ADD_TRADE_BINDING_AMBIGUOUS")


def _live_entries(core: PaperEngineRecord, accepted: dict[str, TradeIntent]) -> dict[str, bool]:
    """Use the original complete fill sequence to exclude fully closed episodes.

    The native ledger is netted. A partial reduction among several NEW trades
    has no per-trade allocation in that record, so it stays unavailable rather
    than assuming FIFO, pro rata or a count from retained reservation tombstones.
    """
    orders = {order.order_id: order for order in core.orders}
    quantity = Fraction(0)
    last_flat = 0
    for index, fill in enumerate(core.fills):
        order = orders[fill.order_id]
        delta = Fraction(fill.quantity) * (1 if order.request.side is Side.BUY else -1)
        after = quantity + delta
        if quantity and after and (quantity > 0) != (after > 0):
            raise PaperFastUseUnavailableError("PAPER_FAST_NET_REVERSAL_TRADE_BINDING_REQUIRED")
        quantity = after
        if not quantity:
            last_flat = index + 1
    if quantity != Fraction(core.quantity):
        raise PaperFastUseUnavailableError("PAPER_FAST_COMPLETE_POSITION_FILL_HISTORY_REQUIRED")
    active: dict[str, bool] = {}
    quantity = Fraction(0)
    for fill in core.fills[last_flat:]:
        order = orders[fill.order_id]
        delta = Fraction(fill.quantity) * (1 if order.request.side is Side.BUY else -1)
        if not quantity or (quantity > 0) == (delta > 0):
            intent = accepted.get(order.request.dispatch_key.intent_id)
            if intent is None or order.request.reduce_only:
                raise PaperFastUseUnavailableError("PAPER_FAST_ORIGINAL_ACCEPTED_ENTRY_REQUIRED")
            reference = _entry_reference(intent, active)
            active[reference] = active.get(reference, False) or intent.fast_budget
        elif len(active) != 1:
            raise PaperFastUseUnavailableError("PAPER_FAST_PARTIAL_CLOSE_TRADE_ALLOCATION_REQUIRED")
        quantity += delta
    return active


def _accepted_entries(
    receipts: tuple[DecisionReceipt, ...],
) -> tuple[dict[str, TradeIntent], dict[str, TradeIntent]]:
    accepted: dict[str, TradeIntent] = {}
    reservations: dict[str, TradeIntent] = {}
    for receipt in receipts:
        approval = receipt.answer.approval
        if approval is None:
            continue
        intent = receipt.request.intent
        if intent.book is not RiskBook.PAPER or approval.reservation_id is None:
            raise PaperFastUseUnavailableError("PAPER_FAST_ORIGINAL_ENTRY_RESERVATION_REQUIRED")
        if approval.intent_id != intent.intent_id:
            raise PaperFastUseUnavailableError("PAPER_FAST_ACCEPTED_INTENT_BINDING_CHANGED")
        previous = accepted.setdefault(intent.intent_id, intent)
        reserved = reservations.setdefault(approval.reservation_id, intent)
        if previous != intent or reserved != intent:
            raise PaperFastUseUnavailableError("PAPER_FAST_ACCEPTED_INTENT_BINDING_CHANGED")
    return accepted, reservations


def _machine_entries(
    machine: NativePaperMachineSnapshot,
    accepted: dict[str, TradeIntent],
    active_by_key: dict[InstrumentKey, dict[str, bool]],
) -> tuple[set[str], dict[DispatchKey, OrderRecord]]:
    refs: set[str] = set()
    orders = {
        key: TypeAdapter(OrderRecord).validate_json(raw, strict=True) for key, raw in machine.orders
    }
    for key, raw in machine.dispatches:
        record = DispatchRecord.from_body(loads_strict(raw.encode("ascii")))
        if key.purpose is not DispatchPurpose.PRIMARY or record.reduce_only:
            continue
        order = orders[key]
        # A terminal row is history; its live fills are represented by position.
        if order.state in _TERMINAL_ORDERS:
            continue
        intent = accepted.get(key.intent_id)
        if intent is None or intent.instrument_key != record.instrument:
            raise PaperFastUseUnavailableError("PAPER_FAST_ORIGINAL_ACCEPTED_ENTRY_REQUIRED")
        if intent.fast_budget:
            refs.add(_entry_reference(intent, active_by_key.get(record.instrument, {})))
    return refs, orders


def _working_entries(
    cores: tuple[PaperEngineRecord, ...],
    orders: dict[DispatchKey, OrderRecord],
    accepted: dict[str, TradeIntent],
    active_by_key: dict[InstrumentKey, dict[str, bool]],
) -> set[str]:
    refs: set[str] = set()
    for core in cores:
        for order in core.orders:
            request = order.request
            if request.reduce_only or order.status not in {
                OrderStatus.NEW,
                OrderStatus.PARTIALLY_FILLED,
            }:
                continue
            machine_order = orders.get(request.dispatch_key)
            intent = accepted.get(request.dispatch_key.intent_id)
            if (
                machine_order is None
                or intent is None
                or intent.instrument_key != request.key
                or machine_order.client_id != request.client_id
                or machine_order.state in _TERMINAL_ORDERS
            ):
                raise PaperFastUseUnavailableError(
                    "PAPER_FAST_COMPLETE_WORKING_ENTRY_BINDING_REQUIRED"
                )
            if intent.fast_budget:
                refs.add(_entry_reference(intent, active_by_key[core.profile.key]))
    return refs


def _reserved_entries(
    source: NativePaperSourceV2,
    reservations: dict[str, TradeIntent],
    dispatched: set[str],
    active_by_key: dict[InstrumentKey, dict[str, bool]],
) -> set[str]:
    refs: set[str] = set()
    for item in source.reservation_ledger.items:
        original = item.spec.original
        if item.phase in {ReservationPhase.RELEASED, ReservationPhase.EXPIRED}:
            continue
        intent = reservations.get(original.reservation_id)
        if intent is None:
            raise PaperFastUseUnavailableError("PAPER_FAST_ORIGINAL_ACCEPTED_ENTRY_REQUIRED")
        if item.phase is ReservationPhase.TERMINAL_PENDING_RECONCILIATION:
            continue  # Filled tombstones are represented by actual position.
        if intent.fast_budget and (
            item.phase in {ReservationPhase.RESERVED, ReservationPhase.UNKNOWN}
            or intent.intent_id not in dispatched
        ):
            refs.add(_entry_reference(intent, active_by_key.get(intent.instrument_key, {})))
    return refs


def paper_fast_native_census(
    captured: NativePaperSourceRead, *, bounds: PaperFastUseBounds
) -> PaperFastTradeCensus:
    """Complete accepted-entry/machine census at one original native READ.

    Unsent accepted reservations and uncertain/in-flight PRIMARY entries count.
    Filled orders count only through the current native position episode; CLOSED
    history and terminal zero-fill orders do not. Receipt retries and overlaps
    share one original entry reference. Partial-close allocation among multiple
    NEW trades remains unavailable; this native net ledger has no such binding.
    This read grants neither authority nor paying-account/challenger allocation.
    """
    source = captured.source
    financials = paper_fast_financials(source, bounds=bounds)
    if (
        captured.stamp.book is not RiskBook.PAPER
        or captured.stamp.revision != source.risk_revision
        or captured.stamp.audit_head != source.risk_audit_head
        or captured.risk_digest != captured.machine.risk_digest
        or captured.machine.publication_id != source.risk_publication_id
    ):
        raise PaperFastUseUnavailableError("PAPER_FAST_TRADE_CENSUS_CUT_CHANGED")
    if captured.receipts is None:
        raise PaperFastUseUnavailableError("PAPER_FAST_COMPLETE_RECEIPT_READ_REQUIRED")
    cut, _policy = source.economic_source.validated_originals()
    cores = tuple(core for state in cut.states for core in state.engines)
    rows = (
        len(captured.receipts)
        + len(captured.machine.dispatches)
        + len(captured.machine.orders)
        + sum(len(core.orders) + len(core.fills) for core in cores)
    )
    if rows > bounds.max_journal_entries:
        raise PaperFastUseUnavailableError("PAPER_FAST_JOURNAL_READ_BOUND_EXCEEDED")
    accepted, reservations = _accepted_entries(captured.receipts)
    terms = {item.dispatch_key: item.is_fast for item in cut.inputs.intents}
    for core in cores:
        for order in core.orders:
            intent = accepted.get(order.request.dispatch_key.intent_id)
            if (
                intent is not None
                and not order.request.reduce_only
                and (
                    intent.instrument_key != core.profile.key
                    or terms.get(order.request.dispatch_key) != intent.fast_budget
                )
            ):
                raise PaperFastUseUnavailableError("PAPER_FAST_ECONOMIC_ENTRY_CLASS_CHANGED")
    active_by_key = {core.profile.key: _live_entries(core, accepted) for core in cores}
    refs = {
        reference for active in active_by_key.values() for reference, fast in active.items() if fast
    }
    pending, orders = _machine_entries(captured.machine, accepted, active_by_key)
    refs.update(pending)
    refs.update(_working_entries(cores, orders, accepted, active_by_key))
    refs.update(
        _reserved_entries(source, reservations, {key.intent_id for key in orders}, active_by_key)
    )
    return PaperFastTradeCensus(
        financials.source_sha256, financials.as_of_utc_ns, tuple(sorted(refs))
    )


def paper_fast_trade_census(
    source: NativePaperDataSource, *, bounds: PaperFastUseBounds
) -> PaperFastTradeCensus:
    """Derive only the complete census actually carried by the original source.

    V2 proves an empty book when both its book-wide admission ledger and complete
    native holdings/working entries are empty. A nonempty ledger cannot be counted
    from retained units: FULL fills retain tombstones after CLOSE, while an unsent
    reservation lacks the original accepted intent's FAST/OPEN/ADD classification.
    Those cases require the native owner's same-capture receipts/machine read.
    """
    financials = paper_fast_financials(source, bounds=bounds)
    if type(source) is not NativePaperSourceV2:
        raise PaperFastUseUnavailableError("PAPER_FAST_COMPLETE_TRADE_CENSUS_REQUIRED:NATIVE_V2")
    cut, _policy = source.economic_source.validated_originals()
    if source.reservation_ledger.items or any(
        venue.positions or venue.pending_entries for venue in cut.account_graph.venues
    ):
        raise PaperFastUseUnavailableError(
            "PAPER_FAST_COMPLETE_TRADE_CENSUS_REQUIRED:ACCEPTED_INTENT_MACHINE_SNAPSHOT"
        )
    return PaperFastTradeCensus(financials.source_sha256, financials.as_of_utc_ns, ())


def paper_fast_book_use(
    source: NativePaperDataSource,
    *,
    census: PaperFastTradeCensus | None,
    bounds: PaperFastUseBounds,
) -> FastBookUse:
    """Produce the L0 input only with complete, original same-cut trade facts.

    Missing census is deliberately visible. The owner can expose UNKNOWN/None at
    its existing collector boundary, retaining this reason; it cannot substitute
    an empty tuple, a position count or an observation stamped at read time.
    """
    financials = paper_fast_financials(source, bounds=bounds)
    if census is None:
        census = paper_fast_trade_census(source, bounds=bounds)
    if type(census) is not PaperFastTradeCensus:
        raise TypeError("PAPER_FAST_TYPED_TRADE_CENSUS_REQUIRED")
    if (
        type(census.source_sha256) is not str
        or census.source_sha256 != financials.source_sha256
        or type(census.as_of_utc_ns) is not int
        or census.as_of_utc_ns != financials.as_of_utc_ns
    ):
        raise PaperFastUseUnavailableError("PAPER_FAST_TRADE_CENSUS_CUT_CHANGED")
    if type(census.entry_refs) is not tuple or len(census.entry_refs) > bounds.max_open_trades:
        raise PaperFastUseUnavailableError("PAPER_FAST_TRADE_CENSUS_READ_BOUND_EXCEEDED")
    refs = _ENTRY_REFS.validate_python(census.entry_refs, strict=True)
    if len(set(refs)) != len(refs):
        raise PaperFastUseUnavailableError("PAPER_FAST_TRADE_CENSUS_DUPLICATE")
    return FastBookUse(
        open_trades=len(refs),
        day_loss_usd=financials.day_loss_usd,
        day_start_equity_usd=financials.day_start_equity_usd,
        as_of_utc_ns=financials.as_of_utc_ns,
    )
