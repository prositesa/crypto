"""Byte-verify the public-recorder task evidence; never archive chat sessions."""
import hashlib
import json
import os
from pathlib import Path
import re
import zipfile

CANON = Path("C:/Users/NSDAA/CRYPTO")
areas = [CANON / ".cache/integration" / name for name in (
    "public-data-final-20261125", "okx-margin-reload-20261125")]
files = {}
protected = re.compile(r"(?:^|/)bootstrap[^/]*\.toml$", re.IGNORECASE)


def add(path):
    relative = path.relative_to(CANON).as_posix()
    if protected.search(relative):
        raise RuntimeError("unexpected protected NAME in task evidence")
    assert not path.is_symlink() and not path.is_junction()
    files[relative] = path


for area in areas:
    for directory, directories, names in os.walk(area, followlinks=False):
        directories[:] = [name for name in directories if name != "__pycache__"]
        for name in names:
            relative = Path(directory).relative_to(CANON).as_posix() + "/" + name
            if protected.search(relative):
                raise RuntimeError("protected NAME refused before physical access")
            if name == "evidence-package.json":
                continue
            add(Path(directory) / name)
    config = json.loads((area / "qualified-release.json").read_bytes())
    for relative in config["qualifications"]:
        result_path = CANON / relative
        result = json.loads(result_path.read_bytes())
        assert result["status"] == "GREEN" and result["worktree_removed"] is True
        for path in (result_path, Path(result["receipt"]), Path(result["archive"])):
            add(path)
        assert hashlib.sha256(Path(result["archive"]).read_bytes()).hexdigest() == result["archive_sha256"]

before = {name: {"sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                 "bytes": path.stat().st_size} for name, path in files.items()}
destination = CANON / ".cache/integration/run-logs/PUBLIC-RECORDERS-DELIVERY-20261125.zip"
with zipfile.ZipFile(destination, "x", compression=zipfile.ZIP_DEFLATED) as output:
    for name, path in files.items():
        output.write(path, name)
    output.writestr("EVIDENCE-MANIFEST.json", json.dumps(before, indent=2))
with zipfile.ZipFile(destination) as saved:
    assert saved.testzip() is None
    assert set(saved.namelist()) == set(files) | {"EVIDENCE-MANIFEST.json"}
    for name, path in files.items():
        assert hashlib.sha256(saved.read(name)).hexdigest() == before[name]["sha256"]
        assert hashlib.sha256(path.read_bytes()).hexdigest() == before[name]["sha256"]
proof = {"format": 1, "archive": str(destination),
         "sha256": hashlib.sha256(destination.read_bytes()).hexdigest(),
         "members": len(files) + 1, "byte_crc_source_recheck": True,
         "conversation_or_session_archival": False}
with (areas[1] / "evidence-package.json").open("x", encoding="utf-8") as output:
    json.dump(proof, output, indent=2)
    output.write("\n")
print(json.dumps(proof))
