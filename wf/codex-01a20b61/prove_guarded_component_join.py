"""Prove a bounded ordinary component merge before its checked commit; Git DATA only."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

C = Path("C:/Users/NSDAA/CRYPTO")
PACKETS = {
    "0deb7402e9674979b0cffec2c5c7603ca84ed48b": (
        "tests/unit/ctl/risk_gate_observer.py", "41b3dacdf8e6cdc45a636e91f53864e2557f1ea6c0ecdaea496fd990e16149ba",
        C / ".cache/integration/p6-version-simplify-01a20b61/risk-observer-repair-v1/independent-review.json",
        "450349610e66a29516c57258ca9482eaf9a6d13b7b0ef56695c5b4cc5ae471e7"),
    "f2402b80f09f614f7b59023e8e8e858cf2ea6e44": (
        "scripts/linux_cli_incident_retire.py", "9d66cd9080058bdaad971532f7891b4c36a3938662c49f04125f1b3045bd89c1",
        C / ".cache/integration/p6-cli-disposition-adoption-01a20b61/python-entry-v1/independent-review.json",
        "26d8242c0ac4a840511c74f6f43c5e8eccea6c2f60c9e2b81eb815cad531c2aa"),
}


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True,
                          env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"}).stdout


parser = argparse.ArgumentParser()
parser.add_argument("--repo", type=Path, required=True)
parser.add_argument("--head", required=True)
args = parser.parse_args()
if git(args.repo, "rev-parse", "HEAD").decode().strip() != args.head:
    raise RuntimeError("Source HEAD moved before proof")
incoming = git(args.repo, "rev-parse", "MERGE_HEAD").decode().strip()
path, expected, review, review_sha = PACKETS[incoming]
if hashlib.sha256(review.read_bytes()).hexdigest() != review_sha:
    raise RuntimeError("Need actual exact-component source review")
for raw in ((args.repo / path).read_bytes(), git(args.repo, "show", incoming + ":" + path), git(args.repo, "show", ":" + path)):
    if hashlib.sha256(raw).hexdigest() != expected:
        raise RuntimeError("Actual component merge changed reviewed source")
allowed = {path, "docs/HANDOFF.md", "docs/spec/mistakes-ledger.md"}
changed = set(git(args.repo, "diff", "--cached", "--name-only", args.head).decode().splitlines())
if path not in changed or not changed <= allowed:
    raise RuntimeError("Unexpected component merge paths")
if not set(git(args.repo, "diff", "--name-only").decode().splitlines()) <= allowed:
    raise RuntimeError("Preserve unrelated working paths")
result = {"status": "EXACT_REVIEWED_COMPONENT_JOIN", "prior": args.head, "incoming": incoming,
          "path": path, "source_sha256": expected, "review_sha256": review_sha,
          "other_source_paths_unchanged": True, "runtime_native_or_phase_acceptance": False}
out = C / ".cache/integration/p6-phase-join-01a20b61" / ("component-" + incoming[:12])
out.mkdir(parents=True, exist_ok=True)
dest = out / "SOURCE-PROOF.json"
data = (json.dumps(result, indent=2) + "\n").encode()
if dest.exists() and dest.read_bytes() != data:
    raise RuntimeError("Preserve prior merge source proof")
if not dest.exists():
    dest.write_bytes(data)
print(json.dumps({"status": result["status"], "artifact": str(dest), "sha256": hashlib.sha256(data).hexdigest()}))
