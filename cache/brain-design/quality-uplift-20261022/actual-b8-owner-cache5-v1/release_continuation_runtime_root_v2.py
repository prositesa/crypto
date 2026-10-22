"""Freeze a fresh published actual epoch and release exactly the reviewed continuation."""
import hashlib
import json
import subprocess
from pathlib import Path
H = Path(__file__).resolve().parent; R = Path('C:/Users/NSDAA/CRYPTO')
C = H.parent / 'original-record-cohort-v1/current-adoption-doc-only-v1'
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
load = lambda p: json.loads(p.read_bytes())
git = lambda *a: subprocess.check_output(['git', '--no-optional-locks', '-c', 'core.fsmonitor=false', *a], cwd=R).decode()
fixed = {
 'runtime-continuation-harness-completed-root-metadata-review-v2.json': '0ab4bee3cbc99957e93930ecd1031021a575ae1157d20437e3242b1ae665dbd6',
 'runtime-continuation-harness-independent-metadata-review-worker-v1.json': 'd37cbdc617736dbaae2fefe2633cb233b628196612a4a34e6402fddbaf961bd6',
 'test-repair-source-static-completed-root-review-v1.json': '3fa4c853bf95d8dab0ad25c49ad5df7d7dc50c7a35bd2aa47dddf0a5f0dae1e9',
 'test-repair-source-static-independent-peer-r11-v1.json': 'b840ef2cef488855eddcca8c6087ed81d0a1607c733909f96911610f444356d5',
 'run_b8_owner_continuation_host_linux_01a16039_v2.py': '0b9a5a27de400b644f25e5614bf1391d236981032abed6bb7e834d334a052b2b',
 'run_b8_owner_continuation_inner_linux_01a16039_v2.py': 'bbe198a8321c9b7209ccdb121438eec0570b9182bcfa4391e6f9ced86c43abf5',
 'runtime-plan-v2.json': '96e824ca6f9add88711ad2ff5a31a2106375cc69f7212f38681ae9ec2dfe7420',
 'runtime-input-pins-v2.json': 'abeebcf67b4520e6030cdb57fa530f5f0b847938a346130a855b8e9bccadb377',
 'test-expectation-repair-source-static-packet-linux-01a16039-v1.json': '509aeb96fa2c671665939fe5b1a5213b3f52b67e6a6168f2f1dced0da22ccf8f'}
assert all(sha(H / n) == d for n, d in fixed.items())
head = git('rev-parse', 'HEAD').strip()
assert head.startswith('95036b51') and head == git('rev-parse', 'origin/main').strip() and git('status', '--porcelain') == ''
assert load(C / 'actual2-focus-checkpoint-sync-attempt1.json')['exit'] == 0
assert sha(C / 'actual-focused-independent-completed-peer-r11-v1.json') == '624b648329bee4b95c68c159175945015467edaf71d24fb62816181bcd535692'
names = set(git('ls-files', '--cached', '--others', '--exclude-standard', '-z').split('\0')) - {''}
assert len(names) == 984 and '.claude/settings.json' in names
names.remove('.claude/settings.json')
assert len(names) == 983
assert all('.claude' not in Path(n).parts and not Path(n).name.lower().startswith('.env') for n in names)
pins = {n: sha(R / n) for n in sorted(names)}
memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
same = {str(memory / n): sha(memory / n) for n in ['MEMORY.md', 'project_ai-trader-desktop.md']}
gp = H / 'actual-guard-continuation-root-v2.json'; assert not gp.exists()
guard = {'schema': 'b8-owner.actual-guard.v1', 'workspace': str(R), 'branch': 'main', 'head': head,
 'origin_main': head, 'git_status_porcelain': '', 'actual_filtered_file_count': len(pins),
 'actual_source_pins': pins, 'shared_memory_pins': same,
 'excluded_tracked_Claude_config_git_metadata': git('ls-files', '-s', '--', '.claude/settings.json'),
 'scope': 'Fresh actual epoch after published cohort2 focus checkpoint; old981 guard is historical only. Root remains sole actual writer and freezes actual/HF/SAME2/manualsync through terminal root+peer reviews.'}
gp.write_bytes((json.dumps(guard, indent=2) + '\n').encode())
rp = H / 'runtime-continuation-root-release-v2.json'; assert not rp.exists()
release = {'status': 'ROOT_RELEASE_B8_OWNER_V2_CONTINUATION_THREE_PLUS_THREE_FULL',
 'host_sha256': fixed['run_b8_owner_continuation_host_linux_01a16039_v2.py'],
 'inner_sha256': fixed['run_b8_owner_continuation_inner_linux_01a16039_v2.py'],
 'plan_sha256': fixed['runtime-plan-v2.json'], 'runtime_input_pins_sha256': fixed['runtime-input-pins-v2.json'],
 'source_static_packet_sha256': fixed['test-expectation-repair-source-static-packet-linux-01a16039-v1.json'],
 'root_source_static_review_path': str(H / 'test-repair-source-static-completed-root-review-v1.json'),
 'root_source_static_review_sha256': fixed['test-repair-source-static-completed-root-review-v1.json'],
 'independent_source_static_review_path': str(H / 'test-repair-source-static-independent-peer-r11-v1.json'),
 'independent_source_static_review_sha256': fixed['test-repair-source-static-independent-peer-r11-v1.json'],
 'actual_guard_path': str(gp), 'actual_guard_sha256': sha(gp), 'metadata_review_pins': fixed,
 'max_one_private_functional_job': True,
 'limits': 'Exactly freshAMD-A3 and other3full66 once, original old63 reused only by paired projection. No old52/139/87 suites, retries, source fixes, actual adoption, CFE-S01 opening or phase/provider/Clock authority. Root+different execution peer close terminal before edits.'}
rp.write_bytes((json.dumps(release, indent=2) + '\n').encode())
print(json.dumps({'guard_sha256': sha(gp), 'release_sha256': sha(rp), 'filtered': len(pins), 'head': head}))
