"""Summarise mutation logs: one line per mutant (review tool; not part of the tree)."""

import json
import sys
from pathlib import Path

LOGS = Path("C:/Users/NSDAA/CRYPTO/.cache/review-linux/mut-l1l5/logs")


def main() -> int:
    names = sys.argv[1:] or sorted(p.stem for p in LOGS.glob("*.log"))
    for name in names:
        text = (LOGS / f"{name}.log").read_text(encoding="utf-8", errors="replace")
        print(f"== {name}")
        for line in text.splitlines():
            if line.startswith("BASELINE "):
                d = json.loads(line[9:])
                key = json.loads(d["key"])
                print(f"  BASE leg {key['leg']} exit {d['exit']} {d['seconds']}s "
                      f"fail {d['failures'][:3]} {d['outcomes']} :: {key['tests'] or key['cmd']}")
            elif line.startswith("MUTRESULT "):
                d = json.loads(line[10:])
                print(f"  {d['id']:4} {d.get('leg', '-')} {d['status']:9} {d['detail'][:230]}")
                if d["status"] == "SURVIVED" and d.get("tail"):
                    print("       tail: " + d["tail"].splitlines()[-1][:200])
            elif line.startswith("Traceback") or "Error" in line[:40]:
                print("  !! " + line[:200])
    return 0


if __name__ == "__main__":
    sys.exit(main())
