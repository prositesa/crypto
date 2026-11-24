"""Resolve the sole append-only ledger conflict; preserve exact released source."""
from pathlib import Path
import hashlib
import importlib.util
import json

root = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
canon = Path('C:/Users/NSDAA/CRYPTO')
area = canon / '.cache/integration/p5-continuity-20261124'
spec = importlib.util.spec_from_file_location('g', root / '.cache/p5-closure-20261123/checked_git_evidence.py')
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)
before = 'b2ee26ff005275d9fabba0a6101afaadb2ba0a56'
incoming = '4e03f6214685297f20678e0079be05377196b2e0'
assert guard.git(root, 'rev-parse', 'HEAD') == before
ledger = 'docs/spec/mistakes-ledger.md'
assert guard.git(root, 'diff', '--name-only', '--diff-filter=U').splitlines() == [ledger]
stages = {}
for i in (1, 2, 3):
    data = guard.runner(['git', '-C', str(root), 'show', f':{i}:{ledger}']).stdout
    stages[i] = data
    (area / f'core4e03-ledger-stage{i}.md').write_bytes(data)
assert stages[3].startswith(stages[1])
addition = stages[3][len(stages[1]):]
assert addition.strip() and b'Delayed-fill aggregate protection debt' in addition
(root / ledger).write_bytes(stages[2].rstrip() + b'\n\n' + addition.lstrip())

source = ['src/trader/sys/service/paper_protection_source.py',
          'tests/unit/service/test_native_paper_fill_protection.py']
assert not guard.git(root, 'diff', incoming, '--', *source)
changed = set(guard.git(root, 'diff', before, '--name-only').splitlines())
allowed = {ledger, 'docs/HANDOFF.md', *source}
assert changed <= allowed, sorted(changed - allowed)
proof = dict(status='EXACT_TWO_INCOMING_SOURCE_FILES_ALL_OTHER_ROOT_SOURCE_HELD', before=before,
    incoming=incoming, resolved_only=ledger, incoming_ledger_append_only=True,
    source_sha256={p:hashlib.sha256((root / p).read_bytes()).hexdigest() for p in source},
    component_review='productb20 C0 014835ab; 5aa diagnostic only', phase_acceptance=False)
proof_path = area / 'core4e03-union-source-proof.json'
proof_path.write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')

path = root / 'docs/HANDOFF.md'
text = path.read_text(encoding='utf-8')
assert text.count('Released separate Core4e03/prodb20') == 1
text = text.replace('Released separate Core4e03/prodb20', 'Ordinarily integrated Core4e03/prodb20', 1)
note = ('- **P5-CORE4E03-ORDINARY-UNION-20261124:** Root ordinarily adopts released4e03 (reviewed productb20 plus diagnostic5aa) over b2ee, preserving financial9615/controlledcrossc5af/guard71. Sole conflict was mistakes-ledger append: keep all Root corrections and the complete incoming append, stages preserved. Source proof .cache/integration/p5-continuity-20261124/core4e03-union-source-proof.json confirms ONLY incoming paper_protection_source.py and NEW fill_protection test changed, exact incoming bytes; every other Root production/test file held. C0 014835ab is component source review, actual5aa c2d19 is RED/diagnostic, normal-cover/combined/fullphase remain OPEN. Core can ordinary-adopt this join before approved transient-status implementation after actual old-codec baseline capture; no repeated old consumer/native run.\n\n')
text = text.replace('# HANDOFF: current work\n\n', '# HANDOFF: current work\n\n' + note, 1)
row = '| P5-FILL-PROTECTION-20261124 | Root Codex01a20925 / p5_waveb_core / win-naji | Root union now includes exact released b20/5aa with all other Root fixes. Actual known-no-positive-root cause measured; transient status five-source/seven-test lease accepted, actual old-codec baseline and Core source claim/sync precede product edits. Normal cover/genuine accepted safety write/full gates remain OPEN; no native authorized. |\n'
lines = text.splitlines(keepends=True)
matches = [i for i, line in enumerate(lines) if line.startswith('| P5-FILL-PROTECTION-20261124 |')]
assert len(matches) <= 1
if matches:
    lines[matches[0]] = row
else:
    index, = [i for i, line in enumerate(lines) if line.startswith('| P5-ECONOMIC-CUT-20261124 |')]
    lines.insert(index, row)
path.write_text(''.join(lines), encoding='utf-8', newline='\n')
spec = importlib.util.spec_from_file_location('c', canon / '_wf/codex-01a20b61/checked_commit.py')
commit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(commit)
commit.pipeline(root, 'Merge released native PAPER protection repair into P5 carrier',
                ['docs/HANDOFF.md', ledger, *source], 'HEAD:claude/p5-path-merge', guard.runner, expected_head=before)
head = guard.git(root, 'rev-parse', 'HEAD')
assert guard.git(root, 'rev-list', '--parents', '-n', '1', 'HEAD').split()[1:] == [before, incoming]
assert not guard.git(root, 'status', '--porcelain')
proof.update(head=head, clean_pushed=True)
proof_path.write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
print(json.dumps(dict(status='ORDINARY_MERGE_CLEAN_PUSHED', head=head, phase5=False)))
