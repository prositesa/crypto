"""Actual nonmutating statics of the two declared root-owned source paths."""
import ast
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
import subprocess
import uuid

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
paths = ["src/trader_domain/market_source.py", "src/trader/risk/market_source.py"]
adoption = json.loads((HERE / "risk-instrument-root-adoption.json").read_bytes())
assert adoption["scope"]["source_owners"]["root"] == paths
folder = HERE / ("risk-instrument-root-statics-" + uuid.uuid4().hex)
folder.mkdir(exist_ok=False)
pins = {}
for name in paths:
    raw = (ROOT / name).read_bytes()
    ast.parse(raw, filename=name)
    pins[name] = hashlib.sha256(raw).hexdigest()
    target = folder / "source" / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(raw)
python = str(ROOT / ".venv/Scripts/python.exe")
commands = [
    [python, "-I", "-m", "ruff", "check", *paths],
    [python, "-I", "-m", "ruff", "format", "--check", *paths],
    [python, "-I", "-m", "mypy", "--strict", "--no-incremental", "--cache-dir", str(folder / ".mypy_cache"), *paths],
]
checks = []
for index, command in enumerate(commands):
    result = subprocess.run(command, cwd=ROOT, capture_output=True, timeout=180)
    (folder / f"{index}.stdout").write_bytes(result.stdout)
    (folder / f"{index}.stderr").write_bytes(result.stderr)
    checks.append({"command": command, "exit": result.returncode,
                   "stdout": result.stdout.decode("utf-8", errors="backslashreplace"),
                   "stderr": result.stderr.decode("utf-8", errors="backslashreplace")})
assert pins == {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in paths}
receipt = {"utc": datetime.now(UTC).isoformat(), "paths": pins, "checks": checks,
           "source_unchanged": True, "runtime_tests": False,
           "all_passed": all(row["exit"] == 0 for row in checks)}
with (folder / "result.json").open("x", encoding="utf-8") as stream:
    json.dump(receipt, stream, indent=2)
    stream.write("\n")
print(json.dumps({"folder": str(folder), "exits": [row["exit"] for row in checks]}))
