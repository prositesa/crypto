"""Typed native observation adapters; unknown wallet/fees/ownership stay unknown.

These methods record facts, never adopt a foreign position or create order
acknowledgements. Paper mirrors use their separate typed rows/repository home.
"""

from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING

from trader.admin.audit.audit import AuditContext, now
from trader.store.repos.base import Repository
from trader.store.repos.models import AccountSnapshotRow, FillRow, IncomeRow, PositionRow
from trader.store.repos.native import model_copy
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import content_hash, plain_object
from trader_domain.venue_models import VenueBalance, VenueFill, VenueIncome, VenuePosition

if TYPE_CHECKING:
    from trader.store.writer_thread import WriterThread


class PortfolioRepository:
    def __init__(self, owner: WriterThread) -> None:
        self.owner = owner

    def _repository(self, book: RiskBook) -> Repository:
        if book is not RiskBook.LIVE:
            raise ValueError("native LIVE observations cannot enter a paper mirror")
        return Repository(self.owner, AuditContext("SYSTEM", "venue.observation", book))

    def fill(self, proposed: VenueFill) -> FillRow:
        value = model_copy(VenueFill, proposed)
        row = FillRow(
            book=value.scope.book,
            venue_id=value.scope.venue_id,
            venue=value.scope.segment,
            symbol=value.key.symbol,
            trade_id=value.trade_id,
            order_id=value.order_id,
            client_id=value.client_id,
            side=value.side.value,
            qty=value.quantity,
            price=value.price,
            commission=value.commission,
            commission_asset=value.commission_asset,
            realized_pnl=value.realized_pnl,
            event_time_ms=value.event_time_ms,
            ownership=value.ownership.value,
            ts_utc_ns=now(self.owner.clock),
        )
        repository = self._repository(row.book)
        old = repository.get(FillRow, row.venue_id.value, row.venue.value, row.symbol, row.trade_id)
        if old is not None:
            row = FillRow.model_validate({**vars(row), "ts_utc_ns": old.ts_utc_ns}, strict=True)
        return repository.insert(row, event_kind="FILL_RECEIVED")

    def position(self, proposed: VenuePosition, *, expected_revision: int | None) -> PositionRow:
        value = model_copy(VenuePosition, proposed)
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
            owned_trade_id=None,
            revision=1 if expected_revision is None else expected_revision + 1,
            ts_utc_ns=now(self.owner.clock),
        )
        repository = self._repository(row.book)
        return (
            repository.insert(row, event_kind="POSITION_UPDATED")
            if expected_revision is None
            else repository.replace(
                row, expected_revision=expected_revision, event_kind="POSITION_UPDATED"
            )
        )

    def balance(self, proposed: VenueBalance) -> AccountSnapshotRow:
        value = model_copy(VenueBalance, proposed)
        row = AccountSnapshotRow(
            snapshot_id=content_hash(plain_object(value)),
            book=value.scope.book,
            venue_id=value.scope.venue_id,
            venue=value.scope.segment,
            margin_asset=value.asset,
            wallet_balance=value.wallet_balance,
            available_balance=value.available_balance,
            unrealized_pnl=value.unrealized_pnl,
            exchange_time_ms=value.update_time_ms,
            maker_fee=None,
            taker_fee=None,
            fee_tier=None,
            ts_utc_ns=now(self.owner.clock),
        )
        repository = self._repository(row.book)
        old = repository.get(AccountSnapshotRow, row.snapshot_id)
        if old is not None:
            row = AccountSnapshotRow.model_validate(
                {**vars(row), "ts_utc_ns": old.ts_utc_ns}, strict=True
            )
        return repository.insert(row, event_kind="ACCOUNT_SNAPSHOT")

    def income(self, proposed: VenueIncome) -> IncomeRow:
        value = model_copy(VenueIncome, proposed)
        row = IncomeRow(
            income_id=content_hash(
                {
                    "scope": value.scope,
                    "transaction_id": value.transaction_id,
                    "income_type": value.income_type,
                    "asset": value.asset,
                    "symbol": None if value.key is None else value.key.symbol,
                }
            ),
            book=value.scope.book,
            venue_id=value.scope.venue_id,
            venue=value.scope.segment,
            symbol=None if value.key is None else value.key.symbol,
            transaction_id=value.transaction_id,
            income_type=value.income_type,
            asset=value.asset,
            amount=value.amount,
            event_time_ms=value.event_time_ms,
            ts_utc_ns=now(self.owner.clock),
        )
        repository = self._repository(row.book)
        old = repository.get(IncomeRow, row.income_id)
        if old is not None:
            row = IncomeRow.model_validate({**vars(row), "ts_utc_ns": old.ts_utc_ns}, strict=True)
        return repository.insert(row, event_kind="INCOME_RECEIVED")
