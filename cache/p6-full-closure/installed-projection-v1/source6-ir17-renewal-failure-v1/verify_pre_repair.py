import ast
import hashlib
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_9d669769-6a3-9')
CACHE = Path(__file__).parent / 'pre-repair'
CACHE.mkdir(exist_ok=True)
FIXTURE = Path(__file__).parent.parent / 'observed-install-coupled-source6-helper-v1/native-first-repair-v1'
REL = Path('tests/unit/deploy/test_brain_version_cold_start.py')

def sha(data):
    return hashlib.sha256(data).hexdigest()

def run(item):
    name, command = item
    result = subprocess.run(command, cwd=ROOT, capture_output=True, check=False)
    output = result.stdout + result.stderr
    (CACHE / (name + '.log')).write_bytes(output)
    return {'name': name, 'command': command, 'exit_code': result.returncode,
            'log_sha256': sha(output), 'output': output.decode('utf-8', errors='replace')}

commands = [
    ('ruff', ['C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe', 'check', '--cache-dir', str(CACHE / 'ruff'), str(REL)]),
    ('format', ['C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe', 'format', '--check', str(REL)]),
    ('mypy', ['C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe', '-I', '-m', 'mypy', '--strict', '--follow-imports=silent', '--cache-dir', str(CACHE / 'mypy'), str(REL)]),
]
if '--proof-only' in sys.argv:
    results = json.loads((CACHE / 'static.json').read_text(encoding='utf-8'))
else:
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(run, commands))
    (CACHE / 'static.json').write_text(json.dumps(results, indent=2) + '\n', encoding='utf-8', newline='\n')
for result in results:
    print(result['name'], result['exit_code'], result['output'].strip())
if any(result['exit_code'] for result in results):
    raise SystemExit(1)

before = (FIXTURE / 'fixture-repaired.py').read_bytes()
after = (ROOT / REL).read_bytes()
old = ast.parse(before.decode('utf-8'))
new = ast.parse(after.decode('utf-8'))
def functions(tree):
    found = {}
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            found[node.name] = ast.dump(node, include_attributes=False)
        if isinstance(node, ast.ClassDef):
            for child in node.body:
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    found[node.name + '.' + child.name] = ast.dump(child, include_attributes=False)
    return found
original, current = functions(old), functions(new)
assert all(original[name] == current[name] for name in original)
added = sorted(set(current) - set(original))
assert added == ['_completed_status', 'test_completed_failed_due_renewal_removes_only_its_retained_provider'], added
newnodes = [node for node in new.body if not isinstance(node, ast.FunctionDef) or node.name not in added]
assert ast.dump(old, include_attributes=False) == ast.dump(ast.Module(body=newnodes, type_ignores=[]), include_attributes=False)
def parameter_literal(node):
    if isinstance(node, (ast.List, ast.Tuple)):
        return [parameter_literal(part) for part in node.elts]
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.LShift):
        left, right = ast.literal_eval(node.left), ast.literal_eval(node.right)
        assert type(left) is int and type(right) is int and 0 <= right < 64
        return left << right
    return ast.literal_eval(node)

identities = []
for node in new.body:
    if isinstance(node, ast.FunctionDef) and node.name.startswith('test_'):
        for decorator in node.decorator_list:
            if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == 'parametrize':
                raw = ast.literal_eval(decorator.args[0])
                names = raw.replace(' ', '').split(',') if isinstance(raw, str) else raw
                assert 'request' not in names
                identities.append({'function': node.name, 'names': raw, 'values': parameter_literal(decorator.args[1])})
assert b'\r' not in after
pins = {}
for relative in [str(REL).replace('\\','/'), 'deploy/router/brain_startup_coordinator.py', 'deploy/router/supervisor.py', 'deploy/router/supervisor_image.py', 'deploy/router/brain_startup.py', 'tests/unit/deploy/test_brain_installation_owner.py']:
    data = (ROOT / relative).read_bytes()
    pins[relative] = sha(data)
    if relative != str(REL).replace('\\','/'):
        assert data == (FIXTURE / 'preimages' / relative).read_bytes(), relative
assert pins['deploy/router/brain_startup_coordinator.py'] == '92857db2ffa058a6bb980681b6aaeab7baa8f68f3c86b53b2943459d5a3ad210'
(CACHE / 'source-test-only.py').write_bytes(after)
(CACHE / 'source-before-fixture-repaired.py').write_bytes(before)
proof = {'fixture_repaired_before_sha256': sha(before), 'test_only_after_sha256': sha(after),
         'all_existing_module_ast_exact_after_removing_two_new_functions': True,
         'added_functions': added, 'all_production_and_owner_test_preimages_held': True,
         'literal_parametrize_identities': identities, 'reserved_request_clear': True,
         'source_pins': pins, 'utf8_lf': True}
(CACHE / 'source-proof.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8', newline='\n')
print(json.dumps(proof))
