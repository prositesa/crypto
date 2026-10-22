"""Normal frozen Linux snapshot; exact3 candidate overlays; only justified9 checks."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

root, source = Path('/work'), Path('/src')
here = source/'.cache/p4-impl/R11/resume-20261019/native-guard-policy-binding-v1/import-runtime-v20'
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
freeze = json.loads((here/'before-cache9.json').read_bytes())
candidate = json.loads((here/'candidate.json').read_bytes())
assert sha(here/'candidate.json') == 'e8ab981479cc744225e8eafdda09fbee41b47ece603ccc1f9b501f1c3bff2b22'
assert len(freeze['pins']) == 969
assert all(sha(root/p) == digest == sha(source/p) for p,digest in freeze['pins'].items())
expected = dict(freeze['pins'])
for name,row in candidate['paths'].items():
    assert sha(root/name) == row['old_sha256']
    data = (here/'source'/name).read_bytes()
    assert hashlib.sha256(data).hexdigest() == row['candidate_sha256']
    (root/name).write_bytes(data)
    expected[name] = row['candidate_sha256']
tests = [
    'tests/architecture/test_tripwires.py::test_no_import_time_side_effect_and_no_mutable_global_in_src',
    'tests/unit/ctl/test_native_guard_policy_binding.py::test_real_finalized_original_guard_publishes_exact_financial_positive',
    'tests/unit/ctl/test_native_guard_policy_binding.py::test_original_metadata_binder_cannot_be_bound_twice',
    'tests/unit/ctl/test_native_guard_policy_binding.py::test_early_metadata_preseed_stops_real_owner_before_donor_call',
    'tests/unit/ctl/test_native_guard_policy_binding.py::test_importing_guard_does_not_install_operation_metadata',
    'tests/unit/ctl/test_native_guard_policy_binding.py::test_repeated_actual_owner_construction_keeps_same_metadata',
    'tests/unit/ctl/test_native_guard_policy_binding.py::test_first_concurrent_paper_and_simulation_owners_share_original_metadata',
]
command = [sys.executable, '-m', 'pytest', '-p', 'scripts.linux_gate', '--linux-gate-report',
    '/scratch/report-cache9.json', '--basetemp=/scratch/basetemp', '--continue-on-collection-errors',
    '-o', 'verbosity_assertions=2', '--tb=line', '-q', *tests]
print('IMPORT-RUNTIME-CACHE9-COMMAND '+json.dumps(command),flush=True)
done = subprocess.run(command, cwd=root, check=False, timeout=1200)
report = json.loads(Path('/scratch/report-cache9.json').read_bytes())
assert report['exit_status'] == done.returncode
stable = all(sha(root/p) == digest for p,digest in expected.items()) and all(sha(source/p) == digest for p,digest in freeze['pins'].items())
result = {'candidate_sha256':sha(here/'candidate.json'), 'freeze_sha256':sha(here/'before-cache9.json'),
    'actual_source969_and_overlay969_stable':stable, 'pytest_command':command,'report':report,
    'expected_cases':9,'source_edits_or_actual_acceptance':False}
print('IMPORT-RUNTIME-CACHE9-RESULT '+json.dumps(result),flush=True)
assert stable
raise SystemExit(done.returncode)
