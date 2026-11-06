"""E13 service-owned native local state, with no donated restoration snapshot.

A native inventory and its complete checkpoint are observations. Missing complete
trade/protection history refuses reconciliation; it never means a flat account.
"""

from __future__ import annotations

from dataclasses import replace
from threading import RLock
from typing import TYPE_CHECKING

from trader.risk.durable_repository import DurableRiskRepository
from trader.store.repos.order_machine import OrderMachineRepository
from trader.store.repos.recon_runtime import NativeReconRepository
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service.risk_wiring import DurableRiskPublication
from trader_domain.contract_family import ContractFamily, QuantityUnit
from trader_domain.exchange_models import MarginType
from trader_domain.recon_model import ClientBinding, ReconLocalState
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import VenuePosition, VenueScope
from trader_domain.venues import InstrumentKey, VenueId

if TYPE_CHECKING:
    from decimal import Decimal


class NativeReconHeldError(ValueError):
    """A genuine native prerequisite is unavailable or changed."""


def _native_leverage(value: Decimal | None) -> int | None:
    if value is None:
        return None
    if not value.is_finite() or value != value.to_integral_value():
        raise NativeReconHeldError("RECON_NATIVE_LEVERAGE_NOT_INTEGRAL")
    return int(value)


class NativeLocalStateSource:
    """One book/venue bound to the actual opened Store and financial publication.

    This initial source checkpoint implements native local observation. Owned-pass
    adoption and the lifecycle consumer are not yet delivered by this class.
    """

    def __init__(
        self,
        store: ExecutionStoreRuntime,
        financial: DurableRiskPublication,
        machine: OrderMachineRepository,
        *,
        book: RiskBook,
        venue_id: VenueId,
    ) -> None:
        if (
            type(store) is not ExecutionStoreRuntime
            or type(financial) is not DurableRiskPublication
            or type(financial.repository) is not DurableRiskRepository
            or type(machine) is not OrderMachineRepository
            or type(book) is not RiskBook
            or type(venue_id) is not VenueId
        ):
            raise TypeError("RECON_ACTUAL_NATIVE_OWNERS_REQUIRED")
        self._lock = RLock()
        self._store, self._financial = store, financial
        self._writer, self._clock = store.core_writer, store.clock
        self._repository, self._financial_store = financial.repository, financial._store  # noqa: SLF001 -- Exact native owner/root binding; never a caller proof.
        self._machine, self._book, self._venue = machine, book, venue_id
        self._clock_source = self._repository.clock_source()
        self._budget = store.journal_timeout_ms
        self._closed = False
        self._native = NativeReconRepository(store.intents, machine, timeout_ms=self._budget)
        self._check()

    def _check(self) -> None:
        if self._closed:
            raise NativeReconHeldError("RECON_NATIVE_SOURCE_CLOSED")
        if (
            self._store.clock is not self._clock
            or self._writer.clock is not self._clock
            or self._store._core is not self._writer  # noqa: SLF001 -- Exact native owner/root binding; never a caller proof.
            or type(self._store.journal_timeout_ms) is not int
            or self._store.journal_timeout_ms != self._budget
            or self._financial.repository is not self._repository
            or self._financial._store is not self._financial_store  # noqa: SLF001 -- Exact native owner/root binding; never a caller proof.
            or self._financial_store.owner is not self._writer
            or self._repository.clock_source() is not self._clock_source
            or self._clock_source._clock is not self._clock  # noqa: SLF001 -- Exact native owner/root binding; never a caller proof.
            or self._machine.owner is not self._writer
            or self._machine.clock is not self._clock
        ):
            raise NativeReconHeldError("RECON_NATIVE_BINDING_CHANGED")

    def local_state(self) -> ReconLocalState:
        with self._lock, self._repository._publication:  # noqa: SLF001 -- Exact native owner/root binding; never a caller proof.
            self._check()
            root = self._repository._root  # noqa: SLF001 -- Exact native owner/root binding; never a caller proof.
            inventory = self._native.inventory(self._book, self._venue, self._repository._digest)  # noqa: SLF001 -- Exact native owner/root binding; never a caller proof.
            checkpoint = self._native.checkpoint(
                self._book, self._venue, expected_audit=inventory.audit
            )
            self._check()
            if self._repository._root is not root:  # noqa: SLF001 -- Exact native owner/root binding; never a caller proof.
                raise NativeReconHeldError("RECON_FINANCIAL_PREDECESSOR_CHANGED")
            ownership = inventory.ownership
            trades = tuple(row for row in ownership.trades if row.venue_id is self._venue)
            conditional = tuple(
                row
                for row in ownership.orders
                if row.venue_id is self._venue and row.algo_id is not None
            )
            if checkpoint is None:
                if (
                    trades
                    or conditional
                    or inventory.quarantines
                    or any(order.cumulative_quantity > 0 for order in inventory.orders)
                ):
                    raise NativeReconHeldError("RECON_COMPLETE_EXECUTION_HISTORY_REQUIRED")
                checkpoint = ReconLocalState(
                    book=self._book,
                    venue_id=self._venue,
                    ntc=(RiskCode.RECONCILIATION_PENDING,),
                )
            if not {row.trade_id for row in trades} <= {row.trade_id for row in checkpoint.trades}:
                raise NativeReconHeldError("RECON_TRADE_HISTORY_CHANGED")
            covered_clients = {
                client for trade in checkpoint.trades for client in trade.entry_client_ids
            }
            if any(
                order.cumulative_quantity > 0 and order.client_id not in covered_clients
                for order in inventory.orders
            ):
                raise NativeReconHeldError("RECON_FILLED_TRADE_HISTORY_REQUIRED")
            by_trade = {row.trade_id: row for row in checkpoint.trades}
            for row in trades:
                actual = by_trade[row.trade_id]
                if (
                    row.opened_qty != actual.filled_quantity
                    or row.closed_qty != actual.reduced_quantity
                ):
                    raise NativeReconHeldError("RECON_TRADE_QUANTITIES_CHANGED")
            positions = tuple(
                VenuePosition(
                    scope=VenueScope(book=row.book, venue_id=row.venue_id, segment=row.venue),
                    key=InstrumentKey(row.venue, row.symbol),
                    family=row.family,
                    signed_quantity=row.signed_qty,
                    qty_unit=QuantityUnit(row.qty_unit),
                    entry_price=row.entry_price,
                    mark_price=row.mark_price,
                    liquidation_price=row.liquidation_price,
                    leverage=_native_leverage(row.leverage),
                    margin_type=MarginType(row.margin_type),
                    margin_asset=row.margin_asset,
                    unrealized_pnl=row.unrealized_pnl,
                    update_time_ms=row.update_time_ms,
                )
                for row in ownership.positions
                if row.venue_id is self._venue
            )
            bindings = frozenset(
                ClientBinding(order.scope, order.key, order.client_id) for order in inventory.orders
            )
            return replace(
                checkpoint,
                orders=inventory.orders,
                positions=positions,
                journal_clients=bindings,
                tracked_keys=frozenset(
                    {row.key for row in inventory.orders} | {row.key for row in positions}
                ),
            )

    def surviving_intents(
        self,
    ) -> tuple[tuple[VenueScope, InstrumentKey, ContractFamily, str], ...]:
        with self._lock, self._repository._publication:  # noqa: SLF001 -- Exact native owner/root binding; never a caller proof.
            self._check()
            inventory = self._native.inventory(self._book, self._venue, self._repository._digest)  # noqa: SLF001 -- Exact native owner/root binding; never a caller proof.
            self._check()
            result: set[tuple[VenueScope, InstrumentKey, ContractFamily, str]] = set()
            for row in inventory.ownership.intents:
                if row.venue_id is not self._venue:
                    continue
                clients = {
                    dispatch.client_id
                    for dispatch in inventory.ownership.dispatches
                    if dispatch.intent_id == row.intent_id
                }
                matching = tuple(order for order in inventory.orders if order.client_id in clients)
                if not matching:
                    raise NativeReconHeldError("RECON_SURVIVING_INTENT_FAMILY_REQUIRED")
                result.update(
                    (order.scope, order.key, order.family, row.intent_id) for order in matching
                )
            return tuple(
                sorted(result, key=lambda item: (item[1].segment.value, item[1].symbol, item[3]))
            )

    def close(self) -> None:
        with self._lock:
            self._closed = True  # Borrowed native owners remain open.
