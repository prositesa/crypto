"""Reviewer repro: why did every Linux leg snapshot 1132 files / 132 dirs when git archive 8bf76011 +
the 38 new candidate paths gives 1130 / 127? Rebuild the scratch exactly as make_scratch_tree.py,
count as linux_gate.snapshot does, run the engineer's Windows pytest command in it (junit to this
folder), count again, and list every new non-pruned path. Deletes the rebuilt scratch afterwards."""
import io, json, os, shutil, stat, subprocess, sys, tarfile
from pathlib import Path
C = Path("C:/Users/NSDAA/CRYPTO/.cache/si-impl/SI3/candidate")
WT = "C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f"
HERE = Path(__file__).resolve().parent
T = HERE / "tree-8bf76011"
PRUNED = {".git", ".venv", ".cache", "_wf", ".pytest_cache", ".hypothesis", ".import_linter_cache",
          "__pycache__", ".mypy_cache", ".ruff_cache"}
def walk():
    files, dirs = set(), set()
    for cur, subs, names in T.walk(top_down=True):
        subs[:] = sorted(set(subs) - PRUNED)
        dirs.add(cur.relative_to(T).as_posix())
        for n in names:
            if stat.S_ISREG((cur / n).lstat().st_mode):
                files.add((cur / n).relative_to(T).as_posix())
    return files, dirs
if T.exists(): shutil.rmtree(T)
arc = subprocess.run(["git", "-C", WT, "archive", "--format=tar", "8bf76011f2c1b7db40823d05a9f03cbe294cbe5e"], capture_output=True, check=True).stdout
T.mkdir()
with tarfile.open(fileobj=io.BytesIO(arc)) as tar:
    tar.extractall(T, filter="data")
for rel in json.load(open(C / "tree-pins.json")):
    if rel == "pyproject.toml": continue
    d = T / rel; d.parent.mkdir(parents=True, exist_ok=True); d.write_bytes((C / "tree" / rel).read_bytes())
f0, d0 = walk()
env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTEST", "PYTHON"))}
env["PYTHONPATH"] = os.pathsep.join([str(T / "src"), str(T)]); env["PYTHONUTF8"] = "1"
py = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe"
done = subprocess.run([py, "-m", "pytest", "-p", "no:cacheprovider", "tests/safebox/vault", "tests/safebox/test_duration.py",
                       "--continue-on-collection-errors", "-q", "-rfE", f"--junitxml={HERE / 'junit.xml'}", "-o", "junit_family=xunit2"],
                      cwd=T, env=env, capture_output=True, timeout=1800)
f1, d1 = walk()
rec = {"before": [len(f0), len(d0)], "after_windows_pytest": [len(f1), len(d1)],
       "pytest_tail": done.stdout.decode("utf-8", "replace").strip().splitlines()[-1:],
       "new_files": sorted(f1 - f0), "new_dirs": sorted(d1 - d0)}
shutil.rmtree(T, ignore_errors=True)
(HERE / "repro.json").write_text(json.dumps(rec, indent=1) + "\n", encoding="utf-8")
print(json.dumps(rec, indent=1))
