"""Prepare an explicit bounded list for the existing publication verifier."""
import json
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
rows = []


def add(path, kind, mapping):
    assert path.is_file(), str(path)
    rows.append({'localPath': str(path), 'referenceKind': kind, 'gitPath': mapping})


for relative in json.loads((HERE / 'claimed-source-preimages.json').read_bytes()):
    add(ROOT / relative, 'main', relative)
for relative in ('docs/HANDOFF.md', 'docs/spec/readme-answers.md', 'scripts/linux_ledger.json'):
    add(ROOT / relative, 'main', relative)
memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
for name in ('MEMORY.md', 'project_ai-trader-desktop.md'):
    add(memory / name, 'sync-state', 'claude-memory/' + name)
for name in ('tools.log', 'pytest-A.log', 'pytest-B.log', 'summary.json', 'observed-ledger.json', 'failures.json'):
    relative = '.cache/linux-gate/R11-STAGE-A/run-0001/' + name
    add(ROOT / relative, 'sync-state', relative.removeprefix('.') .lstrip('/'))
for name in ('claimed-source-preimages.json', 'whole-gate-BEFORE-launch-v1.json', 'final-gate-root-receipt-v1.json', 'full-gate-independent-audit-v1.json', 'full-gate-independent-audit-v2.json', 'final-checkpoint-documentation-v1.json', 'mapping-actual-result-v1.json', 'mapping-original-deltas-v1.json', 'mapping-independent-review-stage-a-v1.json', 'native-controls-evidence-v1.json', 'old-native-methods-exact-v1.json', 'implementation-focused-root-proof-v1.json'):
    path = HERE / name
    add(path, 'sync-state', 'cache/' + path.relative_to(ROOT / '.cache').as_posix())
for name in ('kernel-actual-result-v1.json', 'old-default-comparison.json'):
    path = HERE.parent / 'native-stage-a-mapped-kernel-v1' / name
    add(path, 'sync-state', 'cache/' + path.relative_to(ROOT / '.cache').as_posix())
assert len(rows) <= 64 and len({row['localPath'] for row in rows}) == len(rows)
with (HERE / 'final-selected-publication-input-v1.json').open('x', encoding='utf-8', newline='\n') as stream:
    json.dump(rows, stream, indent=2)
    stream.write('\n')
print(json.dumps({'explicitPaths': len(rows)}))
