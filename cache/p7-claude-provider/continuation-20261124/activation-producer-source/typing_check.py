"""Frozen static-only projection; no product modules/tests are imported or run."""

import io
import json
import subprocess
import tarfile
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
OUT = Path(__file__).parent
BASE = "81dd5fdb01092ad4d593bc51253680e5f6a1044a"
TYPING = OUT / "typing-projection"
TYPING.mkdir(exist_ok=True)
archive = subprocess.run(["git", "archive", BASE], cwd=ROOT, check=True, capture_output=True).stdout
with tarfile.open(fileobj=io.BytesIO(archive)) as opened:
    for member in opened:
        path = TYPING / member.name
        assert path.resolve().is_relative_to(TYPING.resolve())
        if member.isdir():
            path.mkdir(parents=True, exist_ok=True)
        else:
            assert member.isfile(), member.name
            source = opened.extractfile(member)
            assert source is not None
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(source.read())
for source in (OUT / "source").rglob("*"):
    if source.is_file():
        path = TYPING / source.relative_to(OUT / "source")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(source.read_bytes())
command = [
    str(ROOT / ".venv/Scripts/mypy.exe"),
    "--cache-dir", str(OUT / "mypy-cache"),
    "src/trader_safebox/attestd/export_owner.py",
    "src/trader_safebox/ledger.py",
    "tests/safebox/attestd/test_export_owner.py",
]
result = subprocess.run(command, cwd=TYPING, capture_output=True)
record = {"command": command, "cwd": str(TYPING), "exit": result.returncode, "stdout": result.stdout.decode(), "stderr": result.stderr.decode(), "scope": "AST/static type analysis only, no product imports/test/runtime"}
(OUT / "typing-result.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
print(json.dumps(record, indent=2))
