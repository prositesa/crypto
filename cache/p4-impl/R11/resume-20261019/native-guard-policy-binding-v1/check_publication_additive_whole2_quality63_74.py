"""Read-only additive publication of newly closed guard/cohort/precall artifacts."""
from pathlib import Path
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
here = Path(__file__).resolve().parent
sha = lambda data: hashlib.sha256(data).hexdigest()
expected = 'ee7a1a83f62f29cf72659cfd93d8b8185d07eef4'
assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=root).decode().strip() == expected
assert subprocess.check_output(['git', 'status', '--porcelain=v1'], cwd=root) == b''
remote = subprocess.check_output(['git', 'ls-remote', '--heads', 'origin', 'refs/heads/main', 'refs/heads/sync-state'], cwd=root).decode()
refs = {line.split()[1]: line.split()[0] for line in remote.splitlines()}
assert set(refs) == {'refs/heads/main', 'refs/heads/sync-state'} and refs['refs/heads/main'] == expected
selected = {('code', 'docs/HANDOFF.md'): root / 'docs/HANDOFF.md'}

def cache(file):
    assert file.is_file(), str(file)
    selected[('state', 'cache/' + file.relative_to(root / '.cache').as_posix())] = file

def closed(directory):
    assert directory.is_dir(), str(directory)
    for file in directory.iterdir():
        if file.is_file() and file.suffix in {'.json', '.txt', '.stdout', '.stderr', '.log'}:
            cache(file)

memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
for name in ['MEMORY.md', 'project_ai-trader-desktop.md']:
    selected[('state', 'claude-memory/' + name)] = memory / name
base = here / 'import-runtime-v21'
for name in ['whole2-before.json', 'whole2-host-result.json', 'whole2-host.stdout.txt', 'whole2-host.stderr.txt',
    'whole2-root-completed-audit.json', 'whole2-independent-completed-audit-r11-v1.json',
    'whole2-independent-preterminal-observation-v1.json', 'whole2-checkpoint-root.json',
    'whole2-checkpoint-quality21-and-next7-claim.json']:
    cache(base / name)
closed(root / '.cache/linux-gate/R11-GUARD-BINDING/run-0002')
for name in ['selected-additive-publication-v21.json', 'selected-additive-publication-v21-excluded-raw-closure.json']:
    cache(here / name)
quality = root / '.cache/brain-design/quality-uplift-20261022'
for folder, runs in [('original-record-cohort-v1', ['run0009', 'run0010', 'run0011', 'run0012']),
    ('precall-grounded-context-v1', ['run0004', 'run0005', 'run0006', 'run0007'])]:
    base = quality / folder
    packet = json.loads((base / 'packet.json').read_bytes())
    for name in ['packet.json', 'root-review-01a16039.json', 'reuse-proof.json']:
        cache(base / name)
    for name in ['source', 'tests']:
        cache(base / 'source' / packet[name])
    for run in runs:
        closed(base / 'runs' / run)
    closed(base / 'mutation-run0002')
for name in ['original-record-cohort-root-cache-scope.json', 'precall-grounded-context-root-cache-scope.json',
    'precall-grounded-context-next-scope-root.json', 'precall-grounded-context-independent-review-r11-v1.json',
    'precall-grounded-context-independent-review-linux-01a16039.json',
    'precall-grounded-context-review-convergence-linux-01a16039.json']:
    cache(quality / name)
cache(here.parent / 'post-quality-operating-funding-source-read-root-v1.json')
rows = []
for (kind, name), file in sorted(selected.items()):
    before = file.read_bytes()
    ref = refs['refs/heads/main' if kind == 'code' else 'refs/heads/sync-state']
    got = subprocess.run(['git', 'show', ref + ':' + name], cwd=root, capture_output=True)
    raw = got.stdout if got.returncode == 0 else None
    assert file.read_bytes() == before, name
    rows.append({'path': name, 'bytes': len(before), 'sha256': sha(before), 'present': raw is not None, 'raw_exact': raw == before})
assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=root).decode().strip() == expected
assert subprocess.check_output(['git', 'status', '--porcelain=v1'], cwd=root) == b''
out = here / 'selected-additive-publication-whole2-cohort74-precall63.json'
assert not out.exists()
out.write_text(json.dumps({'remote_main': refs['refs/heads/main'], 'remote_state': refs['refs/heads/sync-state'],
    'selected': len(rows), 'raw_exact': sum(row['raw_exact'] for row in rows), 'rows': rows,
    'scope': 'Newly CLOSED guardwhole2/cohort74/precall63/raw/statics/causal/AST and latestHF/SAME2 only. No repetition of unchanged prior291/116/410/422 samples. No active quality76/reader outputs, no filter override, no allcache completeness or actualtopdownadoption claim. Frozen remote objects after exact fullref query; no synchronizer/source/memory/ref mutation.'}, indent=2) + '\n')
print(json.dumps({'receipt': str(out), 'sha256': sha(out.read_bytes()), 'remote_main': refs['refs/heads/main'],
    'remote_state': refs['refs/heads/sync-state'], 'selected': len(rows), 'raw_exact': sum(row['raw_exact'] for row in rows),
    'not_exact': [row for row in rows if not row['raw_exact']]}))
