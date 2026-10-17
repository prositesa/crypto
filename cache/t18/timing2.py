import time, sys, cProfile, pstats
sys.path.insert(0, ".")
sys.path.insert(0, "src")
from tests.integration.marketdata.matrix import run_case, CASES
t=time.perf_counter()
run_case("drop/NVDAUSDT")
print("first case", time.perf_counter()-t)
tot=time.perf_counter()
for c in CASES:
    t=time.perf_counter()
    run_case(c.key)
    print(c.key, round(time.perf_counter()-t,2), c.until_ms)
print("all", time.perf_counter()-tot)
