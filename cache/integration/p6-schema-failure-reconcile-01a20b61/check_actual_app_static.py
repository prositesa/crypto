"""Static tools on the current tracked app test; no product runtime imports."""
from pathlib import Path
import hashlib
import json
import subprocess

C = Path("C:/Users/NSDAA/CRYPTO")
R = C / ".claude/worktrees/p6-service-observers-01a20b61"
O = Path(__file__).resolve().parent / "actual-app-static"
O.mkdir(exist_ok=False)
P = "tests/unit/service/test_app.py"
raw = (R / P).read_bytes()
assert hashlib.sha256(raw).hexdigest() == "803d781ba3c541b3fe9c638fa0c66582ff0bf72aa7015c19069d312abfc6c153"
rows = []
for name, command in (
    ("ruff", [str(C / ".venv/Scripts/ruff.exe"), "check", "--no-cache", P]),
    ("format", [str(C / ".venv/Scripts/ruff.exe"), "format", "--check", P]),
    ("mypy", [str(C / ".venv/Scripts/mypy.exe"), "--strict", "--cache-dir", str(O / "mypy"), P]),
):
    result = subprocess.run(command, cwd=R, capture_output=True)
    (O / (name + ".stdout")).write_bytes(result.stdout)
    (O / (name + ".stderr")).write_bytes(result.stderr)
    rows.append({"name": name, "argv": command, "exit": result.returncode,
                 "stdout": result.stdout.decode(errors="replace"), "stderr": result.stderr.decode(errors="replace")})
proof = {"status": "GREEN" if all(row["exit"] == 0 for row in rows) else "RED", "candidate_sha256": hashlib.sha256(raw).hexdigest(), "runtime": "UNRUN", "checks": rows}
(O / "STATIC.json").write_bytes((json.dumps(proof, indent=2, sort_keys=True) + "\n").encode())
print(json.dumps(proof))
raise SystemExit(0 if proof["status"] == "GREEN" else 1)
