import asyncio, sys, time, cProfile, pstats
sys.path.insert(0, ".")
from tests.unit.marketdata.test_hub_day import Day
from tests.unit.marketdata.support import run_async

day = Day()
async def main():
    await day.owner.start()
    await day.minutes(1)
    pr = cProfile.Profile()
    pr.enable()
    await day.minutes(10)
    pr.disable()
    pstats.Stats(pr).sort_stats("tottime").print_stats(25)
    await day.owner.stop()
run_async(main())
