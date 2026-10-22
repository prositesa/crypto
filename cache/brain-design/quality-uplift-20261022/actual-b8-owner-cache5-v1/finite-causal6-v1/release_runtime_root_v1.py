"""Release six finite one-case causal jobs after dual-closed continuation."""
import hashlib
import json
import subprocess
from pathlib import Path
H = Path(__file__).resolve().parent; B = H.parent; R = Path('C:/Users/NSDAA/CRYPTO')
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
load = lambda p: json.loads(p.read_bytes())
git = lambda *a: subprocess.check_output(['git', '--no-optional-locks', '-c', 'core.fsmonitor=false', *a], cwd=R).decode()
assert sha(B / 'runtime-continuation-completed-root-review-v2.json') == '113fd26e700e71b57e35bf9e91bc11d796828b16dbb38da7cf4e66549e9abce9'
assert sha(B / 'continuation-runtime-completed-independent-peer-r11-v2.json') == '25ef9d3cd49695abc517589b2f118da5d731d74f1d590eabad489d613fd05b22'
review = H / 'preparation-completed-root-source-harness-review-v1.json'
assert sha(review) == '4ee9005b1a9a713e379ea387403ef542504536e14dafab80da8e50cf3c1ec6f8'
assert sha(H / 'preparation-independent-source-harness-review-worker-v1.json') == 'fd367824e18eb72bed433e00be2f65741c2e4d537dca3ef07d72f1f613f400d1'
oldgp = B / 'actual-guard-continuation-root-v2.json'
assert sha(oldgp) == '7e6ac44cda1d47c7dd919ea7af55a119884825b17b4e71ea0c697f68ad4b6dab'
g = load(oldgp)
assert git('rev-parse', 'HEAD').strip() == git('rev-parse', 'origin/main').strip() == g['head']
assert git('status', '--porcelain') == ''
assert all(sha(R / n) == d for n, d in g['actual_source_pins'].items())
assert all(sha(Path(n)) == d for n, d in g['shared_memory_pins'].items())
names = set(git('ls-files', '--cached', '--others', '--exclude-standard', '-z').split('\0')) - {''}
names.remove('.claude/settings.json'); assert names == set(g['actual_source_pins']) and len(names) == 983
assert git('ls-files', '-s', '--', '.claude/settings.json') == g['excluded_tracked_Claude_config_git_metadata']
g['scope'] = 'Fresh root recheck and finite6 freeze after prior continuation root113f/peer25ef closure. Same published95036 actual983/SAME2 epoch; no stale981 assumptions.'
gp = B / 'actual-guard-finite-causal6-root-v1.json'; assert not gp.exists()
gp.write_bytes((json.dumps(g, indent=2) + '\n').encode())
packet = load(H / 'preparation-packet-v1.json')
rp = H / 'runtime-root-release-v1.json'; assert not rp.exists()
release = {'status': 'ROOT_RELEASE_B8_FINITE_CAUSAL6_AMD_A',
 'host_sha256': packet['host_sha256'], 'inner_sha256': packet['inner_sha256'], 'plan_sha256': packet['plan_sha256'],
 'preparation_packet_sha256': sha(H / 'preparation-packet-v1.json'),
 'root_review_path': str(review), 'root_review_sha256': sha(review),
 'independent_source_harness_peer_sha256': sha(H / 'preparation-independent-source-harness-review-worker-v1.json'),
 'actual_guard_path': str(gp), 'actual_guard_sha256': sha(gp),
 'prior_private_continuation_terminal_dualclosed': True,
 'scheduling': 'One private functional job at a time. Original normal whole runs on unchanged actual bytes; this finite private30 job edits no actual/source/memory/HEAD. No duration job overlaps.',
 'limits': 'Exactly6 finite AMD-A one-case jobs on original v1 source snapshots. Baseline selected6 already actualPASS; do not rerun original65 and never call it GREEN65. First oracle only; survivor/infra zero. No source repair/retry, later assertion donation, actual adoption or CFE phase acceptance. Close root+different peer terminal before edits.'}
rp.write_bytes((json.dumps(release, indent=2) + '\n').encode())
print(json.dumps({'release_sha256': sha(rp), 'guard_sha256': sha(gp), 'actual_filtered': len(names)}))
