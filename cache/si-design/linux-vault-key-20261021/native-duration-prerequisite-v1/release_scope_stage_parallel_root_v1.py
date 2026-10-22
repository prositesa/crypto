"""Exact SCOPE diagnostic release on frozen running-whole epoch and free private slot."""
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
wf = C / 'actual2-whole-before-root-v1.json'
assert sha(wf) == '3cb39869d4e6745c509991cd7203fa27ce65282c8eb88887aaa2ae91acd75567'
whole = load(wf)
assert len(whole['pins']) == 984 and all(sha(R / n) == d for n, d in whole['pins'].items())
assert all(sha(Path(n)) == d for n, d in whole['shared_memory_pins'].items())
v2 = B / 'finite-causal6-v1/continuation-v2'
assert sha(v2 / 'first-runtime-RED-completed-root-review-v2.json') == '20102c34c84318836c039fe7279a8758359990e085cced7ce6e8f6512bee8de5'
assert sha(v2 / 'completed-execution-independent-peer-linux-01a16039-v2.json') == 'e441f61b475378b95fdf21443e6f9b40cee691aa6b82a8ef6fbf8c9fb2c96713'
assert load(B / 'finite-causal6-v1/continuation-runtime-v2/epoch-1792663879690590200/terminal.json')['all_owned_names_absent_confirmed']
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
g['scope'] = 'Fresh root duration diagnostic recheck, same published95036 actual983/SAME2 epoch while original normal whole runs, with its984/SAME2 freeze rechecked. Source981 is separately immutable old private snapshot, not current actual983.'
gp = H / 'actual-guard-scope-stage-root-v1.json'; assert not gp.exists()
gp.write_bytes((json.dumps(g, indent=2) + '\n').encode())
release = load(H / 'scope-stage-release-template-linux-v1.json')
release['status'] = 'ROOT_RELEASE_DURATION_ARM_SCOPE_STAGE_FENCES_TWO_COHORTS'
release['actual_guard_path'] = str(gp); release['actual_guard_sha256'] = sha(gp)
release['root_and_independent_preparation_review_pins'] = fixed
release['running_original_whole_freeze_pin_no_whole_acceptance'] = {str(wf): sha(wf)}
release['capacity_and_scope'] = 'Docker reports20 logicalCPUs; original whole runs independently on frozen actual. Diagnostic elapsed stamps do not prove workload-independent CPU/IO/performance causation. No actual/source/HF/SAME2/manualSYNC edits until all terminal audits close.'
release['scheduling'] = 'Root confirms private MAXONE slot free; do not launch during finite continuation or any other private functional job. Execute exact ARM-A/B SCOPE only, hard300/kill30/query30; root+different peer completed closure required.'
release['scope_limits'] = 'No extra hash passes/Clock probes/source/policy/5s change, no47/AMD/baseline rerun. Old46each may combine only with fresh completeSCOPE1. Stamps diagnose reached boundary only, not causal CPU/IO or product authority.'
rp = H / 'scope-stage-runtime-root-release-v1.json'; assert not rp.exists()
rp.write_bytes((json.dumps(release, indent=2) + '\n').encode())
print(json.dumps({'release_sha256': sha(rp), 'guard_sha256': sha(gp), 'filtered': len(names)}))
