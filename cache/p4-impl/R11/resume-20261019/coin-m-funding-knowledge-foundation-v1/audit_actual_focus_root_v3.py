"""Close completed facts9 focused RED without partial reads or new test execution."""
import collections
import hashlib
import json
import re
import runpy
import subprocess
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO'); H = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
load = lambda p: json.loads(p.read_bytes())
git = lambda *args: subprocess.check_output(['git', '--no-optional-locks', '-c', 'core.fsmonitor=false', *args], cwd=ROOT).decode().strip()
fp = H / 'actual-focus-before-root-v1.json'; hp = H / 'actual-focus-host-result-root-v1.json'
assert sha(fp) == '69b1c6dbd461662b091672fbcae65c62cb967c65cb9ad94db257ff7ece0fbaab'
assert sha(hp) == '2fc7a56d71d7600d6133e81135da69c794624214a6576e8df7ff54ae946083c2'
f, host = load(fp), load(hp)
assert host['exit'] == 1 and host['command'] == f['command'] and host['freeze_sha256'] == sha(fp)
inventory = runpy.run_path(str(H.parent / 'native-configured-binding-v1/observe_whole_freeze_v1.py'), run_name='metadata_only')['inventory']
def stable():
    assert len(f['expected982_pins']) == 982 and all(sha(ROOT / n) == h for n, h in f['expected982_pins'].items())
    assert all(sha(Path(n)) == h for n, h in f['same2_pins'].items()) and all(sha(ROOT / n) == h for n, h in f['hash_only_extras'].items())
    assert inventory() == set(f['expected982_pins']) | set(f['hash_only_extras']) and len(inventory()) == 983
    assert git('rev-parse', 'HEAD') == git('rev-parse', 'origin/main') == f['head'] and git('status', '--porcelain') == f['status']
stable()
gate = ROOT / '.cache/linux-gate' / f['label'] / 'run-0001'
rawpath = gate / 'pytest-B.log'; raw = rawpath.read_text(encoding='utf-8')
marker = 'LINUX-GATE-RESULT '
blocks = [json.loads(s[len(marker):]) for s in raw.splitlines() if s.startswith(marker)]
assert len(blocks) == 1
data = blocks[0]; report = data['steps']['pytest-B']['report']; summary = load(gate / 'summary.json')
assert set(data['steps']) == {'snapshot', 'install', 'pytest-B'}
assert data['machine'] == 'x86_64' and data['python'] == '3.14.8'
assert data['steps']['snapshot']['files'] == 983 and data['steps']['snapshot']['skipped'] == 0
assert data['steps']['snapshot']['exit'] == data['steps']['install']['exit'] == 0
assert report['outcomes'] == {'failed': 1, 'passed': 3368} and report['exit_status'] == data['steps']['pytest-B']['exit'] == 1
assert report['deselected'] == 0 and report['skips'] == {}
expectedfail = 'tests/unit/binance_read/test_scope_law.py::test_the_package_imports_nothing_outside_its_allow_list[client.py]'
assert len(report['failures']) == 1
failure = report['failures'][0]
assert (failure['id'], failure['kind'], failure['fingerprint']) == (expectedfail, 'failed', 'c6112fc080ba5aa10c33ecfd5d2936fe1e7fbedd9d6fb75e7b607b2c1f57fd8c')
vv = [(m.group(1), m.group(2)) for m in re.finditer(r'^(tests/[^\r\n]+?) (PASSED|FAILED|SKIPPED|ERROR)(?:\s+\[\s*\d+%\])?\s*$', raw, re.M)]
assert len(vv) == len(dict(vv)) == 3369 and collections.Counter(o for n, o in vv) == {'PASSED': 3368, 'FAILED': 1}
assert [n for n, outcome in vv if outcome == 'FAILED'] == [expectedfail]
newmods = ['tests/contract/transport/test_response_observation.py', 'tests/unit/binance_market/test_funding_history_observation.py']
newcounts = {name: sum(n.split('::', 1)[0] == name and o == 'PASSED' for n, o in vv) for name in newmods}
assert list(newcounts.values()) == [12, 28]
counts = dict(collections.Counter(n.split('::', 1)[0] for n, o in vv))
assert len(counts) == 52
hostraw = (H / 'actual-focus-host.stdout.txt').read_text(encoding='utf-8')
assert [json.loads(s[len(marker):]) for s in hostraw.splitlines() if s.startswith(marker)] == blocks
assert not (H / 'actual-focus-host.stderr.txt').read_bytes()
assert summary['label'] == f['label'] and summary['head'] == f['head'] and gate.name == f['run'] == 'run-0001'
assert 'image' not in summary  # Original _single summary has no image/command telemetry.
observed_tag_id = subprocess.check_output(['docker', 'image', 'inspect', 'trader-linux-test:c4c2f8cdce5c', '--format', '{{.Id}}']).decode().strip()
assert observed_tag_id == f['image']
assert {k: v for k, v in summary.items() if k not in {'label', 'head', 'verdict', 'findings'}} == data
assert sha(ROOT / 'scripts/linux_ledger.json') == f['ledger_sha256'] == '0e2b85488931d7e807baaccea0b5aee5a41385072fa241c0f6e15efbd2ef59aa'
stable()
out = H / 'actual-focus-RED-completed-root-v1.json'; assert not out.exists()
result = {'status': 'ROOT_COMPLETED_FACTS9_FOCUSED_RED_ARTIFACT_AUDIT_CLOSED',
    'host_sha256': sha(hp), 'freeze_sha256': sha(fp), 'raw_sha256': sha(rawpath), 'summary_sha256': sha(gate / 'summary.json'),
    'observed_passed': 3368, 'observed_failed': 1, 'selected_module_counts': counts,
    'new40_observed_passed': newcounts, 'unique_vv_cases': 3369, 'failure': failure,
    'all982_SAME2_inventory983_hashonly_HEAD_origin_status_exact': True,
    'normal_recorder_successful_call_and_no_setup_teardown_errors': True,
    'explicit_successful_three_phase_IDmap_or_XML_exists': False,
    'root_v1_v2_auditor_STOPs_preserved': 'Assumed whole-gate summary run/image fields on ordinary _single summary. v3 checks exact directory/frozen run, summary raw payload and frozen preflight/current image tag; no product edit or rerun.',
    'image_identity_scope': 'Root driver preflight and current original deterministic image tag agree; _single does not retain per-container image telemetry. No invented posthoc container image receipt.',
    'scope_law_blocker': 'ReadClient hashlib import outside original package allowed roots; no network/credential call observed. Policy repair requires explicit bounded scope and evidence, not skipping the test.',
    'whole_gate_or_full_R11_acceptance': False,
    'next': 'Independent completed RED audit before edits. Preserve source9 and RED; claim and review minimal explicit hash-import policy repair or source alternative, then affected focused rerun and ordinary whole.'}
out.write_bytes((json.dumps(result, indent=2) + '\n').encode())
print(json.dumps({'receipt': str(out), 'sha256': sha(out), 'passed': 3368, 'failed': 1, 'new_passed': newcounts}))
