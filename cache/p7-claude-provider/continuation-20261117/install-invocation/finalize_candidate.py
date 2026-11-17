"""Finalize cache-only patch and static evidence. No product imports/runtime probes."""
from pathlib import Path
import ast
import difflib
import hashlib
import json
import subprocess

ROOT = Path(__file__).resolve().parent
BASE = ROOT / "base/deploy/router"
DEST = ROOT / "candidate/deploy/router"
RUFF = Path("C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe")
kernel_sha = hashlib.sha256((DEST / "supervisor.py").read_bytes()).hexdigest()
image_file = DEST / "supervisor_image.py"
value = image_file.read_text(encoding="utf-8")
tree = ast.parse(value)
assignment = next(row for row in tree.body if isinstance(row, ast.AnnAssign) and isinstance(row.target, ast.Name) and row.target.id == "KERNEL_SHA")
lines = value.splitlines()
lines[assignment.lineno - 1] = f'KERNEL_SHA: Final = "{kernel_sha}"'
image_file.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")

files = sorted(DEST.glob("*.py"))
tests = sorted((ROOT / "proposed-tests").glob("*.py"))
manifest = {"format": "p7.install-invocation-cache-candidate.v1", "source_head": "6fd22da8fc0b7d6e6a4cd0240ea88546e48f7486", "status": "SOURCE_ONLY_UNQUALIFIED", "files": {}, "tests": {}, "runtime": "NOT_RUN"}
patch = []
for path in files:
    raw = path.read_bytes()
    text = raw.decode("utf-8")
    ast.parse(text, filename=str(path))
    original = (BASE / path.name).read_bytes()
    relative = "deploy/router/" + path.name
    manifest["files"][relative] = {"base_sha256": hashlib.sha256(original).hexdigest(), "candidate_sha256": hashlib.sha256(raw).hexdigest()}
    patch.extend(difflib.unified_diff(original.decode("utf-8").splitlines(keepends=True), text.splitlines(keepends=True), fromfile="a/"+relative, tofile="b/"+relative))
for path in tests:
    raw = path.read_bytes()
    tree = ast.parse(raw.decode("utf-8"), filename=str(path))
    names = [node.name for node in tree.body if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")]
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "parametrize" and node.args and isinstance(node.args[0], ast.Constant):
            if "request" in str(node.args[0].value).replace(" ", "").split(","):
                raise ValueError("reserved pytest request parameter")
    relative = "tests/unit/deploy/" + path.name
    manifest["tests"][relative] = {"sha256": hashlib.sha256(raw).hexdigest(), "selectors": names, "status": "NOT_RUN"}
    patch.extend(difflib.unified_diff([], raw.decode("utf-8").splitlines(keepends=True), fromfile="/dev/null", tofile="b/"+relative))
(ROOT / "install-invocation.patch").write_text("".join(patch), encoding="utf-8", newline="\n")
checks = []
for name, args in [("ruff", ["check", "--output-format", "json"]), ("ruff-format", ["format", "--check"])]:
    result = subprocess.run([str(RUFF), *args, *(str(path) for path in files+tests)], capture_output=True, text=True, encoding="utf-8")
    checks.append({"name": name, "exit_code": result.returncode, "stdout": result.stdout, "stderr": result.stderr})
    (ROOT / (name+"-final.json")).write_text(json.dumps(checks[-1], indent=2)+"\n", encoding="utf-8", newline="\n")
    if result.returncode:
        raise SystemExit(f"{name} failed")
manifest["static_checks"] = {"ast": "PASS", "reserved_request_literal": "PASS", "ruff": "PASS", "ruff_format": "PASS"}
manifest["patch_sha256"] = hashlib.sha256((ROOT / "install-invocation.patch").read_bytes()).hexdigest()
(ROOT / "CANDIDATE.json").write_text(json.dumps(manifest, indent=2)+"\n", encoding="utf-8", newline="\n")
print(json.dumps({"status":"SOURCE_ONLY_UNQUALIFIED", "static":"PASS", "tests":"NOT_RUN", "patch_sha256":manifest["patch_sha256"]}))
