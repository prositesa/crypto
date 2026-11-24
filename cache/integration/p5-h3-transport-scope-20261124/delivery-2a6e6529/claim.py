"""Claim the transferred single H3 scanner hunk before source edits."""
from pathlib import Path
import hashlib
import importlib.util
import json

ROOT = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
WORK = ROOT / '.cache/p5-workers/h3-transport-scope'
CANON = Path('C:/Users/NSDAA/CRYPTO')

def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value

guard = module('guard', ROOT / '.cache/p5-closure-20261123/checked_git_evidence.py')
commit = module('commit', CANON / '_wf/codex-01a20b61/checked_commit.py')
before = '2861f0a7c098f6673dd6b0edc0e08d7bc967f2e6'
assert guard.git(WORK, 'rev-parse', 'HEAD') == before
assert not guard.git(WORK, 'status', '--porcelain')
target = 'tests/hardening/h3/test_write_paths.py'
assert hashlib.sha256((WORK / target).read_bytes()).hexdigest() == '38851996442bb9b6dae775a55103ecd7b742a78e9e2fd5bda8a4a868ffe749f0'
shared = guard.git(ROOT, 'show', 'origin/main:docs/HANDOFF.md')
assert '**P6-RELEASE-H3-NONCONSTRUCTOR-SCANNER-TO-P5-20261124:' in shared
path = WORK / 'docs/HANDOFF.md'
text = path.read_text(encoding='utf-8')
name = 'P5-H3-TRANSPORT-SCOPE-20261124'
assert name not in text
note = ('- **' + name + ' / CLAIM:** Root Codex01a20925 / helper p5_h3_transport_scope / win-naji owns ONLY '
        'test_write_paths.py _references/assert_factory_pinned reference classification, necessary helper and scoped new controls, '
        'under actual P6 scanner transfer. Base2861/file38851996; original paper_service import17/type comparison95 is not construction. '
        'Keep all112 old assertion ASTs, schema ReadResult13/replies/verbs/zeroegress and genuine constructor/alias/default/import-time refusals. '
        'Claim+normal sync before edits; static preparation then clean delivery to Root for official Linux scope, no helper runtime/native.\n\n')
lines = text.splitlines(keepends=True)
matches = [i for i, line in enumerate(lines) if line.startswith('| Task | Owner | Current status and next step |')]
assert len(matches) == 1
lines.insert(matches[0] + 2, '| ' + name + ' | Root Codex01a20925 / p5_h3_transport_scope / win-naji | '
             'Claimed exact scanner hunk on2861/file3885; actual nonconstructor reference cause, all112 assertions held. '
             'No source edit until claim/sync; static-only helper, official Linux runs remain Root. |\n')
path.write_text(note + ''.join(lines), encoding='utf-8', newline='\n')
commit.pipeline(WORK, 'docs: claim transferred P5 H3 transport-reference scanner correction',
                ['docs/HANDOFF.md'], 'HEAD:codex/p5-h3-transport-scope-20261124', guard.runner, expected_head=before)
head = guard.git(WORK, 'rev-parse', 'HEAD')
assert not guard.git(WORK, 'status', '--porcelain')
print(json.dumps({'claim': head, 'base': before, 'scope': target, 'source_edited': False}))
