import sys
from adv.common import *
import adv.hostile as h
caps = [int(x) for x in sys.argv[1:]]
for cap in caps:
    out = run_isolated(lambda: h.s_fragments_endless_small(cap), name=f"frag{cap}")
    print(cap, out.get("result"), "EXC" if out.get("exc") else "", str(out.get("exc", ""))[:200], [w[:80] for w in out.get("warnings", [])][:2])
