"""Static development checks for the bounded adopted repairs; no product runtime."""

import argparse
import importlib.util
import json
from pathlib import Path
import subprocess

spec = importlib.util.spec_from_file_location("owned_repair_plan", Path(__file__).with_name("adopt_measured_p7_repairs.py"))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
parser = argparse.ArgumentParser()
parser.add_argument("kind", choices=module.CASES)
item = module.CASES[parser.parse_args().kind]
repo, output, path = item["repo"], item["output"], item["path"]
python = module.C / ".venv/Scripts/python.exe"
commands = {
    "ruff": [str(python), "-m", "ruff", "check", "--no-cache", path],
    "format": [str(python), "-m", "ruff", "format", "--check", "--no-cache", path],
    "mypy": [str(python), "-m", "mypy", "--strict", "--cache-dir", str(output / "mypy-cache"), path],
}
rows = []
for name, argv in commands.items():
    with (output / (name + ".stdout.txt")).open("xb") as stdout, (output / (name + ".stderr.txt")).open("xb") as stderr:
        result = subprocess.run(argv, cwd=repo, stdout=stdout, stderr=stderr)
    rows.append({"name": name, "exit": result.returncode, "argv": argv})
    if result.returncode:
        print((output / (name + ".stdout.txt")).read_text(encoding="utf-8", errors="replace"))
        print((output / (name + ".stderr.txt")).read_text(encoding="utf-8", errors="replace"))
        break
report = {"status": "GREEN" if len(rows) == 3 and all(r["exit"] == 0 for r in rows) else "RED", "rows": rows,
          "kind": "STATIC_ONLY_WINDOWS_DEVELOPMENT", "product_runtime_or_tests": False}
(output / "STATIC.json").write_bytes((json.dumps(report, indent=2) + "\n").encode())
print(json.dumps(report))
raise SystemExit(0 if report["status"] == "GREEN" else 1)
