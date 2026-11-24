"""Run only the actual causal nodes of one committed, isolated genuine x86 mutant."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

C = Path("C:/Users/NSDAA/CRYPTO")
ROOT = C / ".cache/integration/p6-activation-pipeline-01a20b61/mutants-v1"
ENV = dict(os.environ, GIT_OPTIONAL_LOCKS="0")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("kind", choices=("census", "retain", "tls", "web", "foreign", "fd"))
    args = parser.parse_args()
    out = ROOT / args.kind
    data = json.loads((out / "committed.json").read_bytes())
    work, head = Path(data["worktree"]), data["mutant_head"]
    label = "MUT-P6-ACT-" + args.kind.upper() + "-B"
    frozen = C / ".cache/integration/frozen" / label
    def git(*args):
        return subprocess.run(["git", "-C", str(work), *args], check=True, capture_output=True, env=ENV).stdout
    if work.resolve() != (C / ".claude/worktrees" / ("p6-mut-act-" + args.kind + "-01a20b61")).resolve():
        raise RuntimeError("Unexpected explicit mutant source")
    if git("rev-parse", "HEAD").decode().strip() != head or git("status", "--porcelain", "--", ".", ":(exclude,glob)**/bootstrap*.toml"):
        raise RuntimeError("Mutant source not exact clean")
    tracking = "refs/remotes/origin/" + data["branch"]
    if git("rev-parse", "--verify", tracking).decode().strip() != head:
        raise RuntimeError("Mutant saved ref not proved")
    if frozen.exists() or (out / "diagnostic-preparation.json").exists():
        raise RuntimeError("Preserve previous mutant run")
    git("worktree", "add", "--detach", str(frozen), head)
    git("worktree", "lock", "--reason", f"Codex01a20b61 owned {label}; genuine mutant; archive before removal", str(frozen))
    proof = {"head": head, "label": label, "kind": args.kind, "source": str(work),
             "frozen": str(frozen), "saved_tracking_ref": tracking, "selectors": data["selectors"],
             "target": "x86", "native_jobs": 0, "never_merge": True,
             "grade": "GENUINE_SAFETY_MUTATION_DIAGNOSTIC_NOT_QUALIFYING"}
    (out / "diagnostic-preparation.json").write_bytes((json.dumps(proof, indent=2) + "\n").encode())
    print(json.dumps(proof), flush=True)
    raise SystemExit(subprocess.run([sys.executable, "-I", str(C / "_wf/claude-85437152/qualify.py"), str(frozen), label, "--leg", "B", "--target", "x86", "--diagnostic", "--", *data["selectors"]], cwd=C, env=ENV).returncode)


if __name__ == "__main__":
    main()
