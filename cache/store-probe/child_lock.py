import msvcrt, os, sys
p = sys.argv[1]
fd = os.open(p, os.O_RDWR | os.O_CREAT | os.O_BINARY)
os.lseek(fd, 1 << 20, os.SEEK_SET)
msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
os.lseek(fd, 0, os.SEEK_SET)
os.write(fd, b'{"pid": %d}' % os.getpid())
sys.stdout.write("READY\n"); sys.stdout.flush()
sys.stdin.readline()
