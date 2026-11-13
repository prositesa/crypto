"""Check Root's four files against the actual completed production dependencies."""
from pathlib import Path
import hashlib
import json
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-current-status-startup"
E = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/root-static-002-complete-source"
names = [
    "src/trader/sys/service/server.py", "src/trader/sys/service/brain.py",
    "deploy/router/brain_account_homes.py", "tests/unit/deploy/test_brain_current_status_root.py",
    "tests/safebox/attestd/test_current_account_status_protocol.py",
]
assert not E.exists()
E.mkdir()
sha = lambda raw: hashlib.sha256(raw).hexdigest()
before = {n: sha((W / n).read_bytes()) for n in names}
commands = [
    [str(R / ".venv/Scripts/ruff.exe"), "check", "--no-cache", *names],
    [str(R / ".venv/Scripts/ruff.exe"), "format", "--check", *names],
    [str(R / ".venv/Scripts/mypy.exe"), "--strict", "--cache-dir", str(E / "mypy"), *names],
]
results = []
for i, command in enumerate(commands):
    result = subprocess.run(command, cwd=W, capture_output=True)
    (E / f"{i}.stdout.log").write_bytes(result.stdout)
    (E / f"{i}.stderr.log").write_bytes(result.stderr)
    results.append({"command": command, "exit": result.returncode})
    if result.returncode:
        break
after = {n: sha((W / n).read_bytes()) for n in names}
assert before == after
result = {"scope": "HOST_STATIC_ONLY_NO_PRODUCT_IMPORT_OR_RUNTIME_ACCEPTANCE", "source": before,
          "before_after_identity": True, "results": results,
          "exit": next((r["exit"] for r in results if r["exit"]), 0)}
(E / "RESULT.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps(result))
raise SystemExit(result["exit"])
