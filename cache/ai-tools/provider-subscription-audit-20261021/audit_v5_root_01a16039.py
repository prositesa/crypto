"""Independent read-only pin, original-test, actual-CLI and provenance audit."""
import ast
import copy
import hashlib
import json
from pathlib import Path

here = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
packet_path = here / 'v5-diagnostic-candidate-packet-01a16039.json'
assert sha(packet_path) == 'bb574f58bd7a73341db425408fd7677e388af9be594f637d5d7aa5374a5e5413'
packet = json.loads(packet_path.read_text())
candidate = here / packet['candidate']
for name, digest in packet['candidate_pins'].items():
    assert sha(candidate / name) == digest
for name, digest in packet['evidence_pins'].items():
    assert sha(here / name) == digest
assert sha(here / 'install_verified_dsh.py') == packet['generic_actual_v4f_unchanged_sha256']
old_tests = ast.parse((here / 'candidates-v4f/test_install_verified_dsh.py').read_bytes())
new_tests = ast.parse((candidate / 'test_install_verified_dsh.py').read_bytes())
def functions(tree):
    return {c.name + '.' + n.name: n for c in tree.body if isinstance(c, ast.ClassDef)
            for n in c.body if isinstance(n, ast.FunctionDef)}
old, new = functions(old_tests), functions(new_tests)
original_cases = [name for name in old if name.split('.')[-1].startswith('test_')]
assert len(original_cases) == 58
assert all(ast.dump(old[name]) == ast.dump(new[name]) for name in original_cases)
setup = copy.deepcopy(new['AsyncJobTests.setUp'])
calls = [n for n in setup.body if isinstance(n, ast.Expr) and isinstance(n.value, ast.Call)
         and isinstance(n.value.func, ast.Name) and n.value.func.id == 'seed_previous_v1']
assert len(calls) == 1
setup.body.remove(calls[0])
assert ast.dump(old['AsyncJobTests.setUp']) == ast.dump(setup)
new_cases = [name for name in new if name.split('.')[-1].startswith('test_') and name not in old]
assert len(new_cases) == 18
live_identity = json.loads((here / 'router-v1-terminal-identity-01a16039.json').read_text())
previous = json.loads((candidate / 'previous-v1-records.json').read_text())
assert live_identity['exit'] == 0 and not live_identity['job_launch']
assert previous == live_identity['result']['records'] == packet['exact_previous_pins']
for row in previous.values():
    raw = (json.dumps(row['value'], sort_keys=True, allow_nan=False) + '\n').encode()
    assert len(raw) == row['size'] and hashlib.sha256(raw).hexdigest() == row['sha256']
runtime = {}
for name, pin in packet['validation']['receipts'].items():
    path = here / pin['path']
    assert sha(path) == pin['sha256']
    receipt = json.loads(path.read_text())
    assert receipt['exit'] == 0 and receipt['candidate_pins'] == packet['candidate_pins']
    assert receipt['network'] == 'none' and not receipt['account_mounts'] and not receipt['HOME_override']
    assert receipt['router_commands'] == 0
    for raw_name, digest in receipt['raw_sha256'].items():
        assert sha(here / raw_name) == digest
    if name.endswith('tests'):
        text = (here / receipt['stderr']).read_text()
        assert 'Ran 76 tests in ' in text
        assert text.rstrip().endswith('OK' if name == 'linux-tests' else 'OK (skipped=36)')
        runtime[name] = {'cases': 76, 'passed': 76 if name == 'linux-tests' else 40,
                         'skipped': 0 if name == 'linux-tests' else 36}
        continue
    assert receipt['image_id'] == 'sha256:6be338f89ab4a3dff7328ad516db6cceb970f0dbf5c1e407f4ddb125bf79445e'
    rows = [json.loads(line) for line in (here / receipt['stdout']).read_text().splitlines()]
    result = rows[-1]
    assert result['status'] == 'passed' and result['real_CLI']
    assert not result['source_or_identity_or_downloader_injection']
    assert result['synthetic_historical_v1_fixture'] and result['old_records_and_source_unchanged']
    assert result['duplicate_start_no_relaunch'] and result['HOME_unchanged'] and result['model_calls'] == 0
    terminal = result['terminal']
    assert terminal['source_sha256'] == packet['candidate_pins']['install_verified_dsh.py']
    assert terminal['install_budget_seconds'] == 900 and terminal['verification_budget_seconds'] == 90
    raw = (json.dumps(terminal, sort_keys=True, allow_nan=False) + '\n').encode()
    assert len(raw) == packet['validation']['actual_CLI'][name]['terminal_canonical_bytes'] <= 32768
    assert hashlib.sha256(raw).hexdigest() == packet['validation']['actual_CLI'][name]['terminal_sha256']
    if name == 'missing':
        assert terminal['status'] == 'JOB_FAILED' and terminal['error'] == 'FileNotFoundError'
        assert terminal['install'] is None and terminal['verification'] is None
    else:
        assert terminal['status'] == 'JOB_SUCCEEDED'
        for operation, expected in (('install', 'installed'), ('verification', 'verified')):
            value = terminal[operation]
            assert value['status'] == expected
            probes = value['probe_diagnostics']
            assert [p['check'] for p in probes] == ['version', 'help']
            assert [p['cap_seconds'] for p in probes] == [15, 20]
            assert all(p['status'] == 'passed' and p['exit'] == 0 and p['stderr_bytes'] == 0 for p in probes)
    runtime[name] = {'status': terminal['status'], 'terminal_bytes': len(raw)}
out = here / 'v5-diagnostic-root-review-01a16039.json'
assert not out.exists()
out.write_text(json.dumps({'status': 'CLEAR_LOCAL_SOURCE_TEST_PRESERVATION_AND_ACTUAL_CLI_PROOFS',
    'packet_sha256': sha(packet_path), 'candidate_pins': packet['candidate_pins'],
    'old58_test_methods_AST_exact': True, 'one_explicit_previous_fixture_setup_addition_only': True,
    'new18_controls_reviewed': True, 'previous_public_fixture_matches_pure_router_read': True,
    'all_candidate_evidence_receipt_and_raw_pins_exact': True, 'runtime': runtime,
    'audit_repair': 'Initial read-only pass reached CLI byte-size assertion then stopped because it omitted the canonical newline. Corrected auditor to the actual on-disk JSON format only; no candidate, evidence or runtime changed.',
    'source_review': 'Read recovery guards, child_run, safe diagnostics, smoke and worker lifecycle. Exact previous FAILED records/source/free lock and absent publications checked before allocation and again in worker; historical v5 returns before absence guards. No old job takeover or signal. Same process/stream/time limits. Diagnostics retain closed classes, counts and hashes; no output text. New controls include real drain/wait timeout and explicitly mocked owned cleanup timeout.',
    'limits': 'This audit is local sterile ARM64 evidence with a seeded historical public fixture. Router cause remains unknown and no v5 router installation is claimed. Independent second review and reviewed normal deploy still pending.'}, indent=2)+'\n')
print(json.dumps({'receipt': str(out), 'sha256': sha(out), 'runtime': runtime}))
