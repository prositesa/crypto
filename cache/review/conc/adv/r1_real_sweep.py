"""R1: the supervisor over REAL websockets sockets (loopback): kill it at many moments.

After each kill: no live supervisor task, no asyncio task left, no transport session, and the
SERVER sees every connection finish (nothing is left half open).
"""

import asyncio
import random
import sys
import time

import common
from common import LoopWatch, describe, other_tasks, run
from realkit import make_real_world

from trader_domain.clock import NS_PER_MS, NS_PER_S

random.seed(7)


async def one(world_kwargs: dict, steps: int, mode: str, jitter_s: float, fast_phase_s: float) -> list[str]:
    watch = LoopWatch()
    watch.install()
    world = await make_real_world(**world_kwargs)
    problems: list[str] = []
    try:
        world.carry(["BTCUSDT", "BTCUSD_PERP"])
        sup = world.supervisor
        owner = None
        if mode == "owner":

            async def owner_main() -> None:
                async with sup:
                    await asyncio.Event().wait()

            owner = asyncio.create_task(owner_main(), name="owner")
            await asyncio.sleep(0)
        else:
            await sup.start()
        if fast_phase_s:
            await world.hold(fast_phase_s)
        for i in range(steps):
            await world.beat()
            await world.driver.advance(250 * NS_PER_MS)
        await asyncio.sleep(jitter_s)
        if mode == "stop":
            await sup.stop()
        elif mode == "owner":
            owner.cancel()
            try:
                await owner
            except asyncio.CancelledError:
                pass
        elif mode == "stopper":
            stopper = asyncio.create_task(sup.stop(), name="stopper")
            await asyncio.sleep(jitter_s / 2)
            stopper.cancel()
            try:
                await stopper
            except asyncio.CancelledError:
                pass
            await sup.stop()
        # give the server loop a moment to observe the ends
        for _ in range(50):
            if world.peers_open() == 0 and world.transport.live_session_count == 0:
                break
            await asyncio.sleep(0.02)
        if sup.live_tasks:
            problems.append(f"live_tasks={sup.live_tasks}")
        if world.transport.live_session_count:
            problems.append(f"transport sessions={world.transport.live_session_count}")
        if world.peers_open():
            problems.append(f"server peers still open={world.peers_open()}")
        if sup.crashes.count:
            problems.append(f"crashes {sup.crashes.samples}")
    finally:
        await world.close()
    left = [t for t in other_tasks()]
    if left:
        problems.append(f"leaked tasks {describe(left)}")
    if watch.reports:
        problems.append(f"loop reports {watch.reports[:2]}")
    return problems


async def main() -> int:
    runs = int(sys.argv[1]) if len(sys.argv) > 1 else 60
    bad = 0
    started = time.time()
    for n in range(runs):
        kwargs = {}
        steps = random.choice([0, 0, 1, 2, 3, 4, 6, 8, 12, 20])
        mode = random.choice(["stop", "owner", "stopper"])
        jitter = random.choice([0, 0.001, 0.005, 0.02, 0.05])
        fast = random.choice([0, 0, 0, 3, 14])
        problems = await one(kwargs, steps, mode, jitter, fast)
        if problems:
            bad += 1
            print(f"run {n}: steps={steps} mode={mode} jitter={jitter} fast={fast}: {problems}")
    print(f"done {runs} runs, {bad} with problems, {time.time()-started:.1f}s")
    return 0


if __name__ == "__main__":
    sys.exit(run(main()))
