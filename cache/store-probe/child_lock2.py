import msvcrt, os, sys
p = sys.argv[1]
fd = os.open(p, os.O_RDWR | os.O_CREAT | os.O_BINARY)
os.lseek(fd, 1 << 20, os.SEEK_SET)
msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
sys.stdout.write("READY %d\n" % os.getpid()); sys.stdout.flush()
sys.stdin.readline()
