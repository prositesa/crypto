import ast
import datetime
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / ".cache/static-closure-store"
RUFF = Path("C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe")
ENV = {**os.environ, "GIT_OPTIONAL_LOCKS": "0"}


def run(argv, **kwargs):
    return subprocess.run(argv, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="strict", check=False, env=ENV, **kwargs)


paths = run(["git", "diff", "--name-only", "--diff-filter=ACM"]).stdout.splitlines()
reports = []
previous_path = EVIDENCE / "ruff-ast.json"
previous = {}
if previous_path.exists():
    previous = {row["path"]: row for row in json.loads(previous_path.read_text(encoding="utf-8"))}
    history = EVIDENCE / ("ruff-ast-" + datetime.datetime.now(datetime.UTC).strftime("%Y%m%d%H%M%S%f") + ".json")
    history.write_bytes(previous_path.read_bytes())
for path in paths:
    if not path.endswith(".py"):
        continue
    file = ROOT / path
    prior = previous.get(path)
    if prior and not prior["returncode"] and prior["sha256"] == hashlib.sha256(file.read_bytes()).hexdigest():
        reports.append({**prior, "reused_green_exact_bytes": True})
        continue
    source = file.read_text(encoding="utf-8")
    fixed = run([str(RUFF), "check", "--no-cache", "--fix", "--stdin-filename", str(file), "-"], input=source)
    ast.parse(fixed.stdout)
    formatted = run([str(RUFF), "format", "--no-cache", "--stdin-filename", str(file), "-"], input=fixed.stdout)
    assert formatted.returncode == 0, (path, formatted.stderr)
    ast.parse(formatted.stdout)
    file.write_text(formatted.stdout, encoding="utf-8", newline="\n")
    checked = run([str(RUFF), "check", "--no-cache", "--output-format", "json", "--stdin-filename", str(file), "-"], input=formatted.stdout)
    reports.append({"path": path, "returncode": checked.returncode, "diagnostics": json.loads(checked.stdout), "stderr": checked.stderr, "sha256": hashlib.sha256(file.read_bytes()).hexdigest(), "ast": "GREEN"})
(EVIDENCE / "ruff-ast.json").write_text(json.dumps(reports, indent=2) + "\n", encoding="utf-8")
print(json.dumps([r for r in reports if r["returncode"]], indent=2))
pin = re.compile(r'''["']([\w./-]+\.(?:py|toml|json|lock|txt|sh|cfg|ini|md|yaml|yml))["']\s*[:,]\s*\(?\s*["']([0-9a-f]{64})["']''')
targets = set(paths)
pins = []
for path in run(["git", "ls-files", "tests"]).stdout.splitlines():
    if path.endswith((".py", ".toml", ".json")):
        source = (ROOT / path).read_text(encoding="utf-8")
        for match in pin.finditer(source):
            if match[1] in targets:
                pins.append({"pin_path": path, "source": match[1], "old": match[2], "actual": hashlib.sha256((ROOT / match[1]).read_bytes()).hexdigest()})
(EVIDENCE / "physical-pins.json").write_text(json.dumps(pins, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"checked_paths": len(reports), "red": sum(bool(r["returncode"]) for r in reports), "physical_pins": pins}, indent=2))
