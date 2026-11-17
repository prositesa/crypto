"""Pure original-source/AST/compile proof of the bounded observer addition."""
from pathlib import Path
import ast, base64, copy, difflib, hashlib, json
R=Path(r"\\?\C:\Users\NSDAA\CRYPTO")
W=R/".claude/worktrees/wf_716d3a0b-6d1-1"
E=Path(__file__).parent
L="tests/unit/ctl/test_stage_a_wiring.py"
def sha(b):return hashlib.sha256(b).hexdigest()
def dump(x):return ast.dump(x,include_attributes=False)
def save(name,obj):
 p=E/name;assert not p.exists(),str(p);p.write_text(json.dumps(obj,indent=2)+"\n",encoding="utf-8");return {"path":str(p),"sha256":sha(p.read_bytes())}
old=(E/"original"/L).read_bytes();new=(E/"candidate"/L).read_bytes();assert sha(old)=="fd2c2f9e9d2e72e7224a8021f2f274b46160b50d3d56ce5bc17ea7e77497f8d9"
assert (W/L).read_bytes()==old
st=json.loads((E/"STATIC2_RESULT.json").read_text(encoding="utf-8"));assert all(x["exit"]==0 and x["sha256"]==sha(new) for x in st["rows"])
a,b=ast.parse(old),ast.parse(new);restored=copy.deepcopy(b)
helpers={"_original_history_raises","_observed_original_history"}
class Undo(ast.NodeTransformer):
 def __init__(self):self.counts={"helper":0,"import":0,"await":0,"diag":0}
 def visit_FunctionDef(self,n):
  if n.name in helpers:self.counts["helper"]+=1;return None
  return self.generic_visit(n)
 def visit_AsyncFunctionDef(self,n):
  if n.name in helpers:self.counts["helper"]+=1;return None
  return self.generic_visit(n)
 def visit_ImportFrom(self,n):
  if n.module in {"contextlib","collections.abc"}:
   assert [x.name for x in n.names] in (["contextmanager"],["Awaitable","Iterator"]);self.counts["import"]+=1;return None
  if n.module=="types" and [x.name for x in n.names]==["CodeType"]:self.counts["import"]+=1;return None
  return n
 def visit_Assign(self,n):
  if isinstance(n.value,ast.Await) and isinstance(n.value.value,ast.Call) and isinstance(n.value.value.func,ast.Name) and n.value.value.func.id=="_observed_original_history":
   assert ast.unparse(n.targets[0])=="(report, history_raises)"; assert len(n.value.value.args)==1 and not n.value.value.keywords
   n.targets=[ast.Name(id="report",ctx=ast.Store())];n.value.value=n.value.value.args[0];self.counts["await"]+=1
  return self.generic_visit(n)
 def visit_Assert(self,n):
  if ast.unparse(n.test)=="report.complete" and isinstance(n.msg,ast.Tuple) and ast.unparse(n.msg.elts[-1])=="history_raises":
   assert isinstance(n.msg,ast.Tuple) and ast.unparse(n.msg.elts[-1])=="history_raises";n.msg.elts.pop();self.counts["diag"]+=1
  return self.generic_visit(n)
u=Undo();restored=u.visit(restored);assert u.counts=={"helper":2,"import":3,"await":1,"diag":1};assert dump(a)==dump(restored)
old_functions={n.name:n for n in a.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))};new_functions={n.name:n for n in b.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
changed=[n for n in old_functions if dump(old_functions[n])!=dump(new_functions[n])];assert changed==["_world"]
assert [dump(n.test) for n in ast.walk(a) if isinstance(n,ast.Assert)]==[dump(n.test) for n in ast.walk(restored) if isinstance(n,ast.Assert)]
obs=new_functions["_original_history_raises"];helper=new_functions["_observed_original_history"]
assert sum(isinstance(n,ast.Await) for n in ast.walk(helper))==1
assert not any(isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr in ("create_task","set_local_events","restart_events","sleep","monotonic_ns","now_utc_ns") for n in ast.walk(obs))
assert not any(isinstance(n,ast.Attribute) and n.attr=="DISABLE" for n in ast.walk(obs))
calls=[ast.unparse(n.func) for n in ast.walk(obs) if isinstance(n,ast.Call)]
assert calls.count("monitor.set_events")==2 and calls.count("monitor.register_callback")==2 and calls.count("monitor.free_tool_id")==1
callback=next(n for n in obs.body if isinstance(n,ast.FunctionDef) and n.name=="raised")
assert all(isinstance(n.value,ast.Constant) and n.value.value is None for n in ast.walk(callback) if isinstance(n,ast.Return))
assert 'len(rows) < 32' in ast.unparse(callback) and 'type(error) is ValueError' in ast.unparse(callback) and 'all((type(value) is str for value in error.args))' in ast.unparse(callback)
compile(new,L,"exec",dont_inherit=True)
edits=[];aa,bb=old.splitlines(keepends=True),new.splitlines(keepends=True)
for tag,i,j,k,l in difflib.SequenceMatcher(None,aa,bb,autojunk=False).get_opcodes():
 if tag=="equal":continue
 oi,oj=sum(map(len,aa[:i])),sum(map(len,aa[:j]));nk,nl=sum(map(len,bb[:k])),sum(map(len,bb[:l]));edits.append({"old_span":[oi,oj],"new_span":[nk,nl],"old_b64":base64.b64encode(old[oi:oj]).decode(),"new_b64":base64.b64encode(new[nk:nl]).decode()})
back=new
for item in reversed(edits):
 k,l=item["new_span"];assert back[k:l]==base64.b64decode(item["new_b64"]);back=back[:k]+base64.b64decode(item["old_b64"])+back[l:]
assert back==old
for token in (b"Any",b"cast(",b"noqa",b"type: ignore",b"fmt:"):assert old.count(token)==new.count(token)
fncount=0;cases=0;decorators=[]
for name,n in old_functions.items():
 if not name.startswith("test_"):continue
 fncount+=1;count=1
 assert [dump(x) for x in n.decorator_list]==[dump(x) for x in new_functions[name].decorator_list]
 for dec in n.decorator_list:
  if isinstance(dec,ast.Call) and isinstance(dec.func,ast.Attribute) and dec.func.attr=="parametrize":
   names=ast.literal_eval(dec.args[0]);names=[x.strip() for x in names.split(",")] if isinstance(names,str) else names;assert "request" not in names
   count*=len(ast.literal_eval(dec.args[1]))
 cases+=count
selectors=save("SELECTORS_AST_PREFLIGHT.json",{"source_sha256":sha(new),"first_actual_healthy_probe":[L+"::test_native_stage_a_retains_original_candle_time_across_a_genuine_clock_publication"],"prior_failed_StageA_cases":54,"all_StageA_literal_functions":fncount,"all_StageA_literal_cases":cases,"original68selectors_held":True,"prior_plain_stream14":"PASS held; not rerun here","reserved_request":0,"tests":"UNRUN"})
proof=save("WHOLE_SOURCE_OBSERVER_SCOPE_PROOF.json",{"status":"SOURCE_ONLY_DIAGNOSTIC_NOT_PRODUCER_REPAIR","old_sha256":sha(old),"new_sha256":sha(new),"whole_AST_inverse":True,"inverse_counts":u.counts,"whole_RAW_inverse":True,"raw_edits":edits,"changed_old_functions":changed,"all_original_assert_predicates_and_other_old_AST_exact":True,"original_awaited_expression":"hub._candle_keeper._bootstrap.run(plan, venues)","same_coroutine_same_task":"one helper await, no task/timeout/retry/clock","observer":{"global_RAISE":True,"returnsNone":True,"filenames":"exact two source co_filename values captured before awaited body","error":"exact native ValueError, only all-exact-str args","cap":32,"data":"qualname, offset, args only; no frame/locals/Root/clock","restoration":"prior events + callback then free tool, original all-ID names asserted"},"official_API":"https://docs.python.org/3.14/library/sys.monitoring.html","preserved_prep_refusal":"STATIC1_RESULT + STATIC1_REJECTED_TEST.py","no_product_imports_or_execution":True})
p=E/"ORIGINAL_RAISE_OBSERVER_ONLY.patch";assert not p.exists();p.write_text("".join(difflib.unified_diff(old.decode("utf-8").splitlines(keepends=True),new.decode("utf-8").splitlines(keepends=True),fromfile="a/"+L,tofile="b/"+L)),encoding="utf-8",newline="\n")
d=E/"delivery"/L;assert not d.exists();d.parent.mkdir(parents=True,exist_ok=True);d.write_bytes(new);assert (W/L).read_bytes()==old
freeze=save("SOURCE_FREEZE.json",{"status":"CACHE_SOURCE_STATIC_ONLY_ROOT_TYPE_AND_ONE_PROBE_PENDING","lease":"14747268315500554a7256b4531aaaf4f580655fb94a3bb9560e12bf2347162f","file":{"logical":L,"path":str(d),"sha256":sha(new),"before_sha256":sha(old)},"patch":{"path":str(p),"sha256":sha(p.read_bytes())},"scope_proof":proof,"selectors":selectors,"static":{"path":str(E/"STATIC2_RESULT.json"),"sha256":sha((E/"STATIC2_RESULT.json").read_bytes())},"actual_failure":"779a539a6d5a1baa14277f15b06900e99aad8d4996d90dfd4704b3c90c2e4cd6 14PASS54FAIL preserved; first native ValueError args not yet observed","remaining":"Root actual strict1 and one original healthy probe; no producer cause fix or runtime acceptance claimed"})
print(json.dumps({"freeze":freeze,"source":sha(new),"patch":sha(p.read_bytes()),"proof":proof,"selectors":selectors},indent=2))
