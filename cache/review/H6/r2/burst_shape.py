"""H6 r2: the shape of the bootstrap pace on a cold start (25 symbols): weight per 5 s."""
from collections import defaultdict
from simcore import S, Sim, run_async


async def go():
    sim = Sim(history=True)
    async with sim.rig.hub:
        await sim.seconds(80)
    return sim

sim = run_async(go())
buckets = defaultdict(lambda: defaultdict(int))
for r in sim.ledger:
    if r[4]:
        buckets[(r[0] - sim.t0) // (5 * S) * 5][r[5]] += r[3]
for b in sorted(buckets):
    print(f"t={b:3d}-{b+5:3d}s", dict(buckets[b]))
