"""Compile direct and embedded control source without importing or running it."""

import ast
import hashlib
import json
import subprocess
from pathlib import Path

STAGE = Path(__file__).resolve().parent
ROOT = Path("C:/Users/NSDAA/.codex/worktrees/phase19-core-existing-source/CRYPTO")
RUFF = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe"
RELATIVE = "tests/unit/store/test_existing_core_terminal_io.py"
target = STAGE / "controls" / Path(RELATIVE).name
data = target.read_bytes()
formatted = subprocess.run(
    [RUFF, "format", "--no-cache", "--stdin-filename", RELATIVE, "-"],
    cwd=ROOT, input=data, capture_output=True, check=True,
)
data = formatted.stdout
target.write_bytes(data)
tree = ast.parse(data, filename=RELATIVE)
compile(tree, RELATIVE, "exec")
embedded = [
    node.value.value
    for node in tree.body
    if isinstance(node, ast.Assign)
    and any(isinstance(name, ast.Name) and name.id == "_CHILD" for name in node.targets)
    and isinstance(node.value, ast.Constant)
    and isinstance(node.value.value, str)
]
assert len(embedded) == 1
compile(embedded[0], "<existing-core-terminal-io>", "exec")
result = subprocess.run(
    [RUFF, "check", "--no-cache", "--stdin-filename", RELATIVE, "-"],
    cwd=ROOT, input=data, capture_output=True,
)
print(result.stdout.decode(), result.stderr.decode())
proof = {
    "path": RELATIVE,
    "sha256": hashlib.sha256(data).hexdigest(),
    "ast": "PASS", "compile": "PASS", "embedded_compile": "PASS",
    "ruff_exit": result.returncode, "runtime": "UNRUN", "application": "UNAPPLIED",
}
(STAGE / "controls-static.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
raise SystemExit(result.returncode)
