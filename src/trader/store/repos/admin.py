"""E17 bounded core.db reads on the existing single writer; no new connection or writes."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from typing import TYPE_CHECKING

from trader.store.audit_db import AuditLog, now
from trader.store.repos.base import RepositoryError, load_row
from trader.store.repos.models import FillRow, OrderRow
from trader.store.writer_thread import WriterThread
from trader_domain.admin_wire import MAX_ROWS
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.store.connection import WriterConnection


class AdminReadError(ValueError):
    """An unavailable or malformed read, never a raw database or venue message."""


@dataclass(frozen=True, slots=True)
class JournalEntry:
    sequence: int
    book: RiskBook | None
    ts_utc_ns: int
    component: str
    action: str
    row_hash: str


@dataclass(frozen=True, slots=True)
class ReadSnapshot[T]:
    as_of_utc_ns: int
    rows: tuple[T, ...]


def _bound(book: RiskBook | None, limit: int) -> None:
    if book is not None and type(book) is not RiskBook:
        raise AdminReadError("ADMIN_READ_BOOK_REFUSED")
    if type(limit) is not int or not 1 <= limit <= MAX_ROWS:
        raise AdminReadError("ADMIN_READ_LIMIT_REFUSED")


class AdminReadRepository:
    """One bounded query and verified materialized rows, serialized with their owner.

    PAPER and other books are not redirected to paper.db: an empty core.db
    selection is an empty selection, never a claim about another owner's data.
    ReadSnapshot.as_of_utc_ns is the read time, not an exchange freshness claim.
    """

    def __init__(self, owner: WriterThread) -> None:
        if (
            type(owner) is not WriterThread
            or owner.settings.path.name != "core.db"
            or owner.schema.database_name != "core.db"
        ):
            raise AdminReadError("ADMIN_READ_CORE_OWNER_REQUIRED")
        self.owner = owner

    def _verify(self, writer: WriterConnection) -> None:
        if writer.settings != self.owner.settings:
            raise AdminReadError("ADMIN_READ_OWNER_CHANGED")
        AuditLog(writer, self.owner.clock).verify_new()

    async def _read[T](self, operation: Callable[[WriterConnection], T]) -> T:
        try:
            return await self.owner.run(operation)
        except sqlite3.Error:
            raise AdminReadError("ADMIN_READ_DATABASE_UNAVAILABLE") from None

    async def orders(self, book: RiskBook, limit: int) -> ReadSnapshot[OrderRow]:
        if type(book) is not RiskBook:
            raise AdminReadError("ADMIN_READ_BOOK_REFUSED")
        _bound(book, limit)

        def read(writer: WriterConnection) -> ReadSnapshot[OrderRow]:
            self._verify(writer)
            keys = writer.query(
                'SELECT client_id FROM "order" WHERE book=? '
                "ORDER BY ts_utc_ns DESC,client_id DESC LIMIT ?",
                (book.value, limit),
            )
            result: list[OrderRow] = []
            for key in keys:
                row = load_row(writer, OrderRow, key, self.owner.clock)
                if row is None or row.book is not book:
                    raise RepositoryError("ADMIN_ORDER_CHANGED")
                result.append(row)
            return ReadSnapshot(now(self.owner.clock), tuple(result))

        return await self._read(read)

    async def fills(self, book: RiskBook, limit: int) -> ReadSnapshot[FillRow]:
        if type(book) is not RiskBook:
            raise AdminReadError("ADMIN_READ_BOOK_REFUSED")
        _bound(book, limit)

        def read(writer: WriterConnection) -> ReadSnapshot[FillRow]:
            self._verify(writer)
            keys = writer.query(
                "SELECT venue_id,venue,symbol,trade_id FROM fill WHERE book=? "
                "ORDER BY event_time_ms DESC,venue_id DESC,venue DESC,symbol DESC,trade_id DESC "
                "LIMIT ?",
                (book.value, limit),
            )
            result: list[FillRow] = []
            for key in keys:
                row = load_row(writer, FillRow, key, self.owner.clock)
                if row is None or row.book is not book:
                    raise RepositoryError("ADMIN_FILL_CHANGED")
                result.append(row)
            return ReadSnapshot(now(self.owner.clock), tuple(result))

        return await self._read(read)

    async def journal(self, limit: int) -> ReadSnapshot[JournalEntry]:
        _bound(None, limit)

        def read(writer: WriterConnection) -> ReadSnapshot[JournalEntry]:
            self._verify(writer)
            rows = writer.query(
                "SELECT seq,book,ts_utc_ns,component,action,row_hash "
                "FROM audit_log ORDER BY seq DESC LIMIT ?",
                (limit,),
            )
            result: list[JournalEntry] = []
            for seq, book, at, component, action, digest in rows:
                if (
                    type(seq) is not int
                    or seq < 1
                    or type(at) is not int
                    or at < 0
                    or type(component) is not str
                    or type(action) is not str
                    or type(digest) is not str
                    or (book is not None and type(book) is not str)
                ):
                    raise AdminReadError("ADMIN_JOURNAL_CHANGED")
                result.append(
                    JournalEntry(
                        seq, None if book is None else RiskBook(book), at, component, action, digest
                    )
                )
            return ReadSnapshot(now(self.owner.clock), tuple(result))

        return await self._read(read)
