import sys
sys.path.insert(0, ".")
from tests.integration.marketdata.matrix import run_case
run = run_case("cut/BTCUSD_PERP")
onset = run.fault.facts["onset_ms"]
print("onset", onset)
prev = None
for when, state in run.result.trace.book_states("BTCUSD_PERP", onset - 500):
    if state != prev:
        print(when, state)
        prev = state
d = run.result.diagnostics
print(d.sync)
