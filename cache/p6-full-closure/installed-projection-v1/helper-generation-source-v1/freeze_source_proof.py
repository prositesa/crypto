"""AST/byte proof only; never imports or runs tests, Git, Docker or providers."""

import ast
import hashlib
import json
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
WORK = ROOT / ".claude/worktrees/wf_9d669769-6a3-9"
HERE = ROOT / ".cache/p6-full-closure/installed-projection-v1/helper-generation-source-v1"
PREFLIGHT = ROOT / ".cache/p6-full-closure/installed-projection-v1/image-caller-preflight/helper-barrier-readiness-20261030.json"
PRODUCTION = ("deploy/router/supervisor.py", "deploy/router/supervisor_image.py", "deploy/router/brain_spawn_helper.py")
TEST = "tests/unit/deploy/test_brain_helper_barrier.py"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def node_sha(node):
    return sha(ast.dump(node, include_attributes=False).encode("utf-8"))


def functions(tree, prefix=""):
    found = {}
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            found[prefix + node.name] = node
        elif isinstance(node, ast.ClassDef):
            found.update(functions(node, prefix + node.name + "."))
    return found


def constants(tree):
    result = {}
    for node in tree.body:
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            result[node.target.id] = node_sha(node)
    return result


expected_changes = {
    PRODUCTION[0]: {
        "_child_exec", "_fork_exec", "Supervisor.__init__", "Supervisor.start",
        "Supervisor.request_restart", "Supervisor.stop", "Supervisor._exited",
        "Supervisor._close_log", "Supervisor.tick", "Supervisor._abort", "Supervisor.serve",
        "Supervisor.close",
    },
    PRODUCTION[1]: {"brain_services", "run_brain_services"},
    PRODUCTION[2]: {"_main", "serve_forever", "_accept_loop"},
}
proof = {}
source_pins = {}
for relative in PRODUCTION:
    before_bytes = (HERE / "preimages" / relative).read_bytes()
    data = (WORK / relative).read_bytes()
    assert b"\r" not in data
    before, after = ast.parse(before_bytes.decode("utf-8")), ast.parse(data.decode("utf-8"))
    old, new = functions(before), functions(after)
    assert set(old).issubset(new)
    changes = {name for name in old if node_sha(old[name]) != node_sha(new[name])}
    assert changes == expected_changes[relative], (relative, changes ^ expected_changes[relative])
    old_constants, new_constants = constants(before), constants(after)
    changed_constants = {name for name in old_constants if old_constants[name] != new_constants[name]}
    assert changed_constants == ({"KERNEL_SHA"} if relative == PRODUCTION[1] else set())
    old_classes = {n.name: n for n in before.body if isinstance(n, ast.ClassDef)}
    new_classes = {n.name: n for n in after.body if isinstance(n, ast.ClassDef)}
    allowed_classes = {"Child", "Supervisor"} if relative == PRODUCTION[0] else (
        {"TransportSettings", "RuntimePolicyModule"} if relative == PRODUCTION[1] else set()
    )
    changed_classes = {name for name, node in old_classes.items()
                       if node_sha(node) != node_sha(new_classes[name])}
    assert changed_classes == allowed_classes
    proof[relative] = {
        "before_sha256": sha(before_bytes), "after_sha256": sha(data),
        "changed_existing_functions": sorted(changes),
        "unchanged_existing_function_count": len(old) - len(changes),
        "all_other_existing_function_AST_exact": True,
        "changed_existing_constants": sorted(changed_constants),
        "all_existing_UID_caps_limits_clock_constants_exact": True,
        "changed_existing_classes": sorted(changed_classes),
        "all_other_existing_class_AST_exact": True,
        "new_functions": sorted(set(new) - set(old)),
    }
    source_pins[relative] = sha(data)
    target = HERE / "frozen-inputs" / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)

image = ast.parse((WORK / PRODUCTION[1]).read_text(encoding="utf-8"))
kernel_pin = next(ast.literal_eval(n.value) for n in image.body if isinstance(n, ast.AnnAssign)
                  and isinstance(n.target, ast.Name) and n.target.id == "KERNEL_SHA")
assert kernel_pin == source_pins[PRODUCTION[0]]
baseline = ast.parse((HERE / "test_brain_helper_barrier.root-state-baseline.py").read_text(encoding="utf-8"))
data = (WORK / TEST).read_bytes()
tree = ast.parse(data.decode("utf-8"))
before, after = functions(baseline), functions(tree)
assert all(node_sha(node) == node_sha(after[name]) for name, node in before.items())
source_pins[TEST] = sha(data)
rows = []
for node in tree.body:
    if not isinstance(node, ast.FunctionDef) or not node.name.startswith("test_"):
        continue
    cases = 1
    parameters = []
    for decorator in node.decorator_list:
        if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == "parametrize":
            names = ast.literal_eval(decorator.args[0])
            names = [name.strip() for name in names.split(",")] if type(names) is str else list(names)
            assert "request" not in names
            values = ast.literal_eval(decorator.args[1])
            cases *= len(values)
            parameters.append({"names": names, "literal_rows": len(values)})
    rows.append({"selector": TEST + "::" + node.name, "cases": cases, "parameters": parameters,
                 "function_AST_sha256": node_sha(node)})
target = HERE / "frozen-inputs" / TEST
target.parent.mkdir(parents=True, exist_ok=True)
target.write_bytes(data)
preflight = json.loads(PREFLIGHT.read_text(encoding="utf-8"))
affected = list(preflight["acceptance"]["existing_affected_selectors_AST_verified"])
affected += [
    "tests/unit/deploy/test_brain_image.py::test_kernel_source_identity_pin_tracks_final_image_bytes",
    "tests/unit/deploy/test_brain_runtime_policy.py::test_root_composer_publication_fences_listener_and_any_service_construction",
    "tests/unit/deploy/test_brain_runtime_policy.py::test_ssh_only_held_composition_never_publishes_policy_or_opens_attestd_listener",
]
old_inputs = {}
for selector in affected:
    relative, name = selector.split("::")
    old_data = (WORK / relative).read_bytes()
    candidate = functions(ast.parse(old_data.decode("utf-8")))
    assert name in candidate, selector
    old_inputs[relative] = sha(old_data)
out = {
    "state": "SOURCE_AST_SELECTOR_PREFLIGHT_PASS_NATIVE_UNRUN",
    "source_pins": source_pins, "production_scope": proof,
    "kernel_image_pin_exact": True,
    "Root_baseline_3386_six_functions_AST_exact": True,
    "new_test_functions": len(rows), "literal_test_cases": sum(row["cases"] for row in rows),
    "selectors": rows, "reserved_request_absent": True,
    "affected_old_selectors": affected, "affected_old_input_pins": old_inputs,
    "new_native_closed_drivers": {
        "_native_root_state_control": {"controls": 4, "marker": "BRAIN_ROOT_STATE_PROOF", "source": "3386 authored functions AST exact; actual Root4 causal RED retained by ROOT"},
        "_native_helper_ready_control": {"controls": 2, "marker": "BRAIN_HELPER_STARTUP_PROOF", "cases": ["actual startup/sweep/listen -> marker+EOF/live pidfd -> pipe closed before worker boundary", "actual startup sweep followed by controlled refusal -> no socket/no ack"]},
    },
    "known_old_input_changes_requiring_ROOT_claim_after_actual_failure": [
        "test_brain_image helper full argv now appends --ready-fd4",
        "test_brain_image attestd start uses uninitialized __new__ object without an actual helper generation; production no longer bypasses constructor/readiness",
        "test_brain_runtime_policy composer spy lacks load/error-class and expects no construction at all on expected setup refusal; actual new contract preserves only SSH",
    ],
    "old_test_edits": 0, "Git": 0, "native_Docker_SSH_provider_runs": 0,
}
(HERE / "source-proof-selectors.json").write_text(json.dumps(out, indent=2, sort_keys=True) + "\n", encoding="utf-8")
print(json.dumps({"source_pins": source_pins, "test_functions": len(rows), "cases": out["literal_test_cases"],
                  "source_proof_sha256": sha((HERE / "source-proof-selectors.json").read_bytes())}, indent=2))
