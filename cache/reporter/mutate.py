"""Independent mutation spot checks of the Step 1b gate tests (throwaway, .cache).

Works on a scratch copy of the tree (.cache/reporter/mut); the real tree is never touched.
Each mutation is applied alone, the named tests are run, the original bytes are restored.
"""

import os
import pathlib
import shutil
import subprocess
import sys
import time  # noqa: F401  (the scratch tool may use the host clock; it is not product code)

REAL = pathlib.Path("C:/Users/NSDAA/CRYPTO")
MUT = REAL / ".cache" / "reporter" / "mut"
PY = str(REAL / ".venv" / "Scripts" / "python.exe")
SKIP = {".git", ".venv", ".cache", "_wf", "__pycache__"}

if MUT.exists():
    shutil.rmtree(MUT)
shutil.copytree(REAL, MUT, ignore=lambda _d, names: [n for n in names if n in SKIP])

ENV = {k: v for k, v in os.environ.items() if k != "PYTHONUTF8"}
ENV["PYTHONPATH"] = str(MUT / "src")

probe = subprocess.run(
    [PY, "-c", "import trader, trader_domain; print(trader.__file__); print(trader_domain.__file__)"],
    cwd=MUT, env=ENV, capture_output=True, text=True, encoding="utf-8", check=False,
)
print("scratch import resolves to:", probe.stdout.strip().replace("\n", " | "), probe.stderr.strip()[:200])
assert str(MUT).replace("\\", "/").lower() in probe.stdout.replace("\\", "/").lower(), "scratch copy is not the one imported"

# (id, note, file, old, new, tests)
M = [
    ("S1", "SW-1: hard link (2 names) no longer refused at open", "src/trader/store/database_file.py",
     'if status.st_nlink != 1:\n            raise StoreError(StoreRefusal.PATH_INVALID, f"{path} {_names_problem(status.st_nlink)}")',
     'if status.st_nlink < 1:\n            raise StoreError(StoreRefusal.PATH_INVALID, f"{path} {_names_problem(status.st_nlink)}")',
     ["tests/unit/store/test_database_aliases.py"]),
    ("S2", "MAX_PATH boundary off by one", "src/trader/store/database_file.py",
     ">= WINDOWS_MAX_PATH:", "> WINDOWS_MAX_PATH:", ["tests/unit/store/test_database_names.py"]),
    ("S3", "writer authorizer lets load_extension through", "src/trader/store/authorizer.py",
     '_FORBIDDEN_FUNCTIONS: Final = frozenset({"load_extension"})', "_FORBIDDEN_FUNCTIONS: Final = frozenset()",
     ["tests/unit/store/test_writer_guard.py"]),
    ("S4", "release 3.50.4 treated as fixed (3.50 backport at 4 instead of 7)", "src/trader/store/constants.py",
     "{(3, 50): 7, (3, 44): 6}", "{(3, 50): 4, (3, 44): 6}", ["tests/unit/store/test_grade.py"]),
    ("S5", "lock probe: an EACCES is no longer contention", "src/trader/store/writer_lock.py",
     "frozenset({errno.EACCES, errno.EDEADLOCK, errno.EAGAIN})", "frozenset({errno.EDEADLOCK, errno.EAGAIN})",
     ["tests/unit/store/test_writer_lock.py", "tests/unit/store/test_single_writer.py"]),
    ("S6", "DBCONFIG_DEFENSIVE switched off on the writer", "src/trader/store/connection.py",
     "conn.setconfig(sqlite3.SQLITE_DBCONFIG_DEFENSIVE, True)", "conn.setconfig(sqlite3.SQLITE_DBCONFIG_DEFENSIVE, False)",
     ["tests/unit/store/test_pragma_guards.py", "tests/unit/store/test_opener.py"]),
    ("S7", "open_writer no longer enforces the grade (first call)", "src/trader/store/store.py",
     "            self._enforce_grade()\n        except BaseException:\n            del self._writers[key]",
     "            pass\n        except BaseException:\n            del self._writers[key]",
     ["tests/unit/store/test_opener.py", "tests/unit/store/test_fail_closed_paths.py", "tests/unit/store/test_single_writer.py"]),
    ("C1", "phase exit passes on any truthy result", "src/trader/config/phase_gate.py",
     "if not isinstance(actual, bool) or actual is not keys.REQUIRED_EXIT_RESULT:", "if not actual:",
     ["tests/unit/config/test_posture_and_phase_gate.py"]),
    ("C2", "software live lock accepts live_requires below 19", "src/trader/config/phase_gate.py",
     "if live_requires < keys.LIVE_LOCK_PHASE or live_requires > keys.PHASE_COUNT:",
     "if live_requires > keys.PHASE_COUNT:", ["tests/unit/config/test_posture_and_phase_gate.py"]),
    ("C3", "tree depth bound 8 -> 9 (secret scan)", "src/trader/config/secret_scan.py",
     "MAX_TREE_DEPTH: Final = 8", "MAX_TREE_DEPTH: Final = 9",
     ["tests/unit/config/test_secret_names_and_depth.py", "tests/unit/config/test_engineering_bounds.py"]),
    ("C4", "ConfigIssue stores the key unredacted", "src/trader/config/errors.py",
     "safe = redact_name(self.key)", "safe = self.key",
     ["tests/unit/config/test_secret_names_and_depth.py", "tests/unit/config/test_loader_fail_closed.py"]),
    ("C5", "live_authorized_at_start true", "src/trader/config/posture.py",
     "live_authorized_at_start: bool = False", "live_authorized_at_start: bool = True",
     ["tests/unit/config/test_defaults.py", "tests/unit/config/test_posture_and_phase_gate.py"]),
    ("C6", "first-run stage SHADOW instead of OBSERVE", "src/trader/config/posture.py",
     "first_run_stage: Rung = Rung.OBSERVE", "first_run_stage: Rung = Rung.SHADOW",
     ["tests/unit/config/test_defaults.py", "tests/unit/config/test_posture_and_phase_gate.py"]),
    ("K1", "pyproject: starlette back to a range", "pyproject.toml",
     '"starlette==1.7.0"', '"starlette>=0.48.0"', ["tests/unit/scaffold/test_lock.py"]),
    ("K2", "pyproject: build backend unpinned", "pyproject.toml",
     'requires = ["setuptools==84.0.0"]', 'requires = ["setuptools>=84"]', ["tests/unit/scaffold/test_lock.py"]),
    ("K3", "lock manifest: one sha256 changed", "deps/lock-manifest.json",
     '"sha256": "77eb101048d95f982c0353e9233404889dcd7a6fc244c107836c0e2fc9cf7d9d"',
     '"sha256": "77eb101048d95f982c0353e9233404889dcd7a6fc244c107836c0e2fc9cf7d9e"', ["tests/unit/scaffold/test_lock.py"]),
    ("K4", "requirements.lock: a hash changed", "requirements.lock",
     "--hash=sha256:77eb101048d95f982c0353e9233404889dcd7a6fc244c107836c0e2fc9cf7d9d",
     "--hash=sha256:77eb101048d95f982c0353e9233404889dcd7a6fc244c107836c0e2fc9cf7d9e", ["tests/unit/scaffold/test_lock.py"]),
    ("K5", ".gitignore no longer ignores *.secret", ".gitignore", "*.secret\n", "", ["tests/unit/scaffold/test_layout.py"]),
    ("K6", "DEPLOYMENT_DESKTOP pin table names a wrong ruff version", "docs/DEPLOYMENT_DESKTOP.md",
     "0.16.10", "0.16.9", ["tests/unit/scaffold/test_lock.py"]),
    ("B1", "import socket added in a core module", "src/trader/config/export.py",
     "\nfrom ", "\nimport socket\nfrom ", ["tests/architecture/test_tripwires.py"]),
    ("B2", "time.time() read outside the clock module", "src/trader/config/vocab.py",
     "\nfrom ", "\nimport time\n_T = time.time()\nfrom ", ["tests/architecture/test_tripwires.py"]),
    ("B3", "satellite process imports the process core", "src/trader_shim/__init__.py",
     "<APPEND>", "\nimport trader  # noqa: F401\n", ["tests/architecture"]),
    ("B4", "SW-4 import-linter contract removed from pyproject", "pyproject.toml",
     'id = "SW-4"', 'id = "SW-4-REMOVED"', ["tests/architecture/test_import_contracts.py"]),
]

only = set(sys.argv[1:])

# baseline: the selected tests are green on the unmutated scratch copy
tests_all = sorted({t for *_x, tests in M for t in tests})
base = subprocess.run(
    [PY, "-m", "pytest", *tests_all, "-p", "no:cacheprovider", "-q", "--no-header"],
    cwd=MUT, env=ENV, capture_output=True, text=True, encoding="utf-8", check=False, timeout=900,
)
print("BASELINE (unmutated scratch copy):", base.stdout.strip().splitlines()[-1])
if base.returncode != 0:
    print(base.stdout[-3000:])
    sys.exit(2)

results = []
for mid, note, rel, old, new, tests in M:
    if only and mid not in only:
        continue
    path = MUT / rel
    original = path.read_bytes()
    text = original.decode("utf-8")
    if old != "<APPEND>" and old not in text:
        print(f"{mid} | {note} | ANCHOR MISSING in {rel}")
        results.append((mid, "ANCHOR MISSING"))
        continue
    mutated = (text + new) if old == "<APPEND>" else text.replace(old, new, 1)
    path.write_bytes(mutated.encode("utf-8"))
    try:
        run = subprocess.run(
            [PY, "-m", "pytest", *tests, "-p", "no:cacheprovider", "-q", "--no-header", "-x"],
            cwd=MUT, env=ENV, capture_output=True, text=True, encoding="utf-8", check=False, timeout=900,
        )
    finally:
        path.write_bytes(original)
    if run.returncode == 0:
        verdict, first = "SURVIVED", ""
    else:
        failed = [ln for ln in run.stdout.splitlines() if ln.startswith(("FAILED", "ERROR"))]
        verdict = "KILLED"
        first = failed[0][:170] if failed else run.stdout.strip().splitlines()[-1][:170]
    print(f"{mid} | {note} | {verdict} | {first}")
    results.append((mid, verdict))

print("SUMMARY:", {v: sum(1 for _m, x in results if x == v) for v in {x for _m, x in results}})
