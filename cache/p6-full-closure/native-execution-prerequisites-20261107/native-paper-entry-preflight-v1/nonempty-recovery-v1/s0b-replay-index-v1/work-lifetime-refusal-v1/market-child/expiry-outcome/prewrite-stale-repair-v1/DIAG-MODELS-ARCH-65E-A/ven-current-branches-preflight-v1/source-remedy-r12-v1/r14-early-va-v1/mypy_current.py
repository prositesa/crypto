"""Static-only shadow20. Do not start until Root releases a current frozen context."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path


ROOT = Path("//?/C:/Users/NSDAA/CRYPTO")
WORK = ROOT / ".claude/worktrees/wf_716d3a0b-6d1-1"
HERE = Path(__file__).parent
FULL = ROOT / ".cache/claude-85437152/p5-primary-receiver/r6-query-producer-v1/v2-query-full-v1"
assert len(sys.argv) == 4, "Root must first release current head/tree; args: <label> <head> <tree>"
LABEL, HEAD, TREE = sys.argv[1:]
CONTEXT = FULL / (LABEL + "_context")
assert not CONTEXT.exists(), "Each historical static preparation/result remains immutable"
freeze = json.loads((HERE / "SOURCE_FREEZE.json").read_text(encoding="utf-8"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(name, value):
    (HERE / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


pins = freeze["candidate_sha256"]
for logical, expected in pins.items():
    assert sha(HERE / "delivery" / logical) == expected
    assert sha(HERE / "candidate" / logical) == expected
    assert sha(WORK / logical) == freeze["original_sha256"][logical]
paths = [WORK / "pyproject.toml", *(WORK / "src").rglob("*.py"), *(WORK / "tests").rglob("*.py"), *(WORK / "scripts").rglob("*.py"), *(WORK / "src").rglob("py.typed")]
originals = {}
for path in paths:
    relative = path.relative_to(WORK).as_posix()
    raw = path.read_bytes()
    originals[relative] = hashlib.sha256(raw).hexdigest()
    target = CONTEXT / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(raw)
for logical in pins:
    (CONTEXT / logical).write_bytes((HERE / "delivery" / logical).read_bytes())
argv = ["C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe", "-I", "-B", "-m", "mypy", "--cache-dir", str(FULL / "mypy-cache"), *sorted(pins)]
write(LABEL + "_START.json", {"argv": argv, "cwd": str(CONTEXT), "root_reported_head": HEAD, "root_reported_tree": TREE, "context_before": originals, "inputs": pins, "runtime": "NO_PRODUCT_IMPORTS_OR_TESTS"})
result = subprocess.run(argv, cwd=CONTEXT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
(HERE / (LABEL + ".stdout.log")).write_bytes(result.stdout)
(HERE / (LABEL + ".stderr.log")).write_bytes(result.stderr)
after = {name: sha(HERE / "candidate" / name) for name in pins}
delivery = {name: sha(HERE / "delivery" / name) for name in pins}
snapshot = {name: sha(CONTEXT / name) for name in pins}
changed = {name: value for name, value in originals.items() if not (WORK / name).exists() or sha(WORK / name) != value}
context_changed = {name: value for name, value in originals.items() if name not in pins and sha(CONTEXT / name) != value}
receipt = {"exit": result.returncode, "before": pins, "after": after, "delivery": delivery, "snapshot": snapshot, "identity_qualified": pins == after == delivery == snapshot, "context_files": len(originals), "live_context_changes": changed, "snapshot_context_changes": context_changed, "root_reported_head": HEAD, "root_reported_tree": TREE, "runtime": "UNRUN_PENDING_LINUX", "independent_R14_delta_review": "ROOT_PENDING_TYPING_IS_NOT_RUNTIME_ACCEPTANCE"}
write(LABEL + "_RESULT.json", receipt)
print(result.stdout.decode("utf-8"))
print(result.stderr.decode("utf-8"))
print(json.dumps({"exit": result.returncode, "identity_qualified": receipt["identity_qualified"], "context_files": len(originals), "live_changes": len(changed), "snapshot_changes": len(context_changed)}))
raise SystemExit(result.returncode or int(not receipt["identity_qualified"] or bool(changed) or bool(context_changed)))
