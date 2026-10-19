"""Summarise the MUTRESULT lines of the batch logs against the batch definitions.

Usage: C:/Python314/python.exe -I summarize.py <logs dir> <all.json> [log names...]
"""

import json
import sys
from pathlib import Path


def main() -> int:
    logs = Path(sys.argv[1])
    spec = {m["id"]: m for m in json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))["mutants"]}
    names = sys.argv[3:] or [p.name for p in sorted(logs.glob("*.log"))]
    results: dict[str, dict] = {}
    for name in names:
        for line in (logs / name).read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("MUTRESULT "):
                item = json.loads(line[len("MUTRESULT ") :])
                results[item["id"]] = item
            elif line.startswith("BASELINE "):
                base = json.loads(line[len("BASELINE ") :])
                print(f"baseline {name}: exit {base['exit']} {base['outcomes']} {base['seconds']} s")
    by_status: dict[str, list[str]] = {}
    for mid, item in results.items():
        by_status.setdefault(item["status"], []).append(mid)
    for status, mids in sorted(by_status.items()):
        print(f"{status}: {len(mids)}")
    print()
    for mid in spec:
        item = results.get(mid)
        if item is None:
            continue
        status = item["status"]
        mark = "" if status == "KILLED" else "  <<<"
        print(f"{mid:5} {status:9} [{spec[mid]['area']}] {spec[mid]['desc']}{mark}")
        if status != "KILLED":
            print(f"      detail: {item.get('detail', '')[:200]}")
    missing = [mid for mid in spec if mid not in results]
    print(f"\nnot run yet: {len(missing)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
