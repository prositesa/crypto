"""Independent terminal raw audit; preserve RED findings rather than relabel them."""
from collections import Counter
import hashlib
import json
import re
import runpy
import subprocess
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
here = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
load = lambda p: json.loads(p.read_bytes())
freeze_path = here / 'whole-before.json'
host_path = here / 'whole-host-result.json'
freeze, host = load(freeze_path), load(host_path)  # Host receipt must already be terminal.
assert host['freeze_sha256'] == sha(freeze_path) and host['all971_same2_snapshot972_hashonly_head_status_exact']
assert host['command'] == ['C:/Python314/python.exe', '-I', 'scripts/linux_gate.py', 'gate', '--label', 'R11-NATIVE-QUALITY']
git = lambda *args: subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=root).decode().strip()
inventory = runpy.run_path(str(here.parent / 'native-configured-binding-v1/observe_whole_freeze_v1.py'), run_name='metadata_only')['inventory']
def sources():
    assert len(freeze['pins']) == 971 and all(sha(root / n) == d for n, d in freeze['pins'].items())
    assert all(sha(Path(n)) == d for n, d in freeze['shared_memory_pins'].items())
    extras = freeze['ignored_extra_file_pins_hash_only_no_config_content']
    assert all(sha(root / n) == d for n, d in extras.items()) and inventory() == set(freeze['pins']) | set(extras)
    assert set(filter(None, git('ls-files', '-z').split('\0'))) == set(freeze['pins'])
    assert git('rev-parse', 'HEAD') == git('rev-parse', 'origin/main') == freeze['head'] and not git('status', '--porcelain')
sources()
run = root / '.cache/linux-gate/R11-NATIVE-QUALITY/run-0001'
summary = load(run / 'summary.json')
assert summary['label'] == freeze['label'] and summary['head'] == freeze['head']
assert summary['image']['id'] == freeze['image']
assert summary['ledger_sha256'] == freeze['ledger_sha256'] == sha(root / 'scripts/linux_ledger.json')
assert summary['baseline_sha256'] == freeze['baseline_sha256'] == '41f3dfa99dda77dc2ccaedaa4a867903b062c316bddc6c01f3314d6caf733cdb'
ledger = load(root / 'scripts/linux_ledger.json')
def normalize(line):
    for pattern, replacement in [(r'0x[0-9a-fA-F]+', '0x?'), (r'''(?:/scratch|/tmp|/var/tmp)/[^\s'"`,;:()\[\]{}]*''', '<tmp>'), (r'\.py:\d+', '.py:N'), (r'\bline \d+', 'line N'), (r'\bpid[=: ]+\d+', 'pid=N')]:
        line = re.sub(pattern, replacement, line)
    return line.rstrip()
details = {}
checks = []
for name in ['tools', 'pytest-A', 'pytest-B']:
    raw = (run / (name + '.log')).read_text(encoding='utf-8')
    markers = [json.loads(s.split(' ', 1)[1]) for s in raw.splitlines() if s.startswith('LINUX-GATE-RESULT ')]
    assert len(markers) == 1
    inner = markers[0]
    outer = summary['containers'][name]
    assert inner['python'] == '3.14.8' and inner['machine'] == 'x86_64'
    assert all(inner[k] == outer[k] for k in ['started_utc', 'machine', 'python', 'max_rss_kib'])
    assert {k: v['seconds'] for k, v in inner['steps'].items()} == outer['durations']
    steps = inner['steps']
    assert steps['snapshot']['files'] == 972 and steps['snapshot']['skipped'] == 0
    assert steps['snapshot']['exit'] == steps['install']['exit'] == 0
    if name == 'tools':
        parsed = []
        for line in raw.splitlines():
            match = re.match(r'^(.*\.py):(\d+): error: (.*)  \[([^]]+)\]$', line)
            if match:
                path, number, message, code = match.groups()
                parsed.append({'file': path, 'line': int(number), 'message': message, 'code': code})
        assert parsed == steps['mypy']['errors']
        actual = Counter((v['file'], v['code'], v['message']) for v in parsed)
        expected = Counter({(v['file'], v['code'], v['message']): v['count'] for v in ledger['mypy']})
        exact = actual == expected and sum(actual.values()) == 6
        normal_tools = all(steps[k]['exit'] == 0 for k in ['ruff-check', 'ruff-format', 'lint-imports', 'lock-verify'])
        checks.extend([exact, normal_tools])
        details[name] = {'known_mypy6_exact': exact, 'all_other_tools0': normal_tools, 'mypy_errors': parsed}
    else:
        step = steps[name]
        report = step['report']
        assert report['exit_status'] == step['exit']
        expected = Counter((v['id'], v['kind'], v['fingerprint']) for v in ledger['pytest'] if v['leg'] == name[-1])
        observed = Counter((v['id'], v['kind'], v['fingerprint']) for v in report['failures'])
        fps = []
        for block in re.split(r'^_+ (?=[A-Za-z])[^\n]* _+\s*$', raw, flags=re.M):
            lines = [normalize(line) for line in block.splitlines() if line.startswith('E ')]
            if lines:
                fps.append(hashlib.sha256('\n'.join(lines).encode('utf-8', errors='backslashreplace')).hexdigest())
        assert Counter(fps) == Counter(v['fingerprint'] for v in report['failures'])
        assert summary['counts'][name] == report['outcomes']
        headers = [s for s in raw.splitlines() if s.startswith('===== ' + name + ':')]
        unfiltered = len(headers) == 1 and headers[0].endswith(' -q') and report['deselected'] == 0
        exact_counts = report['outcomes'] == {'collect': 3, 'failed': 5, 'passed': 24245, 'skipped': 115}
        exact_skips = report['skips'] == {v['reason']: v['ceiling'] for v in ledger['skips']}
        checks.extend([unfiltered, exact_counts, exact_skips, observed == expected])
        details[name] = {'outcomes': report['outcomes'], 'deselected': report['deselected'], 'unfiltered': unfiltered,
            'forecast24245_observed_exactly': exact_counts, 'original8_ids_fingerprints_exact': observed == expected,
            'original_skip_ceilings_exact': exact_skips, 'failures': report['failures'], 'seconds': step['seconds']}
sources()
eligible = all(checks) and summary['verdict'] == 'GREEN' and not summary['findings'] and host['exit'] == 0
out = here / 'whole-root-completed-audit.json'
assert not out.exists()
out.write_text(json.dumps({'head': freeze['head'], 'run': str(run), 'source_freeze_sha256': sha(freeze_path),
    'host_sha256': sha(host_path), 'acceptance_eligible': eligible, 'verdict': summary['verdict'], 'findings': summary['findings'],
    'details': details, 'actual971_same2_snapshot972_hashonly_head_status_exact': True,
    'raw_sha256': {p.name: sha(p) for p in run.iterdir() if p.is_file()},
    'scope': 'Native quality monotonic producer/fullrootCAS/history component only; not fullR11/69/18P/evaluate-recheck/nativeUTCdependentconsumers/ENTRY/economic or canonicalcontext actualadoption.'}, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'receipt': str(out), 'sha256': sha(out), 'acceptance_eligible': eligible, 'verdict': summary['verdict']}))
