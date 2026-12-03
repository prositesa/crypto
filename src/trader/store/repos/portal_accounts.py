"""P17 account reads through the original Core Writer's admitted read-only snapshot.

No writer, database, reader owner, network fetch or financial total is created here. Every row
is read by the original native codec and verified against the same snapshot's audited effects.
Append-only balances/income/fills retain one stable audit cut across pages. Mutable order-page
continuation refuses a changed head rather than reconstructing a historical state it lacks.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from trader.store.audit_db import AuditIntegrityError, AuditLog, now
from trader.store.migrate import MigrationError
from trader.store.repos.base import RepositoryError, load_row
from trader.store.repos.models import AccountSnapshotRow, FillRow, IncomeRow, OrderRow
from trader_domain.clock import NS_PER_MS
from trader_domain.portal_account import account_source
from trader_domain.portal_account_wire import (
    AccountAuditCut,
    AccountReadCursor,
    AccountReadRequestV2,
)
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import GENESIS_HASH
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.store.connection import ReaderConnection, SqlValue
    from trader.store.writer_thread import WriterThread

AccountNativeRow = AccountSnapshotRow | IncomeRow | FillRow | OrderRow


class PortalAccountReadError(ValueError):
    """Closed unavailability; SQL, account documents and exceptions are never exported."""


class PortalAccountCursorChangedError(PortalAccountReadError):
    """The requested verified cut no longer supports the requested continuation."""


@dataclass(frozen=True, slots=True)
class AccountReadPage:
    as_of_utc_ns: int
    cut: AccountAuditCut
    rows: tuple[AccountNativeRow, ...]
    missing_venues: tuple[VenueId, ...]
    next_cursor: AccountReadCursor | None


@dataclass(frozen=True, slots=True)
class _Table:
    table: str
    model: type[AccountNativeRow]
    primary: tuple[str, ...]


_TABLES: Final = {
    "account.balances": _Table("account_snapshot", AccountSnapshotRow, ("snapshot_id",)),
    "account.income": _Table("income", IncomeRow, ("income_id",)),
    "account.fills": _Table("fill", FillRow, ("venue_id", "venue", "symbol", "trade_id")),
    "account.orders": _Table("order", OrderRow, ("client_id",)),
}


def _strings(values: tuple[SqlValue, ...]) -> tuple[str, ...]:
    result: list[str] = []
    for value in values:
        if not isinstance(value, str):
            raise RepositoryError("PORTAL_ACCOUNT_NATIVE_KEY_REFUSED")
        result.append(value)
    return tuple(result)


class PortalAccountRepository:
    def __init__(self, owner: WriterThread, *, timeout_ms: int) -> None:
        if (
            owner.settings.path.name != "core.db"
            or owner.schema.database_name != "core.db"
            or type(timeout_ms) is not int
            or timeout_ms <= 0
        ):
            raise PortalAccountReadError("PORTAL_ACCOUNT_CORE_OWNER_AND_WAIT_REQUIRED")
        self.owner, self._timeout_ms = owner, timeout_ms

    def _deadline(self, deadline_ns: int) -> int:
        moment = self.owner.clock.monotonic_ns()
        if type(deadline_ns) is not int or deadline_ns < 0 or moment >= deadline_ns:
            raise TimeoutError("PORTAL_ACCOUNT_DEADLINE_EXPIRED")
        return min(self._timeout_ms, max(1, (deadline_ns - moment + NS_PER_MS - 1) // NS_PER_MS))

    @staticmethod
    def _cut(
        reader: ReaderConnection,
        audit: AuditLog,
        request: AccountReadRequestV2,
    ) -> AccountAuditCut:
        head = audit.verify_new()
        current = AccountAuditCut(sequence=head.sequence, row_hash=head.row_hash)
        if request.cursor is None:
            return current
        cut = request.cursor.cut
        if cut.sequence > head.sequence:
            raise PortalAccountCursorChangedError("PORTAL_ACCOUNT_CUT_UNAVAILABLE")
        if cut.sequence == 0:
            original = GENESIS_HASH
        else:
            rows = reader.query("SELECT row_hash FROM audit_log WHERE seq=?", (cut.sequence,))
            if len(rows) != 1 or type(rows[0][0]) is not str:
                raise PortalAccountCursorChangedError("PORTAL_ACCOUNT_CUT_UNAVAILABLE")
            original = rows[0][0]
        if original != cut.row_hash:
            raise PortalAccountCursorChangedError("PORTAL_ACCOUNT_CUT_CHANGED")
        if request.verb == "account.orders" and cut != current:
            raise PortalAccountCursorChangedError("PORTAL_ACCOUNT_MUTABLE_ORDER_CUT_CHANGED")
        return cut

    @staticmethod
    def _keys(
        reader: ReaderConnection,
        request: AccountReadRequestV2,
        table: _Table,
        cut: AccountAuditCut,
    ) -> list[tuple[SqlValue, ...]]:
        conditions = ["r.book=?", "r.audit_seq<=?"]
        params: list[SqlValue] = [RiskBook.LIVE.value, cut.sequence]
        if request.venue_id is not None:
            conditions.append("r.venue_id=?")
            params.append(request.venue_id.value)
        if request.verb in {"account.income", "account.fills"}:
            conditions.append("r.event_time_ms>=? AND r.event_time_ms<?")
            params.extend((request.from_ms, request.to_ms))
        columns = ("audit_seq", *table.primary)
        if request.cursor is not None:
            # Identifiers are exclusively _TABLES source constants; cursor values are bound.
            conditions.append(
                "("
                + ",".join('r."' + name + '"' for name in columns)
                + ") < ("
                + ",".join("?" for _ in columns)
                + ")"
            )
            params.extend((request.cursor.after_audit_seq, *request.cursor.after_key))
        if request.verb == "account.balances":
            conditions.append(
                "NOT EXISTS(SELECT 1 FROM account_snapshot AS n WHERE n.book=r.book "
                "AND n.venue_id=r.venue_id AND n.venue=r.venue AND n.margin_asset=r.margin_asset "
                "AND n.audit_seq<=? AND (n.audit_seq,n.snapshot_id)>(r.audit_seq,r.snapshot_id))"
            )
            params.append(cut.sequence)
        selected = ",".join('r."' + name + '"' for name in (*table.primary, "audit_seq"))
        ordering = ",".join('r."' + name + '" DESC' for name in columns)
        sql = (
            "SELECT "  # noqa: S608 -- Identifiers come only from the closed _TABLES constants.
            + selected
            + ' FROM "'
            + table.table
            + '" AS r WHERE '
            + " AND ".join(conditions)
            + " ORDER BY "
            + ordering
            + " LIMIT ?"
        )
        return reader.query(sql, (*params, request.limit + 1))

    @staticmethod
    def _missing(
        reader: ReaderConnection,
        request: AccountReadRequestV2,
        cut: AccountAuditCut,
    ) -> tuple[VenueId, ...]:
        if request.verb != "account.balances":
            return ()
        wanted = tuple(VenueId) if request.venue_id is None else (request.venue_id,)
        observed = reader.query(
            "SELECT DISTINCT venue_id FROM account_snapshot WHERE book='LIVE' AND audit_seq<=?",
            (cut.sequence,),
        )
        try:
            present = {VenueId(row[0]) for row in observed if isinstance(row[0], str)}
        except ValueError:
            raise RepositoryError("PORTAL_ACCOUNT_NATIVE_VENUE_REFUSED") from None
        return tuple(venue for venue in wanted if venue not in present)

    async def read(self, request: AccountReadRequestV2, *, deadline_ns: int) -> AccountReadPage:
        if request.verb not in _TABLES:
            raise PortalAccountReadError("PORTAL_EQUITY_MINUTE_PRODUCER_UNAVAILABLE")
        table = _TABLES[request.verb]
        timeout_ms = self._deadline(deadline_ns)

        def read(reader: ReaderConnection, owner_check: Callable[[], None]) -> AccountReadPage:
            def check() -> None:
                owner_check()
                self._deadline(deadline_ns)

            check()
            if reader.settings != self.owner.settings:
                raise PortalAccountReadError("PORTAL_ACCOUNT_OWNER_CHANGED")
            audit = AuditLog(reader, self.owner.clock, abort_check=check)
            cut = self._cut(reader, audit, request)
            selected = self._keys(reader, request, table, cut)
            result: list[AccountNativeRow] = []
            continuation: tuple[int, tuple[str, ...]] | None = None
            for key in selected[: request.limit]:
                check()
                sequence = key[-1]
                primary = _strings(key[:-1])
                if type(sequence) is not int or not 0 < sequence <= cut.sequence:
                    raise AuditIntegrityError("PORTAL_ACCOUNT_ROW_CUT_REFUSED")
                row = load_row(reader, table.model, primary, self.owner.clock)
                if (
                    row is None
                    or row.book is not RiskBook.LIVE
                    or (request.venue_id is not None and row.venue_id is not request.venue_id)
                ):
                    raise RepositoryError("PORTAL_ACCOUNT_SCOPE_CHANGED")
                account_source(row.book)
                result.append(row)
                continuation = sequence, primary
            cursor = None
            if len(selected) > request.limit and continuation is not None:
                cursor = AccountReadCursor(
                    cut=cut,
                    query_sha256=request.query_sha256(),
                    after_audit_seq=continuation[0],
                    after_key=continuation[1],
                )
            missing = self._missing(reader, request, cut)
            check()
            return AccountReadPage(now(self.owner.clock), cut, tuple(result), missing, cursor)

        try:
            result = await self.owner.read_snapshot(read, timeout_ms=timeout_ms)
        except (sqlite3.Error, MigrationError):
            raise PortalAccountReadError("PORTAL_ACCOUNT_DATABASE_UNAVAILABLE") from None
        self._deadline(deadline_ns)
        return result
