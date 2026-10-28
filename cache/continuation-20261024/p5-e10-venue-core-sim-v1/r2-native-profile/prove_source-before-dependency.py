import ast,copy,hashlib,json,subprocess
from pathlib import Path
R=Path("C:/Users/NSDAA/.codex/worktrees/p5-e2-cold-fixtures/CRYPTO");Q=Path(__file__).parent.parent
claim=json.loads((Q/"claim.json").read_text(encoding="utf-8"));base=claim["source_base"];owned=set(claim["owned_exact_paths"])
sha=lambda b:hashlib.sha256(b).hexdigest(); dump=lambda n:ast.dump(n,include_attributes=False)
def original(name):return ast.parse(subprocess.check_output(["git","show",base+":"+name],cwd=R).decode("utf-8"))
def current(name):return ast.parse((R/name).read_text(encoding="utf-8"))
def functions(t):return {n.name:n for n in t.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
pfile="tests/unit/execution/test_oms_properties.py";ot={k:v for k,v in functions(original(pfile)).items() if k.startswith("test_")};nt={k:v for k,v in functions(current(pfile)).items() if k.startswith("test_")}
assert len(ot)==7 and len(nt)==8 and all(dump(v)==dump(nt[k]) for k,v in ot.items())
name="src/trader/adapters/sim/__init__.py";assert (R/name).read_bytes().startswith((Q/"source-preimages"/name.replace("/","__")).read_bytes())
name="tests/architecture/rules/scope.py";o,n=original(name),current(name)
def grants(t):return next(x for x in t.body if isinstance(x,ast.AnnAssign) and isinstance(x.target,ast.Name) and x.target.id=="PHASE_5_GRANTS")
oa,na=grants(o),grants(n);assert len(oa.value.elts)==32 and len(na.value.elts)==43;assert [dump(x) for x in oa.value.elts]==[dump(x) for x in na.value.elts[:32]];na.value=oa.value;assert dump(o)==dump(n)
# Independently compare each changed literal table before inverting those exact nodes.
name="tests/architecture/test_tripwires.py";o,n=original(name),current(name);of,nf=functions(o),functions(n);rows=[tuple(x) for x in claim["scope_exact_rows"]];bus=("src/trader/bus/outbox.py","SCOPE-LATER","class Bus")
def safe_literal(node):
 try:return ast.literal_eval(node)
 except (ValueError,TypeError):return None

class InverseTables(ast.NodeTransformer):
 def __init__(self):self.context="module";self.inverted=[]
 def visit_FunctionDef(self,node):
  previous=self.context;self.context=node.name;node=self.generic_visit(node);self.context=previous;return node
 def visit_Tuple(self,node):
  try:value=ast.literal_eval(node)
  except (ValueError,TypeError):return self.generic_visit(node)
  if isinstance(value,tuple) and len(value)==41 and all(isinstance(x,tuple) and len(x)==3 and str(x[1]).startswith("SCOPE-") for x in value):
   candidates=[x for x in ast.walk(o) if isinstance(x,ast.Tuple) and len(x.elts)==29]
   old=next(x for x in candidates if all(isinstance(y,tuple) and len(y)==3 and str(y[1]).startswith("SCOPE-") for y in ast.literal_eval(x)))
   assert tuple(sorted((*ast.literal_eval(old),bus,*rows)))==value
   self.inverted.append("restricted29+Bus+11");return copy.deepcopy(old)
  if self.context=="test_no_table_but_the_pinned_kraken_rows_holds_a_stream_grant" and value and all(isinstance(x,tuple) and len(x)==3 and x[1]=="SCOPE-STREAM" for x in value):
   old=next(x for x in ast.walk(of[self.context]) if isinstance(x,ast.Tuple) and x.elts and all(isinstance(y,tuple) and len(y)==3 and y[1]=="SCOPE-STREAM" for y in ast.literal_eval(x)))
   assert (*ast.literal_eval(old),*(x for x in rows if x[1]=="SCOPE-STREAM"))==value
   self.inverted.append("stream5");return copy.deepcopy(old)
  if self.context=="test_e4_e5_class_definition_grants_do_not_follow_names_to_other_homes" and len(value)==4 and all(isinstance(x,tuple) and len(x)==2 for x in value):
   old=next(x for x in ast.walk(of[self.context]) if isinstance(x,ast.Tuple) and len(x.elts)==2 and isinstance(safe_literal(x),tuple) and all(isinstance(y,tuple) for y in safe_literal(x)))
   assert value==(("SimExchange","src/trader/adapters/sim/exchange.py"),("Bus","src/trader/bus/outbox.py"),*ast.literal_eval(old))
   self.inverted.append("class-home2+Bus+Sim");return copy.deepcopy(old)
  return self.generic_visit(node)
 def visit_Set(self,node):
  if self.context=="test_no_trading_capability_is_granted":pass
  try:value=ast.literal_eval(node)
  except (ValueError,TypeError):return self.generic_visit(node)
  if isinstance(value,set) and len(value)==15 and all(isinstance(x,tuple) and len(x)==2 and str(x[1]).startswith("defines ") for x in value):
   old=next(x for x in ast.walk(o) if isinstance(x,ast.Set) and len(x.elts)==10 and all(isinstance(y,tuple) and len(y)==2 and str(y[1]).startswith("defines ") for y in ast.literal_eval(x)))
   assert ast.literal_eval(old)|{(p,d) for p,t,d in rows if t=="SCOPE-TRADE"}==value
   self.inverted.append("trade5");return copy.deepcopy(old)
  return self.generic_visit(node)
 def visit_Expr(self,node):
  if isinstance(node.value,ast.Call) and isinstance(node.value.func,ast.Name) and node.value.func.id=="_assert_e10_sim_expiry_data_context":return None
  return self.generic_visit(node)
 def visit_Compare(self,node):
  if isinstance(node.left,ast.Call) and isinstance(node.left.func,ast.Name) and node.left.func.id=="len":
   changes={"test_phase_5_opens_exactly_its_named_homes_and_only_owned_declarations":(43,31),"test_e4_e5_class_definition_grants_do_not_follow_names_to_other_homes":(4,2)}
   if self.context in changes:
    before,after=changes[self.context]
    for c in node.comparators:
     if isinstance(c,ast.Constant) and c.value==before:c.value=after
  return self.generic_visit(node)
n.body=[x for x in n.body if not isinstance(x,(ast.FunctionDef,ast.AsyncFunctionDef)) or x.name in of];inverse=InverseTables();n=inverse.visit(n);assert dump(o)==dump(n),"tripwire delta outside exact metadata/guard contexts";assert len(inverse.inverted)==5,inverse.inverted
changed=set(subprocess.check_output(["git","diff","--name-only",base],cwd=R,text=True).splitlines());assert changed<=owned|{"docs/HANDOFF.md"},changed-owned
untracked=set(subprocess.check_output(["git","ls-files","--others","--exclude-standard"],cwd=R,text=True).splitlines());assert untracked<=owned,untracked-owned
selectors=["tests/unit/sim/test_venue_profile.py","tests/unit/sim/test_venue_core.py","tests/unit/sim/test_sim_exchange.py","tests/unit/sim/test_sim_faults.py","tests/contract/venue/test_sim_exchange.py","tests/unit/boundary/test_scope_sim_rule.py","tests/architecture/test_tripwires.py","tests/architecture/test_import_contracts.py","tests/architecture/test_venue_static.py","tests/architecture/test_exec_static.py",pfile];counts={}
for name in selectors:
 t=current(name);counts[name]=sum(isinstance(x,(ast.FunctionDef,ast.AsyncFunctionDef)) and x.name.startswith("test_") for x in ast.walk(t));assert counts[name]>0
 for x in ast.walk(t):
  if isinstance(x,ast.Call) and isinstance(x.func,ast.Attribute) and x.func.attr=="parametrize" and x.args:
   try:v=ast.literal_eval(x.args[0])
   except (ValueError,TypeError):continue
   names=v.split(",") if isinstance(v,str) else v;assert "request" not in {a.strip() for a in names}
fns=[x for x in current("tests/architecture/test_tripwires.py").body if isinstance(x,ast.FunctionDef) and x.name in {"_assert_e10_sim_expiry_data_context","_assert_e10_sim_expiry_catalog"}];namespace={"ast":ast};exec(compile(ast.Module(body=fns,type_ignores=[]),"<E10-pure-AST>","exec"),namespace);namespace["_assert_e10_sim_expiry_data_context"]((R/"src/trader/adapters/sim/exchange.py").read_text(encoding="utf-8"),(R/"src/trader/adapters/sim/scripts.py").read_text(encoding="utf-8"))
report={"status":"STATIC_AND_EXACT_SOURCE_SCOPE_GREEN_NATIVE_PENDING","base":base,"claim_sha256":sha((Q/"claim.json").read_bytes()),"all_owned_sha256":{p:sha((R/p).read_bytes()) for p in sorted(owned)},"old7_test_decorator_assertion_payload_AST_exact":True,"Pfile1_literal_test_functions":8,"base_actual_grants":32,"current_actual_grants":43,"all32_original_grant_AST_exact_prefix":True,"all_other_scope_AST_inverse_exact":True,"old_tripwire_AST_inverse_exact_except_exact_E10_and_inherited_Bus_pins_and_new_guards":True,"inherited_Bus_gap":claim["inherited_metadata_repair"],"old_sim_init_docstring_byte_prefix_held":True,"nonowned_tracked_inputs_held":True,"no_foreign_untracked":True,"literal_selector_and_reserved_param_preflight":True,"pure_expiry_AST_positive":True,"native":0,"whole_E10_or_phase_acceptance":False}
(Q/"r2-native-profile/source-proof.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8");(Q/"r2-native-profile/native-spec.json").write_text(json.dumps({"selectors":selectors,"literal_test_functions":counts,"profile":"unchanged A/B and original limits","whole_phase_acceptance":False},indent=2)+"\n",encoding="utf-8")
print("proof",sha((Q/"r2-native-profile/source-proof.json").read_bytes()));print("Pfile8",report["all_owned_sha256"][pfile]);print("literal_functions",sum(counts.values()))
