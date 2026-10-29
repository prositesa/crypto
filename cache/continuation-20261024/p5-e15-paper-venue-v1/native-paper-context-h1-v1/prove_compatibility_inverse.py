from pathlib import Path
import ast,copy,json,hashlib
from collections import Counter
r=Path("C:/Users/NSDAA/.codex/worktrees/p5-dispatch-runtime/CRYPTO");q=Path(__file__).parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
dump=lambda n:ast.dump(n,include_attributes=False)
paths=["tests/unit/risk/test_memory_store.py","tests/unit/risk/test_verify_independence.py","tests/unit/risk/test_paper_fee_model.py","tests/unit/risk/test_reservation_factory.py","tests/unit/risk/test_cash_requirement.py","tests/unit/risk/test_cash_memory.py","tests/unit/risk/test_r11_context_v2.py"]
source=ast.parse((r/"src/trader_domain/risk_replay.py").read_text(encoding="utf-8"));payload=next(n for n in source.body if isinstance(n,ast.ClassDef) and n.name=="_Payload");validator=next(n for n in payload.body if isinstance(n,ast.FunctionDef) and n.name=="_legacy_inputs_only")
proofs={}
for rel in paths:
 old=ast.parse((q/"before"/rel).read_text(encoding="utf-8"));new=ast.parse((r/rel).read_text(encoding="utf-8"));original=copy.deepcopy(new)
 imports={n.module:{a.name for a in n.names} for n in old.body if isinstance(n,ast.ImportFrom)};body=[]
 for n in new.body:
  if isinstance(n,ast.ImportFrom) and n.module in {"trader_domain.guard_wire","trader_domain.risk_inputs"}:
   n.names=[a for a in n.names if a.name in imports.get(n.module,set())]
   if not n.names:continue
  body.append(n)
 new.body=body
 if rel.endswith("test_r11_context_v2.py"):
  fn=next(n for n in new.body if isinstance(n,ast.FunctionDef) and n.name=="test_all_twenty_v1_definition_asts_remain_exactly_the_pre_v2_baseline");loop=next(n for n in fn.body if isinstance(n,ast.For));guard=next(n for n in loop.body if isinstance(n,ast.If) and dump(n.test)==dump(ast.parse('name == "_Payload"',mode="eval").body))
  assign=next(n for n in guard.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=="expected" for t in n.targets));call=next(n for n in ast.walk(assign.value) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=="parse");literal=ast.literal_eval(call.args[0]);assert dump(ast.parse(literal).body[0])==dump(validator);loop.body.remove(guard)
 oldfunctions={n.name:n for n in old.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
 for fn in new.body:
  if not isinstance(fn,(ast.FunctionDef,ast.AsyncFunctionDef)) or fn.name not in oldfunctions:continue
  prior=oldfunctions[fn.name];aliases={}
  for n in ast.walk(fn):
   if isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Name) and n.targets[0].id in {"legacy_guard","legacy_pool"}:
    assert not any(isinstance(x,ast.Name) and x.id==n.targets[0].id for x in ast.walk(prior));aliases[n.targets[0].id]=n.value
  class Normalize(ast.NodeTransformer):
   def visit_Assign(self,n):
    if len(n.targets)==1 and isinstance(n.targets[0],ast.Name) and n.targets[0].id in aliases:return None
    return self.generic_visit(n)
   def visit_Name(self,n):
    if n.id in aliases and isinstance(n.ctx,ast.Load):return copy.deepcopy(aliases[n.id])
    return n
   def visit_Assert(self,n):
    allowed=any(isinstance(c,ast.Call) and isinstance(c.func,ast.Name) and c.func.id=="isinstance" and len(c.args)==2 and isinstance(c.args[1],ast.Name) and c.args[1].id in {"GuardFacts","PoolBalance","CashPublication"} for c in ast.walk(n.test))
    if allowed and not any(isinstance(a,ast.Assert) and dump(a)==dump(n) for a in ast.walk(prior)):return None
    return self.generic_visit(n)
  Normalize().visit(fn)
 assert dump(old)==dump(new),rel
 oldassert=Counter(dump(n) for n in ast.walk(old) if isinstance(n,ast.Assert));newassert=Counter(dump(n) for n in ast.walk(original) if isinstance(n,ast.Assert));assert all(newassert[v]>=count for v,count in oldassert.items()),rel
 proofs[rel]={"old_sha256":sha(q/"before"/rel),"current_sha256":sha(r/rel),"entire_module_AST_inverse_exact":True,"all_original_assertions_payloads_params_casecounts_held":True}
old=ast.parse((q/"before/src/trader_domain/risk_replay.py").read_text(encoding="utf-8"));new=copy.deepcopy(source);p=next(n for n in new.body if isinstance(n,ast.ClassDef) and n.name=="_Payload");p.body.remove(next(n for n in p.body if isinstance(n,ast.FunctionDef) and n.name=="_legacy_inputs_only"));newdefs={n.name:n for n in new.body if isinstance(n,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef))};olddefs=[n for n in old.body if isinstance(n,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef))];assert all(dump(n)==dump(newdefs[n.name]) for n in olddefs)
protected={}
for rel,names in {"src/trader/risk/cash.py":["PayingPool","_fraction","_native_ceiling","_budget","OpeningCashRequirement"],"src/trader/risk/reservations.py":["_native_margin","lifecycle_transition"],"src/trader/risk/memory_store.py":["MemoryRiskRepository","NativeRiskRepository","_Root","_Book","_states","_audit","_state","CashPublication"]}.items():
 a={n.name:n for n in ast.parse((q/"before"/rel).read_text(encoding="utf-8")).body if isinstance(n,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef))};b={n.name:n for n in ast.parse((r/rel).read_text(encoding="utf-8")).body if isinstance(n,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef))};assert all(dump(a[name])==dump(b[name]) for name in names);protected[rel]=names
out={"status":"GREEN_EXACT_LEGACY_TYPE_NARROWING_INVERSE_AND_PROTECTED_SOURCE_AST_NOT_FUNCTIONAL_READY","legacy7":proofs,"all_old_replay_definition_count":len(olddefs),"all_old_replay_definitions_inverse_exact":True,"only_old_replay_addition":"_Payload._legacy_inputs_only exact literal, old20-ASTbaseline test extended without changing original baseline","original_Engine_reference_Decimal_retained_in_Policy":True,"no_new_reference_ratio_or_globalPolicy_numeric_change":True,"protected_original_definition_ASTs":protected,"native":0,"limitations":"Source/static proof only; complete quiet actualpath preflight and governed Linux affected packet pending."}
p=q/"compatibility-and-protected-source-inverse.json";p.write_text(json.dumps(out,indent=2),encoding="utf-8");print("receipt",sha(p),"legacy_files",len(proofs),"oldReplayDefinitions",len(olddefs))
