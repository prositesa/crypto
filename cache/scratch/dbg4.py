import asyncio, sys
sys.path.insert(0, ".")
from tests.unit.marketdata.hubrig import make_hub
from tests.unit.marketdata.support import run_async

rig = make_hub()
hub = rig.hub

async def main():
    await hub.start()
    await rig.hold(12)
    await hub.stop()
    await hub.start()
    for t in range(40):
        await rig.hold(1)
        if t in (8, 14, 20, 28):
            g = hub.view.global_verdict()
            print(t, g.state.value, [(i.kind.value, i.state.value, [r.value for r in i.reasons]) for i in g.inputs if i.state.value != "FRESH"])
            for sym in ("BTCUSDT", "TSLAUSDT"):
                v = hub.view.verdict(sym)
                print("  ", sym, v.state.value, [(i.kind.value, i.state.value, [r.value for r in i.reasons]) for i in v.inputs if i.state.value != "FRESH"])
    await hub.stop()

run_async(main())
