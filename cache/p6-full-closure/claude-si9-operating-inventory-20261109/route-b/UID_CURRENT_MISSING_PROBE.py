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
e=h['_route_evidence']()
r={k:v for k,v in e.items() if k not in ('record','census','kit','acceptance_json')}
r['transcripts']={}
v=h['_si9b_judge'](r,h['_TEST_TABLES'])
print(json.dumps(v['findings'],indent=2)); print(v['missing'])