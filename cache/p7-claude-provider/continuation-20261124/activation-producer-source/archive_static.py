"""Archive static receipts/source and inventory the disposable owned projection."""

import hashlib
import json
import zipfile
from pathlib import Path

OUT = Path(__file__).parent


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


inventories = []
for name in ("typing-projection", "mypy-cache"):
    directory = OUT / name
    assert directory.resolve().is_relative_to(OUT.resolve())
    files = []
    for path in sorted(directory.rglob("*")):
        assert not path.is_symlink()
        if path.is_file():
            data = path.read_bytes()
            files.append({"path": str(path.relative_to(directory)).replace("\\", "/"), "bytes": len(data), "sha256": sha(data)})
    inventories.append({"path": str(directory), "files": files, "bytes": sum(row["bytes"] for row in files), "purpose": "owned disposable static analysis projection/cache only"})
(OUT / "projection-inventory.json").write_text(json.dumps(inventories, indent=2) + "\n", encoding="utf-8")

paths = [path for path in (OUT / "source").rglob("*") if path.is_file()]
paths += [OUT / name for name in ("README.md", "prepare_static.py", "typing_check.py", "package_source.py", "archive_static.py", "static-result.json", "typing-result.json", "source-package.json", "export-owner-81dd.full-index.patch", "projection-inventory.json")]
archive = OUT / "static-source-evidence.zip"
members = {}
with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as opened:
    for path in sorted(paths):
        name = str(path.relative_to(OUT)).replace("\\", "/")
        data = path.read_bytes()
        opened.writestr(name, data)
        members[name] = sha(data)
with zipfile.ZipFile(archive) as opened:
    assert opened.testzip() is None
    assert set(opened.namelist()) == set(members)
    for name, expected in members.items():
        assert sha(opened.read(name)) == expected
record = {"archive": str(archive), "sha256": sha(archive.read_bytes()), "members": members, "crc_and_all_member_bytes_verified": True, "owned_disposable_paths": [{"path": row["path"], "files": len(row["files"]), "bytes": row["bytes"]} for row in inventories], "cleanup": "PENDING_ABSOLUTE_OWNED_PATH_CHECK"}
(OUT / "static-archive.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
print(json.dumps(record, indent=2))
