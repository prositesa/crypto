from pathlib import Path
import ast,copy,datetime,hashlib,json
R=Path("C:/Users/NSDAA/CRYPTO");W=R/".claude/worktrees/p6-current-status-startup"
B=R/".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
E=B/"safebox-author-v1/actual-remaining243-diagnosis-v1/repair-v1"
name="tests/safebox/attestd/test_current_status_native_execution.py";p=W/name
before=(E/"BEFORE.py").read_bytes();after=p.read_bytes();sha=lambda r:hashlib.sha256(r).hexdigest()
assert sha(before)=="22eaa9e0c9354c3d807c24933f47624c59583be733c6429f5fdb0263ad284a88"
assert sha(after)=="df3aaae28884f397fd7dd30848e0ddf1792303b35036d7731f7ad6d366a597cd"
bt,at=before.decode("utf-8"),after.decode("utf-8");a,b=ast.parse(bt),ast.parse(at)
definitions=lambda t:{n.name:n for n in t.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
ad,bd=definitions(a),definitions(b)
changed={"StartupNativePipes","test_actual_core_denial_after_native_cleanup_retires_only_original_current_debt","test_actual_core_denial_never_substitutes_for_unconfirmed_native_cleanup"}
added={"PregrantPipeFailure","test_pregrant_fixture_failure_preserves_primary_and_joins_actual_pipe_reader"}
assert set(bd)==set(ad)|added
for n,old in ad.items():
 if n not in changed:
  assert ast.dump(old,include_attributes=False)==ast.dump(bd[n],include_attributes=False),n
  assert ast.get_source_segment(bt,old)==ast.get_source_segment(at,bd[n]),n
class EraseFinally(ast.NodeTransformer):
 def visit_Try(self,node):
  node.finalbody=[]
  return self.generic_visit(node)
for n in changed-{"StartupNativePipes"}:
 old,new=ad[n],bd[n]
 assert ast.dump(EraseFinally().visit(copy.deepcopy(old)),include_attributes=False)==ast.dump(EraseFinally().visit(copy.deepcopy(new)),include_attributes=False),n
 asserts=lambda node:[ast.dump(x,include_attributes=False) for x in ast.walk(node) if isinstance(x,ast.Assert)]
 assert asserts(old)==asserts(new),n
 methods=lambda t:{n.name:n for n in t.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
old_methods,new_methods=methods(ad["StartupNativePipes"]),methods(bd["StartupNativePipes"])
assert set(new_methods)==set(old_methods)|{"finish_peer"}
for n in old_methods.keys()-{"__init__","grant_session","read_input"}:
 assert ast.dump(old_methods[n],include_attributes=False)==ast.dump(new_methods[n],include_attributes=False),n
# Finite AST-mapped inverse: only declared class/2 cleanup functions and imports/new control.
inverse=at
tail="\n\n\nclass PregrantPipeFailure:"
assert inverse.count(tail)==1
inverse=inverse[:inverse.index(tail)]+"\n"
for n in changed:
 old=ast.get_source_segment(bt,ad[n]);new=ast.get_source_segment(at,bd[n])
 assert inverse.count(new)==1,n
 inverse=inverse.replace(new,old,1)
for value in ("import errno\n","import sys\n","from pathlib import Path\n","from trader_domain.clock import ManualClock\n"):
 assert inverse.count(value)==1,value
 inverse=inverse.replace(value,"",1)
anchor="    from collections.abc import Awaitable, Callable, Iterator\n"
assert inverse.count(anchor)==1
inverse=inverse.replace(anchor,anchor+"    from pathlib import Path\n",1)
assert inverse.encode("utf-8")==before
(E/"INVERSE.py").write_bytes(inverse.encode("utf-8"));(E/"AFTER.py").write_bytes(after)
def census(path,raw):
 tree=ast.parse(raw.decode("utf-8"));rows=[]
 for call in ast.walk(tree):
  if isinstance(call,ast.Call) and isinstance(call.func,ast.Attribute) and call.func.attr=="parametrize":
   names=ast.literal_eval(call.args[0]);names=[n.strip() for n in names.split(",")] if isinstance(names,str) else list(names)
   assert names and all(isinstance(n,str) and n.isidentifier() and n!="request" for n in names)
 for f in tree.body:
  if not isinstance(f,(ast.FunctionDef,ast.AsyncFunctionDef)) or not f.name.startswith("test_"):continue
  count=1
  for d in f.decorator_list:
   if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=="parametrize":
    assert isinstance(d.args[1],(ast.List,ast.Tuple));count*=len(d.args[1].elts)
  rows.append({"selector":path+"::"+f.name,"literal_cases":count,"function_AST_sha256":sha(ast.dump(f,include_attributes=False).encode("utf-8")),"source_sha256":sha(raw)})
 return rows
other="tests/safebox/attestd/test_current_status_context.py";otherraw=(W/other).read_bytes()
old_rows=census(name,before)+census(other,otherraw);rows=census(name,after)+census(other,otherraw)
assert len(old_rows)==22 and sum(r["literal_cases"] for r in old_rows)==100
assert len(rows)==23 and sum(r["literal_cases"] for r in rows)==101
oldcases={r["selector"]:r["literal_cases"] for r in old_rows}
assert all(next(x for x in rows if x["selector"]==s)["literal_cases"]==count for s,count in oldcases.items())
new_selector=name+"::test_pregrant_fixture_failure_preserves_primary_and_joins_actual_pipe_reader"
assert [r for r in rows if r["selector"]==new_selector][0]["literal_cases"]==1
static=json.loads((E/"static-004/RESULT.json").read_bytes());assert static["source_sha256"]==sha(after) and all(v["exit"]==0 for v in static["checks"].values())
frozen=B/"safebox-author-v1/rpc2-denied-implementation-v1/final-source-v1/FROZEN.json";f=json.loads(frozen.read_bytes())
assert sha(frozen.read_bytes())=="06a45f75d5552b0239f859b60e7e7d5fa996496b6dfdcc8f757adb62c1607123"
for n,h in f["sources"].items():
 if n!=name:assert sha((W/n).read_bytes())==h,n
for n,h in static["dependency_pins_before_after_held"].items():assert sha((W/n).read_bytes())==h,n
proof={"utc":datetime.datetime.now(datetime.timezone.utc).isoformat(),"status":"SOURCE_ONLY_FIXTURE_REPAIR_FROZEN_RUNTIME_UNRUN","before":sha(before),"after":sha(after),"whole_byte_inverse_exact":True,"inverse_scope":"AST-mapped only StartupNativePipes plus TWO new cleanup-finally functions, newcontrol owner/test and exact added imports; every other old definition source+AST exact","changed_old_definitions":sorted(changed),"added_definitions":sorted(added),"all_original100_business_assertions_payload_AST_unchanged":True,"all_old76_body_AST_preserved_by_reused_06a_proof":f["proof_sha256"],"only_two_new_control_finally_AST_changed":True,"unaffected_fixture_methods_AST_exact":sorted(old_methods.keys()-{"__init__","grant_session","read_input"}),"existing100_cases_and_parameters_held":True,"new_case":new_selector,"current_total":{"testfunctions":23,"literal_cases":101},"all_other11_SafeBox_sources_exact":True,"current_Core_test_dependency":static["dependency_pins_before_after_held"]["tests/unit/service/test_brain_current_status.py"],"production_timeout_changes":False,"new_noqa_or_lint_waiver":False,"source_and_dependencies_before_after_held":True,"primary":"owned close secondary reraises original primary with fixed note; finally always joins actual reader; further caller cleanup remains nested finally","FD_ownership":"only original untransferred writer is retired; worker finally closes own read FD; control safety uses exact original writer fstat identity and joins retained reader Task before fixture close","native_authority":"no HelperSession completion/debt/slot/readiness reset, cleanup-induced EOF cannot supply Root peer activity","original_interrupted243":"INFRA3/attach137/strictsummaryABSENT/CLEAN; originalhiddenexecuteexception UNKNOWN, old4F provisional/Core only","static_result_sha256":sha((E/"static-004/RESULT.json").read_bytes()),"MF":"Root serialized companion pending test FILE hash only; count321/PIN/INVARIANT/locks/kinds fixed","next":"Root source/Rule/ledger/HF+MF preservation; same integrated review delta; originalPG then new1 and exposed original failed cleanup scope, no whole243/native/full6 credit"}
(E/"PROOF.json").write_text(json.dumps(proof,indent=2)+"\n",encoding="utf-8",newline="\n")
(E/"SELECTORS.json").write_text(json.dumps(rows,indent=2)+"\n",encoding="utf-8",newline="\n")
rule="Real fixture readers waiting for pipe EOF must retain their own read descriptor until joined. On pre-grant failure retire only the fixture's original untransferred stdin writer before awaiting that peer; cleanup-induced EOF and late fixture grant must not simulate a native child, terminal or cleanup ACK. Preserve the first primary through owned-close/join failures, and give the real-pipe control an independent identity-checked writer retirement so assertion failure cannot hang the gate."
(E/"RULE.txt").write_text(rule+"\n",encoding="utf-8",newline="\n")
checkpoint={"utc":proof["utc"],"status":"FROZEN_SOURCE1_STATIC_PASS_RUNTIME_REQUIRED","sources":{name:{"before_sha256":sha(before),"sha256":sha(after)}},"proof_sha256":sha((E/"PROOF.json").read_bytes()),"static_sha256":proof["static_result_sha256"],"selectors_sha256":sha((E/"SELECTORS.json").read_bytes()),"old_cases":100,"new_cases":1,"all_cases":101,"new_selector":new_selector,"original_source_packet_sha256":sha(frozen.read_bytes()),"Root_current_Core_fixture_sha256":proof["current_Core_test_dependency"],"all_other11_held":True,"no_product_timeout_lint_waiver":True,"initial_static_and_preparation_refusals":"static001Ruff10/formatMypyPASS; static002 wrong Path.parents wrapper before checks; static003Ruff3/formatMypyPASS all retained, corrected sourceflow without newnoqa","Root_MF_companion_pending":True,"next":proof["next"],"HOLD":"Author no Git/HF/index/productimports/pytest/Docker/native; exactsource1 and other11 HOLD pending Root"}
(E/"CHECKPOINT.json").write_text(json.dumps(checkpoint,indent=2)+"\n",encoding="utf-8",newline="\n")
assert p.read_bytes()==after
print(json.dumps({"checkpoint_sha256":sha((E/"CHECKPOINT.json").read_bytes()),"source":sha(after),"proof":checkpoint["proof_sha256"],"static":checkpoint["static_sha256"],"selectors":checkpoint["selectors_sha256"],"new_selector":new_selector,"cases":101},indent=2))
