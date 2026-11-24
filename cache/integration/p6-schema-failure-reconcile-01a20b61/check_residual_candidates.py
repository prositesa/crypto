"""Static shadow checks for the finite CACHE residual candidates; no product import."""
from pathlib import Path
import hashlib
import json
import subprocess

C = Path("C:/Users/NSDAA/CRYPTO")
R = C / ".claude/worktrees/p6-service-observers-01a20b61"
O = Path(__file__).resolve().parent / "residual-v1"
proof = json.loads((O / "SOURCE-PROOF.json").read_bytes())
rows = []
for item in proof["paths"]:
    path = item["path"]
    raw = (O / "source" / path).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == item["after_sha256"]
    for kind in ("check", "format"):
        command = [str(C / ".venv/Scripts/ruff.exe"), kind]
        command += ["--no-cache"] if kind == "check" else ["--check"]
        command += ["--stdin-filename", path, "-"]
        result = subprocess.run(command, cwd=R, input=raw, capture_output=True)
        rows.append({"name": Path(path).stem + "-" + kind, "argv": command, "exit": result.returncode,
                     "stdout": result.stdout.decode(errors="replace"), "stderr": result.stderr.decode(errors="replace")})
command = [str(C / ".venv/Scripts/mypy.exe"), "--strict", "--cache-dir", str(O / "mypy")]
for item in proof["paths"]:
    command += ["--shadow-file", item["path"], str(O / "source" / item["path"])]
command += [item["path"] for item in proof["paths"]]
result = subprocess.run(command, cwd=R, capture_output=True)
rows.append({"name": "mypy", "argv": command, "exit": result.returncode,
             "stdout": result.stdout.decode(errors="replace"), "stderr": result.stderr.decode(errors="replace")})
out = {"status": "GREEN" if all(row["exit"] == 0 for row in rows) else "RED", "runtime": "UNRUN", "checks": rows}
destination = O / "STATIC.json"
assert not destination.exists()
destination.write_bytes((json.dumps(out, sort_keys=True, indent=2) + "\n").encode())
print(json.dumps(out))
raise SystemExit(0 if out["status"] == "GREEN" else 1)
