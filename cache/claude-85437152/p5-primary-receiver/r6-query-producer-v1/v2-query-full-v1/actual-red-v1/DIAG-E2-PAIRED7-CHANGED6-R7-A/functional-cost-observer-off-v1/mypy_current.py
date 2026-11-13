"""Static type qualification on Root's released b39 context; no product imports."""

import hashlib
import json
import subprocess
from pathlib import Path


ROOT = Path("//?/C:/Users/NSDAA/CRYPTO")
WORK = ROOT / ".claude/worktrees/wf_716d3a0b-6d1-1"
HERE = Path(__file__).parent
FULL = ROOT / ".cache/claude-85437152/p5-primary-receiver/r6-query-producer-v1/v2-query-full-v1"
LABEL = "FUNCTIONAL_COST_OFF_MYPY1"
CONTEXT = FULL / (LABEL + "_context")
LOGICAL = "tests/unit/service/test_native_paper_query_lifecycle.py"
CANDIDATE = HERE / "candidate_query_lifecycle.py"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(name, value):
    (HERE / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


assert not CONTEXT.exists()
assert sha(WORK / LOGICAL) == "4a63fea9b85f86c8c90eff2c4f35519dd9571533c7b9d33f6df7ba8c95bd46bb"
assert sha(CANDIDATE) == "d815da26de99e02df9ca77307cd0fc2d37e677c64ceb7f208253e10c5a7e7dc2"
expected = {
    "tests/unit/service/test_native_paper_primary_effect_receiver.py": "ce466",
    "tests/unit/service/test_native_paper_primary_observed.py": "f721dacb86c755996079771c4ffc171a0680aa686bc01014f2ce73c7653af645",
    "tests/unit/service/test_native_paper_initial_state.py": "a186d5ec",
    "tests/unit/service/test_native_paper_order_records.py": "c3b6b272",
}
context_dependencies = {name: sha(WORK / name) for name in expected}
assert all(context_dependencies[name].startswith(prefix) for name, prefix in expected.items())
paths = [WORK / "pyproject.toml", *(WORK / "src").rglob("*.py"), *(WORK / "tests").rglob("*.py"), *(WORK / "scripts").rglob("*.py"), *(WORK / "src").rglob("py.typed")]
originals = {}
for path in paths:
    relative = path.relative_to(WORK).as_posix()
    raw = path.read_bytes()
    originals[relative] = hashlib.sha256(raw).hexdigest()
    target = CONTEXT / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(raw)
pins = {LOGICAL: sha(CANDIDATE)}
(CONTEXT / LOGICAL).write_bytes(CANDIDATE.read_bytes())
argv = ["C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe", "-I", "-B", "-m", "mypy", "--cache-dir", str(FULL / "mypy-cache"), LOGICAL]
write(LABEL + "_START.json", {"argv": argv, "cwd": str(CONTEXT), "root_reported_source_head": "b39a02ee210d302459d1081f0847010e86a871be", "context_dependencies": context_dependencies, "context_before": originals, "inputs": pins, "runtime": "NO_PRODUCT_IMPORTS_OR_TESTS"})
result = subprocess.run(argv, cwd=CONTEXT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
(HERE / (LABEL + ".stdout.log")).write_bytes(result.stdout)
(HERE / (LABEL + ".stderr.log")).write_bytes(result.stderr)
after = {LOGICAL: sha(CANDIDATE)}
snapshot = {LOGICAL: sha(CONTEXT / LOGICAL)}
changed = {name: value for name, value in originals.items() if not (WORK / name).exists() or sha(WORK / name) != value}
context_changed = {name: value for name, value in originals.items() if name != LOGICAL and sha(CONTEXT / name) != value}
receipt = {
    "exit": result.returncode,
    "before": pins,
    "after": after,
    "snapshot": snapshot,
    "identity_qualified": pins == after == snapshot,
    "context_files": len(originals),
    "live_context_changes": changed,
    "snapshot_context_changes": context_changed,
    "all_live_context_unchanged": not changed,
    "all_snapshot_context_unchanged": not context_changed,
    "context_dependencies": context_dependencies,
    "root_reported_source_head": "b39a02ee210d302459d1081f0847010e86a871be",
    "runtime": "UNRUN_PENDING_LINUX",
}
write(LABEL + "_RESULT.json", receipt)
print(result.stdout.decode("utf-8"))
print(result.stderr.decode("utf-8"))
print(json.dumps(receipt, ensure_ascii=True))
raise SystemExit(result.returncode or int(not receipt["identity_qualified"] or bool(changed) or bool(context_changed)))
