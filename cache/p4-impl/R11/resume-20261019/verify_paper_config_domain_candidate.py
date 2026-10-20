"""Run isolated cache-candidate statics without importing any product module."""

import ast
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys

root = Path(r"C:\Users\NSDAA\CRYPTO")
here = root / ".cache/p4-impl/R11/resume-20261019"
folder = here / "paper-config-domain-candidate-v1"
source = folder / "candidate.py"
stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
run = folder / f"statics-{stamp}"
run.mkdir()
raw = source.read_bytes()
tree = ast.parse(raw, filename=str(source))
compile(tree, str(source), "exec")


def pin(path):
    data = path.read_bytes()
    return {"path": path.relative_to(root).as_posix(), "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


records = []
for node in tree.body:
    if isinstance(node, ast.ClassDef) and any(isinstance(deco, ast.Call) and isinstance(deco.func, ast.Name) and deco.func.id == "dataclass" for deco in node.decorator_list):
        if any(isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and item.name == "__post_init__" for item in node.body):
            raise RuntimeError("DTO constructors must have no post-init hook")
        names = []
        for item in node.body:
            if isinstance(item, ast.AnnAssign):
                if item.value is not None or not isinstance(item.target, ast.Name):
                    raise RuntimeError("DTO fields must all be explicit required fields")
                names.append(item.target.id)
        records.append({"name": node.name, "fields": names, "postInit": False, "defaults": False})

# Mirror byte-identical source in a normal cached package for Ruff INP001.
# No source ignore/config relaxation is added to the proposed product module.
package = run / "lint_package"
package.mkdir()
(package / "__init__.py").write_bytes(b"")
mirror = package / "paper_config.py"
mirror.write_bytes(raw)
python = root / ".venv/Scripts/python.exe"
commands = (
    ("ruff-check", [str(python), "-I", "-m", "ruff", "check", "--config", "pyproject.toml", str(mirror)]),
    ("ruff-format-check", [str(python), "-I", "-m", "ruff", "format", "--check", "--config", "pyproject.toml", str(mirror)]),
    ("mypy-strict-isolated", [str(python), "-I", "-m", "mypy", "--strict", "--follow-imports=silent", "--config-file", "pyproject.toml", "--cache-dir", str(run / "mypy-cache"), str(source)]),
)
steps = []
for name, command in commands:
    result = subprocess.run(command, cwd=root, capture_output=True, check=False, timeout=120)
    stdout, stderr = run / f"{name}.stdout.txt", run / f"{name}.stderr.txt"
    stdout.write_bytes(result.stdout)
    stderr.write_bytes(result.stderr)
    steps.append({"name": name, "command": command, "exit": result.returncode, "stdout": pin(stdout), "stderr": pin(stderr)})

if source.read_bytes() != raw or mirror.read_bytes() != raw:
    raise RuntimeError("candidate or byte-identical static mirror changed")
original_pins = json.loads((here / "paper-config-fee-ownership-proposal-v2-pins.json").read_text(encoding="utf-8"))
source_pins = {}
for rel, expected in original_pins["sourcePins"].items():
    actual = pin(root / rel)
    if actual["sha256"] != expected["sha256"]:
        raise RuntimeError(f"original frozen product dependency changed: {rel}")
    source_pins[rel] = actual
report = {
    "status": "CACHE_ONLY_CANDIDATE_NOT_ADOPTED_NOT_APPLIED",
    "at": stamp,
    "candidate": pin(source),
    "staticMirror": pin(mirror),
    "syntaxCompilation": "PASS_NO_EXECUTION",
    "astRequiredFieldsAndNoPostInit": records,
    "steps": steps,
    "isolatedStaticsPass": all(step["exit"] == 0 for step in steps),
    "oldSourcePins": source_pins,
    "assumptions": [
        "Canonical API names from publication_review; FeeSource stays unavailable and reload status is UNSUPPORTED.",
        "All DTO constructors are untrusted pure data, with required fields and no post-init; only explicit off-lock L0 copiers enforce original storage and neutral schema.",
        "Heavy activation/payload/view/closure validation and copies belong in new risk.paper_config and reuse existing clock/genesis strict copiers.",
        "Public ConfigRow actor labels remain metadata, not authenticated authorship/store authority; only the actual native loader invocation establishes local model custody.",
        "No selected-row or historical value_json parser is added to L0; real loader result/value association is the native producer's responsibility.",
        "Historical input order and Decimal sign/digits/exponent are preserved; no clock read, threshold, fee-age interpretation, ENTRY or reload authority is introduced.",
        "Ruff checks a byte-identical normal cached package mirror solely to supply normal package context; project rules are not suppressed.",
        "Isolated mypy follows imports silently and checks one candidate file; this is not full repository typing/gate acceptance or behavior verification.",
    ],
    "earlierAttempts": [
        {"kind": "TOOLING_UNAVAILABLE", "command": "C:/Python314/python.exe -I -m ruff", "message": "No module named ruff; corrected to existing .venv, no install performed."},
        {"kind": "INITIAL_RUFF_RED", "messages": ["Cache candidate location INP001 (package context)", "Literal64 PLR2004", "Two formatter changes"], "repairs": "Named hash length constant and formatter; normal byte-identical package mirror for lint context."},
        {"kind": "INITIAL_ISOLATED_MYPY_RED", "message": "DecimalTuple exponent is int|special marker in typing; added exact finite integer exponent guard and explicit native tuple reconstruction."},
    ],
    "productImports": 0,
    "sourceEdits": 0,
    "testEdits": 0,
    "functionalTests": 0,
}
target = run / "receipt.json"
target.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps({"candidate": report["candidate"], "receipt": pin(target), "steps": [{"name": step["name"], "exit": step["exit"]} for step in steps], "sourceEdits": 0, "productImports": 0, "functionalTests": 0}))
sys.exit(0 if report["isolatedStaticsPass"] else 1)
