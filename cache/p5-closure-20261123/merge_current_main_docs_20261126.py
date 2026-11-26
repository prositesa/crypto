"""Ordinary main merge; preserve all non-P5 updates and current P5 truth."""
from pathlib import Path
import ast
import hashlib
import importlib.util
import json
import re

R = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
C = Path('C:/Users/NSDAA/CRYPTO')
A = C / '.cache/integration/p5-continuity-20261124'
H = '5097539a1fcb21593d44a5d764289c2b93140140'
MAIN = 'c2ac1869d706b23a600e41891414e04ce51deb44'
D = A / 'current-main-docs-20261126'
spec = importlib.util.spec_from_file_location('main_docs_git', R / '.cache/p5-closure-20261123/checked_git_evidence.py')
g = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)
assert g.git(R, 'rev-parse', 'HEAD') == H and not g.git(R, 'status', '--porcelain')
assert g.git(R, 'rev-parse', 'origin/main') == MAIN
base = g.git(R, 'merge-base', H, MAIN)
paths = g.git(R, 'diff', '--name-only', base, MAIN).splitlines()
assert set(paths) == {'docs/HANDOFF.md', 'docs/evidence/phase-5/report.md', 'docs/spec/mistakes-ledger.md', 'docs/spec/readme-answers.md'}
D.mkdir(exist_ok=False)
original = {}
incoming = {}
for name in paths:
    for side, ref, target in [('ours', H, original), ('main', MAIN, incoming)]:
        data = g.runner(['git', '-C', str(R), 'show', ref + ':' + name]).stdout
        p = D / side / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        target[name] = data.decode('utf-8')
result = g.runner(['git', '-C', str(R), 'merge', '--no-commit', '--no-ff', MAIN], check=False)
(D / 'merge.stdout.txt').write_bytes(result.stdout)
(D / 'merge.stderr.txt').write_bytes(result.stderr)
assert result.returncode == 1 and g.git(R, 'rev-parse', 'MERGE_HEAD') == MAIN
assert g.git(R, 'diff', '--name-only', '--diff-filter=U').splitlines() == ['docs/HANDOFF.md', 'docs/evidence/phase-5/report.md']
pattern = re.compile(r'^<<<<<<< HEAD\n(.*?)^=======\n(.*?)^>>>>>>> [^\n]+\n', re.MULTILINE | re.DOTALL)
for name, expected_count in [('docs/HANDOFF.md', 3), ('docs/evidence/phase-5/report.md', 1)]:
    p = R / name
    text = p.read_text(encoding='utf-8')
    chunks = pattern.findall(text)
    assert len(chunks) == expected_count
    for ours, theirs in chunks:
        if name.endswith('report.md'):
            assert ours.startswith('Current checkpoint (') and theirs.startswith('Current checkpoint (')
        else:
            rows = [line for line in theirs.splitlines() if line]
            assert rows and all(line.startswith(('- **Current P5 source:**', '| Phase5 full closure |', '| P5-')) for line in rows)
            assert all(('Root ' in line or line.startswith('- **Current P5 source:**')) for line in rows)
    p.write_text(pattern.sub(lambda match: match[1], text), encoding='utf-8', newline='\n')
# Non-P5 main additions must survive, including current parallel owners.
for name in paths:
    text = (R / name).read_text(encoding='utf-8')
    assert not re.search(r'^(<<<<<<<|=======|>>>>>>>)', text, re.MULTILINE)
    old_lines = set(original[name].splitlines())
    added = [line for line in incoming[name].splitlines() if line and line not in old_lines]
    if name == 'docs/HANDOFF.md':
        for line in added:
            if line.startswith(('- **P6', '- **P7', '| P6', '| P7')):
                assert line in text
    elif name.startswith('docs/spec/'):
        assert all(line in text for line in added)
p = R / 'docs/HANDOFF.md'
text = p.read_text(encoding='utf-8')
anchor = '- **Current P5 source:**'
line, = [line for line in text.splitlines(keepends=True) if line.startswith(anchor)]
text = text.replace(line, line.rstrip() + ' Ordinary mainc2ac documentation merge completed before subsequent qualification: all non-documentation bytes remain exact509753, current P5 truth wins obsolete P5 statuses; P6/P7 updates retained and both original stages saved.\n', 1)
p.write_text(text, encoding='utf-8', newline='\n')
assert sum(line.startswith('- **P5 RECOVERY JOIN REPAIR CLAIM,') for line in text.splitlines()) == 1, 'Retained duplicate current P5 lease; reconcile Root-owned entries before commit'
publisher_prefixes = []
for node in ast.parse((R / '.cache/p5-closure-20261123/publish_current_p5_state_20261125.py').read_text()).body:
    if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == 'prefixes' for target in node.targets):
        publisher_prefixes = list(ast.literal_eval(node.value))
    elif isinstance(node, ast.AugAssign) and isinstance(node.target, ast.Name) and node.target.id == 'prefixes':
        publisher_prefixes.extend(ast.literal_eval(node.value))
assert all(sum(line.startswith(prefix) for line in text.splitlines()) == 1 for prefix in publisher_prefixes), 'Retained duplicate Root publication status; reconcile before commit'
g.git(R, 'add', '--', *paths)
assert not g.git(R, 'diff', '--name-only', '--diff-filter=U')
assert not g.git(R, 'diff', '--cached', '--name-only', H, '--', '.', ':(exclude)docs/**')
g.runner(['git', '-C', str(R), 'commit', '-m', 'merge: preserve current main records before P5 qualification'])
merged = g.git(R, 'rev-parse', 'HEAD')
assert not g.git(R, 'status', '--porcelain')
assert not g.git(R, 'diff', '--name-only', H, merged, '--', '.', ':(exclude)docs/**')
g.runner(['git', '-C', str(R), 'merge-base', '--is-ancestor', MAIN, merged])
proof = {'before': H, 'main': MAIN, 'merged': merged, 'ordinary_merge': True, 'all_non_docs_exact_before': True, 'resolved_only_current_root_owned_p5_conflicts': True, 'parallel_main_updates_preserved': True, 'raw_stages': str(D)}
(D / 'resolution.json').write_text(json.dumps(proof, indent=2) + '\n')
p = A / 'current-v7.json'
value = json.loads(p.read_text())
value.update(p5_root_head=merged, p5_current_main_docs_merge=proof)
value['p5_carrier_pr'].update(head=merged, push_state='COMMITTED_PUSH_PENDING')
p.write_text(json.dumps(value, indent=2) + '\n')
g.runner(['git', '-C', str(R), 'push', 'origin', 'HEAD:claude/p5-path-merge'])
value = json.loads(p.read_text())
value['p5_carrier_pr']['push_state'] = 'PUSHED'
p.write_text(json.dumps(value, indent=2) + '\n')
print(json.dumps(proof))
