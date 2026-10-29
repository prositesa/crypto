from pathlib import Path
from hashlib import sha256
import json, sys, traceback
APP=Path("C:/Users/NSDAA/.codex/worktrees/p5-dispatch-runtime/CRYPTO")
OUT=Path(__file__).parent

def pins():
 return {p.relative_to(APP).as_posix():sha256(p.read_bytes()).hexdigest() for root in ("src","tests","scripts","tools") for p in (APP/root).rglob("*.py")}
def save(name,value):
 (OUT/name).write_text(json.dumps(value,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
before=pins(); save("source-before.json",before)
result={"scope":"ONE_ORIGINAL_CASE_JSON_VS_PYTHON_AND_ACTUAL_V3_CAPTURE_CAUSAL_ONLY","native":0,"pytest":0,"checks":[]}
def check(name,fn):
 item={"name":name}; result["checks"].append(item)
 try:
  value=fn(); item["status"]="PASS"; return value
 except Exception as exc:
  item.update(status="REFUSED",exception=type(exc).__name__,message=str(exc),traceback=traceback.format_exc())
  if hasattr(exc,"errors"):
   item["errors_without_inputs"]=exc.errors(include_input=False,include_context=False)
  return None
try:
 sys.path[:0]=[str(APP/"src"),str(APP)]
 from tests.unit.risk.test_paper_native_inputs import paper_native_case
 from trader_domain.risk_inputs import RiskInputs
 from trader_domain.canonical_json import canonical_json
 from trader_domain.risk_records import plain_object,GENESIS_HASH
 from trader_domain.risk_evaluate import evaluate
 from trader_domain.risk_replay import DecisionContextV3
 case=paper_native_case()
 inputs=case[1]
 result["source_sha256"]=inputs.native_paper.sha256
 native_pool=inputs.accounts[0].pools[0]
 result["original_native_amounts"]=[str(x.native_amount) for x in native_pool.wallet_balance.parts]
 raw=canonical_json(inputs.model_dump(exclude_computed_fields=True,warnings="error"))
 result["canonical_inputs_sha256"]=sha256(raw.encode("utf-8")).hexdigest()
 loaded=check("original_RiskInputs_canonical_JSON_mode",lambda:RiskInputs.model_validate_json(raw))
 if loaded is not None:
  result["same_original_inputs_after_JSON"]=loaded==inputs
  result["same_native_graph_after_JSON"]=loaded.accounts[0].pools[0].wallet_balance==native_pool.wallet_balance
 check("same_RiskInputs_plain_dict_Python_mode",lambda:RiskInputs.model_validate(plain_object(inputs)))
 answer=check("actual_evaluate_for_capture",lambda:evaluate(*case))
 if answer is not None:
  context=check("actual_DecisionContextV3_capture",lambda:DecisionContextV3.capture(*case,original_ceiling=case[5].ceiling,original_guard=case[5].guard,expected_answer=answer,release_sha256="c"*64,record_prev_hash=GENESIS_HASH,record_at_utc_ns=inputs.now_utc_ns))
  if context is not None:
   wire=check("actual_DecisionContextV3_to_bytes",context.to_bytes)
   if wire is not None:
    check("actual_DecisionContextV3_from_bytes",lambda:DecisionContextV3.from_bytes(wire,expected_context_hash=context.context_hash))
  else:
   result["V3_to_bytes_from_bytes"]="UNREACHED_AFTER_ACTUAL_CAPTURE_REFUSAL"
except Exception as exc:
 result.update(setup_error=type(exc).__name__,setup_message=str(exc),setup_traceback=traceback.format_exc())
finally:
 after=pins(); save("source-after.json",after)
 result["source_identity_held"]=before==after
 result["changed_sources"]=[k for k in before.keys()|after.keys() if before.get(k)!=after.get(k)]
 result["status"]="CAUSAL_RESULT_ONLY_NOT_ACCEPTANCE" if before==after else "SOURCE_IDENTITY_UNQUALIFIED"
 save("result.json",result)
 print(json.dumps({"path":str(OUT/"result.json"),"sha256":sha256((OUT/"result.json").read_bytes()).hexdigest(),"source_identity_held":before==after,"checks":[{k:x[k] for k in ("name","status","exception") if k in x} for x in result["checks"]],"setup_error":result.get("setup_error")},ensure_ascii=False))
