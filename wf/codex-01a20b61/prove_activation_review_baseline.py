"""Prove this is a test-only review-causality baseline, without product imports."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

C = Path("C:/Users/NSDAA/CRYPTO")
W = C / ".claude/worktrees/p6-activation-pipeline-01a20b61"
ORIGINAL = "f7e33d38ccfdae2ef12a49d930464aa85691e3a7"
HEADS = {"339db4eb0974be0152f1c0be1b322f4d6f209aab": "v1",
         "39bb443ccf4ad63252c9952081d83e2124771dc7": "v2",
         "6cabefeafa422a295920f36da23dff30d926d461": "v3"}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--head", required=True)
    args = parser.parse_args()
    if args.repo.resolve() != W.resolve() or args.head not in HEADS:
        raise RuntimeError("Wrong owned baseline")
    head = args.head
    output_dir = C / (".cache/integration/p6-activation-pipeline-01a20b61/review-causal-baseline-" + HEADS[head])
    def git(*args):
        return subprocess.run(["git", "-C", str(W), *args], check=True, capture_output=True,
                              env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"}).stdout
    if git("rev-parse", "HEAD").decode().strip() != head:
        raise RuntimeError("HEAD moved")
    trees = {}
    for folder in ("src", "deploy", "scripts"):
        current = git("rev-parse", head + ":" + folder).decode().strip()
        if current != git("rev-parse", ORIGINAL + ":" + folder).decode().strip():
            raise RuntimeError("The baseline changed committed product bytes")
        trees[folder] = current
    if git("diff", "--name-only", "HEAD", "--", "src", "deploy", "scripts"):
        raise RuntimeError("The baseline changed working product bytes")
    path = "tests/unit/deploy/test_sbox_release.py"
    allowed = {path, "docs/HANDOFF.md", "docs/spec/mistakes-ledger.md"}
    changed = set(git("diff", "HEAD", "--name-only", "-z").decode().split("\0")) - {""}
    if not changed.issubset(allowed):
        raise RuntimeError("Unowned baseline changes")
    result = {"status": "TEST_ONLY_CAUSAL_BASELINE", "head": head, "product_same_as": ORIGINAL,
              "product_tree_oids": trees, "test_sha256": hashlib.sha256((W / path).read_bytes()).hexdigest(),
              "runtime": "UNRUN", "qualification": False}
    output_dir.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(result, indent=2, sort_keys=True) + "\n").encode()
    output = output_dir / "source-proof.json"
    if output.exists() and output.read_bytes() != raw:
        raise RuntimeError("Preserve prior baseline proof")
    if not output.exists():
        output.write_bytes(raw)
    print(json.dumps({"status": result["status"], "sha256": hashlib.sha256(raw).hexdigest()}))


if __name__ == "__main__":
    main()
