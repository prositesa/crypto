"""Second reviewer mutation batch (Windows-path and lock code). Scratch only; never touches the real tree."""
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

REAL = Path(r"C:\Users\NSDAA\CRYPTO")
COPY = REAL / ".cache" / "rev-safety" / "mutcopy-run3"
PY = str(REAL / ".venv" / "Scripts" / "python.exe")

MUTATIONS = {
    "W1": ("src/trader/store/volume.py", "text = os.path.realpath(path)", "text = os.path.abspath(path)", "volume check ignores junction targets"),
    "W2": ("src/trader/store/store.py", "return os.path.normcase(os.path.realpath(path))", "return str(path)", "in-process alias check by spelling"),
    "W3": ("src/trader/store/settings.py", "if len(text) + _LONGEST_SUFFIX >= WINDOWS_MAX_PATH:", "if len(text) + _LONGEST_SUFFIX > WINDOWS_MAX_PATH:", "path length off by one"),
    "W4": ("src/trader/config/bootstrap.py", "MAX_DIRECTORY_CHARS: Final = WINDOWS_MAX_PATH - LONGEST_FILE_NAME_CHARS - 1", "MAX_DIRECTORY_CHARS: Final = WINDOWS_MAX_PATH - LONGEST_FILE_NAME_CHARS + 30", "directory length bound loosened"),
    "W5": ("src/trader/config/bootstrap.py", '    if body.startswith(("\\\\\\\\", "//")) or body.lower().startswith(_UNC_UNCS):', "    if False:", "UNC paths allowed"),
    "W6": ("src/trader/config/bootstrap.py", '    if part.endswith((" ", ".")):', "    if False:", "trailing dot/space segments allowed"),
    "W7": ("src/trader/config/bootstrap.py", "if one == two or one.is_relative_to(two) or two.is_relative_to(one):", "if one == two:", "nested directories allowed"),
    "W8": ("src/trader/store/writer_lock.py", "os.O_RDWR | os.O_CREAT | os.O_BINARY", "os.O_RDWR | os.O_CREAT | os.O_BINARY | os.O_TRUNC", "opening the lock file truncates the live holder's record"),
    "W9": ("src/trader/store/writer_lock.py", "        os.ftruncate(fd, 0)\n    finally:", "        pass\n    finally:", "release leaves the record behind"),
    "W10": ("src/trader/store/writer_lock.py", "return exc.errno in _CONTENTION_ERRNOS\n            os.lseek", "return True\n            os.lseek", "noop"),
    "W11": ("src/trader/store/writer_lock.py", "                return exc.errno in _CONTENTION_ERRNOS", "                return True", "verify_still_held true for any error"),
    "W12": ("src/trader/store/connection.py", '            f"{settings.path} refused WAL (journal_mode={wal!r}); a local disk is required",', '            f"x",', "noop message"),
    "W13": ("src/trader/store/connection.py", "    if wal != JOURNAL_MODE_WAL:", "    if False:", "non-WAL database accepted for writing"),
    "W14": ("src/trader/store/store.py", "        if path.is_dir():", "        if False:", "directory as db path"),
    "W15": ("src/trader/store/grade.py", "    if is_fixed_release(parsed):", "    if parsed >= (3, 50, 0):", "3.50.x all treated as fixed"),
    "W16": ("src/trader/store/grade.py", "        elif found.status not in _ACCEPTED_STATUSES:", "        elif found.status is InvariantStatus.VIOLATED and False:", "unverified invariants accepted"),
    "W17": ("src/trader/store/store.py", "                invariant_id=\"SW-3\", status=InvariantStatus.BUILD_VERIFIED, evidence=_SW3_EVIDENCE", "                invariant_id=\"SW-3\", status=InvariantStatus.BUILD_VERIFIED, evidence=_SW3_EVIDENCE", "noop sanity"),
    "L2": ("deps/lock-manifest.json", '"sha256": "77eb101048d95f982c0353e9233404889dcd7a6fc244c107836c0e2fc9cf7d9d"', '"sha256": "00eb101048d95f982c0353e9233404889dcd7a6fc244c107836c0e2fc9cf7d9d"', "manifest hash differs from the lock"),
    "L3": ("requirements.lock", "annotated-types==0.8.0 \\\n    --hash=sha256:f072f4d804ea359e4eaf198b1af7a8b0943881a87f31bb764f8bf219bb9419e0", "annotated-types==0.8.0 \\\n    --hash=sha256:f072f4d804ea359e4eaf198b1af7a8b0943881a87f31bb764f8bf219bb9419e1", "one lock disagrees"),
    "L4": ("pyproject.toml", '"fastapi==0.143.0",', '"fastapi>=0.143.0",', "pyproject pin loosened"),
    "L5": ("pyproject.toml", 'requires = ["setuptools==84.0.0"]', 'requires = ["setuptools>=84"]', "build backend unpinned"),
}


def prepare():
    if COPY.exists():
        shutil.rmtree(COPY)
    ignore = shutil.ignore_patterns(".venv", ".cache", ".git", "_wf", "__pycache__", "*.pyc", ".hypothesis")
    shutil.copytree(REAL, COPY, ignore=ignore)


def run(mid):
    rel, old, new, note = MUTATIONS[mid]
    target = COPY / rel
    original = target.read_text(encoding="utf-8")
    if old not in original:
        return mid, "NOT-APPLIED (pattern missing)", note, ""
    target.write_text(original.replace(old, new, 1), encoding="utf-8", newline="\n")
    env = dict(os.environ)
    env["PYTHONPATH"] = str(COPY / "src") + os.pathsep + str(COPY)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    t0 = time.perf_counter()
    try:
        done = subprocess.run(
            [PY, "-m", "pytest", "tests", "-p", "no:cacheprovider", "-q", "-x", "--no-header"],
            cwd=COPY, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600,
        )
        out = done.stdout.strip().splitlines()
        tail = out[-1] if out else ""
        first_fail = next((line for line in out if line.startswith("FAILED") or line.startswith("ERROR")), "")
        verdict = "KILLED" if done.returncode != 0 else "SURVIVED"
    finally:
        target.write_text(original, encoding="utf-8", newline="\n")
    return mid, verdict, note, (first_fail or tail)[:200] + f" [{time.perf_counter() - t0:.0f}s]"


if __name__ == "__main__":
    ids = sys.argv[1:] or list(MUTATIONS)
    prepare()
    for mid in ids:
        print(" | ".join(run(mid)), flush=True)
