"""Publish a docs-only pointer to the actual current P5 source/result."""
from datetime import datetime, timezone
from pathlib import Path
import importlib.util
import json

root = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
canon = Path('C:/Users/NSDAA/CRYPTO')
coord = root / '.cache/market-data-recorder-20261124'

def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value

guard = module('g', root / '.cache/p5-closure-20261123/checked_git_evidence.py')
commit = module('c', canon / '_wf/codex-01a20b61/checked_commit.py')
assert guard.git(root, 'rev-parse', 'HEAD') == '6a54305544a7a45ebfd22f3b00eb234e7c1099b1'
assert not guard.git(root, 'status', '--porcelain')
assert not guard.git(coord, 'status', '--porcelain')
guard.git(coord, 'fetch', 'origin', 'main')
guard.git(coord, 'merge', '--ff-only', 'origin/main')
before = guard.git(coord, 'rev-parse', 'HEAD')
source_handoff = (root / 'docs/HANDOFF.md').read_text(encoding='utf-8')
note, = [p for p in source_handoff.split('\n\n') if p.startswith('- **P5-TYPED-SOURCE-INTEGRATED-AND-DIAGNOSTIC14-20261124:')]
note = note.replace('Root ordinarily integrates', 'Clean pushed working carrier6a54305544a7a45ebfd22f3b00eb234e7c1099b1 ordinarily integrates', 1)
path = coord / 'docs/HANDOFF.md'
original = path.read_bytes()
text = original.decode('utf-8')
assert '**P5-TYPED-SOURCE-INTEGRATED-AND-DIAGNOSTIC14-20261124:' not in text
text = text.replace('# HANDOFF: current work\n\n', '# HANDOFF: current work\n\n' + note + '\n\n', 1)
root_rows = {line.split('|')[1].strip(): line for line in source_handoff.splitlines(keepends=True)
             if line.startswith('| P5-FILL-PROTECTION-20261124 |') or line.startswith('| Phase5 full closure |')}
lines = text.splitlines(keepends=True)
for task, row in root_rows.items():
    matches = [i for i, line in enumerate(lines) if line.startswith('| ' + task + ' |')]
    assert len(matches) == 1
    lines[matches[0]] = row
assert path.read_bytes() == original
path.write_text(''.join(lines), encoding='utf-8', newline='\n')

rp = coord / 'docs/evidence/phase-5/report.md'
paragraph, = [p for p in (root / 'docs/evidence/phase-5/report.md').read_text(encoding='utf-8').split('\n\n')
              if p.startswith('Current checkpoint (2026-11-24):')]
report = rp.read_text(encoding='utf-8').split('\n\n')
matches = [i for i, p in enumerate(report) if p.startswith('Current checkpoint (2026-11-24):')]
assert len(matches) == 1
report[matches[0]] = paragraph
rp.write_text('\n\n'.join(report), encoding='utf-8', newline='\n')
assert set(guard.git(coord, 'diff', '--name-only').splitlines()) == {'docs/HANDOFF.md', 'docs/evidence/phase-5/report.md'}
commit.pipeline(coord, 'docs: publish actual P5 protection diagnostic and current source',
                ['docs/HANDOFF.md', 'docs/evidence/phase-5/report.md'], 'HEAD:main', guard.runner, expected_head=before)
head = guard.git(coord, 'rev-parse', 'HEAD')
assert not guard.git(coord, 'status', '--porcelain')
state_path = canon / '.cache/integration/p5-continuity-20261124/current-v7.json'
state = json.loads(state_path.read_text(encoding='utf-8'))
state.update(main_pointer_head=head, updated_utc=datetime.now(timezone.utc).isoformat())
state_path.write_text(json.dumps(state, indent=2) + '\n', encoding='utf-8')
for name in ('workflow_typed_projection_diagnostic.py', 'merge_core_typed_20261124.py',
             'finish_core_typed_20261124.py', 'publish_typed_result_20261124.py'):
    (canon / '.cache/p5-closure-20261123' / name).write_bytes((root / '.cache/p5-closure-20261123' / name).read_bytes())
print(json.dumps({'main_pointer': head, 'phase_acceptance': False}))
