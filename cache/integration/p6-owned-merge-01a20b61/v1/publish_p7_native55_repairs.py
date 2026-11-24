"""Publish clean repaired source and a cache-only semantic mode mutant for the shared executor."""

import difflib
import hashlib
import json
from pathlib import Path
import subprocess


CANON = Path("C:/Users/NSDAA/CRYPTO")
REPO = CANON / ".claude/worktrees/p6-version-01a20b61"
ROOT = CANON / ".cache/integration/p6-version-simplify-01a20b61/native55-four-repair-20261124/p7-adoption"
HEAD = "b915742b55ee520225fac79697bbd39e7bc05317"
actual = subprocess.run(["git", "-C", str(REPO), "rev-parse", "HEAD"], check=True, capture_output=True).stdout.decode().strip()
status = subprocess.run(["git", "-C", str(REPO), "status", "--porcelain"], check=True, capture_output=True).stdout
if actual != HEAD or status:
    raise RuntimeError("Expected exact clean repaired source")
remote = subprocess.run(["git", "-C", str(REPO), "ls-remote", "origin", "refs/heads/claude/p6-version"], check=True, capture_output=True).stdout.decode().split()[0]
if remote != HEAD:
    raise RuntimeError("Exact remote head not verified")
ready = json.loads((ROOT / "READY.json").read_text(encoding="utf-8"))
for path, row in ready["rows"].items():
    if hashlib.sha256((REPO / path).read_bytes()).hexdigest() != row["candidate_sha256"]:
        raise RuntimeError("Committed candidate byte mismatch")
path = "scripts/linux_si9_root_control.py"
before = (REPO / path).read_bytes()
anchor = b'    "brain_cli_install.py": 0o644,\n'
if before.count(anchor) != 1:
    raise RuntimeError("Expected the one actual library row")
mutant = before.replace(anchor, b'    "brain_cli_install.py": 0o555,\n', 1)
patch = "".join(difflib.unified_diff(before.decode().splitlines(True), mutant.decode().splitlines(True), fromfile="a/" + path, tofile="b/" + path)).encode()
mutation = ROOT / "semantic-mode-mutant"
mutation.mkdir(exist_ok=False)
(mutation / "wrong-copy-mode.patch").write_bytes(patch)
mutation_record = {"status": "CACHE_ONLY_UNAPPLIED_UNRUN_NO_MUTATION_CREDIT", "base": HEAD, "path": path, "before_sha256": hashlib.sha256(before).hexdigest(), "mutant_sha256": hashlib.sha256(mutant).hexdigest(), "patch_sha256": hashlib.sha256(patch).hexdigest(), "change": "Only the newly required IMAGE installer library row's actual courier mode0644 ->0555; existing source/payloads/tests unchanged", "causal_oracle": "tests/unit/scaffold/test_linux_si9_root_control.py::test_role_library_rows_are_exactly_the_image_library_files_with_their_copy_modes", "independent_expected_value": "Actual existing Dockerfile COPY mode0644; comparison must expose the courier's wrong0555 before accepting layout", "platform": "Linux x86 DIAG only, through the official clean detached locked workflow; no native mutation", "execution_owner": "P7 only after Root coordination and exact-source healthy evidence; no job/branch/frozen resource created here"}
(mutation / "PLAN.json").write_bytes((json.dumps(mutation_record, indent=2) + "\n").encode())
publication = {"status": "COMMITTED_CLEAN_PUSHED_STATIC_GREEN_SOURCE_REVIEW_AND_CHANGED_INPUT_LINUX_PENDING", "source_head": HEAD, "branch": "claude/p6-version", "claim_head": ready["claim_head"], "prior_source": "9ada5008ac5024f96bc3654c92333e44ee00a881", "p7_repair_patch_sha256": ready["p7_patch_sha256"], "p7_exact_files": 4, "fifth_file_extension": "One required-source independent literal for deploy/router/brain_cli_install.py", "source_sha256": {path: row["candidate_sha256"] for path, row in ready["rows"].items()}, "static": "Ruff/format5 and strictMypy5 GREEN; no product imports/tests on Windows", "ready_sha256": hashlib.sha256((ROOT / "READY.json").read_bytes()).hexdigest(), "adoption_proof_sha256": hashlib.sha256((ROOT / "adoption-proof.json").read_bytes()).hexdigest(), "execution_owner": "P7 owns official changed-input qualification; P6 owns actual source and same integrated review", "base_for_changed_scope": "9ada5008ac5024f96bc3654c92333e44ee00a881", "qualification": "Official qualify.py full pre-gate/tool-selected B and required A; no manual selection or duplicate original9ada jobs", "native": "NONE launched; only after exact required x86GREEN and official queue. P6 future native explicitly test; P7 shared component native explicitly its own test2; global max2/no borrowing/no RouterOS acts.", "semantic_mode_mutant_plan_sha256": hashlib.sha256((mutation / "PLAN.json").read_bytes()).hexdigest(), "prior_original_red_evidence": {"A": "dd9ebfff3d40f708deacb853e12aa36e819ff75d74a91c0a3a074b83f7e08fe5", "B": "9d3c27842e3842fab57e0ff92b04ccab1a8c28179ca3437f602564f189f87393"}, "acceptance_limits": "No current native55/runtime/actual Root release.cli-install/default listener/phase/release/deploy acceptance; all prior duties remain OPEN", "our_jobs_launched": 0}
target = ROOT / "source-publication.json"
if target.exists():
    raise RuntimeError("Preserve existing repaired publication")
target.write_bytes((json.dumps(publication, indent=2) + "\n").encode())
print(json.dumps({"publication_sha256": hashlib.sha256(target.read_bytes()).hexdigest(), "mutant_plan_sha256": publication["semantic_mode_mutant_plan_sha256"], "mutant_patch_sha256": mutation_record["patch_sha256"]}))
