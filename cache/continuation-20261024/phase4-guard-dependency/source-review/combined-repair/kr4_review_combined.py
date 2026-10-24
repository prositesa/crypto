"""Independent static combined-repair review; no producer imports/tests/mutants."""
import ast
import difflib
import hashlib
import json
from pathlib import Path

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[4]
WT = ROOT/'.claude/worktrees/codex-phase4-integration'
OLD = ROOT/'.cache/si-impl/SI1/candidate/tree'


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def pin(path):
    return {'path':str(path),'sha256':sha(path.read_bytes())}


def load(path):
    return json.loads(path.read_bytes())


def top(text):
    return {item.name:item for item in ast.parse(text).body if isinstance(item,(ast.FunctionDef,ast.ClassDef))}


def dump(node):
    return ast.dump(node,include_attributes=False)


review_path=OUT/'review.json'
review_pin=pin(review_path)
review=load(review_path)
patch=OUT/'combined-minimal-repair.patch'
assert sha(patch.read_bytes())==review['patch_sha256']
changes={}
full_patch=''
for name in ('money','accounting','cover','rules'):
    rel=f'src/trader_safebox/guard/{name}.py'
    info=review['changes'][rel]
    previous=(WT/rel).read_bytes()
    proposed=(OUT/Path(rel).name).read_bytes()
    assert sha(previous)==info['old_sha256']
    assert (OLD/rel).read_bytes()==previous
    assert sha(proposed)==info['proposed_LF_sha256']
    old_text,new_text=previous.decode(),proposed.decode()
    old,new=top(old_text),top(new_text)
    changed=sorted(name for name in old.keys()|new.keys() if name not in old or name not in new or dump(old[name])!=dump(new[name]))
    assert changed==info['changed_top_names'],(rel,changed)
    stable=[name for name in old if name not in changed]
    assert all(dump(old[name])==dump(new[name]) for name in stable)
    old_nonimport=[dump(item) for item in ast.parse(old_text).body if not isinstance(item,(ast.Import,ast.ImportFrom,ast.FunctionDef,ast.ClassDef))]
    new_nonimport=[dump(item) for item in ast.parse(new_text).body if not isinstance(item,(ast.Import,ast.ImportFrom,ast.FunctionDef,ast.ClassDef))]
    assert old_nonimport==new_nonimport
    imports=[ast.get_source_segment(new_text,item) for item in ast.parse(new_text).body if isinstance(item,(ast.Import,ast.ImportFrom))]
    full_patch+=''.join(difflib.unified_diff(old_text.splitlines(True),new_text.splitlines(True),fromfile='a/'+rel,tofile='b/'+rel))
    changes[rel]={'original_sha256':sha(previous),'proposed_sha256':sha(proposed),'changed_top_names':changed,
                  'unchanged_top_names':stable,'all_original_constants_and_other_nonimport_module_nodes_AST_exact':True,
                  'proposed_imports':imports}
assert full_patch==patch.read_text(encoding='utf-8')
money_old=top((WT/'src/trader_safebox/guard/money.py').read_text())
money_new=top((OUT/'money.py').read_text())
assert dump(money_old['up'])==dump(money_new['up']) and dump(money_old['down'])==dump(money_new['down'])
account_old=top((WT/'src/trader_safebox/guard/accounting.py').read_text())
account_new=top((OUT/'accounting.py').read_text())
assert dump(account_old['guard_leverage_bound'].args)==dump(account_new['guard_leverage_bound'].args)
unchanged_paths=['src/trader_safebox/guard/'+name+'.py' for name in ('nav','latches','staleness','steps','__init__')]
unchanged_paths+=['src/trader_safebox/data/ceilings.default.json','src/trader_safebox/data/ladders.json','tests/safebox/frozen/test_guard_properties.py']
unchanged={}
for rel in unchanged_paths:
    assert (WT/rel).read_bytes()==(OLD/rel).read_bytes()
    unchanged[rel]=sha((WT/rel).read_bytes())
assert unchanged['tests/safebox/frozen/test_guard_properties.py']=='75f67054557647ea64bc02f8f0538d6db7838066b0072f8fdb958bf74ba50dd9'
original_tests=top((OLD/'tests/safebox/test_guard_rules.py').read_text())
current_tests=top((WT/'tests/safebox/test_guard_rules.py').read_text())
assert len(original_tests)==121
assert all(name in current_tests and dump(item)==dump(current_tests[name]) for name,item in original_tests.items())


def test_inventory(path):
    text=path.read_text(encoding='utf-8')
    rows=[]
    for item in ast.parse(text).body:
        if not isinstance(item,ast.FunctionDef) or not item.name.startswith('test_'):
            continue
        count=1
        for decorator in item.decorator_list:
            if isinstance(decorator,ast.Call) and isinstance(decorator.func,ast.Attribute) and decorator.func.attr=='parametrize':
                assert isinstance(decorator.args[1],(ast.List,ast.Tuple))
                count*=len(decorator.args[1].elts)
        rows.append({'name':item.name,'cases':count,'assertions':[ast.get_source_segment(text,node) for node in ast.walk(item) if isinstance(node,ast.Assert)]})
    return {'artifact':pin(path),'functions':rows,'cases':sum(row['cases'] for row in rows)}


fragments=[test_inventory(OUT.parent/(name+'/tests-additive.py')) for name in
    ('amend-proposal','kraken-tier-proposal','precision-proposal','leverage-precision-proposal','pool-pnl-precision-proposal','trim-precision-proposal','protection-price-precision-proposal')]
assert sum(item['cases'] for item in fragments)==32
helper=test_inventory(OUT/'helper-tests-after-red.py')
assert helper['cases']==12
cancel_control=test_inventory(OUT/'cancel-sentinel-controls.py')
assert cancel_control['cases']==2
rule_text=(OUT/'rules.py').read_text()
rule_nodes=top(rule_text)
check=ast.get_source_segment(rule_text,rule_nodes['check'])
amend=ast.get_source_segment(rule_text,rule_nodes['_amend_effect'])
assert 'not is_cancel_sentinel(order)' in amend
assert 'is_cancel_sentinel' not in check
plan=ROOT/'.cache/si-design/PLAN.md'
plan_lines=plan.read_text(encoding='utf-8').splitlines()
issue={
    'id':'CANCEL_SENTINEL_AMEND_ROUTE_REGRESSION','priority':2,
    'path':'src/trader_safebox/guard/rules.py','function':'check','line':rule_nodes['check'].lineno,
    'status':'OPEN_PENDING_NARROW_ROUTE_REFINEMENT_AND_CAUSAL_SOURCE_CONTROL',
    'valid_input':'Existing open position with one valid cover target; an AMEND of that target whose conditional.trigger is Decimal(0) or None, reduce_only=False, whole=False, quantity1. Conditional constructor admits it and is_cancel_sentinel defines both as cancellation regardless flags.',
    'trace':['_amend_effect skips the new nonreduce-entry branch for is_cancel_sentinel, then loss of cover makes the cancellation RISK_INCREASING as required.',
             'check entry dispatch tests not(reduce_only or whole) without excluding the sentinel, so this valid cancellation enters _entry_checks.',
             '_g4_shape categorically refuses every AMEND carrying a conditional as FORM, bypassing original legitimate _loosening_checks/G14 cancellation route.'],
    'minimal_refinement':'In check entry routing, require not is_cancel_sentinel(request.conditional) before treating a nonreducing conditional AMEND as an entry. Keep the same predicate as _amend_effect; do not change classification or protection budget rules.',
    'causal_controls':cancel_control,
    'independent_budget':'Original g.held/g.venue: before risk=1+(.0006+.002)*99=1.2574, after uncovered isolated margin10+liquidation fee.06=10.06; daily20/drawdown30/total80 admit original native G14 path. Direct Action.CANCEL remains the native positive comparator.',
    'forecast_not_execution':'Original source expected2PASS, proposed combined-v1 expected2FORM assertion failures, refined-v2 expected2PASS. No run/RED proof asserted by reviewer.',
    'old_patch_preserved':True,
}
evaluations=[
 {'id':'AMEND_EFFECT_AND_ROUTE','status':'INTENDED_ENTRY_BYPASS_FIXED_BUT_REFINEMENT_REQUIRED','basis':'Three-site classifier/entry routing/G4 form change blocks conditional entries with or without ordinary LIMIT fields and no envelope; 11 proposed native API cases meaningful. Separate zero/None G14 regression above remains open.'},
 {'id':'KRAKEN_APPLICABLE_IM','status':'SOURCE_FIX_COHERENT','basis':'Entry reads exact post-order tier_size/tier_at, refuses absent selected IM, retains tier0 flat SETTING path; 0.9/1 and missing selectedIM controls isolate L30 versus max20 despite buffer37.'},
 {'id':'COIN_LOW','status':'SOURCE_FIX_COHERENT','basis':'Return validated exact minimum input Decimal; no up34 price that can exceed index and erase K. No-longNone and equal-indexzero positive controls retained.'},
 {'id':'SHORT_W','status':'SOURCE_FIX_COHERENT','basis':'Original declared Decimal stop enters existing positive()/Fraction w_exact_legs without down34; final monetary loss still rounds up34. 35/40digit boundary rejection plus halfsize PASS avoids rejecting precision wholesale.'},
 {'id':'LEVERAGE_TIER_PRECISION','status':'SOURCE_FIX_COHERENT','basis':'Exact Fraction average/quantity/stop reach private tier kernel; public Decimal-only wrapper and validation preserved. Exact tier crossing selects higher MMR, while within-buffer d still rounds conservatively outward34.'},
 {'id':'POOL_U_DIRECTION','status':'SOURCE_FIX_COHERENT','basis':'Finite Decimal margin-wallet difference is terminating; exact conversion avoids rounding negative U down before max(0,L+min(0,U)). Final adverse amount remains up34. Tests use independent consistent single-position subset fall, not an unsupported unsafe-approval claim.'},
 {'id':'TRIM_RETURN_ACTION','status':'SOURCE_FIX_COHERENT','basis':'Chosen smallest cut is an integer multiple of finiteDecimal step, or the finiteDecimal held amount. It terminates exactly; output equals quantity used for internal fit instead of down34 off-step under-trim. Independent returned action cost/funding assertions meaningful.'},
 {'id':'B4_RETURN_PRICE','status':'SOURCE_FIX_COHERENT','basis':'Integer tick multiple is terminating; exact conversion preserves actual toward-entry selected price and on-grid property, rather than down34 erasing buffer.'},
 {'id':'SHORT_WHOLE_PRICE','status':'SOURCE_FIX_COHERENT','basis':'Actual validated stop trigger Decimal is terminating; exact cover probe/return preserves short cover and monotone S*. Conservative prior false rejection is not relabelled unsafe approval.'},
]
receipt={
 'status':'INDEPENDENT_SOURCE_REVIEW_ONE_CONCRETE_CANCEL_ROUTE_REGRESSION_OPEN',
 'proposal_review':review_pin,'patch':pin(patch),'changes':changes,'all9_finding_evaluations':evaluations,'issues':[issue],
 'exact_decimal_proof':'For reduced denominator2^a*5^b, k=max(a,b); coefficient abs(n)*2^(k-a)*5^(k-b), exponent-k represents n/d exactly. All arithmetic is integer/Fraction and Decimal tuple construction does not read ambient precision/rounding/Inexact traps. Native Fraction only; residual prime denominator refused. Up/down money contexts and precision34 unchanged.',
 'exact_decimal_actual_call_domains':'Stops/triggers and pool differences are finiteDecimally terminating; B4 emits integer*tick and B3 emits integer*step or original held quantity. Rational ADD average can be nonterminating and correctly remains Fraction in private G7 kernel rather than being passed to exact_decimal.',
 'public_guard_leverage_bound_signature_AST_exact':True,'monetary_up_down_AST_exact':True,
 'all_other_top_function_class_ASTs_and_module_constants_exact':True,'unchanged_original_paths':unchanged,
 'all_original121_ordinary_function_class_ASTs_preserved':True,
 'regression_test_design':{'source_first_32':fragments,'new_helper_after_red_only_12':helper,'additional_positive_cancel_controls_2':cancel_control,
   'policy':'No missing-helper import during original32 pre-fix baseline. Helper12 belongs only after source helper is introduced. New2 cancellation preservation controls use existing APIs and may join a not-yet-started baseline without replay; root owns sequencing. No runtime results claimed here.'},
 'plan_cancel_authority':{**pin(plan),'first_line':596,'last_line':607,'lines':plan_lines[595:607]},
 'no_relaxed_default_limit_wire_bound_gate_resource_ledger_policy':True,
 'tracked_edits':0,'producer_imports':0,'tests_or_mutants_or_native_runs':0,'acceptance_credit':0,
 'next':'Preserve v1 proposal; author prepares separate v2 route refinement. Root establishes honest original RED, validates only required new preservation controls/affected repaired cases and static checks; independent review of refined hunk before acceptance.',
 'generator_sha256':sha(Path(__file__).read_bytes()),
}
assert pin(review_path)==review_pin and sha(patch.read_bytes())==review['patch_sha256']
target=OUT/'kr4-independent-review.json'
with target.open('xb') as stream:
    stream.write((json.dumps(receipt,indent=2,sort_keys=True,ensure_ascii=True)+'\n').encode('ascii'))
print(json.dumps({'status':receipt['status'],'receipt_sha256':sha(target.read_bytes()),'new_cancel_control_sha256':sha((OUT/'cancel-sentinel-controls.py').read_bytes())}))
