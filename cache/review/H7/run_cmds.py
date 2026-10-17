"""Scratch (H7): run every market command on the scenario wiring (offline, synthetic exchange values).

Usage: python -X utf8 run_cmds.py <label> <argv words...>
Prints the exit code and the output with line numbers and the longest line.
"""

import sys

from tests.unit.ctl.market_support import make_wiring, run_market_ctl

label = sys.argv[1]
argv = sys.argv[2:]
full = label.startswith("full")
wiring = make_wiring(sessions=True, universe=None) if full else make_wiring(sessions=True)
result = run_market_ctl(argv, wiring)
print(f"### {label}: {' '.join(argv)}  exit={result.code}")
print("--- stdout")
for number, line in enumerate(result.stdout.splitlines(), 1):
    print(f"{number:3d}| {line}")
print("--- stderr")
for line in result.stderr.splitlines():
    print(f"   | {line}")
longest = max((len(line) for line in (result.stdout + result.stderr).splitlines()), default=0)
print(f"--- longest line {longest}; ascii={result.stdout.isascii() and result.stderr.isascii()}")
print(f"--- events: {wiring.events}")
