import asyncio, sys
sys.path.insert(0, ".")
from tests.unit.marketdata.hubrig import make_hub
from tests.unit.marketdata.support import run_async

rig = make_hub()
hub = rig.hub

async def main():
    await hub.start()
    for t in range(16):
        await rig.hold(1)
    g = hub.view.global_verdict()
    print(g.state, [(i.kind.value, i.state.value, i.evidence) for i in g.inputs if i.kind.value=="BREADTH"])
    for sym in hub.view.symbols(None):
        v = hub.view.verdict(sym)
        if not v.excluded and v.state.value != "FRESH":
            print(sym, v.state.value, [(i.kind.value, i.state.value, [r.value for r in i.reasons]) for i in v.inputs if i.state.value!="FRESH"])
    await hub.stop()
run_async(main())
