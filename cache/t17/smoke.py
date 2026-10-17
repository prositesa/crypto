"""Scratch: run the new market commands over the fake hub and print their output (not a test)."""

import sys

sys.path.insert(0, "C:/Users/NSDAA/CRYPTO")
sys.path.insert(0, "C:/Users/NSDAA/CRYPTO/src")

from tests.unit.ctl.market_support import make_wiring, run_market_ctl  # noqa: E402

which = sys.argv[1]
args = sys.argv[2:]
sessions = which != "bootstrap"
wiring = make_wiring(sessions=True)
result = run_market_ctl(["market", *args], wiring)
print(result.stdout)
print("--- stderr ---")
print(result.stderr)
print("--- exit", result.code)
