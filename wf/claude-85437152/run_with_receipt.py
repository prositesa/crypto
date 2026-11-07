"""Run one scripts/linux_gate.py command from a worktree with a source receipt before and after.

usage: python -I run_with_receipt.py <worktree> <label> <linux_gate args...>
The receipt (worktree, HEAD, tree id, status, tracked-file count and digest, before and after,
plus the gate's own result line) is written to <worktree>/.cache/linux-gate/<label>/receipt.json
and copied to the canonical .cache/integration/receipts/<label>.json. A dirty tree (anything
`git status --porcelain` shows, untracked included, since the packers take untracked files too)
or a before/after difference makes the receipt state IDENTITY_UNPROVEN; nothing is relabelled.
"""
import hashlib, json, subprocess, sys, time
from pathlib import Path

CANON = Path("C:/Users/NSDAA/CRYPTO")

def git(wt, *a):
    return subprocess.run(["git", "-C", wt, *a], capture_output=True, text=True, encoding="utf-8", check=True).stdout

def ident(wt):
    files = git(wt, "ls-files", "-s")
    return {
        "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "head": git(wt, "rev-parse", "HEAD").strip(),
        "tree": git(wt, "rev-parse", "HEAD^{tree}").strip(),
        "status_porcelain": git(wt, "status", "--porcelain").splitlines(),
        "tracked_files": len(files.splitlines()),
        "tracked_index_sha256": hashlib.sha256(files.encode("utf-8")).hexdigest(),
    }

wt, label, args = sys.argv[1], sys.argv[2], sys.argv[3:]
before = ident(wt)
run = subprocess.run([sys.executable, "-I", "scripts/linux_gate.py", *args], cwd=wt, capture_output=True, text=True, encoding="utf-8", errors="replace")
after = ident(wt)
same = all(before[k] == after[k] for k in ("head", "tree", "status_porcelain", "tracked_index_sha256"))
receipt = {"worktree": wt, "label": label, "command": ["scripts/linux_gate.py", *args], "before": before, "after": after,
           "exit": run.returncode, "result_lines": [l for l in run.stdout.splitlines() if l.startswith(("GREEN", "RED", "  -"))][-12:],
           "identity": "PROVEN_CLEAN_AND_UNCHANGED" if same and not before["status_porcelain"] else "IDENTITY_UNPROVEN"}
out = Path(wt) / ".cache" / "linux-gate" / label
out.mkdir(parents=True, exist_ok=True)
text = json.dumps(receipt, indent=1, ensure_ascii=False)
(out / "receipt.json").write_text(text, encoding="utf-8")
(CANON / ".cache" / "integration" / "receipts" / f"{label}.json").write_text(text, encoding="utf-8")
sys.stdout.write(run.stdout[-3000:])
print("RECEIPT", receipt["identity"], before["head"][:9], label)
sys.exit(run.returncode)
