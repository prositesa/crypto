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
exec(compile(ast.Module(body=nodes,type_ignores=[]),'<original-synthetic-DATA-only>','exec'),h)
names={'test_route_transitions_accept_the_synthetic_route_and_the_judge_marks_missing_evidence','test_transition_refuses_each_one_field_change_outside_its_named_rule','test_table_judge_accepts_every_probed_list_and_refuses_each_one_property_change','test_table_judge_refuses_a_stacked_duplicate_destination_before_any_lookup'}
for n in tr.body:
    if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id in {'_SHIFT','_ACTS'}:
        exec(compile(ast.Module(body=[n],type_ignores=[]),'<shift-data>','exec'),h)
    if isinstance(n,ast.FunctionDef) and n.name in names:
        n.decorator_list=[]
        exec(compile(ast.Module(body=[n],type_ignores=[]),'<original-failed-function-only>','exec'),h)
h['test_route_transitions_accept_the_synthetic_route_and_the_judge_marks_missing_evidence']()
for shift in ('o0-source-rewritten','o0-ws-root-replaced','o1-fresh-renamed-inode'):
    h['test_transition_refuses_each_one_field_change_outside_its_named_rule'](shift)
h['test_table_judge_accepts_every_probed_list_and_refuses_each_one_property_change']()
for name in ('si9b-sbun','si9b-sbrw','si9b-sb'):
    for change in ('mode','source'):
        h['test_table_judge_refuses_a_stacked_duplicate_destination_before_any_lookup'](name,change)
print('11 actual previously failed pureDATA subjects returned; no test/conftest import/native')
assert not any(n=='tests' or n.startswith('tests.') for n in sys.modules)
