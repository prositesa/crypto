"""AST-only source/contract qualification; never imports tests or production modules."""
import ast
import hashlib
import json
from pathlib import Path

WORK = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_9d669769-6a3-9")
CACHE = Path("C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/runtime-transport-policy-v1")
PRE = CACHE / "preimage-d1fbf124b"
SOURCE = {
    "deploy/router/brain_runtime_policy.py": "c28af2b0e0f974795c5618a970e28fdc495af64e0c8561b790926614e8cf6774",
    "tests/unit/deploy/test_brain_runtime_policy.py": "07ccdb4f3bdda8d081d66d647452e9be02cbb08a5e3b2b8a43abc415f3fee6dc",
    "deploy/router/supervisor_image.py": "11d6625f01bfea1435bea6b82055d4c8bf74ca38f7271d5b2d4609e9e715b54c",
}

def sha(data):
    return hashlib.sha256(data).hexdigest()

def dump(node):
    return ast.dump(node, include_attributes=False)

def definitions(tree):
    result = {}
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            result[node.name] = node
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            result[node.target.id] = node
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    result[target.id] = node
    return result

for relative, expected in SOURCE.items():
    raw = (WORK / relative).read_bytes()
    assert sha(raw) == expected, relative
    assert b"\r" not in raw, relative
    ast.parse(raw.decode("utf-8"))

initial = json.loads((PRE / "inputs.json").read_text(encoding="utf-8"))["inputs"]
for relative, expected in initial.items():
    path = CACHE / relative if relative.startswith("contract-") else WORK / relative
    if relative not in SOURCE:
        assert sha(path.read_bytes()) == expected, relative

old = ast.parse((PRE / "supervisor_image.py").read_text(encoding="utf-8"))
current = ast.parse((WORK / "deploy/router/supervisor_image.py").read_text(encoding="utf-8"))
old_defs, new_defs = definitions(old), definitions(current)
changed = {"brain_services", "run_brain_services"}
for name, node in old_defs.items():
    if name not in changed:
        assert dump(node) == dump(new_defs[name]), name
assert [dump(n) for n in old.body if isinstance(n, (ast.Import, ast.ImportFrom))] == [
    dump(n) for n in current.body if isinstance(n, (ast.Import, ast.ImportFrom))
]

runner_node = ast.parse(ast.unparse(new_defs["brain_services"])).body[0]
removed = 0
for node in ast.walk(runner_node):
    if isinstance(node, ast.Tuple):
        for item in list(node.elts):
            if isinstance(item, ast.Starred) and ast.unparse(item.value) == "_RUNTIME_POLICY.defaults().runner_arguments()":
                node.elts.remove(item)
                removed += 1
assert removed == 1
assert dump(runner_node) == dump(old_defs["brain_services"])

class RemovePublish(ast.NodeTransformer):
    count = 0
    def visit_Expr(self, node):
        if isinstance(node.value, ast.Call) and ast.unparse(node.value) == "_RUNTIME_POLICY.publish()":
            self.count += 1
            return None
        return self.generic_visit(node)

transformer = RemovePublish()
root_node = transformer.visit(ast.parse(ast.unparse(new_defs["run_brain_services"])).body[0])
assert transformer.count == 1
assert dump(root_node) == dump(old_defs["run_brain_services"])
function = ast.unparse(new_defs["run_brain_services"])
assert function.index("_RUNTIME_POLICY.publish()") < function.index("listener = brain_listener()") < function.index("instance = k.Supervisor(")
assert (WORK / "tests/unit/deploy/test_brain_image.py").read_bytes() == (PRE / "test_brain_image.py").read_bytes()

contract = json.loads((CACHE / "contract-defaults.json").read_text(encoding="utf-8"))
policy = ast.parse((WORK / "deploy/router/brain_runtime_policy.py").read_text(encoding="utf-8"))
pdefs = definitions(policy)
kwargs = {item.arg: ast.literal_eval(item.value) for item in pdefs["_DEFAULTS"].value.keywords}
assert {"format": ast.literal_eval(pdefs["FORMAT"].value), **kwargs} == contract
assert ast.literal_eval(pdefs["PUBLIC_PATH"].value.args[0]) == "/run/brain/runtime-policy.json"
fields = [node.target.id for node in pdefs["RuntimePolicy"].body if isinstance(node, ast.AnnAssign)]
assert len(fields) == 10 and set(fields) == set(contract) - {"format"}
assert all(type(value) is int and 1 <= value <= 2**63-1 for value in kwargs.values())
identity = pdefs["_file_identity"].body[0].value
assert [node.attr for node in identity.elts] == ["st_dev", "st_ino", "st_uid", "st_gid", "st_mode", "st_nlink", "st_size", "st_mtime_ns", "st_ctime_ns"]

new_tests = ast.parse((WORK / "tests/unit/deploy/test_brain_runtime_policy.py").read_text(encoding="utf-8"))
tdefs = definitions(new_tests)
assert ast.literal_eval(tdefs["_EXPECTED"].value) == contract
selectors = []
case_count = 0
reserved = []
for node in new_tests.body:
    if not isinstance(node, ast.FunctionDef) or not node.name.startswith("test_"):
        continue
    selectors.append("tests/unit/deploy/test_brain_runtime_policy.py::" + node.name)
    multiplicity = 1
    for decorator in node.decorator_list:
        if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == "parametrize":
            names = ast.literal_eval(decorator.args[0])
            names = names.split(",") if isinstance(names, str) else names
            reserved.extend(name for name in names if name.strip() == "request")
            assert isinstance(decorator.args[1], (ast.List, ast.Tuple))
            multiplicity *= len(decorator.args[1].elts)
    case_count += multiplicity
assert not reserved
cases = ast.literal_eval(tdefs["_ROOT_CASES"].value)
assert cases == ("publish", "existing", "custody", "mutation", "atomic", "nonroot")
assert len(selectors) == 11 and case_count == 35

static = json.loads((CACHE / "final-static.json").read_text(encoding="utf-8"))
assert static["source"] == SOURCE
assert len(static["results"]) == 3 and all(item["exit"] == 0 for item in static["results"])

plans = {
    "Brain": ".cache/brain-design/PLAN.md",
    "Linux": ".cache/linux-design/PLAN.md",
    "SI": ".cache/si-design/PLAN.md",
}
scope = json.loads((CACHE / "contract-scope.json").read_text(encoding="utf-8"))
for name, relative in plans.items():
    assert sha((Path("C:/Users/NSDAA/CRYPTO") / relative).read_bytes()) == scope["effective_plans"][name], name

receipt = {
    "status": "STATIC_FROZEN_READY_NOT_NATIVE_ACCEPTANCE",
    "claim": "d1fbf124b",
    "source": SOURCE,
    "unchanged_inputs": {name: value for name, value in initial.items() if name not in SOURCE},
    "effective_plans": scope["effective_plans"],
    "old_image_tests_whole_bytes_unchanged": True,
    "old_image_functions_only_changed": sorted(changed),
    "exact_old_AST_after_removing_only_flags_and_publication_call": True,
    "fixed_runtime_defaults_match_ROOT_contract": True,
    "root_publish_before_listener_and_children": True,
    "file_identity_excludes_only_atime": True,
    "format_ruff_mypy": static["results"],
    "ordinary_selectors": selectors,
    "ordinary_literal_cases": case_count,
    "reserved_request_parameter_names": [],
    "affected_old_selector": "tests/unit/deploy/test_brain_image.py::test_brain_service_table_uses_only_trusted_entries_and_real_uid_domains",
    "old_full_suite_replay_requested": False,
    "root_native_command": "python -m tests.unit.deploy.test_brain_runtime_policy --root-native-runtime-policy <case>",
    "root_native_cases": list(cases),
    "root_expected_status": "ROOT_RUNTIME_POLICY_PASS",
    "root_expected_control_counts": {"publish": 2, "existing": 1, "custody": 2, "mutation": 3, "atomic": 3, "nonroot": 1},
    "root_fixture_prefix": "/run/brain-runtime-policy-fixture-",
    "root_fixture_cleanup_required": True,
    "production_release_accepted": False,
    "native_or_provider_executed_by_worker": False,
    "remaining": [
        "ROOT native new/affected qualification and same integrated review",
        "ROOT packaging/Docker/router allowlist/MANIFEST/grants integration",
        "Separate SafeBox fixed protected reader and actual2budget RuntimeInputs composition",
        "Actual startup observer caller still needs genuine provider/model selection and helper readiness",
        "Missing genuine trusted ports/account producer/SI7/SI9/Core projection remain HELD",
        "Local600 plan vs currentCALL300 debt preserved, not qualified or relaxed",
    ],
}
output = CACHE / ("source-" + SOURCE["deploy/router/brain_runtime_policy.py"][:16] + "-" + SOURCE["deploy/router/supervisor_image.py"][:16])
output.mkdir(exist_ok=True)
(output / "ready-static.json").write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
(CACHE / "latest.json").write_text(json.dumps({"receipt": str(output / "ready-static.json"), "source": SOURCE}, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps({"receipt": str(output / "ready-static.json"), "ordinary_functions": len(selectors), "ordinary_cases": case_count, "root_cases": list(cases), "source": SOURCE}, indent=2))
