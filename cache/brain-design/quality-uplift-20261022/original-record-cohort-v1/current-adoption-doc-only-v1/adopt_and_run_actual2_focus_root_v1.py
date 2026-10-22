"""Adopt only the published two-file claim and run the original focused Linux CLI."""
import hashlib
import json
import runpy
import subprocess
import time
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
H = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
load = lambda p: json.loads(p.read_bytes())
git = lambda *a: subprocess.check_output(['git', '--no-optional-locks', '-c', 'core.fsmonitor=false', *a], cwd=ROOT).decode().strip()
claim_path = H / 'actual2-pre-adoption-root-claim-v1.json'
assert sha(claim_path) == 'c06e8847187fb5835026dd193c086aa9f7edf990163340cc8ee6051ed9208502'
claim = load(claim_path)
assert sha(H / 'actual2-claim-sync-attempt1.json') == '0885121e6a31be075f0bd244e4dfb9a0a04425db2fa98864257df85f6bc0a3fb'
assert load(H / 'actual2-claim-sync-attempt1.json')['exit'] == 0
head = git('rev-parse', 'HEAD')
assert head.startswith('7704e440') and head == git('rev-parse', 'origin/main') and not git('status', '--porcelain')
assert all(sha(ROOT / n) == d for n, d in claim['paired_source_static_pins'].items())
targets = claim['new_paths_and_desired_raw_sha256']
assert len(targets) == 2 and all(not (ROOT / n).exists() and sha(H / 'source' / n) == d for n, d in targets.items())
before = {n: sha(ROOT / n) for n in git('ls-files').splitlines()}
assert len(before) == 982
prior_path = ROOT / '.cache/linux-gate/R11-FUNDING-KNOWLEDGE-CANONICAL/run-0001/summary.json'
prior = load(prior_path)
assert prior['verdict'] == 'GREEN' and prior['findings'] == []
assert sha(ROOT / 'scripts/linux_ledger.json') == prior['ledger_sha256'] == '0e2b85488931d7e807baaccea0b5aee5a41385072fa241c0f6e15efbd2ef59aa'
assert prior['baseline_sha256'] == '41f3dfa99dda77dc2ccaedaa4a867903b062c316bddc6c01f3314d6caf733cdb'
assert all(sha(ROOT / n) == d for n, d in prior['locks'].items())
image = subprocess.check_output(['docker', 'image', 'inspect', prior['image']['tag'], '--format', '{{.Id}}'], cwd=ROOT).decode().strip()
assert image == prior['image']['id'] == 'sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
label = 'R11-RECORDED-COHORT-FOCUS-B'
assert not (ROOT / '.cache/linux-gate' / label / 'run-0001').exists()
selectors = ['tests/unit/brain/test_calibration_cohort.py',
 'tests/architecture/test_tripwires.py::test_no_host_clock_read_outside_the_clock_module',
 'tests/architecture/test_tripwires.py::test_no_import_time_side_effect_and_no_mutable_global_in_src',
 'tests/architecture/test_tripwires.py::test_step_1b_scope_law_holds_in_src',
 'tests/architecture/test_tripwires.py::test_no_code_rule_is_silenced_with_noqa_in_src']
command = ['C:/Python314/python.exe', '-I', 'scripts/linux_gate.py', 'pytest', '--leg', 'B', '--label', label, '--', *selectors, '-vv']
for n in targets:
 (ROOT / n).parent.mkdir(parents=True, exist_ok=True)
 (ROOT / n).write_bytes((H / 'source' / n).read_bytes())
expected = before | targets
assert len(expected) == 984 and not git('diff', '--name-only')
status = git('status', '--porcelain')
assert set(status.splitlines()) == {'?? ' + n for n in targets}
memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
same = {str(memory / n): sha(memory / n) for n in ['MEMORY.md', 'project_ai-trader-desktop.md']}
extras = {'.claude/settings.local.json': sha(ROOT / '.claude/settings.local.json')}
inventory = runpy.run_path(str(ROOT / '.cache/p4-impl/R11/resume-20261019/native-configured-binding-v1/observe_whole_freeze_v1.py'), run_name='metadata_only')['inventory']
def stable():
 assert all(sha(ROOT / n) == d for n, d in expected.items())
 assert all(sha(Path(n)) == d for n, d in same.items()) and all(sha(ROOT / n) == d for n, d in extras.items())
 assert inventory() == set(expected) | set(extras) and len(inventory()) == 985
 assert git('rev-parse', 'HEAD') == git('rev-parse', 'origin/main') == head and git('status', '--porcelain') == status
stable()
fp = H / 'actual2-focus-before-root-v1.json'
assert not fp.exists()
freeze = {'head': head, 'label': label, 'run': 'run-0001', 'pins': expected,
 'shared_memory_pins': same, 'ignored_extra_file_pins_hash_only_no_config_content': extras,
 'expected_snapshot_regular_files': 985, 'status': status, 'image': image,
 'ledger_sha256': prior['ledger_sha256'], 'baseline_sha256': prior['baseline_sha256'],
 'locks': prior['locks'], 'prior_green_summary_sha256': sha(prior_path),
 'claim_sha256': sha(claim_path), 'source_static_basis_pins': claim['paired_source_static_pins'],
 'candidate_pins': targets, 'command': command,
 'scope': 'New actual two-file pure L0 submitted recorded cohort audit; no operational LE, qualified cohort, fit, activation, Clock/UTC/source truth or financial authority. Counts observed only; old cache74 not transferred.'}
fp.write_bytes((json.dumps(freeze, indent=2) + '\n').encode())
print(json.dumps({'event': 'ACTUAL_COHORT2_ADOPTED_FOCUSED_NORMAL_B_RUNNING', 'freeze_sha256': sha(fp), 'actual_files': 984, 'snapshot_files': 985}), flush=True)
started = time.monotonic()
with (H / 'actual2-focus-host.stdout.txt').open('xb') as out, (H / 'actual2-focus-host.stderr.txt').open('xb') as err:
 done = subprocess.run(command, cwd=ROOT, stdout=out, stderr=err)
stable()
rp = H / 'actual2-focus-host-result-root-v1.json'
assert not rp.exists()
rp.write_bytes((json.dumps({'exit': done.returncode, 'command': command, 'seconds': round(time.monotonic() - started, 3),
 'freeze_sha256': sha(fp), 'actual984_SAME2_whole985_hashonly_HEAD_origin_status_exact': True,
 'root_and_independent_completed_audits_required_before_edits': True}, indent=2) + '\n').encode())
print(json.dumps({'receipt': str(rp), 'sha256': sha(rp), 'exit': done.returncode}), flush=True)
print((H / 'actual2-focus-host.stdout.txt').read_text(encoding='utf-8')[-1800:])
print((H / 'actual2-focus-host.stderr.txt').read_text(encoding='utf-8')[-1000:])
raise SystemExit(done.returncode)
