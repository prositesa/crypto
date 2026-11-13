"""Current3561 isolated diagnostic typing; never import product/test modules."""
from pathlib import Path
import hashlib
import json
import subprocess

e = Path(__file__).parent
f = e.parents[2]
w = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_716d3a0b-6d1-1")
sha = lambda raw: hashlib.sha256(raw).hexdigest()
label = "FRESH_INTAKE_MYPY1"
context = f / (label + "_context")
assert not context.exists()
observer = "tests/unit/service/test_native_paper_primary_effect_receiver.py"
original = "tests/unit/service/test_native_paper_primary_observed.py"
assert sha((w / observer).read_bytes()) == "227e9346e476a5df78ae7617752897dadaaea170455904b066f98d5017dcfeba"
clk = {
    "tests/unit/service/test_native_paper_initial_state.py": "a186d5ec",
    "tests/unit/service/test_native_paper_order_records.py": "c3b6b272",
}
assert all(sha((w/name).read_bytes()).startswith(prefix) for name,prefix in clk.items())
files = [w / "pyproject.toml", *(w / "src").rglob("*.py"), *(w / "tests").rglob("*.py"), *(w / "scripts").rglob("*.py"), *(w / "src").rglob("py.typed")]
originals = {}
for path in files:
    name = path.relative_to(w).as_posix()
    raw = path.read_bytes()
    originals[name] = sha(raw)
    p = context / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(raw)
inputs = {original: e / "candidate" / original, observer: w / observer}
pins = {name: sha(path.read_bytes()) for name,path in inputs.items()}
(context / original).write_bytes(inputs[original].read_bytes())
argv = ["C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe", "-I", "-B", "-m", "mypy", "--cache-dir", str(f / "mypy-cache"), *inputs]
(e / (label + "_START.json")).write_text(json.dumps({"argv": argv, "cwd": str(context), "Root_head_reported": "Root D9 source plus doc0aa (no Git read)", "inputs": pins, "context_before": originals, "runtime": "NO_PRODUCT_IMPORTS_OR_TESTS"}, indent=2) + "\n", encoding="utf-8")
result = subprocess.run(argv, cwd=context, capture_output=True, check=False)
(e / (label + ".stdout.log")).write_bytes(result.stdout)
(e / (label + ".stderr.log")).write_bytes(result.stderr)
after = {name: sha(path.read_bytes()) for name,path in inputs.items()}
snapshot = {name: sha((context / name).read_bytes()) for name in inputs}
changed = {name:value for name,value in originals.items() if not (w/name).exists() or sha((w/name).read_bytes()) != value}
receipt = {"exit": result.returncode, "before": pins, "after": after, "snapshot": snapshot, "identity_qualified": pins==after==snapshot, "context_files": len(originals), "live_context_changes": changed, "all_live_context_unchanged": not changed, "runtime": "UNRUN_PENDING_LINUX"}
(e / (label + "_RESULT.json")).write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
print(result.stdout.decode("utf-8"))
print(result.stderr.decode("utf-8"))
print(json.dumps(receipt))
raise SystemExit(result.returncode or int(not receipt["identity_qualified"] or bool(changed)))
