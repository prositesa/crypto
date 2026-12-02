"""Static-only receipt for the scoped, UNAPPLIED original service/clock offer."""

import ast
import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

root = Path("C:/Users/NSDAA/.codex/worktrees/phase19-power-binding/CRYPTO")
out = Path(__file__).parent
paths = (
    "src/trader_domain/clock.py", "src/trader/sys/service/app.py",
    "src/trader/sys/power/power_start.py", "src/trader/sys/power/runtime.py",
    "tests/unit/service/test_power_records_binding.py",
)
checks = []
for label, args in (
    ("ruff", ["C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe", "check", "--no-cache", *paths]),
    ("ruff-format", ["C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe", "format", "--check", "--no-cache", *paths]),
    ("mypy", ["C:/Users/NSDAA/CRYPTO/.venv/Scripts/mypy.exe", "--strict", "--follow-imports=silent", "--no-incremental", "--cache-dir", str(out / "mypy-cache"), *paths]),
    ("diff-check", ["git", "diff", "--check"]),
):
    result = subprocess.run(args, cwd=root, capture_output=True, text=True)
    checks.append({"label": label, "command": args, "exit_code": result.returncode,
                   "stdout": result.stdout, "stderr": result.stderr})
    (out / f"{label}.log").write_text(result.stdout + result.stderr, encoding="utf-8")
pins = []
for path in paths:
    data = (root / path).read_bytes()
    source = data.decode("utf-8")
    ast.parse(source, filename=path)
    compile(source, path, "exec")
    pins.append({"path": path, "sha256": hashlib.sha256(data).hexdigest(),
                 "ast": "PASS", "compile": "PASS"})
receiver_pins = []
for path in paths[:2]:
    blobs = [subprocess.check_output(["git", "rev-parse", commit + ":" + path],
                                    cwd=root, text=True).strip()
             for commit in ("4c75e84196bd74f1d75e2e1f2014fab8ab59816f", "4538ffb75")]
    assert blobs[0] == blobs[1]
    receiver_pins.append({"path": path, "receiver_blob": blobs[0],
                          "ordinary_prerequisite_blob": blobs[1], "unchanged_before_patch": True})
receipt = {"utc": datetime.now(timezone.utc).isoformat(), "root": str(root),
           "base_head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip(),
           "receiver": "4c75e84196bd74f1d75e2e1f2014fab8ab59816f",
           "prerequisites": ["153c49ffa30583e890fec6b676828cec9af9e5c5", "249af0bffd"],
           "receiver_pins": receiver_pins,
           "scope": list(paths), "pins": pins, "checks": checks,
           "test_count_source": 9,
           "tests": "UNRUN: Windows static-only; no pytest, product probe, Linux, native launch, SSH, or sync invoked",
           "qualification": "UNAPPLIED candidate offer; no service/S11/PAPER/FULL acceptance",
           "binding": "PowerRecords.evidence passed through exact ProductionExecutionBootstrap.bind_recovery_power after original Store validation and before market/PAPER"}
(out / "static.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
print(json.dumps(receipt))
raise SystemExit(0 if all(row["exit_code"] == 0 for row in checks) else 1)
