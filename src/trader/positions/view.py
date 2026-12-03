"""One managed trade's Trading Center row, projected from its journalled OP16 record.

Owner document: the Phase 10-11 plan of 2026-10-15 (.cache/p10-design/PLAN.md), task OP18 Files
    ("the Trading Center management-state views"); master-prompt M§62 (Trading Center).
Filled in: Phase 11 (AR-P-11), task OP18: the pure projection only. Serving it (``ctl manage
    status``, an admin verb, the portal) stays BLOCKED on the E17 read surface and the trader.sys
    composition.

``position_row`` reads one ``ManagementRecord`` (as ``PositionManager.snapshot`` returns it) and,
when the caller has one, an OBSERVED mark. It opens no journal, reads no clock, market or venue,
and grants no authority. Every number is the existing producer's: the R of a price is
``manage_eval.r_multiple``, the hard deadline ``manage_eval.hard_deadline``, the remaining risk
``manage_eval.risk_usd`` and the PnL P4's ``risk_money.linear_pnl`` in the quote asset of a
linear contract. A contract size is refused at the view boundary. Without a mark the row has no
price, R or PnL. A journal that lists a completed intent as pending contradicts itself and is
refused, never shown as an open order. AR-P-11: trader.positions and L0 only.
"""

from dataclasses import replace
from decimal import Decimal
from fractions import Fraction

from trader.positions.manager import (
    DispatchState,
    ExecutionAvailability,
    ManagementRecord,
    PendingAction,
)
from trader_domain.manage_eval import hard_deadline, r_multiple, risk_usd
from trader_domain.manage_view import (
    ManagedPositionRow,
    ManagementOrderRow,
    ManagementTakeProfitOrderRow,
    PnlUnit,
)
from trader_domain.management_command import TakeProfitRequest
from trader_domain.risk_money import linear_pnl


def position_row(record: ManagementRecord, *, mark: Decimal | None = None) -> ManagedPositionRow:
    """The Trading Center row of ``record``; with an observed ``mark``, also its price, R and
    unrealised PnL of the remaining quantity.

    Raises:
        TypeError: ``record`` is not a native ``ManagementRecord`` or holds a non-native state.
        ValueError: ``mark`` is not a finite Decimal above zero, the contract has a contract size,
            the journal lists a completed intent as pending, or the record fails a row check.
    """
    if type(record) is not ManagementRecord:
        raise TypeError("native ManagementRecord required")
    if mark is not None and (type(mark) is not Decimal or not mark.is_finite() or mark <= 0):
        raise ValueError("an observed mark is a finite native Decimal above zero")
    if type(record.availability) is not ExecutionAvailability:
        raise TypeError("native execution availability required")
    trade, state = record.trade, record.state
    if trade.filters.contract_size is not None:
        raise ValueError("a linear management view has no contract size")
    profile, entry = trade.profile, trade.entry
    remaining = record.remaining_quantity
    current_r: Fraction | None = None
    pnl: Decimal | None = None
    unit: PnlUnit | None = None
    if mark is not None:
        current_r = r_multiple(profile, mark)
        pnl = linear_pnl(profile.side, remaining, profile.entry_price, mark)
        unit = PnlUnit.QUOTE
    return ManagedPositionRow(
        trade_ref=trade.trade_ref,
        book=entry.book,
        venue=entry.venue,
        symbol=entry.symbol,
        side=profile.side,
        entry_price=profile.entry_price,
        entry_stop=profile.stop,
        entry_quantity=profile.quantity,
        remaining_quantity=remaining,
        stop=state.stop,
        exchange_trail_placed=state.exchange_trail_placed,
        best_mark=state.best_mark,
        best_at_ns=state.best_at_ns,
        best_r=r_multiple(profile, state.best_mark),
        worst_mark=state.worst_mark,
        worst_at_ns=state.worst_at_ns,
        worst_r=r_multiple(profile, state.worst_mark),
        hard_deadline_ns=hard_deadline(profile, state),
        state_ver=state.state_ver,
        availability=record.availability.value,
        wind_down=record.wind_down,
        closed=record.closed,
        risk_usd=risk_usd(profile, trade.filters, Fraction(remaining)),
        orders=_order_rows(record),
        current_price=mark,
        current_r=current_r,
        unrealised_pnl=pnl,
        pnl_unit=unit,
    )


def _order_rows(
    record: ManagementRecord,
) -> tuple[ManagementOrderRow | ManagementTakeProfitOrderRow, ...]:
    """The record's pending requests in journal order (the order they were decided and sent).

    Raises:
        ValueError: a pending intent is also completed (a self-contradictory journal).
    """
    completed = frozenset(record.completed_ids)
    if any(pending.command.intent.intent_id in completed for pending in record.pending):
        raise ValueError("a completed id is never an open order")
    return tuple(_order_row(pending) for pending in record.pending)


def _order_row(pending: PendingAction) -> ManagementOrderRow | ManagementTakeProfitOrderRow:
    """One journalled request as its row; its transport state is not a venue effect."""
    if type(pending.state) is not DispatchState:
        raise TypeError("native dispatch state required")
    command = pending.command
    if isinstance(command, TakeProfitRequest):
        return ManagementTakeProfitOrderRow(
            intent_id=command.intent.intent_id,
            target=replace(command.plan.target),
            kind=command.kind,
            dispatch_state=pending.state.value,
            state_ver=command.state_ver,
            cumulative_filled=pending.cumulative_filled,
            created_ns=command.created_ns,
        )
    return ManagementOrderRow(
        intent_id=command.intent.intent_id,
        action=command.step.action,
        reason=command.step.reason,
        dispatch_state=pending.state.value,
        state_ver=command.state_ver,
        cumulative_filled=pending.cumulative_filled,
        created_ns=command.created_ns,
    )
