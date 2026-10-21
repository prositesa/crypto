"""Read-only raw/source audit of the actual-package historical preview focus run."""

import ast
import hashlib
import json
from pathlib import Path
import subprocess

root = Path("C:/Users/NSDAA/CRYPTO")
here = root / ".cache/p4-impl/R11/resume-20261019/dry-run-v1"
run = root / ".cache/linux-gate/R11-DRY-RUN/run-0001"
out = here / "independent-focused-review-01a15df5.json"
assert not out.exists()


def sha(value):
    return hashlib.sha256(value).hexdigest()


def git(*args):
    return subprocess.check_output(["git", *args], cwd=root)


freeze_bytes = (here / "focused-before.json").read_bytes()
assert sha(freeze_bytes).startswith("e39f67cf")
freeze = json.loads(freeze_bytes)
head = freeze["head"]
assert head == freeze["origin"] == git("rev-parse", "HEAD").decode().strip()
paths = set(filter(None, git("-c", "core.fsmonitor=false", "ls-files", "-z").decode().split("\0")))
paths |= {"src/trader/risk/engine.py", "tests/unit/risk/test_engine_app.py"}
assert len(paths) == 963 and paths == set(freeze["pins"])
for path, expected in freeze["pins"].items():
    assert sha((root / path).read_bytes()) == expected, path

summary_bytes = (run / "summary.json").read_bytes()
summary = json.loads(summary_bytes)
assert summary["head"] == head
assert summary["label"] == "R11-DRY-RUN"
assert summary["verdict"] == "GREEN" and summary["findings"] == []
raw = (run / "pytest-B.log").read_bytes()
text = raw.decode()
markers = [line.removeprefix("LINUX-GATE-RESULT ") for line in text.splitlines()
           if line.startswith("LINUX-GATE-RESULT ")]
assert len(markers) == 1
actual = json.loads(markers[0])
assert actual["steps"] == summary["steps"]
assert actual["python"] == summary["python"] == "3.14.8"
assert actual["machine"] == summary["machine"] == "x86_64"
assert set(actual["steps"]) == {"snapshot", "install", "pytest-B"}
assert all(step["exit"] == 0 for step in actual["steps"].values())
assert actual["steps"]["snapshot"]["files"] == 964
assert actual["steps"]["snapshot"]["skipped"] == 0
report = actual["steps"]["pytest-B"]["report"]
assert report == {"exit_status": 0, "outcomes": {"passed": 304}, "deselected": 0, "failures": [], "skips": {}}
assert "304 passed in 35.87s" in text
command = next(line for line in text.splitlines() if line.startswith("===== pytest-B:"))
selectors = ["tests/unit/risk/test_engine_app.py", "tests/architecture/test_tripwires.py",
             "tests/architecture/test_risk_static.py"]
assert command.endswith(" ".join(selectors))
assert "/opt/venv/bin/python -m pytest -p scripts.linux_gate" in command
assert " -c " not in command and "sys.modules" not in text
assert "pip install --isolated --no-index --no-deps --no-build-isolation" in text
assert " -e /work" in text

test_path = "tests/unit/risk/test_engine_app.py"
test_text = (root / test_path).read_text()
tree = ast.parse(test_text)
imports = [node for node in tree.body if isinstance(node, ast.ImportFrom)]
assert any(node.module == "trader.risk" and any(alias.name == "engine" and alias.asname == "app" for alias in node.names) for node in imports)
assert any(node.module == "trader.risk.engine" and {alias.name for alias in node.names} == {"PreviewPacket", "RiskEngine"} for node in imports)
assert "sys.modules" not in test_text and "spec_from_file_location" not in test_text
assert "importlib" not in test_text
assert any(isinstance(node, ast.ClassDef) and node.name == "RiskEngine"
           for node in ast.parse((root / "src/trader/risk/engine.py").read_text()).body)

# Count only this module's explicit test definitions/parameter lists, without
# importing it or executing fixtures. No param list here is dynamically created.
cases = 0
definitions = []
for node in tree.body:
    if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) or not node.name.startswith("test_"):
        continue
    weight = 1
    for decorator in node.decorator_list:
        if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == "parametrize":
            assert len(decorator.args) >= 2
            values = decorator.args[1]
            assert isinstance(values, (ast.List, ast.Tuple))
            weight *= len(values.elts)
    cases += weight
    definitions.append({"test": node.name, "cases": weight})
assert cases == 38
assert sum(row["cases"] for row in definitions if row["test"].startswith("test_optional_stage_a_")) == 8

root_receipt_path = here / "focused-root-audit.json"
root_receipt = json.loads(root_receipt_path.read_bytes())
assert sha(root_receipt_path.read_bytes()) == "37201e7e110f0032ba5764b8d5d5897959837c74b7ad7d93da28e16c49c08c58"
assert root_receipt["sourceFiles"] == 963 and root_receipt["allPinnedBytesUnchanged"]
assert root_receipt["rawSha256"] == {"pytest-B.log": sha(raw), "summary.json": sha(summary_bytes)}

receipt = {
    "schema": "same-r11-independent-actual-preview-focus-audit-v1",
    "reviewer": "Codex multiplier_review subagent, session 01a15df5-6257-7fc3-afe6-b80353d44d12",
    "scope": "Read-only completed raw-log/report/selection/actual-source audit. No pytest, fixture execution, module preload, tracked edit or rerun.",
    "head": head,
    "source_freeze": {"path": "focused-before.json", "sha256": sha(freeze_bytes), "files": 963,
                      "all_paths_and_raw_bytes_exact": True,
                      "actual_working_source_includes_declared_untracked_engine_and_test": True},
    "snapshot_files": 964,
    "extra_ignored_snapshot_file_raw_bytes_not_claimed": True,
    "run": str(run),
    "runtime": {"python": "3.14.8", "machine": "x86_64"},
    "raw_command": command,
    "selectors": selectors,
    "raw_marker_exact_summary_steps": True,
    "outcomes": {"passed": 304}, "deselected": 0, "failures": [], "skips": {},
    "actual_pytest_text_duration_seconds": 35.87,
    "preview_cases_counted_from_actual_AST": 38,
    "new_historical_stage_a_cases_counted_from_actual_AST": 8,
    "remaining_selected_architecture_cases": 266,
    "actual_import_origin": "Actual source package trader.risk.engine and ordinary editable /work install followed by python -m pytest; test AST imports PreviewPacket/RiskEngine from that module and engine as app. No cache module preload or importlib/sys.modules replacement exists in the actual test.",
    "actual_source_pins": {p: freeze["pins"][p] for p in [
        "src/trader/risk/engine.py", test_path, "tests/architecture/rules/scope.py", "tests/architecture/test_tripwires.py"]},
    "raw_sha256": {"pytest-B.log": sha(raw), "summary.json": sha(summary_bytes)},
    "root_receipt_sha256": sha(root_receipt_path.read_bytes()),
    "acceptance_scope": "Finite historical read-only preview and new historical Stage A association controls only. Injected provider remains declared read-only, unauthenticated; no native currentness, complete RiskGate/evaluate/recheck/feasibility/admission/lifecycle/durable ownership or whole-R11 acceptance.",
    "conclusion": "CLOSED focused run: actual-package Linux 304 passed, zero failure/error/skip/deselection, all 963 BEFORE-launch source pins unchanged. Authoritative full gate remains pending.",
}
out.write_text(json.dumps(receipt, indent=2) + "\n")
print(json.dumps({"receipt": str(out), "sha256": sha(out.read_bytes()), "conclusion": receipt["conclusion"]}))
