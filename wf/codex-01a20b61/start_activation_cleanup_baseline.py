"""Measure cleanup failure ordering before any production repair, on Linux only."""

import json
import os
from pathlib import Path
import subprocess
import sys

C = Path("C:/Users/NSDAA/CRYPTO")
W = C / ".claude/worktrees/p6-activation-pipeline-01a20b61"
HEAD = "339db4eb0974be0152f1c0be1b322f4d6f209aab"
PRIOR = "f7e33d38ccfdae2ef12a49d930464aa85691e3a7"
LABEL = "DIAG-P6-ACT-CLEANUP-339-B"
F = C / ".cache/integration/frozen" / LABEL
REF = "codex/diag-p6-act-cleanup-339-01a20b61-never-merge"
O = C / ".cache/integration/p6-activation-pipeline-01a20b61/cleanup-causal-baseline-v1"
ENV = dict(os.environ, GIT_OPTIONAL_LOCKS="0")
SELECTOR = "tests/unit/deploy/test_sbox_release.py::test_data_activation_primary_survives_each_cleanup_failure_and_all_handlers_restore"


def git(*args):
    return subprocess.run(["git", "-C", str(W), *args], check=True, capture_output=True,
                          env=ENV).stdout


if git("rev-parse", "HEAD").decode().strip() != HEAD or git("status", "--porcelain", "--", ".", ":(exclude,glob)**/bootstrap*.toml"):
    raise RuntimeError("Require exact clean source")
for folder in ("src", "deploy", "scripts"):
    if git("rev-parse", HEAD + ":" + folder) != git("rev-parse", PRIOR + ":" + folder):
        raise RuntimeError("The test-only causal baseline changed production source")
if F.exists() or O.exists():
    raise RuntimeError("Preserve previous baseline")
git("push", "origin", f"{HEAD}:refs/heads/{REF}")
tracking = f"refs/remotes/origin/{REF}"
if git("rev-parse", "--verify", tracking).decode().strip() != HEAD:
    raise RuntimeError("Exact saved ref not proved")
git("worktree", "add", "--detach", str(F), HEAD)
git("worktree", "lock", "--reason", f"Codex01a20b61 owned {LABEL}; diagnostic only; archive before removal", str(F))
O.mkdir(parents=True)
proof = {"label": LABEL, "head": HEAD, "frozen": str(F), "saved_tracking_ref": tracking,
         "selector": SELECTOR, "target": "x86", "native_jobs": 0,
         "grade": "DIAGNOSTIC_NOT_QUALIFYING", "production_source_unchanged_from": PRIOR,
         "scope": "Three explicit lifecycle/UID DATA fault schedules; no native Root admission, child, resources, or phase acceptance."}
(O / "diagnostic-preparation.json").write_bytes((json.dumps(proof, indent=2) + "\n").encode())
print(json.dumps(proof), flush=True)
raise SystemExit(subprocess.run([sys.executable, "-I", str(C / "_wf/claude-85437152/qualify.py"), str(F), LABEL, "--leg", "B", "--target", "x86", "--diagnostic", "--", SELECTOR], cwd=C, env=ENV).returncode)
