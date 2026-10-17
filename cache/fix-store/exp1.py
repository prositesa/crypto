"""Scratch: how does Windows spell the same file? (stdlib only)"""
import ctypes, os, shutil, stat, sys
from pathlib import Path

root = Path(r"C:\Users\NSDAA\CRYPTO\.cache\fix-store\exp1")
if root.exists():
    shutil.rmtree(root)
root.mkdir(parents=True)
db = root / "a_long_database_name.db"
db.write_bytes(b"")

def short(p):
    buf = ctypes.create_unicode_buffer(1024)
    n = ctypes.windll.kernel32.GetShortPathNameW(str(p), buf, 1024)
    return buf.value if n else ""

alias = root / "alias.db"
os.link(db, alias)
spellings = {
    "plain": db,
    "upper": root / "A_LONG_DATABASE_NAME.DB",
    "trailing dot": Path(str(db) + "."),
    "trailing space": Path(str(db) + " "),
    "short": Path(short(db)),
    "ads": Path(str(db) + "::$DATA"),
    "hardlink": alias,
    "dir trailing dot": Path(str(root) + ".") / db.name,
}
for name, p in spellings.items():
    try:
        fd = os.open(p, os.O_RDWR | os.O_BINARY)
    except OSError as e:
        print(f"{name:18} open failed: {e}")
        continue
    st = os.fstat(fd)
    os.close(fd)
    try:
        real = os.path.realpath(p)
    except OSError as e:
        real = f"ERR {e}"
    print(f"{name:18} ino={st.st_ino} dev={st.st_dev} nlink={st.st_nlink}\n{'':18} realpath={real}")
print("st_file_attributes", os.lstat(db).st_file_attributes)
