import ast
import hashlib
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_9d669769-6a3-9')
CACHE = Path(__file__).parent
REL = 'tests/unit/deploy/test_brain_version_cold_start.py'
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
    ('ruff', ['C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe', 'check', '--cache-dir', str(CACHE / 'ruff'), REL]),
    ('format', ['C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe', 'format', '--check', REL]),
    ('mypy', ['C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe', '-I', '-m', 'mypy', '--strict', '--follow-imports=silent', '--cache-dir', str(CACHE / 'mypy'), REL]),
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
old, new = ast.parse(before.decode('utf-8')), ast.parse(after.decode('utf-8'))
old_functions = {n.name: ast.dump(n, include_attributes=False) for n in old.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
new_functions = {n.name: ast.dump(n, include_attributes=False) for n in new.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
assert all(old_functions[n] == new_functions[n] for n in old_functions)
added = sorted(set(new_functions) - set(old_functions))
assert added == ['_publication_data_profile', 'test_confirmed_failed_sole_provider_renewal_withdraws_public_core_admission'], added
new_imports = {
    "ImportFrom(module='trader.sys.service', names=[alias(name='brain_installation', asname='installation')], level=0)",
    "ImportFrom(module='trader_domain.brain_catalog', names=[alias(name='ProviderId')], level=0)",
    "ImportFrom(module='trader_domain.clock', names=[alias(name='ManualClock')], level=0)",
}
filtered = [n for n in new.body if not ((isinstance(n, ast.FunctionDef) and n.name in added) or ast.dump(n, include_attributes=False) in new_imports)]
assert ast.dump(old, include_attributes=False) == ast.dump(ast.Module(body=filtered, type_ignores=[]), include_attributes=False)
for n in ast.walk(new):
    if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == 'parametrize':
        names = ast.literal_eval(n.args[0])
        assert 'request' not in (names.replace(' ', '').split(',') if isinstance(names, str) else names)
pins = json.loads((CACHE / 'source-before.json').read_text(encoding='utf-8'))
for relative, pin in pins.items():
    if relative != REL:
        assert sha((ROOT / relative).read_bytes()) == pin, relative
assert b'\r' not in after
assert pins['deploy/router/brain_startup_coordinator.py'] == '92857db2ffa058a6bb980681b6aaeab7baa8f68f3c86b53b2943459d5a3ad210'
(CACHE / 'test-only.py').write_bytes(after)
proof = {'before_sha256': sha(before), 'after_sha256': sha(after), 'all_prior_24_test_functions_and_helpers_ast_exact': True,
         'whole_prior_module_ast_exact_except_two_new_functions_three_new_imports': True,
         'added_functions': added, 'new_imports': sorted(new_imports), 'production_preimages_held': True,
         'selector': REL + '::test_confirmed_failed_sole_provider_renewal_withdraws_public_core_admission',
         'cases': 1, 'literal_selector_ast_exists': True, 'reserved_request_clear': True,
         'pytest_imports_used': False, 'source_inputs': pins, 'utf8_lf': True}
(CACHE / 'source-proof.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8', newline='\n')
print(json.dumps(proof))
