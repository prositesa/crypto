"""H6 r2: a 418 seen by the REST pool; do the stream links keep connecting during the ban?

Cold start (25 watched symbols, no history), at t=60 s the shared WeightBudget records a REST 418
with Retry-After 600 (exactly what ReadClient does on a 418 answer), at t=70 s every connection is
cut (the exchange closes them, or a rotation is due). Count the WebSocket connects in the ban.
"""

from simcore import S, Sim, run_async


async def scenario() -> tuple[Sim, list[str], int]:
    sim = Sim(history=False)
    rig = sim.rig
    async with rig.hub:
        await sim.seconds(60)
        sim.budget.record_throttle(418, 600)
        await sim.seconds(10)
        mark = len(rig.events)
        sim.cut_all()
        await sim.seconds(120)
        connects = [e for e in rig.events[mark:] if e.startswith("connect")]
        snapshot = sim.budget.snapshot()
    return sim, connects, snapshot.banned_until_mono_ns or 0


sim, connects, banned_until = run_async(scenario())
print("ban ends at t =", (banned_until - sim.t0) // S, "s")
print("WebSocket connects in the 120 s after the cut, all inside the REST ban:", len(connects))
for line in connects[:12]:
    print("  ", line)
refused = [((r[0] - sim.t0) // S, r[2]) for r in sim.ledger if not r[4]]
print("REST calls refused locally during the ban:", len(refused), refused[:12])
