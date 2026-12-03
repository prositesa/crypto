"""Account V2 reads for original kernel-identified Core peers; no write/financial authority."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pydantic import ValidationError

from trader.store.audit_db import AuditIntegrityError
from trader.store.errors import StoreError
from trader.store.repos.base import RepositoryError
from trader.store.repos.models import AccountSnapshotRow, FillRow, IncomeRow
from trader.store.repos.portal_accounts import (
    PortalAccountCursorChangedError,
    PortalAccountReadError,
)
from trader.store.writer_thread import WriterClosedError
from trader_domain.admin_wire import PORTAL_VERB_SPECS, PortalRefusalCode, PortalVerb
from trader_domain.contract_family import decimal_text
from trader_domain.health_wire import WireError
from trader_domain.portal_account_wire import (
    AccountBalanceV2,
    AccountFillV2,
    AccountIncomeV2,
    AccountObservationV2,
    AccountOrderV2,
    AccountReadRefusedV2,
    AccountReadReplyV2,
    AccountReadRequestV2,
    AccountReadResponseV2,
    encode_account_reply,
    validate_account_response,
)

if TYPE_CHECKING:
    from collections.abc import Callable
    from decimal import Decimal

    from trader.store.repos.portal_accounts import AccountNativeRow, PortalAccountRepository


def _amount(value: Decimal | None) -> str | None:
    return None if value is None else decimal_text(value)


def _projection(row: AccountNativeRow) -> AccountObservationV2:
    common = {
        "book": row.book.value,
        "venue_id": row.venue_id,
        "venue": row.venue,
        "observed_utc_ns": row.ts_utc_ns,
    }
    if isinstance(row, AccountSnapshotRow):
        return AccountBalanceV2.model_validate(
            {
                **common,
                "row_kind": "balance",
                "snapshot_id": row.snapshot_id,
                "margin_asset": row.margin_asset,
                "wallet_balance": decimal_text(row.wallet_balance),
                "available_balance": _amount(row.available_balance),
                "unrealized_pnl": _amount(row.unrealized_pnl),
                "exchange_time_ms": row.exchange_time_ms,
                "maker_fee": _amount(row.maker_fee),
                "taker_fee": _amount(row.taker_fee),
                "fee_tier": row.fee_tier,
            }
        )
    if isinstance(row, IncomeRow):
        return AccountIncomeV2.model_validate(
            {
                **common,
                "row_kind": "income",
                "income_id": row.income_id,
                "symbol": row.symbol,
                "transaction_id": row.transaction_id,
                "income_type": row.income_type,
                "asset": row.asset,
                "amount": decimal_text(row.amount),
                "event_time_ms": row.event_time_ms,
            }
        )
    if isinstance(row, FillRow):
        return AccountFillV2.model_validate(
            {
                **common,
                "row_kind": "fill",
                "symbol": row.symbol,
                "trade_id": row.trade_id,
                "order_id": row.order_id,
                "client_id": row.client_id,
                "side": row.side,
                "qty": decimal_text(row.qty),
                "price": decimal_text(row.price),
                "commission": _amount(row.commission),
                "commission_asset": row.commission_asset,
                "realized_pnl": _amount(row.realized_pnl),
                "realized_pnl_asset": None,
                "event_time_ms": row.event_time_ms,
                "ownership": row.ownership,
            }
        )
    return AccountOrderV2.model_validate(
        {
            **common,
            "row_kind": "order",
            "client_id": row.client_id,
            "intent_id": row.intent_id,
            "symbol": row.symbol,
            "order_id": row.order_id,
            "algo_id": row.algo_id,
            "kind": row.kind,
            "side": row.side,
            "order_type": row.order_type,
            "tif": row.tif,
            "qty": _amount(row.qty),
            "price": _amount(row.price),
            "trigger": _amount(row.trigger),
            "reduce_only": row.reduce_only,
            "close_position": row.close_position,
            "state": row.state,
            "cum_qty": decimal_text(row.cum_qty),
            "average_price": _amount(row.avg_price),
            "origin": row.origin,
            "last_exchange_T": row.last_exchange_T,
        }
    )


class PortalAccountReadApi:
    def __init__(
        self,
        repository: PortalAccountRepository,
        *,
        integrity: Callable[[str], None] | None = None,
    ) -> None:
        if integrity is not None and not callable(integrity):
            raise TypeError("PORTAL_ACCOUNT_INTEGRITY_OBSERVER_REQUIRED")
        self.repository = repository
        self._integrity = integrity

    async def handle(
        self, uid: int, request: AccountReadRequestV2, *, deadline_ns: int
    ) -> AccountReadResponseV2:
        if type(uid) is not int or uid not in PORTAL_VERB_SPECS[PortalVerb.ACCOUNT_INCOME].peers:
            return AccountReadRefusedV2(
                v=2,
                request_id=request.request_id,
                verb="refused",
                code=PortalRefusalCode.PEER_REFUSED,
                detail="PEER_REFUSED",
            )
        try:
            page = await self.repository.read(request, deadline_ns=deadline_ns)
            reply = AccountReadReplyV2(
                v=2,
                request_id=request.request_id,
                verb=request.verb,
                query=request,
                as_of_utc_ns=page.as_of_utc_ns,
                cut=page.cut,
                rows=tuple(_projection(row) for row in page.rows),
                missing_venues=page.missing_venues,
                next_cursor=page.next_cursor,
            )
            validate_account_response(request, reply)
            encode_account_reply(reply)
        except PortalAccountCursorChangedError:
            return AccountReadRefusedV2(
                v=2,
                request_id=request.request_id,
                verb="refused",
                code=PortalRefusalCode.UNAVAILABLE,
                detail="CURSOR_CHANGED",
            )
        except AuditIntegrityError:
            if self._integrity is not None:
                # The original native lifetime owns withdrawal. Observer errors stay visible.
                self._integrity(request.verb)
            return AccountReadRefusedV2(
                v=2,
                request_id=request.request_id,
                verb="refused",
                code=PortalRefusalCode.UNAVAILABLE,
                detail="SOURCE_UNAVAILABLE",
            )
        except (
            PortalAccountReadError,
            TimeoutError,
            RepositoryError,
            ValidationError,
            WriterClosedError,
            StoreError,
        ):
            return AccountReadRefusedV2(
                v=2,
                request_id=request.request_id,
                verb="refused",
                code=PortalRefusalCode.UNAVAILABLE,
                detail="SOURCE_UNAVAILABLE",
            )
        except WireError:
            return AccountReadRefusedV2(
                v=2,
                request_id=request.request_id,
                verb="refused",
                code=PortalRefusalCode.LIMIT,
                detail="LIMIT",
            )
        return reply
