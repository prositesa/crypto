"""Scratch (H7): a REAL SIGINT (what Ctrl+C raises) during `market watch` on the offline scenario.

Usage: python -X utf8 ctrl_c.py <number of SIGINTs: 1 or 2>
The first SIGINT arrives at beat 12 of a 60 s window; the second (if asked) at beat 13.
"""

import signal
import sys

from tests.unit.ctl.market_support import make_wiring, run_market_ctl

count = int(sys.argv[1])
wiring = make_wiring(sessions=True)


def on_beat(rig: object, beat: int) -> None:
    del rig
    if beat == 12:
        signal.raise_signal(signal.SIGINT)
    if beat == 13 and count >= 2:
        signal.raise_signal(signal.SIGINT)


wiring.on_beat = on_beat
try:
    result = run_market_ctl(["market", "watch", "--seconds", "60", "--interval-s", "5"], wiring)
except BaseException as error:  # noqa: BLE001
    print("ESCAPED THE COMMAND:", type(error).__name__)
    raise
print("exit code:", result.code)
lines = result.stdout.splitlines()
for line in lines[:14]:
    print("out|", line)
print("out| ...")
for line in lines[-12:]:
    print("out|", line)
for line in result.stderr.splitlines():
    print("err|", line)
print("events:", wiring.events)
