"""Mutation check of the store fixes on a scratch copy of the tree (never touches the real tree).

Usage: python mutate_store.py [mutant-id ...]    (no ids: all mutants)

Copies pyproject.toml, src/ and tests/ to .cache/fix-store/mut/, applies one textual mutation at a
time to the copy of a store source file, runs the listed tests there (PYTHONPATH points at the
copy, so the mutated code is what is imported) and reports KILLED (some test failed) or SURVIVED.
A mutant whose pattern is not found is reported NOT-APPLIED.
"""

import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(r"C:\Users\NSDAA\CRYPTO")
SCRATCH = ROOT / ".cache" / "fix-store" / "mut"
PY = ROOT / ".venv" / "Scripts" / "python.exe"
STORE = "src/trader/store/"
T = "tests/unit/store/"


@dataclass(frozen=True)
class Mutant:
    ident: str
    finding: str
    file: str
    old: str
    new: str
    tests: tuple[str, ...]
    count: int = 1


MUTANTS = [
    Mutant("A1", "F2/SWSC-01 hard link not refused", "database_file.py",
           "        if status.st_nlink != 1:\n            raise StoreError(StoreRefusal.PATH_INVALID, f\"{path} {_names_problem(status.st_nlink)}\")",
           "        if False:\n            raise StoreError(StoreRefusal.PATH_INVALID, f\"{path} {_names_problem(status.st_nlink)}\")",
           (T + "test_database_aliases.py",)),
    Mutant("A2", "F2/SWSC-01 sidecar from the spelled path", "writer_lock.py",
           "path = lock_path_for(database.path)", "path = lock_path_for(self._database_path)",
           (T + "test_database_aliases.py",)),
    Mutant("A3", "SWSC-01 Store keys the writer map by spelling", "store.py",
           "key = database.key", "key = (0, hash(str(settings.path)))",
           (T + "test_database_aliases.py",)),
    Mutant("A4", "F2 verify_handles ignores file problems", "store.py",
           "                problems.extend(f\"{name}: {item}\" for item in writer.file_problems())\n", "",
           (T + "test_database_aliases.py",)),
    Mutant("A5", "SWSC-01 connection opened with the spelled settings", "store.py",
           "writer = WriterConnection.open(bound, lock, acquisition)", "writer = WriterConnection.open(settings, lock, acquisition)",
           (T + "test_database_aliases.py",)),
    Mutant("A6", "SWSC-01 reader opened with the spelled settings", "store.py",
           "reader = ReaderConnection.open(_bound_settings(settings, database))", "reader = ReaderConnection.open(settings)",
           (T + "test_database_aliases.py",)),
    Mutant("A7", "SWSC-01 post-lock identity re-check dropped", "writer_lock.py",
           "            self._require_file_unchanged(database)\n", "",
           (T + "test_database_aliases.py",)),
    Mutant("A8", "SWSC-01 reparse point accepted", "database_file.py",
           "        if _is_reparse_point(path):\n            raise StoreError(", "        if False:\n            raise StoreError(",
           (T + "test_database_aliases.py",)),
    Mutant("A9", "SWSC-01 different-file cross check dropped", "database_file.py",
           "if (found.st_dev, found.st_ino) != (status.st_dev, status.st_ino):", "if False:",
           (T + "test_database_aliases.py",)),
    Mutant("A10", "SWSC-01 stream names accepted", "database_file.py",
           "if WINDOWS_STREAM_SEPARATOR in name:", "if False:",
           (T + "test_database_names.py", T + "test_database_aliases.py")),
    Mutant("A11", "SWSC-01 trailing dot/space names accepted", "database_file.py",
           "if name != name.rstrip(WINDOWS_STRIPPED_TRAILING_CHARS):", "if False:",
           (T + "test_database_names.py", T + "test_database_aliases.py")),
    Mutant("A12", "SWSC-01 device names accepted", "database_file.py",
           "if name.split(\".\", 1)[0].rstrip(\" \").upper() in RESERVED_DEVICE_NAMES:", "if False:",
           (T + "test_database_names.py",)),
    Mutant("A13", "SWSC-01 short names accepted", "database_file.py",
           "if SHORT_NAME_PATTERN.fullmatch(name):", "if False:",
           (T + "test_database_names.py", T + "test_database_aliases.py")),
    Mutant("A14", "F2 DatabaseFile.problems ignores a second name", "database_file.py",
           "        if status.st_nlink != 1:\n            found.append(", "        if False:\n            found.append(",
           (T + "test_database_aliases.py",)),
    Mutant("F1", "F3a probe: any error counts as held", "writer_lock.py",
           "            return exc.errno in _CONTENTION_ERRNOS\n        os.lseek(probe", "            return True\n        os.lseek(probe",
           (T + "test_writer_lock.py",)),
    Mutant("F2", "F3a probe: an OSError outside the lock call counts as held", "writer_lock.py",
           "        try:\n            return self._probe_is_refused(probe)\n        except OSError:\n            return False",
           "        try:\n            return self._probe_is_refused(probe)\n        except OSError:\n            return True",
           (T + "test_writer_lock.py",)),
    Mutant("F3", "F3a probe: lock file that cannot be opened counts as held", "writer_lock.py",
           "            probe = os.open(self._path, os.O_RDWR | os.O_BINARY)\n        except OSError:\n            return False",
           "            probe = os.open(self._path, os.O_RDWR | os.O_BINARY)\n        except OSError:\n            return True",
           (T + "test_writer_lock.py",)),
    Mutant("F4", "F3a contention errno EAGAIN dropped", "writer_lock.py",
           "_CONTENTION_ERRNOS = frozenset({errno.EACCES, errno.EDEADLOCK, errno.EAGAIN})",
           "_CONTENTION_ERRNOS = frozenset({errno.EACCES, errno.EDEADLOCK})",
           (T + "test_writer_lock.py",)),
    Mutant("B1", "F3b writer PRAGMA_MISMATCH refusal removed", "connection.py",
           "    problems = _writer_problems(conn, settings)\n    if problems:\n        raise StoreError(StoreRefusal.PRAGMA_MISMATCH, f\"{settings.path}: \" + \"; \".join(problems))\n    return authorizer",
           "    problems = _writer_problems(conn, settings)\n    return authorizer",
           (T + "test_pragma_guards.py",)),
    Mutant("B2", "F3b reader PRAGMA_MISMATCH refusal removed", "connection.py",
           "    problems = _reader_problems(conn, settings)\n    if problems:\n        raise StoreError(StoreRefusal.PRAGMA_MISMATCH, f\"{settings.path}: \" + \"; \".join(problems))",
           "    problems = _reader_problems(conn, settings)",
           (T + "test_pragma_guards.py", T + "test_reader.py")),
    Mutant("C1", "F3c reader busy_timeout comparison removed", "connection.py",
           "        \"foreign_keys\": FOREIGN_KEYS_ON,\n        \"busy_timeout\": settings.busy_timeout_ms,\n        \"query_only\": QUERY_ONLY_ON,",
           "        \"foreign_keys\": FOREIGN_KEYS_ON,\n        \"query_only\": QUERY_ONLY_ON,",
           (T + "test_pragma_guards.py",)),
    Mutant("D1", "F3d writer DBCONFIG read-back removed", "connection.py",
           "        problems.append(f\"PRAGMA {name} is {found!r}, expected {wanted!r}\")\n    problems.extend(_hardening_problems(conn))\n    return problems\n\n\ndef _writer_problems",
           "        problems.append(f\"PRAGMA {name} is {found!r}, expected {wanted!r}\")\n    return problems\n\n\ndef _writer_problems",
           (T + "test_pragma_guards.py",)),
    Mutant("D2", "F3d reader DBCONFIG read-back removed", "connection.py",
           "            problems.append(f\"PRAGMA {name} is {found!r}, expected {wanted!r}\")\n    problems.extend(_hardening_problems(conn))\n    return problems\n\n\ndef _configure_writer",
           "            problems.append(f\"PRAGMA {name} is {found!r}, expected {wanted!r}\")\n    return problems\n\n\ndef _configure_writer",
           (T + "test_pragma_guards.py",)),
    Mutant("D3", "F3d trusted_schema check removed", "connection.py",
           "    if conn.getconfig(sqlite3.SQLITE_DBCONFIG_TRUSTED_SCHEMA) is not False:\n        problems.append(\"SQLITE_DBCONFIG_TRUSTED_SCHEMA is not off\")\n", "",
           (T + "test_pragma_guards.py",)),
    Mutant("E1", "F3e load_extension not on the deny-list", "authorizer.py",
           "_FORBIDDEN_FUNCTIONS: Final = frozenset({\"load_extension\"})", "_FORBIDDEN_FUNCTIONS: Final = frozenset()",
           (T + "test_writer_guard.py", T + "test_reader.py")),
    Mutant("E1b", "F3e (reader, engine would load) load_extension not on the deny-list", "authorizer.py",
           "_FORBIDDEN_FUNCTIONS: Final = frozenset({\"load_extension\"})", "_FORBIDDEN_FUNCTIONS: Final = frozenset()",
           (T + "test_writer_guard.py::test_the_reader_refuses_load_extension_even_when_the_engine_would_load",)),
    Mutant("E1c", "F3e (writer, engine would load) load_extension not on the deny-list", "authorizer.py",
           "_FORBIDDEN_FUNCTIONS: Final = frozenset({\"load_extension\"})", "_FORBIDDEN_FUNCTIONS: Final = frozenset()",
           (T + "test_writer_guard.py::test_the_writer_refuses_load_extension_even_when_the_engine_would_load",)),
    Mutant("W1", "F3f/W1 volume root from abspath", "volume.py",
           "strip_extended_prefix(os.path.realpath(path))", "strip_extended_prefix(os.path.abspath(path))",
           (T + "test_database_names.py",)),
    Mutant("W3", "W3 MAX_PATH boundary off by one", "database_file.py",
           "if len(str(path)) + LONGEST_SIDECAR_SUFFIX >= WINDOWS_MAX_PATH:", "if len(str(path)) + LONGEST_SIDECAR_SUFFIX > WINDOWS_MAX_PATH:",
           (T + "test_database_names.py",)),
    Mutant("W3b", "W3 MAX_PATH boundary the other way", "database_file.py",
           "if len(str(path)) + LONGEST_SIDECAR_SUFFIX >= WINDOWS_MAX_PATH:", "if len(str(path)) + LONGEST_SIDECAR_SUFFIX >= WINDOWS_MAX_PATH - 1:",
           (T + "test_database_names.py",)),
    Mutant("G1", "F7 reader error code read without getattr", "connection.py",
           "    code: int | None = getattr(exc, \"sqlite_errorcode\", None)\n    return code",
           "    code: int | None = exc.sqlite_errorcode\n    return code",
           (T + "test_error_translation.py",)),
    Mutant("S1", "SWSC-08 writer authorizer not installed", "connection.py",
           "    conn.set_authorizer(authorizer)\n    problems = _writer_problems", "    problems = _writer_problems",
           (T + "test_writer_guard.py",)),
    Mutant("S2", "SWSC-08 ATTACH of a file allowed on the writer", "authorizer.py",
           "        if action == sqlite3.SQLITE_ATTACH:\n            return sqlite3.SQLITE_OK if arg1 in _PRIVATE_DATABASE_NAMES else sqlite3.SQLITE_DENY\n", "",
           (T + "test_writer_guard.py",)),
    Mutant("S2c", "SWSC-08 plain VACUUM no longer possible (empty temp name refused)", "authorizer.py",
           "_PRIVATE_DATABASE_NAMES: Final = frozenset({\"\", \":memory:\"})", "_PRIVATE_DATABASE_NAMES: Final = frozenset({\":memory:\"})",
           (T + "test_writer_guard.py",)),
    Mutant("S2d", "SWSC-08 every ATTACH refused, :memory: included", "authorizer.py",
           "_PRIVATE_DATABASE_NAMES: Final = frozenset({\"\", \":memory:\"})", "_PRIVATE_DATABASE_NAMES: Final = frozenset({\"\"})",
           (T + "test_writer_guard.py",)),
    Mutant("S3", "SWSC-08 DETACH allowed on the writer", "authorizer.py",
           "        if action == sqlite3.SQLITE_DETACH:\n            return sqlite3.SQLITE_DENY\n", "",
           (T + "test_writer_guard.py",)),
    Mutant("S4", "SWSC-08 wal_checkpoint allowed on the writer", "authorizer.py",
           "if name == _CHECKPOINT_PRAGMA or (name in _WRITER_GUARDED_PRAGMAS and arg2 is not None):",
           "if name in _WRITER_GUARDED_PRAGMAS and arg2 is not None:",
           (T + "test_writer_guard.py",)),
    Mutant("S5", "SWSC-08 journal_mode setter allowed", "authorizer.py",
           "{\"journal_mode\", \"locking_mode\", \"synchronous\", \"query_only\", \"wal_autocheckpoint\"}",
           "{\"locking_mode\", \"synchronous\", \"query_only\", \"wal_autocheckpoint\"}",
           (T + "test_writer_guard.py",)),
    Mutant("S6", "SWSC-08 locking_mode setter allowed", "authorizer.py",
           "{\"journal_mode\", \"locking_mode\", \"synchronous\", \"query_only\", \"wal_autocheckpoint\"}",
           "{\"journal_mode\", \"synchronous\", \"query_only\", \"wal_autocheckpoint\"}",
           (T + "test_writer_guard.py",)),
    Mutant("S7", "SWSC-08 synchronous setter allowed", "authorizer.py",
           "{\"journal_mode\", \"locking_mode\", \"synchronous\", \"query_only\", \"wal_autocheckpoint\"}",
           "{\"journal_mode\", \"locking_mode\", \"query_only\", \"wal_autocheckpoint\"}",
           (T + "test_writer_guard.py",)),
    Mutant("S8", "SWSC-08 query_only setter allowed", "authorizer.py",
           "{\"journal_mode\", \"locking_mode\", \"synchronous\", \"query_only\", \"wal_autocheckpoint\"}",
           "{\"journal_mode\", \"locking_mode\", \"synchronous\", \"wal_autocheckpoint\"}",
           (T + "test_writer_guard.py",)),
    Mutant("S9", "SWSC-08 wal_autocheckpoint setter allowed", "authorizer.py",
           "{\"journal_mode\", \"locking_mode\", \"synchronous\", \"query_only\", \"wal_autocheckpoint\"}",
           "{\"journal_mode\", \"locking_mode\", \"synchronous\", \"query_only\"}",
           (T + "test_writer_guard.py",)),
    Mutant("S10", "SWSC-08 reads of guarded pragmas refused too", "authorizer.py",
           "name in _WRITER_GUARDED_PRAGMAS and arg2 is not None", "name in _WRITER_GUARDED_PRAGMAS",
           (T + "test_writer_guard.py",)),
    Mutant("S11", "SWSC-08 checkpoint does not lift the deny-list", "connection.py",
           "        with self._authorizer.store_statement():\n            row = conn.execute(",
           "        if True:\n            row = conn.execute(",
           (T + "test_writer_guard.py", T + "test_opener.py")),
    Mutant("S12", "SWSC-08 refusal not translated", "connection.py",
           "            raise StatementRefusedError(f\"writer connection refused: {sql!r}\") from exc",
           "            raise",
           (T + "test_writer_guard.py",)),
    Mutant("R1", "SWSC-15 record not flushed", "writer_lock.py",
           "        os.fsync(fd)\n", "",
           (T + "test_writer_lock.py",)),
    Mutant("R2", "SWSC-15 waiting mode ignored by Store", "store.py",
           "acquisition = lock.acquire(wait_for_dead_holder=wait_for_dead_holder)", "acquisition = lock.acquire()",
           (T + "test_writer_lock.py",)),
]


def prepare() -> None:
    if SCRATCH.exists():
        shutil.rmtree(SCRATCH)
    SCRATCH.mkdir(parents=True)
    shutil.copy(ROOT / "pyproject.toml", SCRATCH / "pyproject.toml")
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc")
    shutil.copytree(ROOT / "src", SCRATCH / "src", ignore=ignore)
    shutil.copytree(ROOT / "tests", SCRATCH / "tests", ignore=ignore)


def run(mutant: Mutant) -> str:
    target = SCRATCH / STORE / mutant.file
    original = (ROOT / STORE / mutant.file).read_text(encoding="utf-8")
    if original.count(mutant.old) != mutant.count:
        return f"NOT-APPLIED (pattern found {original.count(mutant.old)} times)"
    target.write_text(original.replace(mutant.old, mutant.new), encoding="utf-8", newline="\n")
    try:
        env = dict(os.environ, PYTHONPATH=str(SCRATCH / "src"), PYTHONDONTWRITEBYTECODE="1")
        result = subprocess.run(  # noqa: S603
            [str(PY), "-m", "pytest", *mutant.tests, "-p", "no:cacheprovider", "-q", "-x",
             "--rootdir", str(SCRATCH), "-c", str(SCRATCH / "pyproject.toml")],
            cwd=SCRATCH, env=env, capture_output=True, text=True, encoding="utf-8", check=False,
            timeout=600,
        )
    finally:
        target.write_text(original, encoding="utf-8", newline="\n")
    lines = [line for line in result.stdout.splitlines() if line.startswith(("FAILED", "ERROR"))]
    summary = result.stdout.strip().splitlines()[-1] if result.stdout.strip() else result.stderr[-200:]
    if result.returncode == 0:
        return f"SURVIVED | {summary}"
    first = lines[0] if lines else summary
    return f"KILLED | {first[:160]}"


def main() -> None:
    wanted = set(sys.argv[1:])
    prepare()
    probe = subprocess.run(  # noqa: S603
        [str(PY), "-c", "import trader.store as s; print(s.__file__)"],
        cwd=SCRATCH, env=dict(os.environ, PYTHONPATH=str(SCRATCH / "src")),
        capture_output=True, text=True, encoding="utf-8", check=False,
    )
    print("scratch import resolves to:", probe.stdout.strip())
    for mutant in MUTANTS:
        if wanted and mutant.ident not in wanted:
            continue
        print(f"{mutant.ident} | {mutant.finding} | {run(mutant)}", flush=True)


if __name__ == "__main__":
    main()
