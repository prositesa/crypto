"""A1: cancel / stop the supervisor at (nearly) every await, in four phases of its life.

For every phase P (fast-forwarded virtual time) and every step k, a fresh rig is built, the
supervisor started, fast-forwarded to P, then k fine steps (100 ms of virtual time + one loop turn
each, a canary frame pushed every 10 steps), then ONE of three kills:
  stop:    await supervisor.stop()
  owner:   cancel the task that owns `async with supervisor`
  stopper: cancel a task that is inside supervisor.stop() after j extra turns, then stop() again
Afterwards: no live task, no open session, no unretrieved exception, no leaked asyncio task.
"""

import asyncio
import sys

import common  # noqa: F401  (sets sys.path)
from common import LoopWatch, describe, other_tasks, run

import trader.marketdata.link as link_module
from tests.unit.marketdata.hubkit import make_rig
from trader_domain.clock import NS_PER_MS, NS_PER_S

STEP = 100 * NS_PER_MS


def make_fast_rotation_rig():
    saved = link_module.HOUR_NS
    link_module.HOUR_NS = 10 * NS_PER_S  # rotate_after = 23 * 10 s = 230 s (restored below)
    try:
        rig = make_rig(settings_overrides={"rotate_after_h": 23})
    finally:
        link_module.HOUR_NS = saved
    return rig


async def fine_step(rig, i: int) -> None:
    if i % 10 == 0:
        rig.push_canary()
    rig.clock.advance_ns(STEP)
    rig.waiter.release_due()
    await asyncio.sleep(0)


async def forward(rig, seconds: float) -> None:
    remaining = round(seconds * NS_PER_S)
    while remaining > 0:
        rig.push_canary()
        step = min(remaining, 5 * NS_PER_S)
        await rig.driver.advance(step)
        remaining -= step


async def one(phase_s: float, k: int, mode: str, extra: int) -> list[str]:
    watch = LoopWatch()
    watch.install()
    rig = make_fast_rotation_rig()
    rig.carry(["BTCUSDT", "BTCUSD_PERP"])
    problems: list[str] = []
    sup = rig.supervisor
    owner = None
    if mode == "owner":

        async def owner_main() -> None:
            async with sup:
                await asyncio.Event().wait()

        owner = asyncio.create_task(owner_main(), name="owner")
        await asyncio.sleep(0)
    else:
        await sup.start()
    if phase_s:
        await forward(rig, phase_s)
    for i in range(k):
        await fine_step(rig, i)
    if mode == "stop":
        await sup.stop()
    elif mode == "owner":
        assert owner is not None
        owner.cancel()
        try:
            await owner
        except asyncio.CancelledError:
            pass
    elif mode == "stopper":
        stopper = asyncio.create_task(sup.stop(), name="stopper")
        for _ in range(extra):
            await asyncio.sleep(0)
        stopper.cancel()
        try:
            await stopper
        except asyncio.CancelledError:
            pass
        await sup.stop()
    await asyncio.sleep(0)
    if sup.live_tasks:
        problems.append(f"live_tasks={sup.live_tasks}")
    if rig.open_sessions():
        problems.append(f"open_sessions={rig.open_sessions()}")
    left = other_tasks()
    if left:
        problems.append(f"leaked asyncio tasks {describe(left)}")
    if sup.leaked_tasks:
        problems.append(f"leaked_tasks counter={sup.leaked_tasks}")
    if sup.crashes.count:
        problems.append(f"crashes={sup.crashes.count} {sup.crashes.samples}")
    if watch.reports:
        problems.append(f"loop reports {watch.reports[:2]}")
    return problems


async def main() -> int:
    bad = 0
    total = 0
    phases = [0, 3, 14, 226, 232, 240]
    for phase in phases:
        for k in range(0, 160, 1 if phase in (0, 226, 232) else 3):
            for mode, extra in (("stop", 0), ("owner", 0), ("stopper", 0), ("stopper", 1), ("stopper", 3)):
                total += 1
                try:
                    problems = await one(phase, k, mode, extra)
                except Exception as error:  # noqa: BLE001
                    problems = [f"EXC {type(error).__name__}: {error}"]
                if problems:
                    bad += 1
                    print(f"phase={phase} k={k} mode={mode} extra={extra}: {problems}")
                    if bad > 25:
                        print("too many problems, stopping")
                        return 1
    print(f"done: {total} runs, {bad} with problems")
    return 0


if __name__ == "__main__":
    sys.exit(run(main()))
