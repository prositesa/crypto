import asyncio, sys, time, cProfile, pstats
sys.path.insert(0, ".")
from tests.unit.marketdata.hubrig import make_hub
from tests.unit.marketdata.support import run_async, full_universe
from trader_domain.contract_family import ContractVenue

rig = make_hub()
usd, coin = full_universe()
rig.rest.listings = {ContractVenue.USD_M: usd, ContractVenue.COIN_M: coin}

async def main():
    await rig.hub.start()
    await rig.hold(20)
    pub = rig.hub._publisher
    pr = cProfile.Profile()
    pr.enable()
    for _ in range(10): pub.run_pass()
    pr.disable()
    pstats.Stats(pr).sort_stats("tottime").print_stats(18)
    await rig.hub.stop()

run_async(main())
