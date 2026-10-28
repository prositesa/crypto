"""E10 VenueContractSuite subclass exercises the actual typed Sim producer."""

import asyncio

from tests.contract.venue.suite import VenueContractSuite
from tests.unit.sim import order, simulation
from trader_domain.venue_ports import DispatchToken


class TestSimExchange(VenueContractSuite):
    def test_native_result_is_exact_data_without_financial_float(self) -> None:
        async def scenario() -> None:
            exchange, p = simulation()
            req = order(p)
            result = await exchange.submit_order(
                DispatchToken(req.dispatch_key), req, deadline_ns=10**15
            )
            assert result.outcome.data_trustworthy
            assert result.snapshot is not None
            self.no_financial_float(result.snapshot.model_dump(mode="python"))
            assert result.snapshot.executed_quantity == 1
            assert result.snapshot.average_price == 101
            again = await exchange.submit_order(
                DispatchToken(req.dispatch_key), req, deadline_ns=10**15
            )
            assert not again.outcome.data_trustworthy
            assert again.snapshot is None
            assert (
                sum(call.executed for call in exchange.log if call.client_id == req.client_id) == 1
            )

        asyncio.run(scenario())
