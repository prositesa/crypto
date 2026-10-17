"""Repro: cancelling the owner while `async with hub` is still in __aenter__ leaves the hub running."""
import asyncio
import common
from common import run, other_tasks, describe
from tests.unit.marketdata.hubrig import make_hub

async def main():
    rig = make_hub()
    async def owner():
        async with rig.hub:
            await asyncio.Event().wait()
    t = asyncio.create_task(owner())
    await asyncio.sleep(0)          # the owner is now suspended inside hub.start() (entered.wait())
    t.cancel()
    await asyncio.gather(t, return_exceptions=True)
    print("after the owner was cancelled: running =", rig.hub.running, " live_tasks =", rig.hub.live_tasks)
    # the orphan is alive: give it virtual time, it connects
    await rig.hold(10)
    print("10 virtual seconds later: sessions open =", len(rig.transport.live_sessions), " running =", rig.hub.running)
    await rig.hub.stop()
    print("after an explicit stop(): live_tasks =", rig.hub.live_tasks, " sessions =", len(rig.transport.live_sessions))
run(main())
