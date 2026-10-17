import time, sys
sys.path.insert(0, ".")
sys.path.insert(0, "src")
t=time.perf_counter()
from tests.integration.marketdata.matrix import matrix_recording, POLICY
from tests.integration.marketdata.replay import Replay
print("import", time.perf_counter()-t)
t=time.perf_counter()
rec = matrix_recording("weekend")
print("recording", time.perf_counter()-t)
for until in (16000, 30000):
    t=time.perf_counter()
    r = Replay(rec, policy_overrides=POLICY, until_ms=until).run()
    print("replay", until, time.perf_counter()-t)
