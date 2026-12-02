"""Static-only receipts; compile the native child without executing it."""

import ast
import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

root = Path("C:/Users/NSDAA/.codex/worktrees/phase19-market-custody/CRYPTO")
out = Path(__file__).parent
paths = ("src/trader/store/market_recovery.py", "tests/unit/store/test_market_staging_custody.py")
ruff = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe"
checks = []
for label, args in (
    ("ruff", [ruff, "check", "--no-cache", *paths]),
    ("ruff-format", [ruff, "format", "--check", "--no-cache", *paths]),
    ("mypy", ["C:/Users/NSDAA/CRYPTO/.venv/Scripts/mypy.exe", "--strict", "--follow-imports=silent", "--no-incremental", "--cache-dir", str(out / "mypy-cache"), *paths]),
    ("diff-check", ["git", "diff", "--check"]),
):
    result = subprocess.run(args, cwd=root, capture_output=True, text=True)
    checks.append({"label": label, "command": args, "exit_code": result.returncode,
                   "stdout": result.stdout, "stderr": result.stderr})
    (out / f"{label}.log").write_text(result.stdout + result.stderr, encoding="utf-8")
pins = []
embedded = []
for path in paths:
    data = (root / path).read_bytes()
    source = data.decode("utf-8")
    tree = ast.parse(source, filename=path)
    compile(source, path, "exec")
    pins.append({"path": path, "sha256": hashlib.sha256(data).hexdigest(),
                 "ast": "PASS", "compile": "PASS"})
    for node in tree.body:
        if (isinstance(node, ast.Assign) and any(isinstance(target, ast.Name)
                and target.id == "_CUSTODY_CHILD" for target in node.targets)):
            child = ast.literal_eval(node.value)
            compile(child, "market-staging-custody-child", "exec")
            embedded.append({"name": "_CUSTODY_CHILD", "compile": "PASS",
                             "sha256": hashlib.sha256(child.encode("utf-8")).hexdigest()})
assert len(embedded) == 1
receipt = {"utc": datetime.now(timezone.utc).isoformat(), "root": str(root),
           "base_head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip(),
           "frozen_source": "b20f948238150f41e1216b088764c8f6a6f65ca7",
           "ordinary_control_predecessor": "110f2f2260",
           "scope": list(paths), "pins": pins, "checks": checks, "embedded": embedded,
           "tests": "UNRUN: Windows static-only; no pytest, child process, Linux, SSH, or sync invoked",
           "qualification": "Leaf source integration only; no service/S11/PAPER proof or ActorRoot adoption"}
(out / "static.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
print(json.dumps(receipt))
raise SystemExit(0 if all(row["exit_code"] == 0 for row in checks) else 1)
