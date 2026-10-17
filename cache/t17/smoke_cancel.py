"""Scratch: simulate Ctrl+C during market watch."""

import sys

sys.path.insert(0, "C:/Users/NSDAA/CRYPTO")
sys.path.insert(0, "C:/Users/NSDAA/CRYPTO/src")

from tests.unit.ctl.market_support import make_wiring, run_market_ctl  # noqa: E402

beat = int(sys.argv[1])
wiring = make_wiring(sessions=True)
wiring.cancel_at_beat = beat
result = run_market_ctl(["market", "watch", "--seconds", "600", "--interval-s", "5", "--symbols", "BTCUSDT"], wiring)
print(result.stdout[:3000])
print("--- stderr ---")
print(result.stderr)
print("--- exit", result.code, "hub running", wiring.rig.hub.running, "tasks", wiring.rig.hub.live_tasks, "sessions", wiring.rig.transport.live_sessions)
