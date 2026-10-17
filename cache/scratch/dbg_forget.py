import sys
sys.path.insert(0, "C:/Users/NSDAA/CRYPTO")
from tests.unit.marketdata.hubrig import make_hub, run_hub
from trader.marketdata.reconcile import Reconciler
from trader_domain.contract_family import ContractVenue
from trader_domain.market_models import Listing

if sys.argv[1] == "mutant":
    Reconciler.forget = lambda self, symbols: None

rig = make_hub()
usd = rig.rest.listings[ContractVenue.USD_M]

async def main():
    await rig.hold(15)
    print("before", rig.hub.diagnostics().reconcile_tracked)
    rig.rest.listings[ContractVenue.USD_M] = Listing(
        venue=ContractVenue.USD_M,
        records=tuple(r for r in usd.records if r.symbol != "BTCUSDT_261225"),
        fetched_utc_ns=rig.clock.now_utc_ns(),
    )
    for i in range(33):
        await rig.hold(10)
        d = rig.hub.diagnostics()
        print(i * 10 + 25, d.reconcile_tracked, d.universe.listings, rig.hub.view.symbol("BTCUSDT_261225") is None, rig.hub._reconciler._ledger.rows("BTCUSDT_261225") != ())

run_hub(rig, main)
