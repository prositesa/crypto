"""Archive CACHE-only proposal bytes; this is not a runtime qualification."""
import hashlib
import json
import zipfile
from pathlib import Path

AREA = Path(__file__).parent
names = ("PROPOSAL.json", "STATIC.json", "H3-NONCONSTRUCTOR.patch", "test_write_paths.py", "build_candidate.py", "static_prepare.py", "ruff.stdout.txt", "ruff.stderr.txt", "format.stdout.txt", "format.stderr.txt", "apply.stdout.txt", "apply.stderr.txt")
files = {name: AREA / name for name in names}
digests = {name: hashlib.sha256(path.read_bytes()).hexdigest() for name, path in files.items()}
archive = AREA / "H3-NONCONSTRUCTOR-CACHE.zip"
with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_DEFLATED) as saved:
    for name, path in files.items():
        saved.write(path, name)
with zipfile.ZipFile(archive) as saved:
    assert saved.testzip() is None and set(saved.namelist()) == set(files)
    assert {name: hashlib.sha256(saved.read(name)).hexdigest() for name in files} == digests
assert {name: hashlib.sha256(path.read_bytes()).hexdigest() for name, path in files.items()} == digests
record = {"status": "CACHE_ONLY_P5_RELEASE_REVIEW_MYPY_LINUX_PENDING", "archive": str(archive), "sha256": hashlib.sha256(archive.read_bytes()).hexdigest(), "members": digests, "byte_readback_CRC": "verified", "tracked_H3_written": False, "mypy_or_runtime_or_qualifying_credit": False}
(AREA / "ARCHIVE.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"archive_sha256": record["sha256"], "manifest_sha256": hashlib.sha256((AREA / "ARCHIVE.json").read_bytes()).hexdigest()}))
