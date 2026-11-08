"""E17 LIVE orders/fills, audit metadata and the financial head on an owned core.db snapshot."""

from __future__ import annotations

import hashlib
import sqlite3
from dataclasses import dataclass
from typing import TYPE_CHECKING

from trader.store.audit_db import AuditIntegrityError, AuditLog, now
from trader.store.migrate import MigrationError
from trader.store.repos.base import RepositoryError, load_row
from trader.store.repos.models import FillRow, OrderRow
from trader.store.repos.risk_publication import PublicationRow
from trader.store.repos.risk_publication import _payload as publication_payload
from trader.store.writer_thread import WriterThread
from trader_domain.admin_wire import MAX_ROWS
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
        self._clock = owner.clock
        self._timeout_ms = timeout_ms

    async def orders(self, book: RiskBook, limit: int) -> ReadSnapshot:
        if type(book) is not RiskBook or book is not RiskBook.LIVE:
            raise AdminReadError("ADMIN_READ_BOOK_REFUSED")
        if type(limit) is not int or not 1 <= limit <= MAX_ROWS:
            raise AdminReadError("ADMIN_READ_LIMIT_REFUSED")

        def read(writer: ReaderConnection, check: Callable[[], None]) -> ReadSnapshot:
            if writer.settings != self.owner.settings:
                raise AdminReadError("ADMIN_READ_OWNER_CHANGED")
            AuditLog(writer, self._clock, abort_check=check).verify_new()
            keys = writer.query(
                'SELECT client_id FROM "order" WHERE book=? '
                "ORDER BY ts_utc_ns DESC,client_id DESC LIMIT ?",
                (book.value, limit),
            )
            result: list[OrderRow] = []
            for key in keys:
                check()
                row = load_row(writer, OrderRow, key, self._clock)
                if row is None or row.book is not book:
                    raise RepositoryError("ADMIN_ORDER_CHANGED")
                result.append(row)
            return ReadSnapshot(now(self._clock), tuple(result))

        try:
            return await self.owner.read_snapshot(read, timeout_ms=self._timeout_ms)
        except (sqlite3.Error, MigrationError):
            raise AdminReadError("ADMIN_READ_DATABASE_UNAVAILABLE") from None

    async def fills(self, book: RiskBook, limit: int) -> FillSnapshot:
        if type(book) is not RiskBook or book is not RiskBook.LIVE:
            raise AdminReadError("ADMIN_READ_BOOK_REFUSED")
        if type(limit) is not int or not 1 <= limit <= MAX_ROWS:
            raise AdminReadError("ADMIN_READ_LIMIT_REFUSED")

        def read(writer: ReaderConnection, check: Callable[[], None]) -> FillSnapshot:
            if writer.settings != self.owner.settings:
                raise AdminReadError("ADMIN_READ_OWNER_CHANGED")
            AuditLog(writer, self._clock, abort_check=check).verify_new()
            keys = writer.query(
                "SELECT venue_id,venue,symbol,trade_id FROM fill WHERE book=? "
                "ORDER BY event_time_ms DESC,venue_id DESC,venue DESC,symbol DESC,trade_id DESC "
                "LIMIT ?",
                (book.value, limit),
            )
            result: list[FillRow] = []
            for key in keys:
                check()
                row = load_row(writer, FillRow, key, self._clock)
                if row is None or row.book is not book:
                    raise RepositoryError("ADMIN_FILL_CHANGED")
                result.append(row)
            return FillSnapshot(now(self._clock), tuple(result))

        try:
            return await self.owner.read_snapshot(read, timeout_ms=self._timeout_ms)
        except (sqlite3.Error, MigrationError):
            raise AdminReadError("ADMIN_READ_DATABASE_UNAVAILABLE") from None

    async def journal(self, limit: int) -> JournalSnapshot:
        if type(limit) is not int or not 1 <= limit <= MAX_ROWS:
            raise AdminReadError("ADMIN_READ_LIMIT_REFUSED")

        def read(writer: ReaderConnection, check: Callable[[], None]) -> JournalSnapshot:
            if writer.settings != self.owner.settings:
                raise AdminReadError("ADMIN_READ_OWNER_CHANGED")
            AuditLog(writer, self._clock, abort_check=check).verify_new()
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
            return JournalSnapshot(now(self._clock), tuple(result))

        try:
            return await self.owner.read_snapshot(read, timeout_ms=self._timeout_ms)
        except (sqlite3.Error, MigrationError):
            raise AdminReadError("ADMIN_READ_DATABASE_UNAVAILABLE") from None

    async def financial_head[T](
        self, capture: Callable[[Callable[[], None]], T]
    ) -> tuple[T, str | None]:
        """ONE snapshot: the caller's bounded in-memory capture, the verified audit chain, then
        the newest risk_publication row, which must be exactly the row its verified audit
        record names (RiskPublicationRepository's own audit payload shape) and whose stored
        body must hash to its stored digest.

        Returns the capture and that digest (None when no row exists). The capture runs on the
        reader thread with the snapshot's deadline check. Native SQLite errors stay inside
        Store. Any stored fault of the head row (a column type or encoding no writer produces,
        bytes that do not hash to the digest, a row its audit record does not name, even a
        self-consistent body+digest rewrite) raises AuditIntegrityError: the audit chain was
        verified in this same snapshot, so a mismatch is tampering, never a benign race.
        """

        def read(reader: ReaderConnection, check: Callable[[], None]) -> tuple[T, str | None]:
            if reader.settings != self.owner.settings:
                raise AdminReadError("ADMIN_READ_OWNER_CHANGED")
            captured = capture(check)
            audit = AuditLog(reader, self._clock, abort_check=check)
            audit.verify_new()
            rows = reader.query(
                "SELECT seq,snapshot_json,snapshot_sha256,previous_snapshot_sha256,risk_head,"
                "audit_seq,ts_utc_ns FROM risk_publication ORDER BY seq DESC LIMIT 1"
            )
            check()
            if not rows:
                return captured, None
            row = _publication_row(rows[0])
            if audit.payload(row.audit_sequence) != publication_payload(row):
                raise AuditIntegrityError("ADMIN_RISK_PUBLICATION_AUDIT_CHANGED")
            check()
            return captured, row.sha256

        try:
            return await self.owner.read_snapshot(read, timeout_ms=self._timeout_ms)
        except (sqlite3.Error, MigrationError):
            raise AdminReadError("ADMIN_READ_DATABASE_UNAVAILABLE") from None


def _publication_row(values: tuple[object, ...]) -> PublicationRow:
    """The stored head row as RiskPublicationRepository wrote it, or AuditIntegrityError."""
    seq, body, digest, previous, risk_head, audit_seq, timestamp = values
    if (
        type(seq) is not int
        or seq <= 0
        or type(body) is not str
        or type(digest) is not str
        or (previous is not None and type(previous) is not str)
        or type(risk_head) is not str
        or type(audit_seq) is not int
        or audit_seq <= 0
        or type(timestamp) is not int
        or timestamp < 0
    ):
        raise AuditIntegrityError("ADMIN_RISK_PUBLICATION_ROW_CHANGED")
    try:
        data = body.encode("ascii")
    except UnicodeEncodeError:
        raise AuditIntegrityError("ADMIN_RISK_PUBLICATION_BYTES_CHANGED") from None
    if hashlib.sha256(data).hexdigest() != digest:
        raise AuditIntegrityError("ADMIN_RISK_PUBLICATION_BYTES_CHANGED")
    return PublicationRow(seq, data, digest, previous, risk_head, audit_seq, timestamp)
