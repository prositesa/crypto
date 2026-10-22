"""Terminal-only actual167 audit and explicit disjoint prior3220 union."""
import collections
import hashlib
import json
import re
import runpy
import subprocess
from pathlib import Path
H = Path(__file__).resolve().parent; ROOT = H.parents[5]
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
read = lambda p: json.loads(p.read_bytes())
git = lambda *a: subprocess.check_output(['git', '--no-optional-locks', '-c', 'core.fsmonitor=false', *a], cwd=ROOT).decode().strip()
fp = H / 'actual-scope-before-root-v1.json'; hp = H / 'actual-scope-host-result-root-v1.json'
assert sha(fp) == '40bf7a204840e2471f447e957fe7d7ab02a7ffd3f9d6b9789d686cfb47f36a98'
assert sha(hp) == 'fa9e24cd40f774b511c83c72c1d9b286d9746465d9e9242c31a2ce34e41ecf99'
f, host = read(fp), read(hp)
assert host['exit'] == 0 and host['command'] == f['command'] and host['freeze_sha256'] == sha(fp)
inventory = runpy.run_path(str(H.parent.parent / 'native-configured-binding-v1/observe_whole_freeze_v1.py'), run_name='metadata_only')['inventory']
def stable():
 assert len(f['expected982_pins']) == 982 and all(sha(ROOT / n) == d for n, d in f['expected982_pins'].items())
 assert all(sha(Path(n)) == d for n, d in f['same2_pins'].items()) and all(sha(ROOT / n) == d for n, d in f['hash_only_extras'].items())
 assert inventory() == set(f['expected982_pins']) | set(f['hash_only_extras']) and len(inventory()) == 983
 assert git('rev-parse', 'HEAD') == git('rev-parse', 'origin/main') == f['head'] and git('status', '--porcelain') == f['status']
stable()
marker = 'LINUX-GATE-RESULT '
def payload(path):
 raw = path.read_text(encoding='utf-8'); blocks = [json.loads(v[len(marker):]) for v in raw.splitlines() if v.startswith(marker)]
 assert len(blocks) == 1
 return raw, blocks[0]
def vv(raw): return [(m.group(1), m.group(2)) for m in re.finditer(r'^(tests/[^\r\n]+?) (PASSED|FAILED|SKIPPED|ERROR)(?:\s+\[\s*\d+%\])?\s*$', raw, re.M)]
gate = ROOT / '.cache/linux-gate' / f['label'] / f['run']
raw, data = payload(gate / 'pytest-B.log'); summary = read(gate / 'summary.json')
assert summary == dict(label=f['label'], head=f['head'], verdict='GREEN', findings=[], **data)
assert data['machine'] == 'x86_64' and data['python'] == '3.14.8'
assert data['steps']['snapshot']['files'] == 983 and data['steps']['snapshot']['skipped'] == 0
assert data['steps']['snapshot']['exit'] == data['steps']['install']['exit'] == 0
report = data['steps']['pytest-B']['report']
assert data['steps']['pytest-B']['exit'] == report['exit_status'] == 0
assert report['outcomes'] == {'passed': 167} and report['deselected'] == 0 and report['failures'] == [] and report['skips'] == {}
rows = vv(raw); assert len(rows) == len(dict(rows)) == 167 and all(o == 'PASSED' for n, o in rows)
scope = 'tests/unit/binance_read/test_scope_law.py'
assert all(n.split('::', 1)[0] == scope for n, o in rows)
_, hostdata = payload(H / 'actual-scope-host.stdout.txt'); assert hostdata == data
assert not (H / 'actual-scope-host.stderr.txt').read_bytes()
oldfp = H.parent / 'actual-focus-before-root-v1.json'; oldf = read(oldfp)
oldrawpath = ROOT / '.cache/linux-gate/R11-FUNDING-KNOWLEDGE-FOCUS-B/run-0001/pytest-B.log'
oldraw, olddata = payload(oldrawpath); oldrows = vv(oldraw)
assert olddata['steps']['pytest-B']['report']['outcomes'] == {'failed': 1, 'passed': 3368}
oldscope = {n for n, o in oldrows if n.split('::', 1)[0] == scope}
retained = {n for n, o in oldrows if n.split('::', 1)[0] != scope and o == 'PASSED'}
fresh = {n for n, o in rows}
assert len(oldscope) == 149 and oldscope <= fresh and len(fresh - oldscope) == 18
assert len(retained) == 3220 and not retained & fresh and len(retained | fresh) == 3387
assert {n for n in f['expected982_pins'] if f['expected982_pins'][n] != oldf['expected982_pins'][n]} == {'docs/HANDOFF.md', scope}
assert all(sha(ROOT / n) == d for n, d in read(H.parent / 'source-static-packet-v4.json')['candidate_pins'].items())
originalfailed = 'tests/unit/binance_read/test_scope_law.py::test_the_package_imports_nothing_outside_its_allow_list[client.py]'
assert originalfailed in fresh
stable()
out = H / 'actual-scope167-and-union-completed-root-v1.json'; assert not out.exists()
result = {'status': 'ROOT_ACTUAL167_AND_DISJOINT3220_UNION3387_CLOSED', 'host_sha256': sha(hp), 'freeze_sha256': sha(fp), 'raw_sha256': sha(gate / 'pytest-B.log'), 'observed_fresh_passed': 167, 'old_149_IDs_exactly_included': True, 'new18_observed_passed': sorted(fresh - oldscope), 'original_scope_failure_now_PASS': originalfailed, 'original_other3220_passed_IDs': sorted(retained), 'fresh167_passed_IDs': sorted(fresh), 'disjoint_union3387': True, 'single3387_run_or_repeated_NEW40_claimed': False, 'source982_SAME2_whole983_HEAD_origin_status_exact': True, 'source9_and_other_source_unchanged_across_epochs_except_HF_and_claimed_policytest': True, 'prior_RED_immutable': True, 'normal_recorder_successful_call_and_no_setup_teardown_error_not_explicit_full_phase_map_XML': True, 'full_whole_or_R11_acceptance': False, 'next': 'Independent completed union audit before edits. Commit exact one-test fix+HF/SAME2, normal sync, then one ordinary combined whole on published982/SAME2/983.'}
out.write_bytes((json.dumps(result, indent=2) + '\n').encode())
print(json.dumps({'receipt': str(out), 'sha256': sha(out), 'fresh': 167, 'retained_disjoint': 3220, 'union': 3387}))
