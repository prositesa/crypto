import hashlib
import json
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
cache = root / '.cache/p4-impl/R11/resume-20261019'
paths = ['docs/HANDOFF.md', 'tests/unit/ctl/test_paper_guard_wiring.py', '.cache/p4-impl/R11/resume-20261019/market-sibling-root-result-v1.json', '.cache/p4-impl/R11/resume-20261019/market-sibling-before-linux-v3.json', '.cache/p4-impl/R11/resume-20261019/continuation-20261021-market-claim.json', '.cache/p4-impl/R11/resume-20261019/market-sibling-checkpoint-memory-v1.json']
paths += [f'.cache/linux-gate/R11-MARKET-SIBLING/run-000{i}/{name}' for i in (1, 2) for name in ('summary.json', 'pytest-B.log')]
entries = [{'localPath': str(root / name), 'referenceKind': 'sync-state' if name.startswith('.cache/') else 'main', 'gitPath': 'cache/' + name[len('.cache/'):] if name.startswith('.cache/') else name} for name in paths]
memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
entries += [{'localPath': str(memory / name), 'referenceKind': 'sync-state', 'gitPath': 'claude-memory/' + name} for name in ('MEMORY.md', 'project_ai-trader-desktop.md')]
assert all(Path(row['localPath']).is_file() for row in entries)
target = cache / 'market-sibling-selected-publication-input-v1.json'
target.write_text(json.dumps(entries, indent=2) + '\n')
print(json.dumps({'input': str(target), 'count': len(entries), 'sha256': hashlib.sha256(target.read_bytes()).hexdigest()}))
