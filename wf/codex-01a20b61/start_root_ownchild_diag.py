"""Freeze exact committed pure controls; separately retain IMAGE-hook WIP bytes."""
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

C = Path("C:/Users/NSDAA/CRYPTO")
W = C / ".claude/worktrees/p6-default-portal-ca-01a20b61"
O = C / ".cache/integration/p6-default-portal-ca-01a20b61/root-own-child-v1"
HEAD = "42bf4a8c4236a6dded5782b64e77f9368805ce5c"
LABEL = "DIAG-P6-PORTAL-OWNCHILD-42B-B"
REF = "codex/diag-p6-portal-ownchild-42b-b-01a20b61"
ENV = dict(os.environ, GIT_OPTIONAL_LOCKS="0")


def git(*args):
    return subprocess.run(["git", "-C", str(W), *args], check=True, capture_output=True, env=ENV).stdout


def main():
    if git("rev-parse", "HEAD").decode().strip() != HEAD:
        raise RuntimeError("exact committed pure-control head required")
    guard = json.loads((O / "source-guard.json").read_bytes())
    changed = set(git("diff", "HEAD", "--name-only", "-z").decode().split("\0")) - {""}
    if changed != set(guard["held_uncommitted_wip"]) or git("ls-files", "--others", "--exclude-standard", "-z"):
        raise RuntimeError("only declared disjoint IMAGE-hook WIP may remain outside this frozen commit")
    for path, digest in {**guard["source"], **guard["held_uncommitted_wip"]}.items():
        if hashlib.sha256((W / path).read_bytes()).hexdigest() != digest:
            raise RuntimeError("exact checkpoint/WIP input changed: " + path)
    frozen = C / ".cache/integration/frozen" / LABEL
    if frozen.exists() or (O / "diagnostic-preparation.json").exists():
        raise RuntimeError("preserve prior diagnostic")
    git("push", "origin", HEAD + ":refs/heads/" + REF)
    if git("rev-parse", "refs/remotes/origin/" + REF).decode().strip() != HEAD:
        raise RuntimeError("saved exact source ref absent")
    git("worktree", "add", "--detach", str(frozen), HEAD)
    git("worktree", "lock", "--reason", f"Codex01a20b61 owned {LABEL}; diagnostic only; archive before removal", str(frozen))
    proof = {"head": HEAD, "label": LABEL, "ref": REF, "frozen": str(frozen),
        "selectors": ["tests/unit/deploy/test_portal_tls.py"], "grade": "DIAGNOSTIC_NOT_QUALIFYING",
        "target": "x86", "native_jobs": 0, "WIP_bytes_retained_outside_commit": guard["held_uncommitted_wip"]}
    (O / "diagnostic-preparation.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(proof), flush=True)
    raise SystemExit(subprocess.run([sys.executable, "-I", str(C / "_wf/claude-85437152/qualify.py"),
        str(frozen), LABEL, "--leg", "B", "--target", "x86", "--diagnostic", "--", "tests/unit/deploy/test_portal_tls.py"],
        cwd=C, env=ENV).returncode)


if __name__ == "__main__":
    main()
