"""The original simulated exchange produces a real order, executions and account inventory."""

import asyncio
import json
from decimal import Decimal

import pytest

from tests.contract.venue.fixtures import order_request, world
from tests.safebox.gate.fakes import own_id
from tests.unit.adapters.binance.test_recon_reads import LISTING, sent
from tests.unit.recon.test_recon_fakebinance import BTC, Belief, Corrected, ReadOnlyGate
from trader.adapters.base.sbox_verbs import GateReadRequest
from trader.adapters.binance.recon_reads import BinanceReconReads
from trader.recon.recon import Recon, ReconKeys
from trader_domain.contract_family import ContractVenue
from trader_domain.guard_wire import GateOutcome
from trader_domain.recovered_primary import PrimaryRecoveryError, recover_primary
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import VenueScope
from trader_domain.venues import VenueId


class OneWayGate(ReadOnlyGate):
    """The contract world's one-way position mode, returned on its native read row."""

    async def read(self, request: GateReadRequest, *, deadline_ns: int) -> GateOutcome:
        if request.read_id.endswith("POSITION-SIDE-DUAL"):
            return sent(request.request_id, {"dualSidePosition": False})
        return await super().read(request, deadline_ns=deadline_ns)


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
