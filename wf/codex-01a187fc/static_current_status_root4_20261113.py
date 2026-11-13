"""Format/check only the four claimed Root source files; retain every result."""
from pathlib import Path
import ast
import hashlib
import json
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-current-status-startup"
E = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/root-static-001"
names = [
    "src/trader/sys/service/server.py",
    "src/trader/sys/service/brain.py",
    "deploy/router/brain_account_homes.py",
    "tests/unit/deploy/test_brain_current_status_root.py",
]
tool = R / ".venv/Scripts/ruff.exe"
assert tool.is_file() and not E.exists()
before = {n: (W / n).read_bytes() for n in names}
for n, raw in before.items():
    ast.parse(raw.decode("utf-8"), filename=n)
E.mkdir()
for n, raw in before.items():
    (E / (Path(n).stem + ".before.py")).write_bytes(raw)
results = []
for args in [["format", *names], ["check", "--no-cache", *names], ["format", "--check", *names]]:
    run = subprocess.run([str(tool), *args], cwd=W, capture_output=True)
    i = len(results)
    (E / f"{i}.stdout.log").write_bytes(run.stdout)
    (E / f"{i}.stderr.log").write_bytes(run.stderr)
    results.append({"command": [str(tool), *args], "exit": run.returncode})
    if run.returncode:
        break
after = {n: (W / n).read_bytes() for n in names}
assert all(ast.dump(ast.parse(before[n].decode("utf-8")), include_attributes=False)
           == ast.dump(ast.parse(after[n].decode("utf-8")), include_attributes=False) for n in names)
result = {
    "scope": "HOST_STATIC_SOURCE_ONLY_NO_PRODUCT_IMPORT_EXECUTION_OR_ACCEPTANCE",
    "paths": {n: {"before_sha256": hashlib.sha256(before[n]).hexdigest(),
                  "after_sha256": hashlib.sha256(after[n]).hexdigest(),
                  "format_only_AST_exact": True} for n in names},
    "results": results, "exit": next((r["exit"] for r in results if r["exit"]), 0),
}
(E / "RESULT.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps(result))
raise SystemExit(result["exit"])
