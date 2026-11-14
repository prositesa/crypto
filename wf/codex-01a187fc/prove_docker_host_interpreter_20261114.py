"""Paired read-only Docker access proof; never read Docker credential configuration."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
F = R / ".claude/worktrees/p5-native-grant-ah-r17h-a"
N = R / ".cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/work-lifetime-refusal-v1/market-child/expiry-outcome/prewrite-stale-repair-v1/clock-publication-remedy-v1/DIAG-NATIVE-GRANT-AH-R17H-A"
N = Path("\\\\?\\" + str(N))
output = N / "DOCKER_HOST_INTERPRETER_PAIRED_PROOF.json"
assert not output.exists()
query = """import json,subprocess,sys
argv=['docker','image','inspect','--format','{{.Id}}','trader-linux-test:c4c2f8cdce5c']
p=subprocess.run(argv,capture_output=True,text=True,encoding='utf-8',timeout=30)
print(json.dumps({'python_version':list(sys.version_info[:3]),'docker_argv':argv,'exit':p.returncode,'stdout':p.stdout,'stderr':p.stderr}))
"""
environment = dict(os.environ, GIT_OPTIONAL_LOCKS="0")
rows = []
for executable in ("C:/Python314/python.exe", str(R / ".venv/Scripts/python.exe")):
    done = subprocess.run([executable, "-I", "-B", "-X", "utf8", "-c", query], cwd=F, env=environment, check=True, capture_output=True, text=True, encoding="utf-8", timeout=45)
    row = json.loads(done.stdout)
    row["host_interpreter"] = executable
    rows.append(row)
assert rows[0]["docker_argv"] == rows[1]["docker_argv"]
assert rows[0]["exit"] == 0 and rows[0]["stdout"].strip() == "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
assert rows[1]["exit"] == 1 and "permission denied" in rows[1]["stderr"] and "dockerDesktopLinuxEngine" in rows[1]["stderr"]
evidence = {
    "at": datetime.now(timezone.utc).isoformat(),
    "status": "PAIRED_SAME_CWD_ENV_READONLY_IMAGE_INSPECTION_DIFFERENT_HOST_INTERPRETER_ACCESS",
    "cwd": str(F),
    "rows": rows,
    "original_infra": "a17c8615ffa2861dafe2cd8ebce061fb8b5fe57749d33c8df995a219207fbbbd",
    "cause": "The .venv host interpreter cannot access the Docker API. Original _image_exists treats its nonzero as absent image, so it attempts a build and then reports inaccessible global buildx lock. The required C:/Python314 host can inspect the already-existing exact pinned image.",
    "remedy": "Use AGENTS-required C:/Python314/python.exe for stdlib-only host test orchestration; run governed Linux tests inside the same pinned existing image. No source, image recipe, lock, package, gate, builder, global config, ACL, HOME or credentials changes.",
    "not_claimed": "No diagnosis of underlying OS access-policy mechanism, no tests/architecture or hardening pass, no full acceptance.",
}
raw = json.dumps(evidence, indent=2).encode("utf-8") + b"\n"
output.write_bytes(raw)
print("PAIRED_PROOF", hashlib.sha256(raw).hexdigest())
print(json.dumps(rows))
