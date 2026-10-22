"""Apply one published, paired-reviewed policy test and run its full affected module."""
import hashlib
import json
import runpy
import subprocess
import time
from pathlib import Path
H = Path(__file__).resolve().parent; ROOT = H.parents[5]
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
read = lambda p: json.loads(p.read_bytes())
git = lambda *a: subprocess.check_output(['git', '--no-optional-locks', '-c', 'core.fsmonitor=false', *a], cwd=ROOT).decode().strip()
head = git('rev-parse', 'HEAD')
assert head.startswith('9115f505') and head == git('rev-parse', 'origin/main') and not git('status', '--porcelain')
fixed = {'source-static-packet-linux-01a16039-v1.json': 'ba0272ba8cf6c44947378aa31a8fcf9deef230cc3ca8d156875a18c5e2bf8176', 'source-static-completed-root-review-v1.json': 'f5625823845333c637714bfd01103800e4b019656054ccda5bd79f5e5061b30b', 'source-static-independent-peer-r11-v1.json': '2029df82759b2dd6b4629d4733591429247099a3f4b66e2fbfb4b32f95211f33'}
assert all(sha(H / n) == h for n, h in fixed.items())
claim = H.parent / 'hash-policy-one-actual-pre-adoption-claim-root-v1.json'
assert sha(claim) == '64af59908add2b573f4e92abd5193d51f4c54f3c6a6e805b78a42844ea5fff6d'
p = read(H / 'source-static-packet-linux-01a16039-v1.json'); rel = p['exact_one_actual_candidate_path']
assert sha(ROOT / rel) == p['original_sha256'] == read(claim)['preimage_sha256']
assert sha(H / 'candidate' / rel) == p['candidate_sha256']
expected = {n: sha(ROOT / n) for n in git('ls-files').splitlines()}; assert len(expected) == 982
(ROOT / rel).write_bytes((H / 'candidate' / rel).read_bytes()); expected[rel] = p['candidate_sha256']
assert git('diff', '--name-only') == rel
status = git('status', '--porcelain')
memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
same = {str(memory / n): sha(memory / n) for n in ['MEMORY.md', 'project_ai-trader-desktop.md']}
extra = {'.claude/settings.local.json': sha(ROOT / '.claude/settings.local.json')}
inventory = runpy.run_path(str(H.parent.parent / 'native-configured-binding-v1/observe_whole_freeze_v1.py'), run_name='metadata_only')['inventory']
label = 'R11-FUNDING-HASH-POLICY'
command = ['C:/Python314/python.exe', '-I', 'scripts/linux_gate.py', 'pytest', '--label', label, '--leg', 'B', '--', '--tb=line', '-vv', rel]
freeze = {'head': head, 'label': label, 'run': 'run-0001', 'expected982_pins': expected, 'same2_pins': same, 'hash_only_extras': extra, 'status': status, 'source_review_pins': fixed, 'claim_sha256': sha(claim), 'command': command, 'ledger_sha256': sha(ROOT / 'scripts/linux_ledger.json'), 'test_scope': 'Full affected old scope-law module plus new controls; prior other51modules/NEW40 unchanged and not repeated. 149old+18new is forecast only, runtime observed.'}
def stable():
 assert all(sha(ROOT / n) == h for n, h in expected.items()) and all(sha(Path(n)) == h for n, h in same.items())
 assert all(sha(ROOT / n) == h for n, h in extra.items()) and inventory() == set(expected) | set(extra) and len(inventory()) == 983
 assert git('rev-parse', 'HEAD') == git('rev-parse', 'origin/main') == head and git('status', '--porcelain') == status
stable()
fp = H / 'actual-scope-before-root-v1.json'; assert not fp.exists(); fp.write_bytes((json.dumps(freeze, indent=2) + '\n').encode())
print(json.dumps({'event': 'ONE_POLICY_TEST_ADOPTED_NORMAL_FULL_SCOPE_RUNNING', 'freeze_sha256': sha(fp)}), flush=True)
started = time.monotonic()
with (H / 'actual-scope-host.stdout.txt').open('xb') as out, (H / 'actual-scope-host.stderr.txt').open('xb') as err: done = subprocess.run(command, cwd=ROOT, stdout=out, stderr=err)
stable()
rp = H / 'actual-scope-host-result-root-v1.json'; assert not rp.exists()
rp.write_bytes((json.dumps({'exit': done.returncode, 'seconds': round(time.monotonic() - started, 3), 'command': command, 'freeze_sha256': sha(fp), 'source982_SAME2_whole983_HEAD_origin_status_exact': True}, indent=2) + '\n').encode())
print(json.dumps({'receipt': str(rp), 'sha256': sha(rp), 'exit': done.returncode}), flush=True)
print((H / 'actual-scope-host.stdout.txt').read_text(encoding='utf-8')[-1200:])
raise SystemExit(done.returncode)
