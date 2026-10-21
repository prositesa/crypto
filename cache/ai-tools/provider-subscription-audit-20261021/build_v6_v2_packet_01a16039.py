"""Read-only source/evidence audits plus new cache reports; never deploy or import source."""
import ast
import copy
import hashlib
import json
from pathlib import Path
import subprocess

ROOT=Path(__file__).resolve().parent
CAND=ROOT/"candidates-v6-startup-v2"
EXPECTED="6c8320e145e48349134ad668d6bce5e6c0f8708010fd55b80fa5c587a3dbce6f"

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def write(name,data):
    path=ROOT/name
    raw=(json.dumps(data,indent=2,sort_keys=True,allow_nan=False)+"\n").encode()
    if path.exists():
        assert path.read_bytes()==raw, "never overwrite an existing report"
    else:
        with path.open("xb") as stream:
            stream.write(raw)
    return {"path":name,"sha256":sha(path),"bytes":path.stat().st_size}

def tree(path):
    return ast.parse(path.read_bytes())

def dump(node):
    return ast.dump(node,include_attributes=False)

def key(node,index):
    if isinstance(node,(ast.FunctionDef,ast.ClassDef)):
        return (type(node).__name__,node.name)
    if isinstance(node,(ast.Assign,ast.AnnAssign)):
        targets=node.targets if isinstance(node,ast.Assign) else [node.target]
        return (type(node).__name__,tuple(dump(t) for t in targets))
    if index==0 and isinstance(node,ast.Expr) and isinstance(node.value,ast.Constant) and isinstance(node.value.value,str):
        return ("first-docstring",)
    return ("literal",dump(node))

def module_reuse(old,new,functions,assignments,doc=False):
    old_nodes={key(n,i):n for i,n in enumerate(old.body)}
    assert len(old_nodes)==len(old.body)
    present=[]
    added=[]
    changed=[]
    for i,node in enumerate(new.body):
        tag=key(node,i)
        if tag not in old_nodes:
            added.append(tag)
            continue
        original=old_nodes[tag]
        if dump(original)!=dump(node):
            changed.append(tag)
            assert (tag[0]=="FunctionDef" and tag[1] in functions) or (tag[0] in ("Assign","AnnAssign") and any(isinstance(t,ast.Name) and t.id in assignments for t in (node.targets if isinstance(node,ast.Assign) else [node.target]))) or (tag==("first-docstring",) and doc),tag
            node=copy.deepcopy(original)
        present.append(node)
    normalized=ast.Module(body=present,type_ignores=new.type_ignores)
    assert dump(normalized)==dump(old)
    return {"whole_original_module_AST_after_only_declared_replacements_and_removing_additions":"EXACT", "changed_original_nodes":changed,"added_nodes":added}

assert sha(CAND/"install_verified_dsh.py")==EXPECTED
old5=ROOT/"candidates-v5-diagnostic"
old6=ROOT/"candidates-v6-startup"
old5_source=tree(old5/"install_verified_dsh.py")
limited_source=tree(old6/"install_verified_dsh.py")
final_source=tree(CAND/"install_verified_dsh.py")
proof={"baseline_v5":module_reuse(old5_source,final_source,{"recovery_preconditions","terminal_valid","start_staged_job","run_staged_job","main"},{"WORKER_NAME","JOB_NAME","JOB_OWNER"},True),"limited_c9_to_final":module_reuse(limited_source,final_source,{"terminal_valid","start_staged_job","run_staged_job","_diagnostic_metadata_valid"},set())}
old_defs={n.name:n for n in limited_source.body if isinstance(n,ast.FunctionDef)}
new_defs={n.name:n for n in final_source.body if isinstance(n,ast.FunctionDef)}
prefix=old_defs["_diagnostic_metadata_valid"].body
cut=next(i for i,n in enumerate(prefix) if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=="samples" for t in n.targets))
assert [dump(n) for n in prefix[:cut]]==[dump(n) for n in new_defs["_diagnostic_metadata_valid"].body[:-1]]
assert [dump(n) for n in prefix[cut+1:]]==[dump(n) for n in new_defs["_diagnostic_samples_valid"].body[1:]]
proof["shared_sample_extraction"]="Original success probe prefix and entire sample-validation tail EXACT; new shared entry wraps only known parsing exceptions, never DeadlineExpired"
tests_old=tree(old6/"test_startup_diagnostic.py")
tests_new=tree(CAND/"test_startup_diagnostic.py")
def methods(module):
    return {(cls.name,n.name):n for cls in module.body if isinstance(cls,ast.ClassDef) for n in cls.body if isinstance(n,ast.FunctionDef)}
before,after=methods(tests_old),methods(tests_new)
old_cases={k:n for k,n in before.items() if k[1].startswith("test_")}
assert len(old_cases)==36 and all(dump(n)==dump(after[k]) for k,n in old_cases.items())
for tag,node in before.items():
    if tag==("ProtocolTests","diagnostic_stub"):
        node=copy.deepcopy(node)
        for constant in ast.walk(node):
            if isinstance(constant,ast.Constant) and constant.value=="explicit-diagnostic-protocol-stub":
                constant.value="vendor-version"
    assert dump(node)==dump(after[tag]),tag
extra_old=tree(ROOT/"test_v6_startup_lifecycle_01a16039.py")
extra_new=tree(CAND/"test_runner_controls.py")
assert dump(next(n for n in extra_old.body if isinstance(n,ast.ClassDef)))==dump(next(n for n in extra_new.body if isinstance(n,ast.ClassDef)))
proof["tests"]={"old36_method_AST":"EXACT","old_helpers":"EXACT except diagnostic_stub phase literal changed to closed vendor-version enum; explicitly unit-only, no assertions removed","new_primary_methods":sorted(k[1] for k in after if k[1].startswith("test_") and k not in old_cases),"three_real_runner_class_AST":"EXACT; module source path/pin names new epoch only","final_linux_cases":46,"original_v5_suite_sha256":sha(old5/"test_install_verified_dsh.py"),"original_v5_suite_unchanged_tests":sum(isinstance(n,ast.FunctionDef) and n.name.startswith("test_") for n in ast.walk(tree(old5/"test_install_verified_dsh.py")))}
assert proof["tests"]["original_v5_suite_unchanged_tests"]==76
proof_ref=write("v6-v2-source-test-reuse-proof-01a16039.json",proof)

fixture=json.loads((CAND/"previous-records.json").read_bytes())
provenance={}
for epoch,name in (("v1","router-v1-terminal-identity-01a16039.json"),("v5","router-v5-terminal-identity-01a16039.json")):
    pure=json.loads((ROOT/name).read_bytes())
    assert pure["exit"]==0 and pure["job_launch"] is False
    for filename,row in fixture[epoch].items():
        actual=pure["result"]["records"][filename]
        assert {k:row[k] for k in ("size","sha256","value")}=={k:actual[k] for k in ("size","sha256","value")}
        if epoch=="v5":
            assert row["mode"]==actual["mode"]=="0o600" and row["uid"]==actual["uid"]==1000
        raw=(json.dumps(row["value"],sort_keys=True,allow_nan=False)+"\n").encode()
        assert len(raw)==row["size"] and hashlib.sha256(raw).hexdigest()==row["sha256"]
    provenance[epoch]={"pure_read":name,"sha256":sha(ROOT/name),"canonical_six_record_bytes_and_values":"EXACT","fixture_is_synthetic_local_recreation_of_root_public_metadata":True}

statics_dir=ROOT/"v6-v2-statics-01a16039"
statics_dir.mkdir()
static_checks=[]
python=ROOT.parents[2]/".venv/Scripts/python.exe"
files=[str(p) for p in sorted(CAND.glob("*.py"))]
for label,args in (("syntax-import-names",["check","--isolated","--no-cache","--select","E9,F"]),("format",["format","--isolated","--no-cache","--check"])):
    result=subprocess.run([str(python),"-m","ruff",*args,*files],capture_output=True,timeout=30)
    for channel,raw in (("stdout",result.stdout),("stderr",result.stderr)):
        (statics_dir/(label+"."+channel+".txt")).write_bytes(raw)
    assert result.returncode==0,(label,result.stderr)
    static_checks.append({"label":label,"exit":result.returncode,"argv":[str(python),"-m","ruff",*args,*files]})
statics_ref=write("v6-v2-statics-01a16039/receipt.json",{"checks":static_checks,"source_sha256":EXPECTED,"scope":"Standalone provider-helper isolated syntax/import names + format and full AST; no strict mypy claim"})

evidence={}
for name in ("v6-v2-development-linux-unit-01a16039","v6-v2-development-windows-unit-01a16039","v6-v2-actual-cli-missing-01a16039","v6-v2-actual-cli-full-01a16039"):
    directory=ROOT/name
    receipt=json.loads((directory/"receipt.json").read_bytes())
    assert receipt["exit"]==0 and receipt["source_unchanged"] is True and receipt["pins"]["install_verified_dsh.py"]==EXPECTED
    for file,digest in receipt["raw_sha256"].items():
        assert sha(directory/file)==digest
    for file,digest in receipt["pins"].items():
        assert sha(directory/"source"/file)==digest and sha(CAND/file)==digest
    for file,digest in receipt["harness_pins"].items():
        assert sha(directory/"harness"/file)==digest
    data={"receipt_sha256":sha(directory/"receipt.json"),"seconds":receipt["seconds"],"raws":receipt["raw_sha256"],"source_and_harness_snapshots":"EXACT"}
    if "actual-cli" in name:
        final=json.loads((directory/"stdout.txt").read_bytes().splitlines()[-1])
        assert final["status"]=="PASS_DIAGNOSTIC_ONLY" and final["real_terminal_restored_exactly"] is True
        raw=(json.dumps(final["terminal"],sort_keys=True,allow_nan=False)+"\n").encode()
        assert len(raw)==final["terminal_bytes"]<=32768 and hashlib.sha256(raw).hexdigest()==final["terminal_raw_sha256"]
        assert final["historical_pins_before"]==final["historical_pins_after"]
        assert final["terminal"]["source_sha256"]==EXPECTED and final["terminal"]["installed"] is False and final["terminal"]["install"] is None
        data.update(terminal_status=final["terminal"]["status"],terminal_bytes=len(raw),terminal_raw_sha256=final["terminal_raw_sha256"],actual_cli_rejection_controls=final["actual_cli_owned_result_corruption_controls"])
    evidence[name]=data

pins={str(p.relative_to(ROOT)).replace("\\","/"):{"sha256":sha(p),"bytes":p.stat().st_size} for p in sorted(CAND.iterdir())}
for name in ("run_v6_v2_startup_local_01a16039.py","v6_v2_startup_actual_cli_01a16039.py","v6-startup-diagnostic-design-01a16039.json","v6-startup-diagnostic-design-pins-01a16039.json"):
    pins[name]={"sha256":sha(ROOT/name),"bytes":(ROOT/name).stat().st_size}
frozen_ref=write("v6-v2-frozen-pins-01a16039.json",{"pins":pins,"source_sha256":EXPECTED,"source_is_diagnostic_only":True,"actual_adoption_manifest_router_writes":False})
packet={"status":"CACHE_ONLY_FINAL_LOCAL_PACKET_PENDING_ROOT_AND_INDEPENDENT_FINAL_REVIEW","source_sha256":EXPECTED,"purpose":"startup-diagnostic/version only; JOB_SUCCEEDED never means installed, installed=false and install=null always","frozen":frozen_ref,"reuse":proof_ref,"statics":statics_ref,"fixture_provenance":provenance,"evidence":evidence,"test_accounting":{"new_epoch":46,"Linux":"46 PASS/0fail/error/skip in one ordinary suite","Windows":"3 PASS/43 POSIX skips","unchanged_v5":76,"v5_evidence":"retained historical epoch only, no claim of execution against v6","inapplicable_v5_lifecycle":"install/publication/rollback/help/idempotent installed readback are deliberately not v6 acceptance paths; owner/recovery/runner/error mechanics retained as AST/evidence and new explicit diagnostic tests","fixture_adjustment":"old36 test methods and assertions exact; one non-test diagnostic_stub phase literal uses the closed production enum with explicit unit-only comment"},"closed_failure_contract":"All persisted terminal statuses now validate top fields; failed/returned/started/passed probes share closed samples16KiB and <=5/4/5 limits. Actual CLI corrupts only its new sterile owned result after the genuine terminal, verifies UNKNOWN/no relaunch, restores exact bytes; no new same-UID security isolation claim.","preserved_limited_epochs":{"c9":"candidates-v6-startup and 36+3 unit/full/missing proofs preserved; failed-schema reader gap explicitly limited their claims and is not transferred to new SHA","unit02_RED":"35 PASS/1 fixture alias failure; return_value same dict replaced with fresh dict factory, every assertion preserved","missing01_RED":"harness canonical spacing failed before candidate launch","missing02_RED":"harness wrongly expected repeated FAILED start exit0; candidate exit1 was correct","builder_v2_initial":"builder stopped before new source write on formatted fallback anchor; exact c9 copied folder was checked before finishing preparation"},"limits":{"worker_seconds":900,"independent_metadata_check_seconds":90,"version_seconds":15,"legacy_help_unused_seconds":20,"child_cleanup_wait_seconds":2,"own_worker_lock_seconds":5,"sample_slice_seconds":0.020,"samples":5,"threads":4,"task_entries":5,"sample_bytes":16384,"per_stream_bytes":16384,"overflow_byte":1,"whole_terminal_bytes":32768},"interpretation":"Local success or waiting-state samples do not establish a cause/correction for the router failures or authorize retry/tuning. Denied/missing/partial metadata remains explicitly unavailable/partial. No .local/publication/account/model/help operations.","deployment":"Not adopted, not armed, no manifest/router changes; root and independent peer review are required before any proposal/adoption"}
ref=write("v6-v2-local-packet-01a16039.json",packet)
print(json.dumps(ref,sort_keys=True))
