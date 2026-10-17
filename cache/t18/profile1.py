import sys, time, cProfile, pstats
sys.path.insert(0, "C:/Users/NSDAA/CRYPTO")
from tests.integration.marketdata.recording import load_recording
from tests.integration.marketdata.replay import Replay
rec = load_recording("weekend")
t=time.perf_counter(); Replay(rec); print("build", round(time.perf_counter()-t,2))
t=time.perf_counter(); r=Replay(rec); print("build2", round(time.perf_counter()-t,2))
pr = cProfile.Profile()
pr.enable()
res = r.run()
pr.disable()
st = pstats.Stats(pr); st.sort_stats("cumulative").print_stats(30)
