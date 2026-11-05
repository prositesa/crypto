"""E17 LIVE orders/fills and audit metadata on the existing core.db single writer."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from typing import TYPE_CHECKING

from trader.store.audit_db import AuditLog, now
from trader.store.repos.base import RepositoryError, load_row
from trader.store.repos.models import FillRow, OrderRow
from trader.store.writer_thread import WriterThread
from trader_domain.admin_wire import MAX_ROWS
from trader_domain.clock import NS_PER_MS
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.store.connection import ReaderConnection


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


@dataclass(frozen=True, slots=True)
class JournalEntry:
    sequence: int
    book: RiskBook | None
    ts_utc_ns: int
    component: str
    action: str
    row_hash: str


@dataclass(frozen=True, slots=True)
class JournalSnapshot:
    as_of_utc_ns: int
    rows: tuple[JournalEntry, ...]


class AdminReadRepository:
    def __init__(self, owner: WriterThread, *, timeout_ms: int) -> None:
        if (
            type(timeout_ms) is not int
            or timeout_ms <= 0
            or type(owner) is not WriterThread
            or owner.settings.path.name != "core.db"
            or owner.schema.database_name != "core.db"
        ):
            raise AdminReadError("ADMIN_READ_CORE_OWNER_REQUIRED")
        self.owner = owner
        self._timeout_ms = timeout_ms

    async def orders(self, book: RiskBook, limit: int) -> ReadSnapshot:
        if type(book) is not RiskBook or book is not RiskBook.LIVE:
            raise AdminReadError("ADMIN_READ_BOOK_REFUSED")
        if type(limit) is not int or not 1 <= limit <= MAX_ROWS:
            raise AdminReadError("ADMIN_READ_LIMIT_REFUSED")

        def read(writer: ReaderConnection, check: Callable[[], None]) -> ReadSnapshot:
            if writer.settings != self.owner.settings:
                raise AdminReadError("ADMIN_READ_OWNER_CHANGED")
            AuditLog(writer, self.owner.clock, abort_check=check).verify_new()
            keys = writer.query(
                'SELECT client_id FROM "order" WHERE book=? '
                "ORDER BY ts_utc_ns DESC,client_id DESC LIMIT ?",
                (book.value, limit),
            )
            result: list[OrderRow] = []
            for key in keys:
                check()
                row = load_row(writer, OrderRow, key, self.owner.clock)
                if row is None or row.book is not book:
                    raise RepositoryError("ADMIN_ORDER_CHANGED")
                result.append(row)
            return ReadSnapshot(now(self.owner.clock), tuple(result))

        try:
            return await self.owner.read_snapshot(
                read, deadline_ns=self.owner.clock.monotonic_ns() + self._timeout_ms * NS_PER_MS
            )
        except sqlite3.Error:
            raise AdminReadError("ADMIN_READ_DATABASE_UNAVAILABLE") from None

    async def fills(self, book: RiskBook, limit: int) -> FillSnapshot:
        if type(book) is not RiskBook or book is not RiskBook.LIVE:
            raise AdminReadError("ADMIN_READ_BOOK_REFUSED")
        if type(limit) is not int or not 1 <= limit <= MAX_ROWS:
            raise AdminReadError("ADMIN_READ_LIMIT_REFUSED")

        def read(writer: ReaderConnection, check: Callable[[], None]) -> FillSnapshot:
            if writer.settings != self.owner.settings:
                raise AdminReadError("ADMIN_READ_OWNER_CHANGED")
            AuditLog(writer, self.owner.clock, abort_check=check).verify_new()
            keys = writer.query(
                "SELECT venue_id,venue,symbol,trade_id FROM fill WHERE book=? "
                "ORDER BY event_time_ms DESC,venue_id DESC,venue DESC,symbol DESC,trade_id DESC "
                "LIMIT ?",
                (book.value, limit),
            )
            result: list[FillRow] = []
            for key in keys:
                check()
                row = load_row(writer, FillRow, key, self.owner.clock)
                if row is None or row.book is not book:
                    raise RepositoryError("ADMIN_FILL_CHANGED")
                result.append(row)
            return FillSnapshot(now(self.owner.clock), tuple(result))

        try:
            return await self.owner.read_snapshot(
                read, deadline_ns=self.owner.clock.monotonic_ns() + self._timeout_ms * NS_PER_MS
            )
        except sqlite3.Error:
            raise AdminReadError("ADMIN_READ_DATABASE_UNAVAILABLE") from None

    async def journal(self, limit: int) -> JournalSnapshot:
        if type(limit) is not int or not 1 <= limit <= MAX_ROWS:
            raise AdminReadError("ADMIN_READ_LIMIT_REFUSED")

        def read(writer: ReaderConnection, check: Callable[[], None]) -> JournalSnapshot:
            if writer.settings != self.owner.settings:
                raise AdminReadError("ADMIN_READ_OWNER_CHANGED")
            AuditLog(writer, self.owner.clock, abort_check=check).verify_new()
            rows = writer.query(
                "SELECT seq,book,ts_utc_ns,component,action,row_hash "
                "FROM audit_log ORDER BY seq DESC LIMIT ?",
                (limit,),
            )
            result: list[JournalEntry] = []
            for seq, book, at, component, action, digest in rows:
                check()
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
            return JournalSnapshot(now(self.owner.clock), tuple(result))

        try:
            return await self.owner.read_snapshot(
                read, deadline_ns=self.owner.clock.monotonic_ns() + self._timeout_ms * NS_PER_MS
            )
        except sqlite3.Error:
            raise AdminReadError("ADMIN_READ_DATABASE_UNAVAILABLE") from None
