"""Detail of the back-to-back case: admitted weight by kind per 10 s bucket, and link events."""
import sys
from collections import defaultdict

import simcore
from simcore import S, run_async

sys.argv = [sys.argv[0], sys.argv[1], sys.argv[2]]
import consecutive_runs as cr  # noqa: E402  (runs main once; we run our own scenario below)


async def go():
    return await cr.scenario(int(sys.argv[1]), int(sys.argv[2]))


sim = run_async(go())
buckets = defaultdict(lambda: defaultdict(int))
for r in sim.ledger:
    if r[4]:
        buckets[(r[0] - sim.t0) // (10 * S) * 10][r[5]] += r[3]
for b in sorted(buckets):
    print(b, dict(buckets[b]))
depth_syms = defaultdict(int)
for r in sim.ledger:
    pass
print("depth calls per symbol:")
calls = [c for c in sim.rig.rest.calls if c.name == "depth"]
per = defaultdict(list)
for c in calls:
    per[c.argument[1]].append((c.at_mono_ns - sim.t0) // S)
for s in simcore.WATCH:
    print(" ", s, per.get(s))
print("events:", [e for e in sim.rig.events if "open" in e or "close" in e][:40])
