"""Mutation check: each mutation must make at least one test fail (tests must be able to fail)."""

import pathlib
import shutil
import subprocess
import sys

ROOT = pathlib.Path("C:/Users/NSDAA/CRYPTO")
PY = str(ROOT / ".venv/Scripts/python.exe")
STORE = ROOT / "src/trader/store"

MUTATIONS = [
    ("grade: 3.50 backport patch 7 -> 6", "constants.py", "{(3, 50): 7, (3, 44): 6}", "{(3, 50): 6, (3, 44): 6}"),
    ("grade: mainline fix 3.51.3 -> 3.51.2", "constants.py", "MAINLINE_FIRST_FIXED: Final[SqliteVersion] = (3, 51, 3)", "MAINLINE_FIRST_FIXED: Final[SqliteVersion] = (3, 51, 2)"),
    ("grade: BUILD_VERIFIED not accepted", "grade.py", "frozenset({InvariantStatus.VERIFIED, InvariantStatus.BUILD_VERIFIED})", "frozenset({InvariantStatus.VERIFIED})"),
    ("grade: planned writers ignored", "grade.py", "if planned_writers_per_file != SINGLE_WRITER_COUNT:", "if False:"),
    ("lock: msvcrt.locking skipped (no mutual exclusion)", "writer_lock.py", "            msvcrt.locking(fd, mode, LOCK_REGION_LENGTH)\n", "            pass\n"),
    ("lock: record not blanked on release", "writer_lock.py", "        try:\n            os.ftruncate(fd, 0)\n        finally:\n            self._unlock_and_close(fd)", "        try:\n            pass\n        finally:\n            self._unlock_and_close(fd)"),
    ("lock: verify_still_held always True", "writer_lock.py", "        if self._fd is None or sys.platform != \"win32\":\n            return False", "        return True\n        if self._fd is None or sys.platform != \"win32\":\n            return False"),
    ("authorizer: wal_checkpoint allowed", "authorizer.py", "    if action == sqlite3.SQLITE_PRAGMA and arg1 is not None:\n", "    if action == sqlite3.SQLITE_PRAGMA and arg1 is not None and arg1.lower() == 'wal_checkpoint':\n        return sqlite3.SQLITE_OK\n    if action == sqlite3.SQLITE_PRAGMA and arg1 is not None:\n"),
    ("authorizer: default allow", "authorizer.py", "    return sqlite3.SQLITE_DENY\n", "    return sqlite3.SQLITE_OK\n"),
    ("reader: opened read-write (mode=rw)", "connection.py", "_database_uri(settings.path, \"ro\")", "_database_uri(settings.path, \"rw\")"),
    ("reader: query_only not set", "connection.py", "    conn.execute(f\"PRAGMA query_only={QUERY_ONLY_ON}\").close()\n", "    pass\n"),
    ("writer: synchronous not applied", "connection.py", "    conn.execute(f\"PRAGMA synchronous={settings.synchronous.value}\").close()\n", "    pass\n"),
    ("writer: foreign_keys not applied", "connection.py", "    conn.execute(f\"PRAGMA foreign_keys={FOREIGN_KEYS_ON}\").close()\n    conn.execute(f\"PRAGMA busy_timeout={settings.busy_timeout_ms}\").close()\n    conn.execute(f\"PRAGMA wal_autocheckpoint", "    conn.execute(f\"PRAGMA busy_timeout={settings.busy_timeout_ms}\").close()\n    conn.execute(f\"PRAGMA wal_autocheckpoint"),
    ("writer: DEFENSIVE not applied", "connection.py", "    conn.setconfig(sqlite3.SQLITE_DBCONFIG_DEFENSIVE, True)  # noqa: FBT003\n", "    pass\n"),
    ("writer: transaction does not roll back", "connection.py", "            if _in_transaction(conn):\n                conn.execute(\"ROLLBACK\").close()\n            raise", "            raise"),
    ("store: no re-grade after open (BLOCKER ignored)", "store.py", "        if record.grade is SqliteGrade.BLOCKER:", "        if False:"),
    ("store: unreadable version not refused", "store.py", "        if parsed is None:\n            record = grade_release(", "        if False:\n            record = grade_release("),
    ("store: reader opened before volume check skipped", "store.py", "        require_local_fixed_volume(path)\n", "        pass\n"),
    ("store: SW-2 not checked", "store.py", "                if not reader.checkpoint_is_refused():\n                    problems.append(f\"{name}: wal_checkpoint is not refused\")\n", "                pass\n"),
    ("store: close order writer first (WAL left behind)", "store.py", "handles: list[ReaderConnection | WriterConnection] = [*self._readers, *self._writers.values()]", "handles: list[ReaderConnection | WriterConnection] = [*self._writers.values(), *self._readers]"),
]

SELECT = sys.argv[1:] or None
survivors = []
for label, filename, old, new in MUTATIONS:
    if SELECT and not any(token in label for token in SELECT):
        continue
    target = STORE / filename
    original = target.read_text(encoding="utf-8")
    if old not in original:
        print(f"SKIP (pattern not found) {label}")
        survivors.append(label + " [pattern not found]")
        continue
    backup = ROOT / ".cache/store-probe" / (filename + ".bak")
    shutil.copy(target, backup)
    try:
        target.write_text(original.replace(old, new, 1), encoding="utf-8", newline="\n")
        done = subprocess.run(
            [PY, "-m", "pytest", "tests/unit/store", "-p", "no:cacheprovider", "-q", "-x", "--no-header"],
            cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
        )
        killed = done.returncode != 0
        last = [line for line in done.stdout.splitlines() if line.strip()][-1] if done.stdout.strip() else done.stderr[-200:]
        print(("KILLED  " if killed else "SURVIVED") + f" {label} -> {last}")
        if not killed:
            survivors.append(label)
    finally:
        shutil.copy(backup, target)
print("survivors:", survivors)
