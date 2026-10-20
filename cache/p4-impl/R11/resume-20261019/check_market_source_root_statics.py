"""Record non-mutating focused statics on the three root-owned source files."""
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
import subprocess
import uuid

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
paths = ["src/trader_domain/market_source.py", "src/trader/risk/market_source.py", "src/trader/risk/memory_store.py"]
folder = HERE / ("market-source-root-statics-" + uuid.uuid4().hex)
folder.mkdir()
pins = {path: hashlib.sha256((ROOT / path).read_bytes()).hexdigest() for path in paths}
for path in paths:
    snapshot = folder / "source" / path
    snapshot.parent.mkdir(parents=True, exist_ok=True)
    snapshot.write_bytes((ROOT / path).read_bytes())
commands = [[str(ROOT / ".venv/Scripts/python.exe"), "-I", "-m", "ruff", "check", *paths],
            [str(ROOT / ".venv/Scripts/python.exe"), "-I", "-m", "ruff", "format", "--check", *paths],
            [str(ROOT / ".venv/Scripts/python.exe"), "-I", "-m", "mypy", "--no-incremental", *paths]]
rows = []
for number, command in enumerate(commands):
    result = subprocess.run(command, cwd=ROOT, capture_output=True, timeout=180)
    output = result.stdout + result.stderr
    (folder / (str(number) + ".log")).write_bytes(output)
    rows.append({"command": command, "exit": result.returncode, "output": output.decode("utf-8", errors="replace")})
assert pins == {path: hashlib.sha256((ROOT / path).read_bytes()).hexdigest() for path in paths}
report = {"utc": datetime.now(UTC).isoformat(), "paths": pins, "checks": rows,
          "source_unchanged": True, "runtime_tests": False, "all_passed": all(row["exit"] == 0 for row in rows)}
with (folder / "result.json").open("x", encoding="utf-8", newline="\n") as stream:
    json.dump(report, stream, indent=2)
    stream.write("\n")
print(json.dumps({"folder": str(folder), "exits": [row["exit"] for row in rows]}))
