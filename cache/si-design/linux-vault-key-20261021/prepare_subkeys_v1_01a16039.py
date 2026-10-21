"""Build one derive-only cache snapshot; preserve the accepted header snapshot."""

from pathlib import Path
import hashlib
import json
import shutil

here = Path(__file__).resolve().parent
old = here / "file-header-v1"
new = here / "subkeys-v1"
new.mkdir()
shutil.copytree(old / "source", new / "source")
pins = {
    p.relative_to(old / "source").as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
    for p in sorted((old / "source").rglob("*"))
    if p.is_file()
}
assert len(pins) == 26
(new / "base-pins.json").write_bytes((json.dumps(pins, indent=2) + "\n").encode())
for name in ["run_inner.py", "run_linux.py", "pytest.ini"]:
    raw = (old / name).read_text()
    if name == "run_inner.py":
        raw = raw.replace("'memory','fileformat']", "'memory','fileformat','subkeys']")
        raw = raw.replace("test_file_header.py", "test_subkeys.py")
    if name == "run_linux.py":
        raw = raw.replace("si3-file-header", "si3-subkeys")
        raw = raw.replace(
            "CACHE ONLY new pure64 header test module; no earlier foundation test rerun or cryptography/authentication/storage/full SI3 acceptance",
            "CACHE ONLY derive-only new subkeys test module; no earlier foundation test rerun or file crypto/storage/full SI3 acceptance",
        )
    (new / name).write_bytes(raw.encode())
print(new)
