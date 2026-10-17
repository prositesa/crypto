import asyncio, sys, time
sys.path.insert(0, ".")
from tests.unit.marketdata.hubrig import make_hub
from tests.unit.marketdata.support import run_async, full_universe
from trader_domain.contract_family import ContractVenue

rig = make_hub()
usd, coin = full_universe()
rig.rest.listings = {ContractVenue.USD_M: usd, ContractVenue.COIN_M: coin}

async def main():
    await rig.hub.start()
    t0 = time.perf_counter()
    await rig.hold(20)
    print("wall for 20 virtual s", time.perf_counter() - t0)
    view = rig.hub.view
    symbols = view.symbols(None)
    scored = [s for s in symbols if not view.verdict(s).excluded]
    print(len(symbols), len(scored), view.global_verdict().state, rig.hub.diagnostics().publisher_passes)
    from collections import Counter
    print(Counter(view.verdict(s).state.value for s in scored))
    pub = rig.hub._publisher
    t0 = time.perf_counter()
    for _ in range(10): pub.run_pass()
    print("pass ms", (time.perf_counter()-t0)/10*1000)
    await rig.hub.stop()

run_async(main())
