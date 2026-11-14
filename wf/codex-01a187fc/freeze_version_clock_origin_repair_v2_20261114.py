"""Clock-origin repair3 freeze: stdlib-only source/AST/inverse proof, no product execution."""
from pathlib import Path
import ast,datetime,difflib,hashlib,json,subprocess
R=Path("C:/Users/NSDAA/CRYPTO");W=R/".claude/worktrees/p6-version-durable-status"
V=R/".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/version-runtime-next-v1"
E=V/"author-v1/clock-origin-repair-v1";O=E/"checkpoint-002-final";O.mkdir(exist_ok=False)
def sha(data):return hashlib.sha256(data).hexdigest()
def put(name,value):
 p=O/name;p.parent.mkdir(parents=True,exist_ok=True);raw=(json.dumps(value,indent=2,ensure_ascii=False)+"\n").encode("utf-8")
 with p.open("xb") as f:f.write(raw)
 return sha(raw)
def git(*args):return subprocess.run(["git",*args],cwd=W,capture_output=True,check=True).stdout
claim=json.loads((V/"clock-origin-repair-claim-v1/CLAIM.json").read_text(encoding="utf-8"));oldcp=json.loads((V/"author-v1/checkpoint-004-source28-frozen/CHECKPOINT.json").read_text(encoding="utf-8"));staticpath=E/"static-002-3/RESULT.json";static=json.loads(staticpath.read_text(encoding="utf-8"));sources3={n:sha((W/n).read_bytes()) for n in claim["before3"]}
assert static["status"]=="STATIC_PASS" and static["before"]==static["after"]==sources3
sources29={n:sha((W/n).read_bytes()) for n in oldcp["sources29"]};assert all(h==oldcp["sources29"][n] for n,h in sources29.items() if n not in sources3)
def funcs(raw):
 out={}
 def visit(nodes,prefix=""):
  for n in nodes:
   if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)):out[prefix+n.name]=ast.dump(n,include_attributes=False)
   elif isinstance(n,ast.ClassDef):visit(n.body,prefix+n.name+".")
 visit(ast.parse(raw.decode("utf-8")).body);return out
proof=[]
allowed={"src/trader/sys/service/brain.py":["_bind_installation_owner"],"src/trader/sys/service/brain_installation_history.py":["NativeHistory.check_binding"],"tests/unit/service/test_brain_installation_history.py":[]}
for n,h in claim["before3"].items():
 before=(E/"BEFORE"/n).read_bytes();after=(W/n).read_bytes();assert sha(before)==h
 dest=O/"SOURCE"/n;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(after);ast.parse(after.decode("utf-8"));compile(after.decode("utf-8"),n,"exec")
 a,b=before.splitlines(keepends=True),after.splitlines(keepends=True);ops=difflib.SequenceMatcher(a=a,b=b,autojunk=False).get_opcodes();inverse=b[:]
 for tag,i,j,k,l in reversed(ops):
  if tag!="equal":inverse[k:l]=a[i:j]
 assert b"".join(inverse)==before
 af,bf=funcs(before),funcs(after);changed=[name for name in af if bf.get(name)!=af[name]];assert changed==allowed[n],(n,changed)
 assert all(name in bf for name in af)
 hunks=[{"tag":tag,"old_lines":[i,j],"new_lines":[k,l],"old_utf8":b"".join(a[i:j]).decode("utf-8"),"new_utf8":b"".join(b[k:l]).decode("utf-8")} for tag,i,j,k,l in ops if tag!="equal"]
 inv=put("INVERSE/"+n+".json",{"before":sha(before),"after":sha(after),"hunks":hunks,"whole_byte_inverse":True})
 proof.append({"path":n,"before":sha(before),"after":sha(after),"bytes":len(after),"old_named_functions":len(af),"only_changed_old_function_AST":changed,"all_other_old_functions_AST_exact":True,"added_functions":sorted(set(bf)-set(af)),"inverse_sha256":inv})
# Strong old control-body hold, not just unchanged selector names.
oldsel=json.loads((V/"author-v1/checkpoint-004-source28-frozen/SELECTORS.json").read_text(encoding="utf-8"))
for n in oldsel["new_files"]:
 old=(V/"author-v1/checkpoint-004-source28-frozen/SOURCE"/n).read_bytes();a,b=funcs(old),funcs((W/n).read_bytes());assert all(b.get(name)==node for name,node in a.items()),n
# All old Core32 business tests and its companion bytes remain fixed on this repair.
core="tests/unit/service/test_brain_current_status.py";assert sources29[core]==oldcp["sources29"][core]
def cases(n):
 tree=ast.parse((W/n).read_text(encoding="utf-8"));rows=[]
 for node in tree.body:
  if not isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)) or not node.name.startswith("test_"):continue
  count=1
  for dec in node.decorator_list:
   if isinstance(dec,ast.Call) and isinstance(dec.func,ast.Attribute) and dec.func.attr=="parametrize":
    names=ast.literal_eval(dec.args[0]);names=names.split(",") if isinstance(names,str) else names;assert "request" not in [name.strip() for name in names]
    assert isinstance(dec.args[1],(ast.List,ast.Tuple));count*=len(dec.args[1].elts)
  rows.append({"selector":n+"::"+node.name,"cases":count})
 return rows
allselectors={n:cases(n) for n in oldsel["new_files"]};assert sum(map(len,allselectors.values()))==46;assert sum(row["cases"] for rows in allselectors.values() for row in rows)==154
oldselectors={row["selector"] for rows in oldsel["new_files"].values() for row in rows};newselectors=[row for rows in allselectors.values() for row in rows if row["selector"] not in oldselectors];assert len(newselectors)==2 and sum(row["cases"] for row in newselectors)==4
selectors_sha=put("SELECTORS.json",{"new_clock_only":newselectors,"all6_new_files":allselectors,"all_new_function_count":46,"all_new_literal_cases":154,"old44functions150cases_body_AST_exact":True,"reserved_request_absent":True,"runtime":"ALL_UNRUN"})
for name,h in json.loads((E/"BEFORE.json").read_text(encoding="utf-8"))["other26_held"].items():assert sources29[name]==h
baseclaim=json.loads((V/"productive-durable27-claim-v1/CLAIM.json").read_text(encoding="utf-8"));plans={}
for name,row in baseclaim["effective_plan"].items():
 h=row["expected_sha256"];assert sha((R/name).read_bytes())==h
 if not name.startswith(".cache/"):assert sha((W/name).read_bytes())==h
 plans[name]=h
brain_tree=ast.parse((W/"src/trader/sys/service/brain.py").read_text(encoding="utf-8"));binder=next(n for n in brain_tree.body if isinstance(n,ast.FunctionDef) and n.name=="_bind_installation_owner")
guard=next(n for n in binder.body if isinstance(n,ast.If) and any(isinstance(c,ast.Call) and isinstance(c.func,ast.Name) and c.func.id=="getattr_static" and len(c.args)>1 and isinstance(c.args[1],ast.Constant) and c.args[1].value=="clock" for c in ast.walk(n.test)));construct=next(n for n in binder.body if isinstance(n,ast.Assign) and any(isinstance(c,ast.Call) and isinstance(c.func,ast.Name) and c.func.id=="_InstallationOwner" for c in ast.walk(n)));assert guard.end_lineno<construct.lineno
proofsha=put("SOURCE_PROOF.json",{"exact3":proof,"source29":sources29,"other26_bytefixed":True,"runtime_py_bytefixed":True,"all_original150_control_bodies_AST_exact":True,"original_Core32fn60_bytes_fixed":True,"origin_contract":"Trusted declaring EOF stores original propertydescriptor/fget/CodeType; original namespace capsule pins origin tuple; actual binder and NativeHistory.check_binding use getattr_static before first getter; no current-getter evaluation or late adoption","guard_before_constructor_lines":[guard.lineno,guard.end_lineno,construct.lineno],"prebind_control_subject":"Mutation at ORIGINAL binder call after untouched initial factory prerequisites, before first native owner getter/bind; zero subsequent foreign getter/native bind/native snapshot/append, original constructor cleanup and restored genuine factory","postbind_control_subject":"Same actual original native owner.check after healthy baseline; descriptor/code donors return original Clock; capture HOLD/effects before restore and actual original healthy owner.check","effective_plan":plans,"old_static28_PG68":"Valid only on72f old source; not current whole gate/runtime approval","independent_review":"REPAIR_DELTA_OPEN_NOT_SELF_C0"})
assert all(sha((W/n).read_bytes())==h for n,h in sources29.items());assert len([v for v in git("ls-files","-z").split(b"\0") if v])==2546
receipt={"utc":datetime.datetime.now(datetime.UTC).isoformat(),"status":"FROZEN_CLOCK_ORIGIN_SOURCE3_STATIC3_PASS_NEW4_UNRUN","source_base72":"72f4985dd6407086e76069b5bfa096630cccd2ba","claim_head":git("rev-parse","HEAD").decode().strip(),"tracked_count":2546,"claim_sha256":sha((V/"clock-origin-repair-claim-v1/CLAIM.json").read_bytes()),"before_review_sha256":"98d947e08f7b50f11ae222dd48779d0350b246a8a954fc4fdef97632679f1208","sources3":sources3,"sources29":sources29,"other26_held":True,"snapshot":"SOURCE/<relativepath>","static3":{"path":str(staticpath),"sha256":sha(staticpath.read_bytes()),"checks":static["checks"]},"initial_static_refusal_sha256":sha((E/"static-001-3/RESULT.json").read_bytes()),"initial_Ruff2":"mkdir in async testhelpers; moved to synchronous test setup without oracle change; MyPy3PASS retained","source_proof_sha256":proofsha,"selectors_sha256":selectors_sha,"all_new_functions_cases":[46,154],"clock_new_functions_cases":[2,4],"old150_bodies_and_originalCore32fn60_held":True,"review":"OPEN_EXACT_CLOCK_DELTA","tests_native_productimports_Docker_router_gates":"NONE","old_defaultPG68":"GREEN6899 on72f old source only, current source needs Root qualification","reader8_installer_rollback_release":"STOP_UNQUALIFIED","source_C0":"NOT_SELF_CLAIMED","source29_HOLD":True}
print("CHECKPOINT",put("CHECKPOINT.json",receipt));print("SOURCE3",json.dumps(sources3));print("PROOF",proofsha,"SELECTORS",selectors_sha)
