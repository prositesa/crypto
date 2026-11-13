"""Isolated paired Source3+Native counterpart typing only; no product imports."""
from pathlib import Path
import hashlib
import json
import subprocess
import sys

evidence = Path(__file__).parent
work = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_716d3a0b-6d1-1")
label = sys.argv[1] if len(sys.argv) > 1 else "E2_MYPY1"
context = evidence / (label + "_context")
assert not context.exists()
files = [work / "pyproject.toml", *(work / "src").rglob("*.py"), *(work / "tests").rglob("*.py"), *(work / "scripts").rglob("*.py"), *(work / "src").rglob("py.typed")]
originals = {}
sha = lambda raw: hashlib.sha256(raw).hexdigest()
for path in files:
    name = path.relative_to(work).as_posix()
    raw = path.read_bytes()
    originals[name] = sha(raw)
    target = context / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(raw)
targets = ["src/trader/store/repos/paper.py", "src/trader/store/repos/paper_risk.py", "src/trader/sys/service/paper_primary_effects.py", "src/trader/risk/native_paper.py"]
inputs = {name: evidence / "candidate" / name for name in targets[:-1]}
test = "tests/unit/store/test_paper_primary_effect_completion_v2_full.py"
targets.insert(3, test)
inputs[test] = evidence / "candidate" / test
inputs[targets[-1]] = evidence / "native-catalog-counterpart-v1/candidate_native_paper.py"
assert sha(inputs[targets[-1]].read_bytes()) == "7c375bf3e71f9e284ad1956f929ee20c748d299031a25ea65ee800ac0503d1ed"
pins = {}
for name, path in inputs.items():
    raw = path.read_bytes()
    pins[name] = sha(raw)
    (context / name).write_bytes(raw)
argv = ["C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe", "-I", "-B", "-m", "mypy", "--cache-dir", str(evidence / "mypy-cache"), *targets]
(evidence / (label + "_START.json")).write_text(json.dumps({"argv": argv, "cwd": str(context), "original_context": originals, "candidate_pins": pins, "runtime": "NO_PRODUCT_IMPORT_OR_TEST_EXECUTION"}, indent=2) + "\n", encoding="utf-8")
result = subprocess.run(argv, cwd=context, capture_output=True, check=False)
(evidence / (label + ".stdout.log")).write_bytes(result.stdout)
(evidence / (label + ".stderr.log")).write_bytes(result.stderr)
after = {name: sha(path.read_bytes()) for name, path in inputs.items()}
snapshot = {name: sha((context / name).read_bytes()) for name in targets}
receipt = {"exit": result.returncode, "before": pins, "after": after, "snapshot_after": snapshot, "identity_qualified": pins == after == snapshot, "context_files": len(originals), "runtime": "UNRUN_PENDING_LINUX", "test_controls": "ACTUAL_Q_SQL_CONTROLS_AUTHORED_RUNTIME_UNRUN; SOURCE_WIP_NOT_DELIVERY"}
(evidence / (label + "_RESULT.json")).write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
print(result.stdout.decode("utf-8"))
print(result.stderr.decode("utf-8"))
print(json.dumps(receipt))
raise SystemExit(result.returncode or int(not receipt["identity_qualified"]))
