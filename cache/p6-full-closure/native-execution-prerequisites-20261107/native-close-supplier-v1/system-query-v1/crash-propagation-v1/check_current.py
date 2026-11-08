import ast
import hashlib
import json
import subprocess
import sys
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-order-machine')
q = Path(__file__).parent
sys.path[:0] = [str(root / 'src'), str(root)]
from tests.architecture.rules.exec_static import is_execution_source, scan_exec_controls

allowed = {
    'src/trader/execution/engine.py': {'_schedule'},
    'src/trader/execution/protection.py': {
        '_checkpoint', '_checkpoint_adjustment', '_prepare_native_recon_absence',
        '_prepare_native_recon_algo', '_prepare_native_recon_algo_group',
        '_prepare_native_recon_algo_chain',
    },
}
proof = {}
for label, names in allowed.items():
    before = subprocess.check_output(['git', 'show', 'HEAD:' + label], cwd=root).decode('utf-8')
    after = (root / label).read_text(encoding='utf-8')
    old, new = ast.parse(before), ast.parse(after)
    changed = []
    def methods(tree):
        return {node.name: ast.dump(node, include_attributes=False) for node in ast.walk(tree)
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}
    a, b = methods(old), methods(new)
    assert a.keys() == b.keys()
    changed = sorted(name for name in a if a[name] != b[name])
    assert set(changed) == names, changed
    for tree in (old, new):
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in names:
                node.body = [ast.Pass()]
    assert ast.dump(old, include_attributes=False) == ast.dump(new, include_attributes=False)
    proof[label] = {'changed_nodes': changed, 'whole_module_inverse': True,
                    'sha256': hashlib.sha256((root / label).read_bytes()).hexdigest()}
findings, scanned = [], []
for path in sorted((root / 'src').rglob('*.py')):
    label = path.relative_to(root).as_posix()
    if is_execution_source(label):
        scanned.append(label)
        findings.extend(item.render() for item in scan_exec_controls(ast.parse(path.read_text(encoding='utf-8')), label))
assert not findings, findings
test_label = 'tests/unit/execution/test_native_crash_propagation.py'
tree = ast.parse((root / test_label).read_text(encoding='utf-8'))
selectors, count = [], 0
for node in tree.body:
    if isinstance(node, ast.FunctionDef) and node.name.startswith('test_'):
        cases = 1
        for dec in node.decorator_list:
            if isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute) and dec.func.attr == 'parametrize':
                assert 'request' not in ast.literal_eval(dec.args[0]).split(',')
                cases *= len(ast.literal_eval(dec.args[1]))
        selectors.append({'selector': test_label + '::' + node.name, 'literal_cases': cases})
        count += cases
assert count == 38, count
result = {'scope': 'SOURCE/static AST only; all new38 native UNRUN', 'source': proof,
          'execution_sources_scanned': len(scanned), 'findings': findings,
          'selectors': selectors, 'literal_case_count': count,
          'test_sha256': hashlib.sha256((root / test_label).read_bytes()).hexdigest()}
(q / 'CURRENT_SOURCE_PROOF.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print(json.dumps(result, indent=2))
