"""A4: kill the whole hub (jobs, supervisor, snapshots, reconciler, candle keeper) at many steps.

Modes: stop() / cancel the task that owns `async with hub` / cancel a task that is inside stop()
after some turns and stop again. Then: no live task, no session, no loop report, and a restart
(start after stop in the same process) works and stops clean again.
"""

import asyncio
import sys

import common
from common import LoopWatch, describe, other_tasks, run

from tests.unit.marketdata.hubrig import make_hub
from tests.unit.marketdata.test_hub_candles import make_candle_hub
from trader_domain.clock import NS_PER_MS, NS_PER_S

STEP = 100 * NS_PER_MS
WATCH = ["BTCUSDT", "ETHUSDT", "BTCUSD_PERP", "XAUUSDT"]


async def fine_step(rig, i: int) -> None:
    if i % 10 == 0:
        rig.push_beat()
    rig.clock.advance_ns(STEP)
    rig.waiter.release_due()
    await asyncio.sleep(0)


def build(with_candles: bool):
    if with_candles:
        rig, _ = make_candle_hub()
        return rig
    return make_hub()


async def one(with_candles: bool, phase_s: float, k: int, mode: str, extra: int) -> list[str]:
    watch = LoopWatch()
    watch.install()
    rig = build(with_candles)
    hub = rig.hub
    problems: list[str] = []
    owner = None
    if mode == "owner":

        async def owner_main() -> None:
            async with hub:
                await asyncio.Event().wait()

        owner = asyncio.create_task(owner_main(), name="owner")
        await asyncio.sleep(0)
    else:
        await hub.start()
    if phase_s:
        await rig.hold(phase_s, step_s=1)
    for i in range(k):
        await fine_step(rig, i)
    if mode == "stop":
        await hub.stop()
    elif mode == "owner":
        owner.cancel()
        try:
            await owner
        except asyncio.CancelledError:
            pass
    else:
        stopper = asyncio.create_task(hub.stop(), name="stopper")
        for _ in range(extra):
            await asyncio.sleep(0)
        stopper.cancel()
        try:
            await stopper
        except asyncio.CancelledError:
            pass
        await hub.stop()
    await asyncio.sleep(0)

    def check(tag: str) -> None:
        if hub.live_tasks:
            problems.append(f"{tag}: hub.live_tasks={hub.live_tasks}")
        if rig.transport.live_sessions:
            problems.append(f"{tag}: sessions={len(rig.transport.live_sessions)}")
        left = other_tasks()
        if left:
            problems.append(f"{tag}: leaked tasks {describe(left)}")
        if hub.leaked_tasks:
            problems.append(f"{tag}: leaked_tasks={hub.leaked_tasks}")
        d = hub.diagnostics()
        if d.crash_count:
            problems.append(f"{tag}: crashes {d.crash_count} {d.crash_samples}")
        if watch.reports:
            problems.append(f"{tag}: loop reports {watch.reports[:2]}")

    check("after kill")
    # start after stop works, then stops clean again
    await hub.start()
    await rig.hold(6, step_s=1)
    if not hub.running:
        problems.append("restart: not running")
    await hub.stop()
    await asyncio.sleep(0)
    check("after restart+stop")
    return problems


async def main() -> int:
    bad = total = 0
    for with_candles in (False, True):
        for phase in (0, 2, 5, 13, 30):
            for k in range(0, 70, 2 if phase else 1):
                for mode, extra in (("stop", 0), ("owner", 0), ("stopper", 0), ("stopper", 2), ("stopper", 6)):
                    total += 1
                    try:
                        problems = await one(with_candles, phase, k, mode, extra)
                    except Exception as error:  # noqa: BLE001
                        problems = [f"EXC {type(error).__name__}: {error}"]
                    if problems:
                        bad += 1
                        print(f"candles={with_candles} phase={phase} k={k} mode={mode} extra={extra}: {problems}")
                        if bad > 20:
                            return 1
    print(f"done: {total} runs, {bad} with problems")
    return 0


if __name__ == "__main__":
    sys.exit(run(main()))
