"""Run exactly one original whole gate after published dual-closed actual focus."""
import hashlib
import json
import runpy
import subprocess
import time
from pathlib import Path
R = Path('C:/Users/NSDAA/CRYPTO'); H = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
load = lambda p: json.loads(p.read_bytes())
git = lambda *a: subprocess.check_output(['git', '--no-optional-locks', '-c', 'core.fsmonitor=false', *a], cwd=R).decode().strip()
head = git('rev-parse', 'HEAD')
assert head.startswith('95036b51') and head == git('rev-parse', 'origin/main') and not git('status', '--porcelain')
fixed = {'actual2-focus-checkpoint-and-whole-claim-root-v1.json': 'c4ca096078b769dc0497cee4e3a08e68143e34dd1178b6bd3f5c0425772582dd',
 'actual2-focus-completed-root-review-v1.json': 'd761d21105f1b51a85647471d968832a75d588464fc0dcd70c0a1020e66170a5',
 'actual-focused-independent-completed-peer-r11-v1.json': '624b648329bee4b95c68c159175945015467edaf71d24fb62816181bcd535692'}
assert all(sha(H / n) == d for n, d in fixed.items())
sync = load(H / 'actual2-focus-checkpoint-sync-attempt1.json'); assert sync['exit'] == 0 and sync['head_before'] == head
oldfocus = load(H / 'actual2-focus-before-root-v1.json')
assert all(sha(R / n) == d for n, d in oldfocus['candidate_pins'].items())
prior_path = R / '.cache/linux-gate/R11-FUNDING-KNOWLEDGE-CANONICAL/run-0001/summary.json'
prior = load(prior_path); assert prior['verdict'] == 'GREEN' and prior['findings'] == []
assert sha(R / 'scripts/linux_ledger.json') == prior['ledger_sha256'] == '0e2b85488931d7e807baaccea0b5aee5a41385072fa241c0f6e15efbd2ef59aa'
assert prior['baseline_sha256'] == '41f3dfa99dda77dc2ccaedaa4a867903b062c316bddc6c01f3314d6caf733cdb'
assert all(sha(R / n) == d for n, d in prior['locks'].items())
image = subprocess.check_output(['docker', 'image', 'inspect', prior['image']['tag'], '--format', '{{.Id}}'], cwd=R).decode().strip()
assert image == prior['image']['id'] == 'sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
pins = {n: sha(R / n) for n in git('ls-files').splitlines()}; assert len(pins) == 984
inventory = runpy.run_path(str(R / '.cache/p4-impl/R11/resume-20261019/native-configured-binding-v1/observe_whole_freeze_v1.py'), run_name='metadata_only')['inventory']
extras = {'.claude/settings.local.json': sha(R / '.claude/settings.local.json')}
memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
same = {str(memory / n): sha(memory / n) for n in ['MEMORY.md', 'project_ai-trader-desktop.md']}
label = 'R11-RECORDED-COHORT-CANONICAL'
fp = H / 'actual2-whole-before-root-v1.json'
assert not fp.exists() and not (R / '.cache/linux-gate' / label / 'run-0001').exists()
def stable():
 assert all(sha(R / n) == d for n, d in pins.items())
 assert all(sha(Path(n)) == d for n, d in same.items()) and all(sha(R / n) == d for n, d in extras.items())
 assert inventory() == set(pins) | set(extras) and len(inventory()) == 985
 assert git('rev-parse', 'HEAD') == git('rev-parse', 'origin/main') == head and not git('status', '--porcelain')
stable()
freeze = {'head': head, 'label': label, 'run': 'run-0001', 'pins': pins,
 'shared_memory_pins': same, 'ignored_extra_file_pins_hash_only_no_config_content': extras,
 'expected_snapshot_regular_files': 985, 'image': image,
 'ledger_sha256': prior['ledger_sha256'], 'baseline_sha256': prior['baseline_sha256'], 'locks': prior['locks'],
 'prior_green_summary_sha256': sha(prior_path), 'prior_green_directory': str(prior_path.parent),
 'focused_root_sha256': fixed['actual2-focus-completed-root-review-v1.json'],
 'focused_peer_sha256': fixed['actual-focused-independent-completed-peer-r11-v1.json'],
 'claim_checkpoint_sha256': fixed['actual2-focus-checkpoint-and-whole-claim-root-v1.json'],
 'candidate_pins': oldfocus['candidate_pins'], 'status': '',
 'count_policy': 'Observe completed raw counts; no successful individual IDs or 3phase map from nonverbose whole. Originalknown5FAIL+3collect/115skip and6mypy exact only.',
 'scope': 'Only pure L0 submitted recorded cohort evidence audit. No operational LE/cohort qualification/n_eff/fit/scoring/activation/source Clock UTC truth/financial authority. Full R11 remains incomplete.'}
fp.write_bytes((json.dumps(freeze, indent=2) + '\n').encode())
command = ['C:/Python314/python.exe', '-I', 'scripts/linux_gate.py', 'gate', '--label', label]
print(json.dumps({'event': 'ACTUAL_COHORT2_ORIGINAL_WHOLE_RUNNING', 'freeze_sha256': sha(fp), 'head': head, 'actual': 984, 'snapshot': 985}), flush=True)
started = time.monotonic()
with (H / 'actual2-whole-host.stdout.txt').open('xb') as out, (H / 'actual2-whole-host.stderr.txt').open('xb') as err:
 done = subprocess.run(command, cwd=R, stdout=out, stderr=err)
stable()
rp = H / 'actual2-whole-host-result-root-v1.json'; assert not rp.exists()
rp.write_bytes((json.dumps({'exit': done.returncode, 'command': command, 'seconds': round(time.monotonic() - started, 3),
 'freeze_sha256': sha(fp), 'actual984_SAME2_whole985_hashonly_HEAD_origin_cleanstatus_exact': True,
 'root_and_independent_completed_audits_required_before_edits': True}, indent=2) + '\n').encode())
print(json.dumps({'receipt': str(rp), 'sha256': sha(rp), 'exit': done.returncode}), flush=True)
print((H / 'actual2-whole-host.stdout.txt').read_text(encoding='utf-8')[-2200:])
print((H / 'actual2-whole-host.stderr.txt').read_text(encoding='utf-8')[-1000:])
raise SystemExit(done.returncode)
