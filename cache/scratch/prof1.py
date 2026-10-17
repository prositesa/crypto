import asyncio, sys, time, cProfile, pstats
sys.path.insert(0, ".")
from tests.unit.marketdata.hubrig import make_hub
from tests.unit.marketdata.support import run_async

rig = make_hub()

async def main():
    await rig.hub.start()
    await rig.hold(15)
    pr = cProfile.Profile()
    pr.enable()
    await rig.hold(100)
    pr.disable()
    pstats.Stats(pr).sort_stats("cumulative").print_stats(35)
    await rig.hub.stop()

run_async(main())
