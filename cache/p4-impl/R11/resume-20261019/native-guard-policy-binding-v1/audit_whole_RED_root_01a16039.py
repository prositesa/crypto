"""Full raw/ledger/source audit; run only after the ordinary gate is terminal."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import subprocess
import runpy

root = Path('C:/Users/NSDAA/CRYPTO')
here = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
freeze_path = here / 'whole-before-01a16039.json'
freeze = json.loads(freeze_path.read_text())
host = json.loads((here / 'whole-host-01a16039-receipt.json').read_text())
assert host['freeze_sha256'] == sha(freeze_path)
assert host['all969_tracked_bytes_unchanged'] and host['same_existing_memory2_unchanged'] and host['head_origin_status_unchanged']
assert host['known_ignored_app_setting_hash_only_and_complete_snapshot_inventory_stable']
assert host['command'] == ['C:/Python314/python.exe','-I','scripts/linux_gate.py','gate','--label','R11-GUARD-BINDING']
git = lambda *a: subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *a], cwd=root).decode().strip()
def sources():
    assert len(freeze['pins']) == 969
    assert all(sha(root / p) == digest for p, digest in freeze['pins'].items())
    assert all(sha(Path(p)) == digest for p, digest in freeze['shared_memory_pins'].items())
    assert all(sha(root / p) == digest for p, digest in freeze['ignored_extra_file_pins_hash_only_no_config_content'].items())
    paths = set(p for p in subprocess.check_output(['git', 'ls-files', '-z'], cwd=root).decode().split('\0') if p)
    assert paths == set(freeze['pins'])
    assert git('rev-parse', 'HEAD') == git('rev-parse', 'origin/main') == freeze['head']
    assert git('status', '--porcelain') == ''
    inventory = runpy.run_path(str(here.parent/'native-configured-binding-v1/observe_whole_freeze_v1.py'),run_name='metadata_only')['inventory']
    assert inventory() == set(freeze['pins'])|set(freeze['ignored_extra_file_pins_hash_only_no_config_content'])
    assert len(inventory()) == 970
sources()
run = root / '.cache/linux-gate/R11-GUARD-BINDING/run-0001'
summary = json.loads((run / 'summary.json').read_text())
assert summary['label'] == freeze['label'] and summary['head'] == freeze['head']
assert summary['image']['id'] == 'sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
ledger = json.loads((root / 'scripts/linux_ledger.json').read_text())
assert summary['ledger_sha256'] == freeze['pins']['scripts/linux_ledger.json']
# The unchanged gate stores its frozen Baseline constant in linux_gate.py, not a file.
assert summary['baseline_sha256'] == '41f3dfa99dda77dc2ccaedaa4a867903b062c316bddc6c01f3314d6caf733cdb'
def normalized(line):
    for pattern, replacement in [(r'0x[0-9a-fA-F]+', '0x?'),
        (r'''(?:/scratch|/tmp|/var/tmp)/[^\s'"`,;:()\[\]{}]*''', '<tmp>'),
        (r'\.py:\d+', '.py:N'), (r'\bline \d+', 'line N'), (r'\bpid[=: ]+\d+', 'pid=N')]:
        line = re.sub(pattern, replacement, line)
    return line.rstrip()
details = {}
for name in ('tools', 'pytest-A', 'pytest-B'):
    raw = (run / (name + '.log')).read_text(encoding='utf-8')
    markers = [line.removeprefix('LINUX-GATE-RESULT ') for line in raw.splitlines() if line.startswith('LINUX-GATE-RESULT ')]
    assert len(markers) == 1
    inner = json.loads(markers[0])
    outer = summary['containers'][name]
    assert inner['python'] == '3.14.8' and inner['machine'] == 'x86_64'
    for key in ('started_utc', 'machine', 'python', 'max_rss_kib'):
        assert inner[key] == outer[key]
    assert {k: v['seconds'] for k, v in inner['steps'].items()} == outer['durations']
    assert inner['steps']['snapshot']['files'] == 970 and inner['steps']['snapshot']['skipped'] == 0
    assert inner['steps']['snapshot']['exit'] == inner['steps']['install']['exit'] == 0
    if name == 'tools':
        steps = inner['steps']
        assert all(steps[k]['exit'] == 0 for k in ('ruff-check', 'ruff-format', 'lint-imports', 'lock-verify'))
        parsed = []
        for line in raw.splitlines():
            match = re.match(r'^(.*\.py):(\d+): error: (.*)  \[([^]]+)\]$', line)
            if match:
                path, number, message, code = match.groups()
                parsed.append({'file': path, 'line': int(number), 'message': message, 'code': code})
        assert parsed == steps['mypy']['errors']
        actual = Counter((v['file'], v['code'], v['message']) for v in parsed)
        expected = Counter({(v['file'], v['code'], v['message']): v['count'] for v in ledger['mypy']})
        assert actual == expected and sum(actual.values()) == 6
        details[name] = {'mypy_ledger_exact': True, 'mypy_errors': 6}
    else:
        step = inner['steps'][name]
        report = step['report']
        assert report['exit_status'] == step['exit']
        assert report['deselected'] == 0
        expected = Counter((v['id'], v['kind'], v['fingerprint']) for v in ledger['pytest'] if v['leg'] == name[-1])
        observed = Counter((v['id'], v['kind'], v['fingerprint']) for v in report['failures'])
        extra_id = 'tests/architecture/test_tripwires.py::test_no_import_time_side_effect_and_no_mutable_global_in_src'
        extra = [v for v in report['failures'] if v['id'] == extra_id]
        assert len(extra) == 1 and extra[0]['kind'] == 'failed'
        assert observed == expected + Counter((v['id'], v['kind'], v['fingerprint']) for v in extra)
        assert "src/trader/risk/paper_guard.py:2461 [HYG-1] statement runs at import" in raw
        fingerprints = []
        for block in re.split(r'^_+ (?=[A-Za-z])[^\n]* _+\s*$', raw, flags=re.MULTILINE):
            lines = [normalized(line) for line in block.splitlines() if line.startswith('E ')]
            if lines:
                fingerprints.append(hashlib.sha256('\n'.join(lines).encode('utf-8', errors='backslashreplace')).hexdigest())
        assert Counter(fingerprints) == Counter(v['fingerprint'] for v in report['failures'])
        assert report['outcomes'] == {'collect': 3, 'failed': 6, 'passed': 24164, 'skipped': 115}
        assert report['skips'] == {v['reason']: v['ceiling'] for v in ledger['skips']}
        assert summary['counts'][name] == report['outcomes']
        headers = [line for line in raw.splitlines() if line.startswith('===== ' + name + ':')]
        assert len(headers) == 1 and headers[0].endswith(' -q')
        details[name] = {'outcomes': report['outcomes'], 'deselected': 0,
                         'known8_raw_failure_fingerprints_and_ids_exact': True, 'new_exact_failure': extra[0],
                         'seconds': step['seconds'], 'command': headers[0]}
sources()
assert summary['verdict'] == 'RED' and host['exit'] == 1
assert summary['findings'] == ['new pytest failed in leg ' + leg + ': tests/architecture/test_tripwires.py::test_no_import_time_side_effect_and_no_mutable_global_in_src' for leg in ('A', 'B')]
eligible = False
target = here / 'whole-root-RED-audit-01a16039-v1.json'
assert not target.exists()
target.write_text(json.dumps({'head': freeze['head'], 'run': str(run),
    'source_freeze_sha256': sha(freeze_path), 'acceptance_eligible': eligible,
    'verdict': summary['verdict'], 'findings': summary['findings'], 'details': details,
    'all969_tracked_paths_and_bytes_exact': True, 'same_existing_memory2_exact': True,
    'known_ignored_app_setting_extra_hash_only_exact': True,
    'raw_sha256': {p.name: sha(p) for p in run.iterdir() if p.is_file()},
    'scope': 'Actual guard component whole gate RED: sole new HYG-1 bare module metadata binder call in both legs. No acceptance or ledger waiver. Repair requires explicit claim and focused regression plus whole recheck.'}, indent=2)+'\n')
print(json.dumps({'receipt': str(target), 'sha256': sha(target), 'acceptance_eligible': eligible, 'details': details}))
