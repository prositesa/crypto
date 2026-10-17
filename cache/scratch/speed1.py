import asyncio, sys, time
sys.path.insert(0, ".")
from tests.unit.marketdata import hubkit
from tests.unit.marketdata.hubrig import make_hub
from tests.unit.marketdata.support import run_async

rounds = int(sys.argv[1])
hubkit.SETTLE_ROUNDS = rounds
rig = make_hub()

async def main():
    await rig.hub.start()
    await rig.hold(15)
    t0 = time.time()
    await rig.hold(300)
    print("rounds", rounds, "per virtual second ms", (time.time()-t0)/300*1000, rig.hub.view.global_verdict().state.value)
    await rig.hub.stop()

run_async(main())
