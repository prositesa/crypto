"""E17 safe Store reads and optional actual authority; timestamps mean read time only."""

from __future__ import annotations

import asyncio
import re
from typing import TYPE_CHECKING, Protocol

from trader.admin.api.api import ReadResult
from trader.store.audit_db import AuditIntegrityError, now
from trader.store.errors import StoreError
from trader.store.migrate import MigrationError
from trader.store.repos.admin import AdminReadError, AdminReadRepository
from trader.store.repos.base import RepositoryError
from trader.store.writer_thread import WriterClosedError
from trader.sys.control.authority import AuthorityState
from trader_domain.admin_wire import (
    MAX_ROWS,
    MAX_TEXT,
    AdminRequest,
    FillsListRequest,
    JournalTailRequest,
    LiveStatusRequest,
    OrdersListRequest,
    ReadReply,
    RiskStatusRequest,
    Row,
    Scalar,
    decode_request,
    encode_reply,
    encode_request,
)
from trader_domain.contract_family import decimal_text
from trader_domain.exchange_models import OrderKind, Side
from trader_domain.exec_ids import Ownership
from trader_domain.exec_machine import OrderState
from trader_domain.risk_book import RiskScope
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_scope import ScopeKind
from trader_domain.risk_state import DayLedger, RiskState, StateStatus, Trip
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from trader.store.repos.admin import JournalEntry
    from trader.store.repos.models import FillRow, OrderRow
    from trader.store.writer_thread import WriterThread

_TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:/-]*", re.ASCII)
_SHA = re.compile(r"[0-9a-f]{64}", re.ASCII)


def _text(value: str | None) -> str | None:
    if value is not None and (
        type(value) is not str or len(value) > MAX_TEXT or _TOKEN.fullmatch(value) is None
    ):
        raise AdminReadError("ADMIN_PROJECTION_TEXT_REFUSED")
    return value


def _row(**values: Scalar) -> Row:
    return tuple(values.items())


def _order(value: OrderRow) -> Row:
    # er/raw exchange text and internal authorization references are never projected.
    state = "TRIGGERED" if value.state == "TRIGGERED" else OrderState(value.state).value
    return _row(
        client_id=_text(value.client_id),
        book=value.book.value,
        venue_id=value.venue_id.value,
        venue=value.venue.value,
        symbol=_text(value.symbol),
        order_id=_text(value.order_id),
        kind=OrderKind(value.kind).value,
        side=None if value.side is None else Side(value.side).value,
        state=state,
        qty=None if value.qty is None else decimal_text(value.qty),
        price=None if value.price is None else decimal_text(value.price),
        cum_qty=decimal_text(value.cum_qty),
        reduce_only=value.reduce_only,
        revision=value.revision,
        ts_utc_ns=value.ts_utc_ns,
    )


def _fill(value: FillRow) -> Row:
    return _row(
        trade_id=_text(value.trade_id),
        order_id=_text(value.order_id),
        client_id=_text(value.client_id),
        book=value.book.value,
        venue_id=value.venue_id.value,
        venue=value.venue.value,
        symbol=_text(value.symbol),
        side=Side(value.side).value,
        qty=decimal_text(value.qty),
        price=decimal_text(value.price),
        commission=None if value.commission is None else decimal_text(value.commission),
        commission_asset=_text(value.commission_asset),
        realized_pnl=None if value.realized_pnl is None else decimal_text(value.realized_pnl),
        ownership=Ownership(value.ownership).value,
        event_time_ms=value.event_time_ms,
        ts_utc_ns=value.ts_utc_ns,
    )


def _journal(value: JournalEntry) -> Row:
    if _SHA.fullmatch(value.row_hash) is None:
        raise AdminReadError("ADMIN_JOURNAL_HASH_REFUSED")
    return _row(
        sequence=value.sequence,
        book=None if value.book is None else value.book.value,
        ts_utc_ns=value.ts_utc_ns,
        component=_text(value.component),
        action=_text(value.action),
        row_hash=value.row_hash,
    )


class RiskReadPort(Protocol):
    def states(self) -> tuple[RiskState, ...] | None:
        """Detached actual current native states; None when their owner cannot supply them."""
        ...


def _native_bool(value: object) -> bool:
    return type(value) is bool


def _risk_facts_are_native(state: RiskState) -> bool:
    """Read exposed facts only; rebuilding a state would also rebuild working limits."""
    if type(state) is not RiskState:
        return False
    try:
        scope, day = state.scope, state.day
        return (
            type(state.book) is RiskBook
            and type(scope) is RiskScope
            and type(scope.kind) is ScopeKind
            and (scope.venue is None or type(scope.venue) is VenueId)
            and ((scope.kind is ScopeKind.VENUE) == (scope.venue is not None))
            and _native_bool(state.durable)
            and type(state.status) is StateStatus
            and type(day) is DayLedger
            and _native_bool(day.latched)
            and type(state.trips) is tuple
            and all(type(trip) is Trip for trip in state.trips)
            and type(state.last_observed_ns) is int
            and state.last_observed_ns >= 0
        )
    except AttributeError:
        return False


def _risk(source: RiskReadPort) -> tuple[Row, ...] | None:
    states = source.states()
    if states is None:
        return None
    if type(states) is not tuple or not 0 < len(states) <= MAX_ROWS:
        raise AdminReadError("ADMIN_RISK_STATES_REFUSED")
    rows: list[Row] = []
    seen: set[tuple[str, str, str | None]] = set()
    for state in states:
        if not _risk_facts_are_native(state):
            raise AdminReadError("ADMIN_RISK_STATE_REFUSED")
        checked = state
        scope = checked.scope
        venue = None if scope.venue is None else scope.venue.value
        key = (checked.book.value, scope.kind.value, venue)
        if key in seen:
            raise AdminReadError("ADMIN_RISK_SCOPE_DUPLICATE")
        seen.add(key)
        rows.append(
            _row(
                book=checked.book.value,
                scope=scope.kind.value,
                venue_id=venue,
                durable=checked.durable,
                status=checked.status.value,
                day_latched=checked.day.latched,
                trip_count=len(checked.trips),
                last_observed_ns=checked.last_observed_ns,
            )
        )
    return tuple(rows)


class StoreAdminReads:
    def __init__(
        self,
        owner: WriterThread,
        *,
        timeout_ms: int,
        authority: AuthorityState | None = None,
        risk: RiskReadPort | None = None,
    ) -> None:
        if type(timeout_ms) is not int or timeout_ms <= 0:
            raise AdminReadError("ADMIN_READ_WAIT_REQUIRED")
        if authority is not None and type(authority) is not AuthorityState:
            raise AdminReadError("ADMIN_AUTHORITY_OWNER_REQUIRED")
        self._repository = AdminReadRepository(owner)
        self._timeout_ms = timeout_ms
        self._clock = owner.clock
        self._authority = authority
        self._risk = risk

    async def read(self, request: AdminRequest) -> ReadResult | None:
        try:
            checked = decode_request(encode_request(request))
            if not isinstance(
                checked,
                (
                    OrdersListRequest,
                    FillsListRequest,
                    JournalTailRequest,
                    LiveStatusRequest,
                    RiskStatusRequest,
                ),
            ):
                return None
            if (
                isinstance(checked, (OrdersListRequest, FillsListRequest))
                and checked.book is not RiskBook.LIVE
            ):
                return None
            async with asyncio.timeout(self._timeout_ms / 1000):
                if isinstance(checked, OrdersListRequest):
                    orders = await self._repository.orders(checked.book, checked.limit)
                    result = ReadResult(
                        orders.as_of_utc_ns, tuple(_order(row) for row in orders.rows)
                    )
                elif isinstance(checked, FillsListRequest):
                    fills = await self._repository.fills(checked.book, checked.limit)
                    result = ReadResult(fills.as_of_utc_ns, tuple(_fill(row) for row in fills.rows))
                elif isinstance(checked, JournalTailRequest):
                    journal = await self._repository.journal(checked.limit)
                    result = ReadResult(
                        journal.as_of_utc_ns, tuple(_journal(row) for row in journal.rows)
                    )
                elif isinstance(checked, LiveStatusRequest):
                    authority = self._authority
                    if authority is None:
                        return None
                    result = ReadResult(
                        now(self._clock),
                        (
                            _row(
                                live_authorized=authority.live_authorized,
                                stop_live=authority.stop_live_active,
                                emergency=authority.emergency_active,
                            ),
                        ),
                    )
                else:
                    risk_rows = None if self._risk is None else _risk(self._risk)
                    if risk_rows is None:
                        return None
                    result = ReadResult(now(self._clock), risk_rows)
                encode_reply(
                    ReadReply(
                        v=1,
                        request_id=checked.request_id,
                        verb=checked.verb,
                        as_of_utc_ns=result.as_of_utc_ns,
                        rows=result.rows,
                    )
                )
        except (
            AdminReadError,
            RepositoryError,
            AuditIntegrityError,
            StoreError,
            MigrationError,
            WriterClosedError,
            TimeoutError,
            ValueError,
            TypeError,
        ):
            return None
        else:
            return result
