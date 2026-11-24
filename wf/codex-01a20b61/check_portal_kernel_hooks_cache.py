"""Static projection only. Never writes the Root-owned tracked Kernel."""
import json
import os
import subprocess
from pathlib import Path

C = Path("C:/Users/NSDAA/CRYPTO")
W = C / ".claude/worktrees/p6-default-portal-ca-01a20b61"
O = C / ".cache/integration/p6-default-portal-ca-01a20b61/kernel-hooks-v1"
raw = (O / "candidate.py").read_bytes()
results = {}
commands = (
    ("ruff", [str(C / ".venv/Scripts/ruff.exe"), "check", "--stdin-filename", "deploy/router/supervisor.py", "-"], raw),
    ("format", [str(C / ".venv/Scripts/ruff.exe"), "format", "--check", "--stdin-filename", "deploy/router/supervisor.py", "-"], raw),
    ("mypy", [str(C / ".venv/Scripts/mypy.exe"), "--strict", "--shadow-file", "deploy/router/supervisor.py", str(O / "candidate.py"),
              "deploy/router/supervisor.py", "deploy/router/supervisor_image.py", "deploy/router/portal_tls.py"], None),
)
for name, command, payload in commands:
    done = subprocess.run(command, input=payload, cwd=W, capture_output=True, timeout=300,
        env={**os.environ, "MYPY_CACHE_DIR": str(O / "mypy-cache")})
    (O / (name + ".stdout.txt")).write_bytes(done.stdout)
    (O / (name + ".stderr.txt")).write_bytes(done.stderr)
    results[name] = done.returncode
    print(name, done.returncode)
    if done.returncode:
        print(done.stdout.decode(errors="replace")[-16000:])
(O / "static-result.json").write_text(json.dumps({"status": "CACHE_PROJECTION_ONLY", "results": results,
    "tracked_Kernel_writes": 0, "runtime": "UNRUN"}, indent=2) + "\n", encoding="utf-8")
