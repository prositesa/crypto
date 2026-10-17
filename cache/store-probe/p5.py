import msvcrt, os, subprocess, sys, tempfile, pathlib, time, collections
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
for variant in ("plain", "refused-while-alive", "refused+read"):
    hist = collections.Counter()
    for i in range(200):
        p = subprocess.Popen([sys.executable, "-I", "child_lock.py", str(lock)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        assert p.stdout.readline().strip() == "READY"
        if variant != "plain":
            assert try_lock(lock) is None
        if variant == "refused+read":
            open(lock, "rb").read()
        p.kill(); p.wait()
        spins = 0
        while True:
            fd = try_lock(lock); spins += 1
            if fd is not None: os.close(fd); break
        hist[spins] += 1
    print(variant, dict(sorted(hist.items())))
