import ast
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path("C:/Users/NSDAA/CRYPTO")
WORK = ROOT / ".claude/worktrees/p5-native-order-machine"
A = ROOT / ".cache/continuation-20261024/linux-archives/P5-E2-E8-BOUNDARY-28E627-20261106"
SOURCE = A / "source"
HEAD = "28e627314c584604d08f9975ee280bdc56998202"
LABEL = "P5-E2-E8-BOUNDARY8-A"
OUT = ROOT / ".cache/p6-full-closure/p5-native-order-machine-20261106/source-ready-v2/e8-boundary-first8"
TEST = "tests/architecture/test_tripwires.py"
NAMES = [
    "test_e8_exact_builder_data_and_gate_bridge_contexts",
    "test_e8_face_cannot_import_the_amend_helpers_itself",
    "test_e2_native_gate_data_import_cannot_admit_other_helpers_or_aliases",
]
manifest = json.loads((A / "manifest.json").read_text(encoding="utf-8"))
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def verify():
    assert subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=WORK, encoding="utf-8").strip() == HEAD == manifest["head"]
    assert not subprocess.check_output(["git", "status", "--porcelain"], cwd=WORK, encoding="utf-8").strip()
    assert sha(A / "source.zip") == manifest["archive_sha256"]
    for name, pin in manifest["files"].items():
        assert sha(WORK / name) == sha(SOURCE / name) == pin
verify()
tree = ast.parse((SOURCE / TEST).read_text(encoding="utf-8"))
assert set(NAMES) <= {node.name for node in tree.body if isinstance(node, ast.FunctionDef)}
for node in ast.walk(tree):
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "parametrize":
        first = node.args[0]
        names = [part.strip() for part in first.value.split(",")] if isinstance(first, ast.Constant) and isinstance(first.value, str) else [
            entry.value for entry in first.elts if isinstance(entry, ast.Constant)
        ] if isinstance(first, (ast.Tuple, ast.List)) else []
        assert "request" not in names
OUT.mkdir(exist_ok=False)
image = "trader-linux-test:c4c2f8cdce5c"
image_before = subprocess.check_output(["docker", "image", "inspect", image, "--format", "{{.Id}}"], encoding="utf-8").strip()
selection = {
    "source": HEAD, "files": len(manifest["files"]), "archive_sha256": manifest["archive_sha256"],
    "selectors": [TEST + "::" + name for name in NAMES], "image_before": image_before,
    "scope": "Only original failed E8 two plus new six guards. Original1399 passing cases are not replayed; original full affected architecture RED remains preserved.",
}
(OUT / "SELECTION.json").write_text(json.dumps(selection, indent=2) + "\n", encoding="utf-8")
log = OUT / "run.log"
print(json.dumps({"state": "FIRST_E8_FAILED2_PLUS_NEW6_STARTED", "source": HEAD}), flush=True)
with log.open("wb") as stream:
    done = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", str(SOURCE / "scripts/linux_gate.py"),
        "pytest", "--leg", "A", "--label", LABEL, "--", *selection["selectors"]],
        cwd=SOURCE, stdout=stream, stderr=subprocess.STDOUT, check=False)
verify()
spec = importlib.util.spec_from_file_location("e8_fixed_gate", SOURCE / "scripts/linux_gate.py")
assert spec and spec.loader
gate = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = gate
spec.loader.exec_module(gate)
summary = gate.find_result(log.read_text(encoding="utf-8"))
image_after = subprocess.check_output(["docker", "image", "inspect", image, "--format", "{{.Id}}"], encoding="utf-8").strip()
remaining = subprocess.check_output(["docker", "ps", "-aq", "--filter", "label=trader.linux-gate.label=" + LABEL], encoding="utf-8").strip()
result = {**selection, "exit": done.returncode, "summary": summary, "log_sha256": sha(log),
    "image_after": image_after, "owned_containers_after": remaining, "source_identity_before_after": True,
    "full_architecture_or_phase_accepted": False}
(OUT / "RESULT.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
print(json.dumps(result), flush=True)
assert done.returncode == 0 and image_before == image_after and remaining == ""
