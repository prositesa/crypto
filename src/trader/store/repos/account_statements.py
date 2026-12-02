"""Statement source/export over the original audited Core read and FULL writer.

Only append-only observations and audited original order after-images are used.
The native PAPER financial history, interval coverage and reconciliation proof
have no compatible producer here; their absence is retained in every document.
No current-order view, second Store, inferred settlement asset or HUMAN actor.
"""

from __future__ import annotations

import asyncio
from dataclasses import replace
from typing import TYPE_CHECKING, cast

from pydantic import TypeAdapter

from trader.store.audit_db import BATCH, AuditContext, AuditIntegrityError, AuditLog, now
from trader.store.repos.base import effect_hash, load_row, record_plain
from trader.store.repos.models import (
    AccountSnapshotRow,
    FillRow,
    IncomeRow,
    OrderEventRow,
    OrderMachineRow,
    OrderRow,
)
from trader_domain.account_statement import (
    STATEMENT_CONTENT_BYTES,
    STATEMENT_MAX_ROWS,
    StatementDocument,
    StatementExport,
    StatementFormat,
    StatementGap,
    StatementLimitError,
    StatementQuery,
    StatementRow,
    export_statement,
)
from trader_domain.canonical_json import canonical_bytes, canonical_sha256, loads_strict
from trader_domain.clock import NS_PER_MS, NS_PER_S
from trader_domain.portal_account_wire import AccountAuditCut
from trader_domain.risk_intent import RiskBook
from trader_domain.user_events import OrderEvent

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.store.connection import ReaderConnection, SqlValue, WriterConnection
    from trader.store.writer_thread import WriterThread


class StatementSourceError(ValueError):
    """A source/cut cannot be faithfully projected; no raw source text escapes."""


def _strings(values: tuple[SqlValue, ...]) -> tuple[str, ...]:
    if any(type(value) is not str for value in values):
        raise StatementSourceError("STATEMENT_NATIVE_KEY_REFUSED")
    return cast("tuple[str, ...]", values)


class _Rows:
    def __init__(self, check: Callable[[], None]) -> None:
        self.rows: list[StatementRow] = []
        self.bytes = 0
        self.check = check
        self.missing = {
            StatementGap.HISTORY_COVERAGE_UNAVAILABLE,
            StatementGap.RECONCILIATION_COVERAGE_UNAVAILABLE,
        }

    def append(self, row: StatementRow) -> None:
        self.check()
        self.bytes += len(canonical_bytes(row.model_dump(mode="json")))
        if len(self.rows) >= STATEMENT_MAX_ROWS or self.bytes > STATEMENT_CONTENT_BYTES:
            raise StatementLimitError("STATEMENT_SOURCE_LIMIT")
        self.rows.append(row)


def _project(
    row: AccountSnapshotRow | IncomeRow | FillRow | OrderRow,
    sequence: int,
    key: tuple[str, ...],
    section: str,
) -> StatementRow:
    table = "account_snapshot" if isinstance(row, AccountSnapshotRow) else section
    event_ms = getattr(row, "event_time_ms", None)
    if isinstance(row, AccountSnapshotRow):
        event_ms = row.exchange_time_ms
    elif isinstance(row, OrderRow):
        event_ms = row.last_exchange_T
    return StatementRow.model_validate(
        {
            "section": section,
            "source_table": table,
            "source_key": key,
            "audit_seq": sequence,
            "book": row.book,
            "venue_id": row.venue_id,
            "venue": row.venue,
            "observed_utc_ns": row.ts_utc_ns,
            "event_time_ms": event_ms,
            "values": tuple(record_plain(row).items()),
        },
        strict=True,
    )


class AccountStatementRepository:
    def __init__(self, owner: WriterThread, *, timeout_ms: int) -> None:
        if (
            owner.settings.path.name != "core.db"
            or owner.schema.database_name != "core.db"
            or type(timeout_ms) is not int
            or timeout_ms <= 0
        ):
            raise StatementSourceError("STATEMENT_ORIGINAL_CORE_OWNER_REQUIRED")
        self.owner, self.timeout_ms = owner, timeout_ms

    def _remaining(self, deadline_ns: int) -> int:
        moment = self.owner.clock.monotonic_ns()
        if type(deadline_ns) is not int or deadline_ns <= moment:
            raise TimeoutError("STATEMENT_DEADLINE_EXPIRED")
        return deadline_ns - moment

    async def _retained_audit(
        self,
        operation: Callable[[WriterConnection], AccountAuditCut],
        deadline_ns: int,
    ) -> AccountAuditCut:
        """Collect this one original FULL write even after caller interruption.

        The operation itself checks the immutable deadline before starting and
        before its transaction. A commit already in progress remains owned by
        the original Writer. Its receipt or failure is collected before leaving;
        repeated cancellation cannot orphan that task or cancel its native job.
        """
        self._remaining(deadline_ns)
        task = asyncio.create_task(self.owner.run(operation))
        try:
            async with asyncio.timeout(self._remaining(deadline_ns) / NS_PER_S):
                return await asyncio.shield(task)
        except BaseException as primary:
            while not task.done():
                try:
                    await asyncio.shield(task)
                except asyncio.CancelledError:
                    continue  # Another cancellation waits on the same in-flight job.
                except BaseException as secondary:
                    if secondary is not primary:
                        raise primary from secondary
                    raise
            try:
                task.result()
            except BaseException as secondary:
                if secondary is not primary:
                    raise primary from secondary
            raise

    @staticmethod
    def _scope(query: StatementQuery) -> tuple[str, tuple[SqlValue, ...]]:
        condition = "book=?"
        params: tuple[SqlValue, ...] = (query.book.value,)
        if query.venue_id is not None:
            condition += " AND venue_id=?"
            params += (query.venue_id.value,)
        return condition, params

    @staticmethod
    def _bounded(keys: list[tuple[SqlValue, ...]]) -> list[tuple[SqlValue, ...]]:
        if len(keys) > STATEMENT_MAX_ROWS:
            raise StatementLimitError("STATEMENT_SOURCE_LIMIT")
        return keys

    def _events(
        self, reader: ReaderConnection, query: StatementQuery, cut: int, rows: _Rows
    ) -> tuple[tuple[str, OrderEvent], ...]:
        scope, params = self._scope(query)
        keys = self._bounded(
            reader.query(
                "SELECT event_id FROM order_event AS e WHERE "  # noqa: S608 -- Closed source columns; values remain bound.
                + scope
                + " AND e.audit_seq<=? AND EXISTS(SELECT 1 FROM fill AS f WHERE f.book=e.book"
                + " AND f.venue_id=e.venue_id AND f.venue=e.venue AND f.symbol=e.symbol"
                + " AND (f.client_id IS NULL OR f.client_id=e.client_id) AND f.audit_seq<=?"
                + " AND f.event_time_ms>=? AND f.event_time_ms<?) ORDER BY e.audit_seq LIMIT ?",
                (*params, cut, cut, query.from_ms, query.to_ms, STATEMENT_MAX_ROWS + 1),
            )
        )
        result: list[tuple[str, OrderEvent]] = []
        adapter = TypeAdapter(OrderEvent)
        for key in keys:
            rows.check()
            original = load_row(reader, OrderEventRow, _strings(key), self.owner.clock)
            if original is None:
                raise StatementSourceError("STATEMENT_ORDER_EVENT_MISSING")
            payload = loads_strict(original.evidence_json.encode("ascii"))
            if canonical_sha256(payload) != original.evidence_hash or not isinstance(payload, dict):
                raise AuditIntegrityError("STATEMENT_ORDER_EVIDENCE_CHANGED")
            evidence = payload.get("evidence")
            native = evidence.get("event") if isinstance(evidence, dict) else None
            if not isinstance(native, dict) or native.get("kind") != "ORDER_TRADE_UPDATE":
                continue
            event = adapter.validate_json(canonical_bytes(native), strict=True)
            if (
                event.stamp.scope.book is not original.book
                or event.stamp.scope.venue_id is not original.venue_id
                or event.key.segment is not original.venue
                or event.key.symbol != original.symbol
                or (event.client_id is not None and event.client_id != original.client_id)
            ):
                raise AuditIntegrityError("STATEMENT_ORDER_EVIDENCE_IDENTITY_CHANGED")
            result.append((original.event_id, event))
        return tuple(result)

    @staticmethod
    def _enrich(
        row: StatementRow, fill: FillRow, events: tuple[tuple[str, OrderEvent], ...], rows: _Rows
    ) -> StatementRow:
        matches = tuple(
            (identity, event)
            for identity, event in events
            if event.stamp.scope.book is fill.book
            and event.key.segment is fill.venue
            and event.key.symbol == fill.symbol
            and event.order_id == fill.order_id
            and event.trade_id == fill.trade_id
            and event.side.value == fill.side
            and (fill.client_id is None or event.client_id == fill.client_id)
            and event.last_quantity == fill.qty
            and event.last_price == fill.price
            and (
                event.order_trade_time_ms is None or event.order_trade_time_ms == fill.event_time_ms
            )
        )
        makers = {event.maker for _, event in matches if event.maker is not None}
        assets = {
            event.margin_asset
            for _, event in matches
            if event.margin_asset is not None and event.realized_pnl == fill.realized_pnl
        }
        maker = next(iter(makers)) if len(makers) == 1 else None
        asset = next(iter(assets)) if len(assets) == 1 and fill.realized_pnl is not None else None
        if maker is None:
            rows.missing.add(StatementGap.MISSING_MAKER)
        if fill.realized_pnl is not None and asset is None:
            rows.missing.add(StatementGap.MISSING_REALIZED_PNL_ASSET)
        return row.model_copy(
            update={
                "maker": maker,
                "realized_pnl_asset": asset,
                "fill_evidence_ids": tuple(identity for identity, _ in matches),
            }
        )

    def _observations(
        self, reader: ReaderConnection, query: StatementQuery, cut: int, rows: _Rows
    ) -> None:
        scope, params = self._scope(query)
        events = self._events(reader, query, cut, rows)
        for table, model, primary in (
            ("income", IncomeRow, ("income_id",)),
            ("fill", FillRow, ("venue_id", "venue", "symbol", "trade_id")),
        ):
            selected = ",".join(primary)
            keys = self._bounded(
                reader.query(
                    "SELECT "  # noqa: S608 -- Only the two closed table/column tuples above.
                    + selected
                    + ",audit_seq FROM "
                    + table
                    + " WHERE "
                    + scope
                    + " AND audit_seq<=? AND event_time_ms>=? AND event_time_ms<?"
                    + " ORDER BY audit_seq LIMIT ?",
                    (*params, cut, query.from_ms, query.to_ms, STATEMENT_MAX_ROWS + 1),
                )
            )
            for key in keys:
                rows.check()
                identity = _strings(key[:-1])
                original = load_row(reader, model, identity, self.owner.clock)
                if not isinstance(original, IncomeRow | FillRow) or type(key[-1]) is not int:
                    raise StatementSourceError("STATEMENT_OBSERVATION_MISSING")
                projected = _project(original, key[-1], identity, table)
                if isinstance(original, FillRow):
                    projected = self._enrich(projected, original, events, rows)
                rows.append(projected)

    def _balances(
        self, reader: ReaderConnection, query: StatementQuery, cut: int, rows: _Rows
    ) -> None:
        scope, params = self._scope(query)
        for section, boundary, gap in (
            ("start_observation", query.from_ms, StatementGap.START_BALANCE_NOT_EXACT),
            ("end_observation", query.to_ms, StatementGap.END_BALANCE_NOT_EXACT),
        ):
            keys = self._bounded(
                reader.query(
                    "SELECT snapshot_id,audit_seq FROM account_snapshot AS r WHERE "  # noqa: S608 -- Closed source scope.
                    + scope
                    + " AND audit_seq<=? AND ts_utc_ns<=?"
                    + " AND NOT EXISTS(SELECT 1 FROM account_snapshot AS n"
                    + " WHERE n.book=r.book AND n.venue_id=r.venue_id AND n.venue=r.venue"
                    + " AND n.margin_asset=r.margin_asset AND n.audit_seq<=? AND n.ts_utc_ns<=?"
                    + " AND (n.ts_utc_ns,n.audit_seq,n.snapshot_id)"
                    + ">(r.ts_utc_ns,r.audit_seq,r.snapshot_id))"
                    + " ORDER BY audit_seq LIMIT ?",
                    (
                        *params,
                        cut,
                        boundary * NS_PER_MS,
                        cut,
                        boundary * NS_PER_MS,
                        STATEMENT_MAX_ROWS + 1,
                    ),
                )
            )
            if not keys:
                rows.missing.add(gap)
            for key in keys:
                rows.check()
                original = load_row(
                    reader, AccountSnapshotRow, _strings(key[:-1]), self.owner.clock
                )
                if original is None or type(key[-1]) is not int:
                    raise StatementSourceError("STATEMENT_BALANCE_MISSING")
                if (
                    original.ts_utc_ns != boundary * NS_PER_MS
                    or original.exchange_time_ms != boundary
                ):
                    rows.missing.add(gap)
                rows.append(_project(original, key[-1], (original.snapshot_id,), section))

    def _orders(
        self, reader: ReaderConnection, query: StatementQuery, cut: int, rows: _Rows
    ) -> None:
        # Page immutable audited after-images, including late received native
        # events. Each query advances; original read deadlines bound the work.
        after = 0
        while after < cut:
            rows.check()
            selected = reader.query(
                "SELECT seq,payload_json FROM audit_log WHERE book=? AND seq>? AND seq<=?"
                ' AND (payload_json LIKE \'%"table":"order"%\''
                ' OR payload_json LIKE \'%"table":"order_machine"%\') ORDER BY seq LIMIT ?',
                (query.book.value, after, cut, BATCH),
            )
            if not selected:
                return
            for sequence, encoded in selected:
                rows.check()
                if type(sequence) is not int or sequence <= after or type(encoded) is not str:
                    raise StatementSourceError("STATEMENT_AUDIT_ORDER_REFUSED")
                after = sequence
                payload = loads_strict(encoded.encode("ascii"))
                if not isinstance(payload, dict):
                    raise StatementSourceError("STATEMENT_AUDIT_ORDER_REFUSED")
                if payload.get("table") == "order_machine":
                    machine = OrderMachineRow.model_validate_json(
                        canonical_bytes(payload.get("after")), strict=True
                    )
                    if payload.get("effect_hash") != effect_hash(machine):
                        raise AuditIntegrityError("STATEMENT_ORDER_MACHINE_AFTER_CHANGED")
                    if (
                        query.from_ms * NS_PER_MS <= machine.ts_utc_ns < query.to_ms * NS_PER_MS
                        and (query.venue_id is None or machine.venue_id is query.venue_id)
                    ):
                        rows.missing.add(StatementGap.ORDER_MACHINE_HISTORY_NOT_PROJECTED)
                self._order_after(payload, sequence, query, rows)

    @staticmethod
    def _order_after(
        payload: dict[str, object], sequence: int, query: StatementQuery, rows: _Rows
    ) -> None:
        for candidate in (payload, payload.get("order")):
            if not isinstance(candidate, dict) or candidate.get("table") != "order":
                continue
            original = OrderRow.model_validate_json(
                canonical_bytes(candidate.get("after")), strict=True
            )
            if candidate.get("effect_hash") != effect_hash(original):
                raise AuditIntegrityError("STATEMENT_ORDER_AFTER_CHANGED")
            if original.book is not query.book:
                raise AuditIntegrityError("STATEMENT_ORDER_BOOK_CHANGED")
            event_ns = (
                original.ts_utc_ns
                if original.last_exchange_T is None
                else original.last_exchange_T * NS_PER_MS
            )
            if query.from_ms * NS_PER_MS <= event_ns < query.to_ms * NS_PER_MS and (
                query.venue_id is None or original.venue_id is query.venue_id
            ):
                if original.last_exchange_T is None:
                    rows.missing.add(StatementGap.ORDER_EVENT_TIME_UNAVAILABLE)
                rows.append(_project(original, sequence, (original.client_id,), "order"))

    async def export(
        self, query: StatementQuery, export_format: StatementFormat, *, deadline_ns: int
    ) -> StatementExport:
        remaining = self._remaining(deadline_ns)
        timeout = min(self.timeout_ms, max(1, (remaining + NS_PER_MS - 1) // NS_PER_MS))

        def read(reader: ReaderConnection, owner_check: Callable[[], None]) -> StatementExport:
            def check() -> None:
                owner_check()
                self._remaining(deadline_ns)

            check()
            audit = AuditLog(reader, self.owner.clock, abort_check=check)
            head = audit.verify_new()
            rows = _Rows(check)
            if query.book is RiskBook.PAPER:
                rows.missing.add(StatementGap.PAPER_NATIVE_HISTORY_UNAVAILABLE)
            self._observations(reader, query, head.sequence, rows)
            self._balances(reader, query, head.sequence, rows)
            self._orders(reader, query, head.sequence, rows)
            document = StatementDocument(
                query=query,
                created_utc_ns=now(self.owner.clock),
                source_cut=AccountAuditCut(sequence=head.sequence, row_hash=head.row_hash),
                rows=tuple(rows.rows),
                missing=tuple(sorted(rows.missing)),
            )
            return export_statement(document, export_format, check=check)

        exported = await self.owner.read_snapshot(read, timeout_ms=timeout)
        self._remaining(deadline_ns)

        def audit_export(writer: WriterConnection) -> AccountAuditCut:
            def check_deadline() -> None:
                self._remaining(deadline_ns)

            check_deadline()
            audit = AuditLog(writer, self.owner.clock, abort_check=check_deadline)
            cut = exported.document.source_cut
            with writer.read_budget(check_deadline):
                audit.verify_new()
                if cut.sequence:
                    original = writer.query(
                        "SELECT row_hash FROM audit_log WHERE seq=?", (cut.sequence,)
                    )
                    if original != [(cut.row_hash,)]:
                        raise AuditIntegrityError("STATEMENT_SOURCE_CUT_CHANGED")
            with writer.transaction():
                self._remaining(deadline_ns)
                committed = audit.append_pending(
                    "ACCOUNT_STATEMENT_EXPORTED",
                    {
                        "format": exported.document.format,
                        "query": exported.document.query.model_dump(mode="json"),
                        "source_cut": cut.model_dump(mode="json"),
                        "content_sha256": exported.content_sha256,
                        "export_format": export_format.value,
                        "body_sha256": exported.body_sha256,
                        "row_count": len(exported.document.rows),
                        "missing": tuple(item.value for item in exported.document.missing),
                    },
                    AuditContext("SYSTEM", "account.statement.export", query.book),
                )
            return AccountAuditCut(sequence=committed.sequence, row_hash=committed.row_hash)

        receipt = await self._retained_audit(audit_export, deadline_ns)
        self._remaining(deadline_ns)
        return replace(exported, audit_receipt=receipt)
