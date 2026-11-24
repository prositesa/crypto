"""Focused original activation component controls on exact detached Linux source."""

import json
import os
from pathlib import Path
import subprocess
import sys

C = Path("C:/Users/NSDAA/CRYPTO")
W = C / ".claude/worktrees/p6-activation-pipeline-01a20b61"
HEAD = "f7e33d38ccfdae2ef12a49d930464aa85691e3a7"
LABEL = "DIAG-P6-ACTIVATION-F7E-B"
F = C / ".cache/integration/frozen" / LABEL
REF = "codex/diag-p6-activation-f7e-01a20b61-never-merge"
O = C / ".cache/integration/p6-activation-pipeline-01a20b61/diagnostic-f7e-v1"
ENV = dict(os.environ, GIT_OPTIONAL_LOCKS="0")
PATHS = [
    "tests/safebox/attestd/test_export_owner.py",
    "tests/safebox/attestd/test_root_publish.py",
    "tests/safebox/gate/test_peers.py",
    "tests/unit/deploy/test_safebox_web.py",
    "tests/unit/deploy/test_sbox_release.py",
    "tests/unit/deploy/test_safebox_bootstrap_context.py::test_retained_original_ustar_passes_export_contract_with_exact_manifest_and_lock",
    "tests/unit/deploy/test_safebox_bootstrap_context.py::test_original_release_never_rehashes_missing_or_changed_frozen_members",
    "tests/unit/deploy/test_safebox_bootstrap_context.py::test_unlisted_frozen_bytes_change_source_identity_without_entering_original_archive",
    "tests/unit/deploy/test_safebox_bootstrap_context.py::test_release_manifest_refuses_incomplete_or_ambiguous_export_contract",
    "tests/unit/deploy/test_safebox_bootstrap_context.py::test_release_source_head_requires_exact_frozen_commit",
    "tests/unit/deploy/test_safebox_bootstrap_context.py::test_original_release_member_limit_refuses_before_archive_assembly",
]


def git(*args):
    return subprocess.run(["git", "-C", str(W), *args], check=True, capture_output=True,
                          env=ENV).stdout


if git("rev-parse", "HEAD").decode().strip() != HEAD or git("status", "--porcelain", "--", ".", ":(exclude,glob)**/bootstrap*.toml"):
    raise RuntimeError("Require exact clean source")
if F.exists() or O.exists():
    raise RuntimeError("Preserve earlier diagnostic")
git("push", "origin", f"{HEAD}:refs/heads/{REF}")
tracking = f"refs/remotes/origin/{REF}"
if git("rev-parse", "--verify", tracking).decode().strip() != HEAD:
    raise RuntimeError("Exact saved ref not proved")
git("worktree", "add", "--detach", str(F), HEAD)
git("worktree", "lock", "--reason", f"Codex01a20b61 owned {LABEL}; diagnostic only; archive before removal", str(F))
O.mkdir(parents=True)
proof = {"label": LABEL, "head": HEAD, "frozen": str(F), "saved_tracking_ref": tracking,
         "selectors": PATHS, "target": "x86", "native_jobs": 0,
         "grade": "DIAGNOSTIC_NOT_QUALIFYING",
         "scope": "Real isolated vault/SQLite export sequence, sealed public reply refusal, actual TLS loopback/CA/leaf and original USTAR. Ordinary UID component controls; no native Root, confirmation, production timing/address or whole phase credit."}
(O / "diagnostic-preparation.json").write_bytes((json.dumps(proof, indent=2) + "\n").encode())
print(json.dumps(proof), flush=True)
raise SystemExit(subprocess.run([sys.executable, "-I", str(C / "_wf/claude-85437152/qualify.py"), str(F), LABEL, "--leg", "B", "--target", "x86", "--diagnostic", "--", *PATHS], cwd=C, env=ENV).returncode)
