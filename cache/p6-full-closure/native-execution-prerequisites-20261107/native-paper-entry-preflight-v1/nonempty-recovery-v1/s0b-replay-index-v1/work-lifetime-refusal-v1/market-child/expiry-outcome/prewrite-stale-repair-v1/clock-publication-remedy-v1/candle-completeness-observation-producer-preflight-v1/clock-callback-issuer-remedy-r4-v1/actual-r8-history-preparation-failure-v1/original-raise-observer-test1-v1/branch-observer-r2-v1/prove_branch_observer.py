"""Pure source/AST/compile proof. Never imports or executes product/test code."""
from pathlib import Path
import ast, base64, copy, difflib, hashlib, json
R=Path(r"\\?\C:\Users\NSDAA\CRYPTO")
W=R/".claude/worktrees/wf_716d3a0b-6d1-1"
E=Path(__file__).parent
B=E.parent
L="tests/unit/ctl/test_stage_a_wiring.py"
helpers={"_original_history_raises","_observed_original_history"}
def sha(b):return hashlib.sha256(b).hexdigest()
def dump(x):return ast.dump(x,include_attributes=False)
def save(name,obj):
 p=E/name;assert not p.exists(),str(p);p.write_text(json.dumps(obj,indent=2)+"\n",encoding="utf-8");return {"path":str(p),"sha256":sha(p.read_bytes())}
def functions(tree):return {n.name:n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
def raw_inverse(old,new):
 edits=[];aa=old.splitlines(keepends=True);bb=new.splitlines(keepends=True)
 for tag,i,j,k,l in difflib.SequenceMatcher(None,aa,bb,autojunk=False).get_opcodes():
  if tag=="equal":continue
  oi,oj=sum(map(len,aa[:i])),sum(map(len,aa[:j]));nk,nl=sum(map(len,bb[:k])),sum(map(len,bb[:l]))
  edits.append({"old_span":[oi,oj],"new_span":[nk,nl],"old_b64":base64.b64encode(old[oi:oj]).decode(),"new_b64":base64.b64encode(new[nk:nl]).decode()})
 back=new
 for item in reversed(edits):
  k,l=item["new_span"];assert back[k:l]==base64.b64decode(item["new_b64"]);back=back[:k]+base64.b64decode(item["old_b64"])+back[l:]
 assert back==old
 return edits
old=(E/"original"/L).read_bytes();new=(E/"candidate"/L).read_bytes();physical=(W/L).read_bytes();base=(B/"original"/L).read_bytes()
assert sha(old)=="68db57649a43a0e6cae0768f8506c4122ef83e6b68a272d3fa0d4338c70eeea1"
assert sha(base)=="fd2c2f9e9d2e72e7224a8021f2f274b46160b50d3d56ce5bc17ea7e77497f8d9" and physical==base
assert sha(new)=="69c71f804ad8707ae343723770cfe7cbdfdaa8d21e22e57ac3f3252dca300f59"
static=json.loads((E/"STATIC3_RESULT.json").read_text(encoding="utf-8"));assert all(row["exit"]==0 and row["sha256"]==sha(new) for row in static["rows"])
a,b=ast.parse(old),ast.parse(new);af,bf=functions(a),functions(b)
changed=[name for name in af if dump(af[name])!=dump(bf[name])];assert set(changed)==helpers
assert set(af)==set(bf)
restored=copy.deepcopy(b)
class Undo(ast.NodeTransformer):
 def visit_FunctionDef(self,n):return copy.deepcopy(af[n.name]) if n.name in helpers else self.generic_visit(n)
 def visit_AsyncFunctionDef(self,n):return copy.deepcopy(af[n.name]) if n.name in helpers else self.generic_visit(n)
 def visit_ImportFrom(self,n):
  if n.module=="collections.abc":
   assert [x.name for x in n.names]==["Awaitable","Callable","Iterator"]
   n.names=[x for x in n.names if x.name!="Callable"]
  return n
restored=Undo().visit(restored);assert dump(restored)==dump(a)
assert [dump(n.test) for n in ast.walk(a) if isinstance(n,ast.Assert)]==[dump(n.test) for n in ast.walk(restored) if isinstance(n,ast.Assert)]
assert dump(af["_world"])==dump(bf["_world"])
assert [dump(n) for n in ast.walk(af["_observed_original_history"]) if isinstance(n,ast.Await)]==[dump(n) for n in ast.walk(bf["_observed_original_history"]) if isinstance(n,ast.Await)]
obs=bf["_original_history_raises"];raised=next(n for n in obs.body if isinstance(n,ast.FunctionDef) and n.name=="raised");branched=next(n for n in obs.body if isinstance(n,ast.FunctionDef) and n.name=="branched")
assert not any(isinstance(n,ast.Attribute) and n.attr in {"DISABLE","LINE","getframe","f_locals","f_globals"} for n in ast.walk(obs))
assert not any(isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr in {"create_task","restart_events","sleep","monotonic_ns","now_utc_ns","read_bracket"} for n in ast.walk(obs))
assert not any(isinstance(n,(ast.Await,ast.Raise)) for n in ast.walk(obs))
for fn in (raised,branched):
 assert all(isinstance(n.value,ast.Constant) and n.value.value is None for n in ast.walk(fn) if isinstance(n,ast.Return))
text=ast.unparse(obs)
assert "len(rows) < 32" in text and "len(local_events) < 8" in text
assert "type(error) is ValueError" in text and "all((type(value) is str for value in error.args))" in text
assert "rows.append((code.co_qualname, offset, error.args, last_branch.pop(code, None)))" in text
assert "code not in local_events" in text and "monitor.get_local_events(tool, code)" in text
assert "monitor.set_local_events(tool, code, local_events[code] | branches)" in text
assert "monitor.set_events(tool, events | monitor.events.RAISE)" in text
assert "monitor.set_events(tool, events | branches)" not in text
assert "for code, original in local_events.items():" in text and "monitor.set_local_events(tool, code, original)" in text
assert "for event, saved_callback in previous:" in text and "monitor.register_callback(tool, event, saved_callback)" in text
assert "monitor.free_tool_id(tool)" in text and "assert tuple((monitor.get_tool(index) for index in range(6))) == before" in text
assert "if code in local_events:" in ast.unparse(branched)
compile(new,L,"exec",dont_inherit=True)
fncount=0;cases=0
for name,n in af.items():
 if not name.startswith("test_"):continue
 fncount+=1;count=1;assert dump(n)==dump(bf[name])
 for d in n.decorator_list:
  if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=="parametrize":
   names=ast.literal_eval(d.args[0]);names=[x.strip() for x in names.split(",")] if isinstance(names,str) else names;assert "request" not in names
   count*=len(ast.literal_eval(d.args[1]))
 cases+=count
selector=L+"::test_native_stage_a_retains_original_candle_time_across_a_genuine_clock_publication"
assert "test_native_stage_a_retains_original_candle_time_across_a_genuine_clock_publication" in bf
assert not bf[selector.split("::")[1]].decorator_list
for token in (b"cast(",b"noqa",b"type: ignore",b"fmt:"):assert old.count(token)==new.count(token)
selectors=save("SELECTORS_AST_PREFLIGHT.json",{"source_sha256":sha(new),"selectors":[selector],"selected_function_count":1,"selected_literal_case_count":1,"reserved_request":0,"all_old_test_AST_exact":True,"all_StageA_literal_functions":fncount,"all_StageA_literal_cases":cases,"actual_old_scope":"14 plain stream PASS retained; 54 StageA failed before target retained; no replay authorized here","runtime":"UNRUN"})
proof=save("R2_OBSERVER_SCOPE_PROOF.json",{"status":"SOURCE_STATIC_ONLY_DIAGNOSTIC","base_R1":sha(old),"source":sha(new),"physical_before":sha(physical),"whole_AST_inverse_to_R1":True,"changed_R1_functions":changed,"whole_RAW_inverse_to_R1":raw_inverse(old,new),"whole_RAW_inverse_to_original":raw_inverse(base,new),"original_R1_scope_proof":{"path":str(B/"WHOLE_SOURCE_OBSERVER_SCOPE_PROOF.json"),"sha256":sha((B/"WHOLE_SOURCE_OBSERVER_SCOPE_PROOF.json").read_bytes())},"all_original_test_functions_and_assert_predicates_unchanged":True,"same_one_bootstrap_await":True,"branch_policy":{"first_qualifying_raise_enables_only_actual_code":True,"code_limit":8,"rows_limit":32,"per_code_latest_pair_only":True,"pair_popped_on_next_qualifying_raise":True,"first_raise_pair":None,"no_global_branch_or_line":True,"no_frame_locals_clock_Root_reads":True,"no_DISABLE_or_event_restart":True},"cleanup":"restore global mask, each remembered local mask plus assert, all three saved callbacks, free tool, assert original tool names","API":"https://docs.python.org/3.14/library/sys.monitoring.html","claims":"No Mypy/runtime/product execution, no producer-fix or new acceptance; actual failed source results preserved."})
for name,x,y in (("R2_BRANCH_OBSERVER_ONLY.patch",old,new),("FULL_OBSERVER_TO_PHYSICAL.patch",base,new)):
 p=E/name;assert not p.exists();p.write_text("".join(difflib.unified_diff(x.decode("utf-8").splitlines(keepends=True),y.decode("utf-8").splitlines(keepends=True),fromfile="a/"+L,tofile="b/"+L)),encoding="utf-8",newline="\n")
d=E/"delivery"/L;assert not d.exists();d.parent.mkdir(parents=True);d.write_bytes(new)
assert (W/L).read_bytes()==physical
freeze=save("SOURCE_FREEZE.json",{"status":"CACHE_SOURCE_STATIC_ONLY_ROOT_ONE_TARGET_TYPE_AND_ONE_PROBE_PENDING","lease":"2bd4d2ed7a4c673e3caa5435ae5a2f7ad7b9b259b42fd168507d4c6b79368ebd","previous_lease":"14747268315500554a7256b4531aaaf4f580655fb94a3bb9560e12bf2347162f","base_R1_freeze":"e00cdb7b615f0416532bafdfc3b512e4583fb96196dd307721bbe5b6496fe18d","file":{"logical":L,"path":str(d),"sha256":sha(new),"physical_before":sha(physical)},"patch":{"path":str(E/"R2_BRANCH_OBSERVER_ONLY.patch"),"sha256":sha((E/"R2_BRANCH_OBSERVER_ONLY.patch").read_bytes())},"full_patch":{"path":str(E/"FULL_OBSERVER_TO_PHYSICAL.patch"),"sha256":sha((E/"FULL_OBSERVER_TO_PHYSICAL.patch").read_bytes())},"scope_proof":proof,"selectors":selectors,"static":{"path":str(E/"STATIC3_RESULT.json"),"sha256":sha((E/"STATIC3_RESULT.json").read_bytes())},"preserved_preparation_refusal":"STATIC1_RESULT.json / STATIC1_REJECTED_TEST.py (quoted local annotations); corrected without runtime behavior change","remaining":"Root actual one-target type and ONE original healthy bootstrap probe; no author product imports/execution/runtime"})
print(json.dumps({"freeze":freeze,"file":sha(new),"proof":proof,"selectors":selectors},indent=2))
