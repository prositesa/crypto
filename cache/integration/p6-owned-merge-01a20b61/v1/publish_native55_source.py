"""Return clean committed source and an unlaunched exact official qualification recipe."""

import hashlib
import json
from pathlib import Path
import subprocess


CANON = Path("C:/Users/NSDAA/CRYPTO")
REPO = CANON / ".claude/worktrees/p6-version-01a20b61"
ROOT = CANON / ".cache/integration/p6-version-simplify-01a20b61/native55-adoption-20261124"
HEAD = "9ada5008ac5024f96bc3654c92333e44ee00a881"
BASE = "a47b74d2e35fc4abdf9883c0476e58a022c449ee"
CLAIM = "7665e08ca8854fb9e91fc37195b4f0f82d7d062c"


def git(*args):
    return subprocess.run(["git", "-C", str(REPO), *args], check=True, capture_output=True, timeout=60).stdout


if git("rev-parse", "HEAD").decode().strip() != HEAD or git("status", "--porcelain"):
    raise RuntimeError("Return only the exact clean source")
remote = git("ls-remote", "origin", "refs/heads/claude/p6-version").decode().split()[0]
if remote != HEAD:
    raise RuntimeError("Exact remote source not proven")
paths = git("diff", "--name-only", CLAIM, HEAD).decode().splitlines()
expected = {"scripts/linux_gate.py", "scripts/linux_si9_root_control.py", "tests/unit/scaffold/test_linux_gate_precondition.py", "docs/HANDOFF.md", "docs/spec/mistakes-ledger.md"}
if set(paths) != expected:
    raise RuntimeError("Source delta contains an unowned path")
qualifier = CANON / "_wf/claude-85437152/qualify.py"
commands = {}
for leg in ("B", "A"):
    label = f"P6-NATIVE55-9ADA-{leg}"
    if (CANON / ".cache/integration/qualifications" / label).exists() or (CANON / ".cache/integration/receipts" / (label + ".json")).exists() or (CANON / ".cache/integration/frozen" / label).exists():
        raise RuntimeError("Preserve existing label/receipt")
    commands[leg] = ["C:/Python314/python.exe", "-I", str(qualifier), str(REPO), label, "--leg", leg, "--target", "x86", "--base", BASE]
record = {"status": "COMMITTED_CLEAN_PUSHED_SOURCE_REVIEW_ACTIVE_QUALIFICATION_UNRUN", "branch": "claude/p6-version", "head": HEAD, "claim_head": CLAIM, "qualification_base": BASE, "source_files": {path: hashlib.sha256((REPO / path).read_bytes()).hexdigest() for path in paths if path.startswith(("scripts/", "tests/"))}, "preparation_ready_sha256": hashlib.sha256((ROOT / "READY.json").read_bytes()).hexdigest(), "adoption_proof_sha256": hashlib.sha256((ROOT / "adoption-proof.json").read_bytes()).hexdigest(), "official_qualifier_sha256": hashlib.sha256(qualifier.read_bytes()).hexdigest(), "unlaunched_commands": commands, "selectors": "NONE; official pre-gate selects complete affected B and required A", "native": "NONE launched. Future P6 native uses explicit --target test2 only after exact source x86 qualification and Root queue claim; global max2 remains.", "source2_preservation": "R4 exact current VERSION source pins and function delta; no new removed existing function, all original3 precondition rows held; fresh P5 shared working/commit bytes compared and remain untouched in P5 carrier.", "legacy55_limit": "Only the test-only installer component; actual Root release.cli-install channel/default/TLS/listener/IMAGE/phase acceptance remain separate and OPEN.", "held_cleanup": "Old PRE-P6V-4C2-B refusal/frozen remains untouched; no new run/frozen/native resources created.", "owned_merge_packet": {"path": str(CANON / ".cache/integration/p6-owned-merge-01a20b61/v1/DELIVERY.json"), "sha256": "36d6a550a8e04bd83b47852d27fdb1d9fe6c3ac3d57cd775d2a559a1f0b19a1f", "review": "Same integrated reviewer now evaluating actual four-file proposal; no runtime/whole-train claim"}}
target = ROOT / "source-publication.json"
if target.exists():
    raise RuntimeError("Preserve existing publication")
target.write_bytes((json.dumps(record, indent=2) + "\n").encode())
print(json.dumps({"path": str(target), "sha256": hashlib.sha256(target.read_bytes()).hexdigest(), "status": record["status"]}))
