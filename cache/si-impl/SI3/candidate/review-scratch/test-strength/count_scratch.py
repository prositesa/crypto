"""Rebuild the scratch whole tree exactly as tools/make_scratch_tree.py does (git archive of
8bf76011 + the candidate overlay, pyproject not overlaid) into a temporary folder, count what
scripts/linux_gate.py snapshot() would copy, then delete the folder."""
import io, json, hashlib, shutil, subprocess, sys, tarfile, os, stat
from pathlib import Path
C = Path("C:/Users/NSDAA/CRYPTO/.cache/si-impl/SI3/candidate")
WT = "C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f"
T = Path(__file__).resolve().parent / "rebuild-8bf76011"
if T.exists(): shutil.rmtree(T)
arc = subprocess.run(["git", "-C", WT, "archive", "--format=tar", "8bf76011f2c1b7db40823d05a9f03cbe294cbe5e"], capture_output=True, check=True).stdout
print("archive sha256", hashlib.sha256(arc).hexdigest()[:8], "(recorded 3d62a408)")
T.mkdir()
with tarfile.open(fileobj=io.BytesIO(arc)) as tar:
    tar.extractall(T, filter="data")
pins = json.load(open(C / "tree-pins.json"))
for rel in pins:
    if rel == "pyproject.toml": continue
    d = T / rel; d.parent.mkdir(parents=True, exist_ok=True); d.write_bytes((C / "tree" / rel).read_bytes())
PRUNED = {".git", ".venv", ".cache", "_wf", ".pytest_cache", ".hypothesis", ".import_linter_cache", "__pycache__", ".mypy_cache", ".ruff_cache"}
files = dirs = skipped = 0
for cur, subs, names in T.walk(top_down=True):
    subs[:] = sorted(set(subs) - PRUNED)
    dirs += 1
    for n in names:
        if stat.S_ISREG((cur / n).lstat().st_mode): files += 1
        else: skipped += 1
print("rebuilt snapshot would copy files", files, "directories", dirs, "skipped", skipped, "(runs saw 1132 / 132 / 0)")
pruned_present = sorted({p.name for p in T.rglob("*") if p.is_dir() and p.name in PRUNED})
print("pruned dirs present in archive:", pruned_present)
shutil.rmtree(T)
json.dump({"files": files, "directories": dirs, "skipped": skipped, "runs_saw": [1132, 132, 0]}, open(sys.argv[1], "w"))
