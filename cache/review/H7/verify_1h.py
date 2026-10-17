"""Scratch (H7): the section 6 user command `market candles BTCUSDT --tf 1h --limit 100 --verify`.

Offline scenario wiring; the 1m stream pushes every closed minute (as in the T17 tests). Prints the
exit code and the VERIFY / verify-check lines for --tf 1h (the documented user command) and 1m.
"""

import sys

from tests.unit.ctl.market_support import make_wiring, run_market_ctl
from tests.unit.ctl.test_market_candles import stream_the_minutes

for frame in sys.argv[1:]:
    wiring = make_wiring(sessions=True)
    wiring.on_beat = stream_the_minutes(wiring)
    argv = ["market", "candles", "BTCUSDT", "--tf", frame, "--limit", "100", "--verify"]
    result = run_market_ctl(argv, wiring)
    print(f"### {' '.join(argv)} -> exit {result.code}")
    keep = False
    for line in result.stdout.splitlines():
        if line.startswith(("This command", "connections", "VERIFY", "  [UNKNOWN]", "  [FAIL]")):
            keep = True
        elif line.startswith(("  [PASS]", "RESULT", "CHECKS")):
            keep = False
        if keep or line.startswith("        ") and "built" in line:
            print("  |", line)
