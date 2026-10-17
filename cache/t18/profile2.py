import sys, time, cProfile, pstats
sys.path.insert(0, "C:/Users/NSDAA/CRYPTO")
from tests.integration.marketdata import matrix as M
M.matrix_recording("weekend")
t=time.perf_counter()
pr = cProfile.Profile()
pr.enable()
M.run_case("drop/NVDAUSDT")
pr.disable()
print("elapsed", time.perf_counter()-t)
st = pstats.Stats(pr); st.sort_stats("tottime").print_stats(22)
