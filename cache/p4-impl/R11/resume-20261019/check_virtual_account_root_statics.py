"""Actual nonmutating root-owned source statics, with exclusive candidate history."""
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
import subprocess
import uuid

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
paths = ["src/trader_domain/virtual_account.py", "src/trader/risk/memory_store.py"]
folder = HERE / ("virtual-account-root-statics-" + uuid.uuid4().hex)
folder.mkdir()
pins = {}
for name in paths:
    raw = (ROOT / name).read_bytes()
    pins[name] = hashlib.sha256(raw).hexdigest()
    output = folder / "source" / name
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(raw)
python = str(ROOT / ".venv/Scripts/python.exe")
commands = [[python, "-I", "-m", "ruff", "check", *paths],
            [python, "-I", "-m", "ruff", "format", "--check", *paths],
            [python, "-I", "-m", "mypy", "--strict", "--no-incremental", "--cache-dir", str(folder / ".mypy_cache"), *paths]]
rows = []
for index, command in enumerate(commands):
    completed = subprocess.run(command, cwd=ROOT, capture_output=True, timeout=180)
    raw = completed.stdout + completed.stderr
    (folder / f"{index}.log").write_bytes(raw)
    rows.append({"command": command, "exit": completed.returncode, "output": raw.decode("utf-8", errors="backslashreplace")})
assert pins == {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in paths}
report = {"utc": datetime.now(UTC).isoformat(), "paths": pins, "checks": rows,
          "source_unchanged": True, "runtime_tests": False, "all_passed": all(row["exit"] == 0 for row in rows)}
with (folder / "result.json").open("x", encoding="utf-8") as stream:
    json.dump(report, stream, indent=2)
    stream.write("\n")
print(json.dumps({"folder": str(folder), "exits": [row["exit"] for row in rows]}))
