import msvcrt, os, subprocess, sys, tempfile, pathlib
d = pathlib.Path(tempfile.mkdtemp(dir="."))
lock = d / "x.lock"
def try_lock(path):
    fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_BINARY)
    try:
        os.lseek(fd, 1 << 20, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        return fd
    except OSError as e:
        os.close(fd)
        return e
fails = 0
N = 300
for i in range(N):
    p = subprocess.Popen([sys.executable, "-I", "child_lock.py", str(lock)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    assert p.stdout.readline().strip() == "READY"
    r = try_lock(lock)
    assert isinstance(r, OSError), "second acquire should fail while held"
    if i == 0: print("refused with", repr(r), r.errno, getattr(r, 'winerror', None))
    # reading the info while locked
    info = open(lock, "rb").read()
    p.kill(); p.wait()
    r2 = try_lock(lock)
    if isinstance(r2, OSError):
        fails += 1
    else:
        os.close(r2)
print("immediate reacquire failures after kill:", fails, "of", N)
# same-process second handle
fd1 = try_lock(lock); fd2 = try_lock(lock)
print("same process 2nd:", type(fd1).__name__, type(fd2).__name__)
os.close(fd1)
fd3 = try_lock(lock); print("after close:", type(fd3).__name__)
