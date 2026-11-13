"""Paired7 cache typing. Copy frozen context; never import product or tests."""
from pathlib import Path
import hashlib
import json
import subprocess
import sys

e = Path(__file__).parent
f = e.parent
w = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_716d3a0b-6d1-1")
sha = lambda raw: hashlib.sha256(raw).hexdigest()
label = sys.argv[1]
assert sha((f / "E2_SOURCE_FREEZE_R2.json").read_bytes()) == "90bd24d5a877a5f9ae8ff19d7e8462edc6c72f9157869806283b105ed893c0a6"
freeze = json.loads((f / "E2_SOURCE_FREEZE_R2.json").read_text(encoding="utf-8"))
inputs = {name: f / "delivery-e2-r2" / name for name in freeze["pins"]}
for name, value in freeze["pins"].items():
    assert sha(inputs[name].read_bytes()) == value
inputs["src/trader/risk/native_paper.py"] = f / "native-catalog-counterpart-v1/candidate_native_paper.py"
assert sha(inputs["src/trader/risk/native_paper.py"].read_bytes()) == "7c375bf3e71f9e284ad1956f929ee20c748d299031a25ea65ee800ac0503d1ed"
names = list(json.loads((e / "AUTHOR_CLAIM.json").read_text(encoding="utf-8"))["originals"])
inputs.update({name: e / "candidate" / name for name in names})
context = e / (label + "_context")
assert not context.exists()
context_files = [w / "pyproject.toml", *(w / "src").rglob("*.py"), *(w / "tests").rglob("*.py"), *(w / "scripts").rglob("*.py"), *(w / "src").rglob("py.typed")]
originals = {}
for path in context_files:
    name = path.relative_to(w).as_posix()
    raw = path.read_bytes()
    originals[name] = sha(raw)
    target = context / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(raw)
pins = {}
for name, path in inputs.items():
    raw = path.read_bytes()
    pins[name] = sha(raw)
    target = context / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(raw)
argv = ["C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe", "-I", "-B", "-m", "mypy", "--cache-dir", str(e / "mypy-cache"), *inputs]
(e / (label + "_START.json")).write_text(json.dumps({"argv": argv, "originals": originals, "candidate": pins, "runtime": "NO_PRODUCT_IMPORTS_OR_TEST_EXECUTION"}, indent=2) + "\n", encoding="utf-8")
result = subprocess.run(argv, cwd=context, capture_output=True, check=False)
(e / (label + ".stdout.log")).write_bytes(result.stdout)
(e / (label + ".stderr.log")).write_bytes(result.stderr)
after = {name: sha(path.read_bytes()) for name, path in inputs.items()}
snapshot = {name: sha((context / name).read_bytes()) for name in inputs}
live_changes = {name: value for name, value in originals.items() if not (w / name).exists() or sha((w / name).read_bytes()) != value}
receipt = {"exit": result.returncode, "before": pins, "after": after, "snapshot": snapshot, "identity_qualified": pins == after == snapshot, "all_live_context_unchanged": not live_changes, "live_context_changes": live_changes, "context_files": len(originals), "runtime": "UNRUN_PENDING_LINUX"}
(e / (label + "_RESULT.json")).write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
print(result.stdout.decode("utf-8"))
print(result.stderr.decode("utf-8"))
print(json.dumps(receipt))
raise SystemExit(result.returncode or int(not receipt["identity_qualified"] or bool(live_changes)))
