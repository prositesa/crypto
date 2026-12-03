"""The review queue's Trading Center rows, projected from one OP17 queue snapshot.

Owner document: the Phase 10-11 plan of 2026-10-15 (.cache/p10-design/PLAN.md), task OP18 Files
    ("the Trading Center management-state views"); master-prompt M§62 (Trading Center).
Filled in: Phase 11 (AR-P-11), task OP18: the pure projection only. Serving it and joining a
    position with its management row stay BLOCKED on the E17 read surface and the trader.sys
    composition.

``review_rows`` reads one ``ReviewQueueState`` (as ``ReviewDue.snapshot`` returns it) and the
two ``manage.review`` settings ``ReviewDue`` was built with (the daily cap and the periodic
interval); it opens no store and reads no clock. It reads only the queue's current fields: per
slot the position's book and trade, the last review time and the queued wakes; per pending batch
its reference, book, purpose and deadline and whether it is prepared; the units reserved today,
the alerts and the missed books. Books are ordered by name and positions by book and trade (the
queue's own key), whatever the journal order; batches and alerts keep their journal order.
AR-P-10: trader.plans and L0 only (no trader.positions import).
"""

from trader.plans.review import PreparedReview, ReviewBatch, ReviewQueueState
from trader_domain.manage_view import (
    ReviewAlertRow,
    ReviewBatchRow,
    ReviewBookRow,
    ReviewPositionRow,
)
from trader_domain.risk_intent import RiskBook

type ReviewRows = tuple[tuple[ReviewBookRow, ...], tuple[ReviewPositionRow, ...]]
"""One row per book that has a position, a batch, an alert or a missed cycle, then one row per
open position."""


def review_rows(state: ReviewQueueState, *, max_per_day: int, interval_ns: int) -> ReviewRows:
    """The book rows and the position rows of ``state``.

    Raises:
        TypeError: ``state`` is not a native ``ReviewQueueState``.
        ValueError: a setting is not a positive native int, or the state fails a row check.
    """
    if type(state) is not ReviewQueueState:
        raise TypeError("native ReviewQueueState required")
    for value in (max_per_day, interval_ns):
        if type(value) is not int or value <= 0:
            raise ValueError("the review settings are positive native ints")
    present = {
        *(slot.position.book for slot in state.slots),
        *(pending.batch.book for pending in state.pending),
        *(alert.book for alert in state.alerts),
        *state.missed_books,
    }
    books = tuple(
        ReviewBookRow(
            book=book,
            reserved_today=state.reserved_today,
            max_per_day=max_per_day,
            batches=tuple(
                _batch_row(pending.batch, pending.prepared)
                for pending in state.pending
                if pending.batch.book is book
            ),
            missed=book in state.missed_books,
            alerts=tuple(
                ReviewAlertRow(reason=alert.reason, batch_ref=alert.batch_ref)
                for alert in state.alerts
                if alert.book is book
            ),
        )
        for book in sorted(present, key=_book_order)
    )
    positions = tuple(
        ReviewPositionRow(
            book=slot.position.book,
            trade_ref=slot.position.trade_ref,
            last_review_ns=slot.last_review_ns,
            wakes=tuple(wake.value for wake in slot.wakes),
            cadence_due_ns=slot.last_review_ns + interval_ns,
        )
        for slot in sorted(
            state.slots, key=lambda item: (item.position.book.value, item.position.trade_ref)
        )
    )
    return books, positions


def _book_order(book: RiskBook) -> str:
    """The queue's own book order (``ReviewDue._key``): by name."""
    return book.value


def _batch_row(batch: ReviewBatch, prepared: PreparedReview | None) -> ReviewBatchRow:
    """One reserved batch; the prepared request's deadline is the one in force once prepared."""
    deadline = batch.deadline_ns if prepared is None else prepared.deadline_ns
    horizon = batch.operation_horizon
    if horizon is not None:
        # Display the original Core UTC value as DATA. Only the actual native
        # owner may expire this reservation using its original monotonic cap.
        return ReviewBatchRow(
            batch_ref=batch.batch_ref,
            purpose=batch.purpose.value,
            deadline_ns=horizon.deadline_utc_ns,
            prepared=prepared is not None,
            deadline_clock="CORE_UTC",
        )
    if deadline is None:
        raise ValueError("legacy review deadline unavailable")
    return ReviewBatchRow(
        batch_ref=batch.batch_ref,
        purpose=batch.purpose.value,
        deadline_ns=deadline,
        prepared=prepared is not None,
    )
