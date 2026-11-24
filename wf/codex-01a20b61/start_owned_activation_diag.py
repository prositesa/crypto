"""Freeze, save and dispatch an owned explicitly non-qualifying x86 diagnostic."""

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys

C = Path("C:/Users/NSDAA/CRYPTO")
W = C / ".claude/worktrees/p6-activation-pipeline-01a20b61"
ROOT = C / ".cache/integration/p6-activation-pipeline-01a20b61"
ENV = dict(os.environ, GIT_OPTIONAL_LOCKS="0")


def git(*args):
    return subprocess.run(["git", "-C", str(W), *args], check=True, capture_output=True,
                          env=ENV).stdout


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("config", type=Path)
    args = parser.parse_args()
    if not args.config.resolve().is_relative_to(ROOT.resolve()):
        raise RuntimeError("Expected owned configuration")
    data = json.loads(args.config.read_bytes())
    head, label, ref = data["head"], data["label"], data["ref"]
    if not re.fullmatch(r"[0-9a-f]{40}", head) or not re.fullmatch(r"DIAG-P6-[A-Z0-9-]+", label) or not ref.startswith("codex/diag-p6-"):
        raise RuntimeError("Unexpected owned source/label/ref")
    selectors = data["selectors"]
    if not selectors or any(not p.startswith("tests/") or ".." in p.split("/") for p in selectors):
        raise RuntimeError("Expected explicit narrow tests")
    if git("rev-parse", "HEAD").decode().strip() != head or git("status", "--porcelain", "--", ".", ":(exclude,glob)**/bootstrap*.toml"):
        raise RuntimeError("Require exact clean source")
    if data.get("same_product_as"):
        for folder in ("src", "deploy", "scripts"):
            if git("rev-parse", head + ":" + folder) != git("rev-parse", data["same_product_as"] + ":" + folder):
                raise RuntimeError("Test-only product source changed")
    frozen = C / ".cache/integration/frozen" / label
    preparation = args.config.parent / "diagnostic-preparation.json"
    if frozen.exists() or preparation.exists():
        raise RuntimeError("Preserve earlier diagnostic")
    git("push", "origin", f"{head}:refs/heads/{ref}")
    tracking = "refs/remotes/origin/" + ref
    if git("rev-parse", "--verify", tracking).decode().strip() != head:
        raise RuntimeError("Saved exact ref not proved")
    git("worktree", "add", "--detach", str(frozen), head)
    git("worktree", "lock", "--reason", f"Codex01a20b61 owned {label}; diagnostic only; archive before removal", str(frozen))
    proof = {**data, "frozen": str(frozen), "saved_tracking_ref": tracking,
             "target": "x86", "grade": "DIAGNOSTIC_NOT_QUALIFYING", "native_jobs": 0}
    preparation.write_bytes((json.dumps(proof, indent=2) + "\n").encode())
    print(json.dumps(proof), flush=True)
    raise SystemExit(subprocess.run([sys.executable, "-I", str(C / "_wf/claude-85437152/qualify.py"), str(frozen), label, "--leg", "B", "--target", "x86", "--diagnostic", "--", *selectors], cwd=C, env=ENV).returncode)


if __name__ == "__main__":
    main()
