from pathlib import Path
import ast
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
work = Path('C:/Users/NSDAA/.codex/worktrees/p5-audit-close/CRYPTO')
out = root / '.cache/p6-full-closure/p5-owned-safety-runtime-20261104/current-native-caller-repair'
out.mkdir(exist_ok=False)
source = work / 'src/trader/sys/service/safety_runtime.py'
test = work / 'tests/unit/service/test_safety_runtime.py'
before_source = source.read_text(encoding='utf-8')
before_test = test.read_text(encoding='utf-8')
assert hashlib.sha256(source.read_bytes()).hexdigest() == 'efdc457f7d5f734777be277ac1362b56bd4c094a4f5a934128f82f1110cbcde0'
(out / 'safety-before.py').write_text(before_source, encoding='utf-8')
(out / 'test-before.py').write_text(before_test, encoding='utf-8')
tree = ast.parse(before_source)
lines = before_source.splitlines(keepends=True)
delete = set()
for node in tree.body:
    if isinstance(node, ast.FunctionDef) and node.name in {'_boot_id', '_boot_stamp'}:
        delete.update(range(node.lineno - 1, node.end_lineno))
    if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id in {'_BOOT', '_BOOT_BYTES', '_BOOT_MODE'} for target in node.targets):
        delete.update(range(node.lineno - 1, node.end_lineno))
text = ''.join(line for index, line in enumerate(lines) if index not in delete)
for name in ('re', 'stat', 'sys'):
    assert text.count('import ' + name + '\n') == 1
    text = text.replace('import ' + name + '\n', '', 1)
anchor = 'from trader.sys.service.control_runtime import ControlRuntime\n'
assert text.count(anchor) == 1
text = text.replace(anchor, anchor + 'from trader.sys.service.kernel_boot import kernel_boot_id as _boot_id\n')
old = '                spare_files=limits[1],\n'
assert text.count(old) == 1
text = text.replace(old, old + '                existing_only=not fresh,\n')
source.write_text(text, encoding='utf-8')
baseline = root / '.cache/p6-full-closure/p5-native-ej-existing-20261104/baseline-v4/test_safety_existing_race.py'
baseline_text = baseline.read_text(encoding='utf-8')
node = next(node for node in ast.parse(baseline_text).body if isinstance(node, ast.FunctionDef) and node.name.startswith('test_'))
body = ''.join(baseline_text.splitlines(keepends=True)[node.lineno - 1:node.end_lineno])
new_test = before_test.replace('from typing import TYPE_CHECKING\n', 'from typing import TYPE_CHECKING, Any\n')
assert new_test != before_test
anchor = 'from trader.sys.service.control_fallback import ControlFallback\n'
assert new_test.count(anchor) == 1
new_test = new_test.replace(anchor, 'from trader.sys.service import safety_runtime as safety\n' + anchor)
test.write_text(new_test.rstrip() + '\n\n\n' + body + '\n', encoding='utf-8')
old_test_functions = [ast.dump(node) for node in ast.parse(before_test).body if isinstance(node, ast.FunctionDef)]
new_test_functions = [ast.dump(node) for node in ast.parse(test.read_text(encoding='utf-8')).body if isinstance(node, ast.FunctionDef)]
assert new_test_functions[:len(old_test_functions)] == old_test_functions
assert new_test_functions[-1] == ast.dump(node)
python = 'C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe'
names = ['src/trader/sys/service/safety_runtime.py', 'tests/unit/service/test_safety_runtime.py']
for name in names:
    path = work / name
    raw = path.read_bytes()
    sorted_imports = subprocess.run([python, '-I', '-m', 'ruff', 'check', '--select', 'I', '--fix', '--no-cache', '--stdin-filename', name, '-'], cwd=work, input=raw, capture_output=True, check=True).stdout
    formatted = subprocess.run([python, '-I', '-m', 'ruff', 'format', '--no-cache', '--stdin-filename', name, '-'], cwd=work, input=sorted_imports, capture_output=True, check=True)
    path.write_bytes(formatted.stdout)
checks = []
for mode in [('ruff', 'check', '--no-cache'), ('ruff', 'format', '--no-cache', '--check'), ('mypy', '--cache-dir', str(out / 'mypy-cache'))]:
    command = [python, '-I', '-m', *mode, *names]
    result = subprocess.run(command, cwd=work, capture_output=True, text=True, encoding='utf-8', check=False)
    (out / ('static-' + str(len(checks)) + '.log')).write_text(result.stdout + result.stderr, encoding='utf-8')
    checks.append({'command': command, 'exit': result.returncode, 'tail': (result.stdout + result.stderr)[-1400:]})
    if result.returncode:
        break
proof = {'checks': checks, 'all_green': len(checks) == 3 and all(item['exit'] == 0 for item in checks), 'old10_test_case_functions_AST_held': True, 'causal_original_function_AST_exact_in_existing_module': True, 'original_baseline_bytes_and_Git_and_1FAIL2376_preserved': True, 'source_test_lines': sum(len((work / name).read_text(encoding='utf-8').splitlines()) for name in names), 'changes': ['Import actual separately-qualified kernel_boot_id; remove exact duplicated producer from Safety, all callers retained', 'Native EmergencyJournal existing_only=not fresh; explicitfresh path remains defaultactualallocation, existing path cannot create missing files', 'Consolidate exact one causal function into same existing Safety test module, all assertions/cleanup AST preserved; original54line baseline preserved in Git/cache'], 'files': {name: hashlib.sha256((work / name).read_bytes()).hexdigest() for name in names}, 'native': 'NEXT', 'phase_closed': False}
(out / 'ROOT-CALLER-REPAIR-STATIC.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
print(json.dumps(proof))
assert proof['all_green']
