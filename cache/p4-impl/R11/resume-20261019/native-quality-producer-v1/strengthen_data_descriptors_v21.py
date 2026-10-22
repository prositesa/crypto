"""Test-only stronger data-descriptor oracle; frozen v20 source remains exact."""
from pathlib import Path
import ast
import hashlib
import json
import shutil
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
SOURCE = HERE / 'candidates-v21'
assert not SOURCE.exists()
shutil.copytree(HERE / 'candidates-v20', SOURCE)
name = 'tests/unit/ctl/test_native_quality_producer.py'
path = SOURCE / name
text = path.read_text(encoding='utf-8')
old = ast.parse(text)
for function, marker in (
    ('test_late_original_metadata_change_is_refused_by_the_initial_cas_predicate', 'donated'),
    ('test_context_descriptor_changed_during_raw_capture_never_dispatches_or_reads_clock', 'called'),
):
    tree = ast.parse(text)
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == function)
    descriptor = next(n for n in fn.body if isinstance(n, ast.ClassDef) and n.name == 'Descriptor')
    lines = text.splitlines(keepends=True)
    inserted = f'''
        def __set__(self, _instance: Any, _value: Any) -> None:
            {marker}.append("descriptor-set")
            pytest.fail("native metadata data descriptor was dispatched")
'''
    text = ''.join(lines[:descriptor.end_lineno]) + inserted + ''.join(lines[descriptor.end_lineno:])
path.write_bytes(text.encode())
OUT = HERE / 'static-v21-changed-test'
assert not OUT.exists()
OUT.mkdir()
ruff = str(ROOT / '.venv/Scripts/ruff.exe')
formatted = subprocess.run([ruff, 'format', '--stdin-filename', name, '-'], input=path.read_bytes(), capture_output=True, cwd=ROOT, timeout=30)
assert formatted.returncode == 0
path.write_bytes(formatted.stdout)
rows = []
for operation in ('check', 'format'):
    command = [ruff, operation, '--stdin-filename', name]
    command += ['--output-format', 'json'] if operation == 'check' else ['--check']
    command += ['-']
    result = subprocess.run(command, input=path.read_bytes(), capture_output=True, cwd=ROOT, timeout=30)
    (OUT / (operation+'.stdout')).write_bytes(result.stdout)
    (OUT / (operation+'.stderr')).write_bytes(result.stderr)
    rows.append({'command': command, 'exit': result.returncode})
    assert result.returncode == 0
(OUT / 'receipt.json').write_text(json.dumps({'changed_test_only':name,'checks':rows},indent=2)+'\n',encoding='utf-8')
new = ast.parse(path.read_bytes())
allowed = {'test_late_original_metadata_change_is_refused_by_the_initial_cas_predicate', 'test_context_descriptor_changed_during_raw_capture_never_dispatches_or_reads_clock'}
removed = []
for fn in new.body:
    if isinstance(fn, ast.FunctionDef) and fn.name in allowed:
        descriptor = next(n for n in fn.body if isinstance(n, ast.ClassDef) and n.name == 'Descriptor')
        setter = next(n for n in descriptor.body if isinstance(n, ast.FunctionDef) and n.name == '__set__')
        descriptor.body.remove(setter)
        removed.append(fn.name)
assert set(removed) == allowed
assert ast.dump(new, include_attributes=False) == ast.dump(old, include_attributes=False)
unchanged = []
for p in SOURCE.rglob('*.py'):
    if p != path:
        assert p.read_bytes() == (HERE / 'candidates-v20' / p.relative_to(SOURCE)).read_bytes()
        unchanged.append(p.relative_to(SOURCE).as_posix())
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
(HERE / 'candidate-v21-test-only-data-descriptor-proof.json').write_text(json.dumps({
    'source5_and_other_test_raw_exact_v20':unchanged,
    'changed_test_before_sha256':sha(HERE/'candidates-v20'/name), 'changed_test_after_sha256':sha(path),
    'whole_test_module_AST_exact_after_only_two_new_setter_methods_removed':True,
    'all_original_assertions_and_causal2_function_AST_exact':True,
    'expected_cases_unchanged':76, 'static_changed_test_receipt_sha256':sha(OUT/'receipt.json'),
    'static_other6_reused_only_because_raw_bytes_exact_v20':True,
    'no_runtime':True,
},indent=2)+'\n',encoding='utf-8')
helper = (HERE/'run_mypy_cache.py').read_text(encoding='utf-8')
helper = helper.replace('command.extend(targets)', 'command.extend([str(SOURCE / "tests/unit/ctl/test_native_quality_producer.py")])')
(HERE/'run_mypy_changed_test_v21.py').write_bytes(helper.encode())
print(json.dumps({'test_sha256':sha(path),'proof_sha256':sha(HERE/'candidate-v21-test-only-data-descriptor-proof.json')}))
