"""Repair the session's known creator/finisher lock-format mismatch, preserving all refusal evidence."""

import hashlib
import json
from pathlib import Path
import subprocess
import zipfile


CANON = Path("C:/Users/NSDAA/CRYPTO").resolve(strict=True)
LABEL = "DIAG-P6-SCHEMA-EB84-B"
HEAD = "eb84a7e03ad94b91bde6a96f8fd16fd2ee231694"
FROZEN = CANON / ".cache/integration/frozen" / LABEL
META = CANON / ".cache/integration/diagnostics" / LABEL
ARCHIVE = CANON / ".cache/integration/run-logs/p6-schema-join-01a20b61" / (LABEL + ".zip")
AREA = CANON / ".cache/integration/p6-schema-export-01a20b61/owned-cleanup-repair-v1"
CREATOR = CANON / "_wf/codex-01a20b61/start_schema_eb84_diagnostic.py"
expected_reason = LABEL + " owned P6 diagnostic; archive before removal"


def git(*args, cwd=FROZEN):
    return subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True).stdout


if AREA.exists():
    raise RuntimeError("Preserve prior cleanup recovery")
if FROZEN.is_symlink() or FROZEN.is_junction() or FROZEN.resolve(strict=True) != FROZEN or FROZEN.parent.resolve() != (CANON / ".cache/integration/frozen").resolve():
    raise RuntimeError("Explicit owned frozen leaf containment failed")
common = Path(git("rev-parse", "--path-format=absolute", "--git-common-dir").decode().strip()).resolve()
if common != (CANON / ".git").resolve() or git("status", "--porcelain") or git("rev-parse", "HEAD").decode().strip() != HEAD or git("rev-parse", "--abbrev-ref", "HEAD").strip() != b"HEAD":
    raise RuntimeError("Exact clean detached source not proven")
if git("rev-parse", "origin/codex/diag-p6-schema-eb84-01a20b61-never-merge").decode().strip() != HEAD:
    raise RuntimeError("Saved source ref moved")
prep = json.loads((CANON / ".cache/integration/p6-schema-export-01a20b61/diag-eb84-preparation.json").read_text(encoding="utf-8"))
if prep["head"] != HEAD or prep["label"] != LABEL or Path(prep["frozen"]).resolve() != FROZEN:
    raise RuntimeError("Original session preparation does not own this source")
creator_bytes = CREATOR.read_bytes()
if b'LABEL = "DIAG-P6-SCHEMA-EB84-B"' not in creator_bytes or b'"{LABEL} owned P6 diagnostic; archive before removal"' not in creator_bytes:
    raise RuntimeError("Actual original creator does not explain the lock reason")
gitdir = Path(git("rev-parse", "--absolute-git-dir").decode().strip())
if (gitdir / "locked").read_text(encoding="utf-8").strip() != expected_reason:
    raise RuntimeError("Unknown owner lock remains refused")
marks = gitdir / "receipt-runs"
if marks.exists() and any(marks.iterdir()):
    raise RuntimeError("Receipt run still owns this source")
registered = [Path(row[9:]).resolve() for row in git("worktree", "list", "--porcelain", cwd=CANON).decode().splitlines() if row.startswith("worktree ")]
if any(item != FROZEN and FROZEN in item.parents for item in registered) or any(item.parent != FROZEN for item in FROZEN.rglob(".git")):
    raise RuntimeError("Nested Git work must be preserved")
for candidate in (CANON / ".cache/integration/diagnostics").glob("*/diagnostic.json"):
    other = json.loads(candidate.read_text(encoding="utf-8"))
    if other.get("head") == HEAD and not json.loads((candidate.parent / "diagnostic.process.json").read_text(encoding="utf-8")).get("terminal"):
        raise RuntimeError("An actual same-head diagnostic is still active")
run = json.loads((META / "diagnostic.json").read_text(encoding="utf-8"))
process = json.loads((META / "diagnostic.process.json").read_text(encoding="utf-8"))
summary_paths = list((FROZEN / ".cache/linux-gate" / LABEL).glob("run-*/summary.json"))
if not process.get("terminal") or process.get("exit") != 1 or run.get("head") != HEAD or run.get("head_after") != HEAD or run.get("status_before") or run.get("status_after") or len(summary_paths) != 1:
    raise RuntimeError("Original terminal RED/unchanged receipt is not proven")
summary = json.loads(summary_paths[0].read_text(encoding="utf-8"))
if summary.get("head") != HEAD or summary.get("verdict") != "RED":
    raise RuntimeError("Real Linux failure identity changed")
files = {}
for prefix, root in (("diagnostic", META), ("linux-gate", FROZEN / ".cache/linux-gate" / LABEL)):
    for item in root.rglob("*"):
        if item.is_symlink() or item.is_junction():
            raise RuntimeError("Linked evidence remains refused")
        if item.is_file():
            files[prefix + "/" + item.relative_to(root).as_posix()] = item
archive_sha = hashlib.sha256(ARCHIVE.read_bytes()).hexdigest()
if archive_sha != "49be111ab5647ce3bb9008cf1b6b80922dc046ed87ff4ef081feccb2d0ec68c7":
    raise RuntimeError("Preserve the original byte-verified archive")
with zipfile.ZipFile(ARCHIVE) as archive:
    if archive.testzip() is not None or set(archive.namelist()) != set(files) or any(archive.read(name) != item.read_bytes() for name, item in files.items()):
        raise RuntimeError("Existing archive does not contain every original current evidence byte")
AREA.mkdir()
proof = {"label": LABEL, "head": HEAD, "diagnostic_only": True, "exit": 1, "archive": str(ARCHIVE), "archive_sha256": archive_sha, "files_byte_verified": len(files), "worktree_removed": False, "original_refusal": "finish_diagnostic.py rejected the lock format after creating this exact archive; no lock or refusal was overwritten", "correction": "Recognize only this literal source/label's actual creator reason after all original ownership, terminality, archive, no-active-marker and nested-work checks; unknown reasons still refuse. No force removal, test replay or source acceptance upgrade.", "actual_creator_lock_reason": expected_reason, "actual_creator_sha256": hashlib.sha256(creator_bytes).hexdigest()}
(AREA / "before.json").write_bytes((json.dumps(proof, indent=2) + "\n").encode())
git("worktree", "unlock", str(FROZEN), cwd=CANON)
git("worktree", "remove", str(FROZEN), cwd=CANON)
if FROZEN.exists():
    raise RuntimeError("Ordinary exact owned worktree removal is unproven")
proof["worktree_removed"] = True
(AREA / "result.json").write_bytes((json.dumps(proof, indent=2) + "\n").encode())
print(json.dumps(proof))
