"""Canonical actual-W/shadow20 static check; explicit Root slot/context release required."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path


HERE = Path(__file__).parent
ROOT = Path("//?/C:/Users/NSDAA/CRYPTO")
WORK = ROOT / ".claude/worktrees/wf_716d3a0b-6d1-1"
assert len(sys.argv) == 4, "args only after Root release: <label> <actual head> <actual tree>"
LABEL, HEAD, TREE = sys.argv[1:]
freeze = json.loads((HERE / "SOURCE_FREEZE.json").read_text(encoding="utf-8"))
pins = freeze["candidate_sha256"]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(name, value):
    (HERE / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


for logical, value in pins.items():
    assert sha(HERE / "candidate" / logical) == value == sha(HERE / "delivery" / logical)
    assert sha(WORK / logical) == freeze["original_sha256"][logical]
def context():
    paths = [WORK / "pyproject.toml", WORK / "requirements.lock", WORK / "requirements-dev.lock"]
    for folder in ("src", "tests", "scripts", "tools"):
        paths.extend((WORK / folder).rglob("*.py"))
    paths.extend((WORK / "src").rglob("py.typed"))
    return {path.relative_to(WORK).as_posix(): sha(path) for path in paths}


before = context()
argv = ["C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe", "-I", "-B", "-m", "mypy", "--no-incremental", "--cache-dir", str(HERE / "mypy-cache-canonical")]
for logical in sorted(pins):
    argv.extend(("--shadow-file", str(WORK / logical), str(HERE / "delivery" / logical)))
argv.append(str(WORK / "tests/unit/service/test_paper_profiles.py"))
write(LABEL + "_START.json", {"argv": argv, "cwd": str(WORK), "root_reported_head": HEAD, "root_reported_tree": TREE, "context_before": before, "candidate_before": pins, "runtime": "NO_PRODUCT_IMPORTS_OR_TESTS"})
result = subprocess.run(argv, cwd=WORK, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
(HERE / (LABEL + ".stdout.log")).write_bytes(result.stdout)
(HERE / (LABEL + ".stderr.log")).write_bytes(result.stderr)
candidate_after = {name: sha(HERE / "candidate" / name) for name in pins}
delivery_after = {name: sha(HERE / "delivery" / name) for name in pins}
after_context = context()
changed = {name: (before.get(name), after_context.get(name)) for name in before.keys() | after_context.keys() if before.get(name) != after_context.get(name)}
receipt = {"exit": result.returncode, "before": pins, "after": candidate_after, "delivery_after": delivery_after, "identity_qualified": pins == candidate_after == delivery_after and not changed, "context_files": len(before), "context_after": after_context, "live_context_changes": changed, "root_reported_head": HEAD, "root_reported_tree": TREE, "runtime": "UNRUN_PENDING_LINUX", "phase5": "OPEN"}
write(LABEL + "_RESULT.json", receipt)
print(result.stdout.decode("utf-8"))
print(result.stderr.decode("utf-8"))
print(json.dumps({"exit": result.returncode, "identity_qualified": receipt["identity_qualified"], "context_files": len(before), "changed": len(changed)}))
raise SystemExit(result.returncode or int(not receipt["identity_qualified"]))
