"""Offline re-check of the AR-VP-02 download record (throwaway, .cache). No network."""
import hashlib
import pathlib
import zipfile

root = pathlib.Path("C:/Users/NSDAA/CRYPTO/.cache/sqlite-dll")
print("files in .cache/sqlite-dll:", sorted(p.name for p in root.iterdir()))
zips = list(root.glob("*.zip"))
assert len(zips) == 1, zips
z = zips[0]
data = z.read_bytes()
print("archive:", z.name, len(data), "bytes")
print("SHA3-256:", hashlib.sha3_256(data).hexdigest())
print("published:", "deddee963c810d1eeac3ce5e15c7c41da21a1c54d7a39cf54fbf577d2f50de3a")
print("equal:", hashlib.sha3_256(data).hexdigest() == "deddee963c810d1eeac3ce5e15c7c41da21a1c54d7a39cf54fbf577d2f50de3a")
print("SHA-256 archive:", hashlib.sha256(data).hexdigest())
with zipfile.ZipFile(z) as zf:
    print("members:", [(i.filename, i.file_size) for i in zf.infolist()], "testzip:", zf.testzip())
ext = root / "extracted" / "sqlite3.dll"
print("extracted dll sha256:", hashlib.sha256(ext.read_bytes()).hexdigest(), ext.stat().st_size)
priv = pathlib.Path("C:/Users/NSDAA/CRYPTO/.cache/private-runtime/DLLs/sqlite3.dll")
print("private runtime dll sha256:", hashlib.sha256(priv.read_bytes()).hexdigest())
stock = pathlib.Path("C:/Python314/DLLs/sqlite3.dll")
print("stock dll sha256:", hashlib.sha256(stock.read_bytes()).hexdigest(), "mtime", stock.stat().st_mtime)
