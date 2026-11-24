"""Run the full official static pre-gate and report its actual schema/importer selections."""

import json
from pathlib import Path
import subprocess
import sys


CANON = Path("C:/Users/NSDAA/CRYPTO")
SOURCE = CANON / ".claude/worktrees/p6-core-schema-01a20b61"
OUT = CANON / ".cache/integration/p6-schema-export-01a20b61/pregate-cbc-scope-v1"
OUT.mkdir(exist_ok=False)
argv = [sys.executable, "-I", str(CANON / "_wf/claude-85437152/pregate.py"), str(SOURCE), "--base", "6b09955d0baa8c5b7ca8f21f6a10afcd3f44bc5b"]
with (OUT / "pregate.stdout.txt").open("xb") as stdout, (OUT / "pregate.stderr.txt").open("xb") as stderr:
    child = subprocess.Popen(argv, cwd=CANON, stdout=stdout, stderr=stderr)
    (OUT / "process.json").write_bytes((json.dumps({"pid": child.pid, "terminal": False, "argv": argv}) + "\n").encode())
    code = child.wait()
output = (OUT / "pregate.stdout.txt").read_text(encoding="utf-8", errors="replace")
selected = {}
for line in output.splitlines():
    for marker in ("PREGATE-AFFECTED ", "PREGATE-LEG-A "):
        if line.startswith(marker):
            selected[marker.strip()] = json.loads(line[len(marker):])
result = {"pid": child.pid, "terminal": True, "exit": code, "static_only": True, "product_tests_launched": False, "source": str(SOURCE), "selections": selected}
(OUT / "process.json").write_bytes((json.dumps(result, indent=2) + "\n").encode())
print(json.dumps(result))
if code:
    print(output[-9000:])
    print((OUT / "pregate.stderr.txt").read_text(encoding="utf-8", errors="replace")[-4000:])
raise SystemExit(code)
