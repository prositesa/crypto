import ast
import hashlib
import json
import subprocess
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-order-machine')
q = Path(__file__).parent
parent = q.parent
source = '8bb55729c'
test = 'tests/unit/store/test_system_order_snapshots.py'
old = subprocess.check_output(['git', 'show', f'{source}:{test}'], cwd=root).decode('utf-8')
raw = (root / test).read_bytes()
new = raw.decode('utf-8')
assert new.count('stp=StpMode.EXPIRE_MAKER,') == 1
inverse = new.replace('stp=StpMode.EXPIRE_MAKER,', 'stp=template.stp,').replace(
    'from trader_domain.venue_models import OrderRequest, OrderType, StpMode',
    'from trader_domain.venue_models import OrderRequest, OrderType')
assert ast.dump(ast.parse(inverse), include_attributes=False) == ast.dump(ast.parse(old), include_attributes=False)
changed = subprocess.check_output(['git', 'diff', '--name-only', source], cwd=root).decode('utf-8').splitlines()
assert changed == [test], changed
product_changes = subprocess.check_output(['git', 'diff', '--name-only', '2ef10fc81', '--', 'src'], cwd=root)
assert product_changes == b''

def parsed(path):
    return ast.parse((root / path).read_text(encoding='utf-8'))

wire = parsed('src/trader_domain/binance_write.py')
effects = next(n for n in wire.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == '_ORDER_EFFECTS' for t in n.targets))
assert 'GateEffect.RISK_REDUCING' in ast.unparse(effects.value)
stp = next(n for n in wire.body if isinstance(n, ast.FunctionDef) and n.name == '_stp')
assert 'StpMode.EXPIRE_TAKER if increasing else StpMode.EXPIRE_MAKER' in ast.unparse(stp)
envelope = next(n for n in parsed('src/trader/execution/protection.py').body if isinstance(n, ast.FunctionDef) and n.name == 'system_envelope')
assert any(isinstance(n, ast.keyword) and n.arg == 'effect' and ast.unparse(n.value) == 'GateEffect.RISK_REDUCING' for n in ast.walk(envelope))
plan = next(n for n in parsed('src/trader_domain/exec_plan.py').body if isinstance(n, ast.FunctionDef) and n.name == '_build_dispatch')
assert any(isinstance(n, ast.keyword) and n.arg == 'stp' and ast.unparse(n.value) == 'StpMode.EXPIRE_TAKER' for n in ast.walk(plan))
for path in ('src/trader_domain/binance_write.py', 'src/trader/execution/protection.py', 'src/trader_domain/exec_plan.py'):
    assert subprocess.check_output(['git', 'show', f'12bb7c0d7a4ad8405a986500187f92c82720f387:{path}'], cwd=root) == (root/path).read_bytes(), path

log = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/root-systemdiag1-12bb/.cache/linux-gate/ROOT-SYSTEM-DIAG1-12BB-ARM/run-0001/router-pytest-A.log')
lines = log.read_text(encoding='utf-8').splitlines()
rows = [s.split('SYSTEM_FAILURE_PHASE_DIAGNOSTIC ',1)[1] for s in lines if s.startswith('SYSTEM_FAILURE_PHASE_DIAGNOSTIC ')]
assert len(rows) == 1
diagnostic = json.loads(rows[0])
assert diagnostic['overflow_unknown'] is False and diagnostic['owned_tool_retired'] is True
assert diagnostic['events'][0] == ['RAISE', '_stp', 306, 'WriteBuildError']
(q/'ACTUAL_12BB_DIAGNOSTIC.json').write_text(json.dumps({'label':'ROOT-SYSTEM-DIAG1-12BB-ARM','raw_path':str(log),'raw_sha256':hashlib.sha256(log.read_bytes()).hexdigest(),'diagnostic':diagnostic,'grade':'ACTUAL_NATIVE_FAILURE_PHASE_NO_PASS_OR_PERFORMANCE_CREDIT'},indent=2)+'\n',encoding='utf-8')

prior = json.loads((parent/'descriptor-guard-v1'/'SELECTORS_27_UNRUN.json').read_text(encoding='utf-8'))
assert len(prior) == 27 and len(set(prior)) == 27
restart = json.loads((parent/'restart-o2-v1'/'FROZEN_RESTART8_SOURCE_READY.json').read_text(encoding='utf-8'))
extra = []
for entry in restart['selectors']:
    selector=entry['selector']; path,name=selector.split('::')
    f=next(n for n in parsed(path).body if isinstance(n,ast.FunctionDef) and n.name==name)
    decorators=[d for d in f.decorator_list if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=='parametrize']
    if not decorators:
        assert entry['literal_cases']==1
        extra.append(selector)
    else:
        assert len(decorators)==1
        values=ast.literal_eval(decorators[0].args[1])
        assert len(values)==entry['literal_cases']
        extra.extend(f'{selector}[{value}]' for value in values)
extra += json.loads((parent/'restart-o2-v1'/'COMPLETE_OBSERVATION_SELECTORS.json').read_text(encoding='utf-8'))
assert len(extra)==11 and not set(prior)&set(extra)
all_selectors=prior+extra
for selector in all_selectors:
    path,name=selector.split('::');base_name=name.split('[',1)[0]
    tree=parsed(path)
    assert any(isinstance(n,ast.FunctionDef) and n.name==base_name for n in tree.body),selector
    for node in ast.walk(tree):
        if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=='parametrize':
            names=ast.literal_eval(node.args[0]);names=names.split(',') if isinstance(names,str) else names
            assert 'request' not in [v.strip() for v in names]
(q/'FIRST_ORIGINAL_POSITIVE_ONLY.json').write_text(json.dumps([prior[0]],indent=2)+'\n',encoding='utf-8')
(q/'REMAINING_26_PLUS_11_UNRUN.json').write_text(json.dumps(prior[1:]+extra,indent=2)+'\n',encoding='utf-8')
result={'source_base':source,'product_source':'2ef10fc81800dd0a4bb853a493a81e55327d7ec4','changed_test':test,'test_sha256':hashlib.sha256(raw).hexdigest(),'whole_module_inverse':'EXACT after ONLY import StpMode and single system_request keyword restore','all_product_bytes':'EXACT2ef and selected original builder/plan/envelope exact12bb','cause':'Original PRIMARY template Taker was copied into actual SYSTEM RISK_REDUCING envelope; exact original _stp requires Maker. Actual native fixedCode phase confirmed _stp WriteBuildError. No funding/clock cause or product relaxation.','first':prior[0],'first_count':1,'remaining_count':37,'native':'All38 UNRUN target; original27 pre-subject/producer RED retained, diagnosticRED retained; no launch by author','statics':'Ruff/check/format/mypy strict1 PASS; current uniquePG pending','review':'Root source2ef SOURCE_CLOSED0 reused; this is measured TESTONLY pairedDATA correction, all old assertions and other AST exact'}
(q/'STP_FIXTURE_PROOF.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps(result,indent=2))
