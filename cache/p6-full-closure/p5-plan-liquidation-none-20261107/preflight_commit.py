from pathlib import Path
import ast
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO');Q=Path(__file__).resolve().parent;WORK=ROOT/'.claude/worktrees/p5-plan-liquidation-none'
BASE='473c339ae264ecdeb2cc0fa1dc84aa4d653ebcdc'
FILES=['src/trader_domain/exec_plan.py','tests/unit/execution/test_plan.py']
def git(*args):return subprocess.check_output(['git',*args],cwd=WORK,encoding='utf-8').rstrip('\r\n')
assert git('rev-parse','HEAD')=='0fa29322dcf8f71b6f305495ea5860f64b11b6a5'
assert set(git('diff','--name-only').splitlines())==set(FILES)
proof={'status':'SOURCE_CONTRACT_PREFLIGHT_PASS_NATIVE_UNRUN','base':BASE,'files':{},'function_moves':False,'phase_accepted':False}
for name in FILES:
    original=ast.parse(git('show',BASE+':'+name),filename=name)
    current=ast.parse((WORK/name).read_text(encoding='utf-8'),filename=name)
    named=lambda tree:{n.name:ast.dump(n,include_attributes=False) for n in tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
    before,after=named(original),named(current)
    changed=[n for n,v in before.items() if after.get(n)!=v]
    assert set(changed)<=({'PlanFacts','_facts','_entry_stop'} if name==FILES[0] else set()),(name,changed)
    for call in ast.walk(current):
        if isinstance(call,ast.Call) and isinstance(call.func,ast.Attribute) and call.func.attr=='parametrize':
            value=call.args[0]
            if isinstance(value,ast.Constant) and isinstance(value.value,str):assert 'request' not in [v.strip() for v in value.value.split(',')]
            elif isinstance(value,(ast.Tuple,ast.List)):assert all(not isinstance(v,ast.Constant) or v.value!='request' for v in value.elts)
    proof['files'][name]={'sha256':hashlib.sha256((WORK/name).read_bytes()).hexdigest(),'changed_original_nodes':changed,'added_named_nodes':sorted(set(after)-set(before)),'original_node_count':len(before)}
test_tree=ast.parse((WORK/FILES[1]).read_text(encoding='utf-8'))
new_functions=proof['files'][FILES[1]]['added_named_nodes']
assert len(new_functions)==5
assert 'test_known_no_liquidation_root_keeps_the_original_risk_math_status' in new_functions
assert 'test_old_serialized_facts_keep_missing_status_unavailable' in new_functions
minimum=sum(isinstance(n,ast.FunctionDef) and n.name.startswith('test_') for n in test_tree.body)
proof.update(selectors=[FILES[1]],minimum_test_functions=minimum,new_literal_cases=16,
 constructor_trace='Original one_tier(rate) -> original liquidation_price exact signature/model/direction/contracts/wallet/tick, no source import on host. Real pure estimate NONE is used as DATA only. Native authority remains independent. Original sided/approval/facts model constructors reused; no dict InstrumentKey reconstruction.',
 native_status_rule='None price is not mapped to NONE by producer. Original status requires anchored replay/estimator lineage or exhaustive approved-path proof. No zero/infinity/new approval. All old known-price and unknown-None calls preserve prior meaning.',
 literal_hardening_anchor_search='No literal affected liquidation condition or E2 stop error in original H1-H5 source/rows; unchanged. Recheck current affected source inputs before later integration gate.',
 static='Ruff/format/strict mypy2 GREEN',
 pre_native_typing_correction='First mypy identified the intentional malformed-status DATA test passed object to typed replace. Added explicit cast ONLY around the same negative payload; no product or assertion change. No native launched on that draft.')
(Q/'SOURCE_PREFLIGHT.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
(Q/'SELECTORS.txt').write_text(FILES[1]+'\n',encoding='utf-8')
(Q/'PRE_NATIVE_NEGATIVE_FIXTURE_TYPING.json').write_text(json.dumps({'native_run':False,'result':'MYPY_ARG_TYPE_IN_NEW_NEGATIVE_DATA_CASE','message':'liquidation_status object expected LiquidationStatus|None','correction':'Explicit typing.cast marks intentional malformed DATA; payload/assertions unchanged. Current strict2 GREEN.'},indent=2)+'\n',encoding='utf-8')
status=('Root implemented the two-file pure E2 distinction on codex/p5-plan-liquidation-none. PlanFacts now has optional original LiquidationStatus metadata. Missing status remains unavailable; explicit PRICE requires positive finite price and NONE requires absent price. Invalid types, IMMEDIATE/CALC_FAILURE and contradictions refuse. All original stop side/mark/finite bounds remain. No native producer, Gate wire, approval, risk formula or limit changed. Ruff/format/mypy2 GREEN. Every original named test node is AST exact; five new functions cover16 literal cases, including original pure risk math NONE and legacy JSON omission. A deliberate malformed negative DATA case needed an explicit type cast before native; retained in the preflight record, no native on the draft. Evidence .cache/p6-full-closure/p5-plan-liquidation-none-20261107/SOURCE_PREFLIGHT.json. Next: frozen whole affected original planning module, independent P6 review, then UID source-bound native status consumer. Native/current default/phase acceptance remains open.')
p=WORK/'docs/HANDOFF.md';prior=p.read_text(encoding='utf-8');lines=prior.splitlines()
for prefix,value in [('- **P5 E2 no-liquidation planning input CURRENT:','- **P5 E2 no-liquidation planning input CURRENT:** '+status),('| P5 E2 no-liquidation planning input |','| P5 E2 no-liquidation planning input | Root author / P6 review / UID actual producer | '+status+' |')]:
    ids=[i for i,l in enumerate(lines) if l.startswith(prefix)];assert len(ids)==1;lines[ids[0]]=value
i=next(i for i,l in enumerate(lines) if l in {'## Summary for the user','## ملخص للمستخدم (Arabic summary for the user)'})
end=next(j for j in range(i+1,len(lines)) if lines[j].startswith('## '));lines[i+1:end]=[l for l in lines[i+1:end] if not l.startswith('- ROOT ')]
lines.insert(i+2,'- ROOT تمثيل نتيجة عدم وجود تصفية جاهز لفحص لينكس: البيانات الناقصة تظل مرفوضة، والحدود القديمة ثابتة. النوع والتنسيق سليمان والاختبارات القديمة محفوظة؛ الربط بمصدر المخاطر الأصلي ما زال مطلوبًا.')
assert p.read_text(encoding='utf-8')==prior;p.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
for args in [['git','diff','--check'],['git','add',*FILES,'docs/HANDOFF.md'],['git','commit','-m','fix: distinguish known absent liquidation from unavailable planning input'],['git','push','origin','codex/p5-plan-liquidation-none']]:subprocess.run(args,cwd=WORK,check=True)
head=git('rev-parse','HEAD');assert git('ls-remote','origin','refs/heads/codex/p5-plan-liquidation-none').split()[0]==head
(Q/'SOURCE_COMMIT.json').write_text(json.dumps({'status':'PUSH_VERIFIED_SOURCE_NATIVE_UNRUN','head':head,'minimum_test_functions':minimum,'proof_sha256':hashlib.sha256((Q/'SOURCE_PREFLIGHT.json').read_bytes()).hexdigest()},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'head':head,'minimum_test_functions':minimum,'new_literal_cases':16,'status':'PUSH_VERIFIED_NATIVE_UNRUN'}),flush=True)
