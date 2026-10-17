"""Repro: a keeper read cancelled before its first step is never handed back to the store."""
import asyncio
import common
from common import run
from tests.unit.marketdata.test_candle_keeper import make_world, Q, MINUTE, MS, S

async def main():
    world = make_world()
    store = world.rig.store
    await world.minute(Q + MINUTE * 3, skip=True)   # a minute closes and its message never comes
    await world.at(Q + MINUTE * 3 + MINUTE + 12_000) # 12 s after the close: the overdue look-up is due
    now = world.rig.clock.monotonic_ns()
    world.keeper.step(now)                           # the keeper creates the read task(s)
    print("after step: in_flight =", store.in_flight(), " keeper tasks =", world.keeper.live_tasks)
    await world.keeper._end_tasks()                  # what run() does when it is cancelled right now
    print("after cancel before the first step: in_flight =", store.in_flight(), " (expected 0)")
    # how long until the store lets the same read go again?
    for t in (1, 30, 60, 119, 121):
        await world.driver.advance(1 * S if t == 1 else (t - prev) * S)
        prev = t
        tasks = store.poll(world.rig.clock.monotonic_ns(), 4)
        print(f"  +{t:3d}s: poll gives {len(tasks)} task(s), in_flight = {store.in_flight()}")
        for task in tasks:
            store.abandon(task)
prev = 1
run(main())
