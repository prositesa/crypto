"""Audit completed original focused CLI reports and the frozen actual namespace."""
import collections
import hashlib
import json
import re
import runpy
import subprocess
from pathlib import Path
R = Path('C:/Users/NSDAA/CRYPTO'); H = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
load = lambda p: json.loads(p.read_bytes())
git = lambda *a: subprocess.check_output(['git', '--no-optional-locks', '-c', 'core.fsmonitor=false', *a], cwd=R).decode().strip()
fp = H / 'actual2-focus-before-root-v1.json'; hp = H / 'actual2-focus-host-result-root-v1.json'
assert sha(fp) == '0e73c3231f9fdf1e2f5f3873f0d675dfaba830e606a73dc2af9bce066d326f42'
assert sha(hp) == 'b89080edba0eed646015b9923261b986fbf10e421eab1dead67b67a30cdd13fa'
f, host = load(fp), load(hp)
assert host['exit'] == 0 and host['freeze_sha256'] == sha(fp) and host['command'] == f['command']
inventory = runpy.run_path(str(R / '.cache/p4-impl/R11/resume-20261019/native-configured-binding-v1/observe_whole_freeze_v1.py'), run_name='metadata_only')['inventory']
def stable():
 assert len(f['pins']) == 984 and all(sha(R / n) == d for n, d in f['pins'].items())
 assert all(sha(Path(n)) == d for n, d in f['shared_memory_pins'].items())
 extra = f['ignored_extra_file_pins_hash_only_no_config_content']
 assert set(extra) == {'.claude/settings.local.json'} and all(sha(R / n) == d for n, d in extra.items())
 assert inventory() == set(f['pins']) | set(extra) and len(inventory()) == 985
 assert git('rev-parse', 'HEAD') == git('rev-parse', 'origin/main') == f['head']
 assert git('status', '--porcelain') == f['status']
stable()
gate = R / '.cache/linux-gate' / f['label'] / f['run']
rawpath = gate / 'pytest-B.log'; raw = rawpath.read_text(encoding='utf-8')
marker = 'LINUX-GATE-RESULT '
blocks = [json.loads(s[len(marker):]) for s in raw.splitlines() if s.startswith(marker)]
assert len(blocks) == 1
data = blocks[0]; summary = load(gate / 'summary.json')
assert set(data['steps']) == {'snapshot', 'install', 'pytest-B'}
assert data['machine'] == 'x86_64' and data['python'] == '3.14.8'
assert data['steps']['snapshot']['files'] == 985 and data['steps']['snapshot']['skipped'] == 0
assert data['steps']['snapshot']['exit'] == data['steps']['install']['exit'] == data['steps']['pytest-B']['exit'] == 0
report = data['steps']['pytest-B']['report']
assert report == {'exit_status': 0, 'outcomes': {'passed': 78}, 'deselected': 0, 'failures': [], 'skips': {}}
vv = [(m.group(1), m.group(2)) for m in re.finditer(r'^(tests/[^\r\n]+?) (PASSED|FAILED|SKIPPED|ERROR)(?:\s+\[\s*\d+%\])?\s*$', raw, re.M)]
assert len(vv) == len(dict(vv)) == 78 and all(outcome == 'PASSED' for _, outcome in vv)
modules = dict(collections.Counter(n.split('::', 1)[0] for n, _ in vv))
assert modules == {'tests/unit/brain/test_calibration_cohort.py': 74, 'tests/architecture/test_tripwires.py': 4}
assert [n for n, _ in vv if n.startswith('tests/architecture/')] == f['command'][-5:-1]
assert summary['label'] == f['label'] and summary['head'] == f['head'] and summary['verdict'] == 'GREEN' and not summary['findings']
assert 'image' not in summary and 'run' not in summary
assert {k: v for k, v in summary.items() if k not in {'label', 'head', 'verdict', 'findings'}} == data
stdout = (H / 'actual2-focus-host.stdout.txt').read_text(encoding='utf-8')
assert [json.loads(s[len(marker):]) for s in stdout.splitlines() if s.startswith(marker)] == blocks
assert not (H / 'actual2-focus-host.stderr.txt').read_bytes()
assert sha(R / 'scripts/linux_ledger.json') == f['ledger_sha256'] == '0e2b85488931d7e807baaccea0b5aee5a41385072fa241c0f6e15efbd2ef59aa'
assert all(sha(R / n) == d for n, d in f['locks'].items())
image = subprocess.check_output(['docker', 'image', 'inspect', 'trader-linux-test:c4c2f8cdce5c', '--format', '{{.Id}}'], cwd=R).decode().strip()
assert image == f['image'] == 'sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
stable()
out = H / 'actual2-focus-completed-root-review-v1.json'; assert not out.exists()
result = {'status': 'ROOT_COMPLETED_ACTUAL_COHORT2_FOCUS_GREEN_78',
 'freeze_sha256': sha(fp), 'host_sha256': sha(hp), 'raw_sha256': sha(rawpath), 'summary_sha256': sha(gate / 'summary.json'),
 'observed_passed': 78, 'module_counts': modules, 'successful_unique_verbose_call_nodeids': [n for n, _ in vv],
 'actual984_SAME2_whole985_hashonly_HEAD_origin_status_exact': True,
 'original_image_preflight_current_tag_locks_ledger_baseline_unchanged': True,
 'image_scope': 'Frozen preflight and current deterministic tag identity; original single summary retains no per-container image telemetry.',
 'explicit_successful_three_phase_IDmap_or_XML_claimed': False,
 'new69c_source_actual74_credit_observed_here_not_transferred_from_oldcache': True,
 'whole_gate_or_component_acceptance': False,
 'next': 'Independent completed focus closure before edits. Commit exact2/results/HF/SAME2 and normal sync, then one original whole R11-RECORDED-COHORT-CANONICAL. Operational LE/qualified cohort/fit/activation/source Clock UTC truth/financial authority remain absent.'}
out.write_bytes((json.dumps(result, indent=2) + '\n').encode())
print(json.dumps({'receipt': str(out), 'sha256': sha(out), 'observed_passed': 78}))
