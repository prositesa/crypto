"""Execute the released two-case mode causal test on exact current Linux source."""

import json
import os
from pathlib import Path
import subprocess
import sys

C = Path("C:/Users/NSDAA/CRYPTO")
W = C / ".claude/worktrees/p6-phase-join-01a20b61"
HEAD = "adf1d79d57c4456325b4d75fc44669e63951fe5f"
LABEL = "DIAG-P6-IMAGE-MODE-ADF-B"
F = C / ".cache/integration/frozen" / LABEL
REF = "codex/diag-p6-image-mode-adf-01a20b61-never-merge"
O = C / ".cache/integration/p6-version-simplify-01a20b61/image-homes-mode-adoption-v1"
ENV = dict(os.environ, GIT_OPTIONAL_LOCKS="0")
def git(*a, cwd=W):
    return subprocess.run(["git", "-C", str(cwd), *a], check=True, capture_output=True, env=ENV).stdout
if git("rev-parse", "HEAD").decode().strip() != HEAD or git("status", "--porcelain", "--", ".", ":(exclude)**/bootstrap*.toml"):
    raise RuntimeError("Current clean source changed")
if F.exists() or (O / "diagnostic-preparation.json").exists():
    raise RuntimeError("Preserve prior mode diagnostic")
git("push", "origin", f"{HEAD}:refs/heads/{REF}")
tracking = f"refs/remotes/origin/{REF}"
if git("rev-parse", "--verify", tracking).decode().strip() != HEAD:
    raise RuntimeError("Saved exact source not proved")
git("worktree", "add", "--detach", str(F), HEAD)
git("worktree", "lock", "--reason", f"Codex01a20b61 owned {LABEL}; diagnostic only; archive before removal", str(F))
proof = {"label": LABEL, "head": HEAD, "frozen": str(F), "saved_tracking_ref": tracking,
         "selector": "tests/unit/deploy/test_cli_image_file_modes.py", "target": "x86", "native_jobs": 0,
         "grade": "DIAGNOSTIC_NOT_QUALIFYING", "scope": "Two original IMAGE-reader cases under declared file/target metadata DATA; no native Root/filesystem proof"}
(O / "diagnostic-preparation.json").write_bytes((json.dumps(proof, indent=2) + "\n").encode())
print(json.dumps(proof), flush=True)
raise SystemExit(subprocess.run([sys.executable, "-I", str(C / "_wf/claude-85437152/qualify.py"), str(F), LABEL, "--leg", "B", "--diagnostic", "--", proof["selector"]], cwd=C, env=ENV).returncode)
