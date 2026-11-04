"""P5 E14 native SliceAdmission of the risk ledger: every TWAP slice under ONE reservation.

The engine's admission reserves the whole approval once and its TX1 binds slice 0's order
(the plain DISPATCH of every entry). This port then publishes, through the native repository's
own lifecycle CAS (``apply_lifecycle``), the L0 schedule facts of trader_domain.risk_reservations:

- ``open``: slice 0's SLICE, before slice 0 can leave, so the schedule exists before any outcome
  of slice 0 (a TERMINAL of slice 0 then settles its share only, never the whole reservation);
- ``commit``: the TX1 of one later slice row: its SLICE (its own client id and share, bound
  under the same reservation, never above the approval) and then its dispatch row;
- ``release``: the TERMINAL of one settled slice order (0 for a NOT_SENT or REJECTED slice,
  which frees its share; else its final executed quantity);
- ``end`` and ``end_open``: the schedule's END when its run ends (completed, max_slices, a stop,
  a refusal) or, at a restart, for every schedule no live run holds; the unsent remainder is
  released and every working share keeps what it holds.

A SLICE or END that L0 would answer with a fault is never published (RISK.CALC_FAILURE, nothing
changed): a pre-send binding is a local decision, not a fact. A release that contradicts the
facts already held is a fact and is kept as the conflict it is (the whole approval is held).
TWAP books only (SIMULATION and PAPER; C-26): a LIVE or BACKTEST row is refused. Nothing here
sends, signs, reads a clock or decides risk.
"""

from collections.abc import Callable
from decimal import Decimal
from fractions import Fraction
from typing import Final, Protocol

from trader.risk.durable_repository import DurableRiskRepository
from trader.risk.memory_store import (
    InvalidCommit,
    MemoryRiskRepository,
    NativeRiskRepository,
    Stale,
)
from trader.risk.reservations import End, LifecycleEvent, Slice, Terminal, lifecycle_transition
from trader_domain.exchange_models import OrderKind, PositionDirection, Side
from trader_domain.exec_ids import DispatchPurpose
from trader_domain.exec_journal import DispatchRecord
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import content_hash
from trader_domain.risk_reservations import (
    OrderBinding,
    ReservationEvent,
    ReservationEventKind,
    ReservationItem,
    ReservationLedger,
    ScheduleView,
    schedule_view,
)

SLICE_BOOKS: Final = frozenset({RiskBook.SIMULATION, RiskBook.PAPER})
"""C-26: a TWAP schedule exists on the SIMULATION and PAPER books only, never on LIVE."""
_ATTEMPTS: Final = 3
"""Bounded CAS races per publication; a lost race is recomputed on the latest ledger."""

type _Make = Callable[[ReservationItem], LifecycleEvent | None]


class SliceRows(Protocol):
    def reserve(self, record: DispatchRecord) -> None:
        """Store one slice's dispatch row CREATED (the journal's TX1 row); raise when not."""
        ...


def _bound(ledger: ReservationLedger, intent_id: str) -> ReservationItem | None:
    """The intent's one dispatched reservation (a revoked replacement is never dispatched)."""
    items = [
        item
        for item in ledger.items
        if item.spec.original.intent_id == intent_id and item.binding is not None
    ]
    return items[0] if len(items) == 1 else None


def _slice_row(item: ReservationItem, record: DispatchRecord, *, first: bool) -> bool:
    """A risk-increasing PRIMARY order row of this reservation's own identity."""
    original = item.spec.original
    side = Side.BUY if original.direction is PositionDirection.LONG else Side.SELL
    key = record.key
    return (
        type(record) is DispatchRecord
        and key.intent_id == original.intent_id
        and key.purpose is DispatchPurpose.PRIMARY
        and key.attempt == 0
        and (key.slice == 0) is first
        and record.scope.book is original.book
        and record.instrument == original.key
        and record.kind is OrderKind.ORDER
        and record.side is side
        and not record.reduce_only
        and not record.safety_exit
        and type(record.client_id) is str
        and type(record.quantity) is Decimal
        and record.quantity.is_finite()
        and record.quantity > 0
    )


def _binding(item: ReservationItem, client_id: str) -> OrderBinding:
    original = item.spec.original
    return OrderBinding(original.book, original.key, original.trade_ref, client_id)


class LedgerSlices:
    """The native SliceAdmission port over the risk engine's own native repository."""

    def __init__(self, repository: NativeRiskRepository, rows: SliceRows) -> None:
        if type(repository) not in {MemoryRiskRepository, DurableRiskRepository}:
            raise TypeError("slice admission requires an exact native risk repository")
        self._repository = repository
        self._rows = rows

    def schedule(self, book: RiskBook, intent_id: str) -> ScheduleView | None:
        """The intent's opened schedule (its shares and what they hold), else None."""
        if type(book) is not RiskBook or book not in SLICE_BOOKS:
            return None
        snapshot = self._repository.read(book)
        item = None if snapshot is None else _bound(snapshot.ledger, intent_id)
        return None if item is None else schedule_view(item)

    def open(self, first: DispatchRecord) -> RiskCode | None:
        """Slice 0's SLICE under the reservation its admission dispatched; None once open."""
        if type(first) is not DispatchRecord:
            return RiskCode.CALC_FAILURE

        def make(item: ReservationItem) -> LifecycleEvent | None:
            binding = item.binding
            if (
                binding is None
                or not _slice_row(item, first, first=True)
                or binding.client_order_id != first.client_id
                or first.quantity is None
            ):
                return None
            reservation_id = item.spec.original.reservation_id
            return Slice(
                reservation_id,
                ReservationEvent(
                    ReservationEventKind.SLICE,
                    content_hash({"slice": first.body(), "reservation": reservation_id}),
                    binding,
                    Fraction(first.quantity),
                    first.request_hash,
                ),
            )

        return self._publish(first.scope.book, first.key.intent_id, make, keep_faults=False)

    def commit(self, record: DispatchRecord) -> RiskCode | None:
        """TX1 of one later slice row: its SLICE under the same reservation, then its row."""
        if type(record) is not DispatchRecord:
            return RiskCode.CALC_FAILURE

        def make(item: ReservationItem) -> LifecycleEvent | None:
            if (
                not _slice_row(item, record, first=False)
                or record.client_id is None
                or record.quantity is None
            ):
                return None
            reservation_id = item.spec.original.reservation_id
            return Slice(
                reservation_id,
                ReservationEvent(
                    ReservationEventKind.SLICE,
                    content_hash({"slice": record.body(), "reservation": reservation_id}),
                    _binding(item, record.client_id),
                    Fraction(record.quantity),
                    record.request_hash,
                ),
            )

        code = self._publish(record.scope.book, record.key.intent_id, make, keep_faults=False)
        if code is None:
            # Bound before its row: a crash between the two holds the share (conservative)
            # until its schedule's END and the reconciliation of an order that never existed.
            self._rows.reserve(record)
        return code

    def release(self, record: DispatchRecord, filled: Decimal) -> RiskCode | None:
        """The TERMINAL of one settled slice order: ``filled`` is its final executed quantity
        (0 for a NOT_SENT or REJECTED slice, which frees its whole share)."""
        if (
            type(record) is not DispatchRecord
            or type(filled) is not Decimal
            or not filled.is_finite()
            or filled < 0
        ):
            return RiskCode.CALC_FAILURE

        def make(item: ReservationItem) -> LifecycleEvent | None:
            if (
                not _slice_row(item, record, first=record.key.slice == 0)
                or record.client_id is None
            ):
                return None
            reservation_id = item.spec.original.reservation_id
            identity = content_hash(
                {"terminal": record.body(), "filled": str(filled), "reservation": reservation_id}
            )
            return Terminal(
                reservation_id,
                ReservationEvent(
                    ReservationEventKind.TERMINAL,
                    identity,
                    _binding(item, record.client_id),
                    Fraction(filled),
                    identity,
                ),
            )

        return self._publish(record.scope.book, record.key.intent_id, make, keep_faults=True)

    def end(self, book: RiskBook, intent_id: str) -> RiskCode | None:
        """The schedule's END: its unsent remainder is released; None once ended."""

        def make(item: ReservationItem) -> LifecycleEvent | None:
            binding = item.binding
            if binding is None:
                return None
            reservation_id = item.spec.original.reservation_id
            identity = content_hash({"end": reservation_id})
            return End(
                reservation_id,
                ReservationEvent(ReservationEventKind.END, identity, binding, None, identity),
            )

        return self._publish(book, intent_id, make, keep_faults=False)

    def end_open(self, book: RiskBook) -> tuple[str, ...]:
        """At a restart: END every opened schedule of ``book`` (no run of this process holds
        one, and a schedule is never re-sliced); the intent ids it ended. A schedule whose END
        cannot be published stays open, so it keeps holding the whole approval."""
        if book not in SLICE_BOOKS:
            return ()
        snapshot = self._repository.read(book)
        if snapshot is None:
            return ()
        ended: list[str] = []
        for item in snapshot.ledger.items:
            view = schedule_view(item)
            if view is None or view.ended:
                continue
            intent_id = item.spec.original.intent_id
            if self.end(book, intent_id) is None:
                ended.append(intent_id)
        return tuple(ended)

    def _publish(
        self, book: RiskBook, intent_id: str, make: _Make, *, keep_faults: bool
    ) -> RiskCode | None:
        if type(book) is not RiskBook or book not in SLICE_BOOKS or type(intent_id) is not str:
            return RiskCode.CALC_FAILURE
        for _attempt in range(_ATTEMPTS):
            try:
                outcome = self._attempt(book, intent_id, make, keep_faults=keep_faults)
            except (InvalidCommit, ValueError):
                return RiskCode.CALC_FAILURE
            if not isinstance(outcome, Stale):
                return outcome
        return RiskCode.CALC_FAILURE

    def _attempt(
        self, book: RiskBook, intent_id: str, make: _Make, *, keep_faults: bool
    ) -> RiskCode | Stale | None:
        """One CAS publication on the latest ledger; Stale when another unit won the race."""
        snapshot = self._repository.read(book)
        item = None if snapshot is None else _bound(snapshot.ledger, intent_id)
        event = None if item is None else make(item)
        if snapshot is None or event is None:
            return RiskCode.CALC_FAILURE
        step = lifecycle_transition(snapshot.ledger, event)
        if step.duplicate or (step.faults and not keep_faults):
            # An exact retry publishes nothing; a faulted binding is never published.
            return RiskCode.CALC_FAILURE if step.faults else None
        applied = self._repository.apply_lifecycle(book, snapshot.stamp, event)
        if isinstance(applied, Stale):
            return applied
        return RiskCode.CALC_FAILURE if applied.faults else None
