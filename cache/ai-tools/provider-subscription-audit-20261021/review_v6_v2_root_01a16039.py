"""Independent source and completed raw audit; no vendor or tests executed."""
import ast
import hashlib
import json
from pathlib import Path
import re

here = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
read = lambda p: json.loads(p.read_text())
packet_path = here / 'v6-v2-local-packet-01a16039.json'
assert sha(packet_path) == 'fbe679ac9087e99c1ba1eafb11fc09b25495f8695a34a1a2d6fc207258f1b0d7'
packet = read(packet_path)
for field in ('frozen', 'reuse', 'statics'):
    row = packet[field]
    assert sha(here / row['path']) == row['sha256']
frozen = read(here / packet['frozen']['path'])
for name, row in frozen['pins'].items():
    assert sha(here / name) == row['sha256'] and (here / name).stat().st_size == row['bytes']
source_path = here / 'candidates-v6-startup-v2/install_verified_dsh.py'
assert sha(source_path) == packet['source_sha256'] == '6c8320e145e48349134ad668d6bce5e6c0f8708010fd55b80fa5c587a3dbce6f'
old = ast.parse((here / 'candidates-v6-startup/install_verified_dsh.py').read_bytes())
new = ast.parse(source_path.read_bytes())
definitions = lambda tree: {n.name: ast.dump(n) for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef))}
old_defs, new_defs = definitions(old), definitions(new)
changed = {name for name, definition in old_defs.items() if new_defs.get(name) != definition}
assert changed == {'terminal_valid', 'start_staged_job', 'run_staged_job', '_diagnostic_metadata_valid'}
tests = lambda path: {n.name: ast.dump(n) for n in ast.walk(ast.parse(path.read_bytes())) if isinstance(n, ast.FunctionDef) and n.name.startswith('test_')}
old_tests = tests(here / 'candidates-v6-startup/test_startup_diagnostic.py')
new_tests = tests(here / 'candidates-v6-startup-v2/test_startup_diagnostic.py')
assert len(old_tests) == 36 and len(new_tests) == 43
assert all(new_tests[name] == value for name, value in old_tests.items())
assert tests(here / 'candidates-v6-startup-v2/test_runner_controls.py') == tests(here / 'v6-extra-runner-controls-01a16039/harness/test_v6_startup_lifecycle_01a16039.py')
epoch = here / 'v6-v2-harness-epoch-addendum-01a16039.json'
assert sha(epoch) == 'ba9be2a79c59480ae6c8ba58587f1d356672d65c80ee04e461bc6e2f8b5bd8f5'
delta = read(epoch)
early = (here / 'v6-v2-development-linux-unit-01a16039/harness/run_v6_v2_startup_local_01a16039.py').read_bytes()
late = (here / 'run_v6_v2_startup_local_01a16039.py').read_bytes()
assert early.replace(delta['old_expression'].encode(), delta['new_expression'].encode()) == late
assert hashlib.sha256(early).hexdigest() == delta['unit_and_Windows_harness_sha256']
assert hashlib.sha256(late).hexdigest() == delta['actual_missing_full_current_frozen_harness_sha256']
runtime = {}
for folder, evidence in packet['evidence'].items():
    base = here / folder
    assert sha(base / 'receipt.json') == evidence['receipt_sha256']
    receipt = read(base / 'receipt.json')
    assert receipt['exit'] == 0 and receipt['source_unchanged'] and receipt['pins'] == receipt['pins_after']
    assert receipt['pins']['install_verified_dsh.py'] == packet['source_sha256']
    for name, digest in receipt['pins'].items():
        assert sha(base / 'source' / name) == digest
        assert sha(here / 'candidates-v6-startup-v2' / name) == digest
    for name, digest in receipt['harness_pins'].items():
        assert sha(base / 'harness' / name) == digest
    for name, digest in evidence['raws'].items():
        assert sha(base / name) == receipt['raw_sha256'][name] == digest
    if 'development' in folder:
        raw = (base / 'stderr.txt').read_text()
        assert re.search(r'Ran 46 tests\b', raw)
        assert ('OK (skipped=43)' in raw) if 'windows' in folder else raw.rstrip().endswith('OK')
        runtime[folder] = 'Windows3PASS43skip' if 'windows' in folder else 'Linux46PASS0skip'
    else:
        lines = (base / 'stdout.txt').read_text().splitlines()
        result = json.loads(lines[-1])
        assert result['status'] == 'PASS_DIAGNOSTIC_ONLY'
        assert result['HOME_unchanged'] and result['HOME'] == '/home/tester'
        assert not result['source_import_injection'] and not result['worker_identity_injection']
        assert result['network'] == 'none' and not result['account_mounts']
        assert result['historical_pins_before'] == result['historical_pins_after']
        assert result['duplicate_start_same_terminal'] and result['local_prefix_and_launcher_absent']
        assert result['temporary_extraction_removed']
        terminal = result['terminal']
        canonical = (json.dumps(terminal, sort_keys=True, allow_nan=False) + '\n').encode()
        assert len(canonical) == evidence['terminal_bytes'] == result['terminal_bytes'] <= 32768
        assert hashlib.sha256(canonical).hexdigest() == evidence['terminal_raw_sha256'] == result['terminal_raw_sha256'] == result['job_pins']['result.json']
        assert terminal['source_sha256'] == packet['source_sha256'] and terminal['installed'] is False and terminal['install'] is None
        controls = result['actual_cli_owned_result_corruption_controls']
        assert result['real_terminal_restored_exactly']
        assert controls == evidence['actual_cli_rejection_controls']
        assert all(r['status'] == 'JOB_UNKNOWN' and r['relaunch'] is False for r in controls)
        if 'missing' in folder:
            assert terminal['status'] == 'JOB_FAILED' and terminal['phase'] == 'wheel-acquire'
            assert terminal['error'] == 'FileNotFoundError' and terminal['diagnostic'] is terminal['verification'] is None
            assert len(controls) == 5
        else:
            assert terminal['status'] == 'JOB_SUCCEEDED'
            diagnostic = terminal['diagnostic']
            assert diagnostic['account_files_read'] is False and diagnostic['model_calls'] == 0
            probe, = diagnostic['probe_diagnostics']
            assert probe['check'] == 'version' and probe['cap_seconds'] == 15 and probe['status'] == 'passed'
            assert 1 <= len(probe['samples']) <= 5
            assert len(json.dumps(probe['samples'], allow_nan=False).encode()) <= 16384
            for sample in probe['samples']:
                if sample['available']:
                    assert len(sample['threads']) <= 4 and sample['directory_entries_examined'] <= 5
            assert terminal['verification']['status'] == 'diagnostic-verified'
        runtime[folder] = {'status': terminal['status'], 'bytes': len(canonical), 'rejection_controls': len(controls)}
statics = read(here / packet['statics']['path'])
assert len(statics['checks']) == 2 and all(row['exit'] == 0 for row in statics['checks'])
out = here / 'v6-v2-root-review-01a16039.json'
assert not out.exists()
out.write_text(json.dumps({
    'status': 'CLEAR_LOCAL_DIAGNOSTIC_ONLY_FOR_NORMAL_DEPLOY_PROPOSAL',
    'packet_sha256': sha(packet_path), 'source_sha256': sha(source_path),
    'source_old36_and_runner3_AST_reuse_verified': True,
    'changed_original_functions': sorted(changed), 'runtime': runtime,
    'each_source_raw_and_epoch_specific_harness_snapshot_exact': True,
    'harness_epoch_addendum_sha256': sha(epoch),
    'audit_helper_draft_stops': 'Preserved initial-path-stop and initial-key-stop helpers: incorrect extra-test snapshot path and raw-summary key were corrected after inventory/key inspection, without changing source/tests/raw or repeating runtime.',
    'review': 'Read c9 timer/procfs/sampler/runner/lifecycle and complete v2 closed-terminal delta and seven new status tests. Main-thread absolute nested20ms timer restores reduced outer time; same newly owned PID identity; bounded4threads/5entries/5samples; no raw comm/syscall args or unknown wchan. Closed failure/success top fields, shared sample schemas, fixed errors and metadata-only verification. Every public install/check-installed path refused; version only.',
    'limits': 'No router change or readiness, no installed success, no cause established for prior router failures. Isolated syntax/import-name and format checks only; no strict full-repo lint/mypy claim. Private same-UID files are not a security isolation boundary. Independent final peer and normal tested deploy/rollback remain required.'
}, indent=2) + '\n')
print(json.dumps({'receipt': str(out), 'sha256': sha(out), 'runtime': runtime}))
