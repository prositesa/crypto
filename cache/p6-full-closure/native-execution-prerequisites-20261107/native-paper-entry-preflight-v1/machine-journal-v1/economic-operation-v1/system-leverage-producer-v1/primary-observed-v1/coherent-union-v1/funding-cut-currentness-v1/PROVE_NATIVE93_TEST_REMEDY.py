from pathlib import Path
import ast,copy,hashlib,json,subprocess
w=Path(r"C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-funding-cut-currentness")
f=Path(r"\\?\C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/machine-journal-v1/economic-operation-v1/system-leverage-producer-v1/primary-observed-v1/coherent-union-v1/funding-cut-currentness-v1")
ref="69f9e1f2a48f0024ddc973b78375779b1b14aca0"
fund="tests/unit/service/test_paper_funding_cut_currentness.py";service="tests/unit/service/test_native_paper_service.py"
def old(p):return subprocess.check_output(["git","show",ref+":"+p],cwd=w,text=True,encoding="utf-8")
def dump(n):return ast.dump(n,include_attributes=False)
def funcs(m):return {n.name:n for n in m.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
a=ast.parse(old(fund));b=ast.parse((w/fund).read_text(encoding="utf-8"));af,bf=funcs(a),funcs(b)
def conn(n):return next(x for x in ast.walk(n) if isinstance(x,ast.If) and isinstance(x.test,ast.Compare) and isinstance(x.test.left,ast.Name) and x.test.left.id=="damage" and any(isinstance(v,ast.Constant) and v.value=="connection_name" for v in x.test.comparators))
inv=copy.deepcopy(bf["_one_native_material_change"]);conn(inv).body=copy.deepcopy(conn(af["_one_native_material_change"]).body)
assert dump(inv)==dump(af["_one_native_material_change"])
target="test_nearer_native_record_storage_property_refuses_before_getter_then_restores"
class Restore(ast.NodeTransformer):
 def visit_If(self,n):
  if isinstance(n.test,ast.Compare) and isinstance(n.test.left,ast.Name) and n.test.left.id=="slot" and any(isinstance(v,ast.Constant) and v.value=="__dict__" for v in n.test.comparators):
   assert len(n.orelse)==1
   return copy.deepcopy(n.orelse[0])
  return self.generic_visit(n)
assert dump(Restore().visit(copy.deepcopy(bf[target])))==dump(af[target])
normal=copy.deepcopy(b)
for i,n in enumerate(normal.body):
 if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name in {"_one_native_material_change",target}:normal.body[i]=copy.deepcopy(af[n.name])
assert dump(normal)==dump(a)
sa=ast.parse(old(service));sb=ast.parse((w/service).read_text(encoding="utf-8"));normal=copy.deepcopy(sb);removed=0
for n in ast.walk(normal):
 if isinstance(n,ast.With):
  rest=[]
  for item in n.items:
   if isinstance(item.context_expr,ast.Call) and isinstance(item.context_expr.func,ast.Name) and item.context_expr.func.id=="observe_original_setup_failure":removed+=1
   else:rest.append(item)
  n.items=rest
normal.body=[n for n in normal.body if not(isinstance(n,ast.ImportFrom) and n.module=="tests.unit.service.test_native_paper_initial_state")]
assert removed==1 and dump(normal)==dump(sa)
exceptions={fund,service,"docs/HANDOFF.md","AGENTS.md","docs/spec/mistakes-ledger.md"}
changed=set(subprocess.check_output(["git","diff","--name-only",ref],cwd=w,text=True).splitlines())
assert changed<=exceptions,changed
source="src/trader/sys/service/paper_funding.py";assert source not in changed
obs="tests/unit/service/test_native_paper_initial_state.py";assert (w/obs).read_text(encoding="utf-8")==old(obs)
point=funcs(ast.parse(old(source)))["_point"];clauses=tuple(range(point.lineno+14,point.lineno+24));refusal=point.lineno+25
assert refusal in [n.lineno for n in ast.walk(point) if isinstance(n,ast.Raise)]
selectors=[fund+"::test_native_connection_name_generation_and_full_record_cannot_drift[connection_name]",fund+"::"+target+"[__dict__]",service+"::test_genuine_fresh_core_opens_paper_once_before_loader_and_returns_original_active_graph"]
for selector in selectors:
 p,t=selector.split("::");name=t.split("[")[0];fn=funcs(ast.parse((w/p).read_text(encoding="utf-8")))[name]
 for d in fn.decorator_list:
  if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=="parametrize":
   assert "request" not in [x.strip() for x in ast.literal_eval(d.args[0]).split(",")]
   if "[" in t:assert t.split("[")[1][:-1] in ast.literal_eval(d.args[1])
out={"status":"TESTONLY_SOURCE_INVERSE_AND_DIAGNOSTIC_QUALIFICATION_NOT_NATIVE","basis":ref,"changed_paths":sorted(changed),"all_other_product_source_config_exact69":True,"fund_whole_module_inverse_exact":True,"only_connection_branch_changed":True,"only_dict_fixture_branch_changed":True,"old40_subjects_oracles_preserved":True,"service_whole_module_inverse_one_import_one_with":True,"helper_unchanged":obs,"helper_sha256":hashlib.sha256((w/obs).read_bytes()).hexdigest(),"point_first_line":point.lineno,"qualified_point_clauses":clauses,"point_refusal_line":refusal,"validate_cut_mapper":"OLD_OFFSETS_UNQUALIFIED_DO_NOT_INFER_FROM_CUT_OUTPUT","failed_next_selectors":selectors,"old38_replayed":False,"no_author_PG_native":True,"source_sha256":hashlib.sha256((w/source).read_bytes()).hexdigest(),"fund_test_sha256":hashlib.sha256((w/fund).read_bytes()).hexdigest(),"service_test_sha256":hashlib.sha256((w/service).read_bytes()).hexdigest()}
p=f/"NATIVE93_TEST_REMEDY_INVERSE.json";p.write_text(json.dumps(out,indent=2)+"\n",encoding="utf-8")
print("PROOF",hashlib.sha256(p.read_bytes()).hexdigest(),"POINT",point.lineno,clauses,refusal)
