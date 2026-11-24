"""One exact test-only baseline for the complete integrated-review finding set."""

import json
import os
from pathlib import Path
import subprocess
import sys

C = Path("C:/Users/NSDAA/CRYPTO")
W = C / ".claude/worktrees/p6-activation-pipeline-01a20b61"
HEAD = "39bb443ccf4ad63252c9952081d83e2124771dc7"
PRIOR = "f7e33d38ccfdae2ef12a49d930464aa85691e3a7"
LABEL = "DIAG-P6-ACT-REVIEW-39B-B"
F = C / ".cache/integration/frozen" / LABEL
REF = "codex/diag-p6-act-review-39b-01a20b61-never-merge"
O = C / ".cache/integration/p6-activation-pipeline-01a20b61/review-causal-baseline-v1"
ENV = dict(os.environ, GIT_OPTIONAL_LOCKS="0")
NAMES = [
    "test_data_unknown_or_live_prior_owner_never_becomes_proven_retirement",
    "test_data_prior_leader_absence_needs_an_empty_complete_group_and_session_view",
    "test_data_remaining_group_session_or_unknown_proc_view_cannot_be_ignored",
    "test_data_prior_owner_grammar_is_checked_before_any_obsolescence_or_proc_lookup",
    "test_data_valid_different_boot_owner_is_obsolete_without_adopting_its_pid",
    "test_data_partial_fork_group_stays_owned_until_its_retirement_is_proven",
    "test_data_partial_web_fork_remains_reachable_from_activation_after_uncertain_cleanup",
    "test_actual_same_uid_socket_path_replacement_cannot_report_local_listener_health",
    "test_image_pin_matches_the_actual_current_shipped_kernel_bytes",
    "test_data_connected_peer_never_sends_after_absolute_deadline_or_cancel",
]
PATHS = ["tests/unit/deploy/test_sbox_release.py::" + name for name in NAMES]


def git(*args):
    return subprocess.run(["git", "-C", str(W), *args], check=True, capture_output=True,
                          env=ENV).stdout


if git("rev-parse", "HEAD").decode().strip() != HEAD or git("status", "--porcelain", "--", ".", ":(exclude,glob)**/bootstrap*.toml"):
    raise RuntimeError("Require exact clean causal source")
for folder in ("src", "deploy", "scripts"):
    if git("rev-parse", HEAD + ":" + folder) != git("rev-parse", PRIOR + ":" + folder):
        raise RuntimeError("Test-only baseline changed product source")
if F.exists() or (O / "diagnostic-preparation.json").exists():
    raise RuntimeError("Preserve earlier baseline")
git("push", "origin", f"{HEAD}:refs/heads/{REF}")
tracking = f"refs/remotes/origin/{REF}"
if git("rev-parse", "--verify", tracking).decode().strip() != HEAD:
    raise RuntimeError("Saved exact source not proved")
git("worktree", "add", "--detach", str(F), HEAD)
git("worktree", "lock", "--reason", f"Codex01a20b61 owned {LABEL}; diagnostic only; archive before removal", str(F))
proof = {"label": LABEL, "head": HEAD, "frozen": str(F), "saved_tracking_ref": tracking,
         "selectors": PATHS, "target": "x86", "native_jobs": 0,
         "grade": "DIAGNOSTIC_NOT_QUALIFYING", "production_source_unchanged_from": PRIOR,
         "scope": "Complete source-review causal batch: declared persisted/proc/partial-fork/UID metadata and real AF_UNIX path/bytes/SCM_RIGHTS; no native Root, activation, production timing or phase acceptance."}
(O / "diagnostic-preparation.json").write_bytes((json.dumps(proof, indent=2) + "\n").encode())
print(json.dumps(proof), flush=True)
raise SystemExit(subprocess.run([sys.executable, "-I", str(C / "_wf/claude-85437152/qualify.py"), str(F), LABEL, "--leg", "B", "--target", "x86", "--diagnostic", "--", *PATHS], cwd=C, env=ENV).returncode)
