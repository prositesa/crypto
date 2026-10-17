"""A closed transport: is a weight charged for requests that can never leave the machine?"""
import asyncio

from tests.unit.binance_market.rest_support import loopback_market
from tests.unit.binance_read.rig import loopback_rig
from trader.adapters.binance.endpoints import HostKind
from trader_domain.contract_family import ContractVenue
from trader_domain.market_ports import MarketRestError

U = ContractVenue.USD_M


async def main():
    with loopback_rig() as rig:
        market = loopback_market(rig, now_ms=9_999_999_999_999)
        await market.transport.aclose()
        print("before:", market.used())
        for i in range(5):
            try:
                await market.client.fetch_depth(U, "BTCUSDT", 1000)  # weight 20 each
            except MarketRestError as e:
                print(f"call {i}: {e.fault.name}  server saw {len(rig.futures.requests)} requests  pool charged {market.used()}")
        snap = market.budgets[HostKind.FUTURES].snapshot()
        print("budget own_in_window:", snap.own_in_window, "used_estimate:", snap.used_estimate, "cap:", snap.cap_non_protect)
        # keep calling until the local cap refuses: how many phantom calls does it take?
        n = 5
        while True:
            try:
                await market.client.fetch_depth(U, "BTCUSDT", 1000)
            except MarketRestError as e:
                n += 1
                if e.fault.name != "UNREACHABLE":
                    print(f"after {n} calls on a closed transport the budget refuses everything: {e.fault.name} wait_s={e.retry_after_ns / 1e9:.1f}")
                    break
        await market.adapter.close()


asyncio.run(main())
