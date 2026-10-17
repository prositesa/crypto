import asyncio, sys
sys.path.insert(0, ".")
from tests.unit.marketdata.test_clock_sync import make_keeper
from tests.unit.marketdata.hubrig import drive
from tests.unit.marketdata.support import run_async

keeper = make_keeper(round_trip_s=2.5)
async def main():
    start = keeper.world.clock.monotonic_ns()
    task = asyncio.ensure_future(keeper.sync.step(start))
    for i in range(40):
        await keeper.world.driver.seconds(1)
        print(i, task.done(), keeper.calls, keeper.world.waiter.parked)
        if task.done(): break
    print(task.exception() if task.done() else "pending")
run_async(main())
