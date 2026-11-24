"""Archive the exact terminal four-case display diagnostic, then clean its owned leaf."""

import hashlib
import json
from pathlib import Path
import subprocess
import zipfile


CANON = Path("C:/Users/NSDAA/CRYPTO").resolve()
LABEL = "DIAG-P6-TRADE6B-B"
FROZEN = CANON / ".cache/integration/frozen" / LABEL
META = CANON / ".cache/integration/diagnostics" / LABEL
HEAD = "9a599be6d5ebb8e3c171d16a8196b06a84176b40"
ARCHIVE = CANON / ".cache/integration/run-logs/p6-trade-market-01a20b61" / f"{LABEL}.zip"


def git(*args: str, cwd: Path = FROZEN) -> bytes:
    return subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True).stdout


if FROZEN.resolve().parent != (CANON / ".cache/integration/frozen").resolve() or FROZEN.is_symlink() or FROZEN.is_junction():
    raise RuntimeError("Unexpected owned frozen leaf")
data = json.loads((META / "diagnostic.json").read_text(encoding="utf-8"))
process = json.loads((META / "diagnostic.process.json").read_text(encoding="utf-8"))
if not process.get("terminal") or process.get("exit") != 1:
    raise RuntimeError("Diagnostic process terminality not proved")
if any(data.get(key) for key in ("status_before", "status_after")) or data.get("head") != HEAD or data.get("head_after") != HEAD or data.get("exit") != 1:
    raise RuntimeError("Diagnostic exact source not proved")
if git("rev-parse", "HEAD").decode().strip() != HEAD or git("status", "--porcelain") or git("rev-parse", "--abbrev-ref", "HEAD").strip() != b"HEAD":
    raise RuntimeError("Frozen source moved, dirty or attached")
summaries = list((FROZEN / ".cache/linux-gate" / LABEL).glob("run-*/summary.json"))
if len(summaries) != 1:
    raise RuntimeError("Expected exactly one terminal Linux summary")
summary = json.loads(summaries[0].read_text(encoding="utf-8"))
if summary.get("verdict") != "RED" or summary.get("head") != HEAD:
    raise RuntimeError("Linux result does not match exact diagnostic source")
gitdir = Path(git("rev-parse", "--absolute-git-dir").decode().strip())
lock = gitdir / "locked"
if "Codex01a20b61 owned DIAG-P6-TRADE6B-B" not in lock.read_text(encoding="utf-8"):
    raise RuntimeError("Lock is not this diagnostic owner's lock")
marks = gitdir / "receipt-runs"
if marks.exists() and any(marks.iterdir()):
    raise RuntimeError("Receipt run markers remain")
registered = [Path(line[9:]).resolve() for line in git("worktree", "list", "--porcelain", cwd=CANON).decode().splitlines() if line.startswith("worktree ")]
if any(path != FROZEN.resolve() and FROZEN.resolve() in path.parents for path in registered):
    raise RuntimeError("Nested registered worktree retained")
if any(path.parent != FROZEN for path in FROZEN.rglob(".git")):
    raise RuntimeError("Nested Git worktree/repository retained")
if ARCHIVE.exists() or (META / "archive-proof.json").exists():
    raise RuntimeError("Preserve existing immutable archive/proof")
patch = git("diff", "--binary", "6b09955d0baa8c5b7ca8f21f6a10afcd3f44bc5b", "HEAD")
(META / "source.patch").write_bytes(patch)
files: dict[str, Path] = {}
for prefix, root in (("diagnostic", META), ("linux-gate", FROZEN / ".cache/linux-gate" / LABEL)):
    for path in root.rglob("*"):
        if path.is_symlink() or path.is_junction():
            raise RuntimeError("Linked evidence path refused")
        if path.is_file():
            files[f"{prefix}/{path.relative_to(root).as_posix()}"] = path
ARCHIVE.parent.mkdir(parents=True, exist_ok=True)
with zipfile.ZipFile(ARCHIVE, "x", compression=zipfile.ZIP_DEFLATED) as zipped:
    for name, path in sorted(files.items()):
        zipped.writestr(name, path.read_bytes())
with zipfile.ZipFile(ARCHIVE) as zipped:
    if zipped.testzip() is not None or set(zipped.namelist()) != set(files):
        raise RuntimeError("Archive census/CRC mismatch")
    for name, path in files.items():
        if zipped.read(name) != path.read_bytes():
            raise RuntimeError("Archive byte verification failed")
proof = {
    "label": LABEL,
    "head": HEAD,
    "status": "DIAGNOSTIC_NOT_QUALIFYING_RED4_EXPECTED_UNKNOWN_EVENT",
    "archive": str(ARCHIVE),
    "archive_sha256": hashlib.sha256(ARCHIVE.read_bytes()).hexdigest(),
    "patch_sha256": hashlib.sha256(patch).hexdigest(),
    "files_byte_verified": len(files),
    "source_ref": "origin/codex/diag-p6-trade-gap-01a20b61-never-merge",
}
if git("rev-parse", proof["source_ref"]).decode().strip() != HEAD:
    raise RuntimeError("Saved remote source ref mismatch")
git("worktree", "unlock", str(FROZEN), cwd=CANON)
git("worktree", "remove", str(FROZEN), cwd=CANON)
if FROZEN.exists():
    raise RuntimeError("Owned removal not proved")
proof["worktree_removed"] = True
(META / "archive-proof.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
print(json.dumps(proof))
