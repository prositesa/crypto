import ast
import hashlib
import json
from pathlib import Path
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-query-publication')
q = Path(__file__).parent
base = 'ba7a4a447'
paths = json.loads((q / 'CLAIM_AND_FROZEN_CONTRACT.json').read_text(encoding='utf-8'))['paths']
def git(*args):
    return subprocess.check_output(['git', '-C', str(root), *args])
def nodes(tree):
    result = {}
    def walk(body, prefix=''):
        for n in body:
            if isinstance(n, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                key = prefix + n.name
                result[key] = n
                walk(n.body, key + '.')
    walk(tree.body)
    return result
allowed = {
    paths[0]: {'_NativePlanned', '_NativeDispatchOrigin', 'NativeMarketPlans', 'NativeMarketPlans.__init__', 'NativeMarketPlans.inputs', 'NativeMarketPlans.retain_dispatch', 'NativeMarketPlans.take_dispatch_origin', 'RuntimeInputs', 'RuntimeInputs.execution_inputs'},
    paths[1]: {'NativeOrderRecords', 'NativeOrderRecords.__init__', 'NativeOrderRecords.commit'},
    paths[2]: {'_validated_plan_origin', '_PlanOrigin', 'OrderMachineRepository', 'OrderMachineRepository._stage_plan_origin', 'OrderMachineRepository.prepare_primary', 'OrderMachineRepository._stored_history'},
}
changed = {}
old_tests = {}
new_selectors = []
new_cases = 0
for path in paths:
    before = nodes(ast.parse(git('show', base + ':' + path).decode('utf-8')))
    current = nodes(ast.parse((root / path).read_text(encoding='utf-8')))
    diffs = [key for key, n in before.items() if ast.dump(n, include_attributes=False) != ast.dump(current.get(key), include_attributes=False)]
    changed[path] = diffs
    if path.startswith('src/'):
        assert set(diffs) <= allowed[path], (path, diffs)
    else:
        approved = {'test_actual_native_market_plan_origin_reaches_same_tx1_and_keeps_original_reference'} if path.endswith('test_order_records.py') else set()
        assert set(diffs) <= approved, (path, diffs)
        old_tests[path] = {'old_named_nodes': len(before), 'changed_only_documented_positive_v2_fixture': diffs}
        for key, n in current.items():
            if key in before or '.' in key or not key.startswith('test_'):
                continue
            cases = 1
            for d in n.decorator_list:
                if isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute) and d.func.attr == 'parametrize':
                    names = ast.literal_eval(d.args[0])
                    names = names.split(',') if isinstance(names, str) else names
                    assert 'request' not in [s.strip() for s in names]
                    assert isinstance(d.args[1], (ast.Tuple, ast.List))
                    cases *= len(d.args[1].elts)
            new_cases += cases
            new_selectors.append({'selector': path + '::' + key, 'cases': cases})
assert new_cases == 28, new_cases
anchors = {}
broken = []
for catalogue in (root / 'tests/hardening/h5/rows').glob('*.json'):
    for row in json.loads(catalogue.read_text(encoding='utf-8')):
        if row.get('kind') not in ('RUN', 'EQUIVALENT'):
            continue
        rel = row['module'].replace('.', '/') + '.py'
        source = root / 'src' / rel
        if not source.is_file():
            source = root / rel
        count = source.read_text(encoding='utf-8').count(row['anchor'])
        anchors[row['id']] = count
        if count != 1:
            broken.append({'id': row['id'], 'count': count, 'path': str(source)})
assert len(anchors) == 222
assert not broken, broken
assert git('diff', '--name-only', base).decode().splitlines() == sorted(paths)
result = {'status': 'SOURCE_WIP_NATIVE_UNRUN', 'base': base,
          'own_exact6': paths, 'changed_existing_nodes': changed, 'old_test_node_inverse': old_tests,
          'new_cases': new_cases, 'new_selectors': new_selectors,
          'affected_existing': ['tests/unit/service/test_order_records.py::test_actual_native_market_plan_origin_reaches_same_tx1_and_keeps_original_reference'],
          'all222_anchors_exact_once': anchors,
          'files': {p: hashlib.sha256((root / p).read_bytes()).hexdigest() for p in paths},
          'native': 'UNRUN; TRAIN6F quiet HOLD; d7 source18 preserved',
          'proof_limits': 'DATA transport/codec and actual native Store methods only. No native Root peer/installed factory/slot/account/Clock epoch or ABSENT acceptance.',
          'readonly_scope_preserved': 'All NativeBinanceProjection methods, staged/factory/finisher, other RuntimeInputs methods and existing reader protocols/parsers exact.'}
(q / 'SOURCE_SCOPE_AND_SELECTOR_PROOF.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print('Exact6 source scope, readonly-node inverse, new28+affected1 and original222 anchors PASS')
