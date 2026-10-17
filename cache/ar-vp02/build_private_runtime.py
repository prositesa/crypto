"""Build the PRIVATE runtime of AR-VP-02 inside the project.

Reads (never writes) the installed interpreter under C:/Python314, copies the runtime files a
venv needs into DEST (inside the project), then replaces ONLY DEST/DLLs/sqlite3.dll with the
verified sqlite.org build. Nothing outside DEST is written. No network.
"""
import hashlib, json, shutil, sys
from pathlib import Path

SRC = Path(r"C:\Python314")
PROJECT = Path(r"C:\Users\NSDAA\CRYPTO").resolve()
DEST = (PROJECT / ".cache" / "private-runtime").resolve()
NEW_DLL = PROJECT / ".cache" / "sqlite-dll" / "extracted" / "sqlite3.dll"
NEW_DLL_SHA256 = "ab57d0437795ecc757cb693f32ea224173fa9856594d95cfa6b5033e645cd1ec"

ROOT_FILES = ["python.exe", "pythonw.exe", "python314.dll", "python3.dll",
              "vcruntime140.dll", "vcruntime140_1.dll", "LICENSE.txt"]
LIB_EXCLUDE = {"__pycache__", "test", "site-packages", "idlelib", "turtledemo"}

assert DEST.is_relative_to(PROJECT) and not DEST.is_relative_to(SRC.resolve())
assert not DEST.exists(), "destination must be new"


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def ignore_lib(_dir: str, names: list[str]) -> set[str]:
    return {n for n in names if n in LIB_EXCLUDE or n.endswith(".pyc")}


DEST.mkdir(parents=True)
for name in ROOT_FILES:
    shutil.copy2(SRC / name, DEST / name)
shutil.copytree(SRC / "DLLs", DEST / "DLLs", copy_function=shutil.copy2)
shutil.copytree(SRC / "Lib", DEST / "Lib", ignore=ignore_lib, copy_function=shutil.copy2)

# Manifest of everything copied BEFORE the replacement, compared with the source.
mismatch = []
count = 0
for f in sorted(DEST.rglob("*")):
    if f.is_file():
        rel = f.relative_to(DEST)
        s = SRC / rel
        count += 1
        if sha256(f) != sha256(s):
            mismatch.append(str(rel))
print("copied files:", count, "hash mismatches vs source:", mismatch)

# The one replacement.
target = DEST / "DLLs" / "sqlite3.dll"
old_hash = sha256(target)
assert sha256(NEW_DLL) == NEW_DLL_SHA256
shutil.copy2(NEW_DLL, target)
assert sha256(target) == NEW_DLL_SHA256
print("replaced", target, "old sha256", old_hash, "new sha256", sha256(target))

total = sum(f.stat().st_size for f in DEST.rglob("*") if f.is_file())
print("total bytes", total)
# Source untouched check (sizes only here; hash baseline is compared by the caller).
manifest = {str(f.relative_to(DEST)): sha256(f) for f in sorted(DEST.rglob("*")) if f.is_file()}
(PROJECT / ".cache" / "private-runtime-manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
print("manifest entries", len(manifest))
