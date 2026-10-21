"""Five CRLF-to-LF fixes only; preserve the RED and original runtime bundle."""
from pathlib import Path
import ast
import hashlib
import json
import marshal
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
sha_bytes = lambda b: hashlib.sha256(b).hexdigest()
previous = HERE / 'candidate-bundle-v17-pinned.json'
assert sha(previous) == 'f59573c704d0dac867328f6831a02fc950fdb45276519e1c7d1f7b2e0d6205b8'
bundle = json.loads(previous.read_text())
changed = {
    'src/trader/risk/memory_store.py',
    'src/trader/admin/ctl/virtual_account.py',
    'tests/unit/ctl/test_native_risk_policy_binding.py',
    'tests/unit/ctl/test_paper_fee_wiring.py',
    'tests/unit/ctl/test_stage_a_wiring.py',
}
out_dir, target_dir = HERE / 'statics-v18-final-five', HERE / 'candidates-v18'
assert not out_dir.exists() and not target_dir.exists()
out_dir.mkdir()
provenance = {}
for name, row in bundle['paths'].items():
    old_path = Path(row['candidate'])
    assert sha(old_path) == row['candidate_sha256']
    old = old_path.read_bytes()
    new = old.replace(b'\r\n', b'\n') if name in changed else old
    assert (old != new) is (name in changed)
    assert old.replace(b'\r\n', b'\n') == new
    assert ast.dump(ast.parse(old), include_attributes=True) == ast.dump(ast.parse(new), include_attributes=True)
    # Compile to code objects only: no product import or execution occurs.
    old_code = marshal.dumps(compile(old, name, 'exec', dont_inherit=True))
    new_code = marshal.dumps(compile(new, name, 'exec', dont_inherit=True))
    assert old_code == new_code
    target = target_dir / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(new)
    assert sha(target) == sha_bytes(new)
    provenance[name] = {'v17_raw_sha256': sha(old_path), 'v18_raw_sha256': sha(target), 'raw_CRLF_to_LF_equals_v18': True, 'whole_AST_including_locations_exact': True, 'compiled_code_object_bytes_exact_without_execution': True, 'compiled_code_sha256': sha_bytes(new_code), 'changed_line_endings_only': name in changed}
    row['candidate'], row['candidate_sha256'] = str(target), sha(target)
bundle['schema'] = 'cache-guard-association-v18-final-five-LF-only'
bundle['v17_runtime_bundle_sha256'] = sha(previous)
bundle['v12_ruff_six_unchanged_reused'] = False
bundle['raw_v12_static_reuse_claim_withdrawn'] = True
bundle['runtime_for_v18'] = False
bundle['runtime_evidence_boundary'] = 'The211 successful-case union and original-source causal1 were executed only on v17. v18 is strictly the proved five-file line-ending normalization; no runtime result is relabelled. Root authorized no duplicate52/159 rerun and requires actual211 on finalv18 plus actualstatics/wholegate.'
bundle['helper_sha256'] = sha(Path(__file__))
bundle_path = HERE / 'candidate-bundle-v18-pinned.json'
assert not bundle_path.exists()
bundle_path.write_text(json.dumps(bundle, indent=2) + '\n')
rows = []
for index, name in enumerate(sorted(changed)):
    candidate = target_dir / name
    for label, arguments in [('check', ['check', '--no-cache', '--output-format', 'json']), ('format-check', ['format', '--check'])]:
        command = [str(ROOT / '.venv/Scripts/ruff.exe'), *arguments, '--config', str(ROOT / 'pyproject.toml'), '--stdin-filename', str(ROOT / name), '-']
        done = subprocess.run(command, input=candidate.read_bytes(), cwd=ROOT, capture_output=True, timeout=30)
        stdout, stderr = out_dir / f'{index}-{label}.stdout', out_dir / f'{index}-{label}.stderr'
        stdout.write_bytes(done.stdout)
        stderr.write_bytes(done.stderr)
        rows.append({'file': name, 'step': label, 'command': command, 'stdin_final_candidate_sha256': sha(candidate), 'exit': done.returncode, 'stdout_sha256': sha(stdout), 'stderr_sha256': sha(stderr), 'diagnostics': json.loads(done.stdout) if label == 'check' else None})
assert len(rows) == 10
freeze = json.loads((HERE / 'prototype-before-d992815e-v1.json').read_text())
assert all(sha(ROOT / p) == value for p, value in freeze['pins'].items())
assert all(sha(Path(p)) == value for p, value in freeze['shared_memory_pins'].items())
assert all(sha(ROOT / p) == value for p, value in freeze['ignored_extra_file_pins_hash_only_no_config_content'].items())
assert all(sha(Path(row['candidate'])) == row['candidate_sha256'] for row in bundle['paths'].values())
old_bundle = json.loads(previous.read_text())
assert all(sha(Path(row['candidate'])) == row['candidate_sha256'] for row in old_bundle['paths'].values())
proof_path = HERE / 'candidate-v18-LF-only-full-AST-bytecode-proof-v1.json'
assert not proof_path.exists()
proof_path.write_text(json.dumps({'schema': 'native-guard-v18-five-LF-only-full-module-proof', 'bundle_sha256': sha(bundle_path), 'runtime_bundle_v17_sha256': sha(previous), 'exact_changed_paths': sorted(changed), 'all_seven_provenance': provenance, 'whole_module_imports_helpers_functions_assertions_and_parametrize_AST_exact': True, 'new_case_count': 56, 'all211_successful_case_IDs_unchanged_by_AST': True, 'new_test56_and_guard_source_bytes_exact_v17': True, 'compile_scope': 'stdlib compile/marshal only, same canonical filename, dont_inherit=True; no product import, execution or pytest.', 'v17_Ruff_RED_receipt_sha256': sha(HERE / 'final-five-ruff-v17/receipt.json'), 'v17_Ruff_provenance_addendum_sha256': sha(HERE / 'guard-v17-final-five-ruff-provenance-addendum-v1.json'), 'runtime211_and_causal1_executed_v17_only': True, 'v18_runtime_or_adoption_or_gate_acceptance': False, 'helper_sha256': sha(Path(__file__))}, indent=2) + '\n')
receipt = out_dir / 'receipt.json'
receipt.write_text(json.dumps({'schema': 'native-guard-v18-final-five-raw-byte-ruff-checks', 'bundle_sha256': sha(bundle_path), 'proof_sha256': sha(proof_path), 'checks': rows, 'all_pass': all(row['exit'] == 0 for row in rows), 'other_two_raw_static_receipts_reused_exact_bytes': {'paper_guard': sha(HERE / 'statics-v14/receipt.json'), 'new_test': sha(HERE / 'statics-v17/receipt.json')}, 'actual968_memory2_hashonlyextra_v17and18_candidate_pins_exact': True, 'no_product_imports_or_runtime_tests_or_source_edits': True, 'helper_sha256': sha(Path(__file__))}, indent=2) + '\n')
print(json.dumps({'bundle_sha256': sha(bundle_path), 'proof_sha256': sha(proof_path), 'receipt_sha256': sha(receipt), 'checks': len(rows), 'all_pass': all(row['exit'] == 0 for row in rows), 'actual_source_unchanged': True, 'runtime_relabelled': False}))
