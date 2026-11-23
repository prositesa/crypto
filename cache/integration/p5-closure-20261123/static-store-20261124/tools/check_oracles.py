import json
import os
import re
import runpy
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / ".cache/static-closure-store"
HELPER = Path("C:/Users/NSDAA/CRYPTO/_wf/claude-85437152/self_oracle_guard.py")
BASE = "64997bf81de1b13a9e3de07577d1ed70be59e366"
guard = runpy.run_path(str(HELPER))
def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=True, env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"}).stdout
def read_module(name):
    base = ROOT / ("src/" if name.startswith(("trader.", "trader_")) else "") / name.replace(".", "/")
    for candidate in (base.with_suffix(".py"), base / "__init__.py"):
        if candidate.is_file():
            return candidate.read_text(encoding="utf-8")
    return None
reports = []
for path in git("diff", "--name-only", "--diff-filter=ACM").splitlines():
    if not path.startswith("tests/") or not path.endswith(".py"):
        continue
    added = set()
    for line in git("diff", "--unified=0", BASE, "--", path).splitlines():
        match = re.match(r"@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@", line)
        if match:
            start, count = int(match[1]), int(match[2] or "1")
            added.update(range(start, start + count))
    findings = guard["findings"]((ROOT / path).read_text(encoding="utf-8"), path, added, read_module)
    reports.append({"path": path, "findings": findings, "added_lines": len(added)})
(EVIDENCE / "oracle-check.json").write_text(json.dumps({"base": BASE, "scope": "changed_owned_tests", "reports": reports}, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"files": len(reports), "red": [row for row in reports if row["findings"]]}, indent=2))
