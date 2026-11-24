"""Retain exact first-cause source bytes, then remove only its clean owned WT."""
import hashlib
import json
import subprocess
import zipfile
from pathlib import Path

C = Path("C:/Users/NSDAA/CRYPTO")
W = C / ".claude/worktrees/p6-default-portal-causal-01a20b61"
O = C / ".cache/integration/p6-default-portal-ca-01a20b61/final-causal-v1"
HEAD = "cba8d082cc2a13fce11d6e9f2c2032888c88aa06"
BRANCH = "codex/p6-default-portal-causal-01a20b61"
archive_path = O / "CAUSAL25-SOURCE-RECEIPT.zip"
if archive_path.exists() or not W.resolve().is_relative_to((C / ".claude/worktrees").resolve()):
    raise RuntimeError("preserve prior receipt/exact owned causal path required")
def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True).stdout
if git(W, "rev-parse", "HEAD").decode().strip() != HEAD or git(W, "status", "--porcelain") or git(W, "rev-parse", "refs/remotes/origin/" + BRANCH).decode().strip() != HEAD:
    raise RuntimeError("exact clean pushed first-cause source required")
guard = json.loads((O / "source-guard.json").read_bytes())
payload = {}
for path, digest in guard["source"].items():
    raw = git(W, "show", HEAD + ":" + path)
    if hashlib.sha256(raw).hexdigest() != digest or (W / path).read_bytes() != raw:
        raise RuntimeError("first-cause source bytes differ")
    payload["source/" + path] = raw
runtime = C / ".cache/integration/run-logs/p6-default-portal-ca-01a20b61/DIAG-P6-PORTAL-FINAL-CBA-B.zip"
if hashlib.sha256(runtime.read_bytes()).hexdigest() != "d827b624fd6421d093c289e2f3e133e8638b1bb974a70b798eecc67891e83b24":
    raise RuntimeError("first RED raw archive must remain held")
with zipfile.ZipFile(runtime) as saved:
    if saved.testzip() is not None:
        raise RuntimeError("first RED CRC refused")
    report = json.loads(saved.read("linux-gate/run-0001/summary.json"))["steps"]["pytest-B"]["report"]
    if report["outcomes"] != {"failed": 5, "passed": 20}:
        raise RuntimeError("exact first RED5/PASS20 required")
for name in ("source-guard.json", "extraction-inverse-proof.json", "ruff.stdout.txt", "ruff.stderr.txt", "format.stdout.txt", "format.stderr.txt", "mypy.stdout.txt", "mypy.stderr.txt"):
    payload["proof/" + name] = (O / name).read_bytes()
payload["runtime/" + runtime.name] = runtime.read_bytes()
with zipfile.ZipFile(archive_path, "x", compression=zipfile.ZIP_DEFLATED) as saved:
    for name, raw in sorted(payload.items()):
        saved.writestr(name, raw)
with zipfile.ZipFile(archive_path) as saved:
    if saved.testzip() is not None or set(saved.namelist()) != set(payload) or any(saved.read(name) != raw for name, raw in payload.items()):
        raise RuntimeError("source receipt byte/CRC verification refused")
for row in git(C, "worktree", "list", "--porcelain").decode().splitlines():
    if row.startswith("worktree "):
        other = Path(row[9:]).resolve()
        if other != W.resolve() and other.is_relative_to(W.resolve()):
            raise RuntimeError("preserve nested worktree")
git(C, "worktree", "remove", str(W.resolve()))
result = {"head": HEAD, "source_receipt_sha256": hashlib.sha256(archive_path.read_bytes()).hexdigest(),
    "members_byte_CRC_verified": len(payload), "raw_report": report, "owned_causal_source_worktree_removed": not W.exists(),
    "branch_preserved_diagnostic_only_never_adopt_old_defects": BRANCH, "old_sync74087": "TERMINAL_EXIT0_NO_OVERRIDE", "native_jobs": 0}
(O / "SOURCE-CLEANUP.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
print(json.dumps({key: value for key, value in result.items() if key != "raw_report"}))
