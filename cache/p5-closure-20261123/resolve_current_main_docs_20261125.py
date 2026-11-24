"""Preserve both specification histories and current shared ownership in an ordinary merge."""
from pathlib import Path
import difflib
import hashlib
import importlib.util
import json
import re

ROOT = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
CANON = Path('C:/Users/NSDAA/CRYPTO')
OUT = CANON / '.cache/integration/p5-continuity-20261124/current-main-merge-20261125'
def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value
g = module('resolve_main_git', ROOT / '.cache/p5-closure-20261123/checked_git_evidence.py')
c = module('resolve_main_commit', CANON / '_wf/codex-01a20b61/checked_commit.py')
measurement = json.loads((OUT / 'measurement.json').read_text())
head, main = measurement['head'], measurement['main']
assert g.git(ROOT, 'rev-parse', 'HEAD') == head and g.git(ROOT, 'rev-parse', 'MERGE_HEAD') == main
conflicts = ['docs/HANDOFF.md', 'docs/spec/lessons.md', 'docs/spec/mistakes-ledger.md', 'docs/spec/readme-answers.md']
assert g.git(ROOT, 'diff', '--name-only', '--diff-filter=U').splitlines() == sorted(conflicts)

def sections(text):
    values = []
    for line in text.splitlines(keepends=True):
        if not values or re.match(r'^#{1,6} ', line):
            values.append(line)
        else:
            values[-1] += line
    return values

def union(ours, theirs):
    a, b = sections(ours), sections(theirs)
    values = []
    for op, i, j, k, l in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op == 'equal':
            values.extend(a[i:j])
        else:
            values.extend(a[i:j])
            values.extend(b[k:l])
    return ''.join(values)

def subsequence(before, after):
    current = iter(after.splitlines(keepends=True))
    return all(any(candidate == line for candidate in current) for line in before.splitlines(keepends=True))

resolved, proof = {}, {}
pattern = re.compile(r'^<<<<<<< HEAD\n(.*?)^=======\n(.*?)^>>>>>>> [^\n]+\n', re.MULTILINE | re.DOTALL)
for path in conflicts[1:]:
    current = (ROOT / path).read_text(encoding='utf-8')
    assert len(pattern.findall(current)) == 1
    result = pattern.sub(lambda match: union(match[1], match[2]), current)
    assert not re.search(r'^(<<<<<<<|=======|>>>>>>>)', result, re.MULTILINE)
    old = (OUT / ('ours-' + Path(path).name)).read_text(encoding='utf-8')
    incoming = (OUT / ('main-' + Path(path).name)).read_text(encoding='utf-8')
    assert subsequence(old, result) and subsequence(incoming, result), path
    resolved[path] = result
    proof[path] = {'ours_complete_line_order_retained':True, 'main_complete_line_order_retained':True, 'sha256':hashlib.sha256(result.encode()).hexdigest()}

ours = (OUT / 'ours-HANDOFF.md').read_text(encoding='utf-8')
incoming = (OUT / 'main-HANDOFF.md').read_text(encoding='utf-8')
prefixes = ('- **P5-SYSTEM-SOURCE-REUSE-CURRENT-', '- **Current P5 source:**', '| P5-FILL-PROTECTION-20261124 |')
for prefix in prefixes:
    assert [row for row in ours.splitlines() if row.startswith(prefix)] == [row for row in incoming.splitlines() if row.startswith(prefix)]
note = ('- **P5-PR216-CURRENT-MAIN-DOC-UNION-20261125:** Draft https://github.com/prositesa/crypto/pull/216 '
    'tracks the current Root carrier. Ordinary mainab9d merge resolved ONLY four documentation conflicts; '
    'all tracked non-documentation bytes remain identical to premerge90c4/runtime7e. Full raw stages '
    'are preserved at canonical current-main-merge-20261125. Both complete lessons/ledger/decision '
    'line histories are retained in order; latest shared main ownership and identical current Root '
    'P5 Now/row win over obsolete branch-only snapshots, which remain in raw stages/Git. '
    'Root source ACK e7cced2e authorizes the existing source helper ONLY the local SYSTEM error-test '
    'cleanup function after actual358 proved every body assertion/accounted1/retired1; no product '
    'or shared helper change. Core plan-return/verify-cost proposal remains CACHE-only pending '
    'concrete patch ACK. Current source reuse candidate0959 is still outside this carrier. '
    'Component proofs remain bounded; all18/full gates/mutations/final review/merge/release/deploy OPEN.\n\n')
assert '**P5-PR216-CURRENT-MAIN-DOC-UNION-' not in incoming
handoff = incoming.replace('# HANDOFF: current work\n\n', '# HANDOFF: current work\n\n' + note, 1)
handoff = handoff.replace('Source edit waits Root concrete-patch ACK.', 'Root source ACK e7cced2e is recorded; the helper owns only that local cleanup function after claim/sync.')
resolved['docs/HANDOFF.md'] = handoff
proof['docs/HANDOFF.md'] = {'latest_shared_ownership_retained':True, 'current_root_now_and_fill_row_equal_before_resolution':True, 'obsolete_root_only_history_preserved_in_raw_stages':True, 'sha256':hashlib.sha256(handoff.encode()).hexdigest()}
report = ROOT / 'docs/evidence/phase-5/report.md'
report_before = report.read_bytes()
rows = report_before.decode('utf-8').splitlines(keepends=True)
indices = [i for i, row in enumerate(rows) if row.startswith('Current checkpoint (2026-11-24):')]
assert len(indices) == 1
rows[indices[0]] = rows[indices[0]].rstrip() + ' DraftPR216 now tracks this carrier; ordinary current-main documentation integration preserves exact runtime7e and all earlier bounded evidence.\n'
resolved['docs/evidence/phase-5/report.md'] = ''.join(rows)
assert not [name for name in g.git(ROOT, 'diff', '--cached', '--name-only', head).splitlines() if not name.startswith('docs/')]
for path, text in resolved.items():
    assert not re.search(r'^(<<<<<<<|=======|>>>>>>>)', text, re.MULTILINE)
    (ROOT / path).write_text(text, encoding='utf-8', newline='\n')
g.git(ROOT, 'add', '--', *resolved)
assert not g.git(ROOT, 'diff', '--name-only', '--diff-filter=U')
assert not [name for name in g.git(ROOT, 'diff', '--cached', '--name-only', head).splitlines() if not name.startswith('docs/')]
(OUT / 'resolution-proof.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
files = [*resolved, 'docs/handoff-archive/P7-coordination-20261124.md']
c.pipeline(ROOT, 'merge: resolve current main documentation before final P5 qualification', files, 'HEAD:claude/p5-path-merge', g.runner, expected_head=head)
merged = g.git(ROOT, 'rev-parse', 'HEAD')
assert g.git(ROOT, 'rev-list', '--parents', '-n', '1', merged).split() == [merged, head, main]
assert not g.git(ROOT, 'diff', '--name-only', head, merged, '--', '.', ':(exclude)docs/**')
assert not g.git(ROOT, 'status', '--porcelain')
(OUT / 'terminal.json').write_text(json.dumps({'head':merged, 'parents':[head, main], 'all_non_documentation_bytes_held':True, 'clean':True, 'pushed':True, 'pr':216, 'phase_acceptance':False}, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'head':merged, 'all_non_documentation_bytes_held':True, 'pr':216, 'clean':True}))
