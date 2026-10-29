from pathlib import Path
from hashlib import sha256
import json,sys,traceback
APP=Path("C:/Users/NSDAA/.codex/worktrees/p5-dispatch-runtime/CRYPTO"); OUT=Path(__file__).parent
snapshot=lambda:{p.relative_to(APP).as_posix():sha256(p.read_bytes()).hexdigest() for r in ("src","tests","scripts","tools") for p in (APP/r).rglob("*.py")}
def save(n,x): (OUT/n).write_text(json.dumps(x,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
before=snapshot(); save("causal-source-before.json",before)
result={"scope":"ONLY_FAILED_V3_CAPTURE_AND_ORIGINALLY_UNREACHED_TO_BYTES_FROM_BYTES","retained_success":"RiskInputs JSON roundtrip and evaluate separate controls from e3a24b93 not rerun","native":0,"pytest":0,"checks":[]}
def run(name,fn):
 item={"name":name}; result["checks"].append(item)
 try:
  answer=fn(); item["status"]="PASS"; return answer
 except Exception as exc:
  item.update(status="REFUSED",exception=type(exc).__name__,message=str(exc),traceback=traceback.format_exc()); return None
try:
 sys.path[:0]=[str(APP/"src"),str(APP)]
 from tests.unit.risk.test_paper_native_inputs import paper_native_case
 from trader_domain.risk_evaluate import evaluate
 from trader_domain.risk_records import GENESIS_HASH,plain_object
 from trader_domain.canonical_json import canonical_bytes
 from trader_domain.risk_replay import DecisionContextV3
 case=paper_native_case()
 # Mandatory capture input reconstruction only: no separate evaluate control or new PASS credit.
 expected_answer=evaluate(*case)
 (OUT/"actual-expected-answer.canonical.json").write_bytes(canonical_bytes(plain_object(expected_answer)))
 result["expected_answer_sha256"]=sha256((OUT/"actual-expected-answer.canonical.json").read_bytes()).hexdigest()
 result["original_source_sha256"]=case[1].native_paper.sha256
 context=run("actual_DecisionContextV3_capture",lambda:DecisionContextV3.capture(*case,original_ceiling=case[5].ceiling,original_guard=case[5].guard,expected_answer=expected_answer,release_sha256="c"*64,record_prev_hash=GENESIS_HASH,record_at_utc_ns=case[1].now_utc_ns))
 if context is not None:
  wire=run("actual_DecisionContextV3_to_bytes",context.to_bytes)
  if wire is not None:
   (OUT/"actual-context.canonical.json").write_bytes(wire)
   result["context_bytes_sha256"]=sha256(wire).hexdigest()
   restored=run("actual_DecisionContextV3_from_bytes",lambda:DecisionContextV3.from_bytes(wire,expected_context_hash=context.context_hash))
   if restored is not None:
    result["same_complete_context"]=restored==context
    result["same_native_graph"]=restored.payload.decision.inputs==case[1]
except Exception as exc:
 result.update(setup_error=type(exc).__name__,setup_message=str(exc),setup_traceback=traceback.format_exc())
finally:
 after=snapshot(); save("causal-source-after.json",after); result["source_identity_held"]=before==after; result["changed_sources"]=[x for x in before.keys()|after.keys() if before.get(x)!=after.get(x)]
 result["status"]="BOUNDED_CAUSAL_PASS_NOT_NATIVE_OR_COHORT_ACCEPTANCE" if len(result["checks"])==3 and all(x["status"]=="PASS" for x in result["checks"]) and before==after else "REFUSED_FAIL_FAST_NO_BROAD_RETRY"
 save("failed-capture-only-result.json",result)
 print(json.dumps({"path":str(OUT/"failed-capture-only-result.json"),"sha256":sha256((OUT/"failed-capture-only-result.json").read_bytes()).hexdigest(),"status":result["status"],"source_held":before==after,"checks":[{k:x[k] for k in ("name","status","exception") if k in x} for x in result["checks"]]},ensure_ascii=False))
