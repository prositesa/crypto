import asyncio, sys, collections, time
sys.path.insert(0, ".")
from tests.unit.marketdata.hubrig import make_hub
from tests.unit.marketdata.support import run_async

rig = make_hub()

async def main():
    await rig.hub.start()
    await rig.hold(15)
    for sec in range(400):
        await rig.hold(1)
        g = rig.hub.view.global_verdict()
        if g.state.value != "OK":
            print(sec, g.state.value, [(i.kind.value, i.state.value, [r.value for r in i.reasons], i.evidence) for i in g.inputs if i.state.value != "FRESH"])
            if sec > 200: break
    await rig.hub.stop()

run_async(main())
