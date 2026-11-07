import ast
import copy
import hashlib
import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-query-publication')
Q = pathlib.Path(__file__).parent
FILES = ('src/trader/execution/oms.py', 'tests/unit/execution/test_native_query_reconciliation.py')
def git(*args):
    return subprocess.check_output(['git', '-C', str(ROOT), *args])
def named(tree):
    out = {}
    def walk(nodes, prefix=''):
        for node in nodes:
            if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                key = prefix + node.name
                out[key] = ast.dump(node, include_attributes=False)
                if isinstance(node, ast.ClassDef):
                    walk(node.body, key + '.')
    walk(tree.body)
    return out
old = ast.parse(git('show', 'd6dc7bc9c:src/trader/execution/oms.py').decode('utf-8'))
new = ast.parse((ROOT / FILES[0]).read_text(encoding='utf-8'))
before, after = named(old), named(new)
# OMS class necessarily includes the new methods; its old methods are checked individually.
changed = [key for key in before if key != 'OMS' and before[key] != after.get(key)]
assert changed == ['OMS._duplicate_fill'], changed
old_method = next(n for n in ast.walk(old) if isinstance(n, ast.FunctionDef) and n.name == '_duplicate_fill')
new_method = next(n for n in ast.walk(new) if isinstance(n, ast.FunctionDef) and n.name == '_duplicate_fill')
inverse = copy.deepcopy(new_method)
inverse.body = [n for n in inverse.body if not (isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'query_effects' for t in n.targets))]
original_effects = next(n for n in old_method.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'effects' for t in n.targets))
for i, node in enumerate(inverse.body):
    if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'effects' for t in node.targets):
        inverse.body[i] = copy.deepcopy(original_effects)
assert ast.dump(inverse, include_attributes=False) == ast.dump(old_method, include_attributes=False)
anchors = {}
for catalogue in (ROOT / 'tests/hardening/h5/rows').glob('*.json'):
    for row in json.loads(catalogue.read_text(encoding='utf-8')):
        if row.get('kind') not in ('RUN', 'EQUIVALENT'):
            continue
        rel = row['module'].replace('.', '/') + '.py'
        source = ROOT / 'src' / rel
        if not source.is_file():
            source = ROOT / rel
        assert source.is_file(), (row['id'], rel)
        count = source.read_text(encoding='utf-8').count(row['anchor'])
        assert count == 1, (row['id'], count)
        anchors[row['id']] = count
assert len(anchors) == 222
tests = ast.parse((ROOT / FILES[1]).read_text(encoding='utf-8'))
selectors = []
count = 0
for node in tests.body:
    if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) or not node.name.startswith('test_'):
        continue
    cases = 1
    for deco in node.decorator_list:
        if isinstance(deco, ast.Call) and isinstance(deco.func, ast.Attribute) and deco.func.attr == 'parametrize':
            names = ast.literal_eval(deco.args[0])
            names = names.split(',') if isinstance(names, str) else names
            assert 'request' not in [name.strip() for name in names]
            assert isinstance(deco.args[1], (ast.Tuple, ast.List))
            cases *= len(deco.args[1].elts)
    count += cases
    selectors.append(FILES[1] + '::' + node.name)
assert count == 17, count
for command in (
    ['-m', 'ruff', 'check', *FILES],
    ['-m', 'ruff', 'format', '--check', *FILES],
    ['-m', 'mypy', '--strict', *FILES],
):
    subprocess.run([str(pathlib.Path('C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe')), *command], cwd=ROOT, check=True)
proof = {
    'status': 'SOURCE_CHECKPOINT_NATIVE_UNRUN',
    'base': 'd6dc7bc9c48623dbc7c449dc8eae9ee572d73826',
    'head_before_source_commit': git('rev-parse', 'HEAD').decode().strip(),
    'files': {f: hashlib.sha256((ROOT / f).read_bytes()).hexdigest() for f in FILES},
    'old_named_methods_except_documented_duplicate_branch_exact': True,
    'documented_changed_original_method': changed,
    'duplicate_method_inverse_exact': True,
    'all222_RUN_EQUIVALENT_anchors_exact_once': anchors,
    'original_duplicate_method_ast': ast.dump(old_method, include_attributes=False),
    'current_duplicate_method_ast': ast.dump(new_method, include_attributes=False),
    'literal_selectors': selectors,
    'literal_cases': count,
    'statics': 'ruff/check, ruff/format, strict mypy whole two files PASS',
    'native': 'UNRUN; TRAIN6E quiet turn',
    'authority': 'SQL producer only; genuine Source lease, full publisher and native receipt remain independent',
}
(Q / 'SOURCE_CHECKPOINT_PROOF.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
print(json.dumps({k: v for k, v in proof.items() if not k.endswith('_ast')}, indent=2))
