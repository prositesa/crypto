"""One justified normal whole gate after paired focused3387 union and published fix."""
import hashlib
import json
import runpy
import subprocess
import time
from pathlib import Path
ROOT = Path('C:/Users/NSDAA/CRYPTO'); H = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
read = lambda p: json.loads(p.read_bytes())
git = lambda *a: subprocess.check_output(['git', '--no-optional-locks', '-c', 'core.fsmonitor=false', *a], cwd=ROOT).decode().strip()
head = git('rev-parse', 'HEAD')
assert head.startswith('a81f5fbd') and head == git('rev-parse', 'origin/main') and not git('status', '--porcelain')
child = H / 'hash-import-policy-repair-v1'
assert sha(child / 'actual-scope167-and-union-completed-root-v1.json') == 'ccf5a1845422b9ac44815c4ea915c5f69f35041f6995d77b904c0268208e6238'
assert sha(child / 'actual-scope-independent-completed-peer-r11-v1.json') == 'a6a6a6778c39962d3726be5ce96e738b324f4560c9f50cfc37c93b5057fa5fbf'
assert sha(H / 'scope167-checkpoint-and-whole-claim-root-v1.json') == 'dba10a08ab4ae1546e021ec3e2300845a4891eb86efdbf01048753e03f894b3c'
assert all(sha(ROOT / n) == d for n, d in read(H / 'source-static-packet-v4.json')['candidate_pins'].items())
assert sha(ROOT / 'tests/unit/binance_read/test_scope_law.py') == 'ae9f1204917e1c5e99e2409ba5bd7240eecb7639e226baec58b34be875dd2d72'
prior = ROOT / '.cache/linux-gate/R11-QUALITY-FUNDING-CANONICAL/run-0002/summary.json'
previous = read(prior); assert previous['verdict'] == 'GREEN' and previous['findings'] == []
ledger = sha(ROOT / 'scripts/linux_ledger.json'); assert ledger == previous['ledger_sha256'] == '0e2b85488931d7e807baaccea0b5aee5a41385072fa241c0f6e15efbd2ef59aa'
baseline = previous['baseline_sha256']; assert baseline == '41f3dfa99dda77dc2ccaedaa4a867903b062c316bddc6c01f3314d6caf733cdb'
assert all(sha(ROOT / n) == d for n, d in previous['locks'].items())
image = subprocess.check_output(['docker', 'image', 'inspect', '--format', '{{.Id}}', previous['image']['tag']], cwd=ROOT).decode().strip()
assert image == previous['image']['id'] == 'sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
pins = {n: sha(ROOT / n) for n in git('ls-files').splitlines()}; assert len(pins) == 982
inventory = runpy.run_path(str(H.parent / 'native-configured-binding-v1/observe_whole_freeze_v1.py'), run_name='metadata_only')['inventory']
extras = {'.claude/settings.local.json': sha(ROOT / '.claude/settings.local.json')}
memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
same = {str(memory / n): sha(memory / n) for n in ['MEMORY.md', 'project_ai-trader-desktop.md']}
label = 'R11-FUNDING-KNOWLEDGE-CANONICAL'
freeze = {'head': head, 'label': label, 'run': 'run-0001', 'pins': pins, 'shared_memory_pins': same, 'ignored_extra_file_pins_hash_only_no_config_content': extras, 'expected_snapshot_regular_files': 983, 'image': image, 'ledger_sha256': ledger, 'baseline_sha256': baseline, 'prior_green_summary_sha256': sha(prior), 'prior_green_directory': str(prior.parent), 'source_static_packet_sha256': sha(H / 'source-static-packet-v4.json'), 'focused_union_root_sha256': sha(child / 'actual-scope167-and-union-completed-root-v1.json'), 'focused_union_peer_sha256': sha(child / 'actual-scope-independent-completed-peer-r11-v1.json'), 'count_policy': 'Observe completed raw counts; no successful individual IDs from nonverbose whole. Originalknown5FAIL+3collect/115skip and6mypy exact only.', 'scope': 'Only supplied unqualified historical body/page knowledge facts and explicit narrow sha256 import policy. No native Clock lineage, UTC/currentness/risk admission authority, fullR11/69/18P/ENTRY/actualSI3/B8/providers/learning/economics acceptance.'}
def stable():
 assert all(sha(ROOT / n) == d for n, d in pins.items())
 assert all(sha(Path(n)) == d for n, d in same.items()) and all(sha(ROOT / n) == d for n, d in extras.items())
 assert inventory() == set(pins) | set(extras) and len(inventory()) == 983
 assert git('rev-parse', 'HEAD') == git('rev-parse', 'origin/main') == head and not git('status', '--porcelain')
stable()
fp = H / 'facts-whole-before-root-v1.json'; assert not fp.exists() and not (ROOT / '.cache/linux-gate' / label / 'run-0001').exists()
fp.write_bytes((json.dumps(freeze, indent=2) + '\n').encode())
command = ['C:/Python314/python.exe', '-I', 'scripts/linux_gate.py', 'gate', '--label', label]
print(json.dumps({'event': 'FACTS_WHOLE_RUNNING_ACTUAL982_SAME2_983_FROZEN', 'head': head, 'freeze_sha256': sha(fp), 'label': label}), flush=True)
started = time.monotonic()
with (H / 'facts-whole-host.stdout.txt').open('xb') as out, (H / 'facts-whole-host.stderr.txt').open('xb') as err: done = subprocess.run(command, cwd=ROOT, stdout=out, stderr=err)
stable()
rp = H / 'facts-whole-host-result-root-v1.json'; assert not rp.exists()
rp.write_bytes((json.dumps({'exit': done.returncode, 'command': command, 'seconds': round(time.monotonic() - started, 3), 'freeze_sha256': sha(fp), 'actual982_SAME2_whole983_hashonly_HEAD_origin_cleanstatus_exact': True, 'root_and_independent_completed_audits_required_before_edits': True}, indent=2) + '\n').encode())
print(json.dumps({'receipt': str(rp), 'sha256': sha(rp), 'exit': done.returncode}), flush=True)
print((H / 'facts-whole-host.stdout.txt').read_text(encoding='utf-8')[-2400:])
print((H / 'facts-whole-host.stderr.txt').read_text(encoding='utf-8')[-800:])
raise SystemExit(done.returncode)
