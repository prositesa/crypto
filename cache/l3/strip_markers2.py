from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO/tests/unit/store")


def sub(path: Path, old: str, new: str, count: int = 1) -> None:
    s = path.read_text(encoding="utf-8")
    assert s.count(old) == count, (path.name, old[:80], s.count(old))
    path.write_text(s.replace(old, new), encoding="utf-8", newline="\n")


aliases = ROOT / "test_database_aliases.py"
sub(
    aliases,
    '''deleted with their code.

The tests marked ``windows_only`` need the writer lock, which is still the Windows lock; task L3
ports it to ``fcntl.flock`` and removes the markers. Everything else runs now.
"""''',
    '''deleted with their code. The writer lock is ``fcntl.flock`` on the sidecar (task L3).
"""''',
)
sub(aliases, "from tests.unit.store.support import windows_only\n", "")
sub(aliases, "@windows_only\n", "", count=8)
assert "windows_only" not in aliases.read_text(encoding="utf-8")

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
