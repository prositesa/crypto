import asyncio, sys
sys.argv = ["x", "0"]
import common
from common import run
from tests.unit.marketdata.hubrig import make_hub
from trader.adapters.binance.endpoints import HostKind
import live_hub

class Stub: pass
class Budget:
    def snapshot(self): return "snap"
async def main():
    rig = make_hub()
    await rig.hub.start()
    await rig.hold(15)
    rest = Stub(); rest.calls = [(0.0, "listing", None), (1.0, "depth", (1, "X", 1000))]; rest.faults = {}
    market = Stub(); market.diagnostics = lambda: "diag"
    live_hub.report(rig.hub, rest, market, {HostKind.FUTURES: Budget()}, [{"t": 1}], 15.0)
    await rig.hub.stop()
run(main())
