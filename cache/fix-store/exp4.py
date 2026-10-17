import os, sys, tempfile, ctypes, _winapi
for d in os.listdrives():
    t = ctypes.windll.kernel32.GetDriveTypeW(d)
    print(d, "type", t, "isdir", os.path.isdir(d))
base = tempfile.mkdtemp(prefix="exp4-", dir=r"C:\Users\NSDAA\CRYPTO\.cache\fix-store")
link = os.path.join(base, "link")
try:
    _winapi.CreateJunction("D:\\", link)
    print("junction ok; realpath:", os.path.realpath(os.path.join(link, "core.db")))
    print("abspath:", os.path.abspath(os.path.join(link, "core.db")))
    os.rmdir(link)
except Exception as e:
    print("junction failed", type(e).__name__, e)
try:
    os.symlink(os.path.join(base, "t"), os.path.join(base, "s"))
    print("symlink ok")
except OSError as e:
    print("symlink:", e)
print(hasattr(_winapi, "CreateJunction"))
