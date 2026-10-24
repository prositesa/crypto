"""Finish a read-only H3 source/evidence review. Does not import/run product code."""
import ast
import hashlib
import json
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WT = ROOT/'.claude/worktrees/codex-p4-h3'
E = ROOT/'.cache/continuation-20261024/h3-recovery'
REPORT = E/'kr4-independent-review.json'
v = json.loads((E/'kr4-independent-review.pre-d17.json').read_text(encoding='utf-8'))
expected = {
 'src/trader_domain/risk_evaluate.py':'0183a21fca02328e18e23d17c8c6ac3465aa496b88a145ee7fb47e1d2520ffa8',
 'src/trader_domain/risk_verify.py':'b99b6c22f9693f41f094ff00795c41bdf44619fd93c3c94a5603dfcea7646309',
 'tests/unit/risk/test_hardening_gates.py':'685ec9aa9d5ee69e6f407060c98adc07683ddd1dc496b94974aeefceddf1a3b9'}
sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
assert all(sha(WT/f)==d for f,d in expected.items())
allow = {
 'risk_evaluate.py':{'_scheduled','_GateRun.held_instruments','_GateRun.run','_GateRun.sessions','_EntryCase._risk_fraction'},
 'risk_verify.py':{'_RawGates._instrument','_RawGates._quality','_Check._brake'}}
def functions(tree):
    result = {}
    def walk(nodes, prefix=''):
        for n in nodes:
            if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
                name=prefix+n.name
                if not isinstance(n,ast.ClassDef): result[name]=n
                walk(n.body,name+'.')
    walk(tree.body)
    return result
dump = lambda n: ast.dump(n,include_attributes=False)
proof = {}
for name,allowed in allow.items():
    old=ast.parse((E/'baseline'/name).read_text(encoding='utf-8'))
    new=ast.parse((WT/'src/trader_domain'/name).read_text(encoding='utf-8'))
    a,b=functions(old),functions(new)
    changed={n for n in a.keys()|b.keys() if (dump(a[n]) if n in a else None)!=(dump(b[n]) if n in b else None)}
    assert changed==allowed,(name,changed)
    proof[name]={'exact_changed_function_asts':sorted(changed),'all_other_function_ASTs_identical':True,'unchanged_function_count':len(b)-len(changed)}
    def strip(nodes,prefix=''):
        out=[]
        for n in nodes:
            if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and prefix+n.name in allowed: continue
            if isinstance(n,ast.ClassDef): n.body=strip(n.body,prefix+n.name+'.')
            if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='_ROUND_THE_CLOCK' for t in n.targets): continue
            if isinstance(n,ast.ImportFrom) and n.module=='trader_domain.contract_family': n.names=[q for q in n.names if q.name!='UnderlyingKind']
            if isinstance(n,ast.Expr) and isinstance(n.value,ast.Constant) and isinstance(n.value.value,str) and n.value.value.startswith('The underlyings that trade around the clock'): continue
            out.append(n)
        return out
    old.body=strip(old.body); new.body=strip(new.body)
    assert dump(old)==dump(new)
    proof[name]['entire_module_other_AST_unchanged_except_documented_import_helperconstant']=True
copy=json.loads((E/'baseline/test-copy-receipt.json').read_text(encoding='utf-8'))
oldtests=Path(copy['source'])
assert sha(oldtests)=='d7ef0e9bcec48105c61e46d6aef11ea2ad9fbf51078632cddf7ce1c3be4ea8a3'
a=functions(ast.parse(oldtests.read_text(encoding='utf-8')))
b=functions(ast.parse((WT/'tests/unit/risk/test_hardening_gates.py').read_text(encoding='utf-8')))
modified={n for n in a if dump(a[n])!=dump(b[n])}
assert modified=={'test_a_stale_or_future_spec_refuses','test_a_scheduled_underlying_is_session_gated_whatever_its_family_says'}
assert set(b)-set(a)=={'test_a_scheduled_underlying_keeps_the_session_risk_brake'}
for n in modified:
    old_asserts=[dump(q) for q in ast.walk(a[n]) if isinstance(q,ast.Assert)]
    new_asserts=iter(dump(q) for q in ast.walk(b[n]) if isinstance(q,ast.Assert))
    assert all(any(q==wanted for q in new_asserts) for wanted in old_asserts)
read=lambda p: json.loads((E/p).read_text(encoding='utf-8'))
before=read('d17-both-sides-before-cache/receipt.json')
after=read('d17-both-sides-after-windows/receipt.json')
assert before['counts']=={'PASS':4,'FAIL':8,'ERROR':0,'SKIP':0}
assert after['counts']=={'PASS':12,'FAIL':0,'ERROR':0,'SKIP':0}
assert all(c['result']!='FAIL' or ('Fraction(1, 1) == Fraction(1, 2)' in c.get('failure','') and 'AssertionError' in c.get('failure','')) for c in before['cases'])
assert after['all_owned_bytes_unchanged'] and after['all_production_source_unchanged']
assert after['owned_after']==expected
mut=read('mutations/campaign-r2/result.json')
assert len(mut['mutants'])==7 and mut['baseline_cases']==4 and mut['restored_cases']==4
assert mut['execution_copy_fully_restored'] and mut['active_worktree_all_production_bytes_unchanged']
for m in mut['mutants']:
    assert m['counts']=={'PASS':0,'FAIL':1,'ERROR':0,'SKIP':0} and 'AssertionError' in m['actual_failure']
    assert m['original_sha256']==m['restored_sha256'] and m['source_restored_byte_exact']
    assert m['original_sha256']==expected['src/trader_domain/'+m['file']]
origins=read('d17-both-sides-after-windows/module-origins.json')
loaded={}
for mod in ('trader_domain.risk_evaluate','trader_domain.risk_verify','tests.unit.risk.test_hardening_gates'):
    f=('src/' if mod.startswith('trader_domain.') else '')+mod.replace('.','/')+'.py'
    assert Path(origins[mod]['path'])==WT/f and origins[mod]['sha256']==expected[f]
    loaded[mod]=origins[mod]
assert all(sha(WT/f)==digest for f,digest in v['critical_other_source_files_byte_identical_to_real_baseline'].items())
v.update({
 'status':'INDEPENDENT_H3_REVIEW_CLOSED', 'files_sha256':expected,
 'independent_AST_proof':proof, 'actual_native_consumers_verified':loaded, 'issues':[], 'findings':[],
 'resolved_findings':[{'id':'H3-SESSION-BRAKE','status':'CLOSED',
   'evidence':'before4PASS8actualquantityFAIL -> after12PASS; farqty1resealedontoNear refused; separateL0/verifier reversals killed',
   'resolution':'Native _EntryCase._risk_fraction selects existing session kernel by actual scheduled underlying; independent _Check._brake repeats raw predicate without engine helper import'}],
 'd17_boundary_evidence':{
   'before':before['counts'], 'after':after['counts'],
   'exact_oracles':'Both +/-3600s,1msinside/equality/outside on equity+commodity; Fractionqty1/2 andloss1/20000 inside/equality,qty1 andloss1/10000 outside; realfarapprovalqty1resealedontoNear explicitlyrefused',
   'old_test_assertions_preserved':True,
   'only_old_test_edits':'2raw evaluate_gates assertions added to old held-spec/session cases to kill verifier-masked L0 omissions; one12paramquantity test added',
   'reverse_controls':{'status':mut['status'],'mutants_actual_assertion_fail':7,'errors_or_skips':0,
      'baseline_cases':4,'restored_cases':4,'all_original_restored_bytes_equal':True,'additional_distinct_credit':0,
      'qualification':'Rawgateassertions kill oldL0gate omissions. L0brake mutant kills positive execution contract because verifier refuses unbrakedcandidate; verifierbrake mutant accepts explicitforgedqty1 and is killed. First maskedL0survivor remains historical.'}},
 'pending_native_acceptance':'Parent commits/archives then nativeH3 once; source reviewCLOSED does not claim pendingLinuxGREEN',
 'source_pins_unchanged_during_review':all(sha(WT/f)==d for f,d in expected.items())})
REPORT.write_text(json.dumps(v,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'status':v['status'],'receipt':str(REPORT),'sha256':sha(REPORT),'issues':[],
                  'changed_functions':8,'other_function_ASTs_unchanged':sum(q['unchanged_function_count'] for q in proof.values())}))
