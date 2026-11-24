"""Exact-base static type projection only; never executes product modules/tests."""

import io
import hashlib
import json
import subprocess
import tarfile
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
OUT = Path(__file__).parent
BASE = "4177daafeb8bc5ec4c1b5c1b890641a857508b29"
PROJECT = OUT / "typing-projection"
PROJECT.mkdir(exist_ok=True)
archive = subprocess.run(["git", "archive", BASE], cwd=ROOT, check=True, capture_output=True).stdout
with tarfile.open(fileobj=io.BytesIO(archive)) as opened:
    for member in opened:
        path = PROJECT / member.name
        assert path.resolve().is_relative_to(PROJECT.resolve())
        if member.isdir():
            path.mkdir(parents=True, exist_ok=True)
        else:
            assert member.isfile()
            data = opened.extractfile(member)
            assert data is not None
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data.read())
selected = []
for path in sorted((OUT / "dependency-source").rglob("*")):
    if path.is_file():
        relative = path.relative_to(OUT / "dependency-source")
        destination = PROJECT / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(path.read_bytes())
        if path.suffix == ".py":
            selected.append(relative.as_posix())
for path in sorted((OUT / "source").rglob("*")):
    if path.is_file():
        relative = path.relative_to(OUT / "source")
        destination = PROJECT / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(path.read_bytes())
        if path.suffix == ".py":
            selected.append(relative.as_posix())
command = [str(ROOT / ".venv/Scripts/mypy.exe"), "--cache-dir", str(OUT / "mypy-cache"), *sorted(set(selected))]
input_hashes = {name: hashlib.sha256((PROJECT / name).read_bytes()).hexdigest() for name in sorted(set(selected))}
result = subprocess.run(command, cwd=PROJECT, capture_output=True)
assert input_hashes == {name: hashlib.sha256((PROJECT / name).read_bytes()).hexdigest() for name in sorted(set(selected))}
record = {"base": BASE, "command": command, "input_sha256": input_hashes, "exit": result.returncode, "stdout": result.stdout.decode(), "stderr": result.stderr.decode(), "scope": "Static type analysis only. No product import/test/runtime."}
(OUT / "typing-result.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"exit": result.returncode, "stdout": record["stdout"], "stderr": record["stderr"]}, indent=2))
