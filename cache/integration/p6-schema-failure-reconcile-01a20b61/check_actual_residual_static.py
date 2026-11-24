"""Current tracked-path static proof, with exact candidate matching; no product runtime."""
from pathlib import Path
import hashlib
import json
import subprocess

C = Path("C:/Users/NSDAA/CRYPTO")
R = C / ".claude/worktrees/p6-service-observers-01a20b61"
O = Path(__file__).resolve().parent
output = O / "actual-residual-static"
output.mkdir(exist_ok=False)
proof = json.loads((O / "residual-v2/SOURCE-PROOF.json").read_bytes())
paths = [row["path"] for row in proof["paths"]]
for item in proof["paths"]:
    assert hashlib.sha256((R / item["path"]).read_bytes()).hexdigest() == item["after_sha256"]
assert (R / "tests/unit/service/test_selfcheck.py").read_bytes() == subprocess.check_output(["git", "-C", str(R), "show", "4c2399027f0b965601146b8a547e6bbeddbb40fd:tests/unit/service/test_selfcheck.py"])
rows = []
for name, command in (
    ("ruff", [str(C / ".venv/Scripts/ruff.exe"), "check", "--no-cache", *paths]),
    ("format", [str(C / ".venv/Scripts/ruff.exe"), "format", "--check", *paths]),
    ("mypy", [str(C / ".venv/Scripts/mypy.exe"), "--strict", "--cache-dir", str(output / "mypy"), *paths]),
):
    result = subprocess.run(command, cwd=R, capture_output=True)
    (output / (name + ".stdout")).write_bytes(result.stdout)
    (output / (name + ".stderr")).write_bytes(result.stderr)
    rows.append({"name": name, "argv": command, "exit": result.returncode,
                 "stdout": result.stdout.decode(errors="replace"), "stderr": result.stderr.decode(errors="replace")})
out = {"status": "GREEN" if all(row["exit"] == 0 for row in rows) else "RED", "runtime": "UNRUN",
       "actual_paths_and_sha256": {row["path"]: row["after_sha256"] for row in proof["paths"]}, "direct_selfcheck_tests_byteheld": True, "checks": rows}
(output / "STATIC.json").write_bytes((json.dumps(out, sort_keys=True, indent=2) + "\n").encode())
print(json.dumps(out))
raise SystemExit(0 if out["status"] == "GREEN" else 1)
