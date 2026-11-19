"""Run one scripts/linux_gate.py command from a worktree with a source receipt before and after.

Guards (AUTO-GUARDS-20261109): refuses a worktree on a branch or dirty (lesson 73); a `pytest` leg must
cover the pre-gate affected set against merge-base(origin/main) or --delta-base=<sha> (lesson 74);
--diagnostic skips the scope check for a narrow measurement and marks the receipt DIAGNOSTIC_NOT_QUALIFYING.

usage: python -I run_with_receipt.py <worktree> <label> <linux_gate args...>
The receipt (worktree, HEAD, tree id, status, tracked-file count and digest, before and after,
plus the gate's own result line) is written to <worktree>/.cache/linux-gate/<label>/receipt.json
and copied to the canonical .cache/integration/receipts/<label>.json. A dirty tree (anything
`git status --porcelain` shows, untracked included, since the packers take untracked files too)
or a before/after difference makes the receipt state IDENTITY_UNPROVEN; nothing is relabelled.
"""
import hashlib, json, os, subprocess, sys, time
from pathlib import Path

CANON = Path("C:/Users/NSDAA/CRYPTO")

ENV = {**os.environ, "GIT_OPTIONAL_LOCKS": "0"}


def git(wt, *a, check=True):
    return subprocess.run(["git", "-C", wt, *a], capture_output=True, text=True, encoding="utf-8", check=check, env=ENV)

def ident(wt):
    files = git(wt, "ls-files", "-s").stdout
    return {
        "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "head": git(wt, "rev-parse", "HEAD").stdout.strip(),
        "tree": git(wt, "rev-parse", "HEAD^{tree}").stdout.strip(),
        "status_porcelain": git(wt, "status", "--porcelain").stdout.splitlines(),
        "tracked_files": len(files.splitlines()),
        "tracked_index_sha256": hashlib.sha256(files.encode("utf-8")).hexdigest(),
    }

wt, label, args = sys.argv[1], sys.argv[2], sys.argv[3:]
delta = None
diagnostic = False
while args and args[0].startswith(("--delta-base=", "--diagnostic")):
    if args[0].startswith("--delta-base="):
        delta = args[0].split("=", 1)[1]
    else:
        diagnostic = True  # a narrow measurement run: allowed, but its receipt never qualifies a piece
    args = args[1:]


def refuse(word, detail):
    print(f"RECEIPT_REFUSED {word}: {detail}")
    sys.exit(2)


# Golden rule 4 / lesson 73: only a dedicated, detached, clean worktree may carry a receipt run.
if git(wt, "symbolic-ref", "-q", "HEAD", check=False).returncode == 0:
    refuse("NOT_DETACHED", f"{wt} is on a branch; run from: git worktree add --detach <new path> <exact sha>")
if git(wt, "status", "--porcelain").stdout.strip():
    refuse("DIRTY", f"{wt} has tracked or untracked changes")
scope = None
# Golden rule 2 / lesson 74: a focused leg covers the whole pre-gate affected set.
if args and args[0] == "pytest" and not diagnostic:
    against = delta or git(wt, "merge-base", "origin/main", "HEAD").stdout.strip()
    pre = subprocess.run([sys.executable, "-I", str(Path(__file__).with_name("pregate.py")), wt, "--base", against,
                          "--affected-only"], capture_output=True, text=True, encoding="utf-8", errors="replace", env=ENV)
    lines = [l for l in pre.stdout.splitlines() if l.startswith("PREGATE-AFFECTED ")]
    if pre.returncode != 0 or not lines:
        refuse("PREGATE", "pre-gate not GREEN for the scope check:\n" + pre.stdout[-2000:])
    required = json.loads(lines[-1].split(" ", 1)[1])
    given = args[args.index("--") + 1:] if "--" in args else []
    given = [g.split("::")[0].rstrip("/") for g in given if not g.startswith("-")]
    missing = [r for r in required if not any(r == g or r.startswith(g + "/") for g in given)]
    if missing:
        refuse("SCOPE", "the focused leg misses pre-gate affected paths: " + " ".join(missing))
    scope = {"base": against, "delta": delta is not None, "required": required}
# Ledger 2026-11-18 (fail-open wait removed a worktree under a running shard): the run LOCKS its worktree with git's
# own `git worktree lock` for its whole life (a plain `git worktree remove --force` is then refused; only -f -f or an
# unlock overrides), shared by concurrent runs through per-run markers; and a worktree that vanishes or changes
# during the run never loses the run's result: the receipt and the full gate stdout are written to the canonical
# receipts directory with identity IDENTITY_UNPROVEN.
gitdir = Path(git(wt, "rev-parse", "--absolute-git-dir").stdout.strip())
marks = gitdir / "receipt-runs"
marks.mkdir(exist_ok=True)
mark = marks / f"{label}-{os.getpid()}"
mark.write_text(time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), encoding="utf-8")
lock_note = "already locked"
if not (gitdir / "locked").exists():
    locked = git(str(CANON), "worktree", "lock", "--reason", f"receipt run {label} (run_with_receipt.py)", wt, check=False)
    lock_note = "locked" if locked.returncode == 0 else "lock refused: " + locked.stderr.strip()[:200]


def release_lock() -> None:
    try:
        mark.unlink()
    except OSError:
        pass
    try:
        if marks.is_dir() and not any(marks.iterdir()):
            reason = (gitdir / "locked").read_text(encoding="utf-8") if (gitdir / "locked").exists() else ""
            if reason.startswith("receipt run"):
                git(str(CANON), "worktree", "unlock", wt, check=False)
    except OSError:
        pass


try:
    before = ident(wt)
    run = subprocess.run([sys.executable, "-I", "scripts/linux_gate.py", *args], cwd=wt, capture_output=True, text=True, encoding="utf-8", errors="replace")
    try:
        after = ident(wt)
    except (subprocess.CalledProcessError, OSError) as exc:
        after = {"utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "error": f"worktree unreadable after the run: {type(exc).__name__}"}
finally:
    release_lock()
(CANON / ".cache" / "integration" / "receipts" / f"{label}.stdout.txt").write_text(run.stdout, encoding="utf-8")
(CANON / ".cache" / "integration" / "receipts" / f"{label}.stderr.txt").write_text(run.stderr or "", encoding="utf-8")
same = "error" not in after and all(before[k] == after[k] for k in ("head", "tree", "status_porcelain", "tracked_index_sha256"))
receipt = {"worktree": wt, "label": label, "command": ["scripts/linux_gate.py", *args], "before": before, "after": after,
           "scope": scope if not diagnostic else "DIAGNOSTIC_NOT_QUALIFYING", "exit": run.returncode, "result_lines": [l for l in run.stdout.splitlines() if l.startswith(("GREEN", "RED", "  -"))][-12:],
           "identity": "PROVEN_CLEAN_AND_UNCHANGED" if same and not before["status_porcelain"] else "IDENTITY_UNPROVEN"}
receipt["worktree_lock"] = lock_note
text = json.dumps(receipt, indent=1, ensure_ascii=False)
if "error" not in after:
    out = Path(wt) / ".cache" / "linux-gate" / label
    out.mkdir(parents=True, exist_ok=True)
    (out / "receipt.json").write_text(text, encoding="utf-8")
(CANON / ".cache" / "integration" / "receipts" / f"{label}.json").write_text(text, encoding="utf-8")
sys.stdout.write(run.stdout[-3000:])
if run.returncode != 0 and run.stderr.strip():
    sys.stdout.write("STDERR (last 1500 chars):\n" + run.stderr[-1500:] + "\n")
print("RECEIPT", receipt["identity"], before["head"][:9], label, "(DIAGNOSTIC, not qualifying)" if diagnostic else "")
sys.exit(run.returncode)
