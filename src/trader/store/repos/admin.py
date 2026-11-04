"""E17 LIVE orders and fills, verified on the existing core.db single writer."""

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
    from trader.store.connection import WriterConnection


class AdminReadError(ValueError):
    """Closed unavailability; never export native SQL or venue error text."""


@dataclass(frozen=True, slots=True)
class ReadSnapshot:
    as_of_utc_ns: int
    rows: tuple[OrderRow, ...]


@dataclass(frozen=True, slots=True)
class FillSnapshot:
    as_of_utc_ns: int
    rows: tuple[FillRow, ...]


class AdminReadRepository:
    def __init__(self, owner: WriterThread) -> None:
        if (
            type(owner) is not WriterThread
            or owner.settings.path.name != "core.db"
            or owner.schema.database_name != "core.db"
        ):
            raise AdminReadError("ADMIN_READ_CORE_OWNER_REQUIRED")
        self.owner = owner

    async def orders(self, book: RiskBook, limit: int) -> ReadSnapshot:
        if type(book) is not RiskBook or book is not RiskBook.LIVE:
            raise AdminReadError("ADMIN_READ_BOOK_REFUSED")
        if type(limit) is not int or not 1 <= limit <= MAX_ROWS:
            raise AdminReadError("ADMIN_READ_LIMIT_REFUSED")

        def read(writer: WriterConnection) -> ReadSnapshot:
            if writer.settings != self.owner.settings:
                raise AdminReadError("ADMIN_READ_OWNER_CHANGED")
            AuditLog(writer, self.owner.clock).verify_new()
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

        try:
            return await self.owner.run(read)
        except sqlite3.Error:
            raise AdminReadError("ADMIN_READ_DATABASE_UNAVAILABLE") from None

    async def fills(self, book: RiskBook, limit: int) -> FillSnapshot:
        if type(book) is not RiskBook or book is not RiskBook.LIVE:
            raise AdminReadError("ADMIN_READ_BOOK_REFUSED")
        if type(limit) is not int or not 1 <= limit <= MAX_ROWS:
            raise AdminReadError("ADMIN_READ_LIMIT_REFUSED")

        def read(writer: WriterConnection) -> FillSnapshot:
            if writer.settings != self.owner.settings:
                raise AdminReadError("ADMIN_READ_OWNER_CHANGED")
            AuditLog(writer, self.owner.clock).verify_new()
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
            return FillSnapshot(now(self.owner.clock), tuple(result))

        try:
            return await self.owner.run(read)
        except sqlite3.Error:
            raise AdminReadError("ADMIN_READ_DATABASE_UNAVAILABLE") from None
