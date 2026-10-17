import time, sys, cProfile, pstats
sys.path.insert(0, ".")
sys.path.insert(0, "src")
from tests.integration.marketdata import test_replay_no_flap as nf
t=time.perf_counter()
cProfile.run("nf.shipped()", ".cache/t18/prof.out")
print("shipped", time.perf_counter()-t)
p = pstats.Stats(".cache/t18/prof.out"); p.sort_stats("cumulative").print_stats(28)
