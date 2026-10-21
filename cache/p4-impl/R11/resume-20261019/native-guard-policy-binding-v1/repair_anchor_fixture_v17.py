"""Respect the existing audit's detached containers; no v15 runtime was run."""
from collections import Counter
from pathlib import Path
import ast
import copy
import hashlib
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
dump = lambda node: ast.dump(node, include_attributes=False)
previous = HERE / 'candidate-bundle-v15-pinned.json'
assert sha(previous) == '948ce5a61c111437ce9281b29567fe28ca759ba0bf09e7b390919c2a2a5945ae'
bundle = json.loads(previous.read_text())
target_dir, out_dir = HERE / 'candidates-v17', HERE / 'statics-v17'
assert not target_dir.exists() and not out_dir.exists()
out_dir.mkdir()
test_name = 'tests/unit/ctl/test_native_guard_policy_binding.py'
function = 'test_a_new_verified_positive_cannot_reuse_the_old_financial_anchor'
for name, row in bundle['paths'].items():
    source = Path(row['candidate'])
    assert sha(source) == row['candidate_sha256']
    if row['actual_preimage_sha256']:
        assert sha(ROOT / name) == row['actual_preimage_sha256']
    body = source.read_text()
    if name == test_name:
        old = '    assert after.books[RiskBook.PAPER].states is before.books[RiskBook.PAPER].states\n'
        assert body.count(old) == 1
        body = body.replace(old, '    assert all(actual is original for actual, original in zip(after.books[RiskBook.PAPER].states, before.books[RiskBook.PAPER].states, strict=True))\n')
        old = '    assert after.books[RiskBook.PAPER].ledger is before.books[RiskBook.PAPER].ledger\n'
        assert body.count(old) == 1
        body = body.replace(old, '    assert after.books[RiskBook.PAPER].ledger == before.books[RiskBook.PAPER].ledger\n    assert after.books[RiskBook.PAPER].ledger.revision == before.books[RiskBook.PAPER].ledger.revision\n')
    target = target_dir / name
    target.parent.mkdir(parents=True, exist_ok=True)
    if name == test_name:
        target.write_text(body, encoding='utf-8')
    else:
        target.write_bytes(source.read_bytes())
    row['candidate'], row['candidate_sha256'] = str(target), sha(target)
target = target_dir / test_name
checks = []
for label, args in [('format', ['format']), ('check', ['check', '--no-cache', '--output-format', 'json']), ('format-check', ['format', '--check'])]:
    command = [str(ROOT / '.venv/Scripts/ruff.exe'), *args, '--config', str(ROOT / 'pyproject.toml'), '--stdin-filename', str(ROOT / test_name), '-']
    done = subprocess.run(command, input=target.read_bytes(), cwd=ROOT, capture_output=True, timeout=30)
    (out_dir / (label + '.stdout')).write_bytes(done.stdout)
    (out_dir / (label + '.stderr')).write_bytes(done.stderr)
    if label == 'format':
        assert done.returncode == 0 and done.stdout
        target.write_bytes(done.stdout)
    checks.append({'step': label, 'exit': done.returncode, 'stdout_sha256': sha(out_dir / (label + '.stdout')), 'stderr_sha256': sha(out_dir / (label + '.stderr'))})
v14_path = HERE / 'candidate-bundle-v14-pinned.json'
v14 = json.loads(v14_path.read_text())
assert sha(v14_path) == 'ec981488d6bb7ff50ea5fdb3fc718f8c5334a64ea8d1358793600cb2c82c3300'
old_tree = ast.parse(Path(v14['paths'][test_name]['candidate']).read_bytes())
new_tree = ast.parse(target.read_bytes())
old_target = next(node for node in old_tree.body if isinstance(node, ast.FunctionDef) and node.name == function)
new_target = next(node for node in new_tree.body if isinstance(node, ast.FunctionDef) and node.name == function)
old_asserts = Counter(dump(node) for node in ast.walk(old_tree) if isinstance(node, ast.Assert))
new_asserts = Counter(dump(node) for node in ast.walk(new_tree) if isinstance(node, ast.Assert))
assert not (old_asserts - new_asserts)
normal = copy.deepcopy(new_tree)
normal.body[next(i for i, node in enumerate(normal.body) if isinstance(node, ast.FunctionDef) and node.name == function)] = copy.deepcopy(old_target)
assert dump(old_tree) == dump(normal)
assert all(row['candidate_sha256'] == v14['paths'][name]['candidate_sha256'] for name, row in bundle['paths'].items() if name != test_name)
bundle['paths'][test_name]['candidate_sha256'] = sha(target)
bundle['schema'] = 'cache-guard-association-v17-one-anchor-fixture-repair'
bundle['v15_no_runtime_bundle_sha256'] = sha(previous)
bundle['runtime_for_v17'] = False
bundle['helper_sha256'] = sha(Path(__file__))
bundle_out = HERE / 'candidate-bundle-v17-pinned.json'
assert not bundle_out.exists()
bundle_out.write_text(json.dumps(bundle, indent=2) + '\n')
proof_path = HERE / 'candidate-v17-one-fixture-AST-proof-v1.json'
assert not proof_path.exists()
proof_path.write_text(json.dumps({'schema': 'native-guard-v17-one-anchor-test-fixture-repair-proof', 'bundle_sha256': sha(bundle_out), 'v14_bundle_sha256': sha(v14_path), 'source3_and_existing_fixtures3_bytes_exact_v14': True, 'whole_new_test_module_AST_exact_except_one_named_function': function, 'all_other_imports_helpers_test_functions_exact': True, 'old_function_AST_sha256': hashlib.sha256(dump(old_target).encode()).hexdigest(), 'new_function_AST_sha256': hashlib.sha256(dump(new_target).encode()).hexdigest(), 'all_v14_assertion_multiplicities_retained': True, 'assertions_before_v14': sum(old_asserts.values()), 'assertions_after': sum(new_asserts.values()), 'financial_positive_prerequisite_derive_evaluate_verify_unchanged': True, 'prior_passed52_functions_and_prerequisites_exact': True, 'new_static_case_count': 56, 'v15_unexecuted_invalid_added_container_identity_assertions_replaced': True, 'existing_audit_semantics': '_states retains original leaf objects in a fresh tuple; _reserve_for returns _ledger copy; ledger exact values/revision/empty items and original cash-holds are retained.', 'original_RED_receipt_sha256': sha(HERE / 'cache-v14-terminal-RED-preserved-v1.json'), 'helper_sha256': sha(Path(__file__))}, indent=2) + '\n')
command = [str(ROOT / '.venv/Scripts/python.exe'), '-I', '-B', '-m', 'mypy', '--strict', '--follow-imports=silent', '--cache-dir', str(out_dir / 'mypy-cache')]
for name, row in bundle['paths'].items():
    if row['actual_preimage_sha256']:
        command.extend(['--shadow-file', str(ROOT / name), row['candidate']])
command.append(str(target))
done = subprocess.run(command, cwd=ROOT, capture_output=True, timeout=300)
(out_dir / 'mypy.stdout').write_bytes(done.stdout)
(out_dir / 'mypy.stderr').write_bytes(done.stderr)
checks.append({'step': 'strict-one-affected-test-six-original-shadows', 'command': command, 'exit': done.returncode, 'stdout': done.stdout.decode(), 'stderr': done.stderr.decode(), 'stdout_sha256': sha(out_dir / 'mypy.stdout'), 'stderr_sha256': sha(out_dir / 'mypy.stderr')})
receipt = out_dir / 'receipt.json'
receipt.write_text(json.dumps({'schema': 'guard-v17-one-fixture-static-delta', 'bundle_sha256': sha(bundle_out), 'proof_sha256': sha(proof_path), 'checks': checks, 'all_pass': all(row['exit'] == 0 for row in checks), 'source3_other_test3_unchanged_v14_proofs_reused': True, 'runtime': False}, indent=2) + '\n')
print(json.dumps({'bundle_sha256': sha(bundle_out), 'proof_sha256': sha(proof_path), 'receipt_sha256': sha(receipt), 'all_pass': all(row['exit'] == 0 for row in checks), 'assertions_before_v14': sum(old_asserts.values()), 'assertions_after': sum(new_asserts.values()), 'mypy_stdout': done.stdout.decode()}))
