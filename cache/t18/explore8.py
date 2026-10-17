import sys
sys.path.insert(0,"C:/Users/NSDAA/CRYPTO")
from tests.integration.marketdata import matrix as M
from tests.integration.marketdata.replay import Replay
from trader_domain.clock import NS_PER_MS
AT, GAP = 25_000, 120_000
rec = M.matrix_recording("weekend").paused(AT, GAP)
replay = Replay(rec, policy_overrides=M.POLICY, until_ms=AT+GAP+25_000)
replay.at(AT, "sleep", lambda rp: rp.rig.clock.step_utc_ns(GAP * NS_PER_MS))
def show(rp):
    hub = rp.rig.hub
    facts = hub._supervisor.link_facts()
    now = rp.rig.clock.monotonic_ns()
    print(rp.now_ms, {k.split('/')[0][0]+k.split('/')[1][0]: (v.phase.value, None if v.last_frame_mono_ns is None else round((now - v.last_frame_mono_ns)/1e9,1), None if v.acked_mono_ns is None else round((now - v.acked_mono_ns)/1e9,1)) for k, v in facts.items()})
for r in range(146000, 172000, 2000):
    replay.at(r, "show", show)
res = replay.run()
