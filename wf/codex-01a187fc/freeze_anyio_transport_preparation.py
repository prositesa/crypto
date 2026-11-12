"""Freeze only prepared ignored helpers; no router operation or tracked source mutation."""
import ast
import hashlib
import json
import os
from pathlib import Path
import subprocess

R=Path("C:/Users/NSDAA/CRYPTO")
W=R/".claude/worktrees/p5-http-cleanup-676"
REL=".cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1/transport-plan-v1"
B=Path("\\\\?\\"+str(R/REL))
sha=lambda raw:hashlib.sha256(raw).hexdigest()
failed_raw=(B/"LOCAL_CONTROLS_FAILED.json").read_bytes();failed=json.loads(failed_raw)
fixed_raw=(B/"LOCAL_CONTROLS_REPAIRED.json").read_bytes();fixed=json.loads(fixed_raw)
assert failed["tests_run"]==18 and failed["errors"]==8 and failed["failures"]==0
assert fixed["tests_run"]==5 and fixed["errors"]==fixed["failures"]==0
native=(B/"native_maintenance_DRAFT.py").read_bytes()
tree=ast.parse(native)
original=ast.parse(native)
fn=next(n for n in original.body if isinstance(n,ast.FunctionDef) and n.name=="runner_lock")
calls=[n for n in ast.walk(fn) if isinstance(n,ast.Call) and ast.unparse(n.func)=="os.open" and isinstance(n.args[0],ast.Constant) and n.args[0].value==".runner.lock"]
assert len(calls)==1 and isinstance(calls[0].args[1],ast.BinOp) and ast.unparse(calls[0].args[1].right)=="os.O_NONBLOCK"
calls[0].args[1]=calls[0].args[1].left
old_native=(ast.unparse(original)+"\n").encode()
assert sha(old_native)==failed["native_sha256"]
with (B/"HISTORICAL_NATIVE_FIRST_LOCAL_RUN.py").open("xb") as stream:stream.write(old_native)
oldnodes={n.name:ast.dump(n,include_attributes=False) for n in original.body if isinstance(n,ast.FunctionDef)}
newnodes={n.name:ast.dump(n,include_attributes=False) for n in tree.body if isinstance(n,ast.FunctionDef)}
assert set(oldnodes)==set(newnodes) and [n for n in oldnodes if oldnodes[n]!=newnodes[n]]==["runner_lock"]
assert failed["after_sha256"]==fixed["after_sha256"]==sha((B/"after_file_DRAFT.py").read_bytes())
assert failed["host_sha256"]==fixed["host_sha256"]==sha((B/"transport_host_DRAFT.py").read_bytes())

# Recover the exact first-run check source by reversing ONLY the recorded local fixture fix.
testpath=R/"_wf/codex-01a187fc/check_anyio_transport_preparation.py"
current=testpath.read_text(encoding="utf-8")
t=ast.parse(current);cls=next(n for n in t.body if isinstance(n,ast.ClassDef) and n.name=="Checks")
remove=[n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name in {"setUp","test_existing_runner_lock_open_is_nonblocking_and_never_created_or_written"}]
for blanks in (0,1,2):
    lines=current.splitlines(keepends=True)
    for n in sorted(remove,key=lambda n:n.lineno,reverse=True):del lines[n.lineno-1:n.end_lineno+blanks]
    candidate="".join(lines)
    start=candidate.index("    selected=sys.argv[1:]\n")
    end=candidate.index("    output=stream.getvalue();print(output)\n",start)
    candidate=candidate[:start]+"    stream=io.StringIO();result=unittest.TextTestRunner(stream=stream,verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Checks))\n"+candidate[end:]
    candidate=candidate.replace('           "selected":selected,\n',"")
    candidate=candidate.replace('    stamp=("LOCAL_CONTROLS_REPAIRED" if selected else "LOCAL_CONTROLS") if result.wasSuccessful() else "LOCAL_CONTROLS_FAILED"\n','    stamp="LOCAL_CONTROLS" if result.wasSuccessful() else "LOCAL_CONTROLS_FAILED"\n')
    if sha(candidate.encode())==failed["checker_sha256"]:break
else:raise AssertionError("Cannot qualify original local-control method reuse: exact prior checker recovery missing")
with (B/"HISTORICAL_CHECKER_FIRST_LOCAL_RUN.py").open("xb") as stream:stream.write(candidate.encode())
oldcls=next(n for n in ast.parse(candidate).body if isinstance(n,ast.ClassDef) and n.name=="Checks")
oldtests={n.name:ast.dump(n,include_attributes=False) for n in oldcls.body if isinstance(n,ast.FunctionDef)}
newtests={n.name:ast.dump(n,include_attributes=False) for n in cls.body if isinstance(n,ast.FunctionDef)}
assert len(oldtests)==18 and all(newtests[n]==v for n,v in oldtests.items())
failed_names=["test_file_check_first_id_original_id_and_mismatch","test_file_check_rejects_symlink_multiple_links_and_changed_named_file","test_owned_retire_signals_only_original_group_then_reaps","test_retire_requires_verified_original_unreaped_session"]
assert set(fixed["selected"])==set(failed_names)|{"test_existing_runner_lock_open_is_nonblocking_and_never_created_or_written"}
aggregate={**fixed,"status":"PASS_PREPARATION_ONLY","tests_run":19,"selected":[],
           "retained_passed_methods":sorted(set(oldtests)-set(failed_names)),
           "current_run_methods":fixed["selected"],"original_failure_receipt_sha256":sha(failed_raw),
           "repair_receipt_sha256":sha(fixed_raw),"all_original_test_method_asts_held":18,
           "helper_change_only":"runner_lock: add O_NONBLOCK to existing nofollow lock open",
           "new_rule":"Local Windows boundary models must explicitly supply Linux constants only behind mocked syscalls. Never edit native safety guards to make host fixtures pass. Existing-lock opens must be nonblocking before fstat so a replaced FIFO cannot hang before identity refusal."}
with (B/"LOCAL_CONTROLS.json").open("x",encoding="utf-8") as stream:json.dump(aggregate,stream,indent=2)

names=["native_maintenance_DRAFT.py","after_file_DRAFT.py","transport_host_DRAFT.py","local_asset_check_DRAFT.py"]
for name in names:compile((B/name).read_bytes(),str(B/name),"exec")
command=[str(R/".venv/Scripts/python.exe"),"-I","-B","-m","ruff","check","--isolated","--select","E9,F63,F7,F82",*[str(B/n) for n in names]]
done=subprocess.run(command,cwd=R,capture_output=True,check=False)
with (B/"STATIC_RUFF.log").open("xb") as stream:stream.write(done.stdout+done.stderr)
assert done.returncode==0,(done.stdout+done.stderr).decode("utf-8","replace")

env=dict(os.environ,GIT_OPTIONAL_LOCKS="0")
def git(*args):return subprocess.check_output(["git","-c","core.fsmonitor=false",*args],cwd=W,env=env)
head=git("rev-parse","HEAD").decode().strip();assert head=="4e84e1947d9e6424f7ff23cc60557fcaa73c85c5"
protected="deploy/router/bootstrap.toml"
metadata=git("ls-tree","-r","-z",head).split(b"\x00")
public=0;protected_rows=[]
for row in metadata:
    if not row:continue
    fields,name=row.split(b"\t",1);mode,kind,oid=fields.split();name=name.decode("utf-8")
    assert kind==b"blob"
    if name==protected:protected_rows.append({"name":name,"oid":oid.decode()});continue
    value=(W/name).read_bytes()
    assert hashlib.sha1(b"blob "+str(len(value)).encode()+b"\x00"+value).hexdigest()==oid.decode(),name
    public+=1
assert public==2563 and len(protected_rows)==1
assert git("rev-parse","HEAD").decode().strip()==head
proof={"format":"anyio.finite-transport-preparation-freeze.v1","status":"PREPARATION_REVIEW_READY_NO_REMOTE_EFFECTS",
       "source_head":head,"source_tree":git("rev-parse","HEAD^{tree}").decode().strip(),"tracked_public_exact":public,
       "protected_name_metadata_only":protected_rows,"remote_operations":[],"source_or_lock_mutations":[],
       "helper_assets":{n:{"bytes":len((B/n).read_bytes()),"sha256":sha((B/n).read_bytes())} for n in names},
       "local_control_receipt_sha256":sha((B/"LOCAL_CONTROLS.json").read_bytes()),"local_method_scopes":19,
       "static":{"compile":4,"ruff_rules":"E9,F63,F7,F82 (limited correctness checks, not repository full gate)","exit":done.returncode,"log_sha256":sha(done.stdout+done.stderr)},
       "review_templates_sha256":sha((B/"REVIEW_TEMPLATES.json").read_bytes()),
       "notes":["Prior failed controls and exact prior source retained; only failed/new scope rerun.","All eighteen original control method ASTs held. Native helper only new O_NONBLOCK flag since first local run; remaining helper ASTs and host/after bytes exact.","No actual deployment, directory creation, resolution, dependency install or native test.","Root actual source qualification, current measured identity/image and exclusive native window/release remain required."]}
with (B/"FROZEN_TRANSPORT.json").open("x",encoding="utf-8") as stream:json.dump(proof,stream,indent=2)
print(json.dumps({"proof_sha256":sha((B/"FROZEN_TRANSPORT.json").read_bytes()),"helpers":proof["helper_assets"],"local_controls":19,"tracked_public_exact":public,"source_head":head},indent=2))
