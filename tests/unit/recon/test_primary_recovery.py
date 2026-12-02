"""The original simulated exchange produces a real order, executions and account inventory."""

import asyncio
import json
from decimal import Decimal

import pytest

from tests.contract.venue.fixtures import order_request, world
from tests.safebox.gate.fakes import own_id
from tests.unit.adapters.binance.test_recon_reads import LISTING, sent
from tests.unit.execution import test_venue_models as native
from tests.unit.recon import test_compare as comparison
from tests.unit.recon.test_recon_fakebinance import BTC, Belief, Corrected, ReadOnlyGate
from trader.adapters.base.sbox_verbs import GateReadRequest
from trader.adapters.binance.recon_reads import BinanceReconReads
from trader.recon.recon import Recon, ReconKeys
from trader_domain.contract_family import ContractFamily, ContractVenue, quantity_unit_of
from trader_domain.exchange_models import OrderStatus
from trader_domain.guard_wire import GateOutcome
from trader_domain.recon_model import ReadSet, SegmentReads
from trader_domain.recovered_primary import PrimaryRecoveryError, recover_account, recover_primary
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import ConfigKind, VenueScope
from trader_domain.venues import InstrumentKey, VenueId


class OneWayGate(ReadOnlyGate):
    """The contract world's one-way position mode, returned on its native read row."""

    async def read(self, request: GateReadRequest, *, deadline_ns: int) -> GateOutcome:
        if request.read_id.endswith("POSITION-SIDE-DUAL"):
            return sent(request.request_id, {"dualSidePosition": False})
        return await super().read(request, deadline_ns=deadline_ns)


@pytest.mark.parametrize("quantity", ["0.005", "0.01"])
def test_dedicated_account_recovery_joins_native_fills_without_a_sent_receipt(
    quantity: str,
) -> None:
    venue, clock = world()
    client = "external-account-entry"
    placed = venue.handle(order_request(client_id=client))
    assert placed.status == 200
    order_id = json.loads(placed.body)["orderId"]
    venue.fill(order_id, quantity, "60000", commission="0.01", commission_asset="USDT")
    reader = BinanceReconReads(
        VenueScope(book=RiskBook("LIVE"), venue_id=VenueId("BINANCE"), segment=ContractVenue.USD_M),
        reader=OneWayGate(venue),
        clock=clock,
        listing=LISTING,
    )
    recon = Recon(
        book=RiskBook("LIVE"),
        venue_id=VenueId("BINANCE"),
        reads={ContractVenue.USD_M: reader},
        clock=clock,
        corrected=Corrected(clock),
        local=Belief(),
        keys=ReconKeys(),
        boot_id="account-recovery",
        history_start_ms=clock.now_utc_ns() // 1_000_000 - 1000,
    )
    report = asyncio.run(recon.full("S5_BOOT", boot=True))
    assert report is not None
    exposure = recover_account(report.read, BTC, str(order_id))
    assert exposure.origin == "RECOVERED_ACCOUNT"
    assert exposure.original_response is None
    assert exposure.order.client_id == client
    assert exposure.position.signed_quantity == Decimal(quantity)
    assert sum((fill.quantity for fill in exposure.fills), Decimal(0)) == Decimal(quantity)
    with pytest.raises(PrimaryRecoveryError, match="RECOVERY_ORDER_POSITION_IDENTITY_AMBIGUOUS"):
        recover_account(report.read, BTC, "unknown-order")


@pytest.mark.parametrize("quantity", ["0.005", "0.01"])
def test_original_status_joins_all_executions_without_a_core_dispatch(quantity: str) -> None:
    venue, clock = world()
    client = own_id("ent")
    initial = venue.handle(order_request(client_id=client))
    assert initial.status == 200
    response = initial.body.decode("utf8")
    order_id = json.loads(response)["orderId"]
    venue.fill(order_id, quantity, "60000", commission="0.01", commission_asset="USDT")
    gate = OneWayGate(venue)
    readers = {
        segment: BinanceReconReads(
            VenueScope(book=RiskBook("LIVE"), venue_id=VenueId("BINANCE"), segment=segment),
            reader=gate,
            clock=clock,
            listing=LISTING,
        )
        for segment in (ContractVenue("USD_M"), ContractVenue("COIN_M"))
    }
    recon = Recon(
        book=RiskBook("LIVE"),
        venue_id=VenueId("BINANCE"),
        reads=readers,
        clock=clock,
        corrected=Corrected(clock),
        local=Belief(),
        keys=ReconKeys(),
        boot_id="test-core-recovery",
        history_start_ms=clock.now_utc_ns() // 1_000_000 - 1000,
    )
    result = asyncio.run(recon.full("S5_BOOT", boot=True))
    assert result is not None
    exposure = recover_primary(result.read, BTC, client, response)
    assert exposure.order.order_id == str(order_id)
    assert exposure.order.quantity == Decimal("0.01")
    assert exposure.position.signed_quantity == Decimal(quantity)
    (fill,) = exposure.fills
    assert fill.order_id == str(order_id)
    assert fill.quantity == Decimal(quantity)
    assert fill.commission == Decimal("0.01")
    assert fill.commission_asset == "USDT"
    assert fill.realized_pnl == 0
    wrong_response = json.dumps({**json.loads(response), "orderId": order_id + 1})
    with pytest.raises(PrimaryRecoveryError, match="ORIGINAL_SENT_RESPONSE_DIFFERS"):
        recover_primary(result.read, BTC, client, wrong_response)


@pytest.mark.parametrize(
    ("segment", "symbol", "family", "average", "margin_asset"),
    [
        pytest.param(
            ContractVenue.OKX_SWAP,
            "BTC-USDT-SWAP",
            ContractFamily.CRYPTO_PERPETUAL,
            Decimal(40_000),
            "USDT",
            id="linear-contract",
        ),
        pytest.param(
            ContractVenue.COIN_M,
            "BTCUSD_PERP",
            ContractFamily.COIN_M_PERPETUAL,
            Decimal(36_000),
            "BTC",
            id="inverse-contract",
        ),
    ],
)
def test_recovered_native_fills_use_the_listing_quantity_unit(
    segment: ContractVenue,
    symbol: str,
    family: ContractFamily,
    average: Decimal,
    margin_asset: str,
) -> None:
    """Uneven fills give different exact linear and inverse averages."""
    key = InstrumentKey(segment, symbol)
    scope = VenueScope(book=RiskBook.LIVE, venue_id=key.venue, segment=segment)
    order_id = "recovered-order"
    filled = Decimal(3)
    fills = tuple(
        comparison.fill(
            scope=scope,
            key=key,
            order_id=order_id,
            trade_id=f"fill-{index}",
            quantity=Decimal(quantity),
            price=Decimal(price),
            commission=Decimal("0.01"),
            commission_asset=margin_asset,
            realized_pnl=Decimal(0),
        )
        for index, (quantity, price) in enumerate(((1, 60_000), (2, 30_000)))
    )
    position = comparison.held(
        scope=scope,
        key=key,
        family=family,
        signed_quantity=filled,
        qty_unit=quantity_unit_of(segment),
        entry_price=average,
        mark_price=Decimal(50_000),
        liquidation_price=None,
        margin_asset=margin_asset,
    )
    mode = native.config(ConfigKind.POSITION_MODE, scope=scope, key=None, dual_side_position=False)

    def read_for_order(*, order_average: Decimal, executed: Decimal) -> ReadSet:
        order = comparison.own_order(
            scope=scope,
            key=key,
            family=family,
            order_id=order_id,
            price=Decimal(60_000),
            average_price=order_average,
            status=OrderStatus.FILLED,
            quantity=executed,
            executed_quantity=executed,
        )
        packet = SegmentReads(
            scope=scope,
            position_mode=comparison.capture((mode,), scope),
            positions=comparison.capture((position,), scope),
            all_orders=comparison.capture((order,), scope),
            orders=comparison.capture((), scope),
            fills=comparison.capture(fills, scope),
        )
        return comparison.read(venue_id=scope.venue_id, permissions=None, segments=(packet,))

    exposure = recover_account(
        read_for_order(order_average=average, executed=filled), key, order_id
    )
    assert exposure.position.entry_price == exposure.order.average_price == average
    assert exposure.position.signed_quantity == exposure.order.executed_quantity == filled
    assert exposure.fills == fills

    with pytest.raises(PrimaryRecoveryError, match="RECOVERY_NATIVE_FILL_INVENTORY_DIFFERS"):
        recover_account(read_for_order(order_average=average + 1, executed=filled), key, order_id)
    with pytest.raises(PrimaryRecoveryError, match="RECOVERY_NATIVE_FILL_INVENTORY_DIFFERS"):
        recover_account(read_for_order(order_average=average, executed=Decimal(2)), key, order_id)
