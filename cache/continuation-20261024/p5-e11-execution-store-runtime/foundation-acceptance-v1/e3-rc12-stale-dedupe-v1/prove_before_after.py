from pathlib import Path
import sys,ast,types,importlib,json,hashlib
root=Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/codex-p5-e2-order-state")
b=Path(__file__).resolve().parent
sys.path[:0]=[str(root),str(root/"src")]
recon=importlib.import_module("trader_domain.recon_model")
tests=importlib.import_module("tests.unit.recon.test_compare")
oldtext=(b/"recon_model.py.preimage").read_text(encoding="utf-8")
olddefs=[n for n in ast.parse(oldtext).body if isinstance(n,ast.FunctionDef)and n.name in {"_join_event","join_buffered_stream"}]
oldglobals=dict(vars(recon));exec(compile(ast.fix_missing_locations(ast.Module(body=olddefs,type_ignores=[])),str(b/"recon_model.py.preimage"),"exec"),oldglobals)
proxy=types.SimpleNamespace(**vars(recon));proxy.join_buffered_stream=oldglobals["join_buffered_stream"]
rows=[]
for name in ["test_rc12_discarded_order_does_not_shadow_eligible_same_financial_fact","test_rc12_discarded_algo_does_not_shadow_eligible_same_financial_fact"]:
 original=getattr(tests,name);before=types.FunctionType(original.__code__,{**original.__globals__,"recon":proxy},name,original.__defaults__,original.__closure__)
 for case in ["superseded","stale"]:
  failed=False
  try:before(case)
  except AssertionError:failed=True
  if not failed:raise RuntimeError("original gap did not bite:"+name+case)
  original(case)
  rows.append({"function":name,"case":case,"original_assertion_failure":True,"repaired_all_assertions_pass":True})
print(json.dumps({"status":"PURE_FOUR_CAUSAL_BEFORE_AFTER_GREEN","rows":rows,"native_linux_credit":0,"qualification":"Actual unchangednativeclasses/fixtures; onlyoriginaltwofunctiondefinitions restored in separateglobals forbefore; no nativegate/IO/financialauthority"},indent=2))
