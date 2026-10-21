"""Keep all previous statics, bind one finite size, and repair only long annotation text."""
from pathlib import Path
import ast
import hashlib
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
previous = HERE / 'candidate-bundle-v12-formatted.json'
assert sha(previous) == 'e14e10695a6dccfd01e5afb92a483916c2d3f92b1745907d8aed69aea666ac48'
bundle = json.loads(previous.read_text())
target_dir, out_dir = HERE / 'candidates-v13', HERE / 'statics-v13'
assert not target_dir.exists() and not out_dir.exists()
out_dir.mkdir()
for name, row in bundle['paths'].items():
    source = Path(row['candidate'])
    assert sha(source) == row['candidate_sha256']
    if row['actual_preimage_sha256']:
        assert sha(ROOT / name) == row['actual_preimage_sha256']
    body = source.read_text()
    if name == 'src/trader/risk/paper_guard.py':
        old = '    native_keys, absent = _guard_commit_native_keys, _NATIVE_ABSENT\n'
        assert body.count(old) == 1
        body = body.replace(old, old + '    maximum = len(_GUARD_OWNER_FIELDS)\n')
        old = 'return native_keys(storage, len(_GUARD_OWNER_FIELDS)) and all('
        assert body.count(old) == 1
        body = body.replace(old, 'return native_keys(storage, maximum) and all(')
        old = '"Callable[[PaperGuardOwner, _Root, _GuardActive, _GuardCommitCutset, _GuardCommitSlots], bool]",'
        assert body.count(old) == 1
        body = body.replace(old, '"Callable[[PaperGuardOwner, _Root, _GuardActive, "\n            "_GuardCommitCutset, _GuardCommitSlots], bool]",')
    target = target_dir / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(body, encoding='utf-8')
    row['candidate'], row['candidate_sha256'] = str(target), sha(target)

guard_path = 'src/trader/risk/paper_guard.py'
rows = []
for step, arguments in [('check', ['check', '--no-cache', '--output-format', 'json']), ('format-check', ['format', '--check'])]:
    command = [str(ROOT / '.venv/Scripts/ruff.exe'), *arguments, '--config', str(ROOT / 'pyproject.toml'), '--stdin-filename', str(ROOT / guard_path), '-']
    done = subprocess.run(command, input=(target_dir / guard_path).read_bytes(), cwd=ROOT, capture_output=True, timeout=30)
    (out_dir / (step + '.stdout')).write_bytes(done.stdout)
    (out_dir / (step + '.stderr')).write_bytes(done.stderr)
    rows.append({'step': step, 'exit': done.returncode, 'stdout_sha256': sha(out_dir / (step + '.stdout')), 'stderr_sha256': sha(out_dir / (step + '.stderr'))})

new_test = ast.parse((target_dir / 'tests/unit/ctl/test_native_guard_policy_binding.py').read_text())
cases = {}
for node in new_test.body:
    if not isinstance(node, ast.FunctionDef) or not node.name.startswith('test_'):
        continue
    count = 1
    for decorator in node.decorator_list:
        if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == 'parametrize':
            assert isinstance(decorator.args[1], (ast.List, ast.Tuple))
            count *= len(decorator.args[1].elts)
    cases[node.name] = count
bundle['new_case_count'] = sum(cases.values())
bundle['new_static_case_inventory'] = cases
bundle['schema'] = 'cache-guard-association-source-matrix-v13-pinned'
bundle['v12_bundle_sha256'] = sha(previous)
bundle['v12_strict_mypy_receipt_sha256'] = sha(HERE / 'mypy-v12/receipt.json')
bundle['v12_ruff_six_unchanged_reused'] = True
bundle['runtime_for_v13'] = False
bundle['helper_sha256'] = sha(Path(__file__))
out = HERE / 'candidate-bundle-v13-pinned.json'
assert not out.exists()
out.write_text(json.dumps(bundle, indent=2) + '\n')
receipt = out_dir / 'receipt.json'
receipt.write_text(json.dumps({'schema': 'guard-cache-v13-minimal-delta-statics', 'bundle_sha256': sha(out), 'checks': rows, 'all_ruff_pass': all(row['exit'] == 0 for row in rows), 'reused_other6_exact_v12': True, 'new_test_case_count_static': sum(cases.values()), 'helper_sha256': sha(Path(__file__))}, indent=2) + '\n')
print(json.dumps({'receipt': str(receipt), 'sha256': sha(receipt), 'bundle_sha256': sha(out), 'case_count': sum(cases.values()), 'checks': rows}))
