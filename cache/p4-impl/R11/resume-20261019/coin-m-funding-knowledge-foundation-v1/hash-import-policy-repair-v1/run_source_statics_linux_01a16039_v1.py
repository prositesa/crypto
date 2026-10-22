"""Locked Windows tool statics only, canonical stdin and exact private AST closure."""

import ast
import hashlib
import json
import os
import subprocess
import time
from collections import deque
from pathlib import Path

BASE = Path(__file__).resolve().parent
REPO = BASE.parents[5]
RELATIVE = "tests/unit/binance_read/test_scope_law.py"
CANDIDATE = BASE / "candidate" / RELATIVE
OUT = BASE / "statics-v1"
assert not OUT.exists()
OUT.mkdir()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def write_json(path, value):
    path.write_bytes((json.dumps(value, indent=2) + "\n").encode())


def command(label, argv, cwd, offered=None):
    started = time.monotonic()
    done = subprocess.run(argv, cwd=cwd, input=offered, capture_output=True,
        timeout=300, check=False, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    (OUT / (label + ".stdout.txt")).write_bytes(done.stdout)
    (OUT / (label + ".stderr.txt")).write_bytes(done.stderr)
    row = {"label": label, "command": argv, "cwd": str(cwd), "exit": done.returncode,
        "seconds": round(time.monotonic() - started, 3),
        "stdin_sha256": sha(offered) if offered is not None else None,
        "stdout_sha256": sha(done.stdout), "stderr_sha256": sha(done.stderr)}
    write_json(OUT / (label + ".receipt.json"), row)
    return done, row


ruff = str(REPO / ".venv/Scripts/ruff.exe")
python = str(REPO / ".venv/Scripts/python.exe")
raw = CANDIDATE.read_bytes()
history = BASE / "history/draft-v1" / RELATIVE
history.parent.mkdir(parents=True)
history.write_bytes(raw)
formatted, fmt = command("format-preparation", [ruff, "format", "--stdin-filename", RELATIVE, "-"], REPO, raw)
assert formatted.returncode == 0
assert ast.dump(ast.parse(raw), include_attributes=False) == ast.dump(ast.parse(formatted.stdout), include_attributes=False)
CANDIDATE.write_bytes(formatted.stdout)
write_json(OUT / "format-whole-AST-proof.json", {"before": sha(raw), "after": sha(formatted.stdout),
    "whole_module_AST_exact": True, "only_format_preparation_not_functional": True})
final_raw = CANDIDATE.read_bytes()

WORK = OUT / "closure"
WORK.mkdir()
queue = deque([RELATIVE])
pins = {}


def module_paths(module):
    prefix = "src/" if module.split(".")[0].startswith("trader") else ""
    name = prefix + module.replace(".", "/")
    return (name + ".py", name + "/__init__.py")


while queue:
    relative = queue.popleft()
    if relative in pins:
        continue
    original = REPO / relative
    offered = CANDIDATE if relative == RELATIVE else original
    if not offered.is_file():
        continue
    payload = offered.read_bytes()
    pins[relative] = {"sha256": sha(payload), "candidate": relative == RELATIVE,
        "actual_preimage_sha256": sha(original.read_bytes())}
    target = WORK / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(payload)
    parts = Path(relative).parts
    for index in range(1, len(parts)):
        parent = Path(*parts[:index]) / "__init__.py"
        if (REPO / parent).is_file():
            queue.append(parent.as_posix())
    for node in ast.walk(ast.parse(payload, filename=relative)):
        modules = []
        if isinstance(node, ast.Import):
            modules.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            modules.append(node.module)
            modules.extend(node.module + "." + alias.name for alias in node.names)
        for module in modules:
            if module.split(".")[0] == "tests" or module.split(".")[0].startswith("trader"):
                queue.extend(module_paths(module))
config_raw = (REPO / "pyproject.toml").read_bytes()
(WORK / "pyproject.toml").write_bytes(config_raw)
write_json(OUT / "closure-pins.json", pins)
write_json(OUT / "start.json", {"candidate_sha256": sha(final_raw), "closure_files": len(pins),
    "pyproject_sha256": sha(config_raw), "product_imports_collection_functional": 0,
    "source_static_only": True, "platform": "Windows locked existing venv; actual normal Linux later root-owned"})
checked, check_row = command("ruff-check", [ruff, "check", "--stdin-filename", RELATIVE,
    "--output-format", "json", "-"], REPO, final_raw)
format_checked, format_row = command("ruff-format-check", [ruff, "format", "--check", "--stdin-filename", RELATIVE, "-"], REPO, final_raw)
typed, type_row = command("strict-mypy", [python, "-I", "-B", "-m", "mypy", "--strict",
    "--follow-imports=silent", "--no-incremental", "--cache-dir", str(OUT / "mypy-cache"),
    "--config-file", str(WORK / "pyproject.toml"), RELATIVE], WORK)
for relative, record in pins.items():
    assert sha((WORK / relative).read_bytes()) == record["sha256"]
    assert sha((REPO / relative).read_bytes()) == record["actual_preimage_sha256"]
assert CANDIDATE.read_bytes() == final_raw
assert sha((REPO / "pyproject.toml").read_bytes()) == sha(config_raw)
assert not list(WORK.rglob("*.pyc"))
versions = []
for label, argv in (("ruff-version", [ruff, "--version"]), ("mypy-version", [python, "-I", "-B", "-m", "mypy", "--version"]),
                    ("python-version", [python, "-I", "-B", "--version"])):
    done, row = command(label, argv, REPO)
    assert done.returncode == 0
    versions.append(row)
receipt = {"status": "SOURCE_STATIC_GREEN" if all(r["exit"] == 0 for r in (check_row, format_row, type_row)) else "SOURCE_STATIC_RED_PRESERVED",
    "candidate_path": RELATIVE, "candidate_sha256": sha(final_raw), "format_preparation": fmt,
    "tools": [check_row, format_row, type_row], "versions": versions,
    "closure_files": len(pins), "closure_pins_sha256": sha((OUT / "closure-pins.json").read_bytes()),
    "all_original_closure_preimages_after_exact": True, "candidate_after_exact": True,
    "pyproject_sha256": sha(config_raw), "actual_source_or_policy_modified": False,
    "product_imports_pytest_collection_functional_runs": 0,
    "helper_sha256": sha(Path(__file__).read_bytes())}
write_json(OUT / "receipt.json", receipt)
print(json.dumps({"status": receipt["status"], "candidate_sha256": sha(final_raw),
    "tools": [r["exit"] for r in receipt["tools"]], "closure_files": len(pins), "receipt_sha256": sha((OUT / "receipt.json").read_bytes())}))
