"""Read-only publication audit of newly closed quality/reader evidence only."""
import hashlib
import json
import subprocess
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
here = Path(__file__).resolve().parent
sha = lambda data: hashlib.sha256(data).hexdigest()
expected = '64699be8a93ebf2b090de93055d6c87b86ef900b'
git = lambda *args: subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=root)
assert git('rev-parse', 'HEAD').decode().strip() == expected and not git('status', '--porcelain')
remote = git('ls-remote', '--heads', 'origin', 'refs/heads/main', 'refs/heads/sync-state').decode()
refs = {line.split()[1]: line.split()[0] for line in remote.splitlines()}
assert set(refs) == {'refs/heads/main', 'refs/heads/sync-state'} and refs['refs/heads/main'] == expected
selected = {}
def cache(path):
    assert path.is_file(), str(path)
    selected[('state', 'cache/' + path.relative_to(root / '.cache').as_posix())] = path
def closed(directory):
    for path in directory.iterdir():
        if path.is_file() and path.suffix in {'.json', '.txt', '.stdout', '.stderr', '.log'}:
            cache(path)
for name in ['docs/HANDOFF.md', *json.loads((here / 'actual7-adoption.json').read_bytes())['adopted_paths']]:
    selected[('code', name)] = root / name
memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
for name in ['MEMORY.md', 'project_ai-trader-desktop.md']:
    selected[('state', 'claude-memory/' + name)] = memory / name
names = ['candidate-bundle-source20-test24-pinned.json', 'candidate-bundle-source20-test21-pinned.json',
    'quality-runtime76-fresh-root-v21.json', 'root-released-after-guard-whole2.json',
    'root-source20-bounded-CAS-delta-review.json', 'native-quality-source20-test21-independent-peer-r11-v1.json',
    'candidate-v20-original-AST-and-oldtests-proof.json', 'candidate-v21-test-only-data-descriptor-proof.json',
    'candidate-v23-after-original-copy-once-AST-proof.json', 'candidate-v24-fixture-typing-original-copy-AST-proof.json',
    'native-quality-test24-phase-delta-independent-peer-r11-v1.json',
    'matrix76-source20-test21-completed-RED-audit.json', 'matrix76-independent-terminal-RED-peer-r11-v1.json',
    'repair20-source20-test22-completed-RED-audit.json', 'repair20-independent-terminal-RED-peer-r11-v2.json',
    'source20-test24-final20-union76-completed-audit.json', 'final20-union76-root-review.json',
    'final20-union76-independent-terminal-peer-r11-v2.json', 'final20-host-result-source20-test24.json',
    'source20-test24-affected202-completed-audit.json', 'affected202-root-completed-review.json',
    'affected202-independent-terminal-peer-r11-v1.json', 'affected202-host-result-source20-test24.json',
    'actual7-impact-affected202-independent-read-review-r11-v1.json', 'actual7-adoption.json',
    'actual77-before.json', 'actual77-host-result.json', 'actual77-root-completed-audit.json',
    'actual77-independent-terminal-peer-r11-v1.json', 'actual77-checkpoint.json',
    'final20-union-auditor-metadata-path-stop-correction.json', 'red20-auditor-metadata-stop-image-correction.json']
for name in names:
    cache(here / name)
for name in ['R11-NATIVE-QUALITY-MATRIX76', 'R11-NATIVE-QUALITY-REPAIR20', 'R11-NATIVE-QUALITY-FINAL20', 'R11-NATIVE-QUALITY-AFFECTED202', 'R11-NATIVE-QUALITY-ACTUAL77']:
    closed(root / '.cache/linux-gate' / name / 'run-0001')
closed(here / 'actual-statics-run0001')
for name in ['actual77-host.stdout.txt', 'actual77-host.stderr.txt']:
    cache(here / name)
base = root / '.cache/si-design/linux-vault-key-20261021/authenticated-reader-v1'
packet = json.loads((base / 'packet.json').read_bytes())
for key in ['source', 'errors', 'tests']:
    cache(base / 'source' / packet[key])
for name in ['packet.json', 'reuse-proof.json', 'root-review-01a16039.json', 'root-auditor-metadata-correction.json', 'base-pins.json', 'review_root_01a16039.py', 'build_packet_01a16039.py']:
    cache(base / name)
for name in ['run0005', 'run0006', 'run0007', 'run0008']:
    closed(base / 'runs' / name)
closed(base / 'mutation-run0001')
rows = []
for (kind, name), path in sorted(selected.items()):
    before = path.read_bytes()
    ref = refs['refs/heads/main' if kind == 'code' else 'refs/heads/sync-state']
    got = subprocess.run(['git', 'show', ref + ':' + name], cwd=root, capture_output=True)
    raw = got.stdout if got.returncode == 0 else None
    assert path.read_bytes() == before
    rows.append({'path': name, 'bytes': len(before), 'sha256': sha(before), 'present': raw is not None, 'raw_exact': raw == before})
assert git('rev-parse', 'HEAD').decode().strip() == expected and not git('status', '--porcelain')
out = here / 'selected-publication-quality-reader-before-whole-terminal.json'
assert not out.exists()
out.write_text(json.dumps({'status': 'SELECTED_PUBLICATION_AUDIT_ONLY', 'remote_main': refs['refs/heads/main'],
    'remote_state': refs['refs/heads/sync-state'], 'selected': len(rows), 'raw_exact': sum(row['raw_exact'] for row in rows), 'rows': rows,
    'scope': 'Newly CLOSED nativequality56+20/affected202/actual77/reader70 raw and source/review evidence plus latestHF/SAME2. No running whole files selected/read, no old accepted291/141/116 samples repeated, no synchronizer/ref/source/memory mutation, no filter override or allcache completeness claim. Missing selected objects remain explicit and need later ordinarysync/recovery audit; no false publication acceptance.'}, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'receipt': str(out), 'sha256': sha(out.read_bytes()), 'selected': len(rows), 'raw_exact': sum(row['raw_exact'] for row in rows), 'not_exact': [row for row in rows if not row['raw_exact']]}))
