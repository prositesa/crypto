"""Archive only this VERSION owner's explicitly listed terminal diagnostics."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess
import sys
import zipfile

CANON = Path(r"C:/Users/NSDAA/CRYPTO").resolve()
OWNED = {
    "DIAG-P6V-ROOTFEE86-B": ("fee86f6721bad91947e43369a0e5d4a0520131c8", 0, None),
    "MUT-P6V-CLIUIDFEE-B": ("c51e69982541a0364339a11dc6a5d9d673c7b108", 1, "codex/diag-p6-version-cliuid-01a20b61-never-merge"),
    "MUT-P6V-PORTALSESSFEE-B": ("1f5ee2f60e2388668212037eb86965e502f96e70", 1, "codex/diag-p6-version-portalsession-01a20b61-never-merge"),
    "DIAG-P6V-A47REPAIR-B": ("a47b74d2e35fc4abdf9883c0476e58a022c449ee", 0, None),
}


def git(path: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(path), *args], check=True, capture_output=True, text=True).stdout.strip()


label = sys.argv[1]
head, expected_exit, branch = OWNED[label]
metadata = CANON / ".cache/integration/diagnostics" / label
frozen = CANON / ".cache/integration/frozen" / label
assert frozen.resolve() == CANON / ".cache/integration/frozen" / label
assert frozen.parent.resolve() == CANON / ".cache/integration/frozen"
assert not (metadata / "archive-proof.json").exists()
diagnostic = json.loads((metadata / "diagnostic.json").read_text(encoding="utf-8"))
assert diagnostic["exit"] == expected_exit
assert diagnostic["head"] == diagnostic["head_after"] == head
assert diagnostic["status_before"] == diagnostic["status_after"] == []
assert json.loads((metadata / "diagnostic.process.json").read_text(encoding="utf-8"))["terminal"] is True
assert git(frozen, "rev-parse", "HEAD") == head
assert git(frozen, "status", "--porcelain") == ""
rows = [json.loads(line[len("LINUX-GATE-RESULT "):]) for line in (metadata / "diagnostic.stdout.txt").read_text(encoding="utf-8").splitlines() if line.startswith("LINUX-GATE-RESULT ")]
assert len(rows) == 1
report = rows[0]["steps"]["pytest-B"]["report"]
assert report["exit_status"] == expected_exit
worktrees = git(CANON, "worktree", "list", "--porcelain")
for line in worktrees.splitlines():
    if line.startswith("worktree "):
        path = Path(line[len("worktree "):]).resolve()
        assert path == frozen.resolve() or not path.is_relative_to(frozen.resolve()), path
if branch:
    existing = subprocess.run(["git", "-C", str(CANON), "rev-parse", "--verify", f"refs/heads/{branch}"], capture_output=True, text=True)
    if existing.returncode == 0:
        assert existing.stdout.strip() == head
    else:
        git(CANON, "branch", branch, head)
    git(CANON, "push", "origin", branch)
files = [(path, "diagnostic/" + path.relative_to(metadata).as_posix()) for path in sorted(metadata.rglob("*")) if path.is_file()]
logs = frozen / ".cache/linux-gate" / label
assert logs.is_dir()
files += [(path, "linux-gate/" + path.relative_to(logs).as_posix()) for path in sorted(logs.rglob("*")) if path.is_file()]
if branch:
    patch = metadata / "mutant-source.patch"
    patch.write_text(git(frozen, "diff", "fee86f6721bad91947e43369a0e5d4a0520131c8", head) + "\n", encoding="utf-8")
    files.append((patch, "mutant-source.patch"))
archive = CANON / ".cache/integration/run-logs/codex-01a20b61" / (label + ".zip")
archive.parent.mkdir(parents=True, exist_ok=True)
with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_DEFLATED) as bundle:
    for path, name in files:
        bundle.write(path, name)
with zipfile.ZipFile(archive) as bundle:
    assert len(bundle.infolist()) == len(files)
    for path, name in files:
        assert bundle.read(name) == path.read_bytes(), name
digest = hashlib.sha256(archive.read_bytes()).hexdigest()
# Normal Git cleanup, after exact target/HEAD/clean/no-descendant/archive checks above.
git(CANON, "worktree", "unlock", str(frozen))
git(CANON, "worktree", "remove", str(frozen))
assert not frozen.exists()
proof = {"label": label, "head": head, "grade": "MUTANT_DIAGNOSTIC_NOT_QUALIFYING" if branch else "DIAGNOSTIC_NOT_QUALIFYING", "outcomes": report["outcomes"], "failures": report["failures"], "archive": str(archive), "archive_sha256": digest, "byte_verified": True, "owned_frozen_removed": True, "preserved_branch": branch}
(metadata / "archive-proof.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
print(json.dumps(proof, indent=2))
