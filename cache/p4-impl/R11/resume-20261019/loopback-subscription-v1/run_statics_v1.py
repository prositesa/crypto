"""Static analysis only of the frozen cache test candidate; no test or product imports."""

from pathlib import Path
import hashlib
import json
import subprocess

ROOT = Path(__file__).resolve().parents[5]
HERE = Path(__file__).resolve().parent
REL = "tests/unit/ctl/test_market_loopback_hub.py"
candidate = HERE / "candidates-v1" / REL
source = candidate.read_bytes()
out = HERE / "static-v1"
out.mkdir(exist_ok=True)
python = ROOT / ".venv/Scripts/python.exe"
commands = [
    ("ruff-check", [str(python), "-m", "ruff", "check", "--stdin-filename", REL, "-"], source),
    ("ruff-format", [str(python), "-m", "ruff", "format", "--check", "--stdin-filename", REL, "-"], source),
    ("mypy", [str(python), "-m", "mypy", "--strict", "--shadow-file", REL, str(candidate), REL], None),
]
results = []
for name, command, stdin in commands:
    result = subprocess.run(command, input=stdin, cwd=ROOT, capture_output=True, check=False)
    (out / (name + ".stdout.txt")).write_bytes(result.stdout)
    (out / (name + ".stderr.txt")).write_bytes(result.stderr)
    results.append({"name": name, "command": command, "exit_code": result.returncode,
                    "stdout_sha256": hashlib.sha256(result.stdout).hexdigest(),
                    "stderr_sha256": hashlib.sha256(result.stderr).hexdigest()})
assert candidate.read_bytes() == source
receipt = {"schema": "same-r11-cache-loopback-static-v1", "candidate_sha256": hashlib.sha256(source).hexdigest(),
           "tracked_test_sha256": hashlib.sha256((ROOT / REL).read_bytes()).hexdigest(),
           "no_tests_or_product_imports": True, "commands": results,
           "all_pass": all(item["exit_code"] == 0 for item in results)}
target = out / "receipt.json"
target.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
print(json.dumps(receipt, indent=2))
raise SystemExit(0 if receipt["all_pass"] else 1)
