"""Read-only actual focused raw/source audit; a RED is recorded without acceptance."""
from collections import Counter
from pathlib import Path
import hashlib
import json
import re
import subprocess
import sys

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
git = lambda *a: subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *a], cwd=ROOT).decode().strip()
assert len(sys.argv) == 4
run_name, freeze_sha, expected_text = sys.argv[1:]
assert re.fullmatch(r'run-\d{4}', run_name)
expected = int(expected_text)
assert expected == 3
freeze_path = HERE / 'focused-before.json'
assert sha(freeze_path) == freeze_sha
freeze = json.loads(freeze_path.read_text())
pins = freeze['pins']
assert len(pins) == 966
memory = freeze['shared_memory_pins']
assert len(memory) == 2
def verify_source():
    assert all(sha(ROOT / p) == s for p, s in pins.items())
    assert all(sha(Path(p)) == s for p, s in memory.items())
    actual = set(filter(None, git('ls-files', '-z').split('\0')))
    assert actual == set(pins)
    assert git('rev-parse', 'HEAD') == freeze['head']
    assert git('rev-parse', 'origin/main') == freeze['origin']
    assert git('status', '--porcelain') == freeze['status']
verify_source()
run = ROOT / '.cache/linux-gate/R11-LOOPBACK-BATCH' / run_name
raw_path = run / 'pytest-B.log'
raw = raw_path.read_text(encoding='utf-8')
markers = [line.removeprefix('LINUX-GATE-RESULT ') for line in raw.splitlines() if line.startswith('LINUX-GATE-RESULT ')]
assert len(markers) == 1
inner = json.loads(markers[0])
summary = json.loads((run / 'summary.json').read_text())
assert summary['label'] == 'R11-LOOPBACK-BATCH' and summary['head'] == freeze['head']
assert all(summary[k] == inner[k] for k in ['started_utc', 'machine', 'python', 'max_rss_kib', 'steps'])
assert inner['python'] == '3.14.8' and inner['machine'] == 'x86_64'
steps = inner['steps']
assert set(steps) == {'snapshot', 'install', 'pytest-B'}
assert steps['snapshot']['exit'] == 0 and steps['snapshot']['files'] == 967 and steps['snapshot']['skipped'] == 0
assert steps['install']['exit'] == 0
command = '===== pytest-B: /opt/venv/bin/python -m pytest -p scripts.linux_gate --linux-gate-report /scratch/report-pytest-B.json --basetemp=/scratch/basetemp --continue-on-collection-errors -o verbosity_assertions=2 -q tests/unit/ctl/test_market_loopback_hub.py'
assert [line for line in raw.splitlines() if line.startswith('===== pytest-B:')] == [command]
report = steps['pytest-B']['report']
assert report['deselected'] == 0
assert report['exit_status'] == steps['pytest-B']['exit']
def normalized(line):
    for pattern, replacement in [(r'0x[0-9a-fA-F]+', '0x?'),
         (r'''(?:/scratch|/tmp|/var/tmp)/[^\s'"`,;:()\[\]{}]*''', '<tmp>'),
         (r'\.py:\d+', '.py:N'), (r'\bline \d+', 'line N'), (r'\bpid[=: ]+\d+', 'pid=N')]:
        line = re.sub(pattern, replacement, line)
    return line.rstrip()
hashes = []
for block in re.split(r'^_+ (?=[A-Za-z])[^\n]* _+\s*$', raw, flags=re.MULTILINE):
    lines = [normalized(line) for line in block.splitlines() if line.startswith('E ')]
    if lines:
        hashes.append(hashlib.sha256('\n'.join(lines).encode('utf-8', errors='backslashreplace')).hexdigest())
assert Counter(hashes) == Counter(row['fingerprint'] for row in report['failures'])
all_pass = (summary['verdict'] == 'GREEN' and not summary['findings']
            and report['outcomes'] == {'passed': expected} and report['skips'] == {}
            and steps['pytest-B']['exit'] == 0 and not report['failures'])
assert pins['scripts/linux_ledger.json'] == '0e2b85488931d7e807baaccea0b5aee5a41385072fa241c0f6e15efbd2ef59aa'
verify_source()
out = HERE / ('focused-root-audit-' + run_name.replace('-', '') + '.json')
assert not out.exists()
receipt = {'schema': 'same-r11-loopback-batch-focused-root-raw-source-audit-v1',
    'run': str(run), 'head': freeze['head'], 'source_freeze_sha256': freeze_sha,
    'verdict': summary['verdict'], 'acceptance_eligible': all_pass,
    'actual_outcomes': report['outcomes'], 'expected_passes': expected,
    'actual_failures': report['failures'], 'raw_failure_fingerprint_multiset_exact': True,
    'raw_sha256': {p.name: sha(p) for p in run.iterdir() if p.is_file()},
    'all966_paths_and_bytes_exact_before_after': True, 'same_existing_two_memory_bytes_exact': True,
    'command': command, 'deselected': 0, 'skips': report['skips'],
    'snapshot_files': 967, 'extra_ignored_snapshot_bytes_not_claimed': True,
    'scope': 'All3 actual loopback module cases after exact one-assertion correction plus2 original ControlLedger controls. Original StageA fullRED retained; full combined gate remains required, no StageA/minimum/R11 acceptance.'}
out.write_text(json.dumps(receipt, indent=2) + '\n')
print(json.dumps({'receipt': str(out), 'sha256': sha(out), 'verdict': summary['verdict'], 'acceptance_eligible': all_pass, 'outcomes': report['outcomes']}))
