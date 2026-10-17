import pathlib

s = pathlib.Path("src/trader/store/store.py")
t = s.read_text(encoding="utf-8")
t = t.replace("            self._result_sw1(writer_problems),", "            self._result_sw1([*writer_problems, *lock_problems]),")
s.write_text(t, encoding="utf-8", newline="\n")

w = pathlib.Path("src/trader/store/writer_lock.py")
u = w.read_text(encoding="utf-8")
old = u[u.index("* the OS releases it when the holder dies"):u.index("* the lock byte lies far beyond")]
new = '''* the OS releases it when the holder dies, however it dies (kill, crash, power loss): a stale lock
  file never blocks the next start. Measured (docs/evidence/step-1b/ar-vp-experiments.md): once
  the dead process object is signalled, the next attempt succeeds at once (200 of 200). The Win32
  documentation of ``LockFile`` says the unlock time "depends upon available system resources",
  which is why ``wait_for_dead_holder`` exists;
'''
u = u.replace(old, new)
u = u.replace('''        ``wait_for_dead_holder`` blocks inside the C runtime (``LK_LOCK``: up to ten attempts one
        second apart, then it gives up) so that a holder that was killed a moment ago has time to
        be reaped by the OS. Without it the call never waits.''', '''        ``wait_for_dead_holder`` blocks inside the C runtime (``LK_LOCK``: up to ten attempts one
        second apart, then it gives up) so that a holder that was killed a moment ago has time to
        be reaped by the OS (the Win32 documentation of ``LockFile`` gives no bound). Without it
        the call never waits.''')
w.write_text(u, encoding="utf-8", newline="\n")

# tests support: kill the real interpreter by pid
p = pathlib.Path("tests/unit/store/support.py")
v = p.read_text(encoding="utf-8")
v = v.replace('''import hashlib
import subprocess
import sys
from pathlib import Path
''', '''import ctypes
import hashlib
import subprocess
import sys
from ctypes import wintypes
from pathlib import Path
''')
v = v.replace('''def sha256_of(path: Path) -> str:''', '''PROCESS_TERMINATE = 0x0001
SYNCHRONIZE = 0x00100000
INFINITE = 0xFFFFFFFF
WAIT_OBJECT_0 = 0
KILLED_EXIT_CODE = 1
READY_FIELDS = 2


def terminate_and_wait(pid: int) -> None:
    """``TerminateProcess`` on ``pid`` and block until the process object is signalled.

    The venv's ``python.exe`` is a launcher that starts the real interpreter as a child, so
    ``Popen.pid`` is not the process that holds the lock; the child reports its own pid.
    """
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
    kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel32.OpenProcess(PROCESS_TERMINATE | SYNCHRONIZE, False, pid)  # noqa: FBT003
    if not handle:
        message = f"OpenProcess({pid}) failed: {ctypes.get_last_error()}"
        raise OSError(message)
    try:
        if not kernel32.TerminateProcess(handle, KILLED_EXIT_CODE):
            message = f"TerminateProcess({pid}) failed: {ctypes.get_last_error()}"
            raise OSError(message)
        if kernel32.WaitForSingleObject(handle, INFINITE) != WAIT_OBJECT_0:
            message = f"waiting for process {pid} failed"
            raise OSError(message)
    finally:
        kernel32.CloseHandle(handle)


def sha256_of(path: Path) -> str:''', 1)
v = v.replace('''    def kill(self) -> None:
        """Terminate the child the hard way (``TerminateProcess``: no cleanup runs in it)."""
        self.process.kill()
        self.process.wait()
''', '''    def read_ready(self) -> int:
        """Block until the child prints ``READY <pid>``; return the pid of the real interpreter."""
        fields = self.read_line().split()
        if len(fields) != READY_FIELDS or fields[0] != "READY":
            message = f"unexpected answer from child: {fields}"
            raise AssertionError(message)
        self.real_pid = int(fields[1])
        return self.real_pid

    def kill(self) -> None:
        """Terminate the real interpreter the hard way (no cleanup runs in it) and wait for it."""
        terminate_and_wait(self.real_pid)
        self.process.wait()
''')
v = v.replace('''        """Wrap a started process."""
        self.process = process
''', '''        """Wrap a started process."""
        self.process = process
        self.real_pid = process.pid
''')
p.write_text(v, encoding="utf-8", newline="\n")

q = pathlib.Path("tests/unit/store/test_single_writer.py")
x = q.read_text(encoding="utf-8")
x = x.replace('''    assert child.read_line().startswith("READY ")
    with Store(clock) as store, pytest.raises(WriterLockHeldError) as refused:
        store.open_writer(core_settings)
    assert refused.value.holder is not None
    assert refused.value.holder.pid == child.process.pid''', '''    real_pid = child.read_ready()
    with Store(clock) as store, pytest.raises(WriterLockHeldError) as refused:
        store.open_writer(core_settings)
    assert refused.value.holder is not None
    assert refused.value.holder.pid == real_pid''')
q.write_text(x, encoding="utf-8", newline="\n")
