"""review2-rt: shift.py ROOT OFFSET: adds OFFSET to the owner and group of every entry under
ROOT (not following links, staying on one file system), keeping each mode, as a runtime with a
uid map "0 OFFSET N" would see an image extracted for it. Prints a count per original owner."""
import collections
import os
import stat
import sys

root, off = sys.argv[1], int(sys.argv[2])
dev = os.lstat(root).st_dev
seen = collections.Counter()


def shift(path):
    st = os.lstat(path)
    seen[(st.st_uid, st.st_gid)] += 1
    os.lchown(path, st.st_uid + off, st.st_gid + off)
    if not stat.S_ISLNK(st.st_mode):
        os.chmod(path, stat.S_IMODE(st.st_mode))  # chown clears set-uid and set-gid bits
    return st


shift(root)
for dirpath, dirnames, filenames in os.walk(root):
    keep = []
    for d in dirnames:
        p = os.path.join(dirpath, d)
        if os.lstat(p).st_dev == dev:
            keep.append(d)
    dirnames[:] = keep
    for name in dirnames + filenames:
        shift(os.path.join(dirpath, name))
print(dict(seen))
