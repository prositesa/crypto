"""Archive actual mutation evidence, then ordinary removal of only its owned WT."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import zipfile

C = Path("C:/Users/NSDAA/CRYPTO")
W = C / ".claude/worktrees/mut-p6-r8-primary-01a20b61-never-merge"
A = Path(__file__).resolve().parent
FINAL = "362c96824075b95f30d87df8dac787566be18530"
CODE = "809e4576db30b0d7bd1277a5e6bfd682d21a9610"
REF = "refs/heads/codex/mut-p6-r8-primary-01a20b61-never-merge"
LABEL = "MUT-P6-R8-PRIMARY-ORDER-A730-B-20261125"


def git(*args):
    return subprocess.check_output(["git", "-C", str(C), *args])


resolved = W.resolve(strict=True)
workspace = (C / ".claude/worktrees").resolve(strict=True)
assert resolved == W and resolved.parent == workspace
assert resolved.is_relative_to(workspace) and not W.is_symlink() and not W.is_junction()
assert Path(git("-C", str(W), "rev-parse", "--show-toplevel").decode().strip()).resolve() == resolved
assert Path(git("-C", str(W), "rev-parse", "--path-format=absolute", "--git-common-dir").decode().strip()).resolve() == (C / ".git").resolve()
assert git("-C", str(W), "rev-parse", "HEAD").decode().strip() == FINAL
assert not git("-C", str(W), "status", "--porcelain")
assert git("ls-remote", "origin", REF).decode().split()[0] == FINAL
assert git("rev-parse", REF).decode().strip() == FINAL
names = git("diff", "--name-only", CODE, FINAL).decode().splitlines()
assert names == ["docs/HANDOFF.md"]
blocks = git("worktree", "list", "--porcelain").decode().split("\n\n")
own_blocks = [b for b in blocks if b.startswith("worktree ") and Path(b.splitlines()[0].removeprefix("worktree ")).resolve() == resolved]
assert len(own_blocks) == 1 and "branch " + REF in own_blocks[0]
assert "\nlocked" not in own_blocks[0]
assert not any(b.startswith("worktree ") and Path(b.splitlines()[0].removeprefix("worktree ")).resolve() != resolved and Path(b.splitlines()[0].removeprefix("worktree ")).resolve().is_relative_to(resolved) for b in blocks)
for directory, dirs, files in os.walk(W, followlinks=False):
    for name in (*dirs, *files):
        p = Path(directory) / name
        assert not p.is_symlink() and not p.is_junction(), f"Preserve linked nested work: {p}"
        assert name != ".git" or p == W / ".git", f"Preserve nested repository: {p}"
containers = subprocess.check_output(["docker", "ps", "-a", "--filter", "label=trader.linux-gate.label=" + LABEL, "--format", "{{.ID}}"]).decode().splitlines()
assert not containers
raw_archive = C / ".cache/integration/run-logs" / (LABEL + ".zip")
assert hashlib.sha256(raw_archive.read_bytes()).hexdigest() == "14dbac71f9613a26d17a160433be2ac62025a095c68bb26e35b2b928950d1237"
before = {"status": "OWNED_NEVER_MERGE_WORKTREE_REMOVAL_PREFLIGHT_GREEN", "resolved_target": str(resolved), "intended_workspace": str(workspace), "final_head": FINAL, "tested_code_head": CODE, "remote_exact": True, "source_clean": True, "result_commit_docs_only": True, "owned_registration": own_blocks[0], "nested_work_or_links": False, "remaining_owned_containers": containers, "raw_runtime_archive_sha256": hashlib.sha256(raw_archive.read_bytes()).hexdigest(), "command": ["git", "-C", str(C), "worktree", "remove", str(W)], "force_or_manual_recursive_delete": False}
(A / "OWNED-CLEANUP-PREFLIGHT.json").write_text(json.dumps(before, indent=2) + "\n", encoding="utf-8")
members = {p.relative_to(A).as_posix(): p.read_bytes() for p in A.rglob("*") if p.is_file() and "mypy-cache" not in p.parts and p.name not in {"DELIVERY.json", "SOURCE-AND-RUNTIME-EVIDENCE.zip", "OWNED-CLEANUP.json"}}
members["original-diag/" + raw_archive.name] = raw_archive.read_bytes()
archive = A / "SOURCE-AND-RUNTIME-EVIDENCE.zip"
with zipfile.ZipFile(archive, "x", zipfile.ZIP_DEFLATED) as z:
    for name, raw in sorted(members.items()):
        z.writestr(name, raw)
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None and len(z.namelist()) == len(set(z.namelist())) == len(members)
    assert all(z.read(name) == raw for name, raw in members.items())
subprocess.run(before["command"], cwd=C, check=True, capture_output=True)
assert not W.exists()
assert git("rev-parse", REF).decode().strip() == FINAL
assert git("ls-remote", "origin", REF).decode().split()[0] == FINAL
assert not any(b.startswith("worktree ") and Path(b.splitlines()[0].removeprefix("worktree ")).resolve() == resolved for b in git("worktree", "list", "--porcelain").decode().split("\n\n"))
cleanup = {"status": "VERIFIED_OWNED_MUTANT_WORKTREE_REMOVED_BY_ORDINARY_GIT", "worktree_absent": True, "registration_absent": True, "local_remote_NEVER_MERGE_ref_preserved": FINAL, "source_and_runtime_archive_verified_before_removal": True, "no_force_or_shared_cache_delete": True, "official_Gate_owned_containers_absent": True}
(A / "OWNED-CLEANUP.json").write_text(json.dumps(cleanup, indent=2) + "\n", encoding="utf-8")
inspection = json.loads((A / "CAUSAL-INSPECTION.json").read_bytes())
delivery = {"status": "GENUINE_P2_SEMANTIC_MUTATION_OBLIGATION_CLOSED_ACTUAL_KILL_AND_OWNED_CLEANUP", "final_docs_head": FINAL, "tested_code_head": CODE, "never_merge_branch": REF, "base_head": "a7300bcf79398162ae9bd8bac1044736d1ebcb3c", "subject_mutant_sha256": "73dbb78a3b957febda6dea09c99ba5ac76d9e6d8e58b6bf40ed41eb6341224c1", "unchanged_oracle_sha256": "a76126eb4a5edf67b8a61eb4dbb1de84153cbcf25ad68f56c74f321bbb811d7c", "patch_sha256": "6a8e45dfa33b4f9fab14c5fe94a67ba42ebdee652af0d97de1c3b485fc303320", "mutant_outcomes": inspection["outcomes"], "actual_assertion": inspection["failure_assertion"], "raw_diag_archive": inspection["archive"], "raw_diag_archive_sha256": inspection["archive_sha256"], "raw_diag_CRC_unique_members": inspection["CRC_unique_archived_members"], "baseline_healthy11_reused": "exact subject/oracle/63runtime-import files/config-lock proof, no replay", "official99": "Historical cbb scoped receipt only, no current-source relabel", "source_guard_sha256": hashlib.sha256((A / "SOURCE-GUARD.json").read_bytes()).hexdigest(), "causal_inspection_sha256": hashlib.sha256((A / "CAUSAL-INSPECTION.json").read_bytes()).hexdigest(), "metadata_source_runtime_archive": str(archive), "metadata_archive_sha256": hashlib.sha256(archive.read_bytes()).hexdigest(), "metadata_archive_CRC_all_bytes_verified_members": len(members), "cleanup": cleanup, "Root_production_subject_unchanged": "healthy65680 confirmed at actual inspection", "native_UID1101_temporary_post_reap_fullphase_release_deploy": "OPEN", "new_product_source_oracle_edits_native_or_qualification": False}
(A / "DELIVERY.json").write_text(json.dumps(delivery, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"status": delivery["status"], "delivery_sha256": hashlib.sha256((A / "DELIVERY.json").read_bytes()).hexdigest(), "metadata_archive_sha256": delivery["metadata_archive_sha256"], "CRC_members": len(members), "cleanup": cleanup}))
