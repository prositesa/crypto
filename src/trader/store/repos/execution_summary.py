"""Bounded, read-only intent/order/fill observations from one Store snapshot."""

from collections.abc import Callable
from dataclasses import dataclass

from trader.store.connection import ReaderConnection
from trader.store.repos.base import RepositoryError, load_row
from trader.store.repos.models import (
    FillRow,
    OrderRow,
    PaperFillRow,
    PaperOrderRow,
    RiskReservationRow,
)
from trader.store.writer_thread import WriterThread
from trader_domain.clock import Clock
from trader_domain.paper_money import PaperMoneyCodec
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import InstrumentKey

type SummaryOrder = OrderRow | PaperOrderRow
type SummaryFill = FillRow | PaperFillRow


@dataclass(frozen=True, slots=True)
class ExecutionRows:
    """Committed observations only; no admission, ownership or execution authority."""

    intent_id: str
    book: RiskBook
    key: InstrumentKey
    orders: tuple[SummaryOrder, ...]
    fills: tuple[SummaryFill, ...]
    reservations: tuple[RiskReservationRow, ...]
    audit_sequence: int


def _request(intent_id: object, book: object, key: object) -> None:
    if not isinstance(intent_id, str) or not intent_id or "\x00" in intent_id:
        raise ValueError("EXECUTION_SUMMARY_INTENT_REQUIRED")
    if not isinstance(book, RiskBook) or not isinstance(key, InstrumentKey):
        raise TypeError("EXECUTION_SUMMARY_SCOPE_REQUIRED")


class ExecutionSummaryRepository:
    """Use the Store's existing cancellable reader, never its write-job queue.

    An over-limit intent is unavailable rather than silently losing old children.
    The limit bounds report materialization, not accepted orders or trade capacity.
    """

    def __init__(
        self,
        owner: WriterThread,
        *,
        timeout_ms: int,
        max_rows: int = 10_000,
        paper_owner: WriterThread | None = None,
    ) -> None:
        if type(timeout_ms) is not int or timeout_ms <= 0:
            raise ValueError("EXECUTION_SUMMARY_READ_BUDGET_REQUIRED")
        if type(max_rows) is not int or max_rows <= 0:
            raise ValueError("EXECUTION_SUMMARY_ROW_LIMIT_REQUIRED")
        self._owner, self._timeout_ms, self._max_rows = owner, timeout_ms, max_rows
        self._paper_owner = paper_owner

    async def read(self, intent_id: str, book: RiskBook, key: InstrumentKey) -> ExecutionRows:
        _request(intent_id, book, key)
        detached = InstrumentKey(key.segment, key.symbol)
        expected_home = "core.db" if book is RiskBook.LIVE else "paper.db"
        owner = (
            self._owner if self._owner.settings.path.name == expected_home else self._paper_owner
        )
        if owner is None or owner.settings.path.name != expected_home:
            raise RepositoryError("EXECUTION_SUMMARY_DATABASE_NOT_COMPOSED")
        return await owner.read_snapshot(
            lambda reader, check: self._read(reader, check, intent_id, book, detached, owner.clock),
            timeout_ms=self._timeout_ms,
        )

    def _read(
        self,
        reader: ReaderConnection,
        check: Callable[[], None],
        intent_id: str,
        book: RiskBook,
        key: InstrumentKey,
        clock: Clock,
    ) -> ExecutionRows:
        scope = (intent_id, book.value, key.venue.value, key.segment.value, key.symbol)
        paper = book is not RiskBook.LIVE
        order_class: type[SummaryOrder] = PaperOrderRow if paper else OrderRow
        fill_class: type[SummaryFill] = PaperFillRow if paper else FillRow
        codec = PaperMoneyCodec.DERIVED_V1 if book is RiskBook.PAPER else None
        # Only these fixed table pairs are selected; no request text becomes SQL.
        if paper:
            order_sql = (
                "SELECT client_id FROM paper_order WHERE intent_id=? AND book=? "
                "AND venue_id=? AND venue=? AND symbol=? AND purpose='PRIMARY' "
                "ORDER BY client_id LIMIT ?"
            )
            fill_sql = (
                "SELECT f.venue_id,f.venue,f.symbol,f.trade_id FROM paper_fill f "
                "WHERE f.book=? AND f.venue_id=? AND f.venue=? AND f.symbol=? AND EXISTS "
                "(SELECT 1 FROM paper_order o WHERE o.intent_id=? AND o.book=f.book "
                "AND o.venue_id=f.venue_id AND o.venue=f.venue AND o.symbol=f.symbol "
                "AND o.purpose='PRIMARY' AND (o.client_id=f.client_id OR o.order_id=f.order_id)) "
                "ORDER BY f.trade_id LIMIT ?"
            )
        else:
            order_sql = (
                'SELECT client_id FROM "order" WHERE intent_id=? AND book=? '
                "AND venue_id=? AND venue=? AND symbol=? AND purpose='PRIMARY' "
                "ORDER BY client_id LIMIT ?"
            )
            fill_sql = (
                "SELECT f.venue_id,f.venue,f.symbol,f.trade_id FROM fill f "
                "WHERE f.book=? AND f.venue_id=? AND f.venue=? AND f.symbol=? AND EXISTS "
                '(SELECT 1 FROM "order" o WHERE o.intent_id=? AND o.book=f.book '
                "AND o.venue_id=f.venue_id AND o.venue=f.venue AND o.symbol=f.symbol "
                "AND o.purpose='PRIMARY' AND (o.client_id=f.client_id OR o.order_id=f.order_id)) "
                "ORDER BY f.trade_id LIMIT ?"
            )
        check()
        order_ids = reader.query(order_sql, (*scope, self._max_rows + 1))
        fill_ids = reader.query(fill_sql, (*scope[1:], intent_id, self._max_rows + 1))
        # PAPER's financial history is owned by paper.db. Never join a separate
        # core.db reservation cut into this snapshot or guess a target by adding
        # child quantities (replacement/retry children may overlap).
        reservation_ids = (
            []
            if paper
            else reader.query(
                "SELECT reservation_id FROM risk_reservation WHERE intent_id=? AND book=? "
                "AND venue_id=? AND venue=? AND symbol=? ORDER BY reservation_id LIMIT 2",
                scope,
            )
        )
        if len(order_ids) > self._max_rows or len(fill_ids) > self._max_rows:
            raise RepositoryError("EXECUTION_SUMMARY_ROW_LIMIT_EXCEEDED")
        orders: list[SummaryOrder] = []
        for identity in order_ids:
            check()
            order_row = load_row(reader, order_class, identity, clock, money_codec=codec)
            if order_row is None:
                raise RepositoryError("EXECUTION_SUMMARY_ORDER_DISAPPEARED")
            orders.append(order_row)
        fills: list[SummaryFill] = []
        for identity in fill_ids:
            check()
            fill_row = load_row(reader, fill_class, identity, clock, money_codec=codec)
            if fill_row is None:
                raise RepositoryError("EXECUTION_SUMMARY_FILL_DISAPPEARED")
            fills.append(fill_row)
        reservations = []
        for identity in reservation_ids:
            check()
            reservation_row = load_row(reader, RiskReservationRow, identity, clock)
            if reservation_row is None:
                raise RepositoryError("EXECUTION_SUMMARY_RESERVATION_DISAPPEARED")
            reservations.append(reservation_row)
        check()
        audit_sequence = reader.query("SELECT COALESCE(MAX(seq),0) FROM audit_log")[0][0]
        if type(audit_sequence) is not int:
            raise RepositoryError("EXECUTION_SUMMARY_AUDIT_SEQUENCE_REQUIRED")
        return ExecutionRows(
            intent_id, book, key, tuple(orders), tuple(fills), tuple(reservations), audit_sequence
        )
