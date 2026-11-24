"""Exact clean default-Portal source x86 diagnostic; shared qualifier is unchanged."""
import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

C = Path("C:/Users/NSDAA/CRYPTO")
W = C / ".claude/worktrees/p6-default-portal-ca-01a20b61"
O = C / ".cache/integration/p6-default-portal-ca-01a20b61"
ENV = dict(os.environ, GIT_OPTIONAL_LOCKS="0")


def git(*args):
    return subprocess.run(["git", "-C", str(W), *args], check=True, capture_output=True, env=ENV).stdout


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("config", type=Path)
    args = parser.parse_args()
    if not args.config.resolve().is_relative_to(O.resolve()):
        raise RuntimeError("only owned diagnostic configuration")
    data = json.loads(args.config.read_bytes())
    head, label, ref = data["head"], data["label"], data["ref"]
    if not re.fullmatch(r"[0-9a-f]{40}", head) or not re.fullmatch(r"DIAG-P6-[A-Z0-9-]+", label) or not ref.startswith("codex/diag-p6-"):
        raise RuntimeError("closed diagnostic identity")
    selectors = data["selectors"]
    if not selectors or any(not p.startswith("tests/") or ".." in p.split("/") for p in selectors):
        raise RuntimeError("explicit narrow test selectors required")
    if git("rev-parse", "HEAD").decode().strip() != head or git("status", "--porcelain", "--", ".", ":(exclude,glob)**/bootstrap*.toml"):
        raise RuntimeError("exact clean source required")
    if data.get("same_product_as"):
        for folder in ("src", "deploy", "scripts"):
            if git("rev-parse", head + ":" + folder) != git("rev-parse", data["same_product_as"] + ":" + folder):
                raise RuntimeError("test-only product tree moved")
    frozen = C / ".cache/integration/frozen" / label
    preparation = args.config.parent / "diagnostic-preparation.json"
    if frozen.exists() or preparation.exists():
        raise RuntimeError("preserve prior diagnostic")
    git("push", "origin", f"{head}:refs/heads/{ref}")
    tracking = "refs/remotes/origin/" + ref
    if git("rev-parse", "--verify", tracking).decode().strip() != head:
        raise RuntimeError("saved ref not proved")
    git("worktree", "add", "--detach", str(frozen), head)
    git("worktree", "lock", "--reason", f"Codex01a20b61 owned {label}; diagnostic only; archive before removal", str(frozen))
    proof = {**data, "frozen": str(frozen), "saved_tracking_ref": tracking,
             "target": "x86", "grade": "DIAGNOSTIC_NOT_QUALIFYING", "native_jobs": 0}
    preparation.write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(proof), flush=True)
    raise SystemExit(subprocess.run([sys.executable, "-I", str(C / "_wf/claude-85437152/qualify.py"),
        str(frozen), label, "--leg", "B", "--target", "x86", "--diagnostic", "--", *selectors], cwd=C, env=ENV).returncode)


if __name__ == "__main__":
    main()
