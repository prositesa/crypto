
"""Byte-exact private typing context; canonical CLI only, no product execution. Final13 requires fresh Root context release."""
from pathlib import Path
import ast
import fnmatch
import hashlib
import json
import os
import subprocess
import sys

ROOT = Path(r"C:\Users\NSDAA\CRYPTO")
WORK = ROOT / ".claude/worktrees/wf_716d3a0b-6d1-1"
HERE = Path(__file__).parent
BASE = ROOT / ".cache/r14-hubstats-type7"
CONTEXT = BASE / "context"
assert len(sys.argv) == 4
LABEL, HEAD, TREE = sys.argv[1:]
manifest_path = HERE / "SOURCE_FREEZE_ROOT_BOOTSTRAP14_PRETYPE.json"
assert hashlib.sha256(manifest_path.read_bytes()).hexdigest() == "981239cace52a6e6123e0b01f27a1e542edb9d3e1307e51d28eba514cd839cb5"
manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
assert len(manifest["files"]) == 14
pins = {row["logical"]: row["sha256"] for row in manifest["files"]}
root_wiring = "src/trader/sys/service/execution_bootstrap.py"
candidate_paths = {
    row["logical"]: (Path(row["immutable_path"]) if row["logical"] == root_wiring
                     else HERE / "candidate" / row["logical"])
    for row in manifest["files"]
}
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
gate = WORK / "scripts/linux_gate.py"
gate_ast = ast.parse(gate.read_text(encoding="utf-8"))
policy_names = {"SECRET_DIRS", "SECRET_NAMES", "PRUNED_DIRECTORIES", "TOOL_CACHE_DIRECTORIES"}
policy_nodes = {node.target.id: node.value for node in gate_ast.body
                if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name)
                and node.target.id in policy_names}
def policy_literal(node):
    if isinstance(node, ast.Name):
        assert node.id in policy_names
        return policy_literal(policy_nodes[node.id])
    if isinstance(node, ast.Call):
        assert isinstance(node.func, ast.Name) and node.func.id == "frozenset"
        assert len(node.args) == 1 and not node.keywords
        return frozenset(policy_literal(node.args[0]))
    if isinstance(node, ast.Set):
        result = set()
        for item in node.elts:
            if isinstance(item, ast.Starred):
                result.update(policy_literal(item.value))
            else:
                result.add(ast.literal_eval(item))
        return result
    return ast.literal_eval(node)
policies = {name: policy_literal(policy_nodes[name]) for name in policy_names}


def refusal(name):
    parts = name.split("/")
    if name.startswith("/") or "\\" in name or any(part in ("", ".", "..") for part in parts):
        return "unsafe path"
    if any(part in policies["PRUNED_DIRECTORIES"] for part in parts[:-1]):
        return "pruned directory"
    if any(part.lower() in policies["SECRET_DIRS"] for part in parts[:-1]):
        return "secret directory"
    if any(fnmatch.fnmatchcase(parts[-1].lower(), pattern) for pattern in policies["SECRET_NAMES"]):
        return "secret name"
    return None


def write(name, value):
    (HERE / name).write_bytes((json.dumps(value, indent=2) + "\n").encode("utf-8"))


def source_inventory():
    names = ["pyproject.toml", "requirements.lock", "requirements-dev.lock"]
    for folder in ("src", "tests", "scripts", "tools"):
        for directory, directories, files in os.walk(WORK / folder, followlinks=False):
            directories[:] = [name for name in directories
                               if name not in policies["PRUNED_DIRECTORIES"]
                               and name.lower() not in policies["SECRET_DIRS"]]
            prefix = os.path.relpath(directory, WORK).replace("\\", "/")
            for name in files:
                if name.endswith(".py") or folder == "src" and name == "py.typed":
                    logical = prefix + "/" + name
                    assert refusal(logical) is None, "shared-name privacy refusal before file read"
                    names.append(logical)
    assert len(names) == len(set(names))
    for name in names:
        assert refusal(name) is None, "shared-name privacy refusal before path"
    return {name: sha(WORK / name) for name in sorted(names)}


before = source_inventory()
assert len(before) == 2093, "Root released exact physical typing context count"
for row in manifest["files"]:
    name = row["logical"]
    assert refusal(name) is None, "shared-name privacy refusal before candidate path"
    assert sha(candidate_paths[name]) == row["sha256"] == sha(Path(row["immutable_path"]))
    assert before.get(name) == row["original_sha256"]
assert not BASE.exists(), "new private context must not overwrite earlier evidence"
CONTEXT.mkdir(parents=True)
for name, value in before.items():
    origin, target = WORK / name, CONTEXT / name
    data = origin.read_bytes()
    assert hashlib.sha256(data).hexdigest() == value
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
for row in manifest["files"]:
    target = CONTEXT / row["logical"]
    target.parent.mkdir(parents=True, exist_ok=True)
    data = Path(row["immutable_path"]).read_bytes()
    assert hashlib.sha256(data).hexdigest() == row["sha256"]
    target.write_bytes(data)


def actual_context():
    names = []
    for directory, directories, files in os.walk(CONTEXT, followlinks=False):
        for name in files:
            logical = (Path(directory) / name).relative_to(CONTEXT).as_posix()
            assert refusal(logical) is None, "context privacy refusal before path"
            names.append(logical)
    return {name: sha(CONTEXT / name) for name in sorted(names)}


expected = {**before, **pins}
virtual = sorted(set(pins) - set(before))
assert len(virtual) == 2
snapshot = actual_context()
assert snapshot == expected
assert len(snapshot) == 2095
assert source_inventory() == before
argv = ["C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe", "-I", "-B", "-m", "mypy",
        "--config-file", str(CONTEXT / "pyproject.toml"),
        "--no-incremental", "--cache-dir", str(BASE / "mypy-cache-private")]
targets = [
    "src/trader/sys/service/execution_bootstrap.py",
]
assert len(targets) == 1 and all(name in pins for name in targets)
argv.extend(str(CONTEXT / name) for name in targets)
write(LABEL + "_START.json", {
    "status": "PRIVATE_EXACT_CONTEXT_CANONICAL_CLI_STATIC_ONLY",
    "source14_manifest_sha256": sha(manifest_path),
    "argv": argv, "cwd": str(CONTEXT), "source_before": before,
    "context_before": snapshot, "candidate_before": pins, "actual_targets": targets,
    "candidate_paths": {name: str(path) for name, path in candidate_paths.items()},
    "new2_logical_paths": virtual, "shared_name_refusal_first": True,
    "shared_policy_source_sha256": sha(gate),
    "root_reported_head": HEAD, "root_reported_tree": TREE,
    "physical_source_count": len(before), "typing_context_count": len(snapshot),
    "markers": [name for name in before if name.endswith("py.typed")],
    "runtime": "UNRUN_NO_PRODUCT_IMPORTS_OR_TESTS",
    "mode_limitation": "PRIVATE_STATIC_CONTEXT_NOT_ACTUAL_GATE_OR_RUNTIME_ACCEPTANCE"
})
result = subprocess.run(argv, cwd=CONTEXT, capture_output=True, check=False)
(HERE / (LABEL + ".stdout.log")).write_bytes(result.stdout)
(HERE / (LABEL + ".stderr.log")).write_bytes(result.stderr)
after = source_inventory()
context_after = actual_context()
candidate_after = {name: sha(candidate_paths[name]) for name in pins}
delivery_after = {row["logical"]: sha(Path(row["immutable_path"])) for row in manifest["files"]}
source_changes = {name: [before.get(name), after.get(name)]
                  for name in before.keys() | after.keys() if before.get(name) != after.get(name)}
context_changes = {name: [expected.get(name), context_after.get(name)]
                   for name in expected.keys() | context_after.keys()
                   if expected.get(name) != context_after.get(name)}
manifest_after = sha(manifest_path)
identity = (not source_changes and not context_changes and pins == candidate_after == delivery_after
            and manifest_after == "981239cace52a6e6123e0b01f27a1e542edb9d3e1307e51d28eba514cd839cb5")
receipt = {
    "exit": result.returncode, "identity_qualified": identity,
    "source14_manifest_after": manifest_after,
    "physical_source_count": len(before), "context_files": len(expected),
    "source_after": after, "context_after": context_after,
    "source_changes": source_changes, "context_changes": context_changes,
    "candidate_after": candidate_after, "delivery_after": delivery_after,
    "new2_still_absent_in_W": all(not (WORK / name).exists() for name in virtual),
    "root_keyword_candidate_uses_Root_original_immutable_delivery": str(candidate_paths[root_wiring]),
    "candidate_paths": {name: str(path) for name, path in candidate_paths.items()},
    "root_reported_head": HEAD, "root_reported_tree": TREE,
    "runtime": "UNRUN", "phase5": "OPEN",
    "mode": "PRIVATE_EXACT_STATIC_CONTEXT_NOT_GATE_ACCEPTANCE",
    "actual_targets": targets, "unchanged13_type_evidence_reused": "Exact final13 freeze0ae6 + MYPY6 PASS1 a619 and earlier unchanged12 evidence reused; target Root one-keyword wiring only; not synthetic full14 GREEN"
}
write(LABEL + "_RESULT.json", receipt)
print(result.stdout.decode("utf-8"))
print(result.stderr.decode("utf-8"))
print(json.dumps({"exit": result.returncode, "identity_qualified": identity,
                  "physical": len(before), "context": len(expected)}))
sys.exit(result.returncode or int(not identity))
