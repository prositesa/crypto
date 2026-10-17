import ctypes, msvcrt, os, subprocess, sys, tempfile, pathlib, collections
from ctypes import wintypes
k32 = ctypes.WinDLL("kernel32", use_last_error=True)
k32.OpenProcess.restype = wintypes.HANDLE
k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
k32.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
k32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
k32.CloseHandle.argtypes = [wintypes.HANDLE]
PROCESS_TERMINATE = 1; SYNCHRONIZE = 0x100000; INFINITE = 0xFFFFFFFF

def kill_pid(pid):
    h = k32.OpenProcess(PROCESS_TERMINATE | SYNCHRONIZE, False, pid)
    assert h, ctypes.get_last_error()
    try:
        assert k32.TerminateProcess(h, 1)
        assert k32.WaitForSingleObject(h, INFINITE) == 0
    finally:
        k32.CloseHandle(h)

d = pathlib.Path(tempfile.mkdtemp(dir="."))
lock = d / "x.lock"
def try_lock(path):
    fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_BINARY)
    try:
        os.lseek(fd, 1 << 20, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        return fd
    except OSError:
        os.close(fd)
        return None
for variant in ("kill real pid", "kill launcher only"):
    hist = collections.Counter()
    for i in range(200):
        p = subprocess.Popen([sys.executable, "-I", "child_lock2.py", str(lock)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        line = p.stdout.readline().split()
        assert line[0] == "READY"
        realpid = int(line[1])
        assert try_lock(lock) is None
        if variant == "kill real pid":
            kill_pid(realpid)
            p.wait()
        else:
            p.kill(); p.wait()
        spins = 0
        while True:
            fd = try_lock(lock); spins += 1
            if fd is not None: os.close(fd); break
        hist[spins] += 1
    print(variant, "launcher pid != real pid:", p.pid != realpid, dict(sorted(hist.items())))
