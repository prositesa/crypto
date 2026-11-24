"""Parse/lint tooling bytes only; do not import or execute either materializer."""
from pathlib import Path
import ast
import hashlib
import json
import subprocess

AREA = Path(__file__).parent
ROOT = Path("C:/Users/NSDAA/CRYPTO")
checks = []
for name in ("build_once_linux.py", "run_materialization.py"):
    path = AREA / name
    logical = "_wf/p7-materialization/" + name
    tool = str(ROOT / ".venv/Scripts/ruff.exe")
    sorted_imports = subprocess.run([tool, "check", "--select", "I", "--fix", "--stdin-filename", logical, "-"], input=path.read_bytes(), cwd=ROOT, capture_output=True)
    assert sorted_imports.returncode == 0, sorted_imports.stderr
    path.write_bytes(sorted_imports.stdout)
    result = subprocess.run([tool, "format", "--stdin-filename", logical, "-"], input=path.read_bytes(), cwd=ROOT, capture_output=True)
    assert result.returncode == 0, result.stderr
    path.write_bytes(result.stdout)
    ast.parse(result.stdout, filename=name)
    lint = subprocess.run([tool, "check", "--stdin-filename", logical, "-", "--output-format", "concise"], input=result.stdout, cwd=ROOT, capture_output=True)
    checks.append({"path": name, "exit": lint.returncode, "stdout": lint.stdout.decode(), "stderr": lint.stderr.decode()})
source = ROOT / ".cache/p7-claude-provider/continuation-20261124/activation-build-web-source/static-source-4177-setup-final"
for name, platform in (("build_once_linux.py", "linux"), ("run_materialization.py", "win32")):
    result = subprocess.run([str(ROOT / ".venv/Scripts/mypy.exe"), "--strict", "--no-incremental", "--platform", platform,
                             "--cache-dir", str(AREA / ("mypy-" + platform + "-cache")), str(AREA / name)],
                            cwd=source, capture_output=True)
    checks.append({"kind": "strict-mypy-source-only", "path": name, "platform": platform, "exit": result.returncode,
                   "stdout": result.stdout.decode(), "stderr": result.stderr.decode()})
(AREA / "STATIC_FINAL.json").write_text(json.dumps({"format": "p7.materialization-static.v1",
    "files": [{"path": name, "sha256": hashlib.sha256((AREA / name).read_bytes()).hexdigest()} for name in ("build_once_linux.py", "run_materialization.py")],
    "checks": checks, "runtime_imports_or_tests_executed": False, "materialization_executed": False,
    "artifact_content_opened_or_hashed": False}, indent=2) + "\n", encoding="utf-8")
(AREA / "STATIC_PREPARATION.json").write_text(json.dumps(checks, indent=2) + "\n", encoding="utf-8")
print(json.dumps(checks, indent=2))
