"""Read immutable remote Git objects for newly CLOSED selected artifacts only."""
from pathlib import Path
import hashlib
import json
import re
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
here = Path(__file__).resolve().parent
digest = lambda data: hashlib.sha256(data).hexdigest()
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=root).decode().strip()
assert head == '57f7c99cee7425ad0397b92484672bc0c7a89b58'
status = subprocess.check_output(['git', 'status', '--porcelain=v1'], cwd=root)
assert status == b''
remote = subprocess.check_output(['git', 'ls-remote', '--heads', 'origin',
    'refs/heads/main', 'refs/heads/sync-state'], cwd=root).decode()
refs = {line.split()[1]: line.split()[0] for line in remote.splitlines()}
assert set(refs) == {'refs/heads/main', 'refs/heads/sync-state'}
assert refs['refs/heads/main'] == head
selected = {}

def cache(file):
    assert file.is_file(), str(file)
    rel = file.relative_to(root / '.cache').as_posix()
    assert 'R11-GUARD-BINDING/run-0002/' not in rel
    assert '/whole2-' not in rel and '/audit_whole2' not in rel
    selected[('state', 'cache/' + rel)] = file

def closed_dir(directory):
    assert directory.is_dir(), str(directory)
    for file in directory.iterdir():
        if file.is_file() and file.suffix in {'.json', '.txt', '.stdout', '.stderr'}:
            cache(file)

for rel in ['docs/HANDOFF.md', 'docs/spec/readme-answers.md',
    'src/trader/risk/paper_guard.py', 'src/trader/risk/memory_store.py',
    'tests/unit/ctl/test_native_guard_policy_binding.py']:
    file = root / rel
    assert file.is_file(), rel
    selected[('code', rel)] = file
memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
for name in ['MEMORY.md', 'project_ai-trader-desktop.md']:
    selected[('state', 'claude-memory/' + name)] = memory / name

for name in ['whole-root-RED-audit-01a16039-v1.json',
    'whole-independent-completed-red-audit-01a16039-v20.json']:
    cache(here / name)
v21 = here / 'import-runtime-v21'
for name in ['candidate.json', 'root-cache-closed-review.json',
    'runtime-binding-v21-final-cache-peer-r11-v1.json',
    'actual3-adoption.json', 'actual216-before.json', 'actual216-host-result.json',
    'actual216-root-completed-audit.json',
    'actual216-independent-completed-peer-r11-v1.json',
    'actual216-checkpoint.json', 'repair2-host-result.json']:
    cache(v21 / name)
for name in json.loads((v21 / 'candidate.json').read_text())['paths']:
    cache(v21 / 'source' / name)
for name in ['statics-run0001', 'actual-statics-run0001']:
    closed_dir(v21 / name)
for name in ['R11-GUARD-BINDING/run-0001',
    'R11-GUARD-IMPORT-RUNTIME-CACHE9/run-0001',
    'R11-GUARD-IMPORT-RUNTIME-REPAIR2/run-0001',
    'R11-GUARD-IMPORT-RUNTIME-ACTUAL216/run-0001']:
    closed_dir(root / '.cache/linux-gate' / name)

provider = root / '.cache/ai-tools/provider-subscription-audit-20261021'
security = root / '.cache/si-design/linux-vault-key-20261021'
mail = root / '.cache/si-design/linux-mail-core-budget-20261022'
packets = [provider / 'provider-dispatch-v2', provider / 'grounded-transport-v1',
    security / 'composition-v1', mail]

def all_strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for child in value.values():
            yield from all_strings(child)
    elif isinstance(value, list):
        for child in value:
            yield from all_strings(child)

for base in packets:
    packet = json.loads((base / 'packet.json').read_text())
    cache(base / 'packet.json')
    for key in ['source', 'tests']:
        cache(base / 'source' / packet[key])
    review = base / 'root-review-01a16039.json'
    if review.is_file():
        cache(review)
    run_dirs = set()
    for value in all_strings(packet):
        if re.fullmatch(r'(?:runs/run\d+|mutation-run\d+)/receipt\.json', value):
            run_dirs.add((base / value).parent)
    for run in packet.get('runtime', []):
        if isinstance(run, dict) and re.fullmatch(r'run\d+', run.get('run', '')):
            run_dirs.add(base / 'runs' / run['run'])
    for directory in sorted(run_dirs):
        closed_dir(directory)
for name in ['peer-final-review-r11-01a16039-v2.json',
    'new2-old53-entire-module-AST-proof.json', 'root-scope.json']:
    cache(mail / name)
for name in ['provider-dispatch-root-scope-01a16039.json',
    'grounded-transport-root-scope-01a16039.json']:
    cache(provider / name)
quality = root / '.cache/brain-design/quality-uplift-20261022'
for name in ['role-cards-bp2-quality-candidate.json',
    'paired-prompt-evaluation-contract.json',
    'role-cards-paired-contract-peer-closure-r11-v1.json']:
    cache(quality / name)

rows = []
for (kind, name), file in sorted(selected.items()):
    before = file.read_bytes()
    ref = refs['refs/heads/main' if kind == 'code' else 'refs/heads/sync-state']
    got = subprocess.run(['git', 'show', ref + ':' + name], cwd=root, capture_output=True)
    raw = got.stdout if got.returncode == 0 else None
    assert file.read_bytes() == before, 'selected local bytes changed during readback: ' + name
    rows.append({'path': name, 'bytes': len(before), 'sha256': digest(before),
        'present': raw is not None, 'raw_exact': raw == before})
assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=root).decode().strip() == head
assert subprocess.check_output(['git', 'status', '--porcelain=v1'], cwd=root) == status
result = {'remote_main': refs['refs/heads/main'], 'remote_state': refs['refs/heads/sync-state'],
    'selected': len(rows), 'raw_exact': sum(row['raw_exact'] for row in rows), 'rows': rows,
    'scope': 'New selected closed guard RED/repair/actual216, composition133, core-mail55, dispatch87, grounded75 and rolecard/eval bytes only. Frozen immutable Git object readback after exact full-ref ls-remote. No active whole2 artifacts, unfinished native-quality/cohort/context work, filter bypass, all-cache completeness or repeated prior116/410/422 claim. No source/memory/ref/synchronizer mutation.'}
out = here / 'selected-additive-publication-v21.json'
assert not out.exists()
out.write_text(json.dumps(result, indent=2) + '\n')
print(json.dumps({'receipt': str(out), 'sha256': digest(out.read_bytes()),
    'remote_main': result['remote_main'], 'remote_state': result['remote_state'],
    'selected': len(rows), 'raw_exact': result['raw_exact'],
    'not_exact': [row for row in rows if not row['raw_exact']]}))
