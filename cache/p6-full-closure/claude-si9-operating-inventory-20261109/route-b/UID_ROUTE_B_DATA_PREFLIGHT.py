import ast, importlib.util, json, sys
from pathlib import Path
from typing import NamedTuple
w=Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_b4e3c3ee-52a-1")
p=Path(__file__).parent/"si9b_judge.py"
spec=importlib.util.spec_from_file_location("uid_driver_controls",p)
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
h=m.original_judges(w)
from deploy.router import adv12_keyowner
h["adv12_keyowner"]=adv12_keyowner
h["NamedTuple"]=NamedTuple
tr=ast.parse((w/m.SOURCE).read_text(encoding="utf-8"))
wanted={"_Census","_identity","_ino","_init_texts","_synthetic","_synthetic_census","_mount","_list_table","_u2","_act","_image_shas","_image_files","_kit_hashes","_kit_file","_shell_census","_data_acceptance","_route_evidence","_retire_evidence","_baked"}
constants={"_TEST_TABLES","_BENCH","_BENCH_POS","_SBGK","_DEV","_R8","_TAR_SHA256","_TAR_BYTES","_HEAD","_NS","_DATA_ID","_VAULT","_U7_SHELL","_ROOTFS"}
nodes=[]
for n in tr.body:
    if isinstance(n,(ast.FunctionDef,ast.ClassDef)) and n.name in wanted:nodes.append(n)
    elif isinstance(n,(ast.Assign,ast.AnnAssign)):
        ts=n.targets if isinstance(n,ast.Assign) else [n.target]
        if any(isinstance(x,ast.Name) and x.id in constants for x in ts):nodes.append(n)
exec(compile(ast.Module(body=nodes,type_ignores=[]),"<original-synthetic-DATA-only>","exec"),h)
e=h["_route_evidence"]()
v=h["_si9b_judge"](e,h["_TEST_TABLES"])
print(json.dumps({"verdict":v["verdict"],"findings":v["findings"],"missing":v["missing"],"ack_bytes":len(e["acceptance_json"])},indent=2))
assert not any(x=="tests" or x.startswith("tests.") for x in sys.modules)

assert v["verdict"]=="GREEN", "synthetic protocol preflight remains RED"

import pytest
h["pytest"]=pytest
new_controls={
 "test_u6_original_init_stderr_is_exact_and_restores":["extra_stderr","stdout","duplicate","missing","reordered","wrong_status"],
 "test_probe_requires_original_child_wait_result_without_container_exit_claim":["nonzero","missing","multiple","early","extra_error"],
 "test_closed_root_acceptance_refuses_each_changed_bound_data_and_restores":["phase","source","unknown","bool_identity","stage1_hash","carrier_target","late_identity"],
 "test_u2_complete_original_log_windows_refuse_each_loss_and_restore":["missing","count","duplicate","unknown","truncated"],
 "test_extra_q3_capture_requires_original_previous_and_accepted_transfer":["healthy","unknown_slot","previous","owner","mode","unaccepted"],
}
for n in tr.body:
    if isinstance(n,ast.FunctionDef) and n.name in new_controls:
        n.decorator_list=[]
        exec(compile(ast.Module(body=[n],type_ignores=[]),"<new-subject-function-only>","exec"),h)
rows=[]
for name,damages in new_controls.items():
    for damage in damages:
        h[name](damage)
        rows.append({"subject":name,"damage":damage,"actual_original_assertions_returned":True})
print("NEW DATA controls returned",len(rows),"no tests/conftest import/native")

r=h["_retire_evidence"]()
rv=h["_si9b_retire_judge"](r,h["_TEST_TABLES"])
print("RETIRE DATA",rv["verdict"],rv["findings"],rv["missing"],"ACK",len(r["retire_acceptance_json"]))
assert rv["verdict"]=="GREEN"

import errno,sys,io
h.update(errno=errno,sys=sys,ast=ast,io=io,Path=Path,__file__=str(w/m.SOURCE))
more={"_tree","_Stat","_Vfs","_Node","_FakeOs","_FakeProc","_FakeTime","_fake_native","_fake_route","test_native_retire_preserves_late_foreign_or_uncertain_objects_before_first_effect","test_retire_removes_the_genuine_owned_route_after_joining_prepares_record"}
nodes=[]
for n in tr.body:
    if isinstance(n,(ast.FunctionDef,ast.ClassDef)) and n.name in more:
        if isinstance(n,ast.FunctionDef) and n.name.startswith("test_"):n.decorator_list=[]
        nodes.append(n)
    elif isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id in {"_NATIVE","_NAMESPACE"}:nodes.append(n)
exec(compile(ast.Module(body=nodes,type_ignores=[]),"<original-new-actuator-DATA-only>","exec"),h)
for damage in ("late_leaf","no_capture","opaque_present"):
    h["test_native_retire_preserves_late_foreign_or_uncertain_objects_before_first_effect"](damage)
print("NEW actual-source fake-actuator zero-effects controls3 returned; not native")

h["test_retire_removes_the_genuine_owned_route_after_joining_prepares_record"]()
print("Changed actuator original healthy DATA scope returned")
