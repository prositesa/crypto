"""Normal frozen Linux snapshot; exact3 candidate overlays; only justified9 checks."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

root, source = Path('/work'), Path('/src')
here = source/'.cache/p4-impl/R11/resume-20261019/native-guard-policy-binding-v1/import-runtime-v21'
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
freeze = json.loads((here/'before-repair2.json').read_bytes())
candidate = json.loads((here/'candidate.json').read_bytes())
assert sha(here/'candidate.json') == 'da46278d4aff1aeeb3c5255ecf9838afcdac753c281dab37bf990b1b4c7a6591'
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
    'tests/unit/ctl/test_native_guard_policy_binding.py::test_early_metadata_preseed_stops_real_owner_before_donor_call',
    'tests/unit/ctl/test_native_guard_policy_binding.py::test_first_concurrent_paper_and_simulation_owners_share_original_metadata',
]

command = [sys.executable, '-m', 'pytest', '-p', 'scripts.linux_gate', '--linux-gate-report',
    '/scratch/report-repair2.json', '--basetemp=/scratch/basetemp', '--continue-on-collection-errors',
    '-o', 'verbosity_assertions=2', '--tb=line', '-q', *tests]
print('IMPORT-RUNTIME-REPAIR2-COMMAND '+json.dumps(command),flush=True)
done = subprocess.run(command, cwd=root, check=False, timeout=1200)
report = json.loads(Path('/scratch/report-repair2.json').read_bytes())
assert report['exit_status'] == done.returncode
stable = all(sha(root/p) == digest for p,digest in expected.items()) and all(sha(source/p) == digest for p,digest in freeze['pins'].items())
result = {'candidate_sha256':sha(here/'candidate.json'), 'freeze_sha256':sha(here/'before-repair2.json'),
    'actual_source969_and_overlay969_stable':stable, 'pytest_command':command,'report':report,
    'expected_cases':2,'source_edits_or_actual_acceptance':False}
print('IMPORT-RUNTIME-REPAIR2-RESULT '+json.dumps(result),flush=True)
assert stable
raise SystemExit(done.returncode)
