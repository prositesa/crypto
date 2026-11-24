"""Seven-path read-only CACHE static union; no candidate import/test or tracked write."""

from __future__ import annotations

import ast
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PARENT = ROOT.parent
SHADOW = PARENT / "shadow"
REPO = Path("C:/Users/NSDAA/CRYPTO")
TOOLS = REPO / ".venv/Scripts"
OWN = (
    "scripts/linux_gate.py",
    "tests/unit/scaffold/test_linux_gate_precondition.py",
    "tests/unit/scaffold/test_linux_gate_brain_composed.py",
)
PEER = (
    "scripts/linux_si9_root_control.py",
    "tests/unit/deploy/test_brain_spawn_helper.py",
    "tests/unit/brain/cli_fixtures.py",
    "tests/unit/brain/owned_fault_fixture.py",
)
FILES = {name: ROOT / "source" / name for name in OWN} | {name: SHADOW / name for name in PEER}
before = {name: path.read_bytes() for name, path in FILES.items()}
assert b"def run_brain_composed_fixture(" in before[PEER[0]]
checks = []
for name, raw in before.items():
    ast.parse(raw)
    for command, flags in (("check", ["--output-format", "json"]), ("format", ["--check"])):
        arguments = [str(TOOLS / "ruff.exe"), command, "--stdin-filename", name, *flags, "-"]
        completed = subprocess.run(arguments, input=raw, capture_output=True, cwd=SHADOW)
        checks.append({
            "tool": "ruff-" + command, "path": name, "command": arguments,
            "exit": completed.returncode, "stdout": completed.stdout.decode(),
            "stderr": completed.stderr.decode(),
        })
mypy = [str(TOOLS / "mypy.exe"), "--config-file", "pyproject.toml", "--cache-dir", str(ROOT / "union-mypy-cache")]
for name in OWN[:2]:
    mypy.extend(("--shadow-file", name, str(FILES[name])))
mypy.extend((*PEER, *OWN[:2], str(FILES[OWN[2]])))
completed = subprocess.run(mypy, capture_output=True, cwd=SHADOW)
checks.append({
    "tool": "mypy-strict", "source_files": 7, "command": mypy,
    "exit": completed.returncode, "stdout": completed.stdout.decode(), "stderr": completed.stderr.decode(),
})
after = {name: path.read_bytes() for name, path in FILES.items()}
assert before == after, "candidate CACHE bytes moved during static union"
report = {
    "format": "p7.b6.cache-integrated-seven-static.v1",
    "base": "4c2399027f0b965601146b8a547e6bbeddbb40fd",
    "static_only": True, "product_imports_or_tests_executed": False,
    "tracked_writes": False, "cache_peer_source_before_after_held": True,
    "source": {name: {
        "path": str(FILES[name]), "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw), "ast": "PARSED",
    } for name, raw in before.items()},
    "checks": checks,
    "verdict": "GREEN" if all(row["exit"] == 0 for row in checks) else "RED",
    "qualification": None,
}
out = ROOT / "INTEGRATED_STATIC_SEVEN.json"
out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
print(json.dumps({
    "verdict": report["verdict"], "source_files": len(FILES), "checks": len(checks),
    "mypy": completed.stdout.decode().strip(), "report_sha256": hashlib.sha256(out.read_bytes()).hexdigest(),
}))
assert report["verdict"] == "GREEN"
