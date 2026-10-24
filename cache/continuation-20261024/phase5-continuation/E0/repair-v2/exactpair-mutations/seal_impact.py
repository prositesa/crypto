"""Exact named-node disposition of saved E0 functional checks, without collection/reruns."""
from pathlib import Path
import ast
import hashlib
import json

ROOT=Path(r"C:/Users/NSDAA/CRYPTO")
HERE=Path(__file__).resolve().parent
BASE=ROOT/".cache/continuation-20261024/linux-archives"
def sha(raw):
    return hashlib.sha256(raw).hexdigest()
def load(path):
    return json.loads(path.read_bytes())
def pin(path):
    if path.name=="exact-pair-source-review.json":
        path=HERE.parent/"native-repair2"/path.name
    return {"path":str(path),"sha256":sha(path.read_bytes())}
selection_path=HERE.parent/"native-selection-r2.json"
selection=load(selection_path)
selectors=selection["selectors"]
nodes=[]
for selector in selectors:
    if selector.endswith("::test_a_missing_required_or_misspelled_source_still_raises_the_native_error"):
        nodes.extend(selector+"["+value+"]" for value in ["trader.recon","trader.execution.dispatch_typo"])
    elif selector.endswith("::test_phase_5_core_parent_initializers_cannot_import_a_private_face"):
        nodes.extend(selector+"["+value+"]" for value in ["adapters","admin","execution","sys/preflight","sys/marketcheck"])
    else:
        nodes.append(selector)
assert len(nodes)==len(set(nodes))==29
failed="tests/architecture/test_import_contracts.py::test_phase_5_core_parent_initializers_cannot_import_a_private_face[execution]"
old_report=BASE/"P5-E0-048CEF/source/.cache/linux-gate/P5-E0-FOCUSED/run-0001/summary.json"
repair_report=BASE/"P5-E0-REPAIR2/source/.cache/linux-gate/P5-E0-REPAIR-FOCUSED/run-0001/summary.json"
exact_report=BASE/"P5-E0-EXACTPAIR/source/.cache/linux-gate/P5-E0-EXACTPAIR-ONE/run-0001/summary.json"
old=load(old_report)["steps"]["pytest-B"]["report"]
repair=load(repair_report)["steps"]["pytest-B"]["report"]
exact=load(exact_report)["steps"]["pytest-B"]["report"]
assert old["outcomes"]=={"failed":7,"passed":321}
assert repair["outcomes"]=={"failed":1,"passed":28}
assert exact["outcomes"]=={"passed":1}
old_functions=["test_violating_fixture_breaks_exactly_its_contract","test_each_future_dispatch_home_is_actually_guarded_by_the_native_linter","test_phase_5_dispatch_indirect_path_is_not_a_direct_import_loophole"]
def functions(path):
    return {node.name:ast.dump(node,include_attributes=False) for node in ast.parse(path.read_bytes()).body if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef))}
old_fns=functions(BASE/"P5-E0-048CEF/source/tests/architecture/test_import_contracts.py")
new_fns=functions(BASE/"P5-E0-EXACTPAIR/source/tests/architecture/test_import_contracts.py")
assert all(old_fns[name]==new_fns[name] for name in old_functions)
result={"status":"NAMED_FUNCTIONAL_DELTA_CLOSED_WITH_HISTORICAL_PROOFS_RETAINED","source_head":"e1b4e89e7473f73a7b13d713ff74c683528c0412","historical_first_native":{"passed":321,"failed":7,"report":pin(old_report),"disposition":"Preserved original result; not relabeled all-green. No routine replay of321."},"repair_delta":{"report":pin(repair_report),"actual_passed":28,"actual_failed":1,"nodes_by_saved_explicit_selection_and_literal_parameter_domains":nodes,"known_failed_node":failed},"exact_pair_recheck":{"report":pin(exact_report),"actual_passed":1,"node":failed,"source_changed_only":"Expected exact broken set for execution fixture adds pre-existing AR-R-01-ENG alongside TRADEFACE; native policy/source graph unchanged."},"scoped_current_disposition":[{"node":node,"pass_authority":"exact_pair_recheck" if node==failed else "repair_delta_28_passes","new_unique_credit_for_recheck":0} for node in nodes],"original_seven":[{"node":node,"before":"ACTUAL_CALL_ASSERTION_FAIL","after":"PASS_IN_REPAIR_DELTA","assertion_function_AST_unchanged":True} for node in selection["failed_original7"]],"AST_pinned_original_oracle_functions":old_functions,"source_delta_reviews":[pin(HERE.parent/"final-source-review-r2.json"),pin(HERE.parent/"exact-pair-source-review.json")],"selection":pin(selection_path),"anti_double_counting":"321 historical passing cases,28 repaired-selection passes, and1 exact-pair recheck overlap in identity/scope. They are not added as new unique cases or advertised as one fresh full338-case execution. The24 selectors expand to29 distinct scoped cases, with7 original failures now passing and the sole new exact-set failure separately closed. Mutation baselines/restored rechecks are execution evidence, not additional functional-case credit.","impact_limits":["Initial recorder has aggregate PASS count rather than a per-pass node ledger; no invented complete list of321 IDs.","Historical321 are retained with their source/AST impact qualification; only selected real concerns were rerun.","Full authoritative E0 final gate and integrated Phase4/main prerequisites remain mandatory; no full Phase5 acceptance from this delta."]}
target=HERE/"functional-impact.json"
with target.open("xb") as stream:
    stream.write((json.dumps(result,indent=2,sort_keys=True)+"\n").encode("ascii"))
print(json.dumps({"path":str(target),"sha256":sha(target.read_bytes()),"scoped_cases":29,"original_seven_closed":7,"replay_321":False}))
