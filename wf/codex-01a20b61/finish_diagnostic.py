"""Archive a terminal owned P6 diagnostic and optionally remove its exact frozen leaf."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import zipfile


parser = argparse.ArgumentParser()
parser.add_argument("label")
parser.add_argument("frozen")
parser.add_argument("head")
parser.add_argument("remote_ref")
parser.add_argument("area")
parser.add_argument("--exit", type=int, choices=(0, 1), required=True)
parser.add_argument("--remove", action="store_true")
args = parser.parse_args()
CANON = Path("C:/Users/NSDAA/CRYPTO").resolve()
parent = CANON / ".cache/integration/frozen"
frozen = Path(args.frozen).resolve(strict=True)
if frozen.parent != parent.resolve() or frozen.is_symlink() or frozen.is_junction() or not args.label.startswith(("DIAG-P6-", "MUT-P6-")) or not re.fullmatch(r"[A-Za-z0-9-]+", args.area):
    raise RuntimeError("Unexpected explicit owned diagnostic path")
meta = CANON / ".cache/integration/diagnostics" / args.label


def git(*values: str, cwd: Path = frozen) -> bytes:
    return subprocess.run(["git", "-C", str(cwd), *values], check=True, capture_output=True).stdout


data = json.loads((meta / "diagnostic.json").read_text(encoding="utf-8"))
process = json.loads((meta / "diagnostic.process.json").read_text(encoding="utf-8"))
if not process.get("terminal") or process.get("exit") != args.exit or data.get("exit") != args.exit or data.get("head") != args.head or data.get("head_after") != args.head or data.get("status_before") or data.get("status_after"):
    raise RuntimeError("Terminal unchanged diagnostic identity not proved")
if git("rev-parse", "HEAD").decode().strip() != args.head or git("status", "--porcelain") or git("rev-parse", "--abbrev-ref", "HEAD").strip() != b"HEAD" or git("rev-parse", args.remote_ref).decode().strip() != args.head:
    raise RuntimeError("Clean detached saved source not proved")
summaries = list((frozen / ".cache/linux-gate" / args.label).glob("run-*/summary.json"))
if len(summaries) != 1:
    raise RuntimeError("One exact Linux terminal summary required")
summary = json.loads(summaries[0].read_text(encoding="utf-8"))
if summary.get("head") != args.head or summary.get("verdict") != ("GREEN" if args.exit == 0 else "RED"):
    raise RuntimeError("Linux terminal source/result mismatch")
archive = CANON / ".cache/integration/run-logs" / args.area / f"{args.label}.zip"
proof_path = meta / "archive-proof.json"
if archive.exists() or proof_path.exists():
    raise RuntimeError("Preserve previous immutable archive/proof")
files = {}
for prefix, root in (("diagnostic", meta), ("linux-gate", frozen / ".cache/linux-gate" / args.label)):
    for path in root.rglob("*"):
        if path.is_symlink() or path.is_junction():
            raise RuntimeError("Linked evidence refused")
        if path.is_file():
            files[f"{prefix}/{path.relative_to(root).as_posix()}"] = path
archive.parent.mkdir(parents=True, exist_ok=True)
with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_DEFLATED) as zipped:
    for name, path in sorted(files.items()):
        zipped.writestr(name, path.read_bytes())
with zipfile.ZipFile(archive) as zipped:
    if zipped.testzip() is not None or set(zipped.namelist()) != set(files) or any(zipped.read(name) != path.read_bytes() for name, path in files.items()):
        raise RuntimeError("Archive byte/census/CRC verification failed")
proof = {"label": args.label, "head": args.head, "diagnostic_only": True, "exit": args.exit, "archive": str(archive), "archive_sha256": hashlib.sha256(archive.read_bytes()).hexdigest(), "files_byte_verified": len(files), "worktree_removed": False}
if args.remove:
    gitdir = Path(git("rev-parse", "--absolute-git-dir").decode().strip())
    lock = gitdir / "locked"
    if f"Codex01a20b61 owned {frozen.name}" not in lock.read_text(encoding="utf-8"):
        raise RuntimeError("Unexpected owned source lock")
    marks = gitdir / "receipt-runs"
    if marks.exists() and any(marks.iterdir()):
        raise RuntimeError("Receipt markers remain")
    registered = [Path(line[9:]).resolve() for line in git("worktree", "list", "--porcelain", cwd=CANON).decode().splitlines() if line.startswith("worktree ")]
    if any(path != frozen and frozen in path.parents for path in registered) or any(path.parent != frozen for path in frozen.rglob(".git")):
        raise RuntimeError("Nested Git work retained")
    for candidate in (CANON / ".cache/integration/diagnostics").glob("*/diagnostic.json"):
        other = json.loads(candidate.read_text(encoding="utf-8"))
        if other.get("head") == args.head:
            state = json.loads((candidate.parent / "diagnostic.process.json").read_text(encoding="utf-8"))
            if not state.get("terminal"):
                raise RuntimeError("Another exact-source diagnostic remains active")
    git("worktree", "unlock", str(frozen), cwd=CANON)
    git("worktree", "remove", str(frozen), cwd=CANON)
    if frozen.exists():
        raise RuntimeError("Owned leaf removal not proved")
    proof["worktree_removed"] = True
proof_path.write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
print(json.dumps(proof))
