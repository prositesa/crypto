"""Close raw-byte newline provenance debt; preserve all original receipts unchanged."""
from pathlib import Path
import ast
import hashlib
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
bundle_path = HERE / 'candidate-bundle-v17-pinned.json'
assert sha(bundle_path) == 'f59573c704d0dac867328f6831a02fc950fdb45276519e1c7d1f7b2e0d6205b8'
bundle = json.loads(bundle_path.read_text())
v12 = json.loads((HERE / 'candidate-bundle-v12-formatted.json').read_text())
freeze = json.loads((HERE / 'prototype-before-d992815e-v1.json').read_text())
names = [
    'src/trader/risk/memory_store.py',
    'src/trader/admin/ctl/virtual_account.py',
    'tests/unit/ctl/test_native_risk_policy_binding.py',
    'tests/unit/ctl/test_paper_fee_wiring.py',
    'tests/unit/ctl/test_stage_a_wiring.py',
]
out_dir = HERE / 'final-five-ruff-v17'
assert not out_dir.exists()
out_dir.mkdir()
rows, provenance = [], {}
for index, name in enumerate(names):
    candidate = Path(bundle['paths'][name]['candidate'])
    earlier = Path(v12['paths'][name]['candidate'])
    assert sha(candidate) == bundle['paths'][name]['candidate_sha256']
    assert sha(earlier) == v12['paths'][name]['candidate_sha256']
    assert candidate.read_bytes() != earlier.read_bytes()
    assert candidate.read_bytes().replace(b'\r\n', b'\n') == earlier.read_bytes().replace(b'\r\n', b'\n')
    assert ast.dump(ast.parse(candidate.read_bytes()), include_attributes=False) == ast.dump(ast.parse(earlier.read_bytes()), include_attributes=False)
    provenance[name] = {'v12_raw_sha256': sha(earlier), 'final_v17_raw_sha256': sha(candidate), 'byte_equal': False, 'normalized_text_and_AST_equal': True, 'difference': 'LF to CRLF only'}
    for label, arguments in [('check', ['check', '--no-cache', '--output-format', 'json']), ('format-check', ['format', '--check'])]:
        command = [str(ROOT / '.venv/Scripts/ruff.exe'), *arguments, '--config', str(ROOT / 'pyproject.toml'), '--stdin-filename', str(ROOT / name), '-']
        done = subprocess.run(command, input=candidate.read_bytes(), cwd=ROOT, capture_output=True, timeout=30)
        stdout, stderr = out_dir / f'{index}-{label}.stdout', out_dir / f'{index}-{label}.stderr'
        stdout.write_bytes(done.stdout)
        stderr.write_bytes(done.stderr)
        rows.append({'file': name, 'step': label, 'command': command, 'stdin_final_candidate_sha256': sha(candidate), 'exit': done.returncode, 'stdout_sha256': sha(stdout), 'stderr_sha256': sha(stderr), 'diagnostics': json.loads(done.stdout) if label == 'check' else None})
assert all(sha(ROOT / p) == value for p, value in freeze['pins'].items())
assert all(sha(Path(p)) == value for p, value in freeze['shared_memory_pins'].items())
assert all(sha(ROOT / p) == value for p, value in freeze['ignored_extra_file_pins_hash_only_no_config_content'].items())
assert all(sha(Path(row['candidate'])) == row['candidate_sha256'] for row in bundle['paths'].values())
receipt = out_dir / 'receipt.json'
receipt.write_text(json.dumps({'schema': 'native-guard-v17-final-five-raw-byte-ruff-checks', 'bundle_sha256': sha(bundle_path), 'checks': rows, 'all_pass': all(row['exit'] == 0 for row in rows), 'raw_byte_provenance': provenance, 'actual968_memory2_hashonlyextra_candidate7_exact': True, 'no_source_edits_or_product_imports_or_runtime_reruns': True, 'helper_sha256': sha(Path(__file__))}, indent=2) + '\n')
addendum = HERE / 'guard-v17-final-five-ruff-provenance-addendum-v1.json'
assert not addendum.exists()
addendum.write_text(json.dumps({'schema': 'native-guard-v17-raw-ruff-provenance-correction-addendum', 'old_claim_withdrawn': 'reused_other5_exact_v12 in statics-v14/receipt.json and later summaries was false for raw bytes: final five were CRLF while the original raw Ruff stdin was LF. Their normalized text and AST equality is true but did not itself establish the raw-byte static claim.', 'old_receipts_preserved_without_overwrite': {'statics-v14/receipt.json': sha(HERE / 'statics-v14/receipt.json'), 'cache-v17-union211-completed-audit-v1.json': sha(HERE / 'cache-v17-union211-completed-audit-v1.json')}, 'final_five_raw_byte_ruff_receipt_sha256': sha(receipt), 'all_ten_final_raw_checks_pass': all(row['exit'] == 0 for row in rows), 'source_and_runtime_unchanged_no_pytest_rerun': True, 'original_scope': 'Only the identified static provenance concern; original RED, peer findings and normal runtime receipts remain unchanged.', 'bundle_sha256': sha(bundle_path), 'helper_sha256': sha(Path(__file__))}, indent=2) + '\n')
print(json.dumps({'receipt': str(receipt), 'receipt_sha256': sha(receipt), 'addendum': str(addendum), 'addendum_sha256': sha(addendum), 'checks': len(rows), 'all_pass': all(row['exit'] == 0 for row in rows)}))
