"""L3 mutation checks: each mutant is applied to a scratch copy of the tree, never to the tree."""

import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

TREE = Path("C:/Users/NSDAA/CRYPTO")
WORK = TREE / ".cache" / "l3" / "mut"
PRUNE = {
    ".git", ".venv", ".cache", "_wf", ".pytest_cache", ".hypothesis", ".import_linter_cache",
    "__pycache__", ".mypy_cache", ".ruff_cache",
}
LOCK = "src/trader/store/writer_lock.py"
TESTS = [
    "tests/unit/store/test_writer_lock.py",
    "tests/unit/store/test_faults_inprocess.py",
    "tests/unit/store/test_fail_closed_paths.py",
    "tests/unit/store/test_single_writer.py",
]

# (id, file, [(old, new), ...]); every old text must occur exactly once unless count is given.
MUTANTS: dict[str, list[tuple[str, str, int]]] = {
    "M1-lockf": [
        ("fcntl.flock(fd, _EXCLUSIVE)", "fcntl.lockf(fd, _EXCLUSIVE)", 1),
        ("fcntl.flock(probe, _EXCLUSIVE)", "fcntl.lockf(probe, _EXCLUSIVE)", 1),
        ("fcntl.flock(probe, fcntl.LOCK_UN)", "fcntl.lockf(probe, fcntl.LOCK_UN)", 1),
        ("fcntl.flock(fd, fcntl.LOCK_UN)", "fcntl.lockf(fd, fcntl.LOCK_UN)", 1),
        # lockf needs a writable descriptor for an exclusive lock: the faithful lockf design
        ("_LOOK_FLAGS = os.O_RDONLY |", "_LOOK_FLAGS = os.O_RDWR |", 1),
    ],
    "M2-inheritable": [
        (
            "        fd = os.open(path, _SIDECAR_FLAGS, WRITER_LOCK_FILE_MODE)\n",
            "        fd = os.open(path, _SIDECAR_FLAGS, WRITER_LOCK_FILE_MODE)\n"
            "        os.set_inheritable(fd, True)\n",
            1,
        ),
    ],
    "M3-no-cloexec-flag": [
        (
            "_SIDECAR_FLAGS = os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC",
            "_SIDECAR_FLAGS = os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW",
            1,
        ),
    ],
    "M4-probe-opens-database": [
        (
            "            probe = os.open(self._path, _LOOK_FLAGS)",
            "            probe = os.open(self._database_path, _LOOK_FLAGS)",
            1,
        ),
    ],
    "M5-no-pause": [
        (
            "            if attempt:\n                self._waiter.wait_ns(WRITER_LOCK_RETRY_INTERVAL_NS)\n",
            "",
            1,
        ),
    ],
    "M6-one-more-attempt": [
        (
            "attempts=WRITER_LOCK_ATTEMPTS if wait_for_dead_holder else 1",
            "attempts=WRITER_LOCK_ATTEMPTS + 1 if wait_for_dead_holder else 1",
            1,
        ),
    ],
    "M7-follows-links": [
        (
            "_SIDECAR_FLAGS = os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC",
            "_SIDECAR_FLAGS = os.O_RDWR | os.O_CREAT | os.O_CLOEXEC",
            1,
        ),
    ],
    "M8-no-name-check": [
        ("            _require_name_leads_to(fd, path)\n", "", 1),
    ],
    "M9-no-probe-identity": [
        (
            "return _identity(probe) == _identity(self._fd) and self._probe_is_refused(probe)",
            "return self._probe_is_refused(probe)",
            1,
        ),
    ],
    "M10-no-regular-file-check": [
        ("    if not stat.S_ISREG(mode):\n", "    if False:\n", 1),
    ],
    "M11-world-readable": [
        ("WRITER_LOCK_FILE_MODE: Final = 0o600", "WRITER_LOCK_FILE_MODE: Final = 0o644", 1),
    ],
    "M12-blocking-flock": [
        ("_EXCLUSIVE = fcntl.LOCK_EX | fcntl.LOCK_NB", "_EXCLUSIVE = fcntl.LOCK_EX", 1),
    ],
}
FILES = {"M11-world-readable": "src/trader/store/constants.py"}
# A blocking flock deadlocks every test that holds the lock in the same process; only the test with
# a stand-in flock can run to an answer under that mutant.
TESTS_FOR = {
    "M12-blocking-flock": [
        "tests/unit/store/test_faults_inprocess.py::"
        "test_waiting_is_a_bounded_number_of_attempts_and_giving_up_is_a_held_refusal",
        "tests/unit/store/test_writer_lock.py::test_every_contention_error_counts_as_held",
    ],
}


def copy_tree(target: Path) -> None:
    if target.exists():
        shutil.rmtree(target)
    for current, directories, names in TREE.walk(top_down=True):
        directories[:] = sorted(set(directories) - PRUNE)
        destination = target / current.relative_to(TREE)
        destination.mkdir(parents=True, exist_ok=True)
        for name in names:
            source = current / name
            if source.is_file() and not source.is_symlink():
                shutil.copy2(source, destination / name)


def run(mutant: str) -> str:
    target = WORK / mutant
    copy_tree(target)
    path = target / FILES.get(mutant, LOCK)
    text = path.read_text(encoding="utf-8")
    for old, new, count in MUTANTS[mutant]:
        assert text.count(old) == count, (mutant, old)
        text = text.replace(old, new)
    path.write_text(text, encoding="utf-8", newline="\n")
    done = subprocess.run(
        [
            "C:/Python314/python.exe", "-I", str(target / "scripts" / "linux_gate.py"), "pytest",
            "--label", f"L3-{mutant}", "--", *TESTS_FOR.get(mutant, TESTS), "-q", "-p",
            "no:cacheprovider",
        ],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
        timeout=1800,
    )
    lines = [ln for ln in done.stdout.splitlines() if ln.startswith(("  - ", "RED", "GREEN"))]
    return f"== {mutant} (exit {done.returncode})\n" + "\n".join(lines)


if __name__ == "__main__":
    chosen = sys.argv[1:] or list(MUTANTS)
    with ThreadPoolExecutor(max_workers=2) as pool:
        for report in pool.map(run, chosen):
            print(report, flush=True)
