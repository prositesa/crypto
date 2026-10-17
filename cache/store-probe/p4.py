import msvcrt, os, subprocess, sys, tempfile, pathlib, time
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
        return None
times = []
for i in range(200):
    p = subprocess.Popen([sys.executable, "-I", "child_lock.py", str(lock)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    assert p.stdout.readline().strip() == "READY"
    p.kill(); p.wait()
    t0 = time.perf_counter(); spins = 0
    while True:
        fd = try_lock(lock); spins += 1
        if fd is not None: os.close(fd); break
    times.append((time.perf_counter()-t0)*1000)
times.sort()
print("ms to reacquire after wait(): min %.3f p50 %.3f p90 %.3f max %.3f" % (times[0], times[len(times)//2], times[int(len(times)*.9)], times[-1]))
# LK_LOCK variant
def try_lock_blocking(path):
    fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_BINARY)
    os.lseek(fd, 1 << 20, os.SEEK_SET)
    msvcrt.locking(fd, msvcrt.LK_LOCK, 1)
    return fd
slow = 0
for i in range(100):
    p = subprocess.Popen([sys.executable, "-I", "child_lock.py", str(lock)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    assert p.stdout.readline().strip() == "READY"
    p.kill(); p.wait()
    t0 = time.perf_counter()
    fd = try_lock_blocking(lock); os.close(fd)
    if time.perf_counter()-t0 > .5: slow += 1
print("LK_LOCK took >0.5s in", slow, "of 100")
