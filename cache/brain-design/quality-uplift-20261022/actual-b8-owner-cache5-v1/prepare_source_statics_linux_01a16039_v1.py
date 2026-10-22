"""Cache NEW5 source/static preparation only; never import product or collect tests."""

import ast
import hashlib
import json
import os
import subprocess
import sys
from collections import deque
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
SOURCE = HERE / "source"
TARGETS = ["src/trader/agent/brain/__init__.py", "src/trader/agent/brain/prompts.py",
    "src/trader/agent/brain/check.py", "tests/unit/brain/test_prompt_binding.py",
    "tests/unit/brain/test_output_check_owner.py"]
epoch = sys.argv[1]
OUT = HERE / ("statics-" + epoch)
assert not OUT.exists()
OUT.mkdir()
sha = lambda raw: hashlib.sha256(raw).hexdigest()
write = lambda path, value: path.write_bytes((json.dumps(value, indent=2) + "\n").encode())
ruff = str(ROOT / ".venv/Scripts/ruff.exe")
python = str(ROOT / ".venv/Scripts/python.exe")
rows = []

def command(label, arguments, cwd, offered=None):
    done = subprocess.run(arguments, input=offered, capture_output=True, cwd=cwd,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}, timeout=300, check=False)
    (OUT / (label + ".stdout")).write_bytes(done.stdout)
    (OUT / (label + ".stderr")).write_bytes(done.stderr)
    row = {"label": label, "argv": arguments, "cwd": str(cwd), "exit": done.returncode,
        "stdin_sha256": sha(offered) if offered is not None else None,
        "stdout_sha256": sha(done.stdout), "stderr_sha256": sha(done.stderr)}
    rows.append(row)
    return done

for i, rel in enumerate(TARGETS):
    raw = (SOURCE / rel).read_bytes()
    history = OUT / "before" / rel
    history.parent.mkdir(parents=True, exist_ok=True)
    history.write_bytes(raw)
    done = command(str(i) + "-format-preparation", [ruff, "format", "--config", str(ROOT / "pyproject.toml"), "--stdin-filename", rel, "-"], SOURCE, raw)
    assert done.returncode == 0
    assert ast.dump(ast.parse(raw), include_attributes=False) == ast.dump(ast.parse(done.stdout), include_attributes=False)
    (SOURCE / rel).write_bytes(done.stdout)

queue = deque(TARGETS)
pins = {}
while queue:
    rel = queue.popleft()
    if rel in pins:
        continue
    original = ROOT / rel
    path = SOURCE / rel if rel in TARGETS else original
    if not path.is_file():
        continue
    raw = path.read_bytes()
    pins[rel] = {"sha256": sha(raw), "new": rel in TARGETS,
        "actual_preimage_sha256": None if rel in TARGETS else sha(original.read_bytes())}
    if rel not in TARGETS:
        target = SOURCE / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            assert target.read_bytes() == raw
        else:
            target.write_bytes(raw)
    parts = Path(rel).parts
    for i in range(1, len(parts)):
        parent = (Path(*parts[:i]) / "__init__.py").as_posix()
        if (ROOT / parent).is_file():
            queue.append(parent)
    for node in ast.walk(ast.parse(raw, filename=rel)):
        modules = []
        if isinstance(node, ast.Import):
            modules.extend(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            modules.append(node.module)
            modules.extend(node.module + "." + a.name for a in node.names)
        for module in modules:
            first = module.split(".")[0]
            if first == "tests" or first.startswith("trader"):
                prefix = "src/" if first.startswith("trader") else ""
                name = prefix + module.replace(".", "/")
                queue.extend([name + ".py", name + "/__init__.py"])
config = (ROOT / "pyproject.toml").read_bytes()
if (SOURCE / "pyproject.toml").exists():
    assert (SOURCE / "pyproject.toml").read_bytes() == config
else:
    (SOURCE / "pyproject.toml").write_bytes(config)
write(OUT / "source-pins-before.json", pins)
for i, rel in enumerate(TARGETS):
    raw = (SOURCE / rel).read_bytes()
    command(str(i) + "-ruff", [ruff, "check", "--config", str(SOURCE / "pyproject.toml"), "--stdin-filename", rel, "--output-format", "json", "-"], SOURCE, raw)
    command(str(i) + "-format", [ruff, "format", "--check", "--config", str(SOURCE / "pyproject.toml"), "--stdin-filename", rel, "-"], SOURCE, raw)
done = command("strict-mypy", [python, "-I", "-B", "-m", "mypy", "--strict",
    "--no-incremental", "--follow-imports=silent", "--cache-dir", str(OUT / "mypy-cache"),
    "--config-file", str(SOURCE / "pyproject.toml"), *TARGETS], SOURCE)
for rel, row in pins.items():
    assert sha((SOURCE / rel).read_bytes()) == row["sha256"]
    if not row["new"]:
        assert sha((ROOT / rel).read_bytes()) == row["actual_preimage_sha256"]
assert not any(SOURCE.rglob("*.pyc"))
receipt = {"status": "GREEN_SOURCE_STATIC_ONLY" if all(row["exit"] == 0 for row in rows) else "RED_SOURCE_STATIC_PRESERVED",
    "source_files": len(pins), "new_files": TARGETS, "source_pins": pins,
    "config_sha256": sha(config), "rows": rows, "helper_sha256": sha(Path(__file__).read_bytes()),
    "product_imports_collection_functional": 0, "original_raw_closure_after_exact": True,
    "architecture_package_opening": "CFE-S01 actual NONCLEAR; no policy modified"}
write(OUT / "receipt.json", receipt)
print(json.dumps({"status": receipt["status"], "source_files": len(pins),
    "exits": [[row["label"], row["exit"]] for row in rows], "receipt_sha256": sha((OUT / "receipt.json").read_bytes())}))
print(done.stdout.decode("utf-8", errors="backslashreplace"))
