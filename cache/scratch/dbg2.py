import asyncio, sys
sys.path.insert(0, ".")
from tests.unit.marketdata.hubrig import make_hub
from tests.unit.marketdata.support import run_async

rig = make_hub()

def show(sym):
    v = rig.hub.view.verdict(sym)
    print(sym, v.state.value, v.own_state.value, v.gate_open, [ (i.kind.value, i.state.value, [r.value for r in i.reasons]) for i in v.inputs], [c.value for c in v.ntc_codes])

async def main():
    await rig.hub.start()
    await rig.hold(12)
    await rig.hub.stop()
    await rig.hub.start()
    for t in range(60):
        await rig.hold(1)
        if t % 10 == 9:
            g = rig.hub.view.global_verdict()
            print(t, "GLOBAL", g.state.value, [(i.kind.value, i.state.value, [r.value for r in i.reasons]) for i in g.inputs if i.state.value!="FRESH"])
            show("BTCUSDT"); show("TSLAUSDT")
    await rig.hub.stop()

run_async(main())
