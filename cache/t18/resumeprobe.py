import sys
sys.path.insert(0, ".")
from tests.integration.marketdata.matrix import POLICY, matrix_recording
from tests.integration.marketdata.replay import Replay
from tests.integration.marketdata import test_replay_resume as tr
recording = matrix_recording("weekend")
replay = Replay(recording, policy_overrides={**POLICY, "clear_hold_s": 8}, until_ms=38000)
def invalidate(running):
    running.rig.hub.invalidate_all("the PC resumed")
replay.at(25000, "invalidate", invalidate)
for t in (24900, 25500, 26500, 28000, 30000):
    replay.checkpoint(t, f"t{t}")
result = replay.run()
for name, d in result.checkpoints.items():
    print(name, "passes", d.reconcile.passes, "seeded", d.reconcile.seeded, "rows", d.reconcile.rows)
d = result.diagnostics
print("end", d.reconcile.passes, d.reconcile.seeded)
