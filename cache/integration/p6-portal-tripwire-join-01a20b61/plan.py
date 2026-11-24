"""Run the full official static pre-gate and retain its exact affected test plan."""

import hashlib
import json
from pathlib import Path
import subprocess

CANON = Path("C:/Users/NSDAA/CRYPTO")
REPO = CANON / ".claude/worktrees/p6-portal-01a20b61"
ROOT = CANON / ".cache/integration/p6-portal-tripwire-join-01a20b61"
OUT = ROOT / "official-pregate"
OUT.mkdir(exist_ok=False)

def git(*args):
    return subprocess.run(["git", "-C", str(REPO), *args], capture_output=True, check=True).stdout

head = git("rev-parse", "HEAD").decode().strip()
if head != "09636819fb1562508aa48fabac139c1ea60eb23c" or git("status", "--porcelain", "-z"):
    raise RuntimeError("Expected exact clean source before official planning")
tool = CANON / "_wf/claude-85437152/pregate.py"
argv = ["C:/Python314/python.exe", "-I", str(tool), str(REPO), "--base", "16732e66448214042d1fd4c8aad155b402985760"]
run = subprocess.run(argv, cwd=CANON, capture_output=True, timeout=600)
(OUT / "pregate.stdout.txt").write_bytes(run.stdout)
(OUT / "pregate.stderr.txt").write_bytes(run.stderr)
text = run.stdout.decode("utf-8", errors="replace")
proof = {"head": head, "base": "16732e66448214042d1fd4c8aad155b402985760", "exit": run.returncode, "tool_sha256": hashlib.sha256(tool.read_bytes()).hexdigest(), "source_clean_after": not git("status", "--porcelain", "-z"), "head_after": git("rev-parse", "HEAD").decode().strip(), "linux_product_jobs": 0, "windows_product_tests": False, "status": "OFFICIAL_STATIC_PLAN_ONLY_RUNTIME_UNRUN", "argv": argv}
(OUT / "proof.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
print(json.dumps(proof))
print(text[-18000:])
if run.returncode:
    print(run.stderr.decode("utf-8", errors="replace")[-2000:])
    raise RuntimeError("Preserve official pre-gate refusal/failure before any dependent run")
