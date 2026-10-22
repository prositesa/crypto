"""Release exactly four unstarted finite jobs after diagnostic dualclosure."""
import hashlib
import json
import subprocess
from pathlib import Path
H = Path(__file__).resolve().parent; F = H.parent; B = F.parent; R = Path('C:/Users/NSDAA/CRYPTO')
D = R / '.cache/si-design/linux-vault-key-20261021/native-duration-prerequisite-v1'
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
load = lambda p: json.loads(p.read_bytes())
git = lambda *a: subprocess.check_output(['git', '--no-optional-locks', '-c', 'core.fsmonitor=false', *a], cwd=R).decode()
review = H / 'preparation-completed-root-source-harness-review-v3.json'
peer = H / 'source-harness-metadata-independent-peer-linux-01a16039-v3.json'
assert sha(review) == '3a67faed65e3c13433b724df1a5f2fd95877ef867bafe74c8f233ffde056643b'
assert sha(peer) == '93f02eae307037eb578ca8faf111eba14feea4d647bcc09d9810352ed03f9e97'
assert sha(H / 'preparation-packet-v3.json') == 'c3cc99337bab41a4dc88d435c2eb2ffcc8c1f4e715ef82368799619fd71e62a2'
assert sha(D / 'scope-stage-runtime-RED-completed-root-review-v1.json') == 'e059dce53d75f438c572b2502756414c81890a07653a39b12e22251cfbbca038'
assert sha(D / 'scope-stage-runtime-completed-independent-execution-peer-r11-v1.json') == '0064f8c5958a048bf99f6ce2fa5008a8e755fe3a564b3e5a748f023349e16db8'
assert load(D / 'scope-stage-runtime/epoch-1792664267269334200/terminal.json')['all_started_owned_names_absent_confirmed']
g = load(B / 'actual-guard-finite-causal5-root-v2.json')
assert git('rev-parse', 'HEAD').strip() == git('rev-parse', 'origin/main').strip() == g['head'] and git('status', '--porcelain') == ''
assert all(sha(R / n) == d for n, d in g['actual_source_pins'].items())
assert all(sha(Path(n)) == d for n, d in g['shared_memory_pins'].items())
names = set(git('ls-files', '--cached', '--others', '--exclude-standard', '-z').split('\0')) - {''}
names.remove('.claude/settings.json'); assert names == set(g['actual_source_pins']) and len(names) == 983
assert git('ls-files', '-s', '--', '.claude/settings.json') == g['excluded_tracked_Claude_config_git_metadata']
g['scope'] = 'Fresh root four-case freeze after Dscope diagnostic root+peer closure, current published95036 actual983/SAME2; BC01/02 official0 retained and never rerun.'
gp = B / 'actual-guard-finite-causal4-root-v3.json'; assert not gp.exists()
gp.write_bytes((json.dumps(g, indent=2) + '\n').encode())
release = load(H / 'runtime-release-template-v3.json')
release['status'] = 'ROOT_RELEASE_B8_FINITE_CAUSAL4_CONTINUATION_AMD_A'
release['preparation_packet_sha256'] = sha(H / 'preparation-packet-v3.json')
release['root_review_path'] = str(review); release['root_review_sha256'] = sha(review)
release['independent_source_harness_review_path'] = str(peer); release['independent_source_harness_review_sha256'] = sha(peer)
release['actual_guard_path'] = str(gp); release['actual_guard_sha256'] = sha(gp)
release['root_limits'] = 'Only BC03/04/05/06 fresh once; no BC01/BC02/baseline rerun or oldzero transfer. Private MAXONE, no Djob overlaps. Original normal whole retains same frozen actual bytes. Root+different execution peer close terminal before any actual/HF/SAME2/manualSYNC edits.'
rp = H / 'runtime-root-release-v3.json'; assert not rp.exists()
rp.write_bytes((json.dumps(release, indent=2) + '\n').encode())
print(json.dumps({'release_sha256': sha(rp), 'guard_sha256': sha(gp), 'filtered': len(names)}))
