from datetime import datetime, timezone
from pathlib import Path
import importlib.util
import json

ROOT = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
CANON = Path('C:/Users/NSDAA/CRYPTO')
COORD = ROOT / '.cache/market-data-recorder-20261124'
OUT = CANON / '.cache/integration/p5-continuity-20261124/current-main-merge-20261125'
def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value
g = module('publish_merge_git', ROOT / '.cache/p5-closure-20261123/checked_git_evidence.py')
c = module('publish_merge_commit', CANON / '_wf/codex-01a20b61/checked_commit.py')
terminal = json.loads((OUT / 'terminal.json').read_text())
head = terminal['head']
assert g.git(ROOT, 'rev-parse', 'HEAD') == head and not g.git(ROOT, 'status', '--porcelain')
root_lines = (ROOT / 'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines()
prefix = '- **P5-PR216-CURRENT-MAIN-DOC-UNION-'
note, = [row for row in root_lines if row.startswith(prefix)]
source, = [row for row in root_lines if row.startswith('- **P5-SYSTEM-SOURCE-REUSE-CURRENT-')]
checkpoint, = [row for row in (ROOT / 'docs/evidence/phase-5/report.md').read_text(encoding='utf-8').splitlines() if row.startswith('Current checkpoint (2026-11-24):')]
assert not g.git(COORD, 'status', '--porcelain')
g.git(COORD, 'fetch', 'origin', 'main')
g.git(COORD, 'merge', '--ff-only', 'origin/main')
before = g.git(COORD, 'rev-parse', 'HEAD')
path = COORD / 'docs/HANDOFF.md'
raw = path.read_bytes()
text = raw.decode('utf-8')
assert prefix not in text
rows = text.splitlines(keepends=True)
for i, row in enumerate(rows):
    if row.startswith('- **P5-SYSTEM-SOURCE-REUSE-CURRENT-'):
        rows[i] = source + '\n'
    elif row.startswith('| Phase5 full closure |'):
        rows[i] = row.rstrip().removesuffix('|').rstrip() + ' DraftPR216 current carrierad103; documentation-only main merge resolved with all non-doc bytes held. |\n'
assert path.read_bytes() == raw
path.write_text(''.join(rows).replace('# HANDOFF: current work\n\n', '# HANDOFF: current work\n\n' + note + '\n\n', 1), encoding='utf-8', newline='\n')
path = COORD / 'docs/evidence/phase-5/report.md'
raw = path.read_bytes()
rows = raw.decode('utf-8').splitlines(keepends=True)
indices = [i for i, row in enumerate(rows) if row.startswith('Current checkpoint (2026-11-24):')]
assert len(indices) == 1
rows[indices[0]] = checkpoint + '\n'
assert path.read_bytes() == raw
path.write_text(''.join(rows), encoding='utf-8', newline='\n')
c.pipeline(COORD, 'docs: point current P5 review to conflict-resolved source', ['docs/HANDOFF.md', 'docs/evidence/phase-5/report.md'], 'HEAD:main', g.runner, expected_head=before)
main = g.git(COORD, 'rev-parse', 'HEAD')
path = CANON / '.cache/integration/p5-continuity-20261124/current-v7.json'
value = json.loads(path.read_text())
value.update(p5_root_head=head, main_pointer_head=main, p5_carrier_pr={'number':216, 'url':'https://github.com/prositesa/crypto/pull/216', 'head':head, 'draft':True, 'merged':False, 'mergeable_observed':True, 'merged_main_parent':terminal['parents'][1], 'all_non_documentation_bytes_held':True}, updated_utc=datetime.now(timezone.utc).isoformat(), phase_acceptance=False)
path.write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')
for name in ('measure_current_main_merge_20261125.py', 'start_current_main_merge_20261125.py', 'resolve_current_main_docs_20261125.py', 'publish_current_main_merge_pointer_20261125.py'):
    (CANON / '.cache/p5-closure-20261123' / name).write_bytes((ROOT / '.cache/p5-closure-20261123' / name).read_bytes())
print(json.dumps({'root_head':head, 'main_pointer':main, 'pr':216, 'draft':True, 'phase_acceptance':False}))
