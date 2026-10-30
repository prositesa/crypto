import ast
import hashlib
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_9d669769-6a3-9')
CACHE = Path(__file__).parent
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
with ThreadPoolExecutor(max_workers=3) as pool:
    results = list(pool.map(run, commands))
(CACHE / 'static.json').write_text(json.dumps(results, indent=2) + '\n', encoding='utf-8', newline='\n')
for result in results:
    print(result['name'], result['exit_code'], result['output'].strip())
if any(result['exit_code'] for result in results):
    raise SystemExit(1)

before = (CACHE / 'preimages' / REL).read_bytes()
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
changed = sorted(name for name in original if original[name] != current[name])
assert changed == ['DataOwner.accept', 'DataOwner.check', 'DataOwner.start'], changed
old_tests = sorted(name for name in original if name.startswith('test_'))
assert all(original[name] == current[name] for name in old_tests)
added = sorted(set(current) - set(original))
assert added == ['_control_line', 'test_fixture_control_lines_preserve_coalesced_and_partial_following_frames', 'test_fixture_projection_custody_is_still_required_at_accept_boundary'], added
for node in ast.walk(new):
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'parametrize':
        raw = ast.literal_eval(node.args[0])
        names = raw.replace(' ', '').split(',') if isinstance(raw, str) else raw
        assert 'request' not in names
for relative in [
    'deploy/router/brain_startup_coordinator.py', 'deploy/router/supervisor.py',
    'deploy/router/supervisor_image.py', 'deploy/router/brain_startup.py',
    'tests/unit/deploy/test_brain_installation_owner.py',
]:
    assert (ROOT / relative).read_bytes() == (CACHE / 'preimages' / relative).read_bytes(), relative
assert b'\r' not in after
(CACHE / 'fixture-repaired.py').write_bytes(after)
proof = {'before_sha256': sha(before), 'after_sha256': sha(after),
         'changed_original_functions': changed, 'original_test_function_count': len(old_tests),
         'all_original_test_function_ast_exact': True, 'added_functions': added,
         'production_and_owner_test_preimages_held': True, 'reserved_parametrize_names_clear': True,
         'utf8_lf': True}
(CACHE / 'ast-proof.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8', newline='\n')
print(json.dumps(proof))
