import ast
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tomllib

ROOT = Path("C:/Users/NSDAA/CRYPTO")
WORK = ROOT / ".claude/worktrees/p5-native-order-machine"
ARCHIVE = ROOT / ".cache/continuation-20261024/linux-archives/P5-E2-V2-CURRENT-C460-20261106"
SOURCE = ARCHIVE / "source"
HEAD = "c4601f2e9aca07c202f03bc6922437314741bb1b"
LABEL = "P5-E2-V2-CURRENT-ARCH-ORDINARY"
OUT = ROOT / ".cache/p6-full-closure/p5-native-order-machine-20261106/source-ready-v2/first-current-native"
NODES = [
    "tests/architecture",
    "tests/unit/store/test_order_machine.py::test_native_postcommit_observer_refuses_the_actual_open_sqlite_transaction",
    "tests/unit/execution/test_engine.py::test_native_claim_full_history_stays_off_loop_and_late_commit_never_hands_off",
]
FROZEN = json.loads((ARCHIVE / "manifest.json").read_text(encoding="utf-8"))
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def git(*args):
    return subprocess.check_output(["git", *args], cwd=WORK, encoding="utf-8").strip()
def verify():
    assert HEAD == FROZEN["head"] == git("rev-parse", "HEAD")
    assert not git("status", "--porcelain")
    assert sha(ARCHIVE / "source.zip") == FROZEN["archive_sha256"]
    assert set(git("ls-tree", "-r", "--name-only", HEAD).splitlines()) == set(FROZEN["files"])
    for name, pin in FROZEN["files"].items():
        assert sha(SOURCE / name) == sha(WORK / name) == pin, name
verify()
old = tomllib.loads(git("show", "20fae264acf74ff00e8753855fb254310f04258f:pyproject.toml"))
new = tomllib.loads((SOURCE / "pyproject.toml").read_text(encoding="utf-8"))
added = ["approve/static/app.css", "approve/static/app.js", "approve/static/index.html", "approve/static/pair.html"]
data = new["tool"]["setuptools"]["package-data"]["trader_safebox"]
assert data[:len(added)] == added
new["tool"]["setuptools"]["package-data"]["trader_safebox"] = data[len(added):]
assert old == new, "Other config/grant inputs need a new disposition"
for selector in NODES:
    path, *names = selector.split("::")
    actual = SOURCE / path
    files = [actual] if actual.is_file() else list(actual.rglob("test_*.py"))
    assert files
    for file in files:
        tree = ast.parse(file.read_text(encoding="utf-8"))
        for name in names:
            assert any(isinstance(node, (ast.ClassDef, ast.FunctionDef)) and node.name == name for node in ast.walk(tree))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "parametrize":
                arg = node.args[0]
                names_literal = [part.strip() for part in arg.value.split(",")] if isinstance(arg, ast.Constant) and isinstance(arg.value, str) else [
                    item.value for item in arg.elts if isinstance(item, ast.Constant)
                ] if isinstance(arg, (ast.List, ast.Tuple)) else []
                assert "request" not in names_literal
OUT.mkdir(exist_ok=False)
image = "trader-linux-test:c4c2f8cdce5c"
image_before = subprocess.check_output(["docker", "image", "inspect", image, "--format", "{{.Id}}"], encoding="utf-8").strip()
own_filter = "label=trader.linux-gate.label=" + LABEL
assert not subprocess.check_output(["docker", "ps", "-aq", "--filter", own_filter], encoding="utf-8").strip()
selection = {
    "source": HEAD, "files": len(FROZEN["files"]), "archive_sha256": FROZEN["archive_sha256"],
    "nodes": NODES, "image_before": image_before, "selector_AST_and_reserved_request_checked": True,
    "input_qualification": "All24 V2 source pins exact. Only semantic pyproject delta is four SI8 static package-data entries; all grants/tool settings equal. User ownership/style doc amendments adopted. Run affected architecture before any expensive whole train.",
    "scope": "FIRST V2 ordinary controls and current affected architecture only; no Root peer5 or whole gate.",
}
(OUT / "SELECTION.json").write_text(json.dumps(selection, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"state": "FIRST_CURRENT_NATIVE_STARTED", "source": HEAD, "nodes": NODES}), flush=True)
log = OUT / "run.log"
with log.open("wb") as stream:
    done = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", str(SOURCE / "scripts/linux_gate.py"),
        "pytest", "--leg", "A", "--label", LABEL, "--", *NODES], cwd=SOURCE, stdout=stream,
        stderr=subprocess.STDOUT, check=False)
verify()
spec = importlib.util.spec_from_file_location("e2_current_gate", SOURCE / "scripts/linux_gate.py")
assert spec and spec.loader
gate = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = gate
spec.loader.exec_module(gate)
summary = gate.find_result(log.read_text(encoding="utf-8"))
image_after = subprocess.check_output(["docker", "image", "inspect", image, "--format", "{{.Id}}"], encoding="utf-8").strip()
remaining = subprocess.check_output(["docker", "ps", "-aq", "--filter", own_filter], encoding="utf-8").strip()
result = {
    **selection, "exit": done.returncode, "summary": summary, "log_sha256": sha(log),
    "source_archive_Git_worktree_identity_before_and_after": True,
    "image_after": image_after, "own_containers_after": remaining,
    "automatic_retry": False, "full_phase_or_factory_accepted": False,
}
(OUT / "RESULT.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
print(json.dumps(result), flush=True)
assert image_before == image_after and remaining == ""
assert done.returncode == 0
