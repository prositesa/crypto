"""Exact bf5 static-only Mypy projection. No product import/test/constructor on Windows."""

import hashlib
import io
import json
import subprocess
import tarfile
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
OUT = Path(__file__).parent
BASE = "e36773bbba3a79642f21e4544bee3b059f586bd0"
PROJECT = OUT / "typing-projection"
PROJECT.mkdir(exist_ok=True)
raw = subprocess.run(["git", "archive", BASE], cwd=ROOT, capture_output=True, check=True).stdout
with tarfile.open(fileobj=io.BytesIO(raw)) as archive:
    for row in archive:
        path = PROJECT / row.name
        assert path.resolve().is_relative_to(PROJECT.resolve())
        if row.isdir():
            path.mkdir(parents=True, exist_ok=True)
        else:
            assert row.isfile()
            stream = archive.extractfile(row)
            assert stream is not None
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(stream.read())
selected = []
hashes = {}
for path in sorted((OUT / "source").rglob("*.py")):
    relative = path.relative_to(OUT / "source").as_posix()
    data = path.read_bytes()
    (PROJECT / relative).write_bytes(data)
    selected.append(relative)
    hashes[relative] = hashlib.sha256(data).hexdigest()
command = [str(ROOT / ".venv/Scripts/mypy.exe"), "--cache-dir", str(OUT / "mypy-cache"), *selected]
result = subprocess.run(command, cwd=PROJECT, capture_output=True)
assert hashes == {name: hashlib.sha256((PROJECT / name).read_bytes()).hexdigest() for name in selected}
record = {"base": BASE, "exit": result.returncode, "stdout": result.stdout.decode(), "stderr": result.stderr.decode(), "input_sha256": hashes, "command": command, "scope": "STATIC_ONLY_NO_PRODUCT_IMPORTS_TESTS_WINDOWS"}
(OUT / "MYPY.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
print(json.dumps(record, indent=2))
