"""Prepare one first native Root group control; never execute Docker or project code."""
from pathlib import Path
import ast
import copy
import hashlib
import json
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path("C:/Users/NSDAA/CRYPTO")
BASE = ROOT / ".cache/p6-full-closure/account-custody-v1/clock-probe-root-first/ephemeral-observer-production-preflight-v1/source5/root-native-wrapper-v1"
HERE = BASE / "group-ir22-first-v1"
PARENT = BASE / "observer-ir21-positive-v1"
FROZEN = ROOT / ".cache/p6-census3"
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(HERE / "CLAIM.json") == "471999d5e06dad9f56033f45ffd97985897b83247f7ef9a0660fc9654dcb3530"
assert sha(PARENT / "READY.json") == "7d48be547369ee5d6411cf7f1d7ef15abe8a9d2adce5194a8dfa38b967aac452"
parent_ready = json.loads((PARENT / "READY.json").read_text(encoding="utf-8"))
for name, pin in parent_ready["artifact_pins"].items():
    assert sha(PARENT / name) == pin, name
pins = json.loads((PARENT / "template-pins.json").read_text(encoding="utf-8"))
for name, pin in pins.items():
    assert sha(PARENT / name) == pin, name
manifest_raw = (FROZEN / "manifest.json").read_bytes()
manifest = json.loads(manifest_raw.decode("utf-8"))
head = "f3988d512916b49c0e88bd9d9b192388b81bb266"
assert manifest["head"] == head and manifest["file_count"] == 2030
assert manifest["archive_sha256"] == "24cadd39f8b94931d8f92e266b885d2dd196179071660ab6f6be207f86a36804"
assert sha(FROZEN / "frozen.zip") == manifest["archive_sha256"]
selector_path = "tests/unit/deploy/test_brain_clock_observer_lifecycle.py"
selector_name = "_native_group_birth_control"
node = next(n for n in ast.parse((FROZEN / "source" / selector_path).read_text(encoding="utf-8")).body
            if isinstance(n, ast.FunctionDef) and n.name == selector_name)
control_ast = hashlib.sha256(ast.dump(node).encode("utf-8")).hexdigest()
assert control_ast == "9a630c22e0a0d83fed03590529f3d57392c9c84cd15e62c7432268037493d3c1"
old_head = "2e6fcc847452bef8415df886a39b2b3d00e82c96"

def replace_value(tree, name, value):
    found = [n for n in tree.body if isinstance(n, ast.Assign)
             and any(isinstance(t, ast.Name) and t.id == name for t in n.targets)]
    assert len(found) == 1, name
    found[0].value = ast.parse(repr(value), mode="eval").body

def main_of(tree):
    return next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "main")

def assignment(fn, name):
    return next(n for n in fn.body if isinstance(n, ast.Assign)
                and any(isinstance(t, ast.Name) and t.id == name for t in n.targets))

def dump(node):
    return ast.dump(node, include_attributes=False)

class Metadata(ast.NodeTransformer):
    def visit_Constant(self, node):
        if isinstance(node.value, str):
            value = node.value.replace("root-observer-ir21-positive", "root-group-ir22-first")
            value = value.replace("native-root-clock-observer-ir21", "native-root-clock-group-ir22")
            value = value.replace(old_head, head)
            value = value.replace("clock-root-2e6fcc847452", "clock-group-f398")
            value = value.replace("P6-CLOCK-ROOT-IR21-2e6fcc847452", "P6-CLOCK-ROOT-GROUP-IR22-f398")
            value = value.replace("all_2028_source_and_ZIP_exact", "all_2030_source_and_ZIP_exact")
            return ast.copy_location(ast.Constant(value), node)
        if type(node.value) is int and node.value == 2028:
            return ast.copy_location(ast.Constant(2030), node)
        return node

requirements = json.loads((PARENT / "requirements.json").read_text(encoding="utf-8"))
requirements.update(
    format="p6.clock.root-group-ir22-first.requirements.v1",
    expected_step="native-root-clock-group-ir22",
    gate_sha256=manifest["files"]["scripts/linux_gate.py"],
    native_functions={selector_path: selector_name},
    cases=["first-native-root-group-actual-adopted1120-reap-before-heldleader-peer1120alive"],
    expected_head=head,
    expected_file_count=2030,
    expected_archive_sha256=manifest["archive_sha256"],
    expected_critical_pins={p: manifest["files"][p] for p in requirements["critical_paths"]},
)
requirements["old_heads_rejected"] = [*requirements["old_heads_rejected"], old_head]
request = {
    "format": "p6.clock.root-group-ir22-first.binding.v1",
    "frozen": str(FROZEN),
    "head": head,
    "archive_sha256": manifest["archive_sha256"],
    "manifest_sha256": hashlib.sha256(manifest_raw).hexdigest(),
    "file_count": 2030,
    "native_ast": {selector_path + "::" + selector_name: control_ast},
}

runner_old = ast.parse((PARENT / "runner.template.py").read_text(encoding="utf-8"))
runner = Metadata().visit(copy.deepcopy(runner_old))
runner_main = main_of(runner)
assignment(runner_main, "names").value = ast.parse(repr({selector_name}), mode="eval").body
original_two = ast.parse((BASE / "runner.template.py").read_text(encoding="utf-8"))
old_proof = assignment(main_of(original_two), "proof_ok").value
assert isinstance(old_proof, ast.Call) and len(old_proof.args) == 1
old_boolean = old_proof.args[0]
assert isinstance(old_boolean, ast.BoolOp) and isinstance(old_boolean.op, ast.And)
terms = []
retained_group = []
for original in old_boolean.values:
    text = ast.unparse(original)
    if "observers" in text:
        continue
    term = copy.deepcopy(original)
    # Only original paired-control cardinalities become the one requested group.
    class Counts(ast.NodeTransformer):
        def visit_Constant(self, item):
            if type(item.value) is int and item.value == 2:
                return ast.copy_location(ast.Constant(1), item)
            return item
    term = Counts().visit(term)
    terms.append(term)
    if "groups" in text:
        retained_group.append(dump(original))
extra = ast.parse(
    "len(observers) == 0 and len(groups) == 1 and "
    "type(groups[0]['root_uid']) is int and groups[0]['root_uid'] == 0 and "
    "all(type(groups[0][key]) is bool for key in "
    "('original_peer_alive','group_members_reaped_before_leader',"
    "'observer_was_stopped_before_pdeath','synthetic_process_DATA','P0_or_phase_acceptance'))",
    mode="eval",
).body
assert isinstance(extra, ast.BoolOp)
terms.extend(extra.values)
group_proof = ast.Call(func=ast.Name(id="bool", ctx=ast.Load()),
                      args=[ast.BoolOp(op=ast.And(), values=terms)], keywords=[])
assignment(runner_main, "proof_ok").value = group_proof
# Receipt names must describe the one group actually requested.
for item in ast.walk(runner_main):
    if isinstance(item, ast.keyword):
        if item.arg == "root_proofs":
            item.value = ast.Name(id="groups", ctx=ast.Load())
        elif item.arg == "group_control_executed":
            item.value = ast.Constant(True)
    if isinstance(item, ast.Constant) and item.value == "BOUNDED_NATIVE_ROOT_OBSERVER1_IR21_PASS_ONLY":
        item.value = "BOUNDED_NATIVE_ROOT_GROUP1_IR22_PASS_ONLY"

inner_old = ast.parse((PARENT / "container_driver.template.py").read_text(encoding="utf-8"))
inner = Metadata().visit(copy.deepcopy(inner_old))
replace_value(inner, "CONTROLS", [(selector_path, selector_name)])
inputs_old = ast.parse((PARENT / "frozen_inputs.py").read_text(encoding="utf-8"))
inputs = Metadata().visit(copy.deepcopy(inputs_old))
finalize_old = ast.parse((PARENT / "finalize.py").read_text(encoding="utf-8"))
finalize = Metadata().visit(copy.deepcopy(finalize_old))
for item in ast.walk(main_of(finalize)):
    if isinstance(item, ast.Dict):
        for key, value in zip(item.keys, item.values):
            if isinstance(key, ast.Constant) and key.value == "scope":
                if isinstance(value, ast.Constant):
                    value.value = (
                        "Exactly ONE first native Root group/adoption/heldleader-last primitive onf398. "
                        "Observer control is not requested or replayed. Current-UID proof83/38/3 remains separate. "
                        "Synthetic helper/observer/peer programs DATA; not actualHelperDaemon/"
                        "centralSupervisor/crosscontainer/target/P0/phase/release/deploy acceptance."
                    )
# Keep every existing resource/helper body and common decision guard.
helper_proof = {}
for name, old_tree, new_tree, allowed in (
    ("inner", inner_old, inner, {"main"}),
    ("runner", runner_old, runner, {"main"}),
    ("inputs", inputs_old, inputs, {"validate"}),
    ("finalize", finalize_old, finalize, {"main"}),
):
    old_defs = {n.name: n for n in old_tree.body if isinstance(n, ast.FunctionDef)}
    new_defs = {n.name: n for n in new_tree.body if isinstance(n, ast.FunctionDef)}
    assert old_defs.keys() == new_defs.keys()
    held = [n for n in old_defs if n not in allowed]
    assert all(dump(old_defs[n]) == dump(new_defs[n]) for n in held), name
    helper_proof[name] = held
for name in ("resources", "driver", "passed"):
    assert dump(assignment(main_of(runner_old), name)) == dump(assignment(runner_main, name)), name

# Pure DATA judge controls; these are not native PID/Root/cleanup evidence.
expression = ast.Expression(body=copy.deepcopy(group_proof))
ast.fix_missing_locations(expression)
code = compile(expression, "<pure-group-judge-DATA>", "eval")
worker = {"function": selector_name, "pid": 52, "session": 52,
          "root": {"uid": [0,0,0], "gid": [0,0,0]},
          "cleanup_complete": True, "children_after": [], "fd_before": [0,1,2], "fd_after": [0,1,2]}
group = {"status": "NATIVE_CLOCK_GROUP_BIRTH_PROOF", "root_uid": 0, "leader": 61, "observer": 62,
         "original_peer_alive": True, "group_members_reaped_before_leader": True,
         "observer_was_stopped_before_pdeath": True, "native_terminal_status": 9,
         "synthetic_process_DATA": True, "P0_or_phase_acceptance": False}
returned = {"function": selector_name, "native_wait_status": 0, "eof": True, "reaped": True,
            "pidfd_owned_and_closed": True}
positive = {"pre": [{}], "final": [{"returned": [returned]}], "workers": [worker],
            "names": {selector_name}, "observers": [], "groups": [group]}
def judged(data):
    return eval(code, data, data)
assert judged(copy.deepcopy(positive)) is True
mutants = []
for key, bad in (("root_uid", 1), ("root_uid", False), ("leader", True), ("leader", 0),
                 ("observer", True), ("observer", -1), ("native_terminal_status", 0),
                 ("original_peer_alive", False), ("original_peer_alive", "true"),
                 ("group_members_reaped_before_leader", False),
                 ("observer_was_stopped_before_pdeath", False),
                 ("synthetic_process_DATA", False), ("P0_or_phase_acceptance", True)):
    data = copy.deepcopy(positive); data["groups"][0][key] = bad; mutants.append(data)
data=copy.deepcopy(positive); data["groups"][0]["extra"]=1;mutants.append(data)
data=copy.deepcopy(positive); data["groups"]=[];mutants.append(data)
data=copy.deepcopy(positive); data["groups"]*=2;mutants.append(data)
data=copy.deepcopy(positive); data["observers"]=[{}];mutants.append(data)
for key,bad in (("eof",False),("reaped",False),("pidfd_owned_and_closed",False),("native_wait_status",9)):
    data=copy.deepcopy(positive);data["final"][0]["returned"][0][key]=bad;mutants.append(data)
data=copy.deepcopy(positive);data["workers"][0]["session"]=99;mutants.append(data)
data=copy.deepcopy(positive);data["workers"][0]["cleanup_complete"]=False;mutants.append(data)
data=copy.deepcopy(positive);data["workers"][0]["fd_after"]=[0,1];mutants.append(data)
for data in mutants:
    try:
        value = judged(data)
    except (AssertionError, IndexError, KeyError, TypeError):
        value = False
    assert value is False

for filename, tree in (
    ("runner.template.py",runner), ("container_driver.template.py",inner),
    ("frozen_inputs.py",inputs), ("finalize.py",finalize),
):
    ast.fix_missing_locations(tree)
    text = ast.unparse(tree) + "\n"
    compile(text, filename, "exec")
    path=HERE/filename;assert not path.exists();path.write_text(text,encoding="utf-8",newline="\n")
for name,value in (("requirements.json",requirements),("binding-request.json",request)):
    path=HERE/name;assert not path.exists();path.write_text(json.dumps(value,indent=2)+"\n",encoding="utf-8")
proof = {"state":"PURE_STATIC_DATA_ONLY_NATIVE_UNRUN","helpers_AST_exact":helper_proof,
         "resource_driver_passed_AST_exact":True,
         "original_group_guard_conjuncts_retained":retained_group,
         "one_group_zero_observer_cardinality":True,
         "DATA_positive":1,"DATA_negative_refused":len(mutants),
         "DATA_is_native_evidence":False,"Gate_imported":False,
         "Source_or_native_or_Docker_changed_or_executed":False}
(HERE/"AST-group-resource-DATA-proof.json").write_text(json.dumps(proof,indent=2)+"\n",encoding="utf-8")
newpins={name:sha(HERE/name) for name in
         ("runner.template.py","container_driver.template.py","frozen_inputs.py","requirements.json","finalize.py")}
(HERE/"template-pins.json").write_text(json.dumps(newpins,indent=2)+"\n",encoding="utf-8")
print(json.dumps({"templates_written":True,"negative_DATA":len(mutants),
                  "binding_sha256":sha(HERE/"binding-request.json"),"native_executed":False}))
