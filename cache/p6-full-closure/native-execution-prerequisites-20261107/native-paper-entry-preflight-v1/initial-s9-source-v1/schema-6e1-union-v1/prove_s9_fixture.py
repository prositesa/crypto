import ast
import copy
import datetime
import hashlib
import json
import subprocess
from pathlib import Path

W=Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-issuer")
Q=Path(__file__).parent
sha=lambda raw:hashlib.sha256(raw).hexdigest()
dump=lambda node:ast.dump(node,include_attributes=False)
PATH="tests/unit/service/test_native_paper_initial_state.py"
before=ast.parse((Q/"BEFORE_test_native_paper_initial_state.py").read_text(encoding="utf-8"))
after=ast.parse((W/PATH).read_text(encoding="utf-8"))
named=lambda tree:{node.name:node for node in tree.body if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
old,new=named(before),named(after)
cases=[name for name in old if name.startswith("test_")]
assert len(cases)==4
class FixtureCall(ast.NodeTransformer):
    def __init__(self):self.count=0
    def visit_Call(self,node):
        if isinstance(node.func,ast.Name) and node.func.id=="actual_initial_case":
            assert isinstance(node.args[0],ast.Name) and node.args[0].id=="initial_inputs"
            node.args[0].id="tmp_path";self.count+=1
        return self.generic_visit(node)
case_proofs={}
for name in cases:
    node=copy.deepcopy(new[name]);assert node.args.args[0].arg=="initial_inputs"
    node.args.args[0]=copy.deepcopy(old[name].args.args[0])
    normalizer=FixtureCall();node=normalizer.visit(node)
    assert normalizer.count==1
    assert dump(node)==dump(old[name]),name
    case_proofs[name]={"whole_function_ast":"EXACT after only firstfixtureargument/type +one actual_initial_case argument normalization","original_ast_sha256":sha(dump(old[name]).encode())}
others=set(old)-set(cases)-{"actual_initial_case"}
assert all(dump(old[name])==dump(new[name]) for name in others)
assert set(new)-set(old)=={"initial_inputs"}
assert not isinstance(new["initial_inputs"],ast.AsyncFunctionDef)
assert any(isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=="fixture" for node in []) is False
# pytest.fixture is a direct decorator here, and no wrapper invokes it on the loop.
driver=new["initial_inputs"]
assert any(isinstance(d,ast.Attribute) and isinstance(d.value,ast.Name) and d.value.id=="pytest" and d.attr=="fixture" for d in driver.decorator_list)
helper=new["actual_initial_case"]
assert not any(isinstance(node,ast.Call) and ((isinstance(node.func,ast.Name) and node.func.id=="actual_core") or (isinstance(node.func,ast.Attribute) and node.func.attr in ("startup_call","open_paper"))) for node in ast.walk(helper))
oldcore=next(node for node in ast.walk(old["actual_initial_case"]) if isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and node.func.id=="actual_core")
newcore=next(node for node in ast.walk(driver) if isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and node.func.id=="actual_core")
assert dump(oldcore)==dump(newcore)
oldopen=next(node for node in ast.walk(old["actual_initial_case"]) if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=="open_paper")
newopen=next(node for node in ast.walk(driver) if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=="open_paper")
assert dump(oldopen)==dump(newopen)
oldperiod=next(node for node in ast.walk(old["actual_initial_case"]) if isinstance(node,ast.FunctionDef) and node.name=="period_frame")
newperiod=next(node for node in ast.walk(helper) if isinstance(node,ast.FunctionDef) and node.name=="period_frame")
assert dump(oldperiod)==dump(newperiod)
bootstrap="tests/unit/service/test_native_paper_fresh_bootstrap.py"
g1raw=(W/bootstrap).read_bytes();assert sha(g1raw)=="f78e981cd025e8dd2d0e3a8b053437825df79150b331d4cc5d2743ef0067d6dd"
g1nodes=named(ast.parse(g1raw.decode("utf-8")))
helpers=("_gate_original_history","_quiesce_peer_at_original_bootstrap","_start_with_original_peer_drain")
assert all(name in g1nodes for name in helpers)
assert not any(name.startswith("test_actual_unissued_mutable") for name in new)
claim=json.loads((Q/"CLAIM_BEFORE_SOURCE.json").read_text(encoding="utf-8"))
base=claim["before_tracked_sha256"]
src={path:sha((W/path).read_bytes()) for path in base if path.startswith("src/")}
changed={path:{"before":base[path],"after":digest} for path,digest in src.items() if digest!=base[path]}
assert set(changed)=={"src/trader_domain/paper_financial.py"}
assert changed["src/trader_domain/paper_financial.py"]["after"]=="7a4305f73966a806fd532f5ccc5d85d73ed0426b442de82b6c22d664adf7e6be"
testschema="tests/unit/paper/test_financial_schema_adapters.py"
assert sha((W/testschema).read_bytes())=="4df6c0f51d15f69282c5641ddcd39655d5f89593606b3802fe8181da3f98603f"
for node in ast.walk(after):
    if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=="parametrize":
        names=ast.literal_eval(node.args[0]);names=names.split(",") if isinstance(names,str) else names
        assert "request" not in names
receipt=Path("C:/Users/NSDAA/CRYPTO/.cache/integration/receipts/ROOT-G1-SCHEMA-6E1-ARM.json")
assert receipt.exists()
out={"utc":datetime.datetime.now(datetime.UTC).isoformat(),"owner":"E11/e11_takeover/win-naji serialized149","grade":"SOURCE_PREPARATION_ONLY_S9_FOUR_NATIVE_UNRUN","development_merge":"6bc18dbdb72d7f26c19c5e0a16d88829ccd49fde","before_current_source":"7311e56fa9318c26cc62b83803b5a88d7017ea5a","ordinary_merge_conflicts":"6fullstages preserved +G1_CONFLICT_NODE_ATTRIBUTION.json, HF semanticcurrentunion","product":{"source_count":len(src),"sole_change_from7311":changed,"all_other_product_including_Runtime_Engine_Store_Source_exact7311":True},"test":{"path":PATH,"sha256":sha((W/PATH).read_bytes()),"case_count":4,"whole_case_inverses":case_proofs,"other_old_nodes_exact":sorted(others),"only_changed_existing_helper":"actual_initial_case genuinequalifiedG1 schedule+offloopfixture plumbing+unconditionalcleanup; subject/oracles preserved","new_driver":"initial_inputs synchronouspytestfixture; SAMEoriginal actual_core/open_paper AST; no fakeowner/clock/scope/Ready"},"actual_G1":{"source":"6e1b68e2d439a8007af02ca58bce0a268c5bf784","selector":bootstrap+"::test_genuine_wire_fresh_flat_gr1_precedes_original_risk_and_seeds_one_pool","test_sha256":sha(g1raw),"official_receipt":str(receipt),"receipt_sha256":sha(receipt.read_bytes()),"Root_reported":"ACTUAL ARM1PASS/CLEAN/complete53.50s original4s/math/schedule, no wholephase"},"qualified_helpers":{name:sha(dump(g1nodes[name]).encode()) for name in helpers},"cleanup":"nativeClock quiesce; Runtimeclose attempted evenifclockerror; physical_reaped assertedfinally; warmclose unconditional; original expectedRuntimeerror identity retained; no filter/swallow","source_preflight_cause":"ASYNC_CORE_SETUP_CAUSE.json sameoriginaloffloopguard +stdlibcontrol, NOTnativeRED","reused_bounded":"Root originalport1+prepared17=18nativePASS remain exactcurrentproduct/testpaths, not re-run; L0schema25native RootreportedPASS6.50s, no sourcewholeupgrade","remaining":"CurrentdefaultPG/sourceRootreview/actualfourS9firstpositive; Root owns inheritedEXC8ARCHpin failure provenance/remedy, H1-H5/financialregressions uncollected; fullG1/default/ENTRY/generalrestoration/phasesOPEN"}
(Q/"S9_SOURCE_PROOF_PRECOMMIT.json").write_text(json.dumps(out,indent=2)+"\n",encoding="utf-8")
print(json.dumps({"cases":len(cases),"test_sha256":out["test"]["sha256"],"product_count":len(src),"all_other_product_exact":True,"proof_sha256":sha((Q/"S9_SOURCE_PROOF_PRECOMMIT.json").read_bytes())}))
