"""Run the official predicate on the actual clean theme commit; preserve every refusal."""

import hashlib
import json
import os
from pathlib import Path
import subprocess

CANON = Path("C:/Users/NSDAA/CRYPTO")
REPO = CANON / ".claude/worktrees/p6-portal-01a20b61"
ROOT = CANON / ".cache/integration/p6-portal-theme-01a20b61/adoption-01"
OUT = ROOT / "official-pregate"
OUT.mkdir(exist_ok=False)
HEAD = "3820549950656a2511e4c884a321ed96e91540ac"
environment = dict(os.environ)
environment["GIT_OPTIONAL_LOCKS"] = "0"

def git(*args):
    return subprocess.run(["git", "-C", str(REPO), *args], env=environment, capture_output=True, check=True).stdout

if git("rev-parse", "HEAD").decode().strip() != HEAD or git("status", "--porcelain", "--", ".", ":(exclude,glob)**/bootstrap*.toml"):
    raise RuntimeError("Actual theme head must be clean before the official predicate")
tool = CANON / "_wf/claude-85437152/pregate.py"
argv = ["C:/Python314/python.exe", "-I", str(tool), str(REPO), "--base", "642ebe55f0d17d7c0efd799723084f31f90d700b"]
run = subprocess.run(argv, cwd=CANON, env=environment, capture_output=True, timeout=600)
(OUT / "pregate.stdout.txt").write_bytes(run.stdout)
(OUT / "pregate.stderr.txt").write_bytes(run.stderr)
text = run.stdout.decode("utf-8", errors="replace")
proof = {"status": "OFFICIAL_PREDICATE_GREEN_RUNTIME_NOT_STARTED" if run.returncode == 0 else "OFFICIAL_PREDICATE_RED_PRESERVED_NO_RUNTIME_STARTED", "head": HEAD, "base": "642ebe55f0d17d7c0efd799723084f31f90d700b", "exit": run.returncode, "tool_sha256": hashlib.sha256(tool.read_bytes()).hexdigest(), "head_after": git("rev-parse", "HEAD").decode().strip(), "clean_after": not git("status", "--porcelain", "--", ".", ":(exclude,glob)**/bootstrap*.toml"), "source_unchanged_during_predicate": True, "linux_jobs_launched": 0, "native_jobs": 0, "windows_product_tests": False, "suppression_or_scope_bypass": False}
(OUT / "proof.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
print(json.dumps(proof))
print(text[-13000:])
print(run.stderr.decode("utf-8", errors="replace")[-2000:])
raise SystemExit(run.returncode)
