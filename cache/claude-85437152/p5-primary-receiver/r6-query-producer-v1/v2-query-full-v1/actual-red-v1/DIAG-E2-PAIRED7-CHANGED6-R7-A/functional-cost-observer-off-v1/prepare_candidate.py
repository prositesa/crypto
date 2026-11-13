"""Prepare exactly one test keyword, inverse, and static evidence; no imports."""

import ast
import copy
import difflib
import hashlib
import json
import subprocess
from pathlib import Path


ROOT = Path("//?/C:/Users/NSDAA/CRYPTO")
WORK = ROOT / ".claude/worktrees/wf_716d3a0b-6d1-1"
HERE = Path(__file__).parent
LOGICAL = "tests/unit/service/test_native_paper_query_lifecycle.py"
ORIGINAL_SHA = "4a63fea9b85f86c8c90eff2c4f35519dd9571533c7b9d33f6df7ba8c95bd46bb"
CLAIM_SHA = "cc9426fb3e6a0f0d611077bc290b7974654017bd794cee369d4f5bae2d9cb21b"


def sha(value):
    return hashlib.sha256(value).hexdigest()


def save(name, value):
    path = HERE / name
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"path": str(path), "sha256": sha(path.read_bytes())}


claim = HERE / "ROOT_CLAIM.json"
assert sha(claim.read_bytes()) == CLAIM_SHA
source = WORK / LOGICAL
original = source.read_bytes()
assert sha(original) == ORIGINAL_SHA
old = b"system_cases._actual_setting_chain(active, initial_inputs) as actual,"
new = b"system_cases._actual_setting_chain(active, initial_inputs, observe_cost=False) as actual,"
assert original.count(old) == 1 and original.count(new) == 0
candidate = original.replace(old, new, 1)
assert candidate.replace(new, old, 1) == original
original_tree = ast.parse(original.decode("utf-8"))
candidate_tree = ast.parse(candidate.decode("utf-8"))
function = next(node for node in candidate_tree.body if isinstance(node, ast.AsyncFunctionDef) and node.name == "_genuine_query")
target = [node for node in ast.walk(function) if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "_actual_setting_chain"]
assert len(target) == 1
call = target[0]
assert len(call.keywords) == 1 and call.keywords[0].arg == "observe_cost"
assert isinstance(call.keywords[0].value, ast.Constant) and call.keywords[0].value.value is False
inverse_tree = copy.deepcopy(candidate_tree)
inverse_function = next(node for node in inverse_tree.body if isinstance(node, ast.AsyncFunctionDef) and node.name == "_genuine_query")
inverse_call = next(node for node in ast.walk(inverse_function) if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "_actual_setting_chain")
inverse_call.keywords.pop()
assert ast.dump(inverse_tree, include_attributes=False) == ast.dump(original_tree, include_attributes=False)
compile(candidate_tree, LOGICAL, "exec")

(HERE / "original_query_lifecycle.py").write_bytes(original)
candidate_path = HERE / "candidate_query_lifecycle.py"
candidate_path.write_bytes(candidate)
delivery = HERE / "delivery" / LOGICAL
delivery.parent.mkdir(parents=True, exist_ok=True)
delivery.write_bytes(candidate)
patch = "".join(difflib.unified_diff(original.decode("utf-8").splitlines(keepends=True), candidate.decode("utf-8").splitlines(keepends=True), fromfile="a/" + LOGICAL, tofile="b/" + LOGICAL))
patch_path = HERE / "ONE_KEYWORD.patch"
patch_path.write_text(patch, encoding="utf-8", newline="")
proof = save("PROOF.json", {
    "claim_sha256": CLAIM_SHA,
    "original_sha256": sha(original),
    "candidate_sha256": sha(candidate),
    "whole_raw_inverse": True,
    "whole_module_ast_inverse_remove_one_keyword_only": True,
    "outside_function_all_bytes_and_ast_unchanged": True,
    "function_signature_and_other_calls_arguments_statements_oracles_unchanged": True,
    "literal_change": "+observe_cost=False at _genuine_query actual setting-chain call only",
    "unchanged_source_dependencies": {
        "tests/unit/service/test_native_paper_primary_observed.py": sha((WORK / "tests/unit/service/test_native_paper_primary_observed.py").read_bytes()),
        "tests/unit/service/test_native_paper_order_records.py": sha((WORK / "tests/unit/service/test_native_paper_order_records.py").read_bytes()),
        "tests/unit/service/test_native_paper_receiver_reads.py": sha((WORK / "tests/unit/service/test_native_paper_receiver_reads.py").read_bytes()),
    },
    "preserved": ["same five HTTP code events/masks and retirement", "one genuine refresh and all conservation assertions", "original 3-second age and fixed deadline", "all genuine query/SQL/rollback/accounting oracles", "original funding fault observer"],
    "scope": "isolate optional observer workload; no measured cost attribution or promised cure",
    "runtime": "UNRUN",
})

config = WORK / "pyproject.toml"
python = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe"
rows = []
for action, arguments in (("ruff_check", ["check", "--output-format", "json"]), ("ruff_format_check", ["format", "--check"])):
    argv = [python, "-I", "-B", "-m", "ruff", *arguments, "--config", str(config), "--stdin-filename", LOGICAL, "-"]
    completed = subprocess.run(argv, input=candidate, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=WORK, check=False)
    rows.append({"action": action, "argv": argv, "exit": completed.returncode, "stdout": completed.stdout.decode("utf-8"), "stderr": completed.stderr.decode("utf-8"), "candidate_sha256": sha(candidate)})
    save("STATIC1.json", rows)
    if completed.returncode:
        raise SystemExit(completed.returncode)
assert source.read_bytes() == original
assert candidate_path.read_bytes() == candidate and delivery.read_bytes() == candidate
static = {"path": str(HERE / "STATIC1.json"), "sha256": sha((HERE / "STATIC1.json").read_bytes())}
freeze = save("SOURCE_FREEZE.json", {
    "status": "CACHE_SOURCE_STATIC_READY_MYPY_WAITING_ROOT_CONTEXT",
    "owner": "RootCodex01a1d35d / recovery_source / win-naji",
    "claim": {"path": str(claim), "sha256": CLAIM_SHA},
    "original": {"logical": LOGICAL, "sha256": sha(original)},
    "candidate": {"path": str(candidate_path), "sha256": sha(candidate)},
    "delivery": {"path": str(delivery), "sha256": sha(candidate)},
    "patch": {"path": str(patch_path), "sha256": sha(patch_path.read_bytes())},
    "proof": proof,
    "static": static,
    "mypy": "HOLD until Root announces R8 primary observer ce46 physically integrated",
    "runtime": "UNRUN; Root one commit selector first after current-source qualification",
    "phase_acceptance": "OPEN",
})
ledger = save("ACTION_LEDGER.json", {
    "owner": "recovery_source cache-only",
    "actions": [
        {"action": "Read exact claim and original lifecycle; hashes verified", "exit": 0},
        {"action": "Generate one keyword candidate/delivery/patch, whole RAW+AST inverse, compile AST without execution", "exit": 0},
        *rows,
        {"action": "Assert physical target unchanged and delivery exact", "exit": 0},
    ],
    "preparation_failures": [],
    "mypy": "NOT STARTED per Root context hold",
    "no_runtime_product_imports_git_physical_source_changes": True,
})
print(json.dumps({"candidate_sha256": sha(candidate), "freeze": freeze, "proof": proof, "static": static, "ledger": ledger, "mypy": "HOLD_NOT_STARTED"}, ensure_ascii=True))
