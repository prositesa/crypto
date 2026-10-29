"""Run every survivor probe (original vs mutant) and write the outputs to one evidence file."""

import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
WT = r"C:\Users\NSDAA\CRYPTO\.claude\worktrees\wf_727bfb2f-74e-3"
PAIRS = [
    ("X05-RECHECK-DRYRUN-ACCEPTED", "x05"), ("P01-COINM-RESTING-ALLOWED", "p01"),
    ("P05-MIN-NOTIONAL-DROPPED", "p05"), ("B04-MIN-NOTIONAL-BOUNDARY", "b04"),
    ("B01-STOP-LIQ-BOUNDARY-BUY", "b01"), ("B02-STOP-LIQ-SELL-SIDE", "b02"),
    ("B03-STOP-CROSSED-SELL-SIDE", "b03"), ("J01-EJ-PREV-HASH-UNCHECKED", "j01"),
    ("B12-EJ-CLIENT-ID-CONFLICT", "b12"), ("R02-RESOLVE-WINDOW-NO-HALT", "r02"),
    ("B07-RESOLVE-WINDOW-BOUNDARY", "b07"), ("R03-TRANSFER-PERMISSION-IGNORED", "r03"),
    ("R04-NONMATCH-NO-NTC", "r04"), ("R05-UNEXPLAINED-POSITION-PROTECTED", "r05"),
    ("B09-REQUIRED-READ-NOT-UNKNOWN", "b09"), ("B11-GUARD-STOP-CANCELLED", "b11"),
    ("V03-NATIVE-EXPIRY-OK", "v03"), ("V02-UNTRUSTED-READ-ASSESSED", "v02"),
    ("B10-STABLE-IGNORES-BOOT", "b10"),
]


def main() -> None:
    out = Path(sys.argv[1])
    lines = []
    for mid, probe in PAIRS:
        done = subprocess.run([sys.executable, "-I", str(HERE / "probe_runner.py"), mid, probe],
                              cwd=WT, capture_output=True, text=True)
        lines.append(f"== {mid} (probe {probe})\n{done.stdout}{done.stderr}")
    out.write_text("".join(lines), encoding="utf-8")
    print(sum(1 for line in "".join(lines).splitlines() if line.startswith("ORIGINAL")), "probes")


if __name__ == "__main__":
    main()
