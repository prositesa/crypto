"""Read/hash/AST packaging only; no test imports or execution."""
import ast
import difflib
import hashlib
import json
import subprocess
import sys
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
base = Path(__file__).parent
goal = sys.argv[1]
out = base / ('natural-producer-' + goal)
pins, patch, total = {}, [], 0
for path in (out / 'files').rglob('*.py'):
    rel = path.relative_to(out / 'files').as_posix()
    old = out / 'originals' / rel
    current = path.read_bytes()
    original = old.read_bytes() if old.exists() else b''
    if old.exists():
        assert (root / rel).read_bytes() == original
        result = subprocess.run(['git', 'diff', '--no-index', '--numstat', '--', str(old), str(path)], capture_output=True, text=True, encoding='utf-8')
        assert result.returncode == 1
        a, d = map(int, result.stdout.split('\t')[:2])
    else:
        assert not (root / rel).exists()
        a, d = len(current.decode('utf-8').splitlines()), 0
    total += a + d
    pins[rel] = {'original_sha256': hashlib.sha256(original).hexdigest() if original else None, 'candidate_sha256': hashlib.sha256(current).hexdigest(), 'added': a, 'deleted': d}
    patch.extend(difflib.unified_diff(original.decode('utf-8').splitlines(keepends=True), current.decode('utf-8').splitlines(keepends=True), fromfile='a/' + rel, tofile='b/' + rel))
source = 'src/trader/store/' + ('connection.py' if goal == 'A' else 'audit_db.py')
def named(path):
    return {node.name: ast.dump(node, include_attributes=False) for node in ast.parse(path.read_text(encoding='utf-8')).body if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))}
old, new = named(out / 'originals' / source), named(out / 'files' / source)
allowed = 'ReaderConnection' if goal == 'A' else 'AuditLog'
assert all(new[name] == body for name, body in old.items() if name != allowed)
for rel in ['src/trader/store/reader_thread.py', 'src/trader/store/writer_thread.py', 'src/trader/store/repos/admin.py', 'src/trader/sys/service/admin_reads.py', 'tests/unit/service/test_admin_read_isolation.py']:
    assert (base / 'files' / rel).read_bytes() == (base / 'preserved-frozen-V3-natural-producers' / rel).read_bytes()
tests = next((out / 'files/tests').rglob('*.py'))
tree = ast.parse(tests.read_text(encoding='utf-8'))
names = [node.name for node in tree.body if isinstance(node, ast.FunctionDef) and node.name.startswith('test_')]
for node in ast.walk(tree):
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'parametrize':
        assert isinstance(node.args[0], ast.Constant) and 'request' not in node.args[0].value.split(',')
static = json.loads((out / 'mypy-final.json').read_text(encoding='utf-8'))
assert static['exit'] == 0
assert all(row['exit'] == 0 for row in json.loads((out / 'ruff-final.json').read_text(encoding='utf-8')))
packet = {
    'status': 'CACHE_SOURCE_STATIC_READY_NATIVE_UNRUN_FINAL_COORD_SIZE_PENDING' if total <= 400 else 'SIZE_HELD_NATIVE_UNRUN',
    'goal': goal,
    'contract': 'CONTRACT.md written before code; Root mainb05f82262 exact natural producer lease',
    'main_CAS': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=root, text=True).strip(),
    'pins': pins,
    'whole_source_plus_additional_test_add_delete': total,
    'coordination_allowance_to400': 400 - total,
    'size_truth': 'Final actual source+WHOLEadditionaltest+alltrackedcoord must be measured; no minification/assertiondrop/consumer extraction. Parent whole532 preserved, not claimed accepted.',
    'AST': {'all_original_other_top_level_class_function_nodes': 'EXACT', 'excluded_changed_class': allowed},
    'new_test_functions': names,
    'existing_tests_retained': ['tests/unit/store/test_reader.py'] if goal == 'A' else ['tests/unit/store/test_e4_audit.py'],
    'static': 'Ruff/check+format2 and strictmypy2 GREEN; earlier static failures retained. No imports/pytest/Docker/router.',
    'effective_hashes': {rel: hashlib.sha256((root / rel).read_bytes()).hexdigest() for rel in ['.cache/p5-design/PLAN.md', '.cache/si-design/PLAN.md', 'docs/spec/RULES-PRECEDENCE.md', 'docs/spec/readme-answers.md']},
    'native': 'NONE. Old source has no new API; new tests against old API absent classify missing producer, never unsafe admin/financial causal proof. Exact candidate new additionalStore module and affected originalStore scope require native x86+ARM, source identities before/after, integrated review/full gates/verified merge under Root.',
    'limits': 'Cooperative abort only; kernelIO/one enormousPythonoperation no hardwall claim; no account/approval/budget/trust/default change. Separate consumer532 and finite service close remain OPEN.'
}
(out / 'candidate.patch').write_text(''.join(patch), encoding='utf-8')
(out / (goal + '_READY.json')).write_text(json.dumps(packet, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
print(json.dumps({'goal': goal, 'source_test_total': total, 'packet_sha256': hashlib.sha256((out / (goal + '_READY.json')).read_bytes()).hexdigest()}))
