"""Require test-only follow-up controls against the exact reviewed TLS43 source."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

C = Path("C:/Users/NSDAA/CRYPTO")
W = C / ".claude/worktrees/p6-activation-pipeline-01a20b61"
HEAD = "35e2b748dc7edee8b90823c2582d072cec76b3c2"
O = C / ".cache/integration/p6-activation-pipeline-01a20b61/tls-followup-baseline-v1"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--head", required=True)
    args = parser.parse_args()
    if args.repo.resolve() != W.resolve() or args.head != HEAD:
        raise RuntimeError("Wrong reviewed source")
    def git(*args):
        return subprocess.run(["git", "-C", str(W), *args], check=True, capture_output=True,
                              env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"}).stdout
    if git("rev-parse", "HEAD").decode().strip() != HEAD:
        raise RuntimeError("HEAD moved")
    if git("diff", "HEAD", "--name-only", "--", "src", "deploy", "scripts"):
        raise RuntimeError("A causal baseline cannot change product source")
    allowed = {"tests/unit/deploy/test_sbox_release.py", "tests/unit/deploy/test_sbox_tls_control.py",
               "docs/HANDOFF.md", "docs/spec/mistakes-ledger.md"}
    changed = set(git("diff", "HEAD", "--name-only", "-z").decode().split("\0")) - {""}
    if not changed.issubset(allowed):
        raise RuntimeError("Unowned follow-up changes")
    result = {"status": "TEST_ONLY_TLS43_FOLLOWUP_BASELINE", "head": HEAD,
              "product_tree_oids": {name: git("rev-parse", HEAD + ":" + name).decode().strip() for name in ("src", "deploy", "scripts")},
              "test_hashes": {name: hashlib.sha256((W / name).read_bytes()).hexdigest() for name in allowed if name.endswith(".py")},
              "runtime": "UNRUN", "qualifying": False}
    O.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(result, indent=2, sort_keys=True) + "\n").encode()
    out = O / "source-proof.json"
    if out.exists() and out.read_bytes() != raw:
        raise RuntimeError("Preserve earlier baseline")
    if not out.exists():
        out.write_bytes(raw)
    print(json.dumps({"status": result["status"], "sha256": hashlib.sha256(raw).hexdigest()}))


if __name__ == "__main__":
    main()
