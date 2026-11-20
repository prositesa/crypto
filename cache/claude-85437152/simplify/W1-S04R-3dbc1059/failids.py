"""Extract FAILED/ERROR ids from linux_gate receipt stdout files and compare them."""

import json
import re
import sys
from pathlib import Path

RECEIPTS = Path(r"C:/Users/NSDAA/CRYPTO/.cache/integration/receipts")
PAT = re.compile(r"^(FAILED|ERROR) (\S+)")


def ids(label: str) -> dict[str, str]:
    out: dict[str, str] = {}
    text = (RECEIPTS / f"{label}.stdout.txt").read_text(encoding="utf-8", errors="replace")
    for line in text.splitlines():
        m = PAT.match(line)
        if m:
            rest = line[m.end() :].strip()
            out[m.group(2)] = m.group(1) + " " + rest[:200]
    return out


def files_of(label: str) -> list[str]:
    d = json.loads((RECEIPTS / f"{label}.json").read_text(encoding="utf-8"))
    cmd = d["command"]
    return [a for a in cmd[cmd.index("--") + 1 :] if not a.startswith("-")]


def covered(test_id: str, files: list[str]) -> bool:
    path = test_id.split("::")[0]
    for f in files:
        fp = f.split("::")[0]
        if "::" in f:
            if test_id == f or test_id.startswith(f + "["):
                return True
        elif path == fp or path.startswith(fp.rstrip("/") + "/"):
            return True
    return False


def main() -> None:
    new = sys.argv[1]
    bases = sys.argv[2:]
    cur = ids(new)
    print(f"{new}: {len(cur)} failed/error ids")
    base_ids = {b: ids(b) for b in bases}
    base_files = {b: files_of(b) for b in bases}
    for tid, why in sorted(cur.items()):
        red_in = [b for b in bases if tid in base_ids[b]]
        cov = [b for b in bases if covered(tid, base_files[b])]
        if red_in:
            tag = "INHERITED " + ",".join(red_in)
        elif cov:
            tag = "NEW (GREEN in " + ",".join(cov) + ")"
        else:
            tag = "UNCOVERED by baselines"
        print(f"- {tid}\n    {tag}\n    {why}")


if __name__ == "__main__":
    main()
