"""Reported position DATA inside Source's already-owned FULL transaction.

This primitive neither authenticates a private read pass nor infers absence. The
native Source owns those proofs and the final financial/publication marker.
"""

from __future__ import annotations

from decimal import Decimal

from trader.store.audit_db import AuditContext, AuditLog
from trader.store.connection import WriterConnection
from trader.store.migrate import require_full
from trader.store.repos.base import (
    RepositoryConflictError,
    effect_hash,
    insert_pending,
    load_row,
    native,
    record_plain,
    replace_pending,
    sql_values,
)
from trader.store.repos.models import PositionRow
from trader.store.repos.native import model_copy
from trader.store.writer_thread import WriterThread
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import VenuePosition, VenueScope
from trader_domain.venues import VenueId

type _Key = tuple[str, str]


def _key(row: PositionRow) -> _Key:
    return row.venue.value, row.symbol


def _mapped(
    value: VenuePosition, previous: PositionRow | None, ts_utc_ns: int, *, derived_absence: bool
) -> PositionRow:
    row = PositionRow(
        book=value.scope.book,
        venue_id=value.scope.venue_id,
        venue=value.scope.segment,
        symbol=value.key.symbol,
        family=value.family,
        signed_qty=value.signed_quantity,
        qty_unit=value.qty_unit.value,
        entry_price=value.entry_price,
        mark_price=value.mark_price,
        liquidation_price=value.liquidation_price,
        leverage=None if value.leverage is None else Decimal(value.leverage),
        margin_type=value.margin_type.value,
        margin_asset=value.margin_asset,
        unrealized_pnl=value.unrealized_pnl,
        update_time_ms=value.update_time_ms,
        owned_trade_id=None if previous is None else previous.owned_trade_id,
        revision=1 if previous is None else previous.revision,
        ts_utc_ns=ts_utc_ns if previous is None else previous.ts_utc_ns,
    )
    if previous is None or (row == previous and not derived_absence):
        return row
    return PositionRow.model_validate(
        {**vars(row), "revision": previous.revision + 1, "ts_utc_ns": ts_utc_ns}, strict=True
    )


class NativeReportedPositions:
    def __init__(self, owner: WriterThread) -> None:
        if type(owner) is not WriterThread or owner.closed:
            raise RepositoryConflictError("RECON_POSITIONS_NATIVE_OWNER_REQUIRED")
        self._owner = owner
        self._clock = owner.clock
        self._writer = owner._writer  # noqa: SLF001 - retain the original concrete owner
        self._store = owner._store  # noqa: SLF001 - same physical Store, never a replacement
        self._settings = owner.settings
        self._schema = owner.schema

    def pending(
        self,
        writer: WriterConnection,
        book: RiskBook,
        venue_id: VenueId,
        scopes: tuple[VenueScope, ...],
        expected: tuple[PositionRow, ...],
        reported: tuple[VenuePosition, ...],
        ts_utc_ns: int,
    ) -> tuple[PositionRow, ...]:
        """Return the final declared scoped rows; missing reports leave old rows intact.

        Validate every input and the complete actual prior inventory before the
        first audit/SQL effect. Never begin, commit or catch the caller's transaction.
        """
        owner = self._owner
        if (
            type(writer) is not WriterConnection
            or writer is not self._writer
            or not WriterThread.audit_connection_is_owned(owner, writer)
            or owner.clock is not self._clock
            or owner._store is not self._store  # noqa: SLF001 - original Store identity
            or self._store is None
            or self._store.closed
            or owner.settings != self._settings
            or owner.schema != self._schema
            or writer.closed
            or not writer.transaction_active
        ):
            raise RepositoryConflictError("RECON_POSITIONS_NATIVE_TRANSACTION_REQUIRED")
        require_full(writer)
        segments = self._scopes(book, venue_id, scopes)
        if (
            type(expected) is not tuple
            or type(reported) is not tuple
            or type(ts_utc_ns) is not int
            or not 0 <= ts_utc_ns <= (1 << 63) - 1
        ):
            raise RepositoryConflictError("RECON_POSITIONS_INPUT_REFUSED")
        prior: dict[_Key, PositionRow] = {}
        for proposed in expected:
            row = native(proposed)
            if (
                type(row) is not PositionRow
                or row.book is not book
                or row.venue_id is not venue_id
                or row.venue.value not in segments
                or _key(row) in prior
            ):
                raise RepositoryConflictError("RECON_POSITIONS_PRIOR_SCOPE_REFUSED")
            prior[_key(row)] = row
        incoming: dict[_Key, VenuePosition] = {}
        for proposed_report in reported:
            value = model_copy(VenuePosition, proposed_report)
            key = value.scope.segment.value, value.key.symbol
            if value.scope not in scopes or key in incoming:
                raise RepositoryConflictError("RECON_POSITIONS_REPORT_SCOPE_REFUSED")
            incoming[key] = value
        actual, absences = self._current(writer, book, venue_id, segments)
        if actual != prior:
            raise RepositoryConflictError("RECON_POSITIONS_PRIOR_CHANGED")
        # Validate all successors before any mutation, including later rows whose
        # native values cannot be represented by the original PositionRow codec.
        # The Source owns the actual corrected cut. Its UTC DATA cannot be
        # qualified against this Store Clock's different raw host-time epoch.
        final = dict(prior)
        final.update(
            (
                key,
                _mapped(value, prior.get(key), ts_utc_ns, derived_absence=key in absences),
            )
            for key, value in incoming.items()
        )
        for key in incoming:
            sql_values(final[key])
        context = AuditContext("SYSTEM", "reconciliation.native.positions", book)
        for key in sorted(incoming):
            row, before = final[key], prior.get(key)
            if row == before:
                continue
            if before is not None:
                replace_pending(writer, row, before, self._clock, context, "ROW_REPLACE")
            else:
                payload: dict[str, object] = {
                    "table": "position",
                    "key": (book.value, venue_id.value, row.venue.value, row.symbol),
                    "after": record_plain(row),
                    "effect_hash": effect_hash(row),
                }
                head = AuditLog(writer, self._clock).append_pending("ROW_INSERT", payload, context)
                insert_pending(writer, row, head.sequence)
        return tuple(final[key] for key in sorted(final))

    @staticmethod
    def _scopes(
        book: RiskBook, venue_id: VenueId, scopes: tuple[VenueScope, ...]
    ) -> tuple[str, ...]:
        if (
            book is not RiskBook.LIVE
            or type(venue_id) is not VenueId
            or type(scopes) is not tuple
            or not scopes
        ):
            raise RepositoryConflictError("RECON_POSITIONS_SCOPE_REFUSED")
        checked = tuple(model_copy(VenueScope, scope) for scope in scopes)
        segments = tuple(scope.segment.value for scope in checked)
        if any(
            scope.book is not book or scope.venue_id is not venue_id for scope in checked
        ) or len(set(segments)) != len(segments):
            raise RepositoryConflictError("RECON_POSITIONS_SCOPE_REFUSED")
        return segments

    def _current(
        self, writer: WriterConnection, book: RiskBook, venue_id: VenueId, segments: tuple[str, ...]
    ) -> tuple[dict[_Key, PositionRow], set[_Key]]:
        AuditLog(writer, self._clock).verify_new()
        result: dict[_Key, PositionRow] = {}
        absences: set[_Key] = set()
        for segment in segments:
            keys = writer.query(
                "SELECT symbol FROM position WHERE book=? AND venue_id=? "
                "AND venue=? ORDER BY symbol",
                (book.value, venue_id.value, segment),
            )
            for (symbol,) in keys:
                if type(symbol) is not str:
                    raise RepositoryConflictError("RECON_POSITIONS_STORED_KEY_REFUSED")
                row = load_row(
                    writer, PositionRow, (book.value, venue_id.value, segment, symbol), self._clock
                )
                if row is None:
                    raise RepositoryConflictError("RECON_POSITIONS_PRIOR_CHANGED")
                result[_key(row)] = row
                # load_row above verifies the row's original audit effect. A real
                # flat report must supersede derived absence even when DATA is equal.
                origin = writer.query(
                    "SELECT action FROM audit_log WHERE seq=(SELECT audit_seq FROM position "
                    "WHERE book=? AND venue_id=? AND venue=? AND symbol=?)",
                    (book.value, venue_id.value, segment, symbol),
                )
                if origin == [("POSITION_ABSENT",)]:
                    absences.add(_key(row))
                elif origin not in ([("ROW_INSERT",)], [("ROW_REPLACE",)]):
                    raise RepositoryConflictError("RECON_POSITIONS_AUDIT_ORIGIN_REFUSED")
        return result, absences
