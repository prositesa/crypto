import os, sys, stat, tempfile
d = tempfile.mkdtemp(dir="/scratch")
loop = os.path.join(d, "loop.db")
os.symlink("loop.db", loop)
print("loop realpath", os.path.realpath(loop), os.path.realpath(loop) == loop)
print("fsenc", sys.getfilesystemencoding(), sys.flags.utf8_mode)
f = os.path.join(d, "core.db")
fd = os.open(f, os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o644)
os.close(fd)
fdr = os.open(f, os.O_RDONLY)
alias = f"/proc/self/fd/{fdr}"
st = os.lstat(alias)
print("procfd lstat islnk", stat.S_ISLNK(st.st_mode), os.path.realpath(alias))
print("double slash", os.path.realpath("/" + f))
print("etc hostname", os.stat("/etc/hostname").st_dev, os.stat("/etc").st_dev, os.stat("/etc/hostname").st_nlink)
try:
    os.fsencode("é")
    print("fsencode ok")
except UnicodeEncodeError as e:
    print("fsencode fails", e)
print(os.pathconf("/scratch", "PC_NAME_MAX"), os.pathconf("/scratch", "PC_PATH_MAX"))
