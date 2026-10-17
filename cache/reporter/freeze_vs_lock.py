"""Compare the installed set of a venv with a lock file (throwaway, .cache)."""

import re
import subprocess
import sys

py, lock = sys.argv[1], sys.argv[2]
pins: dict[str, str] = {}
with open(lock, encoding="utf-8") as handle:
    for line in handle:
        m = re.match(r"^([A-Za-z0-9_.-]+)==([^\s\\]+)", line)
        if m:
            pins[m.group(1).lower().replace("_", "-")] = m.group(2)
out = subprocess.run(
    [py, "-m", "pip", "list", "--format=freeze", "--disable-pip-version-check"],
    capture_output=True,
    text=True,
    encoding="utf-8",
    check=True,
).stdout
inst: dict[str, str] = {}
for line in out.splitlines():
    n, _, v = line.partition("==")
    inst[n.lower().replace("_", "-")] = v
extra = {k: v for k, v in inst.items() if k not in pins}
missing = {k: v for k, v in pins.items() if k not in inst}
diff = {k: (pins[k], inst[k]) for k in pins if k in inst and pins[k] != inst[k]}
print(f"installed={len(inst)} pinned={len(pins)} extra={extra} missing={missing} version_diff={diff}")
