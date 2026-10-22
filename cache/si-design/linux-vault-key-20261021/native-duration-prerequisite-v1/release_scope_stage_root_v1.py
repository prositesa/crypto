"""Future exact SCOPE diagnostic release, after whole dualclosure and free private slot."""
import hashlib
import json
import subprocess
from pathlib import Path
R = Path('C:/Users/NSDAA/CRYPTO'); H = Path(__file__).resolve().parent
B = R / '.cache/brain-design/quality-uplift-20261022/actual-b8-owner-cache5-v1'
C = B.parent / 'original-record-cohort-v1/current-adoption-doc-only-v1'
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
load = lambda p: json.loads(p.read_bytes())
git = lambda *a: subprocess.check_output(['git', '--no-optional-locks', '-c', 'core.fsmonitor=false', *a], cwd=R).decode()
fixed = {'scope-stage-completed-root-metadata-review-v1.json': 'e6eb1cf4a0d95beb67363d73ac96c5015e05a98a06957dcdbbfd0f9b7a093026',
 'scope-stage-independent-source-harness-review-worker-v1.json': '664f72b29e398b80d504ffa0b327c7ec02ab5353d8a468a96095331fb231b8be',
 'scope-stage-preparation-packet-linux-v1.json': '0bd32cdedc5ac3277ab816b0f8dbe35d141af03f5e8900ab20c799574ee47fd1'}
assert all(sha(H / n) == d for n, d in fixed.items())
wr = C / 'actual2-whole-completed-root-audit-v1.json'; wp = C / 'whole-independent-completed-peer-r11-v1.json'
assert load(wr)['whole_green_component_acceptance_eligible'] and load(wp)['acceptance_eligible']
assert sha(B / 'runtime-continuation-completed-root-review-v2.json') == '113fd26e700e71b57e35bf9e91bc11d796828b16dbb38da7cf4e66549e9abce9'
assert sha(B / 'continuation-runtime-completed-independent-peer-r11-v2.json') == '25ef9d3cd49695abc517589b2f118da5d731d74f1d590eabad489d613fd05b22'
F = B / 'finite-causal6-v1'
assert sha(F / 'first-runtime-RED-completed-root-review-v1.json') == '54840d7b95f85f0c8c563d0d7c9d9858febbb2c78de69de5e99509dc5b558159'
assert sha(F / 'completed-execution-independent-peer-linux-01a16039-v1.json') == '829a425cb3a1df8b031a696ddf41fca1d661332f27aebc4ef5210108c603880c'
g = load(B / 'actual-guard-continuation-root-v2.json')
assert git('rev-parse', 'HEAD').strip() == git('rev-parse', 'origin/main').strip() == g['head']
assert git('status', '--porcelain') == ''
names = set(git('ls-files', '--cached', '--others', '--exclude-standard', '-z').split('\0')) - {''}
names.remove('.claude/settings.json'); assert names == set(g['actual_source_pins']) and len(names) == 983
assert all(sha(R / n) == d for n, d in g['actual_source_pins'].items())
assert all(sha(Path(n)) == d for n, d in g['shared_memory_pins'].items())
assert git('ls-files', '-s', '--', '.claude/settings.json') == g['excluded_tracked_Claude_config_git_metadata']
g['schema'] = 'duration-arm-split.actual-guard.v1'
g['scope'] = 'Fresh root duration diagnostic recheck, same published95036 actual983/SAME2 epoch after normal whole dualclosure. Source981 is separately immutable old private snapshot, not current actual983.'
gp = H / 'actual-guard-scope-stage-root-v1.json'; assert not gp.exists()
gp.write_bytes((json.dumps(g, indent=2) + '\n').encode())
release = load(H / 'scope-stage-release-template-linux-v1.json')
release['status'] = 'ROOT_RELEASE_DURATION_ARM_SCOPE_STAGE_FENCES_TWO_COHORTS'
release['actual_guard_path'] = str(gp); release['actual_guard_sha256'] = sha(gp)
release['root_and_independent_preparation_review_pins'] = fixed
release['completed_original_whole_root_peer_pins'] = {str(wr): sha(wr), str(wp): sha(wp)}
release['scheduling'] = 'Root confirms private MAXONE slot free; do not launch during finite continuation or any other private functional job. Execute exact ARM-A/B SCOPE only, hard300/kill30/query30; root+different peer completed closure required.'
release['scope_limits'] = 'No extra hash passes/Clock probes/source/policy/5s change, no47/AMD/baseline rerun. Old46each may combine only with fresh completeSCOPE1. Stamps diagnose reached boundary only, not causal CPU/IO or product authority.'
rp = H / 'scope-stage-runtime-root-release-v1.json'; assert not rp.exists()
rp.write_bytes((json.dumps(release, indent=2) + '\n').encode())
print(json.dumps({'release_sha256': sha(rp), 'guard_sha256': sha(gp), 'filtered': len(names)}))
