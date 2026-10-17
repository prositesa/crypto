import asyncio, sys
sys.path.insert(0, ".")
from tests.unit.marketdata.hubrig import make_hub, run_hub
from tests.unit.marketdata.support import run_async

rig = make_hub()

def show(sym):
    v = rig.hub.view.verdict(sym)
    print(sym, v.state.value, v.own_state.value, v.gate_open, [ (i.kind.value, i.state.value, [r.value for r in i.reasons]) for i in v.inputs], [c.value for c in v.ntc_codes])

async def main():
    await rig.hub.start()
    for i in range(15):
        rig.push_marks()
        rig.push_beat()
        await rig.driver.seconds(1)
    g = rig.hub.view.global_verdict()
    print("GLOBAL", g.state, [r.value for r in g.reasons], [ (i.kind.value, i.state.value, [r.value for r in i.reasons]) for i in g.inputs])
    for s in ("BTCUSDT","ETHUSDT","XAUUSDT","BTCUSDT_261225","BTCUSD_PERP","TSLAUSDT","OMGUSDT"):
        show(s)
    await rig.hub.stop()

run_async(main())
