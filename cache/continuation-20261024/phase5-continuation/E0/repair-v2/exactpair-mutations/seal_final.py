"""Final E0 focused/mutation receipts only; no tests or source writes."""
from pathlib import Path
import hashlib
import json

ROOT=Path(r"C:/Users/NSDAA/CRYPTO")
HERE=Path(__file__).resolve().parent
ARCHIVE=ROOT/".cache/continuation-20261024/linux-archives/P5-E0-EXACTPAIR"
WT=ROOT/".claude/worktrees/codex-p5-e0-guardrails"
def sha(raw):
    return hashlib.sha256(raw).hexdigest()
def load(path):
    return json.loads(path.read_bytes())
def pin(path):
    return {"path":str(path),"sha256":sha(path.read_bytes())}
manifest=load(ARCHIVE/"manifest.json")
review_path=HERE/"author-runtime-review.json"
review=load(review_path)
assert review["original_E0_faults"]==5 and review["actual_named_call_assertions"]==7
union=ARCHIVE/"P5-E0-RESTORED-PRIMARY-UNION"
union_result=load(union/"result.json")
union_report=ARCHIVE/"source/.cache/linux-gate/P5-E0-RESTORED-PRIMARY-UNION/run-0001/summary.json"
report=load(union_report)["steps"]["pytest-B"]["report"]
assert union_result["exit"]==0 and union_result["source_unchanged"] and report["outcomes"]=={"passed":8} and not report["failures"] and not report["skips"] and not report["deselected"]
paths=["pyproject.toml","tests/architecture/rules/exec_static.py","tests/architecture/rules/contracts.py","tests/architecture/rules/linter.py","tests/architecture/rules/scope.py","tests/architecture/test_exec_static.py","tests/architecture/test_import_contracts.py","tests/architecture/test_tripwires.py","tests/security/test_write_path_confinement.py","tests/security/test_no_withdraw_path.py","src/trader/adapters/paper/__init__.py"]
pins={rel:manifest["files"][rel] for rel in paths}
for rel,expected in pins.items():
    assert sha((WT/rel).read_bytes())==sha((ARCHIVE/"source"/rel).read_bytes())==expected
receipt={"status":"E0_FOCUSED_NATIVE_AND_FIVE_CAUSAL_MUTANTS_CLOSED_AUTHOR_PROOF_READY_FOR_PEER","source_head":manifest["head"],"source_files":1261,"source_pins":pins,"archive":pin(ARCHIVE/"manifest.json"),"whole_archive_sha256":manifest["archive_sha256"],"current_branch_source_pins_match":True,"functional_impact":pin(HERE/"functional-impact.json"),"mutant_raw_review":pin(review_path),"bundle":pin(HERE/"bundle/bundle.json"),"restored_primary_union":{"result":pin(union/"result.json"),"report":pin(union_report),"raw_log":pin(union/"run.log"),"selection":pin(union/"selection.json"),"process":pin(HERE/"restored-union/process.json"),"passed":8,"failed":0,"errors":0,"skips":0,"source_unchanged":True,"new_unique_credit":0},"functional_result":"Original321PASS/7actualFAIL retained unchanged. Repair selected29=28PASS/1new exact-set FAIL; only that node corrected and native1PASS. All7 original named failing oracles now PASS, original assertion function ASTs exact. Counts overlap; no sum/new whole338 execution claim.","mutations":{"original_faults":5,"native_fresh_groups":5,"baseline_case_executions":8,"mutant_case_executions":8,"actual_primary_call_assertions":7,"restored_case_executions":8,"distinct_primary_nodes":8,"all_full_source_private_restores":True,"strict_classifier_resources_profiles_unchanged":True,"new_H4_own_credit":0},"independent_raw_review_pending":True,"full_E0_final_gate_pending":True,"Phase4_main_prerequisites_pending":True,"formal_E0_acceptance":False,"formal_Phase5_acceptance":False,"no_financial_writes_grants_endpoints_or_dependency_changes":True}
target=HERE/"final-verification.json"
with target.open("xb") as stream:
    stream.write((json.dumps(receipt,indent=2,sort_keys=True)+"\n").encode("ascii"))
print(json.dumps({"path":str(target),"sha256":sha(target.read_bytes()),"status":receipt["status"],"source_head":manifest["head"],"mutants":5,"restored_union_passed":8,"formal_E0_acceptance":False}))
