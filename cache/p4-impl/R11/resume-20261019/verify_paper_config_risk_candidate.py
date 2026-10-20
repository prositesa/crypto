"""Static-only cache-candidate verification; execute no product module."""

import ast
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

root = Path(r"C:\Users\NSDAA\CRYPTO")
here = root / ".cache/p4-impl/R11/resume-20261019"
folder = here / (sys.argv[1] if len(sys.argv) == 2 else "paper-config-risk-candidate-v1")
source = folder / "candidate.py"
stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
run = folder / f"statics-{stamp}"
run.mkdir()
raw = source.read_bytes()
compile(ast.parse(raw, filename=str(source)), str(source), "exec")


def pin(path):
    data = path.read_bytes()
    return {"path": path.relative_to(root).as_posix(), "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


package = run / "package"
for rel in ("trader", "trader/risk", "trader_domain"):
    target = package / rel
    target.mkdir(parents=True, exist_ok=True)
    (target / "__init__.py").write_bytes(b"")
risk_copy = package / "trader/risk/paper_config.py"
domain_copy = package / "trader_domain/paper_config.py"
risk_copy.write_bytes(raw)
domain_source = here / "paper-config-domain-candidate-v1/candidate.py"
domain_copy.write_bytes(domain_source.read_bytes())
python = root / ".venv/Scripts/python.exe"
env = dict(os.environ)
env["MYPYPATH"] = os.pathsep.join((str(package), str(root / "src")))
steps = []
for name, command in (
    ("ruff-check", [str(python), "-I", "-m", "ruff", "check", "--config", "pyproject.toml", str(risk_copy)]),
    ("ruff-format-check", [str(python), "-I", "-m", "ruff", "format", "--check", "--config", "pyproject.toml", str(risk_copy)]),
    ("mypy-strict-isolated", [str(python), "-I", "-m", "mypy", "--strict", "--follow-imports=silent", "--config-file", "pyproject.toml", "--cache-dir", str(run / "mypy-cache"), str(risk_copy), str(domain_copy)]),
):
    result = subprocess.run(command, cwd=root, env=env, capture_output=True, check=False, timeout=120)
    stdout, stderr = run / f"{name}.stdout.txt", run / f"{name}.stderr.txt"
    stdout.write_bytes(result.stdout)
    stderr.write_bytes(result.stderr)
    steps.append({"name": name, "exit": result.returncode, "command": command, "stdout": pin(stdout), "stderr": pin(stderr)})
    print(name, result.returncode)
    print(result.stdout.decode("utf-8", "replace"))
    print(result.stderr.decode("utf-8", "replace"))
if source.read_bytes() != raw or risk_copy.read_bytes() != raw:
    raise RuntimeError("candidate or static mirror changed")
old = json.loads((here / "paper-config-fee-ownership-proposal-v2-pins.json").read_text(encoding="utf-8"))
pins = {rel: pin(root / rel) for rel in old["sourcePins"]}
for rel, expected in old["sourcePins"].items():
    if pins[rel]["sha256"] != expected["sha256"]:
        raise RuntimeError(f"frozen source changed: {rel}")
report = {
    "status": "CACHE_ONLY_NOT_ADOPTED_NOT_APPLIED",
    "at": stamp,
    "candidate": pin(source), "domainCandidate": pin(domain_source),
    "syntaxCompilation": "PASS_NO_EXECUTION",
    "steps": steps,
    "isolatedStaticsPass": all(step["exit"] == 0 for step in steps),
    "oldSourcePins": pins,
    "futurePrivateABI": "Root7/Book5 remain existing; sole planned _OwnedVirtual(receipt,config) constructor is explicitly typed at cached native-shell binding. All actual product files untouched.",
    "sourceAuthorityLimit": "Private bridge is fixed native composition; identity tables/validator are not a public DTO authorization interface or arbitrary hostile-process-memory defense.",
    "productImports": 0, "sourceEdits": 0, "testEdits": 0, "functionalTests": 0,
}
receipt = run / "receipt.json"
receipt.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps({"candidate": report["candidate"], "receipt": pin(receipt), "isolatedStaticsPass": report["isolatedStaticsPass"]}))
sys.exit(0 if report["isolatedStaticsPass"] else 1)
