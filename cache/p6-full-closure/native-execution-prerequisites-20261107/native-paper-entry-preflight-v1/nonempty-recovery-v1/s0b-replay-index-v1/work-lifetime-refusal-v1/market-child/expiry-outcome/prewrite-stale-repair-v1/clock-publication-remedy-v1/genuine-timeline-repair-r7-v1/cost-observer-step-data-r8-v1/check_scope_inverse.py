"""AST and raw-byte source proof only; do not import or execute tests/product."""
from pathlib import Path
import ast
import copy
import difflib
import hashlib
import json
D = Path(__file__).parent
W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_716d3a0b-6d1-1')
logical = 'tests/unit/service/test_native_paper_primary_effect_receiver.py'
old_bytes = (D / 'original_primary_test.py').read_bytes()
new_bytes = (D / 'candidate_primary_test.py').read_bytes()
old = old_bytes.decode('utf-8')
new = new_bytes.decode('utf-8')
sha = lambda value: hashlib.sha256(value).hexdigest()
assert sha(old_bytes) == '227e9346e476a5df78ae7617752897dadaaea170455904b066f98d5017dcfeba'
assert sha(new_bytes) == 'ce46626ff7e8141c2edcbd661306631716517cb671b8b560149e73c7e98045d8'
old_tree, new_tree = ast.parse(old), ast.parse(new)
compile(new_tree, '<R8-candidate-compile-NOT-EXECUTED>', 'exec')
old_nodes = {n.name:n for n in old_tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
new_nodes = {n.name:n for n in new_tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
functional = ['test_genuine_prewrite_metadata_stale_has_no_full_retires_and_recollects_current_decision', 'test_genuine_stale_refusal_matrix_retires_without_recollection']
helper_name = '_observe_original_decision_step'
driver_name = '_one_original_decision_commit'
assert set(new_nodes) - set(old_nodes) == {helper_name}
assert not set(old_nodes) - set(new_nodes)
changed = [n for n in old_nodes if ast.dump(old_nodes[n],include_attributes=False)!=ast.dump(new_nodes[n],include_attributes=False)]
assert set(changed) == {*functional,driver_name}
helper = new_nodes[helper_name]
for node in ast.walk(helper):
    assert not isinstance(node,(ast.Await,ast.Yield,ast.YieldFrom,ast.Raise,ast.Assert))
    if isinstance(node,ast.Call):
        name = ast.unparse(node.func)
        assert name in {'type','len','any','tuple','sys.stdout.write','json.dumps'}, name
assert all(isinstance(h.type,ast.Name) and h.type.id=='Exception' for n in ast.walk(helper) if isinstance(n,ast.Try) for h in n.handlers)
helper_text = ast.unparse(helper)
assert all(repr(label) in helper_text for label in ['UNIT','PLAIN','RETRY','UNKNOWN'])
assert 'len(reasons) > 32' in helper_text and 'len(code.value) > 64' in helper_text and 'len(verdict.decision.value) > 64' in helper_text
assert 'type(code) is not RiskCode' in helper_text and 'type(verdict.decision) is not VerdictDecision' in helper_text
assert all(x in helper_text for x in ['approval_present','protection_approval_present','data_unknown'])
assert not any(x in helper_text for x in ['repr(', 'model_dump(', 'monotonic_ns(', 'now_utc_ns(', '_capture_root('])
# Reverse the exact source-only additions, including any formatter wrapping of calls.
s = new
starts=[0]
for line in s.splitlines(keepends=True): starts.append(starts[-1]+len(line))
following = next(n for n in new_tree.body if isinstance(n,ast.AsyncFunctionDef) and n.name==driver_name)
s = s[:starts[helper.lineno-1]] + s[starts[following.lineno-1]:]
call_line = '        _observe_original_decision_step(step)\n'
assert s.count(call_line)==1
s=s.replace(call_line,'',1)
for line in ['from trader_domain.risk_codes import RiskCode\n','from trader_domain.risk_verdict import VerdictDecision\n','    from trader_domain.risk_ports import GateAnswer\n']:
    assert s.count(line)==1
    s=s.replace(line,'',1)
tree=ast.parse(s)
starts=[0]
for line in s.splitlines(keepends=True): starts.append(starts[-1]+len(line))
edits=[]
for node in tree.body:
    if isinstance(node,ast.FunctionDef) and node.name in functional:
        calls=[c for c in ast.walk(node) if isinstance(c,ast.Call) and isinstance(c.func,ast.Attribute) and isinstance(c.func.value,ast.Name) and c.func.value.id=='system_cases' and c.func.attr=='_actual_setting_chain']
        assert len(calls)==1
        call=calls[0]
        assert len(call.keywords)==1 and call.keywords[0].arg=='observe_cost' and isinstance(call.keywords[0].value,ast.Constant) and call.keywords[0].value.value is False
        old_calls=[c for c in ast.walk(old_nodes[node.name]) if isinstance(c,ast.Call) and isinstance(c.func,ast.Attribute) and isinstance(c.func.value,ast.Name) and c.func.value.id=='system_cases' and c.func.attr=='_actual_setting_chain']
        assert len(old_calls)==1 and not old_calls[0].keywords
        edits.append((starts[call.lineno-1]+call.col_offset,starts[call.end_lineno-1]+call.end_col_offset,ast.get_source_segment(old,old_calls[0])))
assert len(edits)==2
for start,end,source in sorted(edits,reverse=True): s=s[:start]+source+s[end:]
assert s.encode('utf-8')==old_bytes
assert ast.dump(ast.parse(s),include_attributes=False)==ast.dump(old_tree,include_attributes=False)
# Driver projection proves every prior failure/assertion and original one-decide/commit is exact.
projected=copy.deepcopy(new_nodes[driver_name])
class RemoveDiagnostic(ast.NodeTransformer):
    def visit_Expr(self,node):
        if isinstance(node.value,ast.Call) and isinstance(node.value.func,ast.Name) and node.value.func.id==helper_name:
            assert ast.unparse(node.value)=='_observe_original_decision_step(step)'
            return None
        return self.generic_visit(node)
projected=RemoveDiagnostic().visit(projected)
assert ast.dump(projected,include_attributes=False)==ast.dump(old_nodes[driver_name],include_attributes=False)
original_helpers=json.loads((D.parent/'SOURCE_SCOPE_AND_COVERAGE_PROOF.json').read_text(encoding='utf-8'))['original_negative_helper_bodies_unchanged']
for name in original_helpers:
    assert ast.dump(old_nodes[name],include_attributes=False)==ast.dump(new_nodes[name],include_attributes=False)
# All six node IDs and literal parametrize payloads remain exact, no testcase parameter added.
selectors=[]
for name in functional:
    node=new_nodes[name]
    assert ast.dump(old_nodes[name].decorator_list[0],include_attributes=False)==ast.dump(node.decorator_list[0],include_attributes=False)
    call=node.decorator_list[0]
    assert ast.literal_eval(call.args[0])=='metadata_change'
    modes=ast.literal_eval(call.args[1]);assert modes==['quality','probe','invalidate']
    selectors += [logical+'::'+name+'['+mode+']' for mode in modes]
for node in ast.walk(new_tree):
    if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=='parametrize' and node.args:
        try: names=ast.literal_eval(node.args[0])
        except (ValueError,TypeError): continue
        if isinstance(names,str): assert 'request' not in [x.strip() for x in names.split(',')]
# The defining imports used by the diagnostic are the same original domain classes
# imported by RiskEngine; the GateAnswer local annotation is type-only.
engine=(W/'src/trader/risk/engine.py').read_text(encoding='utf-8')
engine_tree=ast.parse(engine)
imports={(n.module,a.name) for n in engine_tree.body if isinstance(n,ast.ImportFrom) for a in n.names}
assert ('trader_domain.risk_codes','RiskCode') in imports
assert ('trader_domain.risk_verdict','VerdictDecision') in imports
old_mypy=(D/'REVIEWED_MYPY1_candidate.py').read_text(encoding='utf-8')
typed=new
for line in ['from trader_domain.risk_codes import RiskCode\n','from trader_domain.risk_verdict import VerdictDecision\n','    from trader_domain.risk_ports import GateAnswer\n']: typed=typed.replace(line,'',1)
typed=typed.replace('answer: GateAnswer | None','answer: risk_engine.GateAnswer | None',1).replace('type(verdict.decision) is not VerdictDecision','type(verdict.decision) is not risk_engine.VerdictDecision',1).replace('type(code) is not RiskCode','type(code) is not risk_engine.RiskCode',1)
assert typed==old_mypy
assert (D/'candidate_primary_test.py').read_bytes()==new_bytes
proof={'status':'PASS_EXACT_SCOPE_RAW_AST_INVERSE_AND_OLD_ORACLES_RUNTIME_UNRUN','original_sha256':sha(old_bytes),'candidate_sha256':sha(new_bytes),'whole_raw_inverse_exact':True,'whole_AST_inverse_exact':True,'only_changed_old_defs':changed,'only_added_def':helper_name,'only_new_imports':['RiskCode defining enum','VerdictDecision defining enum','GateAnswer TYPE_CHECKING annotation'],'all_original_negative_helpers_exact':original_helpers,'original_driver_all_assertions_failures_one_decide_sameTask_commit_Stale_exact':True,'fast_and_negative_test_oracles_exact_except_two_fixture_kwargs':True,'HTTP5_and_mask_error_retirement_source':'UNCHANGED; original optional-cost False plumbing','bounded_diagnostic':{'kinds':['UNIT','PLAIN','RETRY','UNKNOWN'],'max_reason_codes':32,'max_enum_value_chars':64,'fields':'enum decision/reasons and approval-presence only','diagnostic_error':'unknown DATA or return only; prior scenario behavior preserved','authority':'NONE','no_input_repr_amount_clock_await_or_retry':True},'canonical_typing_delta_inverse_exact_to_MYPY1_source':True,'selectors':selectors,'no_reserved_request':True,'compile':'PASS_NOT_EXECUTED','runtime':'UNRUN'}
(D/'SOURCE_SCOPE_INVERSE_PROOF.json').write_bytes((json.dumps(proof,indent=2)+'\n').encode('utf-8'))
patch=''.join(difflib.unified_diff(old.splitlines(keepends=True),new.splitlines(keepends=True),fromfile='a/'+logical,tofile='b/'+logical))
(D/'R8_COST_AND_STEP_DATA_ONLY.patch').write_bytes(patch.encode('utf-8'))
print(json.dumps({'proof_sha256':sha((D/'SOURCE_SCOPE_INVERSE_PROOF.json').read_bytes()),'patch_sha256':sha((D/'R8_COST_AND_STEP_DATA_ONLY.patch').read_bytes()),'candidate_sha256':sha(new_bytes),'selectors':len(selectors)}))
