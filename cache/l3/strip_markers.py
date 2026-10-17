import re
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO/tests/unit/store")
NAMES = [
    "test_opener.py", "test_reader.py", "test_single_writer.py", "test_writer_guard.py",
    "test_child_watchdog.py", "test_fault_kill.py", "test_pragma_guards.py",
    "test_support_bounded_waits.py", "test_store_properties.py", "test_error_translation.py",
    "test_vp07.py", "test_database_aliases.py",
]
for name in NAMES:
    path = ROOT / name
    s = path.read_text(encoding="utf-8")
    before = s
    s = s.replace("from tests.unit.store.support import windows_only\n", "")
    s = re.sub(r", windows_only\b", "", s)
    s = s.replace("    windows_only,\n", "")
    s = s.replace("pytestmark = windows_only\n\n", "")
    s = s.replace("pytestmark = windows_only\n", "")
    s = s.replace("@windows_only\n", "")
    assert "windows_only" not in s, name
    assert s != before, name
    path.write_text(s, encoding="utf-8", newline="\n")
    print("stripped", name)


def sub(path: Path, old: str, new: str) -> None:
    s = path.read_text(encoding="utf-8")
    assert s.count(old) == 1, (path.name, old[:80])
    path.write_text(s.replace(old, new), encoding="utf-8", newline="\n")


sub(
    ROOT / "test_database_aliases.py",
    '''deleted with their code.

The tests marked ``windows_only`` need the writer lock, which is still the Windows lock; task L3
ports it to ``fcntl.flock`` and removes the markers. Everything else runs now.
"""''',
    '''deleted with their code. The writer lock is ``fcntl.flock`` on the sidecar (task L3).
"""''',
)
sub(
    ROOT / "test_fault_kill.py",
    '''leaves one more row in an open transaction. The test kills the real interpreter with
``TerminateProcess``: no ``finally``, no ``atexit``, no WAL checkpoint, no lock release runs in it.
Nothing here sleeps: the parent reads a line from the child and waits on the dead process object.''',
    '''leaves one more row in an open transaction. The test kills the real interpreter with SIGKILL
through a pidfd: no ``finally``, no ``atexit``, no WAL checkpoint, no lock release runs in it.
Nothing here sleeps: the parent reads a line from the child and waits on the pidfd of the dead
process (support.py).''',
)
sub(
    ROOT / "test_support_bounded_waits.py",
    '''    """Before F12 ``dispose`` killed only the launcher: the interpreter kept its lock and pipes."""''',
    '''    """Before F12 ``dispose`` killed only the Windows venv launcher, and the interpreter kept its
    lock and pipes. On Linux there is no launcher; ``dispose`` must still end the interpreter it
    was told about, close the pipes and be safe to repeat."""''',
)
print("ok")
