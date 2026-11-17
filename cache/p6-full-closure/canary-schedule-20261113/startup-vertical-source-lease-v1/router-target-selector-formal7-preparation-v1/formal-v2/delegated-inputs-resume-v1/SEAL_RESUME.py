from pathlib import Path
import ast
import difflib
import hashlib
import json

D = Path(__file__).parent
F = D.parent
R = Path('C:/Users/NSDAA/CRYPTO')
V = R / '.venv'
pin = lambda raw: hashlib.sha256(raw).hexdigest()
old = (F / 'DELEGATED_INPUTS.py').read_bytes()
new = (D / 'PROPOSED_DELEGATED_INPUTS.py').read_bytes()
assert pin(old) == 'db9c85b3ef8fb0729a5ba19119afabe0e89552caec200a12709b3eb7cae766f6'
assert pin(new) == '5857b29714057a35957eba5b70a12e122d80e6e859e217d0e30ca2c2dbfe7d64'
old_defs = {n.name: ast.dump(n, include_attributes=False) for n in ast.parse(old).body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
new_defs = {n.name: ast.dump(n, include_attributes=False) for n in ast.parse(new).body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
changed = sorted(name for name in old_defs if old_defs[name] != new_defs[name])
added = sorted(set(new_defs) - set(old_defs))
assert changed == ['authenticate_pyc', 'capture', 'classify_bytecode', 'distribution_capture']
assert added == ['input_metadata_stamp', 'load_resume', 'require_source_filename', 'reuse_static']
(D / 'DIFF_FROM_DB9.patch').write_text(''.join(difflib.unified_diff(old.decode('utf-8').splitlines(True), new.decode('utf-8').splitlines(True), fromfile='DELEGATED_INPUTS.db9.py', tofile='PROPOSED_DELEGATED_INPUTS.py')), encoding='utf-8')
journal = (F / 'source-cut-v1/INPUT_BEFORE2.package-progress.jsonl').read_bytes()
frames = [json.loads(row) for row in journal.splitlines()]
assert pin(journal) == '5ed155fd89c0c23bbb037d9fc2808bfd9fe9fa7333b9fb9f0bda85adb415a149'
packages = {f['data']['distribution']: f['data'] for f in frames if f['kind'] == 'STATIC_PACKAGE_COMPLETE'}
counts = {}
for frame in frames:
    counts[frame['kind']] = counts.get(frame['kind'], 0) + 1
evidence = []
for rel, ranges in [('mypy/build.py', [(638, 727)]), ('mypy/modulefinder.py', [(844, 884)]), ('pydantic/mypy.py', [(1, 65)]), ('win32/lib/pywin32_bootstrap.py', [(1, 30)])]:
    lines = (V / 'Lib/site-packages' / rel).read_text(encoding='utf-8').splitlines()
    key = 'Lib/site-packages/' + rel
    owners = [name for name, data in packages.items() if key in data['files']]
    evidence.append({'path': key, 'prior_record_owners': owners,
                     'prior_verified_sha256': packages[owners[0]]['files'][key]['sha256'],
                     'excerpts': [{'first_line': first, 'last_line': min(last, len(lines)), 'text': '\n'.join(lines[first-1:last])} for first, last in ranges]})
pg_lines = (F / 'pregate.py').read_text(encoding='utf-8').splitlines()
evidence.append({'path': 'formal-v2/pregate.py', 'sha256': pin((F / 'pregate.py').read_bytes()),
                 'excerpts': [{'first_line': 280, 'last_line': 300, 'text': '\n'.join(pg_lines[279:300])}]})
(D / 'EXECUTION_PATH_EVIDENCE.json').write_text(json.dumps({
    'status': 'BOUNDED_SOURCE_PROOF_PREPARATION_NOT_RUNTIME_CAPTURE',
    'base_path_probe': json.loads((D / 'ISOLATED_BASE_PATH.json').read_text(encoding='utf-8')),
    'actual_mypy_invocation': ['C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe', '-m', 'mypy', '--strict', 'scripts/linux_gate.py', 'tests/unit/scaffold/test_linux_gate.py', 'tests/unit/scaffold/test_linux_gate_router.py'],
    'actual_cwd': 'C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-target206-default-ba89f2ecc',
    'actual_ruff_invocations': ['ruff.exe check <three paths>', 'ruff.exe format --check <three paths>'],
    'fixed_pth_effects': {'editable': 'adds R/src, executes no project import', 'coverage': 'conditional imports disabled by required absent coverage env', 'distutils': 'imports _distutils_hack.add_shim', 'pywin32': ['SITE/win32', 'SITE/win32/lib', 'SITE/pythonwin', 'imports pywin32_bootstrap; bootstrap only adds known pywin32 DLL path']},
    'scripts_classification': 'Scripts is neither the actual cwd nor a base/SITE/pth-added import root. RECORD ownership does not make its auxiliary utilities imported modules.',
    'rsrc': '355 cached bytecode entries observed by metadata-only census. No blanket exclusion proposed: strict original authenticate_pyc remains.',
    'source_excerpts': evidence}, indent=2) + '\n', encoding='utf-8')
result = {
    'status': 'PREPARED_FOR_INDEPENDENT_REVIEW_NOT_ADOPTED_NOT_EXECUTED',
    'old_helper_sha256': pin(old), 'proposed_helper_sha256': pin(new),
    'changed_existing_definitions': changed, 'new_definitions': added,
    'failure2': {'journal_sha256': pin(journal), 'counts': counts, 'frames': len(frames), 'error': frames[-1],
                 'exact_code_filename': 'C:\\Users\\NSDAA\\CRYPTO\\.venv\\Lib\\site-packages\\../../Scripts/pywin32_postinstall.py',
                 'pyc_sha256': '678b2fefe61843dd06d6cdf77795e904828e610fa09c3ecd2a4a610154c373a6'},
    'resume_admission': ['pinned prior complete journal including exact failure', 'pinned reviewed helper and frozen ba89 source/tree',
                         'explicit reviewed unchanged venv/Rsrc lease from prior capture', 'all current RECORD hashes/names match saved BEGIN',
                         'all saved static digests match RECORD declarations and current sizes', 'metadata/reparse-safe complete current census and before/after fence',
                         'only missing selected bytecode proof authenticated; prior facts retain provenance', 'tail configuration/startup/Rsrc remains required'],
    'controls': {'resume': json.loads((D / 'INERT_RESUME_RESULT.json').read_text(encoding='utf-8')),
                 'regression': json.loads((D / 'INERT_PROPOSAL_RESULT.json').read_text(encoding='utf-8'))},
    'rsrc_status': 'STRICT_AUTHENTICATION_RETAINED', 'actual_capture': False, 'actual_gate': False,
    'original_helper_unchanged': (F / 'DELEGATED_INPUTS.py').read_bytes() == old,
    'files': {p.name: {'sha256': pin(p.read_bytes()), 'bytes': p.stat().st_size} for p in sorted(D.iterdir()) if p.is_file() and p.name != 'PROPOSAL.json'}
}
(D / 'PROPOSAL.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'proposal_sha256': pin((D / 'PROPOSAL.json').read_bytes()), 'helper_sha256': pin(new), 'controls': 27, 'changed': changed, 'added': added}))
