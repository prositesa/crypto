"""H6 r2: pool use of a 6-symbol watch set (the size of the default reference set) after 30 s."""
from simcore import S, Sim, run_async, WATCH


async def go():
    sim = Sim(history=True)
    async with sim.rig.hub:
        await sim.seconds(30)
        at30 = sim.budget.snapshot().own_in_window
        await sim.seconds(60)
    return sim, at30

sim, at30 = run_async(go())
print("watch set:", WATCH)
print("own weight in the 60 s window at t=30 s:", at30, f"= {at30 * 100 / 2400:.1f}% of 2400")
print("peak:", sim.report("x")["sliding_60s_peak"], sim.report("x")["weight_by_kind"])
