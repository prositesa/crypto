"""Original configured SIM account observations for the existing RiskCollector.

The reader retains one read result, never a financial ledger or reconciliation
verdict. SimExchange currently reports no available balance, so no usable pool
is invented. Actual positions remain available to the ordinary reduction path.
The caller captures before collection; account() never renews the observation.
"""

from __future__ import annotations

from collections import Counter
from typing import TYPE_CHECKING

from trader.adapters.sim.exchange import _total
from trader.execution.protection import ProtectionStatus
from trader_domain.clock import NS_PER_MS
from trader_domain.exchange_models import AlgoStatus, MarginType
from trader_domain.exchange_models import Side as OrderSide
from trader_domain.exec_ids import Ownership
from trader_domain.risk_inputs import (
    AccountModes,
    AccountState,
    HeldPosition,
    WorkingEntry,
    WorkingEntryState,
)
from trader_domain.risk_intent import RiskBook, Side

if TYPE_CHECKING:
    from decimal import Decimal

    from trader.adapters.sim.exchange import SimExchange
    from trader.execution.protection import Cover, ProtectionDesk
    from trader_domain.venue_core import CoreOrder, CoreSnapshot
    from trader_domain.venue_models import VenueBalance, VenueOrder, VenuePosition
    from trader_domain.venues import InstrumentKey, VenueId


def _consumed_entry(snapshot: CoreSnapshot, order: CoreOrder, cover: Cover) -> bool:
    if any(fill.liquidation or fill.adl for fill in order.fills):
        return False
    request = order.request
    consumed = tuple(
        fill
        for fill in cover.fills
        if fill.scope == request.scope
        and fill.key == request.key
        and fill.order_id == order.order_id
        and fill.client_id == request.client_id
        and fill.side is request.side
        and fill.ownership is Ownership.OWN
        and fill.commission_asset == snapshot.profile.commission_asset
    )
    # Match multiplicity as well as values: an identical later fill not yet
    # consumed by the original actor must not disappear into historical IDs.
    actual = Counter(
        (fill.quantity, fill.price, fill.commission, fill.realized_pnl, fill.utc_ns // NS_PER_MS)
        for fill in order.fills
    )
    observed = Counter(
        (fill.quantity, fill.price, fill.commission, fill.realized_pnl, fill.event_time_ms)
        for fill in consumed
    )
    return actual == observed


def _entry_associated(
    snapshot: CoreSnapshot, order: CoreOrder, current: Cover, covers: tuple[Cover, ...]
) -> bool:
    owners = tuple(
        cover
        for cover in covers
        if cover.trade.scope == order.request.scope
        and cover.trade.key == order.request.key
        and order.request.client_id in cover.trade.entry_client_ids
        and (
            cover is current
            or (cover.status is ProtectionStatus.FLAT and cover.trade.open_quantity == 0)
        )
    )
    return len(owners) == 1 and _consumed_entry(snapshot, order, owners[0])


def _owner(
    snapshot: CoreSnapshot, position: VenuePosition, covers: tuple[Cover, ...]
) -> tuple[str | None, Decimal | None]:
    own = tuple(
        cover
        for cover in covers
        if cover.trade.scope == position.scope
        and cover.trade.key == position.key
        and cover.trade.open_quantity == abs(position.signed_quantity)
        and cover.long == (position.signed_quantity > 0)
    )
    if len(own) != 1:
        return None, None
    cover = own[0]
    # Closed orders remain in the matching history. Only the original actor's
    # consumed fills and confirmed FLAT association retire their ownership.
    # A different live actor or an unconsumed later fill stays unknown.
    if not all(
        _entry_associated(snapshot, order, cover, covers)
        for order in snapshot.orders
        if order.executed_quantity > 0 and not order.request.reduce_only
    ):
        return None, None
    algo = cover.algo
    if (
        cover.status is not ProtectionStatus.VERIFIED
        or algo is None
        or cover.binding.spec.key != snapshot.profile.key
    ):
        return cover.trade.trade_id, None
    actual = next((row for row in snapshot.algos if row.request.client_id == algo.client_id), None)
    stop = cover.trade.stop.trigger_price
    if (
        actual is None
        or actual.status is not AlgoStatus.NEW
        or actual.request.trigger_price != stop
        or not (actual.request.reduce_only or actual.request.close_position)
    ):
        return cover.trade.trade_id, None
    return cover.trade.trade_id, stop


def _position(
    row: VenuePosition, snapshot: CoreSnapshot, covers: tuple[Cover, ...]
) -> HeldPosition | None:
    # Only governing account facts bind the supplemental wallet. A different
    # market mark alone neither invalidates this position nor causes a retry.
    if (
        row.signed_quantity != snapshot.quantity
        or row.entry_price != snapshot.entry_price
        or row.leverage != snapshot.leverage
        or row.margin_asset != snapshot.profile.margin_asset
        or row.entry_price is None
        or row.entry_price <= 0
        or row.margin_type is not MarginType.ISOLATED
    ):
        return None
    trade_ref, stop = _owner(snapshot, row, covers)
    return HeldPosition(
        symbol=row.key.symbol,
        venue=row.key.segment,
        direction=Side.LONG if row.signed_quantity > 0 else Side.SHORT,
        quantity=abs(row.signed_quantity),
        entry_price=row.entry_price,
        liquidation_price=row.liquidation_price
        if row.liquidation_price is not None and row.liquidation_price > 0
        else None,
        margin_type=row.margin_type,
        leverage=row.leverage,
        isolated_wallet=snapshot.collateral,
        margin_asset=row.margin_asset,
        stop_price=stop,
        trade_ref=trade_ref,
    )


def _entry(
    row: VenueOrder, snapshot: CoreSnapshot, covers: tuple[Cover, ...]
) -> WorkingEntry | None:
    if row.price is None:
        return None
    native = next((order for order in snapshot.orders if order.order_id == row.order_id), None)
    if native is None or native.request.client_id != row.client_id:
        return None
    owners = tuple(cover for cover in covers if row.client_id in cover.trade.entry_client_ids)
    envelope = native.request.envelope
    return WorkingEntry(
        symbol=row.key.symbol,
        venue=row.key.segment,
        direction=Side.LONG if row.side is OrderSide.BUY else Side.SHORT,
        quantity=row.quantity - row.executed_quantity,
        price=row.price,
        stop_price=None if envelope is None else envelope.declared_stop,
        client_order_id=row.client_id,
        trade_ref=owners[0].trade.trade_id if len(owners) == 1 else None,
        state=WorkingEntryState.WORKING,
    )


def _wallets_match(
    balances: tuple[VenueBalance, ...], snapshots: dict[InstrumentKey, CoreSnapshot]
) -> bool:
    assets = {snapshot.profile.margin_asset for snapshot in snapshots.values()}
    if {balance.asset for balance in balances} != assets:
        return False
    return all(
        balance.wallet_balance
        == _total(
            snapshot.wallet
            for snapshot in snapshots.values()
            if snapshot.profile.margin_asset == balance.asset
        )
        for balance in balances
    )


def _positions(
    rows: tuple[VenuePosition, ...],
    snapshots: dict[InstrumentKey, CoreSnapshot],
    covers: tuple[Cover, ...],
) -> tuple[HeldPosition, ...] | None:
    if {row.key for row in rows} != set(snapshots):
        return None
    held: list[HeldPosition] = []
    for row in rows:
        snapshot = snapshots[row.key]
        if row.scope != snapshot.profile.capabilities.scope:
            return None
        if row.signed_quantity == 0:
            if snapshot.quantity != 0:
                return None
            continue
        position = _position(row, snapshot, covers)
        if position is None:
            return None
        held.append(position)
    return tuple(held)


def _entries(
    rows: tuple[VenueOrder, ...],
    snapshots: dict[InstrumentKey, CoreSnapshot],
    covers: tuple[Cover, ...],
) -> tuple[WorkingEntry, ...] | None:
    entries: list[WorkingEntry] = []
    for row in rows:
        snapshot = snapshots.get(row.key)
        if snapshot is None or row.scope != snapshot.profile.capabilities.scope:
            return None
        if row.reduce_only or row.executed_quantity == row.quantity:
            continue
        working = _entry(row, snapshot, covers)
        if working is None:
            return None
        entries.append(working)
    return tuple(entries)


class SimulationAccountReader:
    """One process-local SIM observation; missing pools never mean a zero wallet.

    A production collector must call capture in its existing source operation
    before reading this AccountReader. This leaf has no executable caller hook,
    Store adoption, entry permission or reconciliation claim.
    """

    def __init__(self, exchange: SimExchange, protection: ProtectionDesk) -> None:
        if (
            exchange.scope.book is not RiskBook.SIMULATION
            or protection._reads is not exchange  # noqa: SLF001 -- Same original read owner.
            or protection._clock is not exchange.clock  # noqa: SLF001 -- No second clock domain.
        ):
            raise ValueError("SIM account needs its original model and protection desk")
        self._exchange, self._protection = exchange, protection
        self._latest: AccountState | None = None

    async def capture(self, *, deadline_ns: int) -> AccountState | None:
        self._latest = None
        exchange = self._exchange
        positions = await exchange.positions(None, deadline_ns=deadline_ns)
        balances = await exchange.balances(deadline_ns=deadline_ns)
        orders = await exchange.working_orders(None, deadline_ns=deadline_ns)
        if positions.snapshot is None or balances.snapshot is None or orders.snapshot is None:
            return None
        # All supplemental values come from this ONE detached cut after the
        # final read. No await splits collateral, position and protection use.
        snapshots = {key: core.export_state() for key, core in exchange.cores.items()}
        covers = self._protection.covers()
        if not _wallets_match(balances.snapshot, snapshots):
            return None
        held = _positions(positions.snapshot, snapshots, covers)
        entries = _entries(orders.snapshot, snapshots, covers)
        if held is None or entries is None:
            return None
        observed = AccountState(
            as_of_utc_ns=exchange.clock.now_utc_ns(),
            venue_id=exchange.scope.venue_id,
            durable=False,
            reconciled=False,
            # VenueBalance has no available balance in this SIM source. Do not
            # invent that mandatory PoolBalance field from wallet or capital.
            pools=(),
            positions=held,
            working_entries=entries,
            modes=AccountModes.of_flags(
                hedge_mode=exchange.settings.dual_side_position,
                multi_assets_margin=exchange.settings.multi_assets_margin,
                api_trading_locked=None,
            ),
        )
        self._latest = observed
        return observed

    def account(self, book: RiskBook, venue: VenueId) -> AccountState | None:
        if book is not RiskBook.SIMULATION or venue is not self._exchange.scope.venue_id:
            return None
        return self._latest
