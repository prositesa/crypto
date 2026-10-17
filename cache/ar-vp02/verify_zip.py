"""Verify the downloaded archive against the hash and size the sqlite.org page publishes, then extract safely."""
import hashlib, sys, zipfile
from pathlib import Path

EXPECTED_SHA3_256 = "deddee963c810d1eeac3ce5e15c7c41da21a1c54d7a39cf54fbf577d2f50de3a"  # download.html, 2026-10-09
EXPECTED_SIZE = 1370147
ALLOWED_MEMBERS = {"sqlite3.def", "sqlite3.dll"}

zip_path = Path(sys.argv[1])
out_dir = Path(sys.argv[2])
data = zip_path.read_bytes()
sha3 = hashlib.sha3_256(data).hexdigest()
print("size", len(data), "expected", EXPECTED_SIZE, "match", len(data) == EXPECTED_SIZE)
print("sha3_256", sha3)
print("expected", EXPECTED_SHA3_256, "match", sha3 == EXPECTED_SHA3_256)
print("sha256  ", hashlib.sha256(data).hexdigest())
if sha3 != EXPECTED_SHA3_256 or len(data) != EXPECTED_SIZE:
    sys.exit("HASH OR SIZE MISMATCH - not extracting")
with zipfile.ZipFile(zip_path) as zf:
    for info in zf.infolist():
        print("member", repr(info.filename), info.file_size, info.compress_size, info.date_time)
    names = {i.filename for i in zf.infolist()}
    if not names <= ALLOWED_MEMBERS:
        sys.exit(f"unexpected members {names - ALLOWED_MEMBERS} - not extracting")
    assert zf.testzip() is None
    out_dir.mkdir(parents=True, exist_ok=False)
    for info in zf.infolist():
        (out_dir / info.filename).write_bytes(zf.read(info))
for p in sorted(out_dir.iterdir()):
    print("extracted", p.name, p.stat().st_size, hashlib.sha256(p.read_bytes()).hexdigest())
