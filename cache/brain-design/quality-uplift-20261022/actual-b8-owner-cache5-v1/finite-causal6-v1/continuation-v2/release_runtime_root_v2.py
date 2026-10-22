"""Release only the paired five unstarted finite cases on a freshly checked guard."""
import hashlib
import json
import subprocess
from pathlib import Path
H = Path(__file__).resolve().parent; F = H.parent; B = F.parent; R = Path('C:/Users/NSDAA/CRYPTO')
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
load = lambda p: json.loads(p.read_bytes())
git = lambda *a: subprocess.check_output(['git', '--no-optional-locks', '-c', 'core.fsmonitor=false', *a], cwd=R).decode()
review = H / 'preparation-completed-root-source-harness-review-v2.json'
peer = H / 'source-harness-metadata-independent-peer-linux-01a16039-v1.json'
assert sha(review) == '6b3abbe25221c6fb8e8a420794a14863fd2e16d9bbd913f736b4f703934e36aa'
assert sha(peer) == 'a216913c1e6c33fd19cf78e63ef52674a326585014329aa5f783866e2d27e512'
assert sha(H / 'preparation-packet-v2.json') == '358cba7551abcee67d9baca8e3508d373b1c82362c1d2b7b47f31027e64073bd'
oldtp = F / 'runtime/epoch-1792662809654163700/terminal.json'
assert sha(oldtp) == '07bd6170755401577819834e974efabd46c788c09aefa99e1ce8929239cdd6d2'
assert load(oldtp)['all_owned_names_absent_confirmed'] and load(oldtp)['observed_first_oracle_kills'] == 0
g = load(B / 'actual-guard-finite-causal6-root-v1.json')
assert git('rev-parse', 'HEAD').strip() == git('rev-parse', 'origin/main').strip() == g['head']
assert git('status', '--porcelain') == ''
assert all(sha(R / n) == d for n, d in g['actual_source_pins'].items())
assert all(sha(Path(n)) == d for n, d in g['shared_memory_pins'].items())
names = set(git('ls-files', '--cached', '--others', '--exclude-standard', '-z').split('\0')) - {''}
names.remove('.claude/settings.json'); assert names == set(g['actual_source_pins']) and len(names) == 983
assert git('ls-files', '-s', '--', '.claude/settings.json') == g['excluded_tracked_Claude_config_git_metadata']
g['scope'] = 'Fresh finite5 root check after priorBC01 RED dualclosure, original983/SAME2/published95036 epoch. No original65/BC01 rerun or zero-credit transfer.'
gp = B / 'actual-guard-finite-causal5-root-v2.json'; assert not gp.exists()
gp.write_bytes((json.dumps(g, indent=2) + '\n').encode())
release = load(H / 'runtime-release-template-v2.json')
release['status'] = 'ROOT_RELEASE_B8_FINITE_CAUSAL5_CONTINUATION_AMD_A'
release['root_review_path'] = str(review); release['root_review_sha256'] = sha(review)
release['independent_source_harness_review_path'] = str(peer); release['independent_source_harness_review_sha256'] = sha(peer)
release['actual_guard_path'] = str(gp); release['actual_guard_sha256'] = sha(gp)
release['root_limits'] = 'Exactly five unstarted BC02..BC06 once. PriorBC01 official0 retained, no baseline/source/fixture repair or retry. Private MAXONE; no duration job overlaps. Original whole uses frozen actual only. Root+different execution peer close terminal before any edits.'
rp = H / 'runtime-root-release-v2.json'; assert not rp.exists()
rp.write_bytes((json.dumps(release, indent=2) + '\n').encode())
print(json.dumps({'release_sha256': sha(rp), 'guard_sha256': sha(gp), 'filtered': len(names)}))
