import ast
import copy
import hashlib
import json
from pathlib import Path
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-query-publication')
q = Path(__file__).parent
def git(*args):
    return subprocess.check_output(['git', '-C', str(root), *args])
def method(text, name):
    return next(n for n in ast.walk(ast.parse(text)) if isinstance(n, ast.FunctionDef) and n.name == name)
def dump(node):
    return ast.dump(node, include_attributes=False)
old = git('show', 'facd48c5d:src/trader/execution/oms.py').decode('utf-8')
new = (root / 'src/trader/execution/oms.py').read_text(encoding='utf-8')
current = method(new, '_query_data_pending')
inverse = copy.deepcopy(current)
# Exact only new statement run: original selected-evidence capture and refusal.
index = next(i for i, n in enumerate(inverse.body) if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and n.target.id == 'selected')
added = inverse.body[index:index + 3]
assert isinstance(added[1], ast.Assign) and isinstance(added[2], ast.If)
assert 'order_evidence=selected' in ast.unparse(added[1])
assert 'OMS_SELECTED_QUERY_EVIDENCE_CHANGED' in ast.unparse(added[2])
del inverse.body[index:index + 3]
assert dump(inverse) == dump(method(old, '_query_data_pending'))
for path in ('src/trader_domain/recon_model.py', 'tests/unit/recon/test_compare.py'):
    assert (root / path).read_bytes() == git('show', 'cb7e4d3bd:' + path)
tree = ast.parse((root / 'tests/unit/execution/test_native_query_reconciliation.py').read_text(encoding='utf-8'))
count = 0
selectors = []
for n in tree.body:
    if not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) or not n.name.startswith('test_'):
        continue
    cases = 1
    for d in n.decorator_list:
        if isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute) and d.func.attr == 'parametrize':
            names = ast.literal_eval(d.args[0])
            names = names.split(',') if isinstance(names, str) else names
            assert 'request' not in [s.strip() for s in names]
            assert isinstance(d.args[1], (ast.List, ast.Tuple))
            cases *= len(d.args[1].elts)
    count += cases
    selectors.append('tests/unit/execution/test_native_query_reconciliation.py::' + n.name)
assert count == 18
anchors = {}
for p in (root / 'tests/hardening/h5/rows').glob('*.json'):
    for row in json.loads(p.read_text(encoding='utf-8')):
        if row.get('kind') not in ('RUN', 'EQUIVALENT'):
            continue
        rel = row['module'].replace('.', '/') + '.py'
        path = root / 'src' / rel
        if not path.is_file():
            path = root / rel
        assert path.read_text(encoding='utf-8').count(row['anchor']) == 1, row['id']
        anchors[row['id']] = 1
assert len(anchors) == 222
result = {'status': 'SOURCE_REMEDY_NATIVE_UNRUN', 'historical_facd17': 'UNRUN preserved; no old caller release',
          'own_pending_commit': '4c4e7efa2', 'ordinary_incoming': 'cb7e4d3bd9f64a97966384da4f95b3307bfdbc4d',
          'original_query_data_pending_inverse': True, 'P6_two_companion_bytes_exact': True,
          'whole4_statics': 'Ruff/check+format+strict mypy PASS', 'literal_cases': count, 'literal_selectors': selectors,
          'all222_anchors_exact_once': anchors,
          'files': {str(p.relative_to(root)).replace('\\', '/'): hashlib.sha256(p.read_bytes()).hexdigest() for p in (root / 'src/trader/execution/oms.py', root / 'tests/unit/execution/test_native_query_reconciliation.py', root / 'src/trader_domain/recon_model.py', root / 'tests/unit/recon/test_compare.py')},
          'read_authority': 'Same complete selected DATA only; actual Source custody/pass authority independent',
          'native': 'UNRUN; TRAIN6E quiet hold'}
(q / 'SOURCE_DELTA_PROOF.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print('Complete evidence guard inverse, exact companion bytes, literal18 and original222 anchors PASS')
