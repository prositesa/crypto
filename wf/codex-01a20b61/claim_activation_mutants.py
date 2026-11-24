"""Claim isolated genuine safety mutants; each saved branch is explicitly never-merge."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

C = Path("C:/Users/NSDAA/CRYPTO")
BASE = "3a1850653ae8427754d727727fb45229eefcfbbb"
ROOT = C / ".cache/integration/p6-activation-pipeline-01a20b61/mutants-v1"
KINDS = ("census", "retain", "tls", "web", "foreign", "fd")
ENV = dict(os.environ, GIT_OPTIONAL_LOCKS="0")


def run(args, *, cwd=C):
    return subprocess.run(args, cwd=cwd, check=True, capture_output=True, env=ENV).stdout


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("kinds", nargs="+", choices=KINDS)
    args = parser.parse_args()
    ROOT.mkdir(parents=True, exist_ok=True)
    for kind in args.kinds:
        out = ROOT / kind
        work = C / ".claude/worktrees" / ("p6-mut-act-" + kind + "-01a20b61")
        branch = "codex/mut-p6-act-" + kind + "-01a20b61-never-merge"
        if out.exists() or work.exists():
            raise RuntimeError("Preserve existing mutant namespace")
        existing = subprocess.run(["git", "-C", str(C), "show-ref", "--verify", "--quiet", "refs/heads/" + branch], capture_output=True, env=ENV)
        if existing.returncode != 1:
            raise RuntimeError("Preserve existing or uncertain source ref")
        run(["git", "-C", str(C), "worktree", "add", "-b", branch, str(work), BASE])
        path = work / "docs/HANDOFF.md"
        text = path.read_text(encoding="utf-8")
        row = f"- **P6-ACT-MUTANT-{kind.upper()}-CLAIM-20261124:** p6_activation_pipeline under Root Codex01a20b61/session01a20b61-2815-7c51-a5d5-1665b95fbec3/win-naji owns this isolated {kind} genuine safety mutant from3a185. Source changes only the named actual OS/resource/deadline guard, never a donor or own-Code/DATA authenticity fence; x86 causal controls only, NEVER MERGE/DEPLOY, native0. Claim commit and normal sync precede mutation; terminal logs/source/patch bytearchives and verifiedowned cleanup required.\n\n"
        path.write_text(text.replace("# HANDOFF: current work\n\n", "# HANDOFF: current work\n\n" + row, 1), encoding="utf-8", newline="\n")
        run([sys.executable, "-I", str(C / "_wf/codex-01a20b61/checked_commit.py"), "--repo", str(work), "--expected-head", BASE, "--message", "docs: claim never-merge activation " + kind + " mutant", "--push", branch, "docs/HANDOFF.md"])
        head = run(["git", "-C", str(work), "rev-parse", "HEAD"]).decode().strip()
        out.mkdir()
        claim = {"kind": kind, "source_base": BASE, "claim_head": head, "worktree": str(work),
                 "branch": branch, "owner": "Codex01a20b61 p6_activation_pipeline", "sync": "NORMAL_ATTEMPT_REQUIRED_BEFORE_SOURCE_WRITE", "runtime": "UNRUN", "never_merge": True}
        (out / "claim.json").write_bytes((json.dumps(claim, indent=2) + "\n").encode())
        print(json.dumps({"kind": kind, "claim_head": head, "worktree": str(work)}), flush=True)


if __name__ == "__main__":
    main()
